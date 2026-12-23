"""Where a Greek form's accent goes: as far back as it can, on a fixed syllable, or as a contraction puts it.

A form is given as its stem and its ending, without accents. In an ending a long α, ι or υ has a macron and an unmarked
one is short; so is a final -αι or -οι, but the optative's, which has a macron on its iota. In a stem an unmarked one may
be either: Placer then gives both accents, unless Morpheus's forms of the word showed which it is.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from typing import NamedTuple

from scriptorium.lang.greek import ACUTE, CIRCUMFLEX, DIAERESIS, GRAVE, IOTA_SUB, MACRON, ROUGH, SMOOTH, bare, nfc
from scriptorium.texts.principal_parts import PREVERBS

VOWELS = "αειουηω"
_DIPHTHONGS = {"αι", "ει", "οι", "υι", "αυ", "ευ", "ου", "ηυ", "ωυ"}
# α, ε, ο and the first vowels of an ending in one: τιμα- and -ομεν are τιμωμεν. η is ζῶ's and χρῶμαι's
CONTRACTIONS = {
    "α": {"ε": "ᾱ", "ει": "ᾳ", "η": "ᾱ", "ῃ": "ᾳ", "ο": "ω", "ου": "ω", "ω": "ω", "οι": "ῳ"},
    "ε": {"ε": "ει", "ει": "ει", "η": "η", "ῃ": "ῃ", "ο": "ου", "ου": "ου", "ω": "ω", "οι": "οι"},
    "ο": {"ε": "ου", "ει": "οι", "η": "ω", "ῃ": "οι", "ο": "ου", "ου": "ου", "ω": "ω", "οι": "οι"},
    "η": {"ε": "η", "ει": "ῃ", "η": "η", "ῃ": "ῃ", "ο": "ω", "ου": "ω", "ω": "ω", "οι": "ῳ"},
}
CONTRACTIONS = {k: {unicodedata.normalize("NFD", a): unicodedata.normalize("NFD", b) for a, b in v.items()}
                for k, v in CONTRACTIONS.items()}
BACK, LAST, LAST_CIRCUMFLEX, PENULT = "back", "last", "last~", "penult"         # where an accent goes, or a syllable's number


class Nucleus(NamedTuple):
    """The vowel or diphthong of a syllable: where it starts and ends (an accent goes there), and whether it's long
    (None: it can't be told from the spelling)."""
    start: int
    end: int
    long: bool | None


def letters(word: str) -> str:
    """A word without its accents, decomposed, with its breathings, macrons and iotas subscript."""
    return "".join(c for c in unicodedata.normalize("NFD", word) if c not in (ACUTE, GRAVE, CIRCUMFLEX))


def nuclei(word: str, known_from: int = 0) -> list[Nucleus]:
    """The syllables of a word (as letters() gives it). known_from: where its ending starts, in which an unmarked α, ι or
    υ is short."""
    out, i, n = [], 0, len(word)
    while i < n:
        if word[i].lower() not in VOWELS:
            i += 1
            continue
        start, i = i, i + 1
        marks = ""
        while i < n and unicodedata.combining(word[i]):
            marks += word[i]
            i += 1
        second = word[i] if i < n else ""
        after = ""
        j = i + 1
        while second and j < n and unicodedata.combining(word[j]):
            after += word[j]
            j += 1
        if second == "υ" and word[start].lower() == "ο" and word[j:j + 1] == "ι":      # ἀκηκο-υῖα
            second = ""
        if second and word[start].lower() + second in _DIPHTHONGS and not marks and DIAERESIS not in after:
            final = j == n and second == "ι" and word[start] in "αο" and MACRON not in after
            out.append(Nucleus(start, j, not final))
            i = j
            continue
        v = word[start].lower()
        long = True if v in "ηω" or IOTA_SUB in marks or MACRON in marks else False if v in "εο" or start >= known_from \
            else None
        out.append(Nucleus(start, i, long))
    return out


def accent_of(word: str) -> tuple[int, str]:
    """Which syllable has the accent, from 0, and which it is; (-1, "") if none has."""
    marked = unicodedata.normalize("NFD", word)
    for k, mark in enumerate(marked):
        if mark in (ACUTE, GRAVE, CIRCUMFLEX):
            before = sum(c not in (ACUTE, GRAVE, CIRCUMFLEX) for c in marked[:k])
            for i, x in enumerate(nuclei(letters(word))):
                if x.start < before <= x.end:
                    return i, CIRCUMFLEX if mark == CIRCUMFLEX else ACUTE
    return -1, ""


# whether an α, ι or υ is long in some stems whose forms in Morpheus are too few or at odds: (the letters up to it, those
# after it). They begin the word, or come after a preverb.
LENGTHS = {
    True: ("πι-ν", "κρι-ν", "λυ-ε", "λυ-ο", "θυ-ε", "θυ-ο", "θα-ττ", "θα-σσ", "δρα-σ", "δεδρα-σ", "εα-σ",
           *(f"{stem}-{end}" for stem in ("λυ", "θυ", "φυ", "δυ") for end in ("σα", "σον")),       # but φύσις, λύσις
           "α-ρον", "α-ραι", "α-ραν", "ι-ξ", "ι-χθ"),
    False: ("φι-λ", "α-ρχ", "α-γ", "α-ξ", "ι-σ", "ποικι-λ", "ελα-σ", "γελα-σ")}
_LENGTHS = {(before + start, after): long for long, stems in LENGTHS.items() for stem in stems
            for start, after in [stem.split("-")] for before in {"", *(bare(p) for preverb in PREVERBS for p in preverb)}}


class Placer:
    """Puts the accent on forms of one word."""

    def __init__(self, forms: Iterable[str] = ()):
        """forms: some of the word's, accented, to learn from which α, ι and υ of its stem are long."""
        seen: dict[str, set[bool]] = {}
        for form in forms:
            word = letters(form)
            ns = nuclei(word, len(word))
            k, mark = accent_of(form)
            if k < 0 or k >= len(ns) or ns[k].long is not None:
                continue
            if mark == CIRCUMFLEX:
                seen.setdefault(bare(word[:ns[k].end]), set()).add(True)
            elif k == len(ns) - 2 and ns[-1].long is False and not word.endswith(("αι", "οι")):
                seen.setdefault(bare(word[:ns[k].end]), set()).add(False)
        self.known = {start: next(iter(v)) for start, v in seen.items() if len(v) == 1}

    def word(self, stem: str, ending: str, where: str | int = BACK, vowel: str = "", floor: int = 0,
             short: bool = False) -> list[str]:
        """The form of a stem and an ending, accented, or two that differ in the accent if it can't be told which.
        where: BACK, LAST, PENULT or the syllable it stays on when it can. vowel: a last vowel of the stem that contracts
        with the ending. floor: the first syllable it can go on (an augment's). short: its last counts as short (πόλεως)."""
        stem, ending = letters(stem), letters(ending)
        whole = stem + vowel + ending
        ns = nuclei(whole, len(stem))
        k = self._syllable(ns, where, floor, short)
        if vowel:
            first = nuclei(ending, 0)[0] if ending[:1] in VOWELS and ending else None
            joined = CONTRACTIONS[vowel].get(ending[:first.end].replace(MACRON, "")) if first else None
            if joined is None:
                return self._render(whole, len(stem), k, short)
            at = len(nuclei(stem))
            whole = stem + joined + ending[first.end:]
            if k == at:
                return [self._put(whole, nuclei(whole, len(stem))[at], CIRCUMFLEX)]
            if k == at + 1:
                return [self._put(whole, nuclei(whole, len(stem))[at], ACUTE)]
            return self._render(whole, len(stem), k if k < at else k - 1, short)
        if where == LAST_CIRCUMFLEX or where == BACK and k == len(ns) - 1 and ns[k].long:      # ἦν, παρῆν
            return [self._put(whole, ns[-1], CIRCUMFLEX)]
        return self._render(whole, len(stem), k, short)

    def _long(self, whole: str, n: Nucleus) -> bool | None:
        if n.long is not None:
            return n.long
        before, after = bare(whole[:n.end]), bare(whole[n.end:])
        known = self.known.get(before)
        if known is not None:
            return known
        return next((x for k in (1, 2, 3) if (x := _LENGTHS.get((before, after[:k]))) is not None), None)

    def _syllable(self, ns: list[Nucleus], where: str | int, floor: int, short: bool) -> int:
        n = len(ns)
        if where in (LAST, LAST_CIRCUMFLEX):
            return n - 1
        if where == PENULT:
            return max(0, n - 2)
        back = max(0, n - 3 if short or not ns[-1].long else n - 2)
        return min(n - 1, max(back, floor)) if where == BACK else max(back, min(n - 1, int(where)))

    def _render(self, whole: str, known_from: int, k: int, short: bool) -> list[str]:
        ns = nuclei(whole, known_from)
        if k == len(ns) - 2 and (short or not ns[-1].long):
            long = self._long(whole, ns[k])
            if long is None:
                return [self._put(whole, ns[k], ACUTE), self._put(whole, ns[k], CIRCUMFLEX)]
            return [self._put(whole, ns[k], CIRCUMFLEX if long else ACUTE)]
        return [self._put(whole, ns[k], ACUTE)]

    @staticmethod
    def _put(whole: str, n: Nucleus, mark: str) -> str:
        made = whole[:n.end] + mark + whole[n.end:]
        return written(made)


def written(form: str) -> str:
    """A form as it's written: without macrons, and with ς at its end."""
    form = nfc(unicodedata.normalize("NFD", form).replace(MACRON, ""))
    return re.sub(r"σ(?=$|\s)", "ς", form)


def syllables(stem: str) -> int:
    """How many syllables a stem has."""
    return len(nuclei(letters(stem)))


def breathing(word: str) -> str:
    """The breathing a word begins with, or ""."""
    return next((c for c in letters(word)[:4] if c in (SMOOTH, ROUGH)), "")
