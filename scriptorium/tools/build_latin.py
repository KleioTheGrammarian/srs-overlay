"""Build latin.db: the Latin dictionaries, word forms and core vocabulary.

    python -m scriptorium.tools.build_latin            download if needed (about 100 MB, once), then build

Sources, kept in the data folder's sources/latin folder (see paths.py):

  lat.ls.perseus-eng2.xml   Lewis & Short, A Latin Dictionary (1879), the
                            full entries. Perseus Digital Library, CC BY-SA 4.0.
  lewis.xml                 Charlton T. Lewis, An Elementary Latin Dictionary
                            (1890): the Latin Middle Liddell. Perseus, CC BY-SA 4.0.
  DICTLINE.GEN, INFLECTS.LAT
                            William Whitaker's Words: stems and endings, used
                            to work out which headword a form belongs to, and
                            for short meanings. Free for any use, by the author's own grant
                            (mk270/whitakers-words).
  dcc_core.html             The Dickinson College Commentaries Latin core
                            vocabulary: the ~1,000 commonest words, with short
                            definitions. Levels are measured against it. CC BY-SA.
  la_latincy_lookups.whl    LatinCy's table of 1.5 million forms and their
                            headwords (Wiktionary and the treebanks), for forms
                            it is sure of. Patrick Burns; code MIT, its data from
                            Wiktionary (CC BY-SA) and the Universal Dependencies
                            treebanks (CC BY-NC-SA, non-commercial).

Who made what, and the licenses: credits.py (CREDITS.md).

Everything goes in one file, latin.db, next to lexicon.db (the Greek
dictionaries are not touched). Entry ids start at 10,000,000 so they never
clash with the Greek ones.
"""
from __future__ import annotations

import html.entities
import io
import json
import os
import re
import sqlite3
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
import zlib

from scriptorium import paths
from scriptorium.importing.download import fetch_to, log
from scriptorium.lang import latin, latin_morph
from scriptorium.lang.latin import bare, match_key, nfc
from scriptorium.texts.dictionaries import LATIN_ID_BASE, lewis_greek
from scriptorium.tools.build_lexicon import SCHEMA, Runs, clean_gloss, gather_gloss
from scriptorium.upstream import raw

LEXICA = raw("PerseusDL/lexica", "CTS_XML_TEI/perseus/pdllex/lat")
SOURCES = {
    "lat.ls.perseus-eng2.xml": f"{LEXICA}/ls/lat.ls.perseus-eng2.xml",
    "lewis.xml": f"{LEXICA}/viaf2845558/viaf001/viaf2845558.viaf001.xml",
    "DICTLINE.GEN": raw("mk270/whitakers-words", "DICTLINE.GEN"),
    "INFLECTS.LAT": raw("mk270/whitakers-words", "INFLECTS.LAT"),
    "dcc_core.html": "https://dcc.dickinson.edu/latin-core-list1",
}
LOOKUPS_PYPI = "https://pypi.org/pypi/la-latincy-lookups/1.0.0/json"
LOOKUPS_SHA256 = "629c84d7664be8fecdeeeb9bb39d41a752f7aee6a200fc6243d63c7511850d48"
LOOKUPS_FILE = "la_latincy_lookups.whl"
EXTRA_SCHEMA = """
CREATE TABLE IF NOT EXISTS core (key TEXT PRIMARY KEY, head TEXT NOT NULL, rank INTEGER, gloss TEXT,
                                 pos TEXT, card TEXT);
CREATE TABLE IF NOT EXISTS lookup (form_key TEXT PRIMARY KEY, lemma TEXT NOT NULL);
"""
# italic labels in Lewis & Short that aren't translations ('gen. plur.', 'Lit.')
LABEL = re.compile(r"^\(?(?:gen|dat|acc|abl|nom|voc|loc|plur|sing|perf|pres|fut|imperf|imper|part|inf|"
                   r"indic|subj|pass|act|dep|lit|trop|fig|poet|post|ante|class|esp|absol|adv|adj|comp|sup|"
                   r"subst|neutr|masc|fem|transf|meton|prop|impers|freq|dim|v|cf|sc|i|e|al|id|ib|ibid|"
                   r"constr|syn|act|mid|pron|interj|prep|conj|numer|ord|in gen|in partic|in a good|"
                   r"in a bad|in late|late|old|rare|rel|absol)\b[.\s,]", re.I)
