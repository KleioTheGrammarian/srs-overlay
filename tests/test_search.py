"""Searching the texts for several words at once (texts/search.py), and what the words of a text are taken as
(texts/parsed.py), against a small made-up library in a temporary folder: no real library or cards are read or written.

Run with:  python -m unittest tests.test_search -v
"""
import itertools
import os
import random
import tempfile
import threading
import unittest

from scriptorium.lang.languages import match_key
from scriptorium.lang.parses import can_ask, describe_asked, parse_is
from scriptorium.texts import search
from scriptorium.texts.library import Library
from scriptorium.texts.parsed import Fixes, Parsed, Read
from scriptorium.texts.search import Part, Query
from tests.test_concordance import make_library

PLATO, HOMER, CAESAR = ("urn:cts:greekLit:tlg0059.tlg030", "urn:cts:greekLit:tlg0012.tlg001",
                        "urn:cts:latinLit:phi0448.phi001")
WORDS = {"λόγος": ("λόγος", "NOUN", "Case=Nom|Gender=Masc|Number=Sing"), "λόγον": ("λόγος", "NOUN", "Case=Acc|Gender=Masc|Number=Sing"),
         "λόγου": ("λόγος", "NOUN", "Case=Gen|Gender=Masc|Number=Sing"),
         "λέγει": ("λέγω", "VERB", "Mood=Ind|Number=Sing|Person=3|Tense=Pres|VerbForm=Fin|Voice=Act"),
         "λέγῃ": ("λέγω", "VERB", "Mood=Sub|Number=Sing|Person=3|Tense=Pres|VerbForm=Fin|Voice=Act"),
         "ἐλέχθη": ("λέγω", "VERB", "Aspect=Perf|Mood=Ind|Number=Sing|Person=3|Tense=Past|VerbForm=Fin|Voice=Pass"),
         "λεχθέν": ("λέγω", "VERB", "Aspect=Perf|Case=Nom|Gender=Neut|Number=Sing|Tense=Past|VerbForm=Part|Voice=Pass"),
         "μὴ": ("μή", "ADV", ""), "ὁ": ("ὁ", "DET", "Case=Nom|Gender=Masc|Number=Sing"),
         "εἰμι": ("εἰμί", "VERB", ""), "εἶμι": ("εἶμι", "VERB", ""), "Σωκράτης": ("Σωκράτης", "PROPN", "Case=Nom|Number=Sing"),
         "ut": ("ut", "SCONJ", ""), "veniat": ("veniō", "VERB", "Mood=Sub|Number=Sing|Person=3|Tense=Pres|VerbForm=Fin|Voice=Act"),
         "venit": ("veniō", "VERB", "Aspect=Perf|Mood=Ind|Number=Sing|Person=3|Tense=Past|VerbForm=Fin|Voice=Act"),
         "ad": ("ad", "ADP", "Case=Acc"), "urbem": ("urbs", "NOUN", "Case=Acc|Gender=Fem|Number=Sing")}
LONG = "μὴ " + "ἀγαθὸς " * 60 + "λέγῃ."
TEXTS = {
    PLATO: ("Plato", "Republic", [
        ("", "h", "ΠΟΛΙΤΕΙΑ λόγος"),
        ("327a", "p", "ὁ λόγος καλός. μὴ τὸν λόγον λέγῃ ὁ Σωκράτης. λέγει λόγου λόγος"),
        ("327b", "p", "οὐκ ἀγαθός. ἐλέχθη λόγος. μὴ λέγει."),
        ("327c", "p", LONG),
        ("328a", "p", "λέγει ὁ λόγος ὁ λόγος λέγει.")]),
    HOMER: ("Homer", "Iliad", [
        ("1.1", "l", "μῆνιν μὴ θεὰ"),
        ("1.2", "l", "λέγῃ, ἣ λόγον ἔθηκε."),
        ("", "sp", "Ζεύς"),
        ("1.3", "l", "λέγῃ λόγος εἰμι εἶμι")]),
    CAESAR: ("Caesar", "De bello Gallico", [("1.1.1", "p", "Orat ut ad urbem veniat. Orat ut dux. Caesar ad urbem venit ut Aul. Gallus.")]),
}
SUB = (("mood", "Sub"),)


