"""Scansion of Greek verse: dactylic hexameter, elegiac pentameter and iambic
trimeter, the metres of epic, elegy and the spoken parts of drama.

Each syllable gets the lengths it could have:
  long by nature   η, ω, diphthongs, ᾳ ῃ ῳ, a circumflexed vowel
  short by nature  ε, ο
  either           α, ι, υ, unless the accent tells (see accent_hints)
  long by position before two consonants or ζ ξ ψ (across word ends too);
                   before a stop + liquid or nasal (πρ, τλ, κν…) it may stay short
and the exceptions verse allows, at a cost: a long vowel shortened before a
vowel (epic correption), two vowels read as one (synizesis: Πηληϊάδεω), a short
syllable lengthened (before λ μ ν ρ σ in Homer). Then the cheapest way the
line fits the metre wins. Lines that fit no metre are left unscanned: lyric
passages in tragedy, mostly.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache

from scriptorium.lang.greek import WORD_RE, bare, match_key

VOWELS = set("αεηιουω")
CONSONANTS = set("βγδζθκλμνξπρσςτφχψϝ")
DOUBLE = set("ζξψ")
STOPS = set("πβφτδθκγχ")
LIQUIDS = set("λρμν")
DIPHTHONGS = {"αι", "ει", "οι", "υι", "αυ", "ευ", "ου", "ηυ", "ωυ"}
APOSTROPHES = set("’'ʼ᾽")

ACUTE, GRAVE, CIRC, DIAER, IOTA_SUB, ROUGH, SMOOTH, MACRON, BREVE = (
    "́", "̀", "͂", "̈", "ͅ", "̔", "̓", "̄", "̆")
ACCENTS = {ACUTE, GRAVE, CIRC}

# words that go with the one before them, so a line doesn't pause before one
POSTPOSITIVE = {match_key(w) for w in (
    "δέ τε γε περ μέν γάρ κε κεν ἄν τοι που πω πως πῃ ποτε ποθεν ποθι ῥα ἄρ ἄρα δή μιν νιν νυν νυ μοι με σοι σε "
    "σφι σφιν σφισι σφισιν σφε σφεας αὖ οὖν τις τι τινα τινι τινος τινες τινας ἐστι ἐστιν εἰσι εἰσιν εἰμι φησι φησιν φασι φασιν "
    "ἄρ’ ποτ’ τιν’ ἐστ’").split()}

LONG, SHORT = "L", "S"
MARK = {LONG: "–", SHORT: "⏑"}

# costs of the exceptions (higher = rarer)
C_MUTA_SHORT = 0.8        # a stop + liquid leaving the syllable short
C_CORREPTION = 0.6        # a long vowel or diphthong shortened before a vowel in the next word
C_INNER_CORREPTION = 1.2  # the same inside a word (ποιεῖν, τοιοῦτος)
C_LENGTHEN_LIQUID = 1.5   # a short syllable lengthened before λ μ ν ρ σ
C_LENGTHEN = 2.4          # any other short syllable made long (in Homer: old digamma, ἔδ(ϝ)εισεν)
C_LENGTHEN_PAUSE = 1.1    # a short final syllable made long before a pause (a comma, the caesura)
C_PRIOR = 0.3             # a word ending against its usual length (final -α, -ι, -υ mostly short)
C_SYNIZESIS = 1.5         # two vowels read as one long syllable
C_SPONDEE = 0.15          # a spondee where a dactyl could be (dactyls are commoner)
C_SPONDEE_5 = 1.2         # a spondee in the fifth foot of a hexameter (rare)
C_RESOLVE = 1.0           # a long resolved into two shorts (iambic trimeter)
C_RESOLVE_ANCEPS = 1.4    # an anceps as two shorts (dactyl or anapaest in the trimeter)
MAX_COST = 3.6            # beyond this the line doesn't really fit


# ---------------------------------------------------------------- letters

@dataclass
class Letter:
    """One letter of a line, with its marks taken off it."""
    i: int              # offset in the line
    base: str           # lower-case letter without marks
    marks: set
    word: int
    elided: bool = False    # the last letter of a word that lost its final vowel
    capital: bool = False


def letters_of(line: str) -> list[Letter]:
    """The Greek letters of a text, each with its marks and the number of the word it's in."""
    out, word, in_word = [], 0, False
    for i, ch in enumerate(line):
        d = unicodedata.normalize("NFD", ch)
        base = d[0].lower()
        if base in VOWELS or base in CONSONANTS:
            if not in_word:
                word += 1
                in_word = True
            out.append(Letter(i, base, set(d[1:]), word, capital=d[0] != base))
        elif ch in APOSTROPHES:
            if in_word and out:
                out[-1].elided = True
            in_word = False           # an elided word ends here
        elif unicodedata.category(ch).startswith("M") and out:
            out[-1].marks.add(ch)     # a stray combining mark
        else:
            in_word = False
    return out


