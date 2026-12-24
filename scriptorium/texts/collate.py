"""One edition of a text beside another: which words go together, and where the two differ.

They're matched by their words alone, not by their numbers, as editions don't all number alike, and one you paste may have
no numbers at all. Accents, long marks, capitals, a ν that may be there or not, a vowel left out (δ’) and an editor's way of
spelling (quom for cum) don't make another word of it; those that differ in only that are marked apart.

Passages here are (cite, kind, text), as importing/tei.py gives them."""
from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import NamedTuple

from scriptorium.lang import latin_spelling
from scriptorium.lang.languages import bare, match_key, word_re
from scriptorium.lang.same_word import APOSTROPHES, alike, letters_key

RUNS = (8, 5, 3, 2, 1)      # so many words in a row that come once in each text show where one goes on in the other
SMALL = 60_000              # pairs of words: in a stretch no longer than this, every word is compared with every other
CHANCE = 0.2                # when fewer than this many of a stretch's words match, they match by chance
OUTSIDE = 40                # words at either end that only one of them has: more than this, and the other starts later
FAR = 60                    # words in a row that the other lacks: a gap in it, not another reading
DIFFERS, MARKS, LACKS, CITE, GONE = "differs", "marks", "lacks", "cite", "gone"
_NAMED = re.compile(r"([^\W\d_]{1,10}\.)\s+(?=\S)")
_BEFORE = re.compile(r"\S*$")           # what belongs to the next word: an opening quote or bracket

Match = tuple[int, int, int]            # (word of the one, word of the other, how many match from there)
Passage = tuple[str, str, str]


class Word(NamedTuple):
    """A word of an edition: its passage, and where in it."""
    p: int
    start: int
    end: int
    text: str


class Difference(NamedTuple):
    """Where the two have something else: the words of each, "" for none, and the row it's in."""
    cite: str
    mine: str
    other: str
    row: int
    only_marks: bool = False


@dataclass
class Cell:
    """What one edition has in a row: pieces of text, each with DIFFERS, MARKS, … or ""."""
    cite: str = ""
    pieces: list[tuple[str, str]] = field(default_factory=list)

    @property
    def text(self) -> str:
        """All of it."""
        return "".join(t for t, _ in self.pieces)


@dataclass
class Row:
    """A line or paragraph of your edition, and what the other has for it. passage: which of yours it is, None for
    a line that's only in the other."""
    kind: str
    passage: int | None
    mine: Cell
    other: Cell


def with_speakers(other: list[Passage], mine: list[Passage]) -> list[Passage]:
    """A play as it was pasted, with who speaks ("ΚΡ." on a line of its own, or before the words) told from what they say,
    by the names of those who speak in yours."""
    names = {_letters(text) for _, kind, text in mine if kind == "sp"}
    if not names:
        return other

    def names_one(text: str) -> bool:
        its = _letters(text)
        return len(its) > 1 and any(n.startswith(its) for n in names)
    out: list[Passage] = []
    for cite, kind, text in other:
        inline = _NAMED.match(text) if kind in ("l", "p") else None
        if kind in ("l", "p") and len(text.split()) <= 2 and names_one(text):
            out.append(("", "sp", text))
        elif inline and names_one(inline[1]):
            out += [("", "sp", inline[1]), (cite, kind, text[inline.end():])]
        else:
            out.append((cite, kind, text))
    return out


def _letters(text: str) -> str:
    return "".join(c for c in bare(text) if c.isalpha())


# ---------------------------------------------------------------- which words go together
def _once(keys: list[str], start: int, end: int, n: int) -> dict[tuple, int]:
    """{n words in a row: where}, for those that come once between two places."""
    runs = [tuple(keys[i:i + n]) for i in range(start, end - n + 1)]
    count = Counter(runs)
    return {r: start + i for i, r in enumerate(runs) if count[r] == 1}


