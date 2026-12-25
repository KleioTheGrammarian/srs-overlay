"""The Library page's Highlights tab, against small made-up texts in a temporary folder. Nothing real is read or written, the
clipboard included.

Run with:  python -m unittest tests.test_library_notes -v

Small windows open while it runs, nearly see-through."""
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.texts.notes import part_of
from scriptorium.ui import library_notes, library_page
from tests.test_library_page import FakeMenu
from tests.test_quotes_window import APOLOGY, GAUL, ILIAD, WindowTest

NOON = 1.7e9


class NotesTabTest(WindowTest):
    def setUp(self):
        super().setUp()
        self.notes, self.told = self.app.notes, []
        self.app.notes_changed = self.told.append
        self.sing = self.add(ILIAD, (1, 6), (1, 11), "pink", "imperative: he asks the goddess", NOON)
        self.wrath = self.add(ILIAD, (1, 0), (1, 5), "yellow", "", NOON + 60)
        self.word = self.add(APOLOGY, (0, 0), (0, 12), "green", "what's a λόγος?", NOON + 120)
        self.gaul = self.add(GAUL, (0, 0), (0, 6), "yellow", "", NOON - 60)
        for name in ("messagebox", "menu"):
            p = mock.patch.object(library_notes, name, self.box() if name == "messagebox" else self.menu)
            p.start()
            self.addCleanup(p.stop)
        mgr = NS(app=self.app, s=1.0, top=self.root, page="library", pages={}, show_page=lambda *a, **k: None)
        self.page = library_page.LibraryPage(mgr, self.root)
        self.page.frame.pack(fill="both", expand=True)
        self.page.show_tab("notes")
        self.tab, self.tree = self.page.notes, self.page.notes.tree
        self.root.update()

    def box(self):
        def say(title, text, **_):
            self.asked.append(text)
            return self.yes
        return NS(askyesno=say)

    def menu(self, *_):
        self.menus.append(FakeMenu())
        return self.menus[-1]

    def add(self, urn, first, last, color, text, now):
        lib = self.app.library
        passages = lib.passages(urn)
        part = part_of(passages, lib.sections(urn), first, last, lib.lemmas())
        return self.notes.add({**lib.work(urn), "urn": urn}, passages, part, color, text, now)

    def rows(self) -> dict:
        t = self.tree
        return {t.item(u, "text"): [t.set(n, "words") for n in t.get_children(u)] for u in t.get_children()}

    def choose(self, note):
        self.tree.selection_set(str(note.id))
        self.root.update()

    def test_the_list(self):
        self.assertEqual(self.rows(), {"Plato, Apology": ["ὁ λόγος ἐστὶ"], "Homer, Iliad": ["μῆνιν", "ἄειδε"],
                                       "Caesar, Gallic War": ["Gallia"]})      # the texts by their latest, the notes in order
        self.assertEqual(self.tree.set(ILIAD, "words"), "2 highlights, 1 with a note")
        self.assertEqual(self.tree.set(str(self.sing.id), "note"), "imperative: he asks the goddess")
        self.assertEqual(self.page.tab_chips["notes"].cget("text"), "Highlights · 4")
        self.assertIn("4 highlights, 2 with a note", self.tab.sub.texts)

    def test_searching_and_filters(self):
        def search(text):
            self.tab.search.delete(0, "end")
            self.tab.search._ph = False
            self.tab.search.insert(0, text)
            self.tab.refresh()
            return self.rows()
        self.assertEqual(search("goddess"), {"Homer, Iliad": ["ἄειδε"]})
        self.assertEqual(search("λογος"), {"Plato, Apology": ["ὁ λόγος ἐστὶ"]})
        self.assertEqual(search("nothing like it"), {})
        self.assertTrue(self.tab.empty.winfo_manager())
        self.tab.clear_filters()
        self.assertEqual(len(self.tab.shown), 4)
        self.tab.color_box.current(1)
        self.tab.refresh()
        self.assertEqual(self.rows(), {"Homer, Iliad": ["μῆνιν"], "Caesar, Gallic War": ["Gallia"]})
        self.tab.kind_box.current(1)
        self.tab.refresh()
        self.assertEqual(self.rows(), {})
        self.tab.clear_filters()
        self.tab.set_lang("la")
        self.assertEqual(list(self.rows()), ["Caesar, Gallic War"])
        self.assertEqual(self.tab.text_box.cget("values"), ("Any text", "Caesar, Gallic War"))

    def test_changing_one(self):
        self.choose(self.wrath)
        d = self.tab.details
        self.assertEqual((d.title.cget("text"), d.words.get("1.0", "end-1c")), ("Homer, Iliad", "μῆνιν"))
        d.writing.text.insert("1.0", "the first word")
        d.writing.save()
        self.assertEqual(self.notes.get(self.wrath.id).text, "the first word")
        self.assertEqual(self.tree.set(str(self.wrath.id), "note"), "the first word")
        self.tab.recolor("blue")
        self.assertEqual(self.notes.get(self.wrath.id).color, "blue")
        self.assertEqual(self.told, [self.page, self.page])
        d.writing.text.insert("end", "!")
        self.choose(self.sing)                              # going on to another saves it
        self.assertEqual(self.notes.get(self.wrath.id).text, "the first word!")
        self.assertEqual(d.writing.written, "imperative: he asks the goddess")

    def test_one_thats_open_in_the_reader_too(self):
        self.app.notes_changed = lambda by=None: (self.page.notes_changed() if by is not self.page else
                                                  [r.notes.changed_elsewhere() for r in self.app.readers.values()])
        self.choose(self.sing)
        self.tab.open_note()
        r = self.app.readers[ILIAD]
        self.wait(lambda: r.text.bbox("1.0"), "the reader never shows its text")
        self.assertEqual((r.sel["form"], r.notes.box.writing.written), ("ἄειδε", "imperative: he asks the goddess"))
        self.tab.details.writing.put("")
        self.tab.details.writing._had = "x"
        self.tab.details.writing.text.insert("1.0", "changed here")
        self.tab.details.writing.save()
        self.assertEqual(r.notes.box.writing.written, "changed here")
        r.notes.box.text.insert("end", " and there")
        r.notes.box.save()
        self.root.update()
        self.assertEqual(self.tab.details.writing.written, "changed here and there")
        r.close()

    def test_the_text_stays_put_in_a_narrow_reader(self):
        """The marks over a line of verse are never wider than the text, or it would slide sideways."""
        self.choose(self.sing)
        self.tab.open_note()
        r = self.app.readers[ILIAD]
        r.top.maxsize(4000, 4000)
        for width in (1300, *range(1062, 899, -9), 1100):
            r.top.geometry(f"{width}x688")
            self.wait(lambda: r.top.winfo_width() == width and r._resize_job is None, "it's never that wide")
            self.root.update()
            r.text.see("2.0 lineend")
            self.assertEqual(r.text.xview(), (0.0, 1.0), width)
        self.assertTrue(r.strips._scan_canvases)
        r.close()

    def test_removing(self):
        self.choose(self.wrath)
        self.tab.remove()                                   # nothing's written on it: nothing's asked
        self.assertEqual((self.asked, len(self.notes.all())), ([], 3))
        self.choose(self.sing)
        self.yes = False
        self.tab.remove()
        self.assertIn("imperative", self.asked[-1])
        self.yes = True
        self.tab.remove()
        self.assertEqual(sorted(self.rows()), ["Caesar, Gallic War", "Plato, Apology"])
        self.assertIsNone(self.tab.details.note)

    def test_a_text_thats_gone_and_words_that_are(self):
        self.app.store.db.execute("UPDATE notes SET lost = 1 WHERE id = ?", (self.sing.id,))
        self.tab.refresh()
        self.assertIn("(not found)", self.tree.item(str(self.sing.id), "text"))
        self.choose(self.sing)
        self.assertTrue(self.tab.details.lost.winfo_manager())
        self.app.library.db.execute("DELETE FROM works WHERE urn = ?", (GAUL,))
        self.app.library.db.commit()
        self.choose(self.gaul)
        self.assertFalse(self.tab.details.lost.winfo_manager())
        with mock.patch.object(self.page, "open_import") as again:
            self.tab.open_note()
        again.assert_called_once_with(urns=[GAUL])

    def test_copying(self):
        self.choose(self.sing)
        self.tab.copy()
        self.assertEqual(self.copied, [self.sing.quote.cited() + "\n\nimperative: he asks the goddess"])


if __name__ == "__main__":
    unittest.main()
