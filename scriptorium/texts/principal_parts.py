"""The principal parts of a Greek verb: λαμβάνω → "λαμβάνω, λήψομαι, ἔλαβον, εἴληφα, εἴλημμαι, ἐλήφθην".

They're in a list written for Scriptorium (resources/principal_parts/greek.txt). A compound's are made from its simple
verb's: παρέχω has παρέξω and παρέσχον because ἔχω has ἕξω and ἔσχον."""
from __future__ import annotations

import os
import re
import unicodedata
from functools import lru_cache

from scriptorium import paths
from scriptorium.lang.greek import GREEK_LETTER, bare, match_key, nfc

PATH = os.path.join(paths.RESOURCES, "principal_parts", "greek.txt")
# what a compound can begin with: before a consonant, a vowel, and a vowel with a rough breathing
PREVERBS = (("ἀμφι", "ἀμφ", "ἀμφ"), ("ἀνα", "ἀν", "ἀν"), ("ἀντι", "ἀντ", "ἀνθ"), ("ἀπο", "ἀπ", "ἀφ"), ("δια", "δι", "δι"),
            ("εἰσ", "εἰσ", "εἰσ"), ("ἐκ", "ἐξ", "ἐξ"), ("ἐν", "ἐν", "ἐν"), ("ἐπι", "ἐπ", "ἐφ"), ("κατα", "κατ", "καθ"),
            ("μετα", "μετ", "μεθ"), ("παρα", "παρ", "παρ"), ("περι", "περι", "περι"), ("προ", "προ", "προ"),
            ("προσ", "προσ", "προσ"), ("συν", "συν", "συν"), ("ὑπερ", "ὑπερ", "ὑπερ"), ("ὑπο", "ὑπ", "ὑφ"))
# these compounds have other parts, or could be either verb's (ἄπειμι: εἰμί's or εἶμι's)
NOT_IN_COMPOUNDS = {"λεγω", "ειμι", "φημι", "δει", "χρη", "αποθνησκω"}
SMOOTH, ROUGH, ACUTE = "\u0313", "\u0314", "\u0301"
_WORD = re.compile(f"-?[{GREEK_LETTER}]+")


@lru_cache(maxsize=None)
def the_list() -> dict[str, list[str]]:
    """{a verb's key, and its letters alone if no other verb has them: [the verb, its future, …]}"""
    out: dict[str, list[str]] = {}
    plain: dict[str, list[list[str]]] = {}
    with open(PATH, encoding="utf-8-sig") as f:
        for row in f:
            if row.strip() and not row.startswith("#"):
                parts = [nfc(p.strip()) for p in row.split(",")]
                out[match_key(parts[0])] = parts
                plain.setdefault(bare(parts[0]), []).append(parts)
    for letters, found in plain.items():
        if len(found) == 1:
            out.setdefault(letters, found[0])
    return out


def principal_parts(verb: str) -> str:
    """A verb with its principal parts after it, or "" if they aren't known."""
    verb = nfc(verb.strip())
    found = the_list().get(match_key(verb)) or _compound(bare(verb))
    if found:
        return ", ".join([verb, *found[1:]])
    if "ττ" in verb:                    # πράττω: πράσσω's
        return principal_parts(verb.replace("ττ", "σσ")).replace("σσ", "ττ")
    return ""


def is_compound(verb: str) -> bool:
    """Whether a verb is a preverb and another verb the list has: ὑπάγω is, ἀπατάω isn't."""
    return _compound(bare(verb)) is not None


@lru_cache(maxsize=4096)
def _compound(letters: str) -> list[str] | None:
    """The parts of a verb that begins with a preverb, or with two, from its letters alone."""
    for k in range(2, min(6, len(letters) - 2)):
        rest = letters[k:]
        if rest in NOT_IN_COMPOUNDS:
            continue
        simple = the_list().get(rest) or _compound(rest)
        for preverb in PREVERBS if simple else ():
            if bare(joined(preverb, simple[0])) == letters:
                return [_WORD.sub(lambda m: joined(preverb, m[0]), p) for p in simple]     # noqa: B023 (used at once)
    return None


