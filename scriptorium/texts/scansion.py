"""What metre a text is in, and how each of its lines scans (lang/meter.py, lyric.py and latin_meter.py do the work)."""
from __future__ import annotations

import os
import re
from functools import lru_cache

from scriptorium import paths
from scriptorium.lang import latin_meter, lyric, meter
from scriptorium.lang.languages import LANG_NAMES

LENGTHS = os.path.join(paths.RESOURCES, "lengths")


@lru_cache(maxsize=None)
def lengths(lang: str, folder: str = LENGTHS) -> dict[str, str]:
    """The vowels whose length other verse has shown: {"headword|letters up to the vowel>the next one": "L" or "S"}, as
    lang/lyric.py asks for them. Empty if there's no list (resources/lengths/README.md)."""
    out: dict[str, str] = {}
    try:
        with open(os.path.join(folder, LANG_NAMES[lang].lower() + ".tsv"), encoding="utf-8") as f:
            for line in f:
                key, *groups = line.rstrip("\n").split("\t")
                for length, group in zip((meter.LONG, meter.SHORT), groups):
                    out.update((f"{key}|{x}", length) for x in group.split())
    except OSError:
        pass
    return out


class TextMetres:
    """The metre, or metres, of a text. False when it's prose, or verse that doesn't scan. This one never does:
    it's for prose, and for a language whose metres the app doesn't know."""
    by_page = False                 # does describe() depend on the page?

    def __init__(self, passages, lemmas: dict, page: tuple[int, int], morphs: dict | None = None):
        """page: the passages (from, to) you're looking at. lemmas and morphs are the library's."""
        self.passages, self.lemmas, self.morphs = passages, lemmas, morphs or {}
        self.names: list[str] = []                  # the metre(s) the text is in, worked out from a sample
        self._scans: dict[int, meter.Scansion | None] = {}

    def scan(self, pidx: int, text: str):
        """How a line scans (meter.Scansion), or None when it fits no metre."""
        if pidx not in self._scans:
            self._scans[pidx] = self._scan(pidx, text)
        return self._scans[pidx]

    def _scan(self, pidx: int, text: str):
        return None

    def __bool__(self) -> bool:
        return bool(self.names)

    def marked(self, pidx: int) -> str:
        """A line as it's scanned: with what the words' headwords say of its vowels, letter for letter as long as it is."""
        return self.passages[pidx][3]

    def metres_at(self, pidx: int) -> list[str]:
        """The metres a line may be in, by their names in its language's METRES."""
        return self.names

    def heading(self, pidx: int) -> str:
        """What to write beside a line where a sung metre begins, or ""."""
        return ""

    def describe(self, page: tuple[int, int]) -> str:
        """The metre of the text, or of what's on this page."""
        return ""


