"""The nodes that came later (notebook/nodes: reading, finding, kin, manuscripts, progress), without a window: what each shows
of some small made-up texts, and that it agrees with the app's own windows. The rest is in test_notebook_nodes.py, whose
made-up things these use.

Run with:  python -m unittest tests.test_notebook_nodes5 -v
"""
import json
import os
import random
import sys
import time
import unittest
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.grammar import links
from scriptorium.lang.languages import match_key
from scriptorium.notebook import nodes
from scriptorium.notebook.markdown import Block, Run, parse, written
from scriptorium.notebook.nodes import KINDS, Failed, Helpers, NotYet, shown
from scriptorium.notebook.nodes.base import MANY
from scriptorium.notebook.nodes.progress import by_when
from scriptorium.notebook.nodes.reading import marks_over, sentences_at
from scriptorium.notebook.nodes.working import WORKING
from scriptorium.production import exercises
from scriptorium.speech.letters import ALPHABETS
from scriptorium.texts import principal_parts
from scriptorium.texts.collate import Collation
from scriptorium.texts.greek_and_latin import rules
from scriptorium.texts.meanings import Meanings, senses
from scriptorium.texts.page_readings import PageReadings
from scriptorium.texts.search import Part, Query
from tests.test_notebook_nodes import CAESAR, FIRST, HOMER, MEDEA, PLATO, NodesTest, fill

PAGE = {"manifest": "https://library.example/iiif/a.json", "name": "Venetus A", "shelfmark": "Gr. 454", "covers": "full",
        "date": "10th century"}
LINES = {"kind": "passage", "urn": HOMER, "from": [0, 0], "to": [2, 40], "opening": "μῆνιν ἄειδε"}


class FakePage:
    def __init__(self, i: int):
        self.id, self.label = f"c{i}", f"{i}r"


class FakeManifest:
    """A manuscript of three pages."""
    credit, rights = "The library", "CC BY"
    pages = [FakePage(1), FakePage(2), FakePage(3)]

    def index_of(self, canvas: str) -> int | None:
        return next((k for k, p in enumerate(self.pages) if p.id == canvas), None)


class Its(Helpers):
    """Everything there is to have from outside, at once."""

    def __init__(self, things):
        self.things, self.read, self.put = things, [], {}
        self.answer: object = []

    def tokens(self, lang, text):
        self.read.append(text)
        return self.answer

    def editions(self, urn):
        return [("x:other", "Smith, 1900")] if urn == HOMER else []

    def collated(self, urn, key):
        mine = [p[1:4] for p in self.things.app.library.passages(urn)]
        other = [(c, k, t.replace("οὐλομένην", "ὀλομένην").replace("ἄειδε", "ἀείδε")) for c, k, t in mine]
        return Collation(mine, other, "grc")

    def manifest(self, entry):
        return FakeManifest()

    def page_picture(self, entry, of, which):
        return FakeManifest(), which(FakeManifest()), b"\x89PNG picture"

    def picture(self, name, data):
        self.put[f"{name}.png"] = data
        return f"{name}.png"


class More(NodesTest):
    """With what's there of your own, and helpers that have it all."""

    def setUp(self):
        super().setUp()
        self.its = self.things.helpers = Its(self.things)

    def text(self, of: dict) -> str:
        """What a node shows, as it's kept."""
        s = self.show(of)
        self.assertFalse(s.waiting)
        return f"{s.title}\n{written(s.blocks)}"


# the names that NodesTest's own tests go by aren't run again here
for name in [n for n in dir(NodesTest) if n.startswith("test_")]:
    setattr(More, name, None)


