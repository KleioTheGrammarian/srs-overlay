"""A text of your own, typed or pasted, to passages, (cite, kind, text) in reading order, as tei.py gives them.

Greek and Latin have no digits, so a number in a pasted text is somebody's numbering of it, and it's taken for that: a
line's at either end of it, a chapter's or a section's where it starts ("[1] 1 Gallia est… 2 Hi omnes…", "1.1", "17a").
A text without any gets its paragraphs or lines numbered from 1. The importer reads the text this way, and so does the
window it's added in (ui/own_text_dialog.py), to say what will come of it.

Standard library only: the importer runs under OdyCy's own Python."""
from __future__ import annotations

import re
import statistics
import unicodedata
from typing import NamedTuple

from scriptorium.importing.tei import clean
from scriptorium.lang.languages import LANGUAGES, lang_of, word_re

# 5, 5., [5], (5), §5, 17a, 1.1, 1.327a
NUMBER = re.compile(r"(?P<open>[\[(])?\s?§*\s?(?P<n>\d{1,4}(?:[.,:]\d{1,4})*)(?P<letter>[a-e](?![^\W\d_]))?"
                    r"(?:\s?(?P<close>[\])])\.?|(?P<dot>\.)(?=\s|$))?")
DIVISION = re.compile(              # Liber II, Book 2, Carmen primum, βιβλίον β’ (but not "liber est")
    r"(?:liber|book|caput|cap\.|chapter|poem|carmen|epistula|letter|βιβλίον|βίβλος|κεφάλαιον)\s+(?:[ivxlc]+|\d+|[α-ω]{1,2}[^\w\s]?"
    r"|(?:prim|secund|terti|quart|quint|sext|septim|octa[uv]|non|decim|undecim|duodecim)(?:us|um|a)|ultim(?:us|um|a))\.?$",
    re.IGNORECASE)
ROMAN = re.compile(r"(?=[IVXLC])(C{0,3}(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3}))\.?(?=\s|$)")
NOTE = re.compile(r"[^\W\d_][\[(]?\d")         # est1, est[1]
STYLES = ("roman", "alone", "[", ".", "")       # how a number can be written, the likeliest for a large part first
UNSEEN = dict.fromkeys(map(ord, "\u00ad\u200b\u200c\u200d\u2060\ufeff"))
PIECE = 1200                    # letters: a paragraph is divided after about so many, so pages stay a screenful
SENTENCE_END = re.compile(r"[.;·!?][»”’\"')\]]*\s+")
HEADING = 120                   # a heading is shorter than this

Cite = tuple[str, ...]          # 1.327a is ("1", "327a")


class Plain(NamedTuple):
    """A text as it was read."""
    passages: list              # [(cite, kind, text)], as tei.parse_tei gives them
    sections: dict              # {passage index: [(where in it, section)]} for those that start inside one
    numbered: bool              # whether the numbers are the text's own


class Mark(NamedTuple):
    """A number in the text."""
    at: int                     # where what it numbers starts
    cite: Cite
    style: str                  # one of STYLES: chapters and sections can differ

    @property
    def n(self) -> int:
        """Its last part, without the letter."""
        return int(re.match(r"\d+", self.cite[-1]).group())


def read_plain(text: str, lang: str, verse: bool) -> Plain:
    """The passages of a text in one language: its lines if it's verse, else its paragraphs. No passages if there's no
    word of the language in it."""
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n")).translate(UNSEEN)
    return (_Verse if verse else _Prose)(lang).read(text)


def guess_lang(text: str) -> str:
    """The language a text is in, by its letters: the one with letters of its own if it has more than a few."""
    letters = [c for c in text[:20000] if c.isalpha()]
    counts = {code: sum(lang_of(c) == code for c in letters) for code in LANGUAGES}
    return max(counts, key=counts.get)


