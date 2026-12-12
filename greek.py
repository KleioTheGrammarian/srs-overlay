"""Greek text helpers: normalising, matching keys, Beta Code, tokenising,
and pulling a dictionary headword out of a flashcard front.

Standard library only, so the text-import tool can use it from any Python.
"""
from __future__ import annotations

import re
import unicodedata

import latin

ACUTE, GRAVE, CIRCUMFLEX = "́", "̀", "͂"
SMOOTH, ROUGH, DIAERESIS, IOTA_SUB = "̓", "̔", "̈", "ͅ"
MACRON, BREVE = "̄", "̆"
ACCENTS = {ACUTE, GRAVE, CIRCUMFLEX}
ELISION = "’"                       # one apostrophe for all elided forms
APOSTROPHES = "'ʼ᾽᾿’"

GREEK_LETTER = "Ͱ-Ͽἀ-῿"
WORD_RE = re.compile(rf"[{GREEK_LETTER}][{GREEK_LETTER}̀-ͯ]*(?:[{APOSTROPHES}](?![{GREEK_LETTER}]))?")
_GREEK_CH = re.compile(f"[{GREEK_LETTER}]")


def is_greek(text: str) -> bool:
    return bool(_GREEK_CH.search(text))


def lang_of(word: str) -> str:
    """'grc' for a word in Greek letters, 'la' for one in Latin letters."""
    return "grc" if _GREEK_CH.search(word) else "la"


def lang_of_urn(urn: str) -> str:
    """'urn:cts:latinLit:phi0690.phi003' → 'la'; Greek otherwise."""
    return "la" if ":latinLit:" in (urn or "") else "grc"


def word_re(lang: str):
    """The pattern a word of the language matches."""
    return latin.WORD_RE if lang == "la" else WORD_RE


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def fix_elision(word: str) -> str:
    if word and word[-1] in APOSTROPHES and len(word) > 1:
        return word[:-1] + ELISION
    return word


def match_key(word: str) -> str:
    """Key for matching the same word across sources: lower case, grave → acute,
    no macrons/breves, only the first acute kept (ἄνθρωπός → ἄνθρωπος), final ς.
    A word in Latin letters gets the Latin key (latin.match_key: amō, Amo → amo)."""
    if not _GREEK_CH.search(word):
        return latin.match_key(word)
    word = fix_elision(word.strip())
    d = unicodedata.normalize("NFD", word.lower())
    out, seen_accent = [], False
    for ch in d:
        if ch in (MACRON, BREVE):
            continue
        if ch == GRAVE:
            ch = ACUTE
        if ch in (ACUTE, CIRCUMFLEX):
            if seen_accent:
                continue
            seen_accent = True
        out.append(ch)
    s = nfc("".join(out))
    s = re.sub(r"[0-9]+$", "", s)                     # homograph numbers
    return re.sub("σ$", "ς", s.replace("ς", "σ"))


def bare(word: str) -> str:
    """No diacritics at all, lower case, σ for every sigma: λύω → λυω.
    Latin letters: latin.bare (also u for v, i for j)."""
    if not _GREEK_CH.search(word):
        return latin.bare(word)
    d = unicodedata.normalize("NFD", fix_elision(word).lower())
    s = "".join(ch for ch in d if not unicodedata.combining(ch))
    # Latin letters in it are folded the Latin way too, so mixed text (a grammar
    # section) and a query typed in English or Latin compare alike
    return s.replace("ς", "σ").rstrip(ELISION).translate(latin.FOLD)


def sort_key(text: str) -> str:
    """Alphabetical order for names and titles in either alphabet (v stays after u)."""
    return bare(text) if _GREEK_CH.search(text) else latin.sort_key(text)


def tokenize(text: str):
    """Yield (start, end, word) for each Greek word in text."""
    for m in WORD_RE.finditer(text):
        yield m.start(), m.end(), m.group()


# ---------------------------------------------------------------- Beta Code

_BETA_LETTERS = {
    "a": "α", "b": "β", "g": "γ", "d": "δ", "e": "ε", "z": "ζ", "h": "η", "q": "θ",
    "i": "ι", "k": "κ", "l": "λ", "m": "μ", "n": "ν", "c": "ξ", "o": "ο", "p": "π",
    "r": "ρ", "s": "σ", "t": "τ", "u": "υ", "f": "φ", "x": "χ", "y": "ψ", "w": "ω",
    "v": "ϝ",
}
_BETA_MARKS = {")": SMOOTH, "(": ROUGH, "/": ACUTE, "\\": GRAVE, "=": CIRCUMFLEX,
               "+": DIAERESIS, "|": IOTA_SUB, "_": MACRON, "^": BREVE}
_BETA_PUNCT = {":": "·", ";": ";", "'": ELISION, "-": "-"}
_MARK_ORDER = [MACRON, BREVE, DIAERESIS, SMOOTH, ROUGH, ACUTE, GRAVE, CIRCUMFLEX, IOTA_SUB]


