"""The Production page and what's under it: the rules (production/rules), the model kept running
(sentence_reader.py), Latin words read in their sentence (latin_morph.LatinInContext), saved
sentences, and the page itself. The sentences were read by the real OdyCy and LatinCy once;
test_production.json has what they said, and the few rows of the form tables they need. Here
a little script stands in for the models. Nothing real is read or written.

Run with:  python -m unittest tests.test_production -v"""
import os
import queue
import sys
import tempfile
import time
import tkinter as tk
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core.store import Store
from scriptorium.lang.languages import match_key
from scriptorium.lang.latin_morph import LatinInContext
from scriptorium.production import checker, gloss, model as production_model, reading, sentence_reader
from scriptorium.production.rules import shared
from scriptorium.production.sentence_reader import SentenceReader, Worker, WorkerError
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.tools import install_latincy, install_odycy
from scriptorium.ui import model_readers, production_page
from scriptorium.ui.language_ui import UI
from tests.tables import DATA, SAMPLES, close_tables, make_data

# tools/read_sentences.py without a model: it says what the real one said
FAKE = '''
import json, sys, os, time
data = json.load(open(sys.argv[1], encoding="utf-8"))
said = {t.rstrip(" .?;"): r for lang in ("grc", "la") for t, r in data[lang]}
stuck = sys.argv[2] if len(sys.argv) > 2 else ""
print("a library says hello")
if len(sys.argv) > 2 and sys.argv[2] == "broken":
    print(json.dumps({"error": "no such model"})); sys.exit()
print(json.dumps({"ready": "fake"}), flush=True)
for line in sys.stdin:
    ask = json.loads(line)
    if any("ὄλοιτο" in t for t in ask["texts"]):
        os._exit(1)
    if stuck == "lines" and any("\\n" in t.strip() for t in ask["texts"]) or stuck and any(stuck in t for t in ask["texts"]):
        time.sleep(600)         # as LatinCy does with some lines of Lucretius
    print(json.dumps({"id": ask["id"], "read": [said.get(t.rstrip(" .?;\\n"), []) for t in ask["texts"]]}), flush=True)
'''


class Folder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = cls.tmp.name
        make_data(cls.dir)
        cls.script = os.path.join(cls.dir, "fake.py")
        with open(cls.script, "w", encoding="utf-8") as f:
            f.write(FAKE)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def command(self, *more):
        return [sys.executable, "-u", self.script, SAMPLES, *more]


