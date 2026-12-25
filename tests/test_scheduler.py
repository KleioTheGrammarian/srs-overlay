"""Run with:  python -m unittest tests.test_scheduler -v"""
import os
import random
import sqlite3
import tempfile
import unittest
from datetime import datetime

from scriptorium.core.scheduler import (DAY, FUZZ_RANGES, MIN_GAP_HOURS, STANDARD, VERSION, W, CardState, band_name,
                                        due_after, fuzz_draw, grade, preview, recall_chance, regap, replay,
                                        replay_memory, schedule, study_day)

NOW = datetime(2027, 3, 10, 9, 0).timestamp()      # a Wednesday morning, fixed clock
HOUR = 3600.0


def at(hour, minute=0, day=10):
    return datetime(2027, 3, day, hour, minute).timestamp()


def review_card(stability=10.0, difficulty=5.0, elapsed=10.0):
    return CardState(state="review", interval=round(stability), stability=stability,
                     difficulty=difficulty, reps=5, due=NOW, last_review=NOW - elapsed * DAY)


def states():
    """One card in every state, for the tests that should hold everywhere."""
    failed = schedule(CardState(), 1, NOW - HOUR)
    lapsed = schedule(review_card(), 2, NOW - 2 * HOUR)
    return {
        "new": CardState(),
        "learning, same day": failed,
        "learning, next day": schedule(CardState(), 1, NOW - DAY),
        "review": review_card(),
        "review, hard card": review_card(stability=200, difficulty=9.5, elapsed=200),
        "review, overdue": review_card(elapsed=40),
        "relearning, same day": lapsed,
        "relearning, next day": schedule(review_card(elapsed=11), 1, NOW - DAY),
    }


class BandTests(unittest.TestCase):
    def test_bands(self):
        self.assertEqual([grade(r) for r in range(1, 11)], [1, 1, 1, 2, 2, 3, 3, 3, 3, 4])
        self.assertEqual(band_name(5), "Hard")
        self.assertEqual(band_name(9), "Good")
        self.assertEqual(band_name(10), "Easy")

    def test_rejects_out_of_range(self):
        for bad in (0, 11, -3):
            with self.assertRaises(ValueError):
                schedule(CardState(), bad, NOW)

    def test_ratings_in_a_band_do_the_same(self):
        for name, c in states().items():
            for lo, hi in ((1, 3), (4, 5), (6, 9), (10, 10)):
                results = {schedule(c, r, NOW) for r in range(lo, hi + 1)}
                self.assertEqual(len(results), 1, f"{name}: {lo}-{hi} differ")


