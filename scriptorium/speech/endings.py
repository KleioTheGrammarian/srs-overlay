"""The lengths of the α, ι and υ of endings, and of the vowel a verb's stem ends in, from a word's parse.

Words come here as bare letters (spelling.plain_letters), with their features as the reader has them ({"Case": "Nom"}).
Each answer is {which letter: LONG or SHORT}, for the vowels that can be told.
"""
from __future__ import annotations

import re

from scriptorium.lang.greek import CIRCUMFLEX
from scriptorium.lang.meter import LONG, SHORT, letters_of
from scriptorium.speech import known_lengths
from scriptorium.speech.spelling import active, where_alike

NOMINAL = {"NOUN", "PROPN", "ADJ", "DET", "PRON", "NUM"}
VERBAL = {"VERB", "AUX"}

COMPARATIVE = re.compile("ι(ων|ον|ονοσ|ονι|ονα|ονεσ|ονασ|ονων|οσι|οσιν|ω|ουσ)$")        # βελτῑ́ων
SUPERLATIVE = re.compile("(?:τατ|ιστ)(?=(οσ|ου|ῳ|ω|ον|οι|ων|οισ|οισι|ουσ|α|η|ησ|ην|αι|αισ|ασ|ε|)$)")   # σοφώτᾰτος
FEMININE = re.compile("ασ(|α|αν|ησ|ῃ|η|αι|ασ|αισ|ων)$")                                 # λῡ́σᾱσᾰ, the participle
PARTICIPLE = re.compile("α(?:ντ(?:οσ|ι|α|εσ|ων|ασ|ε)|μεν[αηο][α-ω]*)$")                 # λῡ́σᾰντος, λῡσᾰ́μενος
PAST = re.compile("(α|ασ|αν|αμεν|ατε|ατο|αντο|αμην|ασο|ασθε|ασθαι|ασθω|ατω|ατον|ατην|αμεθα|αντων|αμενοσ)$")
VERB_ENDS = ("υω", "ιω", "ινω", "υνω", "ινομαι", "υνομαι", "υομαι", "αω", "αομαι", "υμι", "υμαι")


def by_ending(plain: str, head: str, pos: str, d: dict) -> dict[int, str]:
    """The length of the α, ι or υ in a word's ending. plain and head are the letters of the form and its headword,
    pos its part of speech, d its features."""
    if pos in VERBAL and d.get("VerbForm") != "Part" and "Case" not in d:
        return _of_finite(plain, head, d)
    if not d.get("Case"):
        stem = plain.removesuffix("ν")
        if pos in ("NOUN", "PROPN") and head[-1:] == "α" and stem[-4:] == head[-4:]:
            return {len(stem) - 1: LONG if head[-2:-1] in "ειρ" else SHORT}
        return {}
    if head.endswith("δε") and plain.endswith("δε"):
        return by_ending(plain[:-2], head[:-2], pos, d)         # τᾱ́σδε, τοιᾱ́δε
    if d.get("Degree") == "Cmp" and (m := COMPARATIVE.search(plain)):
        return {m.start(): LONG, **_last_letter(plain)}
    if pos in VERBAL and (m := FEMININE.search(plain)) and (d.get("Gender") == "Fem" or m[1] not in ("", "ασ", "αν")):
        return {m.start(): LONG, **_first_declension(m.start() + 2, m[1])}
    if d.get("Degree") == "Sup" and (m := SUPERLATIVE.search(plain)) and m[1]:
        return {m.start() + (plain[m.start()] == "τ"): SHORT, **_first_declension(m.start() + 3, m[1])}
    if pos in VERBAL and (m := PARTICIPLE.search(plain)):
        if plain.endswith(("ντασ", "μενασ")):
            return {m.start(): SHORT, len(plain) - 2: SHORT if plain.endswith("ντασ") else LONG}
        return {m.start(): SHORT, **_last_letter(plain)}
    if plain.endswith("ντασ"):
        return {len(plain) - 2: SHORT}
    if m := re.search("σιν?$", plain):                          # πᾶσῐ, σώμᾰσῐ
        before = m.start() - 1
        long = pos in VERBAL or head in ("πασ", "απασ")
        return {before + 2: SHORT, **({before: LONG if long else SHORT} if plain[before] == "α" else {})}
    if head.endswith("μα") and (m := re.search("ματ(οσ|ι|α|ων)$", plain)):
        return {m.start() + 1: SHORT, **_last_letter(plain)}    # πρᾱ́γμᾰτᾰ
    if d["Case"] == "Gen" and (m := re.search("α(ο|ων)$", plain)):
        return {m.start(): LONG}                                # Homer's Ἀτρεΐδᾱο, θεᾱ́ων
    if plain.endswith(("α", "ασ", "αν")):
        long = _of_final_alpha(plain, head, pos, d)
        return {} if long is None else {plain.rindex("α"): LONG if long else SHORT}
    if plain.endswith("υ"):
        return {len(plain) - 1: SHORT}                          # πολῠ́, ᾰ̓́στῠ
    if re.search("[^αεου]ι[νσ]?$", plain) and not (d["Case"] == "Nom" and d.get("Gender") != "Neut" and plain == head):
        return {plain.rindex("ι"): SHORT}                       # πᾰτρῐ́, πόλῐν, τῐσῐ́ν
    return {}


