"""Rules for Greek and Latin alike: prepositions, subjects and verbs, objects, infinitives, relatives."""
from __future__ import annotations

import re

from scriptorium.grammar.links import CASES_OF
from scriptorium.lang.greek import APOSTROPHES
from scriptorium.lang.languages import bare, match_key
from scriptorium.production.model import (CASE_NAMES, CHECK, GENDER_NAMES, MISTAKE, NUMBER_NAMES, PERSON_NAMES,
                                          Finding, Sentence, Word, adjective, agree, cng_of, disagreement, form_names,
                                          is_article, noun, phrase, verb_after, verb_names)
from scriptorium.production.words import (ARTICLE, COPULA, DATIVE_VERBS, EACH, GENITIVE_VERBS, MOTION,
                                          NEEDS_INFINITIVE, PERSONAL, PREDICATE_POSITION, RELATIVES, WHO,
                                          WITH_SUBJUNCTIVE, keys)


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
        if is_article(n) and lang == "grc":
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
        if any(x.cases & takes and not is_article(x) and x.pos not in ("ADP", "VERB", "AUX") for x in after):
            continue                                        # ἐν Ἀθηναίων πόλει: the genitive hangs on what follows
        name = f"«{w.form}»"
        house = cases == {"Gen"} and w.lkey in keys("ἐν εἰς") and head.form[:1].isupper()       # ἐν Ἅιδου
        level = CHECK if house or not own or cases == {"Gen"} and after and after[0].pos not in ("VERB", "AUX") else MISTAKE
        want = " or ".join(CASE_NAMES[c] for c in CASE_NAMES if c in takes)
        what = shown if not is_article(shown) or not own else head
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
    from scriptorium.grammar.rules import PREPOSITIONS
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
        if lang == "la" and len(s.words) <= 8 and len(s.finite) == 1 and nom and w.i < v.i and any(
                x.i != w.i and noun(x) and x.cases == {"Acc"} and x.dep.startswith("obj") for x in s.words):
            left = {x for x in mine if x[0] != "Acc"}       # milites urbem oppugnavit: it has its object already
            loose, mine = loose or left != mine, left
        article = lang == "grc" and w.i and is_article(s.words[w.i - 1])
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


WHERE = {"domi", "humi"}         # places, though the tables have domi as a plural of domus too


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
        if subj is None or not noun(subj) or bare(subj.form) in WHERE or s.broken(p.i, subj.i) or \
                "Nom" not in {c for c, _, _ in phrase(s, subj)} \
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
        unlike = w.d.get("Case") != "Acc" and not (lang == "la" and w.dep == "obj")       # utimur arma, taken for a nominative
        if v.pos not in ("VERB", "AUX") or "Acc" not in w.cases or unlike:
            continue
        if lang == "grc" and not (w.i and is_article(s.words[w.i - 1])) or lang == "la" and "n" not in w.kinds:
            continue                                # τοῦτο, τἆλλα and the like can be accusative with any verb
        if any(s.words[k].dep in ("case", "mark") for k in s.kids.get(w.i, [])):
            continue
        for verbs, case, ref in tables:
            obeys = case == "Dat" and lang == "grc" and v.lkey == match_key("πείθω") and v.d.get("Voice") in ("Mid", "Pass")
            meant = v.lemma if v.lkey in verbs else _other_verb(s, v, verbs) if lang == "la" else None
            cases = w.cases
            if lang == "la" and w.dep == "obj" and w.d.get("Case") == "Acc":        # castra, not a form of castra, castrae
                cases = {x[0] for l, t in w.readings if match_key(l) == w.lkey for x in cng_of(t)} or cases
            if meant is None and not obeys or case in cases:
                continue
            if v.lkey == "impero" and w.lkey not in PEOPLE:
                continue                                # obsides imperat: what's demanded is accusative
            if lang == "grc" and case == "Gen" and v.lkey == match_key("ἄρχω") and v.d.get("Voice") not in ("Act", None):
                continue
            if v.d.get("VerbForm") == "Inf" or lang == "la" and any(x.d.get("VerbForm") == "Inf" for x in s.words):
                continue                            # it can be the infinitive's subject
            named = "πείθομαι" if obeys else meant
            other = "" if obeys or v.lkey in verbs else f" (It can also be the subjunctive of {v.lemma}, “let …”.)"
            yield Finding("object", CHECK, (v.i, w.i),
                          f"«{v.form}» ({named}) usually has its object in the {CASE_NAMES[case]}, but "
                          f"«{w.form}» is {CASE_NAMES['Acc']}.{other}", ref)


