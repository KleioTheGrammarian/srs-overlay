"""A text that's read again and has more in it than before: your place in it, the headwords you chose for single words,
and where you stopped typing, follow what they were at (texts/moves.py, core/carry.py, importing/writer.py).

Run with:  python -m unittest tests.test_moves -v"""
import contextlib
import json
import os
import tempfile
import unittest

from scriptorium.core.carry import carry_over
from scriptorium.core.store import Store
from scriptorium.importing.writer import LibraryWriter
from scriptorium.texts.library import Library
from scriptorium.texts.moves import moves, now_at, page_now

MEDEA = "urn:cts:greekLit:tlg0006.tlg003"


def play(*parts) -> list:
    """Lines of a play, from [(first, last)]: each says its own number in letters, so that no two are the same."""
    name = "αβγδεζηθικ"
    return [(str(n), "l", " ".join(name[int(c)] * 3 for c in str(n))) for a, b in parts for n in range(a, b + 1)]


def passages(rows) -> list:
    """As Library.passages() has them."""
    return [(i, *row, []) for i, row in enumerate(rows)]


OLD, NEW = play((1, 100), (151, 200)), play((1, 200))           # (an older version left out 101–150)


class MovesTest(unittest.TestCase):
    def test_lines_that_were_missing(self):
        runs = moves(passages(OLD), passages(NEW))
        self.assertEqual(runs, [(0, 100, 0, 0), (100, 50, 150, 0)])
        self.assertEqual([now_at(runs, 3, 2), now_at(runs, 100), now_at(runs, 149)], [(3, 2), (150, 0), (199, 0)])
        self.assertIsNone(now_at(runs, 150))

    def test_a_page_is_where_its_top_is_now(self):
        old, new = passages(OLD), passages(NEW)             # 45 lines a page: 1, 46, 91 (then 151 in the old one), …
        runs = moves(old, new)
        self.assertEqual([page_now(old, new, runs, n) for n in range(4)], [0, 1, 2, 4])
        self.assertEqual(page_now(old, new, runs, 99), 4)                   # past the end: the last one
        self.assertEqual(page_now(old, passages([("1", "l", "ἄλλο τι")]), [], 2), 0)    # nothing of it is there now

    def test_passages_that_are_one_now(self):
        """A verse of the Gospel that a quotation had broken up."""
        old = passages([("1.22", "p", "εἶπαν αὐτῷ"), ("1.23", "p", "ἔφη"), ("", "l", "Ἐγὼ φωνὴ βοῶντος"),
                        ("1.24", "p", "καὶ ἀπεσταλμένοι")])
        new = passages([("1.22", "p", "εἶπαν αὐτῷ"), ("1.23", "p", "ἔφη Ἐγὼ φωνὴ βοῶντος"), ("1.24", "p", "καὶ ἀπεσταλμένοι")])
        runs = moves(old, new)
        self.assertEqual([now_at(runs, k, 1) for k in range(4)], [(0, 1), (1, 1), (1, 5), (2, 1)])

    def test_one_whose_words_changed_is_where_its_number_is(self):
        old = passages([("1", "p", "ἓν δύο"), ("2", "p", "λαοὶπολλοὶ ἦσαν"), ("3", "p", "τρία")])
        new = passages([("pr", "p", "πρόλογος"), ("1", "p", "ἓν δύο"), ("2", "p", "λαοὶ πολλοὶ ἦσαν"), ("3", "p", "τρία")])
        self.assertEqual([now_at(moves(old, new), k) for k in range(3)], [(1, 0), (2, 0), (3, 0)])


class ReadAgainTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "library.db")
        self.store = Store(os.path.join(tmp.name, "cards.db"))
        self.addCleanup(self.store.db.close)
        self.read(OLD)
        self.lib = Library(self.path)
        self.addCleanup(lambda: self.lib.db.close())

    def read(self, rows):
        """What the import tool does with a text."""
        writer = LibraryWriter(self.path)
        with contextlib.closing(writer.db):
            words = [[(i, i + 3, text[i:i + 3], text[i:i + 3], "NOUN", "") for i in range(0, len(text), 4)]
                     for _, _, text in rows]
            writer.save_work(MEDEA, {"author": "Euripides", "title": "Medea"}, "grc2", "perseus", rows, words, "lookup")

    def read_again(self, rows=NEW):
        """It's imported again, and then the app looks at the library again."""
        self.read(rows)
        self.lib.reload()
        carry_over(self.store, self.lib)

    def fix(self, seq: int, start: int, lemma: str, urn: str = MEDEA):
        form = OLD[seq][2][start:start + 3]
        self.store.set_lemma_fix(form, form, lemma, "NOUN", urn=urn, seq=seq, start=start)

    def fixes(self) -> dict:
        return {f["lemma"]: (f["seq"], f["start"]) for f in self.store.lemma_fixes() if f["urn"]}

    def test_what_you_did_in_it_follows(self):
        self.lib.set_position(MEDEA, 3)                                     # from 186
        self.fix(1, 0, "before")
        self.fix(100, 4, "after")                                           # (the second word of 151)
        self.fix(148, 8, "end")
        self.store.set_lemma_fix("ααα", "ααα", "everywhere", "NOUN")
        self.store.set_setting("mnemotype_places", json.dumps({MEDEA: [120, 2], "another": [120, 2]}))
        self.read_again()
        self.assertEqual(self.lib.position(MEDEA), 4)                       # 181 to 200
        self.assertEqual(self.fixes(), {"before": (1, 0), "after": (150, 4), "end": (198, 8)})
        self.assertEqual(len(self.store.lemma_fixes()), 4)
        self.assertEqual(json.loads(self.store.setting("mnemotype_places")), {MEDEA: [170, 2], "another": [120, 2]})
        self.assertEqual(self.lib.moved(), {})
        carry_over(self.store, self.lib)                                    # once is enough
        self.assertEqual(self.fixes()["after"], (150, 4))

    def test_your_parses_follow_too(self):
        for seq, start, case in ((1, 0, "Gen"), (100, 4, "Dat")):
            form = OLD[seq][2][start:start + 3]
            self.store.set_parse_fix(form, form, ("NOUN", f"Case={case}"), urn=MEDEA, seq=seq, start=start)
        self.store.set_parse_fix("ααα", "ααα", ("NOUN", "Case=Acc"), "NOUN Case=Nom")
        self.read_again()
        self.assertEqual({(f["feats"], f["was"]): (f["seq"], f["start"]) for f in self.store.parse_fixes()},
                         {("Case=Gen", ""): (1, 0), ("Case=Dat", ""): (150, 4), ("Case=Acc", "NOUN Case=Nom"): (-1, -1)})

    def test_your_parses_follow_a_headword_with_another_name(self):
        self.store.set_parse_fix("ααα", "ααα", ("NOUN", "Case=Acc"), "NOUN Case=Nom")
        self.store.set_parse_fix("βββ", "ααα", ("NOUN", "Case=Acc"), urn=MEDEA, seq=1, start=0)
        self.store.rekey_lemma_fixes([("ααα", "ωωω")])
        self.assertEqual(sorted((f["form_key"], f["lemma_key"], f["urn"]) for f in self.store.parse_fixes()),
                         [("ααα", "ααα", ""), ("ααα", "ωωω", ""), ("βββ", "ωωω", MEDEA)])

    def test_a_word_that_is_gone_loses_its_headword(self):
        self.fix(100, 4, "after")
        self.read_again([r for r in NEW if r[0] != "151"])
        self.assertEqual(self.fixes(), {})

    def test_read_twice_before_the_app_looks(self):
        self.fix(100, 4, "after")
        self.read(NEW)
        self.assertEqual(len(self.lib.moved()[MEDEA]), 1)
        self.read_again([("", "h", "ΜΗΔΕΙΑ"), *NEW])
        self.assertEqual(self.fixes(), {"after": (151, 4)})

    def test_the_same_text_moves_nothing(self):
        self.fix(100, 4, "after")
        version = self.store.version
        self.lib.set_position(MEDEA, 2)
        self.read(OLD)
        self.lib.reload()
        self.assertEqual((self.lib.moved(), self.lib.position(MEDEA)), ({}, 2))
        carry_over(self.store, self.lib)
        self.assertEqual((self.fixes(), self.store.version), ({"after": (100, 4)}, version))


if __name__ == "__main__":
    unittest.main()
