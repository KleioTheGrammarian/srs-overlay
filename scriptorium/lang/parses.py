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


def describe_morph(pos: str, feats: str, lang: str = "grc") -> str:
    """'VERB', 'Mood=Ind|Number=Sing|Person=3|Tense=Past|Voice=Act'
    → 'verb · imperfect/aorist indicative active, 3rd singular'. Which tense a tense
    and aspect make depends on the language (its TENSES)."""
    text = LANGUAGES[lang].text
    d = dict(p.split("=", 1) for p in feats.split("|") if "=" in p)
    words = []
    tense, aspect = d.get("Tense"), d.get("Aspect")
    for k in _ORDER:
        if k in d and d[k] in _MORPH_LABELS.get(k, {}):
            label = _MORPH_LABELS[k][d[k]]
            if k == "Aspect" and tense:
                continue
            if k == "Tense":
                label = text.TENSES.get((tense, aspect), label)
            words.append(label)
    pos_label = text.POS_NAMES.get(pos) or POS_LABELS.get(pos, pos.lower())
    if not words:
        return pos_label
    return f"{pos_label} · {' '.join(words)}" if pos_label else " ".join(words)
