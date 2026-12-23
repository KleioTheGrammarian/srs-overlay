"""Latin forms with their long marks: a word's whole paradigm from its principal parts.

Which declension or conjugation a word has, and its stems, are William Whitaker's (lang/latin_morph.py). His tables have
no long marks, so the endings are here, after Allen & Greenough, and the marks of the stems are the dictionaries'
(latin.db: the card of a core word, Lewis's and Lewis & Short's principal parts). What no rule gives (sum, ego, vīs) is in
latin_irregular.py.
"""
from __future__ import annotations

import json
import re
import sqlite3
import zlib
from collections import defaultdict

from scriptorium.forms import latin_irregular as irregular
from scriptorium.forms.model import Paradigm
from scriptorium.lang.greek import nfc
from scriptorium.lang.latin import WORD_RE, bare, match_key, strip_marks, tidy_card
from scriptorium.lang.latin_morph import Entry, LatinMorph, plain_head

MARK = dict(zip("aeiouy", "āēīōūȳ"))
CASES = "ngdab"                     # the order of the endings below; the vocative is only given where it's its own
FIRST_DECLENSION, SECOND, THIRD, FOURTH, FIFTH = "1st declension", "2nd declension", "3rd declension", "4th declension", \
    "5th declension"


def join(stem: str, ending: str) -> str:
    """A stem and an ending. "<ī" is an ending that takes the stem's last letter away: fīli- and <ī are fīlī."""
    return stem[:-1] + ending[1:] if ending[:1] == "<" else stem + ending


def _row(text: str) -> tuple[tuple[str, ...], ...]:
    """ "a ae/āī" → (("a",), ("ae", "āī")), with "-" for no ending and "." for no form."""
    return tuple(() if w == "." else tuple("" if e == "-" else e for e in w.split("/")) for w in text.split())


# ---------------------------------------------------------------- nouns

# (declension, variant) as Whitaker numbers them: its name, § in Allen & Greenough, and its endings in the order of CASES,
# the singular's and the plural's. = is the nominative; what's after a / is also right. Then the vocative, if it's its own
NOUNS = {
    (1, 1): (FIRST_DECLENSION, "41", "= ae ae am ā", "ae ārum īs ās īs", ""),
    (1, 6): (FIRST_DECLENSION, "44", "= ēs/ae ae ēn/am ē/ā", "ae ārum īs ās īs", ""),
    (1, 7): (FIRST_DECLENSION, "44", "= ae ae ēn/am ē/ā", "ae ārum/um īs ās īs", "ē/a/ā"),
    (1, 8): (FIRST_DECLENSION, "44", "= ae ae ān/am ā", "ae ārum īs ās īs", "ā/a"),
    (2, 1): (SECOND, "46", "= ī ō um/om ō", "ī ōrum/um/om īs ōs īs", "e"),
    (2, 2): (SECOND, "46", "= ī ō = ō", "a ōrum/um īs a īs", ""),
    (2, 3): (SECOND, "47", "= ī ō um ō", "ī ōrum/um īs ōs īs", ""),
    (2, 4): (SECOND, "46", "= ī ō um ō", "ī ōrum/um īs ōs īs", "e"),
    (2, 5): (SECOND, "49", "= ī ō um ō", "ī ōrum/um īs ōs īs", "e"),
    (2, 6): (SECOND, "52", "= ī ō on/um ō", "ī/oe ōrum/ōn īs ōs īs", "e"),
    (2, 8): (SECOND, "52", "= ī ō = ō", "a ōrum/ōn īs a īs", ""),
    (3, 1): (THIRD, "57", "= is ī em e", "ēs um ibus ēs ibus", ""),
    (3, 2): (THIRD, "59", "= is ī = e", "a um ibus a ibus", ""),
    (3, 3): (THIRD, "72", "= is ī em e", "ēs ium ibus ēs/īs/eis ibus", ""),
    (3, 4): (THIRD, "69", "= is ī = ī", "ia ium ibus ia ibus", ""),
    (4, 1): (FOURTH, "89", "= ūs uī/ū um ū", "ūs uum/um ibus/ubus ūs ibus/ubus", ""),
    (4, 2): (FOURTH, "89", "= ūs ū/uī = ū", "ua uum ibus/ubus ua ibus/ubus", ""),
    (5, 1): (FIFTH, "96", "= ēī/eī/ē eī/ēī/ē em ē", "ēs ērum ēbus ēs ēbus", ""),
}
SINGULAR_ONLY, PLURAL_ONLY = "S", "M"               # Whitaker's kinds of noun
# i-stems with -im and -ī (§ 75, 76): only so, or as well
ONLY_IM = {"sitis", "tussis", "ravis", "buris", "amussis"}
OFTEN_IM = {"turris", "febris", "puppis", "securis", "restis", "pelvis", "navis", "clavis", "messis", "sementis", "strigilis"}
OFTEN_I = {"ignis", "imber", "civis", "classis", "finis", "avis", "amnis", "anguis", "axis", "bilis", "collis", "fustis",
           "orbis", "unguis", "vesper", "supellex"} | OFTEN_IM
# Whitaker's consonant stems whose genitive plural is in -ium after all (§ 66, 71)
LONG_PLURAL_GENITIVE = {"imber", "linter", "uenter", "uter", "caro", "lis", "mas", "nix", "nox", "faex", "faux", "fraus", "dos",
                        "os/oss", "as", "cliens", "adulescens", "parens", "penates", "optimates", "quiris", "samnis", "mus"}
