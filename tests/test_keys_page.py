"""Settings → Shortcuts (ui/keys_page.py): every action is there, a key is changed by clicking it and pressing another, one that
something else has is only taken when you say so, what can't be used is said, and the usual ones come back; and the Settings page
shows one category at a time.

Run with:  python -m unittest tests.test_keys_page -v

Small windows open while it runs, nearly see-through."""
import tkinter as tk
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core import look
from scriptorium.core.keys import ACTIONS, MOST
from scriptorium.ui import keys
from scriptorium.ui.keys_page import KeysPage
from scriptorium.ui.platform import MAC, system
from tests.test_keys import Settings
from tests.test_reader_colors import ColorsTest


class PageTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("700x500")
        self.errors, self.told = [], 0
        self.root.report_callback_exception = lambda *e: self.errors.append(e)
        self.store = Settings()
        keys.use(self.store)
        self.had = {system.HOTKEY_REVIEW: "Ctrl+Alt+Space"}         # what the system gave
        self.page = KeysPage(self.root, NS(hotkey=lambda hk: self.had.get(hk, ""), shortcuts_changed=self.changed), 1.0)
        self.page.build()
        self.page.pack(fill="both", expand=True)
        self.root.update()

    def changed(self):
        self.told += 1
        keys.changed()

    def tearDown(self):
        self.root.destroy()
        keys.use(None)
        self.assertEqual(self.errors, [])

    def caps(self, action: str) -> list[str]:
        """What's beside an action: its keys, and the words to click."""
        return [w.cget("text") for w in self.page.rows[action].caps.winfo_children()]

    def says(self, action: str) -> str:
        said = self.page.rows[action].said
        return said.winfo_children()[0].cget("text") if said.winfo_manager() else ""

    def buttons(self, action: str) -> dict:
        its, todo = {}, [self.page.rows[action].said]
        while todo:
            w = todo.pop()
            todo += w.winfo_children()
            if hasattr(w, "command") or w.winfo_class() == "Label" and w.winfo_children() == [] and w is not None:
                its[str(w.cget("text"))] = w
        return its

    def click(self, action: str, text: str):
        self.root.update()
        next(w for w in self.page.rows[action].caps.winfo_children() if w.cget("text") == text).event_generate("<ButtonRelease-1>")
        self.root.update()

    def press(self, action: str, keysym: str, state: int = 0):
        self.page.rows[action]._pressed(NS(keysym=keysym, state=state))
        self.root.update()

    CTRL = 8 if MAC else 4

    def test_all_are_there(self):
        self.assertEqual(set(self.page.rows), set(ACTIONS))
        self.assertEqual(self.caps("card.meaning"), ["M", keys.shown("Ctrl+M"), "+"])
        self.assertEqual(self.caps("anywhere.review"), ["Ctrl+Alt+Space"])          # (these have one)
        self.assertEqual(self.caps("anywhere.add"), [system.hotkey_fallback(system.HOTKEY_ADD), "add one"])
        self.assertFalse(self.page.usual_btn.winfo_manager())

    def test_changing_one(self):
        self.click("graph.pen", "B")
        self.assertEqual((self.caps("graph.pen"), self.says("graph.pen")), (["…", "+"], "Press the key you want."))
        self.press("graph.pen", "Shift_L", 1)               # (by itself it's nothing yet)
        self.assertEqual(self.says("graph.pen"), "Press the key you want.")
        self.press("graph.pen", "p")
        self.assertEqual((self.caps("graph.pen"), self.says("graph.pen")), (["reset", "P", "+"], ""))
        self.assertEqual((keys.mine.of("graph.pen"), self.told, self.store["keys"]), (("P",), 1, '{"graph.pen": ["P"]}'))
        self.assertTrue(self.page.usual_btn.winfo_manager())
        self.click("graph.pen", "reset")
        self.assertEqual((self.caps("graph.pen"), self.store["keys"]), (["B", "+"], ""))
        self.assertFalse(self.page.usual_btn.winfo_manager())

    def test_another_and_no_more_than_there_may_be(self):
        for n, k in enumerate("ijkl"[:MOST - 1], 2):
            self.click("graph.pen", "+")
            self.press("graph.pen", k)
            self.assertEqual(len(keys.mine.of("graph.pen")), n)
        self.assertEqual(self.caps("graph.pen"), ["reset", "B", "I", "J", "K"])
        self.click("graph.pen", "J")
        self.press("graph.pen", "b")                        # one it has already: that place is given up
        self.assertEqual(keys.mine.of("graph.pen"), ("I", "B", "K"))

    def test_one_that_something_else_has(self):
        self.click("graph.pen", "B")
        self.press("graph.pen", "e")
        self.assertIn("“The eraser, on or off”", self.says("graph.pen"))
        self.assertEqual((keys.mine.of("graph.pen"), self.told), (("B",), 0))       # (nothing's done yet)
        self.page.rows["graph.pen"].take("E")
        self.assertEqual((self.caps("graph.pen"), self.caps("graph.eraser")), (["reset", "E", "+"], ["reset", "add one"]))
        self.click("graph.eraser", "add one")
        self.press("graph.eraser", "F7")
        self.assertEqual(keys.mine.of("graph.eraser"), ("F7",))

    def test_what_cant_be(self):
        self.click("every.find", keys.shown("Ctrl+F"))
        self.press("every.find", "f")
        self.assertIn("writing something", self.says("every.find"))
        self.press("every.find", "Tab")
        self.assertIn("Tab always", self.says("every.find"))
        self.press("every.find", "dead_acute")
        self.assertIn("can't be a shortcut", self.says("every.find"))
        self.press("every.find", "Escape")                  # leaves it as it was
        self.assertEqual((self.says("every.find"), self.caps("every.find"), self.told), ("", [keys.shown("Ctrl+F"), "+"], 0))

    def test_taking_one_away(self):
        self.click("card.meaning", "M")
        self.page.rows["card.meaning"].remove()
        self.assertEqual(self.caps("card.meaning"), ["reset", keys.shown("Ctrl+M"), "+"])
        self.click("card.meaning", keys.shown("Ctrl+M"))
        self.page.rows["card.meaning"].remove()
        self.assertEqual((self.caps("card.meaning"), keys.mine.of("card.meaning")), (["reset", "add one"], ()))

    def test_only_one_waits(self):
        self.click("graph.pen", "B")
        self.click("graph.eraser", "E")
        self.assertEqual((self.caps("graph.pen"), self.says("graph.pen")), (["B", "+"], ""))
        self.assertEqual(self.caps("graph.eraser"), ["…", "+"])

    def test_from_any_program(self):
        self.click("anywhere.add", "add one")
        self.press("anywhere.add", "k")
        self.assertIn("every program", self.says("anywhere.add"))
        self.press("anywhere.add", "F8", self.CTRL)
        self.assertEqual(keys.mine.of("anywhere.add"), ("Ctrl+F8",))
        self.assertEqual(self.caps("anywhere.add"), ["reset", "another program has it", "Ctrl+F8"])
        self.had[system.HOTKEY_ADD] = "Ctrl+F8"             # the system has answered
        self.page.show_everywhere()
        self.assertEqual(self.caps("anywhere.add"), ["reset", "Ctrl+F8"])
        self.click("anywhere.review", "Ctrl+Alt+Space")     # the usual one, taken away: none at all
        self.page.rows["anywhere.review"].remove()
        del self.had[system.HOTKEY_REVIEW]
        self.page.show_everywhere()
        self.assertEqual(self.caps("anywhere.review"), ["reset", "add one"])
        self.assertEqual(keys.mine.of("anywhere.review"), ())

    def test_a_desktop_that_has_them_itself(self):
        with mock.patch.object(system, "hotkey_fallback", lambda hk: "set a shortcut that runs\n        scriptorium --add"):
            self.page.show_everywhere()
        row = self.page.rows["anywhere.add"]
        self.assertEqual((self.caps("anywhere.add"), row.about.cget("text")), ([], "set a shortcut that runs scriptorium --add"))
        self.assertTrue(row.about.winfo_manager())
        self.assertEqual(self.caps("anywhere.review"), ["Ctrl+Alt+Space"])

    def test_all_the_usual_ones(self):
        for a, k in (("graph.pen", "P"), ("reader.sheet", "F9")):
            keys.mine.put(a, [k])
        self.page.show()
        self.page.all_usual()
        self.assertEqual((self.store["keys"], self.caps("graph.pen")), ("", ["B", "+"]))

    def test_finding(self):
        def shown():
            return {a for a, row in self.page.rows.items() if row.winfo_manager()}

        def find(text):
            self.page.find.delete(0, "end")
            self.page.find._ph = False
            self.page.find.insert(0, text)
            self.page.narrow()
        find("eraser")
        self.assertEqual(shown(), {"graph.eraser"})
        find("highlight")
        self.assertLessEqual({"reader.yellow", "reader.pink"}, shown())
        find(keys.shown("Ctrl+G"))
        self.assertEqual(shown(), {"reader.goto", "note.greek", "graph.frame"})
        find("nothing of the kind")
        self.assertEqual((shown(), bool(self.page.nothing.winfo_manager())), (set(), True))
        find("")
        self.assertEqual((shown(), bool(self.page.nothing.winfo_manager())), (set(ACTIONS), False))


