"""The reading log (core/reading.py), the look back at a week (core/look_back.py), and the Statistics page's tabs that
show them, against scratch cards and texts.

Run with:  python -m unittest tests.test_reading_log -v

Small windows open while it runs, nearly see-through."""
import os
import tempfile
import time
import tkinter as tk
import unittest
from datetime import datetime
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core import look_back
from scriptorium.core.reading import Clock, ReadingLog, duration, enough
from scriptorium.core.scheduler import DAY
from scriptorium.core.store import Store
from scriptorium.texts.finished import Finished
from scriptorium.ui import stats_page, stats_reading, stats_week
from tests.test_finished import LAWS, PLAY, TEXTS
from tests.test_places_window import App

NOON = datetime(2026, 5, 15, 12).timestamp()
HOUR = 3600


class LogTest(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.db.close)
        self.log = ReadingLog(self.store)

    def read(self, ago_days: float, seconds: float, words: int, urn="a", place="1"):
        self.log.add(urn, urn.upper(), place, seconds, words, NOON - ago_days * DAY)

    def test_the_clock(self):
        c = Clock(100.0)
        c.tell(110, True)               # it's told every few seconds; what went before the first time isn't known
        c.tell(120, True)
        c.tell(130, False)              # you looked away some time in these ten seconds
        c.tell(500, True)
        c.tell(505, True)
        self.assertEqual(c.seconds, 15)
        c.tell(9000, True)              # the computer was asleep
        self.assertEqual(c.seconds, 75)
        c.start_again()
        c.tell(9010, True)
        self.assertEqual(c.seconds, 10)

    def test_long_enough_to_have_read_it(self):
        self.assertFalse(enough(250, 59))
        self.assertTrue(enough(250, 60))
        self.assertFalse(enough(3, 10), "any page takes some seconds")
        self.assertFalse(enough(0, 1000), "a page of nothing")

    def test_a_page_come_back_to(self):
        self.read(0, 60, 0)
        self.read(0, 90, 200)
        self.assertEqual([(r.seconds, r.words, r.pages) for r in self.log.lines()], [(150, 200, 1)])
        self.read(0, 30, 200)                               # read again: on a line of its own
        self.assertEqual(len(self.log.lines()), 2)

    def test_added_up(self):
        for ago, words in ((0, 100), (0.1, 50), (1, 70), (2, 10), (4, 5), (40, 999)):
            self.read(ago, 60, words, place=str(ago))
        self.assertEqual([d.words for d in self.log.days(NOON, 6)], [0, 5, 0, 10, 70, 150])
        self.assertEqual((self.log.total().words, self.log.total(NOON - 3 * DAY).pages), (1234, 4))
        self.assertEqual(self.log.streak(NOON), 3)
        self.assertEqual(self.log.streak(NOON + DAY), 3, "today can still come")
        self.assertEqual(self.log.streak(NOON + 2 * DAY), 0)

    def test_a_day_ends_when_a_day_of_cards_does(self):
        self.log.add("a", "A", "1", 60, 10, datetime(2026, 5, 15, 1).timestamp())       # at one in the morning
        self.assertEqual([d.words for d in self.log.days(NOON, 2)], [10, 0])

    def test_putting_it_right(self):
        self.read(0, 60, 100)
        line = self.log.lines()[0]
        self.log.change(line.id, 2.5, 0)
        self.assertEqual([(r.seconds, r.words, r.pages) for r in self.log.lines()], [(150, 0, 0)])
        self.log.change(line.id, -4, 30)
        self.assertEqual([(r.seconds, r.words, r.pages) for r in self.log.lines()], [(0, 30, 1)])
        self.log.remove([line.id])
        self.assertEqual(self.log.lines(), [])

    def test_it_isnt_a_change_to_your_cards(self):
        before = self.store.version
        self.read(0, 60, 100)
        self.assertEqual(self.store.version, before)

    def test_how_time_is_said(self):
        self.assertEqual([duration(x) for x in (0, 20, 60, 25 * 60 + 10, 3600, 4200)],
                         ["0 min", "under a minute", "1 min", "25 min", "1 h", "1 h 10 min"])


