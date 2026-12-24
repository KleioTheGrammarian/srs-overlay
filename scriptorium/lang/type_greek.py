"""Typing Greek on an English keyboard, a key at a time: a gives α, and the marks come after their letter as in Beta Code,
a)/ giving ἄ. What lang/greek.py's beta_to_unicode() does for a whole text, this does as it's typed.

A mark only counts where a word could have it, so brackets and slashes can still be typed: a breathing goes on the vowels
a word begins with, a circumflex not on ε or ο. The same mark twice is the mark itself: μῆνι| then | gives μῆνι|.
"""
from __future__ import annotations

import re
import unicodedata

from scriptorium.lang.greek import ELISION, GREEK_LETTER, beta_to_unicode

SMOOTH, ROUGH, ACUTE, GRAVE, CIRCUMFLEX = "\u0313", "\u0314", "\u0301", "\u0300", "\u0342"
DIAERESIS, SUBSCRIPT = "\u0308", "\u0345"
MARKS = {")": SMOOTH, "(": ROUGH, "/": ACUTE, "\\": GRAVE, "=": CIRCUMFLEX, "+": DIAERESIS, "|": SUBSCRIPT}
ONE_OF = ({SMOOTH, ROUGH}, {ACUTE, GRAVE, CIRCUMFLEX}, {DIAERESIS}, {SUBSCRIPT})    # a letter has one of each at most
CARRIES = {SMOOTH: "αεηιουωρ", ROUGH: "αεηιουωρ", ACUTE: "αεηιουω", GRAVE: "αεηιουω", CIRCUMFLEX: "αηιυω", DIAERESIS: "ιυ",
           SUBSCRIPT: "αηω"}
DIPHTHONGS = {"αι", "ει", "οι", "υι", "αυ", "ευ", "ου", "ηυ", "ωυ"}
WORD = re.compile(rf"[{GREEK_LETTER}\u0300-\u036f]+$")


def typed(before: str, key: str) -> tuple[int, str] | None:
    """What a key does after the text `before`: (how many letters before it go, what comes in their place). None if it
    types what it says."""
    last = before[-1:]
    if key in MARKS:
        got = _with_mark(before, MARKS[key])
        return (1, got) if got else None
    if key == ":":
        return 0, "·"
    if key == "'":
        return (0, ELISION) if WORD.search(before) else None
    if len(key) != 1 or not key.isascii() or not key.isalpha():
        return None
    if key.isupper():
        letter = beta_to_unicode("*" + key.lower())
    else:
        letter = beta_to_unicode(key)                   # (s gives ς, which it is until a letter follows)
        if letter == "ς" and not WORD.search(before):
            letter = "σ"
    if not letter or letter.isascii():
        return None
    return (1, "σ" + letter) if last == "ς" else (0, letter)


def _with_mark(before: str, mark: str) -> str | None:
    """The last letter with a mark more, or None if it can't have it, or has it already."""
    word = WORD.search(before)
    if not word:
        return None
    d = unicodedata.normalize("NFD", before[-1])
    base, marks = d[0], set(d[1:])
    if base.lower() not in CARRIES[mark] or mark in marks:
        return None
    if mark in ONE_OF[0]:
        first = unicodedata.normalize("NFD", word.group()[:-1])         # what the word has before this letter
        if first and (base.lower() == "ρ" or first.lower() + base.lower() not in DIPHTHONGS):
            return None
    marks -= next(its for its in ONE_OF if mark in its)
    marks.add(mark)
    order = (DIAERESIS, SMOOTH, ROUGH, ACUTE, GRAVE, CIRCUMFLEX, SUBSCRIPT)
    out = unicodedata.normalize("NFC", base + "".join(sorted(marks, key=order.index)))
    return out if len(out) == 1 else None
