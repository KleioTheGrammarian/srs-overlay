"""How a sentence fits together (texts/clauses.py): its clauses, and what goes with what, from what a model said of it.

The sentences are real ones, with what LatinCy and OdyCy made of them, mistakes and all.

Run with:  python -m unittest tests.test_clauses -v
"""
import unittest

from scriptorium.lang.languages import match_key
from scriptorium.lang.openers import opener
from scriptorium.texts import clauses
from scriptorium.texts.clauses import Word, lay_out, links

N, G, D, A, B = "Nom", "Gen", "Dat", "Acc", "Abl"


def sentence(*words) -> list[Word]:
    """Words from (form, headword, part of speech, what it is, its relation, the word it goes with, what's after it): what it
    is, in short: "Acc Masc Plur", or a mood and number for a verb."""
    out = []
    for form, lemma, pos, what, dep, head, *after in words:
        d = {}
        for x in what.split():
            key = ("Case" if x in (N, G, D, A, B, "Voc") else "Gender" if x in ("Masc", "Fem", "Neut") else
                   "Number" if x in ("Sing", "Plur") else "VerbForm" if x in ("Inf", "Part") else
                   "Voice" if x in ("Act", "Pass") else "Degree" if x == "Sup" else "Mood")
            d[key] = x
        feats = "|".join(f"{k}={v}" for k, v in d.items())
        out.append(Word(form, lemma, match_key(lemma), pos, feats, after[0] if after else " ", dep, head))
    out[-1].after = out[-1].after.strip() or "."
    return out


def crassus() -> list[Word]:
    """Caesar, Gallic War 3.26.1"""
    return sentence(
        ("Crassus", "Crassus", "PROPN", "Nom Masc Sing", "nsubj", 3), ("equitum", "eques", "NOUN", "Gen Masc Plur", "nmod", 2),
        ("praefectos", "praefectus", "NOUN", "Acc Masc Plur", "obj", 3),
        ("cohortatus", "cohortor", "VERB", "Nom Masc Sing Part Pass", "advcl", 14, ", "),
        ("ut", "ut", "SCONJ", "", "mark", 10), ("magnis", "magnus", "ADJ", "Abl Neut Plur", "amod", 6),
        ("praemiis", "praemium", "NOUN", "Abl Neut Plur", "obl", 10),
        ("pollicitationibus", "pollicitatio", "NOUN", "Abl Fem Plur", "conj", 6, ""), ("que", "que", "CCONJ", "", "cc", 7),
        ("suos", "suus", "DET", "Acc Masc Plur", "obj", 10), ("excitarent", "excito", "VERB", "Sub Plur Act", "advcl", 13, ", "),
        ("quid", "quis", "PRON", "Acc Neut Sing", "obj", 13), ("fieri", "fio", "VERB", "Inf Act", "xcomp", 13),
        ("vellet", "volo", "VERB", "Sub Sing Act", "ccomp", 14), ("ostendit", "ostendo", "VERB", "Ind Sing Act", "ROOT", None))


