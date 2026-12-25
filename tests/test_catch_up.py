"""Catching up after a break: so many of the cards waiting come up each day (core/catch_up.py, core/store.py), and the
button and window for it (ui/catch_up_dialog.py).

Run with:  python -m unittest tests.test_catch_up -v
"""
import os
import tempfile
import time
import unittest
from unittest import mock

from scriptorium.core import catch_up, scheduler
from scriptorium.core.catch_up import CatchUp
from scriptorium.core.scheduler import DAY, CardState, day_start_after
from scriptorium.core.store import Store
from scriptorium.ui import catch_up_dialog
from scriptorium.ui.catch_up_dialog import CatchUpButton, CatchUpDialog, cards, how_long
from tests.test_quotes_window import WindowTest

NOON = day_start_after(1_800_000_000, 0) + 8 * 3600


def backlog(store: Store, n: int, now: float, new: int = 0, studied: int = 0) -> list[int]:
    """Cards that came due a day apart, the last yesterday, and new ones. `studied`: answers on each of 5 days, 40 days
    ago."""
    store.db.execute("PRAGMA synchronous=OFF")
    ids = []
    for i in range(n):
        ids.append(store.add(f"w{i}", "b", "Old", now=now - 90 * DAY))
        store.q("UPDATE cards SET state='review', stability=5, difficulty=5, interval=5, reps=1, due=?, last_review=? "
                "WHERE id=?", (now - (n - i) * 3600 - DAY, now - (n - i) * 3600 - 6 * DAY, ids[-1]))
    for i in range(new):
        store.add(f"n{i}", "b", "New", now=now - DAY)
    for day in range(5):
        for i in range(studied):
            store.q("INSERT INTO reviews (card_id, ts, rating, prev_state, interval, ease) "
                    "VALUES (?, ?, 7, 'review', 5, 0)",
                    (ids[i % n], now - (40 + day) * DAY + i))
    store.db.commit()
    return ids


class LimitTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(os.path.join(folder.name, "cards.db"))
        self.addCleanup(self.store.db.close)

    def answer(self, now, rating=7, n=1, deck=None):
        """Answer the next cards, as pop-ups bring them. Returns their ids."""
        out = []
        for i in range(n):
            card = self.store.due_cards(now + i, 1, deck)[0]
            self.store.save_review(card, self.store.after_answer(card, rating, now + i), rating)
            out.append(card.id)
        return out

    def test_a_days_share(self):
        ids = backlog(self.store, 100, NOON, new=30)
        self.assertEqual((self.store.waiting(NOON), self.store.due_count(NOON)), (100, 110))
        before = [(c.id, c.sched) for c in self.store.search()]
        self.store.start_catching_up(30, False, NOON)
        self.assertEqual([(c.id, c.sched) for c in self.store.search()], before, "no card changes")
        self.assertEqual((self.store.waiting(NOON), self.store.due_count(NOON), self.store.held_back(NOON)), (100, 30, 70))
        self.assertEqual([c.id for c in self.store.due_cards(NOON, 200)], ids[:30], "the ones waiting longest")
        self.assertEqual(self.answer(NOON, n=30), ids[:30])
        later = NOON + 3600
        self.assertEqual((self.store.due_cards(later, 10), self.store.due_count(later), self.store.held_back(later)),
                         ([], 0, 70))
        tomorrow = NOON + DAY
        self.assertEqual([c.id for c in self.store.due_cards(tomorrow, 200)], ids[30:60])
        self.assertFalse(self.store.caught_up(tomorrow))

    def test_one_you_miss_comes_back_the_same_day(self):
        ids = backlog(self.store, 100, NOON)
        self.store.start_catching_up(20, False, NOON)
        self.answer(NOON, rating=2)
        self.answer(NOON + 60, n=19)
        later = NOON + 3600
        self.assertEqual([c.id for c in self.store.due_cards(later, 10)], ids[:1])
        self.assertEqual((self.store.due_count(later), self.store.seen_due_count(later)), (1, 1))
        self.answer(later, rating=2)
        self.answer(later + 3600)
        self.assertEqual(self.store.due_count(later + 3601), 0, "however often: it was one of the 20")
        # and one missed on an earlier day is one of those waiting
        self.store.q("UPDATE cards SET state='relearning', last_review=?, due=? WHERE id=?",
                     (NOON - 9 * DAY, NOON - 9 * DAY, ids[90]))
        self.assertEqual(self.store.due_count(later + 3601), 0)
        self.assertEqual(self.store.due_cards(NOON + DAY, 1)[0].id, ids[90])

    def test_answers_from_before_it_began_and_new_cards(self):
        backlog(self.store, 100, NOON, new=5)
        self.answer(NOON - 60, n=12)
        self.store.start_catching_up(30, True, NOON)
        self.assertEqual(self.store.seen_due_count(NOON), 30, "the 12 before you chose don't count")
        self.assertEqual(self.store.due_count(NOON), 35)
        self.answer(NOON, n=5, deck="New")
        self.assertEqual(self.store.due_count(NOON + 60), 30, "nor do new ones")
        self.answer(NOON + 60, n=10)
        self.store.start_catching_up(40, False, NOON + 120)
        self.assertEqual(self.store.due_count(NOON + 120), 30, "another pace: today's 10 do")

    def test_one_deck(self):
        backlog(self.store, 100, NOON)
        self.store.q("UPDATE cards SET deck='Other' WHERE id % 10 = 0")
        self.store.start_catching_up(20, False, NOON)
        self.assertEqual((self.store.due_count(NOON, "Other"), self.store.due_count(NOON, "Old")), (10, 20))
        self.answer(NOON, n=5, deck="Other")
        self.assertEqual((self.store.due_count(NOON + 60, "Other"), self.store.due_count(NOON + 60, "Old")), (5, 15))

    def test_more_today_and_stopping(self):
        backlog(self.store, 60, NOON)
        self.store.start_catching_up(30, False, NOON)
        self.answer(NOON, n=30)
        self.assertEqual(self.store.more_today(NOON + 60), 15)
        self.store.add_more_today(NOON + 60)
        self.assertEqual(self.store.due_count(NOON + 60), 15)
        self.store.add_more_today(NOON + 60)
        self.assertEqual((self.store.due_count(NOON + 60), self.store.held_back(NOON + 60)), (30, 0))
        self.assertTrue(self.store.caught_up(NOON + 60))
        self.assertEqual(self.store.due_count(NOON + DAY), 30, "it was for that day only")
        self.store.stop_catching_up(NOON)
        self.assertEqual((self.store.due_count(NOON), self.store.catching_up(), self.store.caught_up(NOON)), (30, None, False))

    def test_undoing_an_answer(self):
        backlog(self.store, 60, NOON)
        self.store.start_catching_up(20, False, NOON)
        card = self.store.due_cards(NOON, 1)[0]
        answered = self.store.save_review(card, self.store.after_answer(card, 7, NOON), 7)
        self.assertEqual(self.store.due_count(NOON + 1), 19)
        self.store.undo_answer(answered)
        self.assertEqual(self.store.due_count(NOON + 1), 20)

    def test_seen_cards_and_statistics_keep_to_it(self):
        ids = backlog(self.store, 60, NOON, new=5)
        self.store.start_catching_up(20, False, NOON)
        self.assertEqual([(c.id, c.practice) for c in self.store.seen_cards(NOON, 40)], [(i, False) for i in ids[:20]])
        st = self.store.stats(NOON)
        self.assertEqual((st["due"], st["review_due"], st["held_back"]), (20, 20, 40))

    def test_when_its_offered(self):
        self.assertFalse(self.store.offers_catching_up(NOON))
        backlog(self.store, 100, NOON, studied=45)
        self.assertEqual(self.store.usual_day(NOON), 45)
        self.assertTrue(self.store.offers_catching_up(NOON))
        self.store.stop_catching_up(NOON)               # Not now
        self.assertFalse(self.store.offers_catching_up(NOON + 6 * DAY))
        self.assertTrue(self.store.offers_catching_up(NOON + 8 * DAY))
        self.store.start_catching_up(30, False, NOON + 8 * DAY)
        self.assertFalse(self.store.offers_catching_up(NOON + 8 * DAY))
        for waiting, usual, big in ((59, 0, False), (60, 0, True), (100, 60, False), (120, 60, True)):
            self.assertEqual(catch_up.is_big(waiting, usual), big, (waiting, usual))

    def test_what_is_kept(self):
        plan = CatchUp(40, 5.0, True, 20, 100.0)
        self.assertEqual(catch_up.from_text(plan.to_text()), plan)
        self.assertEqual((plan.share(100.0), plan.share(200.0)), (60, 40))
        for text in ("", "null", "[]", "{", '{"per_day": 0, "since": 1}', '{"per_day": "x", "since": 1}', '{"what": 1}',
                     '{"per_day": 5}', '{"per_day": 5, "since": "y"}'):
            self.assertIsNone(catch_up.from_text(text), text)

    def test_the_guess_is_about_right(self):
        """The days it says are the days it takes someone who remembers as the scheduler expects."""
        import random
        backlog(self.store, 200, NOON)
        for new_too in (False, True):
            ways = self.store.ways_to_catch_up(NOON, new_too)
            self.assertTrue(2 <= len(ways) <= 4, ways)
            self.assertEqual(ways, sorted(ways))
            self.assertEqual([d for _, d in ways], sorted((d for _, d in ways), reverse=True))
        per_day, days = self.store.ways_to_catch_up(NOON, False)[1]
        self.store.start_catching_up(per_day, False, NOON)
        rng, day = random.Random(8), 0
        while not self.store.caught_up(NOON + day * DAY):
            t = NOON + day * DAY
            while found := self.store.due_cards(t, 1):
                rating = 7 if rng.random() < self.store.recall_chance(found[0], t) else 2
                self.store.save_review(found[0], self.store.after_answer(found[0], rating, t), rating)
                t += 60 if self.store.due_count(t + 60) else 1200
            day += 1
        self.assertLessEqual(abs(day + 1 - days), 3, f"{days} days, it said")

    def test_paces(self):
        """The gentlest first, each the smallest that's done in time."""
        self.assertEqual(catch_up.choices(1000, lambda pace: round(1000 / pace)), [(40, 25), (70, 14), (140, 7), (240, 4)])
        self.assertEqual(catch_up.choices(20, lambda pace: 1), [])
        self.assertEqual(catch_up.choices(65, lambda pace: None), [], "no pace is enough")
        c = CardState("review", 5, 5, 5, 1, 0, NOON - DAY, NOON - 6 * DAY)
        args = (NOON, 0.9, 15, scheduler.STANDARD)
        self.assertEqual(catch_up.days_needed([(i, c) for i in range(30)], 30, *args), 1)
        self.assertIsNone(catch_up.days_needed([(i, c) for i in range(3000)], 20, *args))


