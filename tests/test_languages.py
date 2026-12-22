"""The languages the app knows (scriptorium/lang/languages.py): words in any of them, and that every
table by language has all of them. A new language fails here until each table has it, which makes this
the list of what adding one takes (docs/adding-a-language.md).

Run with:  python -m unittest tests.test_languages -v
"""
import unittest

from scriptorium.core import mnemotype
from scriptorium.core.store import DEFAULT_SETTINGS
from scriptorium.core.vocab import CASE_COLORS
from scriptorium.grammar import books, links
from scriptorium.importing.importers import IMPORTERS
from scriptorium.importing.sources import SOURCE_LANG, SOURCE_NAMES, SOURCES, STARTERS, TREES
from scriptorium.jobs.setup import MODEL_STEPS, STEPS
from scriptorium.lang.languages import (LANGUAGES, bare, lang_of, lang_of_urn, match_key, sort_key, word_re)
from scriptorium.lang.parses import CASE_NAMES, case_of, describe_morph
from scriptorium.production import checker, reading
from scriptorium.texts import own
from scriptorium.texts.dictionaries import KINDS
from scriptorium.ui import dictionary_page, import_dialog, mnemotype_page
from scriptorium.ui.language_ui import UI


class TablesTest(unittest.TestCase):
    def every_language(self, table, what):
        self.assertEqual(set(table), set(LANGUAGES), what)

    def test_every_table_has_every_language(self):
        for what, table in (("importing/importers.py", IMPORTERS), ("importing/sources.py: STARTERS", STARTERS),
                            ("importing/sources.py: SOURCE_LANG", SOURCE_LANG.values()),
                            ("texts/dictionaries.py: KINDS", KINDS), ("ui/language_ui.py", UI),
                            ("grammar/links.py: SMALL", links.SMALL), ("grammar/links.py: CASES_OF", links.CASES_OF),
                            ("production/reading.py: SENTENCE", reading.SENTENCE),
                            ("production/checker.py: RULES", checker.RULES), ("core/mnemotype.py: SAMPLES", mnemotype.SAMPLES),
                            ("ui/mnemotype_page.py: LEGEND", mnemotype_page.LEGEND),
                            ("ui/mnemotype_page.py: KEYBOARDS", mnemotype_page.KEYBOARDS),
                            ("ui/dictionary_page.py: DICT_INFO",
                             {d["lang"] for d in dictionary_page.DICT_INFO.values()})):
            self.every_language(table, what)

    def test_setup_has_the_steps_of_every_language(self):
        for lang, l in LANGUAGES.items():
            for step in (("dicts", lang), ("texts", lang), (l.model.engine, lang)):
                self.assertIn(step, STEPS)
            self.assertEqual(MODEL_STEPS[lang], (l.model.engine, lang))

    def test_every_language_module_has_the_same_functions(self):
        for l in LANGUAGES.values():
            for name in ("LETTER", "WORD_RE", "match_key", "bare", "sort_key", "tokenize", "headword_from_card",
                         "TENSES", "POS_NAMES", "CASES"):
                self.assertTrue(hasattr(l.text, name), f"{l.text.__name__} has no {name}")

    def test_every_case_has_a_name_a_colour_and_a_word_to_show_it_on(self):
        for code, l in LANGUAGES.items():
            for case in l.text.CASES:
                self.assertIn(case, CASE_NAMES)
                self.assertIn(case, CASE_COLORS)
            self.assertEqual({case for _, case in UI[code].case_sample} - {""}, set(l.text.CASES))
        self.assertEqual(len(set(CASE_COLORS.values())), len(CASE_COLORS))

    def test_the_names_they_go_by(self):
        self.assertEqual(len({l.namespace for l in LANGUAGES.values()}), len(LANGUAGES))
        self.assertEqual(DEFAULT_SETTINGS["languages"].split(","), list(LANGUAGES))
        for l in LANGUAGES.values():
            self.assertEqual(books.SOURCES[l.grammar]["lang"], l.code)
            for d in KINDS[l.code].DICTS:
                self.assertEqual(dictionary_page.DICT_INFO[d]["lang"], l.code)

    def test_every_repository_is_in_every_table(self):
        for table in (TREES, SOURCE_LANG, import_dialog.CHOICES):
            self.assertEqual(set(table), set(SOURCES))
        self.assertEqual(set(SOURCE_NAMES), {*SOURCES, own.SOURCE})         # the texts you add yourself have a name too

    def test_dictionary_entries_are_numbered_apart(self):
        firsts = [k.FIRST_ID for k in KINDS.values()]
        self.assertEqual(len(set(firsts)), len(firsts))


