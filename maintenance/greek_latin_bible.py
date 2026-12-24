"""Which Latin word stands for which Greek one in the Bible, verse by verse, for build_greek_latin.py.

The verses of the Greek and the Latin are read out of libraries that the app's own import tool made, so every word has its
headword. Then it's the usual way of matching a text with its translation (IBM's Model 1, with a liking for the same place
in the verse): words that keep turning up in each other's verses are likely each other's translation, worked out from the
Greek side and from the Latin side, and a match counts where both agree."""
from __future__ import annotations

import json
import math
import sqlite3
from collections import Counter, defaultdict
from typing import NamedTuple

from scriptorium.importing import vulgate
from scriptorium.lang.languages import match_key

NOBODY = ""                     # what a word goes with that has nothing in the other language
ROUNDS = 5                      # after that it hardly changes
NEAR = 6.0                      # how strongly the same place in the verse is liked
ALONE = .04                     # how likely a word is to have nothing in the other language
LONGEST = 110                   # words in a verse


class Word(NamedTuple):
    """A word of a verse: where it is in its text, and its headword's key."""
    start: int
    end: int
    key: str
    lemma: str
    pos: str


class Verse(NamedTuple):
    """A verse in both languages. by: "grc" if the Latin was translated from the Greek, "" if both are from the Hebrew."""
    book: str
    cite: str
    by: str
    greek: str
    latin: str
    g: list[Word]
    l: list[Word]


def _read(paths: list[str], want: set[str]) -> dict[str, dict[str, tuple[str, list[Word]]]]:
    """{urn: {verse: (its text, its words)}} of the libraries' texts."""
    out: dict[str, dict] = {}
    for path in paths:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        lemma, pos = dict(db.execute("SELECT id, lemma FROM lemmas")), dict(db.execute("SELECT id, pos FROM morphs"))
        for urn, cite, text, toks in db.execute("SELECT urn, cite, text, toks FROM passages WHERE kind NOT IN ('h', 'sp') "
                                                "ORDER BY urn, seq"):
            if urn not in want:
                continue
            verses = out.setdefault(urn, {})
            before, words = verses.get(cite, ("", []))
            text = f"{before} {text}" if before else text
            at = len(text) - len(text[len(before) + 1:]) if before else 0
            verses[cite] = (text, words + [Word(s + at, e + at, match_key(lemma[i]), lemma[i], pos[m])
                                           for s, e, i, m in json.loads(toks)])
        db.close()
    return out


def verses(greek: list[str], latin: list[str]) -> list[Verse]:
    """Every verse that's in both, from libraries with the Greek and with the Latin books."""
    books = [b for b in vulgate.books().values() if b.greek]
    g = _read(greek, {f"urn:cts:greekLit:{b.greek}" for b in books})
    l = _read(latin, {b.urn for b in books})
    out = []
    for b in books:
        mine, its = l.get(b.urn, {}), g.get(f"urn:cts:greekLit:{b.greek}", {})
        for cite, (text, words) in mine.items():
            there = its.get(vulgate.greek_cite(b.code, cite))
            if there and 0 < len(there[1]) < LONGEST and 0 < len(words) < LONGEST:
                out.append(Verse(b.code, cite, b.by, there[0], text, there[1], words))
    return out


def _odds(n: int, m: int) -> list[list[float]]:
    """How likely each of n words is, by its place alone, to go with each of m."""
    rows = []
    for i in range(n):
        row = [math.exp(-NEAR * abs((i + .5) / n - (j + .5) / m)) for j in range(m)]
        whole = sum(row)
        rows.append([x / whole * (1 - ALONE) for x in row])
    return rows


class Model:
    """How likely each word of one language is to be put for each of the other's."""

    def __init__(self, pairs: list[tuple[list[str], list[str]]], rounds: int = ROUNDS):
        """pairs: (the words that are translated, those that translate them) of each verse."""
        self.t: dict[str, dict[str, float]] = {}
        self.odds: dict[tuple[int, int], list[list[float]]] = {}
        start = 1 / 5000
        for r in range(rounds):
            count: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
            for source, target in pairs:
                odds = self._odds(len(target), len(source))
                here = [self.t.get(w) or {} for w in source]
                none = self.t.get(NOBODY) or {}
                for j, w in enumerate(target):
                    row = odds[j]
                    p = [t.get(w, start if not r else 0.0) * o for t, o in zip(here, row)]
                    q = none.get(w, start if not r else 1e-7) * ALONE
                    whole = sum(p) + q
                    if whole <= 0:
                        continue
                    for i, x in enumerate(p):
                        if x > whole * 1e-4:
                            count[source[i]][w] += x / whole
                    count[NOBODY][w] += q / whole
            self.t = {}
            for w, its in count.items():
                whole = sum(its.values()) + .5                  # (a word seen once isn't sure of what it goes with)
                self.t[w] = {v: x / whole for v, x in its.items() if x > 1e-3}

    def _odds(self, n: int, m: int) -> list[list[float]]:
        if (n, m) not in self.odds:
            self.odds[n, m] = _odds(n, m)
        return self.odds[n, m]

    def best(self, source: list[str], target: list[str]) -> list[list[float]]:
        """For each word of the target, how likely each of the source's is to be what it stands for."""
        out, none = [], self.t.get(NOBODY, {})
        odds = self._odds(len(target), len(source))
        for j, w in enumerate(target):
            p = [(self.t.get(v) or {}).get(w, 0.0) * o for v, o in zip(source, odds[j])]
            whole = sum(p) + none.get(w, 1e-7) * ALONE
            out.append([x / whole for x in p])
        return out


def match(there: Model, back: Model, g: list[str], l: list[str], sure: float = .25) -> list[tuple[int, int]]:
    """Which words of a verse go together, as (Greek one's number, Latin one's): each word is used at most twice."""
    a, b = there.best(g, l), back.best(l, g)
    ranked = sorted(((math.sqrt(a[j][i] * b[i][j]), i, j) for i in range(len(g)) for j in range(len(l))
                     if a[j][i] * b[i][j] > sure * sure), reverse=True)
    out, used_g, used_l = [], Counter(), Counter()
    for p, i, j in ranked:
        if not used_g[i] and not used_l[j]:
            out.append((i, j))
            used_g[i] += 1
            used_l[j] += 1
    return sorted(out)
