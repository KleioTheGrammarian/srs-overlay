"""Import Greek and Latin texts into the reading library.

Greek texts come from Perseus canonical-greekLit or OpenGreekAndLatin
First1KGreek, Latin texts from Perseus canonical-latinLit (all the same TEI/CTS
format). Every word is lemmatized (mapped to its dictionary headword) and
stored in library.db, which the app reads.

    python tools/build_library.py --starter                 the 10 Greek starter works
    python tools/build_library.py --starter-latin           the 10 Latin starter works
    python tools/build_library.py --works urn:cts:greekLit:tlg0032.tlg006 urn:cts:latinLit:phi0448.phi001 ...
    python tools/build_library.py --repo C:/path/to/canonical-greekLit   every work in a local clone
    python tools/build_library.py --catalog                 list every work in the three repositories
    python tools/build_library.py --works-file urns.txt     import the works listed in a file
    python tools/build_library.py --grade-catalog           give every work in the catalog a level

Lemmatizer for Greek: OdyCy (spaCy model grc_odycy_joint_sm) if it can be
imported, which reads words in their sentence; otherwise a frequency lookup
table from the same project (context-free, less accurate). Run this file with
the Python that has OdyCy installed to use it. For Latin: Whitaker's Words with
the dictionaries and core vocabulary in latin.db (latin_morph.py; build it
first with tools/build_latin.py), and LatinCy, which reads words in their
sentence, if it's installed (tools/install_latincy.py).

Every headword is then checked against the dictionaries (lexicon.db) and the
ones that aren't there are repaired with Morpheus (see lemmafix.py): elided
words, names, forms the lemmatizer copied unchanged. The Morpheus table is
downloaded once (12 MB) and kept as morph.db next to library.db.

Greek names: authors from Wikidata (by TLG number), titles from the
repositories' own catalogue files and the texts' headers.

Levels (grade.py): imported works are graded from their own words; works in the
catalog from the first 120 KB of each file (a few thousand words), lemmatized
with the lookup table. Grading the whole catalog downloads about 140 MB; works
already graded are skipped, so it can be stopped and run again.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sqlite3
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from greek import (ACCENTS, APOSTROPHES, ELISION, GREEK_LETTER, MACRON, BREVE, WORD_RE, bare,  # noqa: E402
                   lang_of_urn, match_key, nfc, word_re)
from lemmafix import (MORPHEUS_URL, Headwords, Morph, Resolver, build_morph_db,  # noqa: E402
                      morph_ready)
import grade  # noqa: E402
import paths  # noqa: E402

TEI = "{http://www.tei-c.org/ns/1.0}"
CTS = "{http://chs.harvard.edu/xmlns/cts}"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
SOURCES = {
    "greekLit": "https://raw.githubusercontent.com/PerseusDL/canonical-greekLit/master/data",
    "first1k": "https://raw.githubusercontent.com/OpenGreekAndLatin/First1KGreek/master/data",
    "latinLit": "https://raw.githubusercontent.com/PerseusDL/canonical-latinLit/master/data",
}
TREES = {
    "greekLit": "https://api.github.com/repos/PerseusDL/canonical-greekLit/git/trees/master?recursive=1",
    "first1k": "https://api.github.com/repos/OpenGreekAndLatin/First1KGreek/git/trees/master?recursive=1",
    "latinLit": "https://api.github.com/repos/PerseusDL/canonical-latinLit/git/trees/master?recursive=1",
}
SOURCE_LANG = {"greekLit": "grc", "first1k": "grc", "latinLit": "la"}
NAMESPACE = {"grc": "greekLit", "la": "latinLit"}         # urn:cts:<namespace>:...
CODE = {"grc": "grc", "la": "lat"}                        # in file names and the catalogue files
ODYCY_TABLE = ("https://huggingface.co/chcaa/grc_odycy_joint_sm/resolve/main/"
               "frequency_lemmatizer/table.json")
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
AUTHOR_QUERY = """
SELECT ?tlg ?grc ?el ?en WHERE {
  ?a wdt:P3576 ?tlg .
  OPTIONAL { ?a rdfs:label ?grc FILTER(LANG(?grc) = "grc") }
  OPTIONAL { ?a rdfs:label ?el FILTER(LANG(?el) = "el") }
  OPTIONAL { ?a rdfs:label ?en FILTER(LANG(?en) = "en") }
}"""

STARTER = [
    "urn:cts:greekLit:tlg0032.tlg006",   # Xenophon, Anabasis
    "urn:cts:greekLit:tlg0059.tlg001",   # Plato, Euthyphro
    "urn:cts:greekLit:tlg0059.tlg002",   # Plato, Apology
    "urn:cts:greekLit:tlg0059.tlg003",   # Plato, Crito
    "urn:cts:greekLit:tlg0540.tlg001",   # Lysias 1, On the Murder of Eratosthenes
    "urn:cts:greekLit:tlg0031.tlg004",   # Gospel of John
    "urn:cts:greekLit:tlg0012.tlg001",   # Homer, Iliad
    "urn:cts:greekLit:tlg0016.tlg001",   # Herodotus, Histories
    "urn:cts:greekLit:tlg0011.tlg002",   # Sophocles, Antigone
    "urn:cts:greekLit:tlg0006.tlg003",   # Euripides, Medea
]
LATIN_STARTER = [
    "urn:cts:latinLit:phi0448.phi001",   # Caesar, Gallic War
    "urn:cts:latinLit:phi0474.phi013",   # Cicero, Against Catiline
    "urn:cts:latinLit:phi0472.phi001",   # Catullus
    "urn:cts:latinLit:phi0690.phi003",   # Vergil, Aeneid
    "urn:cts:latinLit:phi0959.phi006",   # Ovid, Metamorphoses
    "urn:cts:latinLit:phi0631.phi001",   # Sallust, Catiline
    "urn:cts:latinLit:phi0588.abo023",   # Nepos, Hannibal
    "urn:cts:latinLit:phi1318.phi001",   # Pliny the Younger, Letters
    "urn:cts:latinLit:phi0893.phi001",   # Horace, Odes
    "urn:cts:latinLit:phi0975.phi001",   # Phaedrus, Fables
]
# authors of canonical-latinLit: (the usual English name, the Latin name); the
# repository's own names are uneven ("Catullus, C. Valerius", "Augustine, Saint")
# and some groups have none
LATIN_AUTHORS = {
    "phi0119": ("Plautus", "T. Maccius Plautus"), "phi0134": ("Terence", "P. Terentius Afer"),
    "phi0426": ("Pseudo-Caesar", ""), "phi0428": ("Pseudo-Caesar", ""), "phi0430": ("Pseudo-Caesar", ""),
    "phi0448": ("Caesar", "C. Iulius Caesar"), "phi0472": ("Catullus", "C. Valerius Catullus"),
    "phi0474": ("Cicero", "M. Tullius Cicero"), "phi0478": ("Quintus Cicero", "Q. Tullius Cicero"),
    "phi0550": ("Lucretius", "T. Lucretius Carus"), "phi0588": ("Nepos", "Cornelius Nepos"),
    "phi0620": ("Propertius", "Sex. Propertius"), "phi0631": ("Sallust", "C. Sallustius Crispus"),
    "phi0660": ("Tibullus", "Albius Tibullus"), "phi0690": ("Vergil", "P. Vergilius Maro"),
    "phi0692": ("Appendix Vergiliana", ""), "phi0836": ("Celsus", "A. Cornelius Celsus"),
    "phi0845": ("Columella", "L. Iunius Moderatus Columella"), "phi0860": ("Curtius Rufus", "Q. Curtius Rufus"),
    "phi0893": ("Horace", "Q. Horatius Flaccus"), "phi0914": ("Livy", "T. Livius"),
    "phi0917": ("Lucan", "M. Annaeus Lucanus"), "phi0959": ("Ovid", "P. Ovidius Naso"),
    "phi0969": ("Persius", "A. Persius Flaccus"), "phi0972": ("Petronius", "Petronius Arbiter"),
    "phi0975": ("Phaedrus", ""), "phi0978": ("Pliny the Elder", "C. Plinius Secundus"),
    "phi1002": ("Quintilian", "M. Fabius Quintilianus"), "phi1014": ("Seneca the Elder", "L. Annaeus Seneca"),
    "phi1017": ("Seneca", "L. Annaeus Seneca"), "phi1020": ("Statius", "P. Papinius Statius"),
    "phi1035": ("Valerius Flaccus", "C. Valerius Flaccus"), "phi1038": ("Valerius Maximus", ""),
    "phi1056": ("Vitruvius", "Vitruvius Pollio"), "phi1212": ("Apuleius", ""),
    "phi1242": ("Florus", "L. Annaeus Florus"), "phi1254": ("Aulus Gellius", "A. Gellius"),
    "phi1276": ("Juvenal", "D. Iunius Iuvenalis"), "phi1294": ("Martial", "M. Valerius Martialis"),
    "phi1318": ("Pliny the Younger", "C. Plinius Caecilius Secundus"),
    "phi1345": ("Silius Italicus", "Ti. Catius Silius Italicus"), "phi1348": ("Suetonius", "C. Suetonius Tranquillus"),
    "phi1351": ("Tacitus", "P. Cornelius Tacitus"), "phi2003": ("Apicius", ""),
    "phi2331": ("Historia Augusta", "Scriptores Historiae Augustae"),
    "stoa0023": ("Ammianus Marcellinus", ""), "stoa0040": ("Augustine", "Aurelius Augustinus"),
    "stoa0045": ("Ausonius", "D. Magnus Ausonius"), "stoa0054": ("Bede", "Beda Venerabilis"),
    "stoa0058": ("Boethius", "Anicius Manlius Severinus Boethius"), "stoa0079": ("Cato the Elder", "M. Porcius Cato"),
    "stoa0089": ("Claudian", "Claudius Claudianus"), "stoa0162": ("Jerome", "Eusebius Hieronymus"),
    "stoa0203": ("Minucius Felix", "M. Minucius Felix"), "stoa0238": ("Prudentius", "Aurelius Prudentius Clemens"),
    "stoa0255": ("Seneca", "L. Annaeus Seneca"), "stoa0261": ("Sidonius Apollinaris", "C. Sollius Sidonius Apollinaris"),
    "stoa0275": ("Tertullian", "Q. Septimius Florens Tertullianus"), "stoa0276": ("Pseudo-Tertullian", ""),
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS works (
    urn TEXT PRIMARY KEY, author TEXT, title TEXT, edition TEXT, source TEXT,
    n_tokens INTEGER, engine TEXT, imported REAL);
CREATE TABLE IF NOT EXISTS passages (
    id INTEGER PRIMARY KEY, urn TEXT NOT NULL, seq INTEGER NOT NULL, cite TEXT,
    kind TEXT NOT NULL, text TEXT NOT NULL, toks TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS passages_urn ON passages(urn, seq);
CREATE TABLE IF NOT EXISTS lemmas (
    id INTEGER PRIMARY KEY, lemma TEXT NOT NULL, key TEXT NOT NULL UNIQUE, pos TEXT);
CREATE TABLE IF NOT EXISTS morphs (
    id INTEGER PRIMARY KEY, pos TEXT NOT NULL, feats TEXT NOT NULL, UNIQUE(pos, feats));
CREATE TABLE IF NOT EXISTS work_forms (
    urn TEXT NOT NULL, lemma_id INTEGER NOT NULL, form_key TEXT NOT NULL,
    pos TEXT NOT NULL, count INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS work_forms_urn ON work_forms(urn);
CREATE INDEX IF NOT EXISTS work_forms_form ON work_forms(form_key);
CREATE INDEX IF NOT EXISTS work_forms_lemma ON work_forms(lemma_id);
CREATE TABLE IF NOT EXISTS lookup (
    form_key TEXT PRIMARY KEY, lemma TEXT NOT NULL, pos TEXT, freq INTEGER);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS catalog (
    urn TEXT PRIMARY KEY, author TEXT, title TEXT, source TEXT, edition TEXT, size INTEGER);
CREATE TABLE IF NOT EXISTS names (id TEXT PRIMARY KEY, grc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sections (
    urn TEXT NOT NULL, seq INTEGER NOT NULL, at INTEGER NOT NULL, n TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS sections_urn ON sections(urn, seq);
"""
# columns added later; Library adds them to older files
ADDED_COLUMNS = {"works": ["author_grc TEXT", "title_grc TEXT", "grade_info TEXT", "parser INTEGER"],
                 "catalog": ["author_grc TEXT", "title_grc TEXT", "grade_info TEXT"]}
