"""Polytonic Greek keyboards: what the keys of four common layouts type, for MnemoType's keyboard cheatsheet
(ui/keyboard_sheet.py), and how to type any letter on each.

    windows    Windows' own Greek Polytonic, read from its keyboard file, KBDHEPT.DLL (on Windows,
               tests/test_greek_keyboards.py checks it against that file).
    greekkeys  GreekKeys Unicode for Windows, the Society for Classical Studies' keyboard, from its User's Guide
               (2008; GreekKeys 2015 kept the keys).
    mac        A Mac's own Greek Polytonic, from Unicode CLDR's copy of it (release 43, el-POLYTON-t-k0-osx),
               which its keycaps agree with; for an iota subscript with other marks, from Mac users' reports.
    linux      Linux's Greek (polytonic), xkeyboard-config's gr(polytonic), with X11's Compose tables, which
               join its dead keys: en_US.UTF-8 in one order only, el_GR.UTF-8 in any.

A key is named by what it types on a US keyboard ("q", ";", "/"). It has up to four levels: alone, with Shift,
with AltGr (Option on a Mac) and with both. A dead key types nothing: it puts its marks on the next letter.
Only what polytonic Greek needs is here: the letters, the dead keys and a little punctuation.

Standard library only.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from itertools import permutations

# the marks, as Unicode's combining characters
ACUTE, GRAVE, CIRCUMFLEX = "\u0301", "\u0300", "\u0342"
SMOOTH, ROUGH = "\u0313", "\u0314"
IOTA = "\u0345"                     # iota subscript
DIAERESIS = "\u0308"
MACRON, BREVE = "\u0304", "\u0306"
MARK_NAMES = {SMOOTH: "smooth", ROUGH: "rough", ACUTE: "acute", GRAVE: "grave", CIRCUMFLEX: "circumflex",
              IOTA: "iota subscript", DIAERESIS: "diaeresis", MACRON: "long mark", BREVE: "short mark"}
CANONICAL = (MACRON, BREVE, SMOOTH, ROUGH, DIAERESIS, ACUTE, GRAVE, CIRCUMFLEX, IOTA)    # the order on a letter
ALONE = (MACRON, BREVE)             # none of the four puts these on a letter with another mark

LEVELS = 4                          # alone, Shift, AltGr (Option), Shift+AltGr
LETTERS = dict(zip("wertyuiopasdfghjklzxcvbnm", "ςερτυθιοπασδφγηξκλζχψωβνμ"))    # a modern Greek keyboard's
KEY_ORDER = ";'[]\\/=-`" + "1234567890" + "qwertyuiopasdfghjklzxcvbnm,."   # which key to name, of two that do it


@dataclass(frozen=True)
class Dead:
    """A dead key: the marks it puts on the next letter. GreekKeys' Shift+1, 2 and 3 put others on ι and υ: an
    accent with the iota subscript on α, η and ω, but with a diaeresis on ι and υ."""
    marks: str
    on_iota: str = ""               # what it puts on ι and υ instead, if anything

    def marks_on(self, letter: str) -> str:
        """The marks it puts on this letter (lower case, bare)."""
        return self.on_iota if self.on_iota and letter in "ιυ" else self.marks


def dead(*marks: str, on_iota: tuple[str, ...] = ()) -> Dead:
    """A dead key with these marks."""
    return Dead("".join(marks), "".join(on_iota))


def with_marks(letter: str, marks: str) -> str:
    """A letter with these marks on it, as one character where Unicode has one: ("α", smooth and acute) → ἄ."""
    return unicodedata.normalize("NFC", letter + "".join(sorted(marks, key=CANONICAL.index)))


def split(letter: str) -> tuple[str, str]:
    """A letter as its bare letter and its marks: ᾄ → α, and the smooth breathing, the acute and the iota
    subscript."""
    d = unicodedata.normalize("NFD", letter)
    return d[0], d[1:]


@dataclass(frozen=True)
class Layout:
    """A keyboard layout, as the cheatsheet shows it."""
    key: str                        # its name in the settings
    name: str                       # in the cheatsheet's list
    system: str                     # Windows, Mac or Linux: the system it's for
    alt: str                        # what that system calls the third level's key: AltGr, or Option
    keys: dict                      # key -> its levels: a letter, a Dead or None each
    max_dead: int                   # how many dead keys can go before a letter
    rank: dict                      # with several, the order they go in by their marks: lowest first
    punctuation: tuple              # (character, its name, the key presses that type it)
    how: str                        # how its marks go on
    setup: str                      # how to add it to the system
    source: str                     # where this comes from

    def outputs(self):
        """Every (key, level, what it types) of the layout, in the order the cheatsheet prefers them: fewer
        keys held first, then punctuation keys before letters."""
        found = [(k, level, out) for k, outs in self.keys.items() for level, out in enumerate(outs) if out]
        return sorted(found, key=lambda f: (f[1], KEY_ORDER.index(f[0]) if f[0] in KEY_ORDER else 99))

    def press(self, key: str, level: int) -> str:
        """How the cheatsheet writes a key press: "Shift+/", "AltGr+A", "Q"."""
        held = ("", "Shift+", self.alt + "+", "Shift+" + self.alt + "+")[level]
        return held + (key.upper() if key.isalpha() else key)

    def keystrokes(self, letter: str) -> list[str] | None:
        """The key presses that type this letter, the letter's own last ("/", "A" for ἄ); None where the layout
        can't type it."""
        letter = unicodedata.normalize("NFC", letter)
        for key, level, out in self.outputs():
            if isinstance(out, str) and out == letter:
                return [self.press(key, level)]
        base, marks = split(letter)
        lower = base.lower()
        own = next((key for key, level, out in self.outputs() if level == 0 and out == lower), None)
        if own is None:
            return None
        last = self.press(own, 0 if base == lower else 1)
        if not marks:
            return [last]
        want = set(marks)
        if len(want) > 1 and want & set(ALONE):
            return None
        deads = [(self.press(key, level), set(out.marks_on(lower))) for key, level, out in self.outputs()
                 if isinstance(out, Dead) and set(out.marks_on(lower)) <= want]
        for n in range(1, self.max_dead + 1):
            for keys in permutations(deads, n):
                got = [m for _, ms in keys for m in ms]
                ranks = [min(self.rank.get(m, 0) for m in ms) for _, ms in keys]
                if len(got) == len(want) and set(got) == want and ranks == sorted(set(ranks)):
                    return [p for p, _ in keys] + [last]
        return None


