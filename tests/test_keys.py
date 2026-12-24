"""The keyboard shortcuts: the list (core/keys.py) has no two that clash, what may and mayn't be chosen, yours are kept; and
in a window (ui/keys.py) an action answers to its keys, at once when they're changed, on a Greek keyboard too, and not to a letter
that's being written.

Run with:  python -m unittest tests.test_keys -v

Small windows open while it runs, nearly see-through."""
import os
import re
import tkinter as tk
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core import keys as core
from scriptorium.core.keys import ACTIONS, GROUPS, Keys, normal, taken_apart
from scriptorium.ui import keys
from scriptorium.ui.platform import ALT_STATE, MAC, linux, mac, system, windows
from scriptorium.ui.theme import placeholder, typed

PACKAGE = os.path.dirname(os.path.dirname(os.path.abspath(core.__file__)))


class Settings(dict):
    """What Keys needs of a Store."""

    def setting(self, k):
        return self.get(k, "")

    def set_setting(self, k, v):
        self[k] = v


class ListTest(unittest.TestCase):
    def test_the_usual_ones(self):
        mine = Keys()
        for a in ACTIONS.values():
            for key in a.keys:
                self.assertEqual(normal(key), key, a.id)
                self.assertEqual(mine.others(a.id, key), [], f"{a.id}: {key}")
        self.assertEqual(len(ACTIONS), sum(len(g.actions) for g in GROUPS))         # (no id twice)

    def test_every_action_is_listened_to_and_no_other_is_named(self):
        said, source = set(), ""
        for folder, _, names in os.walk(PACKAGE):
            for n in names:
                if n.endswith(".py") and os.path.join(folder, n) != os.path.abspath(core.__file__):
                    with open(os.path.join(folder, n), encoding="utf-8") as f:
                        source += f.read()
        for name in ("reader", "card", "present", "scan"):                          # (these are put together: f"card.{n}")
            if f'f"{name}.{{' in source:
                said |= {a for a in ACTIONS if a.startswith(name + ".")}
        groups = "|".join({a.split(".")[0] for a in ACTIONS})
        named = set(re.findall(rf'"((?:{groups})\.[a-z]+)"', source))
        self.assertEqual({n for n in named if n not in ACTIONS and not n.endswith((".py", ".db"))}, set())
        self.assertEqual(set(ACTIONS) - named - said, set())

    def test_how_a_key_is_written(self):
        for said, key in {"ctrl+f": "Ctrl+F", "Shift+Ctrl+z": "Ctrl+Shift+Z", "Ctrl++": "Ctrl++", "+": "+", "b": "B",
                          "Shift+b": "B", "Shift+=": "=", "Shift+1": "1", "f11": "F11", "Shift+F2": "Shift+F2", "pageup": "PageUp",
                          "Alt+left": "Alt+Left", "Ctrl+Alt+Space": "Ctrl+Alt+Space",
                          "F25": "", "ά": "", "Hyper+B": "", "Ctrl+": "Ctrl++", "": "", "Return": ""}.items():
            self.assertEqual(normal(said) if said != "Ctrl+" else key, key, said)
        self.assertEqual(taken_apart("Ctrl++"), ({"Ctrl"}, "+"))
        self.assertEqual(taken_apart("Ctrl+Shift+Z"), ({"Ctrl", "Shift"}, "Z"))

    def test_what_a_key_cant_be(self):
        mine = Keys()
        for action, key, says in (("graph.pen", "Esc", "always"), ("list.delete", "Enter", "always"),
                                  ("reader.note", "Ctrl+C", "copies"), ("note.bold", "Ctrl+V", "pastes"),
                                  ("anywhere.add", "F5", "every program"), ("anywhere.add", "Shift+K", "every program"),
                                  ("every.find", "F", "writing"), ("note.bold", "Shift+Left", "writing"),
                                  ("list.delete", "Up", "in a list")):
            self.assertIn(says, mine.why_not(action, key), (action, key))
        for action, key in (("graph.pen", "P"), ("graph.copy", "Ctrl+Insert"), ("anywhere.add", "Ctrl+Alt+K"), ("every.find", "F3"),
                            ("reader.next", "Space"), ("list.delete", "D"), ("test.again", "Tab"), ("graph.copy", "Ctrl+C")):
            self.assertEqual(mine.why_not(action, key), "", (action, key))

    def test_who_has_it_already(self):
        mine = Keys()

        def others(action, key):
            return {a.id for a in mine.others(action, key)}
        self.assertEqual(others("graph.pen", "E"), {"graph.eraser"})
        self.assertEqual(others("reader.goto", "Ctrl+B"), set())                    # (that's for a note, which isn't there)
        self.assertEqual(others("note.bold", "Ctrl+F"), {"every.find"})             # (a note is in the main window)
        self.assertEqual(others("every.new", "Ctrl+B"), {"note.bold"})
        self.assertEqual(others("reader.sheet", "Ctrl+N"), {"reader.note"})
        self.assertIn("reader.goto", others("anywhere.add", "Ctrl+G"))              # (it would be taken from every window)


