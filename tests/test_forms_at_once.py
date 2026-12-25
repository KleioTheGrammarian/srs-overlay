"""The tables of forms and the dictionaries, asked by several threads at the same time: the window reads a word while a search, a
word's profile, a drill or a graph goes through the texts. Each has to get the answer to its own question (lang/shared.py).

Run with:  python -m unittest tests.test_forms_at_once -v"""
import json
import os
import random
import sqlite3
import tempfile
import threading
import unittest
import zlib

from scriptorium.forms.greek import GreekForms
from scriptorium.forms.greek_heads import Heads
from scriptorium.forms.latin import LatinForms
from scriptorium.lang.languages import bare, match_key
from scriptorium.lang.latin_morph import LatinMorph
from scriptorium.lang.lemmafix import Morph
from scriptorium.lang.shared import Shared
from scriptorium.texts.across import Across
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

    def test_what_lsj_says(self):
        def runs(word: str, end: str) -> bytes:
            return zlib.compress(json.dumps([[word, "h"], [f", {end}, ", "f"], ["1.", "n"]]).encode())
        path = os.path.join(self.dir, "lexicon.db")
        words = {"μ" + "".join("αεηιουω"[(n // 7 ** k) % 7] for k in range(5)): f"{'βγδ'[n % 3]}{'αεο'[n // 3 % 3]}ς"
                 for n in range(MANY)}
        db = sqlite3.connect(path)
        db.executemany("INSERT INTO entries(dict, head, key, bare, forms, gloss, runs) VALUES('lsj', ?, ?, ?, '', '', ?)",
                       [(w, match_key(w), bare(w), runs(w, end)) for w, end in words.items()])
        db.execute("CREATE INDEX of_key ON entries(key)")
        db.commit()
        db.close()
        heads = Heads(path)
        self.addCleanup(heads.db.close)
        self.assertEqual(self.ask(heads.after, {w: [[end]] for w, end in words.items()}), [])

    def test_greek_forms(self):
        path = os.path.join(self.dir, "morph.db")
        words = {"ν" + "".join("αεηιουω"[(n // 7 ** k) % 7] for k in range(5)): n for n in range(MANY)}
        db = sqlite3.connect(path)
        db.executemany("INSERT INTO forms(key, bare, lemma, tag) VALUES(?,?,?,?)",
                       [(f"{w}σ", w, w, f"n-s---m{n}") for w, n in words.items()])
        db.execute("CREATE INDEX of_lemma ON forms(lemma)")
        db.commit()
        db.close()
        forms = GreekForms(path)
        self.addCleanup(forms.db.close)
        self.assertEqual(self.ask(lambda w: forms.known(w).by_tag, {w: forms.known(w).by_tag for w in words}), [])

    def test_latin_forms(self):
        path = os.path.join(self.dir, "latin.db")
        words = ["b" + "".join("aeioubcd"[(n // 8 ** k) % 8] for k in range(4)) for n in range(MANY)]
        db = sqlite3.connect(path)
        db.executemany("INSERT INTO core(key, head, rank, pos, card) VALUES(?,?,?,?,?)",
                       [(w, w, n, ("Noun", "Verb", "Adjective")[n % 3], f"{w}, {n}") for n, w in enumerate(words)])
        db.commit()
        db.close()
        forms = LatinForms(path)
        self.addCleanup(forms.db.close)
        self.assertEqual(self.ask(lambda w: (forms._usual(w), forms._rows(w)),
                                  {w: ("nva"[n % 3], [(w, f"{w}, {n}", "core")]) for n, w in enumerate(words)}), [])

    def test_from_greek_to_latin(self):
        across = Across()
        self.addCleanup(across.close)
        heads = [h for h, in across.db.execute("SELECT head FROM words WHERE lang='grc' ORDER BY id LIMIT 700")]

        def find(head: str):
            word = across.word(head)
            return word, across.links(word) if word else None
        self.assertEqual(self.ask(find, {h: find(h) for h in heads}), [])


class SharedTest(unittest.TestCase):
    def test_an_answer(self):
        db = Shared(sqlite3.connect(":memory:", check_same_thread=False))
        its = db.execute("SELECT 1, 2 UNION SELECT 3, ?", (4,))
        self.assertEqual((list(its), its.fetchall(), its.fetchone()), ([(1, 2), (3, 4)], [(1, 2), (3, 4)], (1, 2)))
        self.assertIsNone(db.execute("SELECT 1 WHERE 0").fetchone())
        with self.assertRaises(sqlite3.OperationalError):
            db.execute("SELECT nothing")
        self.assertEqual(db.execute("SELECT 5").fetchone(), (5,), "after a mistake the next one still has its turn")
        db.close()
        with self.assertRaises(sqlite3.ProgrammingError):
            db.execute("SELECT 1")


if __name__ == "__main__":
    unittest.main()
