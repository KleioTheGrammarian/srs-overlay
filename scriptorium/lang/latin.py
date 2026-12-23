"""Latin text helpers: matching keys, tokenising, enclitics and pulling a
dictionary headword out of a flashcard front.

Matching ignores what editions disagree on: macrons and other marks, capital
letters, u/v and i/j (uirum, virum and VIRVM are one word), æ/ae and œ/oe.

Standard library only, so the text-import tool can use it from any Python.
"""
from __future__ import annotations

import re
import unicodedata

# Latin-1 and Latin Extended-A/B letters (ā ē ī ō ū ă ĕ ȳ æ œ …)
LATIN_LETTER = "A-Za-zÀ-ÖØ-öø-ÿĀ-ſƀ-ɏ"
COMBINING = "̀-ͯ"
WORD_RE = re.compile(rf"[{LATIN_LETTER}][{LATIN_LETTER}{COMBINING}]*")
LATIN_WORD = WORD_RE
LETTER = re.compile(f"[{LATIN_LETTER}]")
FOLD = _FOLD = str.maketrans({"j": "i", "v": "u", "æ": "ae", "œ": "oe", "ß": "ss"})

ENCLITICS = ("que", "ne", "ue")        # as bare() spells them (-ve → -ue)
# words that only look like a word + -que, -ne or -ve
NOT_ENCLITIC = set("""
quoque itaque atque neque namque utique undique ubique usque quisque quidque
quicque cuiusque cuique quemque
uterque utraque utrumque utriusque utrique utramque utroque plerumque plerique pleraque
denique quinque absque abusque usquequaque uterque quandoque quocumque undique utcumque
quacumque quicumque quaecumque quodcumque cumque susque deque
bene pone sine nonne tene mane sane paene plane cane dene ene ne
siue sive neue neve breve leve grave graue saeve saeue nave naue saeve ave aue cave caue
""".split())


def nfc(s: str) -> str:
    """The text with each letter and its marks as one character (NFC), as everything here is kept and
    compared."""
    return unicodedata.normalize("NFC", s)


def is_latin(word: str) -> bool:
    """Whether there's a Latin letter anywhere in the word."""
    return bool(LETTER.search(word))


def strip_marks(word: str) -> str:
    """amō → amo, poëta → poeta (case kept)."""
    d = unicodedata.normalize("NFD", word)
    return nfc("".join(ch for ch in d if not unicodedata.combining(ch)))


def bare(word: str) -> str:
    """No marks, lower case, u for v and i for j: Vīrum → uirum."""
    return strip_marks(word).lower().translate(_FOLD)


def match_key(word: str) -> str:
    """The key words are matched by: bare, without a homograph number (sum1 → sum)."""
    return re.sub(r"[0-9]+$", "", bare(word.strip()))


def tokenize(text: str):
    """Yield (start, end, word) for each Latin word in text."""
    for m in WORD_RE.finditer(text):
        yield m.start(), m.end(), m.group()


def split_enclitic(word: str) -> tuple[str, str] | None:
    """('uirum', 'que') for uirumque; None when the word doesn't end in an
    enclitic or is a word of its own (itaque, bene)."""
    b = bare(word)
    if b in NOT_ENCLITIC or len(b) < 4:
        return None
    for enc in ENCLITICS:
        if b.endswith(enc) and len(b) - len(enc) >= 2:
            cut = len(word) - len(enc)
            return word[:cut], word[cut:]
    return None


def sort_key(text: str) -> str:
    """Alphabetical order as a reader expects it: marks off, case ignored, but
    v after u and j after i (unlike match_key)."""
    return strip_marks(text).casefold()


# ---------------------------------------------------------------- card fronts

GRAMMAR = re.compile(
    r"^(?:m|f|n|c|adj|adv|conj|prep|pron|interj|indecl|num|v|vb|tr|intr|trans|intrans|dep|semidep|"
    r"impers|defect|pl|sg|irreg|irr|abl|acc|dat|gen|nom|voc|loc|comp|superl|subst|part|noun|verb|"
    r"enclitic|interrog|indef|rel|demonstr|pers|refl|card|ord|1|2|3|4|5|i|ii|iii|iv)\.?$", re.I)


