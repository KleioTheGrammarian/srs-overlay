"""Scansion of Latin verse: dactylic hexameter and elegiac couplets, the iambic
senarius of Phaedrus and comedy, and the lyric lines of Catullus and Horace
(hendecasyllables, choliambics, Sapphic, Alcaic and Asclepiad stanzas,
glyconics). The line-fitting is the Greek scansion's (meter.py); this module
works out the syllables.

Texts carry no macrons, so a vowel's length by nature is mostly unknown. What
is known:
  long by nature   ae, au, oe (and eu in heu, neu, seu, ceu), a marked ā
  long by position before two consonants or x, z (across word ends too);
                   before a stop + l or r (patris) it may stay short
  short            a vowel before another vowel in the same word (deus, fuit)
  likely           word endings: final -a, -e, -us, -is short more often than
                   not; final -i, -o, -u, -as, -es, -os long; and a one-syllable
                   word ending in a vowel (mē, tē, sī) long
Elision: a word ending in a vowel or vowel + m loses it before a word starting
with a vowel or h (multum ille: mult' ille); qu and ngu are one consonant;
i between vowels (maior, Troia) is a consonant that doubles; u between vowels
(nouus) and v are consonants. Then the cheapest way the line fits wins.

Works with many short poems in different metres (Catullus, Horace) are
scanned poem by poem: see detect().
"""
from __future__ import annotations

import unicodedata
from functools import lru_cache

from scriptorium.lang import meter
from scriptorium.lang.meter import LONG, SHORT, Letter, Metre, Nucleus

HINTED = "l"              # long, as far as the headword tells

VOWELS = set("aeiouy")
STOPS = set("pbtdcgkf")
LIQUIDS = set("lr")
MACRON, BREVE, DIAER = "̄", "̆", "̈"
LIGATURES = {"æ": "ae", "Æ": "ae", "œ": "oe", "Œ": "oe"}
PREFIXES = ("circum", "trans", "con", "dis", "per", "sub", "ab", "ad", "ob", "in")

# words whose letters are read unusually
DIPHTHONG_WORDS = {"heu": 1, "eheu": 3, "neu": 1, "seu": 1, "ceu": 1, "hei": 1, "dein": 1, "deinde": 1,
                   "proin": 2, "proinde": 2, "huic": 1}          # index of the diphthong's first letter
SHORT_I_FINAL = {"mihi", "tibi", "sibi", "ibi", "ubi", "nisi", "quasi", "alibi", "ubi"}
SHORT_O_FINAL = {"ego", "modo", "duo", "cito", "quomodo", "dummodo", "immo", "illico", "ambo"}
NO_ELISION = {"o", "a", "ah", "heu", "io", "ei"}       # interjections keep their vowel

# costs (as in meter.py: higher = rarer)
C_ENDING = 0.35           # a word ending against its usual length
C_ENDING_STRONG = 0.6
C_MUTA_SHORT = 0.35       # a stop + liquid leaving the syllable short
C_VOWEL_LONG = 0.8        # a vowel before a vowel read long (fīō, Aenēās)
C_HINT = 1.0              # a vowel marked long read short (the headword misread: solo is solum, not sōlus)
C_LONG_SHORTENED = 0.8    # a long vowel shortened before a vowel (praeesse)
C_LENGTHEN = 2.2          # a short syllable made long
C_LENGTHEN_PAUSE = 1.0    # ... at a pause or the caesura (omnia vincit amor: et nos…)
C_HIATUS = 2.2            # two vowels across a word end both heard
C_SYNIZESIS = 1.4         # two vowels in a word read as one (deinde, aureo, Oilei)
C_CUI = 0.3               # cui as one syllable
C_RESOLVE = 0.5           # senarius: a long resolved, or a short replaced by a long
C_NO_CAESURA = 1.0        # a hexameter without a caesura
MAX_COST = 3.2


# ---------------------------------------------------------------- letters

