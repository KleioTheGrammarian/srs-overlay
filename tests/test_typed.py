"""Answers you type (core/typed.py), a card's two sides (core/sides.py), and the words one is mixed up with
(core/mixups.py).

Run with:  python -m unittest tests.test_typed -v"""
import os
import tempfile
import unittest
from types import SimpleNamespace as NS

from scriptorium.core.mixups import alike, mixups
from scriptorium.core.sides import meaning_side, senses
from scriptorium.core.store import Store
from scriptorium.core.typed import (BLANK, CLOSE, NEARLY, NOT_SAID, RIGHT, WRONG, check, check_meaning, check_word,
                                    slips)
from scriptorium.core.vocab import Vocab, lemma_unit
from scriptorium.lang.languages import match_key


def unit(word):
    return lemma_unit(match_key(word))


class SidesTest(unittest.TestCase):
    def test_the_meanings_one_by_one(self):
        for side, said in (("to carry off, seize (+ gen.)", ["carry off", "seize"]), ("the king", ["king"]),
                           ("I say; I speak", ["say", "speak"]), ("1. word 2. speech", ["word", "speech"]),
                           ("well-born", ["well born"]), ("in + dat.", ["in"]), ("he/she loves", ["he", "loves"]),
                           ("not", ["not"]), ("I", ["i"]), ("", [])):
            with self.subTest(side):
                self.assertEqual(senses(side), said)

    def test_which_side_is_the_word(self):
        for front, back, word in (("λόγος, -ου, ὁ", "word", 0), ("word", "ὁ λόγος", 1), ("rēx, rēgis, m.", "king", 0),
                                  ("king", "rēx, rēgis, m.", 1)):
            with self.subTest(front):
                sides = (front, back)
                got = meaning_side(front, back, unit("λόγος" if "λ" in front + back else "rex"))
                self.assertEqual(got, (sides[word], sides[1 - word]))


class TypedTest(unittest.TestCase):
    def test_slips(self):
        for a, b, n in (("word", "word", 0), ("wrod", "word", 1), ("wor", "word", 1), ("cat", "horse", 3),
                        ("seise", "seize", 1), ("", "abc", 3), ("abcd", "abdc", 1)):
            self.assertEqual(slips(a, b), n, (a, b))

    def test_a_meaning(self):
        for typed, rating in (("word", RIGHT), ("the Word", RIGHT), ("Speech!", RIGHT), ("story, word", RIGHT),
                              ("acount", NEARLY), ("", BLANK), ("  ", BLANK), ("horse", NOT_SAID), ("reason", RIGHT)):
            with self.subTest(typed):
                self.assertEqual(check_meaning(typed, "word, speech; account", "reason, ground").rating, rating)
        self.assertEqual(check_meaning("carry", "to carry off").rating, NEARLY)
        self.assertEqual(check_meaning("to be able", "be able, can").rating, RIGHT)
        self.assertIsNone(check_meaning("something else", "used with the optative in wishes about the future").rating)

    def test_a_word_with_and_without_accents(self):
        for typed, with_them, without in (("λόγος", RIGHT, RIGHT), ("λογος", NEARLY, RIGHT), ("λόγοσ", RIGHT, RIGHT),
                                          ("Λόγος", RIGHT, RIGHT), ("lo/gos", RIGHT, RIGHT), ("logos", NEARLY, RIGHT),
                                          ("λόγον", CLOSE, CLOSE), ("ἵππος", WRONG, WRONG), ("", BLANK, BLANK)):
            with self.subTest(typed):
                self.assertEqual([check_word(typed, ["λόγος"], on, "grc").rating for on in (True, False)],
                                 [with_them, without])

    def test_what_nobody_types_never_counts(self):
        self.assertEqual(check_word("iuvenes", ["juvenēs"], True, "la").rating, RIGHT)
        self.assertEqual(check_word("μηδέν", ["μηδέν’"], True, "grc").rating, RIGHT)
        self.assertEqual(check_word("ἀλλ'", ["ἀλλ’"], True, "grc").rating, RIGHT)

    def test_the_right_word_in_another_form(self):
        said = check_word("ἵππος", ["ἵππου"], True, "grc", ("ἵππος",))
        self.assertEqual((said.rating, "ἵππου" in said.said), (CLOSE, True))

    def test_what_a_card_asks_for(self):
        """The meaning, or the word when English is in front; the form there, in a sentence with a gap."""
        lexicon = NS(gloss=lambda head: {"λόγος": "reckoning"}.get(head, ""))
        vocab = NS(units={1: unit("λόγος"), 2: unit("λόγος"), 3: unit("rex"), 4: ""}, lexicon=lexicon)

        def said(i, front, back, typed, gap=None):
            return check(NS(id=i, front=front, back=back, kind="word"), typed, vocab, True, gap).rating

        self.assertEqual(said(1, "ὁ λόγος", "word", "word"), RIGHT)
        self.assertEqual(said(1, "ὁ λόγος", "word", "reckoning"), RIGHT)
        self.assertEqual(said(2, "word", "ὁ λόγος, τοῦ λόγου", "λόγος"), RIGHT)
        self.assertEqual(said(3, "king", "rēx, rēgis, m.", "rex"), RIGHT)
        self.assertEqual(said(3, "rēx, rēgis, m.", "king", "king"), RIGHT)
        self.assertEqual(said(4, "in Athens", "ἐν ταῖς Ἀθήναις", "ἐν ταῖς Ἀθήναις"), RIGHT)
        self.assertEqual(said(4, "ἐν ταῖς Ἀθήναις", "in Athens", "in Athens"), RIGHT)
        gap = NS(word="λόγῳ", quote=NS(lang="grc"))
        self.assertEqual([said(1, "ὁ λόγος", "word", t, gap) for t in ("λόγῳ", "λόγος", "word")], [RIGHT, CLOSE, WRONG])


class MixupsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(os.path.join(tmp.name, "cards.db"))
        self.addCleanup(lambda: self.store.db.close())
        library = NS(available=True, stamp=1, engine=lambda: "test", lemma_keys=lambda: set(), lookup=lambda head: None)
        self.vocab = Vocab(self.store, library, NS())

    def add(self, front, back, seen=True, word=None):
        i = self.store.add(front, back)
        if word:
            self.store.set_words([(word, i)])
        if seen:
            self.store.q("UPDATE cards SET state = 'review', interval = 5 WHERE id = ?", (i,))
        self.store.version += 1
        return i

    def test_looks_like_it_or_means_the_same(self):
        me = self.add("ὥρα", "season, hour")
        seen = self.add("χώρα", "land, country")
        new = self.add("ὥρᾳ, θύρα", "door", seen=False)
        self.add("ἵππος", "horse")
        same = self.add("καιρός", "right time, season")
        self.add("hōra, -ae, f.", "hour, season", word="L:hora")            # another language's
        got = mixups(self.vocab, me)
        self.assertEqual([(m.card_id, m.looks) for m in got if m.card_id != new], [(seen, True), (same, False)])
        self.assertEqual((got[0].front, got[0].back), ("χώρα", "land, country"))
        self.assertEqual(len(mixups(self.vocab, me, 1)), 1)

    def test_words_you_have_seen_come_first(self):
        me = self.add("φέρω", "carry")
        new = self.add("φέρνω", "bring", seen=False)
        seen = self.add("φορέω", "carry, wear")
        self.assertEqual([m.card_id for m in mixups(self.vocab, me)], [seen, new])

    def test_a_card_that_isnt_a_word(self):
        self.assertEqual(mixups(self.vocab, self.add("ἐν ταῖς Ἀθήναις", "in Athens")), [])

    def test_how_alike(self):
        self.assertEqual(alike("λογοσ", "λογοσ"), 1.0)
        self.assertGreater(alike("αιρεω", "αιρω"), alike("αιρεω", "φερω"))


if __name__ == "__main__":
    unittest.main()
