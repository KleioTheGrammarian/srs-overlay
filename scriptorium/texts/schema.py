"""library.db's tables, for the app and the importer alike, and bringing older files up to date.

The file's number (PRAGMA user_version) says which tables it has. To change them:
  1. change TABLES: what a new file gets;
  2. add a step to UPGRADES that does the same to a file people already have;
  3. put VERSION up by one.
A step that only puts right what's in the tables can put itself off by returning False: it's run when the file is next
opened.
A step must do no harm when run twice (add_column() looks before it adds), as the app and the
importer may both meet an old file at once, and must never lose what's in it: the categories, the
order of the Library page and the marks in manuscripts are the user's own work.

Standard library only: the importer runs under OdyCy's own Python.
"""
from __future__ import annotations

import os
import sqlite3
from collections.abc import Callable

from scriptorium.lang.lemmafix import Resolver
from scriptorium.texts import mend

VERSION = 3

TABLES = """
-- texts: made by the importer ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS works (
    urn TEXT PRIMARY KEY, author TEXT, title TEXT, edition TEXT, source TEXT,
    n_tokens INTEGER, engine TEXT, imported REAL,
    author_grc TEXT, title_grc TEXT,        -- names in Greek (or Latin)
    grade_info TEXT,                        -- its level (lang/grade.py)
    parser INTEGER);                        -- which tei.py read it (importing/tei.PARSER)
CREATE TABLE IF NOT EXISTS passages (       -- toks: [[start, end, lemma id, morph id], …]
    id INTEGER PRIMARY KEY, urn TEXT NOT NULL, seq INTEGER NOT NULL, cite TEXT,
    kind TEXT NOT NULL, text TEXT NOT NULL, toks TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS passages_urn ON passages(urn, seq);
CREATE TABLE IF NOT EXISTS sections (       -- a section that starts inside a passage (Plato's
    urn TEXT NOT NULL, seq INTEGER NOT NULL, at INTEGER NOT NULL, n TEXT NOT NULL);  -- 173b–d in a speech from 173a)
CREATE INDEX IF NOT EXISTS sections_urn ON sections(urn, seq);
CREATE TABLE IF NOT EXISTS lemmas (
    id INTEGER PRIMARY KEY, lemma TEXT NOT NULL, key TEXT NOT NULL UNIQUE, pos TEXT);
CREATE TABLE IF NOT EXISTS morphs (
    id INTEGER PRIMARY KEY, pos TEXT NOT NULL, feats TEXT NOT NULL, UNIQUE(pos, feats));
CREATE TABLE IF NOT EXISTS work_forms (     -- how often each form of each word comes in a text
    urn TEXT NOT NULL, lemma_id INTEGER NOT NULL, form_key TEXT NOT NULL,
    pos TEXT NOT NULL, count INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS work_forms_urn ON work_forms(urn);
CREATE INDEX IF NOT EXISTS work_forms_form ON work_forms(form_key);
CREATE TABLE IF NOT EXISTS lookup (         -- Greek form -> headword, from the treebanks
    form_key TEXT PRIMARY KEY, lemma TEXT NOT NULL, pos TEXT, freq INTEGER);
CREATE TABLE IF NOT EXISTS catalog (        -- every text there is to import
    urn TEXT PRIMARY KEY, author TEXT, title TEXT, source TEXT, edition TEXT, size INTEGER,
    author_grc TEXT, title_grc TEXT, grade_info TEXT);
CREATE TABLE IF NOT EXISTS names (id TEXT PRIMARY KEY, grc TEXT NOT NULL);      -- authors, by TLG number
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);

-- what you do with them: made by the app -----------------------------------------------
CREATE TABLE IF NOT EXISTS positions (urn TEXT PRIMARY KEY, page INTEGER NOT NULL, ts REAL);
-- your own categories for texts (one each), which can hold categories of their own, and
-- which are folded shut; names are unique among a category's neighbours
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE, parent INTEGER NOT NULL DEFAULT 0,
    collapsed INTEGER NOT NULL DEFAULT 0, UNIQUE (parent, name));
CREATE TABLE IF NOT EXISTS category_works (urn TEXT PRIMARY KEY, category INTEGER NOT NULL);
-- your order of the Library page: texts (urn), categories ("cat:<id>") and Not in a
-- category ("cat:0"), each placed among what's with it (see Library.layout)
CREATE TABLE IF NOT EXISTS arrangement (item TEXT PRIMARY KEY, pos INTEGER NOT NULL);
-- your own marks in a text's manuscripts: the page (its canvas id in the manifest) where a
-- section of the text starts. Kept apart from the shipped list (manuscripts/catalogue.py), so
-- a new list never overwrites them; they stay when the text is removed from the library,
-- ready for when it comes back.
CREATE TABLE IF NOT EXISTS manuscript_marks (
    urn TEXT NOT NULL, manifest TEXT NOT NULL, page TEXT NOT NULL, section TEXT NOT NULL, ts REAL,
    PRIMARY KEY (urn, manifest, page));
"""
# which texts have a word in them (texts/concordance.py). On a big library it takes a moment to
# make, and searches work without it, so a file busy just now gets it the next time it's opened.
WORD_INDEX = "CREATE INDEX IF NOT EXISTS work_forms_lemma ON work_forms(lemma_id)"


def columns(db: sqlite3.Connection, table: str) -> set[str]:
    """The names of a table's columns; empty if there's no such table."""
    return {r[1] for r in db.execute(f"PRAGMA table_info({table})")}