class LookBackTest(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.db.close)
        self.week = look_back.week(NOON)

    def card(self, front, *answers, kind="word", state="review") -> int:
        """A card with these answers: (days ago, rating, its state before)."""
        i = self.store.add(front, "its meaning", "D")
        self.store.db.execute("UPDATE cards SET kind = ?, state = ? WHERE id = ?", (kind, state, i))
        for ago, rating, before, *marked in answers:
            self.store.db.execute("INSERT INTO reviews (card_id, ts, rating, interval, ease, prev_state, marked) "
                                  "VALUES (?, ?, ?, 0, 0, ?, ?)", (i, NOON - ago * DAY, rating, before, int(bool(marked))))
        return i

    def back(self, weeks=0, **kw):
        return look_back.look_back(self.store, *look_back.week(NOON, weeks), **kw)

    def test_a_week_is_seven_days(self):
        since, until = self.week
        self.assertEqual(datetime.fromtimestamp(since), datetime(2026, 5, 9, 4))
        self.assertEqual(datetime.fromtimestamp(until), datetime(2026, 5, 16, 4))
        self.assertEqual(look_back.week(NOON, 1)[1], since)

    def test_words_learned(self):
        self.card("a", (3, 7, "new"), (1, 8, "review"))
        self.card("b", (10, 7, "new"), (3, 9, "review"))                                    # the week before
        self.card("c", (3, 2, "new"), state="learning")                                     # not passed yet
        self.card("d", (3, 7, "new"), kind="form")                                          # not a word
        self.card("e", (5, 1, "new"), (4, 6, "learning"))
        self.assertEqual([front for _, front, _ in self.back().learned], ["e", "a"])
        self.assertEqual([front for _, front, _ in self.back(1).learned], ["b"])
        self.assertEqual(self.back().answered, 7)

    def test_a_word_with_two_cards_is_learned_once(self):
        a, b, c = self.card("a", (9, 7, "new")), self.card("a2", (3, 7, "new")), self.card("x", (3, 7, "new"))
        its = {a: "L:a", b: "L:a", c: ""}
        self.assertEqual([i for i, _, _ in self.back(unit_of=its.get).learned], [c])

    def test_what_slipped(self):
        self.card("a", (20, 7, "new"), (5, 1, "review"), (5, 2, "relearning"), (4, 6, "relearning"), (1, 3, "review"),
                  state="relearning")
        self.card("b", (20, 7, "new"), (2, 1, "review"), (1, 7, "relearning"))
        self.card("c", (20, 7, "new"), (2, 1, "review", "marked"), state="relearning")      # you said you'd forgotten it
        self.card("d", (20, 7, "new"), (9, 1, "review"))
        self.assertEqual([(x.front, x.times, x.learning) for x in self.back().slipped],
                         [("a", 2, True), ("b", 1, False), ("c", 1, True)])

    def test_what_was_read(self):
        log = ReadingLog(self.store)
        for urn, place, ago, seconds, words in (("a", "1", 1, 60, 100), ("b", "1", 2, 300, 50), ("b", "2", 2, 30, 0),
                                                ("a", "2", 8, 999, 999)):
            log.add(urn, urn.upper(), place, seconds, words, NOON - ago * DAY)
        its = self.back()
        self.assertEqual((its.read.words, its.read.pages, its.read.seconds), (150, 2, 390))
        self.assertEqual([(title, d.words) for title, d in its.texts], [("B", 50), ("A", 100)])


