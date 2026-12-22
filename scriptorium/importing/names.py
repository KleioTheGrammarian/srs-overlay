"""Authors and titles: from the repositories' catalogue files, the texts' headers and Wikidata, in Greek and Latin too."""
from __future__ import annotations

import json
import re
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from typing import TYPE_CHECKING

from scriptorium.importing.download import fetch, log
from scriptorium.lang.greek import ACCENTS, BREVE, GREEK_LETTER, MACRON, nfc
from scriptorium.lang.languages import LANGUAGES, bare
from scriptorium.lang.lemmafix import Headwords, Morph
from scriptorium.texts.library import group_of

if TYPE_CHECKING:
    from scriptorium.importing.writer import LibraryWriter


CTS = "{http://chs.harvard.edu/xmlns/cts}"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
AUTHOR_QUERY = """
SELECT ?tlg ?grc ?el ?en WHERE {
  ?a wdt:P3576 ?tlg .
  OPTIONAL { ?a rdfs:label ?grc FILTER(LANG(?grc) = "grc") }
  OPTIONAL { ?a rdfs:label ?el FILTER(LANG(?el) = "el") }
  OPTIONAL { ?a rdfs:label ?en FILTER(LANG(?en) = "en") }
}"""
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


def work_metadata(cts_work: bytes, cts_group: bytes | None, lang: str = "grc") -> dict:
    """What a work's __cts__.xml files say about it: its title, author, Greek or Latin title, and the urns of
    its editions in its own language."""
    w = ET.fromstring(cts_work)
    title = next((t.text for t in w.findall(f"{CTS}title")
                  if t.get(XML_LANG) == "eng" and t.text), None) or \
        next((t.text for t in w.findall(f"{CTS}title") if t.text), "")
    editions = [e for e in w.findall(f"{CTS}edition") if e.get(XML_LANG, w.get(XML_LANG)) == LANGUAGES[lang].file_code]
    return METADATA[lang](w, cts_group, title, editions)


def greek_metadata(w, cts_group: bytes | None, title: str, editions) -> dict:
    """A Greek work: the English title and author, and a Greek title, its own or else the label of a Greek edition
    (Ἀνάβασις). Its author's Greek name comes from elsewhere (ensure_names)."""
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


METADATA = {"grc": greek_metadata, "la": latin_metadata}


def tidy_latin(t: str | None) -> str:
    """A Latin title with single spaces, a capital, and no full stop at the end."""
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


def ensure_names(lib: "LibraryWriter", words: Headwords, morph: Morph, force: bool = False):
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