class ReadingTest(More):
    def test_a_sentence_taken_apart(self):
        """Its clauses, with the verb marked; what the model said is kept, and not asked for again."""
        [of] = sentences_at(self.things, HOMER, 0, 0)
        self.assertEqual((of["from"], of["opening"][:5]), ([0, 0], "μῆνιν"))
        n = sum(len(self.app.library.passages(HOMER)[k][4]) for k in range(3))
        line = " ".join(p[3] for p in self.app.library.passages(HOMER)[:3])
        words = [line[a:b] for a, b in ((m.start(), m.end()) for m in __import__("re").finditer(r"\w+", line))]
        self.its.answer = [[w, line.index(w), "X", "dep", 1, w, ""] for w in words]
        s = self.show(of)
        self.assertIn("main clause", written(s.blocks))
        self.assertEqual("".join(r.text for b in s.blocks for r in b.runs if s.quoted(r.at)).split()[0][:5], "μῆνιν")
        self.assertEqual(len(s.keep["tokens"][0]), 5)
        self.assertEqual(len(self.its.read), 1)
        again = self.show({**of, **s.keep})
        self.assertEqual((written(again.blocks), again.keep, len(self.its.read)), (written(s.blocks), {}, 1))
        self.its.answer = "This needs OdyCy."           # there's no model: the sentence as it is, and why
        its = self.text(of)
        self.assertIn("This needs OdyCy.", its)
        self.assertIn("μῆνιν", its)
        self.assertGreater(n, 5)

    def test_the_sentences_from_a_line_on(self):
        its = sentences_at(self.things, PLATO, 1, 0, most=9)
        self.assertEqual([x["opening"][:9] for x in its], ["ὁ λόγος ἐ", "καὶ λόγον", "ἔστιν ἀγα", "ὁ λόγος ἀ"])
        self.assertEqual(sentences_at(self.things, PLATO, 0, 0), [], "a heading isn't one")
        offers = KINDS["clauses"].offers(self.things, "Pl. Resp. 327a")
        self.assertEqual(len(offers), 4)

    def test_scanned_lines(self):
        """The marks are over their vowels, and the words are still the text's."""
        s = self.show({**LINES, "kind": "scan"})
        lines = [b for b in s.blocks if b.kind == "line"]
        self.assertEqual([b.text for b in lines], [p[3] for p in self.app.library.passages(HOMER)[:3]])
        line = "μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος"
        from scriptorium.texts.scansion import text_metres
        sc = text_metres([(0, "1.1", "l", line, [])] * 5, "grc", True, {}, (0, 5)).scan(0, line)
        its = marks_over(line, sc)
        self.assertEqual("".join(line[a:b] for a, b, _ in its), line)
        self.assertEqual(" ".join(" ".join(m) for *_, m in its if m), "– ⏑ ⏑ | – ⏑ ⏑ | – ‖ – | – ⏑ ⏑ | – ⏑ ⏑ | – ×")
        self.assertEqual([line[a:b] for a, b, m in its if m.strip("|‖")][:4], ["ῆ", "ι", "ἄ", "ει"])
        block = Block("line", 0, [Run(line[a:b], over=m) for a, b, m in its])
        self.assertIn("– ⏑ ⏑ | –", written([block]))
        self.assertIn("can be scanned here", self.text({"kind": "scan", "urn": PLATO, "from": [1, 0], "to": [1, 20],
                                                        "opening": "ὁ"}))

    def test_scanned_lines_of_a_play(self):
        """A speaker's name before a line doesn't put the words out of place."""
        s = self.show({"kind": "scan", "urn": MEDEA, "from": [1, 0], "to": [4, 40], "opening": "εἴθ’"})
        for r in (r for b in s.blocks for r in b.runs if r.at >= 0):
            self.assertEqual(s.quote.text[r.at:r.at + len(r.text)], r.text)

    def test_two_passages(self):
        a = {"urn": HOMER, "from": [1, 0], "to": [1, 40], "opening": "οὐλομένην"}
        b = {"urn": PLATO, "from": [1, 0], "to": [1, 90], "opening": "ὁ λόγος"}
        s = self.show(KINDS["pair"].of(a, b))
        self.assertIn("They share 1 word: λόγος", written(s.blocks))
        columns = s.blocks[0].columns
        lit = [[r for b in its for r in b.runs if r.back] for its in columns]
        self.assertEqual([[r.text for r in its] for its in lit], [["λόγον"], ["λόγος", "λόγον"]])
        self.assertEqual({r.back for its in lit for r in its}, {"#443808"})
        q, at = s.quoted(lit[1][0].at)
        self.assertEqual((q.urn, q.text[at:at + 5]), (PLATO, "λόγος"))
        self.assertGreater(lit[1][0].at, MANY - 1)
        other = KINDS["pair"].of(a, {"urn": CAESAR, "from": [0, 0], "to": [0, 90], "opening": "Gallia"})
        self.assertNotIn("share", self.text(other), "a Greek and a Latin one have no words in common to look for")
        [offer] = KINDS["pair"].offers(self.things, "Il. 1.1-2 and Pl. Resp. 327a")
        self.assertEqual(offer.name, "Homer, Iliad 1.1–2 and Plato, Republic 327a")
        for typed in ("Il. 1.1-2; Il. 1.3", "Il. 1.1-2, Il. 1.3", "Il. 1.1 & Il. 1.3"):
            self.assertEqual(len(KINDS["pair"].offers(self.things, typed)), 1, typed)
        swap = next(o for o in KINDS["pair"].options(self.things, offer.of) if o.name == "Swap them")
        self.assertEqual(self.show(swap.of).blocks[0].columns[0][0].text, "Plato, Republic 327a")

    def test_two_editions(self):
        of = {**LINES, "kind": "editions", "other": "x:other"}
        its = self.text(of)
        self.assertIn("1 place where they differ, and 1 more only in accents or spelling", its)
        self.assertIn("| 1\\.2 | οὐλομένην | ὀλομένην |", its)
        self.assertIn("Smith, 1900", its)
        self.assertIn("2 places", self.text({**of, "marks": True}))
        self.assertIn("same words", self.text({**of, "from": [3, 0], "to": [3, 20], "opening": "πολλὰ"}))
        self.assertEqual([o.about for o in KINDS["editions"].offers(self.things, "Il. 1.1-3")][:1], ["Beside Smith, 1900"])
        self.assertEqual(KINDS["editions"].offers(self.things, "Med. 1"), [])


