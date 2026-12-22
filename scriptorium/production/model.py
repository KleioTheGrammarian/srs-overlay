"""A sentence as the rules see it: its words, every form each can be, and what was found in it."""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field

from scriptorium.lang.languages import match_key
from scriptorium.lang.lemmafix import feats_dict
from scriptorium.production.words import ARTICLE

MISTAKE, CHECK = "mistake", "check"
CASE = {"n": "Nom", "g": "Gen", "d": "Dat", "a": "Acc", "v": "Voc", "b": "Abl", "l": "Loc"}
CASE_NAMES = {"Nom": "nominative", "Gen": "genitive", "Dat": "dative", "Acc": "accusative", "Voc": "vocative",
              "Abl": "ablative", "Loc": "locative"}
NUMBER_NAMES = {"s": "singular", "p": "plural", "d": "dual"}
GENDER_NAMES = {"m": "masculine", "f": "feminine", "n": "neuter"}
PERSON_NAMES = {"1": "1st person", "2": "2nd person", "3": "3rd person"}


@dataclass
class Finding:
    """Something the rules noticed. text has the sentence's words between « and »."""
    rule: str
    level: str                      # MISTAKE or CHECK
    words: tuple                    # which words, by number
    text: str
    ref: str = ""                   # the grammar's section on it ("1020")


@dataclass
class Word:
    """A word you wrote, as it was read in its sentence."""
    i: int
    start: int
    end: int
    form: str
    lemma: str
    pos: str
    feats: str
    dep: str = ""
    head: int | None = None         # the word it goes with; None for the main word
    readings: list = field(default_factory=list)    # [(headword, tag)]: everything the form can be
    known: bool = True              # a form the tables have
    spellings: list = field(default_factory=list)   # how they accent it, when not as it's written

    def __post_init__(self):
        self.key = match_key(self.form)
        self.lkey = match_key(self.lemma)
        self.d = feats_dict(self.feats)
        self.cng: set = set()       # {(case, number, gender)} it can be
        self.fin: set = set()       # {(person, number, mood)} it can be, as a finite verb
        self.kinds = {t[:1] for _, t in self.readings}

    @property
    def cases(self) -> set[str]:
        """The cases it can be."""
        return {c for c, _, _ in self.cng}

    @property
    def is_finite(self) -> bool:
        """Whether it's a finite verb here: the tables say the form can be one, and the model read it as one."""
        return bool(self.fin) and (self.d.get("VerbForm") == "Fin" or "Mood" in self.d or
                                   self.pos == "AUX" and "Person" in self.d)


@dataclass
class Choice:
    """A word whose accents were filled in, and the other ways it could be written."""
    start: int
    end: int
    form: str
    options: list                   # [form], the commonest first


class Sentence:
    """One sentence: its words, what's between them, and what goes with what."""

    def __init__(self, lang: str, text: str, words: list[Word], start: int = 0):
        self.lang, self.text, self.words, self.start = lang, text, words, start
        self.findings: list[Finding] = []
        self.kids: dict[int, list[int]] = {}
        for w in words:
            if w.head is not None:
                self.kids.setdefault(w.head, []).append(w.i)
        # the punctuation after each word
        self.gap = [text[w.end:words[n + 1].start if n + 1 < len(words) else len(text)] for n, w in enumerate(words)]
        self.finite = [w.i for w in words if w.is_finite]

    def stop(self, i: int) -> bool:
        """Is there punctuation straight after word i?"""
        return bool(self.gap[i].strip())

    def broken(self, i: int, j: int) -> bool:
        """Is there punctuation anywhere between two words?"""
        a, b = sorted((i, j))
        return any(self.stop(k) for k in range(a, b))

    def clause_verb(self, i: int) -> int | None:
        """The finite verb of the clause word i is in, going up from word to word."""
        seen, w = set(), self.words[i]
        while w.head is not None and w.i not in seen:
            seen.add(w.i)
            w = self.words[w.head]
            if w.is_finite:
                return w.i
            cop = next((k for k in self.kids.get(w.i, []) if self.words[k].dep.startswith(("cop", "aux"))
                        and self.words[k].is_finite), None)
            if cop is not None:
                return cop
        return None


def agree(a: set, b: set, gender: bool = True) -> bool:
    """Can two words be the same case and number (and gender)?"""
    return any(x[0] == y[0] and x[1] == y[1] and (not gender or x[2] == y[2]) for x in a for y in b)


def case_number(cng: set) -> set:
    """The cases and numbers a word can be, without the genders, from its cng."""
    return {(c, n) for c, n, _ in cng}


def noun(w: Word) -> bool:
    """A noun, as far as both the tables and the model know."""
    own = {t[:1] for l, t in w.readings if match_key(l) == w.lkey}      # what its headword is
    if "n" not in w.kinds:                                              # ὁ γεωργός, which the tables call an adjective
        return w.pos == "NOUN" and own == {"a"} and w.kinds <= {"a", "v"}
    if w.pos in ("ADV", "INTJ", "X", "VERB") and own == {"n"}:          # the model was at a loss: τὴν ᾠδή, ὁ κύων
        return True
    return w.kinds == {"n"} or w.pos in ("NOUN", "PROPN")


