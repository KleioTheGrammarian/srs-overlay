"""How scribes wrote: what they shortened, and which spellings they mixed up. For comparing what you read in a manuscript
with the printed text (texts/transcribe.py), where a difference can be the scribe's and not yours."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from scriptorium.lang.languages import bare

BARS = {"\u0303", "\u0304", "\u0305", "\u033f"}         # a tilde, a macron, a line or two over a letter: it's shortened


@dataclass(frozen=True)
class Scribes:
    """A language's. alike: letters that count as one ("ae" is e, "ϲ" is σ). short: words written short that can't be
    anything else; barred: those that are words as they stand too, so they need their bar. mixed: [(a spelling, what it
    becomes)], as patterns, to bring a word to one spelling. dropped: the vowels a word can lose at its end before
    another. signs: one sign for several letters."""
    alike: tuple[tuple[str, str], ...]
    short: dict[str, str]
    barred: dict[str, str]
    mixed: tuple[tuple[str, str], ...]
    dropped: str = ""
    signs: dict[str, str] = field(default_factory=dict)

    def letters(self, text: str) -> str:
        """Only the letters of a text, as they're compared."""
        if any(c in text for c in self.signs):
            return "".join(ch for ch, _ in self.placed(text))
        out = text.translate(_FOLD)
        for a, b in self.alike:
            out = out.replace(a, b)
        return out.replace(" ", "")

    def placed(self, text: str) -> list[tuple[str, int]]:
        """[(letter, where in the text)], the same letters as letters()."""
        out = [(x, i) for i, ch in enumerate(text) for x in self.signs.get(ch) or _FOLD[ord(ch)]]
        for a, b in self.alike:
            whole, at, done = "".join(x for x, _ in out), 0, []
            while (k := whole.find(a, at)) >= 0:
                done += out[at:k] + [(x, out[k][1]) for x in b]
                at = k + len(a)
            out = done + out[at:]
        return [x for x in out if x[0] != " "]

    def usual(self, letters: str) -> str:
        """A word's letters in one spelling, whichever of those that are mixed up it had."""
        for a, b in self.mixed:
            letters = re.sub(a, b, letters)
        return letters

    def in_full(self, letters: str, bar: bool) -> str:
        """The whole word, for one written short (with a line over it, or not), or ""."""
        return self.short.get(letters) or (self.barred.get(letters, "") if bar else "")


class _Fold(dict):
    """For str.translate(): each letter without its marks, small, a space for a space (the a and e of "Gallia est" aren't
    an ae), and nothing for the rest."""

    def __missing__(self, code: int) -> str:
        ch = chr(code)
        letter = ch.isalpha() and unicodedata.category(ch) != "Lm"          # (an apostrophe can be written as ʼ)
        out = "".join(c for c in bare(ch) if c.isalpha()) if letter else " " if ch.isspace() else ""
        self[code] = out
        return out


_FOLD = _Fold()


def has_bar(word: str) -> bool:
    """Whether a letter of it has a line over it."""
    return any(ch in BARS for ch in unicodedata.normalize("NFD", word))


def _forms(short: str, full: str, endings: str) -> dict[str, str]:
    """A noun's cases, written short: _forms("θ", "θε", "οσ:σ ου:υ") has θσ for θεοσ and θυ for θεου."""
    return {short + cut: full + end for end, cut in (e.split(":") for e in endings.split())}


GREEK = Scribes(
    alike=(("ϲ", "σ"), ("ϑ", "θ"), ("ϕ", "φ"), ("ϖ", "π")),
    signs={"ϛ": "στ", "Ϛ": "στ", "ȣ": "ου", "Ȣ": "ου", "ϗ": "και"},
    short={**_forms("θ", "θε", "οσ:σ ου:υ ον:ν"), **_forms("χ", "χριστ", "οσ:σ ου:υ ω:ω ον:ν"),
           **_forms("κ", "κυρι", "οσ:σ ου:υ ω:ω ον:ν"), "ιυ": "ιησου", "ιησ": "ιησουσ",
           "πνα": "πνευμα", "πνσ": "πνευματοσ", "πνι": "πνευματι", "πνατα": "πνευματα",
           **_forms("αν", "ανθρωπ", "οσ:οσ ου:ου ον:ον οι:οι ουσ:ουσ οισ:οισ ων:ων"),
           **_forms("ουν", "ουραν", "οσ:οσ ου:ου ω:ω ον:ον οι:οι"),
           "πηρ": "πατηρ", "πρσ": "πατροσ", "πρι": "πατρι", "πρα": "πατερα",
           "μηρ": "μητηρ", "μρσ": "μητροσ", "μρι": "μητρι", "μρα": "μητερα",
           "δαδ": "δαυιδ", "ιλημ": "ιερουσαλημ", "ιηλ": "ισραηλ", "σηρ": "σωτηρ"},
    barred={"θω": "θεω", "θε": "θεε", "κε": "κυριε", "ισ": "ιησουσ", "ιν": "ιησουν", "ανω": "ανθρωπω", "ανε": "ανθρωπε",
            "υσ": "υιοσ", "υυ": "υιου", "υν": "υιον", "υω": "υιω", "κ": "και"},
    dropped="αεοι",
    # itacism; αι for ε, ω for ο; one consonant for two; a ν that comes and goes at the end, or is written as it sounds
    mixed=(("αι", "ε"), ("ει|οι|υι|η|υ", "ι"), ("ω", "ο"), (r"([^αειουηω])\1", r"\1"), ("([ει])ν$", r"\1"),
           ("ν(?=[γκχξ])", "γ"), ("ν(?=[πβφψμ])", "μ")))
LATIN = Scribes(
    alike=(("ae", "e"), ("oe", "e"), ("j", "i"), ("v", "u"), ("y", "i"), ("ſ", "s")),
    signs={"&": "et", "⁊": "et", "ꝑ": "per", "ꝓ": "pro", "ꝗ": "quod", "ꝰ": "us", "ꝯ": "con", "ꝭ": "is", "w": "uu"},
    short={"ds": "deus", "dm": "deum", **_forms("dn", "domin", "us:s i:i o:o um:m e:e"),
           **_forms("xp", "christ", "us:s i:i o:o um:m e:e"), "ihs": "iesus", "ihu": "iesu", "ihm": "iesum",
           "sps": "spiritus", "spm": "spiritum", "spu": "spiritu", "spui": "spiritui",
           "scs": "sanctus", "scm": "sanctum", "sco": "sancto", "sca": "sancta",
           "nr": "noster", "nri": "nostri", "nro": "nostro", "nrm": "nostrum", "nra": "nostra",
           "qd": "quod", "qm": "quoniam", "eps": "episcopus", "epi": "episcopi"},
    barred={"di": "dei", "do": "deo", "e": "est", "ee": "esse", "eet": "esset", "n": "non", "gra": "gratia", "oms": "omnes",
            "oma": "omnia", "oia": "omnia", "ois": "omnis", "aia": "anima", "p": "pre", "q": "que", "sci": "sancti",
            "qs": "quesumus", "tc": "tunc", "ul": "uel"},
    # (ae and e are the same here already) c and t before i; an h that comes and goes; one consonant for two; n and m; b and u
    mixed=(("ph", "f"), ("h", ""), ("ti(?=[aeiou])", "ci"), ("k|qu(?=[uo])", "c"), (r"([^aeiou])\1", r"\1"),
           ("n(?=[pbm])", "m"), ("(?<=[aeiou])b(?=[aeiou])", "u"), ("mp(?=[nts])", "m"), ("xs", "x"), ("d(?=$|q)", "t")))
HANDS = {"grc": GREEK, "la": LATIN}