def _last_letter(plain: str) -> dict[int, str]:
    """A last -α or -ι, which is short where this is asked."""
    return {len(plain) - 1: SHORT} if plain[-1] in "ια" else {}


def _first_declension(at: int, ending: str) -> dict[int, str]:
    """The α of an ending that starts at a letter, when it's -ᾰ, -ᾰν or -ᾱς, as in λύσασᾰ or σοφωτάτᾱς."""
    return {at: SHORT} if ending in ("α", "αν") else {at: LONG} if ending == "ασ" else {}


def _of_final_alpha(plain: str, head: str, pos: str, d: dict) -> bool | None:
    """Whether the α of a noun's or adjective's -α, -ας or -αν is long, or None if its parse doesn't tell."""
    case, number, gender = d.get("Case"), d.get("Number"), d.get("Gender", "")
    pure = pos not in VERBAL and plain[:plain.rindex("α")][-1:] in ("ε", "ι", "ρ")      # χώρᾱ, but θᾰ́λᾰττᾰ
    from_eus = head.endswith("ευσ") and head != "ζευσ"          # βᾰσῐλέᾱ, βᾰσῐλέᾱς
    if plain.endswith("α"):
        if gender == "Fem" and case in ("Nom", "Voc") and number == "Sing":
            return pure
        return number == "Dual" or from_eus or case == "Voc" and head.endswith("ασ")
    if plain.endswith("αν"):
        return case == "Acc" and (pure if gender == "Fem" else gender == "Masc")
    if head.endswith("οσ") and pos != "NOUN" or head == "ο":
        return True                                             # κᾰλᾱ́ς, τᾱ́ς: no other case ends so
    if case == "Nom":
        return not (gender in ("Neut", "Fem") or head in ("μεγασ", "εισ") or number == "Plur")
    if case == "Gen":
        return True
    if case == "Acc" and number == "Plur":
        first = head[-1:] in "αη" and not head.endswith("μα")   # τῑμᾱ́ς, but φῠ́λᾰκᾰς
        third = head[-1:] != "σ" or head[-2:] == "ισ"           # Ἑλληνῐ́δᾰς, σώφρονᾰς, but ταχείᾱς
        feminine = gender == "Fem" and (pos in VERBAL or pos != "NOUN" and not third)
        masculine = gender == "Masc" and head[-2:] in ("ησ", "ασ") and plain[:-2] == head[:-2]      # πολῑ́τᾱς
        return from_eus or first or feminine or masculine
    return None