# what the core list prints without a mark that both dictionaries have
MISPRINTS = {"cornu": "cornū", "cōnsuētūdo": "cōnsuētūdō", "deficiō": "dēficiō", "respicio": "respiciō", "sui": "suī",
             "tellus": "tellūs", "vanus": "vānus"}


def tidy_card(card: str) -> str:
    """A core-list card front without the list's stray punctuation:
    'īnsula, -ae, f.:' → 'īnsula, -ae, f.';  'inquam,, inquis,, inquit' → 'inquam, inquis, inquit';
    'ingredior, -gredī, -gressus, sum' → 'ingredior, -gredī, -gressus sum';
    'tum, or, tunc' → 'tum or tunc'."""
    card = re.sub(r",\s*,", ",", card)
    card = re.sub(r",\s*or,\s*", " or ", card)
    card = re.sub(r",\s*(sum|est)\b", r" \1", card)
    card = re.sub(r",\s*\(", " (", card)
    card = card.strip().rstrip(":;,").strip()
    head = re.split("[ ,]", card)[0]
    return MISPRINTS.get(head, head) + card[len(head):]


def headword_from_card(front: str) -> tuple[str | None, list[str]]:
    """Pull the dictionary headword out of a Latin card front.

    'amō, amāre, amāvī, amātum' → amō;  'puella, -ae, f.' → puella;
    'rēx rēgis m.' → rēx;  'magnus -a -um' → magnus;  'in + abl.' → in;
    'ad hoc' → None (a phrase). Returns (headword or None, spelling variants).
    """
    text = nfc(front.split("\n")[0])
    text = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", text)       # (+ abl.), [poet.]
    text = re.sub(r"\+\s*\w+\.?", " ", text)                   # + acc.
    parts = [p.strip() for p in text.split(",")]
    if len(parts) > 1 and parts[0].endswith("-") and parts[-1].endswith("que"):
        parts[0] = parts[0][:-1] + "que"                         # 'plērus-, plēra-, plērumque'
        text = ", ".join(parts)
    text = text.split(",")[0].split(";")[0].split("/")[0].split("=")[0].split(" or ")[0]
    words = [w for w in text.replace(":", " ").split() if w]
    words = [w.strip(".!?\"“”'’") for w in words]
    # grammar notes (m., adv., num.) come after the headword, which may look like one (num, ī)
    words = [w for k, w in enumerate(words) if w and not w.startswith("-") and (k == 0 or not GRAMMAR.match(w))]
    if not words:
        return None, []
    if len(words) == 2 and _genitive_of(words[0], words[1]):
        words = words[:1]                                        # 'rēx rēgis'
    if len(words) != 1 or not WORD_RE.fullmatch(words[0]):
        return None, []
    return words[0], [words[0]]


def _genitive_of(head: str, second: str) -> bool:
    """Is the second word the genitive given after a noun (rēx rēgis, corpus
    corporis, mīles mīlitis), or an infinitive after a verb (amō amāre)?"""
    a, b = bare(head), bare(second)
    if len(a) < 2 or len(b) < 2:
        return False
    if b.endswith(("is", "ae", "i", "us", "ei", "re", "ri", "se", "orum", "arum")):
        return b[:2] == a[:2] or (a[:1] == b[:1] and len(b) >= len(a) - 1)
    return False


# ---------------------------------------------------------------- parses (parses.py)

# the tense a UD tense and aspect make: Latin has no aorist, its past + perfect aspect is the perfect
TENSES = {("Past", "Imp"): "imperfect", ("Past", "Perf"): "perfect", ("Past", None): "perfect",
          ("Pres", "Perf"): "perfect", ("Fut", "Perf"): "future perfect", ("Pqp", "Perf"): "pluperfect"}
POS_NAMES = {"DET": "adjective"}        # no article: hic, omnis
CASES = ("Nom", "Gen", "Dat", "Acc", "Abl", "Voc", "Loc")       # in the order a grammar lists them
# what else a parse can be asked for (parses.can_ask): _ for a space
ASKS = {"tense": "present imperfect future perfect pluperfect future_perfect", "mood": "Ind Sub Imp Inf Part Ger Gdv Sup",
        "voice": "Act Pass", "number": "Sing Plur"}


