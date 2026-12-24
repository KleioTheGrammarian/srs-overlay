"""The rare words of a text (texts/rare.py) and the window that lists them. A small made-up library in a temporary folder.

Run with:  python -m unittest tests.test_rare_words -v

A small window opens while it runs, nearly see-through."""
import os
import sqlite3
import tempfile
import unittest
from collections import Counter
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.lang.languages import match_key
from scriptorium.texts import profiles
from scriptorium.texts.rare import Rare, rare_words
from scriptorium.ui import library_details, library_page, places_window, rare_words as window, word_profile
from tests.test_quotes_window import APOLOGY, GAUL, ILIAD, WindowTest


class RareTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = tmp.name

    def catalogue(self, words: dict, texts: dict):
        """A list of the catalogue's words: {word: how many texts have it}, {text: its words}."""
        db = sqlite3.connect(os.path.join(self.folder, "greek.db"))
        db.executescript(profiles.SCHEMA + ";")
        ids = {u: i for i, u in enumerate(words, 1)}
        db.executemany("INSERT INTO words VALUES (?, ?, ?)", [(ids[u], u, n) for u, n in words.items()])
        for urn, its in texts.items():
            db.execute("INSERT INTO texts VALUES (?, '', '', '', '', '', 9, 9, NULL, ?, ?)", (urn, *profiles.pack({ids[u]: 1 for u in its})))
        db.commit()
        db.close()

    def test_only_here_and_rare_anywhere(self):
        self.catalogue({"L:α": 150, "L:β": 3, "L:γ": 2, "L:δ": 1}, {ILIAD: ["L:α", "L:β", "L:δ"], **{f"urn:cts:greekLit:x{i}.y": [] for i in range(200)}})
        r = rare_words(ILIAD, Counter({"L:α": 9, "L:β": 2, "L:γ": 5, "L:δ": 4, "L:ε": 4}), [Counter({"L:α": 1, "L:γ": 1}), Counter({"L:α": 3})],
                       self.folder)
        self.assertEqual((r.others, r.out_of), (2, 200))                    # the text itself doesn't count among them
        self.assertEqual(r.only, [Rare("L:δ", 4, 0, 0), Rare("L:ε", 4, 0, 0), Rare("L:β", 2, 0, 2)])
        self.assertEqual(r.few, [Rare("L:δ", 4, 0, 0), Rare("L:ε", 4, 0, 0), Rare("L:γ", 5, 1, 2), Rare("L:β", 2, 0, 2)])

    def test_a_form_you_count_on_its_own_is_its_headword_here(self):
        self.catalogue({"L:α": 150}, {f"urn:cts:greekLit:x{i}.y": [] for i in range(200)})
        r = rare_words(ILIAD, Counter({"L:α": 1, "F:α|αν": 2, "F:β|βω": 1}), [Counter({"F:β|βη": 1})], self.folder)
        self.assertEqual((r.only, r.few), ([Rare("L:α", 3, 0, 150)], [Rare("L:β", 1, 1, 0)]))

    def test_with_nothing_to_compare_it_with(self):
        r = rare_words(ILIAD, Counter({"L:α": 9}), [], self.folder)
        self.assertEqual(r, ([], [], 0, 0))


class RareWordsWindowTest(WindowTest):
    def setUp(self):
        super().setUp()
        for m in (window, places_window, word_profile):
            for name in ("style_window", "bring_forward"):
                p = mock.patch.object(m, name, lambda top, *a: top.attributes("-alpha", 0.02))
                p.start()
                self.addCleanup(p.stop)
        p = mock.patch.object(type(self.app.vocab), "kind", lambda self, *a: "word")
        p.start()
        self.addCleanup(p.stop)
        self.page = library_page.LibraryPage(NS(app=self.app, s=1.0, top=self.root, page="library", pages={}), self.root)
        self.page.frame.pack(fill="both", expand=True)
        self.page.refresh()

    def open_it(self, urn):
        self.page.details.show(urn)
        w = self.page.rare_words()
        self.wait(lambda: w.rare is not None, "it never counts them")
        return w

    def test_the_lists(self):
        w = self.open_it(APOLOGY)
        self.assertIn("are in none of your 1 other Greek texts", w.said.cget("text"))
        words = {w.word(r): r.times for r in w.rare.only}
        self.assertEqual(words["λόγος"], 2)
        self.assertEqual(w.table.tree.set("0", "0"), w.word(w.rare.only[0]))
        w.table.tree.selection_set(str([w.word(r) for r in w.rows()].index("λόγος")))
        places = w.open_places()
        self.wait(lambda: not places.running, "the search never ends")
        self.assertEqual([p.urn for p in places.places], [APOLOGY] * 2)
        places.close()
        p = w.word_profile()
        self.assertEqual(p.key, match_key("λόγος"))
        p.close()
        w.show_tab("few")
        self.assertEqual(len(w.table.tree.get_children()), len(w.rare.few))
        w.top.destroy()

    def test_the_menu_in_its_details(self):
        self.page.details.show(APOLOGY)
        with mock.patch.object(library_details, "menu", self.menu):
            self.page.details.more()
            self.page.details.show("")
            self.page.details.more()
        usual = ["Rare words…", "Compare with another edition…", "Export with parses…", "Remove from library…"]
        both = ["Words Latin has too…", "Its models and echoes…"]               # (for those who study both languages)
        self.assertEqual([[x for x in m.items if x] for m in self.menus], [[usual[0], *both, *usual[1:]], usual])
        for what in ("Rare words…", "Compare with another edition…"):
            self.assertIsNone(self.menus[1].items[what]())                  # (no text chosen)

    def test_the_only_text_of_a_language(self):
        w = self.open_it(GAUL)
        self.assertIn("is your only Latin text", w.said.cget("text"))
        self.assertEqual((w.tab, w.rare.only), ("few", []))
        w.top.destroy()


if __name__ == "__main__":
    unittest.main()