def _letters(line: str) -> list[Letter]:
    out, word, in_word = [], 0, False
    for i, ch in enumerate(line):
        if ch in LIGATURES:
            if not in_word:
                word += 1
                in_word = True
            for c in LIGATURES[ch]:
                out.append(Letter(i, c, set(), word))
            continue
        d = unicodedata.normalize("NFD", ch)
        base = d[0].lower()
        if "a" <= base <= "z":
            if not in_word:
                word += 1
                in_word = True
            out.append(Letter(i, base, set(d[1:]), word))
        elif unicodedata.category(ch).startswith("M") and out:
            out[-1].marks.add(ch)
        else:
            in_word = False
    return out


def _classify(letters: list[Letter]) -> tuple[list[str], list[int]]:
    """Each letter's part: 'V' vowel, 'C' consonant, 'G' the u of qu/ngu (no
    weight), 'H' h (no weight); and its weight as a consonant (x, z and an i
    between vowels count two)."""
    kind, weight = [""] * len(letters), [1] * len(letters)
    words: dict[int, list[int]] = {}
    for j, l in enumerate(letters):
        words.setdefault(l.word, []).append(j)
    for idx in words.values():
        s = "".join(letters[j].base for j in idx)
        for p, j in enumerate(idx):
            c = s[p]
            nxt = s[p + 1] if p + 1 < len(s) else ""
            prev_v = p > 0 and kind[idx[p - 1]] == "V"
            if c in "aeoy":
                kind[j] = "V"
            elif c == "u":
                if p > 0 and (s[p - 1] == "q" or (s[p - 1] == "g" and p > 1 and s[p - 2] == "n" and nxt in VOWELS)
                              or (s[p - 1] == "s" and _sua(s, p))):
                    kind[j], weight[j] = "G", 0              # qu, lingua, suadeo
                elif nxt in VOWELS and (p == 0 or prev_v) and DIAER not in letters[j].marks:
                    kind[j] = "C"                            # uir, nouus (texts without v)
                else:
                    kind[j] = "V"
            elif c == "i":
                if DIAER in letters[j].marks or nxt not in "aeou" or not nxt:
                    kind[j] = "V"
                elif p == 0:
                    kind[j] = "C"                            # iam, Iuno
                elif prev_v:
                    kind[j], weight[j] = "C", 2              # maior, eius, Troia
                elif any(s.startswith(pre) and p == len(pre) for pre in PREFIXES):
                    kind[j] = "C"                            # coniunx, adiuuo, iniuria
                else:
                    kind[j] = "V"
            elif c == "h":
                kind[j], weight[j] = "H", 0
            else:
                kind[j] = "C"
                if c in "xz":
                    weight[j] = 2
    return kind, weight


def _sua(s: str, p: int) -> bool:
    """The u of suadeo, suavis, suesco, consuetudo: a glide."""
    rest = s[p - 1:]
    return rest.startswith(("suad", "suau", "suav", "suasi", "suaso", "sues", "suet"))


# ---------------------------------------------------------------- syllables

def _nuclei(letters: list[Letter], kind: list[str]) -> list[Nucleus]:
    nuc, k = [], 0
    words: dict[int, str] = {}
    for l in letters:
        words[l.word] = words.get(l.word, "") + l.base
    first_of: dict[int, int] = {}
    for j, l in enumerate(letters):
        first_of.setdefault(l.word, j)
    while k < len(letters):
        a = letters[k]
        if kind[k] != "V":
            k += 1
            continue
        last = k
        if k + 1 < len(letters) and kind[k + 1] == "V" and letters[k + 1].word == a.word \
                and DIAER not in letters[k + 1].marks:
            pair = a.base + letters[k + 1].base
            w = words[a.word]
            at = k - first_of[a.word]
            if pair in ("ae", "oe", "au") or DIPHTHONG_WORDS.get(w) == at:
                last = k + 1
        marks = set().union(*(letters[j].marks for j in range(k, last + 1)))
        if last > k:
            nature = LONG
        elif MACRON in marks:
            nature = HINTED                # marked long: from the headword, so most likely
        elif BREVE in marks:
            nature = SHORT
        else:
            nature = "?"
        nuc.append(Nucleus(k, last, letters[k].i, letters[last].i + 1, a.word, nature))
        k = last + 1
    for j, n in enumerate(nuc):
        n.word_final = j + 1 == len(nuc) or nuc[j + 1].word != n.word
    return nuc