SHORT_PLURAL_GENITIVE = {"canis", "iuuenis", "senex", "sedes", "uates", "panis", "strues", "ambages"}  # -um (§ 78)
FULL_FIFTH = {"dies", "res"}                        # the others have no plural but in -ēs (§ 98)
OWN_VOCATIVE_I = {"filius", "genius"}                # fīlī, as in names in -ius (§ 49)
LONG_FEMALE_PLURAL = {"dea", "filia"}                 # deābus (§ 43)


def noun(e, head: str, stem: str, nominative: str = "") -> Paradigm | None:
    """A noun's forms. e: Whitaker's entry, nominative: the one he has (it differs in a word only used in the plural);
    head and stem: the nominative and the stem, with their marks."""
    kind = NOUNS.get((e.which, e.var))
    if not kind:
        return None
    name, section, singular, plural, vocative = kind
    info = e.info.split() + ["X", "X"]
    gender, k = info[0].lower() if info[0] in "MFN" else "-", match_key(head)
    if e.which == 2 and gender == "n" and e.var != 8:       # consilium is of Whitaker's kind for fīlius
        _, _, singular, plural, vocative = NOUNS[2, 2]
        if head.endswith("us"):                             # vulgus, vīrus, pelagus
            plural = ". . . . ."
    if e.which < 4 and nominative != bare(head) and any(head == join(stem, x) for x in _row(plural)[0]):
        info[1] = PLURAL_ONLY                               # arma, tenebrae, māiōrēs: the headword is a plural
    forms: dict[str, tuple[str, ...]] = {}
    for number, row in (("s", _row(singular)), ("p", _row(plural))):
        if number == "s" and info[1] == PLURAL_ONLY or number == "p" and info[1] == SINGULAR_ONLY:
            continue
        for case, endings in zip(CASES, row):
            endings = _by_word(k, e, number + case, endings, stem)
            if e.which == 5 and k not in FULL_FIFTH and number == "p" and case not in "na":
                continue
            made = tuple(dict.fromkeys(head if x == "=" else join(stem, x) for x in endings))
            if made:
                forms[f"n-{number}---{gender}{case}-"] = made
    if (nominative := f"n-s---{gender}n-") in forms:
        own = tuple(join(stem, x) for x in _row(vocative)[0]) if vocative else forms[nominative]
        if e.var == 5 or e.which == 2 and k.endswith("ius") and (head[:1].isupper() or k in OWN_VOCATIVE_I):
            own = (stem[:-1] + "ī",)
        forms[f"n-s---{gender}v-"] = own
    if (nominative := f"n-p---{gender}n-") in forms:
        forms[f"n-p---{gender}v-"] = forms[nominative]
    return Paradigm("la", head, "n", name, section, forms, frozenset(t for t in forms if t[7] != "v"))


def _by_word(k: str, e, cell: str, endings: tuple[str, ...], stem: str) -> tuple[str, ...]:
    """The endings of a cell for this word, where it differs from others of its kind."""
    if e.which == 3 and e.var in (1, 2):
        ium = k in LONG_PLURAL_GENITIVE or f"{k}/{bare(stem)}" in LONG_PLURAL_GENITIVE
        if cell == "pg":
            return ("ium",) if k == "os" and ium else ("ium", "um") if ium else endings
        if cell == "pa" and e.var == 1 and (ium or stem.endswith(("āt", "tūt", "īt", "nt", "rt"))):
            return ("ēs", "īs")
        if cell == "sb" and k in ("imber", "uesper", "supellex", "rus"):
            return ("ī", "e") if k == "imber" else ("e", "ī")
    if e.which == 3 and e.var == 3:
        if cell == "sa" and k in ONLY_IM | OFTEN_IM:
            return ("im",) if k in ONLY_IM else ("im", "em") if k == "turris" else ("em", "im")
        if cell == "sb":
            return ("ī",) if k in ONLY_IM else ("ī", "e") if k in ("turris", "ignis") else ("e", "ī")
        if cell == "pg":
            return ("um", "ium") if k in SHORT_PLURAL_GENITIVE else ("ium", "um")
    if cell in ("pd", "pb") and e.which == 1 and k in LONG_FEMALE_PLURAL:
        return ("ābus", "īs")
    if cell in ("pd", "pb") and e.which == 4 and k in ("lacus", "tribus", "arcus", "partus", "artus", "specus", "quercus"):
        return ("ubus", "ibus")
    if cell == "sg" and e.which == 2 and k.endswith(("ius", "ium")):
        return ("<ī", "ī") if stem.endswith("ei") else ("ī", "<ī")      # Pompeī, but filiī or fīlī
    if e.which == 2 and stem.endswith("ei") and cell in ("pn", "pd", "pb"):
        return ("<ī", "ī") if cell == "pn" else ("<īs", "īs")
    if e.which == 5 and cell in ("sg", "sd") and not stem.endswith("i"):
        return ("eī", "ēī", "ē")                # reī, but diēī (§ 97)
    return endings


# ---------------------------------------------------------------- adjectives

