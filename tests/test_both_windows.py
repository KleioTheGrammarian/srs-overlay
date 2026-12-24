"""Greek and Latin together in the app's windows: the Practice page's Greek and Latin tab, the Bible in both languages, a text's
words that came from Greek, and the line in a grammar that says where the other one has the same rule.

Run with:  python -m unittest tests.test_both_windows -v

Small windows open while it runs, nearly see-through."""
import os
import tkinter as tk
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.texts import greek_and_latin
from scriptorium.texts.across import FROM_GREEK
from scriptorium.ui import (borrowed_words, both_bibles, both_page, grammar_page, half_known, import_dialog, library_page, models_open,
                            practice_page, reader_dialogs)
from scriptorium.ui.both_bibles import BothBibles
from scriptorium.ui.both_page import DECK, PARTS, BothPage
from scriptorium.ui.borrowed_words import SOUNDS, BorrowedWords
from tests import test_forms_window
from tests.test_form_drill import WORDS
from tests.test_grammar_links import make_grammar

AENEID, ODYSSEY = "urn:cts:latinLit:phi0690.phi003", "urn:cts:greekLit:tlg0012.tlg002"
JOHN = "urn:cts:greekLit:tlg0031.tlg004"
LATIN = "rēx barbarus hōram amat, barbarus poēta."
ITS_TEXTS = {AENEID: ("Virgil", "Aeneid", [(f"1.{n}", "l", LATIN) for n in range(1, 30)]),
             ODYSSEY: ("Homer", "Odyssey", [(f"1.{n}", "l", "ὁ λόγος τῆς χώρας λύει") for n in range(1, 30)]),
             JOHN: ("", "John", [("1.1", "p", "ὁ λόγος")])}
ITS_WORDS = {**WORDS, "barbarus": ("barbarus", "NOUN"), "hōram": ("hōra", "NOUN"),
             "poēta": ("poēta", "NOUN")}


class Base(test_forms_window.Base):
    def setUp(self):
        for name, its in (("TEXTS", ITS_TEXTS), ("WORDS", ITS_WORDS)):
            p = mock.patch.object(test_forms_window, name, its)
            p.start()
            self.addCleanup(p.stop)
        super().setUp()
        for module in (both_bibles, borrowed_words, import_dialog, reader_dialogs):
            for name, instead in (("style_window", lambda top: top.attributes("-alpha", 0.02)), ("bring_forward", lambda *a, **k: None)):
                if hasattr(module, name):
                    p = mock.patch.object(module, name, instead)
                    p.start()
                    self.addCleanup(p.stop)
        self.store.set_setting("languages", "grc,la")
        self.shown, self.looked_up, self.imports = [], [], []
        dicts = NS(look_up=lambda word, name=None: self.looked_up.append((word, name)))
        self.mgr = self.app.manager = NS(app=self.app, s=1.0, top=self.root, pages={"dicts": dicts}, show_page=self.shown.append,
                                         page="practice")
        self.app.open_manager = lambda: None
        self.addCleanup(self._close_all)

    @staticmethod
    def _close_all():
        BothBibles._open = None

    def tearDown(self):
        if BothBibles._open is not None:
            BothBibles._open.close()
        super().tearDown()

    def said(self, frame) -> str:
        """Everything written in a part of a window."""
        self.root.update()
        out = [frame.cget("text")] if isinstance(frame, tk.Label) else [frame.get("1.0", "end-1c")] if isinstance(frame, tk.Text) else []
        return "\n".join(out + [x for x in map(self.said, frame.winfo_children()) if x])

    def page(self, part: str):
        p = BothPage(self.mgr, self.root)
        p.frame.pack(fill="both", expand=True)
        its = p.show(part)
        self.root.update()
        return its


class TabTest(Base):
    def test_only_for_those_who_study_both(self):
        practice = practice_page.PracticePage(self.mgr, self.root)
        self.assertIn("both", practice.there)
        practice.choose("both")
        self.store.set_setting("languages", "la")
        practice.languages_changed()
        self.assertNotIn("both", practice.there)
        self.assertNotEqual(practice.tab, "both")

    def test_every_part(self):
        p = BothPage(self.mgr, self.root)
        p.frame.pack(fill="both", expand=True)
        for key in PARTS:
            its = p.show(key)
            self.root.update()
            self.assertTrue(its.frame.winfo_ismapped(), key)
            self.assertEqual(sum(x.frame.winfo_ismapped() for x in p.built.values()), 1)
            self.assertTrue(self.said(its.frame).strip(), key)
            self.assertEqual(self.store.setting("both_part"), key)
        self.assertEqual(BothPage(self.mgr, self.root).part, list(PARTS)[-1])
        self.assertIn("θεός", self.said(p.page("alike").frame))


