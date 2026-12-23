"""Fill-the-gap cards (texts/gaps.py), answers typed in the pop-up, and the window for a card that won't stick
(ui/stuck_card.py): with a small made-up library and cards, in a temporary folder.

Run with:  python -m unittest tests.test_gaps -v

Small windows open while it runs, nearly see-through."""
import os
import random
import sqlite3
import tempfile
import time
import tkinter as tk
import traceback
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium import app as appmod
from scriptorium.core.store import Store, struggling
from scriptorium.core.vocab import lemma_unit
from scriptorium.lang.languages import match_key
from scriptorium.texts import sentences
from scriptorium.texts.gaps import BLANK, clue, gap_for
from scriptorium.ui import cards_page, overlay, stuck_card
from scriptorium.ui.platform import SHORTCUT_STATE
from tests import test_places_window
from tests.test_concordance import make_library
from tests.test_sentences import FIN, HOMER, PLATO

WORDS = {"λόγον": ("λόγος", "NOUN"), "λέγει": ("λέγω", "VERB", FIN), "ἔχει": ("ἔχω", "VERB", FIN), "ὁ": ("ὁ", "DET"),
         "καὶ": ("καί", "CCONJ"), "ἄειδε": ("ἀείδω", "VERB", FIN), "θεὸν": ("θεός", "NOUN"), "θεὸς": ("θεός", "NOUN")}
TEXTS = {PLATO: ("Plato", "Republic", [("327a", "p", "ὁ λόγος καὶ λόγον ἔχει καλός. ὁ θεὸς λόγον λέγει καλός. ὁ ἀνὴρ"),
                                       ("327b", "p", "καλός λέγει κακός. λόγον λέγει θεός.")]),
         HOMER: ("Homer", "Iliad", [("1.1", "l", "ὁ θεὸς ἄειδε"), ("1.2", "l", "λόγον κακός καλός.")])}


def unit(word):
    return lemma_unit(match_key(word))


