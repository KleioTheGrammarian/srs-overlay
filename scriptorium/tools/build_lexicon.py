"""Build lexicon.db: the dictionaries the reader looks words up in.

    python -m scriptorium.tools.build_lexicon            download if needed, then build

Three sources, all kept in the data folder's sources folder (see paths.py):

  lsj/   Liddell-Scott-Jones, 27 XML files (~270 MB, Beta Code), the full
         unabridged entries. Perseus Digital Library, CC BY-SA.
  ml/    Middle Liddell (Intermediate Greek-English Lexicon), 24 files
         (~24 MB, Unicode). Perseus (CC BY-SA); this Unicode edition by
         Helma Dik (Logeion) states no license and asks that both Tufts and
         she be credited.
  grc-mjm-defs.dat
         Short definitions (Wilfred Major's core list, then Logeion and
         Middle Liddell) from the Alpheios project, used for card glosses.
         No license stated.

Who made what, and the licenses: credits.py (CREDITS.md).

Each dictionary entry is stored as styled text runs; every headword also
gets a one-line gloss for flashcards and hover text.
"""
from __future__ import annotations

import html
import json
import os
import re
import sqlite3
import time
import xml.etree.ElementTree as ET
import zlib

from scriptorium import paths
from scriptorium.importing.download import fetch_to
from scriptorium.lang.greek import beta_to_unicode, nfc
from scriptorium.lang.languages import bare, match_key

LSJ_BASE = "https://raw.githubusercontent.com/PerseusDL/lexica/master/CTS_XML_TEI/perseus/pdllex/grc/lsj"
LSJ_FILES = [f"grc.lsj.perseus-eng{i}.xml" for i in range(1, 28)]
ML_BASE = "https://raw.githubusercontent.com/helmadik/MiddleLiddell/main"
ML_FILES = [f"middleLiddell{i:02d}.xml" for i in range(2, 26)]
SHORT_URL = "https://raw.githubusercontent.com/alpheios-project/mjm/master/dat/grc-mjm-defs.dat"
SHORT_FILE = "grc-mjm-defs.dat"
SHORT_RANK = {"Major": 0, "ML,Logeion": 1, "Logeion": 2, "ML": 3, "LSJ": 4}

SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY, dict TEXT NOT NULL, head TEXT NOT NULL, hom INTEGER,
    key TEXT NOT NULL, bare TEXT NOT NULL, forms TEXT, gloss TEXT, runs BLOB NOT NULL);
CREATE INDEX IF NOT EXISTS entries_key ON entries(key);
CREATE INDEX IF NOT EXISTS entries_bare ON entries(bare);
CREATE TABLE IF NOT EXISTS shortdefs (
    head TEXT NOT NULL, key TEXT NOT NULL, bare TEXT NOT NULL, gloss TEXT NOT NULL,
    src TEXT, rank INTEGER);
CREATE INDEX IF NOT EXISTS shortdefs_key ON shortdefs(key);
CREATE INDEX IF NOT EXISTS shortdefs_bare ON shortdefs(bare);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""

# Abbreviations LSJ and Middle Liddell put before cognates from other languages.
COGNATE_MARK = re.compile(
    r"(?:Lat|Skt|Sanskr|Goth|Lith|Slav|O\.?\s?H\.?\s?G|O\.?E|A\.?S|Germ|Engl|Ir|Arm|Avest|Umbr|Osc|"
    r"Icel|Lett|cogn|cf|Zend|Gael|Welsh|Russ|Pruss|Hitt|Toch)\.?[\s,(]*$", re.I)
NON_ENGLISH = re.compile(r"[āēīōūăĕĭŏŭṛṇṅñśṣṭḍḥṃ´`ášèéíóúžč]")


def local(tag) -> str:
    """An XML tag without its namespace."""
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


