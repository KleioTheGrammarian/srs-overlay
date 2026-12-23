"""What a Greek form of another dialect is in Attic, the Greek the grammars teach: πόλιος is Ionic, in Attic πόλεως.

It's silent when unsure. A form is only explained when Smyth's rules turn it into exactly the Attic form that means the
same (which scriptorium.forms makes), or when it's in the short list of words that go their own way."""
from __future__ import annotations

import re
import unicodedata
from typing import Iterable, NamedTuple

from scriptorium.lang.languages import match_key

OF = {"grc"}                    # the languages whose texts are in several dialects
NAMES = {"E": "Epic", "I": "Ionic", "D": "Doric", "A": "Aeolic", "P": "Poetic", "K": "Later Greek"}
# whose Greek isn't Attic, by the author's number in the TLG
WRITERS = {
    "0012": "E", "0013": "E", "0020": "E", "0001": "E", "2046": "E", "2045": "E", "0533": "E", "0653": "E", "0023": "E",
    "0022": "E", "4081": "E", "4082": "E",                                  # Homer, Hesiod, Apollonius, Nonnus and the like
    "0016": "I", "0627": "I", "0255": "I", "0237": "I",                     # Herodotus, Hippocrates, Mimnermus, Anacreon
    "0033": "D", "0199": "D", "0005": "D", "0291": "D", "0293": "D",        # Pindar, Bacchylides, Theocritus, Alcman, Ibycus
    "0009": "A", "0383": "A",                                               # Sappho, Alcaeus
    "0085": "P", "0011": "P", "0006": "P",                                  # the tragic poets
    "0031": "K", "0527": "K",                                               # the New Testament, the Septuagint
}
# what else an author writes, besides words of their own dialect
MIXES = {"E": "EIAP", "I": "IEP", "D": "DEIAP", "A": "AEIDP", "P": "PEID", "K": "K", "": "EIDAPK"}
MOST = 3                        # as many rules as one form may need: δοκέωμεν one, ἐλελίχθησαν none, κλισίῃσι two
TWO = "\u0308"                  # in a key: a vowel that doesn't run together with the one before it


class Dialect(NamedTuple):
    """What a form of another dialect is in Attic."""
    name: str                   # "Epic", "Epic and Ionic"
    attic: str                  # the Attic form, or "" if Attic has none
    why: str                    # "-οιο for -ου"
    sections: tuple[str, ...]   # Smyth's


class Rule(NamedTuple):
    """How a dialect's spelling becomes Attic. tags: a pattern for the nine letters of what the form is."""
    find: re.Pattern
    put: str
    why: str
    of: str                     # the dialects, by the letters of NAMES
    section: str
    tags: re.Pattern | None = None
    lemmas: re.Pattern | None = None


# ---------------------------------------------------------------- the rules, in letters without accents

def _case(number: str, cases: str) -> str:
    """The pattern of a nominal form's tag: its number and its cases."""
    return rf"^[anpmt].{number}....[{cases}v]" if cases == "n" else rf"^[anpmt].{number}....[{cases}]"


def _end(there: str, here: str, of: str, section: str, tags: str = "", why: str = "", lemmas: str = "") -> Rule:
    """An ending of a dialect for one of Attic's. lemmas: a pattern for the headwords it's for."""
    why = why or re.sub(r"σ(?= |$)", "ς", f"-{there} for -{here}")
    return Rule(re.compile(re.escape(_key(there)) + "$"), _key(here), why, of, section, re.compile(tags) if tags else None,
                re.compile(lemmas) if lemmas else None)


def _in(there: str, here: str, of: str, section: str, tags: str = "", why: str = "", before: str = "",
        after: str = "", lemmas: str = "") -> Rule:
    """A sound of a dialect for one of Attic's, anywhere in the word, or where before and after say."""
    return Rule(re.compile(before + re.escape(_key(there)) + after), _key(here), why or f"{there} for {here}", of,
                section, re.compile(tags) if tags else None, re.compile(lemmas) if lemmas else None)


def _key(form: str) -> str:
    """A form's letters without its accents, but with what keeps two vowels apart: ἔγχεϊ, βασιλέι and μαντήιον have
    it."""
    out: list[str] = []
    marked = False
    for c in unicodedata.normalize("NFD", form.lower().replace("ς", "σ")):
        if c == TWO:
            if not out or out[-1] != TWO:
                out.append(c)
        elif unicodedata.combining(c):
            marked = marked or c in "\u0300\u0301\u0342\u0313\u0314"
            continue
        elif c.isalpha():
            apart = out and (marked and out[-1] in "αεοηω" or c == "ι" and out[-1] in "ηω")
            if c in "ιυ" and apart:             # an accent on the first of the two, or an ι that isn't written below
                out += [c, TWO]
            else:
                out.append(c)
            marked = False
    return "".join(out)


IND, SUBJ, INF = "^v...i", "^v...s", "^v...n"
PAST = "^v..[ail]i"
_VOWEL = "[αεηιουω]"
_LOST = "^(ξεν|προξεν|μον|κορ|ορ|εννατ|ενατ|στεν|κεν|ολ|ισ|γον|δορ)"       # words whose ϝ made the vowel before it long

