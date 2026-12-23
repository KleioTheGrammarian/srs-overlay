"""Greek text helpers: normalising, matching keys, Beta Code, tokenising,
and pulling a dictionary headword out of a flashcard front.

Standard library only, so the text-import tool can use it from any Python.
"""
from __future__ import annotations

import functools
import re
import unicodedata

from scriptorium.lang.latin import FOLD

ACUTE, GRAVE, CIRCUMFLEX = "́", "̀", "͂"
SMOOTH, ROUGH, DIAERESIS, IOTA_SUB = "̓", "̔", "̈", "ͅ"
MACRON, BREVE = "̄", "̆"
ACCENTS = {ACUTE, GRAVE, CIRCUMFLEX}
ELISION = "’"                       # one apostrophe for all elided forms
APOSTROPHES = "'ʼ᾽᾿’"

GREEK_LETTER = "Ͱ-Ͽἀ-῿"
WORD_RE = re.compile(rf"[{GREEK_LETTER}][{GREEK_LETTER}̀-ͯ]*(?:[{APOSTROPHES}](?![{GREEK_LETTER}]))?")
LETTER = re.compile(f"[{GREEK_LETTER}]")


def is_greek(text: str) -> bool:
    """Whether there's a Greek letter anywhere in the text."""
    return bool(LETTER.search(text))


def nfc(s: str) -> str:
    """The text with each letter and its accents as one character (NFC), as everything here is kept and
    compared."""
    return unicodedata.normalize("NFC", s)


def fix_elision(word: str) -> str:
    """A word with whatever apostrophe it ends in made the one the app uses (δ' → δ’). A lone apostrophe is
    left as it is."""
    if word and word[-1] in APOSTROPHES and len(word) > 1:
        return word[:-1] + ELISION
    return word


@functools.lru_cache(maxsize=1 << 16)           # (a text's words are the same few thousand over and over)
def match_key(word: str) -> str:
    """Key for matching the same word across sources: lower case, grave → acute,
    no macrons/breves, only the first acute kept (ἄνθρωπός → ἄνθρωπος), final ς."""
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
    """No diacritics at all, lower case, σ for every sigma: λύω → λυω."""
    d = unicodedata.normalize("NFD", fix_elision(word).lower())
    s = "".join(ch for ch in d if not unicodedata.combining(ch))
    # Latin letters in it are folded the Latin way too, so mixed text (a grammar
    # section) and a query typed in English or Latin compare alike
    return s.replace("ς", "σ").rstrip(ELISION).translate(FOLD)


sort_key = bare             # alphabetical order takes no notice of the marks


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


# ---------------------------------------------------------------- parses (parses.py)

# the tense a UD tense and aspect make
TENSES = {("Past", "Imp"): "imperfect", ("Past", "Perf"): "aorist", ("Past", None): "aorist",
          ("Pres", "Perf"): "perfect", ("Fut", "Perf"): "future perfect"}
POS_NAMES: dict[str, str] = {}          # parts of speech it calls something else than parses.POS_LABELS
CASES = ("Nom", "Gen", "Dat", "Acc", "Voc")     # in the order a grammar lists them
# what else a parse can be asked for (parses.can_ask): _ for a space
ASKS = {"tense": "present imperfect future aorist perfect pluperfect future_perfect", "mood": "Ind Sub Opt Imp Inf Part Gdv",
        "voice": "Act Mid Pass", "number": "Sing Dual Plur"}


# ---------------------------------------------------------------- names (texts/names.py)

# how a name can end in its other cases and dialects, by how it ends in the nominative, without marks
_NAME_ENDINGS = [
    ("ευσ", "εωσ ει εα ευ εισ εων ευσι ευσιν εασ ησ ηοσ ηι ηα ηεσ ηων ηασ εοσ εεσ"),
    ("ουσ", "ου ουν ουντοσ ουντι ουντα οδοσ οδι οδα"),
    ("οσ", "ου οιο ω ον ε οι ων οισ οισι οισιν ουσ"), ("ον", "ου ω α ων οισ"),
    ("ησ", "ου η ην αο εω εα εη ει ουσ εοσ εωσ ητοσ ητι ητα ηοσ ηι ηα αι ων αισ ασ ηισι ησι εων εουσ"),
    ("ασ", "ου α αν αο αντοσ αντι αντα αδοσ αδι αδα αδεσ αδων αδασ εω αι ων αισ"),
    ("ισ", "ι ιν ιοσ ιδοσ ιδι ιδα ιδεσ ιδων ιδασ εωσ ει ιεσ ιασ ιων ιτοσ ιτι ιτα ινοσ ινι ινα"),
    ("υσ", "υοσ υι υν υεσ υων"), ("αι", "ων αισ ασ αων ησι"), ("οι", "ων οισ ουσ οισι οισιν"),
    ("εσ", "ων ασ σι"), ("αν", "ανοσ ανι ανα ανεσ ανων"),
    ("ων", "ωνοσ ωνι ωνα ωνεσ ωνων ωνασ ονοσ ονι ονα οντοσ οντι οντα ωντοσ ωντι ωντα ωσ ω ον"),
    ("ωρ", "οροσ ορι ορα ορ"), ("ηρ", "ηροσ ηρι ηρα εροσ ερι ερα ροσ ρι ρα ερ"),
    ("ξ", "κοσ κι κα κεσ κων κασ ξι ξιν γοσ γι γα γεσ γων γασ χοσ χι χα χεσ χων χασ κτοσ κτι κτα"),
    ("ψ", "ποσ πι πα πεσ πων πασ βοσ βι βα"), ("α", "ασ αν ησ η ην αι ων αισ"), ("η", "ησ ην ηι"), ("ω", "ουσ οι ω οα"),
]
_OF_A_PLACE = ("ιοσ", "ικοσ", "ανοσ", "ηνοσ", "ινοσ")          # an adjective, so feminine too


def name_forms(name: str) -> set[str]:
    """How a name can look in its other cases, or cut short before a vowel (Ἀντίλοχʼ), without marks: Ξενοφῶν →
    {ξενοφωντοσ, ξενοφωντι, …}. By its ending alone, so some of them don't exist."""
    b = bare(name)
    end, others = next((x for x in _NAME_ENDINGS if b.endswith(x[0])), ("", ""))
    stem = b[:len(b) - len(end)]
    forms = [stem + o for o in others.split() + ("α ασ αν η ησ ην αι αισ".split() if b.endswith(_OF_A_PLACE) else [])]
    short = [f[:-1] for f in forms if f[-1] in "αε"] + [stem]
    return {*forms, *(f for f in short if len(f) > 3)} if end else set()


def spelled_out(form: str, after: str) -> str:
    """The name an abbreviation in a text stands for, by what comes after it. Greek texts have none."""
    return ""


def numeral(form: str) -> int | None:
    """The number a word is, written in letters. (Greek's have a mark, ιβʹ, and texts hardly any.)"""
    return None
