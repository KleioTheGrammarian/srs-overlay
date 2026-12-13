"""MnemoType: a timed typing test on texts from the library.

Every letter you type is graded against the text:
  300  right letter, right diacritics
  100  right letter, a diacritic wrong or missing (accent, breathing, iota
       subscript, diaeresis or a long/short mark: each has its own colour)
   50  right letter, wrong capital (or σ for ς)
    0  wrong letter
A hit (anything but 0) adds one to the combo; a wrong letter ends it. A word
typed with every letter perfect turns gold.

Challenge mode has no fixed length: you start with 10 seconds, every right
letter and space adds a little time and every mistake takes some away.
"""
from __future__ import annotations

import random
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

PERFECT, DIACRITIC, FORM, MISS = 300, 100, 50, 0

# what went wrong with a letter; each has its own colour on the page
OK, BREATHING, ACCENT, IOTA, DIAERESIS, LENGTH, CAPITAL, WRONG = (
    "ok", "breathing", "accent", "iota", "diaeresis", "length", "capital", "wrong")
MARKS = {"́": ACCENT, "̀": ACCENT, "͂": ACCENT, "̂": ACCENT,
         "̓": BREATHING, "̔": BREATHING, "ͅ": IOTA, "̈": DIAERESIS,
         "̄": LENGTH, "̆": LENGTH}
MARK_ORDER = (BREATHING, ACCENT, IOTA, DIAERESIS, LENGTH)     # when several are wrong, the first counts

# Challenge mode. Each keystroke a right letter needs (the letter, and one for each of its
# diacritics, as dead keys type them) and each space adds time: 0.45 s at first, half that
# after 75 seconds, a quarter after 150, so every run ends. Mistakes cost a fixed amount.
# Balanced by simulation: about half a minute at 20 wpm, a minute at 30, two at 40, three
# and a half at 60; typing 8% of letters wrong roughly halves it.
CHALLENGE_START = 10.0
CHALLENGE_GAIN = 0.45
CHALLENGE_HALF_LIFE = 75.0
CHALLENGE_COST = {WRONG: 2.0, BREATHING: 1.0, ACCENT: 1.0, IOTA: 0.75, DIAERESIS: 0.5, LENGTH: 0.5,
                  CAPITAL: 0.5}

# characters that look the same count as the same: ' for ’, - for —, and so on
_LOOKALIKE = str.maketrans({
    "'": "’", "ʼ": "’", "᾽": "’", "᾿": "’", "‘": "’", "′": "’",
    "“": '"', "”": '"', "„": '"', "«": '"', "»": '"',
    "–": "-", "—": "-", "‐": "-", "‑": "-", "−": "-",
    "·": "·", "⸱": "·", "⋅": "·",
})
_SIGMAS = str.maketrans({"ς": "σ", "ϲ": "σ", "Ϲ": "Σ"})

# editors' marks and scanning debris nobody should have to type
_EDITORIAL = re.compile(r"[<>〈〉⟨⟩⟦⟧\[\]{}†‡*+=~|]")
_SPACING_BREATHING = re.compile(r"([᾿῾])(\w)")
SENTENCE_END = re.compile(r"[.;·!?»”\"]\s*$")

SAMPLES = {      # for an empty library
    "grc": "ἐν ἀρχῇ ἦν ὁ λόγος, καὶ ὁ λόγος ἦν πρὸς τὸν θεόν, καὶ θεὸς ἦν ὁ λόγος. οὗτος ἦν ἐν ἀρχῇ "
           "πρὸς τὸν θεόν. πάντα δι’ αὐτοῦ ἐγένετο, καὶ χωρὶς αὐτοῦ ἐγένετο οὐδὲ ἕν ὃ γέγονεν.",
    "la": "Gallia est omnis divisa in partes tres, quarum unam incolunt Belgae, aliam Aquitani, tertiam "
          "qui ipsorum lingua Celtae, nostra Galli appellantur. Hi omnes lingua, institutis, legibus "
          "inter se differunt.",
}


# ---------------------------------------------------------------- text
def letters(word: str) -> list[str]:
    """A word as the letters you type: each with its diacritics (λόγος → λ ό γ ο ς)."""
    out: list[str] = []
    for ch in unicodedata.normalize("NFC", word):
        if out and unicodedata.combining(ch):
            out[-1] += ch
        else:
            out.append(ch)
    return out


def clean(text: str) -> str:
    """Library text as you'd type it: no editors' marks, old-style breathings
    (῾Ρώμης) joined to their letter, single spaces."""
    text = _SPACING_BREATHING.sub(lambda m: m.group(2) + ("̓" if m.group(1) == "᾿" else "̔"), text)
    text = _EDITORIAL.sub("", unicodedata.normalize("NFC", text))
    return unicodedata.normalize("NFC", re.sub(r"\s+", " ", text)).strip()


