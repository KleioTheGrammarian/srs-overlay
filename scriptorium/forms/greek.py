"""Attic Greek forms: a word's whole paradigm.

The forms come from Smyth's endings (greek_nouns.py, greek_verbs.py) and Morpheus's say which are right: a word is
declined or conjugated in every way it could be, and the way with the most forms Morpheus has for that word is taken. So a
dialect's form that Morpheus also has (χώρης) isn't taken for Attic. Only the forms it has are asked for. Where the big
dictionary gives a word's gender or endings, they come first (greek_heads.py). What no rule gives (πατήρ, ἐγώ, εἰμί) is in
greek_irregular.py.
"""
from __future__ import annotations

import sqlite3
from collections import Counter
from collections.abc import Iterable, Iterator

from scriptorium.forms import greek_irregular as irregular
from scriptorium.forms.greek_accents import Placer, accent_of, letters
from scriptorium.forms.greek_heads import Heads
from scriptorium.forms.greek_mi import WHOLE, also, aorists, is_verb, whole
from scriptorium.forms.greek_mi import presents as mi_presents
from scriptorium.forms.greek_nouns import Cells, Decliner, Genders, adjective_ways, noun_ways
from scriptorium.forms.greek_verbs import Conjugator, parts_of, presents, regular_parts, ways
from scriptorium.forms.model import Paradigm
from scriptorium.lang.greek import ELISION, bare, match_key, nfc
from scriptorium.lang.lemmafix import morph_ready
from scriptorium.lang.shared import Shared

ENOUGH = 4                                  # so many forms of a tense and voice mean the verb has it
_SYSTEM = {"i": "p", "l": "r"}
NO_PRESENT = {"τλάω"}                       # only a dictionary's headword: Morpheus's present for it is the aorist
MOVABLE = ("σι", "ξι", "ψι")                # what takes a ν before a vowel, besides a 3rd singular's -ε


def morpheus_tag(tag: str) -> str:
    """A form's letters as Morpheus writes them: a participle has no mood."""
    return tag[:4] + "-" + tag[5:] if tag[0] == "t" else tag


class Known:
    """Morpheus's forms of one word."""

    def __init__(self, rows: Iterable[tuple[str, str]]):
        self.by_tag: dict[str, set[str]] = {}
        for form, tag in rows:
            if not form.endswith((ELISION, "-")):
                self.by_tag.setdefault(tag, set()).add(form)

    def has(self, tag: str, form: str) -> bool:
        """Whether it has this form as this."""
        t, k = morpheus_tag(tag), match_key(form)
        if any(k in self.by_tag.get(x, ()) for x in _alike(t)):
            return True
        return t[0] == "a" and k in self.by_tag.get(t[:6] + "-" + t[7:], ())

    def forms(self, start: str = "") -> list[str]:
        """Its forms whose letters begin so."""
        return [f for t, found in self.by_tag.items() if t.startswith(start) for f in found]


def _alike(tag: str) -> tuple[str, ...]:
    """The ways Morpheus may write this: a middle or passive may be e, "either"."""
    if tag[5] in "mp":
        return tag, tag[:5] + "e" + tag[6:]
    if tag[5] == "e":
        return tag, tag[:5] + "m" + tag[6:], tag[:5] + "p" + tag[6:]
    return (tag,)


def movable(tag: str, form: str) -> tuple[str, ...]:
    """A form, and with its ν if it can have one: λύουσι, λύουσιν."""
    three = tag[0] == "v" and tag[1] == "3" and tag[2] == "s"
    if form.endswith(MOVABLE) or three and letters(form).endswith("ε") or form == "ἐστί" or \
            three and tag[3:6] == "lia" and letters(form).endswith("ει"):
        return form, form + "ν"
    return (form,)


OTHERWISE = {"χράομαι": "χράω"}                         # verbs whose forms Morpheus mostly has under another headword


