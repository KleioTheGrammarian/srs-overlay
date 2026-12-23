"""Small made-up tables of forms and dictionaries for the tests: the few rows the sentences in data/production.json need."""
from __future__ import annotations

import json
import os
import sqlite3
import zlib

from scriptorium.lang.languages import bare, match_key
from scriptorium.lang.lemmafix import MORPH_VERSION

SAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "production.json")
with open(SAMPLES, encoding="utf-8") as f:
    DATA = json.load(f)
GREEK_HEADS = ("διδάσκαλος μαθητής βλέπω πόλις οἰκέω ἄνθρωπος γράφω ζῷον τρέχω ἐάν χαίρω οὐ ἵππος καλός οἰκία χράομαι "
               "βιβλίον ὁ ἐν").split()
DICTIONARY = """
    CREATE TABLE entries (id INTEGER PRIMARY KEY, dict TEXT, head TEXT, hom INTEGER, key TEXT, bare TEXT,
                          forms TEXT, gloss TEXT, runs BLOB);
    CREATE TABLE shortdefs (head TEXT, key TEXT, bare TEXT, gloss TEXT, src TEXT, rank INTEGER);
    CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);"""
LATIN_TABLES = """
    CREATE TABLE core (key TEXT PRIMARY KEY, head TEXT, rank INTEGER, gloss TEXT, pos TEXT, card TEXT);
    CREATE TABLE lookup (form_key TEXT PRIMARY KEY, lemma TEXT);
    CREATE TABLE wh_entries (id INTEGER PRIMARY KEY, lemma TEXT, pos TEXT, which INTEGER, var INTEGER,
                             info TEXT, freq INTEGER, meaning TEXT);
    CREATE TABLE wh_stems (stem TEXT, n INTEGER, entry INTEGER);
    CREATE TABLE wh_infl (pos TEXT, which INTEGER, var INTEGER, feats TEXT, stem INTEGER, ending TEXT, freq INTEGER);"""


def make_data(folder: str) -> None:
    """The tables a Reader needs, with the words of the test's sentences."""
    db = sqlite3.connect(os.path.join(folder, "morph.db"))
    db.executescript("CREATE TABLE forms (key TEXT, bare TEXT, lemma TEXT, tag TEXT); CREATE TABLE meta (key, value)")
    db.executemany("INSERT INTO forms VALUES (?, ?, ?, ?)", [(k, bare(k), l, t) for k, l, t in DATA["morph"]])
    db.execute("INSERT INTO meta VALUES ('version', ?)", (MORPH_VERSION,))
    db.commit()
    db.close()
    for name, heads in (("lexicon.db", GREEK_HEADS), ("latin.db", sorted({r[1] for r in DATA["wh_entries"]}))):
        db = sqlite3.connect(os.path.join(folder, name))
        db.executescript(DICTIONARY)
        for head in heads:
            db.execute("INSERT INTO shortdefs VALUES (?, ?, ?, ?, 'x', 1)",
                       (head, match_key(head), bare(head), f"meaning of {head}"))
        if name == "latin.db":
            db.executescript(LATIN_TABLES)
            for table in ("wh_entries", "wh_stems", "wh_infl"):
                rows = DATA[table]
                db.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * len(rows[0]))})", rows)
        db.commit()
        db.close()


def close_tables(latin) -> None:
    latin.db.close()
    latin.morph.db.close()


def make_forms(folder: str) -> None:
    """The tables of forms and dictionaries, with the words of data/forms.json (maintenance/make_test_forms.py makes it)."""
    with open(os.path.join(os.path.dirname(SAMPLES), "forms.json"), encoding="utf-8") as f:
        its = json.load(f)
    db = sqlite3.connect(os.path.join(folder, "morph.db"))
    db.executescript("CREATE TABLE forms (key TEXT, bare TEXT, lemma TEXT, tag TEXT); CREATE TABLE meta (key, value);"
                     "CREATE INDEX of_key ON forms (key); CREATE INDEX of_lemma ON forms (lemma)")
    db.executemany("INSERT INTO forms VALUES (?, ?, ?, ?)",
                   [(k, bare(k), lemma, tag) for lemma, tags in its["greek"].items() for tag, keys in tags.items()
                    for k in keys.split()])
    db.execute("INSERT INTO meta VALUES ('version', ?)", (MORPH_VERSION,))
    db.commit()
    db.close()
    for name, rows in (("lexicon.db", its["lsj"]), ("latin.db", its["latin"])):
        db = sqlite3.connect(os.path.join(folder, name))
        db.executescript(DICTIONARY)
        db.executemany("INSERT INTO entries (dict, head, key, bare, forms, gloss, runs) VALUES (?, ?, ?, ?, '', '', ?)",
                       [(book, head, match_key(head), bare(head), zlib.compress(json.dumps(runs).encode()))
                        for book, head, runs in rows])
        for head in dict.fromkeys(head for _, head, _ in rows):
            db.execute("INSERT INTO shortdefs VALUES (?, ?, ?, ?, 'x', 1)",
                       (head, match_key(head), bare(head), f"meaning of {head}"))
        if name == "latin.db":
            db.executescript(LATIN_TABLES)
            for table, its_rows in (("wh_entries", "entries"), ("wh_stems", "stems"), ("wh_infl", "infl"), ("core", "core")):
                db.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * len(its[its_rows][0]))})", its[its_rows])
        db.commit()
        db.close()
