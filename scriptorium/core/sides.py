"""What the two sides of a card say: which is the word and which is what it means, and its meanings one by one."""
from __future__ import annotations

import re
import unicodedata

from scriptorium.core.vocab import parse_unit
from scriptorium.lang.languages import LANGUAGES, bare, lang_of

_NOTES = re.compile(r"\([^)]*\)|\[[^\]]*\]|\{[^}]*\}|\+\s*\w+\.?")                # (with gen.), + acc.
_BETWEEN = re.compile(r"[,;:/|\n=·•]|\bor\b|\d+[.)]|\s[-–—]\s")
_START = re.compile(r"^(?:(?:to|the|a|an|i|be|am|is|of|it|he|she|one's|my) )+")
SAME = str.maketrans({"’": "'", "ʼ": "'", "᾽": "'", "᾿": "'", "‘": "'", "‐": "-", "‑": "-"})


def senses(text: str) -> list[str]:
    """The meanings on a card's side, each as it's compared: "to carry off, seize (+ gen.)" → carry off, seize."""
    out = []
    for part in _BETWEEN.split(_NOTES.sub(" ", text.translate(SAME))):
        part = plain(part)
        if part and part not in out:
            out.append(part)
    return out


def plain(text: str) -> str:
    """English as it's compared: small letters, no marks, and no "to" or "the" in front."""
    text = re.sub(r"[^\w' -]", " ", unicodedata.normalize("NFC", text).lower())
    text = " ".join(text.replace("-", " ").split())
    return _START.sub("", text + " ").strip() or text


def meaning_side(front: str, back: str, unit: str) -> tuple[str, str]:
    """A word card's two sides as (the word, what it means), whichever way round they are."""
    key = parse_unit(unit)[0]
    lang = lang_of(key)
    if not LANGUAGES[lang].any_letters:                 # (its letters tell it from English)
        return (back, front) if lang_of(front) != lang and lang_of(back) == lang else (front, back)
    return (back, front) if _starts_with(back, key) and not _starts_with(front, key) else (front, back)


def _starts_with(side: str, key: str) -> bool:
    """Whether a card's side begins with this word: "rēx, rēgis, m."."""
    words = bare(side).replace(",", " ").split()
    return bool(words) and words[0] == bare(key)
