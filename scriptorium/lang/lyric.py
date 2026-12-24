"""The syllables of a sung line, long or short, where no metre is given to read it by: the choral odes of drama, mostly.

Spelling and accent settle about four syllables in five (meter.py). An α, ι or υ in an open syllable is settled, where it can
be, by what the word is:
  its ending          -α is long in χώρα and in the Doric τιμά, short in μοῦσα, σῶμα's σώματα and ἔλυσα: its headword, gender,
                      case and person say which
  Doric               α where the headword has η: φάμα (φήμη), μάτηρ (μήτηρ), ἁμέτερος
  other verse         lengths learned from the hexameters and trimeters that scan (resources/lengths/, by headword)
What nothing settles is left open, and shown as ×."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from scriptorium.lang.greek import bare
from scriptorium.lang.meter import (LIQUIDS, LONG, SHORT, STOPS, TRIMETER, Letter, Metre, Nucleus, Scansion, _cluster, accent_hints,
                                    fit_line, letters_of, nuclei_of)

OPEN = "?"                  # nothing says how long it is
EITHER = "e"                # before a stop with λ μ ν ρ: it may be long or short
SHORTENED = "c"             # a long vowel before another vowel: long, or shortened


@dataclass(frozen=True)
class Known:
    """What the library knows of a word of the line: where it is, its headword's key, part of speech and parse."""
    start: int
    end: int
    key: str = ""
    pos: str = ""
    feats: str = ""


@dataclass
class Weighed:
    """A syllable: its vowel's place in the line, and LONG, SHORT, OPEN, EITHER or SHORTENED."""
    nucleus: Nucleus
    length: str
    last: bool = False      # the line's last: long or short, as it likes


def weigh(line: str, words: list[Known], learned: dict[str, str]) -> list[Weighed]:
    """The syllables of a line. learned: "headword|letters up to the vowel" -> LONG or SHORT."""
    letters = letters_of(line)
    nuc = nuclei_of(letters)
    accent_hints(nuc, letters)
    out = []
    for j, n in enumerate(nuc):
        if j + 1 == len(nuc):
            out.append(Weighed(n, LONG if _cluster(letters, n.last, len(letters))[0] >= 2 else _vowel(line, letters, n, words,
                                                                                                      learned), True))
            continue
        weight, cons = _cluster(letters, n.last, nuc[j + 1].first)
        if weight >= 2:
            mixed = (len(cons) == 2 and cons[0].base in STOPS and cons[1].base in LIQUIDS and cons[0].word == cons[1].word
                     and not (nuc[j + 1].word != n.word and cons[0].word == n.word))
            length = LONG if not mixed else LONG if _vowel(line, letters, n, words, learned) == LONG else EITHER
        else:
            length = _vowel(line, letters, n, words, learned)
            if length == LONG and weight == 0:
                length = SHORTENED
        out.append(Weighed(n, length))
    return out


def _vowel(line: str, letters: list[Letter], n: Nucleus, words: list[Known], learned: dict[str, str]) -> str:
    """How long a vowel is by nature."""
    if n.nature != OPEN:
        return n.nature
    w = next((w for w in words if w.start <= n.start < w.end), None)
    if w is None:
        return OPEN
    form, k = bare(line[w.start:w.end]).rstrip("’'ʼ᾽"), len(bare(line[w.start:n.start]))
    elided = letters[n.last].elided or any(x.elided for x in letters if x.word == n.word)
    if n.word_final and not elided:
        return ending(form, k, w) or learned.get(f"{w.key}|{form}") or OPEN
    at = f"{w.key}|{form[:k + 1]}>"
    return (doric(form, k, bare(w.key)) or always(form, k) or learned.get(at + form[k + 1:k + 2]) or learned.get(at) or
            stem(form, k) or OPEN)


def doric(form: str, k: int, head: str) -> str | None:
    """LONG for an α where the headword has an η (and the letters before are the same, but for others like it)."""
    if form[k] != "α" or k >= len(head) or head[k] != "η":
        return None
    return LONG if all(a == b or (a, b) == ("α", "η") for a, b in zip(form[:k], head[:k])) else None


# beginnings whose vowels are short: prepositions, and the endings of adjectives and nouns that are
PREVERBS = ("ανα", "κατα", "παρα", "δια", "αντι", "αμφι", "περι", "επι", "υπο", "υπερ", "απο", "μετα", "αρχι", "πολυ", "καλλι", "τρι")
MIDDLES = ("ματ", "τατ", "ικ", "ιμ", "ιδ", "συν")
AORISTS = ("σατε", "σαμεν", "σαμην", "σασθε", "σαντο", "σατο")


