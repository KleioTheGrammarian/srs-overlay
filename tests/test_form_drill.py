"""The drills on forms (core/form_drill.py), what's typed for a card of a form (core/typed.py), and what a form of another
dialect is in Attic (lang/dialect.py). A small made-up library and cards, in a temporary folder.

Run with:  python -m unittest tests.test_form_drill -v
"""
import os
import random
import tempfile
import unittest
from types import SimpleNamespace as NS

from scriptorium.core import form_drill
from scriptorium.core.form_drill import (GIVE, NAME, NEARLY, RIGHT, TABLE, TOPICS, WRONG, Maker, Misses, Question, Round, check,
                                         common, names_of, to_ask, to_fill_in, topic, words_known)
from scriptorium.core.store import Store
from scriptorium.core.typed import BLANK, check_form
from scriptorium.core.typed import NEARLY as NEARLY_7
from scriptorium.core.typed import RIGHT as RIGHT_7
from scriptorium.core.vocab import Vocab, lemma_unit
from scriptorium.forms.model import CASE, GENDER, MOOD, NUMBER, PERSON, TENSE, VOICE
from scriptorium.forms.words import Forms
from scriptorium.lang.languages import match_key
from scriptorium.texts import sentences
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.library import Library
from tests.tables import make_forms
from tests.test_concordance import make_library
from tests.test_sentences import CAESAR, FIN, HOMER, PLATO

HERODOTUS = "urn:cts:greekLit:tlg0016.tlg001"
WORDS = {"λόγος": ("λόγος", "NOUN"), "λόγου": ("λόγος", "NOUN"), "χώρας": ("χώρα", "NOUN"), "λύει": ("λύω", "VERB", FIN),
         "ἔλυσε": ("λύω", "VERB", FIN), "ὁ": ("ὁ", "DET"), "τῆς": ("ὁ", "DET"), "τοῦ": ("ὁ", "DET"),
         "servum": ("servus", "NOUN"), "rēx": ("rēx", "NOUN"), "amat": ("amō", "VERB", FIN)}
TEXTS = {PLATO: ("Plato", "Republic", [("327a", "p", "ὁ λόγος τῆς χώρας λύει. ὁ λόγος ἔλυσε τοῦ λόγου. ὁ λόγος λύει.")]),
         CAESAR: ("Caesar", "Gallic War", [("1.1", "p", "Rēx servum amat.")])}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        make_forms(tmp.name)
        self.library_path, self.path = (os.path.join(tmp.name, n) for n in ("library.db", "sentences.db"))
        make_library(self.library_path, TEXTS, [], WORDS)
        self.lexicon = Lexicon(os.path.join(tmp.name, "lexicon.db"))
        self.library, self.store = Library(self.library_path), Store(os.path.join(tmp.name, "cards.db"))
        self.vocab = Vocab(self.store, self.library, self.lexicon)
        self.forms = Forms(self.lexicon)
        sentences.update(self.path, self.library_path)
        self.addCleanup(self.close)

    def close(self):
        for lang in ("grc", "la"):
            maker, morph = self.forms._part(lang)
            for db in {maker.db, morph.db, self.lexicon.part(lang).db} | ({maker.heads.db} if lang == "grc" else set()):
                db.close()
        self.library.db.close()
        self.store.db.close()

    def know(self, *words):
        for word in words:
            card = self.store.add(word, "x", "Default")
            self.store.q("UPDATE cards SET state='review', interval=60, difficulty=5, reps=3, word=? WHERE id=?",
                         (lemma_unit(match_key(word)), card))
        self.store.db.commit()
        self.store.version += 1

    def maker(self, lang="grc", *topics, misses=()):
        vocab = sentences.snapshot(self.vocab)
        return Maker(self.forms, vocab, lang, frozenset(topics), words_known(self.store, vocab, lang), list(misses), self.path,
                     random.Random(3))

    def named(self, lang, word, form, pos=""):
        """The question what a form is."""
        return self.maker(lang)._named(self.forms.paradigm(lang, word, pos), form)


