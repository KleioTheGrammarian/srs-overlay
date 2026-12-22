"""Undo the last answer: the card and its history put back exactly (Store.undo_answer), the pop-up showing the card
again with its ratings (Overlay.take_back), and App.undo_answer, which the tray menu and the Cards page use. Cards in a
temporary folder; nothing real is read or written.

Run with:  python -m unittest tests.test_undo -v

A small window opens while it runs, nearly see-through."""
import os
import tempfile
import time
import tkinter as tk
import traceback
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium import app as appmod
from scriptorium.core import scheduler
from scriptorium.core.scheduler import DAY
from scriptorium.core.store import Store
from scriptorium.ui import cards_page, overlay
from scriptorium.ui.platform import SHORTCUT_STATE

NOW = 1_780_000_000.0               # a fixed "now", so the gaps come out the same every time


def everything(store: Store) -> dict:
    """All that an answer can change: every row of the cards, their history and the practice log."""
    return {t: [tuple(r) for r in store.q(f"SELECT * FROM {t} ORDER BY 1")] for t in ("cards", "reviews", "practice")}


def answer(store: Store, cid: int, rating: int, now: float):
    """Answer a card, as App.record does; what undo_answer() needs."""
    card = store.get(cid)
    new = scheduler.schedule(card.sched, rating, now, None, store.retention(), store.setting_int("popup_minutes"), cid)
    return store.save_review(card, new, rating)


class StoreTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(os.path.join(tmp.name, "cards.db"))
        self.addCleanup(lambda: self.store.db.close())
        self.new = self.store.add("λόγος", "word", now=NOW - 40 * DAY)
        self.old = self.store.add("amō, amāre", "love", now=NOW - 40 * DAY)
        for days, rating in ((30, 7), (27, 2), (26.9, 6), (20, 10)):
            answer(self.store, self.old, rating, NOW - days * DAY)

    def test_every_rating_goes_back_exactly(self):
        for cid in (self.new, self.old):
            for rating in range(1, 11):
                with self.subTest(card=cid, rating=rating):
                    before = everything(self.store)
                    given = answer(self.store, cid, rating, NOW)
                    self.assertNotEqual(everything(self.store), before)
                    self.assertTrue(self.store.can_undo(given))
                    self.assertTrue(self.store.undo_answer(given))
                    self.assertEqual(everything(self.store), before)
                    self.assertFalse(self.store.can_undo(given), "only once")

    def test_a_new_card_undone_leaves_its_place_for_today(self):
        given = answer(self.store, self.new, 7, NOW)
        self.assertEqual(self.store.new_seen_today(NOW), 1)
        self.store.undo_answer(given)
        self.assertEqual(self.store.new_seen_today(NOW), 0)
        self.assertEqual(self.store.stats(NOW)["reviewed_today"], 0)

    def test_several_go_back_one_by_one(self):
        states, given = [everything(self.store)], []
        for n, (cid, rating) in enumerate(((self.new, 2), (self.old, 7), (self.new, 7))):
            given.append(answer(self.store, cid, rating, NOW + n * 900))
            states.append(everything(self.store))
        self.assertFalse(self.store.can_undo(given[0]), "not before the card's later answer")
        while given:
            self.assertEqual(everything(self.store), states.pop())
            self.assertTrue(self.store.undo_answer(given.pop()))
        self.assertEqual(everything(self.store), states.pop())

    def test_practice_goes_back_too(self):
        card = self.store.get(self.old)
        before = everything(self.store)
        first = self.store.save_practice(card, 2, NOW)
        one = everything(self.store)
        second = self.store.save_practice(card, 8, NOW + 60)
        self.assertEqual(second.practice, True)
        self.assertFalse(self.store.can_undo(first))
        self.assertTrue(self.store.undo_answer(second))
        self.assertEqual(everything(self.store), one, "the practice before it is remembered again")
        self.assertTrue(self.store.undo_answer(first))
        self.assertEqual(everything(self.store), before)

    def test_not_once_the_card_has_changed_since(self):
        for name, change in (("deleted", lambda c: self.store.delete([c])),
                             ("reset", lambda c: self.store.reset([c])),
                             ("marked as forgotten", lambda c: self.store.forget([c], NOW + 60)),
                             ("given another gap", lambda c: (self.store.set_setting("retention", 80),
                                                              self.store.regap_all()))):
            with self.subTest(name):
                cid = self.store.add("ὁδός", "road", now=NOW - 60 * DAY)
                for days in (50, 40, 20):
                    answer(self.store, cid, 7, NOW - days * DAY)
                given = answer(self.store, cid, 7, NOW)
                change(cid)
                after = everything(self.store)
                self.assertFalse(self.store.can_undo(given))
                self.assertFalse(self.store.undo_answer(given))
                self.assertEqual(everything(self.store), after, "left as it is")

    def test_an_edited_card_keeps_its_new_text(self):
        given = answer(self.store, self.old, 3, NOW)
        self.store.update_text(self.old, "amō, amāre, amāvī", "love", "Default")
        self.assertTrue(self.store.undo_answer(given))
        card = self.store.get(self.old)
        self.assertEqual((card.front, card.sched), ("amō, amāre, amāvī", given.before))


