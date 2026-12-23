"""What's marked as finished (texts/finished.py), and the window for it, against small made-up texts in a temporary
folder.

Run with:  python -m unittest tests.test_finished -v

Small windows open while it runs, nearly see-through."""
import os
import tempfile
import tkinter as tk
import unittest
from unittest import mock

from scriptorium.core.store import Store
from scriptorium.texts.finished import Finished, covers, merged, percent
from scriptorium.texts.library import Library
from scriptorium.ui import finished_dialog, library_page
from tests.test_concordance import make_library
from tests.test_places_window import App

LAWS, PLAY = "urn:cts:greekLit:tlg0059.tlg034", "urn:cts:greekLit:tlg0006.tlg003"
TEXTS = {LAWS: ("Plato", "Laws", [("", "h", "ΝΟΜΟΙ")] + [(f"{b}.{n}", "p", "λόγος ἀγαθός. " * 5) for b in (1, 2) for n in range(1, 6)]),
         PLAY: ("Euripides", "Medea", [(str(n), "l", "λόγος " * 5) for n in range(1, 9)])}


class FinishedTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "library.db")
        make_library(path, TEXTS, [])
        self.library, self.store = Library(path), Store(":memory:")
        self.addCleanup(self.library.db.close)
        self.addCleanup(self.store.db.close)
        self.finished = Finished(self.store)

    def work(self, urn):
        return {**self.library.work(urn), "urn": urn}

    def mark(self, urn, first, last, now=1000.0):
        return self.finished.mark(self.work(urn), self.library.passages(urn), first, last, now)

    def test_parts_put_together(self):
        self.assertEqual(merged([(5, 7), (0, 2), (3, 3), (6, 9), (20, 21)]), [(0, 3), (5, 9), (20, 21)])
        self.assertTrue(covers([(0, 3), (5, 9)], 6, 9))
        self.assertFalse(covers([(0, 3), (5, 9)], 3, 5))

    def test_marking_and_taking_it_back(self):
        self.assertTrue(self.mark(LAWS, 0, 3))
        self.assertFalse(self.mark(LAWS, 1, 2))                                 # it was already
        self.mark(LAWS, 4, 5, now=2000.0)
        self.assertEqual(self.finished.spans(LAWS, 11), [(0, 5)])
        self.assertEqual(self.finished.when(LAWS, 0, 5), 2000.0)
        self.finished.unmark(self.work(LAWS), self.library.passages(LAWS), 2, 2)
        self.assertEqual(self.finished.spans(LAWS, 11), [(0, 1), (3, 5)])
        self.assertEqual(self.finished.texts(), {LAWS})

    def test_a_whole_text(self):
        self.mark(PLAY, 0, 7)
        self.assertTrue(self.finished.is_whole(PLAY, 8))
        self.assertTrue(self.finished.is_whole(PLAY, 20))                       # however long another copy of it is
        self.finished.unmark(self.work(PLAY), self.library.passages(PLAY), 3, 3)
        self.assertEqual(self.finished.spans(PLAY, 8), [(0, 2), (4, 7)])
        self.assertFalse(self.finished.is_whole(PLAY, 8))

    def test_how_much_of_it(self):
        self.mark(LAWS, 0, 5)
        self.assertEqual(self.finished.share(self.library, LAWS), 0.5)          # (the heading counts for nothing)
        spans = self.library.part_spans(LAWS)
        self.assertEqual(spans, {"1": (0, 5), "2": (6, 10)})
        self.assertEqual(self.finished.shares(self.library, LAWS, list(spans.values())), [1.0, 0.0])
        self.assertEqual(self.finished.share(self.library, PLAY), 0.0)
        self.assertEqual([percent(x) for x in (0, 0.001, 0.352, 0.999, 1)], ["0%", "1%", "35%", "99%", "100%"])

    # ---- texts that are read again
    def again(self, urn, rows, imported):
        """Another copy of a text."""
        with self.library.db as db:
            db.execute("DELETE FROM passages WHERE urn = ?", (urn,))
            db.executemany("INSERT INTO passages (urn, seq, cite, kind, text, toks) VALUES (?, ?, ?, ?, ?, '[]')",
                           [(urn, i, *row) for i, row in enumerate(rows)])
            db.execute("UPDATE works SET imported = ? WHERE urn = ?", (imported, urn))

    def test_it_goes_with_its_passages(self):
        self.mark(LAWS, 0, 5)
        self.mark(PLAY, 0, 7)
        rows = TEXTS[LAWS][2]
        self.again(LAWS, rows[:3] + [("1.2a", "p", "νέον τι.")] + rows[3:], 5.0)
        self.again(PLAY, TEXTS[PLAY][2] + [("9", "l", "νέον")], 5.0)
        self.finished.settle(self.library, {LAWS: lambda seq, letter: (seq + (seq > 2), letter)})
        self.assertEqual(self.finished.spans(LAWS, 12), [(0, 6)])
        self.assertTrue(self.finished.is_whole(PLAY, 9))

    def test_or_by_their_numbers(self):
        self.mark(LAWS, 6, 8)                                                   # 2.1 to 2.3
        rows = TEXTS[LAWS][2]
        self.again(LAWS, rows[1:], 5.0)                                         # without its heading
        self.finished.settle(self.library)
        self.assertEqual(self.finished.spans(LAWS, 10), [(5, 7)])

    def test_or_waits_for_a_copy_that_has_them(self):
        self.mark(LAWS, 6, 8)
        rows = TEXTS[LAWS][2]
        self.again(LAWS, rows[:6], 5.0)                                         # only its first book
        self.finished.settle(self.library)
        self.assertEqual(self.finished.spans(LAWS, 6), [])
        self.again(LAWS, rows, 6.0)
        self.finished.settle(self.library)
        self.assertEqual(self.finished.spans(LAWS, 11), [(6, 8)])

    def test_a_text_thats_busy_is_left(self):
        self.mark(LAWS, 6, 8)
        self.again(LAWS, TEXTS[LAWS][2][1:], 5.0)
        self.finished.settle(self.library, but=[LAWS])
        self.assertEqual(self.finished.spans(LAWS, 10), [(6, 8)])