@dataclass
class Nucleus:
    """The vowel or diphthong a syllable is built on, and what each way of reading it would cost: long, short,
    or as one syllable with the next."""
    first: int          # index into letters
    last: int
    start: int          # offsets in the line (for drawing)
    end: int
    word: int
    nature: str         # 'L', 'S' or '?'
    accent: str = ""    # 'acute', 'circ' or ''
    word_final: bool = False
    options: dict = field(default_factory=dict)    # length -> cost
    merge_next: float | None = None                # cost of reading it with the next as one
    merge_options: dict = field(default_factory=dict)   # lengths of that one syllable
    hiatus: float = 0.0       # cost of NOT reading it with the next (Latin: a vowel left unelided)
    elision: bool = False     # read with the next, it's the next word's vowel that's heard


def _adscript(a: Letter, b: Letter) -> bool:
    """Whether a capital's ι belongs under it: Ἅιδης is ᾅδης (but Homer's Ἀίδης has three syllables)."""
    return (a.capital and a.base in "αηω" and b.base == "ι" and not b.marks
            and (ROUGH in a.marks or bool(a.marks & ACCENTS)))


def nuclei_of(letters: list[Letter]) -> list[Nucleus]:
    """The vowels and diphthongs those letters make, each long, short, or "?" for an α, ι or υ that its spelling
    doesn't settle."""
    nuc, k = [], 0
    while k < len(letters):
        a = letters[k]
        if a.base not in VOWELS:
            k += 1
            continue
        last = k
        if k + 1 < len(letters):
            b = letters[k + 1]
            if (b.word == a.word and a.base + b.base in DIPHTHONGS and DIAER not in b.marks
                    and (not a.marks & (ACCENTS | {ROUGH, SMOOTH}) or _adscript(a, b))):
                last = k + 1
        marks = set().union(*(letters[j].marks for j in range(k, last + 1)))
        if last > k or a.base in "ηω" or IOTA_SUB in marks or CIRC in marks or MACRON in marks:
            nature = LONG
        elif a.base in "εο" or BREVE in marks:
            nature = SHORT
        else:
            nature = "?"
        accent = "circ" if CIRC in marks else "acute" if marks & {ACUTE, GRAVE} else ""
        nuc.append(Nucleus(k, last, letters[k].i, letters[last].i + 1, a.word, nature, accent))
        k = last + 1
    for j, n in enumerate(nuc):
        n.word_final = j + 1 == len(nuc) or nuc[j + 1].word != n.word
    return nuc


def accent_hints(nuc: list[Nucleus], letters: list[Letter]):
    """What the accent says about α, ι, υ: a circumflex marks a long vowel; a
    circumflex on the penult or an acute on the antepenult means a short final
    vowel; an acute on a long penult means a long one; an acute on the penult
    before a short final vowel means the penult is short."""
    words: dict[int, list[Nucleus]] = {}
    elided = {l.word for l in letters if l.elided}
    for n in nuc:
        if n.word not in elided:      # δώματ’: the accent belongs to δώματα
            words.setdefault(n.word, []).append(n)
    for ns in words.values():
        acc = [j for j, n in enumerate(ns) if n.accent]
        if len(acc) != 1:
            continue                  # unaccented, or an enclitic's second accent
        a, m = acc[0], len(ns)
        ult = ns[-1]
        ends_open = ult.last + 1 >= len(letters) or letters[ult.last + 1].word != ult.word
        ult_short_acc = ult.nature == SHORT or (ends_open and ult.last > ult.first and
                                                 letters[ult.first].base + letters[ult.last].base in ("αι", "οι"))
        if ult.nature == "?":
            if m >= 2 and a == m - 2 and ns[a].accent == "circ":
                ult.nature = SHORT
            elif m >= 3 and a == m - 3:
                ult.nature = SHORT
            elif m >= 2 and a == m - 2 and ns[a].accent == "acute" and ns[a].nature == LONG:
                ult.nature = LONG
        if m >= 2 and a == m - 2 and ns[a].accent == "acute" and ns[a].nature == "?" and \
                (ult_short_acc or ult.nature == SHORT):
            ns[a].nature = SHORT