class RulesTest(Folder):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.readers = {lang: reading.BUILDERS[lang](cls.dir) for lang in ("grc", "la")}
        cls.tokens = {(lang, t): toks for lang in ("grc", "la") for t, toks in DATA[lang]}

    @classmethod
    def tearDownClass(cls):
        for r in cls.readers.values():
            r.close()
        super().tearDownClass()

    def read(self, lang, text):
        s = self.readers[lang].sentence(text, self.tokens[lang, text])
        checker.check(s)
        return s

    def found(self, lang, text):
        return [(f.rule, f.level) for f in self.read(lang, text).findings]

    def test_good_sentences_are_left_alone(self):
        for lang, texts in (("grc", ["ὁ διδάσκαλος τοὺς μαθητὰς βλέπει.", "ἐν τῇ πόλει οἰκοῦμεν.", "τὰ ζῷα τρέχει.",
                                     "ἐὰν γράφῃ, χαίρω.", "οὐ βλέπω τὸν ἵππον.", "χρῶμαι τῷ βιβλίῳ."]),
                            ("la", ["Puella rosam amat.", "Puella bona rosam videt.", "In urbe habitamus.",
                                    "Cum amicis ambulat.", "Ab urbe venit.", "Amico nocet.", "Mecum ambulat.",
                                    "Amatne puella rosam?", "Fortuna fortes adiuvat."])):
            for t in texts:
                with self.subTest(t):
                    self.assertEqual(self.found(lang, t), [])

    def test_greek_mistakes(self):
        for text, rule, level in (
                ("ὁ διδάσκαλος τοῖς μαθητὰς βλέπει.", "article", production_model.MISTAKE),
                ("ἐν τὴν πόλιν οἰκοῦμεν.", "preposition", production_model.MISTAKE),
                ("οἱ ἄνθρωποι γράφει.", "verb number", production_model.MISTAKE),
                ("ἐὰν γράφει, χαίρω.", "mood", production_model.MISTAKE),
                ("οὐκ βλέπω τὸν ἵππον.", "sound", production_model.MISTAKE),
                ("ὁ καλὴ ἵππος τρέχει.", "adjective", production_model.MISTAKE),
                ("τὸν καλὸν οἰκίαν βλέπω.", "adjective", production_model.CHECK),
                ("χρῶμαι τὸ βιβλίον.", "object", production_model.CHECK),
                # (an adjective to Morpheus; a mistake with the full lookup table, which isn't here, to say it's a noun)
                ("ὁ γεωργοὶ ἐν τοῖς ἀγροῖς πονοῦσιν.", "article", production_model.CHECK),
                ("ὁ κύων ὁ λύκος διώκει.", "two subjects", production_model.CHECK),           # κύων was read as a participle
                ("ὁ ἵππος τρέχαι.", "unknown word", production_model.CHECK)):
            with self.subTest(text):
                self.assertEqual(self.found("grc", text), [(rule, level)])

    def test_a_poetic_form_doesnt_excuse_a_mistake(self):
        """The tables have ἐπιστολή for Homer's accusative of ἐπιστολεύς."""
        self.assertIn(("article", production_model.MISTAKE), self.found("grc", "ὁ παῖς γράφει τὴν ἐπιστολή."))
        self.assertEqual(self.found("grc", "ὁ παῖς γράφει τὴν ἐπιστολήν."), [])

    def test_latin_mistakes(self):
        for text, rule in (("Puella rosas amant.", "verb number"), ("Puella bonus rosam videt.", "adjective"),
                           ("Cum amicos ambulat.", "preposition"), ("A urbe venit.", "sound"),
                           ("Amicum nocet.", "object"), ("Puellae rosas amat.", "verb number"),
                           ("Leo lupus videt.", "two subjects"), ("Puto Socrates sapiens esse.", "infinitive"),
                           ("Puer in silvam habitat.", "place")):
            with self.subTest(text):
                self.assertEqual([r for r, _ in self.found("la", text)], [rule])

    def test_a_verb_whose_forms_or_subject_can_be_something_else(self):
        """The tables have ἔλαβεν for the poets' plural, too; milites could be an object, if it weren't for urbem; and me could
        be a form of meo."""
        for lang, wrong, right, rule in (
                ("grc", "οἱ στρατιῶται τὴν πόλιν ἔλαβεν.", "οἱ στρατιῶται τὴν πόλιν ἔλαβον.", "verb number"),
                ("la", "Milites urbem oppugnavit.", "Milites urbem oppugnaverunt.", "verb number"),
                ("la", "Noli me tangis.", "Noli me tangere.", "noli")):
            with self.subTest(wrong):
                self.assertEqual([r for r, _ in self.found(lang, wrong)], [rule])
                self.assertEqual(self.found(lang, right), [])
        said = self.read("la", "Noli me tangis.").findings[0].text
        self.assertIn("«tangis»", said, "not «me»")

    def test_a_broken_absolute(self):
        for lang, text, words, ref in (("grc", "τοῦ διδασκάλου λέγων, οἱ μαθηταὶ ἀκούουσιν.", (1, 2), "2070"),
                                       ("la", "Urbe captam, hostes fugerunt.", (0, 1), "419")):
            with self.subTest(text):
                f = self.read(lang, text).findings
                self.assertEqual([(x.rule, x.level, x.words, x.ref) for x in f],
                                 [("absolute", production_model.MISTAKE, words, ref)])
        for lang, text in (("grc", "τοῦ διδασκάλου ἀκούων, ὁ μαθητὴς σοφὸς γίγνεται."),      # it goes with ὁ μαθητής
                           ("la", "Urbe capta, hostes fugerunt."), ("la", "Caesar, urbe captus, fugit.")):
            with self.subTest(text):
                self.assertEqual(self.found(lang, text), [])

    def test_what_forbids_in_greek(self):
        self.assertEqual(self.found("grc", "οὐ λάβῃς τὰ χρήματα."), [("negative", production_model.MISTAKE)])
        # (the tables have γράφε as Homer's ἔγραφε as well)
        self.assertEqual(self.found("grc", "οὐ γράφε τὴν ἐπιστολήν."), [("negative", production_model.CHECK)])
        for text in ("οὐ λέγετε ταῦτα, ὦ παῖδες.", "οὐ δεῖ φεύγειν."):
            with self.subTest(text):
                self.assertEqual(self.found("grc", text), [])

    def test_the_article_is_not_the_word_for_or(self):
        """ἡ between two nouns was taken for ἤ, and the second nominative was let through."""
        self.assertEqual(self.found("grc", "ὁ στρατηγὸς ἡ πόλις φυλάττει."), [("two subjects", production_model.CHECK)])
        self.assertEqual(self.found("grc", "ὁ πατὴρ ἢ ἡ μήτηρ ἔρχεται."), [])

    def test_latin_verbs_and_what_goes_with_them(self):
        for text, rule, level in (
                ("Puer patrem paret.", "object", production_model.CHECK),        # read as paro's subjunctive
                ("Utimur arma nostra.", "object", production_model.CHECK),       # arma was read as a nominative
                ("Noli timeas.", "noli", production_model.MISTAKE),
                ("Mater filiam donum dedit.", "giving", production_model.CHECK),
                ("Puer equus videt.", "two subjects", production_model.CHECK)):
            with self.subTest(text):
                self.assertEqual(self.found("la", text), [(rule, level)])
        for text in ("Puer patri paret.", "Puer cenam parat.", "Utimur armis nostris.", "Nolite timere.",
                     "Mater filiae donum dedit."):
            with self.subTest(text):
                self.assertEqual(self.found("la", text), [])
        f = self.read("la", "Puer patrem paret.").findings[0]
        self.assertIn("«paret» (pareo)", f.text)
        self.assertIn("subjunctive of paro", f.text.replace("ō", "o"))

    def test_latin_clauses_with_the_indicative(self):
        for text, rule, ref in (("Nescio quid dicis.", "question", "574"),
                                ("Milites pugnant ut urbem servant.", "mood", "531")):
            with self.subTest(text):
                self.assertEqual([(f.rule, f.level, f.ref) for f in self.read("la", text).findings],
                                 [(rule, production_model.CHECK, ref)])
        for text in ("Nescio quid dicas.", "Dico quod scio.", "Milites pugnant ut urbem servent.", "Ut dixi, Caesar venit.",
                     "Ita est ut dicis."):
            with self.subTest(text):
                self.assertEqual(self.found("la", text), [])

    def test_a_finding_says_why_and_where(self):
        f = self.read("grc", "ὁ διδάσκαλος τοῖς μαθητὰς βλέπει.").findings[0]
        self.assertEqual((f.words, f.ref), ((2, 3), "1020"))
        self.assertIn("«τοῖς» is dative plural", f.text)
        self.assertIn("accusative plural", f.text)

    def test_every_rule_names_a_section_or_none(self):
        from scriptorium.grammar import rules as grammar_rules
        self.assertTrue(all(n.isdigit() for _, n, _ in grammar_rules.PREPOSITIONS))
        for lang, rows in (("grc", DATA["grc"]), ("la", DATA["la"])):
            for t, _ in rows:
                for f in self.read(lang, t).findings:
                    self.assertTrue(f.ref == "" or f.ref.isdigit(), f)
                    self.assertTrue(all(0 <= i < 8 for i in f.words))

    def test_the_gloss(self):
        s = self.read("grc", "ὁ διδάσκαλος τοὺς μαθητὰς βλέπει.")
        w = s.words
        self.assertEqual(gloss.parse_names(w[0], "grc"), ("article", "nominative masculine singular"))
        self.assertEqual(gloss.parse_short(w[3], "grc"), "acc. pl. m.")
        self.assertEqual(gloss.parse_short(w[4], "grc"), "pres. ind. act. 3 sg.")
        self.assertEqual([gloss.job(s, x) for x in w], ["goes with «διδάσκαλος»", "subject of «βλέπει»",
                                                       "goes with «μαθητὰς»", "object of «βλέπει»", "main verb"])
        s = self.read("la", "Puella rosam amat.")
        self.assertEqual([x.lemma for x in s.words], ["puella", "rosa", "amo"])     # LatinCy said rodo for rosam
        self.assertIn("ablative", " ".join(gloss.can_be(s.words[0], "la")[0][1]))

    def test_accents_are_filled_in(self):
        a = self.readers["grc"].accents
        text, choices = a.fill("ο διδασκαλος τους μαθητας βλεπει")
        self.assertEqual(text, "ὁ διδάσκαλος τοὺς μαθητὰς βλέπει")
        text, choices = a.fill("ἐν τῇ πόλει οἰκοῦμεν.")             # nothing to fill in
        self.assertEqual((text, choices), ("ἐν τῇ πόλει οἰκοῦμεν.", []))

    def test_subjunctives_the_table_lacks(self):
        r = self.readers["grc"]
        self.assertFalse(r.morph.analyses("τρέχῃ"))
        self.assertIn(("τρέχω", "v3spsa---"), r.readings("τρέχῃ"))
        self.assertEqual(r._subjunctive(match_key("ἵππῃ")), [])

    def test_contracted_subjunctives_the_table_lacks(self):
        """ἐὰν ἀδικῇς was called a mistake: the table has only ἀδικεῖς."""
        r = self.readers["grc"]
        table = {match_key(f): [("ἀδικέω", tag)] for f, tag in (("ἀδικεῖς", "v2spia---"), ("ἀδικοῦσιν", "v3ppia---"),
                                                               ("ἀδικούμεθα", "v1ppie---"))}
        with mock.patch.object(r.morph, "analyses", lambda form, loose=False: table.get(match_key(form), [])):
            for form, tag in (("ἀδικῇς", "v2spsa---"), ("ἀδικῶσιν", "v3ppsa---"), ("ἀδικώμεθα", "v1ppse---")):
                self.assertEqual(r.readings(form), [("ἀδικέω", tag)], form)

    def test_at_home_is_not_who(self):
        """Domi maneo cum aeger sim: aeger was said to describe Domi, and not to agree with it."""
        def word(i, start, form, lemma, pos, dep, head, cng=(), fin=(), feats="", tag="n"):
            w = production_model.Word(i, start, start + len(form), form, lemma, pos, feats, dep, head, [(lemma, tag)])
            w.cng, w.fin = set(cng), set(fin)
            return w
        for place, subject in (("Domi", False), ("Agri", True)):
            words = [word(0, 0, place, "domus", "NOUN", "obl", 1, {("Nom", "p", "f"), ("Loc", "s", "f")}),
                     word(1, 5, "maneo", "maneo", "VERB", "ROOT", None, (), {("1", "s", "i")}, "VerbForm=Fin", "v"),
                     word(2, 11, "cum", "cum", "SCONJ", "mark", 3, tag="c"),
                     word(3, 15, "aeger", "aeger", "ADJ", "advcl", 1, {("Nom", "s", "m")}, tag="a"),
                     word(4, 21, "sim", "sum", "AUX", "cop", 3, (), {("1", "s", "s")}, "VerbForm=Fin", "v")]
            s = production_model.Sentence("la", f"{place} maneo cum aeger sim.", words)
            self.assertEqual([f.rule for f in shared.predicates(s)], ["predicate"] if subject else [], place)

    def test_latin_words_in_their_sentence(self):
        la = LatinInContext(os.path.join(self.dir, "latin.db"))
        got = la.words("Amatne puella rosam?", self.tokens["la", "Amatne puella rosam?"])
        self.assertEqual([w[2] for w in got], ["Amat", "ne", "puella", "rosam"])
        self.assertEqual(got[0][3:5], ("amo", "VERB"))
        self.assertEqual([w[6] for w in got], [[0], [], [1], [2]])
        for text, pos in (("Cum amicis ambulat.", "ADP"),):
            self.assertEqual(la.words(text, self.tokens["la", text])[0][4], pos)
        close_tables(la)

    def test_sentences(self):
        self.assertEqual([t for _, t in reading.sentences("τίς εἶ; ἐγώ εἰμι. χαῖρε", "grc")],
                         ["τίς εἶ;", "ἐγώ εἰμι.", "χαῖρε"])
        self.assertEqual(reading.as_read("Puella cantat.", "la"), "Puella cantat .")


