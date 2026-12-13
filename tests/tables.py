"""Small made-up tables of forms and dictionaries for the tests: the few rows the sentences in data/production.json need."""
from __future__ import annotations

import json
import os
import sqlite3

from scriptorium.lang.languages import bare, match_key
from scriptorium.lang.lemmafix import MORPH_VERSION

SAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "production.json")
with open(SAMPLES, encoding="utf-8") as f:
    DATA = json.load(f)
GREEK_HEADS = ("διδάσκαλος μαθητής βλέπω πόλις οἰκέω ἄνθρωπος γράφω ζῷον τρέχω ἐάν χαίρω οὐ ἵππος καλός οἰκία χράομαι "
               "βιβλίον ὁ ἐν").split()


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
        db.executescript("""
            CREATE TABLE entries (id INTEGER PRIMARY KEY, dict TEXT, head TEXT, hom INTEGER, key TEXT, bare TEXT,
                                  forms TEXT, gloss TEXT, runs BLOB);
            CREATE TABLE shortdefs (head TEXT, key TEXT, bare TEXT, gloss TEXT, src TEXT, rank INTEGER);
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);""")
        for head in heads:
            db.execute("INSERT INTO shortdefs VALUES (?, ?, ?, ?, 'x', 1)",
                       (head, match_key(head), bare(head), f"meaning of {head}"))
        if name == "latin.db":
            db.executescript("""
                CREATE TABLE core (key TEXT PRIMARY KEY, head TEXT, rank INTEGER, gloss TEXT, pos TEXT, card TEXT);
                CREATE TABLE lookup (form_key TEXT PRIMARY KEY, lemma TEXT);
                CREATE TABLE wh_entries (id INTEGER PRIMARY KEY, lemma TEXT, pos TEXT, which INTEGER, var INTEGER,
                                         info TEXT, freq INTEGER, meaning TEXT);
                CREATE TABLE wh_stems (stem TEXT, n INTEGER, entry INTEGER);
                CREATE TABLE wh_infl (pos TEXT, which INTEGER, var INTEGER, feats TEXT, stem INTEGER, ending TEXT,
                                      freq INTEGER);""")
            for table in ("wh_entries", "wh_stems", "wh_infl"):
                rows = DATA[table]
                db.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * len(rows[0]))})", rows)
        db.commit()
        db.close()


def close_tables(latin) -> None:
    latin.db.close()
    latin.morph.db.close()
