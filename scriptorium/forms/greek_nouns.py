"""The Attic forms of Greek nouns, adjectives and participles, after Smyth's tables (§ 211-335).

What declension a word has isn't given: every way its nominative could go is made, and Morpheus's forms of the word say
which is right (greek.py). Each function here gives {number and case ("sg"): the forms it could have, the best first}.
"""
from __future__ import annotations

from collections.abc import Iterator

from scriptorium.forms.greek_accents import LAST, LAST_CIRCUMFLEX, PENULT, Placer, accent_of, letters, nuclei, syllables, written
from scriptorium.lang.greek import CIRCUMFLEX

Cells = dict[str, list[str]]
CASES = "ngdav"
_SINGULAR, _PLURAL = [n + c for n, c in zip("sssss", CASES)], [n + c for n, c in zip("ppppp", CASES)]
CELLS = _SINGULAR + _PLURAL

# the first declension's singular, in the order of CASES; / also right
ETA, ALPHA = "η ης ῃ ην η", "ᾱ ᾱς ᾳ ᾱν ᾱ"
SHORT_PURE, SHORT = "α ᾱς ᾳ αν α", "α ης ῃ αν α"
MASCULINE_ETA, MASCULINE_ALPHA = "ης ου ῃ ην α/η", "ᾱς ου ᾳ ᾱν ᾱ"