BONUS = {"m": ("= ī ō um ō", "ī ōrum īs ōs īs"), "f": ("a ae ae am ā", "ae ārum īs ās īs"),
         "n": ("um ī ō um ō", "a ōrum īs a īs")}
TOTUS = {"m": ("= īus ī um ō", BONUS["m"][1]), "f": ("a īus ī am ā", BONUS["f"][1]), "n": ("um īus ī um ō", BONUS["n"][1])}
BREVIS = {"m": ("is is ī em ī", "ēs ium ibus ēs/īs ibus"), "n": ("e is ī e ī", "ia ium ibus ia ibus")}
ACER = {"m": ("= is ī em ī", BREVIS["m"][1]), "f": BREVIS["m"], "n": BREVIS["n"]}
FELIX = {"m": ("= is ī em ī/e", BREVIS["m"][1]), "n": ("= is ī = ī/e", BREVIS["n"][1])}
VETUS = {"m": ("= is ī em e/ī", "ēs um/ium ibus ēs/īs ibus"), "n": ("= is ī = e/ī", "a/ia um/ium ibus a/ia ibus")}
MELIOR = {"m": ("= is ī em e/ī", "ēs um ibus ēs/īs ibus"), "n": ("us is ī us e/ī", "a um ibus a ibus")}
ADJECTIVES = {(1, 1): (BONUS, "1st and 2nd declension", "110"), (1, 2): (BONUS, "1st and 2nd declension", "111"),
              (1, 3): (TOTUS, "1st and 2nd declension, genitive in -īus", "113"),
              (1, 4): (TOTUS, "1st and 2nd declension, genitive in -īus", "113"),
              (3, 1): (FELIX, "3rd declension, one ending", "118"), (3, 2): (BREVIS, "3rd declension, two endings", "116"),
              (3, 3): (ACER, "3rd declension, three endings", "115")}
# consonant stems (§ 121): -e, -um, -a
CONSONANT = {"caelebs", "compos", "deses", "diues", "hospes", "particeps", "pauper", "princeps", "sospes", "superstes",
             "uetus", "uber", "impos", "pubes"}


def adjective(e, head: str, stem: str, comparative: str, superlative: str) -> Paradigm | None:
    """An adjective's forms: head and stem, and those of the comparative (melior: meli-) and superlative (optim-), if it
    has them."""
    kind = ADJECTIVES.get((e.which, e.var))
    if not kind:
        return None
    endings, name, section = kind
    if match_key(head) in CONSONANT:
        endings, section = VETUS, "121"
    forms: dict[str, tuple[str, ...]] = {}
    _decline(forms, "a-", "---", "-", endings, head, stem)
    if head in (stem + "ī", stem + "ēs"):                   # singulī, plērīque
        forms = {t: f for t, f in forms.items() if t[2] == "p"}
    rare = endings is VETUS and match_key(head) not in ("uetus", "uber")       # no one wrote dīvita or paupera (§ 121)
    sure = {t for t in forms if t[7] != "v" and not (rare and t[2] == "p" and t[6:8] in ("nn", "na"))}
    if comparative:
        _decline(forms, "a-", "---", "c", MELIOR, comparative + "or", comparative + "ōr")
        for case in "nav":
            forms[f"a-s---n{case}c"] = (comparative + "us",)
    if superlative:
        _decline(forms, "a-", "---", "s", BONUS, superlative + "us", superlative)
    return Paradigm("la", head, "a", name, section, forms, frozenset(sure))


def _decline(forms: dict, start: str, middle: str, degree: str, endings: dict, head: str, stem: str):
    """Put an adjective's cells into forms. start, middle and degree are the letters around its number, gender and case."""
    for gender in "mfn":
        singular, plural = endings.get(gender) or endings["m"]
        for number, row in (("s", _row(singular)), ("p", _row(plural))):
            for case, ends in zip(CASES, row):
                forms[f"{start}{number}{middle}{gender}{case}{degree}"] = tuple(
                    head if x == "=" else join(stem, x) for x in ends)
            nominative = forms[f"{start}{number}{middle}{gender}n{degree}"]
            own = nominative
            if number == "s" and gender == "m" and singular.startswith("= ī") and strip_marks(head).endswith("us"):
                own = (stem + "e",)
            forms[f"{start}{number}{middle}{gender}v{degree}"] = own


# ---------------------------------------------------------------- verbs

ACTIVE, PASSIVE = _row("ō s t mus tis nt"), _row("or ris/re tur mur minī ntur")
PEOPLE = ("1s", "2s", "3s", "1p", "2p", "3p")
# by conjugation (3i: capiō): what comes between the present stem and the endings
FIRST, SECOND_C, THIRD_C, THIRD_I, FOURTH_C = "1", "2", "3", "3i", "4"
CONJUGATIONS = {FIRST: ("1st conjugation", "184"), SECOND_C: ("2nd conjugation", "185"), THIRD_C: ("3rd conjugation", "186"),
                THIRD_I: ("3rd conjugation, -iō", "188"), FOURTH_C: ("4th conjugation", "187")}
_PRESENT = {FIRST: ("ō ās at āmus ātis ant", "or āris/āre ātur āmur āminī antur"),
            SECOND_C: ("eō ēs et ēmus ētis ent", "eor ēris/ēre ētur ēmur ēminī entur"),
            THIRD_C: ("ō is it imus itis unt", "or eris/ere itur imur iminī untur"),
            THIRD_I: ("iō is it imus itis iunt", "ior eris/ere itur imur iminī iuntur"),
            FOURTH_C: ("iō īs it īmus ītis iunt", "ior īris/īre ītur īmur īminī iuntur")}