class MarkingTest(Base):
    def how(self, lang, word, tag, typed, accents=True, pos=""):
        return check(self.forms, self.forms.paradigm(lang, word, pos), tag, typed, accents)

    def test_every_form_there_is_is_right(self):
        """What the grammars have beside the usual form, and what only the table of forms has."""
        for lang, word, tag, forms in (
                ("grc", "λύω", "v2saoa---", "λύσειας λύσαις"), ("grc", "λύω", "v3saia---", "ἔλυσε ἔλυσεν"),
                ("grc", "βασιλεύς", "n-p---mn-", "βασιλεῖς βασιλῆς"), ("grc", "λόγος", "n-s---mg-", "λόγου λόγοιο"),
                ("grc", "ἀφικνέομαι", "v3saim---", "ἀφίκετο ἀπίκετο"), ("la", "edō", "v3spia---", "edit ēst est"),
                ("la", "amō", "v--rna---", "amāvisse amāsse amasse"), ("la", "dexter", "a-p---fb-", "dextrīs dexterīs"),
                ("la", "absum", "v3plsa---", "āfuissent abfuissent"), ("la", "regō", "v3pria---", "rēxērunt rēxēre rexerunt")):
            for form in forms.split():
                with self.subTest(form):
                    self.assertEqual(self.how(lang, word, tag, form).how, RIGHT)

    def test_every_sure_form_of_a_word_is_right(self):
        for lang, words in (("grc", "λόγος δίκαιος πᾶς τίς ποιέω δίδωμι οἶδα"), ("la", "vīs ācer hic capiō sum eō hortor")):
            for word in words.split():
                p = self.forms.paradigm(lang, word)
                for tag in p.sure:
                    for form in p.forms[tag]:
                        self.assertEqual(check(self.forms, p, tag, form, True).how, RIGHT, (word, tag, form))

    def test_accents_count_or_dont(self):
        for typed, with_them in (("λογου", NEARLY), ("logou", NEARLY), ("lo/gou", RIGHT), ("λογοῦ", NEARLY)):
            with self.subTest(typed):
                self.assertEqual(self.how("grc", "λόγος", "n-s---mg-", typed).how, with_them)
                self.assertEqual(self.how("grc", "λόγος", "n-s---mg-", typed, accents=False).how, RIGHT)

    def test_a_wrong_one_and_what_it_is(self):
        for typed, said in (("λόγον", "That's the accusative singular."), ("λόγυ", "One letter off."),
                            ("ἵππου", "That isn't it."), ("", "")):
            self.assertEqual(self.how("grc", "λόγος", "n-s---mg-", typed), (WRONG, said))


class NamingTest(Base):
    def test_anything_it_can_be_is_right(self):
        q = self.named("grc", "δῶρον", "δῶρα")
        for case, right in (("n", True), ("a", True), ("v", True), ("g", False)):
            self.assertEqual(q.named({CASE: case, NUMBER: "p"}), right, case)
        q = self.named("grc", "ἀγαθός", "ἀγαθῶν")
        self.assertEqual([q.named({CASE: "g", NUMBER: "p", GENDER: g}) for g in "mfn"], [True] * 3)

    def test_what_to_choose_from(self):
        q = self.named("grc", "λύω", "λύει")
        self.assertEqual([r.slot for r in q.rows()], [MOOD])
        self.assertEqual([r.slot for r in q.rows("i")], [MOOD, TENSE, VOICE, PERSON, NUMBER])
        self.assertEqual([r.slot for r in q.rows("n")], [MOOD, TENSE, VOICE])
        self.assertEqual([r.slot for r in self.named("la", "stella", "stellae").rows()], [CASE, NUMBER])
        self.assertEqual([r.slot for r in self.named("la", "bonus", "bonae").rows()], [CASE, NUMBER, GENDER])
        self.assertIn(("n", "Nominative"), [(x, name.capitalize()) for x, name in names_of(q.rows("p")[3])])

    def test_a_deponent_has_no_voice_to_choose(self):
        q = self.named("la", "hortor", "hortātur")
        self.assertNotIn(VOICE, [r.slot for r in q.rows("i")])
        self.assertTrue(q.named({MOOD: "i", TENSE: "p", PERSON: "3", NUMBER: "s"}))

    def test_what_a_middle_is(self):
        """Middle or passive: either is right where they're the same."""
        q = self.named("grc", "λύω", "λύονται")
        for voice, right in (("m", True), ("p", True), ("a", False)):
            self.assertEqual(q.named({MOOD: "i", TENSE: "p", VOICE: voice, PERSON: "3", NUMBER: "p"}), right)

    def test_nearest(self):
        q = self.named("grc", "χώρα", "χώρας")
        self.assertEqual(q.nearest({CASE: "a", NUMBER: "s"})[CASE], "a")
        self.assertEqual(q.said(), ["genitive singular", "accusative plural"])