class FindingTest(More):
    def test_a_search(self):
        of = KINDS["search"].of(Query("grc", (Part("λόγος"),)))
        its = self.text(of)
        self.assertIn("5 places in 2 texts", its)
        for said in ("**Homer, Iliad**", "1\\.2  μῆνιν ἄειδε θεὰ οὐλομένην, ἣ **λόγον** ἔθηκε, καὶ **λόγος** ἐστί.", "327a"):
            self.assertIn(said, its)
        self.assertIn("None of your Greek texts has the word ζζζ", self.text(KINDS["search"].of(Query("grc", (Part("ζζζ"),)))))
        offers = KINDS["search"].offers(self.things, "λόγος")
        self.assertEqual([(o.of, o.about) for o in offers][0], (of, "In any form · Greek"))
        self.assertEqual(len(KINDS["search"].offers(self.things, "ὁ λόγος")), 3)
        for bad in ("", "[1, 2]", '["xx", [["a", false, []]], "next", 1, false, ["", ""]]'):
            self.assertIsNone(shown(self.things, {"kind": "search", "query": bad}))

    def test_places_are_from_every_text(self):
        """With room for two, there's one from each text and not two from the first."""
        of = {**KINDS["search"].of(Query("grc", (Part("λόγος"),))), "most": 2}
        its = self.text(of)
        self.assertIn("Homer, Iliad", its)
        self.assertIn("Plato, Republic", its)

    def test_highlights_of_a_colour(self):
        fill(self.app)
        its = self.text(KINDS["highlights"].of("blue"))
        self.assertIn("Blue highlights", its)
        self.assertIn("the first verb and more", its)
        self.assertIsNone(shown(self.things, KINDS["highlights"].of("green")))
        self.assertIn("in Homer, Iliad", self.text(KINDS["highlights"].of(urn=HOMER)))
        self.assertEqual([o.name for o in KINDS["highlights"].offers(self.things, "")], ["Blue highlights", "Homer, Iliad"])

    def test_rare_words(self):
        its = self.show(KINDS["rare"].of(PLATO))
        self.assertTrue(its.title.startswith("Rare words: Plato, Republic"))
        heads = [row[1][0].text for b in its.blocks if b.kind == "table" for row in b.rows[1:]]
        mine, others = self.app.vocab.coverage(PLATO).counts, self.app.vocab.coverage(HOMER).counts
        self.assertNotIn("λόγος", heads, "the Iliad has it too")
        self.assertEqual({match_key(h) for h in heads} & {u[2:] for u in others}, set())
        self.assertLessEqual({match_key(h) for h in heads}, {u.split("|")[0][2:] for u in mine})
        self.assertIsNone(shown(self.things, KINDS["rare"].of(PLATO, "99")))

    def test_leaving_words_out(self):
        fill(self.app)
        of = KINDS["like"].of(["λόγος", "λέγω"])
        its = self.show(of)
        at = next(k for k in range(20) if (b := nodes.paragraph(its.blocks, k)) is not None and b.sense == "λέγω")
        out = nodes.options(self.things, of, its.blocks, at)
        self.assertEqual(out[0].name, "Leave “λέγω” out")
        self.assertNotIn("λέγω", self.text(out[0].of))

    def test_examples_of_a_rule(self):
        book = links.opened(self.app.dir, "smyth")
        its = [KINDS["examples"].of(s) for n in ("1824",
                                                 "1816") if (o := book.resolve(n)) is not None for s in book.searches(o)]
        for of in its:
            s = self.show(of)
            self.assertIn("Smyth", written(s.blocks))
            self.assertEqual(s.opens[0], "section")
        self.assertIsNone(shown(self.things, {"kind": "examples", "book": "smyth", "ref": "1824", "title": "nothing like it"}))