class WordsTest(unittest.TestCase):
    def test_language_of_a_word(self):
        self.assertEqual([lang_of(w) for w in ("λόγος", "uerbum", "Ἀθηναίων", "ā", "", "12", "—")],
                         ["grc", "la", "grc", "la", "la", "la", "la"])

    def test_language_of_a_text(self):
        self.assertEqual(lang_of_urn("urn:cts:latinLit:phi0690.phi003"), "la")
        self.assertEqual(lang_of_urn("urn:cts:greekLit:tlg0012.tlg001"), "grc")
        self.assertEqual([lang_of_urn(""), lang_of_urn(None)], ["grc", "grc"])

    def test_the_key_a_word_is_matched_by(self):
        same = (("ἄνθρωπός", "ἄνθρωπος"), ("θεὸς", "θεός"), ("Λόγος", "λόγος"), ("λόγος2", "λόγος"),
                ("Vīrum", "uirum"), ("iam", "jam"), ("cælum", "caelum"), ("sum1", "sum"))
        for a, b in same:
            self.assertEqual(match_key(a), match_key(b))
        self.assertNotEqual(match_key("ἦ"), match_key("ἤ"))         # the accents tell words apart
        self.assertEqual(match_key("δ'"), match_key("δ’"))

    def test_without_marks(self):
        self.assertEqual([bare(w) for w in ("λύω", "ᾠδή", "Ὀδυσσεύς", "Vīrum", "poëta")],
                         ["λυω", "ωδη", "οδυσσευσ", "uirum", "poeta"])
        self.assertEqual(sorted(["Vergil", "Ovid", "ulna", "Ὅμηρος", "Αἰσχύλος"], key=sort_key),
                         ["Ovid", "ulna", "Vergil", "Αἰσχύλος", "Ὅμηρος"])

    def test_what_is_a_word(self):
        self.assertEqual(word_re("grc").findall("ὁ λόγος, δ’ ἐγώ (he) 3"), ["ὁ", "λόγος", "δ’", "ἐγώ"])
        self.assertEqual(word_re("la").findall("arma uirumque canō, 3"), ["arma", "uirumque", "canō"])

    def test_headwords_of_cards(self):
        for lang, front, head in (("grc", "ὁ ἀγρός", "ἀγρός"), ("grc", "βλάπτω, βλάψω, ἔβλαψα", "βλάπτω"),
                                  ("grc", "ἐν ταῖς Ἀθήναις", None), ("la", "rēx rēgis m.", "rēx"),
                                  ("la", "puella, -ae, f.", "puella"), ("la", "ad hoc", None)):
            self.assertEqual(LANGUAGES[lang].text.headword_from_card(front)[0], head)

    def test_parses(self):
        past = "Aspect=Perf|Mood=Ind|Number=Sing|Person=3|Tense=Past|Voice=Act"
        self.assertEqual(describe_morph("VERB", past), "verb · aorist indicative active 3rd singular")
        self.assertEqual(describe_morph("VERB", past, "la"), "verb · perfect indicative active 3rd singular")
        self.assertEqual(describe_morph("DET", "Case=Nom"), "article · nominative")
        self.assertEqual(describe_morph("DET", "Case=Nom", "la"), "adjective · nominative")
        self.assertEqual(describe_morph("X", ""), "")

    def test_the_case_a_word_is_in(self):
        self.assertEqual(case_of("PROPN", "Case=Gen|Gender=Masc|Number=Sing"), "Gen")
        self.assertEqual(case_of("VERB", "Aspect=Imp|Case=Nom|VerbForm=Part"), "Nom")
        self.assertEqual(case_of("NOUN", "Gender=Neut|Number=Plur"), "")        # δῶρα: more than one it could be
        self.assertEqual(case_of("VERB", ""), "")
        # LatinCy gives these the case of what goes with them: in Galliam, multum, quod
        self.assertEqual([case_of(pos, "Case=Acc") for pos in ("ADP", "ADV", "SCONJ")], ["", "", ""])


if __name__ == "__main__":
    unittest.main()