class MatchTest(Base):
    def test_a_round(self):
        its = self.page("match")
        r = its.round
        a, b = r.pairs[:2]
        its.click(0, a.greek)
        self.assertEqual(its.chosen, (a.greek, ""))
        its.click(0, b.greek)                           # another one of the same side
        its.click(1, a.latin)
        self.assertEqual((r.done, len(r.wrong), its.chosen), ({}, 1, ("", "")))
        self.assertIn("0 of 7 · 1 wrong", its.said.cget("text"))
        for p in r.pairs:
            its.click(1, p.latin)
            its.click(0, p.greek)
        self.assertTrue(r.over)
        its.click(0, a.greek)                           # one that's done already
        self.assertEqual(its.chosen, ("", ""))
        its.make_cards("grc")
        cards = self.store.q("SELECT front, back FROM cards WHERE deck=?", (DECK,)).fetchall()
        self.assertEqual({c[0] for c in cards}, {a.greek, b.greek})         # (only the ones you had wrong)
        self.assertTrue(all(c[1].startswith("Latin: ") for c in cards), cards)
        its.make_cards("grc")
        self.assertIn("already", its.said.cget("text"))
        self.assertEqual(self.store.q("SELECT count(*) FROM cards WHERE deck=?", (DECK,)).fetchone()[0], 2)
        its.make_cards("la")
        self.assertEqual(self.store.q("SELECT count(*) FROM cards WHERE deck=?", (DECK,)).fetchone()[0], 4)
        its.start()
        self.assertFalse(its.round.done)
        self.wait(lambda: not self.root.tk.splitlist(self.root.tk.call("after", "info")), "it's never done with the colours")

    def test_only_words_in_your_cards(self):
        its = self.page("match")
        its.choose(True)
        self.assertEqual(its.round.pairs, [])
        self.assertIn("None of the commonest words", self.said(its.frame))
        self.know("λόγος", "rex", "pater")
        its.choose(True)
        self.assertLessEqual({p.greek for p in its.round.pairs}, {"λόγος", "βασιλεύς", "πατήρ", "ἄναξ", "τύραννος"})
        self.assertIn("λόγος", {p.greek for p in its.round.pairs})


class VerseTest(Base):
    def test_a_verse(self):
        with mock.patch.object(both_page, "pick_verse", side_effect=lambda across, rng, books: across.chapter("JOH", "1")[0]):
            its = self.page("verse")
            self.assertIn("John 1:1", self.said(its.shown.frame))
            its.box.insert("1.0", "In initio erat sermo")
            its.compare()
            said = self.said(its.answer.frame)
            self.assertIn("In principio erat Verbum", said)
            self.assertIn("You have ", said)
            for how in ("same", "sense"):
                self.assertTrue(its.answer.t.tag_ranges("how_" + how), how)
            its.choose("grc")
            self.assertIn("In principio", self.said(its.shown.frame))
            self.assertEqual(self.said(its.answer.frame).strip(), "")
            its.box.insert("1.0", "e)n a)rxh=| h)=n o( lo/gos")         # Beta Code
            its.compare()
            self.assertIn("ἐν ἀρχῇ ἦν ὁ λόγος", self.said(its.answer.frame))
            its.box.delete("1.0", "end")
            its.compare()                                                   # nothing of yours: only the Bible's
            self.assertNotIn("You have", self.said(its.answer.frame))
            its.chapter()
        self.assertEqual((BothBibles._open.code, BothBibles._open.chapter), ("JOH", "1"))

    def test_none_to_be_had(self):
        with mock.patch.object(both_page, "pick_verse", return_value=None):
            its = self.page("verse")
            self.assertIn("Choose another book", self.said(its.shown.frame))
            its.compare()
            its.chapter()
        self.assertIsNone(BothBibles._open)