_AM = ("am ās at āmus ātis ant", "ar āris/āre ātur āmur āminī antur")
_EM = ("em ēs et ēmus ētis ent", "er ēris/ēre ētur ēmur ēminī entur")
_BO = ("ō is it imus itis unt", "or eris/ere itur imur iminī untur")
_FUT = ("am ēs et ēmus ētis ent", "ar ēris/ēre ētur ēmur ēminī entur")
_IMPERFECT = {FIRST: "āb", SECOND_C: "ēb", THIRD_C: "ēb", THIRD_I: "iēb", FOURTH_C: "iēb"}
_FUTURE = {FIRST: ("āb", _BO), SECOND_C: ("ēb", _BO), THIRD_C: ("", _FUT), THIRD_I: ("i", _FUT), FOURTH_C: ("i", _FUT)}
_SUBJUNCTIVE = {FIRST: ("", _EM), SECOND_C: ("e", _AM), THIRD_C: ("", _AM), THIRD_I: ("i", _AM), FOURTH_C: ("i", _AM)}
_INFINITIVE = {FIRST: ("āre", "ārī"), SECOND_C: ("ēre", "ērī"), THIRD_C: ("ere", "ī"), THIRD_I: ("ere", "ī"),
               FOURTH_C: ("īre", "īrī")}
# the imperatives, 2s 2p, and the future's 2s 3s 2p 3p
_IMPERATIVE = {FIRST: ("ā āte ātō ātō ātōte antō", "āre āminī ātor ātor . antor"),
               SECOND_C: ("ē ēte ētō ētō ētōte entō", "ēre ēminī ētor ētor . entor"),
               THIRD_C: ("e ite itō itō itōte untō", "ere iminī itor itor . untor"),
               THIRD_I: ("e ite itō itō itōte iuntō", "ere iminī itor itor . iuntor"),
               FOURTH_C: ("ī īte ītō ītō ītōte iuntō", "īre īminī ītor ītor . iuntor")}
_COMMANDS = ("2sp", "2pp", "2sf", "3sf", "2pf", "3pf")
_PARTICIPLE = {FIRST: ("āns", "ant"), SECOND_C: ("ēns", "ent"), THIRD_C: ("ēns", "ent"), THIRD_I: ("iēns", "ient"),
               FOURTH_C: ("iēns", "ient")}
PERFECT = {"ri": "ī istī it imus istis ērunt/ēre", "li": "eram erās erat erāmus erātis erant",
           "ti": "erō eris erit erimus eritis erint", "rs": "erim eris erit erimus eritis erint",
           "ls": "issem issēs isset issēmus issētis issent"}
SUM = {"ri": "sum es est sumus estis sunt", "li": "eram erās erat erāmus erātis erant",
       "ti": "erō eris erit erimus eritis erunt", "rs": "sim sīs sit sīmus sītis sint",
       "ls": "essem essēs esset essēmus essētis essent"}
AMANS = {"m": ("= is ī em e/ī", "ēs ium/um ibus ēs/īs ibus"), "n": ("= is ī = e/ī", "ia ium/um ibus ia ibus")}
SHORT_IMPERATIVE = {"dico": "dīc", "duco": "dūc", "facio": "fac"}
NO_PASSIVE = {"facio"}                      # it's fīō


class VerbStems:
    """What a verb's forms are made from: how it's conjugated, its present stem without the vowel (am-, capi- as cap-), its
    perfect (amāv-) and supine stems (amāt-), with their marks, or "" where it has none."""

    def __init__(self, conjugation: str, present: str, perfect: str, supine: str):
        self.conjugation, self.present, self.perfect, self.supine = conjugation, present, perfect, supine


def _persons(forms: dict, middle: str, voice: str, stem: str, endings: str):
    """Six persons: middle is the tense's letter and the mood's."""
    for who, ends in zip(PEOPLE, _row(endings)):
        forms[f"v{who}{middle}{voice}---"] = tuple(join(stem, x) for x in ends)


def present_system(forms: dict, v: VerbStems, voices: str):
    """Everything made from the present stem."""
    c, p = v.conjugation, v.present
    for voice in voices:
        k = "ap".index(voice)
        _persons(forms, "pi", voice, p, _PRESENT[c][k])
        _persons(forms, "ii", voice, p + _IMPERFECT[c], _AM[k])
        between, ends = _FUTURE[c]
        _persons(forms, "fi", voice, p + between, ends[k])
        between, ends = _SUBJUNCTIVE[c]
        _persons(forms, "ps", voice, p + between, ends[k])
        infinitive = p + _INFINITIVE[c][0]
        _persons(forms, "is", voice, infinitive[:-1], _EM[k])
        for who, ends in zip(_COMMANDS, _row(_IMPERATIVE[c][k])):
            if ends:
                forms[f"v{who}m{voice}---"] = tuple(p + x for x in ends)
        forms[f"v--pn{voice}---"] = (p + _INFINITIVE[c][k],)