NON_ENGLISH = re.compile(r"[āēīōūăĕĭŏŭȳ]")
NOT_GLOSS = {"cum", "init", "imp", "partt", "interrog", "indef", "relat", "absol", "fin", "med", "sq", "dub",
             "trop", "lit", "fig", "poet", "prose", "class", "act", "pass", "neutr", "plur", "sing"}


def fetch_all(src: str):
    """Download every source that isn't in this folder yet. LatinCy's table of forms is the one that can be
    done without."""
    sizes = {"lat.ls.perseus-eng2.xml": "Lewis & Short (77 MB)", "lewis.xml": "Lewis's Elementary Latin "
             "Dictionary (15 MB)", "DICTLINE.GEN": "Whitaker's Words (6 MB)", "INFLECTS.LAT": "Whitaker's endings",
             "dcc_core.html": "the Dickinson College core vocabulary"}
    for name, url in SOURCES.items():
        fetch_to(url, os.path.join(src, name), sizes[name])
    path = os.path.join(src, LOOKUPS_FILE)
    if not os.path.exists(path):
        try:
            with urllib.request.urlopen(urllib.request.Request(
                    LOOKUPS_PYPI, headers={"User-Agent": "scriptorium/1.0"}), timeout=60) as r:
                info = json.load(r)
            url = next(u["url"] for u in info["urls"] if u["filename"].endswith(".whl"))
            fetch_to(url, path, "LatinCy's table of word forms (3 MB)", LOOKUPS_SHA256)
        except Exception as e:  # noqa: BLE001
            log(f"LatinCy's table of forms isn't available ({e}); Whitaker's Words is used alone")


# ---------------------------------------------------------------- XML helpers