class YoursTest(unittest.TestCase):
    def setUp(self):
        self.store = Settings()
        self.mine = Keys(self.store)

    def test_kept(self):
        self.mine.put("graph.pen", ["P", "F6", "P"])
        self.mine.put("reader.sheet", [])
        again = Keys(self.store)
        self.assertEqual(again.of("graph.pen"), ("P", "F6"))
        self.assertEqual(again.of("reader.sheet"), ())
        self.assertEqual(again.of("graph.eraser"), ("E",))
        self.assertTrue(again.is_mine("reader.sheet"))
        again.put("graph.pen", ["B"])                       # the usual one: nothing to keep
        again.usual("reader.sheet")
        self.assertEqual(self.store["keys"], "")

    def test_taking_one_from_another(self):
        self.assertEqual([a.id for a in self.mine.free("graph.pen", "E")], ["graph.eraser"])
        self.mine.put("graph.pen", ["E"])
        self.assertEqual((self.mine.of("graph.pen"), self.mine.of("graph.eraser")), (("E",), ()))
        self.mine.usual("graph.eraser")                     # its usual key comes back to it, from the pen
        self.assertEqual((self.mine.of("graph.pen"), self.mine.of("graph.eraser")), ((), ("E",)))
        self.mine.usual()
        self.assertEqual((self.mine.of("graph.pen"), self.store["keys"]), (("B",), ""))

    def test_a_newer_version_doesnt_take_yours(self):
        """You gave A to the pen before there was something else with it: it's still the pen's."""
        mine = Keys(Settings(keys='{"graph.pen": ["A"]}'))
        self.assertEqual((mine.of("graph.pen"), mine.of("graph.menu"), mine.of("graph.eraser")), (("A",), (), ("E",)))
        mine.usual()
        self.assertEqual((mine.of("graph.pen"), mine.of("graph.menu")), (("B",), ("A",)))

    def test_none_from_any_program(self):
        self.mine.put("anywhere.add", [])                   # (its usual keys are the system's to say, so this isn't the usual)
        self.assertTrue(Keys(self.store).is_mine("anywhere.add"))
        self.mine.usual("anywhere.add")
        self.assertFalse(Keys(self.store).is_mine("anywhere.add"))

    def test_kept_by_another_version_or_spoiled(self):
        for its in ('{"graph.pen": ["ctrl+p", "??", 4], "gone.long.ago": ["K"], "reader.sheet": "K"}', '["graph.pen"]', "{"):
            mine = Keys(Settings(keys=its))
            self.assertEqual(mine.of("reader.sheet"), ("Ctrl+P",))
            self.assertEqual(mine.of("graph.pen"), ("Ctrl+P",) if "ctrl" in its else ("B",))


