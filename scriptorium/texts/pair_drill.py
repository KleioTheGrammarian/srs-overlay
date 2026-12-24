"""Practising Greek and Latin together: pairs of words to match, and a verse of the Bible to put into the other language
(across.py has the words and the verses)."""
from __future__ import annotations

import random
import re
from typing import NamedTuple

from scriptorium.lang.languages import bare, match_key
from scriptorium.texts.across import IN_A_BOOK, SIDES, SURE, USUAL, Across, Verse

AT_ONCE = 7                     # pairs in a round
WORD = re.compile(r"[῾᾿ʼ]?[^\W\d_]+(?:[’'᾽ʼ](?!\w))?")


class Pair(NamedTuple):
    """A Greek and a Latin word that go together, and what the Greek one means."""
    greek: str
    latin: str
    gloss: str


def usual_pairs(across: Across) -> list[Pair]:
    """The usual Latin word for each of the commonest Greek ones, or the other way round where that's the usual one."""
    out, seen = [], set()
    for lang, side in SIDES.items():
        for (_, head, gloss), others in across.marked(lang, USUAL).items():
            pair = {lang: head, side.other: others[0]}
            if (pair["grc"], pair["la"]) not in seen and not head.startswith("-") and not others[0].startswith("-"):
                seen.add((pair["grc"], pair["la"]))
                out.append(Pair(pair["grc"], pair["la"], gloss))
    return out


class Round:
    """Some pairs to match. left: the Greek words, in the order shown; right: the Latin ones. match() says whether two go
    together; done has the pairs that were found, and wrong what was tried and wasn't one."""

    def __init__(self, across: Across, pairs: list[Pair], rng: random.Random | None = None, n: int = AT_ONCE):
        rng = rng or random.Random()
        self.across = across
        self.pairs = self._pick(pairs, rng, n)
        self.left = [p.greek for p in self.pairs]
        self.right = [p.latin for p in self.pairs]
        rng.shuffle(self.left)
        rng.shuffle(self.right)
        self.done: dict[str, str] = {}
        self.wrong: list[tuple[str, str]] = []

    def _pick(self, pairs: list[Pair], rng: random.Random, n: int) -> list[Pair]:
        """Pairs of which no word could go with another's: animus and anima aren't in one round."""
        out: list[Pair] = []
        used: set[str] = set()                              # every word that one of those chosen could be matched with
        for p in rng.sample(pairs, len(pairs)):
            if len(out) == n:
                break
            word = self.across.word(p.greek)
            its = {match_key(x.word.head) for x in self.across.links(word)} if word else set()
            its |= {match_key(p.greek)}
            if match_key(p.latin) not in used and not its & {match_key(q.latin) for q in out}:
                out.append(p)
                used |= its
        return out

    @property
    def over(self) -> bool:
        """Whether every pair has been found."""
        return len(self.done) == len(self.pairs)

    def match(self, greek: str, latin: str) -> bool:
        """Try a pair."""
        if any((p.greek, p.latin) == (greek, latin) for p in self.pairs):
            self.done[greek] = latin
            return True
        self.wrong.append((greek, latin))
        return False

    def missed(self) -> list[Pair]:
        """The pairs that weren't known at once."""
        tried = {w for pair in self.wrong for w in pair}
        return [p for p in self.pairs if p.greek in tried or p.latin in tried]


# ---------------------------------------------------------------- a verse

class Said(NamedTuple):
    """A word of what's compared: where it is, and how it does. how: "same" (word for word), "form" (the word, in another
    form), "sense" (another word that can stand for the same one), or "" (it isn't in the other)."""
    start: int
    end: int
    how: str


class Compared(NamedTuple):
    """Yours and the Bible's, word by word."""
    yours: list[Said]
    theirs: list[Said]

    @property
    def right(self) -> int:
        """How many of the Bible's words yours has, in some way."""
        return sum(bool(w.how) for w in self.theirs)


def pick_verse(across: Across, rng: random.Random, books=(), shortest: int = 4, longest: int = 13,
               tries: int = 400) -> Verse | None:
    """A verse of the books put into Latin from the Greek, of so many Greek words. books: by eBible's names; none, all of
    them."""
    if across.db is None:
        return None
    rows = [(n, b) for n, b in across.db.execute('SELECT id, book FROM books WHERE "by" = ? ORDER BY id', ("grc",))
            if not books or b in books]
    if not rows:
        return None
    for _ in range(tries):
        book = rng.choice(rows)[0]
        v = across.verse_at(book * IN_A_BOOK + rng.randrange(across.length(book)))
        words = WORD.findall(v.greek)
        names = sum(w[:1].isupper() for w in words[1:])
        # (few names, and matched almost whole: a verse whose Latin goes its own way is no exercise)
        if shortest <= len(words) <= longest and names <= 1 and len(v.pairs) >= .6 * len(WORD.findall(v.latin)):
            return v
    return None


def compare(typed: str, verse: Verse, to: str, heads, across: Across) -> Compared:
    """What you made of a verse beside what the Bible has. to: the language you put it into. heads(form): the keys of the
    headwords a form can come from."""
    target, source, side = {"la": (verse.latin, verse.greek, 1), "grc": (verse.greek, verse.latin, 0)}[to]
    mine, theirs = list(WORD.finditer(typed)), list(WORD.finditer(target))
    from_ = {pair[side]: pair[1 - side] for pair in verse.pairs}        # where a word of theirs starts: what it was put for
    found_mine, found_theirs = [""] * len(mine), [""] * len(theirs)

    def go(how: str, same):
        for j, t in enumerate(theirs):
            if found_theirs[j]:
                continue
            i = next((i for i, m in enumerate(mine) if not found_mine[i] and same(m.group(), t)), None)
            if i is not None:
                found_mine[i] = found_theirs[j] = how
    go("same", lambda m, t: _key(m) == _key(t.group()))
    cache: dict[str, set[str]] = {}

    def of(form: str) -> set[str]:
        if form not in cache:
            cache[form] = set(heads(form)) | {match_key(form)}
        return cache[form]
    go("form", lambda m, t: bool(of(m) & of(t.group())))

    def sense(m: str, t: re.Match) -> bool:
        at = from_.get(t.start())
        word = WORD.match(source, at) if at is not None else None
        if word is None:
            return False
        for key in of(word.group()):
            its = across.word(key)
            if its is not None and {x.word.key for x in across.links(its) if x.how & SURE} & of(m):
                return True
        return False
    go("sense", sense)
    return Compared([Said(m.start(), m.end(), how) for m, how in zip(mine, found_mine)],
                    [Said(t.start(), t.end(), how) for t, how in zip(theirs, found_theirs)])


def _key(word: str) -> str:
    """A word without its marks or its capital, as what's typed may have none."""
    return bare(word.strip("῾᾿ʼ’'᾽"))