class Decliner:
    """Declines words with one Placer."""

    def __init__(self, placer: Placer):
        self.p = placer

    # -------------------------------------------------------- first and second

    def first(self, stem: str, singular: str, at: int, circumflex: bool, adjective: bool = False) -> Cells:
        """The first declension. at: the syllable the nominative's accent is on; adjective: the genitive plural is
        accented like the masculine's (ἀξίων), not on its last syllable (χωρῶν)."""
        last = at >= syllables(stem)
        out: Cells = {}
        for cell, ends in zip(CELLS, (singular + " αι ων αις ᾱς αι").split()):
            made = []
            for end in ends.split("/"):
                if cell == "pg" and not adjective or last and (circumflex or cell[1] in "gd"):
                    made += self.p.word(stem, end, LAST_CIRCUMFLEX)
                else:
                    made += self.p.word(stem, end, at)
            out[cell] = made
        return out

    def second(self, stem: str, at: int, neuter: bool = False, contracted: bool = False) -> Cells:
        """The second declension. contracted: νοῦς, ὀστοῦν, περίπλους."""
        if contracted:
            ends = "ουν ου ῳ ουν ουν ᾱ ων οις ᾱ ᾱ" if neuter else "ους ου ῳ ουν ου οι ων οις ους οι"
        else:
            ends = "ον ου ῳ ον ον α ων οις α α" if neuter else "ος ου ῳ ον ε οι ων οις ους οι"
        last = at >= syllables(stem)
        return {cell: self.p.word(stem, end, LAST_CIRCUMFLEX if last and (contracted or cell[1] in "gd") else at)
                for cell, end in zip(CELLS, ends.split())}

    # -------------------------------------------------------- third

    def third(self, head: str, stem: str, at: int, neuter: bool = False, participle: bool = False) -> Cells:
        """A stem in a consonant, as its genitive shows it: φύλαξ and φυλακ-. at: the syllable of the accent."""
        base = letters(head)
        out: Cells = {"sn": [head]}
        one = syllables(stem) == 1 and not participle
        if one:
            at = 0
        for cell, end in (("sg", "ος"), ("sd", "ι"), ("pg", "ων"), ("pd", "")):
            s, e = (stem, end) if end else dative_plural(stem)
            if not end and base[:1] == "θ" and stem[:1] == "τ":
                s = "θ" + s[1:]                             # θρίξ, τριχός, θριξί
            first = self.p.word(s, e, (LAST_CIRCUMFLEX if cell == "pg" else LAST) if one else at)
            out[cell] = first + (self.p.word(s, e, at) if one else [])
        if neuter:
            plural = self.p.word(stem, "α", at)
            return out | {"sa": [head], "sv": [head], "pn": plural, "pa": plural, "pv": plural}
        out["sa"] = self.p.word(stem, "α", at)
        barytone = accent_of(head)[0] < len(nuclei(base)) - 1
        if base.endswith(("ις", "υς")) and stem[-1:] in "τδθ" and barytone:
            out["sa"] = self.p.word(base[:-1], "ν", at) + out["sa"]
        out["pn"] = out["pv"] = self.p.word(stem, "ες", at)
        out["pa"] = self.p.word(stem, "ας", at)
        bare_stem = stem[:-1] if stem[-1:] in "τδθ" else stem
        bare_stem = bare_stem[:-1] if bare_stem.endswith("ντ") else bare_stem
        out["sv"] = [f for f in (self.p.word(bare_stem, "", at) if bare_stem[-1:] in "νρσιυα" else [])] + [head]
        return out

    def sigma(self, stem: str, at: int, last: bool, neuter: bool = False, name: bool = False) -> Cells:
        """-ης or -ος, -ους: Σωκράτης, γένος, and ἀληθής. last: the accent is on the ending."""
        def keep(end: str, circumflex: bool = True) -> list[str]:
            return self.p.word(stem, end, (LAST_CIRCUMFLEX if circumflex else LAST) if last else at)
        ends = "ος ους ει ος ος η ων εσι η η" if neuter else "ης ους ει η ες εις ων εσι εις εις"
        out = {cell: keep(end, cell not in ("sn", "sv", "pd")) for cell, end in zip(CELLS, ends.split())}
        if last:
            out["pd"] = self.p.word(stem, "εσι", syllables(stem))
        elif neuter:
            out["pg"] = self.p.word(stem, "ων", LAST_CIRCUMFLEX)
        else:
            out["sv"] = self.p.word(stem, "ες")
            out["pg"] += self.p.word(stem, "ων", LAST_CIRCUMFLEX)
        if name:
            out["sa"] += self.p.word(stem, "ην", at)
        return out

    def alpha_neuter(self, stem: str, at: int) -> Cells:
        """-ας, -ως: κρέας, γέρας."""
        ends = "ας ως ᾳ ας ας ᾱ ων ασι ᾱ ᾱ"
        return {c: self.p.word(stem, e, LAST_CIRCUMFLEX if c == "pg" else at) for c, e in zip(CELLS, ends.split())}

    def vowel_stem(self, stem: str, ends: str, at: int, circumflex: str = "") -> Cells:
        """Stems in ι or υ: the endings in the order of CELLS. circumflex: cells with one on the last syllable."""
        return {c: self.p.word(stem, e, LAST_CIRCUMFLEX if c in circumflex.split() else at, short=e in ("εως", "εων"))
                for c, e in zip(CELLS, ends.split()) if e != "."}


POLIS = "ις εως ει ιν ι εις εων εσι εις εις"
PECHYS = "υς εως ει υν υ εις εων εσι εις εις"
ASTY = "υ εως ει υ υ η εων εσι η η"
BASILEUS = "ευς εως ει εᾱ ευ εις εων ευσι εᾱς εις"
PEITHO = "ω ους οι ω οι . . . . ."


def dative_plural(stem: str) -> tuple[str, str]:
    """The stem and ending of a consonant stem's dative plural: φυλακ- → φυλα-ξι, γεροντ- → γερου-σι."""
    for end, before in (("οντ", "ου"), ("αντ", "ᾱ"), ("εντ", "ει"), ("υντ", "ῡ")):
        if stem.endswith(end):
            return letters(stem[:-3] + before), "σι"
    last = stem[-1]
    if last in "πβφ":
        return stem[:-1], "ψι"
    if stem.endswith("κτ"):
        return stem[:-2], "ξι"
    if last in "κγχ":
        return stem[:-1], "ξι"
    if last in "τδθν" and not stem.endswith("ρτ"):
        return stem[:-1], "σι"
    if stem.endswith("ρτ"):
        return stem[:-1], "σι"
    return stem, "σι"


