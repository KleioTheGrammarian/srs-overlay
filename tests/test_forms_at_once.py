"""The tables of forms, asked by several threads at the same time: the window reads a word while a search, a word's profile or a
graph goes through the texts. Each has to get the answer to its own question.

Run with:  python -m unittest tests.test_forms_at_once -v"""
import os
import random
import sqlite3
import tempfile
import threading
import unittest

from scriptorium.lang.latin_morph import LatinMorph
from scriptorium.lang.lemmafix import Morph
from tests.tables import make_data

MANY = 3000                                             # words, each a headword of its own


class AtOnceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        make_data(self.dir)

    def ask(self, find, right: dict):
        """Ask for every word in four threads, each in an order of its own: what was answered wrongly."""
        wrong = []

        def go(seed: int):
            for word in random.Random(seed).sample(list(right), len(right)):
                try:
                    got = find(word)
                except Exception as e:                  # noqa: BLE001  (that's wrong too)
                    got = repr(e)
                if got != right[word]:
                    wrong.append((word, got))
        threads = [threading.Thread(target=go, args=(n,)) for n in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return wrong

    def test_greek(self):
        path = os.path.join(self.dir, "morph.db")
        db = sqlite3.connect(path)
        words = {"λ" + "".join("αεηιουω"[(n // 7 ** k) % 7] for k in range(5)): n for n in range(MANY)}
        db.executemany("INSERT INTO forms(key, bare, lemma, tag) VALUES(?,?,?,?)",
                       [(w, w, f"λ{n}", f"n-s---mn{n}") for w, n in words.items()])
        db.commit()
        db.close()
        morph = Morph(path)
        self.addCleanup(lambda: morph.db.close())
        self.assertEqual(self.ask(lambda w: morph.analyses(w, True), {w: [(f"λ{n}", f"n-s---mn{n}")] for w, n in words.items()}), [])

    def test_latin(self):
        path = os.path.join(self.dir, "latin.db")
        stems = ["b" + "".join("aeioubcd"[(n // 8 ** k) % 8] for k in range(4)) for n in range(MANY)]
        db = sqlite3.connect(path)
        db.executemany("INSERT INTO wh_stems(stem, n, entry) VALUES(?,?,?)", [(w, n, n + 10 ** 6) for n, w in enumerate(stems)])
        db.executemany("INSERT INTO wh_entries(id, lemma, pos, which, var, info, freq, meaning) VALUES(?,?,?,?,?,?,?,?)",
                       [(n + 10 ** 6, w, "N", 1, 1, "", 1, str(n)) for n, w in enumerate(stems)])
        db.commit()
        db.close()
        morph = LatinMorph(path)
        self.addCleanup(lambda: morph.db.close())
        right = {w: (sorted(morph._stem(w)), str(n)) for n, w in enumerate(stems)}
        again = LatinMorph(path)
        self.addCleanup(lambda: again.db.close())
        self.assertEqual(self.ask(lambda w: (sorted(again._stem(w)), again._entry(again._stem(w)[-1][1]).meaning), right), [])


if __name__ == "__main__":
    unittest.main()
