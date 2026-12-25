"""What the big Greek dictionary (LSJ) says of a word right after its headword: δῆλος, η, ον; δαίς, δαιτός, ἡ. It tells which
of the ways a word could be declined is its own, where Morpheus's forms are of several words, or of several dialects."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import zlib

from scriptorium.lang.greek import bare, match_key, nfc
from scriptorium.lang.shared import Shared

_BRACKETS = re.compile(r"\[[^\]]*\]?|^[^\[]*\]")             # [ᾰ], how long a vowel is
_WORD = re.compile(r"[\u0370-\u03ff\u1f00-\u1fff\u0300-\u036f]+")
_LENGTH = re.compile("^[ᾰᾱῐῑῠῡ]$")
_ARTICLES = {"ὁ": "m", "ἡ": "f", "τό": "n"}
ATTIC = (("εοσ", "ουσ"), ("ιοσ", "εωσ"), ("ηοσ", "εωσ"), ("αοσ", "ωσ"), ("οοσ", "ουσ"))        # what a genitive became
FEMININE, SAME = ("η", "α"), ("ον", "οσ")          # an adjective's next ending: a feminine's own, or none


class Heads:
    """LSJ's headwords with what follows them. It has nothing to say of any word if the dictionary isn't there."""

    def __init__(self, db_path: str):
        self.db = Shared(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, check_same_thread=False)) \
            if db_path and os.path.exists(db_path) else None

    def after(self, lemma: str) -> list[list[str]]:
        """The Greek words between a headword and its first meaning, for each of its entries."""
        if self.db is None:
            return []
        found = []
        for head, runs in self.db.execute("SELECT head, runs FROM entries WHERE key=? AND dict='lsj' ORDER BY id",
                                          (match_key(lemma),)):
            if nfc(head) != nfc(lemma):
                continue
            words = []
            for text, style, *_ in json.loads(zlib.decompress(runs))[1:]:
                if style in ("n", "tr"):
                    break
                if style in ("g", "f", "h"):
                    words += [w for w in _WORD.findall(_BRACKETS.sub(" ", nfc(text))) if not _LENGTH.match(w)]
            found.append(words)
        return found

    def endings(self, lemma: str) -> int:
        """How many endings an adjective in -ος has in the nominative, 2 or 3, or 0 if it isn't said, or if there are two
        such words (ἀργός)."""
        stem = bare(lemma)[:-2]
        three = {start + e for start in (stem, stem[-1:], "") for e in FEMININE}          # οἷος, οἵα; ἄξιος, ία
        two = {start + e for start in (stem[-1:], "") for e in SAME}
        said = {next((3 if w in three else 2 for w in map(bare, words) if w in three | two), 0)
                for words in self.after(lemma)} - {0}
        return said.pop() if len(said) == 1 else 0

    def gender(self, lemma: str) -> str:
        """A noun's gender by its first article: m, f or n, or "" if it isn't said, or there are two such words."""
        said = {next((_ARTICLES[w] for w in words if w in _ARTICLES), "") for words in self.after(lemma)} - {""}
        return said.pop() if len(said) == 1 else ""

    def genitives(self, lemma: str) -> tuple[str, ...]:
        """How a noun's genitive in -ος can end, without marks: "ατοσ" for πρᾶγμα, and for τέλος, which is given τέλεος,
        "ουσ" too. () if it isn't said, or if it's only one word's of two (τάφος, ὁ; and τάφος, εος, τό)."""
        if bare(lemma).endswith("οσ") and self.gender(lemma) != "n":
            return ()
        said, start = set(), bare(lemma)[:2]
        for w in map(bare, (w for words in self.after(lemma) for w in words if w != nfc(lemma))):
            if w.endswith("οσ") and 2 < len(w) and (w.startswith(start) or len(w) < 6 and w[0] in "αειουηω"):
                said |= {w, *(w[:-len(old)] + new for old, new in ATTIC if w.endswith(old))}
        return tuple(said)
