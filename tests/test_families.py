"""Word families: the lists (texts/families.py, resources/families) and the Family tab of a word's panel.

Run with:  python -m unittest tests.test_families -v

Small windows open while it runs, nearly see-through."""
import os
import tempfile
import unittest
from types import SimpleNamespace as NS

from scriptorium.core.form_drill import common
from scriptorium.core.vocab import lemma_unit
from scriptorium.lang.languages import lang_of, match_key
from scriptorium.texts.families import PREFIXES, Families, Origin, _lines, families
from scriptorium.ui.family_tab import SHOWN, FamilyTab, short
from tests.test_quotes_window import WindowTest

LIST = """# a note
λέγω
λόγος\tλέγω
ἄλογος\tλόγος
διάλογος\tδια- λόγος
βαίνω
ἀποβαίνω\tἀπο- βαίνω
ἀπόβασις\tἀποβαίνω
βωμός\t~βαίνω
βωμίς\tβωμός
λογόβασις\tλόγος βαίνω
"""
ENGLISH = "# a note\nλόγος, λέγω\tlogic, biology\nβαίνω\tbasis; akin: come\n"


def family(word):
    return families(lang_of(word)).of(word)


class ListTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, text in (("greek.tsv", LIST), ("english_greek.tsv", ENGLISH)):
            with open(os.path.join(tmp.name, name), "w", encoding="utf-8") as f:
                f.write(text)
        self.its = Families("grc", tmp.name)
        self.none = Families("la", tmp.name)

    def test_a_word_and_what_comes_from_it(self):
        f = self.its.of("λόγος")
        self.assertEqual(f.origins, (Origin("λέγω", "word"),))
        self.assertEqual((f.made, f.akin, f.others), (("ἄλογος", "διάλογος", "λογόβασις"), (), ()))

    def test_its_parts(self):
        f = self.its.of("ἀποβαίνω")
        self.assertEqual(f.origins, (Origin("ἀπο-", "prefix"), Origin("βαίνω", "word")))
        self.assertEqual(f.english, (("βαίνω", "basis; akin: come"),))

    def test_further_back(self):
        f = self.its.of("ἀπόβασις")
        self.assertEqual((f.origins, f.further), ((Origin("ἀποβαίνω", "word"),), ("βαίνω",)))
        self.assertEqual(self.its.of("λογόβασις").further, ())          # made of two: it belongs to neither

    def test_akin_isnt_from(self):
        """What's of the same root is listed apart, and what comes from that isn't the word's family."""
        self.assertEqual((self.its.of("βαίνω").akin, self.its.of("βωμός").origins), (("βωμός",), (Origin("βαίνω", "akin"),)))
        self.assertNotIn("βωμίς", str(self.its.of("βαίνω")))

    def test_english(self):
        self.assertEqual(self.its.of("λόγος").english, (("λόγος", "logic, biology"), ("λέγω", "logic, biology")))
        self.assertEqual(self.its.english("ἄλογος"), "")

    def test_however_its_written(self):
        self.assertEqual(self.its.of("λογος").origins, (Origin("λέγω", "word"),))

    def test_nothing_known(self):
        self.assertFalse(self.its.of("ξένος"))
        self.assertFalse(self.none.of("rēx"))               # (there's no list for it)


class ShippedTest(unittest.TestCase):
    def test_some_that_are_known(self):
        for word, origins, among in (
                ("δικαιοσύνη", "δίκαιος", "ἄδικος"), ("φιλόσοφος", "φίλος σοφός", "φιλοσοφία"), ("ἀποβαίνω", "ἀπο- βαίνω", ""),
                ("iniūriōsus", "iniūria", "iūs"), ("agricola", "ager colō", ""), ("conveniō", "com- veniō", "conventiō")):
            with self.subTest(word):
                f = family(word)
                self.assertEqual(" ".join(o.word for o in f.origins), origins)
                self.assertIn(among, str(f))

    def test_the_lists_are_in_order(self):
        for lang in ("grc", "la"):
            f = families(lang)
            f._load()
            self.assertGreater(len(f._from), 5000)
            for word, origins in f._from.values():
                self.assertEqual(lang_of(word), lang, word)
                for o in origins:
                    self.assertNotEqual(match_key(o.word), match_key(word), word)
                    if o.kind == "prefix":
                        self.assertTrue(PREFIXES.get(o.word), o.word)
                    else:
                        self.assertIn(match_key(o.word), f._from, (word, o.word))

    def test_the_english_is_of_words_there_are(self):
        for lang in ("grc", "la"):
            f = families(lang)
            there = set(map(match_key, common(lang)))
            self.assertGreater(sum(bool(f.english(w)) for w in common(lang)), 400)
            for words, english in _lines(f.english_path):
                self.assertTrue((there | set(f._from)) & set(map(match_key, words.split(", "))), words)
                self.assertRegex(english, r"^\S.*[\w)]$", words)


