"""The Production tab's exercises: the files (resources/exercises), how an answer is compared with the ones there
(production/exercises.py), and the tab itself.

Run with:  python -m unittest tests.test_exercises -v

A small window opens while it runs."""
import json
import re
import unittest
from unittest import mock

from scriptorium.lang.languages import LANGUAGES, word_re
from scriptorium.production.exercises import KINDS, LEVELS, Exercise, choose, compare, exercises
from scriptorium.ui import exercise_card, production_page
from tests import test_production

STUDENTS = Exercise("c1", 1, "1", "Make it plural.", "ὁ μαθητὴς βλέπει.",
                    ("ὁ διδάσκαλος τοὺς μαθητὰς βλέπει.", "βλέπει τοὺς μαθητὰς ὁ διδάσκαλος."))
HOUSE = Exercise("t1", 2, "1", "", "We live in the city.", ("ἐν τῇ πόλει οἰκοῦμεν.",), "πόλις · οἰκέω")
HORSE = Exercise("j1", 1, "1", "Join them.", "ὁ ἵππος. τρέχει.", ("ὁ ἵππος τρέχει.",))
GIRL = Exercise("c1", 1, "1", "Make it plural.", "Puella rosam amat.", ("Puellae rosās amant.",))


class FilesTest(unittest.TestCase):
    def test_every_exercise_is_whole(self):
        for lang in ("grc", "la"):
            its = exercises(lang)
            self.assertGreaterEqual(len(its), 150)
            self.assertEqual(len({x.id for x in its}), len(its), "each has a number of its own")
            self.assertEqual({x.kind for x in its}, set(KINDS))
            self.assertEqual({x.level for x in its}, set(LEVELS))
            for x in its:
                with self.subTest(x.id):
                    self.assertRegex(x.id, r"^[cjt]\d+$")
                    self.assertRegex(x.ref, r"^\d+$")
                    self.assertEqual(bool(x.task), x.kind != "t", "a translation needs no telling what to do")
                    self.assertEqual(bool(x.words) or x.kind != "t", True, "a translation gives its words")
                    self.assertEqual(len(set(x.answers)), len(x.answers))
                    for a in x.answers:
                        self.assertRegex(a, r"[.;!?]$" if lang == "grc" else r"[.!?]$")
                        self.assertNotEqual(a, x.given)
                        self.assertNotRegex(a, r"\s\s|\s[.,;]")

    def test_they_are_in_their_language(self):
        """No Latin letter in a Greek word, or the other way round, and every word is a word."""
        for lang, other in (("grc", r"[A-Za-z]"), ("la", r"[Ͱ-Ͽἀ-῿]")):
            for x in exercises(lang):
                for text in (*x.answers, x.given if x.kind != "t" else "", x.words):
                    self.assertNotRegex(text, other, x.id)
                    rest = word_re(lang).sub("", text)
                    self.assertRegex(rest, r"^[\s.,;·!?’]*$", x.id)

    def test_each_answer_is_known_as_one(self):
        for lang in ("grc", "la"):
            for x in exercises(lang):
                for a in x.answers:
                    found = compare(a, x, lang)
                    self.assertEqual((found.same, found.moved, found.accents), (True, False, ()), (x.id, a))
                    self.assertTrue(compare(LANGUAGES[lang].text.bare(a) if lang == "la" else a.rstrip(".;"), x, lang).same)

    def test_the_sentence_to_start_from_is_not_an_answer(self):
        for lang in ("grc", "la"):
            for x in exercises(lang):
                if x.kind == "c":
                    self.assertFalse(compare(x.given, x, lang).same, x.id)


