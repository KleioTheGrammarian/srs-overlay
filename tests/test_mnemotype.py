"""Run with:  python -m unittest tests.test_mnemotype -v"""
import random
import unittest

from scriptorium.core.mnemotype import (ACCENT, BREATHING, CAPITAL, CHALLENGE_COST, CHALLENGE_GAIN,
                                        CHALLENGE_HALF_LIFE, CHALLENGE_START, DIACRITIC, DIAERESIS, FORM, IOTA,
                                        LENGTH, MISS, OK, PERFECT, WRONG, Source, Test, challenge_gain, clean, grade,
                                        keystrokes, letters, random_start, words_of)


def typed(test, text, now=100.0):
    for ch in text:
        test.type(ch, now)


class GradeTests(unittest.TestCase):
    def test_right(self):
        self.assertEqual(grade("ό", "ό"), (PERFECT, OK))
        self.assertEqual(grade("ά", "ά"), (PERFECT, OK))        # tonos for oxia: the same accent
        self.assertEqual(grade("'", "’"), (PERFECT, OK))                  # elision mark
        self.assertEqual(grade("-", "—"), (PERFECT, OK))
        self.assertEqual(grade("·", "·"), (PERFECT, OK))             # ano teleia, either code

    def test_each_kind_of_diacritic(self):
        self.assertEqual(grade("ο", "ό"), (DIACRITIC, ACCENT))
        self.assertEqual(grade("ὸ", "ό"), (DIACRITIC, ACCENT))           # grave for acute
        self.assertEqual(grade("ἀ", "ἁ"), (DIACRITIC, BREATHING))
        self.assertEqual(grade("ᾶ", "ᾷ"), (DIACRITIC, IOTA))
        self.assertEqual(grade("ι", "ϊ"), (DIACRITIC, DIAERESIS))
        self.assertEqual(grade("a", "ā"), (DIACRITIC, LENGTH))
        self.assertEqual(grade("α", "ἄ"), (DIACRITIC, BREATHING))        # breathing counts before accent

    def test_capitals_and_sigma(self):
        self.assertEqual(grade("ε", "Ε"), (FORM, CAPITAL))
        self.assertEqual(grade("σ", "ς"), (FORM, CAPITAL))
        self.assertEqual(grade("ἐ", "Ἑ"), (FORM, BREATHING))             # both wrong: the mark shows

    def test_wrong_letter(self):
        self.assertEqual(grade("β", "λ"), (MISS, WRONG))
        self.assertEqual(grade("o", "ο"), (MISS, WRONG))                 # Latin o for Greek ο


class TextTests(unittest.TestCase):
    def test_letters_keep_their_diacritics(self):
        self.assertEqual(letters("λόγος"), ["λ", "ό", "γ", "ο", "ς"])
        self.assertEqual(letters("ᾱ́"), ["ᾱ́"])          # no single character for it

    def test_clean(self):
        self.assertEqual(clean(">ἀπό τε ῾Ρώμης καὶ † [σὺ]  ᾿Ιταλίας"), "ἀπό τε Ῥώμης καὶ σὺ Ἰταλίας")
        self.assertEqual(words_of("ἔδοξε μὲν οὖν 20— S. 41, 5"), ["ἔδοξε", "μὲν", "οὖν", "S."])


class TestRuns(unittest.TestCase):
    def test_perfect_word_and_combo(self):
        t = Test(["ὁ", "λόγος"])
        typed(t, "ὁ λόγος")
        self.assertEqual((t.word, t.combo, t.score), (1, 6, 6 * PERFECT))
        self.assertTrue(t.perfect(0))
        self.assertFalse(t.perfect(1))          # not finished with a space yet

    def test_mistakes_and_combo(self):
        t = Test(["λόγος", "καί"])
        typed(t, "λογ")                         # accent missed: still a hit
        self.assertEqual((t.combo, t.typed[0][1].kind), (3, ACCENT))
        typed(t, "x")                           # wrong letter: combo over
        self.assertEqual((t.combo, t.best_combo, t.score), (0, 3, 2 * PERFECT + DIACRITIC))
        t.backspace()
        typed(t, "ος ")
        self.assertEqual(t.word, 1)
        self.assertFalse(t.perfect(0))
        self.assertEqual(t.counts[WRONG], 0)    # taken back with backspace
        self.assertEqual(t.combo, 2)

    def test_space_waits_for_the_whole_word_and_extra_letters_are_ignored(self):
        t = Test(["καί", "ὁ"])
        typed(t, "κα ")
        self.assertEqual(t.word, 0)
        typed(t, "ίι")
        self.assertEqual(len(t.typed[0]), 3)
        typed(t, " ")
        self.assertEqual(t.word, 1)

    def test_separate_accent_key(self):
        t = Test(["λόγος"])
        typed(t, "λό")                    # ο, then a combining acute
        self.assertEqual([x.char for x in t.typed[0]], ["λ", "ό"])
        self.assertEqual(t.typed[0][1].points, PERFECT)
        self.assertEqual((t.combo, t.score), (2, 2 * PERFECT))

    def test_backspace_whole_word(self):
        t = Test(["λόγος"])
        typed(t, "λόγ")
        t.backspace(whole_word=True)
        self.assertEqual((t.typed[0], t.score, sum(t.counts.values())), ([], 0, 0))

    def test_end_of_text_and_time(self):
        t = Test(["ὁ", "λόγος"], seconds=30, more_coming=False)
        t.type("ὁ", 100.0)
        self.assertEqual(t.time_left(110.0), 20.0)
        typed(t, " λόγος", 112.0)
        self.assertEqual(t.ended, 112.0)
        self.assertTrue(t.perfect(1))
        self.assertFalse(t.type("x", 113.0))
        r = t.results()
        self.assertEqual((r["words"], r["accuracy"], r["best_combo"]), (2, 100.0, 6))
        self.assertAlmostEqual(r["wpm"], (6 + 2) / 5 / (12 / 60))

    def test_time_runs_out(self):
        t = Test(["ὁ"] * 50, seconds=15)
        t.type("ὁ", 100.0)
        t.finish(130.0)
        self.assertEqual((t.ended, t.time_left(200.0)), (115.0, 0.0))

    def test_more_words(self):
        t = Test(["a"], more_coming=True)
        typed(t, "a ")
        self.assertEqual(t.word, 1)
        t.add_words(["b", "c"], more_coming=False)
        typed(t, "b c")
        self.assertIsNotNone(t.ended)


