"""Grammar terms in plain English: the list (lang/terms.py), a parse that explains itself and the window of them all
(ui/terms_window.py).

Run with:  python -m unittest tests.test_terms -v
"""
import re
import unittest

from scriptorium.lang import parses
from scriptorium.lang.languages import LANGUAGES
from scriptorium.lang.terms import SUBJECTS, TERMS, pieces
from scriptorium.ui.terms_window import TermsWindow
from tests import test_quotes_window
from tests.test_quotes_window import GAUL, ILIAD


class ListTest(unittest.TestCase):
    def test_every_term_a_parse_can_have_is_explained(self):
        labels = set(parses.POS_LABELS.values()) | {v for d in parses._MORPH_LABELS.values() for v in d.values()}
        for language in LANGUAGES.values():
            labels |= set(language.text.TENSES.values()) | set(language.text.POS_NAMES.values())
        labels -= {"", "progressive"}                       # (Treebanks have it; no model here gives it.)
        for label in labels:
            for said, term in pieces(label):
                self.assertTrue(term or said == "/", f"{label}: {said}")

    def test_explanations_are_short_and_have_examples(self):
        self.assertGreaterEqual(len(TERMS), 75)
        self.assertEqual(len(TERMS), sum(len(terms) for terms in SUBJECTS.values()), "a term is there twice")
        for name, term in TERMS.items():
            self.assertTrue(term.examples, name)
            self.assertLessEqual(len(term.what), 200, name)
            self.assertRegex(term.what, r"^[A-Z“].*[.?!…]$", name)
            for lang, example in term.examples.items():
                self.assertLessEqual(len(example), 160, name)
                self.assertFalse(example.endswith("."), f"{name}: {example}")
                if lang == "la":
                    self.assertNotRegex(example, "[Ͱ-Ͽἀ-῿]", name)

    def test_a_language_without_the_thing_has_no_example(self):
        for name in ("article", "dual", "aorist", "optative", "middle", "augment"):
            self.assertNotIn("la", TERMS[name].examples, name)
        for name in ("ablative", "locative", "gerund", "gerundive", "supine", "ablative absolute"):
            self.assertNotIn("grc", TERMS[name].examples, name)

    def test_a_parse_in_pieces(self):
        parse = parses.describe_morph("VERB", "Mood=Ind|Number=Sing|Person=3|Tense=Past|Voice=MidPass|Aspect=Perf", "grc")
        got = pieces(parse)
        self.assertEqual([t for t, term in got if term], ["verb", "aorist", "indicative", "middle/passive", "3rd", "singular"])
        self.assertEqual(" ".join(said for said, _ in got), parse)
        self.assertEqual(pieces("proper name"), [("proper name", "proper name")])
        self.assertEqual(pieces("imperfect/aorist"), [("imperfect", "imperfect"), ("/", ""), ("aorist", "aorist")])
        self.assertEqual(pieces("nouns activeness"), [("nouns", ""), ("activeness", "")])
        self.assertEqual(pieces(""), [])


class WindowTest(test_quotes_window.WindowTest):
    """A word's parse in the reader explains its terms."""

    def line(self, urn):
        r = self.open(urn)
        r.select(0)
        r.render = lambda: None         # (drawn again when the window's size comes late, the page would show the word's own)
        r.panel.show_word(dict(r.sel, pos="NOUN", feats="Case=Acc|Gender=Fem|Number=Sing"))
        self.app.root.update()
        return r.panel.w_parse

    def shown(self, line):
        labels = [line.card] if line.card else []
        for w in labels:
            labels += w.winfo_children()
        return [w.cget("text") for w in labels if w.winfo_class() == "Label"]

    def word(self, line, term):
        return next(w for w in line.winfo_children() if w.cget("text") == term)

    def test_pointing_at_a_term(self):
        line = self.line(ILIAD)
        self.assertTrue(line.text.startswith("noun · accusative "), line.text)
        self.assertEqual([w.cget("text") for w in line.shown], line.text.split())
        word = self.word(line, "accusative")
        word.event_generate("<Enter>")
        self.assertIsNone(line.card, "it waits a moment")
        self.wait(lambda: line.card, "the explanation")
        term = TERMS["accusative"]
        self.assertEqual(self.shown(line), ["accusative", term.what, term.examples["grc"]])
        self.app.root.update()
        top = line.winfo_toplevel()
        self.assertLessEqual(line.card.winfo_x() + line.card.winfo_width(), top.winfo_width())
        word.event_generate("<Leave>")
        self.assertIsNone(line.card)

    def test_another_word_takes_it_away(self):
        line = self.line(GAUL)
        line.explain(self.word(line, "noun"), "noun")
        self.assertEqual(self.shown(line)[2], TERMS["noun"].examples["la"])
        line.say("verb")
        self.assertIsNone(line.card)
        self.word(line, "verb").event_generate("<Enter>")
        line.say("")
        self.assertEqual((line._job, line.winfo_children()), (None, []))

    def test_the_window_of_them_all(self):
        line = self.line(ILIAD)
        self.word(line, "noun").event_generate("<Button-1>")
        self.app.root.update()
        w = TermsWindow.now
        self.assertEqual((w.name.cget("text"), w.what.cget("text")), ("noun", TERMS["noun"].what))
        w.choose("ablative")
        self.assertEqual([text.cget("text") for _, text in w.examples.values()], ["", TERMS["ablative"].examples["la"]])
        w.tree.selection_set("#Tense")                          # a subject: the last term stays
        self.app.root.update()
        self.assertEqual(w.name.cget("text"), "ablative")
        self.assertIs(TermsWindow.show(self.app, self.app.root, "aorist"), w)
        w.top.destroy()
        again = TermsWindow.show(self.app, self.app.root)
        self.assertEqual(again.name.cget("text"), "noun")

    def test_no_dashes_or_marks_left_over(self):
        for term in TERMS.values():
            for text in (term.what, *term.examples.values()):
                self.assertIsNone(re.search(r"  |—|\s[,.;:]", text), text)


if __name__ == "__main__":
    unittest.main()
