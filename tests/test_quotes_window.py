"""Saving a quote by dragging over it in the reader, and the Library page's Saved Quotes tab: its list, menus,
search and filters. A small made-up library in a temporary folder; the clipboard is left alone.

Run with:  python -m unittest tests.test_quotes_window -v

Small windows open while it runs, nearly see-through; the mouse itself isn't moved."""
import tempfile
import threading
import time
import tkinter as tk
import traceback
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.texts.quotes import Quotes
from scriptorium.ui import (library_categories, library_page, library_quotes, library_shelf, quote_words, reader,
                            reader_notes)
from tests import test_forget, test_places_window
from tests.test_library_page import FakeMenu

ILIAD, APOLOGY, GAUL = ("urn:cts:greekLit:tlg0012.tlg001", "urn:cts:greekLit:tlg0059.tlg002",
                        "urn:cts:latinLit:phi0448.phi001")
TEXTS = {ILIAD: ("Homer", "Iliad", [("", "h", "ΙΛΙΑΔΟΣ Α"), ("1.1", "l", "μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος"),
                                    ("1.2", "l", "οὐλομένην, ἣ μυρί Ἀχαιοῖς ἄλγε ἔθηκε,"),
                                    ("1.3", "l", "πολλὰς δ ἰφθίμους ψυχὰς Ἄϊδι προΐαψεν")]),
         APOLOGY: ("Plato", "Apology", [("17a", "p", "ὁ λόγος ἐστὶ καλός. καὶ λόγον λέγει."),
                                        ("17b", "p", "ἀγαθὸς ἀνήρ.")]),
         GAUL: ("Caesar", "Gallic War", [("1.1", "p", "Gallia est omnis divisa in partes tres.")])}


class App(test_places_window.App):
    """What the reader and the Library page use of the app."""

    def __init__(self, root, folder):
        super().__init__(root, folder, TEXTS)
        with self.library.db as db:
            db.execute("UPDATE works SET edition = urn || '.perseus', source = 'greekLit', engine = 'lookup'")
        self.quotes = Quotes(self.store)
        self.model_ok = {"grc": False, "la": False}
        self.setup = self.import_job = None
        self.page: library_page.LibraryPage | None = None

    def quotes_changed(self):
        if self.page is not None:
            self.page.quotes_changed()


def threads_end(before: set[threading.Thread]):
    """What's still being looked for in the background, for a window that was closed, has the files open: wait for it."""
    for t in set(threading.enumerate()) - before:
        t.join(20)