class ReaderTest(Folder):
    def wait(self, r, n, sec=30):
        end = time.time() + sec
        while time.time() < end:
            try:
                got = r.got.get(timeout=0.1)
            except Exception:  # noqa: BLE001  (queue.Empty)
                continue
            if got.n == n:
                return got
        self.fail("no answer")

    def test_worker(self):
        w = Worker(self.command())
        self.assertEqual(w.model, "fake")
        self.assertEqual(len(w.read(["Puella rosam amat .", "nobody knows this"])), 2)
        self.assertTrue(w.running)
        w.close()
        self.assertFalse(w.running)
        with self.assertRaisesRegex(WorkerError, "no such model"):
            Worker(self.command("broken"))
        with self.assertRaises(WorkerError):
            Worker([os.path.join(self.dir, "isnt-there.exe")])

    def test_reads_checks_and_starts_again(self):
        r = SentenceReader("grc", self.dir, self.command)
        got = self.wait(r, r.ask("ο διδασκαλος τοις μαθητας βλεπει."))
        self.assertEqual((got.error, got.missing), ("", False))
        self.assertTrue(got.text.startswith("ὁ διδάσκαλος τοῖς "))
        n = r.ask("ὁ διδάσκαλος ὄλοιτο.")
        self.assertIn("OdyCy", self.wait(r, n).error)                  # the model stopped; the page says so
        got = self.wait(r, r.ask("ὁ διδάσκαλος τοῖς μαθητὰς βλέπει."))     # and it's started again
        self.assertEqual([f.rule for f in got.sentences[0].findings], ["article"])
        r.close(wait=10)
        self.assertFalse(r.loading)

    def test_two_windows_share_it(self):
        """The sentence window asks for its own, into a queue of its own: neither loses the other's answer."""
        r, mine = SentenceReader("la", self.dir, self.command), queue.Queue()
        n = r.ask("Puella rosam amat.")
        r.read(["dropped, as another comes"], mine)
        m = r.read(["Puella rosam amat ."], mine)
        self.assertEqual(self.wait(r, n).sentences[0].words[0].form, "Puella")
        got = mine.get(timeout=15)
        while got.n != m:                                               # (the first may have been read already)
            got = mine.get(timeout=15)
        self.assertEqual([t[0] for t in got.texts[0]][:3], ["Puella", "rosam", "amat"])
        broken = SentenceReader("la", self.dir, lambda: self.command("broken"))
        broken.read(["Puella"], mine)
        self.assertIn("LatinCy couldn't read it", mine.get(timeout=15).error)
        for x in (r, broken):
            x.close(wait=10)

    def test_no_tables_yet(self):
        with tempfile.TemporaryDirectory() as empty:
            r = SentenceReader("grc", empty, self.command)
            self.assertTrue(self.wait(r, r.ask("ὁ ἵππος")).missing)
            r.close(wait=10)

    def test_let_go_when_idle(self):
        with mock.patch.object(sentence_reader, "IDLE", 0.2):
            r = SentenceReader("la", self.dir, self.command)
            self.wait(r, r.ask("Puella rosam amat."))
            run = r._run
            if run is not None:
                run.thread.join(15)
            self.assertIsNone(r._run)
            self.assertEqual(self.wait(r, r.ask("Puella rosam amat.")).error, "")
            r.close(wait=10)

    def test_the_importer_reads_latin_with_it(self):
        from scriptorium.importing import lemmatizers
        with mock.patch.object(sentence_reader, "Worker", lambda command: Worker(self.command())):
            engine = lemmatizers.latin_engine(self.dir, "a python")
        self.assertEqual(engine.name, "latincy")
        rows = list(engine.lemmatize(["Puella rosam amat.", "Ab urbe venit."]))
        self.assertEqual([[w[3] for w in r] for r in rows], [["puella", "rosa", "amo"], ["ab", "urbs", "venio"]])
        self.assertEqual(tuple(rows[0][1][:3]), (7, 12, "rosam"))
        engine.close()
        close_tables(engine.tables)
        with mock.patch.object(lemmatizers, "log"):                     # it doesn't start: the tables alone
            engine = lemmatizers.latin_engine(self.dir, os.path.join(self.dir, "no-python.exe"))
        self.assertEqual(engine.name, "whitaker")
        close_tables(engine)


