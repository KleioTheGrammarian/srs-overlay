"""What Greek and Latin have to do with each other, beyond the two dictionaries (across.py): the words one took from the
other and how their sounds changed, the words you half know from your other language, the texts that have a model in the
other language, the same rule in both grammars, and words that only look related.

The last three are lists written by hand (resources/greek_latin: models.tsv, grammar.tsv, lookalikes.tsv)."""
from __future__ import annotations

import os
import re
import unicodedata
from functools import lru_cache
from typing import NamedTuple

from scriptorium import paths
from scriptorium.lang.greek import nfc
from scriptorium.lang.languages import bare
from scriptorium.texts.across import FROM_GREEK, FROM_LATIN, KIN, SIDES, Across, meaning
from scriptorium.texts.profiles import Profiles

FOLDER = os.path.join(paths.RESOURCES, "greek_latin")


def _rows(name: str, cells: int) -> list[list[str]]:
    out = []
    try:
        with open(os.path.join(FOLDER, name), encoding="utf-8") as f:
            for row in f:
                its = row.rstrip("\r\n").split("\t")
                if row.strip() and not row.startswith("#") and len(its) == cells:
                    out.append(its)
    except OSError:
        pass
    return out


# ---------------------------------------------------------------- the grammars

class Rule(NamedTuple):
    """One rule, or one topic, in both languages. smyth, ag: its sections in Smyth and in Allen and Greenough ("2070-2075").
    note: how the two compare, or ""."""
    name: str
    smyth: str
    ag: str
    note: str

    def ref(self, book: str) -> str:
        """Its sections in a grammar, by the grammar's short name."""
        return {"smyth": self.smyth, "ag": self.ag}.get(book, "")

    def label(self, book: str) -> str:
        """The same as it's printed: "§ 419", "§§ 2070–2075"."""
        its = self.ref(book)
        return f"§§ {its.replace('-', '–')}" if "-" in its else f"§ {its}"

    def holds(self, book: str, number: str) -> bool:
        """Whether a section of a grammar is about it."""
        first, _, last = self.ref(book).partition("-")
        return first.isdigit() and number.isdigit() and int(first) <= int(number) <= int(last or first)


OTHER_BOOK = {"smyth": "ag", "ag": "smyth"}
FEW = 10                                                # sections


@lru_cache(maxsize=1)
def rules() -> tuple[Rule, ...]:
    """Every one of them, in Smyth's order."""
    return tuple(Rule(*row) for row in _rows("grammar.tsv", 4))


def rules_of(book: str, number: str) -> list[Rule]:
    """The rules that a section of a grammar is about, those of a few sections first, and then in the list's order."""
    def width(r: Rule) -> int:
        first, _, last = r.ref(book).partition("-")
        return (int(last or first) - int(first)) // FEW
    number = re.match(r"\d*", number).group()
    return sorted((r for r in rules() if r.holds(book, number)), key=width)


# ---------------------------------------------------------------- texts

class Model(NamedTuple):
    """A Latin text, or a place in one, and the Greek it goes back to. A place is the first and last line or section, or () for
    the whole text."""
    latin: str
    at_latin: tuple[str, ...]
    greek: str
    at_greek: tuple[str, ...]
    title: str
    note: str

    def side(self, lang: str) -> tuple[str, tuple[str, ...]]:
        """(the urn, the place) in one of the languages."""
        return {"la": (self.latin, self.at_latin), "grc": (self.greek, self.at_greek)}[lang]


@lru_cache(maxsize=1)
def models() -> tuple[Model, ...]:
    """Every one of them, in the order of the list."""
    return tuple(Model(f"urn:cts:latinLit:{a}", tuple(b.split()), f"urn:cts:greekLit:{c}", tuple(d.split()), title, note)
                 for a, b, c, d, title, note in _rows("models.tsv", 6))


def models_of(urn: str) -> list[Model]:
    """Those that a text has a part in."""
    return [m for m in models() if urn in (m.latin, m.greek)]


# ---------------------------------------------------------------- lookalikes

class Lookalike(NamedTuple):
    """Two words that aren't related, whatever they look like, and what each does go with."""
    greek: str
    latin: str
    why: str


@lru_cache(maxsize=1)
def lookalikes() -> tuple[Lookalike, ...]:
    """Every one of them."""
    return tuple(Lookalike(*row) for row in _rows("lookalikes.tsv", 3))


# ---------------------------------------------------------------- how a word changed on its way into Latin

class Change(NamedTuple):
    """What became of a sound or an ending: "φ" → "ph"."""
    greek: str
    latin: str
    why: str


# (the Greek, the Latin, why), looked for in the words' letters without their marks
SOUNDS = (("φ", "ph", "Latin had no such sound, so it wrote p with a breath after it"),
          ("θ", "th", "the same with t"), ("χ", "ch", "the same with c"),
          ("φ", "p", "an old loan, from before Latin wrote ph"), ("θ", "t", "an old loan, from before Latin wrote th"),
          ("χ", "c", "an old loan, from before Latin wrote ch"),
          ("υ", "y", "Latin took the letter over for the sound, and only for Greek words"),
          ("υ", "u", "an old loan: Latin heard u, and hadn't got a y yet"),
          ("κ", "c", "c is Latin's k"), ("κ", "g", "an old loan: Latin heard g"),
          ("ζ", "z", "a letter only for Greek words"), ("ξ", "x", ""), ("ψ", "ps", "Latin has no letter for it"),
          ("γγ", "ng", "γ before γ, κ, ξ or χ was said ng"), ("γκ", "nc", "γ before γ, κ, ξ or χ was said ng"),
          ("γχ", "nch", "γ before γ, κ, ξ or χ was said ng"),
          ("αι", "ae", "Latin's old ai had become ae as well"), ("οι", "oe", "as in Latin's own poena, which is ποινή"),
          ("ου", "u", "by then ου was said ū"), ("ει", "i", "by then ει was said ī"), ("ει", "e", "before a vowel"))
