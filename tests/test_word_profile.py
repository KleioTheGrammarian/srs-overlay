"""How a word is used (texts/word_profile.py) and the window that says so, against small made-up libraries in a temporary
folder.

Run with:  python -m unittest tests.test_word_profile -v

A small window opens while it runs, nearly see-through."""
import os
import random
import sqlite3
import tempfile
import threading
import unittest
from collections import Counter
from unittest import mock

from scriptorium.lang.languages import match_key
from scriptorium.texts import profiles, word_profile
from scriptorium.texts.library import Library
from scriptorium.texts.parsed import Fixes, Parsed
from scriptorium.texts.search import Part, Query
from scriptorium.ui import places_window
from scriptorium.ui import word_profile as window
from tests.test_concordance import make_library
from tests.test_quotes_window import APOLOGY, WindowTest
from tests.test_search import CAESAR, HOMER, PLATO, WORDS, Base

LOGOS, LEGO = match_key("λόγος"), match_key("λέγω")


class ProfileTest(Base):
    def profile(self, key=LOGOS, lang="grc", fixes=Fixes(), **kw):
        return word_profile.profile(self.path, key, self.parsed(lang, fixes), folder=os.path.dirname(self.path), **kw)

    def test_who_uses_it_and_in_which_forms(self):
        p = self.profile()
        self.assertEqual([(u.urn, u.times, u.of) for u in p.uses], [(HOMER, 2, 12), (PLATO, 7, 86)])   # by how much of it
        self.assertEqual((p.times, p.texts, round(p.rate, 3)), (9, 2, round(10_000 * 9 / 98, 3)))
        self.assertEqual([(f.said, f.times, f.spelt) for f in p.forms], [
            ("nominative singular", 6, [("λόγος", 6)]), ("accusative singular", 2, [("λόγον", 2)]),
            ("genitive singular", 1, [("λόγου", 1)])])
        self.assertEqual(p.shares, [("Case", [("nominative", 6), ("accusative", 2), ("genitive", 1)])])
        self.assertEqual((p.listed, p.out_of, p.most), (0, 0, []))              # no list of the catalogue's there

    def test_your_corrections_count(self):
        genitive = "Case=Gen|Gender=Masc|Number=Sing"
        feats = WORDS["λόγος"][2]
        fixes = Fixes({}, {(PLATO, 2, 19): ("λέγω", "VERB")}, {(LOGOS, LOGOS, "NOUN", feats): ("NOUN", genitive)}, {})
        p = self.profile(fixes=fixes)
        self.assertEqual({f.said: f.times for f in p.forms}, {"genitive singular": 1 + 5, "accusative singular": 2})
        self.assertEqual((p.times, self.profile(LEGO, fixes=fixes).times), (8, self.profile(LEGO).times + 1))

    def test_stopping_and_a_word_no_text_has(self):
        stop = threading.Event()
        stop.set()
        self.assertIsNone(self.profile(stop=stop))
        p = self.profile("ξξξ")
        self.assertEqual((p.times, p.uses, p.forms, p.beside), (0, [], [], []))
        self.assertEqual(self.profile(match_key("ut"), "la").uses[0].urn, CAESAR)

    def test_likelihood(self):
        self.assertAlmostEqual(word_profile.likelihood(10, 100, 100, 1000), 0, places=6)
        self.assertGreater(word_profile.likelihood(30, 100, 100, 1000), word_profile.SURE)
        self.assertLess(word_profile.likelihood(1, 100, 300, 1000), 0)
        self.assertGreater(word_profile.likelihood(5, 100, 0, 1000), 20)

    def test_in_the_catalogue(self):
        folder = tempfile.mkdtemp(dir=os.path.dirname(self.path))
        db = sqlite3.connect(os.path.join(folder, "greek.db"))
        db.executescript(profiles.SCHEMA + ";")
        db.executemany("INSERT INTO words VALUES (?, ?, ?)", [(1, f"L:{LOGOS}", 2), (2, f"F:{LOGOS}|λόγου", 1), (3, "L:ὁ", 3)])
        for urn, author, sample, times in (("urn:cts:greekLit:a.b", "Aesop", 1000, {1: 4, 2: 1, 3: 9}),
                                           ("urn:cts:greekLit:c.d", "Bion", 100, {1: 3}), ("urn:cts:greekLit:e.f", "Dio", 100, {3: 7}),
                                           ("urn:cts:greekLit:g.h", "Euclid", 100, {1: 2})):
            db.execute("INSERT INTO texts VALUES (?, ?, 'Works', '', '', '', 100, ?, NULL, ?, ?)", (urn, author, sample, *profiles.pack(times)))
        db.commit()
        db.close()
        self.assertEqual(word_profile.in_catalogue("grc", LOGOS, folder), (3, 4, [("Bion", "Works", 300.0), ("Aesop", "Works", 50.0)]))
        self.assertEqual(word_profile.in_catalogue("grc", "ξξξ", folder), (0, 4, []))