def _cluster(letters, a: int, b: int) -> tuple[int, list[Letter]]:
    """Consonant weight between letter indexes a and b (exclusive), and the consonants."""
    cons = [letters[j] for j in range(a + 1, b) if letters[j].base in CONSONANTS]
    return sum(2 if c.base in DOUBLE else 1 for c in cons), cons


def _pause_after(line: str, letters, n, nxt) -> bool:
    """Punctuation between this word and the next."""
    a, b = letters[n.last].i + 1, letters[nxt.first].i
    return any(ch in ",.;·:!?" for ch in line[a:b])


def _prior(n: Nucleus, letters) -> dict:
    """Usual length of α, ι, υ at a word's end: short, except an accented final α
    (θεά, ἀγορά) and an oxytone -άς (ψυχάς, τιμάς), which are mostly long."""
    tail = [l.base for l in letters if l.word == n.word and l.i > letters[n.last].i]
    vowel = letters[n.first].base
    if not n.word_final or len(tail) > 1 or (tail and tail[0] not in "νςσ"):
        return {}
    if vowel == "α" and n.accent == "acute" and (not tail or tail[0] in "ςσ"):
        return {SHORT: C_PRIOR}
    return {LONG: C_PRIOR}


def _options(nuc: list[Nucleus], letters: list[Letter], epic: bool, line: str = ""):
    for j, n in enumerate(nuc):
        nxt = nuc[j + 1] if j + 1 < len(nuc) else None
        if nxt is None:
            n.options = {LONG: 0.0, SHORT: 0.0}       # the last syllable is free
            continue
        weight, cons = _cluster(letters, n.last, nxt.first)
        across = nxt.word != n.word
        if weight >= 2:
            muta = (len(cons) == 2 and cons[0].base in STOPS and cons[1].base in LIQUIDS
                    and cons[0].word == cons[1].word and n.nature != LONG
                    and not (across and cons[0].word == n.word))
            n.options = {LONG: 0.0, SHORT: C_MUTA_SHORT if epic else 0.3} if muta else {LONG: 0.0}
        elif n.nature == LONG:
            if weight == 0:
                n.options = {LONG: 0.0, SHORT: C_CORREPTION if across else C_INNER_CORREPTION}
            else:
                n.options = {LONG: 0.0}
        elif n.nature == SHORT:
            liquid = weight == 1 and across and cons and cons[0].word == nxt.word and \
                cons[0].base in LIQUIDS | {"σ"}
            pause = across and _pause_after(line, letters, n, nxt)
            cost = C_LENGTHEN if epic else C_LENGTHEN + 0.6
            if epic and liquid:
                cost = C_LENGTHEN_LIQUID
            if epic and pause and n.word_final:
                cost = min(cost, C_LENGTHEN_PAUSE)
            n.options = {SHORT: 0.0, LONG: cost}
        else:
            n.options = {LONG: 0.0, SHORT: 0.0}
            n.options.update(_prior(n, letters))
            if epic and across and n.word_final and _pause_after(line, letters, n, nxt):
                n.options[LONG] = 0.0
        # two vowels side by side in one word, not a diphthong: maybe one syllable
        if not across and weight == 0 and letters[n.last].base in "εοι" and n.last + 1 == nxt.first:
            n.merge_next = C_SYNIZESIS
        elif across and weight == 0 and _synecphonesis(n, nxt, letters):
            n.merge_next = C_SYNIZESIS
    for j, n in enumerate(nuc):              # the length of a syllable made of two vowels
        if n.merge_next is None:
            continue
        nx = nuc[j + 1]
        after = nuc[j + 2] if j + 2 < len(nuc) else None
        if after is None:
            n.merge_options = {LONG: 0.0, SHORT: 0.0}
            continue
        w2, _ = _cluster(letters, nx.last, after.first)
        n.merge_options = {LONG: 0.0}
        if w2 == 0:                         # χρυσέῳ ἀνά: one syllable, then shortened
            n.merge_options[SHORT] = C_CORREPTION if after.word != nx.word else C_INNER_CORREPTION


