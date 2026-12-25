"""Windows at their smallest, at the usual size and with everything larger: every button can still be got at, and what
there isn't room to say is said shorter instead of being cut off.

Run with:  python -m unittest tests.test_small_windows -v
"""
import dataclasses
import os
import sys
import tempfile
import time
import tkinter as tk
import unittest
from tkinter import ttk
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.core import look, pack
from scriptorium.importing import other_edition
from scriptorium.texts.cutouts import Cutouts
from scriptorium.texts.my_translations import MyTranslations
from scriptorium.texts.quotes import Quote, Quotes
from scriptorium.texts.reading_sets import MySets, ReadingSet, SetText
from scriptorium.texts.sentences import Sentences
from scriptorium.ui import (compare_window, dialogs, manager, pack_windows, reader, reading_panel, reading_set_dialog,
                            stuck_card)
from scriptorium.ui.scripting_pane import EMPTY
from scriptorium.ui.scroller import Scroller
from scriptorium.ui.theme import Chip, FitLabel, FlatButton, apply_ttk_style, shortened, ui_font
from tests.test_cutouts import VENETUS, png
from tests.test_reader_colors import App, ILIAD

SCALES = (1.0, 1.5)


def inside(w: tk.Widget) -> bool:
    """Whether all of a widget can be seen: it's as large as it wants to be, and nothing it's in cuts it off."""
    if not w.winfo_ismapped() or w.winfo_width() < w.winfo_reqwidth() or w.winfo_height() < w.winfo_reqheight():
        return False
    x, y = w.winfo_rootx(), w.winfo_rooty()
    box = w
    while box.winfo_toplevel() is not box:
        box = box.master
        if (x < box.winfo_rootx() or y < box.winfo_rooty() or x + w.winfo_width() > box.winfo_rootx() + box.winfo_width()
                or y + w.winfo_height() > box.winfo_rooty() + box.winfo_height()):
            return False
    return True


def too_wide(top: tk.Widget, right: int) -> list[str]:
    """What's said in part of a window that goes on past this edge, or is squeezed."""
    found = []
    for w in top.winfo_children():
        if w.winfo_viewable() and isinstance(w, tk.Label) and (
                w.winfo_rootx() + w.winfo_width() > right or w.winfo_width() < w.winfo_reqwidth()):
            found.append(str(w.cget("text")))
        found += too_wide(w, right)
    return found


def cut_off(top: tk.Widget) -> list[str]:
    """The buttons and tick boxes in part of a window that are cut off or squeezed out, by what they say."""
    found = []
    for w in top.winfo_children():
        if isinstance(w, Scroller) and w.winfo_viewable():          # (it scrolls up and down, not sideways)
            found += too_wide(w.body, w.view.winfo_rootx() + w.view.winfo_width())
            continue
        if isinstance(w, tk.Canvas) or not w.winfo_manager():       # (what's in a canvas can be scrolled to)
            continue
        if isinstance(w, (FlatButton, Chip, ttk.Checkbutton)):
            if w.master.winfo_viewable() and not inside(w):
                found.append(str(w.cget("text")))
        elif w.winfo_viewable():
            found += cut_off(w)
    return found