def noun_ways(d: Decliner, head: str, genitives: list[str]) -> Iterator[tuple[str, str, Cells]]:
    """Every way a noun could be declined, from its nominative and the stems of genitives in -ος that Morpheus has:
    (what it is called, the section of Smyth, its cells)."""
    base = letters(head)
    at, mark = accent_of(head)
    count = len(nuclei(base))
    circ, last = mark == CIRCUMFLEX, at == count - 1
    end2, end3 = base[-2:], base[-3:]
    first, second, third = "1st declension", "2nd declension", "3rd declension"
    if base.endswith("η"):
        yield first, "216", d.first(base[:-1], ETA, at, circ)
    if base.endswith("α"):
        for ends in (ALPHA, SHORT_PURE) if base[-2:-1] in "ειρ" else (SHORT, ALPHA, SHORT_PURE):
            yield first, "216", d.first(base[:-1], ends, at, circ)
    if end2 == "ης":
        for vocative in ("α/η", "η"):
            yield first, "222", d.first(base[:-2], MASCULINE_ETA.replace("α/η", vocative), at, circ)
        yield third, "264", d.sigma(base[:-2], at, last, name=head[:1].isupper())
    if end2 == "ας":
        yield first, "222", d.first(base[:-2], MASCULINE_ALPHA, at, circ)
        yield third, "264", d.alpha_neuter(base[:-2], at)
    if end2 == "ος" or end2 == "ός":
        yield second, "231", d.second(base[:-2], at)
        yield third, "263", d.sigma(base[:-2], at, False, neuter=True)
    if end2 == "ον":
        yield second, "231", d.second(base[:-2], at, neuter=True)
    if end3 == "ους":
        yield second, "235", d.second(base[:-3], at, contracted=True)
    if end3 == "ουν":
        yield second, "235", d.second(base[:-3], at, neuter=True, contracted=True)
    if end2 == "ις":
        yield third, "268", d.vowel_stem(base[:-2], POLIS, at)
    if end2 == "υς":
        yield third, "268", d.vowel_stem(base[:-2], PECHYS, at)
        yield third, "268", ichthys(d, base[:-2], at, last)
    if base.endswith("υ"):
        yield third, "268", d.vowel_stem(base[:-1], ASTY, at)
    if end3 == "ευς" and last:
        yield third, "275", basileus(d, base[:-3])
    if base.endswith("ω"):
        yield third, "279", d.vowel_stem(base[:-1], PEITHO, at, "sg sd sv")
    if end2 == "ως" and last:
        yield third, "266", d.vowel_stem(base[:-2], "ως ους οι ω ως . . . . .", at, "sg sd sa")
    for stem in genitives:
        if stem[-1:] in "αειουη":
            continue                                # a dialect's: τριήρεος, πόλιος
        neuter = base.endswith(("μα", "αρ", "ωρ", "ας", "υ", "ι", "ως", "ος", "ον", "υρ", "αλα"))
        for n in (True, False) if neuter else (False,):
            yield third, "256", d.third(head, stem, at, neuter=n)


def ichthys(d: Decliner, stem: str, at: int, last: bool) -> Cells:
    """-ύς, -ύος: ἰχθύς, and σῦς, whose accent moves."""
    def put(end: str, where: str | int = at) -> list[str]:
        return d.p.word(stem, end, where)
    one, circumflex = not syllables(stem), LAST_CIRCUMFLEX if last else at
    ending, plural = (LAST, LAST_CIRCUMFLEX) if one else (at, at)
    nominative = put("ῡς", circumflex) if one else put("ῡς")
    return {"sn": nominative, "sg": put("υος", ending), "sd": put("υϊ", ending) + put("υι", LAST_CIRCUMFLEX if last else at),
            "sa": put("ῡν", circumflex) if one else put("ῡν"), "sv": put("ῡ", circumflex), "pn": put("υες"),
            "pg": put("υων", plural), "pd": put("υσι", ending), "pa": put("ῡς", circumflex) + put("ῡς"), "pv": put("υες")}


