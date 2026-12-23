"""Where some words of a text are, once the text has been read again.

An Anchor is what's kept of them: the words themselves and what was around them. A new copy of a text can have passages
the old one lacked, or be divided in other places, or spell and punctuate a word differently, so they're looked for by
their letters alone, and by those around them: that's what tells one καὶ from another. Words that are gone aren't found,
rather than found somewhere else.

Passages here are as Library.passages() gives them, and a place in them is (index in passages, letter)."""
from __future__ import annotations

import bisect
import unicodedata
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher

from scriptorium.lang.languages import bare
from scriptorium.texts.quotes import whole_words

Place = tuple[int, int]

AROUND = 100        # letters, spaces and all, that are kept from each side
SIDE = 80           # letters on each side of where the words start, and of where they end, that say where that is
SEED = 9            # so many letters in a row are looked for to see where in the text it could be
MOST = 30           # places looked at for each of those: something this common says nothing
REGIONS = 10        # and the likeliest places that are compared letter by letter
PAD = 90            # letters more that are compared on each side of one, for what was put in
BY = 25             # the letters right beside the words, which have to be there on one side at least
ENOUGH = 0.8        # this much of them,
LEAST = 8           # and at least so many
NEXT = 12           # letters on both sides of a word that's another one now, which have to be just as they were
BESIDE = 0.3        # what it counts for that the words themselves are there, and not only what was before them
MISSING = 6000      # letters there can be between them that weren't in the old copy, if they go over a line's end


@dataclass(frozen=True)
class Anchor:
    """Some words of a text, and what's before them and after them."""
    words: str
    before: str
    after: str


class _Fold(dict):
    """For str.translate(): each letter without its marks, small, and nothing for what isn't one."""

    def __missing__(self, code: int) -> str:
        ch = chr(code)
        letter = ch.isalnum() and unicodedata.category(ch) != "Lm"          # (an apostrophe can be written as ʼ)
        self[code] = out = "".join(c for c in bare(ch) if c.isalnum()) if letter else ""
        return out


_FOLD = _Fold()


def letters_of(text: str) -> str:
    """Only the letters of a text, small and without marks."""
    return text.translate(_FOLD)


class Letters:
    """All the letters of a text's lines and paragraphs in a row (`text`), and where each is."""

    def __init__(self, passages):
        self.passages = passages
        self.starts, parts, at = [], [], 0          # where each passage starts
        for p in passages:
            self.starts.append(at)
            parts.append(letters_of(p[3]) if p[2] in ("l", "p") else "")
            at += len(parts[-1])
        self.text = "".join(parts)

    def number(self, place: Place) -> int:
        """How many letters come before a place."""
        i, letter = place
        if not 0 <= i < len(self.passages):
            return 0 if i < 0 else len(self.text)
        kind, text = self.passages[i][2:4]
        return self.starts[i] + (len(letters_of(text[:letter])) if kind in ("l", "p") else 0)

    def place(self, n: int) -> Place:
        """Where the letter with this number is."""
        i = bisect.bisect_right(self.starts, n) - 1
        left = n - self.starts[i]
        for k, ch in enumerate(self.passages[i][3]):
            left -= len(letters_of(ch))
            if left < 0:
                return i, k
        return i, len(self.passages[i][3])


def anchor(passages, first: Place, last: Place) -> Anchor:
    """What to keep of the words from one place to another, to find them again."""
    (i, a), (j, b) = first, last
    words = "\n".join(text[a if k == i else 0:b if k == j else None]
                      for k, (_, _, kind, text, _) in enumerate(passages[i:j + 1], i) if kind in ("l", "p"))
    before, after = passages[i][3][:a], passages[j][3][b:]
    k = i
    while len(before) < AROUND and k > 0:
        k -= 1
        if passages[k][2] in ("l", "p"):
            before = f"{passages[k][3]}\n{before}"
    k = j
    while len(after) < AROUND and k < len(passages) - 1:
        k += 1
        if passages[k][2] in ("l", "p"):
            after = f"{after}\n{passages[k][3]}"
    return Anchor(words, before[-AROUND:], after[:AROUND])


def still_there(its: Anchor, passages, first: Place, last: Place) -> bool:
    """Whether the words are at these places just as they were, with the same around them."""
    return first[0] < len(passages) and last[0] < len(passages) and anchor(passages, first, last) == its


def find(its: Anchor, passages, near: Place | None = None, letters: Letters | None = None) -> tuple[Place, Place] | None:
    """Where the words are in a text now: where they start and where they end. None if they aren't in it. `near` is where
    they're likely to be, if that's known: it says which when they're in several places with the same around them.
    `letters` are the text's, for when there's more than one thing to find in it."""
    letters = letters or Letters(passages)
    text = letters.text
    left, words, right = (letters_of(x) for x in (its.before, its.words, its.after))
    if not words or not text:
        return None
    n, at = len(words), len(left)
    likely = None if near is None else letters.number(near)
    start = _exactly(text, left + words + right, None if likely is None else likely - at)
    if start is not None:
        where = start + at, start + at + n
    else:                               # each end by itself: there can be more between them now
        first = _edge(text, left, (words + right)[:SIDE], likely, starts=True)
        last = None if first is None else _edge(text, (left + words)[-SIDE:], right, first + n, starts=False)
        more = MISSING if "\n" in its.words else 0
        if last is None or not first < last <= first + 2 * n + 20 + more:
            return None
        if n <= SIDE and not _alike(words, text[first:last]) and not (
                text.endswith(left[-NEXT:], 0, first) and text.startswith(right[:NEXT], last)):
            return None                 # other words, unless they're in the place of these
        where = first, last
    (i, a), (j, b) = letters.place(where[0]), letters.place(where[1] - 1)
    return _with_marks(its.words, passages, (i, a), (j, b + 1))


