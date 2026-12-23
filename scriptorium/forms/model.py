"""A word's paradigm: every form it has, by what each one is, and the tables a grammar shows them in.

What a form is, is written as nine letters, as Morpheus and lang/latin_morph.py write it: part of speech, person, number,
tense, mood, voice, gender, case and degree ("v3spia---": 3rd singular present indicative active). A participle's first
letter is t and its mood p. Latin has g for the gerundive's mood, d for the gerund's and u for the supine's.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from itertools import product
from typing import NamedTuple

PERSON, NUMBER, TENSE, MOOD, VOICE, GENDER, CASE, DEGREE = range(1, 9)       # where each is in the nine letters
SLOTS = {PERSON: "Person", NUMBER: "Number", TENSE: "Tense", MOOD: "Mood", VOICE: "Voice", GENDER: "Gender", CASE: "Case"}
NAMES = {
    PERSON: {"1": "1st", "2": "2nd", "3": "3rd"},
    NUMBER: {"s": "singular", "d": "dual", "p": "plural"},
    TENSE: {"p": "present", "i": "imperfect", "f": "future", "a": "aorist", "r": "perfect", "l": "pluperfect",
            "t": "future perfect"},
    MOOD: {"i": "indicative", "s": "subjunctive", "o": "optative", "m": "imperative", "n": "infinitive",
           "p": "participle", "g": "gerundive", "d": "gerund", "u": "supine"},
    VOICE: {"a": "active", "m": "middle", "p": "passive", "e": "middle/passive"},
    GENDER: {"m": "masculine", "f": "feminine", "n": "neuter"},
    CASE: {"n": "nominative", "g": "genitive", "d": "dative", "a": "accusative", "b": "ablative", "v": "vocative",
           "l": "locative"},
    DEGREE: {"c": "comparative", "s": "superlative"},
}
# the letters a language has for each, in the order its grammar takes them
LETTERS = {
    "grc": {PERSON: "123", NUMBER: "sp", TENSE: "pifarlt", MOOD: "isomnp", VOICE: "aemp", GENDER: "mfn", CASE: "ngdav"},
    "la": {PERSON: "123", NUMBER: "sp", TENSE: "pifrlt", MOOD: "ismnpgdu", VOICE: "ap", GENDER: "mfn", CASE: "ngdabv"},
}
NOMINAL = "anpmlt"          # the parts of speech with cases: adjective, noun, pronoun, numeral, article, participle


class Table(NamedTuple):
    """A small table to show, or to fill in. rows: (what each is, the nine letters of each of its cells, or None where
    there's no such form)."""
    title: str
    head: tuple[str, ...]
    rows: tuple[tuple[str, tuple[str | None, ...]], ...]

    def tags(self) -> list[str]:
        """Its cells, by their letters, row by row."""
        return [t for _, cells in self.rows for t in cells if t]


class Paradigm(NamedTuple):
    """A word's forms. forms: {what it is: (the form a grammar gives, others that are as right)}. section: where the
    grammar has a word like it. sure: those that can be asked for; the others are only good for knowing a form by."""
    lang: str
    lemma: str
    pos: str                                # its first letter: n, a, v, p, m
    kind: str                               # "3rd declension", "verb in -άω"
    section: str
    forms: dict[str, tuple[str, ...]]
    sure: frozenset[str]
    either_voice: bool = False              # deponent: its voice isn't asked, as grammars differ on what to call it

    def form(self, tag: str) -> str:
        """The form a grammar gives for this, or ""."""
        return (self.forms.get(tag) or ("",))[0]

    def tables(self) -> list[Table]:
        """Its forms in small tables, those there are."""
        return _verb_tables(self) if self.pos == "v" else _nominal_tables(self, self.pos + "-", "---")

    def readings(self, form: str, same: Callable[[str], str]) -> set[str]:
        """What a form of it can be. same: what two spellings of one form have in common (a language's match_key)."""
        k = same(form)
        return {t for t, forms in self.forms.items() if any(same(f) == k for f in forms)}


# ---------------------------------------------------------------- saying what a form is

def plain(tag: str, either_voice: bool = False) -> set[str]:
    """What a form is, one thing at a time: Morpheus's e is middle and passive, no gender is any, a noun's gender is the
    word's and not the form's, and a participle's mood is p. either_voice: leave the voice out."""
    tag = tag.ljust(9, "-")
    pos = tag[0]
    if pos == "n":
        return {f"n-{tag[NUMBER]}----{tag[CASE]}-"}
    pos = "t" if pos == "t" else "v" if pos == "v" else "a"
    mood = "p" if pos == "t" and tag[MOOD] == "-" else tag[MOOD]
    voices = "-" if either_voice or mood in "gdu" else "mp" if tag[VOICE] == "e" else tag[VOICE]
    genders = tag[GENDER] if tag[GENDER] != "-" or pos == "v" else "mfn"
    tense = "-" if mood in "gdu" else tag[TENSE]
    return {pos + tag[PERSON] + tag[NUMBER] + tense + mood + v + g + tag[CASE] + (tag[DEGREE] if pos == "a" else "-")
            for v, g in product(voices, genders)}


def asked(tag: str) -> list[int]:
    """Which things say what a form is, in the order to ask for them: a noun's case and number, a finite verb's mood,
    tense, voice, person and number."""
    if tag[0] == "n":
        return [CASE, NUMBER]
    if tag[0] == "t":
        return [CASE, NUMBER, GENDER] if tag[MOOD] == "g" else [TENSE, VOICE, CASE, NUMBER, GENDER]
    if tag[0] == "v":
        return {"n": [TENSE, VOICE], "d": [CASE], "u": [CASE]}.get(tag[MOOD], [TENSE, VOICE, PERSON, NUMBER])
    return [CASE, NUMBER, GENDER]


def say(tag: str, either_voice: bool = False) -> str:
    """What a form is, in words: "genitive singular", "3rd singular, present indicative active". either_voice: leave the
    voice out."""
    if either_voice:
        tag = tag[:VOICE] + "-" + tag[VOICE + 1:]
    n = {k: NAMES[k].get(tag[k], "") for k in NAMES}
    if tag[4] == "p" or tag[0] == "t" and tag[MOOD] == "-":
        n[MOOD] = "participle"
    declined = _words(n[CASE], n[NUMBER], n[GENDER] if tag[0] != "n" else "")
    if tag[0] not in "vt":
        return _words(n[DEGREE], declined)
    if tag[MOOD] in "du":
        return _words(n[MOOD] + ",", n[CASE])
    verbal = _words(n[TENSE] if tag[MOOD] != "g" else "", n[MOOD], n[VOICE] if tag[MOOD] != "g" else "")
    if tag[0] == "t":
        return f"{verbal}, {declined}"
    return f"{n[PERSON]} {n[NUMBER]}, {verbal}" if tag[PERSON] != "-" else verbal


def say_all(tags, either_voice: bool = False) -> list[str]:
    """What a form can be, in words, in a grammar's order, with what differs only in gender or voice in one: "genitive
    plural, masculine or neuter"."""
    groups: dict[tuple[str, str], set[tuple[str, str]]] = {}
    genderless = all(t[GENDER:GENDER + 1] in ("-", "") for t in tags)         # ἡμῶν: not "any gender"
    for t in {p for t in tags for p in plain(t, either_voice)}:
        t = t[:GENDER] + "-" + t[CASE:] if genderless else t
        groups.setdefault((t[:VOICE], t[CASE:]), set()).add((t[VOICE], t[GENDER]))
    said = []
    for (start, end), both in groups.items():
        voices, genders = ("".join(sorted({b[k] for b in both}, key=NAMES_ORDER.index)) for k in (0, 1))
        together = [(voices, genders)] if len(both) == len(voices) * len(genders) else sorted(both)
        for v, g in together:
            words = say(start + v[0] + g[0] + end)
            for slot, letters in ((VOICE, v), (GENDER, g)):
                if len(letters) > 1:
                    words = words.replace(" " + NAMES[slot][letters[0]], _either(slot, letters))
            said.append((_order(start + v[0] + g[0] + end), words))
    return [words for _, words in sorted(said)]


NAMES_ORDER = "amfnp-"          # active, middle, passive; masculine, feminine, neuter


def _either(slot: int, letters: str) -> str:
    if slot == GENDER and len(letters) == 3:
        return ", any gender"
    names = [NAMES[slot][x] for x in letters]
    return " " + ", ".join(names[:-1]) + " or " + names[-1]


def _said_terms() -> dict[str, str]:
    """{a word or its abbreviation: the word}, of all that says what a form is: "gen" and "genitive" are "genitive"."""
    short = {"plup": "pluperfect", "plpf": "pluperfect", "impf": "imperfect", "pf": "perfect", "ptc": "participle", "ptcp": "participle",
             "part": "participle", "ppl": "participle", "sg": "singular", "pl": "plural", "plur": "plural", "du": "dual",
             "first": "1st", "second": "2nd", "third": "3rd", "1": "1st", "2": "2nd", "3": "3rd", "m": "masculine", "f": "feminine",
             "n": "neuter", "imp": "imperative", "impv": "imperative", "imper": "imperative", "comp": "comparative",
             "sup": "superlative", "gdv": "gerundive"}
    full = {name for names in NAMES.values() for name in names.values() if "/" not in name}
    begin: dict[str, set[str]] = {}
    for name in full:
        for k in range(3, len(name)):
            begin.setdefault(name[:k], set()).add(name)
    return {a: next(iter(b)) for a, b in begin.items() if len(b) == 1} | {n: n for n in full} | short


_TERMS = _said_terms()


def terms(text: str) -> set[str]:
    """What a text says a form is, in full words, whatever else is in it: "gen. pl., m. or n."."""
    return {_TERMS[w] for w in re.findall(r"[a-z0-9]+", text.lower()) if w in _TERMS}


def _order(tag: str) -> tuple:
    keys = {MOOD: "isomnpgdu", TENSE: "pifarlt", VOICE: "amp", NUMBER: "sdp", CASE: "ngdabvl", PERSON: "123", GENDER: "mfn"}
    return tuple(keys[k].find(tag[k]) for k in keys)


def _words(*words: str) -> str:
    return " ".join(w for w in words if w)


# ---------------------------------------------------------------- the tables

def _nominal_tables(p: Paradigm, start: str, middle: str, title: str = "") -> list[Table]:
    """The cases of a noun, or, for each number, an adjective's (a participle's) by gender. start and middle: the
    letters before and after its number."""
    cases = [c for c in LETTERS[p.lang][CASE] if c != "v" or _own_vocative(p, start, middle)]
    if p.pos == "n" or not any(p.forms.get(f"{start}{n}{middle}{g}") for n in "sp" for g in ("mn-", "fn-", "nn-")):
        gender = next((t[GENDER] for t in p.forms if t[0] == p.pos), "-")
        numbers = [n for n in "sp" if any(t[NUMBER] == n for t in p.forms)]
        rows = _rows(p, cases, lambda c: [f"{start}{n}{middle}{gender}{c}-" for n in numbers])
        return [Table(title or "Its cases", tuple(NAMES[NUMBER][n].capitalize() for n in numbers), rows)] if rows else []
    out = []
    for degree in "-cs":
        for n in "sp":
            rows = _rows(p, cases, lambda c, n=n, d=degree: [f"{start}{n}{middle}{g}{c}{d}" for g in "mfn"])
            if rows:
                name = _words(title, NAMES[DEGREE].get(degree, "").capitalize(), NAMES[NUMBER][n])
                out.append(Table(name[:1].upper() + name[1:], ("Masculine", "Feminine", "Neuter"), rows))
    return out


def _infinitives(p: Paradigm) -> list[Table]:
    """The infinitives, by tense and voice. Greek ones are in two tables, as the present and perfect have one form for the
    middle and the passive."""
    letters = LETTERS[p.lang]
    if p.either_voice:
        rows = _rows(p, letters[TENSE], lambda k: [next((t for v in letters[VOICE] if (t := f"v--{k}n{v}---") in p.forms), "")], TENSE)
        return [Table("Infinitives", ("Infinitive",), rows)] if rows else []
    out = []
    for tenses, which in ((("prl", "ae"), ("fat", "amp")) if "e" in letters[VOICE] else ((letters[TENSE], letters[VOICE]),)):
        voices = [v for v in which if any(t[MOOD] == "n" and t[VOICE] == v and t[TENSE] in tenses for t in p.forms)]
        rows = _rows(p, tenses, lambda k, voices=voices: [f"v--{k}n{v}---" for v in voices], TENSE)
        if rows:
            name = f"{' and '.join(name.lower() for name, _ in rows)} infinitive{'s' if len(rows) > 1 else ''}"
            out.append(Table(name.capitalize() if "e" in letters[VOICE] else "Infinitives",
                             tuple(NAMES[VOICE][v].capitalize() for v in voices), rows))
    return out


def _own_vocative(p: Paradigm, start: str, middle: str) -> bool:
    """Whether any vocative differs from its nominative: the others aren't worth a row."""
    return any(t[CASE] == "v" and t.startswith(start + "s" + middle) and
               p.form(t) != p.form(t[:CASE] + "n" + t[CASE + 1:]) for t in p.forms)


def _rows(p: Paradigm, keys: str, tags: Callable[[str], list[str]], slot: int = CASE) -> tuple:
    rows = []
    for k in keys:
        cells = tuple(t if t in p.forms else None for t in tags(k))
        if any(cells):
            rows.append((NAMES[slot][k].capitalize(), cells))
    return tuple(rows)


def _verb_tables(p: Paradigm) -> list[Table]:
    """A table for each tense, mood and voice with persons; the infinitives together; each participle's cases."""
    out = []
    letters = LETTERS[p.lang]
    order = [(v, t) for v, t in product(letters[VOICE], letters[TENSE])]
    if p.either_voice:                                  # ἔρχομαι's present before its aorist ἦλθον
        order.sort(key=lambda vt: letters[TENSE].index(vt[1]))
    for (voice, tense), mood in product(order, "isom"):
        rows = _rows(p, "123", lambda k: [f"v{k}{n}{tense}{mood}{voice}---" for n in "sp"], PERSON)
        if rows:
            name = _words(NAMES[TENSE][tense], NAMES[MOOD][mood], "" if p.either_voice else NAMES[VOICE][voice])
            out.append(Table(name.capitalize(), ("Singular", "Plural"), rows))
    out += _infinitives(p)
    for voice, tense in order:
        name = _words(NAMES[TENSE][tense], "participle", "" if p.either_voice else NAMES[VOICE][voice]) + ","
        out += _nominal_tables(p, "t-", f"{tense}p{voice}", name.capitalize())
    if "g" in letters[MOOD]:
        out += _nominal_tables(p, "t-", "-g-", "Gerundive,")
        gerund = _rows(p, "gdab", lambda c: [f"v-s-d-n{c}-"])
        out += [Table("Gerund", ("Singular",), gerund)] if gerund else []
        supine = _rows(p, "ab", lambda c: [f"v-s-u-n{c}-"])
        out += [Table("Supine", ("Singular",), supine)] if supine else []
    return out