def beta_to_unicode(s: str) -> str:
    """Convert Perseus Beta Code (as used in the LSJ files) to Unicode Greek."""
    out: list[str] = []
    i, n = 0, len(s)
    s_low = s
    while i < n:
        ch = s_low[i]
        if ch == "*":                               # capital: *)/a  → Ἄ
            j = i + 1
            marks = []
            while j < n and s_low[j] in _BETA_MARKS:
                marks.append(_BETA_MARKS[s_low[j]])
                j += 1
            if j < n and s_low[j].lower() in _BETA_LETTERS:
                base = _BETA_LETTERS[s_low[j].lower()].upper()
                j += 1
                while j < n and s_low[j] in _BETA_MARKS:
                    marks.append(_BETA_MARKS[s_low[j]])
                    j += 1
                out.append(base + "".join(sorted(marks, key=_MARK_ORDER.index)))
                i = j
                continue
            i += 1
            continue
        low = ch.lower()
        if low in _BETA_LETTERS:
            base = _BETA_LETTERS[low]
            j = i + 1
            if low == "s" and j < n and s_low[j] in "123":   # explicit sigma forms
                base = {"1": "σ", "2": "ς", "3": "ϲ"}[s_low[j]]
                j += 1
            marks = []
            while j < n and s_low[j] in _BETA_MARKS:
                marks.append(_BETA_MARKS[s_low[j]])
                j += 1
            out.append(base + "".join(sorted(marks, key=_MARK_ORDER.index)))
            i = j
            continue
        out.append(_BETA_PUNCT.get(ch, ch))
        i += 1
    text = nfc("".join(out))
    # final sigma: σ at the end of a word
    return re.sub(rf"σ(?![{GREEK_LETTER}̀-ͯ])", "ς", text)


# ---------------------------------------------------------------- card fronts

ARTICLES = {"ὁ", "ἡ", "τό", "τὸ", "οἱ", "αἱ", "τά", "τὰ", "τώ", "ὦ"}


def headword_from_card(front: str) -> tuple[str | None, list[str]]:
    """Pull the dictionary headword out of a card front.

    'ὁ ἀγρός' → ἀγρός;  'βλάπτω, βλάψω, ἔβλαψα' → βλάπτω;  'δεξιός, -ά, -όν' → δεξιός;
    'ἐστί(ν)' → ἐστί with variants [ἐστί, ἐστίν];  'ἐν ταῖς Ἀθήναις' → None (a phrase).
    Returns (headword or None, spelling variants).
    """
    text = nfc(front.split("\n")[0])
    variants_suffix = []
    m = re.search(rf"([{GREEK_LETTER}̀-ͯ]+)\(([{GREEK_LETTER}]{{1,2}})\)", text)
    if m:                                        # movable letters: ἐστί(ν), πάρεστι(ν)
        variants_suffix = [m.group(2)]
        text = text[:m.start()] + m.group(1) + text[m.end():]
    text = re.sub(r"\([^)]*\)", " ", text)       # (+dat.), (impers.)
    text = re.sub(r"\+\s*\w+\.?", " ", text)      # + acc.
    arts = "|".join(sorted(ARTICLES, key=len, reverse=True))
    text = re.sub(rf"^\s*(?:(?:{arts})\s*/\s*)+", "", text)   # 'ὁ / ἡ παῖς'
    text = text.split(",")[0].split("/")[0].split("...")[0].split("…")[0]
    text = re.sub(r"[;·.!?:\"“”]", " ", text)
    words = [w for _, _, w in tokenize(text)]
    while len(words) > 1 and words[0] in ARTICLES:
        words = words[1:]
    if len(words) != 1:
        return None, []
    head = words[0]
    return head, [head] + [head + suf for suf in variants_suffix]


# ---------------------------------------------------------------- morphology labels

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
    "Case": {"Nom": "nominative", "Gen": "genitive", "Dat": "dative", "Acc": "accusative",
             "Voc": "vocative", "Abl": "ablative", "Loc": "locative"},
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


def describe_morph(pos: str, feats: str, lang: str = "grc") -> str:
    """'VERB', 'Mood=Ind|Number=Sing|Person=3|Tense=Past|Voice=Act'
    → 'verb · imperfect/aorist indicative active, 3rd singular'. Latin has no
    aorist: its past + perfect aspect is the perfect."""
    d = dict(p.split("=", 1) for p in feats.split("|") if "=" in p)
    words = []
    tense, aspect = d.get("Tense"), d.get("Aspect")
    for k in _ORDER:
        if k in d and d[k] in _MORPH_LABELS.get(k, {}):
            label = _MORPH_LABELS[k][d[k]]
            if k == "Aspect" and tense:
                continue
            if k == "Tense" and lang == "la":
                label = {("Past", "Imp"): "imperfect", ("Past", "Perf"): "perfect", ("Past", None): "perfect",
                         ("Pres", "Perf"): "perfect", ("Fut", "Perf"): "future perfect",
                         ("Pqp", "Perf"): "pluperfect"}.get((tense, aspect), label)
            elif k == "Tense":      # Greek tenses from UD tense + aspect
                label = {("Past", "Imp"): "imperfect", ("Past", "Perf"): "aorist", ("Past", None): "aorist",
                         ("Pres", "Perf"): "perfect", ("Fut", "Perf"): "future perfect"
                         }.get((tense, aspect), label)
            words.append(label)
    pos_label = "adjective" if pos == "DET" and lang == "la" else POS_LABELS.get(pos, pos.lower())
    if not words:
        return pos_label
    return f"{pos_label} · {' '.join(words)}" if pos_label else " ".join(words)
