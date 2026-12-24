"""What you read in a manuscript beside the printed text: where in the text it is, and how it differs.

Only the letters count. A manuscript has few accents or none, may have no spaces between words, and divides them at the end
of a line. And a difference isn't always a mistake of yours: the scribe can have spelled a word otherwise (lang/scribes.py
has the spellings they mixed up), or this manuscript can have another word there than the printed text."""
from __future__ import annotations

import bisect
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from typing import NamedTuple

from scriptorium.lang.languages import word_re
from scriptorium.lang.scribes import HANDS, Scribes, has_bar

SAME, SHORT, SPELLED, DIFFERS, MISSING, EXTRA = "same", "short", "spelled", "differs", "missing", "extra"
OUTSIDE = "outside"     # the rest of a word that what was read begins or ends in the middle of
SEED = 6                # so many letters in a row are looked for, to see where in the text it is
NEARBY = 4              # so many near where it's thought to be, when that finds nothing
AROUND = 4000           # letters, on each side of there
MOST = 60               # places looked at for each: something this common says nothing
LEAST = 8               # letters: with fewer it can't be found
WIDE = 40               # letters a place can be off by, for what was left out or put in
ENOUGH = 0.45           # of the letters typed have to be there
WRONG, OPEN, MORE = 0.8, 1.0, 0.5       # what a wrong letter costs, and the first and each letter left out or put in
HALF = 0.9                              # and beginning or stopping in the middle of a word


class Seen(NamedTuple):
    """A word of the printed text, or one that only you have (EXTRA): one of the states above, what you typed for it,
    and how it's printed."""
    state: str
    mine: str
    printed: str


@dataclass(frozen=True)
class Reading:
    """What you read, beside the text. pieces: the printed text of that place, [(text, state)], DIFFERS only for the
    letters you don't have; "\n" between lines. words: those that aren't the same, in order. place: (passage, letter)
    where it starts. cites: of the first and last passage. letters: how many the printed text has there, and `same` how
    many of them you have."""
    pieces: tuple[tuple[str, str], ...]
    words: tuple[Seen, ...]
    place: tuple[int, int]
    cites: tuple[str, str]
    letters: int
    same: int


class _Word(NamedTuple):
    """A printed word: its passage, where it is in that, its letters, and where each of them is."""
    p: int
    start: int
    end: int
    text: str
    letters: str
    at: list[int]


class _Typed:
    """What was typed: its letters, with words written short in full, and for each where it's from, which word it's in,
    and whether that was written short."""

    def __init__(self, text: str, hand: Scribes):
        self.text = text
        self.at: list[int] = []
        self.word: list[int] = []
        self.short: list[bool] = []
        self.barred: set[int] = set()           # words with a line over a letter
        letters, broken = [], False
        for n, m in enumerate(re.finditer(r"\S+", text)):
            word, its = m.group(), hand.placed(m.group())
            goes_on = word.endswith(("-", "\u2010", "\u00ad", "=")) and len(word) > 1       # divided at the end of a line
            bar = has_bar(word)
            full = "" if broken or goes_on else hand.in_full("".join(x for x, _ in its), bar)
            if full:
                last = its[-1][1]
                its = [(x, its[min(k, len(its) - 1)][1] if k < len(full) - 1 else last) for k, x in enumerate(full)]
            if bar:
                self.barred.add(n)
            for x, i in its:
                letters.append(x)
                self.at.append(m.start() + i)
                self.word.append(n)
                self.short.append(bool(full))
            broken = goes_on
        self.letters = "".join(letters)

    def said(self, ks: list[int]) -> str:
        """What was typed, from the first of these letters to the last."""
        if not ks:
            return ""
        a, b = self.at[ks[0]], self.at[ks[-1]] + 1
        if self.short[ks[0]]:
            a = self.text.rfind(" ", 0, a) + 1
        while b < len(self.text) and unicodedata.combining(self.text[b]):
            b += 1
        return " ".join(self.text[a:b].split())


