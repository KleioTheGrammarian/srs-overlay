"""The Greek and Latin in a note, which is mostly in your own language: which of its lines are Latin (Greek shows by its
letters), and the headword a word on its own most likely has."""
from __future__ import annotations

import re
from collections.abc import Callable, Iterator

from scriptorium.lang.greek import nfc
from scriptorium.lang.languages import lang_of, match_key
from scriptorium.lang.latin import LATIN_WORD, split_enclitic

# words that show a line is English, whatever else in it could be Latin ("Is it a genitive or a dative")
ENGLISH = frozenset(
    "the of and to it or on by for with not this that these those was were are be been being from my your his her "
    "their our i you he she we they him them us which who whose what when where why how there here has have had "
    "will would can could should may might must shall but if then than so because about into over under after "
    "before between only also as at an".split())
LEAST = 0.75                    # how many of a line's words must be Latin for it to be
_GREEK = "Ͱ-ϡἀ-῿"
GREEK_PART = re.compile(rf"[{_GREEK}](?:[{_GREEK}\u0300-\u036f’'ʼ\s,.;·:—()\[\]†-]*[{_GREEK}\u0300-\u036f’ʼ])?")


def by_script(text: str) -> Iterator[tuple[str, bool]]:
    """A text cut into (a part, is it Greek?)."""
    at = 0
    for m in GREEK_PART.finditer(text):
        if m.start() > at:
            yield text[at:m.start()], False
        yield m.group(), True
        at = m.end()
    if at < len(text):
        yield text[at:], False


def is_latin(text: str, knows: Callable[[str], bool], alone: bool = False) -> bool:
    """Whether a line, or something in italics, is Latin. `knows` says whether a word can be a Latin form. One word by
    itself only counts if it's set apart (`alone`), as *ira* is."""
    if re.search(rf"[{_GREEK}]", text):
        return False
    words = [m.group() for m in LATIN_WORD.finditer(text)]
    if len(words) < (1 if alone else 2) or any(w.lower() in ENGLISH for w in words):
        return False
    here = sum(_known(w, knows) for w in words)
    return here == len(words) if len(words) < 4 else here >= LEAST * len(words)


def _known(word: str, knows: Callable[[str], bool]) -> bool:
    if knows(word):
        return True
    cut = split_enclitic(word)                          # virumque
    return bool(cut) and knows(cut[0])


def headwords(lexicon, form: str, cards=()) -> list[str]:
    """The headwords a word can have, the likeliest first: one of your `cards` (their keys) before the others, and a name
    only if it's written with a capital. If nothing's known of it, itself."""
    form = nfc(form)
    part, cut = lexicon.part(lang_of(form)), split_enclitic(form)
    found = [c[0] for c in part.candidates(form) or (part.candidates(cut[0]) if cut else ())]
    name = form[:1].isupper()
    out = sorted(dict.fromkeys(found), key=lambda h: (match_key(h) not in cards, h[:1].isupper() and not name))
    return out or [form]
