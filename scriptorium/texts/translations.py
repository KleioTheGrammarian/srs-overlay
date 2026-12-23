"""English translations of the library's texts: which there are, and what in one goes with a place in the original.

The list (resources/translations/translations.json; the README there has its format) comes with the program; a
translation is downloaded when it's first opened (importing/translation_tei.py).

A translation has marks in it: "chapter 3 of book 1 starts here", or "line 33". Those say what goes with what. It's often
divided more coarsely than the original, by chapters and not sections, or by some thirty lines of a poem: then what goes
with a place is all of that, and only about where in it can be worked out."""
from __future__ import annotations

import bisect
import itertools
import json
import os
import re
from typing import NamedTuple

from scriptorium import paths
from scriptorium.texts.numbering import WORD, Numbering, Part, parts_of

LIST = os.path.join(paths.RESOURCES, "translations", "translations.json")
OWN_LINE = "own line"               # the unit of a number on a line of the translation: often its own count
HEADING = 400                       # letters: what's longer, before a part's first words, isn't its heading but an introduction
RUNS_ON = {"card", "line", "verse", OWN_LINE}       # units where 33 can be said of a poem that has no line 33, but a 34


class Listed(NamedTuple):
    """A translation there is of a text: its file in a collection (importing/sources.py), and whose it is. levels: how many
    levels of its numbers are the original's, if not all are: 1 for Pliny's Natural History, whose books are, but whose
    chapters an older edition counted. numbers: what the original calls those of its parts that it numbers otherwise
    ({"23": "22"} for the Psalms; see renumbering)."""
    urn: str
    source: str
    file: str                       # "tlg0012.tlg001.perseus-eng3"
    translator: str
    year: str
    levels: int = 0
    numbers: dict[str, str | None] | None = None

    def name(self) -> str:
        """What to call it: "A. T. Murray, 1924–1925"."""
        return ", ".join(filter(None, (self.translator or "Translator not named", self.year)))


class Block(NamedTuple):
    """A paragraph ("p"), a line of verse ("l"), who's speaking ("sp") or a heading ("h")."""
    kind: str
    text: str


class Mark(NamedTuple):
    """Where a part of the original starts in a translation: the numbered parts it's in, [(unit, number)] from the largest
    down to itself; the block, and the letter in it."""
    path: tuple[tuple[str, str], ...]
    block: int
    at: int


class Translation(NamedTuple):
    """A translation, as importing/translation_tei.py reads it."""
    blocks: list[Block]
    marks: list[Mark]
    about: dict


class Match(NamedTuple):
    """What goes with a place in the original: a passage of the translation, from (block, letter) up to (block, letter), and
    the first and last of the original's places it's the translation of. about: how far into the passage the place is,
    from 0 to 1."""
    start: tuple[int, int]
    end: tuple[int, int]
    first: int
    last: int
    about: float

    @property
    def exact(self) -> bool:
        """Whether it's that place's own, and not a longer passage's that the place is somewhere in."""
        return self.first == self.last


def renumbering(numbers: dict[str, str | None]) -> dict[str, str | None]:
    """The list's short way of writing it, in full: {"7.11-13": "7.1"} is {"7.11": "7.1", "7.12": "7.2", "7.13": "7.3"}. A
    part that's None there has a number that's of no use."""
    out: dict[str, str | None] = {}
    for its, new in numbers.items():
        m = re.fullmatch(r"(.*?)(\d+)-(\d+)", its)
        if not m:
            out[its] = new
            continue
        first, last = int(m[2]), int(m[3])
        above, start = re.fullmatch(r"(.*?)(\d+)", new).groups() if new else ("", "0")
        out.update({f"{m[1]}{n}": f"{above}{int(start) + n - first}" if new else None for n in range(first, last + 1)})
    return out


_NAME_ALONE = re.compile(r"[A-Z][A-Za-z]*(?: [A-Za-z]+){0,2}")


