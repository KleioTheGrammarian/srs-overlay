"""New cards a day: 10 for a new user, unchanged for anyone who had the app before (Store); what a pace leads to
(core/pace.py); a limit for each language, and the language each card is in; what Settings shows of it. Cards in a
temporary folder; nothing real is read or written.

Run with:  python -m unittest tests.test_pace -v"""
import os
import sqlite3
import tempfile
import time
import tkinter as tk
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core import pace, scheduler
from scriptorium.core.first_weeks import FirstWeeks
from scriptorium.core.store import DEFAULT_SETTINGS, Store
from scriptorium.lang.languages import lang_of_card
from scriptorium.ui import settings_page
from tests.computers import alone


class TempTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "cards.db")

    def open(self) -> Store:
        store = Store(self.path)
        self.addCleanup(store.db.close)
        return store


def older(path: str, settings=()):
    """Make a card file as version 1.3.2 left it: no language column, and only the settings that were changed."""
    store = Store(path)
    store.add("λόγος", "word", "Greek")
    store.add("rēx, rēgis, m.", "king", "Latin")
    store.q("DELETE FROM settings WHERE key NOT IN ('scheduler')")
    for key, value in settings:
        store.set_setting(key, value)
    if "lang" in {r[1] for r in store.q("PRAGMA table_info(cards)")}:
        store.q("ALTER TABLE cards DROP COLUMN lang")
    store._commit()
    store.db.close()


class PaceTest(TempTest):
    """How many new cards a day you start with."""

    def test_a_new_user_gets_ten(self):
        self.assertEqual(self.open().setting_int("new_per_day"), 10)
        self.assertEqual(self.open().setting_int("new_per_day"), 10, "and still, the next time it starts")
        self.assertEqual(DEFAULT_SETTINGS["new_per_day"], "10")

    def test_an_existing_user_keeps_twenty(self):
        older(self.path)
        for _ in range(2):
            store = self.open()
            self.assertEqual(store.q("SELECT value FROM settings WHERE key='new_per_day'").fetchone()[0], "20")
            self.assertEqual(store.setting_int("new_per_day"), 20)

    def test_an_existing_user_keeps_the_pace_they_chose(self):
        for chosen in ("7", "0", "50", "10"):
            with self.subTest(chosen):
                if os.path.exists(self.path):
                    os.remove(self.path)
                older(self.path, [("new_per_day", chosen)])
                store = Store(self.path)
                self.assertEqual(store.setting("new_per_day"), chosen)
                store.db.close()

    def test_an_existing_file_with_no_cards(self):
        older(self.path)
        db = sqlite3.connect(self.path)
        db.execute("DELETE FROM cards")
        db.commit()
        db.close()
        self.assertEqual(self.open().setting_int("new_per_day"), 20)

    def test_the_pace_is_what_limits_new_cards(self):
        store = self.open()
        for i in range(30):
            store.add(f"λέξις {i}", "x")
        self.assertEqual(store.due_count(time.time()), 10)
        self.assertEqual(len(store.due_cards(time.time(), 100)), 10)


class LanguageTest(TempTest):
    """The language each card is in (cards.lang), which the limits go by."""

    def langs(self, store) -> list[str]:
        return [r[0] for r in store.q("SELECT lang FROM cards ORDER BY id")]

    def test_told_from_the_front_or_else_the_back(self):
        for front, back, lang in (("λόγος", "word", "grc"), ("rēx, rēgis, m.", "king", "la"),
                                  ("horse", "ὁ ἵππος", "grc"), ("king", "rēx, rēgis, m.", "la"),
                                  ("What does λόγος mean?", "word", "grc"),
                                  ("philosophia, -ae, f.", "philosophy (from φιλοσοφία)", "la"),
                                  ("", "μῆνιν", "grc"), ("μῆνιν", "", "grc"), ("", "", "la"),
                                  ("(1) horse", "1. ὁ ἵππος", "grc")):
            with self.subTest(front=front, back=back):
                self.assertEqual(lang_of_card(front, back), lang)

    def test_an_older_file_is_filled_in(self):
        older(self.path)
        for _ in range(2):                          # (the second time there's nothing to do)
            self.assertEqual(self.langs(self.open()), ["grc", "la"])

    def test_it_follows_the_card(self):
        store = self.open()
        cid = store.add("rēx", "king")
        store.import_text("ἵππος\thorse\nequus\thorse", "Horses")
        store.import_cards([("ὁδός", "road", "Roads", False), ("via", "road", "Roads", True)])
        self.assertEqual(self.langs(store), ["la", "grc", "la", "grc", "la"])
        store.update_text(cid, "βασιλεύς", "king", "Default")
        self.assertEqual(self.langs(store)[0], "grc")


