"""The import tool from start to finish (tools/build_library.py): two small made-up works, one Greek and one
Latin, from a local clone and from a pretend GitHub, with made-up dictionaries. Nothing is fetched, and
everything is in a temporary folder.

Run with:  python -m unittest tests.test_import -v
"""
import contextlib
import gc
import io
import json
import os
import sqlite3
import tempfile
import unittest
import warnings
from unittest import mock

from scriptorium.importing import lemmatizers, names, sources, vulgate
from scriptorium.importing.writer import LibraryWriter
from scriptorium.lang import grade
from scriptorium.tools import build_library
from tests.tables import make_data

GREEK, LATIN = "urn:cts:greekLit:tlg9001.tlg001", "urn:cts:latinLit:phi9001.phi001"
TEXTS = {GREEK: ("grc", "Teacher", "The School", "ὁ διδάσκαλος τοὺς μαθητὰς βλέπει. "),
         LATIN: ("lat", "Puella", "The Rose", "Puella rosam amat. ")}
NO_LEVEL = grade.dump(None)
# the lookup table, as OdyCy's project publishes it
TABLE = {form: [{"form": form, "lemma": lemma, "upos": pos, "frequency": 5}] for form, lemma, pos in (
    ("ὁ", "ὁ", "DET"), ("τοὺς", "ὁ", "DET"), ("διδάσκαλος", "διδάσκαλος", "NOUN"), ("μαθητὰς", "μαθητής", "NOUN"),
    ("βλέπει", "βλέπω", "VERB"))}


def files(urn: str) -> dict[str, bytes]:
    """What a repository has of a work: {path under data/: contents}"""
    code, author, title, sentence = TEXTS[urn]
    group, work = urn.split(":")[-1].split(".")
    ns = 'xmlns:ti="http://chs.harvard.edu/xmlns/cts"'
    name = f"{group}.{work}.perseus-{code}2"
    body = "".join(f'<div type="textpart" subtype="section" n="{n}"><p>{sentence * 20}</p></div>' for n in (1, 2))
    out = {
        f"{group}/__cts__.xml": f"<ti:textgroup {ns}><ti:groupname>{author}</ti:groupname></ti:textgroup>",
        f"{group}/{work}/__cts__.xml":
            f'<ti:work {ns} urn="{urn}" xml:lang="{code}"><ti:title xml:lang="eng">{title}</ti:title>'
            f'<ti:edition urn="{urn}.perseus-{code}2"/></ti:work>',
        f"{group}/{work}/{name}.xml":
            '<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><encodingDesc><refsDecl><refState unit="section"/>'
            f'</refsDecl></encodingDesc></teiHeader><text><body><div type="edition">{body}</div></body></text></TEI>'}
    return {path: text.encode() for path, text in out.items()}


class ImportTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        quiet = warnings.catch_warnings()       # the tool leaves its databases to be closed when it ends
        quiet.__enter__()
        warnings.simplefilter("ignore", ResourceWarning)
        self.addCleanup(quiet.__exit__, None, None, None)
        self.addCleanup(gc.collect)
        self.dir = os.path.join(tmp.name, "data")
        os.makedirs(os.path.join(self.dir, "sources"))
        make_data(self.dir)
        for name, sql in (("lexicon.db", "UPDATE shortdefs SET src='Major' WHERE head IN ('ὁ', 'βλέπω')"),
                          ("latin.db", "INSERT INTO core (key, head) VALUES ('puella', 'puella')")):
            db = sqlite3.connect(os.path.join(self.dir, name))
            db.execute(sql)                                 # a small core vocabulary, for the levels
            db.commit()
            db.close()
        with open(os.path.join(self.dir, "sources", "odycy_table.json"), "w", encoding="utf-8") as f:
            json.dump(TABLE, f)
        lib = LibraryWriter(os.path.join(self.dir, "library.db"))
        lib.db.execute("INSERT INTO names VALUES ('tlg9001', 'Διδάσκαλος')")        # else it'd ask Wikidata
        lib.db.commit()
        lib.db.close()
        self.web: dict[str, bytes] = {}
        for p in (mock.patch.dict(os.environ, SCRIPTORIUM_DATA=self.dir, LOCALAPPDATA=tmp.name),     # (no LatinCy)
                  *(mock.patch.object(m, "fetch", self.fetch) for m in (lemmatizers, names, sources))):
            p.start()
            self.addCleanup(p.stop)

    def fetch(self, url: str, first: int | None = None) -> bytes:
        if url not in self.web:
            raise OSError(f"there's no {url} here")
        return self.web[url][:first]

    def clone(self, urn: str, name: str) -> str:
        folder = os.path.join(self.dir, name)
        for path, text in files(urn).items():
            path = os.path.join(folder, "data", path)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(text)
        return folder

    def run_tool(self, *args: str) -> str:
        out = io.StringIO()
        with mock.patch("sys.argv", ["build_library.py", "--engine", "lookup", *args]), contextlib.redirect_stdout(out):
            build_library.main()
        return out.getvalue()

    def rows(self, sql: str, *args) -> list[tuple]:
        db = sqlite3.connect(os.path.join(self.dir, "library.db"))
        try:
            return db.execute(sql, args).fetchall()
        finally:
            db.close()

    def words(self, urn: str, seq: int = 0) -> list[tuple[str, str]]:
        """The first words of a passage with their headwords"""
        (text, toks), = self.rows("SELECT text, toks FROM passages WHERE urn=? AND seq=?", urn, seq)
        lemmas = dict(self.rows("SELECT id, lemma FROM lemmas"))
        return [(text[s:e], lemmas[lemma]) for s, e, lemma, _ in json.loads(toks)]

    def test_greek_from_a_clone(self):
        out = self.run_tool("--repo", self.clone(GREEK, "canonical-greekLit"))
        self.assertIn("Teacher, The School: 200 words, 0 not in the dictionaries, 2 passages", out)
        self.assertEqual(self.rows("SELECT urn, author, title, author_grc, engine, n_tokens, source FROM works"),
                         [(GREEK, "Teacher", "The School", "Διδάσκαλος", "lookup", 200, "greekLit")])
        self.assertEqual(self.words(GREEK)[:5],
                         [("ὁ", "ὁ"), ("διδάσκαλος", "διδάσκαλος"), ("τοὺς", "ὁ"), ("μαθητὰς", "μαθητής"),
                          ("βλέπει", "βλέπω")])
        self.assertEqual(self.rows("SELECT cite FROM passages ORDER BY seq"), [("1",), ("2",)])
        level = grade.load(self.rows("SELECT grade_info FROM works")[0][0])
        self.assertEqual((level["words"], level["core"]), (200, 60.0))          # ὁ, τοὺς and βλέπει are core

    def test_latin_from_a_clone(self):
        out = self.run_tool("--repo", self.clone(LATIN, "canonical-latinLit"))
        self.assertIn("Lemmatizer for Latin: Whitaker's Words", out)
        self.assertEqual(self.rows("SELECT urn, title, title_grc, engine, n_tokens, source FROM works"),
                         [(LATIN, "The Rose", "The Rose", "whitaker", 120, "latinLit")])
        self.assertEqual([lemma for _, lemma in self.words(LATIN)[:3]], ["puella", "rosa", "amo"])
        self.assertEqual(self.rows("SELECT grade_info FROM works"), [(NO_LEVEL,)])  # under 150 words: no level

    def test_from_github_and_not_twice(self):
        self.web = {f"{sources.SOURCES['greekLit']}/{path}": text for path, text in files(GREEK).items()}
        out = self.run_tool("--works", GREEK, "urn:cts:greekLit:tlg9002.tlg001")
        self.assertIn("[1/2] Fetching", out)
        self.assertIn("urn:cts:greekLit:tlg9002.tlg001: failed: ", out)         # said, and the rest goes on
        self.assertEqual(len(self.rows("SELECT * FROM works")), 1)
        self.assertNotIn("Fetching", self.run_tool("--works", GREEK, "--skip-existing"))
        self.assertIn("Fetching", self.run_tool("--works", GREEK))

    def test_the_catalog_s_levels(self):
        db = sqlite3.connect(os.path.join(self.dir, "library.db"))
        for urn, source in ((GREEK, "greekLit"), (LATIN, "latinLit")):
            edition = next(p for p in files(urn) if not p.endswith("__cts__.xml")).split("/")[-1][:-4]
            db.execute("INSERT INTO catalog (urn, author, title, source, edition) VALUES (?, 'A', 'T', ?, ?)",
                       (urn, source, edition))
            self.web |= {f"{sources.SOURCES[source]}/{path}": text for path, text in files(urn).items()}
        db.commit()
        db.close()
        self.assertIn("Levels done: 1 works graded", self.run_tool("--grade-catalog", "--langs", "grc"))
        graded = dict(self.rows("SELECT urn, grade_info FROM catalog"))
        self.assertEqual(json.loads(graded[GREEK])["words"], 200)
        self.assertIsNone(graded[LATIN])
        self.assertIn("Grading 1 works", self.run_tool("--grade-catalog"))      # only the one without a level
        self.assertEqual(dict(self.rows("SELECT urn, grade_info FROM catalog"))[LATIN], NO_LEVEL)
        # (the Latin Bible's books are in the catalog by now, and have theirs from the start)
        self.assertIn(f"All {2 + len(vulgate.books())} works in the catalog have a level", self.run_tool("--grade-catalog"))

    def test_levels_from_an_older_version_are_worked_out_again(self):
        self.list_it(GREEK, '{"new":5.0,"core":80.0,"sent":9.0,"verse":0.0,"words":200,"prt":2.0}')
        self.assertIn("Grading 1 works", self.run_tool("--grade-catalog"))
        now = json.loads(self.rows("SELECT grade_info FROM catalog")[0][0])
        self.assertEqual((now["v"], now["core"]), (grade.VERSION, 60.0))
        self.list_it(GREEK, "{}")                   # one it couldn't read then (Bede)
        self.assertIn("Grading 1 works", self.run_tool("--grade-catalog"))

    def test_more_is_read_of_a_file_that_is_mostly_notes(self):
        path = next(p for p in files(GREEK) if not p.endswith("__cts__.xml"))
        self.list_it(GREEK, None)
        url = f"{sources.SOURCES['greekLit']}/{path}"
        note = "<note>" + "a variant reading " * 7000 + "</note>"
        self.web[url] = self.web[url].replace(b'<div type="textpart" subtype="section" n="2">',
                                              note.encode() + b'<div type="textpart" subtype="section" n="2">')
        self.assertGreater(len(self.web[url]), sources.SAMPLE_BYTES)
        self.run_tool("--grade-catalog")
        self.assertEqual(json.loads(self.rows("SELECT grade_info FROM catalog")[0][0])["words"], 200)

    def list_it(self, urn: str, level: str | None):
        """Put a work in the catalog, with this level, and its files on the web."""
        source = "greekLit"
        edition = next(p for p in files(urn) if not p.endswith("__cts__.xml")).split("/")[-1][:-4]
        self.web |= {f"{sources.SOURCES[source]}/{path}": text for path, text in files(urn).items()}
        with contextlib.closing(sqlite3.connect(os.path.join(self.dir, "library.db"))) as db:
            db.execute("DELETE FROM catalog")
            db.execute("INSERT INTO catalog (urn, author, title, source, edition, grade_info) "
                       "VALUES (?, 'A', 'T', ?, ?, ?)", (urn, source, edition, level))
            db.commit()


if __name__ == "__main__":
    unittest.main()
