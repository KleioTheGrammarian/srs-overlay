"""The letters (speech/letters.py), the Practice page's Letters tab with its quiz, and the frame that scrolls.

Run with:  python -m unittest tests.test_letters -v"""
import os
import random
import tempfile
import time
import tkinter as tk
import traceback
import unittest
from types import SimpleNamespace as NS

from scriptorium.core.first_weeks import FirstWeeks
from scriptorium.core.store import Store
from scriptorium.speech.letters import ALPHABETS, CHOICES, question, recording
from scriptorium.speech.sounds import pronounce
from scriptorium.ui.letters_page import LettersPage, Quiz
from scriptorium.ui.scroller import Scroller, wrapped

GREEK, LATIN = ALPHABETS["grc"], ALPHABETS["la"]


class LettersTest(unittest.TestCase):
    def test_the_alphabet_is_all_there(self):
        capitals = "".join(x.shown[0] for x in GREEK.groups[0].letters)
        self.assertEqual(capitals, "ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ")
        self.assertEqual(" ".join(x.shown.replace(" ", "").lower() for x in GREEK.groups[1].letters),
                         "αι ει οι υι αυ ευ ηυ ου ᾳῃῳ")

    def test_each_says_enough(self):
        for lang, alphabet in ALPHABETS.items():
            keys = [x.key for x in alphabet.letters()]
            self.assertEqual(len(keys), len(set(keys)))
            self.assertIn(alphabet.first, [g.key for g in alphabet.groups if g.quiz])
            for g in alphabet.groups:
                sounds = [x.like for x in g.letters]
                self.assertEqual(len(sounds), len(set(sounds)), f"{g.name}: two that can't be told apart in the quiz")
                for x in g.letters:
                    self.assertTrue(x.shown and x.name and x.like, x.key)
                    self.assertEqual(bool(x.example), bool(x.meaning), x.key)
                    self.assertFalse(x.like.endswith("."), "the tab puts it")
                    if lang == "grc" and x.example:
                        self.assertTrue(pronounce(x.example), x.example)

    def test_a_recording_is_where_its_looked_for(self):
        self.assertIsNone(recording("grc", GREEK.groups[0].letters[0]), "there are none yet")

    def test_what_it_asks(self):
        for alphabet in ALPHABETS.values():
            for g in alphabet.groups:
                everything = {x.like for x in g.letters}
                for x in g.letters if g.quiz else ():
                    for seed in range(5):
                        its = question(x, g, random.Random(seed))
                        self.assertIn(x.like, its)
                        self.assertEqual(len(its), len(set(its)))
                        self.assertLessEqual(len(its), CHOICES)
                        self.assertGreaterEqual(len(its), 2)
                        self.assertTrue(set(its) - {x.trap} <= everything)

    def test_the_quiz_ends_when_all_are_known(self):
        quiz = Quiz(GREEK.groups[1], random.Random(3))
        first = quiz.letter
        quiz.next()
        self.assertIs(quiz.letter, first, "it waits for an answer")
        quiz.say(next(c for c in quiz.choices if c != first.like))
        self.assertFalse(quiz.right)
        quiz.say(first.like)
        self.assertFalse(quiz.right, "the first answer counts")
        quiz.next()
        asked = []
        while quiz.letter:
            asked.append(quiz.letter.key)
            quiz.say(quiz.letter.like)
            self.assertTrue(quiz.right)
            quiz.next()
        self.assertEqual(asked.index(first.key), 4, "one you missed comes again, after some others")
        self.assertEqual((len(asked), quiz.first), (9, 8))


class WindowTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("1000x500")
        self.addCleanup(self.root.destroy)
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append("".join(traceback.format_exception(*e)))
        self.addCleanup(lambda: self.assertFalse(self.errors, "\n".join(self.errors)))
        self.store = Store(os.path.join(tmp.name, "cards.db"))
        self.addCleanup(self.store.db.close)

    def settle(self, sec=0.2):
        end = time.time() + sec
        while time.time() < end:
            self.root.update()
            time.sleep(0.01)

    def page(self):
        p = LettersPage(NS(app=NS(root=self.root, store=self.store), s=1.0, top=self.root), self.root)
        p.frame.pack(fill="both", expand=True)
        p.refresh()
        self.settle()
        return p

    @staticmethod
    def said(w) -> str:
        """What a part of the window says."""
        own = [str(w.cget("text"))] if isinstance(w, tk.Label) else []
        return "\n".join(own + [WindowTest.said(c) for c in w.winfo_children()])

    def test_the_tab(self):
        p = self.page()
        self.assertEqual((p.lang, p.letter.key, len(p.tiles)), ("grc", GREEK.groups[0].letters[0].key, 42))
        p.tiles[GREEK.groups[0].letters[1].key].event_generate("<ButtonRelease-1>")
        self.assertIn("βῆτα, beta", self.said(p.panel))
        for x in GREEK.letters():
            p.choose(x)
            self.assertIn(x.name, self.said(p.panel))
        p.choose_lang("la")
        self.assertEqual((p.lang, len(p.tiles)), ("la", 28))
        self.assertEqual(self.page().lang, "la", "it's remembered")
        self.store.set_setting("languages", "grc")
        p.languages_changed()
        p.refresh()
        self.assertEqual((p.lang, p.bar.shown), ("grc", []))

    def test_the_quiz(self):
        p, weeks = self.page(), FirstWeeks(self.store)
        p.start_quiz(GREEK.groups[1])
        while p.quiz.letter:
            p.answer(p.quiz.letter.like)
            p.next()
        self.assertIn("You knew all 9 the first time.", self.said(p.panel))
        self.assertEqual(weeks.ticked("grc"), [], "the alphabet comes first")
        p.start_quiz(GREEK.groups[0])
        p.answer(next(c for c in p.quiz.choices if c != p.quiz.letter.like))
        self.assertIn("✓ ", self.said(p.panel))
        self.assertIn("✗ ", self.said(p.panel))
        p.next()
        while p.quiz.letter:
            p.answer(p.quiz.letter.like)
            p.next()
        self.assertIn("You knew 23 of the 24 the first time.", self.said(p.panel))
        self.assertEqual(weeks.ticked("grc"), ["letters"])
        p.choose(GREEK.groups[0].letters[0])
        self.assertIsNone(p.quiz)

    def test_a_long_list_scrolls(self):
        sc = Scroller(self.root)
        sc.pack(fill="both", expand=True)
        rows = [wrapped(sc.body, f"line {i} " * 40) for i in range(40)]
        for r in rows:
            r.pack(fill="x")
        self.settle()
        self.assertEqual(sc.body.winfo_width(), sc.view.winfo_width(), "never wider than there's room for")
        self.assertTrue(sc.bar.winfo_ismapped())
        sc.scroll("moveto", 1)
        self.settle(0.05)
        self.assertEqual(rows[-1].winfo_rooty() + rows[-1].winfo_height(), sc.view.winfo_rooty() + sc.view.winfo_height())
        sc.scroll("scroll", -1, "pages")
        self.assertEqual(sc.at, sc.body.winfo_reqheight() - 2 * sc.view.winfo_height())
        for r in rows[2:]:
            r.destroy()
        self.settle()
        self.assertEqual((sc.at, sc.bar.winfo_ismapped()), (0, 0), "what's left has room")


if __name__ == "__main__":
    unittest.main()