def _cluster(letters, kind, weight, a: int, b: int):
    """Consonant weight between letter indexes a and b (exclusive), and the consonants."""
    cons = [j for j in range(a + 1, b) if kind[j] in ("C", "G", "H")]
    return sum(weight[j] for j in cons), [letters[j] for j in cons if kind[j] == "C"]


def _word(letters, w: int) -> str:
    return "".join(l.base for l in letters if l.word == w)


def _ending_prior(n: Nucleus, letters, nuc_in_word: int) -> dict:
    """Usual length of a word's last vowel, from how Latin words end."""
    w = _word(letters, n.word)
    tail = "".join(l.base for l in letters if l.word == n.word and l.i > letters[n.last].i)
    v = letters[n.first].base
    if n.last > n.first:
        return {}
    if nuc_in_word == 1:                              # one syllable
        return {SHORT: 1.0} if not tail else {}       # mē, tē, sē, sī, quī, tū
    if not tail:
        if v == "a":
            return {LONG: C_ENDING}                   # -a mostly short (but abl. -ā)
        if v == "e":
            if w.endswith(("que", "ne", "ue", "ve")) and len(w) > 3:
                return {LONG: 1.5}                    # -que, -ne, -ve
            return {LONG: C_ENDING_STRONG}
        if v == "i":
            return {} if w in SHORT_I_FINAL else {SHORT: C_ENDING}
        if v == "o":
            return {LONG: C_ENDING} if w in SHORT_O_FINAL else {SHORT: C_ENDING_STRONG}
        if v == "u":
            return {SHORT: 1.0}
        return {}
    if tail == "s":
        if v in "aeo":
            return {SHORT: C_ENDING_STRONG}           # -ās, -ēs, -ōs
        if v == "u":
            return {LONG: C_ENDING}                   # -us (but -ūs of the 4th declension)
        return {}
    if len(tail) == 1 and tail in "trldcn":
        return {LONG: C_ENDING_STRONG}                # -at, -et, -it, -ur, -er, -ul
    return {}


def _pause_after(line: str, letters, n: Nucleus, nxt: Nucleus) -> bool:
    a, b = letters[n.last].i + 1, letters[nxt.first].i
    return any(ch in ",.;:!?" for ch in line[a:b])


def _options(line: str, letters, kind, weight, nuc: list[Nucleus]):
    count: dict[int, int] = {}
    for n in nuc:
        count[n.word] = count.get(n.word, 0) + 1
    for j, n in enumerate(nuc):
        nxt = nuc[j + 1] if j + 1 < len(nuc) else None
        if nxt is None:
            n.options = {LONG: 0.0, SHORT: 0.0}        # the last syllable is free
            continue
        w, cons = _cluster(letters, kind, weight, n.last, nxt.first)
        across = nxt.word != n.word
        if w >= 2:
            muta = (len(cons) == 2 and cons[0].base in STOPS and cons[1].base in LIQUIDS
                    and cons[0].word == cons[1].word == nxt.word and n.nature != LONG)
            n.options = {LONG: 0.0, SHORT: C_MUTA_SHORT} if muta else {LONG: 0.0}
        elif n.nature == LONG:
            n.options = {LONG: 0.0}
            if w == 0 and not across:
                n.options[SHORT] = C_LONG_SHORTENED
        elif n.nature == HINTED:
            n.options = {LONG: 0.0, SHORT: C_HINT}
        elif n.nature == SHORT:
            n.options = {SHORT: 0.0, LONG: C_LENGTHEN}
            if across and n.word_final and _pause_after(line, letters, n, nxt):
                n.options[LONG] = C_LENGTHEN_PAUSE
        elif w == 0 and not across:
            n.options = {SHORT: 0.0, LONG: C_VOWEL_LONG}      # a vowel before a vowel
        else:
            n.options = {LONG: 0.0, SHORT: 0.0}
            if n.word_final:
                n.options.update(_ending_prior(n, letters, count[n.word]))
            if across and n.word_final and SHORT in n.options and _pause_after(line, letters, n, nxt):
                n.options[LONG] = min(n.options[LONG], C_LENGTHEN_PAUSE)
        # two vowels read as one: elision across words, synizesis inside one
        if across and _elidable(letters, kind, n, nxt):
            n.merge_next, n.elision, n.hiatus = 0.0, True, C_HIATUS
        elif not across and w == 0 and n.last + 1 == nxt.first:
            wd = _word(letters, n.word)
            if wd in ("cui",):
                n.merge_next = C_CUI
            elif letters[n.last].base in "eiu":
                n.merge_next = C_SYNIZESIS
    for j, n in enumerate(nuc):               # the length of the one syllable two vowels make
        if n.merge_next is None:
            continue
        nx = nuc[j + 1]
        if n.elision:
            n.merge_options = dict(nx.options)
            continue
        after = nuc[j + 2] if j + 2 < len(nuc) else None
        if after is None:
            n.merge_options = {LONG: 0.0, SHORT: 0.0}
            continue
        n.merge_options = {LONG: 0.0}


