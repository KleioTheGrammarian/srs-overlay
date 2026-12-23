"""Who a name in a text is (texts/names.py): the lists in resources/names, what the dictionaries say, and what the reader
shows. The dictionaries here are a few made-up rows.

Run with:  python -m unittest tests.test_names -v
"""
import os
import re
import unittest

from scriptorium.lang import greek, latin
from scriptorium.lang.languages import LANG_NAMES, lang_of, match_key
from scriptorium.texts.names import FOLDER, in_dictionary, listed, read_list, who
from tests.test_quotes_window import WindowTest

ILIAD, HERODOTUS, ANABASIS = ("urn:cts:greekLit:" + t for t in ("tlg0012.tlg001", "tlg0016.tlg001", "tlg0032.tlg006"))
AENEID, GALLIC_WAR, LETTERS = ("urn:cts:latinLit:" + t for t in ("phi0690.phi003", "phi0448.phi001", "phi1318.phi001"))


class Book:
    """A dictionary with these entries: {headword: [(its text, how that's shown)]}."""

    def __init__(self, entries=None):
        self.has = entries or {}

    def entries(self, word):
        return [{"head": h, "id": h} for h in self.has if match_key(h) == match_key(word)]

    def runs(self, entry):
        return self.has[entry]

    def gloss(self, word):
        return ""


NONE = Book()


class ListsTest(unittest.TestCase):
    """The lists as they are, so a slip in one shows here."""

    def test_every_line_can_be_read(self):
        for lang, name in LANG_NAMES.items():
            path = os.path.join(FOLDER, name.lower() + ".txt")
            with open(path, encoding="utf-8") as f:
                rows = [r.strip() for r in f if r.strip() and not r.startswith("#")]
            self.assertEqual(len(rows), len(read_list(path)), f"a line of {path} can't be read")
            self.assertGreater(len(rows), 1000)

    def test_no_name_has_two_lines_for_the_same_texts(self):
        for name in LANG_NAMES.values():
            seen = {}
            for spellings, line in read_list(os.path.join(FOLDER, name.lower() + ".txt")):
                for key in {match_key(s) for s in spellings}:
                    for text in line.texts or ("",):
                        self.assertNotIn((key, text), seen, f"{line.who} – {seen.get((key, text))}")
                        seen[key, text] = line.who

    def test_spelling_length_and_texts(self):
        for lang, name in LANG_NAMES.items():
            for spellings, line in read_list(os.path.join(FOLDER, name.lower() + ".txt")):
                self.assertLessEqual(len(line.who), 105, line.who)
                for s in spellings:
                    self.assertEqual(lang_of(s), lang, s)
                    self.assertFalse(lang == "grc" and re.search("[A-Za-z]", s), f"{s} has a Latin letter in it")
                for t in line.texts:
                    self.assertRegex(t, r"^(tlg|phi|stoa)\d{4}(\.(tlg|phi|abo)\d{3})?$")


