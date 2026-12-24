"""From Greek to Latin and back: the file that comes with the program (texts/across.py), what makes it (maintenance/), the
Latin Bible as texts to import (importing/vulgate.py), and Lewis's Greek.

Run with:  python -m unittest tests.test_across -v"""
import io
import json
import os
import random
import sqlite3
import tempfile
import unittest
import zipfile
import zlib
from unittest import mock

from maintenance import greek_latin_bible as bible
from maintenance.build_greek_latin import COMMON, by_hand
from maintenance.greek_latin_pairs import alike, latinized
from scriptorium.importing import vulgate
from scriptorium.importing.tei import parse_tei
from scriptorium.lang.languages import lang_of, match_key
from scriptorium.texts import across, editions, profiles
from scriptorium.texts.across import BIBLE, FROM_GREEK, FROM_LATIN, GUESS, KIN, SIDES, STATED, SURE, USUAL, Across
from scriptorium.texts.dictionaries import LatinDictionaries, lewis_greek
from scriptorium.tools.read_sentences import places
from tests.tables import DICTIONARY, LATIN_TABLES
from tests.test_import import ImportTest as ImportBase


class FileTest(unittest.TestCase):
    """The file, as it's shipped."""
    @classmethod
    def setUpClass(cls):
        cls.across = Across()

    @classmethod
    def tearDownClass(cls):
        cls.across.close()

    def said(self, word: str) -> list[str]:
        return self.across.said_of(self.across.word(word), 3)

    def test_it_s_this_program_s(self):
        self.assertEqual(dict(self.across.db.execute("SELECT * FROM meta")), {"version": str(across.VERSION)})
        self.assertEqual({r[0] for r in self.across.db.execute("SELECT DISTINCT lang FROM words")}, set(SIDES))

    def test_common_words(self):
        for word, first in (("λόγος", "verbum"), ("ὀργή", "īra"), ("ἀγρός", "ager"), ("πατήρ", "pater"), ("καί", "et"),
                            ("γράφω", "scrībō"), ("φιλοσοφία", "philosophia"), ("ira", "ὀργή"), ("Verbum", "λόγος"),
                            ("scribo", "γράφω"), ("deus", "θεός"), ("ab", "ἀπό"), ("ā", "ἀπό"), ("gladius", "ξίφος")):
            self.assertEqual(self.said(word)[0], first, word)
        self.assertIn("sermō", self.said("λόγος"))

    def test_a_word_is_found_without_its_marks(self):
        for typed in ("λόγος", "λογος", "Λόγος", "λόγοσ"):
            its = self.across.word(typed)
            self.assertEqual(its.head if its else None, "λόγος", typed)
        self.assertEqual(self.across.word("sermo").head, "sermō")
        self.assertIsNone(self.across.word("zzz"))
        self.assertIsNone(self.across.word(" "))

    def test_the_lists_written_by_hand_have_their_way(self):
        """The first word of each line is the first one shown, and nothing in them is a word that no dictionary has."""
        for lang, name in COMMON.items():
            for word, others, _ in by_hand(name):
                its = self.across.word(word.strip("-"))
                self.assertIsNotNone(its, word)
                if others:
                    first, wanted = self.said(word.strip("-"))[0], others[0]
                    if first != wanted:                             # (δᾴς and δάς, ā and ab)
                        self.assertEqual(self.across.word(first.strip("-")), self.across.word(wanted.strip("-")), word)

    def test_a_guess_is_never_among_the_sure(self):
        guesses = self.across.db.execute("SELECT g FROM pairs WHERE how=? ORDER BY g, l", (GUESS,)).fetchall()
        self.assertGreater(len(guesses), 10_000)
        for (g,) in random.Random(1).sample(guesses, 150):
            word = self.across.by_id(g)
            links = self.across.links(word)
            main, taken, kin, guessed = across.sort_out(word, links)
            self.assertTrue(guessed)
            self.assertFalse([x for x in (*main, *taken) if x.how & GUESS and not x.how & SURE])
            self.assertFalse({x.word.head for x in guessed} & set(self.across.said_of(word, 99)) - set(word.phrases))
            text = "".join(t for t, _ in across.entry_runs(word, links))
            self.assertIn("guesses", text)
            self.assertGreater(text.index(guessed[0].word.head, text.index("Of like meaning")), 0)

    def test_every_pair_says_how_it_s_known(self):
        rows = self.across.db.execute("SELECT g, l FROM pairs WHERE how & ? ORDER BY g, l", (SURE,)).fetchall()
        self.assertGreater(len(rows), 15_000)
        for g, l in random.Random(2).sample(rows, 200):
            for a, b in ((g, l), (l, g)):
                word = self.across.by_id(a)
                link = next(x for x in self.across.links(word) if x.word.id == b)
                self.assertTrue(across.evidence(word, link), (word.head, link.word.head))
                self.assertEqual(SIDES[word.lang].other, link.word.lang)

    def test_words_that_are_spelled_the_same(self):
        steal = next(x for x in self.across.links(self.across.word("κλέπτω")) if x.word.key == "furor")
        self.assertEqual((steal.spelled, across.meaning(steal).split(",")[0]), ("fūror", "to steal"))
        back = next(x for x in self.across.links(self.across.word("furor")) if x.word.head == "κλέπτω")
        self.assertEqual(back.spelled, "κλέπτω")
        clean = next(x for x in self.across.links(self.across.word("καθαρός")) if x.word.key == "mundus")
        self.assertTrue(across.meaning(clean).startswith("clean"))

    def test_the_verses(self):
        logos, verbum = self.across.word("λόγος"), self.across.word("verbum")
        places_ = self.across.places(logos, verbum)
        self.assertEqual(places_, self.across.places(verbum, logos))
        verses = self.across.verses([n for n, _, _ in places_])
        self.assertEqual({v.by for v in verses.values()}, {"grc", ""})
        for n, g, l in places_:
            v = verses[n]
            self.assertTrue(match_key(v.greek[g:g + 3]).startswith("λ"), v)
            self.assertTrue(match_key(v.latin[l:l + 4]).startswith("uerb"), v)
            self.assertIn((g, l), v.pairs)
        john = next(v for v in verses.values() if (v.book, v.cite) == ("JOH", "1.1"))
        self.assertEqual(john.latin, "In principio erat Verbum, et Verbum erat apud Deum, et Deus erat Verbum.")

    def test_words_that_go_together_start_where_it_says(self):
        rng = random.Random(3)
        ids = [r[0] for r in self.across.db.execute("SELECT id FROM books")]
        self.assertGreater(len(ids), 55)
        for book in rng.sample(ids, 12):
            for v in self.across.verses([book * across.IN_A_BOOK + k for k in range(12)]).values():
                for g, l in v.pairs:
                    self.assertTrue((v.greek[g].isalpha() or v.greek[g] in "῾᾿") and v.latin[l].isalpha(), v)
                    self.assertFalse(g and v.greek[g - 1].isalpha() and v.greek[g - 1] != "ʼ", (v, g))
                    self.assertFalse(l and v.latin[l - 1].isalpha() and not v.latin[l:].startswith(("que", "ne", "ve", "cum")),
                                     (v, l))

    def test_what_was_packed_comes_out(self):
        some = [(739_999, 0, 65_535), (10_000, 12, 7)]
        self.assertEqual(across.unpack(across.pack(some)), some)
        self.assertEqual(across.unpack(b""), [])
        self.assertEqual(across.unsqueeze(across.squeeze(["α β", "", "c"])), ["α β", "", "c"])
        self.assertEqual(across.steps([4, 9, 2]), "4 5 -7")

    def test_without_the_file(self):
        its = Across(os.path.join(tempfile.gettempdir(), "there is none.db"))
        self.assertIsNone(its.word("λόγος"))
        d = across.AcrossDictionary(its, "grc")
        self.assertFalse(d.available)
        self.assertEqual(d.entries("λόγος"), [])

    def test_as_a_dictionary(self):
        for lang, word in (("grc", "λόγος"), ("la", "verbum")):
            d = across.AcrossDictionary(self.across, lang)
            entry, = d.entries(word)
            self.assertEqual((entry["dict"], lang_of(entry["head"])), (SIDES[lang].dictionary, lang))
            runs = d.runs(entry["id"])
            self.assertEqual(runs[0], [entry["head"], "h"])
            self.assertTrue(all(len(r) == 2 for r in runs))
            self.assertEqual(d.entries({"grc": "verbum", "la": "λόγος"}[lang]), [])
            row = d.db.execute("SELECT id, head FROM entries WHERE dict=? AND head=?", (entry["dict"],
                                                                                        entry["head"])).fetchone()
            self.assertEqual(row, (entry["id"], entry["head"]))

    def test_marks(self):
        self.assertEqual(across.names(USUAL | BIBLE), "usual, Bible")
        self.assertEqual(SURE, USUAL | STATED | FROM_GREEK | FROM_LATIN | BIBLE)
        self.assertFalse(SURE & (KIN | GUESS))