class HalfKnownTest(Base):
    def test_the_list_and_its_cards(self):
        its = self.page("half")
        self.assertIn("Nothing here yet", its.said.cget("text"))
        its.make_cards()                                                    # (nothing happens)
        self.know("φιλοσοφία", "πατήρ")
        its.refresh()
        words = [h.word for h in its.rows]
        self.assertLessEqual({"philosophia", "pater"}, set(words))
        self.assertIn("you haven't got", its.said.cget("text"))
        its.table.choose(words.index("philosophia"))
        its.open_word()
        self.assertEqual(self.looked_up, [("philosophia", "lg")])
        offered = half_known.to_learn(self.app, "la", ["philosophia", "pater", "pater"])
        self.assertEqual([u for u, _ in offered.words], ["L:philosophia", "L:pater"])
        with mock.patch.object(both_page, "offer_cards") as offer:
            its.make_cards()
        self.assertEqual(offer.call_args.args[2:4], ("la", its.rows))
        its.choose("grc")
        self.assertIn("Nothing here yet", its.said.cget("text"))


class FormsTest(Base):
    def test_two_words(self):
        its = self.page("forms")
        its.show("λόγος", "servus")
        said = self.said(its.scroller.body)
        self.assertIn("λόγοις", said)
        self.assertIn("servōrum", said)
        self.assertIn("-ος is -us", its.note.cget("text"))
        its.show("λύω", "amō")
        self.assertGreater(len(its.chips), 8)
        for name in its.chips:
            its.choose(name)
        self.root.update()

    def test_what_s_typed(self):
        its = self.page("forms")

        def typed(greek: str, latin: str) -> tuple[str, str]:
            for box, word in zip(its.boxes, (greek, latin)):
                box.delete(0, "end")
                box.insert(0, word)
            its.typed()
            return its.words
        self.assertEqual(typed("lo/gos", "servus"), ("λόγος", "servus"))
        self.assertTrue(its.its)
        self.assertEqual(typed("ἀνήρ", ""), ("ἀνήρ", "vir"))               # its usual translation
        self.assertIn("no table of the forms of vir", its.note.cget("text"))
        self.assertEqual(typed("λύω", "servus"), ("λύω", "servus"))
        self.assertIn("One of them is a verb", its.note.cget("text"))
        typed("", "")
        self.assertIn("Type a Greek word", its.note.cget("text"))
        typed("ζζζ", "zzz")
        self.assertIn("ζζζ", its.note.cget("text"))


class TextsTest(Base):
    def test_opening_both(self):
        its = self.page("texts")
        opened = []

        def reader(urn):
            r = NS(top=tk.Toplevel(self.root), line_box=NS(numbering=NS(find=lambda cite: (int(cite.split(".")[1]) - 1, True)),
                                                           go=lambda k: opened.append((urn, k))))
            r.top.attributes("-alpha", 0.02)
            return r
        its.choose(AENEID)
        m = its.chosen()
        self.assertEqual((m.latin, m.greek), (AENEID, ODYSSEY))
        self.assertEqual(its.btn.cget("text"), "Open both")
        self.assertIn(m.note, its.note.cget("text"))
        with mock.patch.object(self.app, "open_reader", reader):
            its.open()
        self.assertEqual(opened, [(AENEID, 0), (ODYSSEY, 0)])

    def test_one_is_missing(self):
        its = self.page("texts")
        k = next(k for k, m in enumerate(its.models) if m.latin == AENEID and m.greek != ODYSSEY)
        its.table.choose(k)
        its._note()
        self.assertEqual(its.btn.cget("text"), "Import the Greek one…")
        with mock.patch.object(import_dialog, "ImportDialog") as dialog:
            its.open()
        self.assertEqual(dialog.call_args.kwargs["urns"], [its.models[k].greek])
        k = next(k for k, m in enumerate(its.models) if m.latin != AENEID and m.greek != ODYSSEY)
        its.table.choose(k)
        its._note()
        self.assertEqual(its.btn.cget("text"), "Import both…")

    def test_going_to_a_place(self):
        r = NS(line_box=NS(numbering=NS(find=lambda cite: None), go=self.fail))
        self.assertFalse(models_open.go_to(r, "9.9"))
        self.assertFalse(models_open.go_to(r, ""))