ENDINGS = (("οσ", "us", "the endings are one and the same: Latin's was once -os"), ("ον", "um", "and Latin's was once -om"),
           ("ησ", "a", "an old loan was made to fit the first declension"), ("ησ", "es", "the Greek ending stayed"),
           ("η", "a", "Attic η is ᾱ in other dialects, as in Latin"), ("η", "e", "the Greek ending stayed"),
           ("ων", "o", "Latin leaves the n out in the nominative: leō, leōnis"), ("ευσ", "eus", "the Greek ending stayed"),
           ("οσ", "os", "the Greek ending stayed"), ("ον", "on", "the Greek ending stayed"))
ROUGH = "\u0314"


def changes(greek: str, latin: str) -> list[Change]:
    """How a Greek word's sounds and ending changed when Latin took it over. Only what can be seen in the letters of both."""
    d = unicodedata.normalize("NFD", greek)
    g, l = bare(greek).replace("ς", "σ"), _letters(latin)
    out, seen = [], set()
    if ROUGH in d[:4] and not g.startswith("ρ") and l.startswith("h"):
        out.append(Change("ʽ", "h", "the rough breathing is an h"))
    if g.startswith("ρ") and l.startswith("rh"):
        out.append(Change("ῥ", "rh", "ρ at the beginning always has the rough breathing"))
    for a, b, why in SOUNDS:
        if a in seen or a not in g or not _became(a, b, g, l):
            continue
        seen.add(a)
        out.append(Change(a, b, why))
    for a, b, why in ENDINGS:
        if g.endswith(a) and l.endswith(b) and len(g) > len(a) + 1:
            out.append(Change("-" + a.replace("σ", "ς") if a.endswith("σ") else "-" + a, "-" + b, why))
            break
    return out


def _letters(latin: str) -> str:
    """A Latin word's letters as they're written: bare() takes y for y, but v for u and j for i."""
    d = unicodedata.normalize("NFD", latin.lower())
    return nfc("".join(c for c in d if not unicodedata.combining(c)))


def _became(a: str, b: str, g: str, l: str) -> bool:
    """Whether a Greek sound is that Latin one in this word: it has to be there as often, and not be part of another."""
    if a == "υ":                                                    # (αυ, ευ and ου are sounds of their own)
        n = len(re.findall(r"(?<![αεο])υ", g))
        return n > 0 and l.count(b) >= n and (b != "u" or "y" not in l)
    if a in ("αι", "οι"):                                            # (before a vowel they're two sounds: ποιητής, poēta)
        n = len(re.findall(f"{a}(?![αεηιουω])", g))
        return n > 0 and l.count(b) >= n
    if a == "κ":
        return b in l and (b != "g" or l.count("c") < g.count("κ"))
    if b in ("p", "t", "c"):
        return b + "h" not in l and b in l
    return l.count(b) >= g.count(a)


# ---------------------------------------------------------------- the words of a text, and yours

class Taken(NamedTuple):
    """A word of a text with one of the other language that it's kin to, or was taken from. times: in the text."""
    unit: str
    word: str
    other: str
    gloss: str
    times: int


def related(across: Across, lang: str, counts: dict[str, int], how: int, unit) -> list[Taken]:
    """The words of a text that the other language's have to do with in one of these ways (`how`, by across.py's marks), the
    commonest first. counts: {a word's unit: how often it's in the text}; `unit` gives a headword's key's."""
    out = []
    for (key, head, gloss), others in across.marked(lang, how).items():
        if n := counts.get(unit(key), 0):
            out.append(Taken(unit(key), head, others[0], gloss, n))
    return sorted(out, key=lambda t: (-t.times, t.word))


class HalfKnown(NamedTuple):
    """A word you haven't got in your cards, and the one of your other language that gives you a start on it. texts: how
    many of the catalogue's texts have it."""
    word: str
    gloss: str
    by: str
    by_gloss: str
    how: str
    texts: int


HOW = ((KIN, "of one origin"), (FROM_GREEK, "Latin took it from Greek"), (FROM_LATIN, "Greek took it from Latin"))


def half_known(across: Across, lang: str, level, folder: str = "", least: int = 12) -> list[HalfKnown]:
    """The words of a language that you haven't got, and that a word you know in the other is kin to or was borrowed from
    or into: the commonest first. level: gives how well you know a word, by its headword's key (0 for not in your
    cards)."""
    its = Profiles(lang, folder)
    try:
        texts = {u[2:]: n for u, n in its.db.execute("SELECT unit, texts FROM words") if u.startswith("L:")} if its.db else {}
    finally:
        its.close()
    out = []
    for (key, head, gloss), others in across.marked(lang, KIN | FROM_GREEK | FROM_LATIN).items():
        n = texts.get(key, 0)
        if head[:1].isupper() or n < least or level(key):
            continue
        for other in others:
            word = across.word(other)
            if word is not None and level(word.key) >= 2:
                link = next(x for x in across.links(word) if x.word.head == head)
                how = [says for mark, says in HOW if link.how & mark]
                out.append(HalfKnown(head, meaning(link) or gloss, word.head, word.gloss, how[0], n))
                break
    return sorted(out, key=lambda h: (-h.texts, h.word))


def side_of(lang: str) -> str:
    """The other language's code."""
    return SIDES[lang].other