class Runs:
    """Collects [text, style] runs. Styles: h headword, g Greek, tr
    translation, b reference, n sense label, f forms, '' plain."""

    def __init__(self):
        self.out: list[list[str]] = []

    def add(self, text, style):
        """Add text in a style, joined to the run before if that has the same one. Any run of spaces or line
        breaks becomes one space."""
        if not text:
            return
        text = re.sub(r"\s+", " ", text)
        if self.out and self.out[-1][1] == style:
            self.out[-1][0] += text
        else:
            self.out.append([text, style])

    def sense(self, level, n):
        """Start a sense of the word on a new line, set in by its level, with its number if it has one."""
        label = f"{n}. " if n and n not in ("0", "0-0") else ""
        self.add("\n" + "    " * max(0, level - 1) + label, "n")

    def done(self):
        """The runs collected, without empty ones, and without spaces at the start of a line."""
        out = self.out
        for i in range(1, len(out)):
            if out[i - 1][1] == "n":
                out[i][0] = out[i][0].lstrip(" ")
        if out:
            out[0][0] = out[0][0].lstrip()
        return [r for r in out if r[0]]


def preceded_by_cognate(before: str) -> bool:
    """Whether what comes just before a translation marks it as a cognate's, not the word's own meaning."""
    return bool(COGNATE_MARK.search(before[-24:]))


def clean_gloss(t: str) -> str:
    """A translation tidied for a gloss: no stops or commas round it, no empty or unmatched brackets."""
    t = re.sub(r"\s+", " ", t).strip(" ,.;:")
    t = re.sub(r"\(\s*\)", "", t).strip()
    if t.count("(") != t.count(")"):
        t = t.replace("(", "").replace(")", "")
    return t


def gather_gloss(items: list[str], limit=5, chars=80) -> str:
    """One line of meanings from an entry's translations, each once ('to say' and 'say' are the same), until
    there are `limit` of them or about `chars` letters."""
    out: list[str] = []
    seen: set[str] = set()
    for t in items:
        for part in [p.strip() for p in re.split(r"[;,]", t) if p.strip()]:
            k = re.sub(r"^(?:to|a|an|the)\s+", "", part.lower())
            if k in seen or len(k) < 2:
                continue
            seen.add(k)
            out.append(part)
        if len(out) >= limit or sum(len(x) + 2 for x in out) >= chars:
            break
    return ", ".join(out[:limit])


# ---- LSJ -----------------------------------------------------------------

def lsj_runs(entry) -> list[list[str]]:
    """An LSJ entry as [text, style] runs, out of Beta Code, for dictionaries.Dictionaries.runs(). Styles: h
    the headword, tr a translation, b a citation, g Greek, n the number of a sense."""
    r = Runs()

    def walk(el, greek, style):
        tag = local(el.tag)
        g = greek or el.get("lang") == "greek"
        st = style
        if tag == "orth":
            st = "h"
        elif tag == "tr":
            st = "tr"
        elif tag == "bibl":
            st = "b"
        elif g and st not in ("h", "b"):
            st = "g"
        if tag == "sense":
            r.sense(int(el.get("level") or 1), el.get("n") or "")
        text = el.text or ""
        r.add(beta_to_unicode(text) if g else text, st)
        for ch in el:
            walk(ch, g, st)
            tail = ch.tail or ""
            r.add(beta_to_unicode(tail) if g else tail, st)

    walk(entry, False, "")
    return r.done()


def lsj_gloss(entry) -> str:
    """Translations inside senses, skipping cognates from other languages.

    An etymology ('(Cf. Lat. luo, solvo …):—') runs from the first cognate
    marker to LSJ's ':—'; everything tagged as a translation in it is skipped."""
    items: list[str] = []
    state = {"etym": False}

    def walk(el, in_sense, before):
        for ch in el:
            tag = local(ch.tag)
            if "—" in before or tag == "sense":
                state["etym"] = False
            if tag == "tr" and in_sense:
                if preceded_by_cognate(before):
                    state["etym"] = True
                t = clean_gloss("".join(ch.itertext()))
                if (len(t) >= 2 and not NON_ENGLISH.search(t) and not state["etym"]
                        and not t.endswith("-")):
                    items.append(t)
            elif tag not in ("etym", "bibl", "cit", "quote"):
                walk(ch, in_sense or tag == "sense", before + (ch.text or ""))
            before = (ch.tail or "")[-40:]

    walk(entry, False, "")
    return gather_gloss(items)