def _in_order(pairs: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The most of these places that are in the same order in both texts. pairs: sorted by the first's."""
    ends, last, before = [], [], [-1] * len(pairs)
    for k, (_, j) in enumerate(pairs):
        at = bisect_left(ends, j)
        if at == len(ends):
            ends.append(j)
            last.append(k)
        else:
            ends[at], last[at] = j, k
        before[k] = last[at - 1] if at else -1
    out, k = [], last[-1] if last else -1
    while k >= 0:
        out.append(pairs[k])
        k = before[k]
    return out[::-1]


def align(a: list[str], b: list[str]) -> list[Match]:
    """The words of two texts that go together, in order: [(where in a, where in b, how many)]."""
    found: list[Match] = []
    todo = [(0, len(a), 0, len(b))]
    while todo:
        i1, i2, j1, j2 = todo.pop()
        start = 0
        while i1 + start < i2 and j1 + start < j2 and a[i1 + start] == b[j1 + start]:
            start += 1
        if start:
            found.append((i1, j1, start))
            i1, j1 = i1 + start, j1 + start
        end = 0
        while i1 < i2 - end and j1 < j2 - end and a[i2 - end - 1] == b[j2 - end - 1]:
            end += 1
        if end:
            i2, j2 = i2 - end, j2 - end
            found.append((i2, j2, end))
        if i1 >= i2 or j1 >= j2:
            continue
        if (i2 - i1) * (j2 - j1) <= SMALL:
            blocks = SequenceMatcher(None, a[i1:i2], b[j1:j2], autojunk=False).get_matching_blocks()
            if min(i2 - i1, j2 - j1) <= 12 or sum(x.size for x in blocks) >= CHANCE * min(i2 - i1, j2 - j1):
                found += [(i1 + x.a, j1 + x.b, x.size) for x in blocks if x.size]
            continue
        for n in RUNS:
            its, others = _once(a, i1, i2, n), _once(b, j1, j2, n)
            anchors = _in_order(sorted((i, others[r]) for r, i in its.items() if r in others))
            if len(anchors) >= (1 if n > 2 else 3):
                break
        else:
            continue                                    # nothing in common
        at = i1, j1
        for i, j in [*anchors, (i2, j2)]:
            todo.append((at[0], i, at[1], j))
            at = i, j
    return _merged(found)


def _merged(found: list[Match]) -> list[Match]:
    """In order, with those that follow on each other made one."""
    out: list[Match] = []
    for i, j, n in sorted(found):
        if out and out[-1][0] + out[-1][2] == i and out[-1][1] + out[-1][2] == j:
            out[-1] = out[-1][0], out[-1][1], out[-1][2] + n
        else:
            out.append((i, j, n))
    return out


# ---------------------------------------------------------------- the two beside each other
class Collation:
    """Two editions of a text, matched. rows: all of yours in order, each passage with what the other has for it.
    differences: where they differ, in order. words: how many of yours the other could have, and `same` how many of them it
    has. covers: the first and last passage of yours that the other has anything of, None if they have nothing in
    common. more: how many words the other has before or after all of yours."""

    def __init__(self, mine: list[Passage], other: list[Passage], lang: str):
        self.mine, self.other = mine, other
        self.a, self.b = _words(mine, lang), _words(other, lang)
        self.matches = align([letters_key(w.text) for w in self.a], [letters_key(w.text) for w in self.b])
        self._old = [latin_spelling.is_old({bare(w.text) for w in its}) for its in (self.a, self.b)]
        self.rows: list[Row] = []
        self.differences: list[Difference] = []
        self.words = self.same = self.more = 0
        self.covers: tuple[int, int] | None = None
        self.first_row = [0] * (len(mine) + 1)          # where each passage of yours is in the rows
        if self.matches:
            self._match()
        self._rows()

    @property
    def alike(self) -> float:
        """How much of the shorter one the other has: 1 for all of it. If all that matches is a few words of two long texts,
        it's how much of all their words those are."""
        whole = self.same / max(1, min(len(self.a), len(self.b)))
        return self.same / max(1, min(self.words, len(self.b) - self.more)) if whole > 0.1 else whole

    def _match(self):
        """Say of each word whether the other has it, and of each word of the other's which passage of yours it goes with."""
        a, b, its = self.a, self.b, list(self.matches)
        first, last = its[0], its[-1]
        from_a, from_b = (0 if x <= OUTSIDE else x for x in first[:2])
        to_a, to_b = (n if n - x - last[2] <= OUTSIDE else x + last[2] for x, n in ((last[0], len(a)), (last[1], len(b))))
        self.covers = a[from_a].p, a[to_a - 1].p
        self.words, self.same, self.more = to_a - from_a, sum(n for *_, n in its), len(b) - to_b + from_b
        self.tag_a, self.tag_b = [""] * len(a), [""] * len(b)
        self.home: list[int | None] = [None] * len(b)           # the passage of yours a word of the other's is in, …
        self.alone: dict[int, int] = {}                         # … or, for one that's in none, the one it comes after
        self.lacks_a: dict[int, int] = {}                       # {word of yours: words the other has more before it}
        self.gaps: list[tuple[int, int, int, int]] = []         # [(from, to, from, to)] where they differ
        self.outside = from_a, to_a, from_b, to_b
        at = from_a, from_b
        for i, j, n in [*its, (to_a, to_b, 0)]:
            if i > at[0] or j > at[1]:
                self._gap(at[0], i, at[1], j)
            for k in range(n):
                self.home[j + k] = a[i + k].p
                if a[i + k].text != b[j + k].text and _exact(a[i + k].text) != _exact(b[j + k].text):
                    self._marks(i + k, j + k)
            at = i + n, j + n

    def _marks(self, i: int, j: int):
        self.tag_a[i] = self.tag_b[j] = MARKS
        self.gaps.append((i, i + 1, j, j + 1))

    def _alike(self, mine: str, other: str) -> bool:
        """Whether two words that stand in the same place are the same one."""
        (a, b), (old_a, old_b) = (bare(mine), bare(other)), self._old
        return alike(mine, other) or old_a and latin_spelling.old_nominative(a, b) or \
            old_b and latin_spelling.old_nominative(b, a)

    def _gap(self, i1: int, i2: int, j1: int, j2: int):
        """Words that differ, or that only one of them has."""
        a, b = self.a, self.b
        if i2 - i1 == j2 - j1 and all(self._alike(a[i1 + k].text, b[j1 + k].text) for k in range(i2 - i1)):    # ἀλλ’ and ἀλλὰ
            for k in range(i2 - i1):
                self.home[j1 + k] = a[i1 + k].p
                self._marks(i1 + k, j1 + k)
            self.same += i2 - i1
            return
        if i2 > i1 and j2 > j1 and _joined(a[i1:i2]) & _joined(b[j1:j2]):
            for i in range(i1, i2):             # quo minus and quominus
                self.tag_a[i] = MARKS
            for j in range(j1, j2):
                self.home[j], self.tag_b[j] = a[i1].p, MARKS
            self.gaps.append((i1, i2, j1, j2))
            self.same += i2 - i1
            return
        for i in range(i1, i2):
            self.tag_a[i] = DIFFERS if i2 - i1 <= FAR or j2 - j1 > FAR // 4 else GONE
        for j in range(j1, j2):
            self.tag_b[j] = DIFFERS
        self.gaps.append((i1, i2, j1, j2))
        if i2 > i1:                             # each goes with the word of yours that's as far along
            for j in range(j1, j2):
                self.home[j] = a[i1 + (j - j1) * (i2 - i1) // (j2 - j1)].p
            return
        before, after = a[i1 - 1].p if i1 else None, a[i1].p if i1 < len(a) else None
        for j in range(j1, j2):
            p = b[j].p
            if j1 and b[j1 - 1].p == p and before is not None:          # in the line that began before
                self.home[j] = before
            elif j2 < len(b) and b[j2].p == p and after is not None:    # or in the one that goes on after
                self.home[j] = after
            elif before == after and before is not None:
                self.home[j] = before
            else:                                                       # a line of its own
                self.alone[j] = before if before is not None else -1

    def _rows(self):
        """Lay the two out: a row for each passage of yours, and for each line that only the other has."""
        a, b = self.a, self.b
        its: dict[int, list[int]] = {}
        for i, w in enumerate(a):
            its.setdefault(w.p, []).append(i)
        homes: dict[int, list[int]] = {}
        loose: dict[int, dict[int, list[int]]] = {}
        if self.matches:
            for j, p in enumerate(self.home):
                if p is not None:
                    homes.setdefault(p, []).append(j)
                elif j in self.alone:
                    loose.setdefault(self.alone[j], {}).setdefault(b[j].p, []).append(j)
        extra_a, extra_b = self._insertions()
        row_of_a, row_of_b = {}, {}
        firsts: list[int | None] = []                   # the other's first word in each row

        def add_loose(after: int):
            for p, words in loose.get(after, {}).items():
                for j in words:
                    row_of_b[j] = len(self.rows)
                firsts.append(words[0])
                its = self._cell(b, words, self.other, self.tag_b, {})
                self.rows.append(Row(self.other[p][1], None, Cell("", [("  ", LACKS)]), its))
        add_loose(-1)
        for p, (cite, kind, text) in enumerate(self.mine):
            self.first_row[p] = len(self.rows)
            words = its.get(p, [])
            for i in words:
                row_of_a[i] = len(self.rows)
            for j in homes.get(p, ()):
                row_of_b[j] = len(self.rows)
            firsts.append(homes[p][0] if p in homes else None)
            if kind not in ("l", "p"):
                self.rows.append(Row(kind, p, Cell(cite, [(text, "")]), Cell()))
                continue
            mine = Cell(cite, [(text, "")]) if not words else self._cell(
                a, words, self.mine, self.tag_a if self.matches else None, extra_a)
            theirs = self._cell(b, homes.get(p, []), self.other, self.tag_b, extra_b) if self.matches else Cell()
            if self.covers and self.covers[0] <= p <= self.covers[1] and words and not theirs.pieces:
                theirs = Cell("", [("  ", LACKS)])
            self.rows.append(Row(kind, p, mine, theirs))
            add_loose(p)
        self.first_row[-1] = len(self.rows)
        self._speakers(firsts)
        for i1, i2, j1, j2 in self.gaps if self.matches else ():
            row = row_of_a.get(i1) if i2 > i1 else row_of_b.get(j1)
            row = row if row is not None else 0
            only = i2 > i1 and self.tag_a[i1] == MARKS
            cite = self.rows[row].mine.cite or self.rows[row].other.cite or next(
                (f"after {r.mine.cite}" for r in self.rows[row::-1] if r.mine.cite), "")
            self.differences.append(Difference(cite, _said(self.mine, a, i1, i2), _said(self.other, b, j1, j2), row, only))

    def _speakers(self, firsts: list[int | None]):
        """Who speaks in the other edition: beside your speaker's name, or before the words where yours has none."""
        for n, (row, j) in enumerate(zip(self.rows, firsts)):
            if j is None or not (name := self._speaker(j)):
                continue
            above = next((r for r in reversed(self.rows[:n]) if r.kind != "h"), None) if n else None
            if above is not None and above.kind == "sp" and not above.other.pieces:
                above.other = Cell("", [(name, "")])
            else:
                row.other.pieces.insert(0, (name + "  ", CITE))

    def _speaker(self, j: int) -> str:
        """The speaker's name right before a word of the other's, or ""."""
        p = self.b[j].p
        first = j == 0 or self.b[j - 1].p != p
        return self.other[p - 1][2] if first and p and self.other[p - 1][1] == "sp" else ""

    def _insertions(self) -> tuple[dict[int, bool], dict[int, bool]]:
        """The words of each before which the other has something more, within a passage."""
        extra_a, extra_b = {}, {}
        for i1, i2, j1, j2 in self.gaps if self.matches else ():
            if i1 == i2 and j1 not in self.alone and (i1 < len(self.a) or i1):
                at_end = i1 == len(self.a) or self.home[j1] != self.a[i1].p
                extra_a[i1 - 1 if at_end else i1] = at_end
            elif j1 == j2 and self.tag_a[i1] == DIFFERS and (j1 < len(self.b) or j1):
                at_end = j1 == len(self.b) or self.home[j1] != self.a[i1].p
                if not at_end or self.home[j1 - 1] == self.a[i1].p:
                    extra_b[j1 - 1 if at_end else j1] = at_end
        return extra_a, extra_b

    def _cell(self, words: list[Word], its: list[int], passages: list[Passage], tags: list[str] | None,
              extra: dict[int, bool]) -> Cell:
        """The text from the first of some words to the last, with what follows each. A new passage of the other edition's
        starts with its number."""
        if not its:
            return Cell()
        cell = Cell(passages[words[its[0]].p][0])
        out, last_p = cell.pieces, None
        for n, k in enumerate(its):
            w = words[k]
            text = passages[w.p][2]
            whole_before = k == 0 or words[k - 1].p != w.p
            begin = 0 if whole_before else _opening(text, words[k - 1].end, w.start)
            ends = k + 1 == len(words) or words[k + 1].p != w.p
            end = len(text) if ends else _opening(text, w.end, words[k + 1].start)
            if last_p is not None and last_p != w.p:
                if out and not out[-1][0].endswith((" ", "\n")):
                    out.append((" ", ""))
                if passages[w.p][0] and passages[w.p][0] != passages[last_p][0]:
                    out.append((passages[w.p][0] + " ", CITE))
            last_p = w.p
            tag = tags[k] if tags else ""
            if extra.get(k) is False:
                out += [("  ", LACKS), (" ", "")]
            joined = tag and n and out and out[-1][0].strip() == "" and len(out) > 1 and out[-2][1] == tag == DIFFERS
            out += [(text[begin:w.start], tag if joined and not text[begin:w.start] else ""), (w.text, tag), (text[w.end:end], "")]
            if extra.get(k) is True:
                out += [(" ", ""), ("  ", LACKS)]
        cell.pieces = _tidy(out)
        return cell


def _joined(words: list[Word]) -> set[str]:
    """What some words are when they're written as one."""
    return {"".join(letters_key(w.text) for w in words), letters_key("".join(w.text for w in words))}


def _opening(text: str, end: int, start: int) -> int:
    """Where the next word's own part of the text begins, between two words: at its opening bracket."""
    return start - len(_BEFORE.search(text[end:start]).group()) if re.search(r"\s", text[end:start]) else start


def _tidy(pieces: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Without empty pieces, and with neighbours of one kind joined."""
    out: list[tuple[str, str]] = []
    for text, tag in pieces:
        if text and out and out[-1][1] == tag and tag != LACKS:
            out[-1] = out[-1][0] + text, tag
        elif text:
            out.append((text, tag))
    return out


def _exact(word: str) -> str:
    """A word with its accents, whichever sign it has for a vowel that's left out: some texts write a smooth breathing."""
    plain = unicodedata.normalize("NFD", word)
    if len(plain) > 2 and plain[-1] == "\u0313" or plain[-1:] in tuple(APOSTROPHES):
        word = unicodedata.normalize("NFC", plain[:-1]) + "’"
    elif len(plain) == 2 and plain[-1] == "\u0313":
        word = plain[0] + "’"
    return match_key(word)


def _words(passages: list[Passage], lang: str) -> list[Word]:
    return [Word(p, m.start(), m.end(), m.group()) for p, (_, kind, text) in enumerate(passages) if kind in ("l", "p")
            for m in word_re(lang).finditer(text)]


def _said(passages: list[Passage], words: list[Word], start: int, end: int, most: int = 12) -> str:
    """Some words as they stand in the text, or how many when they're many."""
    if end - start > most:
        return " ".join(w.text for w in words[start:start + 5]) + f" … ({end - start} words)"
    return " ".join(w.text for w in words[start:end])