def guess_verse(text: str) -> bool:
    """Whether a text looks like verse: short lines, few of them ending in a hyphen, and not all of one length, as
    prose cut into lines is."""
    lines = [NUMBER.sub("", l).strip() for l in text.splitlines()]
    lines = [l for l in lines if l and not l.isupper()]             # (without headings, and who speaks in a play)
    if len(lines) < 3 or sum(l.endswith("-") for l in lines) > len(lines) / 20 or \
            sum(l[-1] in ".;?!" for l in lines) > 0.7 * len(lines):
        return False
    return 15 <= statistics.median(map(len, lines)) <= 56 and sorted(map(len, lines))[len(lines) * 9 // 10] <= 70


def roman(text: str) -> int:
    """The number a Roman numeral at the start of a text stands for: 14 for "XIV. Gallia…"; 0 if there's none."""
    m = ROMAN.match(text)
    if not m:
        return 0
    values = [{"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}[c] for c in m.group(1)]
    return sum(-a if a < b else a for a, b in zip(values, [*values[1:], 0]))


class _Reader:
    """What verse and prose have in common."""

    def __init__(self, lang: str):
        self.words = word_re(lang)
        self.letter = LANGUAGES[lang].text.LETTER
        self.capitals = False           # whether all of it is in capitals, which then don't make a heading
        self.notes = False              # whether it has footnotes' numbers, straight after words

    def heading(self, line: str) -> str:
        """A line's or paragraph's text if it's a heading: marked with #, in capitals, "Liber II", or in other
        letters than the text (Book 2, over Greek). Otherwise nothing."""
        if line.startswith("#"):
            return clean(line.lstrip("# "))
        if len(line) > HEADING or not any(c.isalpha() for c in line):
            return ""
        letters = [c for c in unicodedata.normalize("NFD", line) if c.isalpha()]
        if len(letters) > 1 and not self.capitals and all(c.isupper() for c in letters):
            return clean(line)
        return clean(line) if DIVISION.match(line) or not self.words.search(line) else ""

    def split(self, text: str) -> tuple[str, list[Mark]]:
        """A paragraph without its numbers, and where each stood. One straight after a word is a footnote's, and then
        so is one straight after a full stop: they only go."""
        out, marks, i = "", [], 0

        def add(more: str):
            nonlocal out
            if not out or out.endswith(" "):
                more = more.lstrip()
            out += more

        for m in NUMBER.finditer(text):
            add(text[i:m.start()])
            i = m.end()
            touching = m.start() and not text[m.start()].isspace() and not text[m.start() - 1].isspace()
            if m.start() and re.fullmatch(r"\s?\d{4}", m.group()):        # a year: it stays
                add(m.group())
                continue
            if touching and (text[m.start() - 1].isalpha() or self.notes and (i == len(text) or text[i].isspace())):
                continue
            if out and not out.endswith(" "):
                out += " "
            cite = re.split("[.,:]", m["n"] + (m["letter"] or ""))
            marks.append(Mark(len(out), tuple(cite), "[" if m["open"] and m["close"] else "." if m["dot"] else ""))
        add(text[i:])
        out = out.rstrip()
        return out, [m._replace(at=min(m.at, len(out))) for m in marks]


class _Verse(_Reader):
    def read(self, text: str) -> Plain:
        # (a line's number can stand straight after its last word: one in five has it)
        lines = [re.sub(r"(?<=[^\W\d_])(?=\d*[05]$)|(?<=[^\w\s\[(])(?=\d*[05]$)", " ", l.strip())
                 for l in text.splitlines() if l.strip()]
        self.notes = bool(NOTE.search("\n".join(lines)))
        self.capitals = 2 * sum(l.isupper() for l in lines) > len(lines)
        rows: list[list] = []                       # [kind, text, its number or None]
        alone: list[tuple[int, Mark]] = []          # numbers on lines of their own: (the row after it, the number)
        for line in lines:
            if roman(line) and ROMAN.fullmatch(line):       # a poem's number, or a book's
                alone.append((len(rows), Mark(0, (str(roman(line)),), "roman")))
                continue
            head = self.heading(line)
            if head:
                rows.append(["h", head, None])
                continue
            words, marks = self.split(clean(line))
            if not self.words.search(words):
                alone += [(len(rows), marks[0])] if marks else []
                continue
            # a line's number is at its beginning or its end
            own = next((m for m in marks if m.at in (0, len(words))), None)
            rows.append(["l", words, own])
        heads = [t for kind, t, _ in rows if kind == "h"]
        for row in rows:                            # a play's: the same name again and again
            if row[0] == "h" and heads.count(row[1]) > 1 and not row[1][-1].isdigit():
                row[0] = "sp"
        verses = [r for r in rows if r[0] == "l"]
        before = lambda i: sum(r[0] == "l" for r in rows[:i])                       # noqa: E731
        # a number on its own is of the line before it or the one after it, or else of a poem or a book
        parts = {}
        if any(m.style == "roman" or m.n not in (before(i), before(i) + 1) for i, m in alone) or \
                len(alone) > 1 and any(v[2] for v in verses):
            parts = {before(i): m.cite for i, m in alone}
        else:
            for i, m in alone:
                k = m.n - 1
                if 0 <= k < len(verses) and verses[k][2] is None:
                    verses[k][2] = m
        cites = self.number([v[2] for v in verses], parts)
        numbered = bool(parts) or any(v[2] for v in verses)
        out, k = [], 0
        for kind, words, _ in rows:
            out.append((".".join(cites[k]) if kind == "l" else "", kind, words))
            k += kind == "l"
        return Plain(out if verses else [], {}, numbered)

    @staticmethod
    def number(given: list[Mark | None], parts: dict[int, Cite]) -> list[Cite]:
        """Every line's cite, from those that say theirs, usually one in five. parts: {the first line of a poem or
        a book: its number}. Where the numbers start again without one, a new part starts too."""
        starts = set(parts)
        last = None                                 # the last line with a number, and the number
        for i, m in enumerate(given):
            if m is None or len(m.cite) > 1:
                last = None if m else last
                continue
            crossed = last and any(last[0] < s <= i for s in starts)
            if last and not crossed and m.n <= last[1] and m.n <= i - last[0] + 1:
                starts.add(max(i - m.n + 1, last[0] + 1))       # line 5 is the fifth of the new one
            last = i, m.n
        named = bool(parts)
        starts = sorted(starts | {0}) if starts else [0]
        out: list[Cite] = []
        for p, (a, b) in enumerate(zip(starts, starts[1:] + [len(given)])):
            top = parts.get(a, () if named else (str(p + 1),)) if len(starts) > 1 or named else ()
            first = next((i for i in range(a, b) if given[i]), None)
            n = 0
            if first is not None:                   # the lines before the first number count back from it
                n = max(given[first].n - (first - a) - 1, 0)
                top = given[first].cite[:-1] or top
            for i in range(a, b):
                m = given[i]
                n = m.n if m else n + 1
                if m and len(m.cite) > 1:
                    top = m.cite[:-1]
                out.append((*top, m.cite[-1] if m else str(n)))
        return out


class _Prose(_Reader):
    def read(self, text: str) -> Plain:
        self.notes = bool(NOTE.search(text))
        lines = [l for l in text.splitlines() if l.strip()]
        self.capitals = 2 * sum(l.isupper() for l in lines) > len(lines)
        paragraphs = self.paragraphs(text)
        # "II. Omnes homines…" is chapter 2 if the numerals go up; if not, they're somebody's name: C. Caesar
        numerals = [roman(p) for p in paragraphs if roman(p) and not ROMAN.fullmatch(p) and ROMAN.match(p).group().endswith(".")]
        chapters = len(numerals) > 1 and all(0 < b - a < 5 for a, b in zip(numerals, numerals[1:]))
        rows: list[tuple[str, str, list[Mark]]] = []
        waiting: list[Mark] = []                    # a chapter's number in a paragraph of its own
        for p in paragraphs:
            if roman(p) and (ROMAN.fullmatch(p) or chapters and ROMAN.match(p).group().endswith(".")):
                waiting = [Mark(0, (str(roman(p)),), "roman")]
                p = p[ROMAN.match(p).end():].strip()
                if not p:
                    continue
            head = self.heading(p)
            if head:
                rows.append(("h", head, []))
                continue
            words, marks = self.split(clean(p))
            if self.words.search(words):
                rows.append(("p", words, [*(m._replace(at=0) for m in waiting), *marks]))
                waiting = []
            elif marks:
                waiting += [m._replace(style="alone") for m in marks]
        if not any(kind == "p" for kind, *_ in rows):
            return Plain([], {}, False)
        every = [m for _, _, marks in rows for m in marks]
        if not every:
            return self.count(rows)
        self.place(rows, every)
        return self.cited(rows)

    def paragraphs(self, text: str) -> list[str]:
        """The paragraphs of a text: what's between blank lines, or without those, its lines, unless they're only
        what fits in a line. A line that starts with a number starts one too, and a heading is one."""
        lines = [l.strip() for l in text.splitlines()]
        full = [l for l in lines if l]
        each = "" not in lines[:-1] and (max(map(len, full), default=0) > 160
                                         or 2 * sum(bool(re.search(r"[.;·!?:][»”’\"')\]\d]*$", l)) for l in full) > len(full))
        out, joined, headed = [], "", False
        for line in lines:
            heading = line.startswith("#") or bool(DIVISION.match(line))
            starts = re.match(r"[\[(§]*\d", line) or roman(line) and (ROMAN.fullmatch(line) or
                                                                        ROMAN.match(line).group().endswith(".") and each)
            if joined and (not line or each or starts or heading or headed):
                out.append(joined)
                joined = ""
            headed = heading
            if re.search(r"\w-$", joined) and line:            # a word divided at the end of a line
                joined = joined[:-1] + line
            else:
                joined = f"{joined} {line}".strip()
        return [*out, joined] if joined else out

    def count(self, rows) -> Plain:
        """Number the paragraphs from 1."""
        out, n = [], 0
        for kind, words, _ in rows:
            n += kind == "p"
            out += [(str(n), "p", piece) for _, piece, _ in pieces(words, [])] if kind == "p" else [("", kind, words)]
        return Plain(out, {}, False)

    @staticmethod
    def place(rows, every: list[Mark]) -> None:
        """Give each number its whole cite: 2 is 1.2, in chapter 1."""
        rises = lambda ns: all(a < b for a, b in zip(ns, ns[1:]))       # noqa: E731
        dotted = any(len(m.cite) > 1 for m in every)
        levels: list[str] = []                      # the styles, the largest part's first
        if not dotted and not rises([m.n for m in every]):
            # "[1] 1 Gallia… 2 Hi omnes…": the larger part's go up from the beginning to the end, and the smaller part's
            # start again; if neither do, as in several books, there are fewer of the larger part's
            styles = {s: [m.n for m in every if m.style == s] for s in STYLES}
            levels = sorted((s for s in STYLES if styles[s]), key=lambda s: (
                not rises(styles[s]), 0 if rises(styles[s]) else len(styles[s])))
        level = {s: i for i, s in enumerate(levels)} if len(levels) > 1 else {}
        now: list[str] = []
        part, last = 1, 0
        restarts = not dotted and not level and any(b.n <= min(a.n, 2) for a, b in zip(every, every[1:]))
        for _, _, marks in rows:
            for k, m in enumerate(marks):
                if len(m.cite) > 1:
                    now = list(m.cite)
                elif dotted:
                    now = now[:-1] + [m.cite[0]]
                elif level:
                    now = [*now[:level[m.style]], *["1"] * (level[m.style] - len(now)), m.cite[0]]
                else:
                    part += restarts and m.n <= min(last, 2)
                    now = [str(part), m.cite[0]] if restarts else [m.cite[0]]
                last = m.n
                marks[k] = m._replace(cite=tuple(now))

    @staticmethod
    def cited(rows) -> Plain:
        """The passages, with the numbers they start with and those inside them."""
        out, sections, now = [], {}, None
        first = next(m for *_, marks in rows for m in marks)
        for kind, words, marks in rows:
            if kind == "h":
                out.append(("", "h", words))
                continue
            # of several at one place ("[1] 1"), the last says it all
            marks = [m for m, after in zip(marks, [*marks[1:], None]) if after is None or after.at > m.at]
            if now is None and (not marks or marks[0].at):      # it starts before the first number: a title, or section 1
                if first.n <= 1 and len(words) < HEADING and not marks:
                    out.append(("", "h", words))
                    continue
                now = (*first.cite[:-1], str(max(first.n - 1, 0)))
            # a chapter that starts without its first section's number, when others have one: 2, then 2.2, is 2.1
            marks = [m._replace(cite=(*m.cite, *["1"] * (len(after.cite) - len(m.cite))))
                     if after and after.cite[:len(m.cite)] == m.cite else m for m, after in zip(marks, [*marks[1:], None])]
            for at, piece, inside in pieces(words, marks):
                if inside and inside[0].at == at:
                    now, inside = inside[0].cite, inside[1:]
                if inside:
                    sections[len(out)] = [(m.at - at, m.cite[-1]) for m in inside]
                out.append((".".join(now), "p", piece))
                now = inside[-1].cite if inside else now
        return Plain(out, sections, True)


def pieces(text: str, marks: list[Mark]) -> list[tuple[int, str, list[Mark]]]:
    """A paragraph divided where something larger than a section starts inside it, and, if it's long, about every PIECE
    letters, at the start of a section or a sentence: [(where the piece starts, the piece, the marks in it)]."""
    ends = [m.at for m in marks if m.at] or [m.end() for m in SENTENCE_END.finditer(text)]
    cuts = {b.at for a, b in zip(marks, marks[1:]) if a.cite[:-1] != b.cite[:-1] and b.at}
    at = 0
    while len(text) - at > 1.5 * PIECE:
        nxt = min((c for c in cuts if c > at), default=None)
        if nxt is not None and nxt - at <= 1.5 * PIECE:
            at = nxt
            continue
        near = [e for e in ends if at < e < len(text)]
        if not near:
            break
        at = min(near, key=lambda e: abs(e - at - PIECE))
        cuts.add(at)
    edges = [0, *sorted(cuts), len(text)]
    return [(a, text[a:b].rstrip(), [m for m in marks if a <= m.at < b]) for a, b in zip(edges, edges[1:]) if text[a:b].strip()]