class ModelTests(unittest.TestCase):
    def test_stability_is_the_90_percent_point(self):
        for s in (0.5, 3, 40, 900):
            self.assertAlmostEqual(STANDARD.recall(s, s), 0.9, places=9)
            self.assertAlmostEqual(STANDARD.days_until(s, 0.9), s, places=9)
        self.assertGreater(STANDARD.days_until(10, 0.85), STANDARD.days_until(10, 0.9))
        self.assertLess(STANDARD.days_until(10, 0.95), STANDARD.days_until(10, 0.9))

    def test_first_sight(self):
        for r, (state, days) in {1: ("learning", 0), 4: ("review", 1), 7: ("review", 2),
                                 10: ("review", 8)}.items():
            c = schedule(CardState(), r, NOW)
            self.assertEqual((c.state, c.interval), (state, days), r)
            self.assertAlmostEqual(c.stability, W[grade(r) - 1])
        self.assertEqual(schedule(CardState(), 1, NOW).lapses, 0)

    def test_fail_comes_back_after_retry_minutes(self):
        for c in states().values():
            for minutes in (10, 15, 60):
                s = schedule(c, 2, NOW, retry_minutes=minutes)
                self.assertIn(s.state, ("learning", "relearning"))
                self.assertAlmostEqual(s.due - NOW, minutes * 60)

    def test_lapse(self):
        c = review_card(stability=40, elapsed=40)
        s = schedule(c, 1, NOW)
        self.assertEqual((s.state, s.lapses), ("relearning", 1))
        self.assertLess(s.stability, 40)
        self.assertGreater(s.difficulty, c.difficulty)
        back = schedule(s, 7, NOW + 15 * 60)
        self.assertEqual(back.state, "review")
        self.assertLess(back.interval, 40)

    def test_retry_pass_does_not_inflate(self):
        """Fail a card, pass it on the retry the same day: at most 2 days, even with Easy."""
        for c in (CardState(), review_card()):
            failed = schedule(c, 1, NOW)
            for r in (4, 7, 10):
                self.assertLessEqual(schedule(failed, r, NOW + 15 * 60).interval, 2, (c.state, r))

    def test_better_grade_never_gives_shorter_gap(self):
        for name, c in states().items():
            gaps = [schedule(c, r, NOW).due for r in range(1, 11)]
            self.assertEqual(gaps, sorted(gaps), f"not monotonic for {name}")

    def test_pass_always_beats_fail(self):
        for name, c in states().items():
            self.assertGreater(schedule(c, 4, NOW).due, schedule(c, 3, NOW).due, name)

    def test_remembered_after_a_long_gap_counts_for_more(self):
        on_time = schedule(review_card(elapsed=10), 7, NOW)
        late = schedule(review_card(elapsed=40), 7, NOW)
        self.assertGreater(late.stability, on_time.stability)

    def test_review_gap_keeps_growing(self):
        """Even a card at the hardest difficulty grows a little with every Good."""
        c = review_card(stability=3, difficulty=10, elapsed=3)
        t, gaps = NOW, []
        for _ in range(8):
            c = schedule(c, 7, t)
            gaps.append(c.stability)
            t = c.due + 5 * HOUR
        self.assertEqual(gaps, sorted(gaps))
        self.assertGreater(gaps[-1], 3 * 1.5)

    def test_difficulty_stays_in_range(self):
        c = review_card()
        for r in [1] * 30 + [10] * 60:
            c = schedule(c, r, max(NOW, c.due) + HOUR)
            self.assertTrue(1 <= c.difficulty <= 10)


class DayTests(unittest.TestCase):
    def test_no_short_gap_after_midnight(self):
        """A pass at 3:30 am is due no sooner than MIN_GAP_HOURS later."""
        for hh, mm in ((0, 10), (3, 30), (3, 59), (22, 0), (23, 30)):
            t = at(hh, mm)
            for r in (4, 7):
                c = schedule(CardState(), r, t)
                self.assertGreaterEqual(c.due - t, MIN_GAP_HOURS * HOUR - 1, (hh, mm, r))

    def test_due_on_a_study_day_start(self):
        c = schedule(CardState(), 10, at(9))
        self.assertEqual(datetime.fromtimestamp(c.due).hour, 4)
        self.assertEqual((study_day(c.due) - study_day(at(9))).days, int(c.interval))

    def test_due_after(self):
        self.assertEqual(due_after(at(9), 1), at(4, day=11))
        self.assertEqual(due_after(at(23), 1), at(23) + MIN_GAP_HOURS * HOUR)

    def test_same_study_day_uses_short_term_rule(self):
        c = schedule(CardState(), 7, at(23))                # learned late at night
        before_4 = schedule(c, 7, at(3, day=11))            # same study day
        after_4 = schedule(c, 7, at(9, day=11))             # next study day
        self.assertLess(before_4.stability, after_4.stability)


class FuzzTests(unittest.TestCase):
    def test_fuzz_range(self):
        c = review_card(stability=100, elapsed=100)
        plain = schedule(c, 7, NOW).interval
        delta = 1 + sum(share * max(min(plain, hi) - lo, 0) for lo, hi, share in FUZZ_RANGES)
        seen = {schedule(c, 7, NOW, random.Random(i)).interval for i in range(200)}
        self.assertGreater(len(seen), 5)
        self.assertTrue(all(abs(g - plain) <= delta + 0.5 for g in seen))

    def test_short_gaps_not_fuzzed(self):
        for i in range(50):
            self.assertEqual(schedule(CardState(), 7, NOW, random.Random(i)).interval, 2)

    def test_cards_spread_out(self):
        gaps = {schedule(CardState(), 10, NOW, key=key).interval
                for key in range(1, 40)}
        self.assertGreater(len(gaps), 2)

    def test_preview_matches_answer(self):
        for name, c in states().items():
            p = preview(c, NOW, 0.9, 15, key=42)
            self.assertEqual(sorted(p), list(range(1, 11)))
            for r in range(4, 11):
                got = schedule(c, r, NOW, None, 0.9, 15, key=42)
                self.assertEqual(p[r], _label_days(got.interval), (name, r))
            self.assertEqual(p[1], "15 min")


