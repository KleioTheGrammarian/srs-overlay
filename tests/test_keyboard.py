"""The app without a mouse: every button can be reached with Tab and pressed with Space or Enter, and shows when it has the
keyboard, without taking more room than it did; the menus of a right-click open from the keyboard; Ctrl+F goes to the search box
of the page that's showing; and a card that's higher than the screen scrolls, with the ratings in sight.

Run with:  python -m unittest tests.test_keyboard -v

Small windows open while it runs, nearly see-through."""
import tempfile
import tkinter as tk
import traceback
import unittest
from tkinter import ttk
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core.store import Store
from scriptorium.texts.quotes import Quotes
from scriptorium.ui import dialogs, icons, library_page, manager, overlay, platform
from scriptorium.ui.theme import ACCENT_HI, BG, PRESS_KEYS, RING, SURFACE, SURFACE_HI, TEXT, Chip, Clickable, FlatButton, by_key
from tests import test_cards_page, test_places_window
from tests.test_cutouts_window import type_in


def stops(root: tk.Misc, first: tk.Misc | None = None) -> list[tk.Misc]:
    """Where Tab goes in a window, in order."""
    out, w = [], first or root
    while (w := w.tk_focusNext()) is not None and w not in out:
        out.append(w)
    return out


class Window(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.configure(bg=BG)
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("500x400")
        self.errors, self.did = [], []
        self.root.report_callback_exception = lambda *e: self.errors.append("".join(traceback.format_exception(*e)))

    def tearDown(self):
        for w in self.root.winfo_children():
            if isinstance(w, tk.Toplevel):
                w.destroy()             # (first, and the keyboard back at the root: on Linux, Tk goes on looking for it there)
        self.root.focus_force()
        self.root.update()
        for job in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.tk.call("after", "cancel", job)
        self.root.destroy()
        self.assertFalse(self.errors, "\n".join(self.errors))


class ButtonsTest(Window):
    """The three kinds of button, and what else is clicked."""

    def make(self) -> dict:
        r, do = self.root, self.did.append
        its = {"button": FlatButton(r, "Do it", lambda: do("button")),
               "primary": FlatButton(r, "Go", lambda: do("primary"), kind="primary"),
               "chip": Chip(r, "Choose", lambda: do("chip"), BG), "icon": icons.IconButton(r, "add", "Add", lambda: do("icon"))}
        link = its["link"] = Clickable(r, text="A link", bg=BG)
        link.bind("<ButtonRelease-1>", lambda e: do("link"))
        dot = its["dot"] = tk.Canvas(r, width=23, height=25, bg=BG, highlightthickness=0)
        dot.bind("<ButtonRelease-1>", lambda e: do("dot"))
        by_key(dot)
        for w in its.values():
            w.pack()
        r.update()
        return its

    def test_tab_comes_to_each_and_the_keys_press_it(self):
        its = self.make()
        self.assertEqual(stops(self.root), list(its.values()))
        for key in PRESS_KEYS[:2]:          # (Windows calls the keypad's Enter the same as the other)
            self.did.clear()
            for w in its.values():
                w.focus_force()
                self.root.update()
                w.event_generate(key)
            self.assertEqual(self.did, list(its), key)

    def test_a_press_goes_no_further(self):
        """A window's own Enter doesn't come after a button's."""
        self.root.bind("<Return>", lambda e: self.did.append("the window's"))
        b = self.make()["button"]
        b.focus_force()
        self.root.update()
        b.event_generate("<Return>")
        self.assertEqual(self.did, ["button"])

    def test_the_line_shows_only_with_the_keyboard(self):
        its = self.make()
        for name, w in its.items():
            self.assertEqual((int(str(w.cget("highlightthickness"))), str(w.cget("highlightbackground"))),
                             (RING, str(w.cget("bg"))), name)
        self.assertEqual([str(its[x].cget("highlightcolor")) for x in ("button", "primary")], [ACCENT_HI, TEXT])
        its["chip"].set(True)
        its["button"].config(bg=SURFACE)
        self.assertEqual([str(its[x].cget("highlightbackground")) for x in ("chip", "button")], [SURFACE_HI, SURFACE])

    def test_they_take_no_more_room(self):
        its = self.make()
        plain = tk.Label(self.root, text="Do it", font=its["button"].cget("font"), padx=14, pady=6)
        border = int(str(plain.cget("bd")))
        self.assertEqual((its["button"].winfo_reqwidth(), its["button"].winfo_reqheight()),
                         (plain.winfo_reqwidth(), plain.winfo_reqheight()), f"a label's border is {border}")
        self.assertEqual((its["dot"].winfo_reqwidth(), its["dot"].winfo_reqheight()), (23, 25))
        tight = FlatButton(self.root, "x", lambda: None, padx=0, pady=0)
        was = tk.Label(self.root, text="x", font=tight.cget("font"), pady=0)
        self.assertLessEqual(tight.winfo_reqheight(), was.winfo_reqheight() + 2)

    def test_one_with_nothing_to_do_is_passed_over(self):
        its = self.make()
        its["icon"].enable(False)
        its["link"].config(cursor="")
        self.assertEqual(stops(self.root), [its[x] for x in ("button", "primary", "chip", "dot")])
        its["icon"].enable(True)
        its["link"].config(cursor="hand2")
        self.assertEqual(stops(self.root), list(its.values()))

    def test_clicking_doesnt_take_the_keyboard(self):
        box = tk.Entry(self.root)
        box.pack()
        its = self.make()
        box.focus_force()
        self.root.update()
        its["button"].event_generate("<ButtonPress-1>", x=5, y=5)
        its["button"].event_generate("<ButtonRelease-1>", x=5, y=5)
        self.root.update()
        self.assertEqual((self.did, self.root.focus_get()), (["button"], box), "you go on typing where you were")


class MenuKeysTest(Window):
    @unittest.skipIf(platform.MAC, "a Mac has no key for it")
    def test_the_menu_of_the_chosen_row(self):
        t = ttk.Treeview(self.root, show="tree")
        t.pack()
        for i in range(30):
            t.insert("", "end", iid=str(i), text=f"row {i}")
        platform.bind_right_click(t, lambda e: self.did.append((t.identify_row(e.y), e.x_root - t.winfo_rootx() == e.x)))
        self.root.update()
        t.selection_set("25")
        t.focus_force()
        self.root.update()
        for key in platform.MENU_KEYS:
            t.event_generate(key)
        self.assertEqual(self.did, [("25", True)] * len(platform.MENU_KEYS), "even when it had to be scrolled to")


class OrderTest(test_cards_page.Base):
    """Which way Tab goes where cards are written."""

    def test_from_one_side_to_the_other(self):
        d = dialogs.CardDialog(self.app)
        self.root.update()
        its = stops(d.top)
        self.assertEqual(its[:3], [d.deck, d.front, d.back])
        self.assertEqual({w.cget("text") for w in its[3:]}, {"Add an image…", "Cancel", "Save and add another", "Save"})
        d.close()


class FindTest(unittest.TestCase):
    """Ctrl+F."""

    def test_each_page(self):
        went = []
        pages = {name: NS(focus_search=lambda name=name: went.append(name), showing="view") for name in (
            "practice", "cards", "library", "notes", "dicts", "grammars", "stats", "settings")}
        its = NS(pages=pages, page="")
        for its.page in pages:
            manager.Manager._find(its)
        self.assertEqual(went, ["cards", "library", "notes", "dicts", "grammars"])
        went.clear()
        pages["dicts"].showing = pages["grammars"].showing = "shelf"
        for its.page in ("dicts", "grammars"):
            manager.Manager._find(its)
        self.assertEqual(went, [], "it doesn't leave the page")


ILIAD, APOLOGY, WAR = "urn:cts:greekLit:tlg0012.tlg001", "urn:cts:greekLit:tlg0059.tlg002", "urn:cts:latinLit:phi0448.phi001"
TEXTS = {ILIAD: ("Homer", "Iliad", [("1", "l", "μῆνιν")]), APOLOGY: ("Plato", "Apology", [("17a", "p", "ὅτι")]),
         WAR: ("Caesar", "Gallic War", [("1.1", "p", "Gallia")])}


class LibraryFindTest(Window):
    """The box over the Library's list of texts."""

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root.geometry("1100x700")
        self.app = test_places_window.App(self.root, tmp.name, TEXTS)
        self.app.library.q("UPDATE works SET author_grc = 'Ὅμηρος', title_grc = 'Ἰλιάς' WHERE urn = ?", (ILIAD,))
        self.app.quotes, self.app.setup, self.app.import_job = Quotes(self.app.store), None, None
        self.app.manager = None
        self.addCleanup(self.app.close)
        mgr = NS(app=self.app, s=1.0, top=self.root, page="library", pages={}, show_page=lambda *a, **k: None)
        self.page = library_page.LibraryPage(mgr, self.root)
        self.page.frame.pack(fill="both", expand=True)
        self.page.show_tab("texts")
        self.root.update()

    def listed(self) -> set:
        return {i for i in self.page.list.visible() if not i.startswith("cat:")}

    def test_finding(self):
        for text, found in (("homer", {ILIAD}), ("ομηρ ιλιας", {ILIAD}), ("OMHROS", set()), ("a", {ILIAD, APOLOGY, WAR}),
                            ("plato apol", {APOLOGY}), ("plato war", set()), ("", {ILIAD, APOLOGY, WAR})):
            self.page.find(text)
            self.assertEqual(self.listed(), found, text)
        self.page.find("gallic")
        self.root.update()
        self.assertEqual(self.page.sub.cget("text"), "1 of 3 texts")

    def test_it_stays_while_the_list_is_filled_again(self):
        type_in(self.page.find_box, "plato")
        self.page._narrow()
        self.page.refresh()
        self.root.update()
        self.assertEqual(self.listed(), {APOLOGY})
        self.page.find_box.focus_force()
        self.root.update()
        self.page.find_box.event_generate("<Escape>")
        self.root.update()
        self.assertEqual(len(self.listed()), 3)

    def test_a_category_with_nothing_of_it_is_left_out(self):
        lib = self.app.library
        greek, latin = lib.add_category("Greek"), lib.add_category("Latin")
        lib.set_category([ILIAD, APOLOGY], greek)
        lib.set_category([WAR], latin)
        self.page.refresh()
        self.page.find("homer")
        self.assertEqual(list(self.page.list.tree.get_children()), [f"cat:{greek}"])

    def test_ctrl_f(self):
        self.root.focus_force()
        self.page.focus_search()
        self.root.update()
        self.assertEqual(self.root.focus_get(), self.page.find_box)


class LongCardTest(Window):
    """The pop-up, on a screen 700 pixels high."""

    def setUp(self):
        super().setUp()
        self.store = Store(":memory:")
        self.addCleanup(self.store.db.close)
        nothing = ("handle", "make_overlay_window", "rounded_corners", "hide", "show_no_activate", "set_no_activate",
                   "activate")
        fake = NS(work_area_of_main_monitor=lambda: (0, 0, 1200, 700), work_area_in_use=lambda: (1200, 0, 2400, 700),
                  foreground=lambda: 0, CLICK_TAKES_KEYBOARD=False, HOTKEY_REVIEW=1, **{n: lambda *a: 0 for n in nothing})
        p = mock.patch.object(overlay, "system", fake)
        p.start()
        self.addCleanup(p.stop)
        app = NS(root=self.root, scale=1.0, store=self.store, last_answer=lambda: None, check_typed=lambda *a: None,
                 cutouts=NS(by_id=lambda i: None), record=lambda *a: None, gap_for=lambda c: (None, ""), hotkey=lambda i: "")
        self.ov = overlay.Overlay(app)
        self.ov.win.attributes("-alpha", 0.02)

    def show(self, front: str, back: str):
        self.ov.present([self.store.get(self.store.add(front, back))])
        self.root.update()

    def on_screen(self, w: tk.Misc) -> bool:
        top = w.winfo_rooty()
        return self.ov.win.winfo_rooty() <= top and top + w.winfo_height() <= 700

    def test_a_short_one_is_as_high_as_it_needs(self):
        self.show("λόγος", "word")
        self.ov.reveal()
        self.root.update()
        self.assertFalse(self.ov._scrolls or self.ov.bar.winfo_manager())
        self.assertEqual(self.ov.view.winfo_height(), self.ov.mid.winfo_reqheight())
        self.assertLess(self.ov.win.winfo_height(), 400)

    def test_a_long_answer(self):
        self.show("λέγω", "\n".join(f"line {i}" for i in range(80)))
        self.assertTrue(self.on_screen(self.ov.reveal_btn))
        self.ov.reveal()
        self.root.update()
        self.assertTrue(self.on_screen(self.ov.rating) and self.ov.bar.winfo_manager())
        self.assertEqual(self.ov.view.yview()[0], 0, "the question is in sight, and so is where the answer starts")
        for key, down in (("Down", True), ("Next", True), ("Prior", False), ("Up", False)):
            was = self.ov.view.yview()[0]
            self.ov._on_key(NS(keysym=key, state=0, char="", keycode=0))
            (self.assertGreater if down else self.assertLess)(self.ov.view.yview()[0], was, key)
        self.ov.scroll(1e6)
        self.assertEqual(self.ov.view.yview()[1], 1)

    def test_a_long_question(self):
        self.show("\n".join(f"line {i}" for i in range(80)), "the answer")
        self.assertTrue(self.on_screen(self.ov.reveal_btn))
        self.ov.reveal()
        self.root.update()
        self.assertTrue(self.on_screen(self.ov.rating))
        bottom = self.ov.view.winfo_rooty() + self.ov.view.winfo_height()
        self.assertTrue(self.ov.view.winfo_rooty() <= self.ov.back_side.frame.winfo_rooty() < bottom, "on to the answer")

    def test_the_next_card_starts_at_the_top(self):
        self.show("λέγω", "\n".join(f"line {i}" for i in range(80)))
        self.ov.reveal()
        self.ov.scroll(500)
        self.show("λόγος", "word")
        self.assertEqual((self.ov._scrolls, self.ov.view.yview()[0]), (False, 0))

    def test_which_screen(self):
        self.show("λόγος", "word")
        self.assertEqual(self.ov.area, (0, 0, 1200, 700))
        self.store.set_setting("popup_screen", "used")
        self.show("λόγος", "word")
        self.assertEqual(self.ov.area, (1200, 0, 2400, 700))


if __name__ == "__main__":
    unittest.main()
