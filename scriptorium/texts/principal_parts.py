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