class GreekForms:
    """Paradigms of Greek words, from morph.db, and lexicon.db if it's there."""

    def __init__(self, db_path: str, lexicon_path: str = ""):
        self.heads = Heads(lexicon_path)
        self.db = Shared(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, check_same_thread=False)) \
            if morph_ready(db_path) else None
        self._made: dict[tuple[str, str], Paradigm | None] = {}

    @property
    def available(self) -> bool:
        """Whether morph.db is there."""
        return self.db is not None

    def known(self, lemma: str, kinds: str = "na") -> Known:
        """Morpheus's forms of a headword. One it gives another (νοῦς is νόος there, πράττω πράσσω) has that one's."""
        lemma, attic = OTHERWISE.get(nfc(lemma), nfc(lemma)), "ττ" in lemma
        rows = self.db.execute("SELECT key, tag FROM forms WHERE lemma=?", (lemma,)).fetchall()
        if not any(t[0] in kinds + "vt" and (t[0] in kinds or "v" in kinds) for _, t in rows):
            for other in dict.fromkeys(x for x, t in self.db.execute(
                    "SELECT lemma, tag FROM forms WHERE key=? OR key=?",
                    (match_key(lemma), match_key(lemma.replace("ττ", "σσ"))))
                    if t[0] in kinds and (t[7] in "n" and t[2] == "s" or t[0] == "v")):
                rows += self.db.execute("SELECT key, tag FROM forms WHERE lemma=?", (other,)).fetchall()
        return Known(rows + [(f.replace("σσ", "ττ"), t) for f, t in rows if attic and "σσ" in f])

    def paradigm(self, lemma: str, pos: str = "") -> Paradigm | None:
        """The forms of a headword, or None if they can't be made. pos: n, a, v or p, when it could be two words."""
        key = (nfc(lemma), pos)
        if not self.available:
            return None
        if key not in self._made:
            self._made[key] = self._make(*key)
        return self._made[key]

    def _make(self, lemma: str, pos: str) -> Paradigm | None:
        found = irregular.paradigm(lemma, pos)
        known = self.known(lemma)
        kinds = {t[0] for t in known.by_tag}
        if found:
            return found._replace(sure=frozenset(t for t in found.forms if found.pos == "p" or not kinds or
                                                 any(known.has(t, f) for f in found.forms[t])))
        if pos == "v" or not pos and (not kinds & {"n", "a"} or self._is_verb(lemma)):
            return self._verb(lemma) if is_verb(lemma) else None
        if pos in ("", "n") and "n" in kinds:
            return self._noun(lemma, known)
        return self._adjective(lemma, known) if pos in ("", "a") and "a" in kinds else None

    def _is_verb(self, lemma: str) -> bool:
        """Whether Morpheus has a verb with just this headword: πείθω, not Πειθώ."""
        return is_verb(lemma) and self.db.execute("SELECT 1 FROM forms WHERE lemma=? AND tag LIKE 'v%' LIMIT 1", (nfc(lemma),)
                                                  ).fetchone() is not None

    # -------------------------------------------------------- nouns

    def _noun(self, lemma: str, known: Known) -> Paradigm | None:
        """A noun, declined the way that fits Morpheus's forms best."""
        genders = [t[6] for t in ("n-s---mn-", "n-s---fn-", "n-s---nn-", "n-p---mn-", "n-p---fn-", "n-p---nn-")
                   if lemma.lower() in {f.lower() for f in known.by_tag.get(t, ())}]
        genitives = sorted({letters(f)[:-2] for t, found in known.by_tag.items() if t[0] == "n" and t[2] == "s" and t[7] == "g"
                            for f in found if letters(f).endswith("ος") and len(letters(f)) > 3})
        if (its := self.heads.gender(lemma)) in genders:        # σκότος, ὁ, more often than τό
            genders = [its]
        said = self.heads.genitives(lemma)
        best, most = None, (False, 1)
        d = Decliner(Placer(known.forms("n")))
        for gender in dict.fromkeys(genders or ["m"]):
            for name, section, cells in noun_ways(d, lemma, genitives):
                forms, sure = chosen(((f"n-{c[0]}---{gender}{c[1]}-", made) for c, made in cells.items()), known)
                its = said and bare(" ".join(forms.get(f"n-s---{gender}g-", ()))).endswith(said)
                if said and not its and len(sure) < 5:          # another word's
                    continue
                if (fit := (bool(its), len(sure))) > most and len(sure) > 1:
                    best, most = (name, section, forms, sure), fit
        if not best:
            return None
        name, section, forms, sure = best
        plural = {t for t in sure if t[2] == "p"}
        if len(plural) < (5 if lemma[:1].isupper() else 1):     # a word with no plural, or a name
            forms = {t: f for t, f in forms.items() if t[2] == "s"}
        return Paradigm("grc", lemma, "n", name, section, forms, frozenset(t for t in sure if t in forms and t[7] != "v"))

    # -------------------------------------------------------- verbs

    def _verb(self, lemma: str) -> Paradigm | None:
        """A verb: its present and imperfect, and the tenses of each principal part."""
        known = self.known(lemma, "v")
        c = Conjugator(Placer(f for f in known.forms() if len(f) > 3))
        forms: dict[str, tuple[str, ...]] = {}
        sure: set[str] = set()

        def best(tries: Iterable[tuple]) -> tuple | None:
            top, most = None, 0
            for *what, made in tries:
                got = chosen(made.items(), known, every=True)
                if len(got[1]) > most:
                    top, most = (*what, *got), len(got[1])
            return top
        name, section = "verb", "383"
        if lemma in WHOLE:                                      # all of its forms are Smyth's
            name, section, made = next(whole(c, lemma))
            made = {t: tuple(dict.fromkeys(x for f in found for x in movable(t, nfc(f)))) for t, found in made.items()}
            _keep(forms, sure, made, set(made))
        elif lemma not in NO_PRESENT and (present := best(self._starts(c, lemma))):
            *what, made, found = present
            if len(what) == 2:
                name, section = what
            _keep(forms, sure, made, found)
        listed, nasal = parts_of(lemma), letters(lemma).endswith(("νω", "νομαι"))
        for parts, least in ([([p], 1) for p in listed] if listed else [(p, 3) for p in regular_parts(lemma)]):
            got = best(x for part in parts for x in (*aorists(c, part), *ways(c, part, nasal)))
            if got and len(got[2]) >= least:
                _keep(forms, sure, got[1], got[2])
        for tag, found in also(c, lemma).items():
            if tag in forms:
                forms[tag] = tuple(dict.fromkeys(forms[tag] + tuple(x for f in found for x in movable(tag, nfc(f)))))
        if lemma.endswith("λύω"):                               # Morpheus has λελῦσθαι, but its υ is short (λέλυμαι)
            if "v--rne---" in forms:
                forms["v--rne---"] = tuple(f.replace("λῦσθαι", "λύσθαι") for f in forms["v--rne---"])
        return Paradigm("grc", lemma, "v", name, section, forms, frozenset(t for t in sure if t[7] != "v"),
                        lemma.endswith("μαι")) if sure else None

    @staticmethod
    def _starts(c: Conjugator, lemma: str) -> Iterator[tuple]:
        """What a verb's headword could be: a present, or a perfect or aorist (δέδοικα, εἶπον)."""
        end = letters(lemma)
        yield from whole(c, lemma)
        if end.endswith(("μι", "αμαι", "υμαι", "εμαι")):
            yield from mi_presents(c, lemma)
        yield from presents(c, lemma) if end.endswith(("ω", "ομαι")) else ways(c, lemma)

    # -------------------------------------------------------- adjectives

    def _adjective(self, lemma: str, known: Known) -> Paradigm | None:
        best, most = None, 2
        d = Decliner(Placer(known.forms("a")))
        endings = self.heads.endings(lemma) if letters(lemma).endswith("ος") else 0
        for name, section, genders in self._adjective_ways(d, lemma, known):
            if endings and (3 if genders["f"] != genders["m"] else 2) != endings:
                continue
            forms, sure = chosen(((f"a-{c[0]}---{g}{c[1]}-", made) for g, cells in genders.items()
                                  for c, made in cells.items()), known)
            if len(sure) > most:
                best, most = (name, section, forms, sure), len(sure)
        if not best:
            return None
        name, section, forms, sure = best
        for degree in "cs":
            forms |= self._degree(d, known, degree)
        return Paradigm("grc", lemma, "a", name, section, forms, frozenset(t for t in sure if t[7] != "v"))

    @staticmethod
    def _adjective_ways(d: Decliner, lemma: str, known: Known) -> Iterator[tuple[str, str, Genders]]:
        yield from adjective_ways(d, lemma)
        stems = {letters(f)[:-2] for t, found in known.by_tag.items() if t[:3] == "a-s" and t[7] == "g" and t[8] == "-"
                 for f in found if letters(f).endswith("ος")}
        for stem in sorted(stems):                              # of one ending: πένης, ἄπαις
            cells = next(iter(noun_third(d, lemma, stem)))
            yield "3rd declension, one ending", "311", {"m": cells, "f": cells}

    @staticmethod
    def _degree(d: Decliner, known: Known, degree: str) -> dict[str, tuple[str, ...]]:
        """The comparative or superlative Morpheus has, declined."""
        best, most = {}, 0
        for head in sorted(known.by_tag.get(f"a-s---mn{degree}", ())):
            for _, _, genders in adjective_ways(d, head):
                forms, sure = chosen(((f"a-{c[0]}---{g}{c[1]}{degree}", made) for g, cells in genders.items()
                                      for c, made in cells.items()), known)
                if len(sure) > most:
                    best, most = forms, len(sure)
        return best