class SmallWindowsTest(unittest.TestCase):
    def open(self, scale: float):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        was = self.root.tk.call("tk", "scaling")            # (one for the whole process: later tests want it as it was)
        self.addCleanup(self.root.tk.call, "tk", "scaling", was)
        self.root.tk.call("tk", "scaling", 96 / 72 * scale)
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append(e)
        faint = lambda top: top.attributes("-alpha", 0.02)                                                # noqa: E731
        for module in (manager, reader, compare_window, reading_panel):
            for name, instead in (("style_window", faint), ("bring_forward", lambda *a, **k: None)):
                if hasattr(module, name):
                    p = mock.patch.object(module, name, instead)
                    p.start()
                    self.addCleanup(p.stop)
        a = self.app = App(self.root, tmp.name)
        self.addCleanup(a.close)
        a.scale = scale
        its = Sentences(tmp.name, a.library.path)
        its.bring_up_to_date = lambda stamp=None: None              # (a list is given it: see sentence())
        vars(a).update(sentences=its, my_translations=MyTranslations(a.store), quotes=Quotes(a.store), newer=None,
                       update_said="", bindings={}, hotkeys_failed=[],
                       last_answer=lambda: None, undo_answer=lambda: None, is_paused=lambda: False,
                       hotkey=lambda key: "", shell=mock.Mock(has_icon=True), log_text=lambda text: None)
        apply_ttk_style(self.root, scale)
        for i in range(30):
            a.store.add(f"λόγος {i}", f"a word that takes a good many words to explain, number {i}", "Greek::Chapter 1")

    def smallest(self, top: tk.Toplevel, width: int, height: int):
        top.maxsize(5000, 5000)                     # (a build machine's screen can be smaller than this)
        w, h = int(width * self.app.scale), int(height * self.app.scale)
        top.minsize(w, h)
        top.geometry(f"{w}x{h}+0+0")
        self.settle()

    def settle(self, sec: float = 0.4):
        end = time.time() + sec
        while time.time() < end:
            self.root.update()
            time.sleep(0.01)

    def test_the_main_window(self):
        for scale in SCALES:
            with self.subTest(scale=scale):
                self.open(scale)
                m = self.app.manager = manager.Manager(self.app)
                self.smallest(m.top, look.LEAST_WIDTH, look.LEAST_HEIGHT)
                self.app.reading.add(ILIAD, "Iliad", "1.1 – 1.52", 754, 333)
                self.app.store.db.execute("INSERT INTO reviews (card_id, ts, rating, interval, ease, prev_state) VALUES "
                                          "(1, ?, 7, 1, 0, 'new'), (2, ?, 1, 0, 0, 'review')", (time.time(), time.time()))
                for page, tabs in (("cards", ""), ("practice", ("first_weeks", "sentences", "letters", "scansion", "typing",
                                                                                 "production")),
                                   ("stats", ("cards", "reading", "week")), ("grammars", ""),
                                   ("library", ("texts", "recommended", "quotes", "notes", "cutouts", "search")),
                                   ("dicts", ""), ("notes", ("read", "edit", "graph", "scripts empty", "scripts"))):
                    m.show_page(page)
                    if page == "notes":
                        m.pages["notes"].open_tutorial()
                    for tab in tabs or ("",):
                        if page == "notes":
                            if tab == "graph":
                                m.pages["notes"].show_tab(tab)
                                m.pages["notes"].graph.pen.turn("pen")
                                adder = m.pages["notes"].graph.adder
                                adder.ask("passage")
                                self.settle()
                                self.assertEqual(cut_off(adder.menu.f), [], "the search for what to put on a graph")
                                adder.close()
                            elif tab == "scripts empty":
                                m.pages["notes"].show_tab("scripts")
                            elif tab == "scripts":
                                m.pages["notes"].scripts.new("A node with quite a long name", EMPTY)
                            else:
                                m.pages["notes"].note.set_mode(tab)
                            if tab == "read":
                                m.pages["notes"].say("“0 Start here” is in the trash.", ("Undo", lambda: None))
                        elif tab:
                            m.pages[page].show_tab(tab)
                        if page == "cards":
                            tree = m.pages["cards"].tree
                            tree.selection_set(tree.get_children()[0])
                        if tab == "texts":
                            m.pages["library"].details.show(ILIAD)
                        end = time.time() + 20
                        while tab == "recommended" and m.pages["library"].recommended._looking and time.time() < end:
                            self.settle(0.05)
                        self.settle()
                        self.assertEqual(cut_off(m.top), [], f"{page} {tab}")
                        if page == "stats" and tab != "cards":
                            its = m.pages["stats"].tabs[tab]
                            tree = its.tree if tab == "reading" else its.slipped.tree
                            tree.selection_set(tree.get_children()[0])
                            self.settle()
                            self.assertEqual(cut_off(m.top), [], f"{tab}, a line chosen")
                            self.assertGreater(tree.winfo_height(), 55 * scale, "some of it can be seen")
                        if tab == "sentences":
                            self.sentence(m)
                        if tab == "production":
                            self.exercise(m)
                cards = m.pages["cards"]
                shown = cards.tree["displaycolumns"]
                self.assertEqual(shown[:2], ("front", "back"))
                self.assertGreater(min(cards.tree.column(c, "width") for c in shown[:2]), 110 * scale, "both can be read")
                self.smallest(m.top, 1700, look.LEAST_HEIGHT)
                m.show_page("cards")
                self.settle()
                self.assertEqual(len(cards.tree["displaycolumns"]), 8, "all of them, where there's room")
                self.assertEqual(self.errors, [])
                m.pages["practice"].close()
                m.pages["notes"].close()

    def sentence(self, m):
        """The Sentences tab with a long sentence: with a word open, compared, and with the list of yours."""
        page = m.pages["practice"].page("sentences")
        text = " ".join(["Πηληϊάδεω"] * 28) + "."
        words = [(k * 10, k * 10 + 9, "Πηλεΐδης") for k in range(28)]
        work = {"author": "Homer", "title": "Iliad", "author_grc": "", "title_grc": ""}
        page._show(Quote(-1, "urn:cts:greekLit:tlg9999.tlg999", work, "1.1", False, text, words, (0, 0), (0, len(text)),
                         text[:20], 0.0))
        for what, do in (("a word", lambda: page.sentence.open_word(0)), ("compared", page.compare),
                         ("no word", page.sentence.close_word), ("yours", page.toggle_mine)):
            do()
            self.settle()
            self.assertEqual(cut_off(m.top), [], f"sentences: {what}")
            if what == "no word":
                self.assertTrue(page.answers.frame.winfo_viewable())
                self.assertGreater(page.answers.frame.winfo_height(), 100 * self.app.scale, "it can be read")
        page.toggle_mine()

    def exercise(self, m):
        """The Writing tab's exercises: one to do, and with your answer beside the model one."""
        page = m.pages["practice"].page("production")
        page.set_mode("exercises")
        self.settle()
        self.assertEqual(cut_off(m.top), [], "an exercise")
        page.show_answer()
        self.settle()
        self.assertEqual(cut_off(m.top), [], "its answer")

    def test_two_editions(self):
        for scale in SCALES:
            with self.subTest(scale=scale):
                self.open(scale)
                self.app.store.set_setting("compare_window", "")
                with mock.patch.object(other_edition, "fetch", side_effect=OSError("no internet")):
                    w = compare_window.CompareWindow.show(self.app, ILIAD)
                    lines = [p[3] for p in self.app.library.passages(ILIAD)]
                    w.pasted("Somebody's edition of the poem, with a long name", "\n".join(["ἄλλος"] + lines))
                    end = time.time() + 20
                    while w.its is None and time.time() < end:
                        self.settle(0.05)
                    w.top.geometry("%dx%d" % w.top.minsize())
                    for view in compare_window.VIEWS:
                        w.set_view(view)
                        self.settle()
                        self.assertEqual(cut_off(w.top), [], view)
                    d = compare_window.PasteDialog(w)
                    d.top.geometry("%dx%d" % d.top.minsize())
                    self.settle()
                    self.assertEqual(cut_off(d.top), [])
                    w.close()
                self.assertEqual(self.errors, [])

    def test_a_cutout_beside_the_text(self):
        for scale in SCALES:
            with self.subTest(scale=scale):
                self.open(scale)
                cutouts = self.app.cutouts = Cutouts(self.app.store)
                line = self.app.library.passages(ILIAD)[0][3][:60]
                c = cutouts.add(png(300, 60), self.app.library.work(ILIAD), VENETUS, ("https://x/12r", "12r"), (0, 0, 9, 9),
                                "1.1", f"ξ{line} ξξξ")
                w = reading_panel.CutoutReading.show(self.app, c, lambda: None)
                w.panel.compare()
                self.assertTrue(w.panel.result.winfo_manager(), w.panel.said.cget("text"))
                w.top.geometry("%dx%d" % w.top.minsize())
                self.settle()
                self.assertEqual(cut_off(w.top), [])
                self.assertGreater(w.panel.text.winfo_height(), 60 * scale, "it can be read")
                self.assertGreater(w.pic.winfo_height(), 60 * scale)
                w.close()
                self.assertEqual(self.errors, [])

    def test_class_packs_and_reading_sets(self):
        for scale in SCALES:
            with self.subTest(scale=scale):
                self.open(scale)
                a = self.app
                self.root.attributes("-alpha", 0.02)
                self.root.deiconify()                       # (a window that belongs to a hidden one is hidden too)
                mine = MySets(a.store).save(ReadingSet("", "grc", "A set with a name that takes up a good deal of room", "", (
                    SetText(ILIAD, "", "a reason that is long enough"),) * 6))
                a.cutouts, a.cutouts_changed = Cutouts(a.store), lambda: None
                faint = lambda top: top.attributes("-alpha", 0.02)                                        # noqa: E731
                with mock.patch.multiple(pack_windows, style_window=faint, bring_forward=lambda *w: None), \
                        mock.patch.multiple(reading_set_dialog, style_window=faint, bring_forward=lambda *w: None):
                    w = pack_windows.MakePack(a, self.root)
                    w.fields["name"].insert(0, "Greek 101")
                    w.tree._toggle("deck:Greek::Chapter 1")
                    w.tree._toggle(f"set:{mine.id}")
                    w.top.geometry("%dx%d" % w.top.minsize())
                    self.settle()
                    self.assertEqual(cut_off(w.top), [])
                    self.assertTrue(inside(w.said))
                    self.assertGreater(w.tree.winfo_height(), 90 * scale, "some of it can be seen")
                    its = pack.gather(a.store, a.library, w.chosen())
                    w.close()
                    its.cards = [dataclasses.replace(c, front=c.front + "!") for c in its.cards]
                    w = pack_windows.OpenPack(a, self.root, its, "greek.scriptorium", lambda urns: None)
                    self.settle()
                    self.assertTrue(w.top.winfo_viewable())
                    self.assertEqual(cut_off(w.top), [])
                    w.add()
                    self.settle()
                    self.assertEqual(cut_off(w.top), [], "once it's added")
                    self.assertTrue(inside(w.said), w.said.cget("text"))
                    w.top.destroy()
                    w = reading_set_dialog.ReadingSetDialog(a, self.root, "grc", lambda: None, mine)
                    w.top.geometry("%dx%d" % w.top.minsize())
                    self.settle()
                    self.assertEqual(cut_off(w.top), [])
                    w.top.destroy()
                self.assertEqual(self.errors, [])

    def test_a_card_that_wont_stick(self):
        for scale in SCALES:
            with self.subTest(scale=scale):
                self.open(scale)
                self.app.vocab.refresh()
                with mock.patch.object(stuck_card, "style_window", lambda top: top.attributes("-alpha", 0.02)), \
                        mock.patch.object(stuck_card, "bring_forward", lambda top: None):
                    win = stuck_card.StuckCard.show(self.app, 1)
                self.smallest(win.top, 400, 360)
                self.assertEqual(cut_off(win.top), [])
                self.assertTrue(win.bar.winfo_ismapped(), "the rest can be scrolled to")
                win.close()
                self.assertEqual(self.errors, [])

    def test_the_reader(self):
        for scale in SCALES:
            with self.subTest(scale=scale):
                self.open(scale)
                r = self.app.open_reader(ILIAD)
                r.title_name = "Ὑπὲρ τοῦ Ἐρατοσθένους φόνου ἀπολογία (On the Murder of Eratosthenes)"
                for width in (900, 1100, 1320, 2100):
                    self.smallest(r.top, width, 560)
                    for _ in range(4):                      # each kind of colours has a line of its own over the text
                        r.toggle_colors()
                        self.settle(0.1)
                        self.assertEqual(cut_off(r.head), [], width)
                        title, row = r.title_lbl, r.page_cov.master
                        self.assertTrue(inside(title), (width, title.cget("text")))
                        self.assertTrue(title.cget("text") in ("", r.title_name) or title.cget("text").endswith("…"))
                        self.assertNotIn(len(title.cget("text")), (1, 2, 3))
                        self.assertEqual([w for w in row.pack_slaves() if w.cget("width") and not inside(w)], [], width)
                self.assertEqual(r.title_lbl.cget("text"), r.title_name, "there's room for all of it")
                self.assertEqual(self.errors, [])

    def test_a_window_made_narrower_loses_the_strips_that_dont_fit(self):
        """A line of verse that goes on to a second line can't have its feet marked over it."""
        self.open(1.0)
        r = self.app.open_reader(ILIAD)
        self.smallest(r.top, 1700, 560)
        r.scansion_on = True
        r.render()
        self.settle()
        strips = lambda: len(r.strips._scan_canvases)                                                     # noqa: E731
        some = strips()
        self.assertGreater(some, 0)
        r.font_size = 30
        r._configure_text()
        r.render()
        self.smallest(r.top, 640, 560)
        self.assertEqual(strips(), 0)
        self.smallest(r.top, 1700, 560)
        self.assertEqual(strips(), some)
        self.assertEqual(self.errors, [])

    def test_tick_boxes_are_as_large_as_the_text(self):
        sizes = []
        for scale in (1.0, 1.75):
            self.open(scale)
            box = ttk.Checkbutton(self.root, text="x")
            sizes.append(box.winfo_reqwidth())
            self.assertGreater(self.root._ticks["on"].width(), 12 * scale)
            apply_ttk_style(self.root, scale)               # (once more does no harm)
        self.assertGreater(sizes[1], 1.4 * sizes[0])


class LabelsTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.addCleanup(self.root.destroy)

    def test_a_label_says_what_theres_room_for(self):
        row = tk.Frame(self.root)
        row.pack(fill="x")
        lbl, other = FitLabel(row, font=ui_font(10)), tk.Label(row, text="another thing", font=ui_font(10))
        lbl.pack(side="left")
        other.pack(side="right", padx=(8, 0))
        lbl.say("all there is to say about it", "less of it", "")
        got = []
        for extra in (400, 100, 8):
            self.root.geometry(f"{other.winfo_reqwidth() + 8 + extra}x60")
            self.root.update()
            got.append(lbl.cget("text"))
            self.assertGreaterEqual(other.winfo_width(), other.winfo_reqwidth())
        self.assertEqual(got, ["all there is to say about it", "less of it", ""])
        other.pack_forget()
        lbl.fit()
        self.assertEqual(lbl.cget("text"), "less of it")

    def test_shortened(self):
        lbl = tk.Label(self.root, font=ui_font(10))
        self.assertEqual(shortened(lbl, "Ἰλιάς (Iliad)", 1000), "Ἰλιάς (Iliad)")
        short = shortened(lbl, "Ἀπολογία Σωκράτους (Apology)", 90)
        self.assertTrue(short.endswith("…") and short.startswith("Ἀπολ"), short)
        self.assertEqual(shortened(lbl, "Ἰλιάς", 0), "…")

    def test_a_window_isnt_larger_than_the_screen(self):
        w, h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.assertEqual(dialogs.within_screen(self.root, 300, 200), (300, 200))
        self.assertTrue(all(a < b for a, b in zip(dialogs.within_screen(self.root, 9000, 9000), (w, h))))


if __name__ == "__main__":
    unittest.main()