class StuckTest(Folder):
    """LatinCy never comes to an end with some passages. The import mustn't wait for it."""

    def engine(self, stuck):
        from scriptorium.importing import lemmatizers
        self.started = []

        def start(command):
            self.started.append(Worker(self.command(stuck)))
            return self.started[-1]
        for p in (mock.patch.object(sentence_reader, "Worker", start), mock.patch.object(lemmatizers, "log", self.log),
                  mock.patch.multiple(lemmatizers.LatinCy, LIMIT=1.5, ALONE=1.0)):
            p.start()
            self.addCleanup(p.stop)
        engine = lemmatizers.latin_engine(self.dir, "a python")
        self.addCleanup(close_tables, engine.tables)
        self.addCleanup(engine.close)
        return engine

    def log(self, line):
        self.logged.append(line)

    def setUp(self):
        self.logged = []

    def test_a_model_that_takes_too_long_is_stopped(self):
        w = Worker(self.command("rosam"))
        self.addCleanup(w.close)
        self.assertEqual(len(w.read(["Ab urbe venit."], 20)), 1)
        t = time.time()
        with self.assertRaises(sentence_reader.WorkerStuck):
            w.read(["Puella rosam amat."], 0.5)
        self.assertLess(time.time() - t, 10)
        w.proc.wait(5)
        self.assertFalse(w.running)

    def test_it_stops_by_itself_when_the_import_was_cancelled(self):
        code = ("import scriptorium.tools.read_sentences as r\n"
                "class Stuck:\n"
                "    def pipe(self, texts):\n"
                "        while texts != ['Ab urbe venit.']: pass\n"
                "        return []\n"
                "r.load = lambda lang: ('fake', Stuck())\n"
                "r.main()\n")
        w = Worker([sys.executable, "-c", code, "--lang", "la"])
        self.addCleanup(w.close)
        self.addCleanup(w.proc.kill)
        self.assertEqual(w._read(["Ab urbe venit."], 1), [])
        time.sleep(1.5)
        self.assertTrue(w.running, "only while it's reading")
        with self.assertRaises(WorkerError):
            w._read(["Puella rosam amat."], 1)              # nobody stops it from here
        w.proc.wait(10)

    def test_a_passage_it_cant_finish_is_read_in_pieces(self):
        engine = self.engine("lines")
        two, one = "Puella rosam amat.\nAb urbe venit.", "Amico nocet."
        rows = list(engine.lemmatize([one, two, one]))
        self.assertEqual([[w[3] for w in r] for r in rows], [["amicus", "noceo"], ["puella", "rosa", "amo", "ab", "urbs", "venio"],
                                                             ["amicus", "noceo"]])
        self.assertEqual([two[s:e] for s, e, *_ in rows[1]], [w[2] for w in rows[1]], "in their places in the passage")
        self.assertEqual(rows[1][1][5], "Case=Acc|Gender=Fem|Number=Sing", "still read by the model, in its sentence")
        self.assertEqual(len(self.started), 3, "once for the batch, once for the passage")
        self.assertEqual(len(self.logged), 1)
        self.assertIn("Puella rosam amat", self.logged[0])

    def test_a_line_it_cant_finish_is_left_to_the_tables(self):
        engine = self.engine("rosam")
        text = "Ab urbe venit.\nPuella rosam amat."
        row, = engine.lemmatize([text])
        self.assertEqual([w[2] for w in row], ["Ab", "urbe", "venit", "Puella", "rosam", "amat"])
        self.assertEqual([text[s:e] for s, e, *_ in row], [w[2] for w in row])
        self.assertEqual(match_key(row[4][3]), "rosa")
        self.assertIn("Whitaker", self.logged[-1])
        self.assertTrue(engine.worker.running, "ready for the next passage")

    def test_where_a_passage_is_divided(self):
        from scriptorium.importing.lemmatizers import halfway
        prose = "Arma uirumque cano. " * 4 + "Troiae qui primus ab oris Italiam fato profugus."
        verse = "\n".join(["quippe ubi imaginibus fumi nebulaeque movetur"] * 4)
        line = "quod genus in somnis sopiti ubi cernimus alte exhalare uaporem altaria"
        for text, first in ((prose, "Arma uirumque cano. " * 3), (verse, verse[:92]), ("Ab urbe.\nVenit.\n", "Ab urbe.\n"),
                            (line, "quod genus in somnis sopiti ubi ")):
            with self.subTest(text):
                self.assertEqual(text[:halfway(text, 60)], first)
        for text in ("Puella rosam amat.\n", "rosam", "a" * 200):
            with self.subTest(text):
                self.assertIsNone(halfway(text, 60))


