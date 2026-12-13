"""The reader's Grammar tab, and the Grammars page's way back into the texts, against a
made-up grammar and library in a temporary folder. Nothing real is read or written.

Run with:  python -m unittest tests.test_grammar_tab -v

Small windows open while it runs, nearly see-through."""
import os
import tempfile
import time
import tkinter as tk
import unittest

from scriptorium.grammar import links as grammar_links
from scriptorium.ui import grammar_page, places_window
from tests import test_places_window
from tests.test_grammar_links import ANABASIS, APOLOGY, CAESAR, FakeMorph, make_grammar, make_library


class Manager:
    """What the Grammars page and the reader use of the manager."""

    def __init__(self, app):
        self.app, self.s, self.page = app, app.scale, "grammars"
        self.top = tk.Toplevel(app.root)
        self.top.attributes("-alpha", 0.02)
        self.top.geometry("1000x700+20+20")
        g = grammar_page.GrammarPage(self, self.top)
        g.frame.pack(fill="both", expand=True)
        self.pages = {"grammars": g}

    def show_page(self, key):
        self.page = key
        self.pages[key].refresh()


class App(test_places_window.App):
    manager = None

    def open_manager(self):
        self.manager = self.manager or Manager(self)


class GrammarTabTest(unittest.TestCase):
    with_grammar = True
    setUpClass = classmethod(test_places_window.PlacesTest.setUpClass.__func__)
    tearDownClass = classmethod(test_places_window.PlacesTest.tearDownClass.__func__)

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        make_library(os.path.join(self.dir.name, "library.db"))
        if self.with_grammar:
            make_grammar(os.path.join(self.dir.name, "grammar.db"))
        self.app = App(self.root, self.dir.name, texts=None)
        self.errors.clear()

    def tearDown(self):
        for w in list(places_window.PlacesWindow._open.values()):
            if w.top.winfo_exists():
                w.close()
        self.root.update()
        if self.app.manager:
            self.app.manager.pages["grammars"].gram.close()
            self.app.manager.top.destroy()
        self.app.close()
        self.root.update()
        self.assertEqual(self.errors, [], "an error in a window")
        self.dir.cleanup()

    def wait(self, until, what):
        end = time.time() + 20
        while time.time() < end and not until():
            self.root.update()
            time.sleep(0.01)
        self.root.update()
        self.assertTrue(until(), what)

    def reader(self, urn, word=None):
        r = self.app.open_reader(urn)
        if word:
            self.click(r, word)
        r.panel.show_grammar()
        self.wait(lambda: r.panel.grammar.quotes is not None or not self.with_grammar, "the quotations are looked up")
        return r

    def click(self, r, word):
        for i, p in enumerate(r.passages):
            for t in p[4]:
                if p[3][t[0]:t[1]] == word:
                    r.go_to(i, t[0])
                    return
        self.fail(f"no {word}")

    def text(self, lt):
        return lt.t.get("1.0", "end-1c")

    def target(self, r, what):
        return next(k for k, v in r.panel.grammar.links.items() if v == what)

    def test_a_word_its_sections_and_back(self):
        r = self.reader(ANABASIS, "βούλοιτο")
        g = r.panel.grammar
        lines = self.text(g.lt).splitlines()
        self.assertEqual(lines[0], "Smyth quotes this passage")
        self.assertIn("§ 1824  Optative with ἄν", lines[1])
        self.assertIn("The optative", lines)
        self.assertTrue(any(line.startswith("● § 1824") for line in lines), lines)
        self.assertNotIn("§ 9999", self.text(g.lt))
        g._ref(self.target(r, ("ref", "1824-1834")))
        self.assertIn("Potential Optative. βούλοιτο ἂν λέγειν", self.text(g.lt))
        self.assertIn("Usually these optatives", self.text(g.lt), "the run of sections")
        g.back()
        self.assertEqual(self.text(g.lt).splitlines(), lines)
        g._ref(next(k for k, v in g.links.items() if v[0] == "quote"))
        self.assertEqual(g.lt.t.get(*g.lt.t.tag_ranges("hit")), "βούλοιτο ἂν λέγειν he'd like to X. A. 1.2.22")

    def test_the_line_under_the_text(self):
        r = self.reader(ANABASIS)
        said = {}
        for pidx, word in ((0, "κωλύοντος"), (0, "ὄρη"), (0, "Κῦρος"), (1, "λέγει")):
            p = r.passages[pidx]
            s, e = next((t[0], t[1]) for t in p[4] if p[3][t[0]:t[1]] == word)
            said[word] = r.panel.grammar.pointer({"pidx": pidx, "start": s, "end": e, "pos": "VERB"})
        self.assertEqual(said["κωλύοντος"], "Smyth § 2070: genitive absolute?")
        self.assertEqual(said["ὄρη"], "quoted in Smyth § 1689")
        self.assertEqual(said["Κῦρος"], "Smyth § 938: the nominative")

    def test_the_page_with_no_word_chosen(self):
        r = self.reader(ANABASIS)
        r.clear_selection()
        r.panel.grammar.show(None)
        shown = self.text(r.panel.grammar.lt)
        self.assertIn("Quoted in Smyth from this page", shown)
        self.assertIn("ἀνέβη ἐπὶ τὰ ὄρη", shown)
        r.panel.grammar._ref(next(k for k, v in r.panel.grammar.links.items() if v[0] == "word"))
        self.assertEqual(r.sel["form"], "ἀνέβη")

    def test_latin(self):
        r = self.reader(CAESAR)
        forms = FakeMorph({"legione": [("legio", "n-s---fb-")]})
        words = grammar_links.Words("la", r.passages, r.lemmas, r.morphs, forms, None)
        r.panel.grammar.words = lambda: words
        self.click(r, "legione")
        self.assertIn("Allen and Greenough quotes this passage", self.text(r.panel.grammar.lt))
        r.panel.grammar._ref(self.target(r, ("ref", "221=cum")))
        self.assertIn("Cum, with the ablative", self.text(r.panel.grammar.lt))

    def test_from_a_section_to_the_texts(self):
        r = self.reader(ANABASIS, "βούλοιτο")
        r.panel.grammar._ref(self.target(r, ("ref", "1824-1834")))
        r.panel.grammar.open_page()
        page = self.app.manager.pages["grammars"]
        shown = self.text(page.text)
        self.assertIn("In your texts:  optatives in a sentence with ἄν, κέ   ·   ἄν near an optative   ·   "
                      "the 2 passages quoted here", shown)
        page._ref("s0")
        w, = places_window.PlacesWindow._open.values()
        self.wait(lambda: not w.running, "the search finished")
        self.assertEqual([w.tree.item(i, "values")[1] for i in w.tree.get_children()],
                         ["ἂν [ποιοίη].", "[βούλοιτο] ἂν λέγειν;"])
        self.assertEqual(w.top.title(), "Optatives in a sentence with ἄν, κέ in your texts")
        cite = next(k for k, c in page.cites.items() if c.urn == APOLOGY)
        page._ref(cite)
        self.root.update()
        other = self.app.readers[APOLOGY]
        self.assertEqual(other.sel["form"], "οὕτως", "at the first word quoted")


class NoGrammarTest(GrammarTabTest):
    with_grammar = False
    for _name in [n for n in vars(GrammarTabTest) if n.startswith("test_")]:
        locals()[_name] = None
    del _name

    def test_it_says_so(self):
        r = self.reader(ANABASIS, "βούλοιτο")
        self.assertIn("Smyth's grammar isn't set up yet. Download it on the Grammars page.", self.text(r.panel.grammar.lt))
        r.panel.grammar._ref("k0")
        self.assertEqual(self.app.manager.pages["grammars"].showing, "shelf")


if __name__ == "__main__":
    unittest.main()
