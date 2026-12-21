"""Mark as forgotten: a card you've studied sent back to the pop-ups, from the Cards page, the Edit card window and
the reader's word panel; Undo; and the statistics, which leave it out. Cards in a temporary folder, a small made-up
library; nothing real is read or written.

Run with:  python -m unittest tests.test_forget -v

Small windows open while it runs, nearly see-through."""
import os
import sqlite3
import tempfile
import time
import tkinter as tk
import traceback
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core import scheduler
from scriptorium.core.scheduler import DAY
from scriptorium.core.store import Store
from scriptorium.ui import card_pictures, cards_page, dialogs, forget_button, reader
from scriptorium.ui.forget_button import LABEL, UNDO, forgot_note
from tests import test_reader_colors

NOW = 1_780_000_000.0               # a fixed "now", so the gaps come out the same every time


def studied(store: Store, front: str, back: str = "word", days_ago: float = 5, rating: int = 7) -> int:
    """A card answered once, `days_ago` days before NOW: in review, not due yet."""
    cid = store.add(front, back, now=NOW - days_ago * DAY - 60)
    card = store.get(cid)
    store.save_review(card, scheduler.schedule(card.sched, rating, NOW - days_ago * DAY, None, store.retention(),
                                               store.setting_int("popup_minutes"), cid), rating)
    return cid


