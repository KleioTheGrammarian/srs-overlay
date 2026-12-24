"""Words of like meaning, as far as the dictionaries' English tells: ἔρως, φιλία, στοργή, ἀγάπη.

Each headword has the short meanings the dictionaries give it ("love; affection"). Two words are alike by the meanings they
share: one that few words have counts for more than one that many do, and the first a dictionary gives for more than its last.
So it's a list to choose from, and no thesaurus: English has one word for things that Greek and Latin keep apart, and the
other way round."""
from __future__ import annotations

import math
import re
import sqlite3
from collections import Counter, defaultdict
from typing import NamedTuple

from scriptorium.lang.languages import match_key
from scriptorium.texts.profiles import Profiles

# words of a meaning that say nothing by themselves
EMPTY = frozenset((
    "a an the of to in on at by for from with and or be is are as it its one ones oneself one's self that "
    "which who whom this any some also esp like sth sb so not no up out into off over what than was were "
    "been have has had do does made make get very much more most kind sort name used etc cf see v i e g "
    "through said persons person things thing place man men").split())
FIRST = 6                                               # meanings of each word that are looked at
RARE = 4                                                # texts of the catalogue: a word in fewer than this isn't offered


class Like(NamedTuple):
    """A word of like meaning: how like, from 0 to 1, how many of the catalogue's texts have it, and the meanings shared."""
    word: str
    alike: float
    texts: int
    shared: tuple[str, ...]


def senses(gloss: str) -> list[str]:
    """The meanings in a dictionary's short one, plainly: "to be angry, rage (at)" is ["angry", "rage"]."""
    gloss = re.sub(r"\([^()]*\)|\[[^\[\]]*\]", " ", gloss.casefold())
    out = []
    for part in re.split(r"[,;:/.]", gloss):
        if part.isascii():
            words = [w for w in re.findall(r"[a-z'-]+", part) if w not in EMPTY and len(w) > 2]
            if 0 < len(words) <= 3:
                out.append(" ".join(words))
    return list(dict.fromkeys(out))


class Meanings:
    """A language's words by their meanings. Making one reads the whole dictionary, which takes a second or so: it's for the
    background."""

    def __init__(self, path: str, lang: str, folder: str = ""):
        self.lang = lang
        db = sqlite3.connect(path, timeout=15)
        try:
            db.execute("PRAGMA query_only = 1")
            rows = db.execute("SELECT key, head, gloss, rank FROM shortdefs").fetchall()
            rows += db.execute("SELECT key, head, gloss, 30 FROM entries WHERE gloss IS NOT NULL AND gloss != ''").fetchall()
        finally:
            db.close()
        its = Profiles(lang, folder)
        try:
            self.texts = {u[2:]: n for u, n in its.db.execute("SELECT unit, texts FROM words")
                          if u.startswith("L:")} if its.db is not None else {}
        finally:
            its.close()
        self.heads: dict[str, str] = {}
        self.of: dict[str, dict[str, float]] = {}       # {a headword's key: {a meaning, or a word of one: how much it counts}}
        for key, head, gloss, rank in sorted(rows, key=lambda r: r[3]):
            if self.texts and self.texts.get(key, 0) < RARE or any(c.isdigit() for c in head):
                continue
            self.heads.setdefault(key, head)
            mine = self.of.setdefault(key, {})
            for n, sense in enumerate(senses(gloss)[:FIRST]):
                worth = (1.4 if rank == 0 else 1) / (1 + .5 * n)        # (0: the core list's, which has the usual meaning)
                mine[sense] = max(mine.get(sense, 0.0), worth)
                for w in sense.split() if " " in sense else ():
                    mine[w] = max(mine.get(w, 0.0), worth * .4)
        self.by: dict[str, list[str]] = defaultdict(list)
        for key, mine in self.of.items():
            for sense in mine:
                self.by[sense].append(key)
        self._size = {k: self.long(v) for k, v in self.of.items()}
        self._across: dict[tuple[str, str], float] = {}

    def idf(self, sense: str, other: Meanings | None = None) -> float:
        """How much it says that two words share a meaning: the more, the fewer words have it (with another language's, theirs
        count too)."""
        words, have = (len(m.of) for m in (self, other or self)), (len(m.by.get(sense, ())) for m in (self, other or self))
        return math.log(1 + sum(words) / (2 + sum(have)))

    def long(self, mine: dict[str, float], other: Meanings | None = None) -> float:
        """How much there is of a word's meanings altogether, to measure what it shares by."""
        return math.sqrt(sum((v * self.idf(s, other)) ** 2 for s, v in mine.items())) or 1.0

    def like(self, word: str, most: int = 12, same_kind=lambda a, b: True, other: Meanings | None = None) -> list[Like]:
        """The words most like one, the likeliest first; a common word comes before a rare one that's as like.
        `same_kind(a, b)` says whether two headwords are the same part of speech. `other`: another language's words, to find
        those that are like this one there."""
        key, there = match_key(word), other or self
        mine = self.of.get(key)
        if not mine:
            return []
        score: Counter = Counter()
        for sense, worth in mine.items():
            idf = self.idf(sense, other)
            for w in there.by.get(sense, ()):
                if other or w != key:
                    score[w] += worth * there.of[w][sense] * idf * idf
        found, size = [], self._size[key] if other is None else self.long(mine, other)
        for w, n in score.items():
            alike = min(1.0, n / (size * there.size(w, self if other else None)))
            if not other and len(key) > 3 and w.endswith(key[1:]):       # (made from it: ἀναλέγω says little about λέγω)
                alike *= .5
            texts = there.texts.get(w, 0)
            found.append((alike * (.35 + .65 * min(1.0, math.log1p(texts) / 6)), alike, texts, w))
        out = []
        for _, alike, texts, w in sorted(found, reverse=True)[:most * 8]:
            if alike < .12 or len(out) >= most:
                break
            if same_kind(word, there.heads[w]):
                shared = sorted((s for s in mine if s in there.of[w]),
                                key=lambda s: -mine[s] * there.of[w][s] * self.idf(s, other))
                out.append(Like(there.heads[w], round(alike, 3), texts, tuple(shared[:3])))
        return out

    def size(self, key: str, other: Meanings | None) -> float:
        """long() of a word's meanings, worked out once."""
        if other is None:
            return self._size[key]
        if (key, other.lang) not in self._across:
            self._across[key, other.lang] = self.long(self.of[key], other)
        return self._across[key, other.lang]