def basileus(d: Decliner, stem: str) -> Cells:
    """-εύς, -έως."""
    at = syllables(stem)
    out: Cells = {}
    for cell, ends in zip(CELLS, BASILEUS.split()):
        out[cell] = [f for end in ends.split("/") for f in
                     d.p.word(stem, end, LAST_CIRCUMFLEX if cell in ("sd", "sv", "pn", "pv") else at, short=end in ("εως", "εων"))]
    return out


# ---------------------------------------------------------------- adjectives

Genders = dict[str, Cells]


def adjective_ways(d: Decliner, head: str) -> Iterator[tuple[str, str, Genders]]:
    """Every way an adjective could be declined, from its masculine nominative: (its name, the section of Smyth, the
    cells of each gender)."""
    base = letters(head)
    at, mark = accent_of(head)
    circ, last = mark == CIRCUMFLEX, at == len(nuclei(base)) - 1
    if base.endswith("ος"):
        stem = base[:-2]
        masculine, neuter = d.second(stem, at), d.second(stem, at, neuter=True)
        end = stem.rstrip("\u0313\u0314")                         # (οἷος: its last letters are an ι and a breathing)
        pure = end != "ε" and end[-1:] in ("ε", "ι", "ρ", "\u0345") or end.endswith("ρο")            # (πατρῷος, πατρῴα; but ἑός, ἑή)
        feminine = d.first(stem, ALPHA if pure else ETA, at, circ, adjective=True)
        yield "1st and 2nd declension", "287", {"m": masculine, "f": feminine, "n": neuter}
        yield "2nd declension, two endings", "289", {"m": masculine, "f": masculine, "n": neuter}
    if base.endswith("ους"):
        stem = base[:-3]
        masculine, neuter = d.second(stem, at, contracted=True), d.second(stem, at, neuter=True, contracted=True)
        for ends in (ETA, ALPHA):
            yield "contracted", "290", {"m": masculine, "f": d.first(stem, ends, at, circ), "n": neuter}
        yield "contracted, two endings", "290", {"m": masculine, "f": masculine, "n": neuter}
    if base.endswith("υς"):
        stem = base[:-2]
        ends = "υς εος ει υν υ εις εων εσι εις εις"
        masculine = d.vowel_stem(stem, ends, at, "sd pn pa pv" if last else "")
        neuter = masculine | {"sn": d.p.word(stem, "υ", at), "sa": d.p.word(stem, "υ", at), "sv": d.p.word(stem, "υ", at)}
        neuter |= {c: d.p.word(stem, "εα", at) for c in ("pn", "pa", "pv")}
        yield "1st and 3rd declension", "297", {"m": masculine, "f": d.first(stem + "ει", SHORT_PURE, at, False), "n": neuter}
    if base.endswith("ης"):
        stem = base[:-2]
        masculine = d.sigma(stem, at, last)
        neuter = dict(masculine)
        ες, η = d.p.word(stem, "ες", LAST if last else "back"), d.p.word(stem, "η", LAST_CIRCUMFLEX if last else at)
        neuter |= {"sn": ες, "sa": ες, "sv": ες, "pn": η, "pa": η, "pv": η}
        if stem[-1:] in "ει":                       # ὑγιᾶ, ἐνδεᾶ
            pure = d.p.word(stem, "ᾱ", LAST_CIRCUMFLEX if last else at)
            masculine = masculine | {"sa": masculine["sa"] + pure}
            neuter |= {c: neuter[c] + pure for c in ("pn", "pa", "pv")}
        yield "3rd declension", "292", {"m": masculine, "f": masculine, "n": neuter}
    if base.endswith("ων"):
        stem = base[:-2] + "ον"
        yield ("comparative" if base.endswith("ιων") else "3rd declension"), "293", with_neuter(d, head, stem, at, d.p.word(stem, ""))