class BibleTest(Base):
    def open(self, *at) -> BothBibles:
        w = BothBibles.show(self.app, *at)
        self.root.update()
        return w

    def test_a_chapter(self):
        w = self.open()
        self.assertEqual((w.code, w.chapter, len(w.verses)), ("JOH", "1", 51))
        self.assertIs(BothBibles.show(self.app), w)
        self.assertEqual(w.which.cget("values")[-1], "21")
        v = w.verses[0]
        logos = v.greek.index("λόγος")
        partner = w.partner(0, 0, logos)
        self.assertTrue(v.latin[partner:].startswith("Verbum"))
        self.assertEqual(w.partner(0, 1, partner), logos)
        w._light((0, 0, logos))
        for t in w.boxes[0]:
            self.assertEqual(len(t.tag_ranges("lit")), 2)
        w._light(None)
        for t in w.boxes[0]:
            self.assertEqual(len(t.tag_ranges("lit")), 0)
        w.choose(0, 0, logos)
        said = w.said.cget("text")
        self.assertTrue(said.startswith("λόγος (word") and "verbum" in said and "236 of 386" in said, said)
        w.look_up()
        self.assertEqual(self.looked_up, [("λόγος", "gl")])
        w.choose(0, 1, partner)
        self.assertTrue(w.said.cget("text").startswith("verbum"))

    def test_every_word_can_be_clicked(self):
        """In a chapter put from the Greek, and one of the Old Testament's; -que and a crasis too."""
        for code, cite in (("LUK", "1.1"), ("GEN", "1.1")):
            w = self.open(code, cite)
            for n, v in enumerate(w.verses[:12]):
                for col, text in enumerate((v.greek, v.latin)):
                    for m in both_bibles.WORD.finditer(text):
                        w.choose(n, col, m.start())
                        self.assertTrue(w.said.cget("text"))
                        self.assertNotIn("()", w.said.cget("text"))
        self.assertIn("each put from the Hebrew", w.about.cget("text"))

    def test_turning(self):
        w = self.open("JOH", "21.3")
        self.assertEqual(w.chapter, "21")
        w.turn(1)
        self.assertEqual((w.code, w.chapter), ("ACT", "1"))
        w.turn(-1)
        self.assertEqual((w.code, w.chapter), ("JOH", "21"))
        first = w.books[0].code
        w.go(first)
        w.turn(-1)                                      # (there's nothing before)
        self.assertEqual((w.code, w.chapter), (first, w.across.chapters(first)[0]))
        w.go(first, "999.1")                            # a chapter there isn't
        self.assertEqual(w.chapter, w.across.chapters(first)[0])

    def test_in_the_reader(self):
        w = self.open("JOH", "3.1")
        with mock.patch("scriptorium.ui.translators_window.open_verse") as go:
            w.in_reader("la")
        self.assertEqual(go.call_args.args[2:], ("la", "JOH", "3.1"))


class BorrowedTest(Base):
    def open(self, urn: str) -> BorrowedWords:
        w = BorrowedWords(self.app, urn)
        self.root.update()
        return w

    def test_a_latin_text(self):
        counts = {"L:barbarus": 58, "L:hora": 29, "L:poeta": 29, "L:rex": 29, "amat": 29}       # (the small dictionaries lack them)
        with mock.patch.object(self.app.vocab, "coverage", return_value=NS(counts=counts)):
            w = self.open(AENEID)
        self.assertEqual(w.tab, "From Greek")
        self.assertEqual({(t.word, t.other) for t in w.lists["From Greek"]}, {("barbarus", "βάρβαρος"), ("hōra", "ὥρα"), ("poēta", "ποιητής")})
        self.assertEqual(w.lists["From Greek"][0].word, "barbarus")
        self.assertIn("3 different words of Aeneid", w.said.cget("text"))
        self.assertIn("βάρβαρος → barbarus:  -ος to -us", w.note.cget("text"))
        self.assertEqual(w._to_send(), {"kind": "across", "greek": "βάρβαρος", "latin": "barbarus"})
        w.look_up()
        self.assertEqual(self.looked_up, [("barbarus", "lg")])
        w.show_tab(SOUNDS)
        self.assertIsNone(w._to_send())
        self.assertIsNone(w.open_places())
        self.assertIn("→", w.note.cget("text"))
        for name in w.chips:
            w.show_tab(name)
        w.top.destroy()

    def test_a_greek_text(self):
        w = self.open(ODYSSEY)
        self.assertIn(("λόγος", "logos"), {(t.word, t.other) for t in w.lists["Taken into Latin"]})
        self.assertEqual(w.kinds["Taken into Latin"].how, FROM_GREEK)
        self.assertNotIn("From Latin", w.kinds)                             # (there are none)
        self.assertIn("λύω", {t.word for t in w.lists["Of one origin"]})
        w.top.destroy()

    def test_the_library_s_menu(self):
        page = NS(app=self.app, mgr=self.mgr, selected=AENEID, works={AENEID: {}, JOHN: {}, ODYSSEY: {}})

        def menu(urn: str) -> list[str]:
            page.selected = urn
            return [says for says, _ in library_page.LibraryPage.of_both(page)]
        self.assertEqual(menu(AENEID), ["Greek words in it…", "Its models and echoes…"])
        self.assertEqual(menu(JOHN), ["Words Latin has too…", "In Greek and Latin side by side…"])
        self.assertEqual(menu("urn:none"), [])
        self.store.set_setting("languages", "la")
        self.assertEqual(menu(AENEID), [])


