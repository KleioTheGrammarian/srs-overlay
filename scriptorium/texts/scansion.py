"""What metre a text is in, and how each of its lines scans (lang/meter.py and latin_meter.py do the work)."""
from __future__ import annotations

from scriptorium.lang import latin_meter, meter


class TextMetres:
    """The metre, or metres, of a text. False when it's prose, or verse that doesn't scan."""

    def __init__(self, passages, lang: str, verse: bool, lemmas: dict, page: tuple[int, int]):
        """page: the passages (from, to) you're looking at; a Latin text's first metres are taken from there."""
        self.passages, self.lang, self.verse, self.lemmas = passages, lang, verse, lemmas
        # names: the metre(s) the text is in, if it's verse that scans: worked out from a sample.
        # Latin is worked out poem by poem (Catullus and Horace change metre from one
        # poem to the next): names is then just the first metres found
        self._groups: dict[str, list[int]] = {}     # Latin: poem (or book) -> its lines
        self._group_of: dict[int, tuple[str, int]] = {}     # line -> (poem, place in it)
        self._group_metres: dict[str, list[str]] = {}
        if self.verse and self.lang == "la":
            for i, p in enumerate(self.passages):
                if p[2] == "l":
                    g = p[1].rsplit(".", 1)[0] if "." in p[1] else ""
                    self._group_of[i] = (g, len(self._groups.setdefault(g, [])))
                    self._groups[g].append(i)
            here = [self._group_of[i][0] for i in range(*page) if i in self._group_of]
            self.names = next((m for m in (self._metres_of(g) for g in
                                            list(dict.fromkeys(here + list(self._groups)[:3]))) if m), [])
        elif self.verse:
            self.names = meter.detect([p[3] for p in self.passages if p[2] == "l"])
        else:
            self.names = []
        self._scans: dict[int, meter.Scansion | None] = {}

    def scan(self, pidx: int, text: str):
        """How a line scans (meter.Scansion), or None when it fits no metre."""
        if pidx not in self._scans:
            if self.lang == "la":
                g, index = self._group_of.get(pidx, ("", 0))
                self._scans[pidx] = latin_meter.scan_line(self._marked(pidx), self._metres_of(g), index)
            else:
                self._scans[pidx] = meter.scan_line(text, self.names)
        return self._scans[pidx]

    def _marked(self, pidx: int) -> str:
        """A Latin line with the long vowels its words' headwords show (for scansion)."""
        _, _, _, text, toks = self.passages[pidx]
        return latin_meter.mark_line(text, [(s0, e0, self.lemmas.get(lid, ("",))[0])
                                            for s0, e0, lid, _ in toks])

    def _metres_of(self, group: str) -> list[str]:
        """A Latin poem's metres (or a book's), worked out the first time they're needed."""
        if group not in self._group_metres:
            self._group_metres[group] = latin_meter.detect([self._marked(i) for i in self._groups.get(group, [])])
        return self._group_metres[group]

    def __bool__(self) -> bool:
        return bool(self.names)

    def describe(self, page: tuple[int, int]) -> str:
        """The metre of the text (Latin: of the poems on this page)."""
        if self.lang != "la":
            return meter.describe(self.names)
        a, b = page
        names = []
        for g in dict.fromkeys(self._group_of[i][0] for i in range(a, b) if i in self._group_of):
            d = latin_meter.describe(self._metres_of(g))
            if d and d not in names:
                names.append(d)
        return " · ".join(names[:3])
