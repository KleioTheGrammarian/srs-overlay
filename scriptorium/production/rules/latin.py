"""Rules for Latin alone: adjectives, the moods, towns, a and ab."""
from __future__ import annotations

import re

from scriptorium.lang import latin
from scriptorium.lang.languages import bare
from scriptorium.production.model import (CHECK, MISTAKE, NUMBER_NAMES, Finding, Sentence, adjective, agree,
                                          case_number, disagreement, mood_names, noun, own_moods, verb_after)
from scriptorium.production.rules.shared import PEOPLE
from scriptorium.production.words import EACH, RELATIVES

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


def noli(s: Sentence):
    """noli timeas: noli and nolite with a verb that isn't an infinitive."""
    for w in s.words:
        if bare(w.form) not in ("noli", "nolite"):
            continue
        rest = []
        for x in s.words[w.i + 1:]:
            if s.broken(w.i, x.i) or x.pos == "CCONJ":
                break
            rest.append(x)
        if any(x.d.get("VerbForm") == "Inf" or any(t[4:5] == "n" for _, t in x.readings) for x in rest):
            continue
        v = next((x for x in rest if x.fin and not noun(x) and x.pos not in ("PRON", "DET")), None)     # (me: go!, of meo)
        if v is not None:
            yield Finding("noli", MISTAKE, (w.i, v.i),
                          f"«{w.form}» (“don't”) has an infinitive after it, but «{v.form}» is {mood_names(v)}.", "450")


def giving(s: Sentence):
    """filiam donum dedit: two accusatives with a verb of giving, one of them a person."""
    if len(s.words) > 10 or len(s.finite) != 1 or any(x.d.get("VerbForm") == "Inf" for x in s.words):
        return
    v = s.words[s.finite[0]]
    if v.lkey not in GIVING_TO or v.d.get("Voice") == "Pass" or any(x.lkey in RELATIVES for x in s.words):
        return
    both = [x for x in s.words if (noun(x) or bare(x.form) in ("me", "te")) and x.d.get("Case") == "Acc"
            and "Acc" in x.cases and x.cases <= {"Acc", "Abl", "Nom", "Voc"} and not s.broken(x.i, v.i)
            and not any(s.words[k].dep == "case" for k in s.kids.get(x.i, []))]
    if len(both) != 2 or any(x.pos in ("ADP", "CCONJ") for x in s.words[both[0].i:both[1].i + 1]):
        return
    who = [x for x in both if x.lkey in PEOPLE - ANIMALS or bare(x.form) in ("me", "te")]
    if len(who) != 1:
        return                                              # legatum virum fortem misit
    what = next(x for x in both if x is not who[0])
    if what.lkey in GIVEN_AS or what.pos == "PROPN":
        return
    yield Finding("giving", CHECK, (who[0].i, v.i),
                  f"«{what.form}» and «{who[0].form}» are both accusative. With «{v.form}» ({v.lemma}), the one it's given to "
                  "is in the dative.", "362")


GIVING_TO = {"do", "dono", "reddo", "trado", "narro", "ostendo", "monstro", "offero", "mitto", "scribo", "dico", "promitto",
             "praebeo", "tribuo", "concedo", "commendo", "affero"}
ANIMALS = {"equus", "canis"}
GIVEN_AS = {"obses", "custos", "comes", "legatus", "socius", "heres", "coniunx", "dux", "testis", "nuntius", "dies", "annus",
            "hora", "domus", "rus", "nihil"}


def questions(s: Sentence):
    """nescio quid dicis: a question that hangs on another verb, with an indicative."""
    for w in s.words[1:]:
        if bare(w.form) not in ASKING_WORDS or s.stop(w.i - 1) and "?" in s.text:
            continue                                        # rogo te, quid est veritas?
        ask = next((x for x in reversed(s.words[max(0, w.i - 3):w.i]) if x.lkey in KNOWING and (
            x.fin or x.d.get("VerbForm") == "Inf")), None)
        if ask is None or ask.lkey == "dico" and not any(m == "m" for _, _, m in ask.fin) or any(
                x.pos not in ("PRON", "ADP", "ADV", "PART") for x in s.words[ask.i + 1:w.i]):
            continue
        v = verb_after(s, w.i)
        some = bare(ask.form) == "nescio" and ask.i == w.i - 1 and {
            "quis": "someone", "quem": "someone", "quid": "something"}.get(bare(w.form))
        if v is None or own_moods(v) & {"i", "s"} != {"i"} or s.broken(w.i, v.i) or any(
                x.pos == "SCONJ" or x.lkey == "qui" and bare(x.form) not in ASKING_WORDS or
                some and x.d.get("VerbForm") == "Part" for x in s.words[w.i + 1:v.i]):          # nescio quid relucens
            continue
        yield Finding("question", CHECK, (w.i, v.i),
                      f"After «{ask.form}», the question «{w.form} …» takes the subjunctive, but «{v.form}» is indicative."
                      + (f" (Unless you mean «{ask.form} {w.form}» as “{some} or other”.)" if some else ""), "574")