def _elidable(letters, kind, n: Nucleus, nxt: Nucleus) -> bool:
    """A word ending in a vowel or vowel + m before a word starting with a vowel or h."""
    if not n.word_final or nxt.word == n.word:
        return False
    tail = [j for j, l in enumerate(letters) if l.word == n.word and l.i > letters[n.last].i]
    if tail and not (len(tail) == 1 and letters[tail[0]].base == "m"):
        return False
    head = [j for j, l in enumerate(letters) if l.word == nxt.word and l.i < letters[nxt.first].i]
    if head and not (len(head) == 1 and kind[head[0]] == "H"):
        return False
    return _word(letters, n.word) not in NO_ELISION


@lru_cache(maxsize=4096)
def _prepare(line: str):
    letters = _letters(line)
    kind, weight = _classify(letters)
    nuc = _nuclei(letters, kind)
    _options(line, letters, kind, weight, nuc)
    return letters, nuc


# ---------------------------------------------------------------- metres

def _fixed(name: str, spec: str, bars_at: str = "|") -> Metre:
    """A line of fixed shape: 'XX|LSSL|SLSLX' (X either length, | a bar)."""
    slots, bars = [], []
    for ch in spec:
        if ch == bars_at:
            bars.append(len(slots))
            continue
        slots.append(((ch, 0.0),))
    return Metre(name, tuple(slots), tuple(bars), epic=False)


def _senarius() -> Metre:
    """Six iambs, any of the first five replaced by a spondee, tribrach, dactyl or anapaest."""
    foot = (("SL", 0.0), ("LL", 0.1), ("SSS", C_RESOLVE), ("LSS", C_RESOLVE), ("SSL", C_RESOLVE),
            ("SSSS", 1.5))
    return Metre("Iambic senarius", tuple([foot] * 5 + [(("SX", 0.0),)]), (1, 2, 3, 4, 5), epic=False,
                 feet=True)


HEXAMETER, PENTAMETER = meter.HEXAMETER, meter.PENTAMETER
METRES: dict[str, Metre] = {
    "hexameter": HEXAMETER,
    "pentameter": PENTAMETER,
    "senarius": _senarius(),
    "hendecasyllable": _fixed("Hendecasyllable", "XX|LSSL|SLSLX"),
    "choliamb": _fixed("Choliamb", "XLSL|XLSL|SLLX"),
    "sapphic": _fixed("Sapphic", "LSLX|LSSL|SLX"),
    "adonic": _fixed("Adonic", "LSSLX"),
    "alcaic11": _fixed("Alcaic", "XLSLL|LSSLSX"),
    "alcaic9": _fixed("Alcaic", "XLSLL|LSLX"),
    "alcaic10": _fixed("Alcaic", "LSSLSS|LSLX"),
    "asclepiad": _fixed("Lesser Asclepiad", "LLLSSL|LSSLSX"),
    "asclepiad_greater": _fixed("Greater Asclepiad", "LLLSSL|LSSL|LSSLSX"),
    "glyconic": _fixed("Glyconic", "XXLSSLSX"),
    "pherecratean": _fixed("Pherecratean", "XXLSSLX"),
    "iambic_dimeter": _fixed("Iambic dimeter", "XLSL|XLSX"),
}
MIN_SYLLABLES = 5