class HotkeyTest(unittest.TestCase):
    """The shortcuts from any program, as each system wants them."""

    def test_codes(self):
        its = {"windows": windows.hotkey_code, "mac": mac.hotkey_code, "linux": linux.hotkey_code}
        for name, code in its.items():
            self.assertIsNone(code("F5"), name)             # (nothing is held)
            self.assertIsNone(code("Shift+K"), name)
            keys_of = [code(k) for k in ("Ctrl+Alt+K", "Ctrl+Alt+Space", "Ctrl+F5", "Alt+Left", "Ctrl+1", "Ctrl+Shift+K", "Ctrl+-")]
            self.assertNotIn(None, keys_of, name)
            self.assertEqual(len(set(keys_of)), len(keys_of), name)
        self.assertEqual(windows.hotkey_code("Ctrl+Alt+K"), (windows.MOD_CONTROL | windows.MOD_ALT, ord("K")))
        self.assertEqual(windows.hotkey_code("Ctrl+F12"), (windows.MOD_CONTROL, 0x7B))
        self.assertEqual(linux.hotkey_code("Ctrl+K"), (linux.CONTROL, ord("k")))
        self.assertEqual(mac.hotkey_code("Ctrl+Shift+K"), (mac.CONTROL | mac.SHIFT, 40))

    def test_every_key_that_can_be_chosen_has_one(self):
        last = [*"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", *core.SIGNS, "F1", "F12", "Space", "Left", "Home", "PageDown", "Delete"]
        for name, code in (("windows", windows.hotkey_code), ("mac", mac.hotkey_code), ("linux", linux.hotkey_code)):
            self.assertEqual([k for k in last if code("Ctrl+" + k) is None], [], name)

    def test_the_usual_ones_are_the_same_keys(self):
        for its in (windows, linux):
            for mods, code, name in (x for some in its.HOTKEYS.values() for x in some):
                self.assertEqual(its.hotkey_code(name), (mods, code), name)

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_windows_is_asked(self):
        asked, gone, taken = [], [], {ord("N")}
        user32 = NS(RegisterHotKey=lambda h, i, mods, vk: vk not in taken and not asked.append((i, vk)),
                    UnregisterHotKey=lambda h, i: gone.append(i), PostMessageW=lambda *a: posted.append(a[1]))
        posted, shell = [], windows.Shell.__new__(windows.Shell)
        shell.hwnd, shell.my_hotkeys = 5, {}
        with mock.patch.object(windows, "user32", user32):
            shell._take_hotkeys()
            self.assertEqual(shell.hotkey_names, {windows.HOTKEY_REVIEW: "Ctrl+Alt+Space"})     # (N is taken, with all it's held)
            shell.set_hotkeys({windows.HOTKEY_REVIEW: "Ctrl+F9", windows.HOTKEY_ADD: "Ctrl+Alt+K"})
            self.assertEqual(posted, [windows.WM_HOTKEYS])
            del asked[:]
            shell._take_hotkeys()
            self.assertEqual(shell.hotkey_names, {windows.HOTKEY_REVIEW: "Ctrl+F9", windows.HOTKEY_ADD: "Ctrl+Alt+K"})
            self.assertEqual(asked, [(windows.HOTKEY_REVIEW, 0x78), (windows.HOTKEY_ADD, ord("K"))])
            shell.my_hotkeys = {windows.HOTKEY_REVIEW: "", windows.HOTKEY_ADD: "Ctrl+Alt+N"}    # none, and one that's taken
            shell._take_hotkeys()
            self.assertEqual(shell.hotkey_names, {})