def _letters(**changed) -> dict:
    """The Greek letters' keys, with these keys' levels changed (or added)."""
    keys = {k: (v,) for k, v in LETTERS.items()}
    keys.update(changed)
    return keys


WINDOWS = Layout(
    "windows", "Windows: Greek Polytonic (built in)", "Windows", "AltGr",
    _letters(**{
        "`": (dead(DIAERESIS, ACUTE), dead(DIAERESIS, GRAVE), dead(DIAERESIS, CIRCUMFLEX)),
        "-": (dead(MACRON), dead(BREVE)),
        "=": (dead(SMOOTH, CIRCUMFLEX), dead(ROUGH, CIRCUMFLEX), dead(IOTA, SMOOTH, CIRCUMFLEX),
              dead(IOTA, ROUGH, CIRCUMFLEX)),
        "q": (dead(ACUTE), dead(DIAERESIS), dead(IOTA, ACUTE)),
        "w": ("ς", dead(DIAERESIS, ACUTE)),
        "[": (dead(CIRCUMFLEX), dead(IOTA), dead(IOTA, CIRCUMFLEX)),
        "]": (dead(GRAVE), None, dead(IOTA, GRAVE), "·"),
        "\\": (dead(SMOOTH, GRAVE), dead(ROUGH, GRAVE), dead(IOTA, SMOOTH, GRAVE), dead(IOTA, ROUGH, GRAVE)),
        ";": (dead(ACUTE), dead(DIAERESIS), dead(DIAERESIS, ACUTE)),
        "'": (dead(SMOOTH), dead(ROUGH), dead(IOTA, SMOOTH), dead(IOTA, ROUGH)),
        "/": (dead(SMOOTH, ACUTE), dead(ROUGH, ACUTE), dead(IOTA, SMOOTH, ACUTE), dead(IOTA, ROUGH, ACUTE)),
    }),
    max_dead=1, rank={},
    punctuation=(("·", "raised dot", ("Shift+AltGr+]",)), (";", "question mark", ("Q", "Space")),
                 ("’", "apostrophe", ("'", "Space"))),
    how="Press a mark's key, then the letter. Every mark and pair of marks has a key of its own, and with AltGr "
        "(the right Alt) the same keys add an iota subscript as well. A mark's key, then Space, types the key's "
        "own character.",
    setup="To add it: Settings › Time & language › Language & region › Greek (add it if it isn't there) › "
          "Language options › Add a keyboard › Greek Polytonic. Windows key + Space switches keyboards.",
    source="From Windows' own file for this keyboard (KBDHEPT.DLL).",
)