class KinTest(More):
    def test_principal_parts(self):
        """Every verb's are named; and those with all six are named as if it weren't known that there are six."""
        its = principal_parts.the_list()
        self.assertEqual([v for v in its.values() if any(not name for name, _ in principal_parts.named_parts(v[0]))], [])
        plain = [v for v in its.values() if len(v) == 6 and not any(". " in form for form in v)]
        self.assertGreater(len(plain), 200)
        for v in plain:
            self.assertEqual([name for name, _ in principal_parts.named_parts(v[0])], list(principal_parts.NAMES), v)
        self.assertEqual(principal_parts.named_parts("φοβέομαι"), [("Present", "φοβέομαι"), ("Future", "φοβήσομαι"),
                                                                   ("Perfect middle", "πεφόβημαι"), ("Aorist passive",
                                                                                                     "ἐφοβήθην")])
        self.assertIn(("Second aorist", "ἔστην"), principal_parts.named_parts("ἵστημι"))
        self.assertIn("| Aorist | ἔλαβον |", self.text(KINDS["parts"].of("λαμβάνω")))
        self.assertIsNone(shown(self.things, KINDS["parts"].of("λόγος")))

    def test_a_family(self):
        its = self.text(KINDS["family"].of("λόγος"))
        for said in ("**Comes from**", "● **λέγω**", "**Made from it**", "and ", "English relatives", "logic"):
            self.assertIn(said, its)
        of = {**KINDS["family"].of("λόγος"), "all": True}
        self.assertGreater(len(self.text(of)), 2 * len(its))
        less = self.text({**KINDS["family"].of("λόγος"), "without": ["λογίζομαι"]})
        self.assertNotIn("λογίζομαι", less)
        self.assertIn("λέγω", KINDS["family"].words(KINDS["family"].of("λόγος")))
        self.assertIsNone(shown(self.things, KINDS["family"].of("ζζζ")))

    def test_a_profile_counts_as_the_search_does(self):
        its = self.text(KINDS["profile"].of("λόγος"))
        self.assertIn("5 times in 2 of your 3 texts", its)
        self.assertIn("| Plato, Republic | 3 |", its)
        self.assertNotIn("Who uses it", self.text({**KINDS["profile"].of("λόγος"), "only": "forms"}))
        self.assertIn("isn’t in any of your texts", self.text(KINDS["profile"].of("μῦθος")))

    def test_words_that_are_mixed_up(self):
        a = self.app.store.get(self.app.store.add("λόγος", "word", "Mine"))
        b = self.app.store.get(self.app.store.add("λόχος", "ambush", "Mine"))
        s = self.show(KINDS["mixup"].of(a, b))
        lit = [[r.text for r in its[0].runs if r.back] for its in s.blocks[0].columns]
        self.assertEqual(lit, [["γ"], ["χ"]])
        self.assertIn("ambush", written(s.blocks))
        self.app.store.delete([b.id]) if hasattr(self.app.store, "delete") else self.app.store.db.execute(
            "DELETE FROM cards WHERE id = ?", (b.id,))
        self.assertIsNone(shown(self.things, KINDS["mixup"].of(a, b)))

    def test_meanings(self):
        self.assertEqual(senses("to be angry, rage (at); a sort of anger: wrath"), ["angry", "rage", "anger", "wrath"])
        self.assertEqual(senses("λόγος, speech"), ["speech"])
        lang = Meanings(self.app.lexicon.part("grc").path, "grc", folder=self.app.dir)
        self.assertEqual(lang.like("ζζζ"), [])
        for word in lang.heads.values():
            its = lang.like(word)
            self.assertNotIn(word, [x.word for x in its])
            self.assertTrue(all(.1 < x.alike <= 1 for x in its))