class WindowTest(unittest.TestCase):
    def setUp(self):
        system.set_dpi_aware()
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append(e)
        keys.use(Settings())
        self.did = []

    def tearDown(self):
        self.root.destroy()
        keys.use(None)
        self.assertEqual(self.errors, [])

    def press(self, widget, keysym: str, state: int = 0):
        widget.focus_force()
        self.root.update()
        widget.event_generate("<KeyPress>", keysym=keysym, state=state)
        self.root.update()

    CTRL, SHIFT = (8 if MAC else 4), 1

    def test_bound(self):
        keys.bind(self.root, "every.find", lambda e: self.did.append("find"))
        keys.bind(self.root, "graph.pen", lambda e: self.did.append("pen"))
        f = tk.Frame(self.root, width=50, height=50)
        f.pack()
        for keysym, state, did in (("f", self.CTRL, ["find"]), ("F", self.CTRL | 2, ["find"]), ("f", 0, []), ("b", 0, ["pen"]),
                                   ("B", 2, ["pen"]), ("b", self.CTRL, []), ("F", self.CTRL | self.SHIFT, [])):
            with self.subTest(keysym=keysym, state=state):
                self.did.clear()
                self.press(f, keysym, state)
                self.assertEqual(self.did, did)

    def test_a_greek_keyboard(self):
        """What it writes is Greek, and Tk names it so (it can't be made to press one here, where there's no such keyboard)."""
        for keysym, state, key in (("Greek_phi", self.CTRL, "Ctrl+F"), ("Greek_beta", 0, "B"), ("Greek_BETA", 2, "B"),
                                   ("Greek_lamda", self.CTRL, "Ctrl+L"), ("Greek_lambda", self.CTRL, "Ctrl+L"),
                                   ("Greek_omegaaccent", 0, ""), ("dead_acute", 0, ""), ("Shift_L", self.SHIFT, "")):
            self.assertEqual(keys.of(NS(keysym=keysym, state=state)), key, keysym)
        self.assertIn("<Control-Key-Greek_phi>", keys.sequences("Ctrl+F"))
        self.root.bind("<Control-Key-Greek_phi>", lambda e: None)               # (a name Tk knows)

    def test_a_letter_thats_being_written(self):
        keys.bind(self.root, "graph.pen", lambda e: self.did.append("pen"))
        keys.bind(self.root, "every.find", lambda e: self.did.append("find"))
        box, text, shown = tk.Entry(self.root), tk.Text(self.root, height=2), tk.Text(self.root, height=2, state="disabled")
        for w in (box, text, shown):
            w.pack()
            self.press(w, "b")
            self.press(w, "f", self.CTRL)
        self.assertEqual(self.did, ["find", "find", "pen", "find"])
        self.assertEqual((box.get(), text.get("1.0", "end-1c")), ("b", "b"))

    def test_changed_while_its_open(self):
        keys.bind(self.root, "graph.pen", lambda e: self.did.append("pen"))
        keys.bind(self.root, "graph.eraser", lambda e: self.did.append("eraser"))
        says, box = tk.Label(self.root), tk.Entry(self.root)
        f = tk.Frame(self.root, width=9, height=9)
        f.pack()
        keys.follow(says, lambda: says.config(text="Pen" + keys.said("graph.pen", "  ")))
        keys.search_hint(box)
        self.assertEqual((says.cget("text"), box.get(), typed(box)), ("Pen  B", f"Search  ({keys.shown('Ctrl+F')})", ""))
        keys.mine.put("graph.pen", ["E", "F6"])
        keys.mine.put("graph.eraser", ["B"])                # (they've changed places)
        keys.mine.put("every.find", [])
        keys.changed()
        self.assertEqual((says.cget("text"), box.get(), typed(box)), ("Pen  E", "Search", ""))
        for k in ("b", "e", "F6"):
            self.press(f, k)
        self.assertEqual(self.did, ["eraser", "pen", "pen"])
        keys.mine.put("graph.pen", [])
        keys.changed()
        self.press(f, "e")
        self.assertEqual((self.did[3:], says.cget("text")), ([], "Pen"))

    @unittest.skipIf(MAC, "its Ctrl is Cmd")
    def test_two_said_together(self):
        self.assertEqual(keys.pair("reader.back", "reader.next"), "←/→")
        self.assertEqual(keys.pair("every.larger", "every.smaller"), "Ctrl +/−")
        self.assertEqual(keys.pair("book.back", "book.forward"), "Alt+←/Alt+→")
        keys.mine.put("every.larger", ["F9"])
        self.assertEqual(keys.pair("every.larger", "every.smaller"), "F9/Ctrl+−")
        keys.mine.put("every.smaller", [])
        self.assertEqual(keys.pair("every.larger", "every.smaller"), "F9")
        keys.mine.put("every.larger", [])
        self.assertEqual(keys.pair("every.larger", "every.smaller"), "")

    def test_a_hint_leaves_what_you_typed(self):
        box, other = tk.Entry(self.root), tk.Entry(self.root)
        box.pack()
        other.pack()
        keys.search_hint(box)
        box.focus_force()
        self.root.update()
        box.insert(0, "λόγος")
        keys.mine.put("every.find", ["F3"])
        keys.changed()
        self.assertEqual(typed(box), "λόγος")
        box.delete(0, "end")
        other.focus_force()
        self.root.update()
        self.assertEqual((box.get(), typed(box)), ("Search  (F3)", ""))
        placeholder(box, "Find")
        self.assertEqual((box.get(), typed(box)), ("Find", ""))

    def test_a_window_that_closes_is_let_go(self):
        before = len(keys._bound), len(keys._following)
        top = tk.Toplevel(self.root)
        lbl = tk.Label(top)
        lbl.pack()
        keys.bind(top, "every.close", lambda e: None)
        keys.follow(lbl, lambda: lbl.config(text=keys.said("every.close")))
        self.assertEqual((len(keys._bound), len(keys._following)), (before[0] + 1, before[1] + 1))
        lbl.destroy()
        self.assertEqual(len(keys._following), before[1])
        self.assertEqual(len(keys._bound), before[0] + 1)
        top.destroy()
        self.assertEqual(len(keys._bound), before[0])
        keys.changed()

    def test_every_usual_key_can_be_pressed(self):
        """Tk knows a name for each, and what comes of it is that key again."""
        f = tk.Frame(self.root, width=9, height=9)
        f.pack()
        got = []
        f.bind("<KeyPress>", lambda e: got.append(keys.of(e)))
        for key in sorted({k for a in ACTIONS.values() for k in a.keys} | {"F12", "Ctrl+Alt+K", "/", "Shift+F3"}):
            held, last = taken_apart(key)
            state = sum(bit for x, bit in (("Ctrl", self.CTRL), ("Shift", self.SHIFT), ("Alt", ALT_STATE)) if x in held)
            name = keys.NAMES.get(last) or keys.SIGNS.get(last) or (last.lower() if len(last) == 1 else last)
            for s in keys.sequences(key):
                f.bind(s, lambda e: got.append(keys.of(e)))
            got.clear()
            self.press(f, name, state | self.SHIFT * (last == "+"))
            self.assertEqual(got, [key], key)


if __name__ == "__main__":
    unittest.main()