def _synecphonesis(n, nxt, letters) -> bool:
    """ἐπεὶ οὐ, μὴ οὐ, ἢ οὐ, ἦ οὐ… often read as one syllable."""
    w1 = "".join(l.base for l in letters if l.word == n.word)
    w2 = "".join(l.base for l in letters if l.word == nxt.word)
    return w1 in ("επει", "μη", "η", "εγω") and w2.startswith("ου")


# ---------------------------------------------------------------- metres

@dataclass(frozen=True)
class Metre:
    """A metre as a row of slots, each with the patterns it allows (long, short, either) and what each costs.
    fit_line() finds the cheapest way through them."""
    name: str
    slots: tuple              # each: tuple of (pattern, cost); pattern of L, S, X (either)
    bars: tuple               # slot indexes a foot/metron bar goes before
    epic: bool = True
    feet: bool = False        # each slot is a foot (the reader draws each as its own band)


def _hexameter():
    feet = []
    for f in range(5):
        feet.append((("LSS", 0.0), ("LL", C_SPONDEE_5 if f == 4 else C_SPONDEE)))
    feet.append((("LX", 0.0),))
    return Metre("Dactylic hexameter", tuple(feet), (1, 2, 3, 4, 5), feet=True)


def _pentameter():
    df = (("LSS", 0.0), ("LL", C_SPONDEE))
    return Metre("Elegiac pentameter", (df, df, (("L", 0.0),), (("LSS", 0.0),), (("LSS", 0.0),),
                                        (("X", 0.0),)), (1, 3, 4, 5), feet=True)


def _trimeter():
    anceps = (("L", 0.0), ("S", 0.0), ("SS", C_RESOLVE_ANCEPS))
    longum = (("L", 0.0), ("SS", C_RESOLVE))
    brevis = (("S", 0.0),)
    slots = []
    for m in range(3):
        slots += [anceps, longum, brevis, longum if m < 2 else (("X", 0.0),)]
    return Metre("Iambic trimeter", tuple(slots), (4, 8), epic=False)


HEXAMETER, PENTAMETER, TRIMETER = _hexameter(), _pentameter(), _trimeter()
METRES = {"hexameter": HEXAMETER, "pentameter": PENTAMETER, "trimeter": TRIMETER}


@dataclass
class Syllable:
    """One syllable of a scanned line: how long it is, its place in the metre, and where it is in the text,
    for drawing."""
    start: int                # offsets in the line of its vowel(s)
    end: int
    length: str               # 'L' or 'S'
    slot: int                 # foot (or element) it belongs to
    first_in_slot: bool
    onset: int                # offset where the syllable begins (for bars)
    word_end_after: bool      # a word ends after it
    space_after: int          # offset of the gap after its word (when word_end_after)
    anceps: bool = False      # a free place in the line, and nothing says how long the syllable is


@dataclass
class Scansion:
    """A line read in a metre: its syllables, and how well it fits (cost: the lower the better)."""
    metre: Metre
    syllables: list
    cost: float
    caesura: int | None       # offset of the gap where the caesura falls

    def pattern(self) -> str:
        """The line's longs and shorts as marks, with | between feet."""
        out = []
        for s in self.syllables:
            if s.first_in_slot and s.slot in self.metre.bars:
                out.append("|")
            out.append(MARK[s.length])
        return " ".join(out)


def _fit(nuc: list[Nucleus], metre: Metre):
    n = len(nuc)
    slots = metre.slots

    @lru_cache(maxsize=None)
    def best(k: int, s: int):
        """(cost, [(nucleus index, merged?, length, slot, first)]) from nucleus k, slot s."""
        if s == len(slots):
            return (0.0, ()) if k == n else None
        result = None
        for pat, pcost in slots[s]:
            for cost, k2, path in _match(k, pat, s):
                rest = best(k2, s + 1)
                if rest is None:
                    continue
                total = pcost + cost + rest[0]
                if result is None or total < result[0]:
                    result = (total, path + rest[1])
        return result

    def _match(k: int, pat: str, s: int):
        """Ways to read syllables from nucleus k as the lengths in pat."""
        out = []

        def go(k, p, cost, path):
            if p == len(pat):
                out.append((cost, k, tuple(path)))
                return
            if k >= n:
                return
            want = pat[p]
            nu = nuc[k]
            for length, c in nu.options.items():
                if want == "X" or want == length:
                    go(k + 1, p + 1, cost + c + nu.hiatus, path + [(k, False, length, s, p == 0)])
            if nu.merge_next is not None and k + 1 < n:
                for length, c in nu.merge_options.items():
                    if want == "X" or want == length:
                        go(k + 2, p + 1, cost + nu.merge_next + c, path + [(k, True, length, s, p == 0)])
        go(k, 0, 0.0, [])
        return out

    return best(0, 0)


