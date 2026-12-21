"""The keyboard cheatsheet's layouts (lang/greek_keyboards.py): the keys each gives for a letter, as its source has
them, and, on Windows, Windows' own Greek Polytonic against Windows' file for it.

Run with:  python -m unittest tests.test_greek_keyboards -v"""
import ctypes
import os
import sys
import unicodedata
import unittest

from scriptorium.lang import greek_keyboards as gk

# every precomposed polytonic vowel and rho: Unicode's Greek and Greek Extended letters with these marks
POLYTONIC = [c for c in map(chr, [*range(0x370, 0x400), *range(0x1F00, 0x2000)])
             if unicodedata.category(c) in ("Ll", "Lu", "Lt") and gk.split(c)[0].lower() in "αεηιουωρ"
             and gk.split(c)[1] and set(gk.split(c)[1]) <= set(gk.MARK_NAMES)]


class KeystrokesTest(unittest.TestCase):
    def check(self, layout, cases):
        for letter, keys in cases.items():
            self.assertEqual(layout.keystrokes(letter), keys.split(), f"{layout.key}: {letter}")

    def test_windows_as_its_keyboard_file_has_it(self):
        self.check(gk.WINDOWS, {"ά": "; A", "ἄ": "/ A", "ᾄ": "AltGr+/ A", "ᾅ": "Shift+AltGr+/ A", "ᾳ": "Shift+[ A",
                                "ᾴ": "AltGr+Q A", "ΐ": "` I", "ῒ": "Shift+` I", "ᾱ": "- A", "ᾰ": "Shift+- A",
                                "Ἄ": "/ Shift+A", "ῥ": "Shift+' R", "θ": "U", "υ": "Y"})

    def test_greekkeys_as_its_users_guide_has_it(self):
        self.check(gk.GREEKKEYS, {"ά": "1 A", "ἄ": "6 A", "ἇ": "- A", "ᾄ": "Shift+6 A", "ᾳ": "AltGr+A",
                                  "ᾼ": "Shift+AltGr+A", "ΐ": "Shift+1 I", "ῗ": "Shift+3 I", "ϊ": "AltGr+U I",
                                  "ᾱ": "Shift+= A", "ᾰ": "= A", "θ": "Y", "υ": "U"})

    def test_a_mac_as_cldr_and_its_users_have_it(self):
        self.check(gk.MAC, {"ά": "; A", "ἄ": "/ A", "ἆ": "- A", "ἂ": "= A", "ᾳ": "Shift+[ A",
                            "ᾦ": "- Shift+[ V", "ῷ": "[ Shift+[ V",       # (two Mac users' own examples)
                            "ΐ": "Shift+W I", "ᾱ": "Shift+Option+L A", "ᾰ": "Option+L A"})

    def test_linux_as_its_compose_table_has_it(self):
        self.check(gk.LINUX, {"ά": "; A", "ὰ": "' A", "ἀ": "Shift+; A", "ἄ": "; Shift+; A", "ᾳ": "] A",
                              "ᾄ": "] ; Shift+; A", "ᾷ": "] [ A", "ΐ": "; Shift+[ I", "ῗ": "[ Shift+[ I",
                              "ᾱ": "AltGr+[ A", "ᾰ": "AltGr+] A", "Ἄ": "; Shift+; Shift+A", "ῥ": "Shift+' R"})

    def test_every_polytonic_letter(self):
        self.assertGreater(len(POLYTONIC), 200)
        for layout in gk.LAYOUTS:
            missing = "".join(c for c in POLYTONIC if layout.keystrokes(c) is None)
            self.assertEqual(missing, "ῒῗῢῧ" if layout is gk.MAC else "", layout.key)

    def test_what_none_can_type(self):
        for layout in gk.LAYOUTS:
            for letter in ("a", "ᾱ́", "ᾰ̓"):        # a Latin a; a long or short mark with another
                self.assertIsNone(layout.keystrokes(letter), (layout.key, letter))

    def test_the_tables_letters(self):
        for head, letters in gk.TABLE:
            for letter in letters:
                self.assertEqual(len(letter), 1)
                self.assertEqual(unicodedata.normalize("NFC", letter), letter)
        for layout in gk.LAYOUTS:
            self.assertEqual([ch for ch, _, _ in layout.punctuation], ["·", ";", "’"])

    def test_names_and_marks(self):
        self.assertEqual(gk.name_of("ᾄ"), "smooth + acute + iota subscript")
        self.assertEqual(gk.name_of("ᾄ", gk.IOTA), "smooth + acute")
        self.assertEqual(gk.name_of("ᾳ", gk.IOTA), "alone")
        self.assertEqual(gk.with_marks("α", gk.ACUTE + gk.IOTA + gk.SMOOTH), "ᾄ")
        self.assertEqual(gk.with_marks("ι", gk.ACUTE + gk.DIAERESIS), "ΐ")
        self.assertEqual(gk.split("ᾄ"), ("α", gk.SMOOTH + gk.ACUTE + gk.IOTA))
        self.assertEqual(gk.OWN["Windows"], gk.WINDOWS)