class WordsTest(unittest.TestCase):
    def test_how_long(self):
        now = time.mktime((2026, 12, 22, 12, 0, 0, 0, 0, -1))
        self.assertEqual(how_long(13, now), "about 13 days, until 3 January")
        self.assertEqual(how_long(None, now), "more than two months")
        self.assertEqual((cards(1), cards(1200)), ("1 card", "1,200 cards"))


class WindowsTest(WindowTest):
    def setUp(self):
        super().setUp()
        self.store = self.app.store
        self.now = time.time()
        self.ids = backlog(self.store, 90, self.now)
        p = mock.patch.object(catch_up_dialog, "SOON", 60)          # (a slow computer isn't what these are about)
        p.start()
        self.addCleanup(p.stop)

    def test_while_its_being_worked_out(self):
        with mock.patch.object(catch_up_dialog, "SOON", 0), mock.patch.object(
                self.store, "catching_up_sums", lambda *a: lambda: (time.sleep(0.3), [(40, 3), (60, 2)])[1]):
            d = CatchUpDialog(self.app, self.app.root)
            self.assertIn("Working out", d.list.winfo_children()[0].cget("text"))
            d.start()                                           # nothing to choose from yet
            self.assertTrue(d.top.winfo_exists())
            end = time.time() + 10
            while d.ways is None and time.time() < end:
                self.app.root.update()
                time.sleep(0.01)
            self.assertEqual([w.cget("text").split(":")[0] for w in d.list.winfo_children()], ["40 a day", "60 a day"])
            d.show_paces()
            d.top.destroy()                                     # closed before it's done
            time.sleep(0.4)
            self.app.root.update()

    def button(self):
        b = CatchUpButton(self.app, self.app.root, fill="x")
        b.refresh()
        self.app.root.update()
        return b

    def test_the_button(self):
        b = self.button()
        self.assertEqual((b.winfo_manager(), b.cget("text")), ("pack", "90 waiting  ·  Spread them out…"))
        self.store.start_catching_up(30, False, self.now)
        b.refresh()
        self.assertEqual(b.cget("text"), "Catching up  ·  60 can wait")
        for card in self.store.due_cards(self.now, 99):
            self.store.save_review(card, self.store.after_answer(card, 7, self.now), 7)
        b.refresh()
        self.assertEqual(b.cget("text"), "That's today's share  ·  More…")
        CatchUpDialog(self.app, self.app.root).more()
        self.assertEqual(self.store.due_count(time.time()), 15)
        self.store.stop_catching_up(self.now)
        b.refresh()
        self.assertEqual(b.winfo_manager(), "", "not for a week")

    def test_not_now(self):
        CatchUpDialog(self.app, self.app.root).stop()
        self.assertFalse(self.store.offers_catching_up(time.time()))
        self.assertEqual((self.store.due_count(time.time()), self.button().winfo_manager()), (90, ""))

    def test_choosing(self):
        d = CatchUpDialog(self.app, self.app.root)
        self.assertIn(d.pace.get(), dict(d.ways))
        d.new_too.set(True)
        d.show_paces()
        d.pace.set(d.ways[-1][0])
        d.start()
        self.assertEqual((self.store.catching_up().per_day, self.store.catching_up().new_too), (d.ways[-1][0], True))
        d = CatchUpDialog(self.app, self.app.root)
        self.assertEqual((d.pace.get(), d.new_too.get()), (self.store.catching_up().per_day, True), "as it is now")
        d.stop()
        self.assertIsNone(self.store.catching_up())


if __name__ == "__main__":
    unittest.main()
