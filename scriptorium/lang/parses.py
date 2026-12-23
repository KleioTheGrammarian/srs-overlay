"""A word's parse in words: 'verb · aorist indicative active 3rd singular', and its case."""
from __future__ import annotations

from scriptorium.lang.languages import LANGUAGES

CASE_NAMES = {"Nom": "nominative", "Gen": "genitive", "Dat": "dative", "Acc": "accusative", "Voc": "vocative",
              "Abl": "ablative", "Loc": "locative"}
# words with no case of their own, whatever their parse says: LatinCy gives ad the case it takes
UNCASED = {"ADP", "ADV", "SCONJ", "CCONJ", "PART", "INTJ"}
_MORPH_LABELS = {
    "Tense": {"Pres": "present", "Past": "imperfect/aorist", "Fut": "future", "Pqp": "pluperfect",
              "Perf": "perfect", "Imp": "imperfect", "Aor": "aorist", "FutPerf": "future perfect"},
    "Aspect": {"Imp": "imperfect", "Perf": "perfect", "Prog": "progressive"},
    "Mood": {"Ind": "indicative", "Sub": "subjunctive", "Opt": "optative", "Imp": "imperative"},
    "VerbForm": {"Inf": "infinitive", "Part": "participle", "Ger": "gerund", "Gdv": "gerundive",
                 "Sup": "supine"},
    "Voice": {"Act": "active", "Mid": "middle", "Pass": "passive", "MidPass": "middle/passive"},
    "Person": {"1": "1st", "2": "2nd", "3": "3rd"},
    "Number": {"Sing": "singular", "Plur": "plural", "Dual": "dual"},
    "Case": CASE_NAMES,
    "Gender": {"Masc": "masculine", "Fem": "feminine", "Neut": "neuter"},
    "Degree": {"Cmp": "comparative", "Sup": "superlative"},
}
POS_LABELS = {
    "NOUN": "noun", "VERB": "verb", "AUX": "verb", "ADJ": "adjective", "ADV": "adverb",
    "PRON": "pronoun", "DET": "article", "ADP": "preposition", "CCONJ": "conjunction",
    "SCONJ": "conjunction", "PART": "particle", "INTJ": "interjection", "NUM": "numeral",
    "PROPN": "proper name", "X": "", "PUNCT": "",
}
_ORDER = ["Tense", "Aspect", "Mood", "VerbForm", "Voice", "Person", "Case", "Gender", "Number",
          "Degree"]
# the parts of speech words can be coloured as (the reader's Colours: part of speech), in the order a grammar
# takes them up; a parse's tag is in the one its label (POS_LABELS, or the language's POS_NAMES) names
WORD_CLASSES = {"NOUN": "noun", "PROPN": "proper name", "PRON": "pronoun", "ADJ": "adjective", "DET": "article",
                "NUM": "numeral", "VERB": "verb", "ADV": "adverb", "ADP": "preposition", "CONJ": "conjunction",
                "PART": "particle", "INTJ": "interjection"}
_CLASS_OF_LABEL = {label: c for c, label in WORD_CLASSES.items()}


def case_of(pos: str, feats: str) -> str:
    """The case a word is in: 'NOUN', 'Case=Gen|Number=Sing' → 'Gen'. "" for a word that has none, or whose
    parse doesn't say (the forms it could be are in different cases)."""
    if pos in UNCASED:
        return ""
    return next((p[5:] for p in feats.split("|") if p.startswith("Case=")), "")


def word_class(pos: str, lang: str = "grc") -> str:
    """The part of speech a word is coloured as, by what its parse's tag is called: 'AUX' → 'VERB', 'SCONJ' →
    'CONJ', and in Latin, which has no article, 'DET' (hic, omnis) → 'ADJ'. "" for none ('X', or no parse)."""
    label = LANGUAGES[lang].text.POS_NAMES.get(pos) or POS_LABELS.get(pos, "")
    return _CLASS_OF_LABEL.get(label, "")


def word_classes(lang: str) -> list[str]:
    """The parts of speech a language's words can be coloured as, in WORD_CLASSES' order (Latin has no article)."""
    have = {word_class(pos, lang) for pos in POS_LABELS}
    return [c for c in WORD_CLASSES if c in have]


def tense_name(d: dict[str, str], lang: str) -> str:
    """The tense that a parse's Tense and Aspect make in a language: {'Tense': 'Past', 'Aspect': 'Perf'} is the aorist in
    Greek and the perfect in Latin. "" for a parse without one."""
    tense = d.get("Tense")
    if not tense:
        return ""
    return LANGUAGES[lang].text.TENSES.get((tense, d.get("Aspect")), _MORPH_LABELS["Tense"].get(tense, ""))


# ---------------------------------------------------------------- what a parse can be asked for

ASKED = ("pos", "tense", "mood", "voice", "person", "number", "gender", "case", "degree")
ASKED_NAMES = {"pos": "Part of speech", "tense": "Tense", "mood": "Mood", "voice": "Voice", "person": "Person",
               "number": "Number", "gender": "Gender", "case": "Case", "degree": "Degree"}
_FEATURE = {"person": "Person", "number": "Number", "gender": "Gender", "case": "Case", "degree": "Degree"}
_VOICES = {"Act": ("Act",), "Mid": ("Mid", "MidPass"), "Pass": ("Pass", "MidPass")}