def lsj_forms(entry) -> str | None:
    """Endings and gender given before the first sense: 'οῦ|ὁ' for ἀγρός,
    'ή, όν|' for ἀγαθός. Format: itypes|article."""
    itypes, gen = [], ""
    for ch in entry:
        tag = local(ch.tag)
        if tag == "sense":
            break
        text = beta_to_unicode("".join(ch.itertext())).strip(" ,;.")
        if tag == "itype" and text and len(itypes) < 2:
            itypes.append(text)
        elif tag == "gen" and text and not gen:
            gen = text
    return f"{', '.join(itypes)}|{gen}" if itypes or gen else None


def lsj_rows(path):
    """Every entry in one of LSJ's files, as a row for the entries table: (dictionary, headword, homograph
    number, forms, gloss, runs). An entry that only points to another gets "see …" as its gloss."""
    for _, el in ET.iterparse(path, events=("end",)):
        if local(el.tag) != "entryFree":
            continue
        key_beta = el.get("key") or ""
        hm = re.search(r"(\d+)$", key_beta)
        head = beta_to_unicode(re.sub(r"\d+$", "", key_beta))
        gloss = lsj_gloss(el)
        if not gloss:
            xr = [beta_to_unicode("".join(r.itertext())).strip() for r in el.iter() if local(r.tag) == "ref"]
            xr = [x for x in xr if x]
            if xr:
                gloss = "see " + ", ".join(dict.fromkeys(xr))
        yield ("lsj", head, int(hm.group(1)) if hm else None, lsj_forms(el), gloss[:300], lsj_runs(el))
        el.clear()


# ---- Middle Liddell ------------------------------------------------------

def ml_runs(entry) -> list[list[str]]:
    """A Middle Liddell entry as [text, style] runs, in the same styles as lsj_runs(), and f for the
    headword's forms."""
    r = Runs()

    def walk(el, style):
        tag = local(el.tag)
        st = style
        if tag == "head":
            st = "h"
        elif tag == "note":
            st = "f"
        elif tag == "trans":
            st = "tr"
        elif tag == "usg":
            st = "b"
        elif el.get("lang") == "grc" and st not in ("h", "b", "f"):
            st = "g"
        if tag == "sense":
            lvl = int(el.get("level") or 0)
            if lvl or (el.get("n") or "0") != "0":
                r.sense(max(lvl, 1), el.get("n") or "")
            else:
                r.add(" ", "")
        if tag == "etym":
            r.add(" [", "")
        r.add(el.text or "", st)
        for ch in el:
            walk(ch, st)
            r.add(ch.tail or "", st)
        if tag == "etym":
            r.add("] ", "")
        if tag == "head":
            r.add(" ", "")

    walk(entry, "")
    return r.done()


def ml_gloss(entry) -> str:
    """The first translation of each sense, when the sense opens with it."""
    items: list[str] = []
    for s in entry.iter("sense"):
        before = s.text or ""
        for ch in s:
            if local(ch.tag) == "trans":
                if len(before.strip()) <= 30 and not preceded_by_cognate(before):
                    t = clean_gloss("".join(ch.itertext()))
                    if len(t) >= 2 and not NON_ENGLISH.search(t):
                        items.append(t)
                break
            before += "".join(ch.itertext()) + (ch.tail or "")
    return gather_gloss(items)