class ChallengeTests(unittest.TestCase):
    def test_keystrokes(self):
        self.assertEqual([keystrokes(x) for x in ("λ", "ό", "ὅ", "ᾧ", "ā")], [1, 2, 3, 4, 2])

    def test_starts_with_ten_seconds_and_right_letters_add_time(self):
        t = Test(["ὅτι", "μέν"], challenge=True)
        self.assertEqual(t.time_left(0.0), CHALLENGE_START)
        t.type("ὅ", 100.0)                               # 3 keys, at the very start
        self.assertAlmostEqual(t.bank, 3 * CHALLENGE_GAIN)
        self.assertAlmostEqual(t.last_change, 3 * CHALLENGE_GAIN)
        self.assertAlmostEqual(t.time_left(104.0), CHALLENGE_START + 3 * CHALLENGE_GAIN - 4)
        typed(t, "τι ", 105.0)                          # two letters and a space, 5 s in
        self.assertAlmostEqual(t.bank, 3 * CHALLENGE_GAIN + 3 * challenge_gain(5.0))
        self.assertAlmostEqual(challenge_gain(CHALLENGE_HALF_LIFE), CHALLENGE_GAIN / 2)   # later, worth half
        self.assertAlmostEqual(challenge_gain(2 * CHALLENGE_HALF_LIFE), CHALLENGE_GAIN / 4)

    def test_each_mistake_costs_its_own_amount(self):
        for typed_letter, kind in (("x", WRONG), ("ό", BREATHING), ("ο", BREATHING), ("Ὅ", CAPITAL)):
            t = Test(["ὅτι"], challenge=True)
            t.type(typed_letter, 100.0)
            self.assertEqual(t.typed[0][0].kind, kind)
            self.assertAlmostEqual(t.bank, -CHALLENGE_COST[kind], msg=typed_letter)

    def test_backspace_takes_back_time_won_but_not_time_lost(self):
        t = Test(["λόγος"], challenge=True)
        typed(t, "λx")
        t.backspace()
        self.assertAlmostEqual(t.bank, CHALLENGE_GAIN - CHALLENGE_COST[WRONG])
        t.backspace()
        self.assertAlmostEqual(t.bank, -CHALLENGE_COST[WRONG])       # no time farmed by retyping
        typed(t, "λ")
        self.assertAlmostEqual(t.bank, CHALLENGE_GAIN - CHALLENGE_COST[WRONG])

    def test_separate_accent_key_is_graded_once(self):
        t = Test(["λόγος"], challenge=True)
        typed(t, "λό")                    # ο alone would be an accent mistake
        self.assertAlmostEqual(t.bank, CHALLENGE_GAIN + 2 * CHALLENGE_GAIN)

    def test_running_out(self):
        t = Test(["λόγος"] * 20, challenge=True)
        t.type("λ", 100.0)
        t.type("x", 101.0)
        self.assertFalse(t.ended)
        left = CHALLENGE_START + CHALLENGE_GAIN - CHALLENGE_COST[WRONG]
        self.assertTrue(t.type("ό", 100.0 + left + 0.5))  # too late: this key ends the run instead
        self.assertAlmostEqual(t.ended, 100.0 + left)
        self.assertEqual(len(t.typed[0]), 2)
        self.assertAlmostEqual(t.results()["lasted"], left)


class SourceTests(unittest.TestCase):
    LINES = [(0, "1", "Μῆνιν ἄειδε θεὰ"), (1, "2", "οὐλομένην, ἣ μυρί’"), (2, "3", "πολλὰς δ’ ἰφθίμους.")]

    def test_take_in_pieces(self):
        s = Source(self.LINES)
        self.assertEqual(s.take(4), (["Μῆνιν", "ἄειδε", "θεὰ", "οὐλομένην,"], [(0, 0), (0, 1), (0, 2), (1, 0)]))
        self.assertEqual(s.position(), (1, 1))
        self.assertEqual(s.take(10)[0], ["ἣ", "μυρί’", "πολλὰς", "δ’", "ἰφθίμους."])
        self.assertTrue(s.exhausted)

    def test_random_start_begins_a_sentence(self):
        lines = [(i, str(i), "λόγος." if i % 5 == 4 else "λόγος") for i in range(200)]
        for seed in range(20):
            i = random_start(lines, random.Random(seed))
            self.assertTrue(i == 0 or lines[i - 1][2].endswith("."), i)


if __name__ == "__main__":
    unittest.main()