class ClausesTest(unittest.TestCase):
    def lines(self, lang: str, words: list[Word]) -> list[str]:
        """The sentence as the window shows it: a line for each stretch of a clause, set in by its depth."""
        lay, out, before = lay_out(lang, words), [], None
        self.assertEqual(sorted(i for c in lay.clauses for i in c.words), list(range(len(words))), "every word, once")
        for i, w in enumerate(lay.words):
            if lay.of[i] != before:
                out.append(">" * lay.depth(lay.of[i]))
                before = lay.of[i]
            out[-1] += (" " if out[-1][-1:] not in ("", ">") else "") + ("*" if lay.clauses[before].verb == i else "") + w.form
        return out

    def test_clauses_inside_a_clause(self):
        self.assertEqual(self.lines("la", crassus()), [
            "Crassus equitum praefectos cohortatus", ">ut magnis praemiis pollicitationibus que suos *excitarent",
            ">quid fieri *vellet", "*ostendit"])

    def test_one_inside_another(self):
        """Xenophon, Anabasis 7.6.6: and "he said" in what someone says"""
        its = sentence(("καὶ", "καί", "CCONJ", "", "cc", 1), ("οἶδα", "οἶδα", "VERB", "Ind Sing Act", "ROOT", None, ", "),
                       ("ἔφη", "φημί", "VERB", "Ind Sing Act", "conj", 1, ", "), ("ὅτι", "ὅτι", "SCONJ", "", "mark", 8),
                       ("ἐπειδὰν", "ἐπειδάν", "SCONJ", "", "mark", 6), ("ὑμᾶς", "σύ", "PRON", "Acc Plur", "obj", 6),
                       ("ἴδωσιν", "ὁράω", "VERB", "Sub Plur Act", "advcl", 8, ", "),
                       ("ἄσμενοι", "ἄσμενος", "ADJ", "Nom Masc Plur", "advcl", 8),
                       ("συνδραμοῦνται", "συντρέχω", "VERB", "Ind Plur Act", "ccomp", 2))
        lay = lay_out("grc", its)
        self.assertEqual([(c.aside, c.parent) for c in lay.clauses], [(False, None), (True, 0), (False, 0), (False, 2)])
        self.assertEqual(self.lines("grc", its), ["καὶ *οἶδα", ">*ἔφη", ">ὅτι", ">>ἐπειδὰν ὑμᾶς *ἴδωσιν", ">ἄσμενοι *συνδραμοῦνται"])

    def test_two_verbs_after_one_opener(self):
        """Plato, Crito 49d"""
        its = sentence(("οἶδα", "οἶδα", "VERB", "Ind Sing Act", "ROOT", None), ("γὰρ", "γάρ", "ADV", "", "advmod", 0),
                       ("ὅτι", "ὅτι", "SCONJ", "", "mark", 6), ("ὀλίγοις", "ὀλίγος", "ADJ", "Dat Masc Plur", "obl", 6),
                       ("ταῦτα", "οὗτος", "PRON", "Nom Neut Plur", "nsubj", 6), ("καὶ", "καί", "ADV", "", "advmod", 6),
                       ("δοκεῖ", "δοκέω", "VERB", "Ind Sing Act", "ccomp", 0), ("καὶ", "καί", "CCONJ", "", "cc", 8),
                       ("δόξει", "δοκέω", "VERB", "Ind Sing Act", "conj", 6))
        lay = lay_out("grc", its)
        self.assertEqual([(c.opens, c.verb, c.beside, c.parent) for c in lay.clauses],
                         [(None, 0, None, None), (2, 6, None, 0), (None, 8, 6, 0)])

    def test_the_model_is_wrong(self):
        """The second half of Plato, Crito 46b, had the model put ὅν under another verb: the nearest one is its own."""
        its = sentence(("ἔπραξε", "πράσσω", "VERB", "Ind Sing Act", "ROOT", None, ", "), ("ὃν", "ὅς", "PRON", "Acc Masc Sing", "obj", 0),
                       ("σὺ", "σύ", "PRON", "Nom Sing", "nsubj", 3), ("λέγεις", "λέγω", "VERB", "Ind Sing Act", "acl", 0, ", "),
                       ("καὶ", "καί", "CCONJ", "", "cc", 5), ("ἦλθε", "ἔρχομαι", "VERB", "Ind Sing Act", "conj", 0))
        self.assertEqual(self.lines("grc", its), ["*ἔπραξε", ">ὃν σὺ *λέγεις", "καὶ *ἦλθε"])

    def test_the_que_of_resque(self):
        its = sentence(("exercitui", "exercitus", "NOUN", "Dat Masc Sing", "obl", 1), ("praefuit", "praesum", "VERB", "Ind Sing Act", "ROOT", None),
                       ("res", "res", "NOUN", "Acc Fem Plur", "obj", 4, ""), ("que", "que", "CCONJ", "", "cc", 4),
                       ("gessit", "gero", "VERB", "Ind Sing Act", "conj", 1))
        self.assertEqual(self.lines("la", its), ["exercitui *praefuit", "res que *gessit"])

    def test_a_relative_that_begins_a_sentence(self):
        """Quae cum … : "and this", so the clause is the main one."""
        its = sentence(("Quem", "qui", "PRON", "Acc Masc Sing", "obj", 2), ("Caesar", "Caesar", "PROPN", "Nom Masc Sing", "nsubj", 2),
                       ("misit", "mitto", "VERB", "Ind Sing Act", "ROOT", None))
        lay = lay_out("la", its)
        self.assertEqual([(c.opens, c.parent) for c in lay.clauses], [(None, None)])

    def test_no_clause_of_their_own(self):
        """ὅτι τάχιστα, ὡς with a participle, εἰ δὲ μή"""
        for its in (sentence(("ἔρχεται", "ἔρχομαι", "VERB", "Ind Sing", "ROOT", None), ("ὅτι", "ὅτι", "SCONJ", "", "mark", 2),
                             ("τάχιστα", "ταχύς", "ADV", "Sup", "advmod", 0), ("λέγει", "λέγω", "VERB", "Ind Sing", "conj", 0)),
                    sentence(("ἔρχεται", "ἔρχομαι", "VERB", "Ind Sing", "ROOT", None), ("ὡς", "ὡς", "SCONJ", "", "mark", 2),
                             ("διαφθείροντος", "διαφθείρω", "VERB", "Gen Masc Sing Part Act", "advcl", 0, ", "),
                             ("λέγει", "λέγω", "VERB", "Ind Sing", "conj", 0)),
                    sentence(("ἔρχεται", "ἔρχομαι", "VERB", "Ind Sing", "ROOT", None, "· "), ("εἰ", "εἰ", "SCONJ", "", "mark", 4),
                             ("δὲ", "δέ", "PART", "", "cc", 4), ("μή", "μή", "PART", "", "advmod", 4, ", "),
                             ("ἀκούσῃ", "ἀκούω", "VERB", "Ind Sing", "conj", 0))):
            self.assertTrue(all(c.opens is None for c in lay_out("grc", its).clauses), " ".join(w.form for w in its))

    def test_a_form_that_can_only_be_a_finite_verb(self):
        its = sentence(("ἔοιχ’", "ἔοικα", "VERB", "Sing Act", "ROOT", None), ("ὁ", "ὁ", "DET", "Nom Masc Sing", "det", 2),
                       ("δαίμων", "δαίμων", "NOUN", "Nom Masc Sing", "nsubj", 0))
        its[0].can = ("v1sria---", "v3sria---")
        lay = lay_out("grc", its)
        self.assertEqual((lay.clauses[0].verb, lay.words[0].d["Mood"]), (0, "Ind"))
        its = sentence(("ὦ", "ὦ", "INTJ", "", "discourse", 1), ("Μέλητε", "μέλομαι", "VERB", "Imp Plur", "ROOT", None))
        self.assertIsNone(lay_out("grc", its).clauses[0].verb, "a name after ὦ")

    def test_words_that_open_a_clause(self):
        self.assertEqual(opener("grc", match_key("αἳ"), match_key("ὁ"), "PRON").kind, "relative")
        self.assertIsNone(opener("grc", match_key("αἱ"), match_key("ὁ"), "DET"))
        self.assertIsNone(opener("grc", match_key("ἣ"), match_key("ὁ"), "PRON", after="δὲ"), "ἣ δέ: and she")
        self.assertIsNone(opener("la", "cum", "cum", "ADP"), "cum with an ablative")
        self.assertEqual(opener("la", "cum", "cum", "SCONJ").means, "when, since, although")
        self.assertEqual(opener("la", "quid", "qui", "PRON").kind, "question")

    def test_every_sentence_gets_somewhere(self):
        for its in ([Word("ναί", "ναί", "ναί", "INTJ", "")], sentence(("quod", "quod", "SCONJ", "", "mark", None)),
                    sentence(("ὅτι", "ὅτι", "SCONJ", "", "mark", 1), ("λέγει", "λέγω", "VERB", "Ind Sing", "ROOT", None))):
            lay = lay_out("grc", its)
            self.assertEqual(len(lay.of), len(its))
            self.assertTrue(lay.clauses)