def ml_rows(path):
    """Every entry in one of Middle Liddell's files, as a row for the entries table, in the same order as
    lsj_rows()."""
    for _, el in ET.iterparse(path, events=("end",)):
        if local(el.tag) != "div1":
            continue
        head = nfc((el.findtext("head") or "").strip())
        key_beta = el.get("key") or ""
        hm = re.search(r"(\d+)$", key_beta)
        if not head:
            head = beta_to_unicode(re.sub(r"\d+$", "", key_beta))
        forms = re.sub(r"\s+", " ", el.findtext("note") or "").strip(" ,;") or None
        yield ("ml", head, int(hm.group(1)) if hm else None, forms, ml_gloss(el)[:300], ml_runs(el))
        el.clear()


# ---- short definitions ---------------------------------------------------

def short_rows(path):
    """The short definitions, as rows for the shortdefs table. Names that have no meaning given are left out."""
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("|")
            if len(parts) != 3:
                continue
            head, gloss, src = parts
            gloss = html.unescape(re.sub(r"<[^>]+>", "", gloss))
            gloss = re.sub(r"\s+", " ", gloss).strip(" ,;")
            head = nfc(head.strip())
            if head and re.search(r"[A-Za-z]", gloss):       # '@' marks a name with no gloss
                yield head, match_key(head), bare(head), gloss, src, SHORT_RANK.get(src, 9)


# ---- build ---------------------------------------------------------------

def insert(db, rows):
    """Put rows from lsj_rows() or ml_rows() into the entries table, with the keys they're looked up by."""
    db.executemany(
        "INSERT INTO entries (dict, head, hom, key, bare, forms, gloss, runs) VALUES (?,?,?,?,?,?,?,?)",
        [(d, head, hom, match_key(head), bare(head), forms, gloss,
          zlib.compress(json.dumps(runs, ensure_ascii=False).encode("utf-8"), 6))
         for d, head, hom, forms, gloss, runs in rows])


def build(src: str, db_path: str):
    """Build lexicon.db from the sources in this folder. It's written to a file beside it first, so one that
    goes wrong leaves the old one whole."""
    tmp = db_path + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    db = sqlite3.connect(tmp)
    db.executescript(SCHEMA)
    t0 = time.time()
    counts = {}
    for d, folder, files, rows in (("ml", "ml", ML_FILES, ml_rows), ("lsj", "lsj", LSJ_FILES, lsj_rows)):
        print(f"Building {'the Middle Liddell' if d == 'ml' else 'LSJ (the longest part)'}…", flush=True)
        n = 0
        for fname in files:
            batch = list(rows(os.path.join(src, folder, fname)))
            insert(db, batch)
            n += len(batch)
        db.commit()
        counts[d] = n
        print(f"  {d}: {n:,} entries", flush=True)
    sd = list(short_rows(os.path.join(src, SHORT_FILE)))
    db.executemany("INSERT INTO shortdefs (head, key, bare, gloss, src, rank) VALUES (?,?,?,?,?,?)", sd)
    counts["short"] = len(sd)
    print(f"  short definitions: {len(sd):,}", flush=True)
    db.executemany("INSERT INTO meta VALUES (?,?)", [
        ("version", "2"), ("built", str(int(time.time()))), ("counts", json.dumps(counts))])
    db.commit()
    db.execute("VACUUM")
    db.close()
    os.replace(tmp, db_path)
    print(f"done in {time.time() - t0:.0f}s -> {db_path}")


def main():
    """Download what's missing, then build lexicon.db."""
    data, src = paths.data_dir(), paths.sources_dir()
    for i, f in enumerate(LSJ_FILES, 1):
        fetch_to(f"{LSJ_BASE}/{f}", os.path.join(src, "lsj", f), f"LSJ, part {i} of {len(LSJ_FILES)}")
    for i, f in enumerate(ML_FILES, 1):
        fetch_to(f"{ML_BASE}/{f}", os.path.join(src, "ml", f), f"the Middle Liddell, part {i} of {len(ML_FILES)}")
    fetch_to(SHORT_URL, os.path.join(src, SHORT_FILE), "the short definitions")
    os.makedirs(data, exist_ok=True)
    build(src, os.path.join(data, "lexicon.db"))


if __name__ == "__main__":
    main()