SAMPLE_BYTES = 120_000          # how much of each catalog text is read to grade it
# what read a work (works.parser): 2 keeps the sections that start inside a paragraph
# (Plato's 173b–d inside a speech that starts at 173a); before, only the first was kept
PARSER = 2


def log(*a):
    print(*a, flush=True)


def fetch(url: str, first: int | None = None) -> bytes:
    """Download a file, or only its first `first` bytes."""
    headers = {"User-Agent": "scriptorium-library/1.0"}
    if first:
        headers["Range"] = f"bytes=0-{first - 1}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read(first) if first else r.read()


# ---------------------------------------------------------------- TEI → passages

SKIP = {"note", "bibl", "speaker", "head", "rdg", "sic", "orig", "del", "fw", "ref",
        "figure", "label"}


def text_of(el, sections: bool = False) -> str:
    """Text of an element, leaving out notes, apparatus readings etc. (but keeping
    the text that follows them). sections: mark where each section milestone is
    ("\x00173b\x01"), for split_sections."""
    parts = [el.text or ""]
    for ch in el:
        tag = ch.tag.replace(TEI, "") if isinstance(ch.tag, str) else ""
        if tag == "gap":
            parts.append(" … ")
        elif sections and tag == "milestone" and (ch.get("unit") or "").lower() == "section" and ch.get("n"):
            parts.append(f"\x00{ch.get('n').strip()}\x01")
        elif tag not in SKIP:
            parts.append(text_of(ch, sections))
        parts.append(ch.tail or "")
    return "".join(parts)


SECTION_MARK = re.compile("\x00([^\x01]*)\x01")
STEPHANUS = re.compile(r"\d+[a-z]")       # a page and its part: 173a (Plato), 1094b (Aristotle)


def split_sections(s: str) -> tuple[str, list[tuple[int, str]]]:
    """Cleaned text with section marks in it (text_of(..., sections=True)) -> the text
    without them, and [(where the section's first word starts, its number)]: 0 for one
    that starts before the first word, the text's length for one after the last."""
    pieces, marks, i, size = [], [], 0, 0
    for m in SECTION_MARK.finditer(s):
        pieces.append(s[i:m.start()])
        size += len(pieces[-1])
        marks.append((size, m.group(1)))
        i = m.end()
    pieces.append(s[i:])
    joined = "".join(pieces)
    # where a mark stood between two spaces, one goes; none at the start or end
    keep, new_at = [], []
    for ch in joined:
        new_at.append(len(keep))
        if ch == " " and (not keep or keep[-1] == " "):
            continue
        keep.append(ch)
    new_at.append(len(keep))
    text = "".join(keep).rstrip(" ")
    out = []
    for at, n in marks:
        j = min(new_at[at], len(text))
        while j < len(text) and text[j] == " ":       # at the word after it
            j += 1
        out.append((j, n))
    return text, out


def clean(s: str) -> str:
    s = nfc(re.sub(r"\s+", " ", s)).strip()
    # one apostrophe for elision, same length so offsets stay valid
    return re.sub(rf"(?<=[{GREEK_LETTER}\u0300-\u036F])[{re.escape(APOSTROPHES)}]", ELISION, s)


def citation_units(root) -> list[str]:
    units = [r.get("unit") for r in root.iter(f"{TEI}refState") if r.get("unit")]
    if not units:
        pats = [c.get("n") for c in root.iter(f"{TEI}cRefPattern") if c.get("n")]
        units = list(reversed(pats))
    return [u.lower() for u in units]


