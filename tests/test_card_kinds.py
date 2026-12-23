"""The kinds of cards, and the id a card keeps for good.

An ordinary card (a word or a phrase) is of the kind "word"; a form of a word, or a sentence with a word left
out, is another kind, and isn't a word you know. Every card has an id that's the same in every copy of cards.db
it's in, so two computers can tell it's one card. An older cards.db gets both when it's opened, and nothing
else in it changes.

Run with:  python -m unittest tests.test_card_kinds -v
"""
import os
import shutil
import sqlite3
import tempfile
import unittest
from types import SimpleNamespace as NS

from scriptorium.core import scheduler
from scriptorium.core.store import KINDS, Store
from scriptorium.core.vocab import Vocab
from scriptorium.lang.greek import match_key

# cards.db as 1.4.0 left it: its cards table, with the columns in the order they came
OLD_CARDS = """
CREATE TABLE cards (
    id INTEGER PRIMARY KEY, deck TEXT NOT NULL DEFAULT 'Default', front TEXT NOT NULL, back TEXT NOT NULL,
    created REAL NOT NULL, state TEXT NOT NULL DEFAULT 'new', interval REAL NOT NULL DEFAULT 0,
    ease REAL NOT NULL DEFAULT 2.5, reps INTEGER NOT NULL DEFAULT 0, lapses INTEGER NOT NULL DEFAULT 0,
    due REAL NOT NULL DEFAULT 0, last_review REAL, stability REAL NOT NULL DEFAULT 0,
    difficulty REAL NOT NULL DEFAULT 0, word TEXT, off INTEGER NOT NULL DEFAULT 0, lang TEXT);
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO settings VALUES ('scheduler', '%s'), ('new_per_day', '10');
INSERT INTO cards VALUES
    (3, 'Greek::1', 'λόγος, ὁ', 'word', 1700000000.123456, 'review', 12.5, 2.5, 4, 1, 1800000000.5,
     1790000000.25, 14.25, 5.5, 'L:λογος', 0, 'grc'),
    (7, 'Latin', 'rex', 'king', 1700000001.5, 'new', 0, 2.5, 0, 0, 1700000001.5, NULL, 0, 0, NULL, 1, 'la');
""" % scheduler.VERSION


class CardKindsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "cards.db")

    def open(self, path=None) -> Store:
        store = Store(path or self.path)
        self.addCleanup(store.db.close)
        return store

    def old_file(self):
        db = sqlite3.connect(self.path)
        db.executescript(OLD_CARDS)
        before = [tuple(r) for r in db.execute("SELECT * FROM cards ORDER BY id")]
        columns = [r[1] for r in db.execute("PRAGMA table_info(cards)")]
        db.close()
        return before, ", ".join(columns)

    def test_a_card_is_a_word_unless_its_said_to_be_something_else(self):
        store = self.open()
        word = store.get(store.add("λόγος", "word"))
        form = store.get(store.add("λόγῳ", "dative singular of λόγος", kind="form"))
        self.assertEqual((word.kind, form.kind), ("word", "form"))
        self.assertEqual(KINDS[0], "word")
        with self.assertRaises(ValueError):
            store.add("a", "b", kind="sentence")
        store.update_text(form.id, "λόγου", "genitive singular of λόγος", "Forms")
        self.assertEqual(store.get(form.id).kind, "form")

    def test_every_card_has_an_id_of_its_own_for_good(self):
        store = self.open()
        ids = [store.add("a", "b"), store.add("a", "b", "Other")]
        store.import_text("c,d\ne,f", "Default", reverse=True)
        store.import_cards([("g", "h", "Default", True)])
        uids = [r[0] for r in store.q("SELECT uid FROM cards")]
        self.assertEqual((len(uids), len(set(uids))), (7, 7))
        self.assertTrue(all(uids))
        kept = store.get(ids[0]).uid
        store.update_text(ids[0], "x", "y", "Elsewhere")
        store.reset([ids[0]])
        store.move([ids[0]], "Again")
        self.assertEqual(store.get(ids[0]).uid, kept)
        self.assertEqual(self.open().get(ids[0]).uid, kept)         # and it's in the file

    def test_an_older_file_opens_unchanged(self):
        before, columns = self.old_file()
        store = self.open()
        self.assertEqual([tuple(r) for r in store.q(f"SELECT {columns} FROM cards ORDER BY id")], before)
        self.assertEqual({c.kind for c in (store.get(3), store.get(7))}, {"word"})
        self.assertEqual(store.q("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_an_older_file_is_backed_up_first_but_only_once(self):
        before, columns = self.old_file()
        backup = os.path.join(self.dir.name, "backups", "cards.db.before-card-ids.bak")
        self.open().db.close()
        db = sqlite3.connect(backup)
        self.addCleanup(db.close)
        self.assertEqual([tuple(r) for r in db.execute("SELECT * FROM cards ORDER BY id")], before)
        made = os.stat(backup).st_mtime_ns
        self.open()
        self.assertEqual((os.stat(backup).st_mtime_ns, os.listdir(os.path.dirname(backup))),
                         (made, [os.path.basename(backup)]))
        other = os.path.join(self.dir.name, "new", "cards.db")          # a new file has nothing to back up
        os.makedirs(os.path.dirname(other))
        self.open(other)
        self.assertEqual(os.listdir(os.path.dirname(other)), ["cards.db"])

    def test_two_copies_of_an_older_file_agree(self):
        """Someone who has copied their cards to a second computer already: each card is the same card on both."""
        self.old_file()
        other = os.path.join(self.dir.name, "copy.db")
        shutil.copy(self.path, other)
        a, b = self.open(), self.open(other)
        self.assertEqual([r[0] for r in a.q("SELECT uid FROM cards ORDER BY id")],
                         [r[0] for r in b.q("SELECT uid FROM cards ORDER BY id")])
        a.add("new", "here")
        b.add("new", "here")                                        # but a card added on each is two cards
        self.assertNotEqual(a.get(8).uid, b.get(8).uid)

    def test_an_older_version_can_go_on_using_the_file(self):
        """1.4.0 knows nothing of either: what it adds is an ordinary card, and gets its id the next time."""
        store = self.open()
        store.add("λόγῳ", "dative singular of λόγος", kind="form")
        store.db.close()
        db = sqlite3.connect(self.path)                             # as 1.4.0's Store.add does it
        db.execute("INSERT INTO cards (deck, front, back, created, due, word, lang) VALUES (?, ?, ?, ?, ?, ?, ?)",
                   ("Default", "νοῦς", "mind", 1.5, 1.5, None, "grc"))
        db.commit()
        db.close()
        store = self.open()
        self.assertEqual([(r["kind"], bool(r["uid"])) for r in store.q("SELECT * FROM cards ORDER BY id")],
                         [("form", True), ("word", True)])

    def test_only_words_count_as_words_you_know(self):
        """A card for a form doesn't make its word known, nor does the form count as a word of its own."""
        store = self.open()
        word = store.add("λόγος", "word")
        form = store.add("ἀνθρώπῳ", "dative singular of ἄνθρωπος", kind="form")
        gap = store.add("ὁ … καλός ἐστιν", "ἵππος", kind="gap")
        library = NS(available=True, stamp=1, engine=lambda: "test", lemma_keys=lambda: set(), lookup=lambda head: None)
        vocab = Vocab(store, library, NS())
        for _ in range(2):                                          # the second time from what's been saved
            vocab.refresh(force=True)
            self.assertEqual(vocab.levels, {f"L:{match_key('λόγος')}": 1})
            self.assertEqual([bool(vocab.unit_of(i)) for i in (word, form, gap)], [True, False, False])
        store.set_setting("words_version", "")                      # worked out again, as after an update
        vocab.refresh()
        self.assertEqual(list(vocab.cards.values()), [[word]])


if __name__ == "__main__":
    unittest.main()
