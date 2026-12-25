"""library.db's tables (texts/schema.py): new files, and files from older versions brought up to date
without losing anything. Everything is in a temporary folder.

Run with:  python -m unittest tests.test_schema -v
"""
import os
import sqlite3
import tempfile
import unittest

from scriptorium.importing.writer import LibraryWriter
from scriptorium.texts import schema
from scriptorium.texts.library import Library

# library.db as an early version made it: no categories inside categories, no Greek names, no levels
EARLY = """
CREATE TABLE works (urn TEXT PRIMARY KEY, author TEXT, title TEXT, edition TEXT, source TEXT,
                    n_tokens INTEGER, engine TEXT, imported REAL);
CREATE TABLE passages (id INTEGER PRIMARY KEY, urn TEXT NOT NULL, seq INTEGER NOT NULL, cite TEXT,
                       kind TEXT NOT NULL, text TEXT NOT NULL, toks TEXT NOT NULL);
CREATE TABLE lemmas (id INTEGER PRIMARY KEY, lemma TEXT NOT NULL, key TEXT NOT NULL UNIQUE, pos TEXT);
CREATE TABLE work_forms (urn TEXT NOT NULL, lemma_id INTEGER NOT NULL, form_key TEXT NOT NULL,
                         pos TEXT NOT NULL, count INTEGER NOT NULL);
CREATE TABLE catalog (urn TEXT PRIMARY KEY, author TEXT, title TEXT, source TEXT, edition TEXT, size INTEGER);
CREATE TABLE categories (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                         collapsed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE category_works (urn TEXT PRIMARY KEY, category INTEGER NOT NULL);
INSERT INTO works VALUES ('urn:cts:greekLit:tlg0059.tlg002', 'Plato', 'Apology', 'e', 'greekLit', 2, 'lookup', 1.5);
INSERT INTO passages VALUES (1, 'urn:cts:greekLit:tlg0059.tlg002', 0, '17a', 'p', 'ὁ λόγος', '[[0,1,1,1],[2,7,2,2]]');
INSERT INTO catalog VALUES ('urn:cts:greekLit:tlg0059.tlg002', 'Plato', 'Apology', 'greekLit', 'e', 100);
INSERT INTO categories VALUES (1, 'Prose', 0), (2, 'Plato', 1);
INSERT INTO category_works VALUES ('urn:cts:greekLit:tlg0059.tlg002', 2);
"""


def shape(db) -> dict:
    """{table: {column: type}}, and the indexes"""
    out = {t: {c[1]: c[2] for c in db.execute(f"PRAGMA table_info({t})")}
           for t, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    out["indexes"] = {n for n, in db.execute("SELECT name FROM sqlite_master WHERE type='index' AND sql IS NOT NULL")}
    return out


class SchemaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "library.db")

        db = sqlite3.connect(os.path.join(self.tmp.name, "lexicon.db"))     # (a step looks names up in it)
        db.executescript("CREATE TABLE shortdefs (head, key, bare, rank); CREATE TABLE entries (head, key);"
                         "INSERT INTO shortdefs VALUES ('λόγος', 'λόγος', 'λογοσ', 1)")
        db.close()

    def open(self, sql: str = "") -> sqlite3.Connection:
        db = sqlite3.connect(self.path)
        self.addCleanup(db.close)
        db.executescript(sql)
        return db

    def new(self) -> dict:
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        schema.prepare(db)
        return shape(db)

    def test_there_is_a_step_up_to_every_version(self):
        self.assertEqual(sorted(schema.UPGRADES), list(range(1, schema.VERSION + 1)))

    def test_new_file(self):
        db = self.open()
        schema.prepare(db)
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], schema.VERSION)
        self.assertIn("manuscript_marks", shape(db))
        self.assertIn("work_forms_lemma", shape(db)["indexes"])

    def test_an_early_file_ends_up_like_a_new_one(self):
        db = self.open(EARLY)
        schema.prepare(db)
        self.assertEqual(shape(db), self.new())
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], schema.VERSION)

    def test_nothing_in_it_is_lost(self):
        db = self.open(EARLY)
        schema.prepare(db)
        self.assertEqual(db.execute("SELECT id, name, parent, collapsed FROM categories ORDER BY id").fetchall(),
                         [(1, "Prose", 0, 0), (2, "Plato", 0, 1)])
        self.assertEqual(db.execute("SELECT category FROM category_works").fetchall(), [(2,)])
        self.assertEqual(db.execute("SELECT title, n_tokens, title_grc, grade_info, parser FROM works").fetchall(),
                         [("Apology", 2, None, None, None)])
        self.assertEqual(db.execute("SELECT text FROM passages").fetchall(), [("ὁ λόγος",)])

    def test_twice_is_the_same_as_once(self):
        db = self.open(EARLY)
        schema.prepare(db)
        db.execute("INSERT INTO categories (name, parent) VALUES ('Plato', 1)")     # the same name, inside another
        db.execute("PRAGMA user_version = 0")       # as if the number couldn't be written
        before = list(db.iterdump())
        schema.prepare(db)
        self.assertEqual(list(db.iterdump()), before)

    def test_a_newer_file_is_left_alone(self):
        db = self.open()
        schema.prepare(db)
        db.execute("ALTER TABLE works ADD COLUMN something_new TEXT")
        db.execute(f"PRAGMA user_version = {schema.VERSION + 5}")
        db.commit()
        schema.prepare(db)
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], schema.VERSION + 5)
        self.assertIn("something_new", shape(db)["works"])

    def test_the_app_and_the_importer_open_the_same_file(self):
        writer = LibraryWriter(self.path)
        self.addCleanup(writer.db.close)
        lib = Library(self.path)
        self.addCleanup(lib.db.close)
        self.assertEqual(shape(writer.db), shape(lib.db))
        self.assertEqual(shape(lib.db), self.new())
        self.assertEqual(lib.db.execute("PRAGMA journal_mode").fetchone()[0], "wal")


if __name__ == "__main__":
    unittest.main()
