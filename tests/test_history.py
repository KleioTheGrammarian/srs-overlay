"""What you did stays in the statistics: a year of it, the days of cards you've deleted, and every answer as a table.
Made-up answers in a temporary file.

Run with:  python -m unittest tests.test_history -v"""
import csv
import os
import tempfile
import time
import tkinter as tk
import traceback
import unittest
from datetime import timedelta
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core.look_back import look_back, week
from scriptorium.core.scheduler import DAY, day_start_after, study_day
from scriptorium.core.store import Store
from scriptorium.ui import stats_page
from tests.test_sync import TwoDesks

NOW = 1_780_000_000.0


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.store = Store(os.path.join(tmp.name, "cards.db"))
        self.addCleanup(lambda: self.store.db.close())
        self.cards = [self.store.add(f"w{i}", "x", "A" if i < 2 else "B") for i in range(4)]

    def answer(self, card, rating, days_ago, before="review"):
        self.store.q("INSERT INTO reviews (card_id, ts, rating, interval, ease, prev_state) VALUES (?, ?, ?, 3, 0, ?)",
                     (card, day_start_after(NOW, -days_ago) + 5 * 3600, rating, before))

    def some(self):
        """Fourteen days of answers: on each, one card passed, one failed, and one that was new."""
        a, b, c, d = self.cards
        for ago in range(14):
            self.answer(a, 7, ago)
            self.answer(c, 2, ago)
            self.answer(d, 6, ago, "new")
        self.answer(b, 9, 300)
        self.store.save()


class DaysTest(Base):
    def test_days(self):
        self.some()
        days = self.store.days(NOW, 20)
        self.assertEqual(len(days), 20)
        self.assertEqual(days[-1].day, study_day(NOW))
        self.assertEqual([tuple(d[2:]) for d in days[-15:]], [(0, 0, 0)] + [(3, 2, 1)] * 14)
        self.assertEqual(sum(d.answers for d in self.store.days(NOW, 371)), 43)
        self.assertEqual(sum(d.answers for d in self.store.days(NOW, 371, "A")), 15)
        self.assertEqual([d.day for d in days], [study_day(NOW) - timedelta(days=i) for i in range(19, -1, -1)])

    def test_the_clock_goes_back(self):
        """An answer a little after four on every morning of a year is one answer a day, whatever the clock does."""
        for ago in range(365):
            self.store.q("INSERT INTO reviews (card_id, ts, rating, interval, ease, prev_state) VALUES (?, ?, 7, 3, 0, 'review')",
                         (self.cards[0], day_start_after(NOW, -ago) + 60))
        self.assertEqual({d.answers for d in self.store.days(NOW, 365)}, {1})
        self.assertEqual(self.store.stats(NOW)["streak"], 365)

    def test_marked_as_forgotten_isnt_an_answer(self):
        self.store.q("INSERT INTO reviews (card_id, ts, rating, interval, ease, prev_state, marked) "
                     "VALUES (?, ?, 1, 0, 0, 'review', 1)", (self.cards[0], NOW - 60))
        self.store.delete([self.cards[0]])
        st = self.store.stats(NOW)
        self.assertEqual((st["reviewed_today"], st["recall"], st["streak"]), (0, None, 0))


class DeletedTest(Base):
    """Deleting a card doesn't take what you did with it."""

    def test_the_statistics_stay(self):
        self.some()
        before = self.store.stats(NOW)
        self.assertEqual((before["streak"], before["recall_n"], before["recall"]), (14, 28, 0.5))
        seen = look_back(self.store, *week(NOW)).answered
        self.store.delete(self.cards[:3])
        after = self.store.stats(NOW)
        for key in ("reviewed_today", "streak", "recall", "recall_n", "ratings", "per_day", "month_start"):
            self.assertEqual(after[key], before[key], key)
        self.assertEqual(look_back(self.store, *week(NOW)).answered, seen)
        self.assertEqual(sum(d.answers for d in self.store.days(NOW, 371)), 43)
        self.assertEqual(self.store.q("SELECT COUNT(*) FROM reviews").fetchone()[0], 14, "their own answers are gone")
        self.store.delete_deck("B")
        self.assertEqual(self.store.stats(NOW)["per_day"], before["per_day"])

    def test_a_decks_own_statistics_are_of_its_cards(self):
        self.some()
        self.store.delete([self.cards[0]])
        self.assertEqual(self.store.stats(NOW, "A")["reviewed_today"], 0)
        self.assertEqual(self.store.stats(NOW)["reviewed_today"], 3)

    def test_nothing_is_kept_of_a_card_never_answered(self):
        self.store.delete(self.cards)
        self.assertEqual(self.store.q("SELECT COUNT(*) FROM past_days").fetchone()[0], 0)

    def test_an_older_file(self):
        self.store.q("DROP TABLE past_days")
        self.store.save()
        self.store.db.close()
        self.store = Store(os.path.join(self.dir, "cards.db"))
        self.some()
        self.store.delete(self.cards)
        self.assertEqual(self.store.stats(NOW)["streak"], 14)


