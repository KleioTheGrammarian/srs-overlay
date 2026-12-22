"""The gloss under a sentence: each word's form in words, and what it does there."""
from __future__ import annotations

from scriptorium.lang.languages import match_key
from scriptorium.lang.lemmafix import feats_string, tag_feats
from scriptorium.lang.parses import describe_morph
from scriptorium.production.model import CASE_NAMES, GENDER_NAMES, NUMBER_NAMES, Sentence, Word
from scriptorium.production.words import ARTICLE, PERSONAL

SHORT = {"nominative": "nom.", "genitive": "gen.", "dative": "dat.", "accusative": "acc.", "vocative": "voc.",
         "ablative": "abl.", "locative": "loc.", "singular": "sg.", "plural": "pl.", "dual": "du.", "masculine": "m.",
         "feminine": "f.", "neuter": "n.", "present": "pres.", "imperfect": "impf.", "future": "fut.", "aorist": "aor.",
         "perfect": "perf.", "pluperfect": "plup.", "indicative": "ind.", "subjunctive": "subj.", "optative": "opt.",
         "imperative": "imper.", "infinitive": "inf.", "participle": "ptcp.", "active": "act.", "middle": "mid.",
         "passive": "pass.", "middle/passive": "mid./pass.", "comparative": "comp.", "superlative": "superl.",
         "gerundive": "gerundive", "gerund": "gerund", "supine": "supine"}
KIND = {"PRON": "pronoun", "PART": "particle", "ADP": "preposition"}
# what the models call a determiner: a word of its own if it's here, "" for all the others
DETERMINER = {"grc": {match_key("ὁ"): "article", "": "pronoun"}, "la": {"": "adjective"}}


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
    if w.pos == "DET":
        return DETERMINER[lang].get(w.lkey) or DETERMINER[lang][""], text
    return KIND.get(w.pos) or describe_morph(w.pos, "", lang), text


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
    if w.key in ARTICLE:
        rows = [("ὁ", f"{CASE_NAMES[c]} {GENDER_NAMES[g]} {NUMBER_NAMES[n]}") for c, n, g in
                sorted(ARTICLE[w.key], key=lambda x: (x[1] != "s", list(CASE_NAMES).index(x[0]), "mfn".index(x[2])))]
    elif w.key in PERSONAL:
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