RULES: tuple[Rule, ...] = (
    # nouns and adjectives: the 1st and 2nd declensions
    _end("οιο", "ου", "E", "230 D"),
    _end("οισι", "οις", "EIP", "230 D"),
    _end("οιιν", "οιν", "E", "230 D"),
    _end("ησι", "αις", "EI", "214 D", _case("p", "d"), "-ῃσι for -αις"),
    _end("ησ", "αις", "E", "214 D", _case("p", "d"), "-ῃς for -αις"),
    _end("αισι", "αις", "PDA", "214 D", _case("p", "d")),
    _end("αων", "ων", "E", "214 D", _case("p", "g")),
    _end("εων", "ων", "EI", "264 D", "^n.p....g", lemmas="οσ$"),
    _end("εων", "ων", "EI", "292 D", "^a.p...[mn]g", lemmas="ησ$"),
    _end("εων", "ων", "EI", "214 D", _case("p", "g")),
    _end("αν", "ων", "D", "214 D", _case("p", "g")),
    _end("αο", "ου", "E", "214 D", _case("s", "g")),
    _end("εω", "ου", "EI", "214 D", _case("s", "g")),
    _in("η", "α", "EI", "214 D", "^[anpt]", before="(?<=[ειρ])"),
    _in("η" + TWO, "α" + TWO, "EI", "214 D", "^[anpt]", "η for α", before="(?<=[ειρ])"),
    _in("η", "α", "EI", "30", "", before="(?<=[ειρ])"),
    _in("α", "η", "D", "30 D 1", why="ᾱ for η"),
    # the 3rd declension
    _end("εεσσι", "εσι", "E", "250 D", _case("p", "d")),
    _end("εσσι", "εσι", "E", "250 D", _case("p", "d")),
    _end("ασσι", "ασι", "E", "250 D", _case("p", "d")),
    _end("υεσσι", "υσι", "E", "250 D", _case("p", "d"), "-εσσι for -σι"),
    _end("ιεσσι", "εσι", "E", "250 D", _case("p", "d"), "-εσσι for -σι"),
    *(_end(f"{c}εσσι", made, "E", "250 D", _case("p", "d"), "-εσσι for -σι")
      for c, made in (("κ", "ξι"), ("γ", "ξι"), ("χ", "ξι"), ("π", "ψι"), ("β", "ψι"), ("τ", "σι"), ("δ", "σι"), ("θ", "σι"),
                      ("ν", "σι"), ("ντ", "σι"), ("ρ", "ρσι"), ("ηρ", "ηρσι"))),
    _end("αντεσσι", "ασι", "E", "250 D", _case("p", "d"), "-εσσι for -σι"),
    _end("οντεσσι", "ουσι", "E", "250 D", _case("p", "d"), "-εσσι for -σι"),
    _end("ιοσ", "εωσ", "EI", "268 D", _case("s", "g"), lemmas="[ιυ]σ$"),
    _end("ι", "ει", "EI", "268 D", "^n.s....d", lemmas="[ιυ]σ$"),
    _end("ιεσ", "εισ", "EI", "268 D", _case("p", "n"), lemmas="[ιυ]σ$"),
    _end("ιασ", "εισ", "EI", "268 D", _case("p", "a"), lemmas="[ιυ]σ$"),
    _end("ισ", "εισ", "EI", "268 D", _case("p", "na"), lemmas="[ιυ]σ$"),
    _end("ιων", "εων", "EI", "268 D", _case("p", "g"), lemmas="[ιυ]σ$"),
    _end("ισι", "εσι", "EI", "268 D", _case("p", "d"), lemmas="[ιυ]σ$"),
    _end("ηοσ", "εωσ", "E", "275 D", _case("s", "g"), lemmas="(ευ|αρη)σ$"),
    _end("ηοσ", "εουσ", "E", "265 D", _case("s", "g"), lemmas="κλησ$"),
    _end("ηϊ", "ει", "E", "275 D", _case("s", "d"), lemmas="(ευ|αρη)σ$"),
    _end("ηα", "εα", "E", "275 D", _case("s", "a"), lemmas="(ευ|αρη)σ$"),
    _end("ηεσ", "εισ", "E", "275 D", _case("p", "n"), lemmas="(ευ|αρη)σ$"),
    _end("ηεσ", "ησ", "E", "275 D", _case("p", "n"), lemmas="(ευ|αρη)σ$"),
    _end("ηων", "εων", "E", "275 D", _case("p", "g"), lemmas="(ευ|αρη)σ$"),
    _end("ηασ", "εασ", "E", "275 D", _case("p", "a"), lemmas="(ευ|αρη)σ$"),
    _end("εοσ", "εωσ", "EI", "275 D", _case("s", "g"), lemmas="(ευ|αρη)σ$"),
    _end("εεσ", "εισ", "EI", "275 D", "^n.p....[nv]", lemmas="(ευ|αρη)σ$"),
    _end("εεσ", "ησ", "EI", "275 D", "^n.p....[nv]", lemmas="(ευ|αρη)σ$"),
    _end("εϊ", "ει", "EI", "275 D", _case("s", "d"), lemmas="ευσ$"),
    _end("εοσ", "ουσ", "EI", "264 D", _case("s", "g")),
    _end("ευσ", "ουσ", "E", "264 D", _case("s", "g")),
    _end("εϊ", "ει", "EI", "264 D", _case("s", "d")),
    _end("αϊ", "αι", "E", "264 D", _case("s", "d")),
    _end("εα", "η", "EI", "264 D", "^[an]"),
    _end("εασ", "εισ", "EI", "264 D", _case("p", "a")),
    _end("εεσ", "εισ", "EI", "292 D", _case("p", "n")),
    _in("εη", "εια", "EI", "296 D", "^a.....f"),
    _in("εα", "εια", "EI", "296 D", "^a.....f"),
    # verbs: the endings
    _end("εμεναι", "ειν", "E", "469 D", INF),
    _end("εμεν", "ειν", "E", "469 D", INF),
    _end("εμεναι", "αι", "E", "469 D", INF, "-εμεναι for -αι"),
    _end("μεναι", "ναι", "E", "469 D", INF),
    _end("μεν", "ναι", "E", "469 D", INF),
    _end("εμεναι", "ειναι", "E", "760 D", INF),
    _end("εμεν", "ειναι", "E", "760 D", INF),
    _end("ομεναι", "ουναι", "E", "760 D", INF),
    _end("ομεν", "ουναι", "E", "760 D", INF),
    _end("εν", "ησαν", "E", "585 a D", "^v.p.i"),
    _end("αν", "ησαν", "EP", "464 a D", "^v.p.i"),
    _end("αν", "ασαν", "EP", "464 a D", "^v.p.i"),
    _end("εν", "εσαν", "E", "464 a D", "^v.p.i"),
    _end("ον", "οσαν", "E", "464 a D", "^v.p.i"),
    _end("ον", "ωσαν", "E", "682 D", "^v.p.i"),
    _end("υν", "υσαν", "E", "464 a D", "^v.p.i"),
    _end("οιατο", "οιντο", "EI", "465 a D", "^v3p"),
    _end("αιατο", "αιντο", "EI", "465 a D", "^v3p"),
    _end("εαται", "ανται", "I", "465 a D", "^v3p"),
    _end("εατο", "αντο", "I", "465 a D", "^v3p"),
    _end("εαται", "ηνται", "I", "465 a D", "^v3p"),
    _end("εατο", "ηντο", "I", "465 a D", "^v3p"),
    _end("αται", "νται", "EI", "465 a D", "^v3p"),
    _end("ατο", "ντο", "EI", "465 a D", "^v3p"),
    _end("εαι", "η", "EI", "465 a D", "^v2s", "-εαι for -ῃ"),
    _end("εαι", "ει", "EI", "465 a D", "^v2s"),
    _end("ηαι", "η", "EI", "465 a D", "^v2s", "-ηαι for -ῃ"),
    _end("εο", "ου", "EI", "465 a D", "^v2s"),
    _end("ευ", "ου", "EI", "465 a D", "^v2s"),
    _end("αο", "ω", "EI", "465 a D", "^v2s"),
    _end("ησθα", "ησ", "E", "463 a D", "^v2s", "-σθα for -ς"),
    _end("οισθα", "οισ", "E", "463 a D", "^v2s", "-σθα for -ς"),
    _end("ησι", "η", "E", "463 a D", "^v3s.s", "-ῃσι for -ῃ"),
    _end("ωμι", "ω", "E", "463 a D", SUBJ),
    _end("εισι", "εασι", "EI", "747 D", "^v3p"),
    _end("ουσι", "οασι", "EI", "747 D", "^v3p"),
    _end("ει", "ησι", "EI", "747 D", "^v3sp"),
    _end("οι", "ωσι", "EI", "747 D", "^v3sp"),
    _end("εασ", "ησ", "EI", "467 D", "^v2sl"),
    _end("εα", "η", "EI", "467 D", "^v1sl"),
    # a short vowel in the subjunctive
    _end("ομεν", "ωμεν", "E", "457 D", SUBJ),
    _end("ετε", "ητε", "E", "457 D", SUBJ),
    _end("ομαι", "ωμαι", "E", "457 D", SUBJ),
    _end("εαι", "η", "E", "457 D", SUBJ, "-εαι for -ῃ"),
    _end("εται", "ηται", "E", "457 D", SUBJ),
    _end("ομεθα", "ωμεθα", "E", "457 D", SUBJ),
    _end("ομεσθα", "ωμεθα", "E", "457 D", SUBJ),
    _end("ονται", "ωνται", "E", "457 D", SUBJ),
    _end("μεσθα", "μεθα", "EP", "465 a D", "^v1p"),
    # verbs: their stems
    _in("σσ", "σ", "E", "534 D", "^[vt]..f"),
    _in("σσ", "σ", "E", "543 b D", "^[vt]..a"),
    _in("αοτ", "ωτ", "E", "309 a D", "^t..r", "-αοτ- for -ωτ-"),
    _in("αωτ", "ωτ", "E", "309 a D", "^t..r", "-αωτ- for -ωτ-"),
    _in("εωτ", "ωτ", "I", "309 a D", "^t..r", "-εωτ- for -ωτ-"),
    _in("οω", "ω", "E", "643", "^[vt]", "-οω- for -ω-"),
    _in("ωο", "ω", "E", "643", "^[vt]", "-ωο- for -ω-"),
    _in("ωω", "ω", "E", "643", "^[vt]", "-ωω- for -ω-"),
    _in("αα", "α", "E", "643", "^[vt]", "-αα- for -α-"),
    _in("δμ", "σμ", "EI", "87", "^[vt]"),
    _in("γιν", "γιγν", "IK", "89", "^[vt]", before="(?<!γ)"),
    _in("ορε", "ορα", "I", "33 D", "^[vt]"),
    # vowels that Attic runs together
    *(_in(there, here, "EI", "59 D", "", f"{there} for {said or here}")
      for there, here, said in (
          ("εε", "ει", ""), ("εη", "η", ""), ("εει", "ει", ""), ("εα", "η", ""), ("εα", "α", ""), ("εο", "ου", ""),
          ("εου", "ου", ""), ("εοι", "οι", ""), ("εω", "ω", ""), ("εαι", "η", "ῃ"), ("αε", "α", ""), ("αει", "α", "ᾳ"),
          ("αει", "α", ""), ("αη", "α", ""), ("αο", "ω", ""), ("αου", "ω", ""), ("αοι", "ω", "ῳ"), ("αω", "ω", ""),
          ("οο", "ου", ""), ("οε", "ου", ""), ("οου", "ου", ""), ("οω", "ω", ""), ("οη", "ω", ""), ("οει", "οι", ""),
          ("οα", "α", ""), ("ηε", "η", ""))),
    _in("ευ", "ου", "EI", "59 D"),
    *(_in(v + TWO, v, "EI", "59 D", why=f"{p}{v}\u0308 for {p}{v}", before=f"(?<={p})")
      for p in "αεο" for v in "ιυ"),
    _in("ωϊ", "ω", "EI", "59 D", why="ωϊ for ῳ"),
    _in("ηϊ", "η", "EI", "59 D", why="ηϊ for ῃ"),
    # sounds
    _in("σσ", "ττ", "EIK", "78"),
    _in("ηϊ", "ει", "EI", ""),
    _in("εει", "ει", "E", "431 D", PAST, lemmas="ειπον$"),
    _in("ηυ", "αυ", "EI", "5 D"),
    _in("ωυ", "αυ", "I", "5 D"),
    _in("ει", "ε", "EIP", "37 D", "^[anp]", lemmas=_LOST),
    _in("δελφεο", "δελφο", "EI", "", why="-εός for -ός"),
    _in("ου", "ο", "EIP", "37 D", "^[anp]", lemmas=_LOST),
    _in("ου", "ο", "EI", "28 D", "^[anp]"),
    _in("ει", "ε", "E", "28 D", "^[anp]"),
    _in("ει", "ε", "E", "503 D", "^[vt]", lemmas="πν|πλ|θε|χε"),
    _in("σσ", "σ", "E", "340 D"),
    _in("ππ", "π", "E", "340 D"),
    _in("πτ", "π", "E", "131", before="^"),
    _in("κ", "π", "I", "132 D", "^[ap]"),
    _in("δεκ", "δεχ", "I", "127 D", "^[vt]", "κ for χ"),
    _in("κρα", "καρ", "E", "128 D"),
    _in("καρ", "κρα", "E", "128 D"),
    _in("σσερ", "τταρ", "I", "33 D"),
    _in("ζ", "ιζ", "I", "33 D", "^a", "ε for ει", before="(?<=με)"),
)
# compounds in which New Ionic keeps π, τ, κ before a rough breathing
_SMOOTH = tuple(Rule(re.compile(f"^{_key(a)}(?={_VOWEL})"), _key(b), f"{a}- for {b}-", "I", "124 D")
                for a, b in (("ἀπ", "ἀφ"), ("ἐπ", "ἐφ"), ("ὑπ", "ὑφ"), ("κατ", "καθ"), ("μετ", "μεθ"), ("ἀντ", "ἀνθ")))
