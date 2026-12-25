"""Which words count as known (core/vocab.py): by how long a card's gap is now, under every name a word has, and only from
cards that come up, or that are about Greek or Latin. A small library and dictionary in a temporary folder.

Run with:  python -m unittest tests.test_known_words -v"""
import os
import random
import sqlite3
import tempfile
import unittest

from scriptorium.core import scheduler
from scriptorium.core.mixups import mixups
from scriptorium.core.scheduler import DAY, CardState, schedule
from scriptorium.core.store import Store, struggling
from scriptorium.core.vocab import KNOWN_FROM, Vocab, card_level, latin_looks
from scriptorium.lang.languages import match_key
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.library import Library
from scriptorium.texts.other_headwords import KNOWN, PATH, SAME, taught_too, the_list
from tests import tables
from tests.test_concordance import make_library

NOW = 1_796_000_000.0
GREEK, LATIN = "urn:cts:greekLit:tlg0001.tlg001", "urn:cts:latinLit:phi0001.phi001"


def answers(ratings, start=NOW):
    """A card after these answers, each given when it was due."""
    s, now = CardState(due=start), start
    for r in ratings:
        s = schedule(s, r, now, key=1)
        now = s.due
    return s


class LevelTest(unittest.TestCase):
    """A word is known by how long it's remembered now."""

    def test_by_the_gap(self):
        self.assertEqual([card_level("review", d) for d in (1, 6.9, 7, 20.9, 21, 400)], [2, 2, 3, 3, 4, 4])
        self.assertEqual([card_level(s, 0) for s in ("new", "learning", "relearning")], [1, 1, 1])

    def test_a_word_forgotten_often_is_known_once_its_remembered(self):
        s = answers([1, 7, 7, 1, 7, 7, 1, 7, 7, 1])
        self.assertEqual((s.state, s.lapses), ("relearning", 3))
        self.assertEqual(card_level(s.state, s.interval), 1)
        self.assertTrue(scheduler.struggling(s.state, s.interval, s.lapses))
        n = 0
        while s.state != "review" or s.interval < 21:
            s, n = schedule(s, 7, s.due, key=1), n + 1
            self.assertLess(n, 15)
        self.assertGreater(s.difficulty, 9)                     # it stays there for years
        self.assertEqual(card_level(s.state, s.interval), 4)
        self.assertFalse(scheduler.struggling(s.state, s.interval, s.lapses))
        s = schedule(s, 1, s.due, key=1)                       # forgotten again: it is once more
        self.assertTrue(scheduler.struggling(s.state, s.interval, s.lapses))

    def test_known_never_falls_while_the_words_are_remembered(self):
        """A learner of 150 words who remembers each as well as the scheduler reckons, over two years."""
        rng = random.Random(7)
        cards, known = [CardState(due=NOW + i // 5 * DAY) for i in range(150)], []
        for day in range(730):
            now = NOW + day * DAY + DAY / 2
            for i, c in enumerate(cards):
                for _ in range(6):
                    if c.due > now:
                        break
                    good = rng.random() < (0.6 if c.state == "new" else scheduler.recall_chance(c, now))
                    c = schedule(c, 7 if good else 1, now, key=i)
                cards[i] = c
            known.append(sum(card_level(c.state, c.interval) == 4 for c in cards))
        self.assertGreater(sum(c.lapses >= 3 for c in cards), 15, "enough of them were forgotten often to tell")
        self.assertGreater(known[-1], 130)
        self.assertGreater(min(known[365:]), 0.9 * max(known[:365]))


class StoreTest(unittest.TestCase):
    def test_the_filter_and_the_card_say_the_same(self):
        store = Store(":memory:")
        self.addCleanup(store.db.close)
        for i, (state, gap, lapses) in enumerate((("review", 5, 3), ("review", 21, 3), ("review", 90, 8), ("review", 5, 2),
                                                  ("relearning", 0, 3), ("learning", 0, 0), ("new", 0, 0))):
            c = store.add(f"f{i}", "b")
            store.q("UPDATE cards SET state=?, interval=?, lapses=?, difficulty=9.8 WHERE id=?", (state, gap, lapses, c))
        found = {c.front for c in store.search(filt="struggling")}
        self.assertEqual(found, {"f0", "f4"})
        self.assertEqual({c.front for c in store.search() if struggling(c)}, found)


class ListTest(unittest.TestCase):
    """The words that dictionaries, lemmatizers and cards don't name alike (resources/other_headwords.tsv)."""

    def test_every_line_is_well_formed(self):
        seen = {}
        with open(PATH, encoding="utf-8-sig") as f:
            for n, row in enumerate(f, 1):
                if row.startswith("#") or not row.strip():
                    continue
                kind, *words = row.rstrip("\n").split("\t")
                self.assertIn(kind, (SAME, KNOWN, "+"), f"line {n}")
                self.assertGreater(len(words), 1, f"line {n}")
                self.assertTrue(all(w and w == w.strip() for w in words), f"line {n}")
                keys = [match_key(w) for w in words]
                self.assertEqual(len(set(keys)), len(keys), f"line {n} says the same twice")
                if kind == SAME:
                    for k in keys:
                        self.assertNotIn(k, seen, f"line {n}: {k} is in line {seen.get(k)} too")
                        seen[k] = n

    def test_what_a_card_teaches(self):
        def too(front, back="x"):
            table = {"ā": "a", "ἐγώ": match_key("ἐγώ")}
            head = front.split(",")[0].split(" ")[0]
            return set(taught_too(table.get(head, match_key(head)), front, back))
        self.assertEqual(too("ā, ab, abs"), {"ab", "abs"})
        self.assertEqual(too("ab"), {"a", "abs"})
        self.assertEqual(too("nec"), {"neque"})
        self.assertEqual(too("ἐγώ, ἐμοῦ, (pl.) ἡμεῖς, ἡμῶν"), {match_key("ἡμεῖς")})
        self.assertEqual(too("ἐγώ"), set(), "the card doesn't have it")
        self.assertEqual(too("prope", "near; (comp.) propior, (superl.) proximus"), {"propior", "proximus"})
        self.assertEqual(too("prope", "near"), set())
        self.assertEqual(too("malus, -a, -um"), {"malum"})
        self.assertEqual(too("malum"), set(), "and not the other way round")
        self.assertEqual(too("θάλασσα, θαλάσσης, ἡ"), {match_key("θάλαττα")})
        self.assertEqual(too("πράττω"), {match_key("πράσσω")})
        self.assertEqual(too("faciō, facere, fēcī, factum"), set(), "factum, a deed, has a card of its own")
        self.assertEqual(too("λέγω, ἐρῶ, εἶπον"), {match_key("ἐρῶ")})

    def test_read_once(self):
        self.assertIs(the_list(), the_list())


MEANINGS = {"radius": "a staff, rod, spoke of a wheel, beam, ray", "animal": "a living being, animal",
            "uirus": "a slimy liquid, slime, poison", "paris": "a son of Priam", "puella": "a girl", "canis": "a dog",
            "rex": "a king", "ab": "from, away from", "a": "from, away from", "arma": "arms, weapons", "et": "and",
            "miles": "a soldier", "hortus": "a garden", "mensa": "a table"}


class CountsTest(unittest.TestCase):
    """What the cards in a store come to."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = tmp.name
        tables.make_data(folder)
        greek = {"ἐγώ": "I", "ἡμεῖς": "we", "λόγος": "word", "ἀγρός": "field"}
        for name, heads in (("latin.db", MEANINGS), ("lexicon.db", greek)):
            db = sqlite3.connect(os.path.join(folder, name))
            db.executemany("INSERT INTO shortdefs VALUES (?, ?, ?, ?, 'x', 0)",
                           [(h, match_key(h), match_key(h), g) for h, g in heads.items()])
            db.commit()
            db.close()
        words = {"ἐγώ": ("ἐγώ", "PRON"), "ἡμεῖς": ("ἡμεῖς", "PRON"), "λόγος": ("λόγος", "NOUN"), "ἀγρός": ("ἀγρός", "NOUN"),
                 "ab": ("ab", "ADP"), "rex": ("rēx", "NOUN"), "radius": ("radius", "NOUN")}
        make_library(os.path.join(folder, "library.db"), {
            GREEK: ("A", "Greek", [("1", "p", "ἐγώ ἡμεῖς ἡμεῖς λόγος λόγος λόγος ἀγρός")]),
            LATIN: ("B", "Latin", [("1", "p", "ab rex ab radius ab")])}, [], words)
        self.lib = Library(os.path.join(folder, "library.db"))
        self.lex = Lexicon(os.path.join(folder, "lexicon.db"))
        self.store = Store(os.path.join(folder, "cards.db"))
        self.vocab = Vocab(self.store, self.lib, self.lex)

    def tearDown(self):
        parts = [self.lex.part(lang) for lang in ("grc", "la")]
        for db in {self.lib.db, self.store.db, *(p.db for p in parts), *(p.morph.db for p in parts)}:
            db.close()

    def study(self, *cards, gap=60.0):
        for c in cards:
            self.store.q("UPDATE cards SET state='review', interval=?, reps=4 WHERE id=?", (gap, c))
        self.store.version += 1

    def levels(self):
        self.vocab.refresh()
        return self.vocab.levels

    # ---------------------------------------------------------- one word under several names
    def test_a_card_counts_for_the_words_other_names(self):
        a = self.store.add("ā, ab, abs", "from, away from")
        ego = self.store.add("ἐγώ, ἐμοῦ, (pl.) ἡμεῖς, ἡμῶν", "I, we")
        self.study(a, ego)
        self.assertEqual([self.levels().get(u) for u in ("L:a", "L:ab", "L:ἐγώ", "L:ἡμεῖς", "L:rex")], [4, 4, 4, 4, None])
        self.assertEqual(self.vocab.coverage(LATIN).pct(KNOWN_FROM, tokens=True), 60)
        self.assertEqual(self.vocab.cards["L:ab"], [a], "so the reader can open it")
        self.assertEqual(self.vocab.unit_of(a), "L:a")
        self.assertEqual((self.vocab.words_known("la"), self.vocab.words_known("grc")), (1, 1), "but it's one word")

    def test_a_words_own_card_comes_first(self):
        a, ab = self.store.add("ā, ab, abs", "from"), self.store.add("ab", "from")
        self.study(ab, gap=3)
        self.assertEqual((self.levels()["L:ab"], self.vocab.cards["L:ab"]), (2, [ab, a]))

    def test_a_card_isnt_mixed_up_with_itself(self):
        a, ad = self.store.add("ab", "from"), self.store.add("ā, ab, abs", "from, away from")
        found = [m.card_id for m in mixups(self.vocab, a)]
        self.assertEqual(len(found), len(set(found)))
        self.assertNotIn(a, found)
        self.assertIn(ad, found, "two cards for one word are still two cards")

    # ---------------------------------------------------------- cards that are turned off
    def test_a_deck_thats_off_isnt_in_your_cards(self):
        i = self.store.add("λόγος, λόγου, ὁ", "word, speech", "Shipped")
        self.assertEqual(round(self.vocab.coverage(GREEK).pct(1, tokens=True)), 43)
        self.store.set_paused("Shipped", True)
        self.assertEqual(self.vocab.coverage(GREEK).pct(1, tokens=True), 0)
        self.assertEqual((self.vocab.level("L:λόγος"), self.vocab.asleep), (0, {"L:λόγος": [i]}))
        self.assertEqual(self.vocab.to_learn(GREEK).words[0], ("L:λόγος", 3), "it's one to learn")
        self.study(i)                                           # studied, and turned off after: you know it all the same
        self.assertEqual((self.levels()["L:λόγος"], self.vocab.asleep), (4, {}))

    def test_a_card_thats_off_and_another_that_isnt(self):
        off, on = self.store.add("ἀγρός", "field"), self.store.add("ὁ ἀγρός", "a field")
        self.store.set_off([off], True)
        self.assertEqual((self.levels()["L:ἀγρός"], self.vocab.asleep), (1, {}))
        self.assertEqual(self.vocab.sleeping("L:ἀγρός"), None)
        self.store.delete([on])
        self.vocab.refresh()
        self.assertEqual(self.vocab.sleeping("L:ἀγρός").id, off)

    def test_learning_a_word_uses_the_card_thats_asleep(self):
        i = self.store.add("λόγος, λόγου, ὁ", "word, speech", "Shipped")
        self.store.set_paused("Shipped", True)
        self.vocab.refresh()
        self.assertEqual(self.vocab.offer_text("L:λόγος", "λόγος", "NOUN"), ("λόγος, λόγου, ὁ", "word, speech"))
        self.assertEqual(self.vocab.learn("L:λόγος", "Pre-read::John"), i)
        card = self.store.get(i)
        self.assertEqual((card.deck, card.front, card.back, card.off),
                         ("Pre-read::John", "λόγος, λόγου, ὁ", "word, speech", False))
        self.assertEqual((self.levels()["L:λόγος"], len(self.store.search())), (1, 1), "one card, and it comes up")
        self.assertIn(i, [c.id for c in self.store.due_cards(NOW * 2, 10)])
        j = self.vocab.learn("L:ἀγρός", "Pre-read::John", "ὁ ἀγρός", "field")
        self.assertEqual((self.store.get(j).front, self.store.word_rows()[-1]["word"]), ("ὁ ἀγρός", "L:ἀγρός"))

    def test_one_sleeping_card_for_two_words_is_offered_once(self):
        self.store.add("ἐγώ, ἐμοῦ, (pl.) ἡμεῖς, ἡμῶν", "I, we", "Shipped")
        self.store.set_paused("Shipped", True)
        self.assertEqual(self.vocab.to_learn(GREEK).words, [("L:λόγος", 3), ("L:ἡμεῖς", 3), ("L:ἀγρός", 1)])

    # ---------------------------------------------------------- cards that aren't about Latin
    def test_english_cards_dont_teach_latin(self):
        for front, back in (("radius", "the bone on the thumb's side of the forearm"), ("virus", "makes you ill"),
                            ("What is the capital of France?", "Paris"), ("photosynthesis", "how plants make sugar"),
                            ("Who wrote Hamlet?", "Shakespeare"), ("the boiling point of water", "100 degrees")):
            self.store.add(front, back, "School")
        self.assertEqual(self.levels(), {})
        self.assertEqual({r["word"] for r in self.store.word_rows()}, {""}, "and it's remembered")

    def test_the_capital_of_france_on_its_own(self):
        self.store.add("What is the capital of France?", "Paris")
        self.assertEqual(self.levels(), {})

    def test_latin_cards_among_others(self):
        for front, back in (("photosynthesis", "how plants make sugar"), ("Who wrote Hamlet?", "Shakespeare"), ("2 + 2", "4"),
                            ("the boiling point of water", "100 degrees"), ("puella", "girl"), ("rēx", "Koenig"),
                            ("canis, -is, m.", "Hund"), ("soldier", "miles")):
            self.store.add(front, back, "Everything")
        self.assertEqual(set(self.levels()), {"L:puella", "L:rex", "L:canis", "L:miles"})

    def test_a_latin_deck_whose_meanings_arent_in_english(self):
        for front, back in (("puella", "Maedchen"), ("canis", "Hund"), ("rex", "Koenig"), ("hortus", "Garten"),
                            ("mensa", "Tisch"), ("carpe diem", "nutze den Tag")):
            self.store.add(front, back, "Latein")
        self.assertEqual(set(self.levels()), {"L:puella", "L:canis", "L:rex", "L:hortus", "L:mensa"})

    def test_what_looks_like_latin(self):
        for side in ("rēx", "canis, -is, m.", "magnus -a -um", "amo, amare, amavi", "rex regis", "in + abl., prep"):
            self.assertTrue(latin_looks(side), side)
        for side in ("radius", "Paris", "virus, bacteria", "animal"):
            self.assertFalse(latin_looks(side), side)


if __name__ == "__main__":
    unittest.main()