class TextTest(unittest.TestCase):
    def test_beta_code(self):
        self.assertEqual(production_page.from_beta("o( i(/ppos tre/xei."), "ὁ ἵππος τρέχει.")
        self.assertEqual(production_page.from_beta("ὁ ἵππος tre/xei."), "ὁ ἵππος τρέχει.")
        self.assertEqual(production_page.from_beta("ὁ ἵππος (τρέχει)."), "ὁ ἵππος (τρέχει).")

    def test_runs(self):
        self.assertEqual(production_page.sentence_runs("«τοῖς» is dative; it's οὐ", "grc"),
                         [["τοῖς", "gb"], [" is dative; it's ", ""], ["οὐ", "g"]])

    def test_short_gloss(self):
        self.assertEqual(production_page.short_gloss("a learner, pupil (in school); disciple"), "a learner, pupil")
        long = production_page.short_gloss("to have one thing, then another thing, then yet another")
        self.assertTrue(long.endswith("…") and len(long) <= 31)

    def test_excerpt(self):
        short = [["ἵππος", "h"], [", ὁ, ", ""], ["horse", "tr"]]
        self.assertEqual(production_page.excerpt(short), (short, True))
        long = [["λύω", "h"], [" forms" * 200, "f"], ["I.", "n"], [" ", ""], ["loose", "tr"], [" more" * 300, ""]]
        runs, whole = production_page.excerpt(long)
        text = "".join(r[0] for r in runs)
        self.assertFalse(whole)
        self.assertTrue(text.startswith("λύω") and "I. loose more" in text and len(text) < 700)

    def test_without_gender(self):
        self.assertEqual(production_page.without_gender("nominative feminine or masculine singular"),
                         "nominative singular")


