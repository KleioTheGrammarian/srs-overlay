"""A note set in a box of a given width, for the graph: each line's place, and each stretch of text in it. (The Notes tab has
Tk's own text box for that.) Lengths are in units, of which there's one to a pixel when nothing is zoomed, and whoever draws
it makes them larger or smaller.

lay_out() is given a function that measures text, so there's no window here."""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace

from scriptorium.notebook.markdown import BOLD, CODE, DONE, ITALIC, TODO, Block, Link, Run
from scriptorium.notebook.words import by_script

SMALL, BIG = 7, 8                                       # "levels" that aren't a heading's: small print, and a heading node
SIZES = {0: 11, 1: 20, 2: 16, 3: 14, 4: 12, 5: 11, 6: 11, SMALL: 9, BIG: 30}    # points, by level
GREEK_LARGER = 2                                        # Greek letters are smaller, for their size in points
UNIT = 96 / 72                                          # units a point
LINE = 1.5                                              # how high a line is, for its letters' size
QUOTE_IN, LIST_IN, CODE_IN = 18, 24, 10                 # how far in a quotation, a list and code go
GAP, NO_GAP, PAD, COLUMN_GAP = 9, 2, 5, 18              # over a paragraph; over one with no empty line before it; in a shade
OVER = {1: 14, 2: 12, 3: 10}                            # over a heading
LEAST_COLUMN = 40
NUMBER_IN = 34                                          # how far in a line of verse goes, for its number
NO_SOURCE = -10 ** 9                                    # a piece's `at`, where it's no part of the source
OVER_HIGH = 13                                          # how high what's written over a line is

Measure = Callable[[str, int, str, bool], float]        # (text, level, style, is it Greek?): how wide it is


@dataclass
class Piece:
    """A stretch of text in one style, on one line."""
    x: float
    text: str
    level: int = 0
    style: str = ""
    greek: bool = False
    look: str = ""                                      # what its colour says: dim, muted, link, nowhere, tag, program, call,
                                                        # or the colour itself (#RRGGBB);
                                                        # or that it's a picture, as wide as `w` and as high as its line
    link: Link | None = None
    latin: bool = False
    at: int = 0                                         # where it is in the source
    block: int = 0                                      # which of Page.texts it's from, and where in that it starts
    start: int = 0
    w: float = 0.0
    back: str = ""                                      # a colour behind it
    over: str = ""                                      # and what's over it (markdown.py: Run)


@dataclass
class Line:
    """A line of text: how far down it starts, how high it is, what's on it, and how much of it is for what's over the
    words."""
    y: float
    h: float
    pieces: list[Piece] = field(default_factory=list)
    over: float = 0.0


@dataclass
class Shade:
    """A box behind the text (a quotation, code), or with no height to speak of a rule."""
    x: float
    y: float
    w: float
    h: float
    rule: bool = False


@dataclass
class Page:
    """A note set in a width. `texts` has the words of each paragraph, for looking one up among the others."""
    lines: list[Line] = field(default_factory=list)
    shades: list[Shade] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    height: float = 0.0
    figures: list[tuple[float, float, float, float, object]] = field(default_factory=list)      # (x, y, how wide, how high, what)


def line_height(level: int) -> float:
    """How high a line of a level's text is."""
    return SIZES[level] * UNIT * LINE


def lay_out(blocks: Iterable[Block], width: float, measure: Measure, leads: Callable[[Link], bool] = lambda link: True,
            latin: Callable[[str, bool], bool] = lambda text, alone: False,
            picture: Callable[[Link], tuple[float, float] | None] = lambda link: None) -> Page:
    """Set a note's blocks in this width. `leads` says whether a link leads somewhere, `latin` whether a line is Latin, and
    `picture` how large a picture is, or None if it can't be shown."""
    return _Setter(max(40.0, width), measure, leads, latin, picture).set(blocks)