def readings(nuc: list[Nucleus], metre: Metre) -> dict[tuple[tuple[int, str], ...], float]:
    """Every way a line's syllables fit a metre, and what each costs: a reading is ((a syllable's vowel, its length), …). The
    line's last syllable counts as one length, whichever it is."""
    n, slots = len(nuc), metre.slots

    @lru_cache(maxsize=None)
    def go(k: int, s: int, p: int, which: int) -> dict:
        """From the kth vowel on, at a place in one of a slot's patterns (which is -1 before one is chosen)."""
        if s == len(slots):
            return {(): 0.0} if k == n else {}
        out: dict = {}

        def put(rest: dict, step: tuple, cost: float):
            for reading, c in rest.items():
                its = (*step, *reading)
                if cost + c < out.get(its, 99.0):
                    out[its] = cost + c

        if which < 0:
            for i, (_, cost) in enumerate(slots[s]):
                put(go(k, s, 0, i), (), cost)
            return out
        want = slots[s][which][0]
        if p == len(want):
            return go(k, s + 1, 0, -1)
        if k >= n:
            return out
        for size, options, cost in ((1, nuc[k].options, nuc[k].hiatus), (2, nuc[k].merge_options, nuc[k].merge_next)):
            if cost is None or k + size > n:
                continue
            for length, c in options.items():
                if want[p] in ("X", length):
                    put(go(k + size, s, p + 1, which), ((k, "X" if k + size == n else length),), cost + c)
        return out

    return go(0, 0, 0, -1)


def scan(line: str, metre: Metre) -> Scansion | None:
    """The best reading of one Greek line in a metre, or None if it doesn't fit."""
    letters = letters_of(line)
    nuc = nuclei_of(letters)
    if len(nuc) < 8:
        return None
    accent_hints(nuc, letters)
    _options(nuc, letters, metre.epic, line)
    return fit_line(line, letters, nuc, metre)


def fit_line(line: str, letters: list[Letter], nuc: list[Nucleus], metre: Metre,
             max_cost: float = MAX_COST) -> Scansion | None:
    """The cheapest reading of a line whose syllables (nuclei, with their options)
    are worked out, in a metre: shared by the Greek and the Latin scansion."""
    found = _fit(nuc, metre)
    if found is None or found[0] > max_cost:
        return None
    cost, path = found
    sylls = []
    for k, merged, length, slot, first in path:
        a = nuc[k]
        b = nuc[k + 1] if merged else a
        opts = a.merge_options if merged else a.options
        free = metre.slots[slot] == (("X", 0.0),) and opts.get(LONG) == 0.0 and opts.get(SHORT) == 0.0
        if merged and a.elision:
            a = b             # an elided vowel: the mark goes over the vowel heard
        prev = nuc[k - 1] if k > 0 else None
        # where the syllable begins: after a gap between words, else before its last consonant
        onset = a.start if sylls else letters[0].i
        if prev is not None:
            between = range(letters[prev.last].i + 1, a.start)
            gap = next((i for i in between if line[i].isspace()), None)
            if gap is not None and letters[prev.last].word != a.word:
                onset = gap
            else:
                cons = [letters[j].i for j in range(prev.last + 1, a.first)]
                onset = cons[-1] if cons else a.start
        nxt = nuc[(k + 2) if merged else (k + 1)] if ((k + 2) if merged else (k + 1)) < len(nuc) else None
        word_end = nxt is None or nxt.word != b.word
        space = None
        if word_end and nxt is not None:
            space = next((i for i in range(b.end, nxt.start) if line[i].isspace()), None)
            if space is None:     # elision: the gap is after the apostrophe
                space = next((i for i in range(b.end, nxt.start) if line[i] in APOSTROPHES), b.end)
        sylls.append(Syllable(a.start, b.end, length, slot, first, onset, word_end, space or b.end, free))
    return Scansion(metre, sylls, cost, _caesura(line, sylls, metre))


