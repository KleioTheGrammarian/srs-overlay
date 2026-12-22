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
    # a word with none of the other languages' letters in it counts as this one's: English and numbers too. For just
    # one language, whose letters are English's
    any_letters: bool
    beta_code: bool                 # can it be typed in Beta Code? (greek.beta_to_unicode turns it into Greek)
    # a headword with a capital is a name, whatever the model says. Not if the model gives other words one too
    capital_is_name: bool
    # a word in a text has every form its tables say it can be. Otherwise it has one: the model's, or, when the word
    # can't be that, what the tables say
    many_forms: bool


GREEK = Language("grc", "Greek", "Ancient Greek", greek, "greekLit", "grc", "smyth",
                 Model("OdyCy", "odycy", ("grc_odycy_joint_sm",), nlp_venv, 320),
                 any_letters=False, beta_code=True, capital_is_name=True, many_forms=False)
LATIN = Language("la", "Latin", "Latin", latin, "latinLit", "lat", "ag",
                 Model("LatinCy", "latincy", ("la_core_web_md", "la_core_web_lg", "la_core_web_sm"), latin_venv, 280),
                 any_letters=True, beta_code=False, capital_is_name=False, many_forms=True)      # LatinCy: Regina

LANGUAGES = {l.code: l for l in (GREEK, LATIN)}             # in the order the app shows them
LANG_NAMES = {l.code: l.name for l in LANGUAGES.values()}
_LETTERS = [(l.code, l.text.LETTER.search) for l in LANGUAGES.values() if not l.any_letters]
ANY_LETTERS = next(l.code for l in LANGUAGES.values() if l.any_letters)
UNSAID = GREEK.code                 # the language of a text whose name doesn't say, as in the first versions


def lang_of(word: str) -> str:
    """'grc' for a word in Greek letters, 'la' for one in Latin letters, or in none: English and numbers too."""
    for code, found in _LETTERS:
        if found(word):
            return code
    return ANY_LETTERS


def lang_of_card(front: str, back: str) -> str:
    """The language a card is about: its front's, or, when that's in English, that of the word its back begins with
    (horse / ὁ ἵππος). A card in none of the others' letters counts as Latin, whatever it's about."""
    lang = lang_of(front)
    return lang if lang != ANY_LETTERS else lang_of(next((c for c in back if c.isalpha()), ""))


def lang_of_urn(urn: str) -> str:
    """'urn:cts:latinLit:phi0690.phi003' → 'la'; Greek when it doesn't say."""
    for l in LANGUAGES.values():
        if f":{l.namespace}:" in (urn or ""):
            return l.code
    return UNSAID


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
