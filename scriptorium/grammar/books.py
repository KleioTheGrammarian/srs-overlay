"""Reference grammars: Smyth's A Greek Grammar for Colleges (1920).

grammar.db holds each grammar as pages (one per heading of the book), the
numbered sections (§) on them, a table of contents, and every cross-reference
resolved to the section it points at. build() makes it from the Perseus XML;
Grammar reads it.

A section's text is a list of blocks:
    ["p", runs]       a paragraph
    ["h", runs]       a heading inside a section
    ["t", rows]       a table: rows of cells, each cell a list of runs
and a run is [text, style] or, for a cross-reference, [text, "r", section ord].
Styles: "" plain, g Greek, gb bold Greek, b bold, i italic, tr translation,
c citation, num the section number.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import urllib.request
import xml.etree.ElementTree as ET
import zlib

from scriptorium.lang.greek import beta_to_unicode, nfc
from scriptorium.lang.languages import bare

SOURCES = {
    "smyth": {
        "url": "https://raw.githubusercontent.com/alpheios-project/grammar-smyth/master/src/smyth_eng_u.xml",
        "file": "smyth_eng_u.xml",
        "size_mb": 11,
        "title": "A Greek Grammar for Colleges",
        "short": "Smyth",
        "author": "Herbert Weir Smyth",
        "year": "1920",
        "about": "The standard reference grammar of Ancient Greek: sounds and accents, "
                 "inflection, word formation, syntax, particles and a list of verbs.",
        "credit": "Perseus Digital Library, Tufts University; Alpheios project edition, CC BY-NC-SA 3.0 US",
        "lang": "grc",
    },
    "ag": {
        "url": "https://raw.githubusercontent.com/PerseusDL/canonical-pdlrefwk/master/data/viaf39744457/001/"
               "viaf39744457.001.perseus-eng1.xml",
        "file": "allen_greenough.xml",
        "size_mb": 4,
        "title": "New Latin Grammar for Schools and Colleges",
        "short": "Allen & Greenough",
        "author": "J. H. Allen and J. B. Greenough",
        "year": "1903",
        "about": "The standard reference grammar of Latin: sounds, inflection with full paradigms, "
                 "word formation, syntax and prosody.",
        "credit": "Perseus Digital Library, Tufts University, CC BY-SA 4.0",
        "lang": "la",
        "builder": "ag",
    },
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS books (id TEXT PRIMARY KEY, title TEXT, short TEXT, author TEXT,
    year TEXT, about TEXT, credit TEXT, sections INTEGER, built REAL);
CREATE TABLE IF NOT EXISTS pages (book TEXT, page INTEGER, heads TEXT, crumbs TEXT,
    PRIMARY KEY (book, page));
CREATE TABLE IF NOT EXISTS toc (book TEXT, ord INTEGER, depth INTEGER, title TEXT, page INTEGER,
    first TEXT, last TEXT, PRIMARY KEY (book, ord));
CREATE TABLE IF NOT EXISTS sections (book TEXT, ord INTEGER, n TEXT, page INTEGER, blocks BLOB,
    text TEXT, bare TEXT, PRIMARY KEY (book, ord));
CREATE INDEX IF NOT EXISTS sections_n ON sections (book, n);
CREATE INDEX IF NOT EXISTS sections_page ON sections (book, page);
"""

SMALL_WORDS = {"a", "an", "and", "as", "at", "by", "for", "from", "in", "into", "of", "on", "or",
               "the", "to", "with"}
PUNCT = ",.;:)]·"
NUMBER = re.compile(r"^\s*(?:§+|ss?\.?|sec(?:tion)?s?\.?)?\s*(\d{1,4})\s*(.*?)\s*$", re.I)