def scan(line: str, metre: Metre | str) -> meter.Scansion | None:
    """The best reading of one Latin line in a metre (or the name of one in METRES), or None if it doesn't
    fit. A pentameter has to have a word end at its middle, and a hexameter without a caesura counts as a
    worse fit."""
    if isinstance(metre, str):
        metre = METRES[metre]
    letters, nuc = _prepare(line)
    if len(nuc) < MIN_SYLLABLES:
        return None
    sc = meter.fit_line(line, letters, nuc, metre, MAX_COST)
    if sc is None:
        return None
    if metre is PENTAMETER:
        # a word always ends at the middle of the pentameter
        mid = [y for y in sc.syllables if y.slot == 2]
        if not mid or not mid[-1].word_end_after:
            return None
    elif metre is HEXAMETER and sc.caesura is None:
        sc.cost += C_NO_CAESURA          # nearly every hexameter has one
        if sc.cost > MAX_COST:
            return None
    return sc


def scan_line(line: str, metres: list[str], index: int | None = None) -> meter.Scansion | None:
    """The best reading of a line in any of its poem's metres. index: the line's
    place in its poem, from 0; in elegiac couplets the even ones are hexameters."""
    if index is not None and set(metres) == {"hexameter", "pentameter"}:
        first = "hexameter" if index % 2 == 0 else "pentameter"
        sc = scan(line, first)
        if sc is not None:
            return sc
    best = None
    for name in metres:
        sc = scan(line, name)
        if sc is not None and (best is None or sc.cost < best.cost - 1e-9):
            best = sc
    return best


# ---------------------------------------------------------------- vowel lengths from headwords

_LONG_OF = {"a": "ā", "e": "ē", "i": "ī", "o": "ō", "u": "ū", "y": "ȳ",
            "A": "Ā", "E": "Ē", "I": "Ī", "O": "Ō", "U": "Ū", "Y": "Ȳ"}


def _fold(ch: str) -> str:
    b = unicodedata.normalize("NFD", ch)[0].lower()
    return {"v": "u", "j": "i"}.get(b, b)


def mark_form(form: str, lemma: str) -> str:
    """The form with the long vowels its headword shows (māteria: materiam →
    māteriam), as far as the two share their letters, and only where the letter
    after the vowel is shared too (pōnō doesn't make posuit long). Same length
    as the form, so offsets in a line don't move."""
    if not lemma or not any(unicodedata.normalize("NFD", c)[1:2] == MACRON for c in lemma):
        return form
    out = list(form)
    # the headword's last syllable is its ending, which the form may not share
    # (aethēr, aetheris; sāl, salis), unless the form is the headword itself
    vowels = [k for k, c in enumerate(lemma) if _fold(c) in VOWELS]
    same = len(form) == len(lemma) and all(_fold(a) == _fold(b) for a, b in zip(form, lemma))
    stop = len(lemma) if same or not vowels else vowels[-1]
    for k in range(min(len(form), len(lemma), stop + 1) - 1):
        if _fold(form[k]) != _fold(lemma[k]):
            break
        if _fold(form[k + 1]) != _fold(lemma[k + 1]):
            break
        if MACRON in unicodedata.normalize("NFD", lemma[k])[1:] and form[k] in _LONG_OF:
            out[k] = _LONG_OF[form[k]]
    return "".join(out)