class MakingTest(unittest.TestCase):
    """What makes the file."""

    def test_how_latin_would_have_written_it(self):
        for greek, latin in (("φιλοσοφία", "philosophia"), ("ῥυθμός", "hrythmus"), ("ἁρμονία", "harmonia"),
                             ("αἰθήρ", "aether")):
            self.assertEqual(latinized(greek), latin)
        self.assertGreater(alike("θέατρον", "theātrum"), .9)
        self.assertLess(alike("ὀργή", "īra"), .6)

    def test_words_are_matched_by_the_verses_they_share(self):
        verses = [("ὁ λόγος θεός", "uerbum deus"), ("ὁ θεός φῶς", "deus lux"), ("φῶς ὁ κόσμος", "lux mundus"),
                  ("ὁ κόσμος λόγος", "mundus uerbum"), ("ὁ λόγος", "uerbum"), ("ὁ θεός", "deus")] * 4
        pairs = [(g.split(), l.split()) for g, l in verses]
        there, back = bible.Model(pairs), bible.Model([(l, g) for g, l in pairs])
        for g, l in pairs:
            for i, j in bible.match(there, back, g, l):
                self.assertEqual({"λόγος": "uerbum", "θεός": "deus", "φῶς": "lux", "κόσμος": "mundus"}[g[i]], l[j])