def irregular_system(forms: dict, simple: str, head: str):
    """The present system of sum, eō and the others whose forms are written out, or of a compound of one."""
    tenses, passive, commands, passive_commands, infinitive, passive_infinitive, participle, gerundive, _ = irregular.VERBS[simple]
    before = head[:len(head) - len(simple)]

    def full(word: str) -> str:
        return ("prōd" if before == "prō" and simple == "sum" and word[:1] == "e" else before) + word.replace("_", " ")
    for voice, table, orders, inf in (("a", tenses, commands, infinitive), ("p", passive, passive_commands, passive_infinitive)):
        for (middle, _), persons in zip(irregular.TENSES, table):
            for who, made in zip(PEOPLE, persons.split()):
                if made != ".":
                    forms[f"v{who}{middle}{voice}---"] = tuple(full(w) for w in made.split("/"))
        for who, made in zip(_COMMANDS, orders.split()):
            if made != ".":
                forms[f"v{who}m{voice}---"] = tuple(full(w) for w in made.split("/"))
        if inf:
            forms[f"v--pn{voice}---"] = (full(inf),)
    if participle:
        nominative, stem = participle.split()
        _decline(forms, "t-", "ppa", "-", AMANS, full(nominative), full(stem))
    if gerundive:
        for case, end in zip("gdab", ("ī", "ō", "um", "ō")):
            forms[f"v-s-d-n{case}-"] = (full(gerundive) + end,)
        _decline(forms, "t-", "-g-", "-", BONUS, full(gerundive) + "us", full(gerundive))


def like_fero(forms: dict, present: str):
    """ferō and its compounds: no vowel before -s, -t and -r."""
    before = present[:-3]
    _persons(forms, "pi", "a", before, irregular.FERO_ACTIVE)
    _persons(forms, "pi", "p", before, irregular.FERO_PASSIVE)
    _persons(forms, "is", "a", present + "r", _EM[0])
    _persons(forms, "is", "p", present + "r", _EM[1])
    for voice, ends in (("a", "- te tō tō tōte untō"), ("p", "re iminī tor tor . untor")):
        for who, end in zip(_COMMANDS, _row(ends)):
            if end:
                forms[f"v{who}m{voice}---"] = (present + end[0],)
    forms["v--pna---"], forms["v--pnp---"] = (present + "re",), (present + "rī",)


def shorter_perfects(forms: dict, perfect: str):
    """iī and īstī beside īvī and iistī, for eō and its compounds."""
    before = perfect[:-1] if perfect[-1:] == "i" else perfect[:-2]
    for tag, made in list(forms.items()):
        if tag[3] in "rlt" and tag[5] == "a" and tag[0] == "v":
            rest = [m[len(perfect):] for m in made if m.startswith(perfect)]
            short = [before + ("ī" + r[1:] if r[:2] == "is" else "i" + r) for r in rest]
            forms[tag] = tuple(dict.fromkeys(short + [before + "i" + r for r in rest] + [before + "īv" + r for r in rest]))


def participles(forms: dict, v: VerbStems, gerundive: bool = True):
    """The present participle, the gerund, and the gerundive."""
    ends, stem = _PARTICIPLE[v.conjugation]
    _decline(forms, "t-", "ppa", "-", AMANS, v.present + ends, v.present + stem)
    going = v.present + stem[:-1] + "d"
    for case, end in zip("gdab", ("ī", "ō", "um", "ō")):
        forms[f"v-s-d-n{case}-"] = (going + end,)
    if gerundive:
        _decline(forms, "t-", "-g-", "-", BONUS, going + "us", going)


def perfect_system(forms: dict, stem: str, present: str = ""):
    """The active perfects, with their shorter forms (amāstī, audiī: § 181) also right. present: the present stem. Where the
    v is the present's own, as in caveō, cāvī, there are none, but for mōvī."""
    for middle, ends in PERFECT.items():
        _persons(forms, middle, "a", stem, ends)
    forms["v--rna---"] = (stem + "isse",)
    if stem[-2:] in ("āv", "ēv", "ōv", "īv") and (bare(stem) != bare(present) or stem[-3:] == "mōv"):
        for tag in [t for t in forms if t[0] == "v" and t[3] in "rlt" and t[5] == "a"]:
            forms[tag] += tuple(short for f in forms[tag] if f.startswith(stem) for short in _shorter(stem, f[len(stem):]))


def _shorter(stem: str, ending: str) -> list[str]:
    """The forms without v of a perfect: amāvistī is also amāstī, audīvit also audiit."""
    made = []
    if ending[:2] == "is" or ending[:2] in ("er", "ēr") and stem[-2] != "ī" and ending != "ēre":
        made.append(stem[:-1] + ending[1:])
    if stem[-2] == "ī":
        made.append(stem[:-2] + "i" + ending)
    return made