class Base(unittest.TestCase):
    TEXTS = TEXTS

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "library.db")
        make_library(self.path, self.TEXTS, [(PLATO, 1, 15, "327aa")] if self.TEXTS is TEXTS else [], WORDS)
        self.lib = Library(self.path)
        self.addCleanup(lambda: self.lib.db.close())

    def parsed(self, lang, fixes=Fixes()):
        return Parsed(lang, self.lib.lemmas(), self.lib.morphs(), None, fixes)

    def find(self, *parts, lang="grc", near="sentence", words=10, ordered=False, fixes=Fixes(), **kw):
        q = Query(lang, tuple(p if isinstance(p, Part) else Part(p) for p in parts), near, words, ordered)
        return list(search.find(self.path, q, self.parsed(lang, fixes), **kw))

    def shown(self, *parts, **kw):
        return [e[1].text() for e in self.find(*parts, **kw) if e[0] == "place"]


class FindTest(Base):
    def test_every_form_of_a_word(self):
        self.assertEqual(self.shown("λόγος", urns=[PLATO]), [
            "ὁ [λόγος] καλός.", "μὴ τὸν [λόγον] λέγῃ ὁ Σωκράτης.", "λέγει [λόγου] [λόγος] οὐκ ἀγαθός.", "ἐλέχθη [λόγος].",
            "λέγει ὁ [λόγος] ὁ [λόγος] λέγει."])
        works = [e[1:] for e in self.find("λόγος") if e[0] == "work"]
        self.assertEqual(works, [(HOMER, 2), (PLATO, 7)])               # (by author; not the heading's)

    def test_the_word_can_be_typed_as_a_form_or_without_accents(self):
        for typed in ("λογου", "λόγον", "logos", " λογοσ "):
            with self.subTest(typed):
                self.assertEqual(len(self.shown(typed, urns=[PLATO])), 5)
        self.assertEqual(self.shown("εἰμί"), ["λέγῃ λόγος [εἰμι] εἶμι"])        # with accents, just that word
        self.assertEqual(self.shown("ειμι"), ["λέγῃ λόγος [εἰμι] [εἶμι]"])      # without, either
        with self.assertRaises(search.Unknown):
            self.find("ξξξ")

    def test_a_form_as_typed_and_with_a_star(self):
        self.assertEqual(self.shown(Part("λόγον", True)), ["μῆνιν μὴ θεὰ λέγῃ, ἣ [λόγον] ἔθηκε.", "μὴ τὸν [λόγον] λέγῃ ὁ Σωκράτης."])
        self.assertEqual(len(self.shown(Part("λογο*", True), urns=[PLATO])), 5)
        self.assertEqual(self.shown(Part("*εχθη", True)), ["[ἐλέχθη] λόγος."])
        self.assertEqual(self.shown(Part("ξ*", True)), [])
        self.assertEqual(self.shown(Part("ε*μι", True)), ["λέγῃ λόγος [εἰμι] [εἶμι]"])
        self.assertEqual(self.shown(Part("*εῖμι", True)), [])                   # (there's no such accent on it)

    def test_a_last_sigma_is_no_accent(self):
        for typed in ("λογος", "λογοσ", "logos"):
            self.assertEqual(len(self.shown(Part(typed, True), urns=[PLATO])), 4, typed)
        self.assertEqual(self.shown(Part("*ης", True)), ["μὴ τὸν λόγον λέγῃ ὁ [Σωκράτης]."])
        self.assertEqual(len(self.shown(Part("*ος", True), urns=[HOMER, PLATO])), len(self.shown(Part("*οσ", True))))
        self.assertIn("λέγει ὁ [λόγος] ὁ [λόγος] λέγει.", self.shown(Part("*γος", True)))
        self.assertIn("λέγει ὁ [λόγος] ὁ [λόγος] λέγει.", self.shown(Part("*όγος", True)))
        self.assertEqual(self.shown(Part("*ώγος", True)), [])
        looks = search.pattern("πρόσ*ε")                               # a sigma before a star isn't a last one
        self.assertTrue(looks("πρόσθε") and not looks("προσθέ"))

    def test_a_parse(self):
        self.assertEqual(self.shown(Part("λέγω", asked=(("voice", "Pass"),))), ["[ἐλέχθη] λόγος."])
        self.assertEqual(self.shown(Part(asked=(("tense", "aorist"), ("mood", "Ind")))), ["[ἐλέχθη] λόγος."])
        self.assertEqual(len(self.shown(Part(asked=(("pos", "PROPN"),)))), 1)
        self.assertEqual(self.shown(Part("ad", asked=(("case", "Acc"),)), lang="la"), [])   # ad has no case itself

    def test_near_each_other(self):
        sub = Part(asked=SUB)
        two = "μὴ τὸν λόγον λέγῃ ὁ Σωκράτης."
        across = "μῆνιν [μὴ] θεὰ [λέγῃ], ἣ λόγον ἔθηκε."                        # over the end of a line, not past a speaker
        far = "[μὴ] " + "ἀγαθὸς " * 60 + "[λέγῃ]."
        marked = two.replace("μὴ", "[μὴ]").replace("λέγῃ", "[λέγῃ]")
        self.assertEqual(self.shown("μή", sub), [across, marked, far])
        self.assertEqual(self.shown("μή", sub, near="within", words=3), [across, marked])
        self.assertEqual(self.shown("μή", sub, near="within", words=2), [across])
        self.assertEqual(self.shown("μή", sub, near="next"), [])
        self.assertEqual(self.shown(sub, Part("λόγον", True), near="next"), [
            two.replace("λόγον λέγῃ", "[λόγον] [λέγῃ]")])
        self.assertEqual(self.shown(sub, Part("λόγον", True), near="next", ordered=True), [])
        self.assertEqual(self.shown("ut", sub, lang="la"), ["Orat [ut] ad urbem [veniat]."])

    def test_the_same_word_twice_has_to_be_there_twice(self):
        self.assertEqual(self.shown("λόγος", "λόγος", near="next"), ["λέγει [λόγου] [λόγος] οὐκ ἀγαθός."])
        self.assertEqual(self.shown("ὁ", "λόγος", "ὁ", near="next", ordered=True), ["λέγει [ὁ] [λόγος] [ὁ] λόγος λέγει."])

    def test_the_nearest_ones_are_shown_and_each_first_word_counts(self):
        its = self.find("λέγω", "ὁ", urns=[PLATO], near="within", words=1)
        self.assertEqual([e[1].text() for e in its if e[0] == "place"],
                         ["μὴ τὸν λόγον [λέγῃ] [ὁ] Σωκράτης.", "[λέγει] [ὁ] λόγος ὁ λόγος λέγει."])
        its = self.find("λέγω", "ὁ", urns=[PLATO])
        self.assertEqual(its[-2][1].text(), "[λέγει] [ὁ] λόγος [ὁ] λόγος [λέγει].")
        self.assertEqual(its[-1], ("work", PLATO, 3))

    def test_where_it_is(self):
        place = next(e[1] for e in self.find("μή", Part(asked=SUB), urns=[PLATO], near="within") if e[0] == "place")
        self.assertEqual((place.pidx, place.start, place.form, place.cite), (1, 15, "μὴ", "327aa"))

    def test_the_limit(self):
        for parts in (("λόγος",), ("λόγος", "ὁ")):
            every, some = self.find(*parts), self.find(*parts, limit=1)
            self.assertEqual([e for e in every if e[0] == "work"], [e for e in some if e[0] == "work"])
            self.assertEqual((len([e for e in some if e[0] == "place"]), some[-1]), (1, ("more",)))

    def test_it_stops(self):
        stop = threading.Event()
        stop.set()
        self.assertEqual(self.find("λόγος", stop=stop), [])

    def test_your_headwords_count(self):
        k = match_key
        everywhere = Fixes(heads={(k("λέγει"), k("λέγω")): ("λόγος", "NOUN")})
        self.assertIn("μὴ [λέγει].", self.shown("λόγος", fixes=everywhere))
        self.assertNotIn("μὴ [λέγει].", self.shown("λέγω", fixes=everywhere))
        self.assertEqual(len(self.shown("ξένος", fixes=Fixes(heads={(k("λέγει"), k("λέγω")): ("ξένος", "NOUN")}))), 3)
        here = Fixes(heads_here={(PLATO, 1, 15): ("λόγος", "NOUN")})
        self.assertIn("[μὴ] τὸν [λόγον] λέγῃ ὁ Σωκράτης.", self.shown("λόγος", fixes=here))

    def test_your_parses_count(self):
        k, ind = match_key, WORDS["λέγει"][2]
        sub = ind.replace("Ind", "Sub")
        everywhere = Fixes(parses={(k("λέγει"), k("λέγω"), "VERB", ind): ("VERB", sub)})
        self.assertIn("[μὴ] [λέγει].", self.shown("μή", Part(asked=SUB), fixes=everywhere))
        start = TEXTS[PLATO][2][2][2].index("λέγει")
        here = Fixes(parses_here={(PLATO, 2, start): ("VERB", sub, k("λέγω"))})
        self.assertIn("[μὴ] [λέγει].", self.shown("μή", Part(asked=SUB), fixes=here))
        self.assertEqual(len(self.shown(Part(asked=SUB), fixes=here)), 5)