class SeparateCountTest(unittest.TestCase):
    def test_words_with_it_against_a_plain_count(self):
        """Made-up texts in which δῶρον likes to be next to φέρω, counted once more in the plainest way."""
        r = random.Random(7)
        plain = ["ἀγαθος", "καλος", "σοφος", "κακος", "μεγας", "νεος", "παλαιος", "μικρος", "ἱερος", "ὀλιγος"]
        texts, sentences = {}, []
        for k in range(4):
            passages, last = [], []
            for i in range(40):
                for _ in range(3):
                    s = [r.choice(plain) for _ in range(r.randint(3, 14))]
                    if r.random() < .3:
                        at = r.randrange(len(s))
                        s[at:at] = ["δωρον", "φερω"] if r.random() < .6 else ["δωρον"]
                    last.append(" ".join(s) + ".")
                    sentences.append(s)
                passages.append((str(i + 1), "p", " ".join(last)))
                last = []
            texts[f"urn:cts:greekLit:x{k}.y"] = (f"Author {k}", "Works", passages)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "library.db")
        make_library(path, texts, [], {})
        lib = Library(path)
        self.addCleanup(lambda: lib.db.close())
        p = word_profile.profile(path, "δωρον", Parsed("grc", lib.lemmas(), lib.morphs(), None, Fixes()), folder=tmp.name)
        self.assertEqual(p.times, sum(s.count("δωρον") for s in sentences))
        together, near = Counter(), 0
        for s in sentences:
            if "δωρον" in s:
                at = s.index("δωρον")                       # (at most one in each)
                its = s[max(0, at - word_profile.NEAR):at] + s[at + 1:at + 1 + word_profile.NEAR]
                together.update(match_key(w) for w in its)
                near += len(its)
        whole = sum(map(len, sentences))
        everywhere = Counter(match_key(w) for s in sentences for w in s)
        self.assertEqual(p.beside[0].key, "φερω")
        for b in p.beside:
            self.assertEqual(b.times, together[b.key])
            self.assertAlmostEqual(b.chance, everywhere[b.key] * near / whole)
        sure = {k for k, n in together.items() if n >= word_profile.LEAST and word_profile.likelihood(
            n, near, everywhere[k] - n, whole - near) >= word_profile.SURE}
        self.assertEqual({b.key for b in p.beside}, sure)


class WindowOfItTest(WindowTest):
    def setUp(self):
        super().setUp()
        for m in (window, places_window):
            for name in ("style_window", "bring_forward"):
                p = mock.patch.object(m, name, lambda top, *a: top.attributes("-alpha", 0.02))
                p.start()
                self.addCleanup(p.stop)

    def open_it(self, lemma="λόγος"):
        w = window.WordProfile.show(self.app, lemma, match_key(lemma), self.root)
        self.wait(lambda: w.done, "it never stops counting")
        return w

    def test_its_lists_and_the_places_of_a_line(self):
        w = self.open_it()
        self.assertIn("2 times in 1 of your 2 Greek texts", w.said.cget("text"))
        self.assertEqual(w.query(), Query("grc", (Part("λόγος"),), scope=("text", APOLOGY)))
        places = w.open_places()
        self.wait(lambda: not places.running, "the search never ends")
        self.assertEqual(sum(places.counts.values()), 2)
        places.close()
        w.show_tab("forms")
        self.assertEqual(sum(f.times for f in w.profile.forms), 2)
        self.assertEqual(w.query().parts[0].text, "λόγος")
        w.show_tab("beside")
        self.assertIn("No word is near it", w.about.cget("text"))
        self.assertIsNone(w.query())
        self.assertIs(self.open_it(), w)
        w.close()

    def test_a_word_no_text_has_and_closing_it_early(self):
        w = self.open_it("ἵππος")
        self.assertIn("None of your Greek texts has it", w.said.cget("text"))
        self.assertIsNone(w.open_places())
        w.close()
        window.WordProfile.show(self.app, "λόγος", LOGOS, self.root).close()
        self.root.update()

    def test_from_the_reader_and_from_find_in_texts(self):
        with mock.patch.object(type(self.app.vocab), "kind", lambda self, *a: "word"):
            r = self.open(APOLOGY)
            items = self.right_click(r, "λόγος")
            label = next(x for x in items if x.endswith("is used: its profile"))
            items[label]()
        w = window.WordProfile._open["grc", LOGOS]
        w.close()
        places = places_window.PlacesWindow.show(self.app, f"L:{LOGOS}", self.root)
        w = places.word_profile()
        self.assertEqual((w.lemma, w.key), ("λόγος", LOGOS))
        w.close()
        places.close()


if __name__ == "__main__":
    unittest.main()
