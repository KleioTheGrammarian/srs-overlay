"""Reading and checking sentences you write yourself (the Production page).

OdyCy (Greek) or LatinCy (Latin) says what each word is and what it goes with, and the
tables of word forms (Morpheus, Whitaker's Words) say every form a word can be. The models
never object to anything: they read a wrong sentence as best they can. So what's wrong is
found here, by rules of the kind a grammar book has: an article and its noun don't agree, a
preposition has a case it never takes, ἐάν has no subjunctive.

A rule only says "mistake" when no form the words can be would make it right, and "check"
when good Greek or Latin does it too, but a slip is likelier. Each was tried on thousands of
real sentences (Smyth's and Allen & Greenough's own examples, Xenophon, Lucian, Caesar,
Sallust and others), and one that objected to too many of them was made milder or left out.
They know Attic and classical prose: Homer, Herodotus and poetry will set them off. Finding
nothing doesn't make a sentence right.

Standard library only, and no window: production_page.py draws what this finds.
"""
from __future__ import annotations

import copy
import os
import re
import sqlite3
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

import latin
from greek import (ACCENTS, ACUTE, APOSTROPHES, CIRCUMFLEX, GRAVE, ROUGH, SMOOTH, WORD_RE, bare, describe_morph,
                   match_key, nfc)
from grammar_links import CASES_OF
from lemmafix import COMPATIBLE, Morph, Resolver, feats_dict, feats_string, possible_parse, tag_feats

MISTAKE, CHECK = "mistake", "check"
SENTENCE = {"grc": re.compile(r"[^.;!?;\n]+[.;!?;]*[»”\"')\]]*"), "la": re.compile(r"[^.!?\n]+[.!?]*[»”\"')\]]*")}
CASE = {"n": "Nom", "g": "Gen", "d": "Dat", "a": "Acc", "v": "Voc", "b": "Abl", "l": "Loc"}
CASE_NAMES = {"Nom": "nominative", "Gen": "genitive", "Dat": "dative", "Acc": "accusative", "Voc": "vocative",
              "Abl": "ablative", "Loc": "locative"}
NUMBER_NAMES = {"s": "singular", "p": "plural", "d": "dual"}
GENDER_NAMES = {"m": "masculine", "f": "feminine", "n": "neuter"}
PERSON_NAMES = {"1": "1st person", "2": "2nd person", "3": "3rd person"}


def keys(words: str) -> set[str]:
    return {match_key(w) for w in words.split()}


# ---------------------------------------------------------------- what's found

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
        return {c for c, _, _ in self.cng}

    @property
    def is_finite(self) -> bool:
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


# ---------------------------------------------------------------- forms in words

def agree(a: set, b: set, gender: bool = True) -> bool:
    """Can two words be the same case and number (and gender)?"""
    return any(x[0] == y[0] and x[1] == y[1] and (not gender or x[2] == y[2]) for x in a for y in b)


def case_number(cng: set) -> set:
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
    return "a" in w.kinds and (w.kinds == {"a"} or w.pos == "ADJ")


def phrase(s: "Sentence", w: Word) -> set:
    """What a noun can be, with the article just before it: τὰ δῶρα isn't a dative."""
    if s.lang == "grc" and w.i and _is_article(s.words[w.i - 1]) and not s.stop(w.i - 1):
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
    return {(tag[1], tag[2], tag[4])} if tag[:1] == "v" and tag[4:5] in tuple("isom") and tag[1:2] in tuple("123") \
        else set()


# ---------------------------------------------------------------- Greek: small words