def adjective(w: Word) -> bool:
    """Whether it's an adjective: the tables allow nothing else, or they allow it and the model agrees."""
    return "a" in w.kinds and (w.kinds == {"a"} or w.pos == "ADJ")


def phrase(s: "Sentence", w: Word) -> set:
    """What a noun can be, with the article just before it: τὰ δῶρα isn't a dative."""
    if s.lang == "grc" and w.i and is_article(s.words[w.i - 1]) and not s.stop(w.i - 1):
        return s.words[w.i - 1].cng & w.cng or w.cng
    return w.cng


def form_names(w: Word, only: int = 3) -> str:
    """'dative plural', 'nominative or accusative plural': what a word can be."""
    mine = w.cng
    if len(case_number(mine)) > 1:
        own = {x for lemma, tag in w.readings if match_key(lemma) == w.lkey for x in cng_of(tag)}
        mine = own & mine or mine
    if len(case_number(mine)) > 1:
        mine = {x for x in mine if x[0] != "Voc" or ("Nom", x[1]) not in case_number(mine)}
        mine = {x for x in mine if x[1] != "d"} or mine
    by: dict[str, list[str]] = {}
    order = list(CASE_NAMES)
    for c, n in sorted(case_number(mine), key=lambda x: (x[1] != "s", order.index(x[0]))):
        by.setdefault(n, []).append(CASE_NAMES[c])
    parts = [f"{' or '.join(cs)} {NUMBER_NAMES[n]}" for n, cs in by.items()]
    return ", or ".join(parts) if len(case_number(mine)) <= max(only, 3) else "another form"


def gender_names(w: Word, like: set) -> str:
    """Its genders in the cases and numbers it shares with another word."""
    both = case_number(w.cng) & case_number(like)
    own = {x for lemma, tag in w.readings if match_key(lemma) == w.lkey for x in cng_of(tag)} & w.cng or w.cng
    g = {x[2] for x in own if x[:2] in both} or {x[2] for x in w.cng if x[:2] in both}
    return " or ".join(GENDER_NAMES[x] for x in "mfn" if x in g)


def verb_names(fin: set) -> str:
    """'3rd person plural'"""
    return " or ".join(sorted({f"{PERSON_NAMES[p]} {NUMBER_NAMES[n]}" for p, n, _ in fin}))


def disagreement(a: Word, b: Word, article: Word | None = None) -> str:
    """What's different about two words that should agree. article: b's, which can settle its gender."""
    shown = b.form
    if article is not None:
        shown, b = f"{article.form} {b.form}", copy.copy(b)
        b.cng = article.cng & b.cng
    if not case_number(a.cng) & case_number(b.cng):
        return f"«{a.form}» is {form_names(a)}, but «{shown}» is {form_names(b)}"
    return f"«{a.form}» is {gender_names(a, b.cng)}, but «{shown}» is {gender_names(b, a.cng)}"


def cng_of(tag: str, genders: str = "mfn") -> set:
    """{(case, number, gender)} of a nine-letter tag; genders: what it can be when the tag
    doesn't say."""
    c, n, g = tag[7:8], tag[2:3], tag[6:7]
    if c not in CASE:
        return set()
    return {(CASE[c], num, x) for num in (n if n in "spd" and n != "-" else "sp") for x in (g if g in "mfn" else genders)}


def finite_of(tag: str) -> set:
    """{(person, number, mood)} if a tag is a finite verb's, otherwise nothing."""
    return {(tag[1], tag[2], tag[4])} if tag[:1] == "v" and tag[4:5] in tuple("isom") and tag[1:2] in tuple("123") \
        else set()


def is_article(w: Word) -> bool:
    """Whether it's a form of ὁ, ἡ, τό."""
    return w.key in ARTICLE


def mood_names(v: Word) -> str:
    """The moods a verb's form can be, in words: "indicative or subjunctive"."""
    names = {"i": "indicative", "s": "subjunctive", "o": "optative", "m": "imperative"}
    return " or ".join(dict.fromkeys(names[m] for m in "isom" if any(f[2] == m for f in v.fin)))


def own_moods(v: Word) -> set[str]:
    """The moods a verb's form can be, going by the headword it was read as: flet is indicative as a form of fleo."""
    return {t[4:5] for l, t in v.readings if match_key(l) == v.lkey and finite_of(t)} or {m for _, _, m in v.fin}


def verb_after(s: Sentence, i: int) -> Word | None:
    """The next finite verb after word i in its part of the sentence."""
    for w in s.words[i + 1:]:
        if re.search(r"[·:;]", "".join(s.gap[i:w.i])):
            return None
        if w.is_finite:
            return w
    return None