def tidy_title(t: str) -> str:
    """'EUPHONY OF VOWELS' -> 'Euphony of Vowels' (Greek and mixed case are left alone)."""
    t = re.sub(r"\s+", " ", t).strip()
    if not re.search(r"[A-Z]{3}", t) or re.search(r"[a-z]", t):
        return t
    out = []
    for i, w in enumerate(t.split(" ")):
        lw = w.lower()
        if i and lw in SMALL_WORDS:
            out.append(lw)
        elif re.match(r"^[A-ZÖÄÜ(\-—:]+", w):
            out.append(lw[:1].upper() + lw[1:] if not lw.startswith("(") else "(" + lw[1:2].upper() + lw[2:])
        else:
            out.append(w)
    return " ".join(out)


def norm_n(n: str) -> str:
    """'30 D. 1' -> '30 D 1'; '124 D.' -> '124 D'."""
    return re.sub(r"[\s.,]+", " ", n or "").strip()


# ---------------------------------------------------------------- building

class Runs:
    """Collects runs, folding the XML's indentation into single spaces."""

    def __init__(self):
        self.out: list[list] = []

    def add(self, text: str, style: str, target=None):
        """Add text in a style, joined to the run before if that has the same one. Spaces the XML has before
        commas and stops, or after an opening bracket, are dropped. A target makes it a cross-reference."""
        if not text:
            return
        text = re.sub(r"\s+", " ", text)
        text = re.sub(r" (?=[,;:)\]·])| (?=\.(?:\s|$))", "", text)    # 'persuade , or' -> 'persuade, or'
        text = re.sub(r"([(\[]) ", r"\1", text)
        if not self.out:
            text = text.lstrip()
        else:
            prev = self.out[-1][0]
            if prev[-1:] in (",", ";") and text[:1].isalpha():          # 'as,ab urbe' -> 'as, ab urbe'
                text = " " + text
            if text.startswith(" ") and (prev.endswith((" ", "(", "[")) or text[1:2] in tuple(PUNCT)):
                text = text[1:]
            elif text[:1] in tuple(PUNCT) and prev.endswith(" "):
                self.out[-1][0] = prev.rstrip(" ")
        if not text:
            return
        if target is not None:
            self.out.append([text, "r", target])
        elif self.out and self.out[-1][1] == style and len(self.out[-1]) == 2:
            self.out[-1][0] += text
        else:
            self.out.append([text, style])

    def done(self) -> list[list]:
        """The runs collected, without empty ones or space at the end."""
        out = self.out
        while out and not out[-1][0].strip():
            out.pop()
        if out:
            out[-1][0] = out[-1][0].rstrip()
        return [r for r in out if r[0]]


