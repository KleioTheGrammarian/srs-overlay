"""The Library page: the list in your order and sorted, dragging texts and categories with the mouse, the
right-click menus, categories, and removing a text. A small made-up library in a temporary folder.

Run with:  python -m unittest tests.test_library_page -v

A small window opens while it runs, nearly see-through; the mouse itself isn't moved."""
import contextlib
import os
import sqlite3
import tempfile
import time
import tkinter as tk
import traceback
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core.reading import ReadingLog
from scriptorium.core.store import Store
from scriptorium.core.vocab import Vocab
from scriptorium.texts.cutouts import Cutouts
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.finished import Finished
from scriptorium.texts.library import Library
from scriptorium.texts.notes import Notes
from scriptorium.texts.quotes import Quotes
from scriptorium.ui import library_categories, library_page, library_shelf, reader_dialogs
from tests.test_concordance import make_library

APOLOGY, REPUBLIC, ILIAD, GAUL = ("urn:cts:greekLit:tlg0059.tlg002", "urn:cts:greekLit:tlg0059.tlg030",
                                  "urn:cts:greekLit:tlg0012.tlg001", "urn:cts:latinLit:phi0448.phi001")
TEXTS = {APOLOGY: ("Plato", "Apology", [("17a", "p", "ὁ λόγος ἐστὶ καλός.")]),
         REPUBLIC: ("Plato", "Republic", [("327a", "p", "καὶ λόγον λέγει ὁ θεὸς καὶ ἀκούει.")]),
         ILIAD: ("Homer", "Iliad", [("1.1", "l", "μῆνιν ἄειδε θεὰ")]),
         GAUL: ("Caesar", "Gallic War", [("1.1", "p", "Gallia est omnis divisa")])}


class FakeMenu:
    """Stands in for a pop-up menu, which would wait for a click: {label: what it does}"""

    def __init__(self, *_):
        self.items, self.shown = {}, False

    def add_command(self, label, command, **_):
        self.items[label] = command

    def add_cascade(self, label, menu):
        self.items[label] = menu

    def add_separator(self):
        pass

    def click(self, label):
        """Choose one of its lines."""
        self.items[label]()

    def tk_popup(self, *_):
        self.shown = True


class LibraryPageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        make_library(os.path.join(tmp.name, "library.db"), TEXTS, [])
        with contextlib.closing(sqlite3.connect(os.path.join(tmp.name, "library.db"))) as db:
            db.execute("UPDATE works SET edition = urn || '.perseus-grc2', source = 'greekLit', engine = 'lookup'")
            db.commit()
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("1100x700")
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append("".join(traceback.format_exception(*e)))
        self.store = Store(os.path.join(tmp.name, "cards.db"))
        self.lib = Library(os.path.join(tmp.name, "library.db"))
        lexicon = Lexicon(os.path.join(tmp.name, "lexicon.db"))            # no dictionaries
        self.opened = []
        self.app = NS(root=self.root, scale=1.0, dir=tmp.name, store=self.store, library=self.lib, lexicon=lexicon,
                      vocab=Vocab(self.store, self.lib, lexicon), quotes=Quotes(self.store),
                      cutouts=Cutouts(self.store), notes=Notes(self.store), finished=Finished(self.store),
                      reading=ReadingLog(self.store), readers={},
                      setup=None, import_job=None,
                      model_ok={"grc": False, "la": False}, manuscript_window=None, changed=lambda: None,
                      open_reader=self.opened.append)
        mgr = NS(app=self.app, s=1.0, top=self.root, page="library", pages={}, show_page=lambda *a, **k: None)
        self.answer, self.asked, self.menus = "", [], []
        for p in (mock.patch.object(library_categories, "ask_text", self.ask),
                  mock.patch.object(library_categories, "menu", self.menu),
                  *(mock.patch.object(m, "messagebox", self.box())
                    for m in (library_categories, library_page, library_shelf))):
            p.start()
            self.addCleanup(p.stop)
        self.page = library_page.LibraryPage(mgr, self.root)
        self.page.frame.pack(fill="both", expand=True)
        self.page.refresh()
        self.list, self.tree = self.page.list, self.page.list.tree
        self.settle()

    def tearDown(self):
        self.settle()
        self.store.db.close()
        self.lib.db.close()
        self.root.destroy()
        self.assertFalse(self.errors, "\n".join(self.errors))

    # ---- what stands in for you
    def ask(self, app, parent, title, prompt, start=""):
        self.asked.append(prompt)
        return self.answer

    def menu(self, *_):
        self.menus.append(FakeMenu())
        return self.menus[-1]

    def box(self):
        def say(title, text, **_):
            self.asked.append(text)
            return True
        return NS(showinfo=say, askyesno=say)

    def settle(self):
        end = time.time() + 20
        while self.page._todo and not self.errors:          # the texts are counted one at a time
            self.assertLess(time.time(), end, "the texts are never all counted")
            self.root.update()
        self.root.update()

    def category(self, name: str, *urns: str, parent: int = 0) -> str:
        cid = self.lib.add_category(name, parent)
        if urns:
            self.lib.set_category(list(urns), cid)
        self.page.refresh()
        self.settle()
        return f"cat:{cid}"

    def drag(self, row: str, to: str, at: float = 0.5):
        """Drag a row with the mouse and let go of it on another: at the top (0) to the bottom (1) of it."""
        t = self.tree
        x, y, _, h = t.bbox(row, "title")
        _, y2, _, h2 = t.bbox(to, "title")
        a, b = y + h // 2, y2 + min(h2 - 1, int(h2 * at))
        t.event_generate("<ButtonPress-1>", x=x + 5, y=a)
        for k in (0.3, 0.7, 1):
            t.event_generate("<B1-Motion>", x=x + 9, y=int(a + (b - a) * k), state=0x100)
        t.event_generate("<ButtonRelease-1>", x=x + 9, y=b)
        self.settle()

    def right_click(self, row: str | None) -> dict:
        x, y = self.tree.bbox(row, "title")[:2] if row else (40, self.tree.winfo_height() - 5)
        self.menus.clear()
        self.tree.event_generate("<Button-3>", x=x + 5, y=y + 5 if row else y)
        self.settle()
        self.assertTrue(self.menus[0].shown)
        return self.menus[0].items

    def shown(self, parent: str = "") -> list:
        """What's listed: a text's title, or (a category, what's in it)"""
        return [(self.tree.set(i, "author").strip().split("  ")[0], self.shown(i)) if i.startswith("cat:") else
                self.tree.set(i, "title") for i in self.tree.get_children(parent)]

    # ---- the list
    def test_texts_are_listed_by_author_and_title(self):
        self.assertEqual(self.shown(), ["Gallic War", "Iliad", "Apology", "Republic"])
        self.assertEqual(self.tree.set(REPUBLIC, "words"), f"{self.page.covs[REPUBLIC].unique:,}")
        self.assertIn("4 texts", self.page.sub.cget("text"))

    def test_sorting_and_back_to_your_order(self):
        self.list.sort_by("title")
        self.assertEqual(self.shown(), ["Apology", "Gallic War", "Iliad", "Republic"])
        self.list.sort_by("title")
        self.assertEqual(self.shown(), ["Republic", "Iliad", "Gallic War", "Apology"])
        self.assertTrue(self.tree.heading("title", "text").endswith("▼"))
        self.list.your_order()
        self.assertEqual(self.shown(), ["Gallic War", "Iliad", "Apology", "Republic"])

    def test_one_language(self):
        self.page.show_lang("la")
        self.settle()
        self.assertEqual(self.shown(), ["Gallic War"])
        self.page.show_lang("all")
        self.store.set_setting("languages", "grc")
        self.page.languages_changed()
        self.settle()
        self.assertEqual(self.shown(), ["Iliad", "Apology", "Republic"])

    # ---- dragging
    def test_dragging_a_text_to_another_place(self):
        self.drag(REPUBLIC, GAUL, at=0.1)
        self.assertEqual(self.shown(), ["Republic", "Gallic War", "Iliad", "Apology"])
        self.drag(GAUL, APOLOGY, at=0.9)
        self.assertEqual(self.shown(), ["Republic", "Iliad", "Apology", "Gallic War"])
        self.page.refresh()                                 # it's kept
        self.settle()
        self.assertEqual(self.shown(), ["Republic", "Iliad", "Apology", "Gallic War"])

    def test_a_click_is_not_a_drag(self):
        self.drag(ILIAD, ILIAD)
        self.assertEqual(self.lib.arrangement(), {})

    def test_dragging_a_text_into_a_category(self):
        plato = self.category("Plato", APOLOGY)
        self.drag(REPUBLIC, plato)
        self.assertEqual(self.lib.category_of(), {APOLOGY: self.list.cat_id(plato), REPUBLIC: self.list.cat_id(plato)})
        self.assertEqual(set(self.tree.get_children(plato)), {APOLOGY, REPUBLIC})

    def test_dragging_a_category_into_another(self):
        prose, plato = self.category("Prose", GAUL), self.category("Plato", APOLOGY)
        self.drag(plato, prose)
        self.assertEqual(self.lib.category_parent(self.list.cat_id(plato)), self.list.cat_id(prose))
        self.assertEqual(self.tree.parent(plato), prose)
        self.drag(prose, plato)                             # not into what's inside it
        self.assertEqual(self.lib.category_parent(self.list.cat_id(prose)), 0)

    def test_moving_with_the_keyboard(self):
        self.page.selected = APOLOGY
        self.list.nudge(-1)
        self.assertEqual(self.shown(), ["Gallic War", "Apology", "Iliad", "Republic"])
        self.list.nudge(1, GAUL)
        self.assertEqual(self.shown(), ["Apology", "Gallic War", "Iliad", "Republic"])

    # ---- menus
    def test_a_text_s_menu(self):
        plato = self.category("Plato")
        items = self.right_click(REPUBLIC)
        self.assertEqual(list(items), ["Read", "Pre-read deck…", "What you've finished…", "Move to category", "Move up",
                                       "Remove from library…"])
        items["Read"]()
        self.assertEqual(self.opened, [REPUBLIC])
        items["Move to category"].items["     Plato"]()
        self.settle()
        self.assertEqual(self.lib.category_of(), {REPUBLIC: self.list.cat_id(plato)})
        self.right_click(REPUBLIC)["Take out of its category"]()
        self.settle()
        self.assertEqual(self.lib.category_of(), {})

    def test_a_category_s_menu(self):
        prose, plato = self.category("Prose"), self.category("Plato", APOLOGY, REPUBLIC)
        items = self.right_click(plato)
        self.answer = "Dialogues"
        items["Rename…"]()
        self.assertEqual(self.list.cat_name(self.list.cat_id(plato)), "Dialogues")
        self.answer = "prose"                               # taken: said, and nothing changes
        self.right_click(plato)["Rename…"]()
        self.assertIn("already a category called prose", self.asked[-1])
        self.assertEqual(self.list.cat_name(self.list.cat_id(plato)), "Dialogues")
        self.right_click(plato)["Move into"].items["     Prose"]()
        self.settle()
        self.assertEqual(self.tree.parent(plato), prose)
        self.answer = "Early"
        self.right_click(plato)["New category inside…"]()
        early = self.lib.find_category("Early", self.list.cat_id(plato))
        self.assertIsNotNone(early)

        self.right_click(plato)["Delete category…"]()       # what's in it moves up, and no text is lost
        self.settle()
        self.assertIn("Its 2 texts and 1 category move up into Prose.", self.asked[-1])
        self.assertEqual(self.lib.category_parent(early), self.list.cat_id(prose))
        self.assertEqual(set(self.lib.category_of().values()), {self.list.cat_id(prose)})
        self.assertEqual(len(self.lib.works()), 4)

    def test_the_menu_below_the_list(self):
        self.answer = "Poetry"
        items = self.right_click(None)
        self.assertEqual(list(items), ["New category…"])
        items["New category…"]()
        self.settle()
        poetry = self.lib.find_category("Poetry", 0)
        self.assertEqual(self.page.selected, f"cat:{poetry}")
        self.right_click(None)["Fold all"]()
        self.assertTrue(all(c["collapsed"] for c in self.lib.categories()))

    def test_removing_a_text(self):
        self.page.selected = ILIAD
        self.page.remove()
        self.settle()
        self.assertEqual(self.shown(), ["Gallic War", "Apology", "Republic"])
        self.assertIn("Your cards stay as they are", self.asked[-1])

    def test_texts_an_older_version_read_are_offered_again(self):
        """Until they have been: the Apology has section letters, and the Gallic War paragraphs without a number."""
        with self.lib.db as db:
            db.execute("UPDATE passages SET cite = '' WHERE urn = ?", (GAUL,))
            db.execute("UPDATE works SET parser = 3 WHERE urn = ?", (REPUBLIC,))
        self.lib.reload()
        self.page.refresh()
        self.settle()
        self.assertTrue(self.page.banner.winfo_manager())
        self.assertIn("Re-read 2 texts", self.page.banner_lbl.cget("text"))
        self.assertIn("missing line and section numbers and every section letter", self.page.banner_lbl.cget("text"))
        with mock.patch.object(self.page, "open_import") as again:
            self.page.banner_btn.command()
        self.assertEqual(sorted(again.call_args.kwargs["urns"]), sorted([APOLOGY, GAUL]))
        with self.lib.db as db:
            db.execute("UPDATE works SET parser = 3")
        self.lib.reload()
        self.page.refresh()
        self.assertFalse(self.page.banner.winfo_manager())
        for wrong, why in (({GAUL: "twice"}, "Scriptorium imported, to take out words that are there twice."),
                           ({GAUL: "twice", APOLOGY: "numbers"}, "imported, to get back missing line and section numbers, "
                                                                 "and to take out words that are there twice.")):
            self.lib._outdated = wrong
            self.page.refresh()
            self.settle()
            self.assertIn(why, self.page.banner_lbl.cget("text"))

    def wide(self, list_width: int) -> list[str]:
        """Make the window so wide that the list is this wide; the columns it shows then, all inside it."""
        for _ in range(12):             # (what's beside the list takes a share of the room)
            if abs(self.tree.winfo_width() - list_width) <= 1:
                break
            self.root.geometry(f"{self.root.winfo_width() + list_width - self.tree.winfo_width()}x700")
            self.settle()
        self.assertAlmostEqual(self.tree.winfo_width(), list_width, delta=2)
        shown = list(self.tree["displaycolumns"])
        total = sum(self.tree.column(c, "width") for c in shown) + (self.list._arrows_w if self.list.tree_col else 0)
        self.assertLessEqual(total, self.tree.winfo_width() + 2, "nothing is off the edge")
        return shown

    def test_a_narrow_list_leaves_columns_out_so_titles_can_be_read(self):
        self.root.maxsize(4000, 3000)
        every = [c[0] for c in self.list.COLUMNS]
        for categories in (False, True):
            if categories:
                self.category("Greek", APOLOGY, ILIAD)
            self.assertEqual(self.wide(1000), every)
            self.assertEqual(self.wide(850), [c for c in every if c != "running"], "Running text goes first")
            self.assertEqual(self.wide(770), [c for c in every if c not in ("running", "cards")], "then In cards")
            self.assertEqual(self.wide(690), ["author", "title", "level", "known", "finished"], "then Words")
            self.assertGreaterEqual(self.tree.column("title", "width"), 170)
            self.assertEqual(self.wide(460), ["author", "title", "level", "known"])
            self.assertGreaterEqual(self.tree.column("title", "width"), 130)
            self.assertEqual(self.wide(330), ["author", "title"], "next to no room")
            self.assertGreaterEqual(self.tree.column("title", "width"), 130)
            self.assertEqual(self.wide(1000), every, "and they come back")
            self.assertEqual(self.tree.column("author", "width"), 215)

    def test_the_panel_beside_the_list_narrows_and_still_shows_its_counts(self):
        self.root.maxsize(4000, 3000)
        u = self.page.details.unknown
        for window, narrowest, widest in ((1500, 440, 440), (925, 331, 439), (700, 330, 330), (1500, 440, 440)):
            self.root.geometry(f"{window}x700")
            self.settle()
            self.settle()
            self.assertTrue(narrowest <= self.page.details.detail.winfo_width() <= widest, window)
            self.assertLessEqual(sum(u.column(c, "width") for c in u["columns"]), u.winfo_width() + 2)

    def test_the_column_its_sorted_by_stays(self):
        self.root.maxsize(4000, 3000)
        self.wide(1000)
        self.list.sort_by("running")
        self.assertIn("running", self.wide(690))
        self.list.your_order()
        self.assertNotIn("running", list(self.tree["displaycolumns"]))

    def test_the_recommended_tab(self):
        self.page.show_tab("recommended")
        self.page.refresh()
        end = time.time() + 20
        while not (said := self.page.recommended.note.cget("text")) and time.time() < end:
            self.root.update()
        self.assertTrue(said)
        self.root.update()
        self.assertTrue(self.page.recommended.frame.winfo_ismapped())
        self.assertFalse(self.tree.winfo_ismapped())
        self.assertEqual(self.store.setting("library_tab"), "recommended")
        self.page.show_tab("texts")
        self.root.update()
        self.assertTrue(self.tree.winfo_ismapped())

    def test_a_pre_read_deck_for_a_text_that_isnt_selected(self):
        """As the Recommended tab makes one: of the text and the book it names."""
        self.tree.selection_set(APOLOGY)
        self.settle()
        self.assertEqual(self.page.selected, APOLOGY)
        with mock.patch.object(reader_dialogs, "PreReadDialog") as made:
            d = self.page.preread(ILIAD, "1")
            self.assertEqual(made.call_args.args[2]("1").deck, "Pre-read::Iliad::1")
        d.part.set.assert_called_once_with("1")
        d.choose_part.assert_called_once_with("1")

    def test_an_empty_library_offers_the_starter_texts(self):
        for urn in TEXTS:
            self.lib.delete_work(urn)
        self.page.refresh()
        self.settle()
        self.assertEqual([b.cget("text") for b in self.page.empty_btns.winfo_children()],
                         ["Import the Greek starter texts", "Import the Latin starter texts"])
        self.assertIn("Xenophon's Anabasis", self.page.empty_lbl.cget("text"))
        self.assertIn("Horace's Odes", self.page.empty_lbl.cget("text"))


if __name__ == "__main__":
    unittest.main()