def _label_days(days):
    from scriptorium.core.scheduler import format_gap
    return format_gap(days * DAY)


class RetentionTests(unittest.TestCase):
    def test_higher_aim_shorter_gaps(self):
        c = review_card(stability=30, elapsed=30)
        gaps = [schedule(c, 7, NOW, retention=r).interval for r in (0.8, 0.85, 0.9, 0.95)]
        self.assertEqual(gaps, sorted(gaps, reverse=True))

    def test_regap(self):
        c = schedule(review_card(stability=30, elapsed=30), 7, NOW)
        nearer = regap(c, 0.95)
        self.assertLess(nearer.due, c.due)
        self.assertEqual(nearer.last_review, c.last_review)
        self.assertEqual(regap(CardState(), 0.95), CardState())

    def test_regap_and_back_gives_the_same_dates(self):
        for key in range(1, 40):
            c = schedule(review_card(stability=30, elapsed=30), 7, NOW, key=key)
            self.assertEqual(regap(regap(c, 0.8, key), 0.9, key), c)

    def test_fuzz_draw_is_fixed(self):
        self.assertEqual(fuzz_draw(5, 3), fuzz_draw(5, 3))
        self.assertNotEqual(fuzz_draw(5, 3), fuzz_draw(5, 4))
        self.assertTrue(0 <= fuzz_draw(1, 1) < 1)

    def test_recall_chance(self):
        self.assertIsNone(recall_chance(CardState(), NOW))
        c = review_card(stability=10, elapsed=0)
        self.assertAlmostEqual(recall_chance(c, NOW + 10 * DAY), 0.9)


class ReplayTests(unittest.TestCase):
    def test_replay_matches_answering(self):
        answers = [(NOW, 3), (NOW + 900, 7), (NOW + DAY, 2), (NOW + DAY + 900, 9), (NOW + 5 * DAY, 10)]
        final, trail = replay(answers, 0.9, 15, key=7)
        c = CardState()
        for ts, r in answers:
            c = schedule(c, r, ts, None, 0.9, 15, key=7)
        self.assertEqual(final, c)
        self.assertEqual([b for b, _ in trail], ["new", "learning", "review", "relearning", "review"])
        self.assertEqual(final.lapses, 1)

    def test_replay_matches_a_new_card_from_the_store(self):
        """A new card in the app has a due time (when it was added); replay starts
        from a blank state. Both must get the same fuzz."""
        added = CardState(due=NOW - 5 * DAY)
        for key in range(1, 30):
            live = schedule(added, 10, NOW, key=key)
            self.assertEqual(replay([(NOW, 10)], key=key)[0], live)