class InStepTest(TwoDesks):
    """With two computers, what was done with a deleted card is in the statistics of both, once."""

    def test_a_card_deleted_on_one(self):
        self.begin()
        a = self.a.card("λόγος", "word")
        for i in range(5):
            self.a.answer(a, 7, self.clock.now + i * DAY)
        self.a.sync(), self.b.sync()
        now = self.clock.now + 5 * DAY
        before = self.a.store.stats(now)
        self.assertEqual(sum(before["per_day"]), 5)
        self.assertEqual(self.b.store.stats(now)["per_day"], before["per_day"])
        self.a.store.delete([self.a.id_of(a)])
        for _ in range(2):
            self.a.sync(), self.b.sync()
        for desk in (self.a, self.b):
            its = desk.store.stats(now)
            self.assertIsNone(desk.id_of(a))
            self.assertEqual({k: its[k] for k in ("per_day", "streak", "recall", "ratings")},
                             {k: before[k] for k in ("per_day", "streak", "recall", "ratings")})


class ExportTest(Base):
    def test_every_answer(self):
        self.some()
        self.store.q("UPDATE cards SET front = 'λόγος, λόγου, ὁ' WHERE id = ?", (self.cards[0],))
        self.store.q("INSERT INTO reviews (card_id, ts, rating, interval, ease, prev_state, marked) "
                     "VALUES (?, ?, 1, 0, 0, 'review', 1)", (self.cards[1], day_start_after(NOW, 0) + 6 * 3600))   # the last
        path = os.path.join(self.dir, "answers.csv")
        self.assertEqual(self.store.export_answers(path), 44)
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 44)
        self.assertEqual([r["when"] for r in rows], sorted(r["when"] for r in rows))
        self.assertEqual((rows[-2]["front"], rows[-2]["rating"], rows[-2]["grade"]), ("w3", "6", "Good"))
        self.assertEqual((rows[-1]["rating"], rows[-1]["marked as forgotten"]), ("", "yes"))
        self.assertIn("λόγος, λόγου, ὁ", {r["front"] for r in rows})
        self.assertEqual(self.store.export_answers(path, "A"), 16)


class PageTest(Base):
    """The Cards tab of the Statistics page."""

    def setUp(self):
        super().setUp()
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("1000x700")
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append("".join(traceback.format_exception(*e)))
        self.said = []
        box = NS(showinfo=lambda t, text, **k: self.said.append(text), showwarning=lambda t, text, **k: self.said.append(text))
        for p in (mock.patch.object(stats_page, "messagebox", box), mock.patch.object(time, "time", lambda: NOW)):
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.root.update()
        self.root.destroy()
        self.assertFalse(self.errors, "\n".join(self.errors))

    def show(self):
        app = NS(store=self.store, scale=1.0, root=self.root)
        page = NS(mgr=NS(deck=None, app=app, s=1.0), app=app, s=1.0, frame=self.root)
        tab = stats_page.CardStats(page)
        tab.frame.grid(sticky="nsew")
        tab.refresh()
        self.root.update()
        return tab

    def test_a_year(self):
        self.some()
        tab = self.show()
        self.assertEqual((tab.reviews.title.cget("text"), len(tab.per_day.bars)), ("Reviews per day, last 30 days", 30))
        tab.spans["year"].command()
        self.root.update()
        self.assertEqual(tab.reviews.title.cget("text"), "Reviews per week, last year: 43, on 15 days")
        bars = tab.per_day.bars
        self.assertEqual((len(bars), [b[1] for b in bars[-3:]], sum(b[1] for b in bars)), (stats_page.WEEKS, [0, 21, 21], 43))
        self.assertTrue(bars[-1][3].endswith("21 reviews on 7 days, 50% remembered"), bars[-1][3])
        self.assertEqual(len([b for b in bars if b[0]]), 13, "each month's name once")
        self.assertEqual(self.store.setting("stats_span"), "year", "it's remembered")

    def test_saving_the_answers(self):
        self.some()
        tab, path = self.show(), os.path.join(self.dir, "a.csv")
        with mock.patch.object(stats_page.filedialog, "asksaveasfilename", return_value=path):
            tab.save_answers()
        self.assertIn("Saved 43 answers", self.said[0])
        with mock.patch.object(stats_page.filedialog, "asksaveasfilename", return_value=os.path.join(self.dir, "no", "a.csv")):
            tab.save_answers()
        self.assertIn("couldn't be saved", self.said[1])


if __name__ == "__main__":
    unittest.main()