# a past tense without its augment: what it would begin with, after what it's compounded with
_PREVERBS = (("", ""), ("αμφι", "αμφ"), ("ανα", "αν"), ("αν", "αν"), ("αντι", "αντ"), ("απο", "απ"), ("απ", "απ"), ("δια", "δι"),
             ("δι", "δι"), ("εισ", "εισ"), ("εσ", "εισ"), ("εκ", "εξ"), ("εξ", "εξ"), ("εν", "εν"), ("εμ", "εν"), ("εγ", "εν"),
             ("επι", "επ"), ("επ", "επ"), ("κατα", "κατ"), ("κατ", "κατ"), ("μετα", "μετ"), ("μετ", "μετ"),
             ("παρα", "παρ"), ("παρ", "παρ"), ("περι", "περι"), ("προ", "προ"), ("προσ", "προσ"), ("συν", "συν"),
             ("συμ", "συν"), ("συγ", "συν"), ("συλ", "συν"), ("υπερ", "υπερ"), ("υπο", "υπ"), ("υπ", "υπ"))
_LONGER = (("αι", "η"), ("ει", "η"), ("οι", "ω"), ("αυ", "ηυ"), ("ευ", "ηυ"), ("α", "η"), ("ε", "η"), ("ε", "ει"),
           ("ο", "ω"))
