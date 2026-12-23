"""Correcting a word's parse in the reader: the window, where the choice counts, and what uses it. A small made-up library
in a temporary folder.

Run with:  python -m unittest tests.test_parse_fix -v

Small windows open while it runs, nearly see-through."""
import unittest
from unittest import mock

from scriptorium.lang.languages import LANGUAGES, match_key
from scriptorium.lang.lemmafix import feats_dict
from scriptorium.lang.parses import asked_of, can_ask, parse_asked, parse_is
from scriptorium.texts import search
from scriptorium.texts.parsed import can_be
from scriptorium.texts.search import Part, Query
from scriptorium.ui import parse_dialog, parse_picker
from scriptorium.ui.parse_dialog import FixParseDialog
from tests.test_quotes_window import APOLOGY, WindowTest

NOM, GEN = "Case=Nom|Gender=Masc|Number=Sing", "Case=Gen|Gender=Masc|Number=Sing"


class Table:
    """A table of forms that has these."""
    available = True
    HAS = {"λόγος": [("λόγος", "n-s---mn-"), ("λόγος", "n-p---ma-"), ("λόγος", "n-s---mg-"), ("λέγω", "v2spia---")],
           "λέγει": [("λέγω", "v3spia---"), ("λέγω", "v2spie---")],
           "omnis": [("omnis", "a-s---mn-"), ("omnis", "a-s---fn-"), ("omnis", "a-s---mg-")]}

    def analyses(self, form, loose=False):
        return self.HAS.get(form, [])

    def headwords(self, form, loose=True):
        return []

    def load(self, forms):
        pass


class WhatItCanBeTest(unittest.TestCase):
    def test_the_forms_of_the_headword_in_order(self):
        self.assertEqual(can_be(Table(), "λόγος", "λόγος", "NOUN", "grc"), [
            ("NOUN", NOM), ("NOUN", GEN), ("NOUN", "Case=Acc|Gender=Masc|Number=Plur")])
        self.assertEqual(can_be(Table(), "omnis", "omnis", "DET", "la")[0], ("DET", NOM))
        self.assertEqual(can_be(Table(), "λέγει", match_key("λέγω"), "NOUN", "grc")[0][0], "VERB")
        self.assertEqual(can_be(None, "λόγος", "λόγος", "NOUN", "grc"), [])

    def test_whatever_can_be_asked_for_can_be_chosen(self):
        for lang in LANGUAGES:
            for key, values in can_ask(lang).items():
                for value in values:
                    with self.subTest(lang=lang, key=key, value=value):
                        pos, feats = parse_asked({key: value}, lang, "NOUN")
                        self.assertTrue(parse_is(pos, feats, {key: value}, lang), (pos, feats))
                        self.assertEqual(asked_of(pos, feats, lang).get(key), value)
        self.assertEqual(parse_asked({"tense": "aorist", "mood": "Ind"}, "grc", "NOUN"),
                         ("VERB", "Aspect=Perf|Mood=Ind|Tense=Past|VerbForm=Fin"))
        self.assertEqual(parse_asked({"pos": "VERB", "person": "3"}, "la", "AUX"), ("AUX", "Person=3"))