class LimitTest(TempTest):
    """A limit for each language."""

    def setUp(self):
        super().setUp()
        self.store = self.open()
        self.now = time.time()
        for ago, word in ((1000, "λέξις"), (500, "verbum")):    # the Greek deck added first
            for i in range(30):
                self.store.add(f"{word} {'x' * i}", "word", word, now=self.now - ago + i)

    def limits(self, on=True, **each):
        self.store.set_setting("new_by_language", int(on))
        if each:
            self.store.set_new_limits(each)

    def new(self, n=100, deck=None) -> list[str]:
        return [c.deck for c in self.store.due_cards(self.now, n, deck)]

    def answer(self, card):
        self.store.save_review(card, scheduler.schedule(card.sched, 7, self.now, None, 0.9, 15, card.id), 7)

    def test_off_to_begin_with(self):
        self.assertEqual(self.store.new_limits(), {})
        self.assertEqual(self.new(), ["λέξις"] * 10, "in the order they were added: no Latin till the Greek is done")

    def test_each_has_its_own(self):
        self.limits(grc=4, la=3)
        self.assertEqual(self.store.new_limits(), {"grc": 4, "la": 3})
        self.assertEqual(self.new(), ["λέξις"] * 4 + ["verbum"] * 3)
        self.assertEqual(self.store.due_count(self.now), 7)
        self.assertEqual(self.new(5), ["λέξις"] * 4 + ["verbum"], "no more than a pop-up holds")
        self.assertEqual((self.new(deck="verbum"), self.store.due_count(self.now, "verbum")), (["verbum"] * 3, 3))

    def test_what_was_learned_today_counts_for_its_language(self):
        self.limits(grc=4, la=3)
        for card in self.store.due_cards(self.now, 100)[2:6]:   # two Greek, two Latin
            self.answer(card)
        self.assertEqual(self.new(), ["λέξις"] * 2 + ["verbum"])
        self.assertEqual(self.store.due_count(self.now), 3)
        self.assertEqual((self.store.new_seen_today(self.now), self.store.new_seen_today(self.now, "la")), (4, 2))
        self.limits(on=False)
        self.assertEqual(len(self.new()), 6, "with one limit for all, all four count")

    def test_none_of_one_language(self):
        self.limits(grc=0, la=5)
        self.assertEqual(self.new(), ["verbum"] * 5)

    def test_shuffled(self):
        self.store.set_setting("new_order", "random")
        self.limits(grc=20, la=20)
        orders = [self.new(12) for _ in range(6)]
        self.assertTrue(all(len(o) == 12 for o in orders))
        self.assertTrue(any(o != sorted(o, reverse=True) and o != sorted(o) for o in orders), "the two are mixed")
        full = self.new()
        self.assertEqual((full.count("λέξις"), full.count("verbum")), (20, 20))

    def test_only_when_you_study_both(self):
        self.limits(grc=4, la=3)
        self.store.set_setting("languages", "grc")
        self.assertEqual(self.store.new_limits(), {})
        self.assertEqual(len(self.new()), 10)

    def test_to_start_with_the_pace_is_shared(self):
        for total, each in ((10, {"grc": 5, "la": 5}), (15, {"grc": 8, "la": 7}), (1, {"grc": 1, "la": 0})):
            self.store.set_setting("new_per_day", total)
            self.limits()
            self.assertEqual(self.store.new_limits(), each)

    def test_a_damaged_setting(self):
        self.limits()
        for bad in ("nonsense", "[1]", '{"grc": "x"}', '{"grc": -4}'):
            self.store.set_setting("new_limits", bad)
            self.assertEqual(self.store.new_limits(), {"grc": 5, "la": 5}, bad)

    def test_pace_for_a_language(self):
        self.assertEqual((self.store.new_pace(), self.store.new_pace("la")), (10, 10))
        self.limits(grc=4, la=3)
        self.assertEqual((self.store.new_pace(), self.store.new_pace("la")), (7, 3))
        self.assertEqual(self.store.new_waiting("la"), 30)
        self.store.set_paused("λέξις", True)
        self.assertEqual((self.store.new_waiting(), self.store.new_waiting("grc")), (30, 0), "not those turned off")