class MigrationTests(unittest.TestCase):
    """A card file from the old scheduler moves to FSRS on opening, after a backup."""

    def test_old_file(self):
        from scriptorium.core.store import Store
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "cards.db")
            db = sqlite3.connect(path)
            db.executescript("""
                CREATE TABLE cards (id INTEGER PRIMARY KEY, deck TEXT NOT NULL DEFAULT 'Default',
                    front TEXT NOT NULL, back TEXT NOT NULL, created REAL NOT NULL,
                    state TEXT NOT NULL DEFAULT 'new', interval REAL NOT NULL DEFAULT 0,
                    ease REAL NOT NULL DEFAULT 2.5, reps INTEGER NOT NULL DEFAULT 0,
                    lapses INTEGER NOT NULL DEFAULT 0, due REAL NOT NULL DEFAULT 0, last_review REAL);
                CREATE TABLE reviews (id INTEGER PRIMARY KEY, card_id INTEGER NOT NULL, ts REAL NOT NULL,
                    rating INTEGER NOT NULL, interval REAL NOT NULL, ease REAL NOT NULL);
                CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);""")
            t = NOW - 10 * DAY
            db.executemany("INSERT INTO cards VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
                (1, "D", "a", "b", t, "review", 4, 2.6, 3, 0, NOW, t + DAY),     # 9, then 3 + 7
                (2, "D", "c", "d", t, "new", 0, 2.5, 0, 0, t, None),             # reset after one answer
                (3, "D", "e", "f", t, "review", 7, 2.6, 1, 0, NOW, t + DAY),     # reset, then answered
                (4, "D", "g", "h", t, "new", 0, 2.5, 0, 0, t, None),             # never answered
            ])
            db.executemany("INSERT INTO reviews (card_id, ts, rating, interval, ease) VALUES (?,?,?,?,?)", [
                (1, t, 9, 4, 2.56), (1, t + DAY, 3, 1, 2.41), (1, t + DAY + 900, 7, 1, 2.41),
                (2, t, 8, 3, 2.53),
                (3, t - DAY, 2, 0, 2.5), (3, t + DAY, 10, 7, 2.59),
            ])
            db.commit()
            db.close()
            st = Store(path)
            self.assertTrue(os.path.exists(os.path.join(d, "backups", "cards.db.before-fsrs.bak")))
            self.assertEqual(st.setting("scheduler"), VERSION)
            self.assertEqual(st.q("SELECT COUNT(*) FROM reviews").fetchone()[0], 6)
            self.assertEqual(st.q("SELECT COUNT(*) FROM reviews WHERE prev_state IS NULL").fetchone()[0], 0)
            c1, c2, c3, c4 = (st.get(i).sched for i in (1, 2, 3, 4))
            self.assertEqual((c1.state, c1.lapses, c1.reps), ("review", 1, 3))
            self.assertEqual(c2, CardState(state="new", due=t))
            self.assertEqual((c3.state, c3.reps), ("review", 1))
            self.assertAlmostEqual(c3.stability, W[3])      # only the answer after the reset counts
            self.assertEqual(c4.stability, 0)
            for c in (c1, c3):
                self.assertTrue(NOW - 10 * DAY < c.due < NOW + 3650 * DAY)
            st.db.close()
            Store(path).db.close()                          # opening again changes nothing
            self.assertEqual(os.listdir(os.path.join(d, "backups")), ["cards.db.before-fsrs.bak"])

            # a file worked out with an earlier version (9 was Easy then) is replayed again
            db = sqlite3.connect(path)
            db.execute("UPDATE settings SET value='fsrs-6' WHERE key='scheduler'")
            db.execute("INSERT INTO reviews (card_id, ts, rating, interval, ease) VALUES (4, ?, 9, 8, 0)", (t,))
            db.execute("UPDATE cards SET state='review', reps=1, stability=8.2956, difficulty=1, "
                       "interval=8 WHERE id=4")
            db.commit()
            db.close()
            st = Store(path)
            self.assertEqual(st.setting("scheduler"), VERSION)
            self.assertIn("cards.db.before-fsrs-6-easy-10.bak", os.listdir(os.path.join(d, "backups")))
            c4 = st.get(4).sched
            self.assertAlmostEqual(c4.stability, W[2])      # a 9 is Good now
            self.assertEqual(c4.interval, 2)
            self.assertEqual(st.q("SELECT COUNT(*) FROM reviews").fetchone()[0], 7)
            st.db.close()


class QuickReplayTests(unittest.TestCase):
    def test_the_quick_way_comes_to_the_same(self):
        """replay_memory() against replay(), over made-up histories: retries the same day, answers long overdue, a night's work
        that goes past four in the morning, and no answers at all."""
        rng = random.Random(11)
        self.assertEqual(replay_memory([]), (CardState(), []))
        for key in range(300):
            ts, answers = NOW + rng.random() * 86400, []
            for _ in range(rng.randint(1, 25)):
                answers.append((ts, rng.randint(1, 10)))
                ts += rng.choice((20, 900, 3600 * 5, 86400, 86400 * 3, 86400 * 40, 86400 * 400)) * rng.uniform(.5, 1.5)
            final, trail = replay(answers, 0.9, 15, key=key)
            self.assertEqual(replay_memory(answers, 0.9, 15, key=key),
                             (final, [(before, c.stability, c.difficulty) for before, c in trail]), answers)


if __name__ == "__main__":
    unittest.main()
