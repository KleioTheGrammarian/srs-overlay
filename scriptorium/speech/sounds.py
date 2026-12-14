"""Greek spelling into sounds, as Athens spoke it about 400 BC.

The reconstruction is the usual one (W. S. Allen, Vox Graeca), written in the International Phonetic Alphabet:

  φ θ χ       pʰ tʰ kʰ: p, t and k with a puff of breath, never f, th or ch
  β δ γ       b d ɡ; γ is ŋ (as in sing) before γ κ χ ξ and μ
  ζ           zd, as in wisdom
  σ           s; z before β γ δ μ
  ρ           a trilled r; breathy (r̥) at the start of a word and in the second of two
  ε ο / η ω   short e o; long and open ɛː ɔː
  ει ου       long eː and uː, not diphthongs
  υ           y, as in French tu
  αι οι αυ ευ true diphthongs, and ᾳ ῃ ῳ too, with the iota sounded
  accents     of pitch, not of stress: ά rises on a short vowel (á), ά on a long one climbs through it (ǎː),
              ᾶ rises and falls within it (âː), and a grave is an acute held down (à)

Where scholars differ, the choice made is here in one place: change it here and everything follows.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from typing import NamedTuple

from scriptorium.lang.greek import ACUTE, APOSTROPHES, CIRCUMFLEX, GRAVE, IOTA_SUB, ROUGH
from scriptorium.lang.meter import LIQUIDS, LONG, SHORT, STOPS, VOWELS, Letter, Nucleus, letters_of, nuclei_of

CONSONANT = {"β": "b", "γ": "ɡ", "δ": "d", "ζ": "z d", "θ": "tʰ", "κ": "k", "λ": "l", "μ": "m", "ν": "n", "ξ": "k s",
             "π": "p", "ρ": "r", "σ": "s", "ς": "s", "τ": "t", "φ": "pʰ", "χ": "kʰ", "ψ": "p s", "ϝ": "w"}
NASAL, BREATHY_R = "ŋ", "r̥"
VOICED_STOPS = set("βγδ")
# the vowel itself, and what it glides to
VOWEL = {"α": ("a", ""), "ε": ("e", ""), "η": ("ɛ", ""), "ι": ("i", ""), "ο": ("o", ""), "υ": ("y", ""), "ω": ("ɔ", ""),
         "ει": ("e", ""), "ου": ("u", ""), "αι": ("a", "i̯"), "οι": ("o", "i̯"), "υι": ("y", "i̯"), "αυ": ("a", "u̯"),
         "ευ": ("e", "u̯"), "ηυ": ("ɛ", "u̯"), "ωυ": ("ɔ", "u̯")}
ALWAYS_LONG = {"η", "ω", "ει", "ου", "ηυ", "ωυ"}
# what each accent does to the pitch: on a vowel of one beat, and on one of two
TONES = {"": ("", ""), ACUTE: ("́", "̌"), CIRCUMFLEX: ("̂", "̂"), GRAVE: ("̀", "̀")}
# words said in one breath with the next, whose last ν takes after the sound that follows (τὸν πόλεμον: tom pólemon)
LEANING = {"τον", "την", "των", "εν", "συν", "ξυν"}
LABIALS, VELARS = set("πβφψμ"), set("κγχξ")
PAUSES = {",": ",", "—": ",", "–": ",", "(": ",", ")": ",", ".": ".", "·": ".", "\u0387": ".", ":": ".", "!": ".",
          "…": ".", ";": "?", "\u037e": "?", "?": "?"}     # (Greek's raised dot and question mark have two codes each)

# how a vowel's length is known
WRITTEN, GUESS = "written", "guess"


class Length(NamedTuple):
    """How long an α, ι or υ is, and how that's known (lengths.py has the other ways)."""
    long: bool
    why: str = GUESS