_NO_AUGMENT, _NO_AUGMENT_IN = "no augment", "EIPD"


def _augmented(k: str, lemma: str) -> Iterable[str]:
    """What a past tense without its augment would be with one."""
    for there, here in _PREVERBS:
        if not k.startswith(there) or not lemma.startswith(there):
            continue
        rest = k[len(there):]
        if rest[:1] == "ρ":
            yield here + "ερ" + rest
        if rest and rest[0] not in "αεηιουω":
            yield here + "ε" + rest
        for short, long in _LONGER:
            if rest.startswith(short):
                yield here + long + rest[len(short):]


# ---------------------------------------------------------------- words that go their own way

class Own(NamedTuple):
    """Some forms of a word, and Attic's. words: "ἐμεῖο ἐμέο ἐμεῦ = ἐμοῦ"."""
    of: str
    section: str
    lemmas: tuple[str, ...]     # () for a word that's known by itself
    words: tuple[str, ...]


_OWN = (
    Own("EI", "325 D", ("ἐγώ", "ἡμεῖς"), (
        "ἐγών = ἐγώ", "ἐμεῖο ἐμέο ἐμεῦ ἐμέθεν = ἐμοῦ", "μευ = μου", "ἡμέων ἡμείων = ἡμῶν", "ἡμέας = ἡμᾶς")),
    Own("EI", "325 D", ("σύ", "ὑμεῖς"), (
        "σεῖο σέο σεο σεῦ σευ σέθεν = σοῦ", "τοι τοί = σοι", "ὑμέων ὑμείων = ὑμῶν", "ὑμέας = ὑμᾶς")),
    Own("EA", "325 D", ("ἐγώ", "ἡμεῖς"), ("ἄμμες = ἡμεῖς", "ἄμμι ἄμμιν = ἡμῖν", "ἄμμε = ἡμᾶς")),
    Own("EA", "325 D", ("σύ", "ὑμεῖς"), ("ὔμμες = ὑμεῖς", "ὔμμι ὔμμιν = ὑμῖν", "ὔμμε = ὑμᾶς")),
    Own("E", "", ("οἴομαι",), ("ὀΐω οἴω = οἶμαι",)),
    Own("E", "325 D", ("σύ",), ("τύνη = σύ", "τεΐν = σοί")),
    Own("D", "325 D", ("σύ",), ("τύ = σύ", "τίν = σοί")),
    Own("EI", "325 D", ("σφεῖς",), (
        "σφέων σφεων σφείων = σφῶν, αὐτῶν", "σφέας σφεας = σφᾶς, αὐτούς", "σφι σφιν σφισι σφισιν = σφίσι, αὐτοῖς",
        "σφεα = σφέα, αὐτά")),
    Own("EI", "325 D", (), ("μιν = αὐτόν, αὐτήν",)),
    Own("DP", "325 D", (), ("νιν = αὐτόν, αὐτήν",)),
    Own("I", "329 D", ("ἑαυτοῦ", "ἐμαυτοῦ", "σεαυτοῦ", "σαυτοῦ"), (
        "ἑωυτοῦ = ἑαυτοῦ", "ἑωυτῆς = ἑαυτῆς", "ἑωυτῷ = ἑαυτῷ", "ἑωυτῇ = ἑαυτῇ", "ἑωυτόν = ἑαυτόν", "ἑωυτήν = ἑαυτήν",
        "ἑωυτό = ἑαυτό", "ἑωυτῶν = ἑαυτῶν", "ἑωυτοῖσι = ἑαυτοῖς", "ἑωυτῇσι = ἑαυταῖς", "ἑωυτούς = ἑαυτούς",
        "ἑωυτάς = ἑαυτάς", "ἐμεωυτοῦ = ἐμαυτοῦ", "ἐμεωυτῷ = ἐμαυτῷ", "ἐμεωυτόν = ἐμαυτόν", "σεωυτοῦ = σεαυτοῦ",
        "σεωυτῷ = σεαυτῷ", "σεωυτόν = σεαυτόν")),
    Own("I", "68 D", ("αὐτός", "ταὐτός"), (
        "ὡυτός = ὁ αὐτός", "ὡυτοί = οἱ αὐτοί", "τὠυτό = τὸ αὐτό", "τὠυτοῦ = τοῦ αὐτοῦ", "τὠυτῷ = τῷ αὐτῷ")),
    Own("E", "332 D", ("ὁ", "ὅς"), ("τοῖο = τοῦ", "τάων = τῶν", "τῇς = ταῖς")),
    Own("EI", "332 D", ("ὁ",), ("τοῖσι τοῖσιν = τοῖς", "τῇσι τῇσιν = ταῖς")),
    Own("I", "333 D", ("ὅδε",), ("τοῖσιδε = τοῖσδε", "τῇσιδε = ταῖσδε")),
    Own("ED", "332 D", ("ὁ",), ("τοί = οἱ", "ταί = αἱ")),
    Own("EI", "334 D", ("τις", "τίς"), (
        "τέο τεῦ = τοῦ", "τευ τεο = του", "τέῳ = τῷ", "τεῳ = τῳ", "τέων = τίνων", "τεων = τινῶν", "τέοισι = τίσι",
        "τεοισι = τισί")),
    Own("EI", "339 D", ("ὅστις",), ("ὅττεο ὅττευ ὅτευ = ὅτου", "ὅτεῳ = ὅτῳ", "ὅτεων = ὅτων", "ὁτέοισι = ὅτοις", "ἅσσα = ἅττα")),
    Own("I", "132 D", (), (
        "ὅκως = ὅπως", "ὁκόσος = ὁπόσος", "κῶς = πῶς", "κως = πως", "κοῦ = ποῦ", "κου = που", "κῇ = πῇ", "κῃ = πῃ", "κω = πω",
        "οὔκω = οὔπω", "μήκω = μήπω", "κότε = πότε", "κοτε = ποτε", "ὁκότε = ὁπότε", "οὔκοτε = οὔποτε", "μήκοτε = μήποτε",
        "οὐδέκοτε = οὐδέποτε", "ὅκῃ = ὅπῃ", "ὅκου = ὅπου", "κόθεν = πόθεν", "ὁκόθεν = ὁπόθεν", "κόσος = πόσος",
        "κότερον = πότερον", "κότερα = πότερα", "ὁκότε = ὁπότε", "ὁκότερος = ὁπότερος", "κοῖος = ποῖος")),
    Own("E", "340 D", (), ("ὅππως = ὅπως", "ὁππότε = ὁπότε", "ὅππῃ = ὅπῃ", "ὁππόθεν = ὁπόθεν", "ὅττι = ὅτι")),
    Own("I", "126 D", (), ("ἐνθαῦτα = ἐνταῦθα", "ἐνθεῦτεν = ἐντεῦθεν")),
    Own("EIP", "38", (), ("αἰεί αἰέν = ἀεί",)),
    Own("E", "181 D", (), ("κε κεν = ἄν",)),
    Own("DE", "75 D", (), ("ποτί προτί = πρός",)),
    Own("EIP", "37 D", (), ("εἵνεκα εἵνεκεν = ἕνεκα",)),
    Own("I", "", (), ("ὦν = οὖν", "τοιγαρῶν = τοιγαροῦν")),
    Own("EI", "", ("ἱερός", "ἱερόν"), (
        "ἱρός = ἱερός", "ἱρή = ἱερά", "ἱρόν = ἱερόν", "ἱροῦ = ἱεροῦ", "ἱρῆς = ἱερᾶς", "ἱρῷ = ἱερῷ", "ἱρῇ = ἱερᾷ", "ἱρήν = ἱεράν",
        "ἱροί = ἱεροί", "ἱραί = ἱεραί", "ἱρά = ἱερά", "ἱρῶν = ἱερῶν", "ἱροῖσι ἱροῖσιν = ἱεροῖς", "ἱρῇσι ἱρῇσιν = ἱεραῖς",
        "ἱρούς = ἱερούς", "ἱράς = ἱεράς")),
    Own("I", "275 D", ("ἱερεύς",), (
        "ἱρεύς = ἱερεύς", "ἱρέος ἱερέος = ἱερέως", "ἱρέα = ἱερέα", "ἱρέες ἱερέες = ἱερεῖς", "ἱρέων = ἱερέων", "ἱρέας = ἱερέας",
        "ἱρεῦσι = ἱερεῦσι")),
    Own("I", "", ("μέγεθος",), ("μέγαθος = μέγεθος", "μεγάθεος = μεγέθους", "μεγάθεϊ μεγάθει = μεγέθει")),
    Own("I", "347 D", (), ("τριήκοντα = τριάκοντα", "τεσσεράκοντα = τετταράκοντα", "διηκόσιοι = διακόσιοι")),
    Own("EI", "347 D", (), ("δυώδεκα = δώδεκα",)),
    Own("E", "349 D", (), ("δύω = δύο",)),
    Own("I", "349 D", (), (
        "τέσσερες = τέτταρες", "τέσσερα = τέτταρα", "τεσσέρων = τεττάρων", "τέσσερσι τέσσερσιν = τέτταρσι",
        "τέσσερας = τέτταρας", "δυοῖσι δυῶν = δυοῖν")),
    Own("I", "641 D", ("χράομαι", "χράω"), ("χρᾶσθαι = χρῆσθαι", "χρᾶται = χρῆται", "ἐχρᾶτο = ἐχρῆτο", "χρᾷ = χρῇ")),
    Own("EP", "", (), ("ἐνί εἰν εἰνί = ἐν", "παραί = παρά", "ὑπαί = ὑπό")),
    Own("EI", "275 D", ("ναῦς",), (
        "νηῦς = ναῦς", "νηός νεός = νεώς", "νῆα νέα = ναῦν", "νέες = νῆες", "νηῶν = νεῶν", "νηυσί νηυσίν νήεσσι νήεσσιν νέεσσι νέεσσιν = ναυσί",
        "νῆας νέας = ναῦς")),
    Own("EI", "285", ("δόρυ",), (
        "δουρός δούρατος = δόρατος", "δουρί δούρατι = δόρατι", "δοῦρε = δόρατε", "δοῦρα δούρατα = δόρατα", "δούρων = δοράτων",
        "δούρεσσι δούρασι = δόρασι")),
    Own("EI", "285", ("γόνυ",), (
        "γουνός γούνατος = γόνατος", "γοῦνα γούνατα = γόνατα", "γούνων = γονάτων", "γούνεσσι γούνασι γούνασιν = γόνασι")),
    Own("E", "285 D", ("υἱός", "υἱεύς"), (
        "υἷος υἱέος = υἱοῦ", "υἷι υἱέϊ = υἱῷ", "υἷα υἱέα = υἱόν", "υἷες υἱέες = υἱεῖς", "υἷας υἱέας = υἱεῖς", "υἱάσι υἱάσιν = υἱέσι")),
    Own("E", "257 D", ("χρώς",), ("χροός = χρωτός", "χροΐ = χρωτί", "χρόα = χρῶτα")),
    Own("E", "262 D", ("ἀνήρ",), (
        "ἀνέρος = ἀνδρός", "ἀνέρι = ἀνδρί", "ἀνέρα = ἄνδρα", "ἀνέρες = ἄνδρες", "ἀνέρων = ἀνδρῶν", "ἀνέρας = ἄνδρας",
        "ἄνδρεσσι ἄνδρεσσιν = ἀνδράσι")),
    Own("EP", "262 D", ("πατήρ", "μήτηρ", "θυγάτηρ"), (
        "πατέρος = πατρός", "πατέρι = πατρί", "μητέρος = μητρός", "μητέρι = μητρί", "θυγατέρος = θυγατρός",
        "θυγατέρι = θυγατρί", "θύγατρα = θυγατέρα", "θύγατρες = θυγατέρες", "θύγατρας = θυγατέρας",
        "θυγατέρεσσι = θυγατράσι")),
    Own("E", "250 D", ("πούς",), ("πόδεσσι πόδεσσιν ποσσί ποσσίν = ποσί",)),
    Own("EI", "311 D", ("πολύς",), ("πολλός = πολύς", "πολλόν = πολύ, πολύν", "πουλύς = πολύς")),
    Own("E", "311 D", ("πολύς",), (
        "πολέος = πολλοῦ", "πολέες πολεῖς = πολλοί", "πολέων = πολλῶν", "πολέας = πολλούς",
        "πολέσι πολέσσι πολέεσσι πολέσιν πολέσσιν πολέεσσιν = πολλοῖς")),
    Own("I", "33 D", ("πολύς", "πλείων"), ("πλεῦνες = πλείονες", "πλεῦνας = πλείονας", "πλεύνων = πλειόνων", "πλεῦν = πλέον")),
    Own("EIP", "333 D", ("ἐκεῖνος",), (
        "κεῖνος = ἐκεῖνος", "κείνη = ἐκείνη", "κεῖνο = ἐκεῖνο", "κείνου = ἐκείνου", "κείνης = ἐκείνης", "κείνῳ = ἐκείνῳ",
        "κείνῃ = ἐκείνῃ", "κεῖνον = ἐκεῖνον", "κείνην = ἐκείνην", "κεῖνοι = ἐκεῖνοι", "κεῖναι = ἐκεῖναι",
        "κεῖνα = ἐκεῖνα", "κείνων = ἐκείνων", "κείνοις κείνοισι κείνοισιν = ἐκείνοις", "κείνους = ἐκείνους",
        "κείνας = ἐκείνας")),
    Own("E", "768 D", ("εἰμί",), (
        "ἐσσί ἐσσι = εἶ", "ἔασι ἔασιν = εἰσί", "ἦα ἔα ἔον = ἦν", "ἔησθα = ἦσθα", "ἦεν ἔην ἤην = ἦν", "ἔσαν = ἦσαν",
        "ἔμμεναι ἔμμεν ἔμεναι ἔμεν = εἶναι", "ἔσσο = ἴσθι", "ἔσσεται ἔσεται ἐσσεῖται = ἔσται")),
    Own("EI", "768 D", ("εἰμί",), (
        "εἰμέν = ἐσμέν", "εἶς εἰς = εἶ", "ἐών = ὤν", "ἐοῦσα = οὖσα", "ἐόν = ὄν", "ἐόντος = ὄντος", "ἐούσης = οὔσης",
        "ἐόντι = ὄντι", "ἐούσῃ = οὔσῃ", "ἐόντα = ὄντα", "ἐοῦσαν = οὖσαν", "ἐόντε = ὄντε", "ἐόντες = ὄντες",
        "ἐοῦσαι = οὖσαι", "ἐόντων = ὄντων", "ἐουσέων ἐουσῶν = οὐσῶν", "ἐοῦσι ἐοῦσιν ἐόντεσσι ἐόντεσσιν = οὖσι",
        "ἐούσῃσι = οὔσαις", "ἐόντας = ὄντας", "ἐούσας = οὔσας", "ἔω = ὦ", "ἔῃς = ᾖς", "ἔῃ ἔῃσι ἔῃσιν ᾖσι ᾖσιν = ᾖ",
        "ἔωμεν = ὦμεν", "ἔωσι ἔωσιν = ὦσι", "ἔοι = εἴη", "ἔοις = εἴης", "ἔσκε ἔσκεν = ἦν", "ἔσκον = ἦν, ἦσαν")),
    Own("EI", "794 D", ("οἶδα",), (
        "ἴδμεν = ἴσμεν", "οἴδασι = ἴσασι", "ἴδμεναι = εἰδέναι", "ᾔδεα = ᾔδη", "ᾔδεε = ᾔδει",
        "εἴδομεν = εἰδῶμεν", "εἴδετε = εἰδῆτε", "εἰδέω = εἰδῶ", "ἠείδης = ᾔδησθα", "ἠείδη = ᾔδει", "ἰδυῖα = εἰδυῖα")),
    Own("EIK", "794 D", ("οἶδα",), ("οἶδας = οἶσθα",)),
    Own("EI", "773 D", ("εἶμι",), (
        "εἶσθα = εἶ", "ἤια = ᾖα", "ἤιε ἤιεν ἴε ἴεν = ᾔει", "ἤισαν ἤιον = ᾖσαν", "ἴμεναι ἴμεν = ἰέναι")),
    Own("E", "783 D", ("φημί",), ("φῆ = ἔφη", "φάν ἔφαν φάσαν = ἔφασαν", "φάτο ἔφατο = ἔφη", "φάντο ἔφαντο = ἔφασαν")),
    Own("EI", "791 D", ("κεῖμαι",), ("κέεται = κεῖται", "κείαται κέαται = κεῖνται", "κείατο κέατο = ἔκειντο")),
    Own("E", "789 D", ("ἧμαι",), ("εἵαται ἕαται = ἧνται", "εἵατο ἕατο = ἧντο")),
)