def parse_partial(xml: bytes):
    """The root element of an XML file, even when only its beginning was
    downloaded: whatever was read before the cut is there."""
    try:
        return ET.fromstring(xml)
    except ET.ParseError:
        p = ET.XMLPullParser(events=("start",))
        try:
            p.feed(xml)
        except ET.ParseError:
            pass
        for _, el in p.read_events():
            return el
        raise


def parse_tei(xml: bytes, partial: bool = False, lang: str = "grc",
              sections: dict | None = None) -> list[tuple[str, str, str]]:
    """Return [(cite, kind, text)]: kind is 'p' (prose), 'l' (verse line),
    'sp' (speaker) or 'h' (heading). partial: xml is only the start of the file.
    lang: 'grc' or 'la', the language of the words that make a passage worth keeping.
    sections: if given, filled with {passage index: [(offset, section)]} for the
    sections that start inside a paragraph (its cite is the one it starts in)."""
    words = word_re(lang)
    root = parse_partial(xml) if partial else ET.fromstring(xml)
    units = citation_units(root)
    line_unit = next((u for u in units if u in ("line", "verse", "l")), None)
    body = root.find(f".//{TEI}body")
    edition = body.find(f"{TEI}div") if body is not None else None
    if edition is None:
        return []
    out: list[tuple[str, str, str]] = []

    def is_cite_div(el):
        return (el.tag == f"{TEI}div" and el.get("type") == "textpart"
                and (el.get("subtype") or "").lower() in units and el.get("n"))

    def has_textpart(el):
        return any(c.tag == f"{TEI}div" and c.get("type") == "textpart" for c in el)

    def emit(cite, kind, text, inside=None):
        text = clean(text)
        if text and words.search(text):
            if inside and sections is not None:
                sections[len(out)] = inside
            out.append((cite, kind, text))

    def walk_lines(el, cite):
        for ch in el:
            tag = ch.tag.replace(TEI, "") if isinstance(ch.tag, str) else ""
            if tag == "speaker":
                t = clean(text_of(ch) or "".join(ch.itertext()))
                if t:
                    out.append(("", "sp", t))
            elif tag == "l":
                n = ch.get("n")
                emit(".".join(cite + [n]) if n else "", "l", text_of(ch))
            elif tag in ("sp", "lg", "div", "q", "quote", "said", "p") and ch.find(f".//{TEI}l") is not None:
                walk_lines(ch, cite + ([ch.get("n")] if is_cite_div(ch) else []))
            elif tag in ("p", "ab"):
                emit(".".join(cite), "p", text_of(ch))

    def walk(el, cite):
        for ch in el:
            if not isinstance(ch.tag, str):
                continue
            if ch.tag == f"{TEI}head":
                t = clean("".join(ch.itertext()))
                if t:
                    out.append(("", "h", t))
                continue
            if ch.tag != f"{TEI}div":
                continue
            c = cite + [ch.get("n")] if is_cite_div(ch) else cite
            if has_textpart(ch):
                walk(ch, c)
            else:
                leaf(ch, c)

    def leaf(ch, c):
        """A division with the text itself in it (lines or paragraphs)."""
        if (line_unit or ch.find(f".//{TEI}p") is None) and ch.find(f".//{TEI}l") is not None:
            for h in ch.findall(f"{TEI}head"):
                t = clean("".join(h.itertext()))
                if t:
                    out.append(("", "h", t))
            walk_lines(ch, c)
        else:
            paras = [p for p in ch if isinstance(p.tag, str)
                     and p.tag.replace(TEI, "") in ("p", "ab", "quote", "q", "sp", "lg")]
            for h in ch.findall(f"{TEI}head"):
                t = clean("".join(h.itertext()))
                if t:
                    out.append(("", "h", t))
            if len(paras) > 1 or any(p.find(f".//{TEI}label") is not None for p in paras):
                for p in paras:
                    prose_para(p, c)
            else:
                prose_para(ch, c)

    last_section = [None]

    def prose_para(p, cite):
        """A prose paragraph. Dialogue speakers ('<label>ΣΩ.</label>') become an
        'sp' item before it. Stephanus-style section milestones ('2a'): its cite is the
        section it starts in (one before its first word, else the last one before it);
        the ones after that are kept with where they start (sections)."""
        label = p.find(f".//{TEI}label")
        if label is not None:
            name = clean("".join(label.itertext()))
            if name:
                out.append(("", "sp", name))
        text, found = split_sections(clean(text_of(p, sections=True)))
        at_start = [n for at, n in found if at == 0]
        sec = at_start[-1] if at_start else last_section[0]
        if found:
            last_section[0] = found[-1][1]
        inside = [(at, n) for at, n in found if 0 < at < len(text)]
        c = list(cite)
        if sec and c and sec.startswith(c[-1]) and sec != c[-1]:
            c[-1] = sec
        elif sec and c and STEPHANUS.fullmatch(sec) and any(n.startswith(c[-1]) for _, n in inside):
            c[-1] = sec         # its page (Apology 18) starts inside it: it begins in the last one (17d)
        emit(".".join(c), "p", text, inside)

    if has_textpart(edition):
        walk(edition, [])
    else:                           # lines or paragraphs straight in the edition (no book, chapter…)
        leaf(edition, [])
    return out


def work_metadata(cts_work: bytes, cts_group: bytes | None, lang: str = "grc") -> dict:
    w = ET.fromstring(cts_work)
    title = next((t.text for t in w.findall(f"{CTS}title")
                  if t.get(XML_LANG) == "eng" and t.text), None) or \
        next((t.text for t in w.findall(f"{CTS}title") if t.text), "")
    editions = [e for e in w.findall(f"{CTS}edition") if e.get(XML_LANG, w.get(XML_LANG)) == CODE[lang]]
    if lang == "la":
        return latin_metadata(w, cts_group, title, editions)
    # a Greek title: the work's own, else the label of a Greek edition (Ἀνάβασις)
    greek = [t.text for t in w.findall(f"{CTS}title") if t.get(XML_LANG) == "grc" and t.text]
    for e in editions:
        greek += [t.text for t in e.findall(f"{CTS}label") if t.get(XML_LANG) == "grc" and t.text]
    author = ""
    if cts_group:
        g = ET.fromstring(cts_group)
        author = next((n.text for n in g.findall(f"{CTS}groupname") if n.text), "")
    return {"title": (title or "").strip(), "author": author.strip(),
            "title_grc": greek_title(greek[0]) if greek else "",
            "editions": [e.get("urn") for e in editions]}


def latin_metadata(w, cts_group: bytes | None, title: str, editions) -> dict:
    """A Latin work: the English name and title, and the Latin ones in the
    columns that hold Greek names for Greek works ('P. Vergilius Maro', 'De
    Bello Gallico')."""
    group = (w.get("groupUrn") or w.get("urn") or "").split(":")[-1].split(".")[0]
    latin = next((t.text for t in w.findall(f"{CTS}title") if t.get(XML_LANG) == "lat" and t.text), "") or \
        next((t.text for e in editions for t in e.findall(f"{CTS}label") if t.text), "")
    author, author_la = LATIN_AUTHORS.get(group, ("", ""))
    if not author and cts_group:
        g = ET.fromstring(cts_group)
        author = next((n.text for n in g.findall(f"{CTS}groupname") if n.text), "")
        m = re.match(r"(.+?) \((.+)\)$", author or "")          # 'P. Vergilius Maro (Virgil)'
        if m:
            author_la, author = m.group(1), m.group(2)
    return {"title": tidy_latin(title or latin), "author": (author or "").strip(),
            "author_grc": author_la, "title_grc": tidy_latin(latin),
            "editions": [e.get("urn") for e in editions]}


def tidy_latin(t: str | None) -> str:
    t = re.sub(r"\s+", " ", t or "").strip().rstrip(".")
    return t[:1].upper() + t[1:]