# ---------------------------------------------------------------- Windows' own file

KBD = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "KBDHEPT.DLL")
# a key's scan code -> its name on a US keyboard
SCAN = {0x29: "`", **{0x02 + i: c for i, c in enumerate("1234567890-=")},
        **{0x10 + i: c for i, c in enumerate("qwertyuiop[]")}, 0x2B: "\\",
        **{0x1E + i: c for i, c in enumerate("asdfghjkl;'")}, **{0x2C + i: c for i, c in enumerate("zxcvbnm,./")}}


def read_keyboard_file(path: str) -> tuple[dict, dict]:
    """A Windows keyboard file's tables, from KbdLayerDescriptor (it's loaded as a library: it is only tables,
    and no keyboard is switched to): {key: its four levels (a character, or ("dead", the dead key's character))},
    and {(dead key's character, letter): what they make}."""
    p = ctypes.sizeof(ctypes.c_void_p)

    def at(addr, ctype):
        return ctype.from_address(addr).value

    f = ctypes.WinDLL(path).KbdLayerDescriptor
    f.restype = ctypes.c_void_p
    t = f()                         # KBDTABLES: pCharModifiers, pVkToWcharTable, pDeadKey, …, pusVSCtoVK, bMaxVSCtoVK
    mods, table, deads, vsc = at(t, ctypes.c_void_p), at(t + p, ctypes.c_void_p), at(t + 2 * p, ctypes.c_void_p), \
        at(t + 6 * p, ctypes.c_void_p)
    columns = [at(mods + p + 2 + bits, ctypes.c_uint8) for bits in (0, 1, 6, 7)]   # alone, Shift, AltGr, both
    vk_key = {at(vsc + 2 * sc, ctypes.c_uint16) & 0xFF: name for sc, name in SCAN.items()}
    keys, rows = {}, {}
    while at(table, ctypes.c_void_p):
        row, n, size = at(table, ctypes.c_void_p), at(table + p, ctypes.c_uint8), at(table + p + 1, ctypes.c_uint8)
        last = None
        while at(row, ctypes.c_uint8):
            vk = at(row, ctypes.c_uint8)
            chars = [at(row + 2 + 2 * i, ctypes.c_uint16) for i in range(n)]
            if vk == 0xFF and last is not None:         # the characters of the dead keys of the row before
                rows[last] = [("dead", chr(d)) if c == 0xF001 else c for c, d in zip(rows[last], chars)]
            else:
                rows[vk], last = chars, vk
            row += size
        table += 2 * p
    for vk, chars in rows.items():
        if vk in vk_key:
            keys[vk_key[vk]] = [chars[c] if c < len(chars) else None for c in columns]
    for k, levels in keys.items():
        keys[k] = [c if isinstance(c, tuple) else chr(c) if c and 0x20 <= c < 0xF000 else None for c in levels]
    made = {}
    while deads and at(deads, ctypes.c_uint32):
        both = at(deads, ctypes.c_uint32)
        made[chr(both >> 16), chr(both & 0xFFFF)] = chr(at(deads + 4, ctypes.c_uint16))
        deads += 8
    return keys, made


@unittest.skipUnless(sys.platform == "win32" and os.path.isfile(KBD), "Windows' file for its Greek Polytonic")
class WindowsFileTest(unittest.TestCase):
    def test_every_key_as_windows_own_file_has_it(self):
        keys, made = read_keyboard_file(KBD)
        self.assertEqual(keys["a"][:2], ["α", "Α"])
        for key in set(gk.WINDOWS.keys) | {"`", "-", "=", "[", "]", "\\", ";", "'", "/", "q", "w"}:
            ours = (tuple(gk.WINDOWS.keys.get(key, ())) + (None,) * gk.LEVELS)[:gk.LEVELS]
            for level, (out, got) in enumerate(zip(ours, keys[key])):
                where = f"{key} at level {level}"
                if isinstance(out, gk.Dead):
                    self.assertIsInstance(got, tuple, where)
                    for letter in ("α", "ι", "Ω"):
                        want = gk.with_marks(letter, out.marks)
                        if len(want) == 1:              # (a letter Unicode has, with these marks)
                            self.assertEqual(unicodedata.normalize("NFC", made.get((got[1], letter), "")), want,
                                             f"{where}: {letter}")
                elif isinstance(got, tuple):            # a dead key of the file's that only types punctuation
                    self.assertFalse({made.get((got[1], c)) for c in "αι"} - {None}, where)
                elif out:                               # (its raised dot is U+0387, the same as U+00B7)
                    self.assertEqual(unicodedata.normalize("NFC", got or ""), out, where)


if __name__ == "__main__":
    unittest.main()