class Printed:
    """A text to look things up in. passages: as Library.passages() gives them."""

    def __init__(self, passages: list, lang: str):
        self.passages, self.lang, self.hand = passages, lang, HANDS[lang]
        self.starts, parts, at = [], [], 0
        for p in passages:
            self.starts.append(at)
            parts.append(self.hand.letters(p[3]) if p[2] in ("l", "p") else "")
            at += len(parts[-1])
        self.letters = "".join(parts)

    def find(self, typed: str, near: int | None = None) -> tuple[int, int] | None:
        """About where in the letters something that was read is, or None. near: the passage it's thought to be by, for
        words that come more than once, and for what has so many wrong letters that only a place close by will do."""
        if len(typed) < LEAST:
            return None
        middle = self.starts[near] if near is not None and near < len(self.starts) else None
        found = self._find(typed, SEED, 0, len(self.letters), middle or 0)
        if found is None and middle is not None:
            found = self._find(typed, NEARBY, max(0, middle - AROUND), middle + AROUND, middle)
        if found is None:
            return None
        slack = WIDE + len(typed) // 8
        return max(0, found - slack), min(len(self.letters), found + WIDE + len(typed) + slack)

    def _find(self, typed: str, seed: int, start: int, end: int, middle: int) -> int | None:
        votes: Counter = Counter()
        step = max(1, len(typed) // 300)
        for k in range(0, len(typed) - seed + 1, step):
            places, at = [], start - 1
            while len(places) <= MOST and (at := self.letters.find(typed[k:k + seed], at + 1, end)) >= 0:
                places.append(at - k)
            if len(places) <= MOST:
                votes.update({p // WIDE for p in places})
        room = len(typed) // WIDE // 8 + 1                  # what's left out or put in shifts the rest

        def count(v: int) -> int:
            return sum(votes[v + d] for d in range(-room, room + 1))
        best = max(votes, key=lambda v: (count(v), votes[v], -abs(v * WIDE - middle)), default=None)
        if best is None or count(best) < min(3, (len(typed) - seed) // step // 3 + 1):
            return None
        return best * WIDE

    def read(self, typed: str, near: int | None = None) -> Reading | None:
        """What was read beside the text, or None when it can't be found in it."""
        mine = _Typed(typed, self.hand)
        region = self.find(mine.letters, near)
        if region is None:
            return None
        words = self._words(*region)
        its = "".join(w.letters for w in words)
        word = [n for n, w in enumerate(words) for _ in w.letters]
        pairs = _ends(_settled(match(mine.letters, its, word), mine, its, word), mine.letters, its, word)
        last = next((j for _, j in reversed(pairs) if j >= 0), 0)
        if pairs and mine.word[-1] in mine.barred:          # the end of the last word can be what its bar stands for
            pairs += [(-1, j) for j in range(last + 1, len(its)) if word[j] == word[last]]
        if sum(i >= 0 and j >= 0 and mine.letters[i] == its[j] for i, j in pairs) < ENOUGH * len(mine.letters):
            return None
        return _Comparison(self, mine, words, pairs).reading()

    def _words(self, start: int, end: int) -> list[_Word]:
        """The printed words with letters between two places."""
        out: list[_Word] = []
        for p in range(max(0, bisect.bisect_right(self.starts, start) - 1), len(self.passages)):
            if self.starts[p] >= end:
                break
            kind, text = self.passages[p][2:4]
            if kind not in ("l", "p"):
                continue
            placed = self.hand.placed(text)
            at = [i for _, i in placed]
            for m in word_re(self.lang).finditer(text):
                a, b = bisect.bisect_left(at, m.start()), bisect.bisect_left(at, m.end())
                if a < b and self.starts[p] + b > start and self.starts[p] + a < end:
                    letters = "".join(x for x, _ in placed[a:b])
                    out.append(_Word(p, m.start(), m.end(), m.group(), letters, at[a:b]))
        return out

    def cite(self, p: int) -> str:
        """The nearest number at or before a passage."""
        return next((x[1] for x in reversed(self.passages[:p + 1]) if x[1]), "")


# ---------------------------------------------------------------- letter by letter

def match(a: str, b: str, word: list[int]) -> list[tuple[int, int]]:
    """Every letter of what was typed (a) with the printed one it stands for (b): [(i, j)] in order, -1 for a letter that
    has none. Only the part of b that a covers is in it. word: which word each letter of b is in: beginning or stopping
    in the middle of one is less likely."""
    fixed, seen = [], Counter(a[k:k + SEED] for k in range(len(a) - SEED + 1))
    for k in range(len(a) - SEED + 1):
        its = a[k:k + SEED]
        if seen[its] == 1 and (j := b.find(its)) >= 0 and b.find(its, j + 1) < 0:
            fixed.append((k, j))
    fixed = _sure(_rising(fixed), a, b, word)
    out: list[tuple[int, int]] = []
    i = j = 0
    first = True
    for x, y in fixed:
        if x < i or y < j:                                  # (its letters overlap those of the one before)
            if x - y != i - j:
                continue
            new = [(x + n, y + n) for n in range(SEED) if x + n >= i]
        else:
            out += _gap(a, b, (i, x), (j, y), word, first, False)
            new = [(x + n, y + n) for n in range(SEED)]
        out += new
        i, j, first = x + SEED, y + SEED, False
    return out + _gap(a, b, (i, len(a)), (j, len(b)), word, first, True)


def _sure(fixed: list[tuple[int, int]], a: str, b: str, word: list[int]) -> list[tuple[int, int]]:
    """Without the first or the last few when they're far from the rest, and what was typed there is as good beside the rest:
    a word that also stands two lines before isn't that one."""
    for last in (False, True):
        while fixed:
            this = fixed[-1] if last else fixed[0]
            rest = [p for p in fixed if abs((p[0] - p[1]) - (this[0] - this[1])) > 1]
            if not rest:
                break
            by = rest[-1] if last else rest[0]
            if abs((by[0] - by[1]) - (this[0] - this[1])) < 8 or len(fixed) - len(rest) > WIDE:
                break
            near = _gap(a, b, (by[0] + SEED, len(a)), (by[1] + SEED, len(b)), word, False, True) if last else _gap(
                a, b, (0, by[0]), (0, by[1]), word, True, False)
            if sum(i >= 0 and j >= 0 and a[i] == b[j] for i, j in near) < len(fixed) - len(rest) + SEED - 2:
                break
            fixed = rest
    return fixed


def _rising(pairs: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The most of these pairs whose second numbers go up."""
    tails: list[int] = []
    last: list[int] = []
    before: list[int] = []
    for n, (_, j) in enumerate(pairs):
        k = bisect.bisect_left(tails, j)
        before.append(last[k - 1] if k else -1)
        if k == len(tails):
            tails.append(j)
            last.append(n)
        else:
            tails[k], last[k] = j, n
    out, n = [], last[-1] if last else -1
    while n >= 0:
        out.append(pairs[n])
        n = before[n]
    return out[::-1]


def _gap(a: str, b: str, its: tuple[int, int], theirs: tuple[int, int], word: list[int], start: bool,
         end: bool) -> list[tuple[int, int]]:
    """The cheapest way to match what's between two places that are sure. its, theirs: from where to where in a and b.
    start, end: whether b can begin or stop anywhere there (it's before the first of them, or after the last)."""
    (i1, i2), (j1, j2) = its, theirs
    n = i2 - i1
    room = n * 2 + WIDE
    if start and not end and j2 - j1 > room:
        j1 = j2 - room
    elif end and not start and j2 - j1 > room:
        j2 = j1 + room
    m = j2 - j1
    if not n:
        return [] if start or end else [(-1, j) for j in range(j1, j2)]
    far = float("inf")
    # each row: the least cost with the last letters matched, with one of a left over, with one of b left over
    match_, left, over = [far] * (m + 1), [far] * (m + 1), [far] * (m + 1)

    def inside(y: int) -> float:
        j = j1 + y
        return HALF if 0 < j < len(b) and word[j] == word[j - 1] else 0.0
    match_[0] = inside(0) if start else 0.0
    for y in range(1, m + 1):
        over[y] = inside(y) if start else OPEN + MORE * y
    back = []
    for x in range(1, n + 1):
        ch = a[i1 + x - 1]
        new_m, new_l, new_o = [far] * (m + 1), [far] * (m + 1), [far] * (m + 1)
        how = [[0] * (m + 1), [0] * (m + 1), [0] * (m + 1)]
        for y in range(m + 1):
            p, q, r = match_[y], left[y], over[y]
            c, h = min((p + OPEN, 0), (q, 1), (r + OPEN, 2))
            new_l[y], how[1][y] = c + MORE, h
            if y:
                c, h = min((match_[y - 1], 0), (left[y - 1], 1), (over[y - 1], 2))
                new_m[y], how[0][y] = c + (0 if b[j1 + y - 1] == ch else WRONG), h
                c, h = min((new_m[y - 1] + OPEN, 0), (new_l[y - 1] + OPEN, 1), (new_o[y - 1], 2))
                new_o[y], how[2][y] = c + MORE, h
        match_, left, over = new_m, new_l, new_o
        back.append(how)
    y = min(range(m + 1), key=lambda y: min(match_[y], left[y]) + inside(y)) if end else m
    ends = (match_[y], left[y], over[y])
    state = ends.index(min(ends[:2] if end else ends))
    out, x = [], n
    while x:
        h = back[x - 1][state][y]
        if state == 0:
            x, y = x - 1, y - 1
            out.append((i1 + x, j1 + y))
        elif state == 1:
            x -= 1
            out.append((i1 + x, -1))
        else:
            y -= 1
            out.append((-1, j1 + y))
        state = h
    if not start:
        out += [(-1, j1 + k) for k in range(y - 1, -1, -1)]
    return out[::-1]


def _settled(pairs: list[tuple[int, int]], mine: _Typed, b: str, word: list[int]) -> list[tuple[int, int]]:
    """The same with what's left over or left out moved to where a word begins or ends, when it can be any of a few letters:
    in μυρια αχαιοις for μυρί’ Ἀχαιοῖς it's the first α that's more, and not the second."""
    a, typed = mine.letters, mine.word

    def edge(words: list[int], k: int) -> bool:
        return not 0 < k < len(words) or words[k] != words[k - 1]
    out, n = list(pairs), 0
    while n < len(out):
        side = 0 if out[n][1] < 0 else 1 if out[n][0] < 0 else -1               # which of the two has letters more
        if side < 0:
            n += 1
            continue
        end = n
        while end < len(out) and out[end][1 - side] < 0:
            end += 1
        x, y = out[n][side], out[end - 1][side] + 1
        its, other = (a, b) if side == 0 else (b, a)
        ws, others = (typed, word) if side == 0 else (word, typed)
        found = [n]                                                             # where it can begin
        k = n
        while k and min(out[k - 1]) >= 0 and other[out[k - 1][1 - side]] == its[y - 1 - (n - k)] == its[x - 1 - (n - k)]:
            k -= 1
            found.insert(0, k)
        k = 0
        while end + k < len(out) and min(out[end + k]) >= 0 and other[out[end + k][1 - side]] == its[x + k] == its[y + k]:
            k += 1
            found.append(n + k)

        def score(k: int) -> int:
            before = next((p[1 - side] for p in reversed(out[:k if k <= n else n]) if p[1 - side] >= 0), -1)
            at = before + 1 + max(0, k - n)
            return edge(ws, x + k - n) + edge(ws, y + k - n) + edge(others, at)
        best = max(found, key=lambda k: (score(k), -k))
        if best != n:
            lo, hi = min(best, n), max(best, n) + end - n
            theirs = [p[1 - side] for p in out[lo:hi] if p[1 - side] >= 0]
            ours = [p[side] for p in out[lo:hi] if p[side] >= 0]
            left = range(best - lo, best - lo + end - n)
            new = [(m, -1 if k in left else theirs.pop(0)) for k, m in enumerate(ours)]
            out[lo:hi] = new if side == 0 else [(j, i) for i, j in new]
        n = max(best, n) + end - n
    return out


def _ends(pairs: list[tuple[int, int]], a: str, b: str, word: list[int]) -> list[tuple[int, int]]:
    """Without the printed words that nothing was read of at the ends: letters typed there that match none of theirs are
    more than the text has."""
    for _ in range(2):                                      # from the front, then from the back
        first = next((n for n, (i, j) in enumerate(pairs) if i >= 0 and j >= 0 and a[i] == b[j]), None)
        if first is None:
            return []
        its = word[pairs[first][1]]
        pairs = [(i, j if j >= 0 and word[j] == its else -1) for i, j in pairs[:first]] + pairs[first:]
        pairs = [p for p in pairs if p != (-1, -1)][::-1]
    return pairs


# ---------------------------------------------------------------- word by word

class _Comparison:
    """What to say of each word, from which letter stands for which."""

    def __init__(self, text: Printed, mine: _Typed, words: list[_Word], pairs: list[tuple[int, int]]):
        self.text, self.mine, self.words = text, mine, words
        word_of = [n for n, w in enumerate(words) for _ in w.letters]
        self.offset = [0]
        for w in words:
            self.offset.append(self.offset[-1] + len(w.letters))
        self.covered = [j for _, j in pairs if j >= 0]                          # (in order)
        its = "".join(w.letters for w in words)
        self.got = {j for i, j in pairs if i >= 0 and j >= 0 and mine.letters[i] == its[j]}
        self.home: dict[int, list[int]] = {n: [] for n in range(word_of[self.covered[0]], word_of[self.covered[-1]] + 1)}
        self.extra: list[list[int]] = []
        n = 0
        while n < len(pairs):
            i, j = pairs[n]
            if i >= 0 and j < 0:
                end = n
                while end < len(pairs) and pairs[end][1] < 0:
                    end += 1
                self._more([p[0] for p in pairs[n:end]], pairs[n - 1] if n else None,
                           pairs[end] if end < len(pairs) else None, word_of)
                n = end
                continue
            if i >= 0:
                self.home[word_of[j]].append(i)
            n += 1
        for ks in self.home.values():
            ks.sort()

    def _more(self, ks: list[int], before, after, word_of: list[int]):
        """Letters that the printed text doesn't have there: in a word of its, or words of your own."""
        a = word_of[before[1]] if before else None
        b = word_of[after[1]] if after else None
        if a is not None and a == b:
            self.home[a] += ks
            return
        typed = self.mine.word
        last = typed[ks[0] - 1] if a is not None and ks[0] and before[0] >= 0 else None
        follows = typed[ks[-1] + 1] if b is not None and ks[-1] + 1 < len(typed) and after[0] >= 0 else None
        if last is not None and last == follows == typed[ks[0]] and len(ks) > 2:    # no spaces were typed
            last = follows = None
        own = []
        for k in ks:
            if typed[k] == last:
                self.home[a].append(k)
            elif typed[k] == follows:
                self.home[b].append(k)
            else:
                own.append(k)
        if own:
            self.extra.append(own)

    def state(self, n: int) -> str:
        """What to say of a printed word, by what was typed for it."""
        w, typed, hand = self.words[n], self.home[n], self.text.hand
        if not typed:
            return MISSING
        letters = "".join(self.mine.letters[k] for k in typed)
        printed = w.letters[max(0, self.covered[0] - self.offset[n]):self.covered[-1] + 1 - self.offset[n]]
        if letters == printed:
            return SHORT if any(self.mine.short[k] for k in typed) else SAME
        bar = any(self.mine.word[k] in self.mine.barred for k in typed)
        if hand.in_full(letters, bar) == printed or bar and _within(letters, printed):
            return SHORT
        if "\u0345" in unicodedata.normalize("NFD", w.text) and _less(letters, printed, "ι"):        # τωι for τῷ
            return SAME
        if self._runs_on(n, letters, printed):
            return SAME
        cut = not w.text[-1].isalpha()                                          # δ’ for δὲ, or δὲ for δ’
        if hand.usual(letters) == hand.usual(printed) or hand.dropped and (
                cut and letters[:-1] == printed and letters[-1] in hand.dropped
                or not cut and letters == printed[:-1] and printed[-1] in hand.dropped and self._vowel_after(n)):
            return SPELLED
        return DIFFERS

    def _runs_on(self, n: int, letters: str, printed: str) -> bool:
        """Whether all it lacks is an "a" that was typed with the "e" of the next word, without a space between them."""
        if n + 1 not in self.home or not self.home[n + 1] or letters != printed[:-1]:
            return False
        two = printed[-1] + self.words[n + 1].letters[0]
        return self.mine.word[self.home[n][-1]] == self.mine.word[self.home[n + 1][0]] and any(
            two == a and self.words[n + 1].letters[0] == b for a, b in self.text.hand.alike)

    def _vowel_after(self, n: int) -> bool:
        return n + 1 < len(self.words) and self.words[n + 1].letters[0] in "αειουηω"

    def reading(self) -> Reading:
        """All of it."""
        seen: list[tuple[int, Seen]] = [(ks[0], Seen(EXTRA, self.mine.said(ks), "")) for ks in self.extra]
        pieces: list[tuple[str, str]] = []
        letters = same = last = 0
        before = None
        for n in self.home:
            w, typed, state = self.words[n], self.home[n], self.state(n)
            inside = [self.covered[0] <= j <= self.covered[-1] for j in range(self.offset[n], self.offset[n + 1])]
            got = [state in (SAME, SHORT) or j in self.got for j in range(self.offset[n], self.offset[n + 1])]
            letters += sum(inside)
            same += sum(g and i for g, i in zip(got, inside))
            last = typed[0] if typed else last
            seen.append((last, Seen(state, self.mine.said(typed), w.text)))
            if before is not None:
                text = self.text.passages[before.p][3]
                pieces += [(text[before.end:], ""), ("\n", "")] if before.p != w.p else [(text[before.end:w.start], "")]
            pieces += _coloured(w, state, got, inside)
            before = w
        end = re.match(r"\S*", self.text.passages[before.p][3][before.end:]).group()
        first = self.words[next(iter(self.home))]
        seen.sort(key=lambda x: x[0])
        return Reading(tuple(_joined([*pieces, (end, "")])), tuple(_paired([s for _, s in seen])), (first.p, first.start),
                       (self.text.cite(first.p), self.text.cite(before.p)), letters, same)


def _within(short: str, full: str) -> bool:
    """Whether a word written short has only letters of the whole one, in order, from its first."""
    rest = iter(full)
    return short[:1] == full[:1] and all(ch in rest for ch in short)


def _less(more: str, letters: str, ch: str) -> bool:
    """Whether taking one of these out of the longer gives the other."""
    return len(more) == len(letters) + 1 and any(x == ch and more[:k] + more[k + 1:] == letters for k, x in enumerate(more))


def _coloured(w: _Word, state: str, got: list[bool], inside: list[bool]) -> list[tuple[str, str]]:
    """A printed word: the letters you don't have in colour, or all of it when you have more than it does."""
    whole = state != DIFFERS or all(g or not i for g, i in zip(got, inside))
    out = []
    for k, i in enumerate(w.at):
        a, b = i if k else w.start, w.at[k + 1] if k + 1 < len(w.at) else w.end
        say = OUTSIDE if not inside[k] else ("" if state == SAME else state) if whole else ("" if got[k] else DIFFERS)
        out.append((w.text[a - w.start:b - w.start], say))
    return out


def _joined(pieces: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """The same with pieces of one colour together."""
    out: list[tuple[str, str]] = []
    for text, state in pieces:
        if text and out and out[-1][1] == state and "\n" not in (text, out[-1][0]):
            out[-1] = out[-1][0] + text, state
        elif text:
            out.append((text, state))
    return out


def _paired(seen: list[Seen]) -> list[Seen]:
    """Without those that are the same. Words left out in a row are one, and where you have others for them it's a word that
    differs."""
    out: list[Seen] = []
    for s in seen:
        if out and s.state == out[-1].state == MISSING:
            out[-1] = Seen(MISSING, "", f"{out[-1].printed} {s.printed}")
        elif out and {s.state, out[-1].state} == {MISSING, EXTRA}:
            out[-1] = Seen(DIFFERS, s.mine or out[-1].mine, s.printed or out[-1].printed)
        else:
            out.append(s)
    return [s for s in out if s.state != SAME]