def tei_title(xml: bytes) -> str:
    """The first title in a text's TEI header ('Satyricon')."""
    head = xml[:30000].decode("utf-8", "replace")
    m = re.search(r"<titleStmt>(.*?)</titleStmt>", head, re.S)
    t = re.search(r"<title\b[^>]*>(.*?)</title>", m.group(1), re.S) if m else None
    return tidy_latin(re.sub(r"<[^>]+>", "", t.group(1))) if t else ""


# The New Testament books' usual Greek titles (the catalogue has "Ἰωάννην",
# "Ματθαίος" and the like)
_NT = ["Κατὰ Ματθαῖον", "Κατὰ Μᾶρκον", "Κατὰ Λουκᾶν", "Κατὰ Ἰωάννην", "Πράξεις Ἀποστόλων",
       "Πρὸς Ῥωμαίους", "Πρὸς Κορινθίους Α΄", "Πρὸς Κορινθίους Β΄", "Πρὸς Γαλάτας", "Πρὸς Ἐφεσίους",
       "Πρὸς Φιλιππησίους", "Πρὸς Κολοσσαεῖς", "Πρὸς Θεσσαλονικεῖς Α΄", "Πρὸς Θεσσαλονικεῖς Β΄",
       "Πρὸς Τιμόθεον Α΄", "Πρὸς Τιμόθεον Β΄", "Πρὸς Τίτον", "Πρὸς Φιλήμονα", "Πρὸς Ἑβραίους",
       "Ἰακώβου", "Πέτρου Α΄", "Πέτρου Β΄", "Ἰωάννου Α΄", "Ἰωάννου Β΄", "Ἰωάννου Γ΄", "Ἰούδα",
       "Ἀποκάλυψις Ἰωάννου"]
KNOWN_TITLES = {f"urn:cts:greekLit:tlg0031.tlg{n:03d}": nfc(t) for n, t in enumerate(_NT, 1)}


def greek_title(raw: str) -> str:
    """Tidy a Greek title: one line, no macrons, a capital first letter, and an
    acute for a grave on the last word. '' if it isn't Greek."""
    t = nfc(re.sub(r"\s+", " ", raw or "")).strip().rstrip(".,;· ")
    out, prev = [], ""
    for ch in unicodedata.normalize("NFD", t):
        if ch in (MACRON, BREVE):
            continue
        if unicodedata.combining(ch) and prev and prev.lower() not in "αεηιουωρ":
            continue                         # an accent on a consonant: a typo in the source
        out.append(ch)
        if not unicodedata.combining(ch):
            prev = ch
    t = nfc("".join(out))
    if not t or re.search(r"[A-Za-z'\d]", t) or not re.search(f"[{GREEK_LETTER}]", t):
        return ""
    words = t.split(" ")
    last = unicodedata.normalize("NFD", words[-1]).replace("\u0300", "\u0301")
    words[-1] = nfc(last)
    t = " ".join(words)
    return t[:1].upper() + t[1:]


def tei_greek_title(xml: bytes) -> str:
    """The Greek title in a text's TEI header, if it has one."""
    head = xml[:30000].decode("utf-8", "replace")
    m = re.search(r"<titleStmt>(.*?)</titleStmt>", head, re.S)
    if not m:
        return ""
    for t in re.finditer(r'<title\b[^>]*xml:lang="grc"[^>]*>(.*?)</title>', m.group(1), re.S):
        g = greek_title(re.sub(r"<[^>]+>", "", t.group(1)))
        if g:
            return g
    return ""


# ---------------------------------------------------------------- lemmatizers

class OdyCy:
    name = "odycy"

    def __init__(self):
        import spacy  # noqa: F401  (raises ImportError when not installed)
        self.nlp = spacy.load("grc_odycy_joint_sm")

    def lemmatize(self, chunks: list[str]):
        for doc in self.nlp.pipe(chunks, batch_size=32):
            yield [(t.idx, t.idx + len(t.text), t.text, t.lemma_ or t.text, t.pos_, str(t.morph))
                   for t in doc]


class Lookup:
    """Context-free fallback: most frequent headword for each spelling."""
    name = "lookup"

    def __init__(self, table_path: str):
        with open(table_path, encoding="utf-8") as f:
            raw = json.load(f)
        self.exact: dict[str, tuple] = {}
        self.keyed: dict[str, tuple] = {}
        for form, entries in raw.items():
            best = max(entries, key=lambda e: e["frequency"])
            feats = "|".join(f"{k}={v}" for k, v in sorted(best.items())
                             if k not in ("form", "lemma", "upos", "frequency") and v)
            rec = (best["lemma"], best["upos"], feats, sum(e["frequency"] for e in entries))
            self.exact[form] = rec
            k = match_key(form)
            if k not in self.keyed or self.keyed[k][3] < rec[3]:
                self.keyed[k] = rec

    def find(self, w: str):
        """(lemma, pos, feats, frequency) for a spelling, or None."""
        return self.exact.get(w) or self.exact.get(w.lower()) or self.keyed.get(match_key(w))

    def guess(self, w: str):
        rec = self.find(w)
        if rec:
            return rec[0], rec[1], rec[2]
        if w[:1].isupper():
            return w, "PROPN", ""
        return w, "X", ""

    def lemmatize(self, chunks: list[str]):
        for text in chunks:
            row = []
            for m in WORD_RE.finditer(text):
                lemma, pos, feats = self.guess(m.group())
                row.append((m.start(), m.end(), m.group(), lemma, pos, feats))
            yield row


def latin_engine(data: str, latincy: str | None = None):
    """Whitaker's Words with the Latin dictionaries (latin.db); with LatinCy, when the
    Python it's installed in is given."""
    from latin_morph import LatinLemmatizer
    path = os.path.join(data, "latin.db")
    if not os.path.exists(path):
        raise SystemExit("The Latin dictionaries aren't built yet: run tools/build_latin.py first.")
    if latincy:
        from sentence_reader import WorkerError
        try:
            return LatinCy(path, latincy)
        except WorkerError as e:
            log(f"LatinCy doesn't start ({e}); using Whitaker's Words alone")
    return LatinLemmatizer(path)


class LatinCy:
    """LatinCy reads each word in its sentence, and Whitaker's tables say what the word can
    be (latin_morph.LatinInContext). It runs in a Python of its own, as it needs another
    spaCy than OdyCy: this asks it through a pipe."""
    name = "latincy"
    BATCH = 24                          # chunks (of about 900 letters) at a time

    def __init__(self, path: str, python: str):
        from latin_morph import LatinInContext
        from sentence_reader import Worker, WorkerError
        # (not next to this file: the packaged program runs this one from inside itself)
        script = os.path.join(paths.TOOLS_DIR, "read_sentences.py")
        self.start = lambda: Worker([python, "-u", script, "--lang", "la"])
        self.stopped = WorkerError
        self.worker = self.start()
        self.tables = LatinInContext(path)
        self.known = self.tables.known

    def lemmatize(self, chunks: list[str]):
        from composition import as_read
        for k in range(0, len(chunks), self.BATCH):
            part = chunks[k:k + self.BATCH]
            asked = [as_read(c, "la") for c in part]
            try:
                said = self.worker.read(asked)
            except self.stopped:                # once more from the start, then the text fails
                self.worker.close()
                self.worker = self.start()
                said = self.worker.read(asked)
            for text, read in zip(part, said):
                yield [t[:6] for t in self.tables.words(text, read)]

    def close(self):
        self.worker.close()


def ensure_table(sources_dir: str) -> str:
    path = os.path.join(sources_dir, "odycy_table.json")
    if not os.path.exists(path):
        log("Downloading the OdyCy frequency table (27 MB)…")
        os.makedirs(sources_dir, exist_ok=True)
        data = fetch(ODYCY_TABLE)
        with open(path, "wb") as f:
            f.write(data)
    return path