@dataclass
class Syllable:
    """One syllable: the consonants before its vowel, the vowel and what it glides to, and those after."""
    onset: list[str]
    vowel: str
    glide: str
    long: bool
    tone: str               # the accent on it: ACUTE, GRAVE, CIRCUMFLEX or ""
    coda: list[str] = field(default_factory=list)
    why: str = WRITTEN      # how its vowel's length is known
    start: int = 0          # where its vowel is in the text
    end: int = 0

    def ipa(self) -> str:
        """The syllable in phonetic letters: 'tʰrɔː'."""
        mark = TONES[self.tone][self.long or bool(self.glide)]
        return "".join(self.onset) + self.vowel + mark + ("ː" if self.long else "") + self.glide + "".join(self.coda)


@dataclass
class Word:
    """A word's sounds. An elided δ’ has no syllable of its own, only what it adds to the next word's (rest)."""
    start: int
    end: int
    syllables: list[Syllable]
    rest: list[str] = field(default_factory=list)
    joined: bool = False    # it runs on into the next word (ἀλλ’ ἐγώ, τὸν ἄνθρωπον)
    pause: str = ""         # what follows it: "," a short pause, "." a long one, "?" the end of a question

    def ipa(self) -> str:
        """The word in phonetic letters, with a dot between syllables: 'án.tʰrɔː.pos'."""
        return ".".join(s.ipa() for s in self.syllables) + "".join(self.rest)


def pronounce(text: str, lengths: dict[int, Length] | None = None) -> list[Word]:
    """The sounds of a Greek text, word by word. lengths says how long its α, ι and υ are, by where each is in the
    text (VowelLengths.of_text finds them); one that's missing and that the spelling doesn't settle is said short."""
    letters, words = letters_of(text), []
    by_word: dict[int, list[Letter]] = {}
    for l in letters:
        by_word.setdefault(l.word, []).append(l)
    vowels: dict[int, list[Nucleus]] = {}
    for n in nuclei_of(letters):
        vowels.setdefault(n.word, []).append(n)
    groups, first = list(by_word.items()), 0
    for k, (w, own) in enumerate(groups):
        end = own[-1].i + 1
        while end < len(text) and (text[end] in APOSTROPHES or unicodedata.combining(text[end])):
            end += 1
        after = groups[k + 1][1] if k + 1 < len(groups) else None
        pause = _pause(text[end:after[0].i] if after else text[end:])
        near = after if after and not pause else None
        words.append(_word(letters, first, own, vowels.get(w, []), near, lengths or {}, end, pause))
        first += len(own)
    for a, b in zip(words, words[1:]):
        _run_on(a, b)
    return words


def ipa(words: list[Word]) -> str:
    """Words written out: 'al.l‿e.ɡɔ̌ː' for ἀλλ’ ἐγώ, with | and ‖ where the voice rests."""
    out = []
    for w in words:
        out.append(w.ipa() + ("‿" if w.joined else {"": " ", ",": " | "}.get(w.pause, " ‖ ")))
    return unicodedata.normalize("NFC", "".join(out).rstrip(" |‖"))


def is_crasis(letters: list[Letter], own: list[Letter], n: Nucleus) -> bool:
    """Whether a vowel is two words' run into one (κἀγώ: καὶ ἐγώ), which makes it long: it has a breathing, though it
    isn't what the word starts with."""
    first = letters[n.first]
    return first is not own[0] and any(m in ("̓", ROUGH) for m in first.marks) and own[0].base not in VOWELS


def _pause(between: str) -> str:
    """The pause the marks between two words make: the longest of them."""
    found = [PAUSES[c] for c in between if c in PAUSES]
    return next((p for p in ("?", ".", ",") if p in found), "")