class RoundTest(Base):
    def question(self, tag):
        return Question(GIVE, self.forms.paradigm("grc", "λόγος"), tag=tag)

    def test_what_you_miss_comes_back(self):
        misses = Misses(self.store)
        r = Round(GIVE, misses)
        self.assertTrue(r.waiting)
        its = [self.question(f"n-{n}---m{c}-") for n in "sp" for c in "gda"]
        for q in its:
            r.add(q)
        r.add(None)
        r.answer(False)
        r.answer(True)                                  # only the first answer counts
        r.next()
        self.assertEqual([r.question is its[1], r.done, r.first], [True, 0, 0])
        asked = []
        while r.question:
            asked.append(its.index(r.question))
            r.answer(True)
            r.next()
        self.assertEqual(asked, [1, 2, 3, 0, 4, 5])
        self.assertEqual((r.first, r.there, r.done, len(r.missed)), (5, 6, 6, 1))
        self.assertEqual([(m.lemma, m.what, m.times) for m in misses.of("grc", GIVE)], [("λόγος", "n-s---mg-", 1)])
        self.assertEqual(misses.of("grc", NAME), [])

    def test_known_the_first_time_it_neednt_come_back(self):
        misses, q = Misses(self.store), self.question("n-s---mg-")
        version = self.store.version
        misses.add(q, 5.0)
        misses.add(q, 9.0)
        self.assertEqual([(m.times, m.at) for m in misses.of("grc", GIVE)], [(2, 9.0)])
        misses.known(q)
        self.assertEqual(misses.of("grc", GIVE), [])
        self.assertEqual(self.store.version, version)           # your cards are as they were

    def test_a_round_is_full(self):
        r = Round(TABLE)
        for _ in range(form_drill.SIZE[TABLE]):
            r.add(self.question("n-s---mg-"))
        self.assertTrue(r.all_in)