def words_of(text: str) -> list[str]:
    """The words to type: anything with at least one letter in it."""
    return [w for w in clean(text).split(" ") if any(ch.isalpha() for ch in w)]


# ---------------------------------------------------------------- grading
def _parts(letter: str) -> tuple[str, frozenset]:
    d = unicodedata.normalize("NFD", letter.translate(_LOOKALIKE))
    return "".join(ch for ch in d if not unicodedata.combining(ch)), \
        frozenset(ch for ch in d if unicodedata.combining(ch))


def grade(typed: str, target: str) -> tuple[int, str]:
    """(points, what went wrong) for one typed letter against the text's."""
    if typed == target:
        return PERFECT, OK
    (base_t, marks_t), (base_c, marks_c) = _parts(target), _parts(typed)
    if base_t == base_c and marks_t == marks_c:
        return PERFECT, OK
    if base_t.lower().translate(_SIGMAS) != base_c.lower().translate(_SIGMAS):
        return MISS, WRONG
    wrong_marks = {MARKS.get(m, ACCENT) for m in marks_t ^ marks_c}
    kind = next((k for k in MARK_ORDER if k in wrong_marks), None)
    if kind:
        return (FORM if base_t != base_c else DIACRITIC), kind
    return FORM, CAPITAL


def keystrokes(letter: str) -> int:
    """Keys a letter takes: itself and one for each diacritic (ᾧ: 4)."""
    return 1 + sum(1 for ch in unicodedata.normalize("NFD", letter) if unicodedata.combining(ch))


def challenge_gain(elapsed: float) -> float:
    """Seconds a keystroke earns in challenge mode, this far into the run."""
    return CHALLENGE_GAIN * 0.5 ** (max(0.0, elapsed) / CHALLENGE_HALF_LIFE)


# ---------------------------------------------------------------- the test
@dataclass
class Typed:
    """One letter as you typed it, with the points it got and what was wrong with it (OK, ACCENT, WRONG and so
    on)."""
    char: str
    points: int
    kind: str
    time: float = 0.0               # seconds it won or lost in challenge mode