class GreekMetres(TextMetres):
    """The same metre, or metres, for a whole text; but the sung lines of a play, and a text whose lines aren't in any of
    them, are read an ode at a time (lang/lyric.py)."""

    def __init__(self, passages, lemmas, page, morphs=None):
        super().__init__(passages, lemmas, page, morphs)
        self._lines = [i for i, p in enumerate(passages) if p[2] == "l"]
        self._at = {pidx: n for n, pidx in enumerate(self._lines)}
        self._spoken: dict[int, meter.Scansion | None] = {}
        self._sung: dict[int, meter.Scansion] = {}
        self._shared: dict[int, bool] = {}
        self.names = meter.detect([passages[i][3] for i in self._lines]) or self._other()

    def _other(self) -> list[str]:
        """What a text is that isn't mostly in one metre: a play with much song or many kinds of line (Aristophanes), sung
        verse (Pindar), or neither: psalms and other prose set in lines are none of these."""
        its = [n for n, i in enumerate(self._lines) if ". ." not in self.passages[i][3]]
        if any(p[2] == "sp" for p in self.passages):
            some = its[::max(1, len(its) // SAMPLE)]
            if sum(meter.scan(self.passages[self._lines[n]][3], meter.TRIMETER) is not None for n in some) >= PLAY * len(some) > 0:
                return ["trimeter"]
        if len(its) < 10:
            return []
        self.names = ["song"]
        some = its if len(its) <= SAMPLE else [n for part in range(4) for n in its[part * (len(its) - 30) // 3:][:30]]
        return ["song"] if sum(self._kind(n) != "" for n in some) >= SUNG * len(some) else []

    def _scan(self, pidx, text):
        if self.names[:1] not in (["trimeter"], ["song"]):
            return meter.scan_line(text, self.names)
        n = self._at.get(pidx)
        if n is None:
            return None
        if not self._is_sung(n):
            return self._as_spoken(n)               # None for a part of a line that two share
        if n not in self._sung:
            self._read_ode(n)
        return self._sung[n]

    def _as_spoken(self, n: int) -> meter.Scansion | None:
        """The nth line as one of the text's spoken metre."""
        if n not in self._spoken:
            self._spoken[n] = meter.scan(self.passages[self._lines[n]][3], meter.TRIMETER) if self.names == ["trimeter"] else None
        return self._spoken[n]

    def _in_a_spoken_line(self, n: int) -> bool:
        """Whether the nth line is only a part of one, which other speakers have the rest of (591 and 591b), and the whole of it
        scans as speech."""
        if n not in self._shared:
            first = last = n
            number = self._number(n)
            while first > 0 and number and self._number(first - 1) == number:
                first -= 1
            while last + 1 < len(self._lines) and number and self._number(last + 1) == number:
                last += 1
            whole = " ".join(self.passages[self._lines[m]][3] for m in range(first, last + 1))
            its = first < last and self.names == ["trimeter"] and meter.scan(whole, meter.TRIMETER) is not None
            self._shared.update(dict.fromkeys(range(first, last + 1), its))
        return self._shared[n]

    def _number(self, n: int) -> str:
        """The nth line's number, without the letter that a part of a line has after it."""
        return PART.sub("", self.passages[self._lines[n]][1])

    def _is_speech(self, n: int) -> bool:
        """Whether the nth line can be a spoken one, or a part of one."""
        return self._as_spoken(n) is not None or self._in_a_spoken_line(n)

    def _is_sung(self, n: int) -> bool:
        """Whether the nth line is a sung one: it doesn't scan as speech, or only seems to, beside one that doesn't."""
        if not self._is_speech(n):
            return True
        beside = any(0 <= m < len(self._lines) and not self._is_speech(m) for m in (n - 1, n + 1))
        return beside and not self._in_a_spoken_line(n) and not lyric.spoken(*self._words(n), lengths("grc"))

    def words(self, pidx: int) -> tuple[str, list[lyric.Known]]:
        """A line and what the library knows of its words."""
        return self._words(self._at[pidx])

    def _words(self, n: int) -> tuple[str, list[lyric.Known]]:
        """The nth line and what the library knows of its words."""
        _, _, _, text, toks = self.passages[self._lines[n]]
        out = []
        for start, end, lid, mid in toks:
            _, key, pos = self.lemmas.get(lid, ("", "", ""))
            pos, feats = self.morphs.get(mid, (pos, ""))
            out.append(lyric.Known(start, end, key, pos, feats))
        return text, out

    def _read_ode(self, n: int):
        """Read the sung lines that the nth is among."""
        first = last = n
        while first > 0 and n - first < ODE and self._is_sung(first - 1):
            first -= 1
        while last + 1 < len(self._lines) and last - n < ODE and self._is_sung(last + 1):
            last += 1
        its = [lyric.candidates(*self._words(m), lengths("grc")) or [None] for m in range(first, last + 1)]
        for m, sc in zip(range(first, last + 1), lyric.settle(its)):
            self._sung.setdefault(m, sc)

    def describe(self, page):
        """The metre of the text."""
        return "Sung verse" if self.names == ["song"] else meter.describe(self.names)

    def heading(self, pidx):
        """The kind of metre a sung line is in, if the last line of the ode before it that has a name isn't in it too."""
        kind, n = self._kind(self._at.get(pidx, 0)), self._at.get(pidx, 0)
        for m in range(n - 1, max(-1, n - ODE), -1) if kind else ():
            if not self._is_sung(m):
                break
            if (before := self._kind(m)):
                return "" if before == kind else lyric.HEADINGS[kind]
        return lyric.HEADINGS.get(kind, "")

    def _kind(self, n: int) -> str:
        i = self._lines[n]
        return lyric.kind_of(self.scan(i, self.passages[i][3]))


class LatinMetres(TextMetres):
    """Worked out poem by poem: Catullus and Horace change metre from one poem to the next. names is then just the
    first metres found, from the page you're looking at if it has any."""
    by_page = True

    def __init__(self, passages, lemmas, page, morphs=None):
        super().__init__(passages, lemmas, page, morphs)
        self._groups: dict[str, list[int]] = {}     # poem (or book) -> its lines
        self._group_of: dict[int, tuple[str, int]] = {}     # line -> (poem, place in it)
        self._group_metres: dict[str, list[str]] = {}
        for i, p in enumerate(passages):
            if p[2] == "l":
                g = p[1].rsplit(".", 1)[0] if "." in p[1] else ""
                self._group_of[i] = (g, len(self._groups.setdefault(g, [])))
                self._groups[g].append(i)
        here = [self._group_of[i][0] for i in range(*page) if i in self._group_of]
        self.names = next((m for m in (self._metres_of(g) for g in
                                        list(dict.fromkeys(here + list(self._groups)[:3]))) if m), [])

    def _scan(self, pidx, text):
        g, index = self._group_of.get(pidx, ("", 0))
        return latin_meter.scan_line(self.marked(pidx), self._metres_of(g), index)

    def metres_at(self, pidx):
        """Those of its poem."""
        return self._metres_of(self._group_of[pidx][0])

    def marked(self, pidx):
        """A line with the long vowels its words' headwords show."""
        _, _, _, text, toks = self.passages[pidx]
        return latin_meter.mark_line(text, [(s0, e0, self.lemmas.get(lid, ("",))[0])
                                            for s0, e0, lid, _ in toks])

    def _metres_of(self, group: str) -> list[str]:
        """A poem's metres (or a book's), worked out the first time they're needed."""
        if group not in self._group_metres:
            self._group_metres[group] = latin_meter.detect([self.marked(i) for i in self._groups.get(group, [])])
        return self._group_metres[group]

    def describe(self, page):
        """The metres of the poems on this page."""
        a, b = page
        names = []
        for g in dict.fromkeys(self._group_of[i][0] for i in range(a, b) if i in self._group_of):
            d = latin_meter.describe(self._metres_of(g))
            if d and d not in names:
                names.append(d)
        return " · ".join(names[:3])


PART = re.compile(r"(?<=\d)[a-z]$")
ODE = 60                        # lines read at once, each way: enough for any metre to show
SAMPLE = 120                    # lines looked at to tell what a text is
PLAY, SUNG = 0.25, 0.1          # the share of trimeters that makes a play one, and of lines in a named metre that makes song
METRES = {"grc": GreekMetres, "la": LatinMetres}        # TextMetres itself: none that the app knows


def text_metres(passages, lang: str, verse: bool, lemmas: dict, page: tuple[int, int], morphs: dict | None = None) -> TextMetres:
    """The metres of a text in this language. page: see TextMetres."""
    return (METRES[lang] if verse else TextMetres)(passages, lemmas, page, morphs)