def supine_system(forms: dict, stem: str, voices: str, perfect_active: bool, future_stem: str = ""):
    """What's made from the supine stem: the supine, the perfect and future participles, and amātus sum."""
    forms["v-s-u-na-"], forms["v-s-u-nb-"] = (stem + "um",), (stem + "ū",)
    future = future_stem or stem + "ūr"
    _decline(forms, "t-", "fpa", "-", BONUS, future + "us", future)
    forms["v--fna---"] = (future + "us esse", future + "um esse", future + "a esse", future + "ōs esse", future + "ās esse",
                          future + "ī esse", future + "ae esse", future + "am esse")
    if "p" in voices:
        _decline(forms, "t-", "rpp", "-", BONUS, stem + "us", stem)
        for middle, ends in SUM.items():
            for who, (be,) in zip(PEOPLE, _row(ends)):
                genders = ("us", "a", "um") if who[1] == "s" else ("ī", "ae", "a")
                forms[f"v{who}{middle}p---"] = tuple(f"{stem}{g} {be}" for g in genders)
        forms["v--rnp---"] = tuple(f"{stem}{g} esse" for g in ("us", "um", "a", "am", "ī", "ae", "ōs", "ās"))
        if perfect_active:                      # amātum īrī: not for deponents, whose future infinitive is active
            forms["v--fnp---"] = (stem + "um īrī",)


# ---------------------------------------------------------------- the long marks of stems

class Marks:
    """The long marks of a word's stems, from the dictionaries' principal parts: "amō, āvī, ātus, āre" knows that the
    perfect amau- is amāv-."""

    def __init__(self, head: str, parts: list[str]):
        self.words = [w.replace("j", "i").replace("J", "I") for w in [head] + parts if w]

    def stem(self, folded: str, endings: tuple[str, ...]) -> str:
        """A stem (Whitaker's: amau) with its marks, if one of the words is it with one of these endings (ī), whole or only
        its end; otherwise "". """
        for word in self.words:
            for end in endings:
                want = folded + bare(end)
                if bare(word) == want:
                    return word[:len(folded)]
        for word in self.words[1:]:
            for end in endings:
                want, b = folded + bare(end), bare(word)
                if want.endswith(b) and len(b) < len(want):
                    start = self._start(want[:len(want) - len(b)])
                    if start:
                        return (start + word)[:len(folded)]
        return ""

    def _start(self, folded: str) -> str:
        """The start of a word, with its marks, from the first word that starts so."""
        return next((w[:len(folded)] for w in self.words if bare(w).startswith(folded)), "")

    def guess(self, folded: str) -> str:
        """A stem with the marks of as much of it as the headword has."""
        n = 0
        head = self.words[0]
        while n < min(len(folded), len(head)) and bare(head)[n] == folded[n]:
            n += 1
        rest = folded[n:]
        rest = re.sub(r"(?<=[aeio])u$", "v", rest)
        if rest[-1:] == "v" and n + len(rest) >= 2 and rest[:-1][-1:] in MARK:
            rest = rest[:-2] + MARK[rest[-2]] + "v"         # amāv-, dēlēv-, audīv-
        return head[:n] + rest


# ---------------------------------------------------------------- any word

def conjugation(e, stems: dict) -> tuple[int, int]:
    """A verb's conjugation, as Whitaker numbers them. He has ēdō, ēdidī, a compound of dō, with amō: it's like regō."""
    return (3, 1) if (e.which, e.var) == (1, 1) and (stems.get(3) or "").endswith("did") else (e.which, e.var)


