"""A text with every word's headword and parse, as a file for other programs: a spreadsheet, a plain table (CSV), or CoNLL-U,
which programs for studying texts read (https://universaldependencies.org/format.html).

The headwords and parses are the ones the reader shows, with your corrections (parsed.py). Titles, headings and the names of
speakers are left out, as in searches. It opens the library with a connection of its own, so it's for the background."""
from __future__ import annotations

import csv
import io
import os
import re
import sqlite3
import threading
import unicodedata
import zipfile
from collections.abc import Callable, Generator, Iterator
from typing import NamedTuple
from xml.sax.saxutils import escape

from scriptorium.lang.parses import ASKED_NAMES, can_ask, describe_morph, parse_is
from scriptorium.texts.parsed import Parsed
from scriptorium.texts.search import Text

FORMATS = {".xlsx": ("Spreadsheet", "for Excel, LibreOffice or Google Sheets"),
           ".csv": ("Plain table", "for R, Python and the like"),
           ".conllu": ("CoNLL-U", "for tools that study texts and treebanks")}
SPLIT = ("case", "number", "gender", "person", "tense", "mood", "voice", "degree")      # columns of their own
_LEFT = re.compile(r"\w+|([^\w\s])\1*")         # what's between the words that were read


class About(NamedTuple):
    """What the file says of the text itself."""
    urn: str
    author: str
    title: str
    edition: str
    source: str
    reader: str                                 # what read it: OdyCy, LatinCy, …


class Word(NamedTuple):
    """A word or a mark of a sentence. `joined`: it's written together with what comes before; `read`: it was read as a
    word, which marks and stray letters aren't; `fixed`: what you corrected, "headword", "parse" or both."""
    place: str
    form: str
    lemma: str
    pos: str
    feats: str
    joined: bool
    read: bool
    fixed: str = ""


class Sentence(NamedTuple):
    """A sentence and its words."""
    text: str
    words: list[Word]


def sentences(path: str, urn: str, parsed: Parsed, span: tuple[int, int] | None = None,
              stop: threading.Event | None = None) -> Iterator[Sentence]:
    """The sentences of a text in the library at `path`, or of the part of it from one passage to another (their numbers,
    both included): those that begin there."""
    db = sqlite3.connect(path, timeout=15)
    try:
        db.execute("PRAGMA query_only = 1")
        text = Text(db, urn)
        parsed.prepare(text.all_words())
        for which in text.sentences():
            if stop is not None and stop.is_set():
                return
            its = text.sentence(which)
            if not its.words or (span and not span[0] <= text.passages[its.words[0].pidx][0] <= span[1]):
                continue
            words, at = [], 0

            def between(end: int):
                for m in _LEFT.finditer(its.text, at, end):
                    mark = not m.group()[0].isalnum()
                    words.append(Word(place, m.group(), m.group(), "PUNCT" if mark else "X", "",
                                      m.start() > 0 and not its.text[m.start() - 1].isspace(), False))
            place = text.cite(its.words[0].pidx, its.words[0].start)
            for w in its.words:
                between(w.at)
                seq, _, _, passage, _ = text.passages[w.pidx]
                form, place = passage[w.start:w.end], text.cite(w.pidx, w.start)
                r = parsed.word(form, w.lid, w.mid, urn, seq, w.start)
                fixed = " and ".join(what for what, yes in (("headword", r.fixed), ("parse", r.parse_fixed)) if yes)
                joined = w.at > 0 and not its.text[w.at - 1].isspace()
                words.append(Word(place, form, r.lemma, r.pos, r.feats, joined, True, fixed))
                at = w.at + len(form)
            between(len(its.text))
            yield Sentence(its.text, words)
    finally:
        db.close()


# ------------------------------------------------------------------ CoNLL-U
def _plain(lemma: str) -> str:
    """A headword without the marks for long and short vowels, which corpora don't write."""
    letters = unicodedata.normalize("NFD", lemma)
    return unicodedata.normalize("NFC", "".join(c for c in letters if c not in "\u0304\u0306")) if letters != lemma else lemma