class Builder:
    """Turns a grammar's XML into pages, numbered sections and a table of contents, as the top of this file
    describes them. This one reads Smyth; AGBuilder changes what's different in Allen and Greenough."""

    def __init__(self):
        self.pages: list[dict] = []          # {"heads": [(depth, title)], "crumbs": [...]}
        self.sections: list[dict] = []       # {"n", "page", "blocks"}
        self.toc: list[dict] = []            # {"depth", "title", "page", "first", "last"}
        self.anchors: dict[str, int] = {}    # XML id -> section ord
        self.numbers: dict[str, int] = {}    # normalized n -> section ord
        self.page_started = False            # has the current page any sections yet?

    # -- structure
    def new_page(self, crumbs):
        """Start a page and return its number. If nothing has been put on the last one yet, it's that one
        again, so a heading straight under another shares its page."""
        if self.pages and not self.page_started:
            return len(self.pages) - 1
        self.pages.append({"heads": [], "crumbs": list(crumbs)})
        self.page_started = False
        return len(self.pages) - 1

    def walk_div(self, div, crumbs, depth):
        """Go through one division of the book and those inside it. A heading starts a page and gets a line in
        the table of contents. `crumbs` are the headings above it."""
        head = div.find("head")
        title = tidy_title("".join(head.itertext())) if head is not None else ""
        if title:
            page = self.new_page(crumbs)
            self.pages[page]["heads"].append((depth, title))
            entry = {"depth": depth, "title": title, "page": page, "first": "", "last": ""}
            self.toc.append(entry)
            crumbs = crumbs + [title]
        else:
            entry = None
        first_sec = len(self.sections)
        for ch in div:
            tag = ch.tag
            if tag == "head" or tag == "pb":
                continue
            if tag.startswith("div"):
                if ch.get("type") == "smythp":
                    self.add_section(ch)
                else:
                    self.walk_div(ch, crumbs, depth + (1 if title else 0))
            else:                            # loose paragraphs (the list of verbs, introductions)
                self.add_section(ch, loose=True)
        if entry is not None:
            nums = [s["n"] for s in self.sections[first_sec:] if s["n"]]
            if nums:
                entry["first"] = nums[0].split(" ")[0]
                entry["last"] = nums[-1].split(" ")[0]

    def add_section(self, el, loose=False):
        """Add one numbered section to the page. A loose one is text between sections, which has no number."""
        if not self.pages:
            self.new_page([])
        n = "" if loose else norm_n(el.get("n") or "")
        ordn = len(self.sections)
        blocks = self.blocks([el] if loose else list(el))
        if not blocks:
            return
        if n:
            label = n.replace(" ", " ") + "."
            first = blocks[0]
            if first[0] in ("p", "h"):
                first[1].insert(0, [label + " ", "num"])
            else:
                blocks.insert(0, ["p", [[label, "num"]]])
            self.numbers.setdefault(n, ordn)
        if el.get("id"):
            self.anchors[el.get("id")] = ordn
        self.sections.append({"n": n, "page": len(self.pages) - 1, "blocks": blocks})
        self.page_started = True

    # -- text
    def blocks(self, elements) -> list:
        """The elements as blocks: paragraphs, headings and tables, with empty ones left out."""
        out: list = []
        for el in elements:
            if el.tag == "pb":
                continue
            if el.tag == "head":
                r = Runs()
                self.inline(el, r, "b")
                if r.done():
                    out.append(["h", r.done()])
                continue
            r = Runs()
            self.para(el, r, out)
            runs = r.done()
            if runs:
                out.append(["p", runs])
        return out

    def para(self, el, r: Runs, out: list):
        """A paragraph; a table inside it ends the paragraph and starts another after it."""
        r.add(el.text or "", "")
        for ch in el:
            if ch.tag == "table":
                runs = r.done()
                if runs:
                    out.append(["p", runs])
                r.out = []
                out.append(["t", self.table(ch)])
            else:
                self.inline(ch, r, "")
            r.add(ch.tail or "", "")

    def table(self, t) -> list:
        """A table's rows, each a list of cells, without the empty rows."""
        rows = []
        for row in t.iter("row"):
            cells = []
            for cell in row.iter("cell"):
                r = Runs()
                self.inline(cell, r, "")
                cells.append(r.done())
            if any(cells):
                rows.append(cells)
        return rows

    def inline(self, el, r: Runs, style: str):
        """Add an element's text to r, with the style its tag means, and everything inside it the same way.
        Cross-references are kept by name, for link_all() to find."""
        tag = el.tag
        st = style
        if tag == "foreign" or (tag == "quote" and el.get("lang") == "greek"):
            if el.get("lang") == "greek":
                st = "gb" if (el.get("rend") == "bold" or style in ("b", "gb")) else "g"
            else:
                st = "i"
        elif tag == "emph":
            rend = el.get("rend")
            if rend == "bold":
                st = "gb" if style in ("g", "gb") else "b"
            elif rend == "ital":
                st = style if style in ("g", "gb") else "i"
        elif tag in ("gloss",):
            st = "tr"
        elif tag in ("term", "title", "mentioned"):
            st = style if style in ("g", "gb") else "i"
        elif tag == "bibl":
            st = "c"
        elif tag == "note":
            r.add(" [", "c")
            st = "c"
        elif tag in ("pb", "figure"):
            return
        elif tag == "table":
            # a table inside an inline element: flatten it
            for row in el.iter("row"):
                for cell in row.iter("cell"):
                    self.inline(cell, r, style)
                    r.add("  ", "")
            return
        if tag == "ref":
            target = el.get("target") or ("n:" + (el.get("n") or "".join(el.itertext())))
            r.add("".join(el.itertext()), "r", target)
            return
        r.add(el.text or "", st)
        for ch in el:
            self.inline(ch, r, st)
            r.add(ch.tail or "", st)
        if tag == "note":
            r.add("] ", "c")

    # -- links
    def resolve(self, target: str) -> int | None:
        """The section a cross-reference points at, or None: by its XML id, or after "n:" by the section's
        number. If there's no 123a, then 123."""
        if not target.startswith("n:"):
            return self.anchors.get(target)
        n = norm_n(target[2:])
        if n in self.numbers:
            return self.numbers[n]
        m = re.match(r"(\d+)", n)
        if m and m.group(1) in self.numbers:
            return self.numbers[m.group(1)]
        return None

    def link_all(self) -> tuple[int, int]:
        """Point every cross-reference at its section, now that they're all there, and return how many were
        found and how many weren't. One that points nowhere becomes plain citation text."""
        ok = bad = 0

        def fix(runs):
            nonlocal ok, bad
            for run in runs:
                if len(run) == 3:
                    o = self.resolve(run[2])
                    if o is None:
                        run[1:] = ["c"]
                        bad += 1
                    else:
                        run[2] = o
                        ok += 1

        for s in self.sections:
            for b in s["blocks"]:
                if b[0] == "t":
                    for row in b[1]:
                        for cell in row:
                            fix(cell)
                else:
                    fix(b[1])
        return ok, bad