def ensure_morph(sources_dir: str, data: str) -> str:
    """morph.db: Morpheus's analyses of every form it knows, built once."""
    path = os.path.join(data, "morph.db")
    if morph_ready(path):
        return path
    zpath = os.path.join(sources_dir, "MorpheusUnicode.xml.zip")
    try:
        if not os.path.exists(zpath):
            log("Downloading the Morpheus word forms (12 MB, once)…")
            os.makedirs(sources_dir, exist_ok=True)
            blob = fetch(MORPHEUS_URL)
            with open(zpath + ".part", "wb") as f:
                f.write(blob)
            os.replace(zpath + ".part", zpath)
        log("Building the Morpheus table (about 20 seconds, once)…")
        build_morph_db(zpath, path, log)
    except Exception as e:  # noqa: BLE001
        log(f"Morpheus isn't available ({e}); headwords are checked against the dictionaries only")
        if os.path.exists(zpath) and not morph_ready(path):
            os.remove(zpath)             # a broken download: fetch it again next time
    return path


# ---------------------------------------------------------------- Greek names

def group_of(urn: str) -> str:
    """'urn:cts:greekLit:tlg0032.tlg006' -> 'tlg0032'"""
    return urn.split(":")[-1].split(".")[0]


EL_ARTICLES = {"ο": "ὁ", "η": "ἡ", "του": "τοῦ", "της": "τῆς", "των": "τῶν", "τον": "τὸν", "την": "τὴν"}


def accent_index(word: str) -> int:
    """Which letter carries the accent (-1 for none): Ξενοφών and Ξενοφῶν both 6."""
    i = -1
    for ch in unicodedata.normalize("NFD", word):
        if not unicodedata.combining(ch):
            i += 1
        elif ch in ACCENTS:
            return i
    return -1


def to_grave(word: str) -> str:
    """An acute on the last syllable becomes a grave before another word."""
    d = unicodedata.normalize("NFD", word)
    letters = [n for n, ch in enumerate(d) if not unicodedata.combining(ch)]
    last_vowel = max((n for n in letters if d[n].lower() in "αεηιουω"), default=-1)
    tail = d[last_vowel:]
    if last_vowel >= 0 and "\u0301" in tail:
        d = d[:last_vowel] + tail.replace("\u0301", "\u0300")
    return nfc(d)


_LATIN = dict(zip("αβγδεζηθικλμνξοπρστυφχψω", ["a", "b", "g", "d", "e", "z", "e", "th", "i", "c", "l", "m",
                                                "n", "x", "o", "p", "r", "s", "t", "u", "ph", "ch", "ps", "o"]))


def latin(word: str) -> str:
    """Rough Latin spelling of a Greek word, to compare with an English name."""
    return "".join(_LATIN.get(ch, "") for ch in bare(word).replace("ς", "σ"))


def clean_name(grc: str, en: str) -> str:
    """Tidy a Wikidata Greek label: no macrons, no stray Latin letters; just the
    name when the English is one word (Ἡρόδοτος, not Ἡρόδοτος Ἁλικαρνασσεύς;
    Αἰλιανός, not Κλαύδιος Αἰλιανός)."""
    import difflib
    g = greek_title(grc)
    if not g:
        return ""
    words = g.split(" ")
    if len(en.split()) == 1 and len(words) > 1:
        e = en.lower()
        score = [(difflib.SequenceMatcher(None, latin(w), e).ratio(), w) for w in words]
        best = max(score)
        if best[0] >= 0.5:
            words = [best[1]]
    words = [to_grave(w) for w in words[:-1]] + [greek_title(words[-1])]
    return " ".join(words)


def polytonic(label: str, words: Headwords, morph: Morph) -> str:
    """A modern Greek label written the ancient way, when every word of it is a
    name the dictionaries or Morpheus spell in only one way with the accent on
    the same letter (Γαληνός -> Γαληνός, Αίλιος Αριστείδης -> Αἴλιος Ἀριστείδης)."""
    out = []
    for w in label.split():
        b = bare(w)
        if b in EL_ARTICLES:
            out.append(EL_ARTICLES[b])
            continue
        if not w[:1].isupper() or not re.fullmatch(f"[{GREEK_LETTER}\u0300-\u036f]+", w):
            return ""
        cands = set(words.capital_heads.get(b, ()))
        if morph.available:
            cands |= {k[:1].upper() + k[1:] for (k,) in morph.db.execute(
                "SELECT DISTINCT key FROM forms WHERE bare=?", (b,))}
        want = accent_index(w)
        cands = {nfc(c) for c in cands if accent_index(c) == want and bare(c) == b}
        if len(cands) != 1:
            return ""
        out.append(next(iter(cands)))
    if not out:
        return ""
    return " ".join([to_grave(w) for w in out[:-1]] + [out[-1]])


def ensure_names(lib: "Library", words: Headwords, morph: Morph, force: bool = False):
    """Greek names of authors, by TLG number, from Wikidata."""
    if not force and lib.db.execute("SELECT 1 FROM names LIMIT 1").fetchone():
        return
    try:
        url = WIKIDATA_SPARQL + "?" + urllib.parse.urlencode({"query": AUTHOR_QUERY, "format": "json"})
        rows = json.loads(fetch(url))["results"]["bindings"]
    except Exception as e:  # noqa: BLE001
        log(f"Greek author names: Wikidata didn't answer ({e})")
        return
    names: dict[str, str] = {}
    for b in rows:
        tid = "tlg" + b["tlg"]["value"].strip()
        if tid in names:
            continue
        en = b.get("en", {}).get("value", "")
        g = clean_name(b.get("grc", {}).get("value", ""), en)
        if not g and "el" in b:
            g = polytonic(b["el"]["value"], words, morph)
        if g:
            names[tid] = g
    if names:
        lib.db.execute("DELETE FROM names")
        lib.db.executemany("INSERT INTO names VALUES (?, ?)", sorted(names.items()))
        lib.db.executemany("UPDATE catalog SET author_grc=? WHERE urn=?", [
            (names.get(group_of(urn), ""), urn) for (urn,) in lib.db.execute("SELECT urn FROM catalog")])
        lib.db.commit()
        log(f"Greek author names: {len(names):,}")


def pick_engine(want: str, sources_dir: str):
    if want in ("auto", "odycy"):
        try:
            eng = OdyCy()
            log("Lemmatizer: OdyCy (reads words in context)")
            return eng
        except Exception as e:  # noqa: BLE001
            if want == "odycy":
                raise SystemExit(f"OdyCy isn't available in this Python: {e}")
            log(f"OdyCy not available ({type(e).__name__}); using the lookup table instead")
    log("Lemmatizer: lookup table (context-free)")
    return Lookup(ensure_table(sources_dir))


# ---------------------------------------------------------------- database