class MakerTest(Base):
    def test_forms_from_your_texts(self):
        self.know("λόγος", "χώρα", "λύω", "ὁ")
        its = [q for q in self.maker().questions(NAME) if q.found]
        self.assertTrue({q.form for q in its} & {"λόγου", "χώρας", "λύει", "ἔλυσε"})
        for q in its:
            self.assertTrue(q.can_be)
            self.assertEqual(q.found.urn, PLATO)
        self.assertEqual(len({q.paradigm.lemma for q in its}), len(its))

    def test_only_what_you_chose(self):
        self.know("λόγος", "χώρα", "λύω", "πόλις", "ποιέω", "ἀγαθός")
        for drill in (NAME, GIVE, TABLE):
            for only in ("nouns", "tenses", "adjectives"):
                with self.subTest(drill + only):
                    its = list(self.maker("grc", only).questions(drill))
                    self.assertTrue(its)
                    for q in its:
                        tags = q.can_be if drill == NAME else {q.tag} if drill == GIVE else set(q.table.tags())
                        self.assertIn(only, {topic(q.paradigm, t) for t in tags})

    def test_only_what_is_sure_is_asked(self):
        self.know("λόγος", "λύω", "ποιέω", "δίδωμι")
        for q in self.maker().questions(GIVE):
            self.assertIn(q.tag, q.paradigm.sure)
        for q in self.maker().questions(TABLE):
            self.assertTrue(to_fill_in(q.paradigm, q.table))
            self.assertTrue(set(to_ask(q.paradigm, q.table)) <= q.paradigm.sure)

    def test_what_you_missed_comes_first(self):
        misses = Misses(self.store)
        for q in (Question(GIVE, self.forms.paradigm("grc", "πόλις"), tag="n-s---fg-"),
                  Question(GIVE, self.forms.paradigm("grc", "λόγος"), tag="n-p---md-")):
            misses.add(q)
        first, second, *_ = self.maker("grc", misses=misses.of("grc", GIVE)).questions(GIVE)
        self.assertEqual([(q.paradigm.lemma, q.tag, q.before) for q in (first, second)],
                         [("πόλις", "n-s---fg-", True), ("λόγος", "n-p---md-", True)])

    def test_latin_too(self):
        self.know("amō", "rēx")
        for drill in (NAME, GIVE, TABLE):
            self.assertTrue(list(self.maker("la").questions(drill)), drill)

    def test_which_word_is_meant(self):
        """errō is the verb: "a tramp" is errō too, but errōnī isn't asked for."""
        m = self.maker("la", "nouns3")
        self.assertIsNone(m._next("nouns3", ["errō", "volō"], set()))
        self.assertEqual(m._next("nouns3", ["errō", "rēx"], set()).lemma, "rēx")

    def test_the_commonest_words(self):
        for lang, word in (("grc", "λόγος"), ("la", "rēx")):
            self.assertIn(word, common(lang))
        self.assertEqual(set(TOPICS), {t for its in form_drill.TOPICS_OF.values() for t in its})


class CardTest(Base):
    def typed(self, front, back, typed, accents=True):
        return check_form(NS(front=front, back=back, kind="form"), typed, self.vocab, accents).rating

    def test_what_a_form_is(self):
        back = "genitive singular\naccusative plural\nof χώρα: land"
        for typed, rating in (("gen. sg.", RIGHT_7), ("acc pl", RIGHT_7), ("genitive singular", RIGHT_7), ("genitive", NEARLY_7),
                              ("", BLANK), ("dative singular", None), ("genitive plural", None)):
            self.assertEqual(self.typed("χώρας", back, typed), rating, typed)
        either = "genitive plural masculine or neuter\nof ἀγαθός"
        for typed, rating in (("gen pl m", RIGHT_7), ("gen. pl. masc. or neut.", RIGHT_7), ("gen pl", NEARLY_7)):
            self.assertEqual(self.typed("ἀγαθῶν", either, typed), rating, typed)

    def test_a_form_that_is_asked_for(self):
        front = "λύω (loosen)\n2nd singular, aorist optative active"
        for typed, rating in (("λύσειας", RIGHT_7), ("λύσαις", RIGHT_7), ("λυσειας", NEARLY_7), ("", BLANK)):
            self.assertEqual(self.typed(front, "λύσειας", typed), rating, typed)
        self.assertNotEqual(self.typed(front, "λύσειας", "λύσαιμι"), RIGHT_7)
        self.assertNotEqual(self.typed(front, "λύσειας", "λυσαις"), RIGHT_7)            # (not the card's, and without accents)
        self.assertEqual(self.typed(front, "λύσειας", "λυσαις", accents=False), RIGHT_7)


