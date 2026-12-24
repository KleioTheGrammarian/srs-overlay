"""Exercises for writing Greek and Latin: change a sentence, join two, or translate one. They're in resources/exercises, a
plain file for each language, written for Scriptorium (the README there has the format).

An answer is never marked wrong: there's often more than one way to say a thing. compare() says which of the answers given
it is, or which of them it's nearest to and where it differs from that one."""
from __future__ import annotations

import os
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache

from scriptorium import paths
from scriptorium.lang.languages import LANGUAGES, match_key, word_re
from scriptorium.lang.same_word import accent_key, accented, alike, letters_key

FOLDER = os.path.join(paths.RESOURCES, "exercises")
KINDS = {"c": "Change", "j": "Join", "t": "Translate"}
LEVELS = {1: "Simple", 2: "Fuller", 3: "Harder"}


@dataclass(frozen=True)
class Exercise:
    """One of them. id: "c12", its kind and number. ref: the grammar's section on it. given: the sentence to start from.
    answers: the model answer, and others that are as good. words: the words to use, if they're given."""
    id: str
    level: int
    ref: str
    task: str
    given: str
    answers: tuple[str, ...]
    words: str = ""

    @property
    def kind(self) -> str:
        """Which of KINDS it's one of."""
        return self.id[0]


@dataclass(frozen=True)
class Compared:
    """An answer beside one of those given: the `n`th, which it's the same as (`same`), maybe with its words in another
    order (`moved`), or the nearest to it. missing: the parts (start, end) of that answer that yours doesn't have. accents:
    the words that have other accents there, as (yours, its)."""
    n: int
    same: bool
    moved: bool = False
    missing: tuple[tuple[int, int], ...] = ()
    accents: tuple[tuple[str, str], ...] = ()


@lru_cache(maxsize=None)
def exercises(lang: str) -> tuple[Exercise, ...]:
    """A language's, in the order they're in the file."""
    path = os.path.join(FOLDER, LANGUAGES[lang].name.lower() + ".tsv")
    if not os.path.isfile(path):
        return ()
    with open(path, encoding="utf-8") as f:
        rows = [line.rstrip("\n").split("\t") for line in f if line.strip() and not line.startswith("#")][1:]
    return tuple(Exercise(i, int(level), ref, task, given, tuple(a.strip() for a in answers.split(" | ")), words)
                 for i, level, ref, task, given, answers, words in rows)


def choose(its: tuple[Exercise, ...], kinds: set[str], level: int, done: set[str], after: str = "") -> Exercise | None:
    """The next one to do, after the one that's showing: easier ones first, of these kinds (none: any) and this level (0: any),
    and one that isn't done if there is any."""
    those = sorted((x for x in its if (not kinds or x.kind in kinds) and level in (0, x.level)), key=lambda x: x.level)
    at = next((k + 1 for k, x in enumerate(those) if x.id == after), 0)
    those = those[at:] + those[:at]
    return next((x for x in those if x.id not in done and x.id != after), None) or next(iter(those), None)


def words_of(text: str, lang: str) -> list[tuple[int, int, str]]:
    """[(start, end, word)]"""
    return [(m.start(), m.end(), m.group()) for m in word_re(lang).finditer(text)]


def compare(typed: str, exercise: Exercise, lang: str) -> Compared:
    """An answer beside those given."""
    mine = [w for _, _, w in words_of(typed, lang)]
    best: tuple[float, Compared] | None = None
    for n, answer in enumerate(exercise.answers):
        its = words_of(answer, lang)
        left, missing, accents = list(mine), [], []
        for start, end, word in its:
            k = next((k for k, w in enumerate(left) if match_key(w) == match_key(word)),
                     next((k for k, w in enumerate(left) if alike(w, word)), None))
            if k is None:
                missing.append((start, end))
                continue
            w = left.pop(k)
            if letters_key(w) == letters_key(word) and accented(w) and accented(word) and accent_key(w) != accent_key(word):
                accents.append((w, word))
        same = not missing and not left
        moved = same and any(not alike(a, w) for a, (_, _, w) in zip(mine, its))
        like = SequenceMatcher(None, [letters_key(w) for w in mine], [letters_key(w) for _, _, w in its]).ratio()
        found = Compared(n, same, moved, tuple(missing), tuple(accents))
        score = 3.0 - moved if same else like
        if best is None or score > best[0] + 1e-9:
            best = score, found
    return best[1]