class Library:
    def __init__(self, path: str):
        self.db = sqlite3.connect(path, timeout=30)
        # WAL: the app's window reads library.db while texts are saved, and neither waits
        # for the other (the app sets it too: see library.use_wal)
        try:
            self.db.execute("PRAGMA busy_timeout = 1000")
            self.db.execute("PRAGMA journal_mode = WAL")
        except sqlite3.OperationalError:
            pass
        finally:
            self.db.execute("PRAGMA busy_timeout = 30000")
        self.db.executescript(SCHEMA)
        for table, cols in ADDED_COLUMNS.items():
            have = {r[1] for r in self.db.execute(f"PRAGMA table_info({table})")}
            for col in cols:
                if col.split()[0] not in have:
                    self.db.execute(f"ALTER TABLE {table} ADD COLUMN {col}")
        self.db.commit()
        self.lemma_ids = {k: i for i, k in self.db.execute("SELECT id, key FROM lemmas")}
        self.morph_ids = {(p, f): i for i, p, f in self.db.execute("SELECT id, pos, feats FROM morphs")}

    def lemma_id(self, lemma: str, pos: str) -> int:
        key = match_key(lemma)
        i = self.lemma_ids.get(key)
        if i is None:
            cur = self.db.execute("INSERT INTO lemmas (lemma, key, pos) VALUES (?, ?, ?)",
                                  (nfc(lemma), key, pos))
            i = self.lemma_ids[key] = cur.lastrowid
        return i

    def morph_id(self, pos: str, feats: str) -> int:
        i = self.morph_ids.get((pos, feats))
        if i is None:
            cur = self.db.execute("INSERT INTO morphs (pos, feats) VALUES (?, ?)", (pos, feats))
            i = self.morph_ids[(pos, feats)] = cur.lastrowid
        return i

    def lookup_table(self) -> dict:
        """form key -> (lemma, pos, frequency), from the treebank frequency table"""
        return {k: (l, p, f) for k, l, p, f in self.db.execute("SELECT form_key, lemma, pos, freq FROM lookup")}

    def names(self) -> dict[str, str]:
        return dict(self.db.execute("SELECT id, grc FROM names"))

    def store_lookup(self, table_path: str):
        if self.db.execute("SELECT COUNT(*) FROM lookup").fetchone()[0]:
            return
        lk = Lookup(table_path)
        self.db.executemany("INSERT OR REPLACE INTO lookup VALUES (?, ?, ?, ?)",
                            [(k, r[0], r[1], r[3]) for k, r in lk.keyed.items()])
        self.db.commit()

    def save_work(self, urn, meta, edition, source, passages, tokens, engine, sections=None):
        db = self.db
        db.execute("DELETE FROM passages WHERE urn=?", (urn,))
        db.execute("DELETE FROM sections WHERE urn=?", (urn,))
        db.executemany("INSERT INTO sections VALUES (?, ?, ?, ?)",
                       [(urn, seq, at, n) for seq, marks in (sections or {}).items() for at, n in marks])
        db.execute("DELETE FROM work_forms WHERE urn=?", (urn,))
        forms: Counter = Counter()
        n_tokens = 0
        rows = []
        words = word_re(lang_of_urn(urn))
        for seq, ((cite, kind, text), toks) in enumerate(zip(passages, tokens)):
            packed = []
            for start, end, form, lemma, pos, feats in toks:
                if kind in ("sp", "h") or not words.fullmatch(form):
                    continue
                lid = self.lemma_id(lemma, pos)
                packed.append([start, end, lid, self.morph_id(pos, feats)])
                forms[(lid, match_key(form), pos)] += 1
                n_tokens += 1
            rows.append((urn, seq, cite, kind, text, json.dumps(packed, separators=(",", ":"))))
        db.executemany("INSERT INTO passages (urn, seq, cite, kind, text, toks) "
                       "VALUES (?, ?, ?, ?, ?, ?)", rows)
        db.executemany("INSERT INTO work_forms VALUES (?, ?, ?, ?, ?)",
                       [(urn, lid, fk, pos, n) for (lid, fk, pos), n in forms.items()])
        db.execute("INSERT OR REPLACE INTO works (urn, author, title, edition, source, n_tokens, engine, "
                   "imported, author_grc, title_grc, grade_info, parser) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (urn, meta["author"], meta["title"], edition, source, n_tokens, engine,
                    time.time(), meta.get("author_grc", ""), meta.get("title_grc", ""),
                    meta.get("grade_info"), PARSER))
        db.commit()
        return n_tokens


def chunk(passages, limit=900):
    """Group passages into chunks of about `limit` characters (so verse lines
    get some sentence context) and remember where each passage starts."""
    chunks, spans, buf, starts, size = [], [], [], [], 0
    for i, (_, kind, text) in enumerate(passages):
        if kind in ("sp", "h"):                 # speaker names and headings aren't read
            continue
        if buf and size + len(text) > limit:
            chunks.append("\n".join(buf))
            spans.append(starts)
            buf, starts, size = [], [], 0
        starts.append((i, size))
        buf.append(text)
        size += len(text) + 1
    if buf:
        chunks.append("\n".join(buf))
        spans.append(starts)
    return chunks, spans


def lemmatize_passages(engine, passages, resolver: Resolver | None = None):
    chunks, spans = chunk(passages)
    per_passage = [[] for _ in passages]
    for n, (toks, starts) in enumerate(zip(engine.lemmatize(chunks), spans)):
        if resolver is not None and resolver.available:
            toks = resolver.repair(toks, chunks[n])
        bounds = [(i, off, off + len(passages[i][2])) for i, off in starts]
        for start, end, form, lemma, pos, feats in toks:
            for i, lo, hi in bounds:
                if lo <= start < hi:
                    per_passage[i].append((start - lo, min(end, hi) - lo, form, lemma, pos, feats))
                    break
    return per_passage


# ---------------------------------------------------------------- sources

def from_github(urn: str, catalog: dict | None = None):
    m = re.match(r"urn:cts:(greekLit|latinLit):(\w+)\.(\w+)", urn)
    if not m:
        raise ValueError(f"not a work URN: {urn}")
    ns, group, work = m.groups()
    lang = "la" if ns == "latinLit" else "grc"
    if catalog and urn in catalog:               # the catalog already knows where it is
        c = catalog[urn]
        base = SOURCES[c["source"]]
        meta = {"title": c["title"], "author": c["author"], "title_grc": c.get("title_grc") or "",
                "author_grc": c.get("author_grc") or ""}
        edition = f"{urn}.{c['edition'].split('.')[-1]}"
        return meta, edition, c["source"], fetch(f"{base}/{group}/{work}/{c['edition']}.xml")
    unreachable = None
    for source, base in SOURCES.items():
        if SOURCE_LANG[source] != lang:
            continue
        try:
            cts_work = fetch(f"{base}/{group}/{work}/__cts__.xml")
        except urllib.error.HTTPError:          # not in this repository
            continue
        except Exception as e:  # noqa: BLE001  couldn't reach it (no internet?): say so, not "not found"
            unreachable = e
            continue
        try:
            cts_group = fetch(f"{base}/{group}/__cts__.xml")
        except Exception:  # noqa: BLE001
            cts_group = None
        meta = work_metadata(cts_work, cts_group, lang)
        if not meta["editions"]:
            continue
        edition = meta["editions"][-1]
        fname = edition.split(":")[-1] + ".xml"
        xml = fetch(f"{base}/{group}/{work}/{fname}")
        if lang == "la" and not meta["title_grc"]:
            meta["title_grc"] = meta["title"] = meta["title"] or tei_title(xml)
        return meta, edition, source, xml
    if unreachable is not None:
        raise unreachable
    raise LookupError(f"{urn}: not found in " + ("canonical-latinLit" if lang == "la"
                                                  else "canonical-greekLit or First1KGreek"))


def from_repo(repo: str):
    low = repo.lower()
    source = "first1k" if "first1k" in low else "latinLit" if "latinlit" in low else "greekLit"
    lang = SOURCE_LANG[source]
    for work_cts in sorted(glob.glob(os.path.join(repo, "data", "*", "*", "__cts__.xml"))):
        wdir = os.path.dirname(work_cts)
        group_cts = os.path.join(os.path.dirname(wdir), "__cts__.xml")
        with open(work_cts, "rb") as f:
            cw = f.read()
        cg = None
        if os.path.exists(group_cts):
            with open(group_cts, "rb") as f:
                cg = f.read()
        meta = work_metadata(cw, cg, lang)
        for edition in meta["editions"][-1:]:
            path = os.path.join(wdir, edition.split(":")[-1] + ".xml")
            if os.path.exists(path):
                with open(path, "rb") as f:
                    urn = edition.rsplit(".", 1)[0]
                    yield urn, meta, edition, source, f.read()


# ---------------------------------------------------------------- catalog