GREEKKEYS = Layout(
    "greekkeys", "Windows: GreekKeys (Society for Classical Studies)", "Windows", "AltGr",
    _letters(**{
        "1": (dead(ACUTE), dead(IOTA, ACUTE, on_iota=(DIAERESIS, ACUTE))),
        "2": (dead(GRAVE), dead(IOTA, GRAVE, on_iota=(DIAERESIS, GRAVE))),
        "3": (dead(CIRCUMFLEX), dead(IOTA, CIRCUMFLEX, on_iota=(DIAERESIS, CIRCUMFLEX))),
        "4": (dead(SMOOTH), dead(IOTA, SMOOTH)),
        "5": (dead(ROUGH), dead(IOTA, ROUGH)),
        "6": (dead(SMOOTH, ACUTE), dead(IOTA, SMOOTH, ACUTE)),
        "7": (dead(ROUGH, ACUTE), dead(IOTA, ROUGH, ACUTE)),
        "8": (dead(SMOOTH, GRAVE), dead(IOTA, SMOOTH, GRAVE)),
        "9": (dead(ROUGH, GRAVE), dead(IOTA, ROUGH, GRAVE)),
        "0": (dead(SMOOTH, CIRCUMFLEX), dead(IOTA, SMOOTH, CIRCUMFLEX)),
        "-": (dead(ROUGH, CIRCUMFLEX), dead(IOTA, ROUGH, CIRCUMFLEX)),
        "=": (dead(BREVE), dead(MACRON)),
        "y": ("θ",),
        "u": ("υ", None, dead(DIAERESIS)),
        "a": ("α", None, "ᾳ", "ᾼ"),
        "h": ("η", None, "ῃ", "ῌ"),
        "v": ("ω", None, "ῳ", "ῼ"),
        ";": (";", "·"),
        "'": ("’",),
    }),
    max_dead=1, rank={},
    punctuation=(("·", "raised dot", ("Shift+;",)), (";", "question mark", (";",)), ("’", "apostrophe", ("'",))),
    how="Press a mark's key on the number row, then the letter; with Shift the same keys add an iota subscript "
        "as well (but on ι and υ, Shift+1, 2 and 3 add a diaeresis). Note θ is on Y and υ on U. A number key, then "
        "Space, types the number. GreekKeys on a Mac has the marks on Option and the number keys.",
    setup="To add it: install GreekKeys from the Society for Classical Studies (classicalstudies.org), then "
          "switch to it with Windows key + Space.",
    source="From the GreekKeys Unicode User's Guide (2008; GreekKeys 2015 keeps the same keys).",
)