def add_column(db: sqlite3.Connection, table: str, name: str, kind: str) -> None:
    """Add a column to a table, unless it has it. `kind` is the rest of its definition, such as TEXT."""
    if name not in columns(db, table):
        db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")


def _to_1(db: sqlite3.Connection) -> None:
    """Files from before they were numbered (up to Scriptorium 1.2.0), whatever they lack."""
    if columns(db, "categories") and "parent" not in columns(db, "categories"):
        # categories from before they could nest: all at the top level
        db.executescript("""
            BEGIN IMMEDIATE;
            CREATE TABLE categories_new (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE, parent INTEGER NOT NULL DEFAULT 0,
                collapsed INTEGER NOT NULL DEFAULT 0, UNIQUE (parent, name));
            INSERT INTO categories_new (id, name, collapsed) SELECT id, name, collapsed FROM categories;
            DROP TABLE categories;
            ALTER TABLE categories_new RENAME TO categories;
            COMMIT;""")
    db.executescript(TABLES)
    for table in ("works", "catalog"):
        for name in ("author_grc", "title_grc", "grade_info"):
            add_column(db, table, name, "TEXT")
    add_column(db, "works", "parser", "INTEGER")


def _to_2(db: sqlite3.Connection) -> bool:
    """Files up to Scriptorium 1.3.2: the headwords of the Greek texts put right (texts/mend.py), after copying the file
    to the backups folder. Nothing in the tables themselves changes, so if it can't be done now (no room for the copy,
    or the importer is busy with the file), the library works as it did and it's done next time."""
    return _put_right(db, 2, "library.db.before-headwords.bak", mend.mend)


def _to_3(db: sqlite3.Connection) -> bool:
    """Files up to Scriptorium 2.0.0: names that had been read as ordinary words (texts/mend.names), by the dictionaries
    beside the file; without them, next time."""
    folder = os.path.dirname(_path(db))
    resolver = Resolver(os.path.join(folder, "lexicon.db"), os.path.join(folder, "morph.db"))
    try:
        if not resolver.available and db.execute("SELECT 1 FROM works LIMIT 1").fetchone() is not None:
            return False
        return _put_right(db, 3, "library.db.before-names.bak", lambda db: mend.names(db, resolver))
    finally:
        if resolver.morph.db is not None:
            resolver.morph.db.close()


def _put_right(db: sqlite3.Connection, number: int, copy: str, do: Callable[[sqlite3.Connection], None]) -> bool:
    """Do what a step does to the texts, all of it or nothing, once there's a copy of the file. Whether it's done."""
    if db.execute("SELECT 1 FROM works LIMIT 1").fetchone() is None:
        return True
    try:
        db.commit()
        _copy(db, copy)
        db.execute("BEGIN IMMEDIATE")
        try:
            if db.execute("PRAGMA user_version").fetchone()[0] < number:    # (the other of the two may just have done it)
                do(db)
        except BaseException:
            db.rollback()
            raise
        db.commit()
        return True
    except (sqlite3.OperationalError, OSError):
        return False


def _path(db: sqlite3.Connection) -> str:
    return next((r[2] for r in db.execute("PRAGMA database_list") if r[1] == "main"), "")


def _copy(db: sqlite3.Connection, name: str) -> None:
    """Copy the file as it is now into the backups folder beside it, unless there's a copy already."""
    path = _path(db)
    if not path:                                # (one kept in memory)
        return
    folder = os.path.join(os.path.dirname(path), "backups")
    made = os.path.join(folder, name)
    if os.path.exists(made):
        return
    os.makedirs(folder, exist_ok=True)
    part = f"{made}.{os.getpid()}.part"
    try:
        copy = sqlite3.connect(part)
        try:
            db.backup(copy)
        finally:
            copy.close()
        os.replace(part, made)
    finally:
        if os.path.exists(part):
            os.remove(part)


# {number: what brings a file of the number before up to it}
UPGRADES = {1: _to_1, 2: _to_2, 3: _to_3}


def prepare(db: sqlite3.Connection) -> None:
    """Make the tables in a new file, or bring an older one up to date. (A file from a newer
    Scriptorium is left as it is.)"""
    have = db.execute("PRAGMA user_version").fetchone()[0]
    if have < VERSION:
        if db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone() is None:
            db.executescript(TABLES)
            have = VERSION
        else:
            for n in range(have + 1, VERSION + 1):
                if UPGRADES[n](db) is False:    # put off till next time
                    break
                have = n
        try:
            db.execute(f"PRAGMA user_version = {have}")
        except sqlite3.OperationalError:        # busy: everything's there, so the number can wait for next time
            pass
    try:
        db.execute(WORD_INDEX)
    except sqlite3.OperationalError:
        pass
    db.commit()


def connect(path: str, wait: int) -> sqlite3.Connection:
    """Open library.db, ready to use. wait: how many seconds to wait while someone else writes.

    The app and the importer share the file: in WAL mode reading never waits for a text being
    saved, nor the importer for the window reading. The mode stays with the file; if it's busy
    just now, it's set next time."""
    db = sqlite3.connect(path, timeout=wait)
    try:
        db.execute("PRAGMA busy_timeout = 1000")
        db.execute("PRAGMA journal_mode = WAL")
    except sqlite3.OperationalError:
        pass
    finally:
        db.execute(f"PRAGMA busy_timeout = {wait * 1000}")
    prepare(db)
    return db
