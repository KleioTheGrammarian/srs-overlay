"""Why a syllable of a line of verse is long or short, in words, for somebody learning to scan; and whether a line can only be
read one way (the Practice page's Scansion tab)."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from scriptorium.lang import latin_meter, meter
from scriptorium.lang.meter import CIRC, IOTA_SUB, LONG, MACRON, SHORT, Letter, Nucleus, Scansion, Syllable


@dataclass(frozen=True)
class Sounds:
    """What a language's syllables are worked out from."""
    prepare: Callable[[str], tuple[list[Letter], list[Nucleus]]]
    between: Callable[[list[Letter], int, int], tuple[int, list[Letter]]]   # what the consonants between two letters weigh
    always: dict[str, str]                                  # vowels that are always one length -> what's said of them
    double: str                                             # letters that count as two consonants
    said: str                                               # how a vowel that may be either is settled here
    rules: tuple[str, ...]                                  # how to tell, in short
    metres: dict[str, meter.Metre]                          # its metres, by the names texts/scansion.py has for them


def _greek(line: str) -> tuple[list[Letter], list[Nucleus]]:
    letters = meter.letters_of(line)
    nuc = meter.nuclei_of(letters)
    meter.accent_hints(nuc, letters)
    meter._options(nuc, letters, True, line)
    return letters, nuc


def _latin_between(letters: list[Letter], a: int, b: int) -> tuple[int, list[Letter]]:
    return latin_meter._cluster(letters, *latin_meter._classify(letters), a, b)


SOUNDS = {
    "grc": Sounds(_greek, meter._cluster,
                  {"η": "η is always long", "ω": "ω is always long", "ε": "ε is always short", "ο": "ο is always short"}, "ζξψ",
                  "an α, ι or υ can be either",
                  ("Long: η, ω, a diphthong, a vowel with a circumflex or an iota under it, and any vowel with two consonants "
                   "after it (ζ, ξ and ψ are two), in the next word too.",
                   "Short: ε and ο, when at most one consonant follows.",
                   "α, ι and υ can be either: the metre says which.",
                   "A long vowel at the end of a word is often shortened when the next begins with a vowel."), meter.METRES),
    "la": Sounds(latin_meter._prepare, _latin_between, {}, "xz", "a vowel can be either",
                 ("Long: a diphthong (ae, au, oe), a vowel that is long in its word (ā), and any vowel with two consonants after "
                  "it (x and z are two, h is none), in the next word too.",
                  "Short: a vowel right before another in the same word, and one that is short in its word.",
                  "A vowel at the end of a word, or a vowel and m, isn't heard when the next word begins with a vowel or h. "
                  "It's grey here."), latin_meter.METRES),
}


# how a metre goes, by its name
SHAPES = {
    "Dactylic hexameter": "Six feet, each – ⏑ ⏑ (a dactyl) or – – (a spondee). The fifth is nearly always – ⏑ ⏑, and the sixth "
                          "is two syllables: –, and one that may be either.",
    "Elegiac pentameter": "Two halves with a word end between them: two feet, each – ⏑ ⏑ or – –, and a long syllable; then "
                          "– ⏑ ⏑ – ⏑ ⏑ and one that may be either.",
    "Iambic trimeter": "Three times × – ⏑ –, where × may be either. The last syllable may be either too. Now and then two "
                       "shorts stand for a long.",
    "Iambic senarius": "Six feet. Each is ⏑ – or – –, and two shorts can stand for a long, so ⏑ ⏑ ⏑, – ⏑ ⏑ and ⏑ ⏑ – are "
                       "possible too. The last foot is always ⏑ and a syllable that may be either.",
}


def shape(metre: meter.Metre) -> str:
    """How a metre goes, in words; one of fixed shape, as its marks."""
    if metre.name in SHAPES:
        return SHAPES[metre.name]
    out = [("| " if i in metre.bars else "") + " ".join("×" if ch == "X" else meter.MARK[ch] for ch in slot[0][0])
           for i, slot in enumerate(metre.slots)]
    return f"Always {' '.join(out)}, where × may be either."


def unheard(line: str, lang: str, sc: Scansion) -> list[tuple[int, int]]:
    """The vowels at the end of a word that aren't heard, as (start, end) in the line, with the m after one."""
    letters, nuc = SOUNDS[lang].prepare(line)
    heard = {s.start for s in sc.syllables}
    return [(n.start, max(x.i for x in letters if x.word == n.word) + 1) for n in nuc if n.elision and n.start not in heard]


def syllable_text(line: str, letters: list[Letter], n: Nucleus) -> str:
    """The vowel or diphthong, as it's written."""
    return line[letters[n.first].i:letters[n.last].i + 1]