class PopupTest(unittest.TestCase):
    """The real pop-up and the real App.record and App.undo_answer, with the rest of the app left out."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tk.Tk()
        self.root.withdraw()
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append("".join(traceback.format_exception(*e)))
        self.store = Store(os.path.join(tmp.name, "cards.db"))
        fake = NS(work_area_of_main_monitor=lambda: (0, 0, 1200, 800), foreground=lambda: 0, CLICK_TAKES_KEYBOARD=False,
                  HOTKEY_REVIEW=1, **{k: lambda *a: 0 for k in ("handle", "make_overlay_window", "rounded_corners", "hide",
                                                                "show_no_activate", "set_no_activate", "activate")})
        p = mock.patch.object(overlay, "system", fake)      # (shown and hidden by Windows itself: not here)
        p.start()
        self.addCleanup(p.stop)
        self.closed, self.balloons = [], []
        a = self.app = appmod.App.__new__(appmod.App)
        a.root, a.store, a.scale = self.root, self.store, 1.0
        a.answers, a.changed = appmod.new_answers(), lambda *k, **kw: None
        a.overlay_closed = lambda: self.closed.append(1)
        a.hotkey = lambda hk: "Ctrl+Alt+Space"
        a.cutouts = NS(all=lambda: [])
        a.shell = NS(balloon=lambda *b: self.balloons.append(b))
        self.ov = a.overlay = overlay.Overlay(a)
        self.ov.win.attributes("-alpha", 0.02)
        now = time.time()
        self.ids = [self.store.add(w, "back", now=now - 100 + i) for i, w in enumerate(("ἕν", "δύο", "τρία"))]

    def tearDown(self):
        self.root.update()
        self.root.destroy()
        self.store.db.close()
        self.assertFalse(self.errors, "\n".join(self.errors))

    def rate(self, r):
        self.ov.reveal()
        self.ov.rate(r)

    def key(self, keysym, state=0):
        self.ov._on_key(NS(keysym=keysym, state=state))

    def undo_shown(self) -> bool:
        return bool(self.ov.undo_btn.winfo_manager())

    def test_back_to_the_card_with_its_ratings(self):
        before = everything(self.store)
        self.app.review_now()
        self.assertFalse(self.undo_shown(), "nothing to undo yet")
        self.rate(7)
        self.assertEqual(self.ov.card.id, self.ids[1])
        self.assertTrue(self.undo_shown())
        self.ov.undo_btn.command()
        self.assertEqual(everything(self.store), before)
        self.assertEqual((self.ov.card.id, self.ov.index, self.ov.revealed), (self.ids[0], 0, True))
        self.assertTrue(self.ov.rating.winfo_manager(), "ready for the right number")
        self.assertEqual(len(self.ov.previews), 10)
        self.assertEqual(self.ov.progress_lbl.cget("text"), "1 of 3")
        self.assertFalse(self.undo_shown())
        self.ov.rate(2)
        self.assertEqual([tuple(r) for r in self.store.q("SELECT card_id, rating FROM reviews")], [(self.ids[0], 2)])
        self.assertEqual((self.ov.card.id, self.ov.revealed), (self.ids[1], False), "and on to the next")

    def test_ctrl_z(self):
        self.app.review_now()
        for held in ("z", "Z", "Greek_zeta"):                   # (the same key with a Greek layout)
            with self.subTest(held):
                self.rate(7)
                self.key(held)
                self.assertEqual(self.ov.card.id, self.ids[1], "not without Ctrl")
                self.key(held, SHORTCUT_STATE)
                self.assertEqual((self.ov.card.id, self.ov.revealed), (self.ids[0], True))
        self.key("z", SHORTCUT_STATE)                           # nothing left: nothing happens
        self.assertEqual((self.ov.card.id, self.ov.revealed), (self.ids[0], True))

    def test_twice_goes_back_two(self):
        self.app.review_now()
        self.rate(7)
        self.rate(8)
        self.ov.undo()
        self.assertEqual(self.ov.card.id, self.ids[1])
        self.ov.undo()
        self.assertEqual((self.ov.card.id, self.ov.index, len(self.ov.cards)), (self.ids[0], 0, 3))
        self.assertEqual(self.store.q("SELECT COUNT(*) FROM reviews").fetchone()[0], 0)

    def test_after_the_last_card(self):
        self.app.review_now()
        for r in (7, 7, 1):
            self.rate(r)
        self.assertFalse(self.ov.visible)
        self.assertEqual(self.app.last_answer().rating, 1)
        self.assertTrue(self.app.undo_answer())
        self.assertTrue(self.ov.visible)
        self.assertEqual((self.ov.card.id, self.ov.revealed, len(self.ov.cards)), (self.ids[2], True, 1))
        self.ov.rate(10)
        self.assertFalse(self.ov.visible)
        self.assertEqual(self.store.get(self.ids[2]).sched.state, "review")

    def test_from_an_earlier_pop_up(self):
        self.store.set_setting("batch_size", 1)
        self.app.review_now()
        self.rate(1)
        self.app.review_now()
        self.assertEqual(self.ov.card.id, self.ids[1])
        self.assertTrue(self.undo_shown())
        self.ov.undo()
        self.assertEqual(([c.id for c in self.ov.cards], self.ov.index, self.ov.revealed), (self.ids[:2], 0, True))
        self.ov.rate(7)
        self.assertEqual((self.ov.card.id, self.ov.revealed), (self.ids[1], False), "the card it was showing is next")

    def test_practice(self):
        self.app.review_now()
        for _ in self.ids:
            self.rate(10)
        before = everything(self.store)
        self.app.review_seen()
        self.assertTrue(self.ov.card.practice)
        first = self.ov.card.id
        self.rate(2)
        self.ov.undo()
        self.assertEqual(everything(self.store), before)
        self.assertEqual((self.ov.card.id, self.ov.card.practice, self.ov.revealed), (first, True, True))
        self.assertTrue(self.ov.practice_lbl.winfo_manager())

    def test_a_card_that_is_gone(self):
        self.app.review_now()
        self.rate(7)
        self.store.delete([self.ids[0]])
        self.assertIsNone(self.app.last_answer())
        self.ov.undo()                                          # its button was still there
        self.assertEqual(self.ov.card.id, self.ids[1])
        self.assertFalse(self.undo_shown())
        self.assertFalse(self.app.undo_answer())

    def test_what_undo_would_take_back(self):
        self.app.review_now()
        self.rate(4)
        self.ov._undo_hint(True)
        self.assertIn("ἕν", self.ov.hint_lbl.cget("text"))
        self.assertIn("4", self.ov.hint_lbl.cget("text"))
        self.ov._undo_hint(False)
        self.assertNotIn("ἕν", self.ov.hint_lbl.cget("text"))

    def test_the_hint_offers_it_only_when_there_is_one(self):
        self.app.review_now(engage=True)
        self.ov.reveal()
        self.assertNotIn("+Z", self.ov.hint_lbl.cget("text"))
        self.ov.rate(7)
        self.ov.reveal()
        self.assertIn("+Z", self.ov.hint_lbl.cget("text"))

    def test_the_tray_menu(self):
        a = self.app
        del a.changed                                           # the real one
        a.library, a._library_seen = NS(stamp=1), 1
        a.paused_until, a.newer, a.manager, a.readers = 0, None, None, {}
        a.shell.set_tip = lambda tip: None
        offered = lambda: appmod.MENU_UNDO in [item[0] for item in a.shell.menu_items if item]
        a.changed()
        self.assertFalse(offered())
        a.review_now()
        for _ in self.ids:
            self.rate(7)
        self.assertTrue(offered())
        a._handle(("menu", appmod.MENU_UNDO))
        self.assertEqual((self.ov.visible, self.ov.card.id, self.ov.revealed), (True, self.ids[2], True))
        for _ in self.ids[:2]:
            a._handle(("menu", appmod.MENU_UNDO))
        self.assertFalse(offered())
        self.assertEqual([c.id for c in self.ov.cards], self.ids, "all three again, in the order they were in")

    def test_the_cards_page(self):
        mgr = NS(app=self.app, s=1.0, deck=None, filter="all", sort="next", sort_desc=False, import_menu=lambda: None,
                 chk={"on": "", "off": ""}, top=self.root, search_job=None)
        page = cards_page.CardsPage(mgr, self.root)
        page.refresh()
        self.assertFalse(page.undo_btn.winfo_manager())
        self.app.review_now()
        self.rate(1)
        self.ov.dismiss()
        page.refresh()
        self.assertTrue(page.undo_btn.winfo_manager())
        page.undo_btn.command()
        self.assertEqual((self.ov.visible, self.ov.card.id, self.ov.revealed), (True, self.ids[0], True))
        page.refresh()
        self.assertFalse(page.undo_btn.winfo_manager())

    def test_the_buttons_stay_in_a_long_deck(self):
        self.store.move(self.ids, "Greek Top 1000::Words from the first four books of the Histories of Herodotus")
        self.app.review_now()
        self.rate(7)
        self.ov.engage()
        self.ov.win.update()
        self.assertEqual(self.ov.deck_lbl.cget("text"), "WORDS FROM THE FIRST FOUR…")
        for b in (*self.ov.head_buttons, self.ov.deck_lbl, self.ov.progress_lbl, self.ov.kb_lbl):
            self.assertLessEqual(b.winfo_x() + b.winfo_width(), b.master.winfo_width())
            self.assertGreaterEqual(b.winfo_width(), b.winfo_reqwidth(), b.cget("text"))


if __name__ == "__main__":
    unittest.main()