# ---------------------------------------------------------------- Allen & Greenough

XML_NS = "{http://www.w3.org/XML/1998/namespace}"
SUB_UNITS = {"smythsub", "old_Subsub", "old_Sub3"}
FOOTMARK = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def ag_title(head) -> str:
    """A heading without its footnotes, capitals made title case word by word:
    'SECOND DECLENSION (o-STEMS)' -> 'Second Declension (o-Stems)'."""
    parts = [head.text or ""]
    for ch in head:
        if ch.tag != "note":
            parts.append("".join(ch.itertext()))
        parts.append(ch.tail or "")
    t = re.sub(r"\s+", " ", "".join(parts)).strip()
    if len(re.findall(r"[A-Z]{3,}", t)) < 1 or re.search(r"[a-z]{4,}", re.sub(r"[A-Z]{2,}", "", t)):
        return t
    first = [True]

    def word(m):
        w = m.group().lower()
        out = w if (w in SMALL_WORDS and not first[0]) else w[:1].upper() + w[1:]
        first[0] = False
        return out
    return re.sub(r"[A-Z]{2,}", word, t)


def strip_ns(root):
    """TEI P5 tags and xml:lang as plain names (div, lang), as in the Smyth file."""
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
        lang = el.attrib.pop(XML_NS + "lang", None)
        if lang:
            el.set("lang", lang)