def made_up_lines(rng, n: int) -> list[list[str]]:
    """Lines of words in no order, some with a mark after them."""
    forms = ["λόγος", "λόγον", "λόγου", "λέγει", "λέγῃ", "ἐλέχθη", "μὴ", "ὁ", "ἀγαθός", "Σωκράτης"]
    return [[rng.choice(forms) + rng.choice(["", "", "", "", ",", ".", "·"]) for _ in range(rng.randint(3, 9))]
            for _ in range(n)]


class SameAsCountingTest(Base):
    """The search against the plainest way there is: every word of every sentence tried for every part."""
    LINES = made_up_lines(random.Random(7), 160)
    TEXTS = {HOMER: ("Homer", "Iliad", [(f"1.{i}", "l", " ".join(w)) for i, w in enumerate(LINES[:80])]),
             PLATO: ("Plato", "Crito", [(f"{i}", "p", " ".join(" ".join(w) for w in its)) for i, its in
                                       enumerate(zip(*[iter(LINES[80:])] * 8))])}
    PARTS = {Part("λόγος"): lambda w: w.startswith("λόγο"), Part("λέγω"): lambda w: w in ("λέγει", "λέγῃ", "ἐλέχθη"),
             Part("μή"): lambda w: w == "μὴ", Part("λ*ει", True): lambda w: w == "λέγει",
             Part(asked=SUB): lambda w: w == "λέγῃ", Part(asked=(("case", "Nom"),)): lambda w: w in ("λόγος", "ὁ", "Σωκράτης"),
             Part("ὁ"): lambda w: w == "ὁ"}

    def count(self, urn, parts, most, ordered):
        words = " ".join(t for _, _, t in self.TEXTS[urn][2]).split()
        n, sentence = 0, []
        for w in words + ["."]:
            sentence.append(w.rstrip(",.·"))
            if w[-1] == ".":                    # (a raised dot doesn't end one)
                for i, a in enumerate(sentence):
                    n += self.PARTS[parts[0]](a) and any(
                        len({i, *rest}) == len(parts) and max(i, *rest) - min(i, *rest) <= most
                        and (not ordered or list((i, *rest)) == sorted((i, *rest)))
                        and all(self.PARTS[p](sentence[j]) for p, j in zip(parts[1:], rest))
                        for rest in itertools.product(range(len(sentence)), repeat=len(parts) - 1))
                sentence = []
        return n

    def test_the_same(self):
        rng = random.Random(3)
        for _ in range(60):
            parts = [rng.choice(list(self.PARTS)) for _ in range(rng.choice([2, 2, 3]))]
            near, words, ordered = rng.choice(search.NEAR), rng.randint(1, 6), rng.random() < 0.5
            most = {"next": len(parts) - 1, "within": words, "sentence": 999}[near]
            found = {e[1]: e[2] for e in self.find(*parts, near=near, words=words, ordered=ordered) if e[0] == "work"}
            with self.subTest(parts=parts, near=near, words=words, ordered=ordered):
                self.assertEqual({u: found.get(u, 0) for u in self.TEXTS},
                                 {u: self.count(u, parts, most, ordered) for u in self.TEXTS})


