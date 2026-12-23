"""The Attic forms of Greek verbs, from their principal parts, after Smyth's tables (§ 383-422, 768-799).

Each principal part gives the tenses made from its stem. The stem without its augment, the imperfect's augment, and
whether a part is an aorist or a perfect aren't given: every way it could be is made, and the way Morpheus has the most
forms of is taken.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator

from scriptorium.forms.greek_accents import BACK, LAST, LAST_CIRCUMFLEX, PENULT, Placer, letters, nuclei, syllables
from scriptorium.forms.greek_nouns import Decliner, Genders, in_menos, participle
from scriptorium.lang.greek import ROUGH, SMOOTH, bare
from scriptorium.texts.principal_parts import PREVERBS, is_compound, joined, principal_parts

Made = dict[str, list[str]]             # {what it is, in nine letters: the forms it could have}
PEOPLE = ("1s", "2s", "3s", "1p", "2p", "3p")
COMMANDS = ("2s", "3s", "2p", "3p")
FIRST = "first"                         # an accent on the first syllable of the ending: τιθῶμεν, λυθεῖεν

PRESENT = "ω εις ει ομεν ετε ουσι"
SUBJUNCTIVE = "ω ῃς ῃ ωμεν ητε ωσι"
OPTATIVE = "οιμι οις οῑ οιμεν οιτε οιεν"
CONTRACT_OPTATIVE = "οιην/οιμι οιης/οις οιη/οῑ οιμεν/οιημεν οιτε/οιητε οιεν/οιησαν"
PAST = "ον ες ε ομεν ετε ον"
IMPERATIVE = "ε ετω ετε οντων"
MIDDLE, MIDDLE_SUBJUNCTIVE = "ομαι ῃ/ει εται ομεθα εσθε ονται", "ωμαι ῃ ηται ωμεθα ησθε ωνται"
MIDDLE_OPTATIVE, MIDDLE_PAST = "οιμην οιο οιτο οιμεθα οισθε οιντο", "ομην ου ετο ομεθα εσθε οντο"
MIDDLE_IMPERATIVE = "ου εσθω εσθε εσθων"
SIGMATIC = {"i": "α ας ε αμεν ατε αν", "s": SUBJUNCTIVE, "o": "αιμι ειας/αις ειε/αῑ αιμεν αιτε ειαν/αιεν"}
SIGMATIC_MIDDLE = {"i": "αμην ω ατο αμεθα ασθε αντο", "s": MIDDLE_SUBJUNCTIVE, "o": "αιμην αιο αιτο αιμεθα αισθε αιντο"}
PASSIVE = {"i": "ην ης η ημεν ητε ησαν", "s": SUBJUNCTIVE, "o": "ειην ειης ειη ειμεν/ειημεν ειτε/ειητε ειεν/ειησαν"}
PERFECT, PLUPERFECT = "α ας ε αμεν ατε ᾱσι", "η/ειν ης/εις ει εμεν ετε εσαν"
# the perfect middle by the last letter of its stem: -μαι -σαι -ται -μεθα -σθε. Two for γ, μ and σ: ἐλήλεγκται has the
# nasal of ἐλέγχω, πέπεμπται that of πέμπω and πέφανται that of φαίνω
PERFECT_MIDDLE = {"μ": ("μμαι ψαι πται μμεθα φθε", "μμαι μψαι μπται μμεθα μφθε"), "γ": ("γμαι ξαι κται γμεθα χθε", "γμαι γξαι γκται γμεθα γχθε"),
                  "σ": ("σμαι σαι σται σμεθα σθε", "σμαι νσαι νται σμεθα νθε"), "λ": ("λμαι λσαι λται λμεθα λθε",),
                  "ρ": ("ρμαι ρσαι ρται ρμεθα ρθε",), "": ("μαι σαι ται μεθα σθε νται",)}
LONG = {"η": "αεη", "ω": "οω", "ῃ": ("αι", "ει", "ᾳ"), "ῳ": ("οι",), "ηυ": ("αυ", "ευ"), "ει": ("ε", "ει"), "εω": ("ω", "ο"),
        "ι": "ι", "υ": "υ", "ευ": ("ευ",), "ᾱ": "α"}
AUGMENTS = {"α": ("η",), "ε": ("η", "ει"), "ο": ("ω", "εω"), "αι": ("ῃ",), "ει": ("ει", "ῃ"), "οι": ("ῳ", "εῳ", "οι"), "αυ": ("ηυ",),
            "ευ": ("ηυ", "ευ"), "ᾳ": ("ῃ",), "ω": ("ω", "εω")}
AUGMENTS = {unicodedata.normalize("NFD", k): tuple(unicodedata.normalize("NFD", x) for x in v) for k, v in AUGMENTS.items()}
LONG = {unicodedata.normalize("NFD", k): tuple(unicodedata.normalize("NFD", x) for x in v) for k, v in LONG.items()}
ROOT_AORIST = re.compile(r"(?:β|στ|τλ|φθ|σβ|δρ)[ηα]ν$|(?:γν|αλ|βι|ἁλ)ων$|[δφ]υν$")


# ---------------------------------------------------------------- stems and augments

def _start(word: str) -> tuple[str, str, str]:
    """A word that begins with a vowel, as (its breathing, its first vowels without it, the rest); ("", "", word) if it
    begins with a consonant."""
    ns = nuclei(word)
    if not ns or ns[0].start:
        return "", "", word
    first = word[:ns[0].end]
    mark = ROUGH if ROUGH in first else SMOOTH if SMOOTH in first else ""
    return mark, first.replace(ROUGH, "").replace(SMOOTH, ""), word[ns[0].end:]


def _breathe(vowels: str, mark: str) -> str:
    """Vowels with a breathing, on the second of a diphthong."""
    k = max(i for i, c in enumerate(vowels) if not unicodedata.combining(c))
    if len([c for c in vowels if not unicodedata.combining(c)]) > 1 and vowels[:2] in ("εω", "εο"):
        k = 0
    return vowels[:k + 1] + mark + vowels[k + 1:]


def augmented(stem: str) -> list[str]:
    """What a stem could be with an augment: λυ- ἐλυ-, ἀγ- ἠγ-, ἐχ- εἰχ-, ὁρα- ἑωρα-. (Morpheus also has Homer's without
    one, ἔχον.)"""
    mark, vowels, rest = _start(stem)
    if not vowels:
        doubled = "ρρ" + stem[1:].replace(ROUGH, "", 1) if stem[:1] == "ρ" else stem
        return ["ε" + SMOOTH + doubled] + (["η" + SMOOTH + stem] if stem[:3] in ("βου", "δυν", "μελ") else [])
    if vowels not in AUGMENTS:
        return [stem] + (["ε" + SMOOTH + vowels + rest] if vowels in ("ω", "η") else [])
    return [_breathe(a, mark) + rest for a in AUGMENTS[vowels]] + (["ε" + SMOOTH + vowels + rest] if vowels == "ω" else [])


def unaugmented(stem: str) -> list[str]:
    """What a stem with an augment could be without: ἐλυσ- λυσ-, ἠγαγ- ἀγαγ-, εἰδ- ἰδ-."""
    mark, vowels, rest = _start(stem)
    if vowels == "ε" and rest[:1] and rest[0] not in "αεηιουω":
        return [("ρ" + ROUGH + rest[2:] if rest.startswith("ρρ") else rest), stem]
    out = [_breathe(x, mark) + rest for x in LONG.get(vowels, (vowels,) if vowels else ())]
    if vowels == "ει":                                  # εἷλον, ἑλεῖν; εἶδον, ἰδεῖν
        out.append("ι" + mark + rest)
    if vowels.startswith("ε") and len(vowels) > 1:      # ἔωσα, ὦσαι; ἐάλων, ἁλῶναι
        out.append(_breathe(vowels[1:], mark) + rest)
    return list(dict.fromkeys([*out, stem]))


LATE = ("ειπ", "ελθ", "ευρ", "ιδ", "λαβ")          # with the imperatives εἰπέ, ἐλθέ, εὑρέ, ἰδέ, λαβέ (§424)


class Stem:
    """A stem, and the first syllable of the word its accent can go back to."""
    __slots__ = ("floor", "text")

    def __init__(self, text: str, floor: int = 0):
        self.text, self.floor = letters(text), max(0, floor)


def _preverbs(word: str) -> Iterator[tuple[tuple[str, str, str], str, int]]:
    """The preverbs a word could begin with: (it, how it's written there, how many syllables that is)."""
    for preverb in PREVERBS:
        for written in dict.fromkeys([*(letters(p) for p in preverb), *_assimilated(preverb)]):
            if word.startswith(written) and (len(word) > len(written) + 1 or word[len(written):] == "ι"):     # ἀφίημι
                yield preverb, written, syllables(written)


def _assimilated(preverb: tuple[str, str, str]) -> list[str]:
    first = letters(preverb[0])
    more = [first[:-1] + x for x in ("μ", "γ", "λ", "ρ")] if first.endswith("ν") else []
    if first.startswith("σ") and more:
        more += ["συσ", "συ"]
    return more + (["πρου"] if first == "προ" else [])


def without_augment(stem: str) -> list[Stem]:
    """What a tense's augmented stem could be in the moods that have none, whole or after a preverb: ἀπελυσ- ἀπολυσ-."""
    out = [Stem(s) for s in unaugmented(stem)]
    for preverb, written, _ in _preverbs(stem):
        rest = stem[len(written):]
        mark, vowels, _ = _start(rest)
        rough = ROUGH if written == letters(preverb[2]) != letters(preverb[1]) else SMOOTH
        if vowels and not mark:
            rest = _breathe(vowels, rough) + rest[len(vowels):]
        elif not vowels:
            continue
        out += [Stem(joined(preverb, s), _last(preverb, s)) for s in unaugmented(rest)]
    return out


def _last(preverb: tuple[str, str, str], rest: str) -> int:
    """The last syllable of a preverb before a stem: a compound's accent goes back no further (ἀπόδος)."""
    vowel = bool(_start(rest)[1])
    return syllables(preverb[1] if vowel else preverb[0]) - 1


def with_augment(stem: str, verb: str = "") -> list[Stem]:
    """What a present stem could be in the imperfect, the likeliest first: ἀπολυ- ἀπελυ-, παρεχ- παρειχ-."""
    whole = [Stem(s) for s in augmented(stem)]
    out = []
    for preverb, written, _ in _preverbs(stem):
        rest = stem[len(written):]
        mark, vowels, after = _start(rest)
        if vowels and not mark:
            rest = _breathe(vowels, ROUGH if written == letters(preverb[2]) != letters(preverb[1]) else SMOOTH) + after
        for s in augmented(rest):
            word = joined(preverb, s)
            out.append(Stem(word, syllables(preverb[1])))
            if preverb[0] == "προ":
                out.append(Stem(word.replace("προε", "πρου").replace("προἐ", "πρου"), 1))
    if bare(stem).startswith("ανοιγ"):                  # ἀνέῳγον
        return sorted(out, key=lambda s: not bare(s.text).startswith("ανε"))
    if verb and is_compound(verb):                      # ὑπῆγον, not Homer's ὕπαγον; but ἐκάθιζον
        return out + [s for s in whole if s.text != letters(stem)]
    return whole + out


def floor_of(stem: str) -> int:
    """The first syllable an augmented or reduplicated stem's accent can go back to, if it begins with a preverb."""
    return max([n for _, _, n in _preverbs(stem)], default=0)


# ---------------------------------------------------------------- the endings on a stem

class Conjugator:
    """Makes the tenses of one verb."""

    def __init__(self, placer: Placer):
        self.p, self.d = placer, Decliner(placer)

    def put(self, stem: Stem, ending: str, where: str | int = BACK, vowel: str = "") -> list[str]:
        """One form: where as Placer.word has it, or FIRST."""
        if where == FIRST:
            ns = nuclei(letters(ending))
            where = LAST_CIRCUMFLEX if len(ns) == 1 and ns[0].long else syllables(stem.text)
        return self.p.word(stem.text, ending, where, vowel, stem.floor)

    def row(self, out: Made, mark: str, stem: Stem, ends: str, where: str | int = BACK, vowel: str = "",
            people: tuple[str, ...] = PEOPLE):
        """Persons of a tense: mark is its letters for tense, mood and voice."""
        for who, words in zip(people, ends.split()):
            if words != ".":
                out[f"v{who}{mark}---"] = [f for end in words.split("/") for f in self.put(stem, end, where, vowel)]

    @staticmethod
    def genders(out: Made, mark: str, made: Genders):
        """A participle: mark is its letters for tense and voice."""
        for gender, cells in made.items():
            for cell, forms in cells.items():
                out[f"t-{cell[0]}{mark[0]}p{mark[1]}{gender}{cell[1]}-"] = forms

    def middle_participle(self, out: Made, mark: str, stem: Stem, ending: str, vowel: str = ""):
        """-όμενος, -άμενος, -μένος."""
        full = self.put(stem, ending + "αις", BACK, vowel)[0]        # -ομέναις: the stem as it is with its ending
        base = letters(full)[:-3]
        self.genders(out, mark, in_menos(self.d, base, len(nuclei(base)) - 2))

    # -------------------------------------------------------- present, imperfect, future

    def thematic(self, stem: Stem, tense: str, voices: str, vowel: str = "") -> Made:
        """The present (without its past) or future of -ω. voices: a, and e or m or p; vowel: a contract verb's."""
        out: Made = {}
        moods = tense == "p"
        at = syllables(stem.text)
        for v in voices:
            active = v == "a"
            self.row(out, f"{tense}i{v}", stem, PRESENT if active else MIDDLE, vowel=vowel)
            if vowel and active:
                self.row(out, f"{tense}o{v}", stem, CONTRACT_OPTATIVE, vowel=vowel)
            else:
                self.row(out, f"{tense}o{v}", stem, OPTATIVE if active else MIDDLE_OPTATIVE, vowel=vowel)
            if moods:
                self.row(out, f"{tense}s{v}", stem, SUBJUNCTIVE if active else MIDDLE_SUBJUNCTIVE, vowel=vowel)
                self.row(out, f"{tense}m{v}", stem, IMPERATIVE if active else MIDDLE_IMPERATIVE, vowel=vowel, people=COMMANDS)
            if active:
                out[f"v--{tense}na---"] = self.put(stem, "εν", at, vowel) if vowel else self.put(stem, "ειν")
                self.genders(out, tense + "a", participle(self.d, stem.text, "ων", at if vowel else at - 1, vowel))
            else:
                out[f"v--{tense}n{v}---"] = self.put(stem, "εσθαι", vowel=vowel)
                self.middle_participle(out, tense + v, stem, "ομεν", vowel)
        return out

    def past(self, stem: Stem, voices: str, tense: str = "i", vowel: str = "") -> Made:
        """The imperfect, or the second aorist's indicative."""
        out: Made = {}
        for v in voices:
            self.row(out, f"{tense}i{v}", stem, PAST if v == "a" else MIDDLE_PAST, vowel=vowel)
        return out

    # -------------------------------------------------------- aorists

    def sigmatic(self, past: Stem, stem: Stem, voices: str) -> Made:
        """The first aorist, and a liquid's: ἔλυσα, ἔμεινα."""
        out: Made = {}
        at = syllables(stem.text)
        if "a" in voices:
            for mood, ends in SIGMATIC.items():
                self.row(out, f"a{mood}a", past if mood == "i" else stem, ends)
            self.row(out, "ama", stem, "ον ατω ατε αντων", people=COMMANDS)
            out["v--ana---"] = self.put(stem, "αι", PENULT)
            self.genders(out, "aa", participle(self.d, stem.text, "ᾱς", at - 1))
        if "m" in voices:
            for mood, ends in SIGMATIC_MIDDLE.items():
                self.row(out, f"a{mood}m", past if mood == "i" else stem, ends)
            self.row(out, "amm", stem, "αι ασθω ασθε ασθων", people=COMMANDS)
            out["v--anm---"] = self.put(stem, "ασθαι")
            self.middle_participle(out, "am", stem, "αμεν")
        return out

    def second_aorist(self, past: Stem, stem: Stem, voices: str) -> Made:
        """ἔλιπον, ἐγενόμην."""
        out = self.past(past, voices, "a")
        at = syllables(stem.text)
        if "a" in voices:
            self.row(out, "asa", stem, SUBJUNCTIVE)
            self.row(out, "aoa", stem, OPTATIVE)
            self.row(out, "ama", stem, IMPERATIVE, people=COMMANDS)
            if letters(stem.text) in LATE:
                out["v2sama---"] = self.put(stem, "ε", LAST) + out["v2sama---"]
            out["v--ana---"] = self.put(stem, "ειν", LAST_CIRCUMFLEX)
            self.genders(out, "aa", participle(self.d, stem.text, "ων", at))
        if "m" in voices:
            self.row(out, "asm", stem, MIDDLE_SUBJUNCTIVE)
            self.row(out, "aom", stem, MIDDLE_OPTATIVE)
            self.row(out, "amm", stem, MIDDLE_IMPERATIVE, people=COMMANDS)
            out["v2samm---"] = self.put(stem, "ου", LAST_CIRCUMFLEX)
            out["v--anm---"] = self.put(stem, "εσθαι", PENULT)
            self.middle_participle(out, "am", stem, "ομεν")
        return out

    def root_aorist(self, past: Stem, stem: Stem) -> Made:
        """ἔβην, ἔγνων, ἔδυν: past and stem end in their long vowel."""
        out: Made = {}
        self.row(out, "aia", past, "ν ς . μεν τε σαν")
        out["v3saia---"] = self.put(Stem(past.text[:-1], past.floor), past.text[-1] if past.text[-1] in "ηω" else past.text[-1] + "\u0304")
        root, long = Stem(stem.text[:-1], stem.floor), stem.text[-1]
        short = {"η": "α", "ω": "ο", "υ": "υ"}[long]
        long_v = long if long in "ηω" else "ῡ"
        subjunctive = {"η": SUBJUNCTIVE, "ω": "ω ῳς ῳ ωμεν ωτε ωσι", "υ": "υω υῃς υῃ υωμεν υητε υωσι"}[long]
        self.row(out, "asa", root, subjunctive, BACK if long == "υ" else FIRST)
        if long != "υ":
            i = short + "ι"
            self.row(out, "aoa", root, f"{i}ην {i}ης {i}η {i}μεν/{i}ημεν {i}τε/{i}ητε {i}εν/{i}ησαν", FIRST)
        self.row(out, "ama", root, f"{long_v}θι {long_v}τω {long_v}τε {short}ντων", people=COMMANDS)
        out["v--ana---"] = self.put(root, long_v + "ναι", PENULT)
        kind = {"η": "ᾱς", "ω": "ους", "υ": "ῡς"}[long]
        self.genders(out, "aa", participle(self.d, root.text, kind, syllables(root.text)))
        return out

    def passive(self, past: Stem, stem: Stem, future: bool = True) -> Made:
        """The aorist passive and the future made from it: ἐλύθην, λυθήσομαι."""
        out: Made = {}
        for mood, ends in PASSIVE.items():
            self.row(out, f"a{mood}p", past if mood == "i" else stem, ends, BACK if mood == "i" else FIRST)
        ends = "ητι ητω ητε εντων" if stem.text[-1:] in "θφχ" else "ηθι ητω ητε εντων"
        self.row(out, "amp", stem, ends, people=COMMANDS)
        out["v--anp---"] = self.put(stem, "ηναι", PENULT)
        self.genders(out, "ap", participle(self.d, stem.text, "εις", syllables(stem.text)))
        if future:
            out |= self.thematic(Stem(stem.text + "ησ", stem.floor), "f", "p")
        return out

    # -------------------------------------------------------- perfects

    def perfect(self, stem: Stem, past: Stem) -> Made:
        """The perfect and pluperfect active. The subjunctive and optative are its participle's with ὦ and εἴην."""
        out: Made = {}
        self.row(out, "ria", stem, PERFECT)
        self.row(out, "lia", past, PLUPERFECT)
        out["v--rna---"] = self.put(stem, "εναι", PENULT)
        made = participle(self.d, stem.text, "ως", syllables(stem.text))
        self.genders(out, "ra", made)
        _with_be(out, made, "a")
        return out

    def perfect_middles(self, stem: Stem, past: Stem) -> Iterator[Made]:
        """What λέλυμαι or γέγραμμαι could be the start of: stem and past as they are before -μαι."""
        last = stem.text[-1] if stem.text[-1] in PERFECT_MIDDLE else ""
        for ends in PERFECT_MIDDLE[last]:
            yield self._perfect_middle(stem, past, last, ends)

    def _perfect_middle(self, stem: Stem, past: Stem, last: str, ends: str) -> Made:
        out: Made = {}
        base, before = Stem(stem.text[:-len(last)] if last else stem.text, stem.floor), Stem(
            past.text[:-len(last)] if last else past.text, past.floor)
        self.row(out, "rie", base, ends)
        pasts = [e.replace("μαι", "μην").replace("αι", "ο") for e in ends.split()]
        self.row(out, "lie", before, " ".join(pasts))
        you = ends.split()[4][:-1]                                      # σθ, φθ, χθ
        self.row(out, "rme", base, f"{pasts[1]} {you}ω {you}ε {you}ων", people=COMMANDS)
        out["v--rne---"] = self.put(base, you + "αι", PENULT)
        made = in_menos(self.d, base.text + ends.split()[0][:-2] + "εν", syllables(base.text))
        self.genders(out, "re", made)
        _with_be(out, made, "e", not last)
        out |= self.thematic(Stem(base.text + (ends.split()[1][:-2] if last in "μγ" else "σ"), stem.floor), "t", "e")
        return out


BE = {"i": "εἰμί εἶ ἐστί ἐσμέν ἐστέ εἰσί", "l": "ἦ/ἦν ἦσθα ἦν ἦμεν ἦτε ἦσαν", "s": "ὦ ᾖς ᾖ ὦμεν ἦτε ὦσι",
      "o": "εἴην εἴης εἴη εἴημεν/εἶμεν εἴητε/εἶτε εἴησαν/εἶεν"}


def _with_be(out: Made, made: Genders, voice: str, plural_known: bool = True):
    """The perfect subjunctive and optative with their participle: λελυκὼς ὦ. plural_known: whether the 3rd plural
    indicative has a form of its own (λέλυνται, but γεγραμμένοι εἰσί)."""
    def words(who: str, be: str) -> list[str]:
        number = who[1] + "n"
        subjects = [made[g][number][0] for g in "mfn"]
        return [f"{_grave(s)} {b}" for s in subjects for b in be.split("/")]
    for mood in "so":
        for who, be in zip(PEOPLE, BE[mood].split()):
            out[f"v{who}r{mood}{voice}---"] = words(who, be)
    if not plural_known:
        out["v3prie---"], out["v3plie---"] = words("3p", "εἰσί"), words("3p", "ἦσαν")


def _grave(word: str) -> str:
    """A word with its last acute grave, as it's written before another."""
    marked = unicodedata.normalize("NFD", word)
    k = marked.rfind("\u0301")
    if k > 0 and not re.search("[αεηιουω]", letters(marked[k + 1:])):
        marked = marked[:k] + "\u0300" + marked[k + 1:]
    return unicodedata.normalize("NFC", marked)


# ---------------------------------------------------------------- a verb's principal parts, one by one

_LABEL = re.compile(r"^(?:\d )?(?:(?:fut|aor|impf|plup|perf|infin|ptc)\.? *)?(?:(?:act|mid|pass)\. *)?")


def parts_of(verb: str) -> list[str]:
    """Its principal parts after the first, each alternative by itself, without hyphens."""
    out = []
    for part in principal_parts(verb).split(",")[1:]:
        label = part.strip().split(" ")[0]
        if label in ("impf.", "plup."):
            continue
        for word in _LABEL.sub("", part.strip()).split(" or "):
            out.append(word.strip().lstrip("-"))
    return [w for w in out if w]


def ways(c: Conjugator, part: str, nasal: bool = False) -> Iterator[tuple[str, Made]]:
    """Everything a principal part could be the start of: (which tense, its forms). The caller takes the one Morpheus has
    the most forms of. nasal: whether the verb is in -νω (φαίνω: πέφασμαι, πέφανται)."""
    w = letters(part)
    for floor in dict.fromkeys((0, floor_of(w))):       # ἐλυ- could begin with ἐν
        yield from _ways(c, part, w, floor, nasal)


def _ways(c: Conjugator, part: str, w: str, floor: int, nasal: bool) -> Iterator[tuple[str, Made]]:
    if w.endswith("ω"):
        circumflex = "\u0342" in unicodedata.normalize("NFD", part)
        for vowel in ("ε", "α", "ο") if circumflex else ("",):
            yield "f", c.thematic(Stem(w[:-1]), "f", "am", vowel)
    if w.endswith(("ομαι", "ουμαι")):
        yield "f", c.thematic(Stem(w[:-4]), "f", "m") if w.endswith("ομαι") and not w.endswith("ουμαι") else \
            c.thematic(Stem(w[:-5]), "f", "m", "ε")
    if w.endswith("μαι"):
        for past in _pluperfects(w[:-3]):
            for made in list(c.perfect_middles(Stem(w[:-3], floor), past))[1 if nasal and w.endswith("σμαι") else 0:]:
                yield "r", made
    if w == letters("ἧκα"):                             # its other moods are only its compounds'
        yield "a", {f"v{who}aia---": [form] for who, form in zip(("1s", "2s", "3s", "3p"), ("ἧκα", "ἧκας", "ἧκε", "ἧκαν"))}
    elif w.endswith("α"):
        for stem in without_augment(w[:-1]):
            yield "a", c.sigmatic(Stem(w[:-1], floor), stem, "am")
        for past in _pluperfects(w[:-1]):
            yield "r", c.perfect(Stem(w[:-1], floor), past)
    if w.endswith("αμην"):
        for stem in without_augment(w[:-4]):
            yield "a", c.sigmatic(Stem(w[:-4], floor), stem, "m")
    if w.endswith("ομην"):
        for stem in without_augment(w[:-4]):
            yield "a", c.second_aorist(Stem(w[:-4], floor), stem, "m")
    if w.endswith("ον"):
        for stem in without_augment(w[:-2]):
            yield "a", c.second_aorist(Stem(w[:-2], floor), stem, "am")
    if ROOT_AORIST.search(w):
        for stem in without_augment(w[:-1]):
            if stem.text[-1] in "ηωυ":
                yield "a", c.root_aorist(Stem(w[:-1], floor), stem)
    if w.endswith("ην"):                                # (ἐλήφθην ends like ἔφθην)
        for stem in without_augment(w[:-2]):
            yield "p", c.passive(Stem(w[:-2], floor), stem)


def regular_parts(verb: str) -> list[list[str]]:
    """What the principal parts of a verb would be by the rules, for one that isn't in the list: for each tense, what it
    could be."""
    w = letters(verb)
    deponent = w.endswith("ομαι")
    stem = w[:-4] if deponent else w[:-1]
    starts: list[tuple[tuple[str, str, str] | None, str]] = [(None, stem)]
    for preverb, written, _ in _preverbs(stem):
        rest = stem[len(written):]
        mark, vowels, after = _start(rest)
        if vowels and not mark:
            rest = _breathe(vowels, ROUGH if written == letters(preverb[2]) != letters(preverb[1]) else SMOOTH) + after
        starts.append((preverb, rest))
    out: list[list[str]] = [[] for _ in range(5)]
    for preverb, simple in starts:
        for root, *ends in _endings(simple):
            past, twice = augmented(root)[0], reduplicated(root)
            made = (root + ends[0], past + ends[1] + ("άμην" if deponent else "α"), twice + ends[2] + "α", twice + ends[3] + "μαι",
                    past + ends[4] + "ην")
            for k, word in enumerate(made):
                if deponent and k == 0:
                    word = root + ends[0][:-1] + "ομαι" if ends[0].endswith("ω") else root + ends[0][:-2] + "οῦμαι"
                if deponent and k == 2:
                    continue
                out[k].append(joined(preverb, word) if preverb else word)
    return out


def _endings(stem: str) -> Iterator[tuple[str, str, str, str, str, str]]:
    """A present stem's root, and what comes after it in the future, aorist, perfect, perfect middle (before -μαι) and
    aorist passive."""
    last, two = stem[-1:], stem[-2:]
    if two == "ζζ":
        return
    if last in "αεο":
        for v in {"α": "ᾱη" if stem[-2:-1] in ("ε", "ι", "ρ") else "ηα", "ε": "ηε", "ο": "ω"}[last]:
            long = "ᾱ" if v == "ᾱ" else v
            yield stem[:-1] + long, "σω", "σ", "κ", "", "θ"
            if v in "αε":
                yield stem[:-1] + long, "σω", "σ", "κ", "σ", "σθ"
    elif last in "υι":
        yield stem, "σω", "σ", "κ", "", "θ"
        yield stem, "σω", "σ", "κ", "σ", "σθ"
    elif last == "ζ":
        yield stem[:-1], "ῶ", "σ", "κ", "σ", "σθ"
        yield stem[:-1], "σω", "σ", "κ", "σ", "σθ"
        yield stem[:-1], "ξω", "ξ", "χ", "γ", "χθ"
    elif two in ("σσ", "ττ", "πτ"):
        yield stem[:-2], *(("ψω", "ψ", "φ", "μ", "φθ") if two == "πτ" else ("ξω", "ξ", "χ", "γ", "χθ"))
    elif last in "κγχ":
        yield stem[:-1], "ξω", "ξ", "χ", "γ", "χθ"
    elif last in "πβφ":
        yield stem[:-1], "ψω", "ψ", "φ", "μ", "φθ"
    elif last in "τδθ":
        yield stem[:-1], "σω", "σ", "κ", "σ", "σθ"
    elif stem.endswith("αιν"):
        yield stem[:-3], "ανῶ", "ην", "αγκ", "ασ", "ανθ"
        yield stem[:-3], "ανῶ", "ᾱν", "αγκ", "ασ", "ανθ"
    elif two in ("υν", "ιν"):
        yield stem[:-1], "νῶ", "ν", "γκ", "σ", "νθ"
    elif two == "λλ":
        yield stem[:-2], "λῶ", "λ", "λκ", "λ", "λθ"
        if stem[-3:-2] == "ε":
            yield stem[:-3], "ελῶ", "ειλ", "ελκ", "ελ", "ελθ"
    elif two == "ιρ" and stem[-3:-2] in ("ε", "α"):
        yield stem[:-3], stem[-3] + "ρῶ", ("ει" if stem[-3] == "ε" else "η") + "ρ", "αρκ", "αρ", "αρθ"


def reduplicated(root: str) -> str:
    """A stem with its perfect's first syllable: λυ- λελυ-, θαυμα- τεθαυμα-, σκευα- ἐσκευα-, ἀγαπη- ἠγαπη-."""
    if _start(root)[1] or root[:1] in "ζξψρ" or root[1:2] and root[1] not in "αειουηωλρ" and root[:2] not in ("πν", "τμ", "κν", "θν") \
            or root[:2] == "γν":
        return augmented(root)[0]
    return {"θ": "τ", "φ": "π", "χ": "κ"}.get(root[0], root[0]) + "ε" + root


def _pluperfects(stem: str) -> list[Stem]:
    """What a perfect's stem could be in the pluperfect: λελυκ- ἐλελυκ-, and ἠγγελκ- as it is."""
    mark, vowels, _ = _start(stem)
    whole = [Stem(stem, floor_of(stem))] if vowels else [Stem("ἐ" + stem)]
    return whole + [s for s in with_augment(stem) if s.floor] + ([Stem("εἱ" + stem[2:])] if stem[:2] == "ε" + ROUGH else [])


def presents(c: Conjugator, verb: str) -> Iterator[tuple[str, str, Made]]:
    """Every way a verb in -ω or -ομαι could have its present and imperfect: (what kind it is, the section of Smyth, its
    forms)."""
    w = letters(verb)
    deponent = w.endswith("ομαι")
    stem, voices = (w[:-4], "e") if deponent else (w[:-1], "ae")
    vowels = {"α": ("α", "η"), "ε": ("ε",), "ο": ("ο",)}.get(stem[-1:], ("",))
    for vowel in (*vowels, "") if vowels != ("",) else ("",):
        base = stem[:-1] if vowel else stem
        name = f"verb in -{ {'α': 'ά', 'η': 'ά', 'ε': 'έ', 'ο': 'ό'}.get(vowel, '') }{'ομαι' if deponent else 'ω'}"
        made = c.thematic(Stem(base), "p", voices, vowel)
        short = vowel == "ε" and syllables(base) == max((n for _, _, n in _preverbs(base)), default=0)
        for past in with_augment(base, verb):
            whole = made | c.past(past, voices, vowel=vowel)
            section = {"": "383", "η": "395"}.get(vowel, "385")
            yield name, section, whole
            if short:                                   # πλέω: only -εε- and -εει- are contracted
                open_ = c.thematic(Stem(base + "ε"), "p", voices) | c.past(Stem(past.text + "ε", past.floor), voices)
                yield "verb in -έω, of one syllable", "397", {
                    t: forms if any("εε" in letters(f) for f in open_[t]) else open_[t] for t, forms in whole.items()}