def mark_line(text: str, words) -> str:
    """A line with each word's long vowels marked: words is [(start, end, lemma)]."""
    out = list(text)
    for s, e, lemma in words:
        m = mark_form(text[s:e], lemma)
        if m != text[s:e]:
            out[s:e] = list(m)
    return "".join(out)


# ---------------------------------------------------------------- texts

def _sample(lines: list[str], size: int) -> list[tuple[int, str]]:
    """Up to size lines as (place, line): all of a short poem; of a long one, runs
    of 20 from across it, each starting at an even place (couplets stay whole)."""
    if len(lines) <= size:
        return list(enumerate(lines))
    runs = size // 20
    span = len(lines) - 20
    out = []
    for r in range(runs):
        start = (span * r // max(1, runs - 1)) // 2 * 2
        out += [(i, lines[i]) for i in range(start, start + 20)]
    return out


# when two line types fit equally, the stricter one is likelier
PRIORITY = {"senarius": 0, "hexameter": 1, "pentameter": 1}


def detect(lines: list[str], sample: int = 120) -> list[str]:
    """The metres of a poem (or a book of one), from a sample of its lines:
    ['hexameter'], ['hexameter', 'pentameter'], ['senarius'], or the line types
    of a lyric poem (['sapphic', 'adonic']), or [] when nothing fits."""
    lines = [ln for ln in lines if ln.strip()]
    if not lines:
        return []
    picked = _sample(lines, sample)
    n = len(picked)
    costs: dict[str, dict[int, float]] = {}
    for name in METRES:
        c = {}
        for j, (_, ln) in enumerate(picked):
            sc = scan(ln, name)
            if sc is not None:
                c[j] = sc.cost
        costs[name] = c
    # elegiac couplets: a hexameter, then a pentameter
    even = [j for j, (i, _) in enumerate(picked) if i % 2 == 0]
    odd = [j for j, (i, _) in enumerate(picked) if i % 2 == 1]
    if even and odd:
        hx_even = sum(j in costs["hexameter"] for j in even) / len(even)
        pe_odd = sum(j in costs["pentameter"] for j in odd) / len(odd)
        pe_even = sum(j in costs["pentameter"] for j in even) / len(even)
        if hx_even >= 0.7 and pe_odd >= (0.7 if len(odd) >= 6 else 0.5) and pe_even < 0.5:
            return ["hexameter", "pentameter"]
    # the line types that cover the most lines, one at a time; a line that fits two
    # counts for the one it fits more easily (the senarius allows so much that it
    # fits many lyric lines and hexameters, at a cost)
    chosen, covered = [], set()

    def score(name):
        new = [j for j in costs[name] if j not in covered]
        return len(new) - 0.6 * sum(costs[name][j] for j in new), PRIORITY.get(name, 2)

    while True:
        name = max((k for k in costs if k not in chosen), key=score, default=None)
        if name is None:
            break
        gain = len(set(costs[name]) - covered)
        if gain < max(1, 0.1 * n) or score(name)[0] <= 0:
            break
        chosen.append(name)
        covered |= set(costs[name])
        if len(covered) >= 0.9 * n:
            break
    if len(covered) < 0.6 * n:
        return []
    if {"hexameter", "pentameter"} <= set(chosen):
        return ["hexameter", "pentameter"]
    return chosen


def describe(metres: list[str]) -> str:
    """'Dactylic hexameter', 'Elegiac couplets', 'Sapphic stanzas'…"""
    if not metres:
        return ""
    if set(metres) == {"hexameter", "pentameter"}:
        return "Elegiac couplets"
    if set(metres) <= {"sapphic", "adonic"} and "sapphic" in metres:
        return "Sapphic stanzas"
    if set(metres) <= {"alcaic11", "alcaic9", "alcaic10"}:
        return "Alcaic stanzas"
    if set(metres) <= {"glyconic", "pherecratean"}:
        return "Glyconics"
    names = []
    for m in metres:
        nm = METRES[m].name
        if m == "hendecasyllable":
            nm = "Hendecasyllables"
        elif m == "choliamb":
            nm = "Choliambics"
        if nm not in names:
            names.append(nm)
    return ", ".join(names)