def with_neuter(d: Decliner, head: str, stem: str, at: int, neuter: list[str]) -> Genders:
    """An adjective of two endings with a consonant stem: εὐδαίμων, βελτίων."""
    masculine = d.third(head, stem, at)
    masculine["sv"] = neuter + [head]
    plural = d.p.word(stem, "α", at)
    if letters(head).endswith(("ιων", "ττων", "σσων", "ζων", "ειων")):     # the shorter forms: βελτίω, βελτίους
        short = stem[:-2]
        masculine["sa"] = masculine["sa"] + d.p.word(short, "ω", at)
        for c in ("pn", "pa", "pv"):
            masculine[c] = masculine[c] + d.p.word(short, "ους", at)
        plural = plural + d.p.word(short, "ω", at)
    n = masculine | {"sn": neuter, "sa": neuter, "sv": neuter, "pn": plural, "pa": plural, "pv": plural}
    return {"m": masculine, "f": masculine, "n": n}


# a participle's endings: the masculine nominative, its stem, the feminine nominative and its declension, the neuter
PARTICIPLES = {"ων": ("ων", "οντ", "ουσ", SHORT, "ον"), "ᾱς": ("ᾱς", "αντ", "ᾱσ", SHORT, "αν"),
               "εις": ("εις", "εντ", "εισ", SHORT, "εν"), "ους": ("ους", "οντ", "ουσ", SHORT, "ον"),
               "ῡς": ("ῡς", "υντ", "ῡσ", SHORT, "υν"), "ως": ("ως", "οτ", "υι", SHORT_PURE, "ος")}


def participle(d: Decliner, stem: str, kind: str, at: int, vowel: str = "") -> Genders:
    """A participle in the third declension. kind: a key of PARTICIPLES; at: the syllable of its accent; vowel: the last
    of the stem, if it contracts (τιμῶν)."""
    nominative, declined, feminine, ends, neuter = PARTICIPLES[kind]
    word = d.p.word
    masculine = {"sn": word(stem, nominative, at, vowel)}
    for cell, end in (("sg", "ος"), ("sd", "ι"), ("sa", "α"), ("pn", "ες"), ("pg", "ων"), ("pa", "ας")):
        masculine[cell] = word(stem, declined + end, at, vowel)
    s, e = dative_plural(declined)
    masculine["pd"] = word(stem, s + e, at, vowel)
    masculine["sv"], masculine["pv"] = masculine["sn"], masculine["pn"]
    n = word(stem, neuter, at, vowel)
    plural = word(stem, declined + "α", at, vowel)
    other = masculine | {"sn": n, "sa": n, "sv": n, "pn": plural, "pa": plural, "pv": plural}
    cells = {}
    for cell, end in zip(CELLS, (ends + " αι ων αις ᾱς αι").split()):
        if cell == "pg":                            # always on the last syllable: λυουσῶν
            whole = word(stem, feminine + "αις", at, vowel)[0]
            cells[cell] = word(written(letters(whole))[:-3], "ων", LAST_CIRCUMFLEX)
        else:
            cells[cell] = word(stem, feminine + end, at, vowel)
    return {"m": masculine, "f": cells, "n": other}


def in_menos(d: Decliner, stem: str, at: int) -> Genders:
    """A middle participle, from its stem with -μεν: λυομεν-."""
    return {"m": d.second(stem, at), "f": d.first(stem, ETA, at, False, adjective=True), "n": d.second(stem, at, neuter=True)}


__all__ = ["PENULT", "Decliner", "adjective_ways", "in_menos", "noun_ways", "participle"]