class StoreTest(unittest.TestCase):
    def test_saved_sentences(self):
        with tempfile.TemporaryDirectory() as d:
            s = Store(os.path.join(d, "cards.db"))
            a = s.save_composition("grc", "ὁ ἵππος")
            b = s.save_composition("la", "Equus currit.")
            self.assertEqual(s.save_composition("grc", "ὁ ἵππος τρέχει.", a), a)
            self.assertEqual({r["id"]: r["text"] for r in s.compositions()}, {a: "ὁ ἵππος τρέχει.", b: "Equus currit."})
            s.delete_composition(b)
            self.assertEqual([r["id"] for r in s.compositions()], [a])
            s.db.close()


class InstallTest(unittest.TestCase):
    """What removing one model leaves of the other's. (Nothing is installed.)"""

    def test_the_python_stays_while_the_other_needs_it(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, LOCALAPPDATA=d), \
                mock.patch.object(install_odycy, "log"):
            base = os.path.join(d, "Scriptorium")
            for sub in ("python", "nlp-venv", "latin-venv", "uv"):
                os.makedirs(os.path.join(base, sub))
            install_odycy.remove(install_latincy.LATINCY)
            self.assertEqual(sorted(os.listdir(base)), ["nlp-venv", "python"])
            install_odycy.remove()
            self.assertEqual(os.listdir(base), [])

    def test_pinned(self):
        for kit in (install_odycy.ODYCY, install_latincy.LATINCY):
            self.assertRegex(kit.digest, r"^[0-9a-f]{64}$")
            self.assertRegex(kit.url, r"^https://huggingface\.co/.+/resolve/[0-9a-f]{40}/")
        self.assertNotEqual(install_odycy.ODYCY.venv, install_latincy.LATINCY.venv)