def build_catalog(lib: "Library"):
    """List every Greek work in canonical-greekLit and First1KGreek, and every
    Latin work in canonical-latinLit, with its author, title and size, so the
    app can offer them for import."""
    from concurrent.futures import ThreadPoolExecutor
    rows: dict[str, tuple] = {}
    names = lib.names()
    graded = {(u, e): g for u, e, g in lib.db.execute("SELECT urn, edition, grade_info FROM catalog")}
    for source, tree_url in TREES.items():
        base = SOURCES[source]
        lang = SOURCE_LANG[source]
        tree = json.loads(fetch(tree_url))["tree"]
        works: dict[tuple[str, str], list[tuple[str, int]]] = {}
        for x in tree:
            m = re.match(rf"data/([^/]+)/([^/]+)/([^/]+-{CODE[lang]}\d*)\.xml$", x["path"])
            if m:
                works.setdefault((m.group(1), m.group(2)), []).append((m.group(3), x.get("size", 0)))
        log(f"{source}: {len(works)} {'Latin' if lang == 'la' else 'Greek'} works; reading their titles…")

        def get(url):
            try:
                return fetch(url)
            except Exception:  # noqa: BLE001
                return None

        def get_part(url):
            try:
                return fetch(url, 8000)
            except Exception:  # noqa: BLE001
                return None

        groups = sorted({g for g, _ in works})
        with ThreadPoolExecutor(16) as ex:
            group_cts = dict(zip(groups, ex.map(lambda g: get(f"{base}/{g}/__cts__.xml"), groups)))
            keys = sorted(works)
            work_cts = list(ex.map(lambda k: get(f"{base}/{k[0]}/{k[1]}/__cts__.xml"), keys))
        untitled = []
        for (group, work), cw in zip(keys, work_cts):
            eds = sorted(works[(group, work)])
            # Latin: several files are other editions (Livy's four); take the fullest
            edition, size = max(eds, key=lambda e: e[1]) if lang == "la" else eds[-1]
            urn = f"urn:cts:{NAMESPACE[lang]}:{group}.{work}"
            meta = {"title": "", "author": "", "title_grc": "", "author_grc": ""}
            if cw:
                try:
                    meta = work_metadata(cw, group_cts.get(group), lang)
                except ET.ParseError:
                    pass
            if lang == "la":
                meta["author"] = meta["author"] or LATIN_AUTHORS.get(group, ("", ""))[0]
                meta["author_grc"] = meta.get("author_grc") or LATIN_AUTHORS.get(group, ("", ""))[1]
                if not meta["title"]:
                    untitled.append((urn, group, work, edition))
            if urn in rows and rows[urn][3] == "greekLit":
                continue                       # Perseus first when both have it
            native_author = meta.get("author_grc", "") if lang == "la" else names.get(group, "")
            rows[urn] = (urn, meta["author"] or group, meta["title"] or work, source, edition, size,
                         native_author, KNOWN_TITLES.get(urn) or meta["title_grc"],
                         graded.get((urn, edition)))       # same file as before: same level
        if untitled:                           # no title in the catalogue file: read the text's header
            with ThreadPoolExecutor(8) as ex:
                heads = list(ex.map(lambda u: get_part(f"{base}/{u[1]}/{u[2]}/{u[3]}.xml"), untitled))
            for (urn, *_), head in zip(untitled, heads):
                t = tei_title(head) if head else ""
                if t:
                    r = list(rows[urn])
                    r[2], r[7] = t, t
                    rows[urn] = tuple(r)
    lib.db.execute("DELETE FROM catalog")
    lib.db.executemany("INSERT INTO catalog (urn, author, title, source, edition, size, author_grc, "
                       "title_grc, grade_info) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", list(rows.values()))
    lib.db.execute("INSERT OR REPLACE INTO meta VALUES ('catalog', ?)", (str(time.time()),))
    lib.db.commit()
    log(f"Catalog: {len(rows)} works.")


def load_catalog(lib: "Library") -> dict:
    cols = ["urn", "author", "title", "source", "edition", "size", "author_grc", "title_grc"]
    return {r[0]: dict(zip(cols, r)) for r in lib.db.execute(f"SELECT {', '.join(cols)} FROM catalog")}


# ---------------------------------------------------------------- levels

NOT_COUNTED = {"PROPN", "PUNCT", "SYM", "SPACE", ""}


def grade_keys(text: str, lookup: Lookup, morph: Morph | None, core: set[str]) -> list[str]:
    """Headword keys of the words that count towards a text's level, from the
    lookup table (Morpheus for spellings it doesn't know); names left out."""
    keys = []
    for m in WORD_RE.finditer(text):
        w = m.group()
        rec = lookup.find(w)
        if rec:
            if rec[1] not in NOT_COUNTED and not rec[0][:1].isupper():
                keys.append(match_key(rec[0]))
            continue
        heads = [h for h, _ in morph.headwords(w)] if morph is not None and morph.available else []
        common = [match_key(h) for h in heads if not h[:1].isupper()]
        if common:
            keys.append(next((k for k in common if k in core), common[0]))
        elif not heads and not w[:1].isupper():
            keys.append(match_key(w))           # unknown everywhere: a rare word
    return keys


def grade_keys_latin(text: str, lem, core: set[str]) -> list[str]:
    """grade_keys for Latin, with the Latin lemmatizer."""
    keys = []
    for row in next(iter(lem.lemmatize([text])), []):
        _, _, form, lemma, pos, _ = row
        if pos not in NOT_COUNTED and lemma and not lemma[:1].isupper():
            keys.append(match_key(lemma))
    return keys


def grade_work(passages, toks, core: set[str], lang: str = "grc") -> dict | None:
    """Level numbers for a work just lemmatized (the same way the app grades
    works imported before levels existed)."""
    words = word_re(lang)

    def items():
        for (_, kind, text), pt in zip(passages, toks):
            yield kind, text, [match_key(lemma) for _, _, form, lemma, pos, _ in pt
                               if words.fullmatch(form) and pos not in NOT_COUNTED
                               and lemma and not lemma[:1].isupper()]
    return grade.measure(items(), core, lang) or {}