class WindowTest(unittest.TestCase):
    """The reader and the Library page, with stand-ins for you and for the clipboard."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(threads_end, set(threading.enumerate()))
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("1200x700")
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append("".join(traceback.format_exception(*e)))
        self.answer, self.yes, self.asked, self.menus, self.copied = "", True, [], [], []

        def say(title, text, **_):
            self.asked.append(text)
            return self.yes

        def copy(widget, text, **_):
            self.copied.append(text)

        box = NS(showinfo=say, askyesno=say)
        for p in (*(mock.patch.object(m, "messagebox", box)
                    for m in (library_categories, library_page, library_quotes, library_shelf, reader_notes)),
                  *(mock.patch.object(m, "menu", self.menu) for m in (library_categories, quote_words, reader, reader_notes)),
                  *(mock.patch.object(m, "ask_text", lambda *a: self.answer) for m in (library_categories, reader)),
                  mock.patch.object(reader, "style_window", lambda top: top.attributes("-alpha", 0.02)),
                  mock.patch.object(reader, "bring_forward", lambda *a, **k: None),
                  mock.patch.object(tk.Misc, "clipboard_clear", lambda *a, **k: None),
                  mock.patch.object(tk.Misc, "clipboard_append", copy)):
            p.start()
            self.addCleanup(p.stop)
        self.app = App(self.root, tmp.name)
        self.quotes = self.app.quotes

    def tearDown(self):
        self.root.update()
        self.app.close()
        for job in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.after_cancel(job)
        self.root.destroy()
        self.assertFalse(self.errors, "\n".join(self.errors))

    def menu(self, *_):
        self.menus.append(FakeMenu())
        return self.menus[-1]

    def wait(self, until, what: str):
        end = time.time() + 10
        while not until() and not self.errors:
            self.assertLess(time.time(), end, what)
            self.root.update()
            time.sleep(0.01)
        self.root.update()

    # ---- the reader
    def open(self, urn: str) -> reader.Reader:
        r = self.app.open_reader(urn)
        r.top.geometry("1100x700")
        self.wait(lambda: r.text.bbox("1.0"), "the reader never shows its text")
        # a moment after it gets its size, the page may be drawn again: not while a test drags over it
        self.wait(lambda: r._resize_job is None, "the page is never done")
        return r

    def drag(self, r, first: str, last: str):
        """Drag with the mouse from the middle of one word to the middle of another."""
        t = r.text

        def middle(word):
            at = t.search(word, "1.0")
            self.assertTrue(at, word)
            x, y, w, h = t.bbox(f"{at}+{len(word) // 2}c")
            return x + w // 2, y + h // 2

        (x, y), (x2, y2) = middle(first), middle(last)
        t.event_generate("<ButtonPress-1>", x=x, y=y)
        for k in (0.3, 0.7, 1):
            t.event_generate("<B1-Motion>", x=int(x + (x2 - x) * k), y=int(y + (y2 - y) * k), state=0x100)
            self.root.update()
        t.event_generate("<ButtonRelease-1>", x=x2, y=y2, state=0x100)
        self.root.update()

    def right_click(self, r, word: str) -> dict:
        x, y, w, h = r.text.bbox(r.text.search(word, "1.0"))
        self.menus.clear()
        r.text.event_generate("<Button-3>", x=x + w // 2, y=y + h // 2)
        self.root.update()
        return self.menus[0].items if self.menus else {}

    def save(self, urn: str, first: str, last: str):
        r = self.open(urn)
        self.drag(r, first, last)
        r.save_quote()
        return self.quotes.all()[0]


class ReaderTest(WindowTest):
    def test_saving_what_was_dragged_over(self):
        r = self.open(ILIAD)
        self.drag(r, "ἄειδε", "Ἀχαιοῖς")
        items = self.right_click(r, "Πηληϊάδεω")
        self.assertEqual(list(items)[:3], ["Save quote", "Save quote to", "Copy selection"])
        self.assertIn("Copy sentence", items)                       # the word's own menu comes after
        items["Save quote"]()
        quote, = self.quotes.all()
        self.assertEqual(quote.text, "ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος\nοὐλομένην, ἣ μυρί Ἀχαιοῖς")     # no line numbers
        self.assertEqual((quote.cite, quote.source, quote.verse), ("1.1–2", "Homer, Iliad", True))
        self.assertTrue(r.status.cget("text").startswith("Saved: Homer, Iliad 1.1–2"))
        r._set_hover(0)                                             # the mouse moves on: it can still be read
        self.assertTrue(r.status.cget("text").startswith("Saved: "))
        r.save_quote()
        self.assertEqual(len(self.quotes.all()), 1)
        self.assertTrue(r.status.cget("text").startswith("You've saved that already"))

    def test_saving_to_a_category(self):
        wrath = self.quotes.add_category("Wrath")
        r = self.open(ILIAD)
        self.drag(r, "μῆνιν", "θεὰ")
        to = self.right_click(r, "ἄειδε")["Save quote to"].items
        self.assertEqual(list(to), ["Wrath", "New category…"])
        to["Wrath"]()
        quote, = self.quotes.all()
        self.assertEqual(self.quotes.category_of(), {quote.item: wrath})
        self.answer = "Openings"
        to["New category…"]()
        self.assertEqual(self.quotes.category_of(), {quote.item: self.quotes.find_category("Openings")})
        self.assertIn("it's in Openings now", r.status.cget("text"))

    def test_a_word_s_menu_without_a_selection(self):
        r = self.open(ILIAD)
        items = self.right_click(r, "ἄειδε")
        self.assertNotIn("Save quote", items)
        self.drag(r, "μῆνιν", "θεὰ")
        self.assertNotIn("Save quote", self.right_click(r, "ψυχὰς"))        # somewhere else
        self.assertIsNone(r.selection())                                    # and so it isn't selected any more

    def test_one_word(self):
        r = self.open(ILIAD)
        r.text.tag_add("sel", (at := r.text.search("ψυχὰς", "1.0")), f"{at}+5c")        # as by double-clicking it
        items = list(self.right_click(r, "ψυχὰς"))
        self.assertEqual(items[-4:], ["Save quote", "Save quote to", "Copy selection",      # its own menu is first
                                      "Compare with another edition…"])

    def test_copying_and_letting_go(self):
        r = self.open(ILIAD)
        self.drag(r, "Ἀχιλῆος", "οὐλομένην")
        r.text.event_generate("<<Copy>>")
        self.root.update()
        self.assertEqual(self.copied, ["Ἀχιλῆος\nοὐλομένην"])
        r.clear_selection()                                                 # Escape
        self.assertIsNone(r.selection())

    def test_going_back_to_one(self):
        quote = self.save(ILIAD, "ἄειδε", "Ἀχαιοῖς")
        r = self.open(ILIAD)
        r.clear_selection()
        r.show_quote(quote)
        part = r.selection()
        self.assertEqual((part.text, part.cite, part.words), (quote.text, quote.cite, quote.words))
        self.assertEqual(r.sel["form"], "ἄειδε")

    def test_it_stays_selected_when_the_page_is_drawn_again(self):
        r = self.open(ILIAD)
        r.top.geometry("1000x700")
        self.wait(lambda: r.top.winfo_width() == 1000 and r._resize_job is None, "it's never that wide")

        def narrower():
            r.top.geometry("900x700")
            self.wait(lambda: r.top.winfo_width() == 900 and r._resize_job is None, "it's never that narrow")

        def another_headword():
            word = r.spans[-1][2]
            self.app.store.set_lemma_fix(word["form_key"], word["orig_key"], "ἄλλος", "ADJ")
            r.cards_changed()

        self.assertTrue(r.scansion_on and r.metres)
        self.drag(r, "ἄειδε", "Ἀχαιοῖς")
        had = r.selection()
        self.assertEqual(had.text, "ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος\nοὐλομένην, ἣ μυρί Ἀχαιοῖς")
        letters = [r._letter_at(r._offset(at), before=k == 1) for k, at in enumerate(r.text.tag_ranges("sel"))]
        for what in (narrower, r.toggle_scansion, r.toggle_scansion, lambda: r.zoom(1), lambda: r.zoom(-1), r.progress.changed,
                     another_headword):
            with self.subTest(what), mock.patch.object(r, "render", side_effect=r.render) as drawn:
                what()
                self.root.update()
                self.assertTrue(drawn.called, "it's drawn again")
                self.assertEqual(r.selection(), had)
                now = r.text.tag_ranges("sel")                      # in one piece, and to the letter
                self.assertEqual([r._letter_at(r._offset(at), before=k == 1) for k, at in enumerate(now)], letters)
        r.go_to(3, 0)                                               # going somewhere lets go of it, on this page too
        self.assertIsNone(r.selection())

    def test_a_quote_gone_back_to_stays_selected_too(self):
        quote = self.save(ILIAD, "ἄειδε", "Ἀχαιοῖς")
        r = self.open(ILIAD)
        r.show_quote(quote)
        had, pieces = r.selection(), len(r.text.tag_ranges("sel"))
        self.assertGreater(pieces, 2)                               # the line's number isn't lit up
        r.toggle_scansion()
        self.assertEqual((r.selection(), len(r.text.tag_ranges("sel"))), (had, pieces))

    def test_the_page_is_drawn_again_while_you_drag(self):
        """As when the window has just got its size: what's selected still starts where you began."""
        for what in ("redraw", "toggle_scansion"):
            with self.subTest(what):
                r = self.open(ILIAD)
                r.clear_selection()
                once = [getattr(r, what)]
                r.text.bind("<B1-Motion>", lambda e: once and once.pop()(), add="+")
                self.drag(r, "ἄειδε", "Ἀχαιοῖς")
                self.assertFalse(once)
                self.assertEqual(r.selection().text.split()[:2], ["ἄειδε", "θεὰ"])
                r.close()

    def test_going_back_when_the_text_has_changed(self):
        quote = self.save(ILIAD, "ἄειδε", "Ἀχαιοῖς")
        r = self.open(ILIAD)
        quote.opening = "ἄειδε Μοῦσα"
        r.clear_selection()
        r.show_quote(quote)
        self.assertIsNone(r.selection())
        self.assertIn("look near 1.1–2", r.status.cget("text"))