class ManuscriptTest(More):
    def setUp(self):
        super().setUp()
        from scriptorium.manuscripts import catalogue
        p = mock.patch.object(catalogue.shared(), "of", lambda urn: [PAGE] if urn == HOMER else [])
        p.start()
        self.addCleanup(p.stop)

    def test_a_page(self):
        """Its picture is put among the notes', and it isn't fetched again."""
        of = KINDS["page"].of(HOMER, PAGE["manifest"], "c2")
        s = self.show(of)
        self.assertEqual((s.title, s.keep["file"], s.keep["canvas"]), ("Venetus A 2r", "Venetus A 2r.png", "c2"))
        self.assertIn("The library · CC BY", written(s.blocks))
        with mock.patch.object(self.its, "page_picture", side_effect=AssertionError):
            again = self.show({**of, **s.keep})
        self.assertEqual((again.title, written(again.blocks)), (s.title, written(s.blocks)))
        with mock.patch.object(self.its, "page_picture", return_value="The page isn't on this computer yet."):
            self.assertIn("Get it", self.text(of))
        self.assertIsNone(shown(self.things, {**of, "manifest": "https://elsewhere.example/"}), "only what's in the list")
        self.assertIn("Venetus A, Homer, Iliad 1.1", [o.name for o in KINDS["page"].offers(self.things, "Il. 1.1")])

    def test_what_you_read(self):
        page = (HOMER, PAGE["manifest"], "c3")
        PageReadings(self.app.store).keep(page, "μηνιν αειδε θεα ουλομενην η λογων εθηκε")
        its = self.text(KINDS["read"].of(page))
        self.assertIn("What you read: Venetus A 3r", its)
        self.assertIn("letters are as they’re printed", its)
        self.assertIn("λογων for λόγον", its)
        [offer] = KINDS["read"].offers(self.things, "αειδε")
        self.assertEqual((offer.name, offer.of), ("Homer, Iliad, Venetus A", KINDS["read"].of(page)))
        PageReadings(self.app.store).keep(page, "")
        self.assertIsNone(shown(self.things, KINDS["read"].of(page)))