def _of_finite(plain: str, head: str, d: dict) -> dict[int, str]:
    """The same for a finite verb or an infinitive."""
    if d.get("Person") == "3" and (m := re.search("ασιν?$", plain)):
        return {m.start(): LONG, m.start() + 2: SHORT}          # λελύκᾱσῐ, τῐθέᾱσῐ
    if re.search("(σι|τι|θι|μι)ν?$", plain):
        return {plain.rindex("ι"): SHORT}
    if head.endswith(("αω", "αομαι")):                          # run together: ἐτῑ́μᾱ, τῑ́μᾱ, ἐτῑ́μᾱς, τῑμᾶσθε
        stem, verb = plain.removesuffix("σ"), head.removesuffix("ομαι").removesuffix("ω")
        if stem in (verb, "ε" + verb):
            return {len(stem) - 1: LONG}
        if re.search("[^κσ]α(σθω|σθων|σθε|σθαι|τω|τε|μεν)$", plain):
            return {}
    if plain.endswith("ασαι") and head.endswith("αμαι"):
        return {len(plain) - 4: SHORT}                          # ἐπῐ́στᾰσαι
    if m := PAST.search(plain):
        return {m.start(): SHORT, **({len(plain) - 1: SHORT} if plain.endswith("μεθα") else {})}
    if plain.endswith("μεθα"):
        return {len(plain) - 1: SHORT}
    if plain.endswith(("υ", "υσ", "υν")) and d.get("Number") == "Sing":
        return {plain.rindex("υ"): LONG}                        # ἔφῡ, ἔδῡν
    return {}


def by_verb_stem(plain: str, head: str, pos: str, d: dict, form: str) -> dict[int, str]:
    """The vowel a verb's stem ends in, which can change with the tense: λῡ́ω but λέλῠκα, κρῑ́νω but κέκρῐκα. form is
    the word as it's written, whose accent tells the future κρῐνῶ."""
    if pos not in VERBAL or len(head) < 3:
        return {}
    if head == "ιημι" or head[0] in "ιυ" and d.get("Tense") == "Past" and d.get("Mood") == "Ind":
        return {0: LONG}                                        # ῑ̔́ει; ῑ̔κόμην, where the ι has an augment in it
    end = next((e for e in VERB_ENDS if head.endswith(e)), "")
    a, b = where_alike(plain, head)
    k = len(head) - len(end)                                    # the vowel in the headword, and here in the form
    here = k + a - b
    if not end or k < b or plain[a:here] != head[b:k] or plain[here:here + 1] != head[k]:
        return {}
    rest, verb = plain[here + 1:], active(head)
    long = None
    if end in ("υω", "υομαι"):
        changes = verb in known_lengths.SHORTENED and (rest.startswith("θ") or a == 2)
        long = verb not in known_lengths.SHORT_UPSILON and not changes
    elif end in ("υμι", "υμαι"):                                # δείκνῡμῐ, δείκνῡς, but δείκνῠμεν
        long = rest in ("μι", "μ") or rest in ("", "σ", "ν", "σι", "σιν") and d.get("Number") == "Sing"
    elif end == "ιω" or head in known_lengths.SHORT_IOTA:
        long = head not in known_lengths.SHORT_IOTA
    elif end[0] in "ιυ":                                        # κρῑ́νω, κρῐνῶ, κέκρῐκα, ἐκρῐ́θην
        future = any(CIRCUMFLEX in l.marks for l in letters_of(form)[-len(rest):])
        long = rest.startswith("ν") and not future
    elif rest[:1] in ("σ", "κ", "θ", "μ"):                      # ἔδρᾱσα, but ἐγέλᾰσα
        long = head[k - 1] in "ειρο" and verb not in known_lengths.SHORT_ALPHA
    return {} if long is None else {here: LONG if long else SHORT}