class WhoTest(unittest.TestCase):
    def test_agamemnon_is_no_adjective(self):
        """His entry begins with what his name means: "the very steadfast"."""
        self.assertIn("king of Mycenae", who("Ἀγαμέμνων", NONE))

    def test_the_same_name_in_two_texts(self):
        self.assertIn("Paris", who("Ἀλέξανδρος", NONE, urn=ILIAD))
        self.assertIn("king of Macedon", who("Ἀλέξανδρος", NONE, urn=HERODOTUS))
        self.assertIn("the Great", who("Κῦρος", NONE, urn=HERODOTUS))
        self.assertTrue(who("Κῦρος", NONE, urn=ANABASIS).startswith("Cyrus the Younger"))
        self.assertIn("besieged by the Nervii", who("Cicero", NONE, urn=GALLIC_WAR))
        self.assertIn("great orator", who("Cicero", NONE))
        self.assertIn("Pliny hated", who("Rēgulus", NONE, urn=LETTERS))

    def test_a_headword_in_another_case(self):
        """Many headwords of names in the texts are really forms: the model doesn't know them."""
        for form, start in (("Σεύθῃ", "Seuthes"), ("Ἀγαμέμνονος", "Agamemnon"), ("Ἀντίλοχʼ", "Antilochus"),
                            ("Achillī", "Achilles"), ("Pallante", "Pallas"), ("Fanniae", "Fannia"),
                            ("Aenēā", "Aeneas"), ("Remīs", "the Remi")):
            self.assertTrue(listed(form, GALLIC_WAR if form == "Remīs" else AENEID).startswith(start), form)

    def test_a_form_that_two_names_could_have_says_neither(self):
        self.assertTrue(listed("Palladium") and listed("Palladius"))
        self.assertEqual(listed("Palladiō"), "")

    def test_first_names(self):
        self.assertEqual(who("M", NONE, "M", after=". Tullius Cicero"), "short for Mārcus, a first name")
        self.assertEqual(who("Cn", NONE, "Cn", after=". Pompeium"), "short for Gnaeus, a first name")
        self.assertEqual(who("L", NONE, "L", after=". et Q. Cicerones"), "short for Lūcius, a first name")
        self.assertEqual(who("C", NONE, "C", after=" milia"), "the number 100")
        self.assertEqual(latin.spelled_out("P", ". D."), "")

    def test_numbers(self):
        for form, n in (("XV", 15), ("XIIII", 14), ("MCMXCIX", 1999), ("CD", 400), ("Di", None), ("", None), ("IIX", None)):
            self.assertEqual(latin.numeral(form), n, form)

    def test_what_a_dictionary_says(self):
        book = Book({"Δόρσων": [("Δόρσων", "h"), ("  ", ""), ("[πύλη", "g"), (" from ", ""), ("x", "g"), ("] ", ""),
                               ("a son of Neleus, ", ""), ("Il.", "b"), ("; also a town", "")],
                     "Dorsō": [("Dorsō", "h"), (", ", ""), ("ōnis", "f"), (", m., ", ""), ("I. ", "n"),
                               ("a cognomen in the gens Fabia", "tr"), (", Liv. 5, 46", "b")],
                     "Vulsō": [("Vulsō", "h"), (", ", ""), ("I. ", "n"), ("A Roman gens, e. g. of a consul", "tr")]})
        self.assertEqual(who("Δόρσων", book), "a son of Neleus")
        self.assertEqual(who("Dorsō", book), "a surname in the Fabia family")
        self.assertEqual(who("Vulsō", book), "a Roman family name")

    def test_an_ordinary_word_is_no_name(self):
        """ἀρίφρων, very wise, says nothing about a man called that, nor aper, a boar."""
        book = Book({"ἀρίσφρων": [("very wise", "tr")], "T": [("the letter T", "tr")]})
        self.assertEqual(in_dictionary("Ἀρίσφρων", book), "")
        self.assertEqual(who("T", book, "T", after=" quoque"), "")

    def test_greek_has_no_abbreviations(self):
        self.assertEqual((greek.spelled_out("Μ", ". "), greek.numeral("Μ")), ("", None))


class ReaderTest(WindowTest):
    """What the reader says of a name, in its panel and at the bottom."""

    def test_the_panel_and_the_bottom_line_say_who_it_is(self):
        with self.app.library.db as db:
            db.execute("INSERT INTO morphs (id, pos, feats) VALUES (900, 'PROPN', '')")
            db.execute("INSERT INTO lemmas (id, lemma, key, pos) VALUES (900, 'Ἀχιλλεύς', ?, 'PROPN')", (match_key("Ἀχιλλεύς"),))
            text, toks = db.execute("SELECT text, toks FROM passages WHERE urn = ? AND cite = '1.1'", (ILIAD,)).fetchone()
            at = text.index("Ἀχιλῆος")
            toks = re.sub(rf"\[{at}, ?(\d+), ?\w+, ?\w+\]", rf"[{at},\1,900,900]", toks)
            db.execute("UPDATE passages SET toks = ? WHERE urn = ? AND cite = '1.1'", (toks, ILIAD))
        r = self.open(ILIAD)
        k = next(k for k, (_, _, i) in enumerate(r.spans) if i["form"] == "Ἀχιλῆος")
        r.select(k)
        self.assertIn("the greatest Greek fighter at Troy", r.panel.w_gloss.cget("text"))
        self.assertIn("left out of the word counts", r.panel.w_status.cget("text"))
        r._set_hover(k)
        self.assertIn("the greatest Greek fighter at Troy", r.status.cget("text"))
        r.panel.lookup("Ἀγαμέμνων")
        self.assertIn("king of Mycenae", r.panel.w_gloss.cget("text"))


if __name__ == "__main__":
    unittest.main()