def joined(preverb: tuple[str, str, str], word: str) -> str:
    """A preverb and a form in one word: (ἀπο, ἕξω) → ἀφέξω, (συν, βέβηκα) → συμβέβηκα, (ἀπο, -έσχημαι) → ἀπέσχημαι"""
    going = match_key(word) == match_key("εἶμι")        # the one whose accent goes back: ἄπειμι
    letters = unicodedata.normalize("NFD", word.lstrip("-"))
    start = re.match(r"[αειουηω]+[\u0300-\u036f]*[αειουηω]?[\u0300-\u036f]*", letters)
    before_consonant, before_vowel, before_rough = preverb
    if start:
        first = before_rough if ROUGH in start[0] else before_vowel
        letters = start[0].replace(ROUGH, "").replace(SMOOTH, "") + letters[start.end():]
        if going:
            letters = letters.replace("\u0342", "")
            first = re.sub(r"([αειουηω][\u0300-\u036f]*)([^αειουηω]*)$", rf"\1{ACUTE}\2", unicodedata.normalize("NFD", first))
    else:
        first = _before(before_consonant, letters)
        if letters.startswith("ρ" + ROUGH) and first[-1] in "αεοι":
            letters = "ρρ" + letters[2:]                # ἀπορρίπτω
        letters = letters.replace("ρ" + ROUGH, "ρ", 1)
    return nfc(first + letters)


def _before(preverb: str, word: str) -> str:
    """ἐν or συν as it's written before a consonant: ἐμ, συγ, συ."""
    if not preverb.endswith("ν"):
        return preverb
    if word[0] in "πβφψμ":
        return preverb[:-1] + "μ"
    if word[0] in "κγχξ":
        return preverb[:-1] + "γ"
    if word[0] == "λ":
        return preverb[:-1] + "λ"
    if preverb == "συν" and word[0] in "σζ":
        return "συσ" if word[0] == "σ" and word[1] in "αειουηω" else "συ"
    return preverb


# ---------------------------------------------------------------- which part is which

NAMES = ("Present", "Future", "Aorist", "Perfect", "Perfect middle", "Aorist passive")
SAID = {"fut": "Future", "1 aor": "First aorist", "2 aor": "Second aorist", "mid": "Aorist middle",
        "impf": "Imperfect", "infin": "Infinitive"}


def _can_be(form: str) -> dict[int, float]:
    """Which parts a form can be, by its ending, and how unlikely each is. (The list leaves out those a verb hasn't got.)"""
    its = bare(re.split(r" or |[ (,]", form)[0].strip("-"))
    if its.endswith("μαι"):
        again = its[1:2] == "ε" and its[0] == its[2:3] and its[-5] not in "σξψ"       # (λέλουμαι, δέδομαι; not μέμψομαι)
        return {1: 0} if its.endswith(("ομαι", "ουμαι")) and not again else {4: 0}
    if its.endswith(("ω", "ει", "ται")):                # (the last two of a verb that has no "I": δεήσει)
        return {1: 0}
    if its.endswith("θην"):
        return {5: 0, 2: 2}
    if its.endswith("ην") and not its.endswith("μην"):
        return {5: 0, 2: .5}
    if its.endswith("α"):
        aorist = its.endswith(("σα", "ξα", "ψα"))
        again = len(its) > 3 and its[1] == "ε" and its[0] in its[2:4] + {"φ": "π", "χ": "κ", "θ": "τ"}.get(its[2], "") or \
            its[0] == its[2:3] or its.endswith("κα")
        return {2: 0, 3: 2} if aorist else {3: 0, 2: 1} if again else {2: 0, 3: .5}
    return {2: 0}


def named_parts(verb: str) -> list[tuple[str, str]]:
    """A verb's principal parts, each with what it is: [("Present", "φοβέομαι"), ("Future", "φοβήσομαι"), ("Perfect middle",
    "πεφόβημαι"), …]. Empty if they aren't known."""
    its = principal_parts(verb).split(", ")
    if len(its) < 2:
        return []
    said = [re.match(r"(fut|1 aor|2 aor|mid|impf|infin)\. ", form) for form in its]
    known = {k: (SAID[m[1]], form[m.end():]) for k, (m, form) in enumerate(zip(said, its)) if m}
    forms, its = its, [form for k, form in enumerate(its) if k not in known]
    best: tuple[float, tuple[int, ...]] = (1e9, ())

    def go(k: int, taken: tuple[int, ...], cost: float):
        nonlocal best
        if cost >= best[0]:
            return
        if k == len(its):
            best = cost, taken
            return
        for part, dear in _can_be(its[k]).items():
            if part > taken[-1]:
                go(k + 1, (*taken, part), cost + dear)
    go(1, (0,), 0.0)
    names = [NAMES[p] for p in best[1]] or [""] * len(its)
    rest = iter(zip(names, its))
    return [known[k] if k in known else next(rest) for k in range(len(forms))]
