"""MnemoType's keyboard cheatsheet (ui/keyboard_sheet.py): which keyboard it opens on, keeping the one picked, its
drawing and table, and scrolling on a short screen. Its settings are in a temporary folder.

Run with:  python -m unittest tests.test_keyboard_sheet -v

A small window opens while it runs, nearly see-through."""
import os
import tempfile
import tkinter as tk
import unittest
from types import SimpleNamespace

from scriptorium.core.store import Store
from scriptorium.lang import greek_keyboards as gk
from scriptorium.ui import keyboard_sheet, mnemotype_page
from scriptorium.ui.keyboard_sheet import THIS_SYSTEM, KeyboardSheet


class SheetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = keyboard_sheet.style_window, keyboard_sheet.bring_forward
        keyboard_sheet.style_window = lambda top: top.attributes("-alpha", 0.02)     # there, but barely seen
        keyboard_sheet.bring_forward = lambda *a, **k: None
        cls.root = tk.Tk()
        cls.root.withdraw()
        cls.errors = []
        cls.root.report_callback_exception = lambda *e: cls.errors.append(e)

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()
        keyboard_sheet.style_window, keyboard_sheet.bring_forward = cls.saved

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.app = SimpleNamespace(root=self.root, scale=1.0, store=Store(os.path.join(self.dir.name, "cards.db")))
        self.errors.clear()

    def tearDown(self):
        w = KeyboardSheet._open
        if w is not None and w.top.winfo_exists():
            w.close()
        self.app.store.db.close()
        self.dir.cleanup()
        self.assertEqual(self.errors, [])

    def open(self) -> KeyboardSheet:
        w = KeyboardSheet.show(self.app, gk.LAYOUTS)
        self.root.update()
        return w

    def texts(self, frame) -> list[str]:
        """Every label's text in a frame, and in the frames in it."""
        out = []
        for w in frame.winfo_children():
            out += self.texts(w) if isinstance(w, tk.Frame) else [w.cget("text")]
        return out

    def drawn(self, w) -> set[str]:
        return {w.canvas.itemcget(i, "text") for i in w.canvas.find_all() if w.canvas.type(i) == "text"}

    def test_it_opens_on_this_systems_own_keyboard(self):
        w = self.open()
        self.assertIs(w.layout, gk.OWN[THIS_SYSTEM])
        self.assertEqual(w.pick.get(), w.layout.name)
        self.assertEqual(self.app.store.setting("mnemotype_keyboard"), "")       # nothing picked yet

    def test_the_one_picked_is_kept(self):
        w = self.open()
        w.choose(gk.LAYOUTS.index(gk.GREEKKEYS))
        self.assertEqual(self.app.store.setting("mnemotype_keyboard"), "greekkeys")
        w.close()
        w = self.open()
        self.assertIs(w.layout, gk.GREEKKEYS)
        self.assertEqual(w.how.cget("text"), gk.GREEKKEYS.how)

    def test_asking_again_brings_the_same_window(self):
        w = self.open()
        self.assertIs(KeyboardSheet.show(self.app, gk.LAYOUTS), w)
        w.top.event_generate("<Escape>")
        self.root.update()
        self.assertIsNone(KeyboardSheet._open)
        self.assertFalse(w.top.winfo_exists())

    def test_the_drawing_with_and_without_altgr(self):
        w = self.open()
        w.choose(gk.LAYOUTS.index(gk.WINDOWS))
        w.show_alt(False)
        self.assertTrue({"ἄ", "ἅ", "θ", "ς", "Q", "Shift"} <= self.drawn(w))       # / and Shift+/, letters, names
        self.assertNotIn("ᾄ", self.drawn(w))
        w.show_alt(True)
        self.assertTrue({"ᾄ", "ᾅ", "·"} <= self.drawn(w))                            # AltGr+/, Shift+AltGr+/ and ]
        self.assertNotIn("θ", self.drawn(w))
        self.assertEqual(w.chips[1].cget("text"), "with AltGr")
        w.choose(gk.LAYOUTS.index(gk.MAC))
        self.assertEqual(w.chips[1].cget("text"), "with Option")
        self.assertIn("ᾰ", self.drawn(w))                                           # still Option's: Option+L

    def test_the_table(self):
        w = self.open()
        w.choose(gk.LAYOUTS.index(gk.LINUX))
        texts = self.texts(w.table)
        for letter in "ᾄΐᾱ":
            self.assertIn(letter, texts)
        self.assertEqual(texts.count("Shift+;"), 8)        # the smooth breathing, in eight rows
        self.assertNotIn("no key found for it", texts)
        w.choose(gk.LAYOUTS.index(gk.MAC))
        texts = self.texts(w.table)
        self.assertEqual(texts.count("no key found for it"), 2)        # ῒ and ῗ
        self.assertIn("Option+9", texts)                                # the raised dot

    def test_a_short_screen_scrolls(self):
        w = self.open()                 # (GitHub's screen is short already: room for 658 pixels)
        w.room = 5000
        w._fit()
        self.root.update()
        self.assertFalse(w.bar.winfo_ismapped())
        self.assertGreater(int(w.view.cget("height")), 600)
        w.room = 300
        w._fit()
        self.root.update()
        self.assertTrue(w.bar.winfo_ismapped())
        self.assertEqual(int(w.view.cget("height")), 300)

    def test_only_greek_has_a_cheatsheet(self):
        self.assertEqual(mnemotype_page.KEYBOARDS["grc"], gk.LAYOUTS)
        self.assertEqual(mnemotype_page.KEYBOARDS["la"], ())


if __name__ == "__main__":
    unittest.main()
