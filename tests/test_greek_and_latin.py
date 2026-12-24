"""What Greek and Latin have to do with each other, without a window: the lists written by hand (resources/greek_latin), loans and
how their sounds changed, the words you half know, forms side by side, matching pairs and comparing a verse, and the two nodes.

Run with:  python -m unittest tests.test_greek_and_latin -v"""
import json
import random
import re
import unittest

from scriptorium.forms.beside import SUGGESTED, beside
from scriptorium.importing import vulgate
from scriptorium.lang.languages import bare, lang_of, match_key
from scriptorium.notebook.nodes import KINDS, shown
from scriptorium.notebook.nodes.growing import growths
from scriptorium.notebook.graph import APP
from scriptorium.texts import greek_and_latin, profiles
from scriptorium.texts.across import FROM_GREEK, FROM_LATIN, IN_A_BOOK, KIN, SIDES, WORD, Across
from scriptorium.texts.greek_and_latin import changes, half_known, lookalikes, models, models_of, related, rules, rules_of
from scriptorium.texts.pair_drill import Pair, Round, compare, pick_verse, usual_pairs
from tests.test_notebook_nodes import NodesTest

NUMBER = re.compile(r"[1-9]\d*(-[1-9]\d*)?")


class ListsTest(unittest.TestCase):
    """The lists written by hand, as they're shipped."""
    @classmethod
    def setUpClass(cls):
        cls.across = Across()

    @classmethod
    def tearDownClass(cls):
        cls.across.close()

    def test_the_rules(self):
        its = rules()
        self.assertGreater(len(its), 150)
        self.assertEqual(len({r.name for r in its}), len(its))
        for r in its:
            for book, last in (("smyth", 3048), ("ag", 644)):
                ref = r.ref(book)
                self.assertRegex(ref, f"^{NUMBER.pattern}$", r.name)
                a, _, b = ref.partition("-")
                self.assertTrue(int(a) <= int(b or a) <= last, r)
                self.assertTrue(r.holds(book, a) and r.holds(book, b or a), r)
        self.assertEqual(its[0].ref("another"), "")

    def test_a_section_s_rules(self):
        first = rules_of("ag", "419")[0]
        self.assertEqual((first.name, first.label("smyth"), first.label("ag")),
                         ("Genitive absolute and ablative absolute", "§§ 2070–2075", "§§ 419–420"))
        self.assertIn(first, rules_of("smyth", "2072"))
        self.assertIn(first, rules_of("smyth", "2072 a"))                   # (a part of it)
        self.assertEqual(rules_of("smyth", ""), [])
        self.assertEqual(rules_of("ag", "99999"), [])
        for book in ("smyth", "ag"):                                        # those of a few sections come first
            for r in rules():
                its = [x.ref(book).split("-") for x in rules_of(book, r.ref(book).partition("-")[0])]
                widths = [(int(x[-1]) - int(x[0])) // 10 for x in its]
                self.assertEqual(widths, sorted(widths))

    def test_the_models(self):
        """Each is of two texts that the catalogue has, a Latin and a Greek one."""
        self.assertGreater(len(models()), 40)
        for m in models():
            self.assertTrue(m.latin.startswith("urn:cts:latinLit:") and m.greek.startswith("urn:cts:greekLit:"), m)
            for lang in SIDES:
                urn, place = m.side(lang)
                self.assertIsNotNone(profiles.names_of(urn), urn)
                self.assertLessEqual(len(place), 2)
                self.assertIn(m, models_of(urn))
            self.assertTrue(m.title and m.note, m)
        self.assertEqual(models_of("urn:cts:latinLit:none"), [])

    def test_the_lookalikes(self):
        """Both are words, and none is among the pairs of one origin, or the loans."""
        for x in lookalikes():
            self.assertEqual((lang_of(x.greek), lang_of(x.latin)), ("grc", "la"))
            word = self.across.word(x.greek)
            self.assertIsNotNone(word, x)
            link = next((l for l in self.across.links(word, unsure=True) if l.word.key == match_key(x.latin)), None)
            self.assertFalse(link and link.how & (KIN | FROM_GREEK | FROM_LATIN), x)
            self.assertGreater(len(x.why), 10)
        self.assertIn(("θεός", "deus"), [(x.greek, x.latin) for x in lookalikes()])


class WordsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.across = Across()

    @classmethod
    def tearDownClass(cls):
        cls.across.close()

    def changed(self, greek: str, latin: str) -> list[str]:
        return [f"{c.greek} {c.latin}" for c in changes(greek, latin)]

    def test_how_sounds_changed(self):
        self.assertEqual(self.changed("φιλόσοφος", "philosophus"), ["φ ph", "-ος -us"])
        self.assertEqual(self.changed("θέατρον", "theātrum"), ["θ th", "-ον -um"])
        self.assertEqual(self.changed("πορφύρα", "purpura"), ["φ p", "υ u"])        # (an old loan)
        self.assertEqual(self.changed("ποιητής", "poēta"), ["-ης -a"])
        self.assertEqual(self.changed("ἱστορία", "historia"), ["ʽ h"])
        self.assertEqual(self.changed("ῥήτωρ", "rhētor"), ["ῥ rh"])
        self.assertIn("γκ nc", self.changed("ἄγκυρα", "ancora"))
        self.assertIn("υ y", self.changed("τύραννος", "tyrannus"))
        self.assertNotIn("υ y", self.changed("αὔρα", "aura"))                       # (αυ is a sound of its own)
        self.assertEqual(changes("λύω", "luō"), changes("λύω", "luō"))
        for greek, latin in (("", ""), ("ὁ", "a"), ("λόγος", ""), ("", "verbum")):
            changes(greek, latin)

    def test_a_text_s_loans(self):
        counts = {"L:barbarus": 42, "L:opus": 64, "L:hora": 17, "L:arma": 9, "L:malum": 30, "barbarum": 3}
        its = related(self.across, "la", counts, FROM_GREEK, "L:{}".format)
        self.assertEqual([(t.word, t.other, t.times) for t in its], [("barbarus", "βάρβαρος", 42), ("hōra", "ὥρα", 17)])

    def test_a_word_s_letters_can_be_another_s(self):
        """opus is work, not Opūs, the town; a loan is said of the one, and the dictionary shows which."""
        self.assertNotIn("opus", {head for _, head, _ in self.across.marked("la", FROM_GREEK)})
        greek = self.across.word("Ὀποῦς")
        link = next(x for x in self.across.links(greek) if x.word.head == "opus")
        self.assertEqual(link.spelled, "Opūs")
        self.assertIn("town", link.said["gl"])
        self.assertIn("poēta", {head for _, head, _ in self.across.marked("la", FROM_GREEK)})

    def test_neither_took_it_from_the_other(self):
        for greek, latin in (("γένος", "genus"), ("πατήρ", "pater"), ("φέρω", "ferō")):
            link = next(x for x in self.across.links(self.across.word(greek)) if x.word.head == latin)
            self.assertTrue(link.how & KIN and not link.how & (FROM_GREEK | FROM_LATIN), greek)

    def test_what_you_half_know(self):
        known = {match_key(w): 3 for w in ("πατήρ", "φιλοσοφία", "λόγος")} | {match_key("μήτηρ"): 1, match_key("pater"): 1}
        its = {h.word: h for h in half_known(self.across, "la", lambda key: known.get(key, 0))}
        self.assertEqual((its["philosophia"].by, its["philosophia"].how), ("φιλοσοφία", "Latin took it from Greek"))
        self.assertNotIn("pater", its)                                          # (it's in your cards)
        self.assertNotIn("māter", its)                                          # (μήτηρ is only just begun)
        self.assertEqual(half_known(self.across, "la", lambda key: 0), [])
        back = half_known(self.across, "grc", lambda key: 4 * (key == "pater"))
        self.assertEqual([h.word for h in back][:1], ["πατήρ"])

    def test_the_usual_pairs(self):
        its = usual_pairs(self.across)
        self.assertGreater(len(its), 1500)
        self.assertEqual(len({(p.greek, p.latin) for p in its}), len(its))
        for p in its:
            self.assertTrue(lang_of(p.greek) == "grc" and lang_of(p.latin) == "la" and "-" not in p.greek + p.latin, p)


class RoundTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.across = Across()
        cls.pairs = usual_pairs(cls.across)

    @classmethod
    def tearDownClass(cls):
        cls.across.close()

    def test_only_one_answer_is_right(self):
        """In no round could a word go with two of the others."""
        for seed in range(40):
            r = Round(self.across, self.pairs, random.Random(seed))
            self.assertEqual((len(r.pairs), set(r.left), set(r.right)), (7, {p.greek for p in r.pairs}, {p.latin for p in r.pairs}))
            for p in r.pairs:
                links = {x.word.key for x in self.across.links(self.across.word(p.greek))}
                also = [q.latin for q in r.pairs if q is not p and match_key(q.latin) in links]
                self.assertEqual(also, [], p)

    def test_playing(self):
        r = Round(self.across, [Pair("λόγος", "verbum", ""), Pair("ἵππος", "equus", ""), Pair("πόλις", "urbs", "")], random.Random(1))
        self.assertFalse(r.match("λόγος", "equus"))
        for greek, latin in (("λόγος", "verbum"), ("ἵππος", "equus"), ("πόλις", "urbs")):
            self.assertFalse(r.over)
            self.assertTrue(r.match(greek, latin))
        self.assertTrue(r.over)
        self.assertEqual({p.greek for p in r.missed()}, {"λόγος", "ἵππος"})
        self.assertEqual(Round(self.across, []).pairs, [])


class VerseTest(unittest.TestCase):
    HEADS = {"deo": {"deus"}, "deum": {"deus"}, "fuit": {"sum"}, "erat": {"sum"}, "initio": {"initium"}, "sermo": {"sermo"}, "verbum": {"verbum"},
             "αρχη": {match_key("ἀρχή")}, "αρχηι": {match_key("ἀρχή")}, "λογοσ": {match_key("λόγος")}}

    @classmethod
    def setUpClass(cls):
        cls.across = Across()

    @classmethod
    def tearDownClass(cls):
        cls.across.close()

    def heads(self, form: str) -> set[str]:
        return self.HEADS.get(bare(form), set())

    def test_picking_one(self):
        rng = random.Random(4)
        for _ in range(12):
            v = pick_verse(self.across, rng, ("MAT", "PSA"))
            self.assertIn(v.book, ("MAT", "PSA"))
            self.assertTrue(4 <= len(WORD.findall(v.greek)) <= 15, v)           # (an elided word is two there)
        self.assertIsNone(pick_verse(self.across, rng, ("GEN",)))               # (that wasn't put from the Greek)
        self.assertIsNone(pick_verse(self.across, rng, ("XXX",)))

    def test_comparing(self):
        john = self.across.chapter("JOH", "1")[0]
        its = compare("In initio erat sermo cum deo", john, "la", self.heads, self.across)
        self.assertEqual([w.how for w in its.yours], ["same", "sense", "same", "sense", "", "form"])
        self.assertEqual(its.right, 5)
        whole = compare(john.latin.upper(), john, "la", self.heads, self.across)
        self.assertEqual({w.how for w in whole.yours + whole.theirs}, {"same"})
        back = compare("εν αρχη ην ο λογος", john, "grc", self.heads, self.across)
        self.assertEqual({w.how for w in back.yours}, {"same"})
        for typed in ("", "   ", "123 ?!", "zzz"):
            self.assertEqual(compare(typed, john, "la", self.heads, self.across).right, 0)

    def test_a_chapter(self):
        self.assertIn("JOH", self.across.codes())
        self.assertEqual(self.across.chapters("JOH"), [str(n) for n in range(1, 22)])
        verses = self.across.chapter("JOH", "1")
        self.assertEqual((verses[0].cite, len(verses)), ("1.1", 51))
        number = self.across.db.execute("SELECT id FROM books WHERE book='JOH'").fetchone()[0]
        self.assertEqual(self.across.verse_at(number * IN_A_BOOK), verses[0])
        self.assertEqual((self.across.chapter("JOH", "99"), self.across.chapter("XXX", "1"), self.across.chapters("XXX")), ([], [], []))
        self.assertLessEqual(set(self.across.codes()), {b.code for b in vulgate.books().values()})
        for v in verses:                                                # what's matched is where a word starts, or -que in one
            for a, b in v.pairs:
                self.assertTrue(v.greek[a].isalpha() or v.greek[a] in "῾᾿", v.cite)
                self.assertTrue(v.latin[b].isalpha(), v.cite)


class BesideTest(NodesTest):
    """The forms of two words, of the made-up dictionaries."""
    def lit(self, greek: str, latin: str, name: str = "") -> tuple[set[str], set[str]]:
        forms = self.app.forms
        p, q = forms.paradigm("grc", greek), forms.paradigm("la", latin)
        its = beside(p, q)
        x = next(b for b in its if not name or b.name == name)
        return tuple({f for t in tags for f in words.forms.get(t, ())} for words, tags in ((p, x.same[0]), (q, x.same[1])))

    def test_side_by_side(self):
        if not all(self.app.forms.available(lang) for lang in SIDES):
            self.skipTest("the made-up dictionaries have no forms in both")
        greek, latin = self.lit("λόγος", "dominus") if self.app.forms.letters("la", "dominus") else (set(), set())
        self.assertFalse(greek and not latin or latin and not greek)

    def test_the_suggestions(self):
        for greek, latin in SUGGESTED:
            self.assertEqual((lang_of(greek), lang_of(latin)), ("grc", "la"))
        self.assertEqual(len(set(SUGGESTED)), len(SUGGESTED))


class NodeTest(NodesTest):
    def setUp(self):
        super().setUp()
        self.app.store.set_setting("languages", "grc,la")

    def grown(self, of: dict) -> dict[str, list]:
        return {g.name: g.its for g in growths(self.things, {"kind": APP, "of": of, "text": "", "title": ""})}

    def test_a_pair(self):
        offers = KINDS["across"].offers(self.things, "λόγος")
        self.assertEqual(offers[0].of, {"kind": "across", "greek": "λόγος", "latin": "verbum"})
        its = self.show(offers[0].of)
        self.assertEqual(its.title, "λόγος and verbum")
        self.assertIn("The usual word · in the Bible 236 of 386 times.", self.words(its))
        self.assertEqual(its.opens, ("entry", "λόγος", "gl"))
        self.assertEqual(KINDS["across"].gives(self.things, offers[0].of).words, ["λόγος", "verbum"])
        its = self.words(self.show(KINDS["across"].of("φιλοσοφία", "philosophia")))
        self.assertIn("φ → ph", its)
        self.assertIn("They look related, and aren’t", self.words(self.show(KINDS["across"].of("θεός", "deus"))))
        self.assertIsNone(shown(self.things, KINDS["across"].of("λόγος", "equus")))         # (nothing puts them together)
        self.assertIsNone(shown(self.things, KINDS["across"].of("ζζζ", "zzz")))

    def test_another_word_for_it(self):
        of = KINDS["across"].of("λόγος", "verbum")
        its = KINDS["across"].options(self.things, of)
        self.assertEqual({o.under for o in its}, {"Another Latin word for λόγος", "Another Greek word for verbum"})
        self.assertEqual([o.of["latin"] for o in its if o.on], ["verbum"] * 2)
        for o in its:
            self.show(o.of)

    def test_a_rule_in_both(self):
        offers = KINDS["counterpart"].offers(self.things, "absolute")
        self.assertEqual(offers[0].name, "Genitive absolute and ablative absolute")
        self.assertEqual(offers[0].about, "Smyth §§ 2070–2075 · Allen & Greenough §§ 419–420")
        self.assertEqual([o.name for o in KINDS["counterpart"].offers(self.things, "§ 2071")], ["Genitive absolute and ablative absolute"])
        self.assertEqual(len(KINDS["counterpart"].offers(self.things, "")), len(rules()))
        for rule in rules():                                # (the made-up grammars have hardly any of the sections)
            its = self.show(KINDS["counterpart"].of(rule))
            links = [r.link for b in its.blocks for c in b.columns for x in c for r in x.runs if r.link is not None]
            self.assertEqual([(l.target, l.part) for l in links if l.part in (rule.smyth.partition("-")[0], rule.ag.partition("-")[0])][:1],
                             [("smyth", rule.smyth.partition("-")[0])])
        self.assertIsNone(shown(self.things, {"kind": "counterpart", "rule": "No such rule"}))

    def test_growing(self):
        its = self.grown(KINDS["meaning"].of("λόγος"))
        self.assertEqual(its["The Latin for it"], [KINDS["across"].of("λόγος", "verbum")])
        its = self.grown(KINDS["across"].of("λόγος", "verbum"))
        self.assertIn(KINDS["meaning"].of("λόγος"), its["Each word by itself"])
        for of in (x for brings in its.values() for x in brings):
            self.assertIsNotNone(shown(self.things, json.loads(json.dumps(of))), of)
        self.app.store.set_setting("languages", "grc")
        self.assertNotIn("The Latin for it", self.grown(KINDS["meaning"].of("λόγος")))

    def test_growing_a_section(self):
        its = self.grown(KINDS["section"].of("smyth", "1824"))
        rule = greek_and_latin.rules_of("smyth", "1824")
        self.assertEqual(its.get("The same rule in Latin", []), [KINDS["counterpart"].of(r) for r in rule[:2]])
        its = self.grown(KINDS["counterpart"].of(rules_of("ag", "419")[0]))
        self.assertEqual([of["book"] for of in its["Each grammar’s section"]], ["smyth", "ag"])


if __name__ == "__main__":
    unittest.main()