def always(form: str, k: int) -> str | None:
    """SHORT in a preposition put before a word (κατα-, ἐπι-), and in the endings of ἔλυσα."""
    return SHORT if any(form.startswith(p) and k < len(p) < len(form) for p in PREVERBS) or form[k - 1:] in AORISTS else None


def stem(form: str, k: int) -> str | None:
    """SHORT for a vowel in an ending that always has it short (-ματα, -τατος, -ικός, -σύνη), and for an ι before another
    vowel (-ιος, -ία), which nearly always is."""
    if form[k] == "ι" and k + 1 < len(form) and form[k + 1] in "αεηοωυ" and k > 1:
        return SHORT
    return SHORT if k > 1 and any(form.startswith(m, k - m.index(form[k])) for m in MIDDLES if form[k] in m) else None


def ending(form: str, k: int, w: Known) -> str | None:
    """How long the vowel of a word's last syllable is, by what the word is; None when that doesn't say."""
    vowel, tail = form[k], form[k + 1:]
    if tail not in ("", "ν", "σ"):
        return None
    d = dict(x.split("=", 1) for x in w.feats.split("|") if "=" in x)
    if vowel != "α":
        return None
    head, case, gender, plural = bare(w.key), d.get("Case"), d.get("Gender"), d.get("Number") == "Plur"
    if case:
        if head.endswith("οσ") and tail and case != "Nom":
            return LONG                                 # only its feminine ends so, whatever the parse says
        if gender == "Neut":
            return SHORT
        first = head.endswith(("η", "ησ")) or head.endswith("οσ") and gender == "Fem" or form[:k].endswith("μεν")
        if not first and head.endswith(("α", "ασ")):
            pure = head.rstrip("σ")[:-1].endswith(("ε", "ι", "ρ"))
            first = pure or (tail == "σ" and head.endswith("α"))
            if head.endswith("α") and not pure and tail != "σ":
                return SHORT                            # μοῦσα, γέννα, δόξα
        if tail == "σ":
            if case == "Nom" and not plural:            # νεανίας, Οἰδιπόδας; participles in -σας
                return LONG if first or d.get("VerbForm") == "Part" else None
            if case == "Acc" and plural:
                return LONG if first else SHORT         # φίλας, πολίτας; but πατέρας
            return LONG if case == "Gen" else None
        if first:
            return LONG
        return SHORT if case == "Acc" and not plural and not tail else None     # πατέρα
    if d.get("Mood") or w.pos == "VERB":
        person, plural = d.get("Person"), d.get("Number") == "Plur"
        if d.get("Mood") == "Imp":
            return LONG if not tail else None           # τίμα
        if tail == "ν":
            return SHORT if plural else LONG if form[:k].endswith("μ") else None        # ἔλυσαν; the Doric γενοίμαν
        if not tail:
            return SHORT if person == "1" else LONG if person == "3" and not plural else None      # ἔλυσα; ἔβα, ἔτλα
        return SHORT if form[:k].endswith("σ") else None                                # ἔλυσας
    return None



# ---------------------------------------------------------------- the metres that have a name

def _metre(name: str, *parts: str, bars: Sequence[int] = ()) -> Metre:
    """A metre from its parts, each a slot: "L", "S", "X" (either), and others it may be, with what they cost: "L SS:0.6"."""
    slots = []
    for part in parts:
        slots.append(tuple((x.split(":")[0], float(x.split(":")[1]) if ":" in x else 0.0) for x in part.split()))
    return Metre(name, tuple(slots), tuple(bars), epic=False)