class LinksTest(unittest.TestCase):
    def links(self, lang, its) -> dict[str, tuple[str, str]]:
        lay = lay_out(lang, its)
        return {lay.words[i].form: (k.what, lay.words[k.to].form) for i, k in links(lang, lay).items()}

    def test_what_goes_with_what(self):
        self.assertEqual(self.links("la", crassus()), {
            "Crassus": ("subject", "ostendit"), "equitum": ("of", "praefectos"), "praefectos": ("object", "cohortatus"),
            "magnis": ("agrees", "praemiis"), "suos": ("object", "excitarent"), "quid": ("object", "vellet")})

    def test_the_forms_overrule_the_model(self):
        its = sentence(("bonus", "bonus", "ADJ", "Nom Masc Sing", "amod", 1), ("feminae", "femina", "NOUN", "Gen Fem Sing", "nmod", 2),
                       ("vir", "vir", "NOUN", "Nom Masc Sing", "nsubj", 3), ("venit", "venio", "VERB", "Ind Sing Act", "ROOT", None))
        got = self.links("la", its)
        self.assertEqual(got["bonus"], ("agrees", "vir"), "the nearest it agrees with")
        its = sentence(("viri", "vir", "NOUN", "Nom Masc Plur", "nsubj", 1), ("venit", "venio", "VERB", "Ind Sing Act", "ROOT", None))
        self.assertEqual(self.links("la", its), {}, "its number isn't the verb's: nothing said")

    def test_prepositions(self):
        """Theodoret 2.24.3: περὶ τῆς ἄλλης αὐτοῦ … βιοτῆς isn't about αὐτοῦ"""
        its = sentence(("περὶ", "περί", "ADP", "", "case", 3), ("τῆς", "ὁ", "DET", "Gen Fem Sing", "det", 3),
                       ("ἄλλης", "ἄλλος", "ADJ", "Gen Fem Sing", "amod", 3), ("αὐτοῦ", "αὐτός", "PRON", "Gen Masc Sing", "obl", 4),
                       ("γέγραφε", "γράφω", "VERB", "Ind Sing Act", "ROOT", None), ("βιοτῆς", "βιοτή", "NOUN", "Gen Fem Sing", "obl", 4))
        self.assertNotIn("αὐτοῦ", self.links("grc", its))
        its = sentence(("ἐν", "ἐν", "ADP", "", "case", 2), ("τῷ", "ὁ", "DET", "Dat Neut Sing", "det", 2),
                       ("στρατοπέδῳ", "στρατόπεδον", "NOUN", "Dat Neut Sing", "obl", 3), ("μένει", "μένω", "VERB", "Ind Sing Act", "ROOT", None))
        self.assertEqual(self.links("grc", its), {"τῷ": ("agrees", "στρατοπέδῳ"), "στρατοπέδῳ": ("after", "ἐν")})

    def test_two_accusatives_before_an_infinitive(self):
        its = sentence(("cohortes", "cohors", "NOUN", "Acc Fem Plur", "nsubj", 2), ("montem", "mons", "NOUN", "Acc Masc Sing", "nsubj", 2),
                       ("ascendere", "ascendo", "VERB", "Inf Act", "ccomp", 3), ("iubet", "iubeo", "VERB", "Ind Sing Act", "ROOT", None))
        self.assertEqual(self.links("la", its), {"cohortes": ("subject", "ascendere"), "montem": ("object", "ascendere")})

    def test_gather(self):
        """OdyCy takes ἔτ’ for two words, the letters and the apostrophe."""
        from scriptorium.texts.parsed import Read
        text = "ἔτ’ εἴσ’ ἀγῶνες."
        reads = [Read(f, f, p, x, "") for f, p, x in (("ἔτι", "ADV", ""), ("εἰμί", "VERB", "Mood=Ind"), ("ἀγών", "NOUN", "Case=Nom"))]
        tokens = [["ἔτ", 0, "NOUN", "nsubj", 4, "", ""], ["’", 2, "ADV", "advmod", 4, "", ""], ["εἴσ", 4, "ADV", "advmod", 4, "", ""],
                  ["’", 7, "ADV", "advmod", 4, "", ""], ["ἀγῶνες", 9, "NOUN", "ROOT", 4, "", ""], [".", 15, "PUNCT", "punct", 4, "", ""]]
        its = clauses.gather(text, [(0, 3), (4, 8), (9, 15)], reads, [[], [("εἰμί", "v3ppia---")], []], tokens)
        self.assertEqual([(w.form, w.dep, w.head, w.after) for w in its],
                         [("ἔτ’", "nsubj", 2, " "), ("εἴσ’", "advmod", 2, " "), ("ἀγῶνες", "ROOT", None, ".")])


if __name__ == "__main__":
    unittest.main()