def _alike(words: str, others: str) -> bool:
    """Whether these letters are mostly those."""
    same = sum(m.size for m in SequenceMatcher(None, words, others, autojunk=False).get_matching_blocks())
    return 2 * same > max(len(words), len(others))


def _with_marks(words: str, passages, first: Place, last: Place) -> tuple[Place, Place] | None:
    """The same, by whole words, and with the quotation mark before them or the full stop after them that they had."""
    ends = whole_words(passages, first, last)
    if ends is None:
        return None
    (i, a), (j, b) = ends
    n = next(k for k, ch in enumerate(words) if letters_of(ch))
    if passages[i][3].endswith(words[:n], 0, a):
        a -= n
    m = next(k for k, ch in enumerate(reversed(words)) if letters_of(ch))
    tail = words[len(words) - m:]
    while tail and not passages[j][3].startswith(tail, b):          # (as much of it as there is)
        tail = tail[:-1]
    b += len(tail)
    return (i, a), (j, b)


def _edge(text: str, left: str, right: str, likely: int | None, starts: bool) -> int | None:
    """Where the words start (or where they end) in a text's letters: between these letters and those."""
    whole, at = left + right, len(left)
    votes: Counter = Counter()                          # where `whole` would start, by each few letters of it
    for k in range(0, max(1, len(whole) - SEED + 1), 3):
        seed, found = whole[k:k + SEED], -1
        for _ in range(MOST):
            found = text.find(seed, found + 1)
            if found < 0:
                break
            votes[found - k] += 1
    regions = [] if likely is None else [likely - at]
    for start, _ in votes.most_common():
        if len(regions) >= REGIONS:
            break
        if all(abs(start - r) > PAD // 2 for r in regions):
            regions.append(start)
    best = None
    for start in regions:
        got = _compare(text, whole, at, start, starts)
        if got is None:
            continue
        same, edge = got
        if likely is not None:                          # (where they end is known well enough once they've been found)
            same += 0.25 / (1 + abs(edge - likely) / 200) if starts else 1 / (1 + abs(edge - likely) / 100)
        if best is None or same > best[0]:
            best = same, edge
    return best and best[1]


def _exactly(text: str, whole: str, likely: int | None) -> int | None:
    """Where these letters are in the text just as they were: the nearest to where they're likely to be, or the first."""
    best, found = None, text.find(whole)
    while found >= 0:
        if likely is None:
            return found
        if best is None or abs(found - likely) < abs(best - likely):
            best = found
        elif found > likely:
            break
        found = text.find(whole, found + 1)
    return best


def _compare(text: str, whole: str, at: int, start: int, starts: bool) -> tuple[float, int] | None:
    """Compare the letters around an edge, whole[:at] and whole[at:], with those of one part of the text: (how much of
    them is there, where the edge is), or None if what was right beside it isn't there on either side."""
    lo, hi = max(0, start - PAD), min(len(text), start + len(whole) + PAD)
    now: list[int | None] = [None] * len(whole)         # where each letter is now
    for a, b, size in SequenceMatcher(None, whole, text[lo:hi], autojunk=False).get_matching_blocks():
        if size >= 3:                                   # (one or two can be the same anywhere)
            now[a:a + size] = range(lo + b, lo + b + size)
    before = [(k, now[k]) for k in range(max(0, at - BY), at) if now[k] is not None]
    after = [(k, now[k]) for k in range(at, min(len(whole), at + BY)) if now[k] is not None]
    by_left, by_right = (len(there) >= max(3, min(LEAST, side), ENOUGH * min(BY, side))         # (the text can start or
                         for there, side in ((before, at), (after, len(whole) - at)))           # end right there)
    if not by_left and not by_right:
        return None
    same = sum(x is not None for x in now) / len(whole)
    # from the side that the words are on, if it's there. Letters right at the edge may be others now: as many as there
    # were, but none of those on its other side. Where some letters are there twice (Φοίν Φοίνικας) it's the second time
    low = max((x + 1 for x in now[:at] if x is not None), default=0)
    high = min((x for x in now[at:] if x is not None), default=len(text))
    if by_right and (starts or not by_left):
        k, there = after[0]
        edge = max(there - (k - at), low)
        for k, there in after:
            if there - (k - at) > edge and text.startswith(whole[at:k], there - (k - at)):
                edge = there - (k - at)
    else:
        k, there = before[-1]
        edge = min(there + at - k, high)
        if edge < high < edge + at and text[edge:high] == whole[at - (high - edge):at]:
            edge = high
    return same + (BESIDE if by_right else 0) * starts, edge
