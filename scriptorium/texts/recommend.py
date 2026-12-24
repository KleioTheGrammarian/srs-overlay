"""What to read next, by the words you know: the Library's Recommended tab.

A text's words are counted as everywhere else, by headword and without names, and what counts is how much of its running
text you know. For a text in your library that's worked out from all of it, and a long one is suggested a book at a time;
for the others it's an estimate, from the lists that come with the program (profiles.py).

look() gathers what there is to choose from, in the background, and choose() puts the best of it in three lists:

  now         you know nine words in ten of it, or more
  a few more  it takes some more words, no more than FEW, to get there
  stretch     you know eight words in ten

Among texts you'd know as well, it leans towards authors you've read or who have a text in one of the reading sets, texts
that have a translation or belong to a set themselves, and easier ones. What you've finished is left out."""
from __future__ import annotations

import json
import sqlite3
from collections import Counter
from collections.abc import Iterable
from typing import NamedTuple

from scriptorium.core.vocab import KNOWN_FROM, Vocab
from scriptorium.lang import grade
from scriptorium.lang.languages import lang_of_urn, match_key
from scriptorium.texts.library import group_of, work_names
from scriptorium.texts.passages import parts_of
from scriptorium.texts.profiles import SAMPLE, Profiles

GOAL, STRETCH = 90, 80          # how much of a text's running words you know, in %
FURTHER = (95, 98)              # what there is to aim for beyond that
FEW = 60                        # "a few more words" are at most these
WORTH = 5                       # words: a mark nearer than this isn't worth telling
LONG = 12_000                   # words: a longer text is suggested a book at a time, if it has books
SHORTEST = 250                  # words counted: a shorter one is a scrap
EACH = 5                        # how many are in a list
START = 100                     # words known: below this none is recommended, as learning the commonest ones is worth more
DONE = 0.98                     # finished, if you've finished this much of it
CHANCE = 0.7                    # how much of a word's count in a sample is luck: see known()


class Known(NamedTuple):
    """How much of a text you know: its running words that count, how many of those you know, and how often each word
    comes that you don't, the commonest first."""
    total: int
    known: int
    new: tuple[float, ...]

    @property
    def pct(self) -> float:
        """How much of it you know, in %."""
        return 100 * self.known / self.total if self.total else 0.0

    def more(self, pct: float) -> int:
        """How many words more it takes to know this much of it; 0 when you do."""
        have = self.known
        for n, times in enumerate(self.new):
            if have * 100 >= pct * self.total:
                return n
            have += times
        return len(self.new)


class Text(NamedTuple):
    """A text, or a book of it (part), that could be suggested. mine: it's in the library, and what's known of it isn't an
    estimate. begun: how much of it you've finished, from 0 to 1. liked: you've read something by its author. in_set: it's
    in one of the reading sets; in_sets_author: or something by its author is."""
    urn: str
    part: str
    author: str
    title: str
    words: int
    known: Known
    level: float | None
    mine: bool
    begun: float = 0.0
    liked: bool = False
    translated: bool = False
    in_set: bool = False
    in_sets_author: bool = False

    @property
    def goal(self) -> int:
        """The next mark: how much of it you'd know with some more words. Beyond GOAL, one that takes hardly any is passed
        over, if there's another."""
        if self.known.pct < GOAL:
            return GOAL
        left = [g for g in FURTHER if self.known.pct < g]
        return next((g for g in left if self.known.more(g) >= WORTH), left[-1] if left else 100)

    @property
    def more(self) -> int:
        """How many words it takes to get there."""
        return self.known.more(self.goal)


class Lists(NamedTuple):
    """What to read now, with a few more words, and as a stretch, the best first; and, if there are hardly any
    of those, what's nearest."""
    now: list[Text]
    few: list[Text]
    stretch: list[Text]
    nearest: list[Text]


def known(counts: Iterable[tuple[int, int]], share: float = 1.0) -> Known:
    """What you know of a text, from (how often it comes, how well you know it) of each of its words. share: how much of
    the text they were counted in. The words that come most often in a sample are partly those that happen to, so learning
    them would do less for the rest than it seems: each counts for a little less (as measured on a hundred whole texts)."""
    total = has = 0
    new = []
    for times, level in counts:
        total += times
        if level >= KNOWN_FROM:
            has += times
        elif times:
            new.append(times - CHANCE * (1 - share) if share < 1 else times)
    new.sort(reverse=True)
    return Known(total, has, tuple(new))


