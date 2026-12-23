"""The Library page's Search tab, the buttons for choosing a parse, and the window with what a search finds. A small made-up
library in a temporary folder.

Run with:  python -m unittest tests.test_search_tab -v

Small windows open while it runs, nearly see-through."""
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.texts import search
from scriptorium.texts.search import Part, Query
from scriptorium.ui import library_page, library_search, parse_picker, places_window
from scriptorium.ui.places_window import PlacesWindow, SearchResults
from tests.test_quotes_window import APOLOGY, GAUL, ILIAD, WindowTest


class SearchTabTest(WindowTest):
    def setUp(self):
        super().setUp()
        for m in (places_window, parse_picker):
            for name in ("style_window", "bring_forward"):
                p = mock.patch.object(m, name, lambda top, *a: top.attributes("-alpha", 0.02))
                p.start()
                self.addCleanup(p.stop)
        self.page = library_page.LibraryPage(NS(app=self.app, s=1.0, top=self.root, page="library", pages={}), self.root)
        self.page.frame.pack(fill="both", expand=True)
        self.page.show_tab("search")
        self.tab = self.page.search
        self.root.update()

    def found(self, w) -> list[str]:
        self.wait(lambda: not w.running, "the search never ends")
        return [p.text() for p in w.places]

    def test_a_search_from_what_is_typed_to_the_reader(self):
        self.tab.choose_lang("grc")
        self.tab.rows[0].fill(Part("logos"))
        self.tab.rows[1].fill(Part("λέγω"))
        self.tab.choose_near("sentence")
        w = self.tab.search()
        self.assertEqual(self.found(w), ["καὶ [λόγον] [λέγει]."])
        self.assertIn("1 place in 1 text", w.count_lbl.cget("text"))
        self.assertIs(self.tab.search(), w)                     # the same again: the same window
        w.open_selected()
        self.assertEqual(self.app.opened, [APOLOGY])
        w.close()

    def test_what_is_left_out_and_put_right(self):
        self.tab.choose_lang("grc")
        self.assertIsNone(self.tab.search())
        self.assertIn("Type a word", self.tab.status.cget("text"))
        self.tab.rows[0].fill(Part("*", True))
        self.assertIsNone(self.tab.query())
        self.tab.rows[0].fill(Part("λογ*"))
        self.tab.words.delete(0, "end")
        self.tab.words.insert(0, "999")
        self.assertEqual(self.tab.query(), Query("grc", (Part("λογ*", True),), "within", search.FURTHEST))
        self.assertEqual(self.tab.words.get(), str(search.FURTHEST))
        self.tab.words.delete(0, "end")
        self.assertEqual(self.tab.query().words, 10)

    def test_a_word_no_text_has(self):
        self.tab.run(Query("grc", (Part("ξξξ"),)))
        w = PlacesWindow._open[("search", self.tab.query())]
        self.assertEqual(self.found(w), [])
        self.assertIn("None of your Greek texts has the word ξξξ", w.count_lbl.cget("text"))
        w.close()

    def test_only_some_texts(self):
        self.tab.choose_lang("grc")
        cid = self.app.library.add_category("Epic")
        inside = self.app.library.add_category("Homer", cid)
        self.app.library.set_category([ILIAD], inside)
        for scope, urns in ((("author", "Plato"), {APOLOGY}), (("category", str(cid)), {ILIAD}), (("text", ILIAD), {ILIAD}),
                            (("", ""), None)):
            self.assertEqual(search.in_scope(self.app.library, scope), urns)
        self.tab.refresh()
        names = self.tab.combo.cget("values")
        self.assertEqual([n.strip() for n in names][:5], ["all your Greek texts", "by Homer", "by Plato", "category: Epic",
                                                          "category: Homer"])
        self.tab.combo.current(2)
        self.tab._scope_chosen()
        self.tab.rows[0].fill(Part("", False, (("pos", "NOUN"),)))
        w = self.tab.search()
        self.found(w)
        self.assertEqual(w.found, [APOLOGY])
        w.close()

    def test_saving_and_forgetting_one(self):
        q = Query("la", (Part("omnis"), Part("Gallia", True)), "next", 10, True, ("text", GAUL))
        self.tab.fill(q)
        self.assertEqual(self.tab.query(), q)
        with mock.patch.object(library_search, "ask_text", lambda *a: "All Gaul"):
            self.tab.save()
            self.tab.save()                                     # by the same name: just one
        (saved,) = self.app.store.searches()
        self.assertEqual((saved["name"], search.from_text(saved["query"])), ("All Gaul", q))
        self.tab.forget(saved["id"])
        self.assertEqual(self.app.store.searches(), [])

    def test_the_last_one_is_there_when_you_come_back(self):
        q = Query("grc", (Part("λόγος"), Part("ὁ")), "within", 4)
        self.tab.run(q)
        PlacesWindow._open[("search", q)].close()
        again = library_page.LibraryPage(NS(app=self.app, s=1.0, top=self.root, page="library", pages={}), self.root)
        again.refresh()
        self.assertEqual(again.search.query(), q)
        again.search.clear()
        self.assertEqual(self.app.store.setting("search_query"), "")

    def test_more_words_and_fewer(self):
        self.tab.fill(Query("grc", (Part("ὁ"), Part("λόγος"))))
        self.tab.add_part()
        self.tab.rows[2].fill(Part("λέγω", False, (("mood", "Ind"),)))
        self.tab.remove_part(0)
        self.assertEqual(self.tab.query().parts, (Part("λόγος"), Part("λέγω", False, (("mood", "Ind"),))))
        self.tab.remove_part(0)
        self.assertEqual((self.tab.count, self.tab.near_chips["next"].winfo_manager()), (1, ""))

    def test_the_ones_to_try_can_all_be_run(self):
        for lang, its in library_search.EXAMPLES.items():
            for name, q in its:
                with self.subTest(name):
                    self.assertEqual(search.from_text(q.text()), q)
                    self.tab.fill(q)
                    self.assertEqual(self.tab.query(), q)
                    try:
                        list(search.find(self.app.library.path, q, self.app.vocab.parsed(lang)))
                    except search.Unknown:
                        pass                                    # (the made-up library hasn't got the word)

    def test_a_limit_and_one_text_of_a_search(self):
        source = SearchResults(self.app, Query("grc", (Part("λόγος"),)), "")
        self.assertEqual([e[0] for e in source.job(None, 1, None)()], ["place", "work", "more"])
        self.assertEqual([e[0] for e in source.job([ILIAD], None, None)()], [])