class AGBuilder(Builder):
    """Allen & Greenough: headed divisions make the pages, as in Smyth, but the
    numbered sections (§ 123) start at milestones inside them, with their
    lettered parts (a, b…) at smaller milestones. Latin is marked as Latin,
    Greek is in Beta Code."""

    def walk_div(self, div, crumbs, depth):
        """Go through one division and those inside it, as in Builder. Its sections start at milestones, so
        paragraphs are added to the section that's open until the next one."""
        head = div.find("head")
        title = ag_title(head) if head is not None else ""
        entry = None
        if title:
            page = self.new_page(crumbs)
            self.pages[page]["heads"].append((depth, title))
            entry = {"depth": depth, "title": title, "page": page, "first": "", "last": ""}
            self.toc.append(entry)
            crumbs = crumbs + [title]
        first_sec = len(self.sections)
        self.cur = None                 # the section being filled
        self.next_n = ""                # the number of the section to open at the next block
        self.label = ""                 # a lettered part waiting for its first paragraph
        for ch in div:
            tag = ch.tag
            if tag in ("head", "pb", "figure"):
                continue
            if tag == "div":
                self.walk_div(ch, crumbs, depth + (1 if title else 0))
                self.cur, self.next_n, self.label = None, "", ""
                continue
            if tag == "milestone":
                unit, n = ch.get("unit"), (ch.get("n") or "").strip()
                if unit == "smythp" and n:
                    self.cur, self.next_n, self.label = None, n, ""
                elif unit in SUB_UNITS and n:
                    self.label = n
                continue
            blocks = self.ag_blocks(ch)
            if not blocks:
                continue
            if self.label:
                lbl = [self.label + ". ", "num"]
                if blocks[0][0] in ("p", "h"):
                    blocks[0][1].insert(0, lbl)
                else:
                    blocks.insert(0, ["p", [lbl]])
                self.label = ""
            if self.cur is None:
                self.open_section(self.next_n, blocks)
                self.next_n = ""
            else:
                self.cur["blocks"].extend(blocks)
        if entry is not None:
            nums = [s["n"] for s in self.sections[first_sec:] if s["n"]]
            if nums:
                entry["first"], entry["last"] = nums[0], nums[-1]

    def open_section(self, n: str, blocks: list):
        """Start a section with these blocks, its number in front. Without a number, it's text that isn't
        under any."""
        if not self.pages:
            self.new_page([])
        ordn = len(self.sections)
        if n:
            label = [n + ".", "num"]
            if blocks[0][0] in ("p", "h"):
                blocks[0][1].insert(0, [n + ". ", "num"])
            else:
                blocks.insert(0, ["p", [label]])
            self.numbers.setdefault(norm_n(n), ordn)
        self.cur = {"n": norm_n(n) if n else "", "page": len(self.pages) - 1, "blocks": blocks}
        self.sections.append(self.cur)
        self.page_started = True

    def ag_blocks(self, el) -> list:
        """One element as blocks. Notes are marked as notes, each item of a list is a paragraph set in a
        little, and a table inside a paragraph splits it in two."""
        tag = el.tag
        out: list = []
        if tag == "table":
            rows = self.table(el)
            return [["t", rows]] if rows else []
        if tag == "list":
            for item in el.findall("item"):         # its own: one of them can hold a list in turn
                for kind, data in self.ag_blocks(item):
                    out.append([kind, data if kind == "t" else [["   ", ""]] + data])
            return out
        r = Runs()
        if tag == "note" and el.get("place") == "inline":
            r.add(f"Note {el.get('n')}. — " if el.get("n") else "Note. — ", "b")
        elif tag == "note":
            r.add("[", "c")
        style = "c" if tag == "note" and el.get("place") != "inline" else ""
        r.add(self.text(el.text, style), style)
        for ch in el:
            if ch.tag in ("table", "list") or tag == "item" and ch.tag == "p":
                runs = r.done()
                if runs:
                    out.append(["p", runs])
                r = Runs()
                out.extend(self.ag_blocks(ch))
            else:
                self.inline(ch, r, style)
            r.add(self.text(ch.tail, style), style)
        if tag == "note" and el.get("place") != "inline":
            r.add("]", "c")
        runs = r.done()
        if runs:
            out.append(["p", runs])
        return out

    @staticmethod
    def text(t: str | None, style: str) -> str:
        """The element's text, out of Beta Code if it's Greek."""
        t = t or ""
        return beta_to_unicode(t) if style in ("g", "gb") else t

    def inline_children(self, el, r: Runs, style: str):
        """Add an element's text and everything inside it to r. A lone figure after something in a table is a
        footnote mark, and is made small."""
        r.add(self.text(el.text, style), style)
        for ch in el:
            self.inline(ch, r, style)
            tail = ch.tail or ""
            if el.tag == "cell" and re.fullmatch(r"\s*\d\s*", tail):       # audiam¹: a footnote mark
                r.add(tail.strip().translate(FOOTMARK), "c")
            else:
                r.add(self.text(tail, style), style)

    def inline(self, el, r: Runs, style: str):
        """Add an element's text to r, with the style its tag means in this book: forms in bold, Latin, Greek,
        translations, citations."""
        tag = el.tag
        if tag in ("pb", "figure"):
            return
        if tag == "milestone":
            if el.get("unit") in SUB_UNITS and el.get("n"):
                r.add(el.get("n") + ". ", "num")
            return
        if tag == "ref":
            label = "".join(el.itertext()).strip() or (el.get("n") or "")
            r.add(label, "r", "n:" + (el.get("n") or label))
            return
        if tag in ("table", "list"):
            for cell in el.iter("cell") if tag == "table" else el.findall("item"):
                self.inline_children(cell, r, style)
                r.add("; ", "")
            return
        st = style
        if tag == "foreign":
            if el.get("lang") in ("greek", "grc"):
                st = "gb" if style in ("b", "lab") else "g"
            else:
                st = "lab" if style in ("b", "lab") else "la"
        elif tag == "emph":
            if el.get("rend") == "ital":
                st = style if style in ("la", "lab", "g", "gb") else "i"
            elif style not in ("g", "gb"):
                st = "lab"                  # the bold forms: amō, -ārum
        elif tag == "gloss":
            st = "tr"
        elif tag in ("term", "title", "mentioned"):
            st = style if style else "i"
        elif tag == "quote":
            st = "la" if style in ("", "i") else style
        elif tag == "bibl":
            st = "c"
            r.add(" ", "")
        elif tag == "note":
            r.add(" [", "c")
            st = "c"
        self.inline_children(el, r, st)
        if tag == "note":
            r.add("] ", "c")


