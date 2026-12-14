"""Greek words letter by letter: the marks of length they're written with, and how a form is like its headword."""
from __future__ import annotations

from scriptorium.lang.greek import ACUTE, BREVE, CIRCUMFLEX, GRAVE, MACRON
from scriptorium.lang.meter import LONG, SHORT, letters_of, nuclei_of

VOWELS = set("αεηιουω")


def plain_letters(text: str) -> str:
    """The letters alone, lower case, every sigma alike."""
    return "".join(l.base for l in letters_of(text)).replace("ς", "σ")


def marks_of(text: str) -> dict[int, str]:
    """{which letter of the word: LONG or SHORT}, for those of its α, ι, υ that carry a mark of length."""
    out = {}
    for k, l in enumerate(letters_of(text)):
        if l.base in "αιυ" and (MACRON in l.marks) != (BREVE in l.marks):
            out[k] = LONG if MACRON in l.marks else SHORT
    return out


def active(head: str) -> str:
    """A verb's headword in -ω, for one in -ομαι: λανθανω for λανθανομαι."""
    return head[:-4] + "ω" if head.endswith("ομαι") else head


def accent_of(word: str) -> tuple:
    """(which syllable from the end, its accent) of a word's first accent, or ()."""
    letters = letters_of(word)
    vowels = nuclei_of(letters)
    for back, n in zip(range(len(vowels), 0, -1), vowels):
        marks = set().union(*(letters[k].marks for k in range(n.first, n.last + 1)))
        if marks & {ACUTE, GRAVE, CIRCUMFLEX}:
            return back, CIRCUMFLEX if CIRCUMFLEX in marks else ACUTE
    return ()


def shared(a: str, b: str) -> int:
    """How many letters two words start with alike."""
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return n


def where_alike(plain: str, head: str) -> tuple[int, int]:
    """Where a form and its headword start to be spelled alike, as (letter of the form, letter of the headword):
    (1, 0) for ἔλυσα and κἀναβαίνω, (2, 0) for λέλυκα, (1, 2) for ᾔσχυνε from αἰσχύνω."""
    unbreathed = {"φ": "π", "θ": "τ", "χ": "κ"}
    tries = [(0, 0)]
    if plain[:1] == "ε" or (plain[:1] in "κτχθ" and head[:1] in "αεηιουω"):
        tries.append((1, 0))
    if plain[1:2] == "ε" and plain[2:3] and plain[0] in (plain[2], unbreathed.get(plain[2])):
        tries.append((2, 0))
    if plain[:1] in "τκχθ" and head[:1] in "αεο":       # τοὐναντίον, κἀπί
        tries.append((3 if plain[1:3] == "ου" else 2, 1))
    if plain[:1] in "ηω" and head[:1] in "αεο":
        tries += [(1, 1), (1, 2)] if head[1:2] == "ι" else [(1, 1)]
    return max(tries, key=lambda t: shared(plain[t[0]:], head[t[1]:]) - (0.5 if t != (0, 0) else 0))


def carried(plain: str, head: str, marks: dict[int, str]) -> dict[int, str]:
    """A headword's marks, put on the letters of one of its forms: those of the stem they share. A vowel keeps its
    length when only the consonant after it changes (πρᾱ́ττω, ἔπρᾱξα), or only the vowel (χῐών, χῐόνος)."""
    out = {}
    a, b = where_alike(plain, head)
    same = shared(plain[a:], head[b:]) + b
    for k, v in marks.items():
        if not b <= k < same:
            continue
        after, was = plain[k - b + a + 1:][:1], head[k + 1:k + 2]
        if k + 1 < same or after == was == "" or after and was and (after in VOWELS) == (was in VOWELS) and not (
                head.endswith("ασ") and after == "ν"):          # μέλᾱς, μέλᾰνος
            out[k - b + a] = v
    return out
