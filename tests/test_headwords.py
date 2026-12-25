"""Greek headwords the lemmatizer gets wrong and the words themselves settle: τις and τίς (lang/tis.py), ἑνός, δεῖ and
names; and putting them right in a library that's already there (texts/mend.py, step 2 of texts/schema.py), with your
own choices of headword following (core/carry.py). Small made-up files in a temporary folder.

Run with:  python -m unittest tests.test_headwords -v
"""
import json
import os
import sqlite3
import tempfile
import unittest
from unittest import mock

from scriptorium.core.carry import carry_over
from scriptorium.core.store import Store
from scriptorium.importing.lemmatizers import lemmatize_passages
from scriptorium.importing.writer import LibraryWriter
from scriptorium.lang import tis
from scriptorium.lang.greek import WORD_RE, bare, match_key
from scriptorium.lang.lemmafix import MORPH_VERSION, Resolver, possible_parse
from scriptorium.production.words import ENCLITIC, ENCLITIC_BARE
from scriptorium.texts import mend, schema
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.library import Library
from tests.tables import DICTIONARY

TEXT = "urn:cts:greekLit:tlg0001.tlg001"
LATIN = "urn:cts:latinLit:phi0001.phi001"


def which(text: str) -> str | None:
    """The headword of the form marked *so* in the text."""
    start = text.index("*")
    text = text.replace("*", "", 1)
    end = text.index("*")
    return tis.headword(text.replace("*", "", 1), start, end)


class AccentsTest(unittest.TestCase):
    """What the accents say, with examples from the texts themselves."""

    def test_someone(self):
        for text in ("εἰ μέν *τις* ἀνήρ", "ὥς *τι* καλόν", "ἀνδρῶν *τινῶν* ἐστιν", "ἄνδρα *τινὰ* εἶδον",
                     "*τινὲς* λέγουσι",
                     "*τινές* εἰσιν", "ἤ *τιν’* ἄλλον", "οὐδέ *τὶ* εἶπεν", "ἐπί *τισι* παρανομίαις",
                     "καὶ εἴ *τίς* τι ἀγαθὸν ἢ κακὸν ποιήσειεν", "ἄνθρωπός *τίς* ἐστιν", "οὐδέ *τί* μιν χρή",
                     "δῶρόν *τί* μοι ἔδωκεν", "ὅ *τι* βούλοιτο"):
            self.assertEqual(which(text), tis.SOMEONE, text)

    def test_who(self):
        for text in ("*τίς* εἶ;", "*τίνος* ἐστίν;", "εἰπὲ *τίς* ἐστιν ὁ λόγος", "καὶ *τίς* ἐστιν ὁ λέγων σοι",
                     "ἢ *τί* ἐποίησας;",
                     "Κροῖσε, *τίς* σε ἔπεισε;", "*τί* ποτε λέγει ὁ θεός;", "ὁ ἄνθρωπος *τίς* ἐστιν;", "ἐν *τίνι* τόπῳ",
                     "λέγοντες *Τί* ἐστιν τοῦτο", "*τίν’* εἶδες;", "τὸ σὸν *τί* ἐστι πρᾶγμα;"):
            self.assertEqual(which(text), tis.WHO, text)

    def test_undecided(self):
        for text in ("οὐκ ᾔδει *τίς* ἐστιν", "ἀρρωδέων μὴ *τί* οἱ ἐξ αὐτῶν γένηται", "τόν ῥα μάλιστα *τῖ’* Ἀγαμέμνων",
                     "ὁ *λόγος* καλός", "*τίει* αὐτόν"):
            self.assertIsNone(which(text), text)

    def test_a_stop_before_or_after(self):
        self.assertEqual(which("ἄνθρωπός. *τίς* ἐστιν;"), tis.WHO, "«τις» can't start a sentence")
        self.assertEqual(which("ὁ ποιητής *τίς*; ἐστὶν"), tis.WHO)

    def test_the_lemmatizers_own_words(self):
        """What it calls each word, and what's made of it."""
        def said(text: str, form: str, lemma: str, pos: str, feats: str) -> tuple:
            at = text.index(form)
            return tis.settle([(at, at + len(form), form, lemma, pos, feats)], text)[0][3:]
        self.assertEqual(said("ἄνδρα τινὰ εἶδον", "τινὰ", "τὶς", "DET", "Case=Acc"), ("τις", "DET", "Case=Acc"))
        self.assertEqual(said("οὐκ ᾔδει τίς ἐστιν", "τίς", "τὶς", "PRON", ""), ("τις", "PRON", ""),
                         "undecided: its answer")
        self.assertEqual(said("οὐκ ᾔδει τίς ἐστιν", "τίς", "τίς", "PRON", ""), ("τίς", "PRON", ""))
        self.assertEqual(said("ἐπί τισι παρανομίαις", "τισι", "τίσις", "NOUN", "Case=Dat|Gender=Fem|Number=Plur"),
                         ("τις", "PRON", "Case=Dat|Number=Plur"), "it can't be vengeance without an accent")
        self.assertEqual(said("τὴν τίσιν ταύτην", "τίσιν", "τίσις", "NOUN", "Case=Acc"), ("τίσις", "NOUN", "Case=Acc"))
        self.assertEqual(said("εἰ μέν τις ἀνήρ", "τις", "τίς", "PRON", "Case=Nom|PronType=Int"),
                         ("τις", "PRON", "Case=Nom"))

    def test_it_needs_no_dictionary(self):
        class Engine:
            def lemmatize(self, chunks):
                for text in chunks:
                    yield [(m.start(), m.end(), m.group(), "τὶς" if m.group().startswith("τι") else m.group(), "DET", "")
                           for m in WORD_RE.finditer(text)]
        got = lemmatize_passages(Engine(), [("1", "l", "ἀνὴρ δέ"), ("2", "l", "τινὰ εἶδεν")])
        self.assertEqual(got[1][0], (0, 4, "τινὰ", "τις", "DET", ""))