KNOWING = {"nescio", "scio", "rogo", "quaero", "interrogo", "dico", "ignoro", "intellego", "cognosco", "miror", "dubito",
           "cogito", "disco", "uideo", "audio", "doceo", "ostendo", "narro", "sentio"}
ASKING_WORDS = {"quis", "quid", "quem", "cur", "ubi", "unde", "quando", "quomodo", "quot", "num", "utrum", "quare"}


def purposes(s: Sentence):
    """veni ut regem video: ut after a verb of doing something, with an indicative and an object of its own."""
    for w in s.words[1:]:
        if bare(w.form) not in ("ut", "uti") or w.pos == "PART":
            continue
        v, first = verb_after(s, w.i), next((x for x in reversed(s.words[:w.i]) if x.is_finite), None)
        if v is None or first is None or s.broken(first.i, v.i) or own_moods(v) & {"i", "s"} != {"i"} or \
                first.lkey in SAYING or v.d.get("Aspect") == "Perf" or v.d.get("Tense") == "Pqp" or v.lkey == first.lkey:
            continue
        if any(bare(x.form) in SO | LIKE for x in s.words) or any(x.lkey in UT_VERBS for x in s.words[:w.i]) or any(
                x.is_finite or x.d.get("VerbForm") == "Inf" or x.pos == "SCONJ" for x in s.words[w.i + 1:] if x is not v):
            continue
        if (len(s.words) > 6 or v.lkey in SAYING) and not any("Acc" in x.cases and noun(x) for x in s.words[w.i + 1:v.i]):
            continue                                        # ut consul est, ut video
        yield Finding("mood", CHECK, (w.i, v.i),
                      f"If «{w.form}» means “so that” here, it takes the subjunctive, but «{v.form}» is indicative. (With the "
                      "indicative ut means “as” or “when”.)", "531")


# "ut" with these is nearly always "as": ut dixi, ut videtur, ut solet
SAYING = {"dico", "scio", "uideo", "uideor", "soleo", "opinor", "puto", "credo", "arbitror", "spero", "audio", "fero", "aio",
          "sum", "possum", "uolo", "consueo", "consuesco", "intellego", "decet", "placeo", "existimo", "fio", "accido",
          "trado", "scribo", "doceo", "narro", "inquam", "reor", "memoro", "appareo", "constat", "contingo", "nolo", "malo"}
LIKE = {"sicut", "aeque", "item", "similiter", "aliter", "simul", "statim", "quisque", "ceu", "sic"}


def latin_moods(s: Sentence):
    """rogat ut venit: ut after a verb of asking, with an indicative."""
    for w in s.words:
        if bare(w.form) not in ("ut", "ne", "uti") or w.pos == "PART":
            continue
        v = verb_after(s, w.i)
        if v is None or not v.fin or any(m == "s" for _, _, m in v.fin):
            continue
        before = s.words[max(0, w.i - 8):w.i]
        ask = next((x for x in reversed(before) if x.lkey in UT_VERBS or bare(x.form) in SO), None)
        if ask is None or any(x.d.get("Mood") == "Sub" for x in s.words[w.i:]) or s.broken(w.i, v.i):
            continue
        if bare(ask.form) in SO and v.lkey in SAYING - {"possum", "sum", "uideo", "fio"}:
            continue                                        # ita est ut dicis
        more = "" if bare(w.form) == "ne" else " (With the indicative ut means “as” or “when”.)"
        yield Finding("mood", CHECK, (w.i, v.i),
                      f"After «{ask.form}», «{w.form}» takes the subjunctive, but «{v.form}» is {mood_names(v)}.{more}",
                      "537" if bare(ask.form) in SO else "563")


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