class LewisTest(unittest.TestCase):
    """Lewis's Greek, and his ȳ."""

    def test_his_greek(self):
        for code, greek in (("filosofi/a", "φιλοσοφία"), ("tha/lamos", "θάλαμος"), ("krath/r", "κρατήρ"),
                            ("poih/ths", "ποιήτης"),
                            ("*ththu/s", "Τηθύς"), ("bibliothh/kh", "βιβλιοθήκη"), ("a)rthri/a", "ἀρτηρία"),
                            ("a)rthritiko/s", "ἀρθριτικός"), ("triethri/s", "τριετηρίς"), ("*qersi/ths", "Θερσίτης"),
                            ("λόγος", "λόγος"), (", ", ", ")):
            self.assertEqual(lewis_greek(code), greek)

    def test_the_letter_that_was_lost(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "latin.db")
            db = sqlite3.connect(path)
            db.executescript(DICTIONARY + LATIN_TABLES)
            for n, (d, head) in enumerate((("lewis", "aslum"), ("lewis", "Pthia"), ("lewis", "rosa"), ("ls", "ăsȳlum"))):
                runs = [[head, "h"], [" ī, n, ", "f"], ["a)/sulon", "g"]]
                db.execute("INSERT INTO entries VALUES (?, ?, ?, NULL, ?, ?, '', '', ?)",
                           (n, d, head, match_key(head), match_key(head), zlib.compress(json.dumps(runs).encode())))
                db.execute("INSERT INTO shortdefs VALUES (?, ?, ?, 'x', ?, 1)",
                           (head, match_key(head), match_key(head), "Lewis" if d == "lewis" else "L&S"))
            db.commit()
            db.close()
            its = LatinDictionaries(path)
            self.assertEqual([e["dict"] for e in its.entries("asylum")], ["ls"])
            self.assertEqual((its.mend(), its.mend()), (2, 0))
            self.assertEqual([e["head"] for e in its.entries("asylum")], ["asȳlum", "ăsȳlum"])
            self.assertEqual(its.runs(0), [["asȳlum", "h"], [" ī, n, ", "f"], ["ἄσυλον", "g"]])
            self.assertEqual(its.db.execute("SELECT head FROM shortdefs WHERE key='pythia'").fetchall(), [("Pȳthia",)])
            its.db.close()


