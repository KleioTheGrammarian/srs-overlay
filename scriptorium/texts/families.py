"""Words that belong together: what a word comes from, what's made from it, and its English relatives. The lists are in
resources/families: greek.tsv and latin.tsv are made from the dictionaries' notes (maintenance/make_families.py), and
the English relatives of the Top 1000 words, in english_greek.tsv and english_latin.tsv, are written by hand."""
from __future__ import annotations

import os
import threading
from typing import Iterator, NamedTuple

from scriptorium import paths
from scriptorium.lang.languages import LANG_NAMES, bare, match_key

FOLDER = os.path.join(paths.RESOURCES, "families")
STEPS = 4                       # how far back it's followed: δικαιοσύνη, from δίκαιος, from δίκη
# what a prefix does to a word
PREFIXES = {
    "ἀ-": "not, without", "δυσ-": "bad, hard", "ἡμι-": "half", "ἀμφι-": "on both sides, around", "ἀνα-": "up, back, again",
    "ἀντι-": "against, in return", "ἀπο-": "away, off, back", "δια-": "through, apart", "εἰσ-": "into", "ἐκ-": "out of",
    "ἐν-": "in", "ἐπι-": "on, against, besides", "κατα-": "down, against; completely", "μετα-": "with, after; change",
    "παρα-": "beside, past, wrongly", "περι-": "around, over", "προ-": "before, forward", "προσ-": "towards, besides",
    "συν-": "with, together", "ὑπερ-": "over, beyond", "ὑπο-": "under, secretly, a little",
    "ab-": "away, off", "ad-": "to, towards", "ali-": "some, other", "ambi-": "around, on both sides", "ante-": "before", "bi-": "two",
    "circum-": "around", "com-": "together; completely", "contra-": "against", "de-": "down, away; completely", "dis-": "apart; not",
    "ex-": "out; completely", "in-": "in, on; or: not", "inter-": "between", "intro-": "inside", "ne-": "not", "ob-": "towards, against",
    "per-": "through; thoroughly", "post-": "after", "prae-": "before, ahead", "praeter-": "past, beyond", "pro-": "forward, for",
    "re-": "back, again", "retro-": "backwards", "se-": "apart, without", "semi-": "half", "sub-": "under, up from under", "super-": "over",
    "supra-": "above", "trans-": "across", "ve-": "not",
}


class Origin(NamedTuple):
    """One of the parts a word comes from. kind: "word", "prefix", or "akin" (of the same root, but not from it)."""
    word: str
    kind: str


class Family(NamedTuple):
    """The relatives of a word. All its lists have the commonest first."""
    origins: tuple[Origin, ...]             # the parts it comes from
    further: tuple[str, ...]                # what the one it comes from comes from, and so on back
    made: tuple[str, ...]                   # what comes from it
    akin: tuple[str, ...]                   # words of its root that don't come from it
    others: tuple[tuple[str, tuple[str, ...]], ...]     # (the oldest word it goes back to, what else comes from that)
    english: tuple[tuple[str, str], ...]    # (the word or one that it comes from, the English words)

    def __bool__(self) -> bool:
        return any(self)


class Families:
    """A language's list. It's read when it's first asked for, and has no words if there's no file."""

    def __init__(self, lang: str, folder: str = ""):
        name = LANG_NAMES[lang].lower() + ".tsv"
        self.path, self.english_path = (os.path.join(folder or FOLDER, n) for n in (name, "english_" + name))
        self._lock = threading.Lock()
        self._from: dict[str, tuple[str, tuple[Origin, ...]]] = {}      # {its key: (word, what it comes from)}
        self._made: dict[str, list[tuple[str, bool]]] = {}              # {a word's key: (what comes from it, or is only akin)}
        self._bare: dict[str, str] = {}                                 # {its letters: the commonest word's key}
        self._english: dict[str, str] = {}
        self._loaded = False

    def _load(self):
        """Read the files, the first time."""
        with self._lock:
            if self._loaded:
                return
            for word, its in _lines(self.path):
                k = match_key(word)
                if k in self._from:
                    continue
                origins = tuple(map(_origin, its.split()))
                self._from[k] = (word, origins)
                self._bare.setdefault(bare(word), k)
                for o in origins:
                    if o.kind != "prefix":
                        self._made.setdefault(match_key(o.word), []).append((word, o.kind == "akin"))
            for words, english in _lines(self.english_path):
                for word in words.split(", "):
                    self._english.setdefault(match_key(word), english)
            self._loaded = True

    def of(self, word: str) -> Family:
        """A headword's relatives. It's empty if there's nothing about it."""
        self._load()
        k = match_key(word)
        if k not in self._from and k not in self._english:
            k = self._bare.get(bare(word), k)
        origins = self._from.get(k, ("", ()))[1]
        further = self._back(k)
        its = self._made.get(k, ())
        made, akin = (tuple(w for w, only in its if only == kind) for kind in (False, True))
        seen, others = {k, *map(match_key, (*made, *akin, *further)), *(match_key(o.word) for o in origins)}, []
        for top in further[-1:] or [o.word for o in origins if o.kind != "prefix"]:
            more = tuple(w for w in self._under(match_key(top)) if match_key(w) not in seen)
            seen.update(map(match_key, more))
            if more:
                others.append((top, more))
        old = dict.fromkeys((word, *(o.word for o in origins if o.kind == "word"), *further))
        english = tuple((w, e) for w, e in ((w, self.english(w)) for w in old) if e)
        return Family(origins, further, made, akin, tuple(others), english)

    def _back(self, k: str) -> tuple[str, ...]:
        """What the word that a word comes from comes from in its turn, as long as it's one word each time, with a prefix or
        without: (δίκη,) for δικαιοσύνη. What's made of two belongs to neither."""
        out: list[str] = []
        seen = {k}
        for _ in range(STEPS):
            origins = [o for o in self._from.get(k, ("", ()))[1] if o.kind != "prefix"]
            if len(origins) != 1 or origins[0].kind != "word" or match_key(origins[0].word) in seen:
                break
            out.append(origins[0].word)
            k = match_key(origins[0].word)
            seen.add(k)
        return tuple(out[1:])

    def _under(self, top: str) -> list[str]:
        """Everything that comes from a word, straight or through others, and what's akin to it, the commonest first."""
        found, more = {top}, [top]
        while more:
            for word, only_akin in self._made.get(more.pop(), ()):
                k = match_key(word)
                if k not in found:
                    found.add(k)
                    if not only_akin:               # (what comes from that is another family)
                        more.append(k)
        return [word for k, (word, _) in self._from.items() if k in found]

    def english(self, word: str) -> str:
        """English words that come from a word or, after "akin:", go back to the same ancestor: "tripod; akin: foot"."""
        self._load()
        return self._english.get(match_key(word), "")


def _lines(path: str) -> Iterator[tuple[str, str]]:
    """(the first column, the second) of each line of a list."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip() and not line.startswith("#"):
                word, _, rest = line.rstrip("\n").partition("\t")
                yield word, rest


def _origin(part: str) -> Origin:
    if part.startswith("~"):
        return Origin(part[1:], "akin")
    return Origin(part, "prefix" if part.endswith("-") else "word")


_read: dict[str, Families] = {}


def families(lang: str) -> Families:
    """The list of a language, read once."""
    if lang not in _read:
        _read[lang] = Families(lang)
    return _read[lang]