class RepairTest(unittest.TestCase):
    """The repair step (lemmafix.Resolver), with a small dictionary."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "lexicon.db")
        db = sqlite3.connect(path)
        db.executescript("CREATE TABLE shortdefs (head TEXT, key TEXT, bare TEXT, rank INTEGER);"
                         "CREATE TABLE entries (head TEXT, key TEXT);")
        for head in ("εἷς", "εἵς", "Ἰησοῦς", "λόγος", "ἕνος", "Οὐρανία", "οὐράνιος", "μηδίζω", "Ἑλληνικός", "Ἀφροδίσιος", "ἀφροδισιάζω",
                     "Καλλιστώ", "καλός", "μῆδος", "Μῆδος", "Ὠκεανός", "ὠκεανός", "ἄρα", "ῥαίνω"):
            db.execute("INSERT INTO shortdefs VALUES (?, ?, '', 1)", (head, match_key(head)))
        db.commit()
        db.close()
        forms = os.path.join(tmp.name, "morph.db")
        db = sqlite3.connect(forms)
        db.executescript("CREATE TABLE forms (key TEXT, bare TEXT, lemma TEXT, tag TEXT); CREATE TABLE meta (key, value);")
        db.executemany("INSERT INTO forms VALUES (?, ?, ?, ?)", [(match_key(f), bare(f), lemma, tag) for f, lemma, tag in (
            ("οὐράνια", "Οὐρανία", "n-s---fn-"), ("οὐράνια", "οὐράνιος", "a-p---nn-"), ("οὐράνια", "οὐράνιος", "a-p---na-"),
            ("ἐμήδιζον", "μηδίζω", "v1siia---"), ("ἐμήδιζον", "μηδίζω", "v3piia---"),
            ("ἀφροδισίων", "Ἀφροδίσιος", "a-p---ng-"), ("ἀφροδισίων", "ἀφροδισιάζω", "t-sfpamn-"),
            ("καλλίστου", "καλός", "a-s---mgs"), ("καλλίστου", "Καλλιστώ", "n-s---fg-"),
            ("μῆδοι", "Μῆδος", "n-p---mn-"), ("μήδων", "Μῆδος", "n-p---mg-"), ("μήδων", "μῆδος", "n-p---ng-"))])
        db.execute("INSERT INTO meta VALUES ('version', ?)", (MORPH_VERSION,))
        db.commit()
        db.close()
        self.resolver = Resolver(path, forms)
        self.addCleanup(self.resolver.morph.db.close)

    def test_one(self):
        self.assertEqual(self.resolver.resolve("ἑνός", "εἵς", "ADJ", "Case=Gen"), ("εἷς", "ADJ", "Case=Gen"))
        self.assertEqual(self.resolver.resolve("εἵς", "εἵς", "VERB", "")[0], "εἵς", "that form isn't one of them")

    def test_a_name_gets_its_capital(self):
        for pos in ("PROPN", "NOUN"):
            self.assertEqual(self.resolver.resolve("Ἰησοῦν", "ἰησοῦς", pos, ""), ("Ἰησοῦς", "PROPN", ""))
        self.assertEqual(self.resolver.resolve("Λόγος", "λόγος", "NOUN", ""), ("λόγος", "NOUN", ""))

    def test_a_small_letter_is_no_name(self):
        def read(*word: str) -> tuple:
            return self.resolver.resolve(*word, "Case=Nom")[:2]
        self.assertEqual(read("οὐράνια", "οὐράνιον", "NOUN"), ("οὐράνιος", "ADJ"), "the things in heaven, not the Muse")
        self.assertEqual(read("Οὐράνια", "οὐράνιον", "NOUN"), ("Οὐρανία", "PROPN"), "this one has its capital")
        self.assertEqual(read("καλλίστου", "κάλλιστος", "ADJ"), ("καλός", "ADJ"), "not Callisto")
        self.assertEqual(read("ἀφροδισίων", "ἀφροδισῖος", "ADJ")[0], "Ἀφροδίσιος", "which has a capital in the dictionaries")
        self.assertEqual(read("ἐμήδιζον", "μηδίζω", "PROPN"), ("μηδίζω", "VERB"), "the lemmatizer said it was one")
        self.assertEqual(read("ἑλληνικῶς", "Ἑλληνικός", "PROPN"), ("Ἑλληνικός", "PROPN"), "the dictionaries have no other")

    def test_dei_is_never_past(self):
        past = "Aspect=Imp|Mood=Ind|Number=Sing|Person=3|Tense=Past|VerbForm=Fin|Voice=Act"
        self.assertIn("Tense=Pres", possible_parse(None, "δεῖ", "δεῖ", "VERB", past)[1])
        self.assertEqual(possible_parse(None, "ἔδει", "δεῖ", "VERB", past), ("VERB", past))

    def test_shortened_words_that_lean_on_the_one_before(self):
        for word in ("γ’", "τ’", "μ’", "ποτ’"):
            self.assertIn(match_key(word), ENCLITIC)
        self.assertNotIn("δ", ENCLITIC_BARE, "δέ isn't one")


    def read(self, text: str, **lemmas: str) -> list[tuple]:
        """[(headword, part of speech)] of each word, when the lemmatizer says this of them, or the word itself."""
        toks = [(m.start(), m.end(), m[0], lemmas.get(bare(m[0]), m[0]), "NOUN", "") for m in WORD_RE.finditer(text)]
        return [t[3:5] for t in self.resolver.repair(toks, text)]

    def test_of_two_that_differ_by_a_capital_the_name(self):
        """Μῆδοι had been read as counsels, 133 times in Herodotus and Thucydides."""
        median = ("Μῆδος", "PROPN")
        self.assertEqual(self.read("λόγος Μήδων", μηδων="μῆδος")[1], median)
        self.assertEqual(self.read("λόγος. Μῆδοι", μηδοι="μῆδος")[1], median, "a sentence begins, but it can't be the other")
        self.assertEqual(self.read("λόγος. Μήδων", μηδων="μῆδος")[1], ("μῆδος", "NOUN"), "and here it can")
        self.assertEqual(self.read("λόγος μήδων", μηδων="μῆδος")[1], ("μῆδος", "NOUN"))
        self.assertEqual(self.read("λόγος Μήδων", μηδων="Μῆδος")[1], median, "a name even so, not a noun")
        self.assertEqual(self.read("λόγος Λόγος")[1], ("Λόγος", "NOUN"), "there's no such name")

    def test_homers_rha(self):
        self.assertEqual(self.read("ὅς ῥ’ ὠκεανός", ρ="ῥαίνω")[1], ("ἄρα", "PART"), "it isn't sprinkling")


class DictionaryTest(unittest.TestCase):
    def test_a_name_and_a_word_that_look_alike(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "lexicon.db")
            db = sqlite3.connect(path)
            db.executescript(DICTIONARY)
            db.executemany("INSERT INTO shortdefs VALUES (?, ?, ?, ?, 'x', 1)", [
                (h, match_key(h), bare(h), g) for h, g in (("μῆδος", "counsels"), ("ῥώμη", "strength"), ("λόγος", "word"))])
            db.executemany("INSERT INTO entries (dict, head, key, bare, forms, gloss, runs) VALUES (?, ?, ?, ?, '', ?, '')", [
                (d, h, match_key(h), bare(h), g) for d, h, g in (("ml", "μῆδος", "counsels, plans"), ("ml", "Μῆδος", "a Mede"),
                                                                ("ml", "ῥώμη", "strength"), ("lsj", "Ῥώμη", ""))])
            db.commit()
            db.close()
            lex = Lexicon(path)
            self.assertEqual([lex.name_of(h) for h in ("μῆδος", "Μῆδος", "λόγος")], ["Μῆδος", "Μῆδος", ""])
            self.assertEqual([lex.gloss(h) for h in ("μῆδος", "Μῆδος", "ῥώμη", "Λόγος")],
                             ["counsels", "a Mede", "strength", "word"])
            self.assertEqual(lex.gloss("Ῥώμη"), "", "Rome isn't strength, even where nothing says what it is")
            self.assertEqual([[e["head"] for e in lex.entries(h)] for h in ("Μῆδος", "μῆδος")],
                             [["Μῆδος", "μῆδος"], ["μῆδος", "Μῆδος"]], "the one that was asked for comes first")
            for part in lex.parts.values():
                if part.db is not None:
                    part.db.close()


def library(path: str) -> None:
    """A library as 1.3.2 left it: τις and τίς mixed up, names small, ἑνός under a headword that isn't one."""
    db = sqlite3.connect(path)
    db.executescript(schema.TABLES)
    heads = ["τίς", "τις", "ἀνήρ", "ἰάσων", "εἵς", "φοῖνιξ", "εἷς", "τίσις", "λέγω", "Λόγος"]
    db.executemany("INSERT INTO lemmas VALUES (?, ?, ?, 'X')", [(i, h, match_key(h)) for i, h in enumerate(heads, 1)])
    db.executemany("INSERT INTO morphs VALUES (?, ?, '')", [(1, "PRON"), (2, "NOUN"), (3, "PROPN"), (4, "ADJ")])
    lines = [("1", "l", "ἀνήρ τις ἦν, Ἰάσων,", [(0, 4, 3, 2), (5, 8, 1, 1), (13, 18, 4, 3)]),
             ("", "sp", "ΤΙΣ", []),
             ("2", "l", "καὶ ἄνδρα τινὰ φοῖνιξ", [(4, 9, 3, 2), (10, 14, 1, 1), (15, 21, 6, 2)]),
             ("3", "l", "Λέγει· τίς ἐστιν ὁ Φοῖνιξ;", [(0, 5, 9, 2), (7, 10, 2, 1), (19, 25, 6, 2)]),
             ("4", "p", "ἐξ ἑνός", [(3, 7, 5, 4)])]
    for urn in (TEXT, LATIN):
        db.execute("INSERT INTO works (urn, author, title, n_tokens, engine) VALUES (?, 'A', 'T', 9, 'odycy')", (urn,))
        for seq, (cite, kind, text, words) in enumerate(lines):
            db.execute("INSERT INTO passages (urn, seq, cite, kind, text, toks) VALUES (?, ?, ?, ?, ?, ?)",
                       (urn, seq, cite, kind, text, json.dumps(words)))
            for s, e, lemma, m in words:
                form = match_key(text[s:e])
                if not db.execute("UPDATE work_forms SET count = count + 1 WHERE urn=? AND lemma_id=? AND form_key=?",
                                  (urn, lemma, form)).rowcount:
                    pos = {1: "PRON", 2: "NOUN", 3: "PROPN", 4: "ADJ"}[m]
                    db.execute("INSERT INTO work_forms VALUES (?, ?, ?, ?, 1)", (urn, lemma, form, pos))
    db.execute("INSERT INTO lookup VALUES ('τινά', 'τὶς', 'DET', 41)")
    db.execute("INSERT INTO categories VALUES (1, 'Mine', 0, 0)")
    db.execute("INSERT INTO category_works VALUES (?, 1)", (TEXT,))
    db.execute("PRAGMA user_version = 1")
    db.commit()
    db.close()