@dataclass
class Test:
    """One run: the words, what you've typed, the combo and the score."""
    words: list[str]
    seconds: int = 30
    more_coming: bool = True        # False: the text ends with the last word
    challenge: bool = False         # start short, win time by typing, lose it with mistakes
    targets: list[list[str]] = field(init=False)
    typed: list[list[Typed]] = field(init=False)
    word: int = 0                   # the word being typed
    combo: int = 0
    best_combo: int = 0
    score: int = 0
    counts: Counter = field(init=False)
    finished_words: int = 0         # words done: finished with a space, or the text's last word
    started: float | None = None
    ended: float | None = None
    bank: float = 0.0               # challenge mode: seconds won (or lost) so far
    last_change: float = 0.0        # challenge mode: the latest time won or lost, to show

    def __post_init__(self):
        self.targets = [letters(w) for w in self.words]
        self.typed = [[]]
        self.counts = Counter()
        if self.challenge:
            self.seconds = CHALLENGE_START

    # -- input; each returns True when something changed
    def type(self, ch: str, now: float) -> bool:
        """Take one key press at time `now` and grade it. The first one starts the clock. True if it changed
        anything; False if it was ignored: a space before the word is complete, or a letter after."""
        if self.ended is not None or not ch:
            return False
        parts = letters(ch) if len(ch) > 1 else [ch]
        if len(parts) > 1:                          # several letters at once (an input method)
            return any([self.type(p, now) for p in parts])
        ch = unicodedata.normalize("NFC", ch)
        if self.word >= len(self.targets):
            return False                            # waiting for more words
        if self.started is None:
            self.started = now
        elif self.time_left(now) <= 0:
            self.finish(now)                        # the clock ran out before this key
            return True
        target, done = self.targets[self.word], self.typed[self.word]
        if ch == " ":
            if len(done) < len(target):
                return False                        # finish the word first
            return self._next_word(now)
        if all(unicodedata.combining(c) for c in ch):
            if not done:
                return False
            last = done.pop()                       # a separate accent key: add it to the last letter
            self._uncount(last)
            self.bank -= last.time                  # graded again as a whole, time and all
            ch = unicodedata.normalize("NFC", last.char + ch)
            done.append(self._graded(ch, target[len(done)], now, keep_combo=True))
            return True
        if len(done) >= len(target):
            return False                            # the word is already complete
        done.append(self._graded(ch, target[len(done)], now))
        if not self.more_coming and self.word == len(self.words) - 1 and len(done) == len(target):
            self._next_word(now, space=False)       # the last word of the text: that's the end
        return True

    def backspace(self, whole_word: bool = False) -> bool:
        """Take back the last letter of this word, or all of it, with its points. Time lost to a mistake in
        challenge mode stays lost. Words already finished can't be gone back to."""
        done = self.typed[self.word]
        if self.ended is not None or not done:
            return False
        for _ in range(len(done) if whole_word else 1):
            t = done.pop()
            self._uncount(t)
            if t.time > 0:                          # time won goes back; time lost stays lost
                self.bank -= t.time
                self.last_change = -t.time
        return True

    def _graded(self, ch: str, target: str, now: float, keep_combo: bool = False) -> Typed:
        points, kind = grade(ch, target)
        self.score += points
        self.counts[kind] += 1
        if not keep_combo:
            self.combo = self.combo + 1 if points else 0
            self.best_combo = max(self.best_combo, self.combo)
        change = 0.0
        if self.challenge:
            change = keystrokes(target) * challenge_gain(now - self.started) if points == PERFECT \
                else -CHALLENGE_COST[kind]
            self.bank += change
            self.last_change = change
        return Typed(ch, points, kind, change)

    def _uncount(self, t: Typed):
        self.score -= t.points
        self.counts[t.kind] -= 1

    def _next_word(self, now: float, space: bool = True) -> bool:
        self.finished_words += 1
        if self.word == len(self.words) - 1 and not self.more_coming:
            self.finish(now)                        # the end of the text
            return True
        if self.challenge and space:
            self.last_change = challenge_gain(now - self.started)
            self.bank += self.last_change
        self.word += 1
        self.typed.append([])
        return True

    def add_words(self, words: list[str], more_coming: bool):
        """Put more words on the end. With more_coming, the test waits for further ones instead of ending at
        the last."""
        self.words += words
        self.targets += [letters(w) for w in words]
        self.more_coming = more_coming

    # -- time
    def limit(self) -> float:
        """Seconds the run lasts: fixed, or in challenge mode the start plus what you've won."""
        return self.seconds + self.bank

    def time_left(self, now: float) -> float:
        """Seconds left on the clock: all of them until the first key."""
        if self.started is None:
            return float(self.limit())
        return max(0.0, self.limit() - ((self.ended or now) - self.started))

    def finish(self, now: float):
        """End the test now, or at the moment its time ran out if that's earlier. Does nothing if it has
        ended."""
        if self.ended is None:
            self.started = self.started if self.started is not None else now
            self.ended = min(now, self.started + self.limit())

    # -- what the page shows
    def perfect(self, i: int) -> bool:
        """Every letter of a finished word right."""
        return i < self.finished_words and all(t.points == PERFECT for t in self.typed[i])

    def results(self) -> dict:
        """What the results page shows: words a minute counting right letters only (wpm) and every letter
        typed (raw), accuracy, score, best combo, how many letters went wrong in each way, and how many
        words were perfect."""
        minutes = max((self.ended or 0) - (self.started or 0), 1.0) / 60
        typed = sum(self.counts.values())
        right = self.counts[OK]
        return {
            "wpm": (right + self.finished_words) / 5 / minutes,     # spaces count, as usual
            "raw": (typed + self.finished_words) / 5 / minutes,
            "accuracy": 100 * right / typed if typed else 0.0,
            "score": self.score,
            "best_combo": self.best_combo,
            "counts": +self.counts,
            "words": sum(self.perfect(i) for i in range(self.finished_words)),
            "lasted": (self.ended or 0) - (self.started or 0),
            "challenge": self.challenge,
        }


# ---------------------------------------------------------------- where the words come from
class Source:
    """Words from one library text, from a given line or paragraph onwards."""

    def __init__(self, lines: list[tuple[int, str, str]], start: int = 0, word: int = 0):
        self.lines = lines                  # [(seq, cite, text)] of verse lines and paragraphs
        self.at, self.word = max(0, min(start, len(lines))), word

    @property
    def exhausted(self) -> bool:
        """Whether every word of the text has been taken."""
        return self.at >= len(self.lines)

    def position(self) -> tuple[int, int]:
        """Where the next word is: (line, word in the line), both counted from 0."""
        return self.at, self.word

    def cite(self) -> str:
        """The citation of the line the next word is in, or nothing at the end of the text."""
        return self.lines[self.at][1] if not self.exhausted else ""

    def take(self, n: int) -> tuple[list[str], list[tuple[int, int]]]:
        """Up to n words, with where each came from (line index, word in the line)."""
        words, where = [], []
        while len(words) < n and not self.exhausted:
            line = words_of(self.lines[self.at][2])
            if self.word < len(line):
                k = min(n - len(words), len(line) - self.word)
                words += line[self.word:self.word + k]
                where += [(self.at, self.word + j) for j in range(k)]
                self.word += k
            if self.word >= len(line):
                self.at, self.word = self.at + 1, 0
        return words, where


def random_start(lines: list[tuple[int, str, str]], rng: random.Random | None = None) -> int:
    """A line or paragraph to start at: one that begins a sentence, when one is near."""
    if not lines:
        return 0
    rng = rng or random.Random()
    i = rng.randrange(max(1, len(lines) - 20))
    for j in range(i, min(i + 40, len(lines))):
        if j == 0 or SENTENCE_END.search(lines[j - 1][2]):
            return j
    return i
