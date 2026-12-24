"""The dictionaries from Greek to Latin and back in the app's windows: the Dictionaries page, the reader's side panel, and the window
that shows how translators put a word.

Run with:  python -m unittest tests.test_across_windows -v

Small windows open while it runs, nearly see-through."""
import tkinter as tk
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.importing import vulgate
from scriptorium.notebook.nodes import KINDS
from scriptorium.ui import dictionary_page, import_dialog, translators_window
from scriptorium.ui.across_line import to_other
from scriptorium.ui.scroller import Scroller
from scriptorium.ui.translators_window import TranslatorsWindow
from tests.test_quotes_window import APOLOGY, WindowTest as Base


class AcrossWindowsTest(Base):
    def setUp(self):
        super().setUp()
        for module in (translators_window, import_dialog):
            for name, instead in (("style_window", lambda top: top.attributes("-alpha", 0.02)), ("bring_forward", lambda *a, **k: None)):
                p = mock.patch.object(module, name, instead)
                p.start()
                self.addCleanup(p.stop)
        self.addCleanup(TranslatorsWindow._open.clear)
        self.app.store.set_setting("languages", "grc,la")
        self.shown = []
        self.app.manager = NS(app=self.app, s=1.0, top=self.root, pages={}, show_page=self.shown.append)
        self.app.open_manager = lambda: None
        self.app.setup = None

    def tearDown(self):
        for w in list(TranslatorsWindow._open.values()):
            w.close()
        super().tearDown()

    def page(self) -> dictionary_page.DictionaryPage:
        p = self.app.manager.pages["dicts"] = dictionary_page.DictionaryPage(self.app.manager, self.root)
        p.frame.pack(fill="both", expand=True)
        p.refresh()
        self.root.update()
        return p

    @staticmethod
    def texts(w: tk.Misc) -> list[str]:
        out = [w.cget("text")] if isinstance(w, tk.Label) else []
        return out + [t for x in w.winfo_children() for t in AcrossWindowsTest.texts(x)]

    def test_the_page(self):
        p = self.page()
        self.assertIsInstance(p.scroller, Scroller)
        self.assertLessEqual({"From one to the other", "Greek → Latin", "Latin → Greek"}, set(self.texts(p.shelf)))
        p.open_dict("gl")
        self.assertIn("Under each word is how it’s known", p.text.t.get("1.0", "end"))
        self.assertEqual((p.title.cget("text"), p.hint.cget("text")), ("Greek → Latin", "Type Greek or Latin, and press Enter"))

        def typed(word: str):
            p.search.delete(0, "end")
            p.search.insert(0, word)
            p._enter()
            return p.dict, p._shown_head()
        self.assertEqual(typed("λόγος"), ("gl", "λόγος"))
        said = p.text.t.get("1.0", "end")
        self.assertIn("1. verbum", said)
        self.assertIn("the usual word · in the Bible 236 of 386 times", said)
        self.assertEqual(typed("o)rgh/"), ("gl", "ὀργή"))               # Beta Code
        self.assertEqual(typed("ira"), ("lg", "īra"))                   # Latin, which opens the other one
        self.assertEqual(typed("ὀργή"), ("gl", "ὀργή"))
        p.look_up("sermo")                                              # a click on a word goes across
        self.assertEqual((p.dict, p._shown_head()), ("lg", "sermō"))
        p.back()
        self.assertEqual((p.dict, p._shown_head()), ("gl", "ὀργή"))
        p.look_up("ζζζζ", "gl")
        self.assertIn("There’s no Latin here yet for the Greek word ζζζζ", p.text.t.get("1.0", "end"))
        self.assertEqual(p.hist.current["dict"], "gl")

    def test_by_its_english(self):
        p = self.page()
        p.open_dict("lg")
        p.set_mode("english")
        p.search.insert(0, "sword")
        p._enter()
        self.assertGreater(p.results.size(), 2)
        self.assertIn("sword", p.text.t.get("1.0", "end").lower())

    def test_only_for_those_who_study_both(self):
        self.app.store.set_setting("languages", "grc")
        p = self.page()
        self.assertNotIn("From one to the other", self.texts(p.shelf))
        p.open_dict("gl")
        self.assertEqual(p.showing, "shelf")
        self.assertIsNone(to_other(self.app, "grc"))
        self.app.store.set_setting("languages", "grc,la")
        p.languages_changed()
        self.assertIn("Greek → Latin", self.texts(p.shelf))

    def test_the_side_panel(self):
        r = self.open(APOLOGY)
        panel = r.panel
        self.assertLessEqual({"gl", "lg"}, set(panel.dict_chips))
        panel.lookup("λόγος")
        self.root.update()
        self.assertEqual(panel.w_across.cget("text"), "Latin: verbum, sermō, ratiō, ōrātiō")
        self.assertTrue(panel.w_across.winfo_manager())
        panel.show_across("λόγος")
        self.assertEqual((panel.dict_name, panel.dict_chips["gl"].winfo_manager(), panel.dict_chips["lg"].winfo_manager()),
                         ("gl", "pack", ""))
        said = panel.dict_text.get("1.0", "end")
        self.assertIn("236 of 386", said)
        self.assertIn("How translators put it…", said)
        panel.lookup("verbum")                                          # it stays in the ones that go across
        self.assertEqual((panel.dict_name, panel.w_across.cget("text").split(",")[0]), ("lg", "Greek: λόγος"))
        panel.lookup("ζζζζ")
        self.assertIn("There’s no Latin for ζζζζ here yet", panel.dict_text.get("1.0", "end"))
        self.assertFalse(panel.w_across.winfo_manager())
        self.app.store.set_setting("across_line", 0)
        panel.lookup("λόγος")
        self.assertFalse(panel.w_across.winfo_manager())

    def test_a_panel_for_one_language(self):
        self.app.store.set_setting("languages", "grc")
        r = self.open(APOLOGY)
        self.assertFalse({"gl", "lg"} & set(r.panel.dict_chips))
        r.panel.lookup("λόγος")
        self.assertEqual(r.panel.w_across.cget("text"), "")

    def test_how_translators_put_it(self):
        word = self.app.lexicon.across["grc"].across.word("λόγος")
        w = TranslatorsWindow.show(self.app, word)
        self.assertIs(TranslatorsWindow.show(self.app, word), w)
        self.root.update()
        self.assertEqual([x.word.head for x in w.rows[:2]], ["verbum", "sermō"])
        self.assertEqual(w.rows[0].greek, 236)
        said = w.text.t.get("1.0", "end")
        self.assertTrue(said.startswith("Matthew "), said[:60])         # (the Psalms come after)
        hits = w.text.t.tag_ranges("hit")
        self.assertGreater(len(hits), 100)
        lit = {w.text.t.get(a, b) for a, b in zip(hits[::2], hits[1::2])}
        self.assertTrue(all(x[:1] in "λΛ" or x.lower().startswith("verb") for x in lit), lit)
        w.table.tree.selection_set("1")
        self.root.update()
        self.assertIn("sermone", w.text.t.get("1.0", "end"))
        w.show_side("hebrew")
        self.root.update()
        self.assertEqual((w.rows[0].word.head, w.rows[0].hebrew), ("verbum", 321))
        before = len(w.text.t.get("1.0", "end"))
        self.assertGreater(before, 1000)
        w._ref("more|120")
        self.assertGreater(len(w.text.t.get("1.0", "end")), before)
        self.page()
        w.look_up()
        self.assertEqual((self.shown, self.app.manager.pages["dicts"]._shown_head()), (["dicts"], "verbum"))

    def test_from_a_verse_to_the_text(self):
        word = self.app.lexicon.across["grc"].across.word("λόγος")
        w = TranslatorsWindow.show(self.app, word)
        with mock.patch.object(import_dialog, "ImportDialog") as dialog:
            w._ref("la|JOH|1.1")
            w._ref("grc|NEH|1.1")
        self.assertEqual([c.kwargs["urns"] for c in dialog.call_args_list],
                         [["urn:cts:latinLit:vulgate.joh"], ["urn:cts:greekLit:tlg0527.tlg018"]])
        with mock.patch.object(vulgate, "beside", return_value=APOLOGY), mock.patch.object(vulgate, "greek_cite", return_value="17b"):
            w._ref("grc|JOH|1.1")
        r = self.app.readers[APOLOGY]
        self.assertIsNotNone(r.sel)

    def test_on_a_graph(self):
        entry, = self.app.lexicon.across["la"].entries("ira")
        of = KINDS["entry"].of(entry)
        shown = KINDS["entry"].shown(NS(app=self.app), of)
        self.assertEqual((shown.title, shown.opens), ("īra · Greek", ("entry", "īra", "lg")))


for name in [n for n in dir(Base) if n.startswith("test_")]:            # (those are test_quotes_window's own)
    setattr(AcrossWindowsTest, name, None)


if __name__ == "__main__":
    import unittest
    unittest.main()