class StoreTest(unittest.TestCase):
    """Store.forget and Store.undo_forget."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "cards.db")
        self.store = Store(self.path)
        self.addCleanup(lambda: self.store.db.close())
        self.card = studied(self.store, "λόγος")

    def state(self, cid=None):
        return self.store.get(cid or self.card).sched

    def test_it_is_answering_forgot(self):
        before = self.state()
        self.assertEqual(before.state, "review")
        undo = self.store.forget([self.card], NOW)
        after = self.state()
        retry = self.store.setting_int("popup_minutes")
        self.assertEqual(after, scheduler.schedule(before, scheduler.FORGOT, NOW, None, self.store.retention(),
                                                   retry, self.card), "just what pressing 1 would do")
        self.assertEqual((after.state, after.lapses, after.reps, after.interval), ("relearning", 1, 2, 0.0))
        self.assertEqual(after.due, NOW + retry * 60, "back with the pop-ups, like a card you got wrong")
        self.assertLess(after.stability, before.stability)
        self.assertEqual(len(undo), 1)
        self.assertEqual(undo[0][:2], (self.card, before))

    def test_its_history_says_it_was_marked(self):
        self.store.forget([self.card], NOW)
        last, first = self.store.history(self.card)
        self.assertEqual((last["rating"], last["marked"], last["ts"]), (scheduler.FORGOT, 1, NOW))
        self.assertEqual((first["rating"], first["marked"]), (7, 0))

    def test_once_passed_again_its_gap_starts_short(self):
        cid = self.store.add("ἀγαθός", "good", now=NOW - 200 * DAY)
        for ts in (NOW - 200 * DAY, NOW - 190 * DAY, NOW - 150 * DAY):      # known for months
            card = self.store.get(cid)
            self.store.save_review(card, scheduler.schedule(card.sched, 9, ts, None, 0.9, 15, cid), 9)
        gap_before = self.state(cid).interval
        self.assertGreater(gap_before, 100)
        self.store.forget([cid], NOW)
        card = self.store.get(cid)
        again = scheduler.schedule(card.sched, 7, NOW + 15 * 60, None, self.store.retention(), 15, cid)
        self.assertEqual(again.state, "review")
        self.assertLess(again.interval, 10, "passed again, it isn't sent back out to where it was")

    def test_a_new_card_is_left_alone(self):
        new = self.store.add("ἵππος", "horse", now=NOW)
        self.assertEqual(self.store.forget([new], NOW), [])
        self.assertEqual(self.state(new).state, "new")
        self.assertEqual(self.store.history(new), [])

    def test_several_and_a_card_that_is_gone(self):
        other = studied(self.store, "καλός", days_ago=9)
        undo = self.store.forget([self.card, 999, other], NOW)
        self.assertEqual([u[0] for u in undo], [self.card, other])
        self.assertEqual({self.state().state, self.state(other).state}, {"relearning"})

    def test_undo_puts_it_back(self):
        before, version = self.state(), self.store.version
        undo = self.store.forget([self.card], NOW)
        self.store.undo_forget(undo)
        self.assertEqual(self.state(), before)
        self.assertEqual(len(self.store.history(self.card)), 1)
        self.assertGreater(self.store.version, version + 1, "each was a change the pages see")

    def test_undo_keeps_an_answer_given_since(self):
        undo = self.store.forget([self.card], NOW)
        card = self.store.get(self.card)
        answered = scheduler.schedule(card.sched, 8, NOW + 900, None, self.store.retention(), 15, self.card)
        self.store.save_review(card, answered, 8)
        self.store.undo_forget(undo)
        self.assertEqual(self.state(), answered)
        self.assertEqual(len(self.store.history(self.card)), 3)

    def test_the_statistics_leave_it_out(self):
        today = time.time()
        before = self.store.stats(today)
        self.store.forget([self.card], today)
        after = self.store.stats(today)
        for key in ("reviewed_today", "ratings", "recall_n", "per_day", "streak"):
            self.assertEqual(after[key], before[key], key)
        self.assertEqual((before["review"], after["review"], after["learning"]), (1, 0, 1), "but where it is, yes")

    def test_replaying_gives_the_same(self):
        self.store.forget([self.card], NOW)
        after = self.state()
        self.store.replay_all()
        self.assertEqual(self.state(), after)

    def test_an_older_file_gets_the_column(self):
        self.store.db.execute("ALTER TABLE reviews DROP COLUMN marked")
        self.store.db.commit()
        self.store.db.close()
        self.store = Store(self.path)
        cols = {r[1] for r in self.store.db.execute("PRAGMA table_info(reviews)")}
        self.assertIn("marked", cols)
        self.assertEqual([r["marked"] for r in self.store.history(self.card)], [0])
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0], 1)
        db.close()

    def test_what_it_says(self):
        self.assertEqual(forgot_note(self.store, [self.card]),
                         "Marked as forgotten: it comes back in the pop-ups in 15 min, to be learned again.")
        other = studied(self.store, "καλός")
        self.assertEqual(forgot_note(self.store, [self.card, other]),
                         "Marked 2 cards as forgotten: they come back in the pop-ups in 15 min, to be learned again.")
        self.store.set_off([self.card], True)
        self.assertEqual(forgot_note(self.store, [self.card]),
                         "Marked as forgotten, but it is turned off, so it won't come up until you turn it on again.")
        self.assertIn("they come back", forgot_note(self.store, [self.card, other]), "one of them comes up")
        self.store.set_paused("Default", True)
        self.assertIn("they are turned off", forgot_note(self.store, [self.card, other]))


class WindowTest(unittest.TestCase):
    """The button where cards are edited, against cards in a temporary folder."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("900x700")
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append("".join(traceback.format_exception(*e)))
        faint = lambda top: top.attributes("-alpha", 0.02)          # there, but barely seen
        for p in (*(mock.patch.object(m, "style_window", faint) for m in (dialogs, card_pictures, reader)),
                  *(mock.patch.object(m, "bring_forward", lambda *a, **k: None)
                    for m in (dialogs, card_pictures, reader))):
            p.start()
            self.addCleanup(p.stop)
        self.app = test_reader_colors.App(self.root, tmp.name)
        self.app.last_deck = "Default"
        self.store = self.app.store

        def changed():                                      # like the app's: the readers show the change
            self.store.version += 1
            for r in list(self.app.readers.values()):
                r.cards_changed()

        self.app.changed = changed
        self.card = studied(self.store, "μῆνιν", "wrath", days_ago=5)

    def tearDown(self):
        self.root.update()
        self.app.close()
        for job in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.after_cancel(job)
        self.root.destroy()
        self.assertFalse(self.errors, "\n".join(self.errors))

    def shown(self, button) -> bool:
        self.root.update()
        return button.winfo_ismapped()

    # ---- the Cards page
    def editor(self) -> cards_page.Editor:
        page = NS(app=self.app, s=1.0, delete=lambda: None, mgr=NS(top=self.root), selected_ids=lambda: [])
        ed = cards_page.Editor(page, self.root)
        ed.frame.pack(fill="both", expand=True)
        return ed

    def test_the_cards_page(self):
        ed = self.editor()
        ed.load([self.card])
        self.assertTrue(self.shown(ed.forget.button))
        self.assertEqual(ed.forget.button.cget("text"), LABEL)
        self.assertFalse(self.shown(ed.forget_note))
        ed.forget.click()
        self.assertEqual(self.store.get(self.card).sched.state, "relearning")
        self.assertEqual(ed.forget.button.cget("text"), UNDO)
        self.assertTrue(self.shown(ed.forget_note))
        self.assertTrue(ed.forget_note.cget("text").startswith("Marked as forgotten: it comes back"))
        first = ed.hist.winfo_children()[0].winfo_children()
        self.assertEqual([w.cget("text") for w in first][::2], ["–", "Marked as forgotten · Forgot"])
        ed.load([self.card], keep_dirty=True)               # what the page does after any change
        self.assertEqual(ed.forget.button.cget("text"), UNDO, "Undo stays while it's the same card")
        self.assertTrue(self.shown(ed.forget_note))
        ed.forget.click()
        self.assertEqual(self.store.get(self.card).sched.state, "review")
        self.assertEqual(ed.forget.button.cget("text"), LABEL)
        self.assertEqual(ed.forget_note.cget("text"), "Put back as it was.")

    def test_the_cards_page_another_card(self):
        ed = self.editor()
        ed.load([self.card])
        ed.forget.click()
        other = studied(self.store, "θεά")
        ed.load([other])
        self.assertEqual(ed.forget.button.cget("text"), LABEL)
        self.assertFalse(self.shown(ed.forget_note))
        new = self.store.add("ἄειδε", "sing")
        ed.load([new])
        self.assertFalse(self.shown(ed.forget.button), "a new card comes up anyway")
        ed.load([self.card])
        self.assertEqual(ed.forget.button.cget("text"), LABEL, "Undo went with the other card")

    # ---- the Edit card window
    def test_the_edit_card_window(self):
        d = dialogs.CardDialog(self.app, self.store.get(self.card))
        self.assertTrue(self.shown(d.forget.button))
        d.forget.click()
        self.assertEqual(self.store.get(self.card).sched.state, "relearning")
        self.assertTrue(d.status.cget("text").startswith("Marked as forgotten"))
        self.assertEqual(d.forget.button.cget("text"), UNDO)
        d.close()
        self.assertEqual(self.store.get(self.card).sched.state, "relearning", "done already, saved or not")

    def test_no_button_for_a_new_card_or_a_card_being_added(self):
        new = self.store.add("ἄειδε", "sing")
        for d in (dialogs.CardDialog(self.app, self.store.get(new)), dialogs.CardDialog(self.app)):
            self.assertFalse(self.shown(d.forget.button))
            d.close()

    # ---- the reader
    def test_the_reader(self):
        r = self.app.open_reader(test_reader_colors.ILIAD)
        self.root.update()
        word = {info["form"]: k for k, (_, _, info) in enumerate(r.spans)}
        p = r.panel
        r.select(word["μῆνιν"])
        self.assertTrue(self.shown(p.forget.button))
        self.assertEqual(p.forget.button.cget("text"), LABEL)
        self.assertEqual([b.cget("text") for b in p.forget.button.master.pack_slaves()][0], LABEL,
                         "first in its row")
        self.assertEqual(r.sel["level"], 2, "young")
        p.forget.click()
        self.assertEqual(self.store.get(self.card).sched.state, "relearning")
        self.assertEqual(p.forget.button.cget("text"), UNDO)
        self.assertTrue(p.w_status.cget("text").startswith("Marked as forgotten · New / learning · "))
        self.assertEqual(r.sel["level"], 1, "coloured as a word being learned again")
        self.assertIn("next review in 15 min", p.w_status.cget("text"))
        r.select(word["ἄειδε"])                             # not in your cards
        self.assertFalse(self.shown(p.forget.button))
        r.select(word["μῆνιν"])
        self.assertEqual(p.forget.button.cget("text"), LABEL, "Undo went when another word was chosen")
        self.assertFalse(p.w_status.cget("text").startswith("Marked"))
        p.forget.click()                                    # forgotten again
        p.forget.click()                                    # and Undo
        self.assertEqual(self.store.get(self.card).sched.state, "relearning", "the first is kept: its Undo went")
        self.assertEqual([r["marked"] for r in self.store.history(self.card)], [1, 0])

    def test_the_reader_a_word_whose_card_is_new(self):
        self.store.reset([self.card])
        r = self.app.open_reader(test_reader_colors.ILIAD)
        self.root.update()
        r.select(next(k for k, (_, _, info) in enumerate(r.spans) if info["form"] == "μῆνιν"))
        self.assertTrue(self.shown(r.panel.card_btn))
        self.assertFalse(self.shown(r.panel.forget.button))


class ButtonTest(unittest.TestCase):
    """The button on its own."""

    def test_nothing_to_mark(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        store = Store(os.path.join(tmp.name, "cards.db"))
        self.addCleanup(store.db.close)
        changes = []
        app = NS(store=store, changed=lambda: changes.append(1))
        b = forget_button.ForgetButton(app, root)
        new = store.add("ἵππος", "horse")
        self.assertFalse(b.show_for([new]))
        b.click()
        self.assertEqual((changes, b.button.cget("text")), ([], LABEL), "nothing done, nothing said")
        self.assertFalse(b.show_for([]))


if __name__ == "__main__":
    unittest.main()
