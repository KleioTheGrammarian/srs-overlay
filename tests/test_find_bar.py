"""Ctrl+F in the reader: finding words in a text (texts/find_in_text.py) and the bar that does it (ui/find_bar.py).

Run with:  python -m unittest tests.test_find_bar -v
"""
import time
import unittest

from scriptorium.lang.languages import bare, match_key
from scriptorium.texts.find_in_text import Finder, Hit
from tests import test_quotes_window
from tests.test_quotes_window import APOLOGY, ILIAD

GREEK = [(0, "", "h", "ΛΟΓΟΣ", []),
         (1, "1", "p", "ὁ λόγος, ἐστὶ — καλός. τοῦ λόγου", [(0, 1, 1, 0), (2, 7, 2, 0), (9, 13, 3, 0), (16, 21, 4, 0),
                                                            (23, 26, 1, 0), (27, 32, 2, 0)]),
         (2, "2", "p", "ἀλλ’ ὁ Λόγος ἦν", [(0, 4, 5, 0), (5, 6, 1, 0), (7, 12, 2, 0), (13, 15, 3, 0)])]
HEADS = {1: "ὁ", 2: "λόγος", 3: "εἰμί", 4: "καλός", 5: "ἀλλά"}


def finder(passages=GREEK, lang="grc", heads=HEADS) -> Finder:
    return Finder(passages, lang, lambda i, tok: (heads[tok[2]], match_key(heads[tok[2]])))


class PhraseTest(unittest.TestCase):
    def found(self, f, typed):
        return [f.passages[h.pidx][3][h.start:h.end] for h in f.phrase(typed)]

    def test_marks_capitals_and_punctuation_dont_matter(self):
        f = finder()
        self.assertEqual(self.found(f, "λογος"), ["λόγος", "Λόγος"])
        self.assertEqual(self.found(f, "ΛΌΓΟΣ εστι ΚΑΛ"), ["λόγος, ἐστὶ — καλ"])
        self.assertEqual(self.found(f, "λογ"), ["λόγ", "λόγ", "Λόγ"])
        self.assertEqual(self.found(f, "logos"), ["λόγος", "Λόγος"], "typed in Beta Code")
        self.assertEqual(self.found(f, "ἀλλʼ ὁ"), ["ἀλλ’ ὁ"])
        for nothing in ("", " ", "—", "xyz"):
            self.assertEqual(f.phrase(nothing), [])

    def test_letters_with_marks_of_their_own(self):
        """A text whose accents are separate letters: they belong to what's found."""
        f = finder([(0, "1", "p", "το\u0301 τε", [])])
        self.assertEqual(f.phrase("το"), [Hit(0, 0, 3)])

    def test_latin(self):
        f = finder([(0, "1", "p", "Vīrum iūstum, uīuīdus", [])], "la", {})
        self.assertEqual(self.found(f, "uir"), ["Vīr"])
        self.assertEqual(self.found(f, "virum justum"), ["Vīrum iūstum"])
        self.assertEqual(self.found(f, "viv"), ["uīu"])


class FormsTest(unittest.TestCase):
    def test_every_form(self):
        f = finder()
        hits = [Hit(1, 2, 7), Hit(1, 27, 32), Hit(2, 7, 12)]
        for typed in ("λόγος", "λογου", "λόγον", "logos"):          # (λόγον isn't in it: the dictionaries know what it's of)
            self.assertEqual(f.forms(typed, lambda w: [match_key("λόγος")]), (hits, ["λόγος"]), typed)
        self.assertEqual(f.forms("εἰμί")[0], [Hit(1, 9, 13), Hit(2, 13, 15)])
        self.assertEqual(f.forms("ἄνθρωπος"), ([], []))

    def test_accents_tell_two_words_apart(self):
        f = finder([(0, "1", "p", "εἰσί ἴασι", [(0, 4, 1, 0), (5, 9, 2, 0)])], heads={1: "εἰμί", 2: "εἶμι"})
        self.assertEqual([len(f.forms(w)[0]) for w in ("εἰμί", "εἶμι", "ειμι")], [1, 1, 2])

    def test_a_headword_you_corrected(self):
        heads = dict(HEADS)
        f = finder(heads=heads)
        f.forms("λόγος")
        heads[2] = "λέγω"
        f.forget_headwords()
        self.assertEqual(f.forms("λόγος"), f.forms("λέγω"), "its forms are λέγω's now")