def _own_words() -> dict[tuple[str, str], tuple[Own, str]]:
    """{(headword, form): (its group, the Attic for it)}; the headword is "" for a word that's known by itself. The
    forms are as match_key has them, so ὦν (οὖν) isn't ὤν, and τῇς isn't τῆς."""
    out: dict[tuple[str, str], tuple[Own, str]] = {}
    for own in _OWN:
        for line in own.words:
            there, attic = line.split(" = ")
            for form in there.split():
                for lemma in own.lemmas or ("",):
                    out.setdefault((lemma and _key(lemma), match_key(form)), (own, attic))
    return out


OWN = _own_words()


# ---------------------------------------------------------------- explaining a form

def writer(urn: str) -> str:
    """The dialect of a text's author, by the letters of NAMES, or "" for Attic and what's unknown."""
    m = re.search(r"tlg(\d{4})", urn or "")
    return WRITERS.get(m[1], "") if m else ""


def named(of: str, by: str = "") -> str:
    """The dialects' names: "Epic and Ionic", or only the author's own, if it's one of them."""
    if by and by in of:
        return NAMES[by]
    its = [NAMES[c] for c in of]
    its = [its[0], *(n[0].lower() + n[1:] if n in ("Later Greek", "Poetic") else n for n in its[1:])]
    return its[0] if len(its) == 1 else ", ".join(its[:-1]) + " and " + its[-1]