FOOT = "SSL LL LSS:0.1 SSSS:1"                          # an anapaest, and what can take its place
LG, LAST = "L SS:0.6", "X"
BASE = ("LX SL SS:0.8",)                                # an aeolic line's first two: seldom both short
DOCHMIAC = ("SLL SSSL:0.1 LSSL:0.2 LLL:0.3 SLSS:0.3 SSSSS:0.3 LSSSS:0.3", "S L:0.5")     # and its last long
METRES = (
    _metre("Anapaestic dimeter", FOOT, FOOT, FOOT, "SSX LX LSX:0.1", bars=(2,)),
    _metre("Anapaestic monometer", FOOT, "SSX LX LSX:0.1"),
    _metre("Paroemiac", FOOT, FOOT, "SSL", LAST, bars=(2,)),
    _metre("Glyconic", *BASE, "LSSL", "S", LAST, bars=(1,)),
    _metre("Pherecratean", *BASE, "LSSL", LAST, bars=(1,)),
    _metre("Hipponactean", *BASE, "LSSL", "SL", LAST, bars=(1,)),
    _metre("Telesillean", "X", "LSSL", "S", LAST),
    _metre("Aristophanean", "LSSL", "SL", LAST),
    _metre("Phalaecian hendecasyllable", *BASE, "LSSL", "SLSL", LAST, bars=(1,)),
    _metre("Asclepiad", *BASE, "LSSL", "LSSL", "S", LAST, bars=(1, 2)),
    _metre("Greater asclepiad", *BASE, "LSSL", "LSSL", "LSSL", "S", LAST, bars=(1, 2, 3)),
    _metre("Sapphic hendecasyllable", "LSLX", "LSSL", "SL", LAST, bars=(1,)),
    _metre("Alcaic hendecasyllable", "X", "LSLX", "LSSL", "S", LAST, bars=(2,)),
    _metre("Dactylic tetrameter", "LSS LL:0.15", "LSS LL:0.15", "LSS", "LSX LX", bars=(1, 2, 3)),
    _metre("Hemiepes", "LSS", "LSS", LAST),
    _metre("Iambic dimeter", "X", LG, "S", LG, "X", LG, "S", LAST, bars=(4,)),
    _metre("Lekythion", "LSLX", "LS", LAST),
    _metre("Ithyphallic", "LSLSL", LAST),
    _metre("Dochmiac", *DOCHMIAC, LAST),
    _metre("Two dochmiacs", *DOCHMIAC, LG, *DOCHMIAC, LAST, bars=(3,)),
    _metre("Ionic dimeter", "SSLL", "SSLX", bars=(1,)),
    _metre("Anacreontic", "SSLS", "LSLX", bars=(1,)),
)
KINDS = {                                               # lines of one kind go together
    "Anapaestic": ("Anapaestic dimeter", "Anapaestic monometer", "Paroemiac"),
    "Aeolic": ("Glyconic", "Pherecratean", "Hipponactean", "Telesillean", "Aristophanean", "Phalaecian hendecasyllable",
               "Asclepiad", "Greater asclepiad"),
    "Sapphic": ("Sapphic hendecasyllable",), "Alcaic": ("Alcaic hendecasyllable",),
    "Dactylic": ("Dactylic tetrameter", "Hemiepes"), "Iambic": ("Iambic dimeter", "Lekythion", "Ithyphallic"),
    "Dochmiac": ("Dochmiac", "Two dochmiacs"), "Ionic": ("Ionic dimeter", "Anacreontic"),
    "Dactylo-epitrite": ("Dactylo-epitrite",)}
KIND_OF = {name: kind for kind, names in KINDS.items() for name in names}
HEADINGS = {"Anapaestic": "Anapaests", "Aeolic": "Aeolic verse", "Dactylic": "Dactyls", "Iambic": "Sung iambics",
            "Dochmiac": "Dochmiacs", "Ionic": "Ionics", "Dactylo-epitrite": "Dactylo-epitrites", "Sapphic": "Sapphic stanza",
            "Alcaic": "Alcaic stanza"}
ALONE = {"Glyconic", "Dactylic tetrameter", "Dactylo-epitrite", "Two dochmiacs", "Asclepiad", "Greater asclepiad"}
CLEAN, WITH_OTHERS = 0.35, 0.7                          # what a name may cost: by itself, and among lines of its kind
NEAR = 2                                                # lines each way


def _dactylo_epitrite(pattern: str) -> tuple[str, ...] | None:
    """The parts of a line made of –⏑⏑–⏑⏑– and –⏑– with a syllable between them, if it's one with both or with two
    of the first: Pindar's and Bacchylides' usual metre, and some odes' of Euripides. pattern: its lengths, "?" for open."""
    def fits(piece: str, at: int) -> bool:
        return at + len(piece) <= len(pattern) and all(a in (b, OPEN) or b == "X" for a, b in zip(pattern[at:], piece))

    def go(at: int, parts: tuple[str, ...]):
        if at == len(pattern):
            yield parts
        for piece in ("LSSLSSL", "LSL"):
            for last in ({piece, piece[:-1] + "X"} if at + len(piece) == len(pattern) else {piece}):
                if fits(last, at):
                    end = at + len(piece)
                    yield from go(end, (*parts, last))
                    if end < len(pattern):
                        yield from go(end + 1, (*parts, last, "X"))

    for start in (0, 1):
        for parts in go(start, ("X",) * start):
            big, small = sum(len(p) == 7 for p in parts), sum(len(p) == 3 for p in parts)
            at = [sum(map(len, parts[:i])) for i, p in enumerate(parts) if p == "X" and 0 < i < len(parts) - 1]
            if big and (small or big > 1 and all(pattern[i] != SHORT for i in at)):
                return parts
    return None