def space_quotes(root):
    """Put back the spaces Allen & Greenough's file lost around bold words in its quotations
    and other phrases (partem<emph>eōrum</emph>interfēcērunt). In a word of its own, and in
    the paradigms (amāt<emph>us sum</emph>), bold does mark a part of one."""
    for phrase in [el for el in root.iter() if el.tag in ("quote", "foreign", "cit")]:
        n = len("".join(phrase.itertext()).split())
        if phrase.get("lang") in ("greek", "grc") or phrase.tag == "foreign" and n < 2:
            continue
        for parent in phrase.iter():
            before, prev = parent.text or "", None
            for ch in parent:
                inside, after = "".join(ch.itertext()), ch.tail or ""
                joined_after = inside[-1:].isalpha() and after[:1].isalpha()
                if ch.tag == "emph" and (n > 2 or phrase.tag != "foreign" or joined_after):
                    if before[-1:].isalpha() and inside[:1].isalpha():
                        if prev is None:
                            parent.text = before + " "
                        else:
                            prev.tail = before + " "
                    if joined_after and not re.match(r"(que|ve)\b", after):
                        after = ch.tail = " " + after
                before, prev = after, ch


def plain(blocks) -> str:
    """A section's blocks as plain text, a line for each paragraph and table row, for searching."""
    parts = []
    for b in blocks:
        if b[0] == "t":
            for row in b[1]:
                parts.append("  ".join("".join(r[0] for r in cell) for cell in row))
        else:
            parts.append("".join(r[0] for r in b[1]))
    return "\n".join(parts)