def _keep(forms: dict[str, tuple[str, ...]], sure: set[str], made: dict[str, tuple[str, ...]], found: set[str]):
    """Add a tense's forms, those of a voice Morpheus has enough of: a middle it has two forms of may be another word's.
    The present counts with its imperfect, and the perfect with its pluperfect."""
    enough = Counter(_SYSTEM.get(t[3], t[3]) + t[5] for t in found)
    for tag, words in made.items():
        if len(made) < ENOUGH * 2 or enough[_SYSTEM.get(tag[3], tag[3]) + tag[5]] >= ENOUGH:
            if tag in forms:                                # a second aorist beside a first
                words = tuple(dict.fromkeys(forms[tag] + words)) if tag not in found or tag in sure else words + forms[tag]
            forms[tag] = words
            if tag in found:
                sure.add(tag)


def noun_third(d: Decliner, head: str, stem: str) -> Iterator[Cells]:
    """An adjective of one ending, declined as a noun."""
    yield d.third(head, stem, accent_of(head)[0])


def chosen(cells: Iterable[tuple[str, list[str]]], known: Known, every: bool = False) \
        -> tuple[dict[str, tuple[str, ...]], set[str]]:
    """Of the forms each cell could have, those Morpheus has, or the first if it has none: (the forms by their letters,
    which of them it has). Of two that differ only in the accent, the first it has. every: those that differ in more are
    all right (λύσειας, λύσαις), whether it has them or not."""
    forms: dict[str, tuple[str, ...]] = {}
    sure = set()
    for tag, made in cells:
        if not made:
            continue
        made = [nfc(m) for m in made]
        found = [m for m in made if known.has(tag, m)]
        if found:
            sure.add(tag)
        spelled: dict[str, list[str]] = {}
        for m in made if every else found or made[:1]:
            spelled.setdefault(letters(m), []).append(m)
        its = [next((x for x in same if x in found), same[0]) for same in spelled.values()]
        forms[tag] = tuple(dict.fromkeys(x for m in its for x in movable(tag, m)))
    return forms, sure