class PageTest(Folder):
    """The page, with the fake model: what it shows for a sentence, and that it never says one is right."""

    def setUp(self):
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("1100x800")
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append(e)
        self.data = tempfile.TemporaryDirectory()
        store = Store(os.path.join(self.data.name, "cards.db"))
        self.app = NS(root=self.root, scale=1.0, dir=self.dir, store=store, setup=None, model_ok={"grc": True, "la": True},
                      lexicon=Lexicon(os.path.join(self.dir, "lexicon.db")))
        self.went = []
        mgr = NS(app=self.app, s=1.0, top=self.root, showing=lambda tab: True, show_page=self.went.append, pages={})
        self.patches = [mock.patch.object(production_page, "nlp_python", lambda lang="grc": self.python),
                        mock.patch.object(model_readers, "tool_command", lambda *a: self.command())]
        self.python = sys.executable
        for p in self.patches:
            p.start()
        self.page = production_page.ProductionPage(mgr, self.root)
        self.page.frame.pack(fill="both", expand=True)
        self.root.update()

    def tearDown(self):
        for lang in ("grc", "la"):
            self.page.let_go(lang)
        self.page.close()
        self.app.store.db.close()
        lex = self.app.lexicon
        for db in (lex.grc.db, lex.la.db, *(getattr(m, "db", None) for m in (lex.grc.morph, lex.la.morph))):
            if db is not None:
                db.close()
        self.root.update()
        self.root.destroy()
        for p in self.patches:
            p.stop()
        self.data.cleanup()
        self.assertEqual(self.errors, [])

    def check(self, text):
        self.page.new()
        self.page.box.insert("1.0", text)
        self.page.check()
        end = time.time() + 30
        while self.page.asked is not None and time.time() < end:
            self.root.update()
            time.sleep(0.01)
        self.root.update()
        return self.page.lt.t.get("1.0", "end")

    def test_a_mistake(self):
        said = self.check("o( didaskalos tois maqhtas blepei.")
        self.assertIn("Looks like a mistake", said)
        self.assertIn("Smyth § 1020", said)
        self.assertIn(UI["grc"].caveat, said)
        self.assertIn(production_page.NOT_A_NO, said)
        self.assertIn("article, dative masculine plural; goes with μαθητὰς", said)
        self.assertEqual(self.page.text(), "ὁ διδάσκαλος τοῖς μαθητὰς βλέπει.")
        self.assertEqual([str(x) for x in self.page.box.tag_ranges(production_model.MISTAKE)], ["1.13", "1.17", "1.18", "1.25"])

    def test_nothing_noticed_isnt_correct(self):
        said = self.check("ὁ διδάσκαλος τοὺς μαθητὰς βλέπει.")
        self.assertIn(production_page.NOTHING, said)
        self.assertIn("doesn't mean it's correct", said)
        self.assertEqual(said.count("correct"), 1)
        self.assertNotIn("Looks like a mistake", said)

    def test_the_name_says_experimental(self):
        from scriptorium.ui.practice_page import TABS
        self.assertIn("[EXPERIMENTAL]", production_page.TITLE)
        self.assertEqual(TABS["production"][0], production_page.TITLE)

    def test_latin_saving_and_what_was_in_the_box(self):
        p = self.page
        p.box.insert("1.0", "ὁ ἵππος")
        p.set_lang("la")
        self.assertEqual(p.text(), "")
        self.assertIn("Check this", self.check("Puella rosas amant."))
        p.save()
        self.assertEqual([r["text"] for r in self.app.store.compositions()], ["Puella rosas amant."])
        p.set_lang("grc")
        self.assertEqual(p.text(), "ὁ ἵππος")
        p.toggle_saved()
        self.assertIn("Puella rosas amant.", p.lt.t.get("1.0", "end"))
        p.open_saved(self.app.store.compositions()[0]["id"])
        self.assertEqual((p.lang, p.text()), ("la", "Puella rosas amant."))

    def test_without_the_model(self):
        self.python = None
        self.page.refresh()
        self.root.update()
        self.assertFalse(self.page.work.winfo_ismapped())
        texts = []
        walk = [self.page.setup]
        while walk:
            w = walk.pop()
            walk += w.winfo_children()
            texts.append(str(w.cget("text")) if "text" in w.keys() else "")
        self.assertIn("Install OdyCy", " ".join(texts))
        self.python = sys.executable
        self.page.refresh()
        self.root.update()
        self.assertTrue(self.page.work.winfo_ismapped())


if __name__ == "__main__":
    unittest.main()
