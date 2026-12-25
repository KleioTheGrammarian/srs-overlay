"""The daily copy of your cards (core/backups.py): when one is made, how many are kept, that yours are never deleted,
and what the app and Settings do about it. And the welcome cards that explained an older rating scale
(store.correct_welcome). Everything is in a temporary folder; nothing real is read or written.

Run with:  python -m unittest tests.test_backups -v

A small window opens while it runs, nearly see-through."""
import os
import queue
import sqlite3
import tempfile
import time
import tkinter as tk
import unittest
import zipfile
from datetime import datetime, timedelta
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.app import App
from scriptorium.core import backups, scheduler, store as store_module
from scriptorium.core.scheduler import DAY
from scriptorium.core.store import OLD_WELCOME, WELCOME_CARDS, Store, correct_welcome, seed_welcome
from scriptorium.ui import settings_page

NOON = time.mktime((2026, 12, 21, 12, 0, 0, 0, 0, -1))


class CopiesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = os.path.join(tmp.name, "50% of it #1", "backups")     # (signs that mean something in an address)
        os.makedirs(os.path.dirname(self.folder))
        self.path = os.path.join(os.path.dirname(self.folder), "cards.db")
        self.store = Store(self.path)
        self.addCleanup(lambda: self.store.db.close())
        self.store.add("λόγος", "word")

    def make(self, now: float = NOON):
        return backups.make(self.path, self.folder, now)

    def read(self, path: str) -> list:
        db = sqlite3.connect(path)
        try:
            return db.execute("SELECT front, back FROM cards").fetchall()
        finally:
            db.close()

    def test_a_copy_has_everything(self):
        made = self.make()
        self.assertEqual(os.path.basename(made), "cards-auto-20261221-120000.db")
        self.assertEqual(self.read(made), [("λόγος", "word")])
        self.assertEqual(backups.last(self.folder), NOON)
        self.assertEqual(os.listdir(self.folder), [os.path.basename(made)], "nothing half-made is left")

    def test_none_when_nothing_has_changed(self):
        self.make()
        self.store.set_setting("update_checked", "123")         # what the app writes by itself doesn't count
        self.assertIsNone(self.make(NOON + DAY))
        self.assertEqual(len(backups.copies(self.folder)), 1)
        card = self.store.get(1)
        self.store.save_review(card, scheduler.schedule(card.sched, 7, NOON, None, 0.9, 15, 1), 7)
        self.assertIsNotNone(self.make(NOON + 2 * DAY), "an answer does")
        self.store.q("UPDATE cards SET back = 'a word' WHERE id = 1")
        self.store.db.commit()
        self.assertIsNotNone(self.make(NOON + 3 * DAY), "and so does editing a card")

    def test_the_newest_ten_are_kept_and_yours_all(self):
        os.makedirs(self.folder)
        mine = ["cards-20200101-000000.db", "cards.db.before-fsrs.bak", "cards-auto-mine.db", "notes.txt"]
        for name in mine:
            open(os.path.join(self.folder, name), "w").close()
        for i in range(13):
            self.store.add(f"word {i}", "x")
            self.assertIsNotNone(self.make(NOON + i * DAY))
        kept = backups.copies(self.folder)
        self.assertEqual(len(kept), backups.KEEP)
        self.assertEqual(kept[-1], "cards-auto-20270102-120000.db")
        self.assertEqual(kept[0], "cards-auto-20261224-120000.db", "the oldest went")
        self.assertEqual(sorted(set(os.listdir(self.folder)) - set(kept)), sorted(mine), "the rest wasn't touched")

    def test_one_for_each_week_and_month_before(self):
        """A copy a day for two years: what's kept reaches back a year, thinning out."""
        first = datetime(2026, 1, 1, 12)
        days = [f"cards-auto-{first + timedelta(days=i):%Y%m%d-%H%M%S}.db" for i in range(730)]
        kept = sorted(backups.worth_keeping(days, backups.NAME))
        self.assertEqual(kept[-10:], days[-10:])
        self.assertEqual(len(kept), 10 + 3 + 11, "ten, the weeks they aren't in, and the months")
        self.assertIn("cards-auto-20271130-120000.db", kept)
        self.assertEqual(kept[0], "cards-auto-20270131-120000.db")
        # it's the same whether they're thinned out day by day or all at once
        had = []
        for name in days:
            had = sorted(backups.worth_keeping([*had, name], backups.NAME))
        self.assertEqual(had, kept)

    def test_going_back_to_one(self):
        made = self.make()
        self.store.add("ἔργον", "work")
        self.store.db.commit()
        before = self.store.backup(self.folder, "cards-before-going-back")
        with open(os.path.join(self.folder, "cards-20260101-000000.db"), "wb") as f:
            f.write(b"not a database" * 100)
        its = backups.all_copies(self.folder)
        self.assertEqual({(c.path, c.why, c.cards) for c in its},
                         {(made, "daily", 1), (before, "before going back to a copy", 2)}, "a damaged one isn't offered")
        backups.go_back(made, self.path)
        self.assertEqual(len(self.store.search()), 2, "nothing has changed yet")
        self.store.db.close()
        with open(self.path + "-journal", "wb") as f:           # (the app was killed: this isn't the copy's)
            f.write(b"x")
        self.assertTrue(backups.put_in_place(self.path))
        self.assertFalse(backups.put_in_place(self.path), "only once")
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.path))), ["backups", "cards.db"])
        self.store = Store(self.path)
        self.assertEqual([c.front for c in self.store.search()], ["λόγος"])

    def test_a_copy_that_isnt_sound_changes_nothing(self):
        bad = os.path.join(os.path.dirname(self.path), "bad.db")
        with open(bad, "wb") as f:
            f.write(b"not a database" * 100)
        with self.assertRaises(sqlite3.DatabaseError):
            backups.go_back(bad, self.path)
        self.assertFalse(backups.put_in_place(self.path))
        self.assertEqual(len(self.store.search()), 1)

    def test_a_damaged_last_copy_is_replaced(self):
        os.makedirs(self.folder)
        with open(os.path.join(self.folder, "cards-auto-20261220-120000.db"), "wb") as f:
            f.write(b"not a database" * 100)
        with open(os.path.join(self.folder, backups.PART), "wb") as f:
            f.write(b"cut short")
        self.assertEqual(self.read(self.make()), [("λόγος", "word")])
        self.assertNotIn(backups.PART, os.listdir(self.folder))

    def test_nothing_is_deleted_when_a_copy_fails(self):
        for i in range(10):
            self.store.add(f"word {i}", "x")
            self.make(NOON + i * DAY)
        before = backups.copies(self.folder)
        self.store.add("one more", "x")
        with mock.patch.object(backups.os, "replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.make(NOON + 20 * DAY)
        self.assertEqual(backups.copies(self.folder), before)

    def test_when(self):
        start = NOON - 3600
        self.assertFalse(backups.due(start + 30, start, 0, 0), "not while the app is starting")
        self.assertTrue(backups.due(start + 90, start, 0, 0))
        self.assertFalse(backups.due(NOON + 3600, start, NOON, 0), "once a day")
        self.assertTrue(backups.due(NOON + 13 * 3600, start, NOON, 0), "the next day has come")
        self.assertFalse(backups.due(NOON + 60, start, 0, NOON), "not straight after one that failed")
        self.assertTrue(backups.due(NOON + 3601, start, 0, NOON))

    def test_the_file_can_be_used_meanwhile(self):
        """The copy is made in a thread while the app has the file open."""
        heard = queue.Queue()
        backups.make_in_background(self.path, self.folder, lambda *said: heard.put(said)).join(20)
        ok, made, wrong = heard.get(timeout=5)
        self.assertEqual((ok, wrong), (True, None))
        self.store.add("ἔργον", "work")
        self.assertEqual(self.read(made), [("λόγος", "word")])


class NotesTest(unittest.TestCase):
    """The notes folder's copies."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.notes, self.folder = os.path.join(tmp.name, "notes"), os.path.join(tmp.name, "backups")

    def write(self, path: str, text: str):
        full = os.path.join(self.notes, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, made: str) -> dict:
        """What's in a copy."""
        with zipfile.ZipFile(made) as z:
            return {n: z.read(n).decode() for n in z.namelist()}

    def test_only_when_they_have_changed(self):
        self.assertIsNone(backups.make_notes(self.notes, self.folder), "there are none")
        self.write("Ὅμηρος/Il 1.md", "μῆνιν")
        self.write(".trash/x/old.md", "gone")
        self.write("Ὅμηρος/.Il 1.md.scriptorium-part", "half")
        made = backups.make_notes(self.notes, self.folder, NOON)
        self.assertEqual(self.read(made), {"Ὅμηρος/Il 1.md": "μῆνιν"})
        self.assertIsNone(backups.make_notes(self.notes, self.folder, NOON + DAY))
        self.write("Ὅμηρος/Il 1.md", "μῆνις")          # (as long as it was)
        self.assertEqual(self.read(backups.make_notes(self.notes, self.folder, NOON + DAY)), {"Ὅμηρος/Il 1.md": "μῆνις"})
        os.rename(os.path.join(self.notes, "Ὅμηρος"), os.path.join(self.notes, "Homer"))
        self.assertIsNotNone(backups.make_notes(self.notes, self.folder, NOON + 2 * DAY))
        self.assertEqual(time.localtime(backups.last(self.folder))[:3], time.localtime(NOON + 2 * DAY)[:3])

    def test_the_newest_are_kept(self):
        for n in range(backups.KEEP + 3):
            self.write("a.md", str(n))
            made = backups.make_notes(self.notes, self.folder, NOON + n * DAY)
        with open(os.path.join(self.folder, "notes-20261201-120000.zip"), "wb"):
            pass                                        # (one you made)
        self.assertEqual(len(backups.copies(self.folder, backups.NOTES)), backups.KEEP)
        self.assertEqual(self.read(made), {"a.md": str(backups.KEEP + 2)})
        with mock.patch.object(backups, "MOST", 10):
            self.write("a.md", "x")
            backups.make_notes(self.notes, self.folder, NOON + 40 * DAY)
        self.assertEqual(len(backups.copies(self.folder, backups.NOTES)), backups.LEAST_COPIES)
        self.assertEqual(len(os.listdir(self.folder)), backups.LEAST_COPIES + 1)

    def test_a_failure_leaves_the_others(self):
        self.write("a.md", "1")
        backups.make_notes(self.notes, self.folder, NOON)
        self.write("a.md", "2")
        with mock.patch.object(backups.os, "replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
            backups.make_notes(self.notes, self.folder, NOON + DAY)
        self.assertEqual(os.listdir(self.folder), backups.copies(self.folder, backups.NOTES))
        self.assertIsNotNone(backups.make_notes(self.notes, self.folder, NOON + DAY))


class AppTest(unittest.TestCase):
    """The app's part: only when it's ticked, in the log when it fails."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(os.path.join(tmp.name, "cards.db"))
        self.addCleanup(lambda: self.store.db.close())
        self.logged = []
        a = self.app = NS(store=self.store, dir=tmp.name, events=queue.Queue(), started=time.time() - 120,
                          _backup_looked=0.0, _backup_failed=0.0, _backing_up=False, manager=None,
                          backups_dir=os.path.join(tmp.name, "backups"),
                          _log_exception=lambda *e: self.logged.append(e))
        for name in ("_maybe_back_up", "_backed_up", "_handle"):
            setattr(a, name, getattr(App, name).__get__(a))

    def test_once_a_day_if_ticked(self):
        self.store.set_setting("auto_backup", "0")
        self.app._maybe_back_up()
        self.assertFalse(self.app._backing_up)
        self.store.set_setting("auto_backup", "1")
        os.mkdir(os.path.join(self.app.dir, "notes"))
        with open(os.path.join(self.app.dir, "notes", "a.md"), "w") as f:
            f.write("x")
        self.app._maybe_back_up()
        self.assertTrue(self.app._backing_up)
        self.app._handle(self.app.events.get(timeout=20))
        self.assertFalse(self.app._backing_up)
        self.assertEqual(len(backups.copies(self.app.backups_dir)), 1)
        self.assertEqual(len(backups.copies(self.app.backups_dir, backups.NOTES)), 1)
        with mock.patch.object(backups, "make_in_background") as again:
            self.app._maybe_back_up()
        again.assert_not_called()
        self.assertEqual(self.logged, [])

    def test_a_failure_is_logged_and_tried_again_later(self):
        with mock.patch.object(backups, "make", side_effect=OSError("disk full")):
            self.app._maybe_back_up()
            self.app._handle(self.app.events.get(timeout=20))
        self.assertEqual([str(e[1]) for e in self.logged], ["disk full"])
        self.assertTrue(App.backup_failed.fget(self.app))
        with mock.patch.object(backups, "make_in_background") as again:
            self.app._maybe_back_up()
            again.assert_not_called()
            self.app._backup_failed -= backups.RETRY + 1
            self.app._maybe_back_up()
            again.assert_called_once()

    def test_settings_says_when_the_last_was(self):
        try:
            root = tk.Tk()
        except tk.TclError as e:
            self.skipTest(f"no window here: {e}")
        root.attributes("-alpha", 0.02)
        self.addCleanup(root.destroy)
        label = tk.Label(root)
        page = NS(app=self.app, backup_status=label, auto_backup=tk.BooleanVar(root, value=False))
        page.show_backup = settings_page.SettingsPage.show_backup.__get__(page)
        page.show_backup()
        self.assertNotIn("Last copy", label.cget("text"))
        backups.make(self.store.path, self.app.backups_dir, time.time() - 2 * 3600)
        page.show_backup()
        self.assertIn("Last copy: 2 h ago.", label.cget("text"))
        self.app.backup_failed = True
        settings_page.SettingsPage._toggle_backup(page)
        self.assertIn("couldn't be saved", label.cget("text"))
        self.assertEqual(self.store.setting("auto_backup"), "0")


class WelcomeTest(unittest.TestCase):
    """The two welcome cards that described the scale before the four bands."""

    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(lambda: self.store.db.close())

    def test_a_new_deck_has_the_scale_as_it_is(self):
        seed_welcome(self.store, "Ctrl+Alt+R", "Ctrl+Alt+A")
        backs = [r[0] for r in self.store.q("SELECT back FROM cards")]
        self.assertFalse([b for b in backs if b in OLD_WELCOME.values() or "neutral" in b or "4-10" in b])
        for _, first, last in scheduler.BANDS:                  # the bands as the scheduler has them
            self.assertIn(f"{first}-{last}," if first != last else f"{first},", backs[0])
        self.assertEqual(correct_welcome(self.store), 0)

    def test_old_ones_are_corrected_and_keep_their_schedule(self):
        ids = {front: self.store.add(front, back, "Welcome") for front, back in OLD_WELCOME.items()}
        cid = ids["What does rating a card 7 mean?"]
        card = self.store.get(cid)
        self.store.save_review(card, scheduler.schedule(card.sched, 7, NOON, None, 0.9, 15, cid), 7)
        before = self.store.get(cid).sched
        self.assertEqual(correct_welcome(self.store), 2)
        self.assertEqual(self.store.get(cid).back, dict(WELCOME_CARDS)["What does rating a card 7 mean?"])
        self.assertEqual(self.store.get(cid).sched, before)
        self.assertEqual(correct_welcome(self.store), 0, "only once")

    def test_one_you_edited_is_yours(self):
        front = "What does rating a card 7 mean?"
        cid = self.store.add(front, OLD_WELCOME[front] + " (my note)", "Welcome")
        self.assertEqual(correct_welcome(self.store), 0)
        self.assertIn("my note", self.store.get(cid).back)

    def test_every_old_card_still_has_a_new_one(self):
        self.assertLessEqual(set(OLD_WELCOME), set(dict(store_module.WELCOME_CARDS)))


if __name__ == "__main__":
    unittest.main()