# ------------------------------------------------------------ what there is to choose from
class Mine:
    """The texts in your library, a book at a time where they're long. What's in them is counted once, and kept while the
    library and your headword fixes stay as they are; what you know of it is worked out when it's asked. It has its own
    connection, so that it can be used in the background."""

    def __init__(self, path: str):
        self.path = path
        self._of: tuple = ()                        # what `_counts` holds for
        self._counts: dict[str, list[tuple[str, tuple[int, int], int, Counter]]] = {}

    def texts(self, vocab: Vocab, works: list[dict]) -> dict[str, list[tuple[str, tuple[int, int], int, Known]]]:
        """{urn: [(part, from which passage to which, its words, what you know of it)]} of these works: one part, "", for a
        text that isn't long, or has no books."""
        of = (vocab.library.stamp, vocab._words_sig)
        if of != self._of:
            self._of, self._counts = of, {}
        missing = [w for w in works if w["urn"] not in self._counts]
        if missing:
            db = sqlite3.connect(f"file:{self.path.replace(chr(92), '/').replace('%', '%25').replace('#', '%23')}?mode=ro",
                                 uri=True)
            try:
                units = _Units(vocab, db)
                for w in missing:
                    self._counts[w["urn"]] = self._count(db, units, w)
            finally:
                db.close()
        return {w["urn"]: [(part, span, n, known((times, vocab.level(u)) for u, times in counts.items()))
                           for part, span, n, counts in self._counts[w["urn"]]] for w in works}

    @staticmethod
    def _count(db: sqlite3.Connection, units: _Units, work: dict) -> list[tuple[str, tuple[int, int], int, Counter]]:
        urn = work["urn"]
        rows = db.execute("SELECT seq, COALESCE(cite, '') FROM passages WHERE urn = ? ORDER BY seq", (urn,)).fetchall()
        if not rows:
            return []
        its = parts_of([cite for _, cite in rows]) if (work["n_tokens"] or 0) > LONG else {}
        parts = {part: [rows[i][0] for i in where] for part, where in its.items()} or {"": [seq for seq, _ in rows]}
        part_of = {seq: part for part, seqs in parts.items() for seq in seqs}
        words, counts = Counter(), {part: Counter() for part in parts}
        for seq, text, toks in db.execute("SELECT seq, text, toks FROM passages WHERE urn = ?", (urn,)):
            part = part_of[seq]
            for start, end, lemma, morph in json.loads(toks):
                words[part] += 1
                unit = units.of(lemma, text[start:end], morph, (urn, seq, start))
                if unit:
                    counts[part][unit] += 1
        return [(part, (min(seqs), max(seqs)), words[part], counts[part]) for part, seqs in parts.items()]


class _Units:
    """Which word each of a library's running words counts as."""

    def __init__(self, vocab: Vocab, db: sqlite3.Connection):
        self.vocab = vocab
        self.lemmas = {i: (lemma, key) for i, lemma, key in db.execute("SELECT id, lemma, key FROM lemmas")}
        self.pos = dict(db.execute("SELECT id, pos FROM morphs"))
        self._seen: dict[tuple, str] = {}

    def of(self, lemma: int, form: str, morph: int, at: tuple[str, int, int]) -> str:
        """The word it counts as; "" if it doesn't count."""
        key = (lemma, form, morph)
        fixed = at in self.vocab.fixes_here
        unit = None if fixed else self._seen.get(key)
        if unit is None:
            fk = match_key(form)
            its, lk, pos, how = self.vocab.resolve(*self.lemmas.get(lemma, ("", "")), self.pos.get(morph, ""), fk, *at)
            unit = self.vocab.unit_for(lk, fk) if lk and self.vocab.kind(its, pos, bool(how)) == "word" else ""
            if not fixed:
                self._seen[key] = unit
        return unit


