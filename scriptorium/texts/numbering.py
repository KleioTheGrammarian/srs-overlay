"""A text's own numbers: every line of a poem and every section of a prose work, in order, and which of them somebody
means who types "343a", "1.343a" or just "343"."""
from __future__ import annotations

import bisect
import re
from operator import eq
from typing import NamedTuple

from scriptorium.texts.passages import with_section

PART = re.compile(r"(\d+)(?:\s*([a-z])(?![a-z]))?|([^\W\d_]+)")      # 343a, 12, prologus
A_TO_E = str.maketrans("αβψδε", "abcde")        # what the same keys give with a Greek keyboard
WORD = -1                                       # instead of a number, in a part that's a word

Part = tuple[int, str]                          # 343a is (343, "a"), 12 is (12, ""), prologus is (WORD, "prologus")


class Place(NamedTuple):
    """A line or a section, and where it starts."""
    cite: str                                   # "1.343a"
    passage: int                                # which of the text's passages it's in
    at: int                                     # the letter of that passage


def parts_of(cite: str) -> tuple[Part, ...]:
    """A citation taken apart, from the book down: 1.343a is (1, ""), (343, "a")."""
    return tuple((int(n), letter) if n else (WORD, word)
                 for n, letter, word in PART.findall(cite.lower().translate(A_TO_E)))


def _means(typed: Part, part: Part) -> bool:
    """Whether what's typed can be short for a part of a citation: 343 for 343a, prol for prologus."""
    if typed[0] == WORD:
        return part[0] == WORD and part[1].startswith(typed[1])
    return typed == part or not typed[1] and typed[0] == part[0]


class Numbering:
    """The numbers of one text, as the library gives it (Library.passages, .sections)."""

    def __init__(self, passages: list, sections: dict | None = None):
        self.passages, self.places = passages, []
        seen = {""}
        for i, (seq, cite, kind, *_) in enumerate(passages):
            if kind not in ("p", "l"):
                continue
            inside = [(at, with_section(cite, n)) for at, n in (sections or {}).get(seq, ())]
            for at, number in [(0, cite), *inside]:
                if number not in seen:                      # a paragraph can go on with the last one's section
                    seen.add(number)
                    self.places.append(Place(number, i, at))
        self.cites = [p.cite for p in self.places]
        self.parts = [parts_of(c) for c in self.cites]
        self._words = {s for parts in self.parts for n, s in parts if n == WORD}

    def on_page(self, first: int, end: int) -> int:
        """The first place that starts in these passages (a page's), or the one they're in the middle of."""
        k = bisect.bisect_left(self.places, first, key=lambda p: p.passage)
        return k if k < len(self.places) and self.places[k].passage < end else max(k - 1, 0)

    def holding(self, passage: int, at: int) -> int:
        """The place that a letter of a passage is in: the last one that starts before it."""
        return max(bisect.bisect_right(self.places, (passage, at), key=lambda p: (p.passage, p.at)) - 1, 0)

    def find(self, typed: str, here: int = 0) -> tuple[int, bool] | None:
        """The place that's meant, as its number in `places`, and whether the text has it: if it doesn't, it's the
        last one before where it would be. None if the text has nothing like it.

        What isn't typed is taken from where you are (`here`, a place): in book 2 of the Iliad 103 is 2.103. A page
        of Plato's is found in any book."""
        want = self._wanted(typed)
        if not want or not self.places:
            return None
        n = len(want)

        def at_end(same) -> int | None:
            """The nearest place whose number ends with what's typed."""
            return self._nearest([k for k, parts in enumerate(self.parts) if len(parts) >= n
                                  and all(map(same, want, parts[-n:]))], here)

        def at_start(same) -> int | None:
            """The first place whose number starts with it: 1.2 is 1.2.1, in a text with three numbers to a place."""
            return next((k for k, parts in enumerate(self.parts) if len(parts) >= n and all(map(same, want, parts))),
                        None)

        def inside(same) -> int | None:
            """Where the nearest part of the text with that name starts: prologus is 3.prologus.1, in book 3."""
            has = [any(all(map(same, want, parts[i:])) for i in range(len(parts) - n + 1)) for parts in self.parts]
            return self._nearest([k for k, it in enumerate(has) if it and not (k and has[k - 1])], here)

        if want in self.parts:
            return self.parts.index(want), True
        ways = [(at_end, eq), (at_end, _means), (at_start, _means), (inside, _means)]
        if n > 1:                           # with a dot it's from the top: 2.3 is 2.3.1, not 1.2.3
            ways = [ways[2], ways[0], ways[1], ways[3]]
        for way, same in ways:
            found = way(same)
            if found is not None:
                return found, True
        if n > 1 and want[-1][1] and want[-1][0] != WORD:           # the wrong book: 2.343a
            return self.find("{}{}".format(*want[-1]), here)
        found = self._before(want, here)
        return None if found is None else (found, False)

    def meant(self, cite: str, here: int = 0) -> tuple[int, int] | None:
        """The places that a written reference means, the first and the last. There's no page that somebody's on to go by, so
        a number that's short for several is all of them from the top: Catullus 85 is that poem, 85.1 to 85.2, and not line 85
        of some other. The rest is as find() has it. None if the text has nothing like it."""
        want = self._wanted(cite)
        if want and want not in self.parts:
            its = [k for k, parts in enumerate(self.parts) if len(parts) >= len(want) and all(map(_means, want, parts))]
            if its:
                return its[0], its[-1]
        found = self.find(cite, here)
        return None if found is None else (found[0], found[0])

    def _wanted(self, typed: str) -> tuple[Part, ...]:
        """What's typed, taken apart. (A word that's in none of the text's numbers is only there to be polite: "line 20".)"""
        return tuple(p for p in parts_of(re.split("[–—-]", typed)[0])
                     if p[0] != WORD or any(w.startswith(p[1]) for w in self._words))

    def _nearest(self, found: list[int], here: int) -> int | None:
        """The one of these places that has most in common with where you are: the same book, the same chapter."""
        mine = self.parts[here]

        def apart(k: int) -> tuple[int, int]:
            shared = next((i for i, (a, b) in enumerate(zip(mine, self.parts[k])) if a != b), len(mine))
            return -shared, abs(k - here)

        return min(found, key=apart, default=None)

    def _before(self, want: tuple[Part, ...], here: int) -> int | None:
        """The last place before a number the text hasn't got, if it has a later one in the same book."""
        book = want[:-1] or self.parts[here][:-1]
        anywhere = len(want) == 1 and want[0][1]            # a page of Plato's
        near = [k for k, parts in enumerate(self.parts)
                if parts[-1][0] != WORD and (anywhere or parts[:-1] == book)]
        before = [k for k in near if self.parts[k][-1] < want[-1]]
        if want[-1][0] == WORD or not before or len(before) == len(near):
            return None
        return max(before, key=lambda k: self.parts[k][-1])

    def extent(self, k: int) -> list[tuple[int, int, int]]:
        """What a place covers, up to where the next one starts: [(passage, first letter, the one after its last)]."""
        cite, i, at = self.places[k]
        _, last, end = self.places[k + 1] if k + 1 < len(self.places) else ("", len(self.passages), 0)
        out = []
        for j in range(i, min(last + 1, len(self.passages))):
            _, its, kind, text, *_ = self.passages[j]
            if kind not in ("p", "l"):
                continue
            if j > i and its not in ("", cite):         # back at a number that the text had before
                break
            a, b = at if j == i else 0, end if j == last else len(text)
            if a < b:
                out.append((j, a, b))
        return out
