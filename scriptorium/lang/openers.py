"""The words that open a clause, by language: conjunctions with what they mean, relatives, and the words that ask."""
from __future__ import annotations

from typing import NamedTuple

from scriptorium.lang.languages import match_key


class Opener(NamedTuple):
    """What a word that opens a clause says about it."""
    means: str                      # shown beside its clause
    kind: str                       # "conjunction", "relative" or "question"
    moods: frozenset[str]           # its verb's moods; empty: any
    needs: bool                     # it always has a clause: ὡς and ut can also just mean "as"


def _table(text: str) -> dict[str, tuple[str, frozenset[str], bool]]:
    """{the word: (meaning, moods, needs)} from lines "words: meaning", with "+ Sub Opt" for the moods and "?" for words
    that often open nothing."""
    out = {}
    for line in filter(None, map(str.strip, text.splitlines())):
        words, _, means = line.partition(":")
        means, _, moods = means.partition("+")
        for w in words.split():
            out[match_key(w.rstrip("?"))] = means.strip(), frozenset(moods.split()), not w.endswith("?")
    return out


# the same letters with and without a circumflex or a grave are different words here: ἤν "if", ἦν "was"
CONJUNCTIONS = {"grc": _table("""
        ὅτι ὅττι: that, because
        διότι: because
        ὡς?: as, that, when, so that
        ὥστε ὥστ’? ὥσθ’?: so that
        ὥσπερ? καθάπερ? ὥστερ? ἠύτε? ὡσεί?: just as
        ὅπως? ὅκως? ὅππως?: how, so that
        ἵνα ἵν’: so that, where
        ὄφρα ὄφρ’: while, so that
        ἐπεί ἐπειδή ἐπείτε ἐπείπερ ἐπειδήπερ: when, since
        ὅτε ὅτ’ ὅθ’ ὁπότε ὁκότε ὁππότε ὁπότ’ ὁππότ’ εὖτε εὖτ’ ἦμος ἡνίκα ὁπηνίκα: when
        ὅταν ὁπόταν ὁκόταν ἐπειδάν ἐπεάν ἐπάν ἐπήν: whenever, when + Sub Opt
        εἰ εἴ εἴπερ αἰ αἴ: if
        ἐάν ἤν ἐάνπερ ἤνπερ κἄν?: if + Sub Opt
        εἴτε εἴτ’ εἴθ’? ἐάντε ἤντε: whether, or if
        πρίν? πρίν’?: before, until
        ἕως? ἔστε? μέχρι? ἄχρι? μέχρις? ἄχρις?: until, while
        ὅπου ὅκου ὅποι ὅπῃ ὅκῃ ὅθι ἵναπερ: where
        ὅθεν ὁπόθεν ὁκόθεν: from where
        """), "la": _table("""
        ut? uti? utī?: that, so that, as, when
        ne?: that not, lest + Sub
        quin? quīn?: that not, but that + Sub
        quominus quōminus: from doing + Sub
        cum?: when, since, although
        si sī sin sīn: if
        nisi? ni? nī?: unless, except
        etsi? etiamsi tametsi? quamquam? quamuis? licet?: although
        quia quoniam quandoquidem: because, since
        quod: because, the fact that
        postquam posteaquam ubi simulatque simulac simul?: when, after, as soon as
        antequam priusquam: before
        dum donec dōnec quoad: while, until
        dummodo modo?: provided that + Sub
        quasi? tamquam? tanquam? uelut? ueluti? sicut? sicuti? ceu? prout?: as, as if
        quam?: than, how
        quotiens quoties: as often as
        quando? quandō?: when
        siue? seu?: or if, whether
        quantum? quanto?: as far as, how much
        unde quo? quā? quare? quārē? quemadmodum? quomodo? quōmodo?: from where, to where, how
        """)}
# by their headwords
RELATIVES = {"grc": frozenset(map(match_key, ("ὅς ὅσπερ ὅστις οἷος ὅσος οἷόσπερ ὅσοσπερ ὁποῖος ὁπόσος ὁπότερος ὅσσος ὁκοῖος "
                                              "ὁκόσος ὅστε ἡλίκος").split())),
             "la": frozenset(map(match_key, "quī quī quīcumque quisquis quīcunque".split()))}
QUESTIONS = {"grc": frozenset(map(match_key, "τίς ποῖος πόσος πότερος πῶς ποῦ πόθεν ποῖ πότε πότερον πῇ κῶς κοῦ".split())),
             "la": frozenset(map(match_key, ("quis quisnam uter quālis quantus quot cūr num an utrum unde quōmodo quārē "
                                             "ecquis quō").split()))}

# by how they're written, as they're often filed under ὁ: αἳ, but αἱ; not first in a sentence, or before δέ, where they're
# "he" and "they" (ἣ δέ)
WRITTEN = {"grc": frozenset(map(match_key, "ὅς ἥ ὅ ὅν ἥν οὗ ἧς ᾧ ᾗ οἵ αἵ ἅ οὕς ἅς ὧν οἷς αἷς οἷσι οἷσιν ᾗσι ᾗσιν οἷα ὅσα".split()))}
THAT_ONE = frozenset(map(match_key, "δέ δ’ μέν μὲν μέν’ γάρ δή".split()))
# verbs without a subject
IMPERSONAL = {"grc": frozenset(map(match_key, "δεῖ χρή ἔξεστι ἔξεστιν μέλει μεταμέλει προσήκει πρέπει".split())),
              "la": frozenset(map(match_key, ("oportet licet decet libet lubet pudet paenitet piget taedet miseret rēfert "
                                              "interest").split()))}
SAYS = {"grc": frozenset(map(match_key, "φημί φημι ἠμί ἦ".split())),
        "la": frozenset(map(match_key, "inquam inquiō inquit aiō ait".split()))}
ASKING = {"la": frozenset(("quid", "quis"))}         # filed under quī, but they ask


def opener(lang: str, form: str, lemma: str, pos: str, first: bool = False, after: str = "") -> Opener | None:
    """What a word opens, if it's one of these. form and lemma: match_key of the word as it's written and of its headword.
    first: whether it's the first of its sentence; after: the next word."""
    if form in WRITTEN.get(lang, ()) and lemma not in RELATIVES[lang] and not first and match_key(after) not in THAT_ONE:
        return Opener("who, which", "relative", frozenset(), True)
    if form in ASKING.get(lang, ()):
        return Opener("asks", "question", frozenset(), False)
    if lemma in RELATIVES[lang] or lemma == match_key("quod") and pos == "PRON":
        return Opener("who, which", "relative", frozenset(), True)
    got = CONJUNCTIONS[lang].get(form)
    if got is not None and pos not in ("ADP", "NOUN", "PROPN", "VERB", "ADJ"):
        return Opener(got[0], "conjunction", got[1], got[2])
    if lemma in QUESTIONS[lang]:
        return Opener("asks", "question", frozenset(), False)
    return None
