"""The languages the app knows: one entry each, with everything about a language that is a plain fact.

What needs code of its own for each language is in a table next to that code, by the language's code
("grc", "la"); docs/adding-a-language.md lists them, and tests/test_languages.py checks that none is missing.

Standard library only, so the text-import tool can use it from any Python.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from types import ModuleType

from scriptorium.lang import greek, latin
from scriptorium.paths import latin_venv, nlp_venv


@dataclass(frozen=True)
class Model:
    """The model that reads a language's words in their sentence. It's installed from the app, in a Python
    environment of its own."""
    name: str                       # as the app calls it
    engine: str                     # what library.db keeps of a text read with it, and its step in jobs/setup.py
    packages: tuple[str, ...]       # its spaCy package, the one the app installs first
    venv: Callable[[], str]         # the folder its Python environment is in
    size_mb: int                    # once installed


@dataclass(frozen=True)
class Language:
    """Everything about a language that is a plain fact. A new language is one more of these, and one more
    line in LANGUAGES (see docs/adding-a-language.md)."""
    code: str                       # in databases, settings and tables by language
    name: str
    full_name: str
    # its alphabet and spelling (greek.py, latin.py). Each has LETTER, WORD_RE, match_key, bare, sort_key,
    # tokenize, headword_from_card, TENSES, POS_NAMES and CASES
    text: ModuleType
    namespace: str                  # in its texts' names: urn:cts:<namespace>:tlg0059.tlg002
    file_code: str                  # in its texts' file names: tlg0059.tlg002.perseus-<code>2.xml
    grammar: str                    # the grammar its texts are linked to (grammar/books.py)
    model: Model


GREEK = Language("grc", "Greek", "Ancient Greek", greek, "greekLit", "grc", "smyth",
                 Model("OdyCy", "odycy", ("grc_odycy_joint_sm",), nlp_venv, 320))
LATIN = Language("la", "Latin", "Latin", latin, "latinLit", "lat", "ag",
                 Model("LatinCy", "latincy", ("la_core_web_md", "la_core_web_lg", "la_core_web_sm"), latin_venv, 280))

LANGUAGES = {l.code: l for l in (GREEK, LATIN)}             # in the order the app shows them
LANG_NAMES = {l.code: l.name for l in LANGUAGES.values()}
# a word in none of the others' letters counts as Latin: English and punctuation do too
_LETTERS = [(l.code, l.text.LETTER.search) for l in LANGUAGES.values() if l is not LATIN]


def lang_of(word: str) -> str:
    """'grc' for a word in Greek letters, 'la' for one in Latin letters."""
    for code, found in _LETTERS:
        if found(word):
            return code
    return LATIN.code


def lang_of_card(front: str, back: str) -> str:
    """The language a card is about: its front's, or, when that's in English, that of the word its back begins with
    (horse / ὁ ἵππος). A card in none of the others' letters counts as Latin, whatever it's about."""
    lang = lang_of(front)
    return lang if lang != LATIN.code else lang_of(next((c for c in back if c.isalpha()), ""))


def lang_of_urn(urn: str) -> str:
    """'urn:cts:latinLit:phi0690.phi003' → 'la'; Greek when it doesn't say."""
    for l in LANGUAGES.values():
        if f":{l.namespace}:" in (urn or ""):
            return l.code
    return GREEK.code


def word_re(lang: str):
    """The pattern a word of the language matches."""
    return LANGUAGES[lang].text.WORD_RE


# ---------------------------------------------------------------- a word in any language

def match_key(word: str) -> str:
    """The key a word is matched by, the same however a source spells it: ἄνθρωπός → ἄνθρωπος, Amō → amo."""
    return LANGUAGES[lang_of(word)].text.match_key(word)


def bare(word: str) -> str:
    """A word without its marks, in small letters: λύω → λυω, Vīrum → uirum."""
    return LANGUAGES[lang_of(word)].text.bare(word)


def sort_key(text: str) -> str:
    """Alphabetical order for names and titles, whatever they're written in."""
    return LANGUAGES[lang_of(text)].text.sort_key(text)