class LibraryTest(unittest.TestCase):
    """The same, put right in a library that was imported before."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = tmp.name
        self.path = os.path.join(tmp.name, "library.db")
        library(self.path)

    def open(self) -> sqlite3.Connection:
        db = schema.connect(self.path, 5)
        self.addCleanup(db.close)
        return db

    def words(self, db, urn: str = TEXT) -> list[tuple[str, str]]:
        """[(form, headword's key)] of a text, in order"""
        keys = dict(db.execute("SELECT id, key FROM lemmas"))
        return [(text[s:e], keys[l]) for text, toks in db.execute(
            "SELECT text, toks FROM passages WHERE urn=? ORDER BY seq", (urn,)) for s, e, l, _ in json.loads(toks)]

    def counts(self, db, urn: str = TEXT) -> dict:
        return {(k, f): n for k, f, n in db.execute(
            "SELECT l.key, w.form_key, w.count FROM work_forms w JOIN lemmas l ON l.id = w.lemma_id WHERE w.urn=?",
            (urn,))}

    def test_put_right(self):
        db = self.open()
        self.assertEqual(self.words(db), [
            ("ἀνήρ", "ἀνήρ"), ("τις", "τις"), ("Ἰάσων", "ἰάσων"), ("ἄνδρα", "ἀνήρ"), ("τινὰ", "τις"),
            ("φοῖνιξ", "φοῖνιξ"),
            ("Λέγει", "λέγω"), ("τίς", "τίς"), ("Φοῖνιξ", "φοῖνιξ"), ("ἑνός", "εἷς")])
        self.assertEqual(self.counts(db), {
            ("ἀνήρ", "ἀνήρ"): 1, ("ἀνήρ", "ἄνδρα"): 1, ("τις", "τις"): 1, ("τις", "τινά"): 1, ("τίς", "τίς"): 1,
            ("ἰάσων", "ἰάσων"): 1, ("φοῖνιξ", "φοῖνιξ"): 2, ("λέγω", "λέγει"): 1, ("εἷς", "ἑνός"): 1})
        heads = {l for l, in db.execute("SELECT lemma FROM lemmas")}
        self.assertLessEqual({"Ἰάσων", "φοῖνιξ", "λέγω"}, heads,
                             "a name, a word that's both, one that starts a sentence")
        self.assertEqual(db.execute("SELECT lemma FROM lookup").fetchall(), [("τις",)])
        self.assertEqual(db.execute("SELECT category FROM category_works").fetchall(), [(1,)])

    def test_latin_texts_are_left_alone(self):
        before = sqlite3.connect(self.path)
        words, counts = self.words(before, LATIN), self.counts(before, LATIN)
        before.close()
        db = self.open()
        self.assertEqual((self.words(db, LATIN), self.counts(db, LATIN)), (words, counts))

    def test_a_copy_is_made_first_and_only_once(self):
        with sqlite3.connect(self.path) as db:
            before = list(db.iterdump())
        db.close()
        self.open()
        copy = os.path.join(self.folder, "backups", "library.db.before-headwords.bak")
        db = sqlite3.connect(copy)
        self.assertEqual(list(db.iterdump()), before)
        db.close()
        self.assertEqual(os.listdir(os.path.dirname(copy)), [os.path.basename(copy)])
        made = os.path.getmtime(copy)
        Library(self.path).db.close()
        self.assertEqual(os.path.getmtime(copy), made)

    def test_twice_is_the_same_as_once(self):
        db = self.open()
        before = list(db.iterdump())
        db.execute("PRAGMA user_version = 1")
        schema.prepare(db)
        self.assertEqual(list(db.iterdump()), before)

    def test_put_off_when_it_cannot_be_done(self):
        for what, wrong in ((schema, "_copy"), (mend, "mend")):
            for error in (OSError("disk full"), sqlite3.OperationalError("database is locked")):
                with mock.patch.object(what, wrong, side_effect=error):
                    db = schema.connect(self.path, 1)
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
                self.assertEqual(self.words(db)[1], ("τις", "τίς"), "as it was, and it opens")
                db.close()
        self.assertEqual(self.words(self.open())[1], ("τις", "τις"), "and done the next time")

    def test_nothing_is_half_done(self):
        """It stops partway: the file is as it was."""
        with mock.patch.object(mend, "capitals", side_effect=sqlite3.OperationalError("disk full")):
            db = schema.connect(self.path, 1)
        self.assertEqual(self.words(db)[1], ("τις", "τίς"))
        self.assertEqual(self.counts(db)[("τίς", "τις")], 1)
        db.close()

    def dictionaries(self, *heads: str) -> None:
        """Beside the library, dictionaries with these headwords."""
        db = sqlite3.connect(os.path.join(self.folder, "lexicon.db"))
        db.executescript("CREATE TABLE shortdefs (head TEXT, key TEXT, bare TEXT, rank INTEGER);"
                         "CREATE TABLE entries (head TEXT, key TEXT);")
        db.executemany("INSERT INTO shortdefs VALUES (?, ?, '', 1)", [(h, match_key(h)) for h in heads])
        db.commit()
        db.close()

    def test_names_are_put_right_too(self):
        """Without reading the text again: the Phoenix in line 3 is a name, the one in line 2 isn't; and ῥ’ is ἄρα."""
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO lemmas VALUES (20, 'ῥαίνω', 'ῥαίνω', 'VERB')")
            for urn in (TEXT, LATIN):
                db.execute("INSERT INTO passages (urn, seq, cite, kind, text, toks) "
                           "VALUES (?, 5, '5', 'l', 'ὅς ῥ’ ἦν', '[[3,5,20,2]]')",
                           (urn,))
                db.execute("INSERT INTO work_forms VALUES (?, 20, 'ῥ’', 'NOUN', 1)", (urn,))
        db.close()
        self.dictionaries("φοῖνιξ", "Φοῖνιξ", "Ἰάσων", "ἄρα")
        db = self.open()
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], schema.VERSION)
        rows = dict(((k, f, pos), n) for k, f, pos, n in db.execute(
            "SELECT l.key, f.form_key, f.pos, f.count FROM work_forms f JOIN lemmas l ON l.id = f.lemma_id WHERE f.urn=? "
            "AND f.form_key IN ('φοῖνιξ', 'ῥ’')", (TEXT,)))
        self.assertEqual(rows, {("φοῖνιξ", "φοῖνιξ", "NOUN"): 1, ("φοῖνιξ", "φοῖνιξ", "PROPN"): 1, ("ἄρα", "ῥ’", "PART"): 1})
        parses = dict(db.execute("SELECT id, pos FROM morphs"))
        said = [parses[w[3]] for toks, in db.execute("SELECT toks FROM passages WHERE urn=? AND text LIKE '%οῖνιξ%' "
                                                     "ORDER BY seq", (TEXT,)) for w in json.loads(toks) if w[2] == 6]
        self.assertEqual(said, ["NOUN", "PROPN"])
        self.assertEqual(self.counts(db, LATIN)[("ῥαίνω", "ῥ’")], 1, "a Latin text is left alone")
        self.assertTrue(os.path.exists(os.path.join(self.folder, "backups", "library.db.before-names.bak")))
        before = list(db.iterdump())
        db.execute("PRAGMA user_version = 2")
        schema.prepare(db)
        self.assertEqual(list(db.iterdump()), before, "twice is the same as once")

    def test_names_wait_for_the_dictionaries(self):
        db = self.open()
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 2)
        self.assertEqual(os.listdir(os.path.join(self.folder, "backups")), ["library.db.before-headwords.bak"])

    def test_your_own_choices_follow(self):
        store = Store(":memory:")
        self.addCleanup(lambda: store.db.close())
        store.set_lemma_fix("τινά", "τίς", "ὅστις", "PRON")                  # everywhere
        store.set_lemma_fix("τις", "τίς", "ἀνήρ", "NOUN", TEXT, 0, 5)        # just that one
        lib = Library(self.path)
        self.addCleanup(lambda: lib.db.close())
        carry_over(store, lib)
        fixes = {(f["form_key"], f["orig_key"], f["urn"]): f["lemma"] for f in store.lemma_fixes()}
        self.assertEqual(fixes[("τινά", "τις", "")], "ὅστις", "the form is under τις now, and your choice with it")
        self.assertEqual(fixes[("τις", "τίς", TEXT)], "ἀνήρ")
        self.assertEqual(lib.rekeyed(), [], "once")
        store.set_lemma_fix("τινά", "τις", None)
        carry_over(store, lib)
        self.assertNotIn(("τινά", "τις", ""), {(f["form_key"], f["orig_key"], f["urn"]) for f in store.lemma_fixes()},
                         "one you take back stays away")