class SettingsTest(TempTest):
    """New cards on the Settings page."""

    def setUp(self):
        super().setUp()
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.store = self.open()
        self.changes = []
        app = NS(store=self.store, keeper=alone(), root=self.root, dir=os.path.dirname(self.path), scale=1.0, sizes=[100],
                 size=100, cutouts=None, vocab=NS(levels={}, refresh=lambda: None),
                 changed=lambda: self.changes.append(1), hotkey=lambda hk: "Ctrl+Alt+N", newer=None, update_said="",
                 shell=NS(has_icon=True), model_ok={}, import_job=None, setup=None)
        with mock.patch.object(settings_page, "starts_at_sign_in", lambda: False):
            self.page = settings_page.SettingsPage(NS(app=app, s=1.0, top=self.root, pages={}), self.root)
        self.page.frame.pack(fill="both", expand=True)

    def tearDown(self):
        self.root.update()
        for job in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.after_cancel(job)
        self.root.destroy()

    def test_the_first_weeks_can_be_shown_again(self):
        told = []
        self.page.mgr.pages["practice"] = NS(tabs_changed=lambda: told.append(FirstWeeks(self.store).shown(None)))
        for on in (False, True):
            self.page.first_weeks.set(on)
            self.page._toggle_first_weeks()
        self.assertEqual(told, [False, True])

    def rows(self) -> list[str]:
        """The rows about how many new cards a day that can be seen."""
        self.root.update()
        return [name.cget("text") for name, _ in self.page.pace_rows.values() if name.winfo_manager()]

    def test_one_limit_or_one_for_each(self):
        self.assertEqual(self.rows(), ["New cards per day"])
        self.assertIn("about 100 days", self.page.pace_note.cget("text"))
        self.page.by_language.set(True)
        self.page.toggle_by_language()
        self.assertEqual(self.rows(), ["New Greek cards per day", "New Latin cards per day"])
        self.assertEqual(self.store.new_limits(), {"grc": 5, "la": 5})
        self.assertIn("about 100 days", self.page.pace_note.cget("text"), "the two together")
        spin = self.page.pace_rows["la"][1].winfo_children()[0]
        spin.set("15")
        spin.tk.call(spin.cget("command"))
        self.assertEqual(self.store.new_limits(), {"grc": 5, "la": 15})
        self.root.update()
        self.assertIn("about 50 days", self.page.pace_note.cget("text"))
        self.assertTrue(self.changes)
        self.page.by_language.set(False)
        self.page.toggle_by_language()
        self.assertEqual((self.rows(), self.store.new_limits()), (["New cards per day"], {}))
        self.page.by_language.set(True)
        self.page.toggle_by_language()
        self.assertEqual(self.store.new_limits(), {"grc": 5, "la": 15}, "remembered")

    def test_with_one_language_there_is_nothing_to_split(self):
        self.store.set_setting("new_by_language", 1)
        self.page.lang_vars["la"].set(False)
        self.page._set_languages("la")
        self.assertEqual(self.rows(), ["New cards per day"])
        self.assertFalse(self.page.by_language_box.winfo_manager())
        self.page.lang_vars["la"].set(True)
        self.page._set_languages("la")
        self.assertEqual(len(self.rows()), 2)
        self.assertTrue(self.page.by_language_box.winfo_manager())

    def test_the_note_follows_the_aim(self):
        said = self.page.pace_note.cget("text")
        self.store.set_setting("retention", 95)
        self.page.show_pace()
        self.assertNotEqual(self.page.pace_note.cget("text"), said)


class BusiestTest(unittest.TestCase):
    """What a pace leads to."""

    def test_the_figures_in_the_analysis(self):
        for per_day, answers in ((5, 68), (10, 107), (20, 148)):
            self.assertAlmostEqual(pace.busiest(per_day, 0.9, 15), answers, delta=0.1 * answers)

    def test_more_cards_or_a_higher_aim_is_more_work(self):
        paces = [pace.busiest(n, 0.9, 15) for n in (0, 2, 5, 10, 20, 40)]
        self.assertEqual(paces, sorted(paces))
        self.assertEqual(paces[0], 0)
        aims = [pace.busiest(10, r, 15) for r in (0.8, 0.9, 0.95)]
        self.assertEqual(aims, sorted(aims))

    def test_what_settings_says(self):
        said = pace.describe(10, 0.9, 15)
        self.assertIn("1,000 new words take about 100 days", said)
        self.assertRegex(said, r"roughly 1[01]0 answers a day")
        self.assertIn("No new cards", pace.describe(0, 0.9, 15))


if __name__ == "__main__":
    unittest.main()