class BarTest(unittest.TestCase):
    setUp, tearDown = test_quotes_window.WindowTest.setUp, test_quotes_window.WindowTest.tearDown
    menu, wait, open = (getattr(test_quotes_window.WindowTest, n) for n in ("menu", "wait", "open"))

    def marked(self, r, tag="found_now"):
        at = r.text.tag_ranges(tag)
        return [r.text.get(a, b) for a, b in zip(at[::2], at[1::2])]

    def look(self, r, text, every=False):
        r.find_bar.open(text, every)
        r.text.update()
        return r.find_bar

    def test_from_one_to_the_next_and_round_again(self):
        r = self.open(APOLOGY)
        bar = self.look(r, "λογ")
        self.assertTrue(bar.frame.winfo_ismapped())
        self.assertEqual((self.marked(r), self.marked(r, "found")), (["λόγ"], ["λόγ"]))
        self.assertEqual(bar.says.cget("text"), "1 of 2")
        bar.step(1)
        self.assertEqual(bar.says.cget("text"), "2 of 2")
        bar.step(1)
        self.assertEqual(bar.says.cget("text"), "1 of 2")
        bar.step(-1)
        self.assertEqual(bar.at, 1)
        r.render()
        self.assertEqual(len(self.marked(r) + self.marked(r, "found")), 2, "still marked when the page is drawn again")
        bar.close()
        self.assertEqual(self.marked(r) + self.marked(r, "found"), [])
        self.assertFalse(bar.frame.winfo_ismapped())

    def test_every_form_and_nothing(self):
        r = self.open(APOLOGY)
        bar = self.look(r, "λόγος", True)
        self.assertEqual(self.marked(r) + self.marked(r, "found"), ["λόγος", "λόγον"])
        self.assertIn("every form of λόγος", bar.says.cget("text"))
        self.assertEqual(self.look(r, "βοῦς").says.cget("text"), "Not in this text")
        self.assertEqual(self.look(r, "βοῦς", True).says.cget("text"), "No form of it is in this text")
        self.look(r, "λόγος ἐστὶ", True)
        self.assertEqual(self.marked(r), ["λόγος ἐστὶ"], "two words are found as they stand")
        self.assertIn("disabled", str(bar.tick.cget("state")))

    def test_it_turns_the_page_and_keeps_your_place(self):
        r = self.open(ILIAD)
        r.pages = [(0, 2), (2, 4)]
        r._set_out()
        r.loc.config(values=r.labels)
        r.show_page(0)
        self.look(r, "ψυχὰς")
        self.assertEqual((r.page, r.saved_page), (1, 0))
        self.assertEqual(self.marked(r), ["ψυχὰς"])

    def test_the_keys(self):
        r = self.open(APOLOGY)
        bar = self.look(r, "")
        bar.box.insert(0, "λογ")
        bar._typed(None)
        self.wait(lambda: bar.hits, "it never searches by itself")
        bar._enter(1)
        self.assertEqual(bar.at, 1, "Enter goes on to the next")
        bar._enter(-1)
        self.assertEqual(bar.at, 0)

    def test_from_a_words_menu(self):
        r = self.open(APOLOGY)
        k = next(k for k, (_, _, i) in enumerate(r.spans) if i["form"] == "λόγον")
        x, y, w, h = r.text.bbox(f"1.0+{r.spans[k][0]}c")
        event = type("E", (), {"x": x + 2, "y": y + 2, "x_root": 0, "y_root": 0})()
        r._right_click(event)
        self.menus[-1].click("Find every form of λόγος in this text")
        self.assertEqual(len(r.find_bar.hits), 2)

    def test_it_is_quick_in_a_long_text(self):
        words = "ἀγαθὸς ἀνήρ λόγον λέγει καὶ τοὺς ἀνθρώπους διδάσκει περὶ τῆς πόλεως "
        text = words * 20
        toks = [(i * 9, i * 9 + 5, 2, 0) for i in range(150)]
        f = finder([(i, str(i), "p", text, toks) for i in range(1000)])
        start = time.perf_counter()
        self.assertEqual(len(f.phrase("λογον λεγει")), 20000)
        f.forms("λόγος")
        self.assertLess(time.perf_counter() - start, 12)
        self.assertEqual(bare("λόγος"), "λογοσ")


if __name__ == "__main__":
    unittest.main()