def look(lang: str, vocab: Vocab, mine: Mine, works: list[dict], finished: dict[str, list[tuple[int, int]]],
         read: Iterable[str] = (), translated: Iterable[str] = (), in_sets: Iterable[str] = (),
         profiles: Profiles | None = None) -> list[Text]:
    """Every text of a language that could be suggested: those in the library, whose `works` these are, and those in the
    list of the catalog's. vocab: a snapshot (sentences.snapshot), as this is for the background. finished: {urn: the
    passages you've finished, from which to which}; one that's no longer in the library isn't suggested again. read: texts
    that you've read in, whose authors you may like."""
    works = [w for w in works if lang_of_urn(w["urn"]) == lang]
    liked = {group_of(u) for u in read}
    translated, in_sets, out = set(translated), set(in_sets), []
    authors = {group_of(u) for u in in_sets}

    def text(urn, part, names, words, its, level, own, begun=0.0):
        if its.total >= SHORTEST:
            out.append(Text(urn, part, *names, words, its, level, own, begun, group_of(urn) in liked, urn in translated,
                            urn in in_sets, group_of(urn) in authors))

    for w, (urn, parts) in zip(works, mine.texts(vocab, works).items()):
        for part, (a, b), words, its in parts:
            done = _covered(finished.get(urn, ()), a, b)
            if done < DONE:
                text(urn, part, work_names(w), words, its, grade.level(grade.load(w["grade_info"])), True, done)
    have = {w["urn"] for w in works}
    its = profiles or Profiles(lang)
    try:
        levels = its.by_level(vocab.levels)
        for t in its.texts():
            if t.urn not in have and t.urn not in finished:
                ids, times = its.counts(t.urn)
                text(t.urn, "", t.names(), t.words, known(zip(times, (levels[i] for i in ids)), min(1.0, SAMPLE / t.words)),
                     grade.level(grade.load(t.grade_info)), False)
    finally:
        if profiles is None:
            its.close()
    return out


def _covered(spans: Iterable[tuple[int, int]], a: int, b: int) -> float:
    """How much of the passages from a to b these cover, from 0 to 1."""
    done = set()
    for x, y in spans:
        done.update(range(max(a, x), min(b, y) + 1))
    return len(done) / (b - a + 1)


# ------------------------------------------------------------ choosing
def _merit(t: Text) -> float:
    """What a text has going for it besides how much of it you know."""
    notes = "scholia" in f"{t.author} {t.title}".lower()        # what commentators wrote in the margins: not for reading
    return (3.0 * t.liked + 2.5 * t.in_set + 2.5 * t.in_sets_author + 2.0 * t.translated + 1.5 * t.mine + 3.0 * (0 < t.begun < 1)
            - 0.1 * (t.level if t.level is not None else 6.0) ** 2 - 1.5 * (t.words > LONG and not t.part) - 8.0 * notes)


def choose(texts: Iterable[Text], hidden: Iterable[str] = (), each: int = EACH) -> Lists:
    """The three lists, with at most two texts of an author in each and one book of a text in all. hidden: texts you don't
    want suggested."""
    hidden = set(hidden)
    best: dict[str, Text] = {}
    for t in texts:
        if t.urn not in hidden and (t.urn not in best or _book_rank(t) > _book_rank(best[t.urn])):
            best[t.urn] = t
    now, few, stretch, rest = [], [], [], []
    for t in best.values():
        (now if t.known.pct >= GOAL else few if t.more <= FEW else stretch if t.known.pct >= STRETCH else rest).append(t)
    lists = [_first(now, lambda t: _merit(t) + 0.3 * min(t.known.pct, 96), each),
             _first(few, lambda t: _merit(t) - 0.1 * t.more, each),
             _first(stretch, lambda t: _merit(t) + 0.5 * t.known.pct, each)]
    room = each - sum(map(len, lists))
    return Lists(*lists, _first(rest, lambda t: _merit(t) - 0.05 * t.more, room) if room > 0 else [])


def _book_rank(t: Text) -> tuple:
    """Which of a long text's books to suggest: one you've begun, else the one you know most of, by steps of two points; of
    those, the first there is (they come in order)."""
    return 0 < t.begun < 1, round(t.known.pct / 2)


def _first(texts: list[Text], score, each: int) -> list[Text]:
    out, authors = [], Counter()
    for t in sorted(texts, key=score, reverse=True):
        group = group_of(t.urn)
        if authors[group] < 2:
            authors[group] += 1
            out.append(t)
            if len(out) == each:
                break
    return out