class LatinForms:
    """Paradigms of Latin words, from latin.db."""

    def __init__(self, db_path: str, morph: LatinMorph | None = None):
        self.morph = morph or LatinMorph(db_path)
        self.db = self.morph.db
        self._entries: dict[str, list[int]] | None = None
        self._made: dict[tuple[str, str], Paradigm | None] = {}

    @property
    def available(self) -> bool:
        """Whether latin.db has the tables."""
        return self.db is not None

    def paradigm(self, lemma: str, pos: str = "") -> Paradigm | None:
        """The forms of a headword, or None if they can't be made. pos: n, a or v, when it could be two words. Without it,
        it's the word of the Top 1000 deck: volō is "want", not "a volunteer"."""
        if not self.available:
            return None
        if (lemma, pos) not in self._made:
            its = irregular.paradigm(match_key(lemma), pos)
            if its is None and not pos and (usual := self._usual(lemma)):
                its = self._make(lemma, usual)
            self._made[lemma, pos] = its or self._make(lemma, pos)
        return self._made[lemma, pos]

    def _usual(self, lemma: str) -> str:
        """What the Top 1000 deck says a headword is, n, a or v, or "" if it isn't there."""
        for head, what in self.db.execute("SELECT head, pos FROM core WHERE key=?", (match_key(lemma),)):
            if nfc(lemma) in (nfc(head), bare(head)):           # (liber, not līber)
                return {"Noun": "n", "Adje": "a", "Verb": "v"}.get((what or "")[:4], "")
        return ""

    def _make(self, lemma: str, pos: str) -> Paradigm | None:
        """The paradigm of the entry whose stems fit the dictionaries' principal parts best: ēdō, ēdere, not edō, edere."""
        k = match_key(lemma)
        wanted = {"n": ("N",), "a": ("ADJ",), "v": ("V",)}.get(pos, ("N", "ADJ", "V"))
        rows, tried = self._rows(k), []
        for e in (self.morph._entry(i) for i in self._ids().get(k, [])):
            if e.pos in wanted:
                stems = {n: s for n, s in self.db.execute("SELECT n, stem FROM wh_stems WHERE entry=?", (e.id,))}
                marks, score = self._marks(plain_head(lemma), e, stems, rows)
                tried.append((-score, e.freq, e.id, e, stems, marks))
        for *_, e, stems, marks in sorted(tried, key=lambda t: t[:3]):
            if made := MAKERS[e.pos](self, e, stems, marks):
                return made
        for head, text, _ in rows:                      # an ordinal, prīmus or ultimus: Whitaker has them elsewhere
            if pos in ("", "a") and head.endswith("us") and re.search(r"\ba, \w*um\b", text):
                return adjective(_BONUS_ENTRY, head, head[:-2], "", "")
        return None

    def _ids(self) -> dict[str, list[int]]:
        if self._entries is None:
            self._entries = defaultdict(list)
            for i, lemma in self.db.execute("SELECT id, lemma FROM wh_entries WHERE pos IN ('N', 'ADJ', 'V') ORDER BY freq"):
                self._entries[match_key(lemma)].append(i)
        return self._entries

    def _rows(self, k: str) -> list[tuple[str, str, str]]:
        """What the dictionaries give of a headword: (head, its principal parts as text, which dictionary)."""
        cards = [tidy_card(card) for (card,) in self.db.execute("SELECT card FROM core WHERE key=?", (k,)) if card]
        rows = [(plain_head(re.split("[ ,]", card)[0]), card.replace("-", " "), "core") for card in cards]
        for head, runs, book in self.db.execute("SELECT head, runs, dict FROM entries WHERE key=? ORDER BY dict = 'ls', id",
                                                (k,)):
            text = " ".join(r[0] for r in json.loads(zlib.decompress(runs))[1:14] if r[1] == "f")
            rows.append((plain_head(head), text, book))
        return rows

    @staticmethod
    def _marks(lemma: str, e, stems: dict, rows: list) -> tuple[Marks, float]:
        """The dictionary entry whose parts fit this word's stems best, and how well they do, and the card of the Top 1000
        deck, if it has this headword: appellō there is appellāre, not appellere."""
        best, most, core, deck = Marks(lemma, []), -1.0, "", 0.0
        ends = PARTS[e.pos]
        for head, text, book in rows:
            words = [plain_head(w) for w in WORD_RE.findall(re.sub(r"\([^)]*\)", " ", text))]
            marks = Marks(head, words)
            fit = [bool(marks.stem(stems[i], end)) for i, end in ends.items() if stems.get(i)]
            if e.pos == "V":
                infinitive = INFINITIVES.get(conjugation(e, stems))
                fit += [any(w.endswith(infinitive) for w in words)] if infinitive else []
            if e.pos == "N" and e.which in GENITIVES:           # sinus, -ūs is not sīnus, -ī
                fit.append(any(w.endswith(GENITIVES[e.which]) for w in words[1:]))
            fits = sum(fit) / max(1, len(fit))
            score = fits + 0.25 * (head[:1].isupper() == lemma[:1].isupper()) + 0.25 * (head == lemma)
            if book == "core" and lemma in (head, bare(head)):
                its = next((w for w in words if w.endswith(tuple(INFINITIVES.values()))), "") if e.pos == "V" else ""
                deck = fits if not its or its.endswith(INFINITIVES.get(conjugation(e, stems), "re")) else -1.0
            if book == "core" and score > 0.5 and len(words) > 1 and lemma in (head, bare(head)):    # sōlum is an adverb
                core = head
            if score > most:
                best, most = marks, score
        if core and bare(core) == bare(best.words[0]):
            best.words[0] = core                            # its marks are the ones the cards show
        if e.pos == "V" and best.words[0].endswith("o"):
            best.words[0] = best.words[0][:-1] + "ō"
        return best, most + deck

    def _stem(self, marks: Marks, stems: dict, n: int, pos: str) -> str:
        folded = stems.get(n)
        if folded is None:
            return ""
        stem, head = marks.stem(folded, PARTS[pos][n]) or marks.guess(folded), marks.words[0]
        before = next((x for x in PREVERBS if head.startswith(x) and bare(stem).startswith(bare(x)) and
                       (x[-1] != "n" or x == "trāns" or stem[len(x):len(x) + 1] in ("f", "s"))), "")
        if head == "dīcō":
            before = ""
        stem = before + stem[len(before):]
        if pos != "V" and head.endswith("ns"):          # praesēns, but praesentis: it's long only before ns
            stem = re.sub("[āēī](?=n[td]$)", lambda m: strip_marks(m.group()), stem)
        return stem

    def noun(self, e, stems: dict, marks: Marks) -> Paradigm | None:
        """A noun's paradigm."""
        head = marks.words[0]
        stem = self._stem(marks, stems, 2, "N")
        if e.which in (1, 2) and stems.get(2) == bare(head)[:len(stems.get(2) or "-" * 99)]:
            stem = head[:len(stems[2])]
        if e.which == 3 and stem.endswith("ād"):        # Lewis's "lampas, ādis": it's short
            stem = stem[:-2] + "ad"
        return noun(e, head, stem, stems.get(1, ""))

    def adjective(self, e, stems: dict, marks: Marks) -> Paradigm | None:
        """An adjective's paradigm."""
        head = marks.words[0]
        stem = self._stem(marks, stems, 2, "ADJ")
        more = marks.guess(stems[3]) if stems.get(3) else ""
        most = marks.guess(stems[4]) + "m" if stems.get(4) else ""
        return adjective(e, head, stem, more, most)

    def verb(self, e, stems: dict, marks: Marks) -> Paradigm | None:
        """A verb's paradigm."""
        head = marks.words[0]
        its = conjugation(e, stems)
        c = {(1, 1): FIRST, (2, 1): SECOND_C, (3, 4): FOURTH_C, (3, 2): THIRD_C}.get(its)
        if its == (3, 1):
            c = THIRD_I if (stems.get(1) or "").endswith("i") and stems.get(1) != stems.get(2) else THIRD_C
        odd = next((x for x in sorted(irregular.VERBS, key=len, reverse=True) if c is None and bare(head).endswith(bare(x))), "")
        if c == FIRST and (stems.get(4) or "").endswith("dat") and bare(head).endswith("do"):
            odd = "dō"                          # dare and circumdare have a short a, but trādere is like regere
        if c is None and not odd:
            return None
        present = head[:len(stems.get(2) or "")]
        v = VerbStems(c, present, irregular.PERFECT_STEMS.get(match_key(head)) or self._stem(marks, stems, 3, "V"),
                      irregular.SUPINE_STEMS.get(head) or self._stem(marks, stems, 4, "V"))
        k = match_key(head)
        if k.endswith("cido"):                  # incidō, from cadō, or incīdō, from caedō
            v.perfect, v.supine = present, head[:-4] + "cīs" if "ī" in head else irregular.SUPINE_STEMS.get(head, "")
        kind = "PERFDEF" if head.endswith("ī") else e.info          # coepī, meminī, ōdī
        deponent = kind == "DEP"
        voices = "p" if deponent else "ap"
        forms: dict[str, tuple[str, ...]] = {}
        if odd:
            irregular_system(forms, odd, head)
        elif kind != "PERFDEF":
            present_system(forms, v, voices)
            if e.var == 2 and e.which == 3:
                like_fero(forms, present)
            participles(forms, v)
            if deponent:                    # its imperative is like an infinitive active: loquere
                forms.pop("v--pna---", None)
        if v.perfect and not deponent and kind != "SEMIDEP":
            perfect_system(forms, v.perfect, v.present)
            if odd == "eō":
                shorter_perfects(forms, v.perfect)
        if v.supine:
            supine_system(forms, v.supine, "a" if odd == "sum" else "ap", not deponent and kind != "SEMIDEP",
                          irregular.FUTURE_STEMS.get(k, ""))
        if k == "memini":
            forms["v2sfma---"], forms["v2pfma---"] = ("mementō",), ("mementōte",)
        if k in SHORT_IMPERATIVE:
            forms["v2spma---"] = (SHORT_IMPERATIVE[k], present + "e")
        if head.endswith("edō") and k in irregular.LIKE_EDO:
            for tag, short in irregular.edo(present[:-2]).items():
                forms[tag] += short
        if k in NO_PASSIVE or kind == "IMPERS" or kind == "SEMIDEP":
            forms = {t: f for t, f in forms.items() if not (t[4:6] == "ip" or t[4:6] in ("sp", "mp", "np")) or t[3] not in
                     "pif" or kind == "IMPERS"}
        if kind == "IMPERS":
            forms = {t: f for t, f in forms.items() if t[0] == "v" and (t[1:3] == "3s" or t[4] == "n") and t[5] == "a"}
        sure = {t for t in forms if t[7] != "v" and (deponent or kind in ("TRANS", "SEMIDEP") or t[5] != "p" and
                                                    t[3:6] != "-g-" or self._takes_object(k))}
        name, section = CONJUGATIONS.get(c, ("irregular", "200")) if e.var != 2 else ("irregular", "200")
        if odd:
            name, section = "irregular", irregular.VERBS[odd][-1]
        if kind == "PERFDEF":
            name, section = "only in the perfect", "205"
        if deponent or kind == "SEMIDEP":
            name, section = f"{name}, {'' if deponent else 'semi-'}deponent", "190" if deponent else "192"
        return Paradigm("la", head, "v", name, section, forms, frozenset(sure), deponent or kind == "SEMIDEP")

    def _takes_object(self, k: str) -> bool:
        """Whether Lewis & Short call a verb active (v. a.): others have a passive only here and there."""
        for (runs,) in self.db.execute("SELECT runs FROM entries WHERE key=? AND dict='ls'", (k,)):
            if "v. a." in " ".join(r[0] for r in json.loads(zlib.decompress(runs))[:14]):
                return True
        return False


PREVERBS = ("trāns", "cōn", "trā", "prō", "īn", "dē", "dī", "sē", "ē", "ā")       # they keep their marks
INFINITIVES = {(1, 1): "āre", (2, 1): "ēre", (3, 1): "ere", (3, 4): "īre", (6, 1): "īre"}
GENITIVES = {1: ("ae", "ārum"), 2: ("ī", "ōrum"), 3: ("is", "um"), 4: ("ūs", "uum", "ū"), 5: ("ī",)}     # by declension
_BONUS_ENTRY = Entry(["", "", "", ""], "ADJ", 1, 1, "POS", 0, "")
MAKERS = {"N": LatinForms.noun, "ADJ": LatinForms.adjective, "V": LatinForms.verb}
# by which ending a dictionary's principal part shows each of Whitaker's stems
PARTS = {"N": {2: ("is", "ī", "ae", "ūs", "ēī", "eī", "iī", "ium", "ōrum", "ārum", "um")},
         "ADJ": {2: ("a", "is", "um", "e", "īus")},
         "V": {3: ("ī",), 4: ("um", "us", "us sum")}}