def _table(rows: dict) -> dict[str, set]:
    """{case: 'm f n m f n' forms} -> {key: {(case, number, gender)}}"""
    out: dict[str, set] = {}
    for case, forms in rows.items():
        for k, w in enumerate(forms.split()):
            if w != "-":
                out.setdefault(match_key(w), set()).add((case, "sp"[k // 3], "mfn"[k % 3]))
    return out


ARTICLE = _table({"Nom": "ὁ ἡ τό οἱ αἱ τά", "Gen": "τοῦ τῆς τοῦ τῶν τῶν τῶν", "Dat": "τῷ τῇ τῷ τοῖς ταῖς τοῖς",
                  "Acc": "τόν τήν τό τούς τάς τά"})
_PRONOUNS = {"ἐγώ": "ἐγώ ἐμοῦ,μου ἐμοί,μοι ἐμέ,με s", "σύ": "σύ σοῦ,σου σοί,σοι σέ,σε s",
             "ἡμεῖς": "ἡμεῖς ἡμῶν ἡμῖν ἡμᾶς p", "ὑμεῖς": "ὑμεῖς ὑμῶν ὑμῖν ὑμᾶς p"}
PERSONAL: dict[str, tuple[str, str, str]] = {}          # key of a form -> (headword, case, number)
for _head, _row in _PRONOUNS.items():
    *_forms, _num = _row.split()
    for _case, _fs in zip(("Nom", "Gen", "Dat", "Acc"), _forms):
        for _f in _fs.split(","):
            PERSONAL.setdefault(match_key(_f), (_head, _case, _num))
PERSONAL[match_key("κἀγώ")] = ("ἐγώ", "Nom", "s")
WHO = {"ἐγώ": ("1", "s"), "σύ": ("2", "s"), "ἡμεῖς": ("1", "p"), "ὑμεῖς": ("2", "p")}
MISSING_FORMS = {       # common forms the Morpheus table hasn't got
    "μία": [("εἷς", "m-s---fn-")], "μιᾶς": [("εἷς", "m-s---fg-")], "μιᾷ": [("εἷς", "m-s---fd-")],
    "μίαν": [("εἷς", "m-s---fa-")], "εἷς": [("εἷς", "m-s---mn-")], "ἑνός": [("εἷς", "m-s---mg-"), ("εἷς", "m-s---ng-")],
    "ἑνί": [("εἷς", "m-s---md-"), ("εἷς", "m-s---nd-")], "ἕνα": [("εἷς", "m-s---ma-")],
    "σεαυτόν": [("σεαυτοῦ", "p-s---ma-")], "σεαυτοῦ": [("σεαυτοῦ", "p-s---mg-")], "σεαυτῷ": [("σεαυτοῦ", "p-s---md-")]}
# the endings of the present subjunctive, the indicative's, and whose they are
SUBJUNCTIVES = [(match_key("Χ" + a)[1:], match_key("Χ" + b)[1:], who) for a, b, who in (
    ("ῃς", "εις", "2s"), ("ῃ", "ει", "3s"), ("ωμεν", "ομεν", "1p"), ("ητε", "ετε", "2p"), ("ωσιν", "ουσιν", "3p"),
    ("ωσι", "ουσι", "3p"), ("ωμαι", "ομαι", "1s"), ("ηται", "εται", "3s"), ("ώμεθα", "όμεθα", "1p"),
    ("ησθε", "εσθε", "2p"), ("ωνται", "ονται", "3p"))]
for _w in ("τοιοῦτον", "τοσοῦτον", "τηλικοῦτον"):           # (the table has them as masculine only)
    MISSING_FORMS[_w] = [(_w[:-1] + "ς", "a-s---nn-"), (_w[:-1] + "ς", "a-s---na-")]
MISSING_FORMS = {match_key(k): v for k, v in MISSING_FORMS.items()}
# nouns that are masculine or feminine (ἡ θεός, ἡ παῖς), where the table has one
EITHER_GENDER = keys("θεός παῖς ἄνθρωπος ἵππος βοῦς κύων ὄρνις φύλαξ μάρτυς τύραννος ἄρκτος οἶς αἴξ ἔλαφος κάμηλος ὄνος "
                     "διάκονος")

ENCLITIC = keys("τις τι τινός τινί τινά τινές τινῶν τισί τισίν τινάς του τῳ που ποτέ ποτε πω πως πῃ ποι ποθεν ποθι τε γε τοι "
                "περ νυν μου μοι με σου σοι σε οὑ οἱ ἑ σφισι σφισιν εἰμι ἐστι ἐστιν ἐσμεν ἐστε εἰσι εἰσιν φημι φησι φησιν "
                "φαμεν φατε φασι φασιν")
ENCLITIC_BARE = {bare(k) for k in ENCLITIC}
INTERROGATIVE = keys("τίς τί τίνος τίνι τίνα τίνες τίνων τίσι τίσιν τίνας τοῦ τῷ")       # who?, with its own accents
NO_ACCENT = {"ὁ", "ἡ", "οἱ", "αἱ", "ἐν", "εἰς", "ἐς", "ἐκ", "ἐξ", "εἰ", "ὡς", "οὐ", "οὐκ", "οὐχ"}       # written without one
DEMONSTRATIVE = keys("οὗτος ὅδε ἐκεῖνος")
PREDICATE_POSITION = keys("πᾶς ἅπας σύμπας ὅλος μόνος ἕκαστος ἑκάτερος ἀμφότερος ἄμφω οὗτος ὅδε ἐκεῖνος αὐτός ἄκρος μέσος "
                          "ἔσχατος τοιοῦτος τοσοῦτος ἄλλος πολύς ὅσος οἷος τις εἷς δύο τρεῖς πρῶτος πρότερος ὕστερος "
                          "ἑκών ἄκων ἕτερος ἐμός σός ἡμέτερος ὑμέτερος")
WITH_SUBJUNCTIVE = keys("ἐάν ὅταν ἐπειδάν ὁπόταν ἐπάν ἐπήν ἤν")
PURPOSE = keys("ἵνα")
NEEDS_INFINITIVE = keys("βούλομαι ἐθέλω δύναμαι ἔξεστι ἔξεστιν δεῖ χρή ἐπιθυμέω πειράομαι μέλλω τολμάω")
REFLEXIVE = keys("ἑαυτοῦ αὑτοῦ ἐμαυτοῦ σεαυτοῦ σαυτοῦ ἀλλήλων")
COPULA = keys("εἰμί γίγνομαι καλέω ὀνομάζω φαίνω φαίνομαι δοκέω μένω ὑπάρχω καθίστημι αἱρέω νομίζω ἔοικα φύω τυγχάνω "
              "λέγω κρίνω ἔφυν πέφυκα φημί")
DATIVE_VERBS = keys("βοηθέω ἕπομαι ἀκολουθέω χράω χράομαι χρῶμαι μάχομαι πιστεύω ἀπιστέω δουλεύω ἐντυγχάνω ὀργίζομαι "
                    "φθονέω ἥδομαι συμμαχέω διαλέγομαι ἐπιβουλεύω χαρίζομαι εἴκω ὁμιλέω πλησιάζω ἀπειθέω πείθομαι "
                    "ἀπαντάω ὑπηρετέω συγγιγνώσκω συνοικέω")
GENITIVE_VERBS = keys("ἄρχω ἐπιθυμέω ἐράω ἐπιμελέομαι ἀμελέω δέομαι μετέχω φείδομαι ἐπιλανθάνομαι ἀπέχομαι ὀλιγωρέω "
                      "καταφρονέω καταγελάω στοχάζομαι ὀρέγομαι ἀντιποιέομαι κυριεύω ἐφίεμαι ἅπτομαι")
MOTION = {"grc": keys("ἔρχομαι βαίνω εἰσέρχομαι ἀφικνέομαι πορεύομαι βαδίζω τρέχω φεύγω πέμπω εἶμι ἥκω"),
          "la": {"uenio", "eo", "redeo", "proficiscor", "contendo", "peruenio", "aduenio", "introeo", "reuertor"}}


LATIN_FORMS = {         # forms Whitaker's program knows by rule or by heart, not in its tables
    "idem": [("idem", "p-s---mn-"), ("idem", "p-s---nn-"), ("idem", "p-s---na-")],
    "nihil": [("nihil", "n-s---nn-"), ("nihil", "n-s---na-")], "nil": [("nihil", "n-s---nn-"), ("nihil", "n-s---na-")],
    "bobus": [("bos", "n-p----d-"), ("bos", "n-p----b-")],
    "uult": [("uolo", "v3spia---")], "uultis": [("uolo", "v2ppia---")],
    **{f: [("deus", "n-p---mn-")] for f in ("di", "dii")},
    **{f: [("deus", "n-p---md-"), ("deus", "n-p---mb-")] for f in ("dis", "diis")}}


def letters(word: str) -> str:
    """A word without its accents, breathings kept: ἄνθρωπος → ἀνθρωπος."""
    d = unicodedata.normalize("NFD", word)
    return nfc("".join(ch for ch in d if ch not in ACCENTS))


def marks(word: str) -> list[tuple[int, str]]:
    """[(which syllable from the end, the accent)] of a Greek word."""
    d = unicodedata.normalize("NFD", word.lower().rstrip(APOSTROPHES))
    out, n = [], len(_VOWELS.findall(d))
    for k, m in enumerate(_VOWELS.finditer(d)):
        for ch in m.group():
            if ch in ACCENTS:
                out.append((n - k, ch))
    return out


_M = "̀-ͯ"
_DI = "̈"                  # a vowel with a diaeresis starts a syllable of its own
_VOWELS = re.compile(rf"(?:(?:[αεου]ι|[αεοη]υ)(?![{_M}]*{_DI})|[αεηιουω])[{_M}]*")


def with_acute(word: str) -> str:
    """A final grave written as the acute it stands for: τὸν → τόν."""
    return nfc(unicodedata.normalize("NFD", word).replace(GRAVE, ACUTE))


def with_grave(word: str) -> str:
    """A final acute as it's written before another word: τόν → τὸν."""
    m = marks(word)
    if len(m) != 1 or m[0] != (1, ACUTE):
        return word
    return nfc(unicodedata.normalize("NFD", word).replace(ACUTE, GRAVE))


# ---------------------------------------------------------------- Greek: filling in accents

class Accents:
    """Fills in the accents and breathings of words typed without them. The commonest
    spelling is right for about nine words in ten, so the others are offered too."""

    def __init__(self, morph: Morph, library: sqlite3.Connection | None = None, table=()):
        self.morph, self.library = morph, library
        self._freq: dict[str, int] = {}
        self._seen: dict[str, list[str]] = {}       # words of real texts, which Morpheus may not have (Ξενοφῶν)
        for k in table:
            self._seen.setdefault(bare(k), []).append(k)

    def needs(self, word: str, plain: bool = False) -> bool:
        """Is a word missing its accent? (ὁ, ἐν, οὐ and the enclitics have none to miss;
        plain: the text has hardly any accents, so του is most likely τοῦ.)"""
        if word[-1:] in APOSTROPHES or any(ch in ACCENTS for ch in unicodedata.normalize("NFD", word)):
            return False
        return nfc(word.lower()) not in NO_ACCENT and (plain or nfc(word.lower()) not in _ENCLITIC_PLAIN)

    def spellings(self, word: str) -> list[str]:
        """Every way to accent a word, the commonest first, as it was typed otherwise."""
        db = self.morph.db
        if db is None:
            return []
        b = bare(word)
        found = {k for (k,) in db.execute("SELECT DISTINCT key FROM forms WHERE bare=?", (b,))}
        found |= {k for k in list(ARTICLE) + list(PERSONAL) + list(MISSING_FORMS) if bare(k) == b}
        found |= {nfc(w) for w in NO_ACCENT | _ENCLITIC_PLAIN if bare(w) == b}
        found |= {k for k in self._seen.get(b, ()) if marks(k)}
        found = {k for k in found if not re.search(r"[-\d]", k) and k[-1:] not in APOSTROPHES
                 and not any(unicodedata.combining(ch) for ch in k)}
        if any(ch in (SMOOTH, ROUGH, "ͅ") for ch in unicodedata.normalize("NFD", word)):
            same = {k for k in found if letters(k) == match_key(word)}      # it has its breathing
            found = same or found
        count = self.frequencies(found)
        out = sorted(found, key=lambda k: (-count.get(k, 0), k))
        top = count.get(out[0], 0) if out else 0
        if top:                         # a spelling in one text in a thousand is most likely a slip itself
            out = [k for k in out if count.get(k, 0) * 500 >= top or count.get(k, 0) >= 20] + \
                [k for k in out if not count.get(k)][:3 if top < 20 else 0]
        return [nfc(k[:1].upper() + k[1:]) if word[:1].isupper() else k for k in out[:8]]

    def frequencies(self, forms) -> dict[str, int]:
        """How often each spelling is in the treebanks and in your own texts."""
        want = [k for k in forms if k not in self._freq]
        if want and self.library is not None:
            got = Counter()
            for k in range(0, len(want), 400):
                part = want[k:k + 400]
                ask = ",".join("?" * len(part))
                for sql in (f"SELECT form_key, freq FROM lookup WHERE form_key IN ({ask})",
                            f"SELECT form_key, SUM(count) FROM work_forms WHERE form_key IN ({ask}) GROUP BY form_key"):
                    try:
                        for key, n in self.library.execute(sql, part):
                            got[key] += n or 0
                    except sqlite3.Error:
                        pass
            for k in want:
                self._freq[k] = got[k]
        return {k: self._freq.get(k, 0) for k in forms}

    def fill(self, text: str) -> tuple[str, list[Choice]]:
        """The text with its missing accents filled in, and what each filled-in word could
        be instead."""
        out, choices, last = [], [], 0
        words = list(WORD_RE.finditer(text))
        picked = []
        without = [m for m in words if self.needs(m.group())]
        plain = len(without) * 2 >= len(words)
        for m in words:
            opts = self.spellings(m.group()) if self.needs(m.group(), plain) else []
            picked.append((m, opts))
        size = 0
        for n, (m, opts) in enumerate(picked):
            between = text[last:m.start()]
            out.append(between)
            size += len(between)
            form = opts[0] if opts else m.group()
            if opts:
                after = words[n + 1] if n + 1 < len(words) else None
                alone = after is None or text[m.end():after.start()].strip()
                follows = "" if alone else (picked[n + 1][1] or [after.group()])[0]
                form = place(form, follows)
                opts = list(dict.fromkeys([form] + [place(o, follows) for o in opts[1:]]))
                if form != m.group() or len(opts) > 1:
                    choices.append(Choice(size, size + len(form), form, opts))
            out.append(form)
            size += len(form)
            last = m.end()
        out.append(text[last:])
        return "".join(out), choices


_ENCLITIC_PLAIN = {nfc(w) for w in "τις τι του τῳ που ποτε πω πως πῃ ποι ποθεν τε γε τοι περ νυν μου μοι με σου σοι σε "
                   "ἑ εἰμι ἐστι ἐστιν ἐσμεν ἐστε εἰσι εἰσιν φημι φησι φησιν φαμεν φατε φασι φασιν".split()}


def place(word: str, after: str) -> str:
    """A word's accent as it's written before another: a grave for a final acute, and a
    second accent before an enclitic (ἄνθρωπός τις)."""
    if not after:
        return word
    if bare(after) in ENCLITIC_BARE and match_key(after) in ENCLITIC and not marks(after):
        m = marks(word)
        if len(m) == 1 and (m[0] == (3, ACUTE) or m[0] == (2, CIRCUMFLEX)):
            d = unicodedata.normalize("NFD", word)
            last = list(_VOWELS.finditer(d.lower()))[-1]
            at = last.end() - (1 if d[last.end() - 1:last.end()] == "ͅ" else 0)
            return nfc(d[:at] + ACUTE + d[at:])
        return word
    if match_key(word) in (match_key("τίς"), match_key("τί")):
        return word
    return with_grave(word)


# ---------------------------------------------------------------- reading a sentence

def sentences(text: str, lang: str) -> list[tuple[int, str]]:
    """[(where it starts, the sentence)]"""
    out, open_at = [], None
    word = latin.WORD_RE if lang == "la" else WORD_RE
    for m in SENTENCE[lang].finditer(text):
        at = m.start() if open_at is None else open_at
        s = text[at:m.end()]
        if lang == "la" and re.search(r"(?:^|\s)(?:[A-Z]|Cn|Sp|Ti|Sex|Ser|App)\.$", s) and text[m.end():].strip():
            open_at = at                                    # M. Tullius: a first name cut short
            continue
        open_at = None
        if word.search(s):
            out.append((at + len(s) - len(s.lstrip()), s.strip()))
    return out


def as_read(text: str, lang: str) -> str:
    """A sentence as the models know them (the same letters in the same places): Latin
    without its long marks, Greek with one kind of apostrophe."""
    if lang == "la":
        out = []
        for ch in text:
            d = unicodedata.normalize("NFD", ch)
            out.append(d[0] if len(d) > 1 else ch)
        # LatinCy takes a short last word and its stop for an abbreviation (dat.)
        return re.sub(r"(?<=\w)([.!?]+)$", r" \1", "".join(out))
    return re.sub(rf"(?<=\w)[{APOSTROPHES}]", "’", text)


class Reader:
    """Puts together what a model read and what the tables know. It opens the databases
    itself, so it can work in a thread of its own."""

    def __init__(self, lang: str, data_dir: str):
        self.lang = lang
        at = lambda name: os.path.join(data_dir, name)  # noqa: E731
        self.library = None
        if os.path.exists(at("library.db")):
            self.library = sqlite3.connect(f"file:{at('library.db')}?mode=ro", uri=True, check_same_thread=False)
        if lang == "la":
            from latin_morph import LatinInContext
            self.latin = LatinInContext(at("latin.db"))
            self.morph = self.latin.morph
            self.accents = None
            self._genders: dict[str, str] = {}
        else:
            table = {}
            if self.library is not None:
                try:
                    table = {k: (l, p, f) for k, l, p, f in
                             self.library.execute("SELECT form_key, lemma, pos, freq FROM lookup")}
                except sqlite3.Error:
                    pass
            self.resolver = Resolver(at("lexicon.db"), at("morph.db"), table)
            self.morph = self.resolver.morph
            try:                        # the words of your own texts
                mine = {k for k, in self.library.execute("SELECT DISTINCT form_key FROM work_forms WHERE urn GLOB "
                                                         "'urn:cts:greekLit*'")} if self.library is not None else ()
            except sqlite3.Error:
                mine = ()
            self.accents = Accents(self.morph, self.library, {*table, *mine})

    @property
    def available(self) -> bool:
        """Are the tables of forms there? (Without them nothing can be checked.)"""
        return self.morph.available

    def close(self):
        for db in (self.library, self.morph.db, self.latin.db if self.lang == "la" else None):
            if db is not None:
                db.close()

    # words ------------------------------------------------------------------
    def sentence(self, text: str, tokens: list, start: int = 0) -> Sentence:
        """tokens: [[text, start, pos, dep, head, headword, form]] as read_sentences.py gives."""
        rows = self.latin.words(text, tokens) if self.lang == "la" else self._greek_rows(text, tokens)
        of = {}                                         # which word each token ended up in
        for n, (s, e, *_, covers) in enumerate(rows):
            for t in covers:
                of[t] = n
        words = []
        for n, (s, e, form, lemma, pos, feats, covers) in enumerate(rows):
            dep, head = "", None
            for t in covers:
                h = tokens[t][4]
                if h == t:                              # the main word
                    dep, head = "root", None
                    break
                if h in of and of[h] != n:
                    dep, head = tokens[t][3].lower(), of[h]
                    break
            readings = self.readings(form)
            w = Word(n, s, e, form, lemma, pos, feats, dep, head, readings, bool(readings))
            if self.lang == "grc" and w.key not in MISSING_FORMS and w.key not in PERSONAL and w.key not in ARTICLE \
                    and (not readings or marks(form) and not self.morph.analyses(form) and not self._subjunctive(w.key)):
                if self.accents.frequencies([w.key])[w.key]:    # ἕπομαι: not in the table, but in real texts
                    w.known, w.readings, w.kinds = True, [], set()
                elif readings:
                    w.spellings = self.accents.spellings(letters(form))
            self._what_it_can_be(w)
            words.append(w)
        sent = Sentence(self.lang, text, words, start)
        _mend(sent)
        return sent

    def _greek_rows(self, text: str, tokens: list) -> list:
        toks = [(t[1], t[1] + len(t[0]), t[0], t[5] or t[0], t[2], t[6]) for t in tokens]
        fixed = self.resolver.repair(toks, as_read(text, "grc"))
        out = []
        for s, e, form, lemma, pos, feats in fixed:
            if not any(ch.isalpha() for ch in form):
                continue
            key = match_key(form)
            if key in ARTICLE and (pos in ("DET", "PRON", "X") or lemma == "ὁ"):
                lemma = "ὁ"
            elif key in PERSONAL:
                lemma, case, num = PERSONAL[key]
                pos, feats = "PRON", f"Case={case}|Number={'Sing' if num == 's' else 'Plur'}"
            else:
                pos, feats = possible_parse(self.morph, form, match_key(lemma), pos, feats)
                if not feats:               # OdyCy said nothing about the form: what the tables agree on
                    from lemmafix import shared_feats
                    tags = [t for l, t in self.readings(form) if match_key(l) == match_key(lemma)
                            and t[:1] in COMPATIBLE.get(pos, "")]
                    feats = shared_feats(tags)
            covers = [k for k, t in enumerate(tokens) if t[1] < e and t[1] + len(t[0]) > s]
            out.append((s, e, text[s:e], nfc(lemma), pos, feats, covers))
        return out

    def readings(self, form: str) -> list[tuple[str, str]]:
        """[(headword, tag)] for everything a form can be."""
        if self.lang == "la":
            return LATIN_FORMS.get(bare(form)) or \
                [(l, t) for l, t, _ in self.latin.readings(latin.strip_marks(form))]
        key = match_key(form)
        found = self._subjunctive(key) or list(self.morph.analyses(form, loose=form[-1:] not in APOSTROPHES))
        if key.endswith(("ει", "εῖ")):              # (the table has γράφει for γραφῇ too)
            found = [(l, t) for l, t in found if t[4:5] != "s"]
        if key.endswith("ή"):                       # (and ἐπιστολή for Homer's accusative of ἐπιστολεύς)
            found = [(l, t) for l, t in found if not match_key(l).endswith("εύς")]
        return found + MISSING_FORMS.get(key, [])

    def _subjunctive(self, key: str) -> list[tuple[str, str]]:
        """λάμπῃ, when the table has λάμπει and not the subjunctive."""
        for end, like, person in SUBJUNCTIVES:
            if key.endswith(end) and len(key) > len(end) + 1 and not self.morph.analyses(key):
                found = [(l, t) for l, t in self.morph.analyses(key[:-len(end)] + like)
                         if t[:1] == "v" and t[1:3] == person and t[3:5] == "pi"]
                return [(l, t[:4] + "s" + t[5:]) for l, t in found]
        return []

    def _what_it_can_be(self, w: Word) -> None:
        if self.lang == "grc":
            if w.key in ARTICLE:
                w.cng = set(ARTICLE[w.key])
                return
            if w.key in PERSONAL:
                _, case, num = PERSONAL[w.key]
                w.cng, w.known = {(case, num, g) for g in "mfn"}, True
                return
            w.known = w.known or bool(w.readings)
            for lemma, tag in w.readings:
                w.cng |= cng_of(tag)
                w.fin |= finite_of(tag)
                if tag[:1] == "n" and match_key(lemma) in EITHER_GENDER and tag[6:7] in "mf":
                    w.cng |= cng_of(tag[:6] + {"m": "f", "f": "m"}[tag[6:7]] + tag[7:])
            self._as_the_model_says(w)
            return
        w.known = w.pos != "X"
        if bare(w.form) in ("mecum", "tecum", "secum", "nobiscum", "uobiscum", "quocum", "quibuscum"):
            return
        for lemma, tag in w.readings:
            w.cng |= cng_of(tag, self._gender(lemma) if tag[:1] == "n" else "mfn")
            w.fin |= finite_of(tag)
        self._as_the_model_says(w)

    def _as_the_model_says(self, w: Word) -> None:
        """What the model read, for a name or a word the tables haven't got."""
        if w.readings and w.pos != "PROPN":
            return
        case, num = w.d.get("Case"), {"Sing": "s", "Plur": "p", "Dual": "d"}.get(w.d.get("Number", ""))
        if case and num:
            g = {"Masc": "m", "Fem": "f", "Neut": "n"}.get(w.d.get("Gender", ""), "mfn")
            w.cng |= {(case, num, x) for x in g}
        mood = {"Ind": "i", "Sub": "s", "Opt": "o", "Imp": "m"}.get(w.d.get("Mood", ""))
        if not w.readings and mood and num and w.d.get("Person") in ("1", "2", "3"):
            w.fin |= {(w.d["Person"], num, mood)}

    def _gender(self, lemma: str) -> str:
        """The genders a Latin noun can have (Whitaker's tables)."""
        k = match_key(lemma)
        if k not in self._genders:
            out = set()
            for (info,) in self.morph.db.execute("SELECT info FROM wh_entries WHERE pos='N' AND lemma=?", (lemma,)):
                out |= {"M": set("m"), "F": set("f"), "N": set("n"), "C": set("mf")}.get((info or " ")[:1], set("mfn"))
            self._genders[k] = "".join(sorted(out)) or "mfn"
        return self._genders[k]


def _mend(s: Sentence) -> None:
    """A subject that can't be one: with χρῶμαι, "I", τὸ βιβλίον is no subject."""
    for w in s.words:
        if w.dep.startswith("nsubj") and w.head is not None:
            v = s.words[w.head]
            if not v.fin or not v.is_finite or "Acc" not in w.cases or any(p == "3" for p, _, _ in v.fin):
                continue
            if w.lkey in PERSONAL or w.pos == "PRON":
                continue
            w.dep = "obj"
            w.feats = feats_string({**w.d, "Case": "Acc"})
            w.d = feats_dict(w.feats)


# ---------------------------------------------------------------- the rules: Greek

def check(s: Sentence) -> list[Finding]:
    """Everything the rules notice in a sentence, mistakes first."""
    found: list[Finding] = []
    for rule in RULES[s.lang]:
        for f in rule(s):
            same = [x for x in found if set(x.words) == set(f.words) or x.rule == f.rule and x.words and f.words and (
                set(x.words) <= set(f.words) or set(f.words) <= set(x.words))]
            if any(x.level == MISTAKE or f.level == CHECK for x in same):
                continue                # these words have been spoken of already
            found = [x for x in found if x not in same] + [f]
    found.sort(key=lambda f: (f.level != MISTAKE, min(f.words, default=0)))
    s.findings = found
    return found


def _is_article(w: Word) -> bool:
    return w.key in ARTICLE


def _later(s: Sentence, i: int, j: int) -> bool:
    """Does a word a little after j agree with the article i? (τοῦ τὴν πόλιν φυλάττοντος)"""
    return any(agree(s.words[i].cng, w.cng) and not _is_article(w) for w in s.words[j + 1:j + 7])


def _infinitive_ahead(s: Sentence, i: int) -> bool:
    """τὸ … λέγειν: an article with an infinitive further on."""
    return ("Nom", "s", "n") in s.words[i].cng and any(w.d.get("VerbForm") == "Inf" for w in s.words[i + 1:i + 10]) \
        or s.words[i].key in keys("τοῦ τῷ") and any(w.d.get("VerbForm") == "Inf" for w in s.words[i + 1:i + 10])


def articles(s: Sentence):
    """τοῖς μαθητάς: an article and the noun straight after it."""
    for i in range(len(s.words) - 1):
        a, n = s.words[i], s.words[i + 1]
        if not _is_article(a) or s.stop(i) or _is_article(n) or not n.cng:
            continue
        if a.key == match_key("οἱ") and i and len(marks(s.words[i - 1].form)) > 1:
            continue                                        # the pronoun, "to him": it's an enclitic
        pronoun = a.key == match_key("οἱ") and a.d.get("Case") == "Dat"
        describes = n.pos in ("ADJ", "DET") and "a" in n.kinds and n.dep in ("amod", "nmod") and n.head == i + 2  # ὁ καλὴ ἵππος
        if adjective(n) and not noun(n) and n.cng and not agree(a.cng, n.cng) and not _later(s, i, n.i) and not pronoun and \
                len(s.words) <= 10 and not _infinitive_ahead(s, i) and a.head is not None and not (
                i + 2 < len(s.words) and noun(s.words[i + 2])) and "Gen" not in n.cases:
            yield Finding("article", CHECK, (i, n.i),                       # τοὺς φίλοις
                          f"«{a.form}» doesn't agree with «{n.form}»: {disagreement(a, n)}.", "1020")
            continue
        if noun(n) and not describes and not agree(a.cng, n.cng, n.pos != "PROPN" and n.form[:1].islower()):
            # a genitive can stand between them, and so can what a participle takes
            between = "Gen" in n.cases and not n.dep.startswith(("nsubj", "obj")) and a.head != n.i
            sure = not _later(s, i, n.i) and not between and not _infinitive_ahead(s, i) and not pronoun
            if sure or pronoun or a.head == n.i and not _infinitive_ahead(s, i):
                yield Finding("article", MISTAKE if sure else CHECK, (i, n.i),
                              f"«{a.form}» doesn't agree with «{n.form}»: {disagreement(a, n)}.", "1020")
        elif adjective(n) and i + 2 < len(s.words) and not s.stop(i + 1):
            m = s.words[i + 2]
            if not noun(m) or not m.cng or noun(n) and not describes:
                continue
            if agree(a.cng, m.cng) and not agree(n.cng, a.cng & m.cng):             # (ἵππος can be a mare, but not ὁ ἵππος)
                if "Gen" in n.cases and (n.lkey in REFLEXIVE or n.lkey in PREDICATE_POSITION):
                    continue                                         # ὁ τούτου ἔρως, τὸν ἑαυτοῦ πατέρα
                two = case_number(n.cng) & case_number(m.cng)        # ἡ ἄδικος γυνή: adjectives with two endings
                genitive = "Gen" in n.cases                          # τὰ θνητῶν πράγματα
                yield Finding("adjective", CHECK if genitive or two and bare(n.form).endswith("οσ") else MISTAKE,
                              (n.i, m.i), f"«{n.form}» doesn't agree with «{m.form}»: "
                              f"{disagreement(n, m, a)}.", "1020")
            elif not agree(a.cng, m.cng) and not agree(a.cng, n.cng) and not _later(s, i, n.i):
                yield Finding("article", MISTAKE, (i, m.i),
                              f"«{a.form}» doesn't agree with «{m.form}»: {disagreement(a, m)}.", "1020")
            elif not agree(a.cng, m.cng) and not agree(n.cng, m.cng) and a.head == m.i and n.head == m.i and \
                    n.lkey not in PREDICATE_POSITION and not _later(s, i, m.i):              # τὸν καλὸν οἰκίαν
                yield Finding("adjective", CHECK, (a.i, n.i, m.i),
                              f"«{a.form} {n.form}» doesn't agree with «{m.form}»: {disagreement(n, m)}.", "1020")
        if n.kinds == {"t"} and not agree(a.cng, n.cng) and not _later(s, i, n.i) and not noun(n) and \
                n.cng and not pronoun and len(s.words) <= 10 and not _infinitive_ahead(s, i) and not (
                i + 2 < len(s.words) and noun(s.words[i + 2])) and not ("Gen" in n.cases and a.head != n.i):
            yield Finding("article", CHECK, (i, n.i),                       # τοῖς νοσοῦντες
                          f"«{a.form}» doesn't agree with «{n.form}»: {disagreement(a, n)}.", "1020")
    for w in s.words[:-2]:                                                  # οὗτος ἡ πόλις
        a, n = s.words[w.i + 1], s.words[w.i + 2]
        if w.lkey in DEMONSTRATIVE and _is_article(a) and noun(n) and agree(a.cng, n.cng) and not s.broken(w.i, n.i) and \
                case_number(w.cng) & case_number(phrase(s, n)) and not agree(w.cng, phrase(s, n)) and \
                {g for _, _, g in w.cng} != {"n"} and not bare(w.form).startswith(("ταυτα", "τουτο", "εκεινα", "ταδε")):
            yield Finding("adjective", CHECK, (w.i, n.i),
                          f"If «{w.form}» goes with «{n.form}», they don't agree: {disagreement(w, n)}.", "1020")


def adjectives(s: Sentence):
    """An adjective straight before or after its noun, with no article between."""
    for w in s.words:
        if w.dep not in ("amod", "det", "nummod", "nmod") or w.head is None or abs(w.head - w.i) != 1 or _is_article(w):
            continue
        n, short = s.words[w.head], len(s.words) <= 8
        if w.dep == "nmod" and not (short and adjective(w) and "Gen" not in w.cases):
            continue
        unsure = w.dep == "nmod" or w.kinds != {"a"} and w.kinds != {"m"}
        if unsure and not (short and adjective(w)) or not noun(n) or not w.cng or s.broken(w.i, n.i):
            continue
        both = case_number(w.cng) & case_number(n.cng)
        if unsure and (not both or any(c == "Nom" for c, _ in both) or n.form[:1].isupper()):
            continue                                        # only ᾠδὰς καλούς: ποταμὸς Κύδνος ὄνομα is fine
        if agree(w.cng, n.cng) or w.lkey in REFLEXIVE or w.lkey in PREDICATE_POSITION and \
                ("Gen" in w.cases or "Gen" in n.cases):
            continue                                        # εἰς τοῦτο ἀναιδείας
        if any(agree(w.cng, x.cng) for x in s.words if x.i not in (w.i, n.i) and not _is_article(x)):
            level = CHECK                                   # it may go with that one
        else:
            level = CHECK if unsure or both else MISTAKE
        yield Finding("adjective", level, (w.i, n.i),
                      f"«{w.form}» doesn't agree with «{n.form}»: {disagreement(w, n)}.", "1020")
    if len(s.words) > 8:
        return
    for w in s.words[1:]:                                   # βιβλία πολλούς: side by side, whatever the model made of it
        n = s.words[w.i - 1]
        if w.kinds != {"a"} or w.pos != "ADJ" or n.kinds != {"n"} or s.stop(n.i) or agree(w.cng, n.cng) or \
                w.head == n.i or w.lkey in REFLEXIVE or \
                not {x for x in case_number(w.cng) & case_number(n.cng) if x[0] not in ("Nom", "Voc")}:
            continue
        if any(agree(w.cng, x.cng) for x in s.words if x.i not in (w.i, n.i)) or w.i + 1 < len(s.words) and \
                _is_article(s.words[w.i + 1]):
            continue
        yield Finding("adjective", CHECK, (w.i, n.i),
                      f"If «{w.form}» describes «{n.form}», they don't agree: {disagreement(w, n)}.", "1020")


def prepositions(s: Sentence):
    """A preposition with a case it never takes."""
    lang = s.lang
    for w in s.words[:-1]:
        takes = CASES_OF[lang].get(w.lkey if lang == "grc" else bare(w.form))
        when = lang == "la" and bare(w.form) == "cum" and len(s.finite) == 1 and noun(s.words[w.i + 1]) and (
            w.i > 0 or len(s.words) <= 6 and {m for _, _, m in s.words[s.finite[0]].fin} == {"i"})
        if not takes or w.pos != "ADP" and not when or s.stop(w.i):     # cum amicos ambulat: "when" needs a verb more
            continue
        j = w.i + 1
        while lang == "grc" and j < len(s.words) - 1 and s.words[j].pos in ("PART", "CCONJ") and not s.stop(j):
            j += 1                                          # ἐν δὲ τῇ πόλει
        n = s.words[j]
        if not n.cng or w.head is None or n.form[:1].isupper() and not n.readings:
            continue
        when = when or lang == "la" and w.dep == "mark" and w.pos == "ADP" and n.kinds <= {"n", "a"} and len(s.words) <= 6
        own = w.dep == "case" and w.head > w.i or when      # (sine amicos: the model takes it for a conjunction)
        head = n if when else s.words[w.head]
        if lang == "la":
            if w.i and s.words[w.i - 1].end == w.start or n.pos == "CCONJ":
                continue                                    # mēcum
            if bare(w.form) in LATIN_ADVERBS and not (own and head.i == n.i and noun(n)) or \
                    w.i and bare(s.words[w.i - 1].form) in ("paulo", "multo", "aliquanto", "annos", "dies"):
                continue                                    # paulo post, multis ante annis
        if _is_article(n) and lang == "grc":
            cases, shown = n.cases, n
        elif own and head.i == n.i:
            cases, shown = n.cases, n
        elif own and 0 < head.i - w.i <= 3 and head.cng and not n.cases & takes:
            cases, shown = head.cases, head
        else:
            continue
        cases = cases - {"Voc"}
        if lang == "grc" and own and cases == {"Dat"} and len(s.words) <= 10:
            by = w.lkey == match_key("ὑπό") and head.head is not None and s.words[head.head].d.get("Voice") == "Pass"
            if by or w.lkey in DATIVE_IN_POETRY:
                why = "“By” someone, with a passive verb, is ὑπό with the genitive" if by else \
                    f"In prose «{w.form}» takes the {' or '.join(CASE_NAMES[c] for c in CASE_NAMES if c in takes - {'Dat'})}"
                yield Finding("preposition", CHECK, (w.i, head.i),
                              f"{why}; with the dative {'it’s “under”' if by else 'it’s poetic'}.", _section(w.lkey, lang))
                continue
        if lang == "la" and own and cases & takes and len(s.words) <= 8 and shown.pos == "NOUN":        # de belli
            mine = {x[0] for l, t in shown.readings if match_key(l) == shown.lkey and t[:1] == "n" for x in cng_of(t)}
            if mine and not mine & takes and shown.d.get("Case") not in {c[:3] for c in takes}:
                yield Finding("preposition", CHECK, (w.i, shown.i),
                              f"«{w.form}» takes the {' or '.join(CASE_NAMES[c] for c in CASE_NAMES if c in takes)}, but "
                              f"«{shown.form}» looks like the {CASE_NAMES[shown.d['Case']]} of {shown.lemma}."
                              if shown.d.get("Case") in CASE_NAMES else
                              f"«{w.form}» takes the {' or '.join(CASE_NAMES[c] for c in CASE_NAMES if c in takes)}: check "
                              f"«{shown.form}».", "220")
                continue
        if not cases or cases & takes or shown.pos == "NUM":
            continue
        after = s.words[head.i + 1:head.i + 4] if cases == {"Gen"} and not s.stop(head.i) else []
        if any(x.cases & takes and not _is_article(x) and x.pos not in ("ADP", "VERB", "AUX") for x in after):
            continue                                        # ἐν Ἀθηναίων πόλει: the genitive hangs on what follows
        name = f"«{w.form}»"
        house = cases == {"Gen"} and w.lkey in keys("ἐν εἰς") and head.form[:1].isupper()       # ἐν Ἅιδου
        level = CHECK if house or not own or cases == {"Gen"} and after and after[0].pos not in ("VERB", "AUX") else MISTAKE
        want = " or ".join(CASE_NAMES[c] for c in CASE_NAMES if c in takes)
        what = shown if not _is_article(shown) or not own else head
        told = form_names(what) if what.cng and not (what.cases & takes) else form_names(shown)
        if lang == "la" and bare(w.form) == "cum" and any(k > w.i for k in s.finite) and not s.broken(w.i, max(s.finite)):
            level = CHECK
        yield Finding("preposition", level, (w.i, what.i),
                      f"{name} takes the {want}, but «{what.form}» is {told}.", _section(w.lkey, lang))


DATIVE_IN_POETRY = keys("μετά ἀνά ἀμφί")

LATIN_ADVERBS = {"post", "ante", "contra", "supra", "infra", "circa", "circum", "extra", "intra", "iuxta", "prope", "propter",
                 "ultra", "citra", "super", "subter", "coram", "aduersum", "aduersus", "secundum", "praeter"}


def _section(prep: str, lang: str) -> str:
    """The grammar's section on a preposition."""
    if lang == "la":
        return "220"
    from grammar_rules import PREPOSITIONS
    return next((n for p, n, _ in PREPOSITIONS if match_key(p) == prep), "1675")


def subjects(s: Sentence):
    """ἡμεῖς τιμῶσιν, οἱ παῖδες τρέχει: a verb that doesn't agree with its subject."""
    lang = s.lang
    for w in s.words:
        if not w.dep.startswith("nsubj") or w.head is None:
            continue
        v = s.words[w.head]
        if not v.is_finite:
            cop = [k for k in s.kids.get(v.i, []) if s.words[k].dep.startswith(("cop", "aux")) and s.words[k].is_finite]
            if not cop:
                continue
            v = s.words[cop[0]]
        near = not s.broken(w.i, v.i)
        joined = any(s.words[k].dep == "conj" for k in s.kids.get(w.i, [])) or w.dep == "conj" or \
            any(x.key in AND for x in s.words[max(0, w.i - 2):w.i + 3] if x.i != w.i)
        between = s.words[min(w.i, v.i) + 1:max(w.i, v.i)]
        if any(x.pos == "SCONJ" or x.lkey in RELATIVES or x.key == match_key("μή") for x in between):
            near = False                                    # they're in different clauses
        who = _person(w, lang)
        rest = [x for x in s.words if x.i != w.i and noun(x) and "Nom" in x.cases and not any(
            s.words[k].dep == "case" for k in s.kids.get(x.i, []))]
        if who:
            either = "Acc" in w.cases                       # nōs, vōs
            if near and not joined and not any(f[:2] == who for f in v.fin) and v.form[-1:] not in APOSTROPHES \
                    and not (either and rest):
                yield Finding("person", CHECK if either else MISTAKE, (w.i, v.i),
                              f"«{v.form}» doesn't go with «{w.form}»: «{w.form}» needs the {PERSON_NAMES[who[0]]} "
                              f"{NUMBER_NAMES[who[1]]}, but «{v.form}» is {verb_names(v.fin)}.",
                              "949" if lang == "grc" else "316")
            continue
        mine, loose = phrase(s, w), False
        if lang == "la" and w.pos == "NOUN":                # senex: the noun, not the adjective's neuter
            mine = {x for l, t in w.readings if t[:1] == "n" and match_key(l) == w.lkey for x in cng_of(t)} & mine or mine
        nom = {(n, g) for c, n, g in mine if c == "Nom"}
        if lang == "la" and len(s.words) <= 8 and len(s.finite) == 1 and w.d.get("Case") in ("Nom", "Voc") and nom and \
                not any(x.pos == "ADP" for x in s.words[max(0, w.i - 1):w.i]):
            left = {x for x in mine if x[0] not in ("Abl", "Gen")}      # puella rosas amant, libri in mensa est
            loose, mine = left != mine, left
        if lang == "la" and len(s.words) <= 8 and v.lkey in INTRANSITIVE and nom:       # milites fortiter pugnat
            left = {x for x in mine if x[0] != "Acc"}
            loose, mine = loose or left != mine, left
        article = lang == "grc" and w.i and _is_article(s.words[w.i - 1])
        if any(x.lkey in EACH for x in s.words) or not nom or not (noun(w) or article and adjective(w)) or not near or joined or \
                not (lang == "la" or article) or \
                {c for c, _, _ in mine} - {"Nom", "Voc"} - ({"Acc"} if {g for _, g in nom} == {"n"} else set()):
            continue
        if lang == "la" and (rest and any(f[1] == "p" for f in v.fin) or w.i > v.i and len(s.finite) > 1):
            continue                                        # a list (tempus pericula egestas), or another clause
        numbers, verb = {n for n, _ in nom}, {f[1] for f in v.fin if f[0] == "3"}
        if not verb:                                        # ὁ παῖς τρέχω
            if not w.form[:1].isupper() and w.i < v.i and len(s.finite) == 1 and not any(
                    _person(x, lang) or bare(x.form) in ("nos", "uos") for x in s.words):       # nos amici sumus
                yield Finding("person", CHECK, (w.i, v.i),
                              f"«{v.form}» is {verb_names(v.fin)}, but «{w.form}» looks like its subject, which needs the 3rd "
                              "person.", "949" if lang == "grc" else "316")
            continue
        if "d" in numbers | verb or numbers & verb:
            if lang == "grc" and {g for _, g in nom} == {"n"} and numbers == {"p"} and verb == {"p"}:
                yield Finding("neuter plural", CHECK, (w.i, v.i),
                              f"A neuter plural subject usually has its verb in the singular: «{w.form}» with a "
                              f"3rd person singular, not «{v.form}».", "958")
            continue
        if loose and len(s.words) > 6 and w.i > v.i:
            continue
        if {g for _, g in nom} == {"n"} and (numbers == {"p"} and lang == "grc" or w.i > v.i or len(s.words) > 8):
            continue                                        # it can be the object: καλοῦσι τὸ ὄνομα
        # ὁ παῖς ἦλθον: the form can also be “I came”
        group = loose or verb == {"p"} and w.lkey in COLLECTIVE or any(f[0] != "3" and f[1] in numbers for f in v.fin)
        yield Finding("verb number", CHECK if group else MISTAKE, (w.i, v.i),
                      f"«{v.form}» doesn't agree with its subject «{w.form}»: the subject is "
                      f"{NUMBER_NAMES[next(iter(numbers))]}, the verb {NUMBER_NAMES[next(iter(verb))]}.",
                      "949" if lang == "grc" else "316")


INTRANSITIVE = {"pugno", "curro", "ambulo", "rideo", "fleo", "cado", "habito", "maneo", "sedeo", "iaceo", "dormio", "ludo",
                "uiuo", "sto", "laboro", "uenio", "eo", "redeo", "proficiscor", "peruenio", "aduenio", "fugio", "sum",
                "nauigo", "clamo", "nascor", "quiesco", "taceo", "gaudeo", "doleo", "surgo", "erro", "pecco", "morior", "discedo", "ualeo", "floreo", "ardeo", "luceo"}
AND = keys("καί τε ἤ et que ac atque aut uel")
EACH = keys("ἕκαστος ἑκάτερος ἀλλήλων quisque uterque alius")
COLLECTIVE = keys("πλῆθος στρατιά στρατός δῆμος ὄχλος βουλή πόλις ἕκαστος οὐδείς στράτευμα μέρος γένος "
                  "multitudo pars turba uulgus populus plebs iuuentus nobilitas numerus equitatus gens exercitus "
                  "quisque uterque nemo copia manus classis legio ciuitas")


def _person(w: Word, lang: str) -> tuple[str, str] | None:
    """('1', 's') for a personal pronoun in the nominative."""
    if lang == "grc":
        p = PERSONAL.get(w.key)
        return WHO[p[0]] if p and p[1] == "Nom" else None
    return {"ego": ("1", "s"), "tu": ("2", "s")}.get(bare(w.form)) or (
        {"nos": ("1", "p"), "uos": ("2", "p")}.get(bare(w.form)) if w.d.get("Case") == "Nom" else None)


def persons(s: Sentence):
    """Ego librum legis: "I", and no verb for it, however the model read the rest. Puellae
    rosam amat: a plural that could be the subject, and a singular verb."""
    if len(s.words) > 8 or any(x.key in AND for x in s.words) or not any(x.fin for x in s.words):
        return
    for w in s.words:
        who = _person(w, s.lang)
        if not who or w.cases != {"Nom"} and w.cases != {"Nom", "Voc"}:
            continue
        if not any(f[:2] == who for x in s.words for f in x.fin):
            yield Finding("person", CHECK, (w.i, *s.finite[:1]),
                          f"«{w.form}» needs a verb in the {PERSON_NAMES[who[0]]} {NUMBER_NAMES[who[1]]}, and I see none.",
                          "949" if s.lang == "grc" else "316")
        return
    if s.lang != "la" or len(s.finite) != 1 or len(s.words) > 6:
        return
    w, v = s.words[0], s.words[s.finite[0]]
    if v.i == 0 or not noun(w) or w.pos == "PROPN" or "Nom" not in w.cases or {g for _, _, g in w.cng} == {"n"} or \
            {f[:2] for f in v.fin} != {("3", "s")} or v.lkey in GIVING or v.lkey in LATIN_DATIVE or w.dep.startswith("nsubj"):
        return
    if any("Nom" in x.cases and (noun(x) or x.pos in ("PRON", "DET", "ADJ", "PROPN", "NUM")) for x in s.words[1:]):
        return
    if {n for c, n, _ in w.cng if c == "Nom"} == {"p"}:
        yield Finding("verb number", CHECK, (w.i, v.i),
                      f"«{v.form}» is singular. If «{w.form}» is its subject (it can be nominative plural), the verb should "
                      "be plural.", "316")


GIVING = {"do", "dono", "mitto", "dico", "scribo", "narro", "ostendo", "monstro", "reddo", "trado", "porto", "offero", "fero",
          "lego", "respondeo", "emo", "paro", "facio", "sum", "adsum", "desum"}


def predicates(s: Sentence):
    """σοφή ἐστιν ὁ Σωκράτης, pueri bonus sunt: a predicate adjective and its subject."""
    for w in s.words:
        if not w.dep.startswith("cop") or not w.is_finite or w.head is None:
            continue
        p = s.words[w.head]
        if adjective(p) and p.pos == "ADJ" and len(s.words) <= 6 and p.cases and not p.cases & {"Nom", "Gen"} and \
                p.lkey not in PREDICATE_POSITION and not any(x.d.get("VerbForm") == "Inf" for x in s.words) and \
                not any(s.words[k].dep in ("case", "mark") for k in s.kids.get(p.i, [])):       # equus magnam est
            subj = next((s.words[k] for k in s.kids.get(p.i, []) if s.words[k].dep.startswith("nsubj")), None)
            if subj is not None and noun(subj) and "Nom" in subj.cases and not s.broken(p.i, subj.i):
                yield Finding("predicate", CHECK, (p.i, subj.i),
                              f"What's said of the subject with «{w.form}» is in the nominative, like «{subj.form}», but "
                              f"«{p.form}» is {form_names(p)}.", "910" if s.lang == "grc" else "284")
            continue
        if not adjective(p) and not noun(p) or p.pos not in ("ADJ", "VERB", "NOUN") or "Nom" not in p.cases or \
                p.lkey in PREDICATE_POSITION or p.lkey in RELATIVES:
            continue
        who = next((x for x in s.words if bare(x.form) in PLURAL_PEOPLE | SINGULAR_PEOPLE and "Nom" in x.cases), None)
        if who and len(s.words) <= 6 and not s.broken(p.i, who.i) and p.lkey not in COLLECTIVE:          # vos estis amicus
            want = "p" if bare(who.form) in PLURAL_PEOPLE else "s"
            if {n for c, n, _ in p.cng if c == "Nom"} and want not in {n for c, n, _ in p.cng if c == "Nom"}:
                yield Finding("predicate", CHECK, (who.i, p.i),
                              f"«{who.form}» is {NUMBER_NAMES[want]}, but «{p.form}» isn't.", "1020" if s.lang == "grc" else "286")
                continue
        if not adjective(p) or p.pos not in ("ADJ", "VERB"):
            continue
        subj = [s.words[k] for k in s.kids.get(p.i, []) if s.words[k].dep.startswith("nsubj")]
        subj = next((x for x in subj if noun(x)), next(iter(subj), None))       # tu es bona puer
        if subj is None and len(s.words) <= 6:              # the only noun there is
            nouns = [x for x in s.words if noun(x) and x.i != p.i]
            subj = nouns[0] if len(nouns) == 1 else None
        if subj is None or not noun(subj) or s.broken(p.i, subj.i) or "Nom" not in {c for c, _, _ in phrase(s, subj)} \
                or subj.d.get("Case", "Nom") not in ("Nom", "Voc"):
            continue
        if any(s.words[k].dep in ("conj", "case") for k in s.kids.get(subj.i, []) + s.kids.get(p.i, [])):
            continue
        a, b = {x for x in p.cng if x[0] == "Nom"}, {x for x in phrase(s, subj) if x[0] == "Nom"}
        if agree(a, b):
            continue
        neuter = any(x[1] == "s" and x[2] == "n" for x in a)         # καλὸν ἡ ἀλήθεια, "a fine thing"
        more = " (A neuter singular can also mean “a … thing”.)" if neuter else ""
        yield Finding("predicate", CHECK if neuter or s.lang == "grc" and {x[2] for x in b} == {"n"} else MISTAKE,
                      (p.i, subj.i),
                      f"«{p.form}» describes «{subj.form}» but doesn't agree with it: {_nominatives(p, subj, a, b)}.{more}",
                      "1020" if s.lang == "grc" else "286")


PLURAL_PEOPLE = {bare(w) for w in "ἡμεῖς ὑμεῖς nos uos".split()}
SINGULAR_PEOPLE = {bare(w) for w in "ἐγώ σύ ego tu".split()}


def _nominatives(p: Word, q: Word, a: set, b: set) -> str:
    def say(x):
        return " or ".join(dict.fromkeys(f"{GENDER_NAMES[g]} {NUMBER_NAMES[n]}" for _, n, g in sorted(x, key=lambda y: (
            y[1] != "s", "mfn".index(y[2]))) if n != "d"))
    return f"«{p.form}» is {say(a)}, but «{q.form}» is {say(b)}"


def moods(s: Sentence):
    """ἐάν and ὅταν with an indicative, ἵνα with one, εἰ with a subjunctive."""
    for w in s.words:
        k = match_key(w.form)
        if k in WITH_SUBJUNCTIVE or k in PURPOSE:
            v = _verb_after(s, w.i)
            if v is None or any(m in "so" for _, _, m in v.fin) or k in PURPOSE and v.d.get("Tense") != "Pres":
                continue
            if any(x.d.get("Mood") == "Sub" or any(m == "s" for _, _, m in x.fin) for x in s.words[w.i:v.i]):
                continue
            if k in PURPOSE:
                yield Finding("mood", CHECK, (w.i, v.i),
                              f"«{w.form}», “so that”, takes the subjunctive (or the optative after a past tense), but "
                              f"«{v.form}» is indicative. (With the indicative it means “where”.)", "2196")
            else:
                sure = not s.broken(w.i, v.i) and bare(k) != "ην"           # (ἢν may be meant for ἣν)
                yield Finding("mood", MISTAKE if sure else CHECK, (w.i, v.i),
                              f"«{w.form}» takes the subjunctive, but «{v.form}» is {_mood_names(v)}.",
                              "2323" if bare(k) in ("εαν", "ην") else "2401")
        elif k == match_key("εἰ") and not w.dep.startswith("advmod"):
            v = _verb_after(s, w.i)
            if v is None or {m for _, _, m in v.fin} != {"s"} or s.broken(w.i, v.i):
                continue
            if any(bare(x.form) in ("αν", "κε", "κεν", "κ") for x in s.words[w.i:v.i]):
                continue
            yield Finding("mood", CHECK, (w.i, v.i),
                          f"«{w.form}» takes the indicative or the optative; with the subjunctive «{v.form}» Attic has "
                          "ἐάν.", "2323")


def _mood_names(v: Word) -> str:
    names = {"i": "indicative", "s": "subjunctive", "o": "optative", "m": "imperative"}
    return " or ".join(dict.fromkeys(names[m] for m in "isom" if any(f[2] == m for f in v.fin)))


def _verb_after(s: Sentence, i: int) -> Word | None:
    """The next finite verb after word i in its part of the sentence."""
    for w in s.words[i + 1:]:
        if re.search(r"[·:;]", "".join(s.gap[i:w.i])):
            return None
        if w.is_finite:
            return w
    return None


def infinitives(s: Sentence):
    """βούλομαι γράφω, volo lego: two verbs where the second should be an infinitive."""
    need = NEEDS_INFINITIVE if s.lang == "grc" else LATIN_NEEDS_INFINITIVE
    if any(w.d.get("VerbForm") == "Inf" for w in s.words):
        return
    if any(x.lkey in RELATIVES or bare(x.form) in NOT_A_CLAUSE_ALONE for x in s.words):
        return
    joining = ("SCONJ", "CCONJ")
    for w in s.words:
        if w.lkey not in need or w.i not in s.finite:
            continue
        for j in s.finite:
            v = s.words[j]
            if j == w.i or s.broken(w.i, j) or v.lkey in need or v.d.get("Mood", "Ind") != "Ind" or \
                    not any(m == "i" for _, _, m in v.fin):
                continue
            a, b = sorted((w.i, j))
            if any(x.pos in joining or x.key in WITH_SUBJUNCTIVE or x.lkey == match_key("τίς")
                   for x in s.words[max(0, a - 1):b]):
                continue
            if w.fin and v.fin and not {f[:2] for f in w.fin} & {f[:2] for f in v.fin} and w.lkey not in IMPERSONAL:
                continue
            yield Finding("infinitive", CHECK, (w.i, j),
                          f"«{w.form}» usually has an infinitive, and «{v.form}» is {verb_names(v.fin)}.",
                          ("1985" if w.lkey in IMPERSONAL else "1991") if s.lang == "grc" else "456")
            break


THINKING = keys("νομίζω οἴομαι οἶμαι ἡγέομαι φημί puto credo arbitror existimo dico scio nego iudico")


def infinitive_subjects(s: Sentence):
    """νομίζω ὁ Σωκράτης σοφὸν εἶναι, puto Socrates sapiens esse: the subject of an infinitive."""
    if len(s.finite) != 1 or len(s.words) > 8 or not any(x.d.get("VerbForm") == "Inf" for x in s.words):
        return
    v = s.words[s.finite[0]]
    if v.lkey not in THINKING or any(f[0] == "3" for f in v.fin) or v.d.get("Voice") not in ("Act", "Mid", None) and \
            s.lang == "grc":
        return
    for w in s.words:
        if noun(w) and w.dep.startswith("nsubj") and {c for c, _, _ in phrase(s, w)} - {"Voc"} == {"Nom"} or \
                w.pos == "PROPN" and w.dep.startswith("nsubj") and w.d.get("Case") == "Nom":
            yield Finding("infinitive", CHECK, (v.i, w.i),
                          f"After «{v.form}», the subject of an infinitive is in the accusative, but «{w.form}» is nominative.",
                          "1972" if s.lang == "grc" else "459")
            return


RELATIVES = keys("ὅς ὅστις ὅσος οἷος ὁπόσος ὁποῖος ὁπότερος ὅσπερ qui quicumque quisquis quis quid")
NOT_A_CLAUSE_ALONE = {bare(w) for w in "ὡς ὅπως ὅπου ὅποι ὅπῃ ἄν ὅτι ὥσπερ ὅτε ut quam ubi quo cum si".split()}
IMPERSONAL = keys("ἔξεστι ἔξεστιν δεῖ χρή licet oportet")


def objects(s: Sentence):
    """χρῶμαι τὸ βιβλίον, amicum nocet: a verb that has its object in another case."""
    lang = s.lang
    tables = ((DATIVE_VERBS, "Dat", "1460"), (GENITIVE_VERBS, "Gen", "1341")) if lang == "grc" else \
        ((LATIN_DATIVE, "Dat", "367"), (LATIN_ABLATIVE, "Abl", "410"))
    for w in s.words:
        if w.head is None:
            continue
        v = s.words[w.head]
        if lang == "la" and len(s.words) <= 6 and len(s.finite) == 1 and w.kinds <= {"n", "a"} and \
                w.d.get("Case") == "Acc" and w.dep in ("nsubj", "appos", "nmod", "conj", "xcomp"):
            v = s.words[s.finite[0]]                        # servi dominum parent
        elif w.dep not in ("obj", "iobj", "obl"):
            continue
        if v.pos not in ("VERB", "AUX") or "Acc" not in w.cases or w.d.get("Case") != "Acc":
            continue
        if lang == "grc" and not (w.i and _is_article(s.words[w.i - 1])) or lang == "la" and "n" not in w.kinds:
            continue                                # τοῦτο, τἆλλα and the like can be accusative with any verb
        if any(s.words[k].dep in ("case", "mark") for k in s.kids.get(w.i, [])):
            continue
        for verbs, case, ref in tables:
            obeys = case == "Dat" and lang == "grc" and v.lkey == match_key("πείθω") and v.d.get("Voice") in ("Mid", "Pass")
            if v.lkey not in verbs and not obeys or case in w.cases:
                continue
            if v.lkey == "impero" and w.lkey not in PEOPLE:
                continue                                # obsides imperat: what's demanded is accusative
            if lang == "grc" and case == "Gen" and v.lkey == match_key("ἄρχω") and v.d.get("Voice") not in ("Act", None):
                continue
            if v.d.get("VerbForm") == "Inf" or lang == "la" and any(x.d.get("VerbForm") == "Inf" for x in s.words):
                continue                            # it can be the infinitive's subject
            named = "πείθομαι" if obeys else v.lemma
            yield Finding("object", CHECK, (v.i, w.i),
                          f"«{v.form}» ({named}) usually has its object in the {CASE_NAMES[case]}, but "
                          f"«{w.form}» is {CASE_NAMES['Acc']}.", ref)


def plain_objects(s: Sentence):
    """τοῖς μαθηταῖς παιδεύει, puella rosa amat: an object that isn't accusative, with a verb
    that wants one that is."""
    lang = s.lang
    verbs = GREEK_TRANSITIVE if lang == "grc" else LATIN_TRANSITIVE
    for w in s.words:
        if not noun(w):
            continue
        v = s.words[w.head] if w.dep == "obj" and w.head is not None else None
        if v is None and lang == "la" and len(s.words) <= 6 and w.cases == {"Gen"}:     # puellae rosarum amant
            v = next((s.words[k] for k in (w.i + 1, w.i - 1) if 0 <= k < len(s.words) and k in s.finite), None)
        if v is None and lang == "la" and len(s.words) <= 7 and len(s.finite) == 1 and w.lkey in PEOPLE and \
                w.cases <= {"Dat", "Abl"} and s.words[s.finite[0]].lkey not in GIVING:              # dux militibus ducit
            v = s.words[s.finite[0]]
        if v is None:
            continue
        if v.lkey not in verbs or not v.is_finite or v.d.get("Voice") not in ("Act", None) or s.broken(w.i, v.i):
            continue
        can = {c for c, _, _ in phrase(s, w)} - {"Voc", "Loc"}
        if not can or "Acc" in can or any("Acc" in {c for c, _, _ in phrase(s, x)} and (noun(x) or x.pos in (
                "PRON", "DET", "PROPN", "ADJ")) and not _is_article(x) and not any(
                s.words[k].dep == "case" for k in s.kids.get(x.i, [])) for x in s.words) or len(s.finite) > 1:
            continue
        if any(s.words[k].dep in ("case", "mark", "conj") for k in s.kids.get(w.i, [])):
            continue
        yield Finding("object", CHECK, (v.i, w.i),
                      f"«{v.form}» ({v.lemma}) usually has its object in the accusative, but «{w.form}» is {form_names(w)}.",
                      "1553" if lang == "grc" else "387")


GREEK_TRANSITIVE = keys("βλέπω ὁράω φιλέω παιδεύω λύω γράφω τιμάω νικάω ποιέω ἔχω φέρω ἄγω εὑρίσκω διώκω κωλύω πέμπω "
                        "γιγνώσκω διδάσκω ζητέω σῴζω σώζω βλάπτω ἀδικέω κτείνω ἀποκτείνω τύπτω στέργω μισέω ἐπαινέω ψέγω "
                        "φυλάσσω φυλάττω κόπτω θύω λείπω οἰκέω ἀγαπάω")
LATIN_TRANSITIVE = {"amo", "uideo", "habeo", "lego", "laudo", "capio", "duco", "mitto", "uinco", "timeo", "uoco", "porto",
                    "specto", "seruo", "interficio", "neco", "defendo", "gero", "scribo", "audio", "occido", "oppugno",
                    "culpo", "castigo", "doceo", "inuenio", "relinquo", "rapio", "teneo", "diligo", "conspicio"}


PEOPLE = {"miles", "puer", "puella", "amicus", "inimicus", "hostis", "dominus", "domina", "seruus", "rex", "regina", "pater",
          "mater", "filius", "filia", "frater", "soror", "uir", "femina", "mulier", "homo", "ciuis", "dux", "magister",
          "discipulus", "agricola", "nauta", "poeta", "consul", "deus", "dea", "equus", "canis", "maritus", "uxor"}


def two_subjects(s: Sentence):
    """ἡ μήτηρ ὁ υἱὸς φιλεῖ: two nominatives and one verb."""
    if len(s.finite) != 1:
        return
    v = s.words[s.finite[0]]
    if v.lkey in COPULA or v.lkey in ("sum", "fio", "maneo", "euado", "existo", "nascor", "uideor") or v.d.get("Voice") in ("Pass", "MidPass") or v.lkey in NEEDS_INFINITIVE:
        return
    nouns = []
    for w in s.words:
        sure = s.lang == "la" and w.dep.startswith("nsubj") and w.head == v.i and "Nom" in w.cases and len(s.words) <= 8 \
            and w.d.get("Case") != "Acc"
        if not noun(w) or not w.cng or not sure and not {c for c, _, _ in phrase(s, w)} <= {"Nom", "Voc"}:
            continue
        if s.lang == "grc" and not (w.i and _is_article(s.words[w.i - 1]) and "Nom" in s.words[w.i - 1].cases):
            continue
        nouns.append(w)
    for a, b in zip(nouns, nouns[1:]):
        between = s.words[a.i + 1:b.i]
        if b.i + 1 < len(s.words) and s.words[b.i + 1].key in AND:
            continue                                        # senatus populusque
        if s.broken(a.i, b.i) or any(x.pos in ("CCONJ", "PART", "SCONJ", "PUNCT") or x.d.get("VerbForm") == "Part"
                                     or x.lkey in RELATIVES or bare(x.form) in ("ωσ", "ωσπερ", "η", "ut", "quam")
                                     for x in between):
            continue
        if "PROPN" in (a.pos, b.pos) or any(x.form[:1].isupper() and x.i for x in (a, b)) or \
                "appos" in (a.dep, b.dep):
            continue                                        # Σωκράτης ὁ φιλόσοφος, Cicero consul
        same = agree({x for x in a.cng if x[0] == "Nom"}, {x for x in b.cng if x[0] == "Nom"})
        both = a.dep.startswith("nsubj") and b.dep.startswith("nsubj") and a.head == b.head
        if same and b.i - a.i <= (2 if s.lang == "grc" else 1) and not both:
            continue                                        # one in apposition to the other
        yield Finding("two subjects", CHECK, (a.i, b.i),
                      f"«{a.form}» and «{b.form}» are both nominative. If one of them is the object of «{v.form}», it "
                      "needs another case, usually the accusative.", "1553" if s.lang == "grc" else "387")
        return


def relatives(s: Sentence):
    """ὁ ποιητὴς ἣν φιλῶ: a relative and the noun just before it."""
    for i in range(1, len(s.words) - 1):
        r, n = s.words[i], s.words[i - 1]
        if s.lang == "grc":
            if r.lkey != match_key("ὅς") or r.key in ARTICLE or "p" not in r.kinds or not noun(n) or \
                    bare(s.words[i + 1].form) == "τι":
                continue
        elif r.lkey != "qui" or r.pos not in ("PRON", "DET") or "n" not in n.kinds or \
                n.kinds != {"n"} and (len(s.words) > 8 or not n.dep.startswith("nsubj")) or bare(r.form) == "quid" or \
                n.pos == "PROPN" or n.form[:1].isupper() and n.i:                        # Murena, qui
            continue
        mine = {(x, g) for _, x, g in r.cng}
        theirs = {(x, g) for c, x, g in phrase(s, n) if c != "Voc"}
        if not mine or not theirs or mine & theirs or any(x == "d" for x, _ in mine | theirs):
            continue
        near = s.words[max(0, i - 6):i - 1]
        if any(mine & {(x, g) for _, x, g in w.cng} and not _is_article(w) for w in near) or s.stop(i - 1) and s.lang == "grc":
            continue
        v = _verb_after(s, i)
        if v is None:
            continue
        say = lambda x: " or ".join(dict.fromkeys(f"{GENDER_NAMES[g]} {NUMBER_NAMES[u]}" for u, g in sorted(  # noqa: E731
            x, key=lambda y: (y[0] != "s", "mfn".index(y[1])))))
        yield Finding("relative", CHECK, (i, n.i),
                      f"«{r.form}» is {say(mine)}. If it refers to «{n.form}», which is {say(theirs)}, it should have "
                      "the same gender and number.", "2501" if s.lang == "grc" else "305")


def positions(s: Sentence):
    """ὁ ἀνὴρ ἀγαθός with another verb, οὗτος ἀνήρ without an article."""
    for i in range(1, len(s.words)):
        w = s.words[i]
        if i >= 2 and adjective(w) and w.dep in ("amod", "nmod", "xcomp") and _is_article(s.words[i - 2]) and \
                (w.head == i - 1 or w.dep == "xcomp"):
            art, n = s.words[i - 2], s.words[i - 1]
            if "n" in n.kinds and agree(w.cng, n.cng) and agree(art.cng, n.cng) and not s.broken(i - 2, i) \
                    and w.lkey not in PREDICATE_POSITION and w.d.get("Degree") != "Sup":
                v = next((s.words[k] for k in s.finite), None)
                if v is None or v.lkey in COPULA or any(x.lkey == match_key("εἰμί") for x in s.words) or \
                        any(bare(x.form) in ("εχω", "εχει", "εχων") or x.lkey == match_key("ἔχω") for x in s.words):
                    continue
                yield Finding("position", CHECK, (i - 2, n.i, i),
                              f"After «{art.form} {n.form}», «{w.form}» without an article of its own is a predicate "
                              f"(“the … is/being …”). To describe the noun it goes between them, or has an article too.", "1154")
        if w.lkey in DEMONSTRATIVE and w.i + 1 < len(s.words) and not s.stop(i):
            n = s.words[i + 1]
            if n.kinds == {"n"} and agree(w.cng, n.cng) and n.form[:1].islower() and w.dep == "det" and w.head == n.i \
                    and not _is_article(s.words[i - 1]) and not any(x.lkey == match_key("εἰμί") for x in s.words):
                yield Finding("demonstrative", CHECK, (i, n.i),
                              f"«{w.form}» with a noun usually has the article as well, before «{n.form}».", "1176")
    if s.words and s.words[0].lkey in DEMONSTRATIVE and len(s.words) > 1 and not s.stop(0):
        w, n = s.words[0], s.words[1]
        if n.kinds == {"n"} and agree(w.cng, n.cng) and n.form[:1].islower() and w.dep == "det" and w.head == 1 and \
                not any(x.lkey == match_key("εἰμί") for x in s.words):
            yield Finding("demonstrative", CHECK, (0, 1),
                          f"«{w.form}» with a noun usually has the article as well, before «{n.form}».", "1176")


def negatives(s: Sentence):
    """μὴ βλέπω: μή with a plain statement."""
    if "?" in s.text or ";" in s.text or ";" in s.text:
        return
    for w in s.words:
        if w.key != match_key("μή") or w.i + 1 >= len(s.words) or s.stop(w.i):
            continue
        v = s.words[w.i + 1]
        if not v.is_finite or not {m for _, _, m in v.fin} <= {"i", "s"} or v.d.get("Mood") != "Ind" or \
                v.d.get("Tense") not in ("Pres", "Past") or v.d.get("Aspect") == "Perf":
            continue
        if any(x.pos == "SCONJ" or x.is_finite or x.lkey in RELATIVES or
               bare(x.form) in ("ει", "ειθε", "οπωσ", "ινα", "ωστε", "αν", "ου") for x in s.words[:w.i]):
            continue
        yield Finding("negative", CHECK, (w.i, v.i),
                      f"A statement has οὐ, not «{w.form}»: «{v.form}» is indicative.", "2688")


def sounds(s: Sentence):
    """οὐ before a vowel, ἐκ before a vowel, ἐπ’ before a rough breathing."""
    for i in range(len(s.words) - 1):
        w, n = s.words[i], s.words[i + 1]
        if s.gap[i].strip():
            continue
        d = unicodedata.normalize("NFD", n.form.lower())
        first = d[0]
        lead = d[:next((k for k, ch in enumerate(d) if k and not unicodedata.combining(ch) and ch not in "ιυ"), len(d))]
        vowel = first in "αεηιουω"
        rough = vowel and ROUGH in lead
        if vowel and not rough and SMOOTH not in lead:
            continue                                        # no breathing written: can't tell
        b = letters(w.form.lower())
        if b in ("οὐ", "οὐκ", "οὐχ"):
            want = "οὐ" if not vowel else "οὐχ" if rough else "οὐκ"
            if b != want:
                yield Finding("sound", MISTAKE, (i, i + 1),
                              f"Before «{n.form}» it's {want}, not «{w.form}»: οὐ before a consonant, οὐκ before a "
                              "smooth breathing, οὐχ before a rough one.", "137")
        elif b in ("ἐκ", "ἐξ") and (b == "ἐξ") != vowel:
            yield Finding("sound", MISTAKE, (i, i + 1),
                          f"Before «{n.form}» it's {'ἐξ' if vowel else 'ἐκ'}, not «{w.form}»: ἐκ before a consonant, ἐξ "
                          "before a vowel.", "136")
        elif w.form[-1:] in APOSTROPHES and w.pos == "ADP" and vowel:
            end = b.rstrip(APOSTROPHES)[-1:]
            if rough and end in "πτκ" or not rough and end in "φθχ" and bare(b)[:-1] + end != "αμφ":
                other = {"π": "φ", "τ": "θ", "κ": "χ", "φ": "π", "θ": "τ", "χ": "κ"}[end]
                yield Finding("sound", MISTAKE, (i, i + 1),
                              f"Before «{n.form}» it's {b.rstrip(APOSTROPHES)[:-1] + other}’, not «{w.form}»: π, τ and κ "
                              "become φ, θ and χ before a rough breathing.", "124")


def graves(s: Sentence):
    """A final acute before another word, or a grave before a stop."""
    acute, grave = [], []
    for i, w in enumerate(s.words):
        m = marks(w.form)
        if len(m) != 1 or w.form[-1:] in APOSTROPHES or w.key in keys("τίς τί"):
            continue
        last = i + 1 == len(s.words) or s.stop(i)
        if m[0] == (1, ACUTE) and not last and bare(s.words[i + 1].form) not in ENCLITIC_BARE:
            acute.append(w)
        elif m[0] == (1, GRAVE) and last and re.search(r"[.;·!?;]", s.gap[i]):
            grave.append(w)
    if acute:
        names = ", ".join(f"«{w.form}» → {with_grave(w.form)}" for w in acute[:6])
        yield Finding("accent", CHECK, tuple(w.i for w in acute),
                      f"Before another word a final acute is written as a grave: {names}.", "154")
    if grave:
        names = ", ".join(f"«{w.form}» → {with_acute(w.form)}" for w in grave[:6])
        yield Finding("accent", CHECK, tuple(w.i for w in grave),
                      f"Before a stop the accent is an acute: {names}.", "154")


def no_verb(s: Sentence):
    """A sentence with no verb in it."""
    if len(s.words) < 3 or s.finite or any(
            "VerbForm" in w.d or w.pos in ("VERB", "AUX") or w.fin and not noun(w) for w in s.words):
        return
    if s.lang == "grc":
        yield Finding("no verb", CHECK, (), "I don't see a verb. ἐστί and εἰσί are often left out; any other verb has to "
                      "be there.", "944")
    else:
        yield Finding("no verb", CHECK, (), "I don't see a verb. est and sunt are often left out; any other verb has to "
                      "be there.", "319")


def unknown(s: Sentence):
    """A form the tables haven't got: a slip, or a word they don't know."""
    for w in s.words:
        if w.known or w.form[:1].isupper() or w.form[-1:] in APOSTROPHES or w.pos in ("NUM", "PUNCT"):
            continue
        if s.lang == "la" and (len(w.form) < 2 or bare(w.form) in ("que", "ne", "ue")):
            continue
        yield Finding("unknown word", CHECK, (w.i,),
                      f"«{w.form}» isn't in the tables of word forms. It may be a slip in its spelling, accent or ending, or "
                      "a form they don't have.")


def respelled(s: Sentence):
    """A form that's only known with other accents."""
    for w in s.words:
        if w.spellings and not (w.key in ARTICLE or w.key in PERSONAL or w.form[-1:] in APOSTROPHES or
                                w.form[:1].isupper()):
            yield Finding("accent", CHECK, (w.i,),
                          f"«{w.form}» isn't a form the tables have with that accent; they have "
                          f"{' or '.join(w.spellings[:3])}.")


# ---------------------------------------------------------------- the rules: Latin

LATIN_DATIVE = {"noceo", "credo", "faueo", "parco", "pareo", "placeo", "persuadeo", "studeo", "impero", "ignosco",
                "inuideo", "seruio", "resisto", "nubo", "displiceo", "obsto", "medeor", "irascor", "diffido", "confido",
                "indulgeo", "subuenio", "obtempero", "oboedio", "satisfacio", "suscenseo", "maledico", "benedico"}
LATIN_ABLATIVE = {"utor", "fruor", "fungor", "uescor", "abutor", "perfungor", "defungor", "perfruor"}
LATIN_NEEDS_INFINITIVE = {"uolo", "nolo", "malo", "possum", "debeo", "soleo", "cupio", "incipio", "coepi", "audeo",
                          "conor", "licet", "oportet", "statuo", "constituo"}
LATIN_COPULA = {"sum", "fio", "appello", "uoco", "nomino", "uideo", "uideor", "maneo", "euado", "habeo", "creo", "dico",
                "existo", "nascor", "puto", "existimo", "facio", "iudico", "lego"}
TOWNS = {"roma", "athenae", "carthago", "corinthus", "delphi", "syracusae", "brundisium", "tarentum", "capua",
         "neapolis", "pompeii", "lugdunum", "massilia", "saguntum", "cannae", "thebae", "troia", "tusculum"}


def latin_adjectives(s: Sentence):
    """Puella bonus: an adjective and the noun it describes, or stands next to."""
    short = len(s.words) <= 10
    for w in s.words:
        as_noun = len(s.words) <= 5 and w.pos == "NOUN" and "a" in w.kinds and w.dep.startswith("nsubj") and w.i and \
            s.words[w.i - 1].dep.startswith("nsubj") and not s.stop(w.i - 1)            # rex bona laudatur
        describes = adjective(w) or w.pos == "DET" and "a" in w.kinds and (
            "p" not in w.kinds or w.lkey in ("noster", "uester"))                                            # suam
        as_noun = as_noun or w.pos == "NOUN" and "a" in w.kinds and w.dep == "amod"                          # puellam bonum
        if not as_noun and (not describes or not w.cng or w.pos not in ("ADJ", "DET", "NUM")) or \
                w.form[:1].isupper() and w.i or w.lkey in EACH:
            continue
        n = s.words[w.head] if w.dep in ("amod", "det", "nummod") and w.head is not None else None
        if n is None or abs(n.i - w.i) > 1:                 # what's next to it, when the model saw nothing
            beside = [s.words[k] for k in (w.i - 1, w.i + 1) if 0 <= k < len(s.words) and not s.broken(w.i, k)]
            beside = [x for x in beside if noun(x)]
            n = n or (beside[0] if beside and short else None)
        if n is None or not noun(n) or not n.cng or s.broken(w.i, n.i) or abs(w.i - n.i) > 2:
            continue
        if agree(w.cng, n.cng):
            subject = {x for x in n.cng if x[0] == "Nom"}                               # milites fortis pugnant
            if short and w.head == n.i and n.dep.startswith("nsubj") and n.d.get("Case") == "Nom" and subject and \
                    len(s.finite) == 1 and not agree(w.cng, subject) and not any(
                    agree(w.cng, x.cng) for x in s.words if x.i not in (w.i, n.i) and x.pos != "ADP"):
                yield Finding("adjective", CHECK, (w.i, n.i),
                              f"If «{n.form}» is the subject, «{w.form}» doesn't agree with it: «{w.form}» can't be "
                              f"nominative {' or '.join(dict.fromkeys(NUMBER_NAMES[x[1]] for x in subject))} with it.",
                              "286")
            continue
        others = [x for x in s.words if x.i not in (w.i, n.i) and x.pos != "ADP" and x.cng and agree(w.cng, x.cng)]
        if any(abs(x.i - w.i) == 1 and noun(x) for x in others):
            continue                                        # puellae pulchrae flores: it goes with the one before
        linked = w.head == n.i
        if w.cases <= {"Gen"} and "Gen" not in n.cases or w.pos == "DET" and (others or not short):
            continue                                        # omnium animos, "everyone's"
        if w.pos != "DET" and "Acc" in w.cases and "Acc" not in n.cases and n.dep.startswith("nsubj") and not any(
                "Acc" in x.cases and noun(x) for x in s.words):
            continue                                        # fortuna fortes adiuvat: it's the object
        if others and not short or any(s.words[k].dep.startswith("cop") for k in s.kids.get(w.i, [])):
            continue
        if not linked and (others or not case_number(w.cng) & case_number(n.cng)):
            continue
        if "Gen" in w.cases and not case_number(w.cng) & case_number(n.cng) or {g for _, _, g in w.cng} == {"n"} and \
                "n" not in {g for _, _, g in n.cng}:
            if not linked or others:
                continue                                    # boni, multa: an adjective used as a noun
        level = MISTAKE if linked and not others and short and w.pos == "ADJ" and abs(w.i - n.i) == 1 else CHECK
        other = f" (It does agree with «{others[0].form}».)" if others else ""
        yield Finding("adjective", level, (w.i, n.i),
                      f"«{w.form}» doesn't agree with «{n.form}»: {disagreement(w, n)}.{other}", "286")


def latin_sounds(s: Sentence):
    """a urbe, e oppido: a and e stand only before consonants."""
    for i in range(len(s.words) - 1):
        w, n = s.words[i], s.words[i + 1]
        if w.pos != "ADP" or s.stop(i):
            continue
        b = bare(w.form)
        if b in ("a", "e") and bare(n.form)[:1] in tuple("aeouh") and not re.match(r"[ij][aeou]|[uv][aeiou]", latin.strip_marks(
                n.form).lower()) or b in ("a", "e") and re.match(r"i[^aeou]", latin.strip_marks(n.form).lower()):
            yield Finding("sound", MISTAKE, (i, i + 1),
                          f"Before «{n.form}» it's {'ab' if b == 'a' else 'ex'}, not «{w.form}»: a and e stand only before "
                          "consonants.", "220")


def latin_moods(s: Sentence):
    """rogat ut venit: ut after a verb of asking, with an indicative."""
    for w in s.words:
        if bare(w.form) not in ("ut", "ne", "uti") or w.pos == "PART":
            continue
        v = _verb_after(s, w.i)
        if v is None or not v.fin or any(m == "s" for _, _, m in v.fin):
            continue
        before = s.words[max(0, w.i - 8):w.i]
        ask = next((x for x in reversed(before) if x.lkey in UT_VERBS or bare(x.form) in SO), None)
        if ask is None or any(x.d.get("Mood") == "Sub" for x in s.words[w.i:]) or s.broken(w.i, v.i):
            continue
        yield Finding("mood", CHECK, (w.i, v.i),
                      f"After «{ask.form}», «{w.form}» takes the subjunctive, but «{v.form}» is {_mood_names(v)}. (With the "
                      "indicative ut means “as” or “when”.)", "537" if bare(ask.form) in SO else "563")


UT_VERBS = {"rogo", "oro", "peto", "impero", "hortor", "moneo", "persuadeo", "postulo", "mando", "curo", "efficio", "precor",
            "obsecro", "cohortor", "praecipio", "timeo", "uereor", "metuo"}
SO = {"tam", "ita", "adeo", "tantus", "tanta", "tantum", "talis", "sic", "tot"}


def towns(s: Sentence):
    """in Romam venit: the names of towns have no preposition."""
    for i in range(len(s.words) - 1):
        w, n = s.words[i], s.words[i + 1]
        if bare(w.form) == "in" and n.lkey in TOWNS and not s.stop(i) and not any(
                s.words[k].dep in ("amod", "det") for k in s.kids.get(n.i, [])):
            yield Finding("town", CHECK, (i, i + 1),
                          f"The name of a town usually has no «{w.form}»: the accusative alone says “to” (Romam), and the "
                          "locative “in” (Romae).", "427")


def places(s: Sentence):
    """in urbe venit, ἐν τῇ πόλει ἔρχεται: "in" for "into" with a verb of going; and the other way about."""
    lang = s.lang
    for w in s.words if len(s.words) <= 8 else ():
        if w.pos != "ADP" or bare(w.form) not in ("in", "εισ") or w.head is None:
            continue
        n = s.words[w.head]
        v = s.words[n.head] if n.head is not None else None
        if v is None or v.lkey not in STAYING[lang] or n.dep != "obl" or s.broken(w.i, v.i) or "Acc" not in n.cases or \
                n.cases & {"Abl", "Dat"} or "n" not in n.kinds or n.lkey in TIME:
            continue
        yield Finding("place", CHECK, (w.i, n.i),
                      f"«{w.form} {n.form}» says where to (“into”). For where someone is (“in”), it's "
                      f"{'ἐν with the dative' if lang == 'grc' else 'in with the ablative'}.",
                      "1687" if lang == "grc" else "426")
    for w in s.words:
        if w.pos != "ADP" or bare(w.form) not in ("in", "εν") or w.head is None:
            continue
        n = s.words[w.head]
        v = s.words[n.head] if n.head is not None else None
        if v is None or v.lkey not in MOTION[lang] or n.dep != "obl" or s.broken(w.i, v.i) or not n.cases or \
                "n" not in n.kinds:
            continue
        if n.lkey in TIME or len(s.words) > 8:
            continue
        if lang == "la" and "Acc" not in n.cases and "Abl" in n.cases:
            yield Finding("place", CHECK, (w.i, n.i),
                          f"«{w.form} {n.form}» says where (“in”). If you mean where to (“into”), it's in with the "
                          "accusative.", "426")
        elif lang == "grc" and "Dat" in n.cases:
            yield Finding("place", CHECK, (w.i, n.i),
                          f"«{w.form}» says where (“in”). If you mean where to (“into”), it's εἰς with the accusative.", "1686")


STAYING = {"grc": keys("οἰκέω μένω κάθημαι καθίζω καθεύδω παίζω ζάω ζῶ διατρίβω κεῖμαι"),
           "la": {"habito", "maneo", "sedeo", "iaceo", "dormio", "ludo", "uiuo", "sto", "laboro", "moror"}}
TIME = keys("χρόνος ἡμέρα νύξ ἔτος ὥρα καιρός tempus hora dies nox annus")

RULES = {
    "grc": [articles, adjectives, prepositions, subjects, persons, predicates, moods, infinitives, infinitive_subjects, objects, plain_objects, two_subjects,
            relatives, positions, negatives, sounds, places, no_verb, unknown, respelled, graves],
    "la": [latin_adjectives, prepositions, subjects, persons, predicates, infinitives, infinitive_subjects, objects, plain_objects, two_subjects,
           relatives, latin_sounds, latin_moods, towns, places, no_verb, unknown],
}


# ---------------------------------------------------------------- the gloss

SHORT = {"nominative": "nom.", "genitive": "gen.", "dative": "dat.", "accusative": "acc.", "vocative": "voc.",
         "ablative": "abl.", "locative": "loc.", "singular": "sg.", "plural": "pl.", "dual": "du.", "masculine": "m.",
         "feminine": "f.", "neuter": "n.", "present": "pres.", "imperfect": "impf.", "future": "fut.", "aorist": "aor.",
         "perfect": "perf.", "pluperfect": "plup.", "indicative": "ind.", "subjunctive": "subj.", "optative": "opt.",
         "imperative": "imper.", "infinitive": "inf.", "participle": "ptcp.", "active": "act.", "middle": "mid.",
         "passive": "pass.", "middle/passive": "mid./pass.", "comparative": "comp.", "superlative": "superl.",
         "gerundive": "gerundive", "gerund": "gerund", "supine": "supine"}
KIND = {"DET": "pronoun", "PRON": "pronoun", "PART": "particle", "ADP": "preposition"}


def parse_names(w: Word, lang: str) -> tuple[str, str]:
    """('noun', 'nominative masculine singular') for a word as it was read."""
    d = {k: v for k, v in w.d.items() if k not in ("Person",) or w.d.get("Mood")}
    if w.pos in ("ADP", "CCONJ", "SCONJ", "PART", "INTJ"):
        d = {}
    elif w.pos == "ADV":
        d = {k: v for k, v in d.items() if k == "Degree"}
    if "," in d.get("Gender", ""):
        d.pop("Gender")
    text = describe_morph("", feats_string(d), lang)
    kind = "article" if lang == "grc" and w.lkey == match_key("ὁ") and w.pos == "DET" else \
        "adjective" if lang == "la" and w.pos == "DET" else KIND.get(w.pos) or describe_morph(w.pos, "", lang)
    return kind, text


def parse_short(w: Word, lang: str) -> str:
    """'nom. sg. m.', 'pres. ind. act. 3 sg.': a word's form as a gloss has it."""
    kind, text = parse_names(w, lang)
    parts = []
    for word in text.split():
        if word in ("1st", "2nd", "3rd"):
            parts.append(word[0])
        else:
            parts.append(SHORT.get(word, word))
    order = ["nom.", "gen.", "dat.", "acc.", "voc.", "abl.", "loc.", "sg.", "pl.", "du.", "m.", "f.", "n."]
    cases = [p for p in parts if p in order[:7]]
    if cases:                                       # case, number, gender: the order grammars use
        tail = [p for p in order if p in parts]
        parts = [p for p in parts if p not in order] + tail
    return " ".join(parts) or {"preposition": "prep.", "conjunction": "conj.", "particle": "particle",
                               "adverb": "adv.", "pronoun": "pron.", "numeral": "num."}.get(kind, kind)


def can_be(w: Word, lang: str) -> list[tuple[str, list[str]]]:
    """[(headword, [forms])]: everything the tables say a form can be, its own headword first."""
    by: dict[str, list[str]] = {}
    names: dict[str, str] = {}
    if lang == "grc" and w.key in ARTICLE:
        rows = [("ὁ", f"{CASE_NAMES[c]} {GENDER_NAMES[g]} {NUMBER_NAMES[n]}") for c, n, g in
                sorted(ARTICLE[w.key], key=lambda x: (x[1] != "s", list(CASE_NAMES).index(x[0]), "mfn".index(x[2])))]
    elif lang == "grc" and w.key in PERSONAL:
        h, c, n = PERSONAL[w.key]
        rows = [(h, f"{CASE_NAMES[c]} {NUMBER_NAMES[n]}")]
    else:
        rows = []
        for lemma, tag in w.readings:
            d = {k: v for k, v in tag_feats(tag).items() if k != "Person" or tag[:1] == "v"}
            text = describe_morph("", feats_string(d), lang)
            rows.append((lemma, text))
    for lemma, text in rows:
        k = match_key(lemma)
        names.setdefault(k, lemma)
        have = by.setdefault(k, [])
        if text and text not in have:
            have.append(text)
    return [(names[k], _together(v)) for k, v in sorted(by.items(), key=lambda kv: kv[0] != w.lkey)]


def _together(forms: list[str]) -> list[str]:
    """'nominative neuter plural', 'accusative neuter plural' → 'nominative or accusative
    neuter plural'; the genders of one case too."""
    genders, cases = tuple(GENDER_NAMES.values()), tuple(CASE_NAMES.values())
    order = genders
    for names in (genders, cases):
        out: list[str] = []
        at: dict[tuple, int] = {}
        for f in sorted(forms, key=lambda f: next((order.index(x) for x in f.split(" ") if x in order), 0)) \
                if names is genders else forms:
            words = f.split(" ")
            hit = next((n for n, x in enumerate(words) if x in names), None)
            if hit is None:
                out.append(f)
                continue
            k = (tuple(words[:hit]), tuple(words[hit + 1:]))
            if k in at:
                i = at[k]
                first = out[i].split(" ")
                first[hit] = first[hit] + "/" + words[hit]
                out[i] = " ".join(first)
            else:
                at[k] = len(out)
                out.append(f)
        forms = out
    return [f.replace("/", " or ") if "middle/passive" not in f else f for f in forms]


def job(s: Sentence, w: Word) -> str:
    """What a word does in its sentence, as the model read it: 'subject of «βλέπει»'."""
    if w.head is None:
        return "main verb" if w.pos in ("VERB", "AUX") else "the main word"
    h = s.words[w.head]
    dep, to = w.dep.split(":")[0], f"«{h.form}»"
    prep = next((s.words[k] for k in s.kids.get(w.i, []) if s.words[k].pos == "ADP"), None)
    case = CASE_NAMES.get(w.d.get("Case", ""), "")
    if dep in ("obl", "nmod", "obj", "iobj", "advmod") and prep is not None:
        return f"with «{prep.form}», goes with {to}"
    if dep == "nsubj" or dep == "csubj":
        return f"subject of {to}"
    if dep == "obj":
        return f"object of {to}"
    if dep == "iobj":
        return f"indirect object of {to}"
    if dep in ("obl", "advmod", "advcl") and w.pos in ("ADV", "PART"):
        return f"goes with {to}"
    if dep == "obl":
        return f"{case + ' ' if case else ''}with {to}"
    if dep == "case":
        return f"governs {to}"
    if dep == "det":
        return f"goes with {to}"
    if dep in ("amod", "nummod") or dep == "nmod" and w.pos == "ADJ" and case and case == \
            CASE_NAMES.get(h.d.get("Case", "")):
        return f"describes {to}"
    if dep == "nmod":
        return f"{case + ' ' if case else ''}depending on {to}"
    if dep == "cop":
        return f"links the subject and {to}"
    if dep == "aux":
        return f"part of the verb with {to}"
    if dep == "conj":
        return f"joined to {to}"
    if dep == "cc":
        return "joins"
    if dep == "mark":
        return f"opens the clause of {to}"
    if dep == "acl":
        return f"describes {to}"
    if dep == "advcl":
        return f"a clause with {to}"
    if dep in ("xcomp", "ccomp"):
        return f"completes {to}"
    if dep == "appos":
        return f"another name for {to}"
    if dep == "vocative":
        return "someone spoken to"
    if dep == "discourse":
        return "particle"
    return f"goes with {to}"
