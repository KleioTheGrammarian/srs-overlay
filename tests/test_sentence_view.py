"""The window that shows how a sentence fits together (ui/sentence_view.py), with a stand-in for the model.

Run with:  python -m unittest tests.test_sentence_view -v
"""
import os
import re
import tempfile
import time
import tkinter as tk
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.production.sentence_reader import Reading
from scriptorium.ui import sentence_view
from scriptorium.ui.sentence_view import SentenceView
from tests.test_concordance import make_library
from tests.test_places_window import App

GAUL = "urn:cts:latinLit:phi0448.phi001"
WORDS = {"Caesar": ("Caesar", "PROPN", "Case=Nom|Gender=Masc|Number=Sing"), "videt": ("videō", "VERB", "Mood=Ind|Number=Sing|Person=3"),
         "ut": ("ut", "SCONJ", ""), "venit": ("veniō", "VERB", "Mood=Ind|Number=Sing|Person=3"), "Gallos": ("Gallus", "PROPN", "Case=Acc|Gender=Masc|Number=Plur"),
         "abit": ("abeō", "VERB", "Mood=Ind|Number=Sing|Person=3")}
TEXTS = {GAUL: ("Caesar", "Gallic War", [("1.1", "p", "Caesar, ut venit, Gallos videt. Caesar abit.")])}
HEADS = {"Caesar": ("nsubj", "videt"), "ut": ("mark", "venit"), "venit": ("advcl", "videt"), "Gallos": ("obj", "videt")}


def tokens(text: str) -> list[list]:
    """What the stand-in makes of a sentence: every word goes with the one HEADS says, if it's there."""
    its = [(m.group(), m.start()) for m in re.finditer(r"\w+|[^\w\s]", text)]
    forms = [f for f, _ in its]
    return [[f, at, "", HEADS[f][0] if f in HEADS else "ROOT", forms.index(HEADS[f][1]) if f in HEADS and HEADS[f][1] in forms else i, f, ""]
            for i, (f, at) in enumerate(its)]


class SentenceViewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        make_library(os.path.join(tmp.name, "library.db"), TEXTS, [], WORDS)
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.root.withdraw()
        self.app = App(self.root, tmp.name, None)
        self.addCleanup(self.app.store.db.close)
        self.addCleanup(self.app.library.db.close)
        self.error, self.asked = "", []
        for p in (mock.patch.object(sentence_view, "style_window", lambda top: top.attributes("-alpha", 0.02)),
                  mock.patch.object(sentence_view, "bring_forward", lambda *a, **k: None),
                  mock.patch.object(sentence_view, "nlp_python", lambda lang: "python"),
                  mock.patch.object(sentence_view, "reader_for", lambda app, lang: NS(loading=False, read=self.read))):
            p.start()
            self.addCleanup(p.stop)
        SentenceView._open = None

    def read(self, texts, got):
        self.asked.append(texts)
        got.put(Reading(len(self.asked), [] if self.error else [tokens(t) for t in texts], self.error))
        return len(self.asked)

    def open(self, at: int = 0) -> SentenceView:
        w = SentenceView.show(self.app, GAUL, 0, at)
        self.settle(w)
        return w

    def settle(self, w):
        end = time.time() + 5
        while w.asked is not None and time.time() < end:
            self.root.update()
        self.assertIsNone(w.asked)

    def shown(self, w) -> str:
        return w.t.get("1.0", "end-1c")

    def test_a_sentence_laid_out(self):
        w = self.open(8)
        self.assertEqual(self.shown(w).split("\n"), ["main clause", "Caesar, ", "ut: that, so that, as, when", "ut venit, ", "Gallos videt."])
        self.assertEqual(w.asked, None)
        self.assertEqual(self.asked, [["Caesar, ut venit, Gallos videt ."]])
        self.assertIn("The main verb is videt.", w.word.cget("text"))
        self.assertTrue(w.place.cget("text").endswith("Gallic War · 1.1"))
        self.assertIn("LatinCy's reading", w.caveat.cget("text"))
        underlined = w.t.tag_ranges("main")
        self.assertEqual(w.t.get(*underlined), "videt")
        w.close()

    def test_choosing_a_word(self):
        w = self.open()
        w.choose([x.form for x in w.layout.words].index("Gallos"))
        self.assertIn("accusative masculine plural", w.word.cget("text"))
        self.assertEqual(w.goes.cget("text"), "Gallos is the object of videt.")
        self.assertEqual((w.t.get(*w.t.tag_ranges("chosen")), w.t.get(*w.t.tag_ranges("with"))), ("Gallos", "videt"))
        w.choose([x.form for x in w.layout.words].index("videt"))
        self.assertEqual(w.goes.cget("text"), "The verb of the main clause. Its subject: Caesar. Its object: Gallos.")
        w.choose([x.form for x in w.layout.words].index("ut"))
        self.assertEqual(w.goes.cget("text"), "It opens the clause whose verb is venit.")
        w.close()

    def test_a_click_finds_the_word(self):
        w = self.open()
        w.top.update()
        x, y, wide, high = w.t.bbox(w.t.tag_ranges("w3")[0])
        w._click(NS(x=x + wide // 2, y=y + high // 2))
        self.assertEqual(w.layout.words[w.sel].form, "Gallos")
        w.close()

    def test_the_sentences_before_and_after(self):
        w = self.open()
        w.step(-1)                                      # there's none
        self.assertEqual(w.at, 0)
        w.step(1)
        self.settle(w)
        self.assertEqual(self.shown(w), "main clause\nCaesar abit.")
        w.step(1)
        self.assertEqual(w.at, 1)
        again = SentenceView.show(self.app, GAUL, 0, 0)
        self.assertIs(again, w)
        self.settle(w)
        self.assertEqual(w.at, 0)
        w.close()

    def test_without_the_model(self):
        with mock.patch.object(sentence_view, "nlp_python", lambda lang: None):
            w = SentenceView.show(self.app, GAUL, 0, 0)
        self.assertIn("This needs LatinCy", w.word.cget("text"))
        self.assertEqual((w.install_btn.winfo_manager(), self.asked), ("pack", []))
        self.assertEqual(self.shown(w), "Caesar, ut venit, Gallos videt.")
        w.read()
        self.settle(w)
        self.assertEqual(w.install_btn.winfo_manager(), "", "it's there now")
        w.close()

    def test_when_it_cannot_be_read(self):
        self.error = "LatinCy couldn't read it (it stopped)."
        w = self.open()
        self.assertEqual(w.word.cget("text"), self.error)
        self.assertEqual(self.shown(w), "Caesar, ut venit, Gallos videt.")
        w.t.event_generate("<Button-1>", x=20, y=20)
        w.close()

    def test_your_own_parse_counts(self):
        seq = 0
        self.app.store.set_parse_fix("gallos", "gallus", ("PROPN", "Case=Dat|Gender=Masc|Number=Plur"), urn=GAUL, seq=seq, start=18)
        w = self.open()
        i = [x.form for x in w.layout.words].index("Gallos")
        self.assertEqual(w.links[i].what, "with")
        w.close()


if __name__ == "__main__":
    unittest.main()