def build(book: str, xml_path: str, db_path: str, log=print) -> dict:
    """Read a grammar's XML and write it to grammar.db, in place of that grammar if it's there; the others are
    kept. It's written to a file beside it first, so one that goes wrong leaves the old one whole."""
    info = SOURCES[book]
    t0 = time.time()
    root = ET.parse(xml_path).getroot()
    strip_ns(root)
    body = root.find(".//body")
    if info.get("builder") == "ag":
        space_quotes(root)
    b = AGBuilder() if info.get("builder") == "ag" else Builder()
    for div in body:
        if div.tag.startswith("div"):
            b.walk_div(div, [], 0)
    ok, bad = b.link_all()
    log(f"  {len(b.sections):,} sections on {len(b.pages):,} pages, {ok:,} cross-references "
        f"({bad} pointing nowhere)")

    tmp = db_path + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    if os.path.exists(db_path):           # keep the other grammars already built
        src = sqlite3.connect(db_path)
        dst = sqlite3.connect(tmp)
        src.backup(dst)
        src.close()
    else:
        dst = sqlite3.connect(tmp)
    db = dst
    db.executescript(SCHEMA)
    for table in ("books", "pages", "toc", "sections"):
        db.execute(f"DELETE FROM {table} WHERE {'id' if table == 'books' else 'book'}=?", (book,))
    db.executemany("INSERT INTO pages VALUES (?,?,?,?)", [
        (book, i, json.dumps(p["heads"], ensure_ascii=False), json.dumps(p["crumbs"], ensure_ascii=False))
        for i, p in enumerate(b.pages)])
    db.executemany("INSERT INTO toc VALUES (?,?,?,?,?,?,?)", [
        (book, i, e["depth"], e["title"], e["page"], e["first"], e["last"]) for i, e in enumerate(b.toc)])
    rows = []
    for i, s in enumerate(b.sections):
        text = nfc(plain(s["blocks"]))
        rows.append((book, i, s["n"], s["page"],
                     zlib.compress(json.dumps(s["blocks"], ensure_ascii=False).encode("utf-8"), 6),
                     text, bare(text)))
    db.executemany("INSERT INTO sections VALUES (?,?,?,?,?,?,?)", rows)
    numbered = sum(1 for s in b.sections if s["n"])
    db.execute("INSERT INTO books VALUES (?,?,?,?,?,?,?,?,?)", (
        book, info["title"], info["short"], info["author"], info["year"], info["about"],
        info["credit"], numbered, time.time()))
    db.commit()
    db.execute("VACUUM")
    db.close()
    os.replace(tmp, db_path)
    log(f"  done in {time.time() - t0:.1f}s -> {db_path}")
    return {"sections": numbered, "pages": len(b.pages), "links": ok}


