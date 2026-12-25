"""Fitting the schedule to your answers: the model and its slope (core/fitting.py), made-up learners whose memory is known,
the store that goes by it, the tool that works it out (tools/fit_schedule.py) and its part of the Settings page. Cards in
temporary folders; nothing real is read or written.

Run with:  python -m unittest tests.test_fitting -v

A small window opens while it runs, nearly see-through."""
import json
import math
import os
import random
import sqlite3
import subprocess
import sys
import tempfile
import time
import tkinter as tk
import unittest
from collections import defaultdict
from functools import lru_cache
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core import fitting, scheduler
from scriptorium.core.fitting import COUNTED, FIRST, SAME_DAY, UNCOUNTED, Fit
from scriptorium.core.scheduler import DAY, STANDARD, CardState, Memory, W
from scriptorium.core.store import Store
from scriptorium.jobs import tools
from scriptorium.lang.languages import LANGUAGES
from scriptorium.toolrun import tool_command
from scriptorium.ui import overlay, own_schedule, settings_page
from tests.computers import alone

START = 1_760_000_000.0
FORGETFUL = tuple(x * k for x, k in zip(W, (0.35, 0.35, 0.35, 0.35))) + (W[4] + 0.9, W[5], W[6], W[7], W[8] - 0.5) + W[9:]
RETENTIVE = tuple(x * k for x, k in zip(W, (4, 4, 4, 4))) + W[4:]


def answers(rng: random.Random, n: int) -> list[tuple[float, int, bool]]:
    """Answers at any old time, with any rating, as no real learner would give them."""
    t, out = START + rng.random() * 1e6, []
    for _ in range(n):
        out.append((t, rng.choice((1, 2, 4, 5, 7, 7, 7, 8, 10)), rng.random() < 0.05))
        t += rng.choice((700, 700, DAY * rng.expovariate(1 / 15), DAY * rng.expovariate(1 / 90)))
    return out


@lru_cache(maxsize=None)
def learner(w: tuple, days: int, per_day: int, seed: int = 1) -> list[list[tuple[float, int, bool]]]:
    """Each card's answers from someone whose memory goes by the numbers `w`, studying with the standard schedule."""
    rng, true = random.Random(seed), Memory(w)
    pick = lambda odds: rng.choices([r for r, _ in odds], [p for _, p in odds])[0]
    due, cards = defaultdict(list), []
    today = scheduler.day_start_after(START, 0)
    for day in range(days):
        waiting = due.pop(day, [])
        for _ in range(per_day):
            waiting.append((len(cards), CardState(), CardState()))
            cards.append([])
        for key, card, memory in waiting:
            now, rating = today + day * DAY + 8 * 3600, 0
            while rating < scheduler.PASS:
                if rating:
                    rating = pick(((2, 0.15), (7, 0.85)))
                elif card.state == "new":
                    rating = pick(((2, 0.45), (7, 0.45), (10, 0.10)))
                else:
                    knew = rng.random() < true.recall((now - memory.last_review) / DAY, memory.stability)
                    rating = pick(((5, 0.12), (7, 0.80), (10, 0.08))) if knew else 2
                cards[key].append((now, rating, False))
                card = scheduler.schedule(card, rating, now, key=key)
                memory = scheduler.schedule(memory, rating, now, key=key, memory=true)
                now += 900
            due[max(day + 1, round((card.due - today) / DAY))].append((key, card, memory))
    return cards


@lru_cache(maxsize=None)
def fitted(w: tuple, days: int = 70, per_day: int = 8) -> Fit:
    return fitting.fit([fitting.history(card) for card in learner(w, days, per_day)])