class GrammarTest(Base):
    def setUp(self):
        super().setUp()
        self.closing = []

    def tearDown(self):
        for its in self.closing:
            its.close()
        super().tearDown()

    def page(self) -> grammar_page.GrammarPage:
        make_grammar(os.path.join(self.app.dir, "grammar.db"))
        p = grammar_page.GrammarPage(self.mgr, self.root)
        self.closing.append(p.gram)
        p.frame.pack(fill="both", expand=True)
        p.refresh()
        self.root.update()
        return p

    def of(self, p, book: str, n: str) -> str:
        p.open_at(book, p.gram.find_number(book, n))
        self.root.update()
        return p.text.t.get("1.0", "end")

    def test_the_same_rule_in_the_other(self):
        rule = greek_and_latin.Rule("Made up", "1824-1826", "100", "They're the same.")
        with mock.patch.object(greek_and_latin, "rules", return_value=(rule,)):
            p = self.page()
            numbers = {b: [r[0] for r in p.gram.db.execute("SELECT n FROM sections WHERE book=? AND n != ''", (b,))]
                       for b in ("smyth", "ag")} if hasattr(p.gram, "db") else {}
            self.assertIn("1824", [n.split(" ")[0] for n in numbers.get("smyth", ["1824"])])
            said = self.of(p, "smyth", "1824")
            self.assertIn("In Latin:  Allen & Greenough § 100, Made up\nThey're the same.", said)
            self.assertEqual(said.count("Made up"), 1)                      # (once for its three sections)
            self.store.set_setting("languages", "grc")
            p.languages_changed()
            self.assertNotIn("Made up", p.text.t.get("1.0", "end"))

    def test_going_there_and_back(self):
        p = self.page()
        there = next(n.split(" ")[0] for (n,) in p.gram.db.execute("SELECT n FROM sections WHERE book='ag' AND n != '' ORDER BY ord"))
        rule = greek_and_latin.Rule("Made up", "1824", there, "")
        with mock.patch.object(greek_and_latin, "rules", return_value=(rule,)):
            self.of(p, "smyth", "1824")
            self.assertEqual([b for b, _ in p.others], ["ag"])
            p._ref("o0")
            self.root.update()
            self.assertEqual(p.book, "ag")
            self.assertIn("In Greek:  Smyth § 1824, Made up", p.text.t.get("1.0", "end"))
            p.back()                                    # over the end of the one book into the other
            self.assertEqual((p.book, p.hist.i), ("smyth", 0))
            self.assertIn("In Latin:", p.text.t.get("1.0", "end"))
            p.forward()
            self.assertEqual(p.book, "ag")
            p.back()
            self.assertIn(("In both languages: Made up", {"kind": "counterpart", "rule": "Made up"}), p._to_send())


class CardTest(Base):
    def test_a_card_across(self):
        self.assertTrue(both_page.cross_card(self.app, "λόγος"))
        self.assertFalse(both_page.cross_card(self.app, "λόγος"))
        self.assertFalse(both_page.cross_card(self.app, "ζζζ"))
        front, back = self.store.q("SELECT front, back FROM cards WHERE deck=?", (DECK,)).fetchone()
        self.assertEqual((front, back.split("\n")[0]), ("λόγος", "Latin: verbum, sermō, ratiō, ōrātiō"))