def grade_catalog(lib: "Library", lookup: Lookup, morph: Morph | None, core: set[str], redo=False,
                  latin=None, latin_core: set[str] | None = None):
    """Give every work in the catalog a level, from the start of its text.
    latin: the Latin lemmatizer and latin_core its core vocabulary (without
    them Latin works are left ungraded)."""
    from concurrent.futures import ThreadPoolExecutor
    if not core and not latin_core:
        log("The dictionaries aren't built yet (tools/build_lexicon.py). Levels are measured against "
            "their core vocabulary, so nothing can be graded.")
        return
    rows = lib.db.execute("SELECT urn, source, edition, grade_info FROM catalog").fetchall()
    if not rows:
        log("There's no catalog yet: download it first (--catalog).")
        return
    todo = [(u, src, ed) for u, src, ed, g in rows if (redo or not g)
            and (SOURCE_LANG.get(src) != "la" or (latin is not None and latin_core))
            and (SOURCE_LANG.get(src) == "la" or core)]
    if not todo:
        log(f"All {len(rows):,} works in the catalog have a level.")
        return
    log(f"Grading {len(todo):,} works from the first {SAMPLE_BYTES // 1000} KB of each "
        f"(about {len(todo) * SAMPLE_BYTES / 1.3e6:,.0f} MB to download)…")

    def get(job):
        urn, source, edition = job
        group, work = urn.split(":")[-1].split(".")[:2]
        try:
            return job, fetch(f"{SOURCES[source]}/{group}/{work}/{edition}.xml", SAMPLE_BYTES), None
        except Exception as e:  # noqa: BLE001
            return job, None, e

    done = failed = 0
    t0 = time.time()
    with ThreadPoolExecutor(8) as ex:
        for i in range(0, len(todo), 48):         # a batch at a time: downloads wait for grading
            levels = []                           # written when the batch is in, so the app isn't kept waiting
            for (urn, _, _), xml, err in ex.map(get, todo[i:i + 48]):
                m = None
                if xml is not None:
                    try:
                        if lang_of_urn(urn) == "la":
                            passages = parse_tei(xml, partial=True, lang="la")
                            m = grade.measure(((kind, text, grade_keys_latin(text, latin, latin_core))
                                               for _, kind, text in passages), latin_core, "la") or {}
                        else:
                            passages = parse_tei(xml, partial=True)
                            m = grade.measure(((kind, text, grade_keys(text, lookup, morph, core))
                                               for _, kind, text in passages), core) or {}
                    except Exception as e:  # noqa: BLE001
                        err = e
                if m is None:
                    failed += 1
                    log(f"  {urn}: couldn't be graded ({err})")
                    continue
                levels.append((grade.dump(m) or "{}", urn))
                done += 1
            with lib.db:
                lib.db.executemany("UPDATE catalog SET grade_info=? WHERE urn=?", levels)
            log(f"Graded {done:,} of {len(todo):,} ({time.time() - t0:.0f}s)…")
    log(f"Levels done: {done:,} works graded" + (f", {failed:,} failed (run it again to retry)" if failed else "")
        + ".")


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--starter", action="store_true", help="import the 10 Greek starter works")
    ap.add_argument("--starter-latin", action="store_true", help="import the 10 Latin starter works")
    ap.add_argument("--works", nargs="*", default=[], help="work URNs to download and import")
    ap.add_argument("--works-file", help="file with one work URN per line")
    ap.add_argument("--catalog", action="store_true", help="list every work in the three repositories")
    ap.add_argument("--grade-catalog", action="store_true", help="give every work in the catalog a level")
    ap.add_argument("--regrade", action="store_true", help="with --grade-catalog: grade works already graded too")
    ap.add_argument("--repo", help="local clone of canonical-greekLit, First1KGreek or canonical-latinLit")
    ap.add_argument("--engine", default="auto", choices=["auto", "odycy", "lookup"])
    ap.add_argument("--latincy", metavar="PYTHON", help="the Python LatinCy is installed in, to read Latin with it "
                                                        "(default: the one install_latincy.py made, if it's there)")
    ap.add_argument("--db", help="library database (default: the app's data folder)")
    ap.add_argument("--skip-existing", action="store_true")
    ap.add_argument("--langs", default="grc,la",
                    help="with --grade-catalog: the languages to grade (grc, la or both, comma-separated)")
    args = ap.parse_args()

    data = paths.data_dir()
    sources_dir = paths.sources_dir()
    lib = Library(args.db or os.path.join(data, "library.db"))
    table = ensure_table(sources_dir)
    lib.store_lookup(table)
    resolver = Resolver(os.path.join(data, "lexicon.db"), ensure_morph(sources_dir, data), lib.lookup_table())
    if not resolver.available:
        log("The dictionaries aren't built yet (tools/build_lexicon.py), so headwords aren't checked.")
    ensure_names(lib, resolver.words, resolver.morph, force=args.catalog)
    lex_path = os.path.join(data, "lexicon.db")
    core = grade.core_keys(sqlite3.connect(lex_path)) if os.path.exists(lex_path) else set()
    latin_path = os.path.join(data, "latin.db")
    latin_core = grade.core_keys(sqlite3.connect(latin_path)) if os.path.exists(latin_path) else set()
    if args.catalog:
        build_catalog(lib)
    if args.grade_catalog:
        langs = {x.strip() for x in args.langs.split(",")}
        lat = latin_engine(data) if latin_core and "la" in langs else None
        grade_catalog(lib, Lookup(table), resolver.morph, core if "grc" in langs else set(), redo=args.regrade,
                      latin=lat, latin_core=latin_core if "la" in langs else set())
    if (args.catalog or args.grade_catalog) and not (args.starter or args.starter_latin or args.works
                                                      or args.works_file or args.repo):
        return
    engines: dict[str, object] = {}

    def engine_for(lang: str):
        """The lemmatizer of a language, loaded the first time it's needed."""
        if lang not in engines:
            if lang == "la":
                engines[lang] = latin_engine(data, latincy)
                log("Lemmatizer for Latin: LatinCy (reads words in context), checked with Whitaker's Words"
                    if engines[lang].name == "latincy" else
                    "Lemmatizer for Latin: Whitaker's Words with the Latin dictionaries")
            else:
                engines[lang] = pick_engine(args.engine, sources_dir)
                lib.db.execute("INSERT OR REPLACE INTO meta VALUES ('engine', ?)", (engines[lang].name,))
                lib.db.commit()
        return engines[lang]

    names = lib.names()
    greek_engine = "odycy" if args.engine == "odycy" else None
    made = os.path.join(paths.latin_venv(), "Scripts", "python.exe")
    latincy = args.latincy or (made if args.engine != "lookup" and os.path.exists(made) else None)

    def done_already(urn: str) -> bool:
        row = lib.db.execute("SELECT engine FROM works WHERE urn=?", (urn,)).fetchone()
        if row is None:
            return False
        if lang_of_urn(urn) == "la":
            return not args.latincy or row[0] == "latincy"
        return greek_engine is None or row[0] == greek_engine
    jobs = []
    urns = (STARTER if args.starter else []) + (LATIN_STARTER if args.starter_latin else []) + args.works
    if args.works_file:
        with open(args.works_file, encoding="utf-8") as f:
            urns += [line.strip() for line in f if line.strip().startswith("urn:")]
    catalog = load_catalog(lib)
    for urn in urns:
        jobs.append(("github", urn))
    items = from_repo(args.repo) if args.repo else []

    def process(urn, meta, edition, source, xml):
        t0 = time.time()
        lang = lang_of_urn(urn)
        marks: dict[int, list[tuple[int, str]]] = {}
        passages = parse_tei(xml, lang=lang, sections=marks)
        if not passages:
            log(f"  {urn}: no {'Latin' if lang == 'la' else 'Greek'} text found, skipped")
            return
        engine = engine_for(lang)
        meta = dict(meta)
        words = word_re(lang)
        if lang == "la":
            known, ready, lang_core = engine.known, True, latin_core
            meta["title"] = meta.get("title") or tei_title(xml)
            meta["title_grc"] = meta.get("title_grc") or meta["title"]
            meta["author_grc"] = meta.get("author_grc") or LATIN_AUTHORS.get(group_of(urn), ("", ""))[1]
            toks = lemmatize_passages(engine, passages)
        else:
            known, ready, lang_core = resolver.words.known, resolver.available, core
            meta["author_grc"] = names.get(group_of(urn), "")
            meta["title_grc"] = KNOWN_TITLES.get(urn) or meta.get("title_grc") or tei_greek_title(xml)
            toks = lemmatize_passages(engine, passages, resolver)
        if lang_core:
            meta["grade_info"] = grade.dump(grade_work(passages, toks, lang_core, lang)) or "{}"
        n = lib.save_work(urn, meta, edition, source, passages, toks, engine.name, marks)
        unrec = sum(1 for (_, kind, _), pt in zip(passages, toks) if kind not in ("sp", "h")
                    for t in pt if words.fullmatch(t[2]) and t[4] not in ("PROPN", "PUNCT", "SYM")
                    and (t[4] == "X" or not known(t[3])))
        note = f", {unrec:,} not in the dictionaries" if ready else ""
        log(f"  {meta['author']}, {meta['title']}: {n:,} words{note}, {len(passages):,} passages "
            f"({time.time() - t0:.0f}s)")

    for n, (_, urn) in enumerate(jobs, 1):
        if args.skip_existing and done_already(urn):
            continue
        try:
            log(f"[{n}/{len(jobs)}] Fetching {urn}…")
            meta, edition, source, xml = from_github(urn, catalog)
            process(urn, meta, edition, source, xml)
        except sqlite3.Error as e:
            cant_save(lib, urn, e)
        except Exception as e:  # noqa: BLE001
            log(f"  {urn}: failed: {e}")
    for urn, meta, edition, source, xml in items:
        if args.skip_existing and done_already(urn):
            continue
        try:
            process(urn, meta, edition, source, xml)
        except sqlite3.Error as e:
            cant_save(lib, urn, e)
        except Exception as e:  # noqa: BLE001
            log(f"  {urn}: failed: {e}")
    for engine in engines.values():
        if hasattr(engine, "close"):
            engine.close()
    log("Done.")


def cant_save(lib: "Library", urn: str, e: Exception):
    """The library database can't be written (busy for half a minute, or damaged):
    every text after this one would be lost the same way, so stop and say so."""
    try:
        lib.db.rollback()
    except sqlite3.Error:
        pass
    raise SystemExit(f"Stopped: {urn} couldn't be saved to the library ({e}). "
                     "The texts before it are saved; import the rest again.")


if __name__ == "__main__":
    main()