class ModelTest(unittest.TestCase):
    """The model as fitting.py works it out is the scheduler's own, and its slope is right."""

    def setUp(self):
        rng = random.Random(5)
        self.raw = [answers(rng, rng.randint(1, 12)) for _ in range(120)]
        self.cards = [fitting.history(card) for card in self.raw]
        self.numbers = [W, FORGETFUL, RETENTIVE] + [
            tuple(min(hi, max(lo, x * rng.uniform(0.6, 1.5))) for x, (lo, hi) in zip(W, fitting.BOUNDS))
            for _ in range(3)]

    def test_what_kind_of_answer(self):
        noon = scheduler.day_start_after(START, 0) + 8 * 3600
        got = fitting.history([(noon, 7, 0), (noon + 900, 2, 0), (noon + 3 * DAY, 5, 0), (noon + 4 * DAY, 2, 1)])
        self.assertEqual([a.kind for a in got], [FIRST, SAME_DAY, COUNTED, UNCOUNTED])
        self.assertEqual([a.grade for a in got], [scheduler.GOOD, scheduler.AGAIN, scheduler.HARD, scheduler.AGAIN])
        self.assertAlmostEqual(got[2].days, 3 - 900 / DAY)

    def test_expects_what_the_scheduler_does(self):
        for w in self.numbers:
            memory = Memory(w)
            for raw, card in zip(self.raw, self.cards):
                state, want = CardState(), []
                for (ts, rating, _), answer in zip(raw, card):
                    if answer.kind == COUNTED:
                        want.append((scheduler.recall_chance(state, ts, memory), int(rating > 3), ts))
                    state = scheduler.schedule(state, rating, ts, memory=memory)
                got = fitting.expected(card, w)
                self.assertEqual([x[1:] for x in got], [x[1:] for x in want])
                for (p, *_), (q, *_) in zip(got, want):
                    self.assertAlmostEqual(p, q, places=9)

    def test_the_slope(self):
        for w in self.numbers:
            loss, grad = fitting.slope(self.cards, w)
            self.assertAlmostEqual(loss, sum(fitting._loss(p, y) for card in self.cards
                                             for p, y, _ in fitting.expected(card, w)), places=6)
            for i in range(21):
                step = 1e-6 * max(1, w[i])
                up, down = (fitting.slope(self.cards, w[:i] + (w[i] + d,) + w[i + 1:])[0] for d in (step, -step))
                measured = (up - down) / (2 * step)
                self.assertLess(abs(measured - grad[i]), 1e-4 * (1 + abs(measured)), f"w{i}")


class LearnerTest(unittest.TestCase):
    """Made-up learners: how long they really remember is known."""

    def off(self, w, true) -> float:
        """How far a schedule's idea of the chance is from the true one, on answers it never saw."""
        gaps = [(p - q) ** 2 for card in map(fitting.history, learner(true, 60, 5, seed=99))
                for (p, *_), (q, *_) in zip(fitting.expected(card, w), fitting.expected(card, true))]
        return math.sqrt(sum(gaps) / len(gaps))

    def test_someone_unusual_gets_a_schedule_of_their_own(self):
        for name, true in (("forgets sooner", FORGETFUL), ("remembers longer", RETENTIVE)):
            with self.subTest(name):
                fit = fitted(true)
                self.assertTrue(fit.better)
                self.assertGreater(fit.gain, 0)
                self.assertLess(self.off(fit.w, true), self.off(W, true) / 2)
                self.assertTrue(all(lo <= x <= hi for x, (lo, hi) in zip(fit.w, fitting.BOUNDS)))
                self.assertEqual(list(fit.w[:4]), sorted(fit.w[:4]))
                usual, own = (fitting.first_gaps(Memory(x), 0.9) for x in (W, fit.w))
                self.assertGreater(*(own, usual) if true is RETENTIVE else (usual, own))

    def test_someone_like_most_people_keeps_the_standard_one(self):
        fit = fitted(W)
        self.assertFalse(fit.better)
        self.assertAlmostEqual(fit.standard, fit.remembered, delta=0.03)

    def test_it_is_judged_on_the_latest_answers_which_it_has_not_seen(self):
        fit = fitted(FORGETFUL)
        self.assertAlmostEqual(fit.recent / fit.answers, 1 - fitting.ROUNDS[0], delta=0.02)
        changed = [[(ts, 11 - r if ts > START + 58 * DAY else r, m) for ts, r, m in card]
                   for card in learner(FORGETFUL, 70, 8)]       # from then on they answer the other way round
        other = fitting.fit([fitting.history(card) for card in changed])
        self.assertFalse(other.better and other.gain > fit.gain)

    def test_too_few_answers(self):
        few = [fitting.history(card) for card in learner(FORGETFUL, 20, 5)]
        self.assertLess(fitting.countable(few), fitting.ENOUGH)
        self.assertIsNone(fitting.fit(few))
        self.assertIsNone(fitting.fit([]))

    def test_it_says_how_far_it_is(self):
        said = []
        fitting.fit([fitting.history(card) for card in learner(RETENTIVE, 60, 8)], said.append)
        self.assertEqual((said, said[-1]), (sorted(said), 1.0))

    def test_grades_the_wrong_way_round(self):
        cards = [[fitting.Answer(0, g, FIRST, 0), fitting.Answer(3, 3, COUNTED, 1)] for g in (1, 2, 3, 3, 3)]
        w = fitting._in_order((0.5, 4.0, 2.0, 9.0) + W[4:], cards)
        self.assertEqual(([round(x, 9) for x in (w[0], w[3])], w[4:]), ([0.5, 9.0], W[4:]))
        self.assertAlmostEqual(w[1], w[2])
        self.assertLess(w[1], math.sqrt(8), "nearer to the one with more answers")


class TempTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.store = Store(os.path.join(self.dir, "cards.db"))
        self.addCleanup(lambda: self.store.db.close())

    def fill(self, cards) -> None:
        """Cards answered as these were, worked out as the app would have."""
        self.store.db.executemany("INSERT INTO cards (id, deck, front, back, created, due, lang) "
                                  "VALUES (?, 'Default', 'λόγος', 'word', ?, ?, 'grc')",
                                  [(i, START, START) for i in range(1, len(cards) + 1)])
        for cid, given in enumerate(cards, 1):
            state, trail = scheduler.replay([(ts, r) for ts, r, _ in given], key=cid)
            self.store.db.executemany(
                "INSERT INTO reviews (card_id, ts, rating, interval, ease, prev_state, stability, difficulty) "
                "VALUES (?,?,?,?,0,?,?,?)", [(cid, ts, r, after.interval, before, after.stability, after.difficulty)
                                             for (ts, r, _), (before, after) in zip(given, trail)])
            fields = ("state", "due", "interval", "stability", "difficulty", "reps", "lapses", "last_review")
            self.store.q(f"UPDATE cards SET {', '.join(f'{f}=?' for f in fields)} WHERE id=?",
                         [getattr(state, f) for f in fields] + [cid])
        self.store._commit()

    def rows(self) -> list[tuple]:
        return [tuple(r) for t in ("cards", "reviews") for r in self.store.q(f"SELECT * FROM {t} ORDER BY id")]


class StoreTest(TempTest):
    def setUp(self):
        super().setUp()
        self.fill(learner(RETENTIVE, 40, 3))
        self.own = fitting.to_text(fitted(RETENTIVE), START)

    def test_every_card_moves_and_back_again(self):
        before, standard_due = self.rows(), self.store.seen_due_count(START + 40 * DAY)
        would_be = self.store.due_with(Memory(fitted(RETENTIVE).w), START + 40 * DAY)
        self.assertEqual(self.store.memory(), STANDARD)
        self.store.use_schedule(self.own)
        self.assertEqual(self.store.memory(), Memory(fitted(RETENTIVE).w))
        self.assertEqual(self.store.seen_due_count(START + 40 * DAY), would_be)
        self.assertLess(would_be, standard_due, "someone who remembers longer has fewer to review")
        self.store.use_schedule("")
        self.assertEqual(self.rows(), before)
        self.assertEqual(self.store.due_with(STANDARD, START + 40 * DAY), standard_due)

    def test_answers_go_by_it(self):
        self.store.use_schedule(self.own)
        card = next(c for c in map(self.store.get, range(1, 100)) if c.sched.state == "review")
        now = START + 45 * DAY
        after = self.store.after_answer(card, 7, now)
        memory = self.store.memory()
        self.assertEqual(after, scheduler.schedule(card.sched, 7, now, None, 0.9, 15, card.id, memory))
        self.assertNotEqual(after, scheduler.schedule(card.sched, 7, now, None, 0.9, 15, card.id))
        self.assertEqual(self.store.previews(card, now)[7], scheduler.format_gap(after.interval * DAY))
        self.assertEqual(self.store.recall_chance(card, now), scheduler.recall_chance(card.sched, now, memory))
        self.store.save_review(card, after, 7)
        saved = self.rows()
        self.store.replay_all()
        self.assertEqual(self.rows(), saved, "working it out again gives what answering gave")
        self.store.set_setting("retention", 80)
        self.store.regap_all()
        regapped = self.rows()
        self.store.replay_all()
        self.assertEqual(self.rows(), regapped)

    def test_a_setting_that_is_not_sound(self):
        good = json.loads(self.own)
        for name, bad in (("not JSON", "x"), ("a list", "[1]"), ("too few", good | {"w": good["w"][:20]}),
                          ("out of bounds", good | {"w": [1e9] * 21}), ("nothing", good | {"w": None}),
                          ("not a number", good | {"w": [float("nan")] * 21}),
                          ("another scheduler's", good | {"scheduler": "fsrs-7"})):
            with self.subTest(name):
                self.store.set_setting("own_schedule", bad if isinstance(bad, str) else json.dumps(bad))
                self.assertEqual(self.store.memory(), STANDARD)

    def test_nothing_is_changed_if_it_goes_wrong(self):
        """Not even the cards that were done before the one it goes wrong with."""
        before, replay, done = self.rows(), scheduler.replay_memory, []

        def fails(*args):
            if len(done) == 2:
                raise RuntimeError
            done.append(args)
            return replay(*args)
        with mock.patch.object(scheduler, "replay_memory", fails), self.assertRaises(RuntimeError):
            self.store.use_schedule(self.own)
        self.assertEqual(len(done), 2)
        self.assertEqual((self.rows(), self.store.setting("own_schedule")), (before, ""))


