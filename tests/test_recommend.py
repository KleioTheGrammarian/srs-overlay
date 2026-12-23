"""What to read next: the lists of the catalog's words (texts/profiles.py), what's known of each text, how the lists are
chosen (texts/recommend.py), and the ready-made reading sets.

Run with:  python -m unittest tests.test_recommend -v"""
import json
import os
import random
import tempfile
import unittest

from scriptorium.core.store import Store
from scriptorium.core.vocab import Vocab
from scriptorium.lang.languages import lang_of_urn
from scriptorium.texts import reading_sets, recommend
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.library import Library
from scriptorium.texts.profiles import FAR, Listed, Profiles, names_of, pack, unpack, write
from scriptorium.texts.recommend import Known, Text, choose, known, look
from scriptorium.texts.sentences import snapshot
from tests.test_concordance import make_library

G = "urn:cts:greekLit:tlg0%d.tlg001"
SHORT, LONG, NEW, OTHER = (G % n for n in (101, 102, 103, 104))
FORMS = [a + b for a in "αβγδεζηθικ" for b in "λμνπρξτφχψ"]          # a hundred words, all made up


def of(words: list[str]) -> str:
    """A passage of these words."""
    return " ".join(words)


def listed(urn, words=1000, sample=300, author="Somebody", title="Something") -> Listed:
    """A text of the catalog's list."""
    return Listed(urn, author, title, "", "", "greekLit", words, sample, None)


class ProfilesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def test_numbers_come_back_as_they_were(self):
        rng = random.Random(5)
        for times in ({}, {1: 1}, {FAR: 3}, {2 * FAR + 7: 5, 1: 2}, {rng.randrange(1, 90000): rng.randrange(1, 900) for _ in range(500)}):
            ids, n = unpack(*pack(times))
            self.assertEqual({i: k for i, k in zip(ids, n) if k}, times)

    def test_written_and_read(self):
        write(os.path.join(self.dir, "greek.db"), [
            (listed(SHORT, title="One"), {"L:λογος": 5, "L:θεος": 2}), (listed(LONG, title="Two"), {"L:θεος": 9})])
        its = Profiles("grc", self.dir)
        self.addCleanup(its.close)
        self.assertEqual([t.title for t in sorted(its.texts())], ["One", "Two"])
        self.assertEqual((its.text(LONG).words, its.text(NEW)), (1000, None))
        self.assertEqual(its.words(SHORT), {"L:λογος": 5, "L:θεος": 2})
        levels = its.by_level({"L:θεος": 3, "L:elsewhere": 4})
        ids, times = its.counts(SHORT)
        self.assertEqual(sorted((n, levels[i]) for i, n in zip(ids, times)), [(2, 3), (5, 0)])

    def test_without_its_file(self):
        its = Profiles("la", self.dir)
        self.assertEqual((its.texts(), its.text(NEW), its.words(NEW), list(its.by_level({}))), ([], None, {}, [0]))
        its.close()

    def test_the_lists_that_come_with_the_program(self):
        for lang, least in (("grc", 1800), ("la", 340)):
            its = Profiles(lang)
            self.addCleanup(its.close)
            texts = its.texts()
            self.assertGreater(len(texts), least)
            self.assertTrue(all(lang_of_urn(t.urn) == lang and 1.1 * t.words >= t.sample > 0 for t in texts))
        self.assertEqual(names_of("urn:cts:greekLit:tlg0012.tlg001")["author"], "Homer")
        self.assertIsNone(names_of("urn:cts:greekLit:tlg9999.tlg001"))


class KnownTest(unittest.TestCase):
    def test_how_much(self):
        its = known([(50, 4), (30, 2), (8, 1), (7, 0), (4, 0), (1, 0), (0, 0)])
        self.assertEqual(its, Known(100, 80, (8, 7, 4, 1)))
        self.assertEqual([its.more(p) for p in (75, 80, 85, 90, 95, 98, 100)], [0, 0, 1, 2, 2, 3, 4])
        self.assertEqual((known([]).pct, known([]).more(90)), (0, 0))

    def test_a_sample_says_too_much(self):
        whole, part = known([(80, 4)] + [(1, 0)] * 20), known([(80, 4)] + [(1, 0)] * 20, 0.5)
        self.assertEqual((whole.pct, part.pct), (80, 80))
        self.assertEqual((whole.more(90), part.more(90)), (10, 16))

    def test_the_next_mark(self):
        def text(pct):
            return Text(NEW, "", "", "", 1, Known(100, pct, (1,) * (100 - pct)), None, True)
        self.assertEqual([(text(p).goal, text(p).more) for p in (50, 89, 90, 96, 99, 100)],
                         [(90, 40), (90, 1), (95, 5), (98, 2), (100, 1), (100, 0)])
        self.assertEqual((text(93).goal, text(93).more), (98, 5), "two words more to 95% aren't worth telling")