class CompareTest(unittest.TestCase):
    def of(self, typed, *answers, lang="grc"):
        return compare(typed, Exercise("c1", 1, "1", "", "", answers), lang)

    def test_what_doesnt_count(self):
        for typed, answer, lang in (("οι παιδες τρεχουσι", "οἱ παῖδες τρέχουσιν.", "grc"),
                                    ("ὁ γέρων ἀσθενής ἐστιν ἀλλὰ οὐ φοβεῖται", "ὁ γέρων ἀσθενής ἐστιν, ἀλλ’ οὐ φοβεῖται.", "grc"),
                                    ("ἀπὸ οὗ", "ἀφ’ οὗ.", "grc"),
                                    ("puellae cantant", "Puellae cantant.", "la"), ("uenitne amicus", "Venitne amīcus?", "la")):
            found = self.of(typed, answer, lang=lang)
            self.assertEqual((found.same, found.moved), (True, False), typed)

    def test_the_accents_you_did_write(self):
        self.assertEqual(self.of("οἱ παίδες τρέχουσιν.", "οἱ παῖδες τρέχουσιν.").accents, (("παίδες", "παῖδες"),))
        self.assertEqual(self.of("οἱ παῖδές τρέχουσι", "οἱ παῖδες τρέχουσιν.").accents, (), "a second accent, from what follows")

    def test_another_order(self):
        found = self.of("τρέχουσιν οἱ παῖδες", "οἱ παῖδες τρέχουσιν.")
        self.assertEqual((found.same, found.moved), (True, True))
        found = self.of("τρέχουσιν οἱ παῖδες", "οἱ παῖδες τρέχουσιν.", "τρέχουσιν οἱ παῖδες.")
        self.assertEqual((found.n, found.moved), (1, False), "the one it is, not the first that has its words")

    def test_the_nearest_answer(self):
        answers = "τῷ γεωργῷ ἵππος ἐστίν.", "ὁ γεωργὸς ἀγαθὸν ἵππον ἔχει."
        found = self.of("ὁ γεωργὸς ἵππον ἔχει", *answers)
        self.assertEqual((found.n, found.same), (1, False))
        self.assertEqual([answers[1][a:b] for a, b in found.missing], ["ἀγαθὸν"])

    def test_a_short_word_isnt_any_word(self):
        self.assertFalse(self.of("ὁ δ’ ἦν", "ὁ ἐν ἦν").same)

    def test_a_word_too_many_is_no_answer(self):
        self.assertFalse(self.of("οἱ παῖδες οὐ τρέχουσιν", "οἱ παῖδες τρέχουσιν.").same)


class ChooseTest(unittest.TestCase):
    its = tuple(Exercise(i, level, "1", "", "", ("",)) for i, level in (("c1", 2), ("c2", 1), ("t1", 1), ("t2", 3)))

    def test_the_order(self):
        seen, now = [], ""
        done = set()
        for _ in self.its:
            now = choose(self.its, set(), 0, done, now).id
            done.add(now)
            seen.append(now)
        self.assertEqual(seen, ["c2", "t1", "c1", "t2"], "the easier first, and none twice")
        self.assertEqual(choose(self.its, set(), 0, done, "t2").id, "c2", "and then from the start")

    def test_only_some(self):
        self.assertEqual(choose(self.its, {"t"}, 0, set()).id, "t1")
        self.assertEqual(choose(self.its, {"t"}, 0, {"t1"}).id, "t2")
        self.assertEqual(choose(self.its, set(), 2, set()).id, "c1")
        self.assertIsNone(choose(self.its, {"j"}, 0, set()))