def own_word(lemma: str, form: str, by: str = "") -> Dialect | None:
    """What the list of words that go their own way says of a form."""
    k = match_key(form)
    found = OWN.get((_key(lemma), k)) or OWN.get(("", k))
    if found is None:
        return None
    own, attic = found
    if not set(own.of) & set(MIXES[by]) or _key(form) == "τοι" and by not in tuple("EID"):      # elsewhere a particle
        return None
    return Dialect(named(own.of, by), attic, "", (own.section,) if own.section else ())


def _steps(k: str, tag: str, lemma: str) -> Iterable[tuple[int, int, str, Rule | None]]:
    """What one rule makes of a form's letters: (where, up to where, what's put there, the rule, or None for the
    augment)."""
    if re.match(PAST, tag):
        for made in _augmented(k, lemma):
            same = next((n for n in range(1, len(made)) if made[-n] != k[-n:][:1]), len(made))
            yield 0, len(k) - same + 1, made[:len(made) - same + 1], None
    for rule in (*RULES, *_SMOOTH):
        if (rule.tags is None or rule.tags.match(tag)) and (rule.lemmas is None or rule.lemmas.search(lemma)):
            for m in rule.find.finditer(k):
                yield m.start(), m.end(), rule.put, rule


def _short(k: str, tag: str) -> str:
    """Letters without a ν that comes and goes: ἔλυσεν and ἔλυσε are one."""
    return k[:-1] if k.endswith(("σιν", "ξιν", "ψιν")) or k.endswith("εν") and tag[:3] == "v3s" else k