class LookTest(unittest.TestCase):
    """A library of a short text and a long one in three books, and a catalog with two more."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        long_ = [(f"{book}.{line}", "l", of(FORMS[(book - 1) * 30:book * 30] * 2)) for book in (1, 2, 3) for line in range(1, 101)]
        make_library(os.path.join(self.dir, "library.db"), {
            SHORT: ("A", "Short", [("1", "p", of(FORMS[:50] * 6)), ("2", "p", of(FORMS[:50] * 6))]),
            LONG: ("B", "Long", long_)}, [], {f: (f, "NOUN") for f in FORMS})
        self.lib = Library(os.path.join(self.dir, "library.db"))
        self.store = Store(":memory:")
        self.vocab = Vocab(self.store, self.lib, Lexicon(os.path.join(self.dir, "none.db")))
        self.vocab.kind = lambda *a, **k: "word"        # (there's no dictionary to say so)
        write(os.path.join(self.dir, "greek.db"), [(listed(u, author=u[-13:-7]), {f"L:{f}": 6 for f in FORMS[:50]})
                                                   for u in (SHORT, NEW, OTHER)])
        self.profiles = Profiles("grc", self.dir)
        self.mine = recommend.Mine(self.lib.path)
        self.know(40)

    def tearDown(self):
        self.profiles.close()
        self.lib.db.close()
        self.store.db.close()

    def know(self, n):
        self.vocab.refresh()
        self.vocab.levels = {f"L:{f}": 3 for f in FORMS[:n]}
        self.vocab.refresh = lambda force=False: None

    def look(self, finished=None, **more) -> dict[tuple[str, str], Text]:
        vocab = snapshot(self.vocab)
        vocab.kind = self.vocab.kind
        its = look("grc", vocab, self.mine, self.lib.works(), finished or {}, profiles=self.profiles, **more)
        return {(t.urn, t.part): t for t in its}

    def test_whats_known_of_each(self):
        its = self.look()
        self.assertEqual(sorted(its), sorted([(SHORT, ""), (LONG, "1"), (LONG, "2"), (LONG, "3"), (NEW, ""), (OTHER, "")]))
        self.assertEqual({k: round(t.known.pct) for k, t in its.items()},
                         {(SHORT, ""): 80, (LONG, "1"): 100, (LONG, "2"): 33, (LONG, "3"): 0, (NEW, ""): 80, (OTHER, ""): 80})
        self.assertEqual((its[SHORT, ""].mine, its[NEW, ""].mine, its[SHORT, ""].words, its[NEW, ""].words),
                         (True, False, 600, 1000))
        self.assertEqual((its[NEW, ""].goal, its[NEW, ""].more), (90, 5))

    def test_new_cards_count_at_once(self):
        self.look()
        self.know(50)
        self.assertEqual(round(self.look()[SHORT, ""].known.pct), 100)

    def test_the_words_are_the_readers(self):
        """What's counted here is what the Library says of the text."""
        cov = self.vocab.coverage(SHORT)
        has = sum(n for u, n in cov.counts.items() if self.vocab.level(u) >= 2)
        its = self.look()[SHORT, ""].known
        self.assertEqual((its.total, its.known), (sum(cov.counts.values()), has))

    def test_what_youve_finished(self):
        its = self.look({SHORT: [(0, 1)], LONG: [(0, 99), (100, 149)], OTHER: [(0, 0)]})
        self.assertEqual(sorted(its), sorted([(LONG, "2"), (LONG, "3"), (NEW, "")]), "nor one that's gone since")
        self.assertEqual((its[LONG, "2"].begun, its[LONG, "3"].begun), (0.5, 0))
        self.assertIn((SHORT, ""), self.look({SHORT: [(0, 0)]}), "half of it")

    def test_what_speaks_for_it(self):
        its = self.look(read=[SHORT[:-1] + "2"], translated=[NEW], in_sets=[LONG])
        self.assertEqual([k for k, t in its.items() if t.liked], [(SHORT, "")], "by the same author")
        self.assertEqual([k for k, t in its.items() if t.translated], [(NEW, "")])
        self.assertTrue(its[LONG, "3"].in_set)

    def test_the_other_language(self):
        its = look("la", snapshot(self.vocab), self.mine, self.lib.works(), {}, profiles=Profiles("la", self.dir))
        self.assertEqual(its, [])