class _Setter:
    """Setting one note."""

    def __init__(self, width: float, measure: Measure, leads, latin, picture):
        self.width, self.measure, self.leads, self.latin, self.picture = width, measure, leads, latin, picture
        self.page = Page()
        self.y = 0.0
        self.band: tuple[str, float] = ("", 0.0)        # what's shaded just now, and where that began

    def set(self, blocks: Iterable[Block]) -> Page:
        """The page."""
        for b in blocks:
            self._block(b)
        self._shade("")
        self.page.height = self.y
        return self.page

    def _shade(self, band: str) -> bool:
        """Begin a shaded part, or end one. Whether anything changed."""
        was, top = self.band
        if band == was:
            return False
        if was:
            self.y += PAD
            self.page.shades.append(Shade(0, top, self.width, self.y - top))
        if band:
            self.y += 7 if self.y else 0
            self.band = band, self.y
            self.y += PAD
        else:
            self.band = "", 0.0
        return True

    def _block(self, b: Block):
        was = self.band[0]
        new = self._shade("quote" if b.quote else f"code{b.line}" if b.kind == "code" else "")
        left = QUOTE_IN * b.quote + LIST_IN * b.depth
        above = (0 if not self.y else OVER.get(b.level, 9)) if b.kind == "head" else GAP if b.gap else NO_GAP
        if new or not self.y:
            above = 7 if was and not self.band[0] else 0
        if b.kind == "rule":
            self.y += 8
            self.page.shades.append(Shade(left, self.y, self.width - left, 1, True))
            self.y += 8
            return
        self.y += above
        if b.kind == "figure":
            wide, high = b.figure.room(self.width - left)
            self.page.figures.append((left, self.y + 3, wide, high, b.figure))
            self.y += high + 6
            return
        if b.kind == "table":
            self._table(b, left)
            return
        if b.kind == "beside":
            self._beside(b.columns)
            return
        if b.kind == "line":
            self._verse(b)
            return
        level = b.level if b.kind == "head" else SMALL if b.kind in ("foot", "front") else 0
        look = "program" if b.kind == "code" else "muted" if b.kind == "front" or b.mark == DONE else "dim" if b.quote else ""
        if b.label and b.kind == "para":
            look = f"call {b.label}"
        marker = f"{b.label}." if b.kind == "foot" and b.label else b.mark
        left += LIST_IN * (b.kind == "foot") + CODE_IN * (b.kind == "code")
        words = "".join(r.text for r in b.runs)
        self.page.texts.append(words)
        at = 0
        for n, line in enumerate(lines_of(b.runs)):
            text = "".join(r.text for r in line)
            lead = 0 if b.kind == "code" else len(text) - len(text.lstrip(" \t"))
            la = b.kind not in ("code", "front") and self.latin("".join(r.text for r in line if not r.link), False)
            its = self._flow(line, left + lead * 6, self.width, level, look, la, at, lead)
            if n == 0 and marker:
                tick = Link("tick", str(b.line)) if marker in (TODO, DONE) else None
                its[0].pieces.insert(0, Piece(max(0, left - LIST_IN), marker, level, "", False, "" if tick else "muted", tick,
                                              block=len(self.page.texts) - 1))
            self._add(its)
            at += len(text) + 1
        self.y += 3 if b.kind == "head" else 0

    def _verse(self, b: Block):
        """A line of verse, with its number, if it's to have one, in the margin."""
        self.page.texts.append(b.text)
        its = self._flow(b.runs, NUMBER_IN, self.width, 0, "", self.latin("".join(r.text for r in b.runs), False))
        for line in its[1:]:                            # (what goes on in a second line is set in)
            for p in line.pieces:
                p.x += LIST_IN if p.x + p.w + LIST_IN <= self.width else 0
        if b.mark:
            wide = self.measure(b.mark, SMALL, "", False)
            its[0].pieces.insert(0, Piece(max(0.0, NUMBER_IN - 10 - wide), b.mark, SMALL, "", False, "muted",
                                          block=len(self.page.texts) - 1, start=-len(b.mark), at=NO_SOURCE, w=wide))
        self._add(its)

    def _beside(self, columns: list[list[Block]]):
        """Columns of blocks beside each other, as wide as each other."""
        wide, top, high = (self.width - COLUMN_GAP * (len(columns) - 1)) / len(columns), self.y, 0.0
        lines = []
        for n, blocks in enumerate(columns):
            its = _Setter(wide, self.measure, self.leads, self.latin, self.picture).set(blocks)
            left, texts = n * (wide + COLUMN_GAP), len(self.page.texts)
            for line in its.lines:
                line.y += top
                for p in line.pieces:
                    p.x, p.block = p.x + left, p.block + texts
            self.page.shades += [replace(s, x=s.x + left, y=s.y + top) for s in its.shades]
            self.page.texts += its.texts
            self.page.figures += [(x + left, y + top, *more) for x, y, *more in its.figures]
            lines += its.lines
            high = max(high, its.height)
        self.page.lines += sorted(lines, key=lambda line: line.y)
        self.y = top + high

    def _add(self, lines: list[Line]):
        for line in lines:
            line.y = self.y
            self.y += line.h
        self.page.lines += lines

    def _flow(self, runs: list[Run], left: float, right: float, level: int, look: str, la: bool, at: int = 0, skip: int = 0
              ) -> list[Line]:
        """Some text on as many lines as it takes between these sides. `at` is where it is among its paragraph's words, and
        `skip` how many letters at its start are left out."""
        high = line_height(level)
        over = OVER_HIGH if any(r.over for r in runs) else 0
        high += over
        lines, x = [Line(0, high, [], over)], left
        for atom in self._atoms(runs, level, look, la, at, skip):
            size = self.picture(atom[0].link) if atom[0].link is not None and atom[0].link.kind == "image" else None
            if size is not None:                        # on a line of its own
                lines, x = self._pictured(lines, atom[0], size, left, right, high)
                continue
            wide = sum(p.w for p in atom)
            tail = atom[-1]
            bare = wide - tail.w + self._wide(tail, tail.text.rstrip())     # (spaces may hang over the side)
            if x > left and x + bare > right:
                lines.append(Line(0, high, [], over))
                x = left
            if left + bare > right:
                atom = self._cut(atom, right - left)
            for p in atom:
                if x > left and x + p.w > right and p is not atom[0] and left + bare > right:
                    lines.append(Line(0, high, [], over))
                    x = left
                row = lines[-1].pieces
                last = row[-1] if row else None
                p.x = x
                x += p.w
                if last is not None and last.block == p.block and last.start + len(last.text) == p.start and (
                        last.style, last.greek, last.look, last.link, last.latin, last.back) == (
                        p.style, p.greek, p.look, p.link, p.latin, p.back) and not last.over and not p.over:
                    last.text += p.text
                    last.w += p.w
                else:
                    row.append(p)
        if len(lines) > 1 and not lines[-1].pieces:     # (after a picture there was nothing more)
            del lines[-1]
        return lines

    @staticmethod
    def _pictured(lines: list[Line], p: Piece, size: tuple[float, float], left: float, right: float, high: float
                  ) -> tuple[list[Line], float]:
        """The lines with a picture after them, as large as it is or as there's room for, or as wide as its link says.
        (Its name can be several words: the others are left out.)"""
        last = next((line.pieces[-1] for line in reversed(lines) if line.pieces), None)
        if last is not None and last.link is p.link and last.look == "picture":
            return lines, left
        said = p.link.part.split("x")[0]
        wide = min(right - left, float(said) if said.isdigit() and int(said) else size[0])
        p.x, p.w, p.look = left, max(8.0, wide), "picture"
        if lines[-1].pieces:
            lines.append(Line(0, high))
        lines[-1].h, lines[-1].pieces = p.w * size[1] / size[0] + 8, [p]
        return [*lines, Line(0, high)], left

    def _wide(self, p: Piece, text: str) -> float:
        return self.measure(text, p.level, p.style, p.greek) if text else 0.0

    def _atoms(self, runs: list[Run], level: int, look: str, la: bool, at: int, skip: int) -> Iterable[list[Piece]]:
        """The text in parts that can't be broken: a word, with the comma after it, though that's in another style."""
        atom: list[Piece] = []
        block = len(self.page.texts) - 1
        for r in runs:
            its_look, its_level = look, level
            if r.link is not None:
                its_look = "tag" if r.link.kind == "tag" else "link" if self.leads(r.link) else "nowhere"
                its_level = SMALL if r.link.kind == "foot" else level
            its_look = r.look or its_look
            latin = la or ITALIC in r.style and r.link is None and self.latin(r.text, True)
            source = r.at
            for part, greek in by_script(r.text) if CODE not in r.style else ((r.text, False),):
                for m in re.finditer(r"\S+[^\S\n]*|\s+", part):
                    word = m.group()
                    if skip:
                        cut = min(skip, len(word))
                        skip, word = skip - cut, word[cut:]
                        at, source = at + cut, source + cut
                        if not word:
                            continue
                    p = Piece(0, word, its_level, r.style, greek, its_look, r.link, latin, source, block, at, 0.0, r.back,
                              r.over)
                    p.w = self._wide(p, word)
                    at, source = at + len(word), source + len(word)
                    atom.append(p)
                    if word[-1].isspace():
                        yield atom
                        atom = []
        if atom:
            yield atom

    def _cut(self, atom: list[Piece], room: float) -> list[Piece]:
        """A word that's wider than a line, cut to fit."""
        out = []
        for p in atom:
            while p.w > room and len(p.text) > 1:
                n = max(1, min(len(p.text) - 1, int(len(p.text) * room / p.w)))
                while n > 1 and self._wide(p, p.text[:n]) > room:
                    n -= 1
                head = replace(p, text=p.text[:n])
                head.w = self._wide(head, head.text)
                out.append(head)
                p = replace(p, text=p.text[n:], at=p.at + n, start=p.start + n)
                p.w = self._wide(p, p.text)
            out.append(p)
        return out

    def _table(self, b: Block, left: float):
        """A table: each column as wide as it needs, or if there isn't room, sharing it out, with the cells on several
        lines."""
        rows = [[[replace(r, style=r.style + BOLD * (n == 0 and BOLD not in r.style)) for r in cell] for cell in row]
                for n, row in enumerate(b.rows)]
        need = [max(sum(self.measure(part, 0, r.style, greek) for r in row[i] for part, greek in by_script(r.text))
                    for row in rows) + 1 for i in range(len(b.sides))]
        room = self.width - left - COLUMN_GAP * (len(need) - 1)
        longest = [max((sum(p.w for p in atom) for row in rows for atom in self._atoms(row[i], 0, "", False, 0, 0)),
                       default=0) + 1
                   for i in range(len(b.sides))]
        widths = _shared(need, room, longest)
        for n, row in enumerate(rows):
            if n == 0 and not any(r.text.strip() for cell in row for r in cell):        # (a table without a heading)
                continue
            columns, x = [], left
            for cell, wide, side in zip(row, widths, b.sides):
                text = "".join(r.text for r in cell)
                self.page.texts.append(text)
                its = self._flow(cell, 0, wide, 0, "", self.latin("".join(r.text for r in cell if not r.link), False))
                for line in its:
                    used = sum(p.w for p in line.pieces)
                    shift = x + (wide - used) * {"left": 0, "center": .5, "right": 1}[side]
                    for p in line.pieces:
                        p.x += shift
                columns.append(its)
                x += wide + COLUMN_GAP
            for k in range(max(map(len, columns))):
                self._add([Line(0, line_height(0), [p for its in columns if k < len(its) for p in its[k].pieces])])
            if n == 0:
                self.y += 2
                self.page.shades.append(Shade(left, self.y, min(self.width - left, x - COLUMN_GAP - left), 1, True))
            self.y += 3


def _shared(need: list[float], room: float, longest: list[float] | None = None) -> list[float]:
    """How wide each column is: as it needs, or if that's more than there's room for, the widest give way, but no more than
    to their `longest` word if all of those fit."""
    if sum(need) <= room:
        return need
    if longest is not None and sum(longest) <= room:
        more = _shared([a - b for a, b in zip(need, longest)], room - sum(longest))
        return [a + b for a, b in zip(longest, more)]
    widths, room = [0.0] * len(need), max(room, LEAST_COLUMN * len(need) if longest is not None else 0)
    left = sorted(range(len(need)), key=lambda i: need[i])
    while left:
        share = room / len(left)
        i = left.pop(0)
        widths[i] = min(need[i], share)
        room -= widths[i]
    return widths


def lines_of(runs: list[Run]) -> list[list[Run]]:
    """Runs cut into lines."""
    out: list[list[Run]] = [[]]
    for r in runs:
        at = r.at
        for n, part in enumerate(r.text.split("\n")):
            if n:
                out.append([])
            if part:
                out[-1].append(replace(r, text=part, at=at))
            at += len(part) + 1
    return out
