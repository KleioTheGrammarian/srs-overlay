"""Lines of verse from your texts to scan yourself: the Practice page's Scansion tab.

Only lines that the app is sure of are asked: they fit their metre without anything rare, no other reading of them comes
near, and what's known of their words agrees. So a right answer isn't marked wrong because the app misread the line."""
from __future__ import annotations

import json
import random
import sqlite3
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import cached_property

from scriptorium.lang import lyric, meter, scan_help
from scriptorium.lang.languages import LANGUAGES
from scriptorium.texts.scansion import GreekMetres, TextMetres, lengths, text_metres

SIZE = 8                        # lines in a round
MARK, FEET = "mark", "feet"     # the two ways to practise
WAYS = {MARK: "Mark long and short", FEET: "Choose the feet"}
# the metres to choose from -> what each is called in a language, and the names its lines have
KINDS = {
    "hexameter": {"grc": "Hexameter", "la": "Hexameter"},
    "pentameter": {"grc": "Pentameter", "la": "Pentameter"},
    "iambic": {"grc": "Iambic trimeter", "la": "Iambic senarius"},
    "lyric": {"la": "Catullus's and Horace's metres"},
}
WITH_FEET = ("hexameter", "pentameter")         # those with feet that can be one thing or another
KIND_OF = {"Dactylic hexameter": "hexameter", "Elegiac pentameter": "pentameter", "Iambic trimeter": "iambic",
           "Iambic senarius": "iambic"}
SURE, MARGIN = 1.3, 0.8         # what a line may cost at most, and how far off the next reading of it must be
WINDOW, FROM_ONE = 60, 3        # lines looked at together, and how many of them can be asked
TRIES = 60


@dataclass(frozen=True)
class Line:
    """A line to scan. marked: as it's scanned, with the long vowels its headwords show (Latin)."""
    urn: str
    seq: int
    cite: str
    lang: str
    text: str
    marked: str
    scansion: meter.Scansion

    @property
    def kind(self) -> str:
        """Which of KINDS it's one of."""
        return KIND_OF.get(self.scansion.metre.name, "lyric")

    @cached_property
    def either(self) -> set[int]:
        """The syllables that may be long or short."""
        return scan_help.free(self.marked, self.lang, self.scansion)

    @cached_property
    def feet(self) -> list[int]:
        """The feet that can be a dactyl or a spondee; none in a metre that isn't made of them."""
        return [i for i, slot in enumerate(self.scansion.metre.slots) if {p for p, _ in slot} == {"LSS", "LL"}]

    def foot(self, i: int) -> str:
        """A foot's lengths: "LSS", "LL"."""
        return "".join(s.length for s in self.scansion.syllables if s.slot == i)

    def right(self, k: int, length: str) -> bool:
        """Whether a syllable is as long as the answer says."""
        return k in self.either or self.scansion.syllables[k].length == length

    def why(self, k: int) -> str:
        """Why the kth syllable is long or short."""
        return scan_help.why(self.marked, self.lang, self.scansion, k)


def sure(metres: TextMetres, pidx: int, lang: str) -> meter.Scansion | None:
    """How a line scans, if there's no doubt about it."""
    text = metres.passages[pidx][3]
    sc = metres.scan(pidx, text)
    if sc is None or not sc.metre.name or lyric.kind_of(sc) or sc.cost > SURE:
        return None
    if any(ch in text for ch in "[]<>†…*"):
        return None
    if scan_help.margin(metres.marked(pidx), lang, sc, metres.metres_at(pidx)) < MARGIN:
        return None
    if isinstance(metres, GreekMetres) and not lyric.agrees(*metres.words(pidx), lengths(lang), sc):
        return None
    return sc


def verse(db: sqlite3.Connection, lang: str) -> list[tuple[str, int, int, int]]:
    """[(urn, how many lines, the first one's seq, the last one's)] for your texts in verse in a language."""
    mark = f":{LANGUAGES[lang].namespace}:"
    return [r for r in db.execute("SELECT urn, COUNT(*), MIN(seq), MAX(seq) FROM passages WHERE kind = 'l' GROUP BY urn")
            if mark in r[0] and r[1] >= 4]


def lines(path: str, lang: str, kinds: set[str], way: str, lemmas: dict, morphs: dict, size: int = SIZE,
          stopped: Callable[[], bool] = lambda: False, rng: random.Random | None = None) -> Iterator[Line]:
    """Lines to scan, from anywhere in your verse: fewer than asked for, or none, if there aren't that many. kinds: some of
    KINDS, or none for all of them. lemmas and morphs are the library's. For a thread: it opens the library itself."""
    rng = rng or random.Random()
    db = sqlite3.connect(f"file:{path.replace(chr(92), '/')}?mode=ro", uri=True, timeout=15)
    try:
        works, asked, found = verse(db, lang), set(), 0
        for _ in range(TRIES if works else 0):
            if stopped() or found >= size:
                return
            urn, n, first, last = rng.choices(works, [r[1] ** 0.5 for r in works])[0]
            at = rng.randint(first, max(first, last - WINDOW))
            rows = [(seq, cite or "", kind, text, json.loads(toks)) for seq, cite, kind, text, toks in db.execute(
                "SELECT seq, cite, kind, text, toks FROM passages WHERE urn = ? AND seq BETWEEN ? AND ? ORDER BY seq",
                (urn, at, at + WINDOW))]
            metres = text_metres(rows, lang, True, lemmas, (0, len(rows)), morphs)
            its = [i for i, r in enumerate(rows) if r[2] == "l" and (urn, r[0]) not in asked] if metres else []
            rng.shuffle(its)
            here = 0
            for i in its:
                if stopped() or here >= FROM_ONE or found >= size:
                    break
                sc = sure(metres, i, lang)
                if sc is None:
                    continue
                seq, cite, _, text, _ = rows[i]
                line = Line(urn, seq, cite, lang, text, metres.marked(i), sc)
                if (not kinds or line.kind in kinds) and (way == MARK or line.feet):
                    asked.add((urn, seq))
                    here, found = here + 1, found + 1
                    yield line
    finally:
        db.close()