def load_xml(path: str) -> io.BytesIO:
    """The file without its DOCTYPE, with HTML-style entities (&amacr;) turned
    into the characters, so the standard parser can read it."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    text = re.sub(r"<!DOCTYPE[^\[>]*(\[.*?\])?\s*>", "", text, count=1, flags=re.S)
    keep = {"amp", "lt", "gt", "quot", "apos"}

    def ent(m):
        name = m.group(1)
        if name in keep:
            return m.group(0)
        return "ȳ" if name == "ymacr" else html.entities.html5.get(name + ";", "")      # (HTML has no &ymacr;)
    text = re.sub(r"&([A-Za-z][A-Za-z0-9]*);", ent, text)
    return io.BytesIO(text.encode("utf-8"))


def clean_head(head: str) -> str:
    """A headword without what isn't part of it: L&S's '^' marks and its Cyrillic
    ў for y̆, Lewis's variant spellings ('attingō (adt-)' → attingō), brackets
    around a whole head ('(abcīdō)') and second forms ('aberam, abesse')."""
    h = nfc(head.replace("^", "").replace("ў", "y̆").replace("Ў", "Y̆")).strip()
    m = re.fullmatch(r"\(([^()]+)\)?", h)
    if m:
        h = m.group(1)
    h = re.sub(r"\s*\([^()]*\)?\s*$", "", h) or h
    if "," in h:
        h = h.split(",")[0].strip() or h
    return h.strip() or head


def head_key(head: str) -> str:
    """Key of a dictionary headword: 'ex-cornis' and 'excornis' alike, '-que' as 'que'."""
    return match_key(re.sub(r"(?<=\w)-(?=\w)", "", head).strip("-"))


def plain_head(head: str) -> str:
    """A headword as the reader shows it: no breves, no hyphens (in-nocuus → innocuus)."""
    return latin_morph.plain_head(head)


def tidy(runs: list[list[str]]) -> list[list[str]]:
    """One space between runs, not several."""
    out = []
    for text, style in runs:
        text = re.sub(r"\s+", " ", text)
        if out and out[-1][0].endswith(" ") and text.startswith(" "):
            text = text[1:]
        if text:
            out.append([text, style])
    if out:
        out[0][0] = out[0][0].lstrip()
    return out


def local(tag) -> str:
    """An XML tag without its namespace."""
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def text_of(el) -> str:
    """All the text in an element, with single spaces."""
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip()


# ---------------------------------------------------------------- Lewis & Short

def ls_runs(entry) -> list[list[str]]:
    """A Lewis & Short entry as [text, style] runs, for dictionaries.Dictionaries.runs(). The styles are those
    of lsj_runs(), and la for Latin."""
    r = Runs()

    def walk(el, style):
        tag = local(el.tag)
        st = style
        lang = el.get("lang")
        if tag == "orth":
            st = "h"
        elif tag in ("itype", "gen", "pos", "case", "number", "mood") and style in ("", "f"):
            st = "f"
        elif tag in ("bibl", "author", "usg", "lbl"):
            st = "b"
        elif tag in ("tr", "trans") or (tag == "hi" and el.get("rend") == "ital" and style not in ("la", "b")):
            st = "tr"
        elif lang == "greek":
            st = "g"
        elif lang == "la" and tag in ("quote", "foreign"):
            st = "la"
        if tag == "sense":
            r.sense(int(el.get("level") or 1), el.get("n") or "")
        if tag not in ("cb", "pb"):
            r.add(el.text or "", st)
        for ch in el:
            walk(ch, st)
            r.add(ch.tail or "", st)

    walk(entry, "")
    return tidy(r.done())


def ls_gloss(entry) -> str:
    """The English of the first senses: italics and translations, not labels,
    quotations or etymology."""
    items: list[str] = []

    def walk(el, in_sense):
        for ch in el:
            tag = local(ch.tag)
            if tag in ("cit", "quote", "bibl", "etym", "foreign", "usg"):
                continue
            if in_sense and (tag in ("tr", "trans") or (tag == "hi" and ch.get("rend") == "ital")):
                t = clean_gloss(text_of(ch))
                if (len(t) >= 3 and not LABEL.match(t + " ") and not NON_ENGLISH.search(t)
                        and not t[:1].isdigit() and t.lower() not in NOT_GLOSS):
                    items.append(t)
                continue
            walk(ch, in_sense or tag == "sense")
            if len(items) >= 6:
                return

    walk(entry, False)
    return gather_gloss(items)


def ls_forms(entry) -> str | None:
    """'ūtis|f.' for virtus: the endings and gender before the first sense."""
    itypes, gen = [], ""
    for ch in entry:
        tag = local(ch.tag)
        if tag == "sense":
            break
        t = text_of(ch).strip(" ,;.")
        if tag == "itype" and t and len(itypes) < 4:
            itypes.append(t)
        elif tag == "gen" and t and not gen:
            gen = t
    return f"{', '.join(itypes)}|{gen}" if itypes or gen else None


def ls_rows(path):
    """Every entry of Lewis & Short, as a row for the entries table: (dictionary, headword, homograph number,
    forms, gloss, runs)."""
    for _, el in ET.iterparse(load_xml(path), events=("end",)):
        if local(el.tag) != "entryFree":
            continue
        key = el.get("key") or ""
        hm = re.search(r"(\d+)$", key)
        orth = el.find("orth")
        head = text_of(orth) if orth is not None else re.sub(r"\d+$", "", key)
        head = nfc(head.strip(" ,.")) or re.sub(r"\d+$", "", key)
        yield ("ls", head, int(hm.group(1)) if hm else None, ls_forms(el), ls_gloss(el)[:300], ls_runs(el))
        el.clear()


# ---------------------------------------------------------------- Lewis, Elementary

def lewis_runs(entry) -> list[list[str]]:
    """A Lewis entry as [text, style] runs, in the same styles as ls_runs()."""
    r = Runs()

    def walk(el, style):
        tag = local(el.tag)
        st = style
        if tag == "orth":
            st = "h"
        elif tag in ("itype", "gen", "pos", "emph") and style in ("", "f"):
            st = "f"
        elif tag == "gramGrp":
            st = "f"
        elif tag in ("tr", "trans"):
            st = "tr"
        elif tag == "usg":
            st = "b"
        elif el.get("lang") == "la" and tag == "foreign":
            st = "la"
        elif el.get("lang") == "greek":
            st = "g"
        if tag == "sense" and int(el.get("level") or 0) > 0:
            r.add("\n" + "    " * max(0, int(el.get("level")) - 1), "n")
        if tag == "etym":
            r.add(" [", "")
        r.add(lewis_greek(el.text or "") if st == "g" else el.text or "", st)
        for ch in el:
            walk(ch, st)
            r.add(ch.tail or "", st)
        if tag == "etym":
            r.add("]", "")
        if tag == "form":
            r.add(" ", "")

    walk(entry, "")
    return tidy(r.done())


def lewis_gloss(entry) -> str:
    """The translations that open each sense (or each part after a dash), not
    those of the example phrases that follow them."""
    items = []
    for sense in (x for x in entry.iter() if local(x.tag) == "sense"):
        fresh = True
        for ch in sense:
            tag = local(ch.tag)
            if tag in ("trans", "tr"):
                t = clean_gloss(text_of(ch))
                if fresh and len(t) >= 2 and not NON_ENGLISH.search(t):
                    items.append(t)
            elif tag == "foreign":
                fresh = False
            if "—" in (ch.tail or ""):
                fresh = True
    return gather_gloss(items)


def lewis_rows(path):
    """Every entry of Lewis, as a row for the entries table, in the same order as ls_rows()."""
    for _, el in ET.iterparse(load_xml(path), events=("end",)):
        if local(el.tag) != "entry":
            continue
        key = el.get("key") or ""
        hm = re.search(r"(\d+)$", key)
        orth = next((o for o in el.iter() if local(o.tag) == "orth"), None)
        head = nfc(text_of(orth).strip(" ,.")) if orth is not None else ""
        if not head or len(head.split()) > 2:
            head = re.sub(r"\d+$", "", key)
        itype = " ".join(text_of(t) for t in el.iter() if local(t.tag) == "itype").strip(" ,")
        gen = next((text_of(t) for t in el.iter() if local(t.tag) == "gen"), "")
        forms = f"{itype}|{gen}" if itype or gen else None
        yield ("lewis", head, int(hm.group(1)) if hm else None, forms, lewis_gloss(el)[:300], lewis_runs(el))
        el.clear()


# ---------------------------------------------------------------- the core list

def core_rows(path: str) -> list[dict]:
    """The Dickinson College core vocabulary from its web page: each word's headword, card front, meaning,
    part of speech, rank, and the spellings it goes by."""
    with open(path, encoding="utf-8") as f:
        s = f.read()
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", s, re.S):
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
                 for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(cells) < 5 or not cells[4].isdigit():
            continue
        head, gloss, pos, _, rank = cells[:5]
        words = head.split()
        if not words:
            continue
        # a card front: 'superō, -āre', 'cōnsequor, -sequī, -secūtus sum', 'volucris, -is, f./m.'
        parts = []
        for w in words:
            if w == "sum" and parts:
                parts[-1] += " sum"
            else:
                parts.append(w)
        variants = [w for w in words if not w.startswith("-") and not re.match(r"^[mfn]\.", w)]
        out.append({"head": latin.MISPRINTS.get(words[0], words[0]), "card": latin.tidy_card(", ".join(parts)),
                    "gloss": gloss, "pos": pos, "rank": int(rank),
                    "variants": variants if pos in ("Preposition", "Conjunction", "Adverb") else [words[0]]})
    return out


# ---------------------------------------------------------------- build

def strip_breves(s: str) -> str:
    """The word without its short marks; see latin_morph.strip_breves()."""
    return latin_morph.strip_breves(s)


def short_meaning(m: str) -> str:
    """Whitaker's 'love, like; fall in love with; be fond of; have a tendency to;'
    → 'love, like; fall in love with; be fond of'."""
    m = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", m).strip(" ;,")
    out = ""
    for part in [p.strip() for p in m.split(";") if p.strip()]:
        if out and len(out) + len(part) > 70:
            break
        out = f"{out}; {part}" if out else part
    return out


def build(src: str, db_path: str):
    """Build latin.db from the sources in this folder. It's written to a file beside it first, so one that
    goes wrong leaves the old one whole."""
    t0 = time.time()
    tmp = db_path + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    db = sqlite3.connect(tmp)
    db.executescript(SCHEMA)
    db.executescript(EXTRA_SCHEMA)
    next_id = LATIN_ID_BASE
    counts = {}
    heads: dict[str, str] = {}                  # key -> headword as Lewis spells it (amō)
    for d, name, rows in (("lewis", "lewis.xml", lewis_rows), ("ls", "lat.ls.perseus-eng2.xml", ls_rows)):
        log(f"Reading {'Lewis' if d == 'lewis' else 'Lewis & Short'}…")
        batch = []
        for dd, head, hom, forms, gloss, runs in rows(os.path.join(src, name)):
            head = clean_head(head)
            batch.append((next_id, dd, head, hom, head_key(head), head_key(head), forms, gloss,
                          zlib.compress(json.dumps(runs, ensure_ascii=False).encode("utf-8"), 6)))
            next_id += 1
            h, k = plain_head(head), head_key(head)
            if k not in heads or (heads[k][:1].isupper() and not h[:1].isupper()):
                heads[k] = h
        db.executemany("INSERT INTO entries (id, dict, head, hom, key, bare, forms, gloss, runs) "
                       "VALUES (?,?,?,?,?,?,?,?,?)", batch)
        db.commit()
        counts[d] = len(batch)
        log(f"  {d}: {len(batch):,} entries")

    dict_keys = set(heads)
    core = core_rows(os.path.join(src, "dcc_core.html"))
    core_keys = {match_key(v) for c in core for v in c["variants"]}
    for c in core:                               # the core list's spelling first (furor, not fūror)
        heads[match_key(c["head"])] = c["head"]
    log("Reading Whitaker's Words…")
    entries = latin_morph.build_tables(db, os.path.join(src, "DICTLINE.GEN"), os.path.join(src, "INFLECTS.LAT"),
                                       dict_keys, log, core_keys)
    short = []
    for e in sorted(entries, key=lambda e: e.freq):
        if e.meaning.startswith("|") or e.freq > 5:
            continue
        g = short_meaning(e.meaning)
        if g:
            k = match_key(e.lemma)
            short.append((heads.get(k, e.lemma), k, bare(e.lemma), g, "Whitaker", 10 + e.freq))

    core_rec = {}
    for c in core:
        for v in c["variants"]:
            k = match_key(v)
            core_rec.setdefault(k, (k, c["head"], c["rank"], c["gloss"], c["pos"], c["card"]))
        short.append((c["head"], match_key(c["head"]), bare(c["head"]), c["gloss"], "DCC", 0))
    db.executemany("INSERT OR REPLACE INTO core VALUES (?,?,?,?,?,?)", list(core_rec.values()))
    log(f"  core vocabulary: {len(core):,} words")
    for d in ("lewis", "ls"):
        for head, key, b, gloss in db.execute("SELECT head, key, bare, gloss FROM entries WHERE dict=? AND "
                                              "gloss != '' AND gloss NOT LIKE 'see %'", (d,)).fetchall():
            short.append((plain_head(head), key, b, gloss, "Lewis" if d == "lewis" else "L&S",
                          20 if d == "lewis" else 30))
    db.executemany("INSERT INTO shortdefs (head, key, bare, gloss, src, rank) VALUES (?,?,?,?,?,?)", short)
    counts["short"] = len(short)
    log(f"  short definitions: {len(short):,}")

    lk = os.path.join(src, LOOKUPS_FILE)
    if os.path.exists(lk):
        log("Reading LatinCy's table of forms…")
        with zipfile.ZipFile(lk) as z:
            name = next(n for n in z.namelist() if n.endswith("lemma_lookup.json"))
            table = json.loads(z.read(name))
        rows: dict[str, str] = {}
        for form, lemma in sorted(table.items(), key=lambda kv: kv[0] != kv[0].lower()):
            rows.setdefault(match_key(form), lemma)       # lower-case spellings first
        db.executemany("INSERT INTO lookup VALUES (?, ?)", rows.items())
        counts["lookup"] = len(rows)
        log(f"  forms: {len(rows):,}")
    db.executemany("INSERT INTO meta VALUES (?,?)", [
        ("version", "1"), ("built", str(int(time.time()))), ("counts", json.dumps(counts)), ("lang", "la")])
    db.commit()
    db.execute("VACUUM")
    db.close()
    os.replace(tmp, db_path)
    log(f"Done in {time.time() - t0:.0f}s -> {db_path}")


def main():
    """Download what's missing, then build latin.db."""
    data = paths.data_dir()
    src = os.path.join(paths.sources_dir(), "latin")
    fetch_all(src)
    build(src, os.path.join(data, "latin.db"))


if __name__ == "__main__":
    main()