def _word(letters: list[Letter], first: int, own: list[Letter], vowels: list[Nucleus], near: list[Letter] | None,
          lengths: dict[int, Length], end: int, pause: str) -> Word:
    """The sounds of one word. letters are all the text's, of which its own start at first; near are those of the
    word said in one breath after it."""
    bounds = [(first - 1, first - 1)] + [(n.first, n.last) for n in vowels] + [(first + len(own),) * 2]
    runs = [_consonants(letters[a[1] + 1:b[0]], own, near) for a, b in zip(bounds, bounds[1:])]
    if not vowels:
        return Word(own[0].i, end, [], [s for _, s in runs[0]], pause=pause)
    syllables = []
    for n, before in zip(vowels, runs):
        split = 0 if not syllables else _split(before)
        if syllables:
            syllables[-1].coda = [s for _, s in before[:split]]
        marks = set().union(*(letters[k].marks for k in range(n.first, n.last + 1)))
        base = "".join(letters[k].base for k in range(n.first, n.last + 1))
        vowel, glide = VOWEL.get(base, VOWEL[base[0]])
        length = Length(n.nature == LONG, WRITTEN)
        if len(base) == 1:
            if IOTA_SUB in marks:
                glide = "i̯"
            if n.nature not in (LONG, SHORT):
                length = lengths.get(n.start, Length(is_crasis(letters, own, n), GUESS))
        elif base not in ALWAYS_LONG:
            length = Length(False, WRITTEN)         # a diphthong's own vowel is short
        onset = [s for _, s in before[split:]]
        if ROUGH in marks and n is vowels[0]:
            if onset and onset[-1][-1:] != "ʰ":
                onset.append("h")                   # (θοἰμάτιον: the θ has the breath already)
            elif not onset:
                onset = ["h"]
        tone = next((m for m in (CIRCUMFLEX, ACUTE, GRAVE) if m in marks), "")
        syllables.append(Syllable(onset, vowel, glide, length.long, tone, [], length.why, n.start, n.end))
    syllables[-1].coda = [s for _, s in runs[-1]]
    return Word(own[0].i, end, syllables, pause=pause)


def _consonants(run: list[Letter], own: list[Letter], near: list[Letter] | None) -> list[tuple[str, str]]:
    """[(letter, sound)]: the consonants between two vowels as they're said, each taking after the next."""
    out = []
    bare = "".join(l.base for l in own)
    for k, l in enumerate(run):
        after = run[k + 1].base if k + 1 < len(run) else ""
        last = l is own[-1]
        if last and near and bare in LEANING | {"εκ"}:
            after = near[0].base
        sound = CONSONANT.get(l.base, "")
        if l.base == "γ" and after and after in VELARS | {"μ"}:
            sound = NASAL
        elif l.base in "σς" and after and after in VOICED_STOPS | {"μ"} and not last:
            sound = "z"
        elif l.base == "κ" and after and after in VOICED_STOPS:
            sound = "ɡ"                             # ἐκβαίνω, ἐκ δέ
        elif l.base == "ρ" and (l is own[0] or (k and run[k - 1].base == "ρ")):
            sound = BREATHY_R
        elif l.base == "ν" and last and near and bare in LEANING and after:
            sound = "m" if after in LABIALS else NASAL if after in VELARS else sound
        out += [(l.base, s) for s in sound.split()]
    return out


def _split(run: list[tuple[str, str]]) -> int:
    """How many of the consonants between two vowels end the first syllable: all but the last, or but the last two
    when they're a stop and λ ρ μ ν, which Attic keeps together (πα.τρός), unless it's β γ δ before λ μ ν."""
    if len(run) < 2:
        return 0
    (a, _), (b, _) = run[-2:]
    together = a in STOPS and b in LIQUIDS and not (a in VOICED_STOPS and b != "ρ")
    return len(run) - (2 if together else 1)


def _run_on(a: Word, b: Word):
    """Join a word that ends in a consonant to the next when that starts with a vowel and nothing parts them; the
    h of ἀφ’ οὗ is the puff of breath its φ already has."""
    if a.pause or not b.syllables:
        return
    ends = a.rest or (a.syllables[-1].coda if a.syllables else [])
    first = b.syllables[0]
    if not ends:
        return
    if first.onset == ["h"] and ends[-1].endswith("ʰ"):
        first.onset = []
    a.joined = not first.onset or not a.syllables