class DialectTest(Base):
    def attic(self, lemma, form, pos="NOUN", feats="", urn=HERODOTUS):
        return self.forms.dialect(lemma, form, pos, feats, urn)

    def test_what_it_is_in_attic(self):
        for lemma, form, pos, urn, said in (
                ("πόλις", "πόλιος", "NOUN", HERODOTUS, ("Ionic", "πόλεως", "268 D")),
                ("χώρα", "χώρης", "NOUN", HERODOTUS, ("Ionic", "χώρας", "214 D")),
                ("ἀφικνέομαι", "ἀπίκετο", "VERB", HERODOTUS, ("Ionic", "ἀφίκετο", "124 D")),
                ("ποιέω", "ἐποιέετο", "VERB", HERODOTUS, ("Ionic", "ἐποιεῖτο", "59 D")),
                ("πόλεμος", "πολέμοιο", "NOUN", HOMER, ("Epic", "πολέμου", "230 D")),
                ("βασιλεύς", "βασιλῆος", "NOUN", HOMER, ("Epic", "βασιλέως", "275 D")),
                ("δίδωμι", "δῶκε", "VERB", HOMER, ("Epic", "ἔδωκε", "438")),
                ("εἰμί", "ἐών", "VERB", HERODOTUS, ("Ionic", "ὤν", "768 D")),
                ("ἐγώ", "ἐμεῖο", "PRON", HOMER, ("Epic", "ἐμοῦ", "325 D"))):
            with self.subTest(form):
                d = self.attic(lemma, form, pos, urn=urn)
                self.assertEqual((d.name, d.attic, d.sections[0]), said)

    def test_silent_when_its_attic_or_not_sure(self):
        for lemma, form, pos, urn in (("λόγος", "λόγου", "NOUN", HERODOTUS), ("λύω", "ἔλυσα", "VERB", HOMER),
                                      ("θάλασσα", "θάλασσα", "NOUN", PLATO), ("χώρα", "χώρας", "NOUN", HERODOTUS),
                                      ("ξξξ", "ξξξ", "NOUN", HERODOTUS), ("λόγος", "λόγοισι", "NOUN", PLATO)):
            with self.subTest(form):
                self.assertIsNone(self.attic(lemma, form, pos, urn=urn))

    def test_what_a_form_of_a_text_is_said_to_be(self):
        self.assertEqual(self.forms.said("grc", "χώρα", "χώρας", "NOUN", "Case=Gen|Number=Sing"), ["genitive singular"])
        self.assertEqual(self.forms.said("grc", "χώρα", "χώρας", "NOUN"), ["genitive singular", "accusative plural"])
        self.assertEqual(self.forms.said("grc", "ξξξ", "ξξξ", "NOUN"), [])
        self.assertEqual(self.forms.said("grc", "ἀφικνέομαι", "ἀπίκετο", "VERB"), ["3rd singular, aorist indicative"])


class SentencesTest(Base):
    def test_the_forms_of_your_texts(self):
        vocab = sentences.snapshot(self.vocab)
        its = {f.form: f for f in sentences.forms(self.path, vocab, "grc")}
        self.assertEqual((its[match_key("λόγου")].lemma, its[match_key("λόγου")].pos), ("λόγος", "NOUN"))
        self.assertEqual({f.pos for f in sentences.forms(self.path, vocab, "la")}, {"NOUN", "VERB"})
        self.assertEqual(sentences.forms(self.path + "x", vocab, "grc"), [])

    def test_a_sentence_with_a_form_and_where_it_is(self):
        vocab = sentences.snapshot(self.vocab)
        form = next(f for f in sentences.forms(self.path, vocab, "grc") if f.form == match_key("λόγου"))
        found = sentences.with_form(self.path, vocab, form, random.Random(1))
        quote = sentences.as_quote(found, self.library)
        where = sentences.form_in(found, quote, self.library, form)
        self.assertEqual(quote.text, "ὁ λόγος ἔλυσε τοῦ λόγου.")
        self.assertEqual(quote.text[where.start:where.end], "λόγου")


if __name__ == "__main__":
    unittest.main()