def by_rules(form: str, tag: str, attic: str, lemma: str = "") -> list[Rule | None] | None:
    """The fewest rules that turn a form into the Attic one that means the same, None among them being the augment. None
    if they can't, [] if there's no difference. No rule may change what another has made."""
    goal = _short(_key(attic), tag)
    start = _short(_key(form), tag)
    if start == goal:
        return []
    seen = {start}
    lemma = _key(lemma)
    level: list[tuple[str, tuple[tuple[int, int], ...], list]] = [(start, (), [])]
    for _ in range(MOST):
        after = []
        for k, done, rules in level:
            for a, b, put, rule in _steps(k, tag, lemma):
                if any(a < y and x < b for x, y in done):
                    continue
                made = k[:a] + put + k[b:]
                if made == goal:
                    return rules + [rule]
                if made not in seen:
                    seen.add(made)
                    longer = len(put) - (b - a)
                    moved = tuple((x + longer, y + longer) if x >= b else (x, y) for x, y in done)
                    after.append((made, (*moved, (a, a + len(put))), rules + [rule]))
        level = after
    return None


def _accent(form: str) -> int:
    """How many letters come after the one with the accent, or -1."""
    after = 0
    for c in reversed(unicodedata.normalize("NFD", form)):
        if c in "\u0300\u0301\u0342":
            return after
        after += c.isalpha()
    return -1