def why(line: str, lang: str, sc: Scansion, k: int) -> str:
    """Why the kth syllable of a line is as long as it is. line: with the long vowels marked, in Latin (TextMetres.marked)."""
    s, sounds = sc.syllables[k], SOUNDS[lang]
    letters, nuc = sounds.prepare(line)
    j = next(i for i, n in enumerate(nuc) if n.start == s.start or n.end == s.end)
    if k == len(sc.syllables) - 1:
        return "The last syllable of a line may be either."
    if k in free(line, lang, sc):
        return f"The metre allows either here, and nothing says how long “{line[s.start:s.end]}” is."
    n = nuc[j]
    if n.elision and j + 1 < len(nuc) and nuc[j + 1].end == s.end or n.start < s.start:
        n = nuc[j + 1] if n.start < s.start or n.elision else n
    before = next((p for p in nuc if p.elision and p.last < n.first and nuc.index(p) + 1 == nuc.index(n)), None)
    joined = before is not None and all(x.start != before.start for x in sc.syllables)
    lead = "" if not joined else (f"“{syllable_text(line, letters, before)}” before it isn't heard, as the next word begins "
                                  "with a vowel. ")
    if not joined and n.end != s.end:                                   # two vowels read as one
        return f"“{line[s.start:s.end]}” is read as one long syllable here." if s.length == LONG else \
            f"“{line[s.start:s.end]}” is read as one syllable, and short."
    after = nuc[nuc.index(n) + 1]
    text = _because(line, sounds, letters, n, after, s)
    return lead + text[0].upper() + text[1:] + "."


def _because(line: str, sounds: Sounds, letters: list[Letter], n: Nucleus, after: Nucleus, s: Syllable) -> str:
    vowel = syllable_text(line, letters, n)
    a, marks = letters[n.first], letters[n.last].marks | letters[n.first].marks
    weight, between = sounds.between(letters, n.last, after.first)
    their = "".join(x.base for x in between)
    nature = ("a diphthong, long" if n.last > n.first else sounds.always.get(a.base) if a.base in sounds.always else
              "a vowel with a circumflex is always long" if CIRC in marks else "a vowel with an iota under it is long" if IOTA_SUB in marks
              else "")
    natural = LONG if n.last > n.first or MACRON in marks or n.nature in (LONG, latin_meter.HINTED) else n.nature
    if s.length == LONG:
        if nature and natural == LONG:
            return f"“{vowel}”: {nature}"
        if weight >= 2:
            if len(their) == 1 and their in sounds.double:
                return f"“{their}” after “{vowel}” counts as two consonants, which make it long"
            if len(their) == 1:
                return f"the {their} between two vowels counts as two consonants, which make “{vowel}” long"
            many = {2: "two", 3: "three"}.get(len(their), "several")
            across = between[0].word != n.word or between[-1].word != n.word
            return f"{many} consonants after “{vowel}” ({their}) make it long" + (
                ", though some are in the next word" if across and between[0].word == n.word and len(their) > 2 else
                ", though one is in the next word" if across and between[0].word == n.word else
                ", though they're in the next word" if across else "")
        if natural == LONG:
            return f"“{vowel}” is long in this word"
        if natural == SHORT:
            return f"“{vowel}” is short, but counts as long here, as poets allow now and then"
        return f"{sounds.said}: here the metre needs a long one"
    if natural == LONG:
        return f"“{vowel}” is long, but shortened before the next vowel"
    if weight >= 2:
        return f"“{vowel}” is short: {their} may count as one consonant"
    if nature:
        return f"“{vowel}”: {nature}, and only {'one consonant follows' if weight else 'a vowel follows'}"
    if weight == 0 and after.word == n.word and sounds is SOUNDS["la"]:
        return f"“{vowel}” is short before another vowel"
    if natural == SHORT:
        return f"“{vowel}” is short in this word, as its accent shows"
    return f"{sounds.said}: here it's short"


def free(line: str, lang: str, sc: Scansion) -> set[int]:
    """The syllables of a line that may be either: its last, and one where the metre has no preference and the word doesn't
    say."""
    _, nuc = SOUNDS[lang].prepare(line)
    at = {n.start: n for n in nuc}
    out = {len(sc.syllables) - 1}
    for k, s in enumerate(sc.syllables[:-1]):
        allowed = {pattern: cost for pattern, cost in sc.metre.slots[s.slot]}
        either = "X" in allowed or allowed.get(LONG) == allowed.get(SHORT) == 0.0
        options = at[s.start].options if s.start in at else {}
        if either and at[s.start].end == s.end and max(options.get(LONG, 9.0), options.get(SHORT, 9.0)) <= meter.C_PRIOR:
            out.add(k)
    return out


def margin(line: str, lang: str, sc: Scansion, others: Iterable[str] = ()) -> float:
    """How much worse the next best reading of a line is than the best: 99 when there's none. Two that only differ in a
    syllable that may be either are the same. others: the other metres its text has, which it could be in too."""
    _, nuc = SOUNDS[lang].prepare(line)
    either = {sc.syllables[k].start for k in free(line, lang, sc)}
    its: dict[tuple, float] = {}
    for reading, cost in meter.readings(nuc, sc.metre).items():
        key = tuple((k, "X" if nuc[k].start in either else length) for k, length in reading)
        its[key] = min(cost, its.get(key, 99.0))
    best, *rest = sorted(its.values())
    for metre in (SOUNDS[lang].metres[name] for name in others):
        if metre.name != sc.metre.name:
            rest += meter.readings(nuc, metre).values()
    return min(rest, default=best + 99.0) - best