MAC = Layout(
    "mac", "Mac: Greek Polytonic (built in)", "Mac", "Option",
    _letters(**{
        "9": (None, None, "·"),
        "-": (dead(SMOOTH, CIRCUMFLEX), dead(ROUGH, CIRCUMFLEX)),
        "=": (dead(SMOOTH, GRAVE), dead(ROUGH, GRAVE)),
        "q": (";",),
        "w": ("ς", dead(DIAERESIS, ACUTE)),
        "i": ("ι", None, dead(IOTA)),
        "l": ("λ", None, dead(BREVE), dead(MACRON)),
        "[": (dead(CIRCUMFLEX), dead(IOTA)),
        "]": (dead(GRAVE),),
        ";": (dead(ACUTE), dead(DIAERESIS)),
        "'": (dead(SMOOTH), dead(ROUGH)),
        "/": (dead(SMOOTH, ACUTE), dead(ROUGH, ACUTE)),
    }),
    max_dead=2, rank={IOTA: 1},
    punctuation=(("·", "raised dot", ("Option+9",)), (";", "question mark", ("Q",)),
                 ("’", "apostrophe", ("'", "Space"))),
    how="Press a mark's key, then the letter; a breathing with an accent has a key of its own. For an iota "
        "subscript with other marks, press their key, then Shift+[, then the letter (ᾄ: / then Shift+[ then α).",
    setup="To add it: System Settings › Keyboard › Text Input › Edit… › + › Greek › Greek Polytonic. Switch "
          "keyboards from the menu bar, or with Control+Space.",
    source="From Unicode CLDR's copy of the Mac's layout, which its keycaps agree with; iota subscript with "
           "other marks from Mac users' reports.",
)

LINUX = Layout(
    "linux", "Linux: Greek (polytonic)", "Linux", "AltGr",
    _letters(**{
        "q": (";", None, "·"),
        "[": (dead(CIRCUMFLEX), dead(DIAERESIS), dead(MACRON)),
        "]": (dead(IOTA), None, dead(BREVE)),
        ";": (dead(ACUTE), dead(SMOOTH)),
        "'": (dead(GRAVE), dead(ROUGH), "'"),
    }),
    max_dead=3, rank={IOTA: 0, ACUTE: 1, GRAVE: 1, CIRCUMFLEX: 1, SMOOTH: 2, ROUGH: 2, DIAERESIS: 2},
    punctuation=(("·", "raised dot", ("AltGr+Q",)), (";", "question mark", ("Q",)),
                 ("’", "apostrophe", ("AltGr+'",))),
    how="Press the marks one at a time, then the letter: the iota subscript first, then the accent, then the "
        "breathing or diaeresis (ᾄ: ] then ; then Shift+; then α). With Greek as the system's language any "
        "order works.",
    setup="To add it: GNOME's Settings › Keyboard › Input Sources › + › Greek › Greek (polytonic), or KDE's "
          "System Settings › Keyboard › Layouts. Super+Space switches keyboards on GNOME.",
    source="From xkeyboard-config's gr(polytonic) and X11's Compose tables.",
)

LAYOUTS = (WINDOWS, GREEKKEYS, MAC, LINUX)
BY_KEY = {layout.key: layout for layout in LAYOUTS}
OWN = {"Windows": WINDOWS, "Mac": MAC, "Linux": LINUX}     # each system's own

# the cheatsheet's table: (heading, the letters under it)
TABLE = (
    ("Accents and breathings", "άὰᾶἀἁἄἅἂἃἆἇ"),
    ("Iota subscript", "ᾳᾴᾲᾷᾀᾁᾄᾅᾂᾃᾆᾇ"),
    ("Diaeresis, long and short", "ϊΐῒῗᾱᾰ"),
)


def name_of(letter: str, leave_out: str = "") -> str:
    """A letter's marks by name, with + between and without leave_out's: ἄ → "smooth + acute"."""
    marks = sorted(split(letter)[1].replace(leave_out, ""), key=CANONICAL.index)
    return " + ".join(MARK_NAMES[m] for m in marks) or "alone"