class TabTest(WindowTest):
    def setUp(self):
        super().setUp()
        self.gaul = self.save(GAUL, "Gallia", "omnis")
        self.plato = self.save(APOLOGY, "λόγος", "καλός")
        self.homer = self.save(ILIAD, "μῆνιν", "οὐλομένην")
        for r in list(self.app.readers.values()):
            r.close()
        self.app.opened.clear()
        mgr = NS(app=self.app, s=1.0, top=self.root, page="library", pages={}, show_page=lambda *a, **k: None)
        page = self.app.page = library_page.LibraryPage(mgr, self.root)
        page.frame.pack(fill="both", expand=True)
        page.refresh()
        self.wait(lambda: not page._todo, "the texts are never all counted")
        page.show_tab("quotes")
        self.page, self.tab, self.list, self.tree = page, page.quotes, page.quotes.list, page.quotes.list.tree
        self.root.update()

    def category(self, name: str, *quotes, parent: int = 0) -> str:
        cid = self.quotes.add_category(name, parent)
        self.quotes.set_category([q.item for q in quotes], cid)
        self.page.refresh()
        self.root.update()
        return f"cat:{cid}"

    def drag_row(self, row: str, to: str, at: float = 0.5):
        t = self.tree
        x, y, _, h = t.bbox(row, "from")
        _, y2, _, h2 = t.bbox(to, "from")
        a, b = y + h // 2, y2 + min(h2 - 1, int(h2 * at))
        t.event_generate("<ButtonPress-1>", x=x + 5, y=a)
        for k in (0.3, 0.7, 1):
            t.event_generate("<B1-Motion>", x=x + 9, y=int(a + (b - a) * k), state=0x100)
        t.event_generate("<ButtonRelease-1>", x=x + 9, y=b)
        self.root.update()

    def menu_of(self, row: str) -> dict:
        x, y = self.tree.bbox(row, "from")[:2]
        self.menus.clear()
        self.tree.event_generate("<Button-3>", x=x + 5, y=y + 5)
        self.root.update()
        return self.menus[0].items

    def shown(self, parent: str = "") -> list:
        """What's listed: the text a quote's from, or (a category, what's in it)"""
        return [(self.tree.set(i, "quote").strip().split("  ")[0], self.shown(i)) if i.startswith("cat:") else
                self.tree.set(i, "from") for i in self.tree.get_children(parent)]

    def choose(self, item: str):
        self.tree.selection_set(item)
        self.root.update()

    def search(self, text: str):
        self.tab.search.event_generate("<FocusIn>")
        self.tab.search.delete(0, "end")
        self.tab.search.insert(0, text)
        self.tab.refresh()

    def found(self) -> list[str]:
        """The words lit up in the panel."""
        t = self.tab.details.text
        ends = [str(i) for i in t.tag_ranges("found")]
        return [t.get(a, b) for a, b in zip(ends[::2], ends[1::2])]

    # ---- the tabs
    def test_the_tab_counts_and_is_remembered(self):
        self.assertEqual(self.page.tab_chips["quotes"].cget("text"), "Saved Quotes · 3")
        self.assertEqual(self.app.store.setting("library_tab"), "quotes")
        self.assertTrue(self.tab.frame.winfo_ismapped())
        self.assertFalse(self.page.texts.winfo_ismapped())
        self.page.show_tab("texts")
        self.root.update()
        self.assertTrue(self.page.texts.winfo_ismapped())
        self.save(ILIAD, "πολλὰς", "ψυχὰς")                         # it's counted while you read, too
        self.assertEqual(self.page.tab_chips["quotes"].cget("text"), "Saved Quotes · 4")

    def test_only_the_languages_you_study(self):
        self.app.store.set_setting("languages", "grc")
        self.page.languages_changed()
        self.assertEqual(self.shown(), ["Homer, Iliad", "Plato, Apology"])
        self.assertEqual(self.page.tab_chips["quotes"].cget("text"), "Saved Quotes · 2")

    def test_no_quotes_yet(self):
        for q in self.quotes.all():
            self.quotes.remove(q.item)
        self.page.quotes_changed()
        self.root.update()
        self.assertTrue(self.tab.empty.winfo_ismapped())
        self.assertIn("right-click it and choose Save quote", self.tab.empty_lbl.cget("text"))
        self.assertEqual(self.page.tab_chips["quotes"].cget("text"), "Saved Quotes")

    # ---- the list, which is the texts' list underneath (test_library_page.py)
    def test_the_latest_comes_first_and_sorting(self):
        self.assertEqual(self.shown(), ["Homer, Iliad", "Plato, Apology", "Caesar, Gallic War"])
        self.list.sort_by("from")
        self.assertEqual(self.shown(), ["Caesar, Gallic War", "Homer, Iliad", "Plato, Apology"])
        self.list.sort_by("saved")
        self.list.sort_by("saved")
        self.assertIn(self.shown()[0], ("Homer, Iliad", "Caesar, Gallic War"))
        self.list.your_order()
        self.assertEqual(self.shown(), ["Homer, Iliad", "Plato, Apology", "Caesar, Gallic War"])

    def test_places_are_sorted_as_numbers(self):
        tenth = NS(line="", source="Homer, Iliad", cite="1.10", created=0)
        self.tab.shown["quote:99"] = tenth
        self.list.sort = "cite"
        self.assertLess(self.list.sort_value(self.homer.item), self.list.sort_value("quote:99"))
        self.homer.cite = "1.9"
        self.tab.shown[self.homer.item] = self.homer
        self.assertLess(self.list.sort_value(self.homer.item), self.list.sort_value("quote:99"))

    def test_dragging(self):
        self.drag_row(self.gaul.item, self.homer.item, at=0.1)
        self.assertEqual(self.shown(), ["Caesar, Gallic War", "Homer, Iliad", "Plato, Apology"])
        greek = self.category("Greek", self.homer)
        self.drag_row(self.plato.item, greek)
        self.assertEqual(set(self.tree.get_children(greek)), {self.homer.item, self.plato.item})
        epic = self.category("Epic")
        self.drag_row(epic, greek)
        self.assertEqual(self.tree.parent(epic), greek)
        self.assertEqual(self.app.library.categories(), [])                 # the texts' categories are their own
        self.page.refresh()
        self.assertEqual(self.tree.parent(epic), greek)

    def test_a_quote_s_menu(self):
        greek = self.category("Greek")
        items = self.menu_of(self.homer.item)
        self.assertEqual(list(items), ["Open in text", "Open in Production", "Copy", "Copy with its source",
                                       "Move to category", "Move down", "Remove quote…"])
        items["Copy"]()
        items["Copy with its source"]()
        self.assertEqual(self.copied, [self.homer.text, self.homer.text + "\n— Homer, Iliad 1.1–2"])
        items["Move to category"].items["     Greek"]()
        self.root.update()
        self.assertEqual(self.tree.get_children(greek), (self.homer.item,))

    def test_a_category_s_menu(self):
        greek = self.category("Greek", self.homer, self.plato)
        items = self.menu_of(greek)
        self.answer = "Hellas"
        items["Rename…"]()
        self.assertEqual([c["name"] for c in self.quotes.categories()], ["Hellas"])
        self.menu_of(greek)["Delete category…"]()
        self.assertIn("2 quotes", self.asked[-1])
        self.assertEqual((self.quotes.categories(), len(self.quotes.all())), ([], 3))

    def test_the_panel(self):
        self.choose(self.homer.item)
        d = self.tab.details
        self.assertEqual(d.text.get("1.0", "end-1c"), self.homer.text)
        self.assertEqual((d.title.cget("text"), d.place.cget("text")), ("Iliad", "Homer 1.1–2"))
        self.assertTrue(d.buttons.winfo_ismapped())
        greek = self.category("Greek", self.homer)
        self.choose(greek)
        self.assertEqual((d.title.cget("text"), d.place.cget("text")), ("Greek", "CATEGORY · 1 QUOTE"))
        self.assertTrue(d.cat_btns.winfo_ismapped())
        self.assertFalse(d.buttons.winfo_ismapped())

    # ---- the quote's words
    def press(self, word: str, button: int = 1):
        """Click a word of the quote in the panel."""
        t = self.tab.details.text
        x, y, w, h = t.bbox(t.search(word, "1.0"))
        self.clock = getattr(self, "clock", 0) + 5000       # (two soon after each other would be a double click)
        for what in ("ButtonPress", "ButtonRelease"):
            t.event_generate(f"<{what}-{button}>", x=x + w // 2, y=y + h // 2, time=self.clock)
        self.root.update()

    def lit(self) -> list[str]:
        """What's lit up in the quote as the word that's open."""
        t = self.tab.details.text
        where = t.tag_ranges("word")
        return [t.get(a, b) for a, b in zip(where[::2], where[1::2])]

    def test_clicking_a_word(self):
        self.choose(self.homer.item)
        d = self.tab.details
        self.assertFalse(d.area.winfo_ismapped())
        self.press("θεὰ")
        self.assertTrue(d.area.winfo_ismapped())
        self.assertEqual((d.word.panel.w_form.cget("text"), self.lit()), ("θεὰ", ["θεὰ"]))
        self.assertIn("dictionaries aren't set up yet", d.word.panel.dict_text.get("1.0", "end"))
        there = {(i["pidx"], i["start"]): i for _, _, i in self.open(ILIAD).spans}
        for _, _, info in d.word.spans:                     # everything the reader knows of them
            self.assertEqual(info, there[info["pidx"], info["start"]])
        self.assertEqual(d.word.context(d.word.sel), self.app.readers[ILIAD].context(d.word.sel))
        self.press("οὐλομένην")
        self.assertEqual((d.word.sel["form"], self.lit()), ("οὐλομένην", ["οὐλομένην"]))
        d.word.panel.tab_chips["grammar"].event_generate("<ButtonRelease-1>")
        self.root.update()
        self.assertIn("grammar isn't set up yet", d.word.panel.grammar.lt.t.get("1.0", "end"))

    def test_marking_a_word_s_card_as_forgotten(self):
        card = test_forget.studied(self.app.store, "λόγος")
        self.choose(self.plato.item)
        self.press("λόγος")
        panel = self.tab.details.word.panel
        self.assertTrue(panel.forget.button.winfo_ismapped())
        self.assertEqual(panel.forget.button.cget("text"), "Mark as forgotten")
        panel.forget.click()
        self.root.update()
        self.assertEqual(self.app.store.get(card).sched.state, "relearning")
        self.assertEqual(panel.forget.button.cget("text"), "Undo")
        self.assertTrue(panel.w_status.cget("text").startswith("Marked as forgotten · "))
        self.press("καλός")                                 # not in your cards
        self.assertFalse(panel.forget.button.winfo_ismapped())

    def test_putting_the_word_away(self):
        d = self.tab.details
        for away in (d.close_word, lambda: self.choose(self.plato.item),
                     lambda: self.choose(self.category("Greek", self.gaul))):
            self.choose(self.homer.item)
            self.press("θεὰ")
            self.assertTrue(d.area.winfo_ismapped())
            away()
            self.root.update()
            self.assertIsNone(d.word)
            self.assertFalse(d.area.winfo_ismapped())
            self.assertEqual(self.lit(), [])

    def test_each_language_has_its_own_panel(self):
        d = self.tab.details
        for quote, word in ((self.homer, "θεὰ"), (self.gaul, "est"), (self.plato, "λόγος")):
            self.choose(quote.item)
            self.press(word)
            self.assertEqual((d.word.lang, d.word.urn, d.word.sel["form"]), (quote.lang, quote.urn, word))
            self.assertEqual([w.lang for w in d.words.values() if w.panel.side.winfo_ismapped()], [quote.lang])
        self.assertEqual(list(d.words), ["grc", "la"])

    def test_the_word_stays_open_when_the_list_is_filled_again(self):
        self.choose(self.homer.item)
        self.press("θεὰ")
        self.page.refresh()
        self.root.update()
        self.assertEqual((self.tab.details.word.sel["form"], self.lit()), ("θεὰ", ["θεὰ"]))
        self.search("μηνιν")
        self.root.update()
        self.assertEqual((self.found(), self.lit()), (["μῆνιν"], ["θεὰ"]))

    def test_another_headword_for_a_word(self):
        self.choose(self.plato.item)
        self.press("λόγος")
        words = self.tab.details.word
        info = words.sel
        self.assertTrue(info["lemma"])
        self.app.store.set_lemma_fix(info["form_key"], info["orig_key"], "ἀνήρ", "NOUN", urn=APOLOGY, seq=info["seq"],
                                     start=info["start"])
        words.cards_changed()
        self.assertEqual((words.sel["lemma"], words.sel["fixed"]), ("ἀνήρ", "here"))
        self.assertIn("your choice", words.panel.w_lemma.cget("text"))
        words.unfix_headword()
        self.assertEqual((words.sel["lemma"], words.sel["fixed"]), (info["lemma"], ""))

    def test_a_word_s_menu(self):
        self.choose(self.homer.item)
        self.menus.clear()
        self.press("θεὰ", button=3)
        items = self.menus[0].items
        self.assertEqual(self.tab.details.word.sel["form"], "θεὰ")
        items["Copy word"]()
        items["Copy sentence"]()
        self.assertEqual(self.copied[0], "θεὰ")
        self.assertTrue(self.copied[1].startswith("μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος οὐλομένην"))

    def test_the_words_of_a_text_that_is_gone(self):
        self.choose(self.plato.item)
        self.press("λόγος")
        words = self.tab.details.word
        lemma = words.sel["lemma"]
        self.assertTrue(words.can_fix)
        self.app.library.delete_work(APOLOGY)
        self.page.refresh()
        self.root.update()
        self.assertIs(self.tab.details.word, words)         # still open, from what was saved
        self.assertEqual((words.sel["form"], words.sel["lemma"], words.can_fix), ("λόγος", lemma, False))
        self.assertEqual(words.context(words.sel), ("λόγος ἐστὶ καλός", "Plato, Apology 17a"))
        self.assertNotIn("Wrong headword? Choose another…", self.menu_from(words))
        self.press("καλός")
        self.assertEqual(words.sel["form"], "καλός")
        words.go_to_citation(None)                          # there's nothing to open
        self.assertEqual(self.app.opened, [])

    def test_the_words_with_no_library_at_all(self):
        self.app.library.db.close()                         # your cards on a new computer
        self.app.library.db = None
        self.app.library._lemmas = self.app.library._morphs = self.app.library._keys = None
        self.app.library.stamp += 1
        self.choose(self.homer.item)
        self.press("θεὰ")
        words = self.tab.details.word
        self.assertEqual((words.sel["form"], words.can_fix), ("θεὰ", False))

    def menu_from(self, words) -> dict:
        m = FakeMenu()
        words.word_menu(m, words.sel)
        return m.items

    def test_looking_up_a_word_of_an_entry(self):
        self.choose(self.homer.item)
        self.press("θεὰ")
        words = self.tab.details.word
        words.panel.lookup("ψυχή")
        self.root.update()
        self.assertIs(self.tab.details.word, words)         # the panel stays, with no word of the quote lit
        self.assertEqual((words.panel.w_form.cget("text"), words.sel, self.lit()), ("ψυχή", None, []))

    def test_a_passage_the_grammar_quotes(self):
        self.choose(self.homer.item)
        self.press("θεὰ")
        words = self.tab.details.word
        self.assertTrue(words.shows(NS(pidx=1, start=0, pidx2=1, end=5)))
        self.assertTrue(words.shows(NS(pidx=0, start=0, pidx2=3, end=5)))
        self.assertFalse(words.shows(NS(pidx=3, start=0, pidx2=3, end=5)))
        self.assertFalse(words.shows(NS(pidx=2, start=10, pidx2=2, end=15)))        # the line it ends in, but after it
        words.go_to(2, 0)
        self.assertEqual((words.sel["form"], self.app.opened), ("οὐλομένην", []))
        words.go_to(3, 0)                                   # not in the quote: in the reader
        self.assertEqual((self.app.opened, self.app.readers[ILIAD].sel["form"]), ([ILIAD], "πολλὰς"))

    def test_a_short_window(self):
        self.choose(self.homer.item)
        d = self.tab.details
        self.press("θεὰ")
        self.root.maxsize(4000, 4000)               # Tk keeps a window to the screen's size, and GitHub's screen is smaller
        for height, title, buttons in ((800, True, True), (640, False, True), (500, False, False)):
            self.root.geometry(f"1200x{height}")
            self.wait(lambda: self.root.winfo_height() == height, "the window never changes its height")
            self.assertEqual((bool(d.title.winfo_ismapped()), bool(d.buttons.winfo_ismapped())), (title, buttons), height)
        d.close_word()
        self.root.update()
        self.assertTrue(d.title.winfo_ismapped() and d.buttons.winfo_ismapped())

    def test_opening_one_in_production(self):
        taken, shown = [], []
        self.tab.mgr.open_practice = lambda tab: (shown.append(tab), NS(take=lambda *a: taken.append(a)))[1]
        self.choose(self.homer.item)
        next(b for b in self.tab.details.buttons.shown if b.cget("text") == "Production").command()
        self.assertEqual((shown, taken), (["production"], [("grc", self.homer.text.replace("\n", " "))]))
        self.choose(self.gaul.item)
        self.menu_of(self.gaul.item)["Open in Production"]()
        self.assertEqual(taken[1:], [("la", "Gallia est omnis")])

    def test_removing_one(self):
        self.choose(self.homer.item)
        self.yes = False
        self.tab.remove()
        self.assertEqual(len(self.quotes.all()), 3)
        self.yes = True
        self.menu_of(self.homer.item)["Remove quote…"]()
        self.assertIn("Homer, Iliad", self.asked[-1])
        self.assertEqual(self.shown(), ["Plato, Apology", "Caesar, Gallic War"])
        self.root.update()
        self.assertEqual(self.tab.chosen(), self.plato)                     # the next one is chosen
        self.assertEqual(self.tab.details.text.get("1.0", "end-1c"), self.plato.text)

    def test_opening_one_in_its_text(self):
        self.choose(self.plato.item)
        self.tab.open_quote()
        self.assertEqual(self.app.readers[APOLOGY].selection().text, self.plato.text)

    def test_opening_one_whose_text_is_gone(self):
        self.app.library.delete_work(APOLOGY)
        self.page.refresh()
        self.assertIn("Plato, Apology", self.shown())                       # the quote is still there
        self.choose(self.plato.item)
        with mock.patch.object(self.page, "open_import") as imports:
            self.yes = False
            self.tab.open_quote()
            imports.assert_not_called()
            self.yes = True
            self.tab.open_quote()
            imports.assert_called_once_with(urns=[APOLOGY])
        self.assertEqual(self.app.opened, [])

    # ---- search and filters
    def test_search(self):
        greek = self.category("Greek", self.plato)
        self.category("Roman", self.gaul)
        self.search("λογοσ καλ")
        self.assertEqual(self.shown(), [("Greek", ["Plato, Apology"])])     # a category with none of them isn't listed
        self.assertEqual(self.tab.sub.cget("text"), "1 of 3 quotes")
        self.choose(self.plato.item)
        self.assertEqual(self.found(), ["λόγος", "καλός"])
        self.search("εστι")
        self.root.update()
        self.assertEqual(self.found(), ["ἐστὶ"])
        self.search("nothing at all")
        self.root.update()
        self.assertTrue(self.tab.empty.winfo_ismapped())
        self.assertEqual(self.tab.empty_title.cget("text"), "No quotes match.")
        self.tab.clear_filters()
        self.assertEqual(self.tab.sub.cget("text"), "3 quotes from 3 texts")
        self.assertIn(greek, self.tree.get_children())

    def test_typing_searches_after_a_moment(self):
        self.assertIn("_search_changed", self.tab.search.bind("<KeyRelease>"))
        self.tab.search.event_generate("<FocusIn>")
        self.tab.search.insert(0, "gallia")
        self.tab._search_changed()              # (a key press would go to whichever window has the keyboard)
        self.assertEqual(len(self.tab.shown), 3)
        self.wait(lambda: len(self.tab.shown) == 1, "it never searches")
        self.assertEqual(self.shown(), ["Caesar, Gallic War"])

    def test_filters(self):
        t = self.tab
        t.set_lang("grc")
        self.assertEqual(self.shown(), ["Homer, Iliad", "Plato, Apology"])
        self.assertEqual(t.author_box.cget("values"), (library_quotes.ANY_AUTHOR, "Homer", "Plato"))
        t.author_box.current(2)
        t.author_box.event_generate("<<ComboboxSelected>>")
        self.assertEqual(self.shown(), ["Plato, Apology"])
        self.assertEqual(t.text_box.cget("values"), (library_quotes.ANY_TEXT, "Apology"))
        t.set_lang("la")                                    # none of Plato's are Latin: that filter lets go
        self.assertEqual((self.shown(), t.author_box.get()), (["Caesar, Gallic War"], library_quotes.ANY_AUTHOR))
        t.clear_filters()
        t.text_box.current(t._texts.index(ILIAD))
        t.text_box.event_generate("<<ComboboxSelected>>")
        self.assertEqual(self.shown(), ["Homer, Iliad"])
        t.clear_filters()
        t.kind_box.set("Prose")
        t.refresh()
        self.assertEqual(self.shown(), ["Plato, Apology", "Caesar, Gallic War"])
        t.when_box.set("Saved today")
        t.refresh()
        self.assertEqual(self.shown(), ["Plato, Apology", "Caesar, Gallic War"])
        self.assertTrue(t.narrowed())
        t.clear_filters()
        self.assertFalse(t.narrowed())
        self.assertEqual(len(self.shown()), 3)

    def test_when_they_were_saved(self):
        now = time.mktime((2026, 12, 13, 15, 30, 0, 0, 0, -1))
        self.assertEqual(library_quotes.since(None, now), 0)
        self.assertEqual(library_quotes.since(0, now), now - 15.5 * 3600)
        self.assertEqual(library_quotes.since(7, now), now - 7 * 86400)


if __name__ == "__main__":
    unittest.main()
