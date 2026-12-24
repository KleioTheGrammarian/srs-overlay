"""Whether two spellings are of the same word: ἀλλ’ and ἀλλά, ἐστί and ἐστίν, amīcus and amicus, quom and cum. For an answer beside the
one that was expected (production/exercises.py), and one edition of a text beside another (texts/collate.py)."""
from __future__ import annotations

import unicodedata

from scriptorium.lang import latin_spelling
from scriptorium.lang.languages import bare, match_key

APOSTROPHES = "’'᾽ʼ"
ROUGH = {"φ": "π", "θ": "τ", "χ": "κ"}          # ἀφ’ is ἀπό, before a rough breathing


def without_nu(key: str) -> str:
    """A word's key without a ν that may be there or not."""
    return key[:-1] if len(key) > 3 and bare(key)[-2:] in ("εν", "ιν") else key


def letters_key(word: str) -> str:
    """What a word is compared by: its letters, without its marks, or a ν that may be there or not, and in the one spelling
    that lang/latin_spelling.py has for a Latin word."""
    letters = bare(word).strip(APOSTROPHES)
    return latin_spelling.plain(letters) if letters.isascii() else without_nu(letters)


def cut_short(word: str) -> bool:
    """Whether its last vowel is left out: δ’."""
    return word[-1:] in tuple(APOSTROPHES)


def alike(a: str, b: str) -> bool:
    """Whether two words are the same one, however they're spelled."""
    if letters_key(a) == letters_key(b):
        return True
    cut, whole = (a, b) if cut_short(a) else (b, a)
    if not cut_short(cut) or len(whole) > len(cut) + 1:
        return False
    stem = bare(cut).strip(APOSTROPHES)
    return bool(stem) and bare(whole)[:-1] in (stem, stem[:-1] + ROUGH.get(stem[-1], stem[-1]))


def accented(word: str) -> bool:
    """Whether it has an accent."""
    return any(ch in "\u0301\u0300\u0342" for ch in unicodedata.normalize("NFD", word))


def accent_key(word: str) -> str:
    """A word with its accents, and without what the next word does to them: a grave, or a second accent."""
    return without_nu(match_key(word).strip(APOSTROPHES))
