"""Finding the part of a published translation that's of one sentence.

Run with:  python -m unittest tests.test_in_translation -v
"""
import os
import sys
import unittest
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.texts import in_translation
from scriptorium.texts.in_translation import Finder, Sentence, find, meaning, same_name, sounded, stem, words_of
from scriptorium.texts.numbering import Numbering
from scriptorium.texts.translations import Block, Lined, Mark, Translation

# Herodotus 4.187.3, in A. D. Godley's translation: its last sentence is what the Libyans say
LIBYANS = ("They say that this makes their children quite healthy. In fact, the Libyans are the healthiest of all men whom "
           "we know; whether it is because of this practice, I cannot say absolutely; but they certainly are healthy. When "
           "the children smart from the pain of the burning, the Libyans have found a remedy; they soothe them by "
           "applications of goats' urine. This is what the Libyans themselves say.")


def sentence(size: int, *glosses: str, names=()) -> Sentence:
    return Sentence(size, [m for g in glosses if (m := meaning(g))], frozenset(sounded(n) for n in names))


HERODOTUS = [
    sentence(210, "say, speak", "healthy, sound", "true, real", "all", "man", "know", "be able, can", "exactly", "say, speak",
             "healthy, sound", names=["Λίβυες"]),
    sentence(100, "burn", "child", "convulsion, spasm", "find out, discover", "remedy, cure", "he-goat", "urine", "pour",
             "deliver, rescue"),
    sentence(28, "say, speak", "say, speak", "self, same", names=["Λίβυες"])]


class Words(unittest.TestCase):
    def test_the_same_word(self):
        for a, b in (("soothes", "soothing"), ("said", "say"), ("children", "child"), ("stopped", "stop"), ("city", "cities"),
                     ("slew", "slain"), ("goats'", "goat"), ("king's", "kings")):
            self.assertEqual(stem(a), stem(b), (a, b))
        self.assertNotEqual(stem("ship"), stem("sheep"))

    def test_the_same_name(self):
        for a, b in (("Λίβυες", "Libyans"), ("Ἀθηναῖος", "Athenians"), ("Κῦρος", "Cyrus"), ("Ζεύς", "Zeus"),
                     ("Θουκυδίδης", "Thucydides"), ("Aenēās", "Aeneas"), ("Φοῖβος", "Phoebus"),
                     ("Εὔηνος", "Evenus")):
            self.assertTrue(same_name(sounded(a), sounded(b)), (a, b, sounded(a), sounded(b)))
        for a, b in (("Κῦρος", "Croesus"), ("Λίβυες", "Lydians"), ("Ἕκτωρ", "Helen")):
            self.assertFalse(same_name(sounded(a), sounded(b)), (a, b))

    def test_a_meaning_is_its_words(self):
        self.assertEqual(meaning("to say, speak (+ acc.); the word"), {stem("say"), stem("speak"), stem("word")})


class Finding(unittest.TestCase):
    def find(self, paragraphs, sentences, which):
        w = find(paragraphs, sentences, which, words_of(paragraphs))
        if w is None:
            return None
        (i, a), (j, b) = w.start, w.end
        return " / ".join(t[a if k == i else 0:b if k == j else None] for k, t in enumerate(paragraphs) if i <= k <= j)

    def test_the_last_of_a_section(self):
        self.assertEqual(self.find([LIBYANS], HERODOTUS, 2), "This is what the Libyans themselves say.")
        self.assertEqual(self.find([LIBYANS], HERODOTUS, 1), LIBYANS[LIBYANS.index("When the"):LIBYANS.index(" This is what")])

    def test_two_of_the_originals_can_be_one_sentence_in_english(self):
        english = ["The king came to the river, and his army was with him; but the enemy fled."]
        its = [sentence(40, "king", "come", "river", "army"), sentence(20, "enemy", "flee")]
        self.assertEqual(self.find(english, its, 1), "but the enemy fled.")

    def test_it_goes_on_from_line_to_line(self):
        english = ["Sing, goddess, of the anger", "of Achilles. Many souls it sent", "down to Hades."]
        its = [sentence(30, "sing", "goddess", "anger", names=["Ἀχιλλεύς"]),
               sentence(33, "many", "soul", "send", names=["Ἅιδης"])]
        self.assertEqual(self.find(english, its, 1), "Many souls it sent / down to Hades.")

    def test_who_speaks_isnt_part_of_it(self):
        english = ["Creon", "You are a slave to your anger.", "Haemon", "And you, father, will not listen."]
        its = [sentence(22, "slave", "anger"), sentence(24, "father", "listen, hear")]
        self.assertEqual(self.find(english, its, 0), "You are a slave to your anger.")
        self.assertEqual(self.find(english, its, 1), "And you, father, will not listen.")

    def test_it_doesnt_guess(self):
        english = ["One thing. Two things. Three things. Four things. Five things. Six things."]
        self.assertIsNone(self.find(english, [sentence(9, "ship")] * 9, 4))
        self.assertIsNone(find([LIBYANS], [HERODOTUS[0]._replace(size=in_translation.LONGEST), *HERODOTUS[1:]], 2, Counter()))
        self.assertIsNone(find([""], [sentence(5, "x")], 0, Counter()))
        self.assertIsNone(find([], [], 0, Counter()))


class InAText(unittest.TestCase):
    def setUp(self):
        words = {1: "ἀνήρ", 2: "θεός", 3: "Κῦρος"}
        self.lemmas = {k: (w, w, "") for k, w in words.items()}
        first, second = "ὁ ἀνὴρ ἔβη. ὁ θεὸς ἔβη. ὁ Κῦρος", "ἔβη. ὁ ἀνὴρ ἔβη."
        self.passages = [(5, "1", "p", first, [[2, 6, 1, 0], [14, 18, 2, 0], [26, 31, 3, 0]]),
                         (6, "2", "p", second, [[7, 11, 1, 0]])]
        english = Translation([Block("p", "The man went. The god went. Cyrus went. The man went.")],
                              [Mark((("section", "1"),), 0, 0)], {})
        self.finder = Finder(Lined(Numbering(self.passages), english), "grc")

    def found(self, at):
        blocks, match = self.finder.lined.passage(0, 0)
        found = self.finder.find(blocks, match, at, self.lemmas, {"ἀνήρ": "man", "θεός": "god"}.get)
        w = found.where
        return found, blocks[0].text[w.start[1]:w.end[1]] if w else None

    def test_its_sentences(self):
        self.assertEqual(self.finder.starts, [(0, 0), (0, 12), (0, 24), (1, 5)])       # by passage, whatever their numbers
        found, text = self.found((0, 12))
        self.assertEqual((text, found.alone), ("The god went.", False))
        self.assertAlmostEqual(found.about, 0.22, places=1)
        self.assertEqual(self.found((0, 24))[1], "Cyrus went.")                         # it goes on in the next paragraph
        self.assertEqual(self.found((1, 5))[1], "The man went.")

    def test_a_passage_thats_only_it(self):
        text = Translation([Block("p", "The man went.")], [Mark((("section", "1"),), 0, 0)], {})
        its = Finder(Lined(Numbering([(0, "1", "p", "ὁ ἀνὴρ ἔβη.", [])]), text), "grc")
        blocks, match = its.lined.passage(0, 0)
        self.assertEqual(its.find(blocks, match, (0, 0), {}, str), (None, 0.0, True))


if __name__ == "__main__":
    unittest.main()