class ChooseTest(unittest.TestCase):
    @staticmethod
    def text(n, pct, *, part="", words=1000, new=1, **more) -> Text:
        """A text of which you know so much, whose new words come `new` times each in a thousand."""
        its = Known(1000, pct * 10, (new,) * ((1000 - pct * 10) // new))
        return Text(G % n, part, f"Author {n}", "", words, its, None, True, **more)

    def test_the_three_lists(self):
        its = [self.text(110, 95), self.text(111, 85, new=10), self.text(112, 82), self.text(113, 60, new=20), self.text(114, 60)]
        lists = choose(its)
        self.assertEqual([[t.urn[-10:-7] for t in x] for x in lists], [["110"], ["113", "111"][::-1], ["112"], ["114"]])

    def test_nothing_in_reach(self):
        lists = choose([self.text(110, 50), self.text(111, 60)])
        self.assertEqual((lists.now, lists.few, lists.stretch, [t.urn for t in lists.nearest]), ([], [], [], [G % 111, G % 110]))

    def test_hardly_anything_in_reach(self):
        lists = choose([self.text(110, 50), self.text(111, 95), self.text(112, 60)], each=2)
        self.assertEqual([[t.urn for t in x] for x in (lists.now, lists.nearest)], [[G % 111], [G % 112]])

    def test_hidden_ones(self):
        self.assertEqual(choose([self.text(110, 95), self.text(111, 95)], [G % 110]).now[0].urn, G % 111)

    def test_no_more_than_two_of_an_author(self):
        its = [self.text(110, 95)._replace(urn=f"urn:cts:greekLit:tlg0110.tlg{i:03}") for i in range(6)] + [self.text(120, 91)]
        now = choose(its).now
        self.assertEqual((len(now), now[-1].urn), (3, G % 120))

    def test_authors_you_like_come_first(self):
        now = choose([self.text(110, 95), self.text(111, 94, liked=True), self.text(112, 95, in_set=True, translated=True)]).now
        self.assertEqual([t.urn for t in now], [G % 112, G % 111, G % 110])

    def test_the_notes_in_the_margins_come_last(self):
        its = [self.text(110, 96)._replace(title="Scholia in Euclidem"), self.text(111, 90, words=20000)]
        self.assertEqual([t.urn for t in choose(its).now], [G % 111, G % 110])

    def test_one_book_of_a_text(self):
        def books(**begun):
            return [self.text(110, pct, part=p, words=5000, begun=begun.get("b" + p, 0.0))
                    for p, pct in (("1", 90), ("2", 95), ("3", 95), ("4", 91))]
        self.assertEqual([t.part for t in choose(books()).now], ["2"], "the first of those you know most of")
        self.assertEqual([t.part for t in choose(books(b4=0.3)).now], ["4"], "the one you've begun")


class SetsTest(unittest.TestCase):
    def test_the_sets_that_come_with_it(self):
        sets = reading_sets.the_sets()
        self.assertGreater(len(sets), 15)
        self.assertEqual(len({s.id for s in sets}), len(sets))
        its = {lang: Profiles(lang) for lang in ("grc", "la")}
        for p in its.values():
            self.addCleanup(p.close)
        for s in sets:
            self.assertTrue(s.name and s.about.endswith(".") and 2 <= len(s.texts) <= 12, s.id)
            for t in s.texts:
                self.assertEqual(lang_of_urn(t.urn), s.lang, s.id)
                self.assertTrue(t.why, t.urn)
                self.assertIsNotNone(its[s.lang].text(t.urn), f"{s.id}: {t.urn} isn't in the catalog")

    def test_a_file_that_cant_be_read(self):
        with tempfile.TemporaryDirectory() as d:
            for name, text in (("a", "{"), ("b", json.dumps({"sets": [{"id": "x"}]})), ("c", "[]")):
                with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                    f.write(text)
                self.assertEqual(reading_sets.the_sets(os.path.join(d, name)), ())
            self.assertEqual(reading_sets.the_sets(os.path.join(d, "none")), ())

    def test_a_category_of_its_own(self):
        with tempfile.TemporaryDirectory() as d:
            make_library(os.path.join(d, "library.db"), {SHORT: ("A", "Short", [("1", "p", "α")])}, [])
            lib = Library(os.path.join(d, "library.db"))
            its = reading_sets.ReadingSet("x", "grc", "The trial", "", tuple(
                reading_sets.SetText(u, "", "") for u in (NEW, SHORT, OTHER, NEW)))
            mine = lib.add_category("Mine")
            lib.set_category([OTHER], mine)
            cid = reading_sets.put_in_category(lib, its)
            self.assertEqual(lib.category_of(), {OTHER: mine, NEW: cid, SHORT: cid}, "yours stay where you've put them")
            order = lib.arrangement()
            self.assertEqual([i for i in sorted(order, key=order.get) if i[:4] != "cat:"], [NEW, SHORT], "in the order they're read in")
            self.assertEqual(reading_sets.put_in_category(lib, its), cid, "once is enough")
            self.assertEqual(len(lib.categories()), 2)
            lib.db.close()


if __name__ == "__main__":
    unittest.main()