def kind_of(sc: Scansion | None) -> str:
    """Which kind of sung metre a line has been read as, or "": it's a spoken one, or has no name."""
    return "" if sc is None else KIND_OF.get(sc.metre.name, "")


def settle(lines: list[list[Scansion]]) -> list[Scansion]:
    """One reading for each line of an ode, from its candidates: the metre that lines near it are in too, or one that
    couldn't well be chance; or else its syllables alone."""
    kinds = [{KIND_OF[sc.metre.name] for sc in its[:-1] if sc.cost <= CLEAN} for its in lines]
    out = []
    for i, its in enumerate(lines):
        near = [k for j in range(max(0, i - NEAR), min(len(lines), i + NEAR + 1)) if j != i for k in kinds[j]]
        best, least = its[-1], None
        for sc in its[:-1]:
            others = near.count(KIND_OF[sc.metre.name])
            if sc.cost <= WITH_OTHERS if others else sc.cost <= CLEAN and sc.metre.name in ALONE:
                cost = sc.cost - 0.3 * others
                if least is None or cost < least:
                    best, least = sc, cost
        out.append(best)
    return out


def _may_be(its: list[Weighed]):
    """Give each syllable the lengths it may have, and what each costs, for fit_line()."""
    for w in its:
        w.nucleus.options = (
            {LONG: 0.0, SHORT: 0.0} if w.last else {LONG: 0.1, SHORT: 0.1} if w.length == OPEN else
            {LONG: 0.3, SHORT: 0.0} if w.length == EITHER else {LONG: 0.0, SHORT: 0.4} if w.length == SHORTENED else
            {w.length: 0.0})


def spoken(line: str, words: list[Known], learned: dict[str, str]) -> bool:
    """Whether a line can be an iambic trimeter by what its words say of their syllables: a sung line can look like one where
    they aren't asked."""
    its = weigh(line, words, learned)
    _may_be(its)
    return fit_line(line, letters_of(line), [w.nucleus for w in its], TRIMETER, 9.0) is not None


def agrees(line: str, words: list[Known], learned: dict[str, str], sc: Scansion) -> bool:
    """Whether what the words of a line say of its syllables is what a reading of it has."""
    said = {w.nucleus.start: w.length for w in weigh(line, words, learned) if not w.last}
    return all(said.get(s.start, s.length) in (s.length, OPEN, EITHER, SHORTENED) for s in sc.syllables)


def candidates(line: str, words: list[Known], learned: dict[str, str]) -> list[Scansion]:
    """Every way a sung line fits a metre with a name, the best first; the last is its syllables alone, without one."""
    its = weigh(line, words, learned)
    letters = letters_of(line)
    nuc = [w.nucleus for w in its]
    _may_be(its)
    out = [sc for m in METRES if (sc := fit_line(line, letters, nuc, m, 1.7)) is not None]
    pattern = "".join("?" if w.last or w.length in (OPEN, EITHER, SHORTENED) else w.length for w in its)
    parts = _dactylo_epitrite(pattern)
    if parts is not None:
        m = _metre("Dactylo-epitrite", *parts, bars=[i for i, p in enumerate(parts) if len(p) > 1 and i])
        out += [sc for sc in (fit_line(line, letters, nuc, m, 1.7),) if sc is not None]
    out.sort(key=lambda sc: sc.cost)
    if its:
        plain = fit_line(line, letters, nuc, Metre("", ((("X", 0.0),),) * len(nuc), (), epic=False), 99.0)
        for s, w in zip(plain.syllables, its):
            s.anceps = w.length in (OPEN, EITHER) and not w.last
            s.length = {OPEN: SHORT, EITHER: SHORT, SHORTENED: LONG}.get(w.length, w.length)
        out.append(plain)
    return out