class Lined:
    """A translation lined up with a text, by the text's own numbers: `places` are those of the original's that the
    translation has a mark at, in order, and `starts` where those are in it."""

    def __init__(self, numbering: Numbering, translation: Translation, levels: int = 0,
                 numbers: dict[str, str | None] | None = None):
        """levels: how many levels of its numbers are the original's (0: all of them). numbers: which of them are other
        numbers there. See Listed."""
        self.numbering, self.translation = numbering, translation
        self._letters = [0, *itertools.accumulate(len(b.text) + 1 for b in translation.blocks)]     # before each block
        marks = [m for m in translation.marks if not levels or len(m.path) <= levels]
        self._sure = bool(numbers)                      # somebody has read it beside the original, then
        if numbers:
            marks = self._renumbered(marks, renumbering(numbers))
        self._run_on = self._running_on(marks)
        self._read(0)
        self._line_up_all(marks)
        # a level more at the top than the translation has: the volumes that a modern edition of Livy is in
        if len(self.places) < 0.5 * len(marks) and self._volumes():
            found = self.__dict__.copy()
            self._read(1)
            self._line_up_all(marks)
            if len(self.places) <= len(found["places"]):
                self.__dict__.update(found)

    @staticmethod
    def _renumbered(marks: list[Mark], numbers: dict[str, str | None]) -> list[Mark]:
        """The marks, by the numbers the original has for them."""
        out = []
        for m in marks:
            for i in range(len(m.path), 0, -1):
                its = ".".join(n for _, n in m.path[:i])
                if its in numbers:
                    if new := numbers[its]:
                        out.append(m._replace(path=((m.path[i - 1][0], new), *m.path[i:])))
                    break
            else:
                out.append(m)
        return out

    def _volumes(self) -> bool:
        """Whether the original's second numbers don't start again in each of its first: its books, in its volumes."""
        tops: dict[Part, set] = {}
        for parts in self.numbering.parts:
            if len(parts) > 2:
                tops.setdefault(parts[1], set()).add(parts[0])
        return len(set().union(*tops.values())) > 1 and all(len(its) == 1 for n, its in tops.items() if n[0] != WORD)

    def _read(self, skip: int):
        """The original's numbers, ready to be looked up, without the first `skip` levels of them."""
        self._skip = skip
        parts_of_all = [(parts[skip:], k) for k, parts in enumerate(self.numbering.parts) if len(parts) > skip]
        self._first: dict[tuple[Part, ...], int] = {}          # the first place whose number is this, or starts with it
        for parts, k in parts_of_all:
            for n in range(1, len(parts) + 1):
                self._first.setdefault(parts[:n], k)
        for parts, k in parts_of_all:
            for n in range(1, len(parts) + 1):
                last = parts[n - 1]
                if last[1] and last[0] != WORD:                 # 17a is also the start of 17
                    self._first.setdefault((*parts[:n - 1], (last[0], "")), k)
        self._in: dict[tuple[Part, ...], tuple[list, list]] = {}        # what's in each book: its numbers, and places
        for parts, k in sorted((parts, k) for parts, k in parts_of_all if parts[-1][0] != WORD):
            lasts, ks = self._in.setdefault(parts[:-1], ([], []))
            lasts.append(parts[-1])
            ks.append(k)
        # a play's lines count from its start to its end, in whatever act and scene (Plautus)
        lines = [(parts[-1], k) for parts, k in parts_of_all if len(parts) > 1 and parts[-1][0] != WORD]
        rising = sum(a[0] <= b[0] for a, b in zip(lines, lines[1:]))
        self._through: tuple[list, list] | None = None
        if len(self._in) > 3 and len({n for n, _ in lines}) > 0.9 * len(lines) and rising > 0.95 * len(lines):
            lines.sort()
            self._through = [n for n, _ in lines], [k for _, k in lines]

    def _line_up_all(self, marks: list[Mark]):
        own = [m for m in marks if m.path[-1][0] == OWN_LINE]
        self.places, self.starts = self._line_up([m for m in marks if m.path[-1][0] != OWN_LINE])
        if own and self._same_lines(own):
            self.places, self.starts = self._line_up(marks)

    # ------------------------------------------------------------ lining up
    @staticmethod
    def _running_on(marks: list[Mark]) -> set[str]:
        """The units whose numbers go on from one part to the next, and don't start again in each: sections, where every
        chapter goes on with the last one's."""
        seen: dict[tuple, dict[str, set]] = {}
        for m in marks:
            if len(m.path) > 1:
                (unit, n), above = m.path[-1], m.path[:-2]
                seen.setdefault((unit, above), {}).setdefault(n, set()).add(m.path[-2])
        again, total = {}, {}
        for (unit, _), numbers in seen.items():
            total[unit] = total.get(unit, 0) + len(numbers)
            again[unit] = again.get(unit, 0) + sum(len(its) > 1 for its in numbers.values())
        return {unit for unit, n in total.items() if n > 5 and again[unit] <= 0.05 * n}

    def place_of(self, path: tuple[tuple[str, str], ...]) -> int | None:
        """The place in the original where a part with these numbers starts."""
        unit, own = path[-1]
        above = [parts_of(n) for u, n in path[:-1] if u not in RUNS_ON]
        its = parts_of(own)
        if not its:
            return None
        # as it stands: 1.2.3. A page's part is in place of the page: 1.327a, in page 327 of book 1. So is a section that's
        # marked in a section, or whose number goes on from the last chapter's. (Otherwise 1.2.3, where the original has
        # only 1.2, isn't its 1.3: that mark is of no use)
        ways = [tuple(p for parts in above for p in parts) + its]
        if its[-1][1] or path[-2:-1] and path[-2][0] == unit or unit in self._run_on:
            ways += [tuple(p for parts in above[:n] for p in parts) + its for n in range(len(above) - 1, -1, -1)]
        for want in ways:
            if want in self._first:
                return self._first[want]
        if unit in RUNS_ON:
            for lasts, ks in [self._through] if self._through else [self._in.get(want[:-1], ((), ())) for want in ways]:
                i = bisect.bisect_left(lasts, its[-1])
                if i < len(ks):
                    return ks[i]
        return None

    def _line_up(self, marks: list[Mark]) -> tuple[list[int], list[tuple[int, int]]]:
        """The places in the original that the translation has a mark at, in order, and where those are in it. Where
        passages end is kept in _in_order."""
        found = [(k, (m.block, m.at)) for m in marks if (k := self.place_of(m.path)) is not None]
        depth = {(k, (m.block, m.at)): len(m.path) for m in marks if (k := self.place_of(m.path)) is not None}
        # the most of them that keep the original's order: a mark that would change it is a number misprinted
        tops: list[int] = []                    # the smallest place that a run of each length can end with
        ends: list[int] = []                    # and which of `found` that is
        before: list[int] = []
        for i, (k, _) in enumerate(found):
            j = bisect.bisect_right(tops, k)
            tops[j:j + 1], ends[j:j + 1] = [k], [i]
            before.append(ends[j - 1] if j else -1)
        keep, i = set(), ends[-1] if ends else -1
        while i >= 0:
            keep.add(i)
            i = before[i]
        kept = [found[i] for i in sorted(keep)]
        if self._sure or len({k for k, _ in kept}) < 0.6 * len({k for k, _ in found}):
            kept = found                                    # it has an order of its own (Cicero's letters, by their dates)
        else:                                               # or a part of it stands somewhere else (in Plutarch)
            has, run = {k for k, _ in kept}, []
            for i, (k, at) in enumerate([*found, (-1, (0, 0))]):
                if i < len(found) and i not in keep and (not run or run[-1][0] <= k):
                    run.append((k, at))
                else:
                    if len({k for k, _ in run} - has) > 3:
                        kept += [(k, at) for k, at in run if k not in has]
                    run = [(k, at)] if i < len(found) and i not in keep else []
        kept = sorted(kept, key=lambda x: x[0])
        places, starts, skipped = [], [], []
        for k, at in kept:
            if not places or places[-1] != k:
                places.append(k)
                starts.append(at)
            elif depth[k, at] > depth[k, starts[-1]] and self._far(starts[-1], at) > HEADING:
                skipped.append(starts[-1])              # "speech 1", its Argument, and then "section 1"
                starts[-1] = at
        self._in_order = sorted({*starts, *skipped})
        return places, starts

    def _far(self, a: tuple[int, int], b: tuple[int, int]) -> int:
        """How many letters there are from one place in the translation to another."""
        return self._letters[b[0]] + b[1] - self._letters[a[0]] - a[1]

    def _same_lines(self, own: list[Mark]) -> bool:
        """Whether the numbers on the translation's lines are the original's (a translation in prose, with every fifth line
        marked), and not its own count of its lines: then they're where its other marks say, or if it has none, every
        poem ends with the same number."""
        if len(self.places) > 2 * len({m.path[:-1] for m in own}):          # (enough of them to tell by)
            right = seen = 0
            for m in own:
                i = bisect.bisect_right(self.starts, (m.block, m.at)) - 1
                if i >= 0:
                    k, seen = self.place_of(m.path), seen + 1
                    end = self.places[i + 1] if i + 1 < len(self.places) else len(self.numbering.places)
                    right += k is not None and self.places[i] <= k < end
            return right >= 0.97 * seen > 0
        last: dict[tuple, int] = {}
        for m in own:
            n = parts_of(m.path[-1][1])
            if n and n[0][0] != WORD:
                last[m.path[:-1]] = max(last.get(m.path[:-1], 0), n[0][0])
        right = 0
        for path, n in last.items():
            lasts = self._in.get(tuple(p for unit, x in path if unit not in RUNS_ON for p in parts_of(x)), ([],))[0]
            right += bool(lasts) and lasts[-1][0] - 5 < n <= lasts[-1][0]
        return right >= 0.9 * len(last) > 0

    # ------------------------------------------------------------ asking
    def _book(self, k: int) -> Part | None:
        """The book a place is in, if the text is divided into any (and its lines don't count through them all)."""
        parts = self.numbering.parts[k][self._skip:]
        return parts[0] if len(parts) > 1 and not self._through else None

    def at(self, k: int) -> Match | None:
        """What goes with a place, by its number in the original's places. None if the translation hasn't got it: it's
        before anything with a mark, or in a book with none."""
        i = bisect.bisect_right(self.places, k) - 1
        if i < 0 or self._book(self.places[i]) != self._book(k):
            return None
        first, start = self.places[i], self.starts[i]
        last = (self.places[i + 1] if i + 1 < len(self.places) else len(self.numbering.places)) - 1
        while last > k and self._book(last) != self._book(first):
            last -= 1
        j = bisect.bisect_right(self._in_order, start)
        blocks = self.translation.blocks
        end = self._in_order[j] if j < len(self._in_order) else (len(blocks) - 1, len(blocks[-1].text))
        return Match(start, end, first, last, (k - first) / (last - first + 1))


    def passage(self, first: int, last: int) -> tuple[list[Block], Match] | None:
        """The translation of the original's places from `first` to `last`, as (its paragraphs or lines, what goes with
        them). Headings are left out. None if the translation hasn't got the first of them."""
        m = self.at(first)
        if m is None:
            return None
        end = self.at(last) if last > m.last else None
        if end is not None and end.end > m.end:
            m = m._replace(end=end.end, last=end.last, about=(first - m.first) / (end.last - m.first + 1))
        (b, at), (b2, at2) = m.start, m.end
        out = []
        for i in range(b, b2 + 1):
            kind, text = self.translation.blocks[i]
            text = text[at if i == b else 0:at2 if i == b2 else None].strip()
            if text and kind != "h":
                out.append(Block(kind, text))
        while len(out) > 1 and _NAME_ALONE.fullmatch(out[-1].text):     # who speaks next
            out.pop()
        return out, m


class Translations:
    """The list, read when it's first asked for."""

    def __init__(self, path: str = LIST):
        self.path = path
        self._texts: dict[str, list] | None = None

    def _read(self) -> dict[str, list]:
        if self._texts is None:
            try:
                with open(self.path, encoding="utf-8") as f:
                    self._texts = json.load(f)["texts"]
            except (OSError, ValueError, KeyError):
                self._texts = {}
        return self._texts

    def __len__(self) -> int:
        """How many texts have one."""
        return len(self._read())

    def texts(self) -> set[str]:
        """The texts that have one."""
        return set(self._read())

    def of(self, urn: str) -> list[Listed]:
        """The translations of a text, the one that lines up most closely first. Empty if there are none."""
        return [Listed(urn, *entry) for entry in self._read().get(urn, ())]


_shared: Translations | None = None


def shared() -> Translations:
    """The list the whole app uses."""
    global _shared
    if _shared is None:
        _shared = Translations()
    return _shared