def can_ask(lang: str) -> dict[str, dict[str, str]]:
    """What a word's parse can be asked for in a language: {"mood": {"Sub": "subjunctive", …}, …}, in the order a grammar
    has them."""
    asks = LANGUAGES[lang].text.ASKS
    labels = {"tense": {t: t for t in asks["tense"].split()}, "voice": _MORPH_LABELS["Voice"],
              "mood": {**_MORPH_LABELS["Mood"], **_MORPH_LABELS["VerbForm"]}, "case": CASE_NAMES,
              "number": _MORPH_LABELS["Number"]}
    out = {"pos": {c: WORD_CLASSES[c] for c in word_classes(lang)}}
    for k in ASKED[1:]:
        its = labels.get(k) or _MORPH_LABELS[_FEATURE[k]]
        values = LANGUAGES[lang].text.CASES if k == "case" else asks[k].split() if k in asks else its
        out[k] = {v.replace("_", " "): its[v].replace("_", " ") for v in values}
    return out


def parse_is(pos: str, feats: str, asked: dict[str, str], lang: str) -> bool:
    """Whether a parse is what's asked for: {"mood": "Sub", "person": "3"}. A form that's middle or passive is both, and
    one that could be of two genders either."""
    d = dict(p.split("=", 1) for p in feats.split("|") if "=" in p)
    for k, v in asked.items():
        if k == "pos":
            ok = word_class(pos, lang) == v
        elif k == "tense":
            ok = tense_name(d, lang) == v
        elif k == "mood":
            form = d.get("VerbForm", "Fin")
            ok = (d.get("Mood") if form == "Fin" else form) == v
        elif k == "voice":
            ok = d.get("Voice") in _VOICES[v]
        elif k == "case":
            ok = v in case_of(pos, feats).split(",")
        else:
            ok = v in d.get(_FEATURE[k], "").split(",")
        if not ok:
            return False
    return True


_MADE_OF = [("Pres", None), ("Past", "Imp"), ("Past", "Perf"), ("Pres", "Perf"), ("Pqp", None), ("Fut", None), ("Fut", "Perf")]


def parse_asked(asked: dict[str, str], lang: str, pos: str) -> tuple[str, str]:
    """(part of speech, features) of what's asked for, as the library has parses: {"tense": "aorist", "mood": "Ind"} is
    "Aspect=Perf|Mood=Ind|Tense=Past|VerbForm=Fin". pos: the part of speech it had, kept if it's what's asked for."""
    d = {_FEATURE[k]: v for k, v in asked.items() if k in _FEATURE}
    if "tense" in asked:
        tense, aspect = next(x for x in _MADE_OF if tense_name({"Tense": x[0], **({"Aspect": x[1]} if x[1] else {})}, lang)
                             == asked["tense"])
        d.update({"Tense": tense, **({"Aspect": aspect} if aspect else {})})
    if "mood" in asked:
        finite = asked["mood"] in _MORPH_LABELS["Mood"]
        d.update({"Mood": asked["mood"], "VerbForm": "Fin"} if finite else {"VerbForm": asked["mood"]})
    if "voice" in asked:
        d["Voice"] = asked["voice"]
    want = asked.get("pos") or ("VERB" if asked.keys() & {"tense", "mood", "voice"} else "")
    if want and word_class(pos, lang) != want:
        pos = next(p for p in (want, *POS_LABELS) if word_class(p, lang) == want)
    return pos, "|".join(f"{k}={v}" for k, v in sorted(d.items()))


def asked_of(pos: str, feats: str, lang: str) -> dict[str, str]:
    """What would have to be asked for to find just this parse: the other way round from parse_asked()."""
    return {k: v for k, values in can_ask(lang).items() for v in values if parse_is(pos, feats, {k: v}, lang)
            and (k != "voice" or f"Voice={v}" in feats.split("|"))}


def describe_asked(asked: dict[str, str], lang: str) -> str:
    """{"pos": "VERB", "mood": "Sub", "tense": "aorist"} → "aorist subjunctive verb"."""
    can = can_ask(lang)
    return " ".join(can[k].get(asked[k], asked[k]) for k in (*ASKED[1:], "pos") if k in asked)


# ---------------------------------------------------------------- a parse in words

def describe_morph(pos: str, feats: str, lang: str = "grc") -> str:
    """'VERB', 'Mood=Ind|Number=Sing|Person=3|Tense=Past|Voice=Act'
    → 'verb · imperfect/aorist indicative active, 3rd singular'. Which tense a tense
    and aspect make depends on the language (its TENSES)."""
    text = LANGUAGES[lang].text
    d = dict(p.split("=", 1) for p in feats.split("|") if "=" in p)
    words = []
    tense = d.get("Tense")
    for k in _ORDER:
        if k in d and d[k] in _MORPH_LABELS.get(k, {}):
            label = _MORPH_LABELS[k][d[k]]
            if k == "Aspect" and tense:
                continue
            if k == "Tense":
                label = tense_name(d, lang)
            words.append(label)
    pos_label = text.POS_NAMES.get(pos) or POS_LABELS.get(pos, pos.lower())
    if not words:
        return pos_label
    return f"{pos_label} · {' '.join(words)}" if pos_label else " ".join(words)