class FixParseTest(WindowTest):
    def setUp(self):
        super().setUp()
        for m in (parse_dialog, parse_picker):
            for name in ("style_window", "bring_forward"):
                p = mock.patch.object(m, name, lambda top, *a: top.attributes("-alpha", 0.02))
                p.start()
                self.addCleanup(p.stop)
        p = mock.patch.object(type(self.app.lexicon.part("grc")), "morph", property(lambda part: Table()))
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(type(self.app.vocab), "kind", lambda self, lemma, pos, *a: "name" if pos == "PROPN" else "word")
        p.start()
        self.addCleanup(p.stop)
        with self.app.library.db as db:                 # the first λόγος is read as a nominative
            db.execute("UPDATE morphs SET feats = ? WHERE pos = 'NOUN'", (NOM,))
        self.app.library.reload()

    def reader(self, urn=APOLOGY, form="λόγος"):
        r = self.open(urn)
        r.select(next(k for k, (_, _, info) in enumerate(r.spans) if info["form"] == form))
        return r

    def choose(self, r, row: int, scope: str) -> FixParseDialog:
        d = FixParseDialog(r, r.sel)
        d.list.selection_clear(0, "end")
        d.list.selection_set(row)
        d.scope.set(scope)
        d.save()
        return d

    def test_for_this_word(self):
        r = self.reader()
        self.assertEqual((r.sel["case"], r.sel["parse_fixed"]), ("Nom", ""))
        self.choose(r, 1, "here")
        self.assertEqual((r.sel["case"], r.sel["feats"], r.sel["parse_fixed"]), ("Gen", GEN, "here"))   # its colour too
        self.assertIn("your choice", r.panel.w_parse.text)
        (fix,) = self.app.store.parse_fixes()
        self.assertEqual((fix["urn"], fix["was"], fix["feats"]), (APOLOGY, "", GEN))
        genitives = Query("grc", (Part("λόγος", False, (("case", "Gen"),)),))
        found = [e[1].text() for e in search.find(self.app.library.path, genitives, self.app.vocab.parsed("grc")) if e[0] == "place"]
        self.assertEqual(found, ["ὁ [λόγος] ἐστὶ καλός."])
        k = next(k for k, t in enumerate(r.passages[r.sel["pidx"]][4]) if t[0] == r.sel["start"])
        self.assertEqual(r.panel.grammar.words().word(r.sel["pidx"], k).readings, [feats_dict(GEN)])
        self.assertTrue(r.can_fix)

    def test_everywhere_it_was_read_so_and_back(self):
        r = self.reader()
        self.choose(r, 1, "everywhere")
        (fix,) = self.app.store.parse_fixes()
        self.assertEqual((fix["urn"], fix["was"], fix["feats"]), ("", f"NOUN {NOM}", GEN))
        self.assertEqual((r.sel["case"], r.sel["parse_fixed"]), ("Gen", "everywhere"))
        d = FixParseDialog(r, r.sel)
        self.assertEqual(d.list.curselection(), (1,))
        self.assertEqual(tuple(d.was[2:4]), ("NOUN", NOM))
        d.reset()
        self.assertEqual((r.sel["case"], r.sel["parse_fixed"], self.app.store.parse_fixes()), ("Nom", "", []))

    def test_one_that_is_different_from_the_rest(self):
        r = self.reader()
        self.choose(r, 1, "everywhere")
        self.choose(r, 2, "here")
        self.assertEqual((r.sel["case"], r.sel["parse_fixed"]), ("Acc", "here"))
        self.assertEqual(len(self.app.store.parse_fixes()), 2)
        FixParseDialog(r, r.sel).reset()                                    # back to what it is everywhere
        self.assertEqual((r.sel["case"], r.sel["parse_fixed"]), ("Gen", "everywhere"))
        self.choose(r, 0, "everywhere")                                     # what it was: nothing to correct
        self.assertEqual((r.sel["case"], self.app.store.parse_fixes()), ("Nom", []))

    def test_a_parse_the_tables_have_not_got(self):
        r = self.reader(form="λόγον")
        d = FixParseDialog(r, r.sel)
        self.assertEqual((d.rows, d.list.size()), ([], 0))
        d.save()
        self.assertIn("Pick a parse", d.status.cget("text"))
        d.another()
        w = next(w for w in d.top.winfo_children() if w.winfo_class() == "Toplevel")
        w.destroy()
        with mock.patch.object(parse_dialog, "ParseWindow", lambda app, top, lang, asked, done: done({**asked, "case": "Acc"})):
            d.another()
        d.save()
        self.assertEqual((r.sel["pos"], r.sel["case"], r.sel["parse_fixed"]), ("NOUN", "Acc", "here"))

    def test_the_buttons(self):
        r = self.reader()
        self.assertTrue(r.panel.parse_btn.winfo_manager())
        self.assertIn("Wrong parse? Choose another…", self.right_click(r, "λόγος"))
        r.select(next(k for k, (_, _, info) in enumerate(r.spans) if info["pos"] == "CCONJ"))      # καὶ has one form
        self.assertFalse(r.panel.parse_btn.winfo_manager())

    def test_it_goes_with_the_headword(self):
        r = self.reader()
        self.choose(r, 1, "here")
        i = r.sel
        self.app.store.set_lemma_fix(i["form_key"], i["orig_key"], "λέγω", "VERB", urn=APOLOGY, seq=i["seq"], start=i["start"])
        r.fixed(i)
        self.assertEqual((r.sel["lemma"], r.sel["parse_fixed"]), ("λέγω", ""))
        self.assertNotIn("Gen", r.sel["feats"])


if __name__ == "__main__":
    unittest.main()