def download(book: str, sources_dir: str, log=print) -> str:
    """Get a grammar's XML into the sources folder, unless it's there already, and return its path. A download
    that isn't XML is refused."""
    info = SOURCES[book]
    os.makedirs(sources_dir, exist_ok=True)
    path = os.path.join(sources_dir, info["file"])
    if os.path.exists(path) and os.path.getsize(path) > 1_000_000:
        return path
    log(f"Downloading {info['file']} (about {info['size_mb']} MB)…")
    req = urllib.request.Request(info["url"], headers={"User-Agent": "scriptorium/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
    ET.fromstring(data)                    # refuse anything that isn't the XML
    with open(path + ".part", "wb") as f:
        f.write(data)
    os.replace(path + ".part", path)
    return path


def install(book: str, data_dir: str, sources_dir: str, log=print) -> dict:
    """Download a grammar and build it: what the Grammars page does when you add one."""
    xml = download(book, sources_dir, log)
    log(f"Building {SOURCES[book]['short']}…")
    return build(book, xml, os.path.join(data_dir, "grammar.db"), log)


# ---------------------------------------------------------------- reading

class Grammar:
    """Read access to grammar.db."""

    def __init__(self, path: str):
        self.path = path
        self.db = None
        self.reload()

    def reload(self):
        """Open grammar.db again, after a grammar has been built. Without one, or with one that can't be read,
        there are simply no books."""
        if self.db is not None:
            self.db.close()
        self.db = None
        if os.path.exists(self.path):
            try:
                db = sqlite3.connect(self.path, timeout=15)
                db.execute("SELECT 1 FROM books LIMIT 1")
                self.db = db
            except sqlite3.DatabaseError:
                self.db = None
        self._pages: dict[tuple[str, int], tuple] = {}

    def close(self):
        """Let go of grammar.db, so it can be replaced."""
        if self.db is not None:
            self.db.close()
            self.db = None

    def books(self) -> dict[str, dict]:
        """{id: what's known about it} for each grammar that has been built."""
        if self.db is None:
            return {}
        cols = ["id", "title", "short", "author", "year", "about", "credit", "sections", "built"]
        return {r[0]: dict(zip(cols, r)) for r in self.db.execute(f"SELECT {', '.join(cols)} FROM books")}

    def toc(self, book: str) -> list[dict]:
        """A grammar's table of contents, in order: each heading's depth, title, page, and first and last
        section."""
        cols = ["ord", "depth", "title", "page", "first", "last"]
        return [dict(zip(cols, r)) for r in self.db.execute(
            f"SELECT {', '.join(cols)} FROM toc WHERE book=? ORDER BY ord", (book,))]

    def page_count(self, book: str) -> int:
        """How many pages a grammar has."""
        return self.db.execute("SELECT COUNT(*) FROM pages WHERE book=?", (book,)).fetchone()[0]

    def page(self, book: str, page: int) -> tuple[list, list, list[dict]]:
        """(headings [(depth, title)], crumbs, sections [{ord, n, blocks}])."""
        key = (book, page)
        if key not in self._pages:
            row = self.db.execute("SELECT heads, crumbs FROM pages WHERE book=? AND page=?",
                                  (book, page)).fetchone()
            if row is None:
                return [], [], []
            secs = [{"ord": o, "n": n, "blocks": json.loads(zlib.decompress(bl))}
                    for o, n, bl in self.db.execute(
                        "SELECT ord, n, blocks FROM sections WHERE book=? AND page=? ORDER BY ord",
                        (book, page))]
            if len(self._pages) > 40:
                self._pages.clear()
            self._pages[key] = (json.loads(row[0]), json.loads(row[1]), secs)
        return self._pages[key]

    def page_of(self, book: str, ord_: int) -> int | None:
        """The page a section is on, or None if there's no such section. `ord_` is the section's place in the
        book, not its number."""
        row = self.db.execute("SELECT page FROM sections WHERE book=? AND ord=?", (book, ord_)).fetchone()
        return row[0] if row else None

    def section_label(self, book: str, ord_: int) -> str:
        """"§ 1824" for a section, or nothing if it has no number."""
        row = self.db.execute("SELECT n FROM sections WHERE book=? AND ord=?", (book, ord_)).fetchone()
        return f"§ {row[0]}" if row and row[0] else ""

    def find_number(self, book: str, text: str) -> int | None:
        """The section a reference like '§ 1234', '1234 b' or '124 D' names, if it's one."""
        m = NUMBER.match(text)
        if not m:
            return None
        num, rest = m.group(1), norm_n(m.group(2))
        if rest and not re.fullmatch(r"(?:[a-z]|D|[a-z] D|N|N \d)", rest):
            return None
        for n in ((num + " " + rest).strip(), num):
            row = self.db.execute("SELECT ord FROM sections WHERE book=? AND n=? ORDER BY ord LIMIT 1",
                                  (book, n)).fetchone()
            if row:
                return row[0]
        return None

    @staticmethod
    def terms(query: str) -> list[str]:
        """Search terms: words, or "quoted phrases", without accents or case."""
        out = []
        for phrase, word in re.findall(r'"([^"]+)"|(\S+)', query):
            t = bare(nfc(phrase or word)).strip(".,;:·()[]")
            if t and (len(t) > 1 or phrase):
                out.append(t)
        return out

    def search(self, book: str, query: str, limit: int = 400) -> list[dict]:
        """The sections with all of these words or "quoted phrases", in the book's order, each with a snippet
        around the first of them. Accents, capitals, u/v and i/j don't matter."""
        terms = self.terms(query)
        if not terms or self.db is None:
            return []
        # u/v and i/j are one letter in a search (servus, seruus); books built before
        # that have v and j in their bare text, so fold the column too
        col = "replace(replace(bare, 'v', 'u'), 'j', 'i')"
        where = " AND ".join(f"instr({col}, ?) > 0" for _ in terms)
        rows = self.db.execute(
            f"SELECT ord, n, page, text, bare FROM sections WHERE book=? AND {where} ORDER BY ord LIMIT ?",
            (book, *terms, limit)).fetchall()
        out = []
        for o, n, page, text, b in rows:
            i = b.replace("v", "u").replace("j", "i").find(terms[0])
            lo = max(0, i - 50)
            lo = text.rfind(" ", 0, lo) + 1 if lo else 0
            snip = re.sub(r"\s+", " ", text[lo:i + 90]).strip()
            if n and snip.startswith(n + "."):
                snip = snip[len(n) + 1:].strip()
            out.append({"ord": o, "n": n, "page": page,
                        "snippet": ("…" if lo else "") + snip + "…"})
        return out