class QueryTest(unittest.TestCase):
    Q = Query("la", (Part("ut"), Part("", False, SUB)), "within", 10, True, ("author", "Caesar"))

    def test_it_can_be_saved(self):
        self.assertEqual(search.from_text(self.Q.text()), self.Q)
        for bad in ("", "[]", "{}", '["xx",[["ut",false,[]]],"within",10,false,["",""]]', '["la",[],"within",10,false,["",""]]'):
            self.assertIsNone(search.from_text(bad))

    def test_it_is_said_in_words(self):
        self.assertEqual(self.Q.said(), "ut + any subjunctive form, within 10 words, in this order")
        self.assertEqual(Query("grc", (Part("*βαλε", True, (("person", "3"),)),)).said(), "“*βαλε”, 3rd")
        self.assertEqual(Query("grc", (Part("", False, (("pos", "NOUN"), ("case", "Gen"))),)).said(), "any genitive noun")


class ParseTest(unittest.TestCase):
    def test_what_can_be_asked(self):
        greek, latin = can_ask("grc"), can_ask("la")
        self.assertIn("aorist", greek["tense"])
        self.assertNotIn("aorist", latin["tense"])
        self.assertIn("future perfect", latin["tense"])
        self.assertEqual((latin["case"]["Abl"], greek["mood"]["Opt"], latin["mood"]["Sup"]), ("ablative", "optative", "supine"))
        self.assertNotIn("Mid", latin["voice"])

    def test_whether_a_parse_is_it(self):
        aorist = "Aspect=Perf|Mood=Ind|Number=Sing|Person=3|Tense=Past|Voice=Mid"
        for asked, yes in (({"tense": "aorist"}, True), ({"tense": "imperfect"}, False), ({"mood": "Ind"}, True),
                           ({"mood": "Inf"}, False), ({"voice": "Mid"}, True), ({"voice": "Pass"}, False),
                           ({"pos": "VERB", "person": "3", "number": "Sing"}, True), ({"pos": "NOUN"}, False)):
            with self.subTest(asked):
                self.assertEqual(parse_is("VERB", aorist, asked, "grc"), yes)
        self.assertTrue(parse_is("VERB", aorist, {"tense": "perfect"}, "la"))
        self.assertTrue(parse_is("VERB", "Tense=Pres|Voice=MidPass", {"voice": "Pass"}, "grc"))
        self.assertTrue(parse_is("ADJ", "Case=Nom|Gender=Fem,Masc", {"gender": "Masc"}, "la"))
        self.assertFalse(parse_is("ADP", "Case=Acc", {"case": "Acc"}, "la"))
        self.assertTrue(parse_is("DET", "Case=Acc", {"pos": "ADJ"}, "la"))
        self.assertEqual(describe_asked({"case": "Gen", "pos": "NOUN", "number": "Sing"}, "la"), "singular genitive noun")

    def test_a_parse_for_a_form_of_another_headword_is_left_out(self):
        fixes = Fixes(parses_here={("u", 1, 0): ("NOUN", "Case=Gen", "abc")})
        parsed = Parsed("la", {1: ("abc", "abc", "NOUN"), 2: ("xyz", "xyz", "NOUN")}, {1: ("NOUN", "Case=Dat")}, None, fixes)
        self.assertEqual(parsed.word("abci", 1, 1, "u", 1, 0), Read("abc", "abc", "NOUN", "Case=Gen", "", "here"))
        self.assertEqual(parsed.word("xyzi", 2, 1, "u", 1, 0).feats, "Case=Dat")
        self.assertEqual(parsed.word("abci", 1, 1, "u", 1, 9).feats, "Case=Dat")


if __name__ == "__main__":
    unittest.main()