def conllu(its: Iterator[Sentence], about: About) -> Iterator[str]:
    """The lines of a CoNLL-U file. What goes with what in a sentence isn't known, so those columns are empty (_). Words written
    as one (virumque) are given as the format has it: the whole, then its parts."""
    yield f"# newdoc id = {about.urn}\n"
    for name in ("author", "title", "edition", "source"):
        if getattr(about, name):
            yield f"# {name} = {getattr(about, name)}\n"
    if about.reader:
        yield f"# annotation = {about.reader}, with corrections by hand\n"
    short = about.urn.rpartition(":")[2]
    for n, s in enumerate(its, 1):
        yield f"# sent_id = {short}-{n}\n# text = {' '.join(s.text.split())}\n"
        words, k = s.words, 0
        while k < len(words):
            end = k + 1                                     # how far the words written as one go
            while words[k].read and end < len(words) and words[end].joined and words[end].read:
                end += 1
            close = "SpaceAfter=No" if end < len(words) and words[end].joined else ""
            if end > k + 1:
                yield "\t".join((f"{k + 1}-{end}", "".join(w.form for w in words[k:end]), *"_" * 7, close or "_")) + "\n"
            for i in range(k, end):
                w = words[i]
                misc = "|".join(x for x in (f"Ref={w.place}" if w.place else "", close if end == k + 1 else "") if x)
                yield "\t".join((str(i + 1), w.form, _plain(w.lemma) or "_", w.pos or "X", "_", w.feats or "_", "_", "_", "_",
                                 misc or "_")) + "\n"
            k = end
        yield "\n"


# ------------------------------------------------------------------ tables
class Parses:
    """A parse in words, all of it and each thing it says in a column of its own."""

    def __init__(self, lang: str):
        self.lang, self.names = lang, can_ask(lang)
        self.columns = [k for k in SPLIT if k in self.names]
        self._said: dict[tuple[str, str], tuple[str, ...]] = {}

    def of(self, pos: str, feats: str) -> tuple[str, ...]:
        """(the part of speech, all of the parse, then each of `columns`)."""
        got = self._said.get((pos, feats))
        if got is None:
            each = [next((name for v, name in self.names[k].items() if parse_is(pos, feats, {k: v}, self.lang)), "")
                    for k in self.columns]
            said = self.names["pos"].get(pos) or describe_morph(pos, "", self.lang)
            got = self._said[pos, feats] = (said, describe_morph("", feats, self.lang) if feats else "", *each)
        return got


def rows(its: Iterator[Sentence], lang: str, meanings: Callable[[str], str]) -> Iterator[tuple]:
    """The lines of a table: its headings, then one for each word. Marks aren't words, so they're left out."""
    parses = Parses(lang)
    yield ("Place", "Sentence", "Word", "Headword", "Meaning", "Part of speech", "Parse",
           *(ASKED_NAMES[k] for k in parses.columns), "You corrected")
    for n, s in enumerate(its, 1):
        for w in s.words:
            if w.read:
                yield (w.place, n, w.form, w.lemma, meanings(w.lemma), *parses.of(w.pos, w.feats), w.fixed)


_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_LINKS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PACKAGE = "http://schemas.openxmlformats.org/package/2006"
_TYPES = "application/vnd.openxmlformats-officedocument.spreadsheetml"
_NEVER = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")     # letters XML can't have


def _sheet(out: io.TextIOBase, lines: Iterator[tuple], widths: list[int], heading: bool) -> int:
    out.write(f'{_XML}<worksheet xmlns="{_MAIN}">')
    if heading:                                             # which stays in sight
        out.write('<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" '
                  'state="frozen"/></sheetView></sheetViews>')
    out.write("<cols>" + "".join(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths, 1))
              + "</cols><sheetData>")
    n = 0
    for n, line in enumerate(lines, 1):
        style = ' s="1"' if heading and n == 1 else ""
        cells = (f"<c{style}><v>{x}</v></c>" if isinstance(x, int) else f'<c{style} t="inlineStr"><is><t xml:space="preserve">'
                 f'{escape(_NEVER.sub("", x))}</t></is></c>' for x in line)
        out.write(f'<row r="{n}">{"".join(cells)}</row>')
    out.write("</sheetData>")
    if heading and n:
        out.write(f'<autoFilter ref="A1:{_letter(len(widths))}{n}"/>')
    out.write("</worksheet>")
    return n


def _letter(n: int) -> str:
    """What a spreadsheet calls its nth column, up to the 26th."""
    return chr(ord("A") + n - 1)