def explain(lemma: str, form: str, meant: Iterable[tuple[str, str]], by: str = "") -> Dialect | None:
    """What a form of a headword is in Attic. meant: (what it can be here, the Attic form for that). None if there's no
    telling: if no rules lead there, or they lead to different forms."""
    best: list[tuple[int, str, str, list]] = []
    for tag, attic in meant:
        rules = by_rules(form, tag, attic, lemma)
        if rules == []:
            return None                                 # it's an Attic form too
        if rules:
            best.append((len(rules), _short(_key(attic), tag), attic, rules))
    if not best:
        return None
    fewest = min(b[0] for b in best)
    its = [b for b in best if b[0] == fewest]
    if len({k for _, k, _, _ in its}) != 1:
        return None
    _, _, attic, rules = min(its, key=lambda b: len(b[2]))
    if all(r and r.find.pattern.endswith("η") and r.put == "α" for r in rules) and _accent(attic) != _accent(form):
        return None                                     # Ἰωνίην isn't Ἰωνιάν: it has been given the wrong headword
    common = "".join(c for c in (rules[0].of if rules[0] else _NO_AUGMENT_IN)
                     if all(c in (r.of if r else _NO_AUGMENT_IN) for r in rules))
    if not set(common) & set(MIXES[by]):
        return None                                     # no one dialect does all of that, or not this author's
    sections = tuple(dict.fromkeys(r.section if r else "438" for r in rules if r is None or r.section))
    whys = tuple(dict.fromkeys(r.why if r else _NO_AUGMENT for r in rules))
    if form[:1].isupper():
        attic = attic[:1].upper() + attic[1:]
    return Dialect(named(common, by), attic, ", ".join(whys), sections)
