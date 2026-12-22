"""Rules for Greek alone: the article, the moods, where words stand, elision and accents."""
from __future__ import annotations

import re
import unicodedata

from scriptorium.lang.greek import ACUTE, APOSTROPHES, GRAVE, ROUGH, SMOOTH
from scriptorium.lang.languages import bare, match_key
from scriptorium.production.accents import letters, marks, with_acute, with_grave
from scriptorium.production.model import (CHECK, MISTAKE, Finding, Sentence, Word, adjective, agree, case_number,
                                          disagreement, is_article, mood_names, noun, phrase, verb_after)
from scriptorium.production.words import (ARTICLE, COPULA, DEMONSTRATIVE, ENCLITIC_BARE, PERSONAL, PREDICATE_POSITION,
                                          PURPOSE, REFLEXIVE, RELATIVES, WITH_SUBJUNCTIVE, keys)


def _later(s: Sentence, i: int, j: int) -> bool:
    """Does a word a little after j agree with the article i? (τοῦ τὴν πόλιν φυλάττοντος)"""
    return any(agree(s.words[i].cng, w.cng) and not is_article(w) for w in s.words[j + 1:j + 7])


def _infinitive_ahead(s: Sentence, i: int) -> bool:
    """τὸ … λέγειν: an article with an infinitive further on."""
    return ("Nom", "s", "n") in s.words[i].cng and any(w.d.get("VerbForm") == "Inf" for w in s.words[i + 1:i + 10]) \
        or s.words[i].key in keys("τοῦ τῷ") and any(w.d.get("VerbForm") == "Inf" for w in s.words[i + 1:i + 10])


def articles(s: Sentence):
    """τοῖς μαθητάς: an article and the noun straight after it."""
    for i in range(len(s.words) - 1):
        a, n = s.words[i], s.words[i + 1]
        if not is_article(a) or s.stop(i) or is_article(n) or not n.cng:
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
        if w.lkey in DEMONSTRATIVE and is_article(a) and noun(n) and agree(a.cng, n.cng) and not s.broken(w.i, n.i) and \
                case_number(w.cng) & case_number(phrase(s, n)) and not agree(w.cng, phrase(s, n)) and \
                {g for _, _, g in w.cng} != {"n"} and not bare(w.form).startswith(("ταυτα", "τουτο", "εκεινα", "ταδε")):
            yield Finding("adjective", CHECK, (w.i, n.i),
                          f"If «{w.form}» goes with «{n.form}», they don't agree: {disagreement(w, n)}.", "1020")


def adjectives(s: Sentence):
    """An adjective straight before or after its noun, with no article between."""
    for w in s.words:
        if w.dep not in ("amod", "det", "nummod", "nmod") or w.head is None or abs(w.head - w.i) != 1 or is_article(w):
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
        if any(agree(w.cng, x.cng) for x in s.words if x.i not in (w.i, n.i) and not is_article(x)):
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
                is_article(s.words[w.i + 1]):
            continue
        yield Finding("adjective", CHECK, (w.i, n.i),
                      f"If «{w.form}» describes «{n.form}», they don't agree: {disagreement(w, n)}.", "1020")


def moods(s: Sentence):
    """ἐάν and ὅταν with an indicative, ἵνα with one, εἰ with a subjunctive."""
    for w in s.words:
        k = match_key(w.form)
        if k in WITH_SUBJUNCTIVE or k in PURPOSE:
            v = verb_after(s, w.i)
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
                              f"«{w.form}» takes the subjunctive, but «{v.form}» is {mood_names(v)}.",
                              "2323" if bare(k) in ("εαν", "ην") else "2401")
        elif k == match_key("εἰ") and not w.dep.startswith("advmod"):
            v = verb_after(s, w.i)
            if v is None or {m for _, _, m in v.fin} != {"s"} or s.broken(w.i, v.i):
                continue
            if any(bare(x.form) in ("αν", "κε", "κεν", "κ") for x in s.words[w.i:v.i]):
                continue
            yield Finding("mood", CHECK, (w.i, v.i),
                          f"«{w.form}» takes the indicative or the optative; with the subjunctive «{v.form}» Attic has "
                          "ἐάν.", "2323")


def positions(s: Sentence):
    """ὁ ἀνὴρ ἀγαθός with another verb, οὗτος ἀνήρ without an article."""
    for i in range(1, len(s.words)):
        w = s.words[i]
        if i >= 2 and adjective(w) and w.dep in ("amod", "nmod", "xcomp") and is_article(s.words[i - 2]) and \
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
                    and not is_article(s.words[i - 1]) and not any(x.lkey == match_key("εἰμί") for x in s.words):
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


def prohibitions(s: Sentence):
    """οὐ κλέψῃς: οὐ with a subjunctive or an imperative that forbids something."""
    if s.text.rstrip()[-1:] in (";", ";", "?"):
        return
    for w in s.words[:-1]:
        if w.lkey != match_key("οὐ") and bare(w.form) not in ("ου", "ουκ", "ουχ") or s.stop(w.i):
            continue
        if any(x.pos == "SCONJ" or x.lkey in RELATIVES or x.key == match_key("μή") or bare(x.form) in SUBORDINATE
               for x in s.words[:w.i + 4]):
            continue                                        # οὐ μὴ ἔλθῃς, οὐκ οἶδα τί εἴπω
        v = next((x for x in s.words[w.i + 1:w.i + 4] if x.fin and x.is_finite), None)
        if v is None or s.broken(w.i, v.i):
            continue
        moods = {m for _, _, m in v.fin if not _unaugmented(v, m)}
        if not moods or not moods <= {"s", "m"} or not any(p == "2" and m in moods for p, _, m in v.fin) or \
                "m" not in moods and any(p == "1" for p, _, _ in v.fin):
            continue
        names = " or ".join(name for m, name in (("s", "subjunctive"), ("m", "imperative")) if m in moods)
        yield Finding("negative", MISTAKE if {m for _, _, m in v.fin} <= {"s", "m"} else CHECK, (w.i, v.i),
                      f"“Don't” is μή, not «{w.form}»: «{v.form}» is {names}.", "1840")


SUBORDINATE = {"ει", "εαν", "ην", "αν", "οταν", "ινα", "οπωσ", "ωσ", "ωστε", "οτι", "επειδαν", "κε", "κεν", "οπου", "πριν",
               "εωσ"}


def _unaugmented(v: Word, mood: str) -> bool:
    """γράφε and λῦε are in the tables as Homer's imperfects without an augment too."""
    past = [(l, t) for l, t in v.readings if t[:1] == "v" and t[4:5] == "i"]
    return mood == "i" and all(t[3:4] in ("i", "a") and bare(v.form)[:2] == bare(l)[:2] and bare(l)[0] not in "ηιυω"
                               for l, t in past)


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


def respelled(s: Sentence):
    """A form that's only known with other accents."""
    for w in s.words:
        if w.spellings and not (w.key in ARTICLE or w.key in PERSONAL or w.form[-1:] in APOSTROPHES or
                                w.form[:1].isupper()):
            yield Finding("accent", CHECK, (w.i,),
                          f"«{w.form}» isn't a form the tables have with that accent; they have "
                          f"{' or '.join(w.spellings[:3])}.")