def _other_verb(s: Sentence, v: Word, verbs: set) -> str | None:
    """patrem paret: read as a subjunctive, "let him prepare", when nothing in the sentence asks for
    one. The headword of a verb in the list that has the same form in the indicative (pareo)."""
    if len(s.finite) != 1 or {t[4:5] for l, t in v.readings if match_key(l) == v.lkey and t[:1] == "v"} != {"s"} or any(
            x.pos == "SCONJ" or bare(x.form) in ("ut", "ne", "utinam", "cum", "si", "nisi") for x in s.words[:v.i]):
        return None
    return next((l for l, t in v.readings if match_key(l) in verbs and t[:1] == "v" and t[4:5] == "i"), None)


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
                "PRON", "DET", "PROPN", "ADJ")) and not is_article(x) and not any(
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
    verbs = s.finite or [w.i for w in s.words if w.fin and s.lang == "grc"]     # μισοῦσιν was read as a participle
    if len(verbs) != 1:
        return
    v = s.words[verbs[0]]
    if v.lkey in COPULA or v.lkey in ("sum", "fio", "maneo", "euado", "existo", "nascor", "uideor") or v.d.get("Voice") in ("Pass", "MidPass") or v.lkey in NEEDS_INFINITIVE:
        return
    nothing_else = s.lang == "la" and len(s.words) <= 6 and v.lkey in LATIN_TRANSITIVE and not any(
        "Acc" in x.cases for x in s.words)                  # puer equus videt
    nouns = []
    for w in s.words:
        sure = s.lang == "la" and w.dep.startswith("nsubj") and w.head == v.i and "Nom" in w.cases and len(s.words) <= 8 \
            and w.d.get("Case") != "Acc"
        if not noun(w) or not w.cng or not sure and not {c for c, _, _ in phrase(s, w)} <= {"Nom", "Voc"}:
            continue
        if s.lang == "grc" and not (w.i and is_article(s.words[w.i - 1]) and "Nom" in s.words[w.i - 1].cases):
            continue
        nouns.append(w)
    for a, b in zip(nouns, nouns[1:]):
        between = s.words[a.i + 1:b.i]
        if b.i + 1 < len(s.words) and s.words[b.i + 1].key in AND:
            continue                                        # senatus populusque
        if s.broken(a.i, b.i) or any(x.pos in ("CCONJ", "PART", "SCONJ", "PUNCT") or x.d.get("VerbForm") == "Part"
                                     or x.lkey in RELATIVES or bare(x.form) in ("ωσ", "ωσπερ", "η", "ut", "quam")
                                     and not is_article(x) for x in between):
            continue
        if "PROPN" in (a.pos, b.pos) or any(x.form[:1].isupper() and x.i for x in (a, b)) or \
                "appos" in (a.dep, b.dep) and not nothing_else:
            continue                                        # Σωκράτης ὁ φιλόσοφος, Cicero consul
        same = agree({x for x in a.cng if x[0] == "Nom"}, {x for x in b.cng if x[0] == "Nom"})
        both = a.dep.startswith("nsubj") and b.dep.startswith("nsubj") and a.head == b.head
        if same and b.i - a.i <= (2 if s.lang == "grc" else 1) and not both and not nothing_else:
            continue                                        # one in apposition to the other
        yield Finding("two subjects", CHECK, (a.i, b.i),
                      f"«{a.form}» and «{b.form}» are both nominative. If one of them is the object of «{v.form}», it "
                      "needs another case, usually the accusative.", "1553" if s.lang == "grc" else "387")
        return


def absolutes(s: Sentence):
    """τοῦ διδασκάλου λέγων, οἱ μαθηταὶ ἀκούουσιν; urbe captam, hostes fugerunt: a noun and a
    participle set off by a comma, where only one of the two has the case of an absolute."""
    case, name, ref = ("Gen", "genitive", "2070") if s.lang == "grc" else ("Abl", "ablative", "419")
    start = 0
    for end in range(len(s.words)):
        if not s.stop(end):
            continue
        part, start = s.words[start:end + 1], end + 1
        rest = [x for x in s.words if x not in part and not re.search(r"[·:;]", "".join(
            s.gap[min(x.i, part[0].i):max(x.i, part[-1].i)]))]
        if not 2 <= len(part) <= 6 or not any(
                x.is_finite or x.pos in ("VERB", "AUX") and x.d.get("VerbForm", "Fin") == "Fin" for x in rest) or any(
                x.pos in ("ADP", "SCONJ") or x.is_finite or x.d.get("VerbForm") == "Inf" or x.lkey in RELATIVES for x in part):
            continue
        parts = [x for x in part if "t" in x.kinds and x.d.get("VerbForm") == "Part"]
        if not parts and s.lang == "la" and len(part) == 2 and part[0].pos == "PROPN":
            parts = [x for x in part[1:] if x.lkey in OFFICES]                          # Cicerone consule
        named = [x for x in part if x not in parts and x.cng and not is_article(x) and x.pos not in (
            "ADV", "PART", "CCONJ")]
        nouns = [x for x in named if noun(x)] or [x for x in named if x.pos in ("PRON", "DET") or
                                                  x.i and is_article(s.words[x.i - 1])]         # τῶν πολεμίων
        if len(parts) != 1 or len(nouns) != 1:
            continue
        p, n = parts[0], nouns[0]
        can = phrase(s, n)
        cases = {c for c, _, _ in can}
        if agree(can, p.cng) or case not in cases | p.cases or any(not agree(x.cng, can, False) for x in named) or \
                s.lang == "grc" and {case} not in (cases, p.cases) or any(
                is_article(x) and x.i + 1 != n.i and agree(x.cng, p.cng) for x in part):         # τοὺς αὐτοῦ ἀκούσαντας
            continue
        # it may go with a word outside (τοῦ διδασκάλου ἀκούων, ὁ μαθητὴς …), or with a subject that isn't said
        others = [x for x in rest if x.cng and not is_article(x) and x.pos not in ("ADP", "ADV")]
        near = 2 if s.lang == "grc" else 1                  # the noun may have an article before it
        if any(agree(p.cng, y) and (x.i < n.i or x.i - part[-1].i <= near or any(c == "Nom" for c, _, _ in y & p.cng))
               for x in others for y in [_here(s, x)]):
            continue
        if any(c == "Nom" and g != "n" for c, _, g in p.cng) and not any(
                "Nom" in x.cases and x.d.get("Case") == "Nom" for x in others):
            continue
        sure = len(s.words) <= 12 and abs(n.i - p.i) <= 2 and (case not in p.cases or case in {c for c, _, _ in can})
        yield Finding("absolute", MISTAKE if sure else CHECK, (n.i, p.i),
                      f"If «{n.form}» and «{p.form}» are {'a' if case == 'Gen' else 'an'} {name} absolute, both have to "
                      f"be {name} and agree: {disagreement(p, n)}.", ref)


OFFICES = {"consul", "praetor", "dux", "rex", "imperator", "auctor", "princeps", "iudex", "tribunus", "legatus", "censor"}


def _here(s: Sentence, w: Word) -> set:
    """What a word can be, or only the nominative if it's read as the subject, the accusative as the object."""
    mine = phrase(s, w)
    case = {"nsubj": "Nom", "obj": "Acc"}.get(w.dep.partition(":")[0])
    return {x for x in mine if x[0] == case} or mine if case and w.d.get("Case") == case else mine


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
        if any(mine & {(x, g) for _, x, g in w.cng} and not is_article(w) for w in near) or s.stop(i - 1) and s.lang == "grc":
            continue
        v = verb_after(s, i)
        if v is None:
            continue
        say = lambda x: " or ".join(dict.fromkeys(f"{GENDER_NAMES[g]} {NUMBER_NAMES[u]}" for u, g in sorted(  # noqa: E731
            x, key=lambda y: (y[0] != "s", "mfn".index(y[1])))))
        yield Finding("relative", CHECK, (i, n.i),
                      f"«{r.form}» is {say(mine)}. If it refers to «{n.form}», which is {say(theirs)}, it should have "
                      "the same gender and number.", "2501" if s.lang == "grc" else "305")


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


LATIN_DATIVE = {"noceo", "credo", "faueo", "parco", "pareo", "placeo", "persuadeo", "studeo", "impero", "ignosco",
                "inuideo", "seruio", "resisto", "nubo", "displiceo", "obsto", "medeor", "irascor", "diffido", "confido",
                "indulgeo", "subuenio", "obtempero", "oboedio", "satisfacio", "suscenseo", "maledico", "benedico"}
LATIN_ABLATIVE = {"utor", "fruor", "fungor", "uescor", "abutor", "perfungor", "defungor", "perfruor", "potior"}
LATIN_NEEDS_INFINITIVE = {"uolo", "nolo", "malo", "possum", "debeo", "soleo", "cupio", "incipio", "coepi", "audeo",
                          "conor", "licet", "oportet", "statuo", "constituo"}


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