class NewTextTest(unittest.TestCase):
    """The capitals of a text that's being saved."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lib = LibraryWriter(os.path.join(tmp.name, "library.db"))
        self.addCleanup(lambda: self.lib.db.close())

    def save(self, urn: str, *lines) -> dict[str, str]:
        """Each line [(form, headword)]; the headwords as they're kept, by key."""
        passages, tokens = [], []
        for n, words in enumerate(lines):
            text, toks = "", []
            for form, lemma in words:
                toks.append((len(text), len(text) + len(form), form, lemma, "NOUN", ""))
                text += form + " "
            passages.append((str(n + 1), "p", text))
            tokens.append(toks)
        meta = {"author": "A", "title": "T"}
        self.lib.save_work(urn, meta, "e", "s", passages, tokens, "odycy")
        return dict(self.lib.db.execute("SELECT key, lemma FROM lemmas"))

    def test_what_a_text_always_writes_big_is_a_name(self):
        heads = self.save(TEXT, [("ὁ", "ὁ"), ("Κῦρος", "κῦρος"), ("Φοῖνιξ", "φοῖνιξ"), ("φοῖνιξ", "φοῖνιξ")],
                          [("Λέγει", "λέγω"), ("ᾍδης", "ᾅδης")])
        self.assertEqual((heads["κῦρος"], heads["φοῖνιξ"], heads["λέγω"], heads["ᾅδης"]),
                         ("Κῦρος", "φοῖνιξ", "λέγω", "ᾍδης"))

    def test_other_texts_count_too(self):
        self.save(TEXT, [("ὁ", "ὁ"), ("πέτρος", "πέτρος"), ("Κόρα", "Κόρα")])
        heads = self.save(TEXT[:-1] + "2", [("ὁ", "ὁ"), ("Πέτρος", "πέτρος"), ("κόρα", "κόρα")])
        self.assertEqual(heads["πέτρος"], "πέτρος", "a word in the other text")
        self.assertEqual(heads["κόρα"], "κόρα", "and here an ordinary word was spelled like a name")


if __name__ == "__main__":
    unittest.main()