class PageTest(test_production.PageTest):
    """The tab, with a model that isn't one (see test_production)."""
    # (those of the class it's made from are run there)
    test_a_mistake = test_nothing_noticed_isnt_correct = test_the_name_says_experimental = None
    test_latin_saving_and_what_was_in_the_box = test_without_the_model = None

    def setUp(self):
        its = {"grc": (STUDENTS, HORSE, HOUSE), "la": (GIRL,)}
        p = mock.patch.object(exercise_card, "exercises", its.__getitem__)
        p.start()
        self.addCleanup(p.stop)
        super().setUp()
        self.page.mgr.open_grammar = lambda *at: self.opened.append(at)
        self.opened = []
        self.page.set_mode(production_page.EXERCISES)
        self.card = self.page.exercise
        self.root.update()

    def answer(self, text):
        self.page.box.replace("1.0", "end", text)
        return self.look()

    def look(self):
        self.page.check()
        for _ in range(3000):
            if self.page.asked is None:
                break
            self.root.after(10)
            self.root.update()
        self.root.update()
        return self.page.lt.t.get("1.0", "end")

    def test_a_right_answer(self):
        self.assertEqual((self.card.now, self.card.given.cget("text")), (STUDENTS, "ὁ μαθητὴς βλέπει."))
        said = self.answer("ὁ διδάσκαλος τοὺς μαθητὰς βλέπει.")
        self.assertIn("That's it.", said)
        self.assertIn("βλέπει τοὺς μαθητὰς ὁ διδάσκαλος.", said, "the other answer is shown too")
        self.assertIn("How it was read", said)
        self.assertNotIn(production_page.NOTHING, said, "it isn't said to be probably all right")
        self.assertIn("1 OF 3 DONE", self.card.about.cget("text"))
        self.assertEqual(json.loads(self.app.store.setting("exercises_done")), {"grc": ["c1"]})

    def test_an_answer_the_rules_object_to_is_still_right(self):
        with mock.patch.object(exercise_card, "exercises", {"grc": (Exercise(
                "c9", 1, "1", "x", "y", ("ὁ διδάσκαλος τοῖς μαθητὰς βλέπει.",)),)}.__getitem__):
            self.card.now = None
            self.card.next()
            said = self.answer("ὁ διδάσκαλος τοῖς μαθητὰς βλέπει.")
        self.assertIn("That's it.", said)
        self.assertNotIn("Looks like a mistake", said)
        self.assertEqual(self.page.box.tag_ranges("mistake"), ())

    def test_another_answer(self):
        said = self.answer("ὁ διδάσκαλος τοῖς μαθητὰς βλέπει.")
        self.assertIn("An answer", said)
        self.assertIn("needn't be wrong", said)
        self.assertIn("Looks like a mistake", said, "and what the rules make of it")
        t = self.page.lt.t
        a, b, *more = map(str, t.tag_ranges("differs"))
        self.assertEqual((t.get(a, b), more), ("τοὺς", []))

    def test_showing_the_answer_and_going_on(self):
        self.page.show_answer()
        said = self.page.lt.t.get("1.0", "end")
        self.assertIn("ὁ διδάσκαλος τοὺς μαθητὰς βλέπει.", said)
        self.page.box.insert("1.0", "ὁ")
        self.card.next()
        self.assertEqual((self.card.now, self.page.text()), (HORSE, ""), "the next one, and an empty box")
        self.card.next()
        self.assertIn("TRANSLATE INTO GREEK", self.card.about.cget("text"))
        self.assertIn("πόλις · οἰκέω", self.card.words.cget("text"))
        self.assertIn("That's it.", self.answer("ἐν τῇ πόλει οἰκοῦμεν"))

    def test_choosing(self):
        self.card.toggle("t")
        self.assertEqual(self.card.now, HOUSE)
        self.card.set_level(2)
        self.assertEqual(self.card.now, HOUSE, "it still does")
        self.card.set_level(3)
        self.assertIsNone(self.card.now)
        self.assertFalse(self.card.card.winfo_ismapped())
        self.page.show_answer()
        self.card.set_level(0)
        self.card.toggle("")
        self.assertIsNotNone(self.card.now)

    def test_the_section(self):
        self.card.section.event_generate("<ButtonRelease-1>")
        self.assertEqual(self.opened, [("grc", "1")])

    def test_what_was_in_the_box(self):
        p = self.page
        p.box.insert("1.0", "ὁ διδάσκαλος")
        p.set_mode(production_page.OWN)
        self.assertEqual(p.text(), "")
        p.box.insert("1.0", "ὁ ἵππος")
        p.set_mode(production_page.EXERCISES)
        self.assertEqual((p.text(), self.card.now), ("ὁ διδάσκαλος", STUDENTS))
        p.set_lang("la")
        self.assertEqual((p.text(), self.card.now), ("", GIRL))
        p.set_lang("grc")
        self.assertEqual((p.text(), self.card.now), ("ὁ διδάσκαλος", STUDENTS))
        p.set_mode(production_page.OWN)
        self.assertEqual(p.text(), "ὁ ἵππος")
        self.assertFalse(self.card.winfo_ismapped())
        self.assertTrue(p.save_btn.winfo_manager() and not p.next_btn.winfo_manager())

    def test_without_the_model(self):
        self.python = None
        self.page.refresh()
        self.root.update()
        self.assertTrue(self.page.work.winfo_ismapped() and not self.page.setup.winfo_ismapped())
        said = self.answer("ὁ διδάσκαλος βλέπει τοὺς μαθητάς")
        self.assertIn("The same words, in another order.", said)
        self.assertIsNone(self.page.asked)
        self.assertTrue(re.search("1 OF 3", self.card.about.cget("text")))
        self.assertIn("set up OdyCy", said)
        self.page._ref(next(k for k, what in self.page.targets.items() if what == ("set up",)))
        self.root.update()
        self.assertEqual(self.page.mode, production_page.OWN)
        self.assertTrue(self.page.setup.winfo_ismapped(), "where its card is")


if __name__ == "__main__":
    unittest.main()