class TabTest(WindowTest):
    def setUp(self):
        super().setUp()
        self.opened = []
        self.gloss = {"λόγος": "word, speech", "λέγω": "say"}
        panel = NS(s=1.0, family="Segoe UI", vocab=self.app.vocab, r=NS(level_colors=[None] * 10), lookup=self.opened.append,
                   lex=NS(gloss=lambda w: self.gloss.get(w, "")))
        self.app.vocab.refresh()
        self.tab = FamilyTab(panel, self.root)
        self.tab.frame.pack(fill="both", expand=True)

    def said(self) -> str:
        self.root.update()
        return self.tab.t.get("1.0", "end-1c")

    def test_what_it_shows(self):
        self.tab.show("λόγος")
        said = self.said()
        self.assertLess(said.index("English relatives"), said.index("Comes from"))
        self.assertLess(said.index("Comes from"), said.index("Made from it"))
        self.assertIn("logic, biology, prologue\nfrom λέγω  ", said)
        self.assertIn("● λέγω  say\n", said)

    def test_a_prefix_says_what_it_means(self):
        self.tab.show("ἀποβαίνω")
        self.assertIn(f"ἀπο-  {PREFIXES['ἀπο-']}\n", self.said())

    def test_with_nothing_to_show(self):
        self.tab.show("")
        self.assertIn("Click a word", self.said())
        self.tab.show("ξξξ")
        self.assertIn("ξξξ", self.said())
        self.assertNotIn("Comes from", self.said())

    def test_a_long_list_opens(self):
        self.tab.show("βαίνω")
        made = family("βαίνω").made
        self.assertGreater(len(made), SHOWN + 1)
        self.assertNotIn(f"● {made[-1]} ", self.said())
        self.click(f"All {len(made)}…")
        self.assertIn(f"● {made[-1]} ", self.said())
        self.tab.show("λόγος")
        self.tab.show("βαίνω")
        self.assertIn(f"All {len(made)}…", self.said())

    def test_a_click_looks_the_word_up(self):
        self.tab.show("λόγος")
        self.said()
        self.click("λέγω")
        self.assertEqual(self.opened, ["λέγω"])

    def click(self, text: str):
        t = self.tab.t
        at = t.search(text, "1.0")
        self.assertTrue(at, text)
        t.see(at)
        self.root.update()
        x, y, w, h = t.bbox(f"{at}+1c")
        for event in ("<Enter>", "<Motion>", "<ButtonPress-1>", "<ButtonRelease-1>"):
            t.event_generate(event, x=x + w // 2, y=y + h // 2)
            self.root.update()

    def test_the_dot_says_how_well_you_know_it(self):
        store = self.app.store
        card = store.add("λέγω", "say", "Default")
        store.q("UPDATE cards SET state='review', interval=60, difficulty=5, reps=3, word=? WHERE id=?",
                (lemma_unit(match_key("λέγω")), card))
        store.version += 1
        self.app.vocab.refresh()
        level = self.app.vocab.level(lemma_unit(match_key("λέγω")))
        self.assertGreater(level, 0)
        self.tab.show("λόγος")
        self.said()
        self.assertTrue(self.tab.t.tag_ranges(f"dot{level}"))

    def test_short_meanings(self):
        self.assertEqual(short("word"), "word")
        long = "a word, a speech, and all the many other things that it can mean in the texts that you read"
        self.assertTrue(short(long).endswith("…") and long.startswith(short(long)[:-1]))


if __name__ == "__main__":
    unittest.main()