class ParsePickerTest(WindowTest):
    def picker(self, lang="grc", asked=None):
        p = parse_picker.ParsePicker(self.root, lang, asked or {}, 1.0)
        self.shown = lambda: {k for k, (lbl, _, _) in p.rows.items() if lbl.winfo_manager()}
        return p

    def test_only_what_goes_together(self):
        p = self.picker()
        self.assertEqual(self.shown(), set(p.rows))
        p.choose("pos", "NOUN")
        self.assertEqual(self.shown(), {"pos", "number", "gender", "case"})
        p.choose("case", "Gen")
        p.choose("pos", "VERB")
        p.choose("mood", "Sub")                                 # a subjunctive has no case
        self.assertEqual(p.asked, {"pos": "VERB", "mood": "Sub"})
        self.assertNotIn("case", self.shown())
        p.choose("mood", "Part")
        p.choose("case", "Gen")
        self.assertEqual(p.asked, {"pos": "VERB", "mood": "Part", "case": "Gen"})
        p.choose("case", "Gen")                                 # again: any case
        self.assertNotIn("case", p.asked)
        p.clear()
        self.assertEqual((p.asked, self.shown()), ({}, set(p.rows)))

    def test_the_window(self):
        got = []
        w = parse_picker.ParseWindow(self.app, self.root, "la", {"mood": "Sub"}, got.append)
        w.picker.choose("tense", "imperfect")
        self.assertEqual(w.said.cget("text"), "Imperfect subjunctive")
        w.close()
        self.assertEqual(got, [{"mood": "Sub", "tense": "imperfect"}])


if __name__ == "__main__":
    unittest.main()
