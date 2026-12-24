"""Which of your notes and graphs have a word in them, in whatever form. The index knows which letters are in which note;
here it's made sure that it's the word and not another one that only looks like it without its accents, or an English
one."""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable

from scriptorium.lang.languages import lang_of, match_key
from scriptorium.notebook.index import Found, Index, called, plain, words_of
from scriptorium.notebook.markdown import parse
from scriptorium.notebook.words import is_latin

MOST_LOOKED_AT, MOST = 80, 12                           # notes that are gone through, and that are listed
LISTED = re.compile(r"[\s\-*+>#|\d.\[\]]*([^\W\d_]+)\s*(?:[,:=–—|(]|-\s)")
TOKEN = re.compile(r"[^\W\d_]+(?:[’'ʼ᾽](?!\w))?")


def forms_of(forms, word: str) -> set[str]:
    """Every form of a headword, by what the tables have (forms/words.py: Forms), itself among them."""
    its, lang = {word}, lang_of(word)
    paradigm = forms.paradigm(lang, word) if forms is not None and forms.available(lang) else None
    if paradigm is not None:
        its |= {f for row in paradigm.forms.values() for f in row}
    return its


def having(index: Index, word: str, its: Iterable[str], knows: Callable[[str], bool], but: str = "") -> tuple[list[Found],
                                                                                                              bool]:
    """The notes and graphs with one of these forms of a word, those changed last first, each with the first line that has one:
    (them, whether there may be more). `but` is a note to leave out."""
    keys, latin = {match_key(f) for f in its}, plain(word).isascii()
    paths = [p for p in index.with_any({plain(f).strip("'") for f in its}) if p != but]
    out: list[Found] = []
    for n, path in enumerate(paths):
        if len(out) >= MOST or n >= MOST_LOOKED_AT:
            return out, True
        for number, line in enumerate(index.text(path).split("\n")):
            if line.strip() and _has(line, keys, latin, knows):
                said = words_of(line)
                out.append(Found(path, said if len(said) <= 90 else said[:90].rsplit(" ", 1)[0] + " …", number=number))
                break
    return out, False


def _has(line: str, keys: set[str], latin: bool, knows: Callable[[str], bool]) -> bool:
    """Whether a line has one of these words in it, as a word of its language."""
    if not any(match_key(t) in keys for t in TOKEN.findall(line)):
        return False
    if not latin:
        return True
    first = LISTED.match(line)                          # ("ira, anger" in a list of words)
    if first and match_key(first[1]) in keys and is_latin(first[1], knows, True):
        return True
    for b in parse(line):
        runs = [*b.runs, *(r for row in b.rows for cell in row for r in cell)]
        whole = "".join(r.text for r in runs)
        parts = [(r.text, bool(r.style) or r.link is not None or len(runs) == 1 or bool(b.rows)) for r in runs]
        for text, alone in [*parts, (whole, False)]:
            if any(match_key(t) in keys for t in TOKEN.findall(text)) and is_latin(text, knows, alone):
                return True
    return False


def named(found: list[Found], more: bool, most: int = 3) -> str:
    """"Anger, Iliad 1 and 4 more": what they're called, in a few words."""
    names = [called(f.path).rpartition("/")[2].removesuffix(".canvas") for f in found]
    left = len(names) - most
    if left <= 0:
        return ", ".join(names) + (" and more" if more else "")
    return f"{', '.join(names[:most])} and {left}{'+' if more else ''} more"