class Base(unittest.TestCase):
    """The real App's part in it, with the rest of the app left out."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("420x900")
        self.errors, self.balloons, self.opened = [], [], []
        self.root.report_callback_exception = lambda *e: self.errors.append("".join(traceback.format_exception(*e)))
        make_library(os.path.join(tmp.name, "library.db"), TEXTS, [], WORDS)
        db = sqlite3.connect(os.path.join(tmp.name, "library.db"))
        db.execute("UPDATE works SET edition = urn || '.perseus', source = 'greekLit', engine = 'lookup'")
        db.commit()
        db.close()
        its = test_places_window.App(self.root, tmp.name, None)
        a = self.app = appmod.App.__new__(appmod.App)
        a.__dict__.update(its.__dict__)
        a.answers, a.changed = appmod.new_answers(), lambda *k, **kw: None
        a.overlay_closed, a.hotkey = lambda: None, lambda hk: ""
        a.shell = NS(balloon=lambda *b: self.balloons.append(b))
        a.open_reader = lambda urn: NS(go_to=lambda *at: self.opened.append((urn, *at)))
        a.sentences = sentences.Sentences(tmp.name, a.library.path)
        self.addCleanup(its.close)
        self.addCleanup(a.sentences.close)
        self.store = a.store
        fake = NS(work_area_of_main_monitor=lambda: (0, 0, 1200, 800), foreground=lambda: 0, CLICK_TAKES_KEYBOARD=False,
                  HOTKEY_REVIEW=1, **{k: lambda *a: 0 for k in ("handle", "make_overlay_window", "rounded_corners", "hide",
                                                                "show_no_activate", "set_no_activate", "activate")})
        for p in (mock.patch.object(overlay, "system", fake),
                  mock.patch.object(stuck_card, "style_window", lambda top: top.attributes("-alpha", 0.02)),
                  mock.patch.object(stuck_card, "bring_forward", lambda top: None)):
            p.start()
            self.addCleanup(p.stop)
        self.logos = self.card("ὁ λόγος", "word, speech")

    def tearDown(self):
        self.root.update()
        self.root.destroy()
        self.assertFalse(self.errors, "\n".join(self.errors))

    def card(self, front, back, gap=False, word=None, **more):
        now = time.time()
        i = self.store.add(front, back, now=now - 100 + self.store.stats(now)["total"])
        if word:
            self.store.q("UPDATE cards SET word=? WHERE id=?", (word, i))
        for k, v in more.items():
            self.store.q(f"UPDATE cards SET {k}=? WHERE id=?", (v, i))
        self.store.set_gap([i], gap)
        return i

    def listed(self):
        """Have the list of sentences made."""
        self.app.sentences.bring_up_to_date(self.app.library.stamp)
        self.app.sentences._thread.join(20)
        self.assertEqual(self.app.sentences.error, "")


class GapTest(Base):
    def gap(self, word, **kw):
        return gap_for(self.app.sentences.path, self.app.vocab, self.app.library, unit(word), **kw)

    def test_the_word_is_left_out_wherever_it_is(self):
        self.listed()
        gaps = {(g := self.gap("λόγος", rng=random.Random(n))).quote.text: g for n in range(30)}
        self.assertEqual({t: g.text for t, g in gaps.items()},
                         {"ὁ λόγος καὶ λόγον ἔχει καλός.": f"ὁ {BLANK} καὶ {BLANK} ἔχει καλός.",
                          "ὁ θεὸς λόγον λέγει καλός.": f"ὁ θεὸς {BLANK} λέγει καλός.",
                          "ὁ θεὸς ἄειδε\nλόγον κακός καλός.": f"ὁ θεὸς ἄειδε\n{BLANK} κακός καλός."})
        got = gaps["ὁ θεὸς λόγον λέγει καλός."]
        self.assertEqual((got.word, got.place), ("λόγον", "Plato, Republic 327a"))

    def test_another_one_than_the_last(self):
        self.listed()
        for n in range(12):
            text = self.gap("λόγος", rng=random.Random(n)).quote.text
            self.assertNotEqual(self.gap("λόγος", avoid=text, rng=random.Random(n)).quote.text, text)
        only = self.gap("ἀείδω")
        self.assertEqual(self.gap("ἀείδω", avoid=only.quote.text), only)            # there's no other

    def test_no_sentence_and_no_list(self):
        self.assertIsNone(self.gap("λόγος"))                                        # it hasn't been made
        self.listed()
        self.assertIsNone(self.gap("ἵππος"))

    def test_what_it_means(self):
        lexicon = NS(gloss=lambda head: f"[{head}]")
        for front, back, said in (("ὁ λόγος", "word", "word"), ("word", "ὁ λόγος", "word"),
                                  ("ὁ λόγος", "word (cf. λέγω)", "[λόγος]")):
            self.assertEqual(clue(NS(front=front, back=back), unit("λόγος"), lexicon), said)

    def test_kept_with_the_card(self):
        self.assertFalse(self.store.has_gaps())
        before = self.store.get(self.logos)
        self.store.set_gap([self.logos], True)
        self.store.set_hint(self.logos, " logic ")
        card = self.store.get(self.logos)
        self.assertEqual((self.store.has_gaps(), card.gap, card.hint, card.sched), (True, True, "logic", before.sched))
        self.store.update_text(self.logos, "λόγος", "word", "Default")
        self.assertTrue(self.store.get(self.logos).gap)


class PopupTest(Base):
    def setUp(self):
        super().setUp()
        self.ov = self.app.overlay = overlay.Overlay(self.app)
        self.ov.win.attributes("-alpha", 0.02)

    def key(self, keysym, state=0):
        self.ov._on_key(NS(keysym=keysym, state=state))

    def front(self):
        return self.ov.front_lbl.cget("text")

    def shown(self, w):
        return bool(w.winfo_manager())

    def test_a_gap_card(self):
        self.listed()
        self.store.set_gap([self.logos], True)
        self.app.review_now()
        asked = self.front()
        self.assertIn(BLANK, asked)
        self.assertEqual((self.shown(self.ov.clue_btn), self.shown(self.ov.clue_lbl)), (True, False))
        self.ov.reveal()                                                # without having asked what it means
        self.assertEqual((self.shown(self.ov.clue_btn), self.shown(self.ov.clue_lbl)), (False, True))
        self.assertNotIn(BLANK, self.front())
        self.assertRegex(self.ov.clue_lbl.cget("text"), "Plato, Republic|Homer, Iliad")
        self.assertRegex(self.ov.back_lbl.cget("text"), "^λόγο[νς]\nὁ λόγος\nword, speech$")
        self.ov.rate(7)
        self.app.undo_answer()                                          # the same sentence comes back or another does
        self.assertNotIn(BLANK, self.front())

    def test_the_meaning_is_there_when_you_ask(self):
        self.listed()
        self.store.set_gap([self.logos], True)
        self.card("ἕν", "one")
        self.app.review_now()
        asked = self.front()
        self.ov.clue_btn.command()
        self.assertEqual((self.ov.clue_lbl.cget("text"), self.shown(self.ov.clue_lbl)), ("word, speech", True))
        self.assertEqual((self.shown(self.ov.clue_btn), self.front(), self.ov.revealed), (False, asked, False))
        self.ov._reload_card()                                          # it stays when the card is edited
        self.assertEqual((self.shown(self.ov.clue_btn), self.shown(self.ov.clue_lbl)), (False, True))
        self.ov.reveal()
        self.assertRegex(self.ov.clue_lbl.cget("text"), "Plato, Republic|Homer, Iliad")
        self.key("m")                                                   # too late
        self.assertRegex(self.ov.clue_lbl.cget("text"), "Plato, Republic|Homer, Iliad")
        self.ov.rate(7)
        self.assertEqual((self.front(), self.shown(self.ov.clue_btn), self.shown(self.ov.clue_lbl)), ("ἕν", False, False))
        self.key("m")                                                   # a card with no sentence has none to show
        self.assertFalse(self.shown(self.ov.clue_lbl))

    def test_asking_for_the_meaning_with_the_keyboard(self):
        self.listed()
        self.store.set_gap([self.logos], True)
        for key in ("m", "Greek_mu"):
            self.app.review_now()
            self.ov.engaged = True
            self.ov._default_hint()
            self.assertIn("M the meaning", self.ov.hint_lbl.cget("text"))
            self.key(key)
            self.assertEqual((self.shown(self.ov.clue_lbl), self.ov.revealed), (True, False))
            self.assertNotIn("meaning", self.ov.hint_lbl.cget("text"))
            self.ov.close()
        self.store.set_setting("type_answers", "1")                     # M is a letter of what you're typing, then
        self.app.review_now()
        self.ov.engaged = True
        self.ov._default_hint()
        self.assertIn("+M shows the meaning", self.ov.hint_lbl.cget("text"))
        with mock.patch.object(self.ov.answer_box, "focus_get", lambda: self.ov.answer_box):
            self.key("m")
            self.assertFalse(self.shown(self.ov.clue_lbl))
            self.key("m", SHORTCUT_STATE)
        self.assertEqual((self.shown(self.ov.clue_lbl), self.shown(self.ov.answer_box)), (True, True))

    def test_the_sentence_stays_while_its_card_does(self):
        self.listed()
        self.store.set_gap([self.logos], True)
        self.card("ἕν", "one")
        self.app.review_now()
        asked = self.front()
        self.ov._reload_card()                                          # it was edited, say
        self.assertEqual(self.front(), asked)
        self.ov.reveal()
        whole = self.front()
        self.ov.rate(7)
        self.ov.undo()
        self.assertEqual(self.front(), whole)

    def test_with_no_sentence_it_shows_as_its_written(self):
        self.listed()
        self.card("ἵππος", "horse", gap=True)
        self.store.set_off([self.logos], True)
        self.app.review_now()
        self.assertEqual((self.front(), self.shown(self.ov.clue_lbl)), ("ἵππος", False))
        self.assertFalse(self.shown(self.ov.clue_btn))
        self.ov.reveal()
        self.assertEqual(self.ov.back_lbl.cget("text"), "horse")

    def test_nothing_to_type_in_unless_you_want_it(self):
        self.app.review_now()
        self.assertFalse(self.ov.typing or self.shown(self.ov.answer_box) or self.ov.engaged)

    def test_a_pop_up_by_itself_never_has_a_box(self):
        self.store.set_setting("type_answers", "1")
        self.app.review_now(quiet=True)
        self.assertFalse(self.ov.typing or self.shown(self.ov.answer_box) or self.ov.engaged)
        self.ov.close()
        self.app.review_seen(quiet=True)
        self.assertFalse(self.ov.typing)

    def typed(self, text):
        self.ov.answer_box.insert(0, text)
        self.ov._name_reveal()

    def test_typing_an_answer(self):
        self.store.set_setting("type_answers", "1")
        self.app.review_now()
        self.assertTrue(self.ov.engaged and self.shown(self.ov.answer_box))
        self.assertEqual(self.ov.reveal_btn.cget("text"), "Show answer")
        self.typed("the speech")
        self.assertEqual(self.ov.reveal_btn.cget("text"), "Check")
        self.ov.reveal()
        self.assertFalse(self.shown(self.ov.answer_box))
        self.assertEqual((self.ov.suggested, self.ov.verdict_lbl.cget("text")),
                         (7, "You typed: the speech\nThat's on the card."))
        self.assertEqual(self.ov.chips[7].cget("bg"), overlay.RATING_COLORS[7])
        self.assertEqual(self.store.q("SELECT COUNT(*) FROM reviews").fetchone()[0], 0)     # only suggested
        self.key("4")                                                   # you choose another
        self.assertEqual(self.store.q("SELECT rating FROM reviews").fetchone()[0], 4)

    def test_enter_takes_whats_suggested(self):
        self.store.set_setting("type_answers", "1")
        self.app.review_now()
        self.typed("dog")
        self.key("Return")
        self.assertTrue(self.ov.revealed)
        self.assertEqual(self.ov.suggested, 3)
        self.key("Return")
        self.assertEqual(self.store.q("SELECT rating FROM reviews").fetchone()[0], 3)

    def test_what_you_type_does_nothing_else(self):
        """Space, a number and E are letters of the answer while the box has the keyboard."""
        self.store.set_setting("type_answers", "1")
        self.app.review_now()
        with mock.patch.object(self.ov.answer_box, "focus_get", lambda: self.ov.answer_box), \
                mock.patch.object(self.ov, "_edit") as edit:
            for k, state in (("space", 0), ("e", 0), ("7", 0), ("z", SHORTCUT_STATE)):
                self.key(k, state)
            self.assertFalse(self.ov.revealed or edit.called)
            self.key("Return")
        self.assertTrue(self.ov.revealed)

    def test_the_word_in_a_gap(self):
        self.listed()
        self.store.set_gap([self.logos], True)
        self.store.set_setting("type_answers", "1")
        self.store.set_setting("type_accents", "1")
        self.app.review_now()
        gap = self.ov.gaps[self.logos][0]
        self.typed(gap.word)
        self.ov.reveal()
        self.assertEqual(self.ov.suggested, 7)

    def test_a_new_card_starts_clean(self):
        self.store.set_setting("type_answers", "1")
        self.card("ἕν", "one")
        self.app.review_now()
        self.typed("word")
        self.ov.reveal()
        self.ov.rate(7)
        self.assertEqual((self.ov.answer_box.get(), self.ov.suggested), ("", None))
        self.assertFalse(self.shown(self.ov.verdict_lbl))
        self.assertEqual(self.ov.chips[7].cget("bg"), overlay.SURFACE)
        self.app.undo_answer()                                          # back with the ratings: nothing to type
        self.assertTrue(self.ov.revealed)
        self.assertFalse(self.shown(self.ov.answer_box) or self.shown(self.ov.verdict_lbl))

    def test_your_hint(self):
        self.store.set_hint(self.logos, "logic")
        self.app.review_now()
        self.assertTrue(self.shown(self.ov.own_hint_btn))
        self.assertFalse(self.shown(self.ov.own_hint_lbl))
        self.ov.own_hint_btn.command()
        self.assertEqual((self.ov.own_hint_lbl.cget("text"), self.ov.revealed), ("Your hint: logic", False))
        self.ov.reveal()
        self.assertTrue(self.shown(self.ov.own_hint_lbl))

    def test_help_for_one_that_wont_stick(self):
        other = self.card("ἕν", "one")
        self.app.review_now()
        self.ov.reveal()
        self.assertFalse(self.shown(self.ov.stuck_btn))
        self.ov.close()
        self.store.q("UPDATE cards SET lapses=3 WHERE id=?", (self.logos,))
        self.app.review_now()
        self.assertFalse(self.shown(self.ov.stuck_btn))                 # not before the answer
        self.ov.reveal()
        self.assertTrue(self.shown(self.ov.stuck_btn))
        self.ov.stuck_btn.command()
        win = stuck_card.StuckCard._open
        win.set_aside()                                                 # the pop-up goes on, with nothing recorded
        self.assertEqual((self.ov.card.id, self.ov.revealed), (other, False))
        self.assertEqual(self.store.q("SELECT COUNT(*) FROM reviews").fetchone()[0], 0)
        win.close()


class StuckCardTest(Base):
    def open(self, i=None, **kw):
        win = stuck_card.StuckCard.show(self.app, i or self.logos, **kw)
        self.addCleanup(lambda: setattr(stuck_card.StuckCard, "_open", None))
        self.root.update()
        return win

    def test_when_a_card_is_struggling(self):
        self.assertFalse(struggling(self.store.get(self.logos)))
        self.store.q("UPDATE cards SET lapses=3 WHERE id=?", (self.logos,))
        self.assertTrue(struggling(self.store.get(self.logos)))
        ids = {i for (i,) in self.store.q("SELECT id FROM cards WHERE lapses >= 3")}
        self.assertEqual(ids, {self.logos})

    def test_a_sentence_and_another(self):
        self.listed()
        win = self.open()
        first = win.sentence.cget("text")
        self.assertIn("λόγο", first)
        win.another_btn.command()
        self.assertNotEqual(win.sentence.cget("text"), first)
        win.open_btn.command()
        self.assertEqual(self.opened, [(win.gap.quote.urn, *win.gap.quote.start)])
        win.gap_btn.command()
        self.assertTrue(self.store.get(self.logos).gap)
        self.assertEqual(win.gap_btn.cget("text"), "Ask for it as it's written")

    def test_with_none_it_says_why(self):
        self.listed()
        win = self.open(self.card("ἵππος", "horse"))
        self.assertIn("None of your texts", win.place.cget("text"))
        win = self.open(self.card("ἐν ταῖς Ἀθήναις", "in Athens"))      # the same window goes to it
        self.assertIn("isn't one word", win.place.cget("text"))
        self.assertEqual(win.front.cget("text"), "ἐν ταῖς Ἀθήναις")
        self.assertEqual(win.row.shown, [])

    def test_the_words_its_mixed_up_with(self):
        self.card("ὁ λόχος", "ambush, company")
        self.card("τὸ ἔπος", "word")
        win = self.open()
        said = [w.cget("text") for box in win.mix.winfo_children() for w in box.winfo_children()]
        self.assertEqual([t for t in said if "it" in t or "means" in t], ["looks like it", "means nearly the same"])
        self.assertIn("ὁ λόχος", said)

    def test_your_hint_is_kept(self):
        done = []
        win = self.open(on_done=lambda: done.append(1))
        win.hint.insert("1.0", "logic, -logy\n")
        win.close()
        self.assertEqual((self.store.get(self.logos).hint, len(done)), ("logic, -logy", 1))
        win = self.open()
        self.assertEqual(win.hint.get("1.0", "end-1c"), "logic, -logy")
        win.hint.delete("1.0", "end")
        win = self.open(self.card("ἵππος", "horse"))                    # going to another card keeps it too
        self.assertEqual(self.store.get(self.logos).hint, "")

    def test_setting_it_aside_and_bringing_it_back(self):
        win = self.open()
        win.aside_btn.command()
        self.assertTrue(self.store.get(self.logos).off)
        self.assertEqual(win.aside_btn.cget("text"), "Bring it back")
        win.aside_btn.command()
        self.assertFalse(self.store.get(self.logos).off)

    def test_a_card_that_has_gone(self):
        win = self.open()
        self.store.delete([self.logos])
        win.load(self.logos)
        self.assertFalse(win.top.winfo_exists())


class CardsPageTest(Base):
    def editor(self, ids=()):
        page = NS(app=self.app, s=1.0, delete=lambda: None, mgr=NS(top=self.root), selected_ids=lambda: list(ids))
        ed = cards_page.Editor(page, self.root)
        ed.frame.pack(fill="both", expand=True)
        return ed

    def test_one_card(self):
        self.listed()
        ed = self.editor()
        ed.load([self.logos])
        self.assertTrue(ed.gap_tick.winfo_manager())
        self.assertFalse(ed.gap_on.get() or ed.gap_note.winfo_manager() or ed.stuck_btn.winfo_manager())
        ed.gap_on.set(True)
        ed._set_gap()
        ed.load([self.logos], keep_dirty=True)
        self.assertTrue(self.store.get(self.logos).gap)
        self.assertIn("Another sentence each time, such as: ", ed.gap_note.cget("text"))
        self.store.q("UPDATE cards SET lapses=4 WHERE id=?", (self.logos,))
        ed.load([self.logos])
        self.assertTrue(ed.stuck_btn.winfo_manager())
        horse = self.card("ἵππος", "horse", gap=True)
        ed.load([horse])
        self.assertIn("None of your texts", ed.gap_note.cget("text"))
        ed.load([self.card("ἐν ταῖς Ἀθήναις", "in Athens")])            # not one word: it isn't offered
        self.assertFalse(ed.gap_tick.winfo_manager())

    def test_several_cards(self):
        ids = [self.logos, self.card("ἵππος", "horse"), self.card("ἐν ταῖς Ἀθήναις", "in Athens")]
        ed = self.editor(ids)
        ed.load(ids)
        self.assertTrue(ed.many_gaps.winfo_manager())
        ed._set_gaps(True)
        self.assertEqual([self.store.get(i).gap for i in ids], [True, True, False])
        self.assertEqual(ed.many_note.cget("text"),
                         "2 cards will be asked for in a sentence. The other one doesn't teach one word.")
        ed.load(ids)
        self.assertTrue(ed.many_note.winfo_manager())                   # it stays while they're chosen
        ed._set_gaps(False)
        self.assertFalse(any(self.store.get(i).gap for i in ids))
        ed.load(ids[:2])
        self.assertFalse(ed.many_note.winfo_manager())


class OldFileTest(unittest.TestCase):
    def test_a_file_from_before_gets_the_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "cards.db")
            store = Store(path)
            i = store.add("λόγος", "word")
            for col in ("gap", "hint"):
                store.q(f"ALTER TABLE cards DROP COLUMN {col}")
            store.db.commit()
            store.db.close()
            store = Store(path)
            card = store.get(i)
            self.assertEqual((card.front, card.gap, card.hint), ("λόγος", False, ""))
            store.db.close()


if __name__ == "__main__":
    unittest.main()