def _xlsx(path: str, lines: Iterator[tuple], columns: int, about: About):
    """Write a spreadsheet with the words on one sheet and what they're from on another."""
    parts = {
        "[Content_Types].xml": f'<Types xmlns="{_PACKAGE}/content-types"><Default Extension="rels" ContentType="application/'
        'vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
        f'<Override PartName="/xl/workbook.xml" ContentType="{_TYPES}.sheet.main+xml"/>'
        f'<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{_TYPES}.worksheet+xml"/>'
        f'<Override PartName="/xl/worksheets/sheet2.xml" ContentType="{_TYPES}.worksheet+xml"/>'
        f'<Override PartName="/xl/styles.xml" ContentType="{_TYPES}.styles+xml"/></Types>',
        "_rels/.rels": f'<Relationships xmlns="{_PACKAGE}/relationships"><Relationship Id="rId1" Type="{_LINKS}/officeDocument" '
        'Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<workbook xmlns="{_MAIN}" xmlns:r="{_LINKS}"><sheets><sheet name="Words" sheetId="1" r:id="rId1"/>'
        '<sheet name="About" sheetId="2" r:id="rId2"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="{_PACKAGE}/relationships">'
        f'<Relationship Id="rId1" Type="{_LINKS}/worksheet" Target="worksheets/sheet1.xml"/>'
        f'<Relationship Id="rId2" Type="{_LINKS}/worksheet" Target="worksheets/sheet2.xml"/>'
        f'<Relationship Id="rId3" Type="{_LINKS}/styles" Target="styles.xml"/></Relationships>',
        "xl/styles.xml": f'<styleSheet xmlns="{_MAIN}"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/>'
        '<sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill>'
        '<patternFill patternType="gray125"/></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/>'
        '</cellStyleXfs><cellXfs count="2"><xf fontId="0" xfId="0"/><xf fontId="1" xfId="0" applyFont="1"/></cellXfs></styleSheet>'}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
        for name, text in parts.items():
            z.writestr(name, _XML + text)
        with z.open("xl/worksheets/sheet1.xml", "w", force_zip64=True) as f, io.TextIOWrapper(f, "utf-8", newline="") as out:
            _sheet(out, lines, [12, 9, 18, 18, 32, 16, 40, *[12] * (columns - 8), 18], True)
        with z.open("xl/worksheets/sheet2.xml", "w") as f, io.TextIOWrapper(f, "utf-8", newline="") as out:
            _sheet(out, iter(_about(about)), [22, 90], False)


def _about(about: About) -> list[tuple]:
    its = [("Text", ", ".join(x for x in (about.author, about.title) if x)), ("Edition", about.edition), ("From", about.source),
           ("Its number (CTS URN)", about.urn), ("Words read by", about.reader),
           ("Made with", "Scriptorium. The headwords and parses are a program's reading, with your corrections: check what you "
                         "rely on.")]
    return [line for line in its if line[1]]


def write(path: str, ending: str, its: Iterator[Sentence], lang: str, about: About, meanings: Callable[[str], str],
          stop: threading.Event | None = None):
    """Write a text's sentences as one of FORMATS. The file is only put there once it's whole: if it's stopped, or something
    goes wrong, what was there before stays."""
    unfinished = f"{path}.part"
    try:
        _write(unfinished, ending, its, lang, about, meanings)
        if stop is None or not stop.is_set():
            os.replace(unfinished, path)
    finally:
        if isinstance(its, Generator):
            its.close()                                     # (and the library it reads, at once)
        if os.path.exists(unfinished):
            os.remove(unfinished)


def _write(path: str, ending: str, its: Iterator[Sentence], lang: str, about: About, meanings: Callable[[str], str]):
    if ending == ".xlsx":
        _xlsx(path, rows(its, lang, meanings), 8 + len(Parses(lang).columns), about)
        return
    # (a mark at the start tells Excel that a CSV is Unicode; a CoNLL-U file mustn't have one)
    with open(path, "w", encoding="utf-8-sig" if ending == ".csv" else "utf-8", newline="") as f:
        if ending == ".csv":
            csv.writer(f).writerows(rows(its, lang, meanings))
        else:
            f.writelines(conllu(its, about))