# ---------------------------------------------------------------- names (texts/names.py)

# how a name can end in its other cases (Greek ones too), by how it ends in the nominative, as bare() spells them
_NAME_ENDINGS = [
    ("eus", "ei eo ea eum eu eos eis"), ("ius", "ii i io ium iorum iis ios ie"), ("us", "i o um e orum is os untis unta"),
    ("os", "i o on um e"), ("um", "i o a orum is"), ("on", "i o ona onis onem one ones onas onta ontis"),
    ("aes", "ae"), ("as", "ae am an a antis anti anta antem ante adis adi ada ade adas adum"),
    ("es", "is i em en e ae a um ibus etis eti etem ete"),
    ("is", "is i im em in e idis idi ida idem ide idos ides idas idum inis ini inem ine es ium ibus"),
    ("ys", "yis yi yn ym ye yos"), ("ae", "arum is as um"), ("a", "ae am as arum is an"), ("e", "es en ae am a"),
    ("o", "onis oni onem one ones inis ini inem ine us"), ("i", "orum is os"),
    ("er", "ri ro rum ros eri ero erum eris erem ere ris rem re"), ("or", "oris ori orem ora ore"),
    ("x", "cis ci cem ce ces cum cas ca gis gi gem ge ga ges gum gas"), ("ns", "ntis nti ntem nte ntes ntium ntum"),
    ("rs", "rtis rti rtem rte"), ("al", "alis ali alem ale"), ("ar", "aris ari arem are"),
    ("n", "nis ni nem ne na nas nes num"),
]
_OF_A_PLACE = ("ius", "eus", "anus", "inus", "icus")            # an adjective, so feminine too


def name_forms(name: str) -> set[str]:
    """How a name can look in its other cases, as bare() spells it: Pallās → {pallantis, pallante, …}. By its ending
    alone, so some of them don't exist."""
    b = bare(name)
    end, others = next((x for x in _NAME_ENDINGS if b.endswith(x[0])), ("", ""))
    return {b[:len(b) - len(end)] + o for o in others.split()} | (
        {b[:-2] + o for o in ("a", "ae", "am", "as", "arum")} if b.endswith(_OF_A_PLACE) else set())


FIRST_NAMES = {"A": "Aulus", "App": "Appius", "C": "Gāius", "Cn": "Gnaeus", "D": "Decimus", "K": "Kaesō", "L": "Lūcius",
               "M": "Mārcus", "Mam": "Māmercus", "N": "Numerius", "P": "Pūblius", "Q": "Quīntus", "S": "Sextus",
               "Ser": "Servius", "Sex": "Sextus", "Sp": "Spurius", "T": "Titus", "Ti": "Tiberius", "Tib": "Tiberius"}
# after a first name comes a surname, or: L. et Q. Cicerones, M. f. ("son of Marcus")
_SURNAME = re.compile(rf"\.\s*(?:[{LATIN_LETTER}]?[{LATIN_LETTER}]\.\s*)?(?:[A-ZÀ-ÖØ-Þ][{LATIN_LETTER}{COMBINING}]{{2,}}"
                      r"|(?:et|ac|atque|que|filius|filii|filio|f)\b)")


def spelled_out(form: str, after: str) -> str:
    """The first name an abbreviation in a text stands for, by what comes after it: ("M", ". Tullius Cicero") →
    'Mārcus'. "" when it's none: the C of a hundred, or the S. of S. P. D. (salūtem plūrimam dīcit)."""
    return FIRST_NAMES[form] if form in FIRST_NAMES and _SURNAME.match(after) else ""


_NUMERAL = re.compile(r"(M*)(CM|CD|D?C{0,4})(XC|XL|L?X{0,4})(IX|IV|V?I{0,4})")
_WORTH = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def numeral(form: str) -> int | None:
    """The number a word is, written in letters: XV → 15, XIIII → 14. None if it isn't one."""
    if not form or not _NUMERAL.fullmatch(form):
        return None
    worth = [_WORTH[c] for c in form]
    return sum(-a if a < b else a for a, b in zip(worth, worth[1:] + [0]))