class CategoriesTest(ColorsTest):
    def setUp(self):
        super().setUp()
        self.app.hotkey = lambda hk: ""

    def test_one_at_a_time(self):
        self.root.deiconify()
        page = self.settings()
        for key in page.bodies:
            page.show_category(key)
            self.root.update()
            self.assertEqual([k for k, b in page.bodies.items() if b.winfo_manager()], [key])
            self.assertEqual([k for k, c in page.chips.items() if c.on], [key])
            self.assertTrue(page.bodies[key].winfo_children(), key)

    def test_scrolling(self):
        self.root.geometry("700x400")
        page = self.settings()
        page.show_category("shortcuts")
        self.root.update()
        row = next(r for r in page.shortcuts.rows.values()
                   if r.winfo_rooty() + r.winfo_height() > page.canvas.winfo_rooty() + page.canvas.winfo_height())
        row.ask(0)                                      # the first that's below: what's said under it comes into view
        self.root.update()
        self.root.update()
        end = page.canvas.winfo_rooty() + page.canvas.winfo_height()
        self.assertLessEqual(row.said.winfo_rooty() + row.said.winfo_height(), end)
        row.stop()
        page.canvas.yview_moveto(.9)
        self.root.update()
        page.shortcuts.find._ph = False
        page.shortcuts.find.delete(0, "end")
        page.shortcuts.find.insert(0, "eraser")         # there's little left, and it isn't above what's in view
        page.shortcuts.narrow()
        self.root.update()
        self.assertGreaterEqual(page.shortcuts.rows["graph.eraser"].winfo_rooty(), page.canvas.winfo_rooty())
        page.canvas.yview_moveto(1.0)
        page.show_category("colours")
        page.canvas.yview_moveto(1.0)
        self.root.update()
        self.assertLessEqual(float(page.canvas.cget("scrollregion").split()[3]), page.bodies["colours"].winfo_reqheight() + 2)

    def test_texts_fit_a_narrow_window(self):
        self.root.geometry(f"{look.LEAST_WIDTH - 270}x{look.LEAST_HEIGHT}")         # (beside the main window's list of pages)
        page = self.settings()
        for key in page.bodies:
            page.show_category(key)
            self.root.update()
            self.root.update()
            todo, over = [page.bodies[key]], []
            while todo:
                w = todo.pop()
                todo += w.winfo_children()
                if w.winfo_class() == "Label" and w.winfo_ismapped() and w.winfo_reqwidth() > w.winfo_width() + 1:
                    over.append((w.cget("text")[:50], w.winfo_reqwidth(), w.winfo_width()))
            self.assertEqual(over, [], key)


if __name__ == "__main__":
    unittest.main()