def _pause(line: str, at: int) -> int | None:
    """Where the line can pause, if a word ends at the gap `at`: there, or after a δ’ or τ’ that follows, as it has no
    syllable of its own (λῦσαν δ’ ‖ ἀγορήν). None before a word that belongs to the one before it (Ἀτρείδης τε)."""
    word = WORD_RE.search(line, at)
    while word is not None and not VOWELS & set(bare(word.group())):
        at = next((i for i in range(word.end(), len(line)) if line[i].isspace()), at)
        word = WORD_RE.search(line, word.end())
    if word is None:
        return at
    key = match_key(word.group())
    if key == "οἱ":                                 # "to him", unless a particle follows: then it's "they"
        after = WORD_RE.search(line, word.end())
        return at if after and bare(after.group()) in ("δε", "δ", "μεν", "γαρ", "τε", "τ") else None
    return None if key in POSTPOSITIVE else at


def _caesura(line: str, sylls: list[Syllable], metre: Metre) -> int | None:
    """Where the line pauses: the first of the metre's usual places where a word ends, passing over one before a word
    that can't start a phrase if there's a better one after it."""
    by_slot: dict[int, list[Syllable]] = {}
    for s in sylls:
        by_slot.setdefault(s.slot, []).append(s)
    if metre is PENTAMETER:
        mid = by_slot.get(2, [])
        return mid[-1].space_after if mid else None
    places: list[Syllable] = []
    if metre is HEXAMETER:
        third, fourth = by_slot.get(2, []), by_slot.get(3, [])
        places = [*third[:1],                           # after the 3rd foot's long
                  *(third[1:2] if len(third) == 3 else []),     # trochaic, in the 3rd foot
                  *fourth[:1]]                          # after the 4th foot's long
    elif metre is TRIMETER:
        places = [by_slot[slot][-1] for slot in (4, 6) if by_slot.get(slot)]    # after the 5th or the 7th element
    ends = [s.space_after for s in places if s.word_end_after]
    pauses = [at for at in (_pause(line, end) for end in ends) if at is not None]
    return pauses[0] if pauses else ends[0] if ends else None


# ---------------------------------------------------------------- texts

def detect(lines: list[str], sample: int = 160) -> list[str]:
    """The metres a text is in, judged from a sample of its lines: ['hexameter'],
    ['hexameter', 'pentameter'] (elegiac couplets), ['trimeter'] (drama: the
    sung parts won't scan and are left alone), or [] (lyric, or not verse)."""
    if not lines:
        return []
    step = max(1, len(lines) // sample)
    picked = [ln for ln in lines[::step] if ln.strip()][:sample]
    if not picked:
        return []
    hx = [scan(ln, HEXAMETER) is not None for ln in picked]
    rate = sum(hx) / len(picked)
    if rate >= 0.8:
        return ["hexameter"]
    pe = [scan(ln, PENTAMETER) is not None for ln in picked]
    if rate >= 0.35 and sum(h or p for h, p in zip(hx, pe)) / len(picked) >= 0.8 and sum(pe) >= len(picked) * 0.3:
        return ["hexameter", "pentameter"]
    tr = sum(scan(ln, TRIMETER) is not None for ln in picked) / len(picked)
    if tr >= 0.35:
        return ["trimeter"]
    if rate >= 0.5:
        return ["hexameter"]
    return []


def scan_line(line: str, metres: list[str]) -> Scansion | None:
    """The best reading of a line in any of the text's metres."""
    best = None
    for name in metres:
        sc = scan(line, METRES[name])
        if sc is not None and (best is None or sc.cost < best.cost):
            best = sc
    return best


def describe(metres: list[str]) -> str:
    """What to call a text's metres in the app. Hexameter and pentameter together are elegiac couplets."""
    if metres == ["hexameter", "pentameter"]:
        return "Elegiac couplets"
    if metres == ["trimeter"]:
        return "Iambic trimeter (spoken lines)"
    return METRES[metres[0]].name if metres else ""