def bible_file(*lines: str) -> bytes:
    """What eBible.org has, with these verses."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(vulgate.VERSES, "\ufeff" + "\r\n".join(lines))
    return out.getvalue()


PHILEMON = ("PHM 1:1 Paulus vinctus Christi Jesu, et Timotheus frater, Philemoni [dilecto ,", "PHM 1:2 et Appiæ sorori !]",
            "TIT 1:1 Paulus servus Dei", "not a verse")


class VulgateTest(unittest.TestCase):
    """The books of the Latin Bible, and reading them out of the file."""

    def test_the_books(self):
        its = vulgate.books()
        self.assertEqual(len(its), 73)
        for urn, b in its.items():
            self.assertRegex(urn, r"^urn:cts:latinLit:vulgate\.\w{3}$")
            self.assertGreater(b.words, 100, b.title)
            self.assertIn('"v":', b.level)
            if b.greek:
                self.assertIsNotNone(profiles.names_of(vulgate.beside(urn)), b.title)
        self.assertEqual(vulgate.beside("urn:cts:greekLit:tlg0031.tlg004"), "urn:cts:latinLit:vulgate.joh")
        self.assertEqual(vulgate.beside("urn:cts:greekLit:tlg0012.tlg001"), "")
        self.assertEqual({r["source"] for r in vulgate.rows()}, {vulgate.SOURCE})

    def test_reading_the_file(self):
        its = vulgate.verses(bible_file(*PHILEMON))
        self.assertEqual(its["PHM"], [("1", "1", "Paulus vinctus Christi Jesu, et Timotheus frater, Philemoni dilecto,"),
                                      ("1", "2", "et Appiæ sorori!")])
        book = vulgate.books()["urn:cts:latinLit:vulgate.phm"]
        self.assertEqual(parse_tei(vulgate.tei(book, its["PHM"]), lang="la"),
                         [("1.1", "p", its["PHM"][0][2]), ("1.2", "p", its["PHM"][1][2])])

    def test_ezra_and_nehemiah_are_one_book_in_greek(self):
        self.assertEqual([vulgate.greek_cite(*x) for x in (("NEH", "1.1"), ("EZR", "1.1"), ("JOH", "3.16"))],
                         ["11.1", "1.1", "3.16"])

    def test_its_edition(self):
        urn = "urn:cts:latinLit:vulgate.phm.ebible-lat1"
        self.assertEqual((editions.collection(urn), editions.printed(urn).year), (editions.EBIBLE, "1598"))

    def test_where_a_letter_that_latincy_reads_as_two_is(self):
        text, read = "quæ œdes Æneas", "quae oedes Aeneas"
        at = places(text, read)
        self.assertEqual([text[at[a]:at[b]] for a, b in ((0, 4), (5, 10), (11, 17))], ["quæ", "œdes", "Æneas"])
        self.assertIsNone(places("abc", "abc"))
        self.assertIsNone(places("abc", "abcd"))


class ImportingTest(ImportBase):
    """Importing one with the tool. (Nothing is fetched: the file is there already.)"""

    def test_a_book(self):
        folder = os.path.join(self.dir, "sources", "latin")
        os.makedirs(folder)
        with open(os.path.join(folder, vulgate.FILE), "wb") as f:
            f.write(bible_file(*PHILEMON))
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("it's asking the internet")):
            out = self.run_tool("--works", "urn:cts:latinLit:vulgate.phm")
        self.assertIn("Philemon: ", out)
        self.assertEqual(self.rows("SELECT author, author_grc, title, title_grc, source, edition FROM works"),
                         [("Vulgate", "Biblia Vulgata", "Philemon", "Ad Philemonem", "vulgate",
                           "urn:cts:latinLit:vulgate.phm.ebible-lat1")])
        self.assertEqual(self.rows("SELECT cite FROM passages"), [("1.1",), ("1.2",)])

    def test_the_catalog_gets_them(self):
        self.assertEqual(self.rows("SELECT COUNT(*) FROM catalog"), [(0,)])
        self.run_tool("--works")                                # (there's no catalog yet, so there's nothing to add to)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM catalog"), [(0,)])
        with sqlite3.connect(os.path.join(self.dir, "library.db")) as db:
            db.execute("INSERT INTO catalog (urn, author, title, source) VALUES ('urn:cts:greekLit:tlg9001.tlg001', 'A', 'T', 'greekLit')")
        db.close()
        for _ in range(2):
            self.run_tool("--works")
            self.assertEqual(self.rows("SELECT COUNT(*) FROM catalog"), [(74,)])


for name in [n for n in dir(ImportBase) if n.startswith("test_")]:      # (those are test_import's own)
    setattr(ImportingTest, name, None)


if __name__ == "__main__":
    unittest.main()