class ToolTest(TempTest):
    """The tool, in a process of its own, as the app runs it."""

    def run_tool(self) -> list[dict]:
        done = subprocess.run(tool_command("fit_schedule.py", []), capture_output=True, timeout=120, encoding="utf-8",
                              env=dict(os.environ, SCRIPTORIUM_DATA=self.dir, PYTHONIOENCODING="utf-8"))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return [json.loads(line) for line in done.stdout.splitlines()]

    def test_it_reads_your_answers_and_changes_nothing(self):
        cards = learner(FORGETFUL, 70, 8)
        self.fill(cards)
        self.store.reset([1, 2, 3])                     # answers before a reset count too, as another card's
        before = self.rows()
        *progress, last = self.run_tool()
        self.assertEqual(progress, sorted(progress, key=lambda x: x["done"]))
        self.assertGreater(len(progress), 5)
        self.assertEqual(Fit(**last["fit"]).answers, fitted(FORGETFUL).answers)
        self.assertEqual([round(x, 3) for x in last["fit"]["w"]], [round(x, 3) for x in fitted(FORGETFUL).w])
        self.assertEqual(self.rows(), before)

    def test_too_few(self):
        self.assertEqual(self.run_tool(), [{"fit": None}])


class SettingsTest(TempTest):
    """Fit the schedule to my answers, on the Settings page."""

    def setUp(self):
        super().setUp()
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.addCleanup(self.close)
        self.log, self.jobs, self.changes = [], [], []
        self.app = NS(store=self.store, keeper=alone(), root=self.root, dir=self.dir, scale=1.0, sizes=[100], size=100,
                      cutouts=None, newer=None, update_said="",
                      changed=lambda: self.changes.append(1), hotkey=lambda hk: "Ctrl+Alt+N", shell=NS(has_icon=True),
                      model_ok=dict.fromkeys(LANGUAGES, False), import_job=None, setup=None, log_text=self.log.append,
                      overlay=NS(new_schedule=lambda: self.changes.append("pop-up")),
                      vocab=NS(words_known=lambda lang: 0))
        from scriptorium.app import App
        self.app.use_schedule = lambda own: App.use_schedule(self.app, own)
        for patch in (mock.patch.object(settings_page, "starts_at_sign_in", lambda: False),
                      mock.patch.object(tools, "ToolJob", self.tool)):
            patch.start()
            self.addCleanup(patch.stop)

    def close(self):
        self.root.update()
        for job in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.after_cancel(job)
        self.root.destroy()

    def tool(self, app, script, args, on_line, on_done):
        self.jobs.append(NS(script=script, line=on_line, done=on_done))
        return self.jobs[-1]

    def open(self) -> own_schedule.OwnSchedule:
        self.page = settings_page.SettingsPage(NS(app=self.app, s=1.0, top=self.root, pages={}), self.root)
        self.page.frame.pack(fill="both", expand=True)
        self.page.own_schedule.show()
        return self.page.own_schedule

    def seen(self) -> tuple[str, list[str]]:
        self.root.update()
        own = self.page.own_schedule
        return own.note.cget("text"), [b.cget("text") for b in own.buttons.winfo_children() if isinstance(b, tk.Label)]

    def click(self, text: str):
        next(b for b in self.page.own_schedule.buttons.winfo_children() if b.cget("text") == text).command()

    def test_too_few_answers(self):
        self.fill(learner(W, 12, 2))
        self.open()
        text, buttons = self.seen()
        self.assertIn(f"After {fitting.ENOUGH:,} answers", text)
        n = fitting.countable([fitting.history(card) for card in learner(W, 12, 2)])
        self.assertIn(f"So far there are {n}.", text)
        self.assertEqual(buttons, [])

    def test_found_used_and_undone(self):
        self.fill(learner(FORGETFUL, 70, 8))
        before, fit = self.rows(), fitted(FORGETFUL)
        self.open()
        text, buttons = self.seen()
        self.assertIn(f"From your {fit.answers:,} answers", text)
        self.assertEqual(buttons, ["Fit the schedule to my answers"])
        self.click("Fit the schedule to my answers")
        job, = self.jobs
        self.assertEqual(job.script, "fit_schedule.py")
        job.line('{"done": 0.35}')
        self.assertIn("35%", self.seen()[0])
        self.assertEqual(self.seen()[1], [])
        job.line(json.dumps({"fit": fit._asdict()}))
        job.done(0)
        text, buttons = self.seen()
        self.assertEqual(buttons, ["Use it", "Not now"])
        self.assertIn(f"You remembered {fit.remembered:.0%}", text)
        self.assertIn(f"after {own_schedule._days(fitting.first_gaps(Memory(fit.w), 0.9))} days, not", text)
        self.assertEqual((self.rows(), self.store.setting("own_schedule")), (before, ""), "nothing's changed yet")

        self.click("Not now")
        self.assertEqual((self.seen()[1], self.rows()), (["Fit the schedule to my answers"], before))
        self.click("Fit the schedule to my answers")
        self.jobs[-1].line(json.dumps({"fit": fit._asdict()}))
        self.jobs[-1].done(0)
        pace = self.page.pace_note.cget("text")
        self.click("Use it")
        text, buttons = self.seen()
        self.assertIn("Fitted to you on", text)
        self.assertEqual(buttons, ["Fit it again", "Back to standard"])
        self.assertEqual(self.store.memory(), Memory(fit.w))
        self.assertNotEqual(self.page.pace_note.cget("text"), pace, "the pace goes by it too")
        self.assertIn("pop-up", self.changes)
        copy, = os.listdir(os.path.join(self.dir, "backups"))
        self.assertRegex(copy, r"^cards-before-fitting-\d{8}-\d{6}\.db$")
        db = sqlite3.connect(os.path.join(self.dir, "backups", copy))
        self.addCleanup(db.close)
        self.assertEqual([r for t in ("cards", "reviews") for r in db.execute(f"SELECT * FROM {t} ORDER BY id")], before)

        self.click("Back to standard")
        self.assertEqual((self.rows(), self.store.memory()), (before, STANDARD))
        self.assertEqual((self.seen()[1], self.page.pace_note.cget("text")), (["Fit the schedule to my answers"], pace))

    def test_no_better(self):
        self.fill(learner(W, 70, 8))
        self.open().start()
        self.jobs[0].line(json.dumps({"fit": fitted(W)._asdict()}))
        self.jobs[0].done(0)
        text, buttons = self.seen()
        self.assertIn("didn't guess your latest answers clearly better", text)
        self.assertEqual((buttons, self.store.setting("own_schedule")), (["Fit the schedule to my answers"], ""))

    def test_it_fails(self):
        self.fill(learner(W, 70, 8))
        self.open()
        for lines, code in ((["Traceback", "MemoryError"], 1), ([], 0)):    # (0 without a word: it was cut short)
            self.page.own_schedule.start()
            for line in lines:
                self.jobs[-1].line(line)
            self.jobs[-1].done(code)
            self.assertIn("nothing was changed", self.seen()[0])
        self.assertIn("MemoryError", self.log[0])

    def test_no_copy_no_change(self):
        self.fill(learner(FORGETFUL, 70, 8))
        before = self.rows()
        self.open().found = fitted(FORGETFUL)
        with mock.patch.object(Store, "backup", side_effect=OSError("disk full")):
            self.page.own_schedule.use()
        self.assertIn("couldn't be copied", self.seen()[0])
        self.assertEqual((self.rows(), self.store.setting("own_schedule")), (before, ""))
        self.assertIn("disk full", self.log[0])

    def test_not_while_something_else_runs(self):
        self.fill(learner(W, 12, 2))
        self.open()
        self.app.import_job = object()
        with mock.patch.object(own_schedule.messagebox, "showinfo") as told:
            self.page.own_schedule.start()
        self.assertEqual((told.call_count, self.jobs), (1, []))


class PopupTest(TempTest):
    def test_cards_waiting_in_the_pop_up_get_their_new_schedule(self):
        self.fill(learner(RETENTIVE, 30, 2))
        cards = [c for c in map(self.store.get, range(1, 60)) if c.sched.state == "review"][:3]
        old = [c.sched for c in cards]
        popup = NS(app=NS(store=self.store), cards=cards, index=1, card=cards[1], revealed=True, previews={})
        self.store.use_schedule(fitting.to_text(fitted(RETENTIVE), time.time()))
        overlay.Overlay.new_schedule(popup)
        self.assertEqual(cards[0].sched, old[0], "answered already")
        for c, was in zip(cards[1:], old[1:]):
            self.assertEqual(c.sched, self.store.get(c.id).sched)
            self.assertNotEqual(c.sched, was)
        self.assertEqual(popup.previews, self.store.previews(cards[1], time.time()))


if __name__ == "__main__":
    unittest.main()
