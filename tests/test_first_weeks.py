"""The first weeks (core/first_weeks.py), the first forms, and the Practice page's First weeks tab, against scratch cards
and texts.

Run with:  python -m unittest tests.test_first_weeks -v"""
import re
import tempfile
import time
import tkinter as tk
import traceback
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core import first_weeks
from scriptorium.core.first_weeks import FirstWeeks
from scriptorium.lang.first_forms import FIRST_FORMS, GRAMMAR
from scriptorium.ui import first_weeks as tab
from scriptorium.ui import practice_page
from scriptorium.ui.manager import Manager
from tests.test_places_window import App

JOHN = "urn:cts:greekLit:tlg0031.tlg004"
TEXTS = {JOHN: ("New Testament", "John", [("1.1", "p", "Ἐν ἀρχῇ ἦν ὁ λόγος")])}


def knows(vocab, **words: int):
    """Have somebody know so many words of each language."""
    letters = {"grc": "αβγδεζηθικ", "la": "abcdefghik"}
    vocab.levels = {"L:" + "".join(letters[lang][int(d)] for d in str(i)): 4 for lang, n in words.items() for i in range(n)}
    vocab.refresh = lambda force=False: None


class FirstWeeksTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("1000x700")
        self.addCleanup(self.root.destroy)
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append("".join(traceback.format_exception(*e)))
        self.addCleanup(lambda: self.assertFalse(self.errors, "\n".join(self.errors)))
        self.app = a = App(self.root, tmp.name, TEXTS)
        self.addCleanup(a.close)
        self.store, self.weeks, self.did = a.store, FirstWeeks(a.store), []
        a.review_now = lambda: self.did.append("review")
        for n in range(3):
            a.store.add(f"λόγος {n}", "word", "Greek Top 1000::1–100")
        a.store.set_paused("Greek Top 1000", True)
        self.mgr = NS(app=a, s=1.0, top=self.root, nav={}, page="practice")
        for name in ("show_page", "refresh_page", "open_practice", "showing", "open_grammar"):
            setattr(self.mgr, name, getattr(Manager, name).__get__(self.mgr))
        self.library = NS(frame=tk.Frame(self.root), refresh=lambda: None, show_tab=lambda k: self.did.append(k),
                          open_import=lambda **k: self.did.append(k))
        self.gram = NS(books=lambda: {"smyth": {}}, find_number=lambda book, n: int(n))
        self.grammars = NS(frame=tk.Frame(self.root), refresh=lambda: None, gram=self.gram,
                           open_at=lambda *where: self.did.append(where))
        self.mgr.pages = {"library": self.library, "grammars": self.grammars}

        class Other:
            def __init__(self, mgr, parent):
                self.frame, self.lang = tk.Frame(parent), "la"

            def refresh(self):
                pass

            def choose_lang(self, lang):
                self.lang = lang

        self.tabs = {"first_weeks": ("First weeks", tab.FirstWeeksPage), "sentences": ("Sentences", Other),
                     "letters": ("Letters", Other)}

    def open(self):
        self.practice = self.mgr.pages["practice"] = practice_page.PracticePage(self.mgr, self.root, self.tabs)
        self.practice.frame.pack(fill="both", expand=True)
        self.practice.refresh()
        self.settle()
        return self.practice.built.get("first_weeks")

    def settle(self, sec=0.1):
        end = time.time() + sec
        while time.time() < end:
            self.root.update()
            time.sleep(0.01)

    # ------------------------------------------------------------ how far you are
    def done(self, lang="grc", pages=()) -> list[str]:
        return [s.key for s in self.weeks.steps(lang, self.app.vocab, set(pages)) if s.done]

    def test_the_steps(self):
        knows(self.app.vocab, grc=49, la=50)
        self.assertEqual([s.key for s in self.weeks.steps("grc", self.app.vocab, set())], list(first_weeks.STEPS))
        self.assertEqual((self.done(), self.done("la")), ([], ["words"]))
        self.assertEqual((self.weeks.steps("grc", self.app.vocab, set())[1].have), 49)
        self.assertEqual((self.done(pages=[JOHN]), self.done("la", [JOHN])), (["page"], ["words"]))
        for _ in range(12):
            self.weeks.count_sentence("grc")
        self.assertEqual((self.weeks.sentences_read("grc"), self.weeks.sentences_read("la")), (10, 0))
        self.assertEqual(self.done(), ["sentences"])

    def test_ticking_one(self):
        knows(self.app.vocab)
        self.weeks.tick("grc", "forms")
        self.weeks.tick("grc", "letters")
        self.weeks.tick("la", "letters")
        self.assertEqual((self.weeks.ticked("grc"), self.weeks.ticked("la")), (["letters", "forms"], ["letters"]))
        self.weeks.tick("grc", "letters", False)
        self.assertEqual((self.done(), self.done("la")), (["forms"], ["letters"]))
        self.store.set_setting("first_weeks_ticked", "[broken")
        self.assertEqual(self.done(), [])

    def test_who_its_shown_to(self):
        vocab = self.app.vocab
        for known, shown in (({"grc": 0, "la": 0}, True), ({"grc": 300, "la": 299}, True), ({"grc": 300, "la": 300}, False)):
            knows(vocab, **known)
            self.assertEqual(self.weeks.shown(vocab), shown, known)
        self.weeks.show(True)
        self.assertTrue(self.weeks.shown(vocab))
        knows(vocab)
        self.weeks.show(False)
        self.assertFalse(self.weeks.shown(vocab))

    # ------------------------------------------------------------ the forms
    def test_the_forms_have_a_place_for_everything(self):
        for lang, tables in FIRST_FORMS.items():
            self.assertIn(lang, GRAMMAR)
            for t in tables:
                self.assertTrue(all(len(row) == len(t.head) for row in t.rows), t.title)

    # ------------------------------------------------------------ the tab
    def test_the_next_step_is_open(self):
        knows(self.app.vocab)
        page = self.open()
        self.assertEqual((self.practice.tab, page.lang, page.open), ("first_weeks", "grc", "letters"))
        self.assertEqual(self.store.setting("first_weeks"), "1", "it doesn't go away by itself")
        page.buttons["letters"][0].command()
        self.assertEqual((self.practice.tab, self.practice.page("letters").lang), ("letters", "grc"))
        self.weeks.tick("grc", "letters")
        self.mgr.open_practice("first_weeks")
        self.assertEqual(page.open, "words", "on to the next")
        page.show_step("forms")
        self.assertEqual(page.open, "forms")
        page.show_step("forms")
        self.assertEqual(page.open, "")
        page.show_step("forms")
        page.tick("forms")
        self.assertEqual((page.open, self.weeks.ticked("grc")), ("words", ["letters", "forms"]))
        page.tick("forms")
        self.assertEqual(self.weeks.ticked("grc"), ["letters"])

    def test_starting_the_deck(self):
        knows(self.app.vocab)
        page = self.open()
        page.show_step("words")
        with mock.patch.object(tab.messagebox, "showinfo") as said:
            page.buttons["words"][0].command()
        self.assertEqual((self.store.paused(), said.called), (set(), False))
        self.assertEqual(page.buttons["words"][0].cget("text"), "Review now")
        page.buttons["words"][0].command()
        self.assertEqual(self.did, ["review"])
        page.choose_lang("la")
        page.show_step("words")
        with mock.patch.object(tab.messagebox, "showinfo") as said:
            page.start_deck()
        self.assertIn("deleted", said.call_args[0][1])

    def test_a_page_of_a_text(self):
        knows(self.app.vocab)
        page = self.open()
        page.show_step("page")
        with mock.patch.object(self.app, "open_reader", self.did.append):
            page.buttons["page"][0].command()
        page.buttons["page"][1].command()
        self.assertEqual(self.did, [JOHN, "recommended"])
        page.choose_lang("la")
        page.show_step("sentences")
        page.buttons["sentences"][0].command()
        self.assertEqual(self.did[2]["at_once"], True)
        self.assertRegex(self.did[2]["urns"][0], "latinLit")

    def test_the_grammar(self):
        knows(self.app.vocab)
        page = self.open()
        page.open_grammar("332")
        page.lang = "la"
        page.open_grammar("46")
        self.assertEqual(self.did, [("smyth", 332)], "(there's no Latin grammar here)")

    def test_hiding_it(self):
        knows(self.app.vocab)
        page = self.open()
        with mock.patch.object(tab.messagebox, "askyesno", return_value=False):
            page.hide()
        self.assertIn("first_weeks", self.practice.there)
        with mock.patch.object(tab.messagebox, "askyesno", return_value=True):
            page.hide()
        self.settle()
        self.assertEqual((self.practice.there, self.practice.tab), (["sentences", "letters"], "sentences"))
        self.assertFalse(self.practice.chips["first_weeks"].winfo_ismapped() or page.frame.winfo_ismapped())
        self.weeks.show(True)
        self.practice.tabs_changed()
        self.assertEqual((self.practice.there[0], self.practice.tab), ("first_weeks", "sentences"))

    def test_somebody_who_can_read(self):
        knows(self.app.vocab, grc=400, la=400)
        self.assertIsNone(self.open())
        self.assertEqual(self.practice.tab, "sentences")

    def test_a_language_thats_new_to_you(self):
        knows(self.app.vocab, grc=400)
        self.assertEqual(self.open().lang, "la")

    def test_all_five_done(self):
        knows(self.app.vocab)
        page = self.open()
        for step in first_weeks.STEPS:
            self.weeks.tick("grc", step)
        page.refresh()
        self.assertEqual(page.open, "")
        self.assertRegex(page.about.cget("text"), re.escape("That's all five"))


if __name__ == "__main__":
    unittest.main()