class WindowTest(unittest.TestCase):
    """The window for it, and the Library page."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("1500x700")
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append(e)
        self.addCleanup(self.root.destroy)
        self.app = App(self.root, tmp.name, TEXTS)
        self.addCleanup(self.app.close)
        for name, instead in (("style_window", lambda top: top.attributes("-alpha", 0.02)),
                              ("bring_forward", lambda *a, **k: None)):
            p = mock.patch.object(finished_dialog, name, instead)
            p.start()
            self.addCleanup(p.stop)

    def test_the_window(self):
        d = finished_dialog.FinishedDialog(self.app, self.root, LAWS)
        rows = lambda: [d.tree.item(i, "values") for i in d.tree.get_children()]            # noqa: E731
        self.assertEqual(rows(), [("All of it", "–"), ("Laws 1", "–"), ("Laws 2", "–")])
        d.toggle("1")
        self.assertEqual(rows(), [("All of it", "50%"), ("Laws 1", "✓ Finished"), ("Laws 2", "–")])
        d.toggle("2")
        self.assertEqual(rows()[0], ("All of it", "✓ Finished"))
        d.toggle("1")
        self.assertEqual(rows(), [("All of it", "50%"), ("Laws 1", "–"), ("Laws 2", "✓ Finished")])
        self.assertEqual(self.app.told, ["reading"] * 3)
        d.toggle("")                                    # a click under the last row
        d.close()
        self.assertEqual(self.errors, [])

    def test_the_library_page(self):
        from types import SimpleNamespace as NS
        from scriptorium.texts.quotes import Quotes
        vars(self.app).update(quotes=Quotes(self.app.store), setup=None, import_job=None)
        with self.app.library.db as db:
            db.execute("UPDATE works SET edition = urn || '.perseus', source = 'greekLit', engine = 'lookup'")
        page = library_page.LibraryPage(NS(app=self.app, s=1.0, top=self.root, page="library", pages={}), self.root)
        page.frame.pack(fill="both", expand=True)
        page.refresh()
        for _ in range(30):
            self.root.update()
        page.list.tree.selection_set(LAWS)
        self.root.update()
        self.assertEqual(page.details.d_done.cget("text"), "You haven't finished any of it.")
        self.app.reading_changed = lambda by=None: page.reading_changed()
        d = page.mark_finished()
        d.toggle("1")
        self.assertEqual(page.details.d_done.cget("text"), "You've finished 50% of it: 1 of its 2 parts.")
        self.assertEqual(page.list.tree.set(LAWS, "finished"), "50%")
        d.toggle("whole")
        self.assertTrue(page.details.d_done.cget("text").startswith("✓ You finished it on"))
        self.assertEqual((page.list.tree.set(LAWS, "finished"), page.list.tree.set(LAWS, "title")), ("✓", "Laws  ✓"))
        d.toggle("whole")
        self.assertEqual((page.list.tree.set(LAWS, "finished"), page.list.tree.set(LAWS, "title")), ("", "Laws"))
        d.close()
        page.list.sort_by("finished")
        self.root.update()
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