class PageTest(unittest.TestCase):
    """The Reading tab and Your week."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("900x700")
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append(e)
        self.addCleanup(self.root.destroy)
        self.app = App(self.root, os.path.join(tmp.name), TEXTS)
        self.addCleanup(self.app.close)
        self.asked = mock.Mock(return_value=True)
        p = mock.patch.object(stats_reading.messagebox, "askyesno", self.asked)
        p.start()
        self.addCleanup(p.stop)
        self.log = self.app.reading
        now = time.time()
        self.log.add(LAWS, "Laws", "1.1 – 1.3", 600, 300, now - 60)
        self.log.add(PLAY, "Medea", "1 – 8", 40, 0, now - 30)
        self.page = stats_page.StatsPage(NS(app=self.app, s=1.0, deck=None, top=self.root), self.root)
        self.page.frame.pack(fill="both", expand=True)

    def show(self, tab):
        self.page.show_tab(tab)
        for _ in range(10):
            self.root.update()
        return self.page.tabs[tab]

    def tile(self, tab, key):
        return self.page.tabs[tab].tiles.its[key][0].cget("text")

    def test_the_tabs(self):
        for tab in ("reading", "week", "cards"):
            its = self.show(tab)
            self.assertEqual([k for k, t in self.page.tabs.items() if t.frame.winfo_ismapped()], [tab])
            self.assertTrue(its.frame.winfo_viewable())
            self.assertEqual(self.app.store.setting("stats_tab"), tab)
        self.page.choose("another version's")
        self.assertEqual(self.page.tab, "cards")
        self.assertEqual(self.errors, [])

    def test_putting_a_line_right(self):
        r = self.show("reading")
        self.assertEqual((self.tile("reading", "today"), self.tile("reading", "all")), ("300", "300"))
        medea, laws = r.tree.get_children()
        self.assertEqual(r.tree.set(medea, "words"), "not counted")
        self.assertFalse(r.min_box.winfo_ismapped())
        r.tree.selection_set(medea)
        self.root.update()
        self.assertTrue(r.min_box.winfo_ismapped())
        r.word_box.delete(0, "end")
        r.word_box.insert(0, "forty")
        r.save()
        self.assertIn("numbers", r.said.cget("text"))
        r.word_box.delete(0, "end")
        r.word_box.insert(0, "1,040")
        self.log.add(LAWS, "Laws", "1.4", 30, 0)            # a page turned in the reader meanwhile
        self.page.reading_changed()
        self.root.update()
        self.assertEqual(r.word_box.get(), "1,040", "what's being typed stays")
        r.save()
        self.root.update()
        self.assertEqual((r.tree.set(medea, "words"), self.tile("reading", "today")), ("1,040", "1,340"))
        self.assertEqual(r.said.cget("text"), "Saved.")
        self.assertEqual(self.errors, [])

    def test_taking_lines_out(self):
        r = self.show("reading")
        r.tree.selection_set(r.tree.get_children())
        self.root.update()
        self.assertEqual(r.remove_btn.cget("text"), "Take these 2 out")
        self.assertFalse(r.save_btn.winfo_ismapped())
        self.asked.return_value = False
        r.remove()
        self.assertEqual(len(self.log.lines()), 2)
        self.asked.return_value = True
        r.remove()
        self.assertEqual(self.log.lines(), [])
        self.assertIn("Nothing yet", r.panel.empty.cget("text"))
        self.assertIn("Marking something as finished doesn't add it", r.panel.empty.cget("text"))
        r.on.set(0)
        r._turned()
        self.assertFalse(self.log.on)
        self.assertEqual(r.panel.empty.cget("text"), "The log is off.")
        self.assertEqual(self.errors, [])

    def test_a_week_of_marking_only(self):
        self.log.remove([x.id for x in self.log.lines()])
        library, done = self.app.library, Finished(self.app.store)
        done.mark({**library.work(LAWS), "urn": LAWS}, library.passages(LAWS), 0, 7)
        w = self.show("week")
        self.assertEqual(w.done.cget("text"), "✓ Finished: Laws 1")
        self.assertIn("Marking something as finished doesn't add", w.read.empty.cget("text"))
        self.app.store.set_setting("reading_log", "0")
        w.refresh()
        self.assertIn("reading log is off", w.read.empty.cget("text"))

    def test_your_week(self):
        store, now = self.app.store, time.time()
        i = store.add("λόγος", "word\nspeech", "D")
        store.db.execute("INSERT INTO reviews (card_id, ts, rating, interval, ease, prev_state) VALUES "
                         "(?, ?, 7, 1, 0, 'new'), (?, ?, 1, 0, 0, 'review')", (i, now - 3 * DAY, i, now - DAY))
        library, done = self.app.library, Finished(store)
        work, passages = {**library.work(LAWS), "urn": LAWS}, library.passages(LAWS)
        done.mark(work, passages, 0, 5)
        done.mark(work, passages, 6, 7)
        w = self.show("week")
        self.assertEqual([self.tile("week", k) for k in ("learned", "slipped", "words", "time")], ["1", "1", "300", "11 min"])
        self.assertEqual(w.learned.tree.item(i, "values"), ("λόγος", "word · speech"))
        self.assertEqual(w.done.cget("text"), "✓ Finished: Laws 1")
        done.mark(work, passages, 8, 10)
        self.page.reading_changed()
        self.assertEqual(w.done.cget("text"), "✓ Finished: Laws")
        opened = []
        self.app.open_stuck_card = lambda card, parent=None: opened.append(card)
        w.open_card()
        w.slipped.tree.selection_set(str(i))
        self.root.update()
        self.assertTrue(w.help_btn.winfo_ismapped())
        w.open_card()
        self.assertEqual(opened, [i])
        w.go(1)
        self.assertEqual([self.tile("week", k) for k in ("learned", "slipped", "words", "time")], ["0", "0", "0", "0 min"])
        self.assertFalse(w.done.winfo_manager())
        self.assertEqual(w.read.empty.cget("text"), "You weren't in a text on these days.")
        w.go(-1)
        w.go(-1)
        self.assertEqual(w.back, 0)
        self.assertEqual(self.errors, [])

    def test_compared_with_the_week_before(self):
        say = stats_week.than_before
        self.assertEqual([say(5, 3), say(3, 1005), say(4, 4), say(0, 0)],
                         ["2 more than the week before", "1,002 fewer than the week before", "the same as the week before",
                          "none the week before either"])


if __name__ == "__main__":
    unittest.main()
