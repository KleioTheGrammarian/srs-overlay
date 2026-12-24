"""Cards → Find in texts: the window, the jump into the reader and the button, against a
small made-up library and cards in a temporary folder. Nothing real is read or written,
the clipboard included (copying is caught before it gets there).

Run with:  python -m unittest tests.test_places_window -v

Small windows open while it runs, nearly see-through."""
import os
import tempfile
import time
import tkinter as tk
import unittest
from types import SimpleNamespace

from scriptorium.core.reading import ReadingLog
from scriptorium.core.store import Store
from scriptorium.core.vocab import Vocab, lemma_unit
from scriptorium.forms.words import Forms
from scriptorium.lang.languages import match_key
from scriptorium.texts.cutouts import Cutouts
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.finished import Finished
from scriptorium.texts.library import Library
from scriptorium.texts.notes import Notes
from scriptorium.ui import cards_page, manager, places_window, reader
from scriptorium.ui.places_window import PlacesWindow
from tests.computers import alone
from tests.test_concordance import make_library

URN = "urn:cts:greekLit:tlg0059.tlg030"
FILLER = "ἀγαθὸς ἀνήρ. " * 30                   # 390 letters: about eight paragraphs a page
PARAS = [(f"{300 + i}a", "p", FILLER) for i in range(12)] + [("339a", "p", "ὁ λόγος ἐστὶ καλός.")] + \
        [(f"{340 + i}a", "p", FILLER) for i in range(8)] + [("360a", "p", "καὶ λόγον λέγει.")]
TEXTS = {URN: ("Plato", "Republic", [("", "h", "ΠΟΛΙΤΕΙΑ")] + PARAS)}
WORD = lemma_unit(match_key("λόγος"))


class App:
    """What the window, the reader and the card editor use of the app."""

    def __init__(self, root, folder, texts=TEXTS):
        self.root, self.scale, self.dir = root, 1.0, folder
        if texts:
            make_library(os.path.join(folder, "library.db"), texts, [])
        self.library = Library(os.path.join(folder, "library.db"))
        self.store = Store(os.path.join(folder, "cards.db"))
        self.cutouts, self.notes, self.finished = Cutouts(self.store), Notes(self.store), Finished(self.store)
        self.reading = ReadingLog(self.store)
        self.lexicon = Lexicon(os.path.join(folder, "lexicon.db"))      # no dictionaries
        self.forms = Forms(self.lexicon)
        self.vocab = Vocab(self.store, self.library, self.lexicon)
        self.readers = {}
        self.keeper = alone()
        self.manuscript_window = None
        self.model_ok = {"grc": False, "la": False}
        self.opened = []

    def changed(self):
        self.store.version += 1

    def notes_changed(self, by=None):
        self.told = getattr(self, "told", []) + ["notes"]

    def reading_changed(self, by=None):
        self.told = getattr(self, "told", []) + ["reading"]

    def open_reader(self, urn):
        self.opened.append(urn)
        r = self.readers.get(urn)
        if r and r.top.winfo_exists():
            return r
        r = self.readers[urn] = reader.Reader(self, urn)
        return r

    def close(self):
        for r in list(self.readers.values()):
            r.close()
        if self.library.db is not None:
            self.library.db.close()
        self.store.db.close()


class PlacesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = (reader.style_window, reader.bring_forward, places_window.style_window,
                     places_window.bring_forward)
        faint = lambda top: top.attributes("-alpha", 0.02)          # there, but barely seen
        reader.style_window = places_window.style_window = faint
        reader.bring_forward = places_window.bring_forward = lambda *a, **k: None
        cls.root = tk.Tk()
        cls.root.withdraw()
        cls.errors = []
        cls.root.report_callback_exception = lambda *e: cls.errors.append(e)

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()
        (reader.style_window, reader.bring_forward, places_window.style_window,
         places_window.bring_forward) = cls.saved

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.app = App(self.root, self.dir.name)
        self.errors.clear()
        self.windows = []

    def tearDown(self):
        for w in self.windows:
            if w.top.winfo_exists():
                w.close()
        self.app.close()
        self.root.update()
        self.assertEqual(self.errors, [], "an error in a window")
        self.dir.cleanup()

    def open(self, unit=WORD):
        w = PlacesWindow.show(self.app, unit, self.root)
        self.windows.append(w)
        return self.wait(w)

    def wait(self, w):
        end = time.time() + 20
        while time.time() < end and (w.running or not w.top.winfo_exists()):
            self.root.update()
            time.sleep(0.01)
        self.root.update()
        self.assertFalse(w.running, "the search finished")
        return w

    def rows(self, w):
        return [tuple(w.tree.item(i, "values")) for i in w.tree.get_children()]

    def test_the_window_lists_each_sentence_with_the_word_in_brackets(self):
        w = self.open()
        self.assertEqual(w.top.title(), "λόγος in your texts")
        self.assertEqual(self.rows(w), [("Plato, Republic 339a", "ὁ [λόγος] ἐστὶ καλός."),
                                        ("Plato, Republic 360a", "καὶ [λόγον] λέγει.")])
        self.assertEqual(w.count_lbl.cget("text"), "2 places in 1 text")
        self.assertEqual(list(w.combo.cget("values")), ["All texts (2)", "Plato, Republic (2)"])
        self.assertEqual(w.tree.selection(), ("0",), "the first is selected")
        shown = w.preview.get("1.0", "end-1c")
        self.assertEqual(shown, "ὁ [λόγος] ἐστὶ καλός.\nPlato, Republic 339a")
        self.assertEqual(w.preview.get(*w.preview.tag_ranges("w")), "[λόγος]")
        self.assertIs(PlacesWindow.show(self.app, WORD, self.root), w, "the same word: the same window")
        w.combo.current(1)                              # just one text: the same here
        w._scope_chosen()
        self.wait(w)
        self.assertEqual(len(self.rows(w)), 2)
        self.assertEqual(w.count_lbl.cget("text"), "2 places in Plato, Republic")

    def test_copying(self):
        w = self.open()
        got = []
        w.top.clipboard_clear = got.clear              # never the real clipboard
        w.top.clipboard_append = got.append
        w.copy()
        self.assertEqual(got, ["ὁ [λόγος] ἐστὶ καλός."])
        w.tree.selection_set(("0", "1"))
        w.copy("plain")
        self.assertEqual(got, ["ὁ λόγος ἐστὶ καλός.\nκαὶ λόγον λέγει."])
        w.copy("cited")
        self.assertEqual(got, ["ὁ [λόγος] ἐστὶ καλός. — Plato, Republic 339a\n"
                               "καὶ [λόγον] λέγει. — Plato, Republic 360a"])
        self.assertEqual(w.note.cget("text"), "Copied 2 sentences.")

    def test_opening_a_sentence_turns_the_reader_to_the_word(self):
        w = self.open()
        lib = self.app.library
        self.assertEqual(lib.position(URN), 0)
        p = w.places[0]
        w.open(p)
        self.root.update()
        r = self.app.readers[URN]
        self.assertGreater(r.page, 0, "the word isn't on the first page")
        a, b = r.pages[r.page]
        self.assertTrue(a <= p.pidx < b)
        self.assertEqual((r.sel["pidx"], r.sel["start"], r.sel["form"]), (p.pidx, p.start, "λόγος"))
        self.assertEqual(r.text.get(*r.text.tag_ranges("selw")), "λόγος", "selected as if clicked")
        self.assertEqual(r.context(r.sel)[0], w.places[0].sentence, "the reader's Copy sentence agrees")
        self.assertEqual(lib.position(URN), 0, "your place in the text hasn't moved")
        w.open(w.places[1])                             # the reader is open: the same one turns
        self.root.update()
        self.assertIs(self.app.readers[URN], r)
        self.assertEqual(r.sel["form"], "λόγον")
        r.close()
        self.assertEqual(lib.position(URN), 0, "closing keeps your place, not the jump's")

        w.open(w.places[0])
        self.root.update()
        r = self.app.readers[URN]
        r.show_page(r.page + 1)                         # you turn a page from there: that's your place
        turned = r.page
        self.assertEqual(lib.position(URN), turned)
        r.close()
        self.assertEqual(lib.position(URN), turned)

    def test_a_form_that_is_nowhere(self):
        w = self.open(lemma_unit(match_key("θάλασσα")))
        self.assertEqual(self.rows(w), [])
        self.assertEqual(w.count_lbl.cget("text"), "θάλασσα isn't in any of your texts.")
        self.assertEqual(w.empty.cget("text"), "Not found in your texts.")
        self.assertEqual(str(w.combo.cget("state")), "disabled")


class EditorButtonTest(unittest.TestCase):
    """The Find in texts button in the Cards page's editor."""

    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.shown = []
        self.saved = PlacesWindow.show
        PlacesWindow.show = classmethod(lambda cls, app, unit, parent=None: self.shown.append(unit))

    def tearDown(self):
        PlacesWindow.show = self.saved
        self.app.close()
        self.dir.cleanup()

    def editor(self, texts=TEXTS):
        self.app = App(self.root, self.dir.name, texts)
        page = SimpleNamespace(app=self.app, s=1.0, delete=lambda: None, mgr=SimpleNamespace(top=self.root))
        frame = tk.Frame(self.root)
        return cards_page.Editor(page, frame)

    def test_a_word_card(self):
        ed = self.editor()
        card = self.app.store.add("λόγος, -ου, ὁ", "word")
        ed.load([card])
        self.assertEqual(ed.find_unit, WORD)
        self.assertEqual(ed.find_btn.cget("fg"), manager.TEXT)
        ed.find_in_texts()
        self.assertEqual(self.shown, [WORD])

    def test_a_card_that_isnt_one_word(self):
        ed = self.editor()
        card = self.app.store.add("hello", "a greeting")
        ed.load([card])
        self.assertEqual(ed.find_unit, "")
        self.assertEqual(ed.find_btn.cget("fg"), manager.MUTED)
        ed.find_in_texts()
        self.assertEqual(self.shown, [], "greyed out: nothing opens")
        self.assertEqual(ed.find_note.winfo_manager(), "pack", "it says why")
        self.assertIn("isn't one Greek or Latin word", ed.find_note.cget("text"))
        word = self.app.store.add("λόγος", "word")
        ed.load([word])
        self.assertEqual(ed.find_note.winfo_manager(), "", "a word card: the reason goes")

    def test_no_texts_yet(self):
        ed = self.editor(texts=None)
        card = self.app.store.add("λόγος", "word")
        ed.load([card])
        self.assertEqual(ed.find_unit, "")
        self.assertIn("Import a text", ed.find_why)


if __name__ == "__main__":
    unittest.main()