class ProgressTest(More):
    def test_by_when(self):
        today = date(2026, 12, 24)                      # a Thursday
        for typed, rest, by in (("Iliad 1 by 1 March", "Iliad 1", date(2027, 3, 1)), ("Iliad 1 by March 1", "Iliad 1",
                                                                                      date(2027, 3, 1)),
                                ("Iliad by 2027-02-03", "Iliad", date(2027, 2, 3)), ("Iliad 1 in 3 weeks", "Iliad 1",
                                                                                     date(2027, 1, 14)),
                                ("Iliad in a month", "Iliad", date(2027, 1, 23)), ("Iliad by Friday", "Iliad",
                                                                                   date(2026, 12, 25)),
                                ("Iliad by Thursday", "Iliad", date(2026, 12, 31)), ("Iliad by the end of February",
                                                                                     "Iliad", date(2027, 2, 28)),
                                ("Iliad by 31 December", "Iliad", date(2026, 12, 31)), ("Iliad by 5th May 2028", "Iliad",
                                                                                        date(2028, 5, 5)),
                                ("Iliad", "Iliad", None), ("Iliad by 40 March", "Iliad", None), ("Iliad by nonsense",
                                                                                                 "Iliad", None),
                                ("Iliad by 31 February", "Iliad", None)):
            self.assertEqual(by_when(typed, today), (rest, by), typed)

    def test_a_goal(self):
        lib = self.app.library
        of = KINDS["goal"].of(HOMER, by=date.today() + timedelta(days=10))
        words = lib.work(HOMER)["n_tokens"]
        its = self.text(of)
        self.assertIn(f"about {words} words to go", its)
        self.assertIn("10 days left", its)
        self.app.reading.add(HOMER, "Iliad", "1.1–4", 90, words // 2)
        self.app.reading.add(HOMER, "Iliad", "1.1–4", 90, words // 2, time.time() - 3 * 86400)
        done = KINDS["goal"]._progress(self.things, HOMER, "")
        self.assertAlmostEqual(done[0], words // 2 / words, msg="a page read twice counts once")
        self.assertIn("At that pace", self.text(of))
        rows = lib.passages(HOMER)
        self.app.finished.mark(lib.work(HOMER) | {"urn": HOMER}, rows, 0, len(rows) - 1)
        self.assertIn("You’ve read it", self.text(of))
        self.assertIn("The day was", self.text({"kind": "goal", "urn": PLATO, "by": "2020-01-01"}))
        for bad in ({"by": "soon"}, {"part": "9"}, {"urn": "x"}):
            self.assertIsNone(shown(self.things, {**of, **bad}))

    def test_your_week(self):
        fill(self.app)
        its = self.text(KINDS["week"].of())
        self.assertIn("40 words read", its)
        then = self.text(KINDS["week"].of(time.time() - 60 * 86400))
        self.assertIn("Nothing in the reading log", then)

    def test_an_exercise(self):
        x = next(x for x in exercises.exercises("grc") if len(x.answers) == 1 and x.given)
        of = KINDS["exercise"].of("grc", x.id)
        its = self.text(of)
        self.assertIn("Double-click here to write", its)
        self.assertNotIn(x.answers[0], its)
        self.assertIn("That’s it.", self.text({**of, "answer": x.answers[0]}))
        self.assertIn("needn’t be wrong", self.text({**of, "answer": "λόγος"}))
        self.assertIn(x.answers[0], self.text({**of, "told": True}).replace("\\", ""))
        after = next(o for o in KINDS["exercise"].options(self.things, of) if o.name == "Another like it")
        self.assertNotEqual(after.of["id"], x.id)
        self.assertIsNone(shown(self.things, {**of, "id": "c999999"}))

    def test_letters(self):
        for lang, alphabet in ALPHABETS.items():
            for letter in alphabet.letters():
                self.assertIn(letter.name, self.text(KINDS["letter"].of(lang, letter.key)).replace("\\", ""))

    def test_what_to_read_next(self):
        self.assertIn("once you know 100 words. You know 0", self.text(KINDS["next"].of("grc")))


class WaitingTest(More):
    """What's still being worked out."""

    def test_while_it_is(self):
        for error, said in ((NotYet(), "Searching"), (Failed("no network"), "just now: no network")):
            with mock.patch.object(self.its, "later", side_effect=error):
                s = shown(self.things, KINDS["search"].of(Query("grc", (Part("λόγος"),))))
                self.assertTrue(s.waiting)
                self.assertIn(said, written(s.blocks))
                self.assertEqual(nodes.options(self.things, {"kind": "like", "words": ["λόγος"]}), [])

    def test_any_nonsense(self):
        """What a stranger's graph says of these: nothing goes wrong."""
        fill(self.app)
        rng = random.Random(8)
        good = [{**LINES, "kind": "scan"}, sentences_at(self.things, HOMER, 0, 0)[0] | {"tokens": [["μῆνιν", 0, "X", "d", 1]]},
                KINDS["pair"].of(LINES, LINES), {**LINES, "kind": "editions", "other": "x:other"},
                KINDS["search"].of(Query("grc", (Part("λόγος"),))), KINDS["highlights"].of("blue", HOMER),
                KINDS["rare"].of(PLATO),
                KINDS["parts"].of("λαμβάνω"), KINDS["family"].of("λόγος"), KINDS["profile"].of("λόγος"),
                KINDS["like"].of(["λόγος", "λέγω"]), KINDS["letter"].of("grc", "alpha"), KINDS["week"].of(1e9),
                KINDS["goal"].of(HOMER, by=date.today()), KINDS["next"].of("la"), KINDS["exercise"].of("grc", "c1"),
                KINDS["page"].of(HOMER, "m", "c", (0, 3)), KINDS["read"].of((HOMER, "m", "c")),
                KINDS["across"].of("λόγος", "verbum"), KINDS["counterpart"].of(rules()[0])]
        self.assertEqual({of["kind"] for of in good} | {"mixup", "examples"} | set(FIRST) | WORKING, set(KINDS),
                         "no kind is left out")
        junk = (None, True, -1, 10 ** 20, 1.5, "", "ζ", [], [1], [[1, 2, 3]], {}, {"a": 1}, "x" * 3000, [None, None],
                ["λόγος"] * 60, "\x00")
        for _ in range(1500):
            of = json.loads(json.dumps(rng.choice(good)))
            for _ in range(rng.randint(1, 3)):
                at = of
                key = rng.choice([*of, "most", "only", "without", "tokens", "at", "marks", "answer", "part"])
                if isinstance(at.get(key), dict) and rng.random() < .7:
                    at, key = at[key], rng.choice(list(at[key]) or ["x"])
                at[key] = rng.choice(junk)
            s = shown(self.things, of)
            if s is not None:
                written(s.blocks)
                parse(written(s.blocks))
                nodes.options(self.things, of, s.blocks, rng.randrange(9))


if __name__ == "__main__":
    unittest.main()
