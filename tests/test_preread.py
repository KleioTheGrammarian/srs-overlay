"""The pre-read window: how much of a text your cards cover, what the ticked words add, enough of them for a target,
a text's books one at a time, and long lists. A small made-up library in a temporary folder; nothing real is read or
written.

Run with:  python -m unittest tests.test_preread -v

Small windows open while it runs, nearly see-through."""
import os
import tempfile
import time
import tkinter as tk
import traceback
import unittest
from collections import Counter
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core.vocab import ToLearn
from scriptorium.texts.passages import parts_of
from scriptorium.ui import reader, reader_dialogs
from scriptorium.ui.library_page import LibraryPage
from tests import test_places_window

EPIC, PLAY, LONG = "urn:cts:greekLit:tlg0012.tlg001", "urn:cts:greekLit:tlg0011.tlg002", "urn:cts:latinLit:phi0001.phi001"
HECTOR, QUEEN = "urn:cts:greekLit:tlg0012.tlg009", "urn:cts:latinLit:phi0690.phi009"
# book 1: ἵππος 6 times, λόγος 3, ὁδός 1; book 2: λόγος 2, θεός 5, ὁδός 1, πόλις 2
BOOK_1 = [("1.1", "l", "ἵππος ἵππος λόγος ἵππος"), ("1.2", "l", "ἵππος λόγος ὁδός"), ("1.3", "l", "ἵππος ἵππος λόγος")]
BOOK_2 = [("2.1", "l", "λόγος θεός θεός πόλις"), ("2.2", "l", "λόγος θεός ὁδός"), ("2.3", "l", "θεός θεός πόλις")]
LETTERS = "abcdefghiklmnopqrstuxyz"
MANY = [LETTERS[i // 23] + LETTERS[i % 23] + "us" for i in range(500)]
TEXTS = {EPIC: ("Homer", "Iliad", BOOK_1 + BOOK_2),
         PLAY: ("Sophocles", "Antigone", [("1", "l", "λόγος θεός"), ("2", "l", "θεός")]),
         LONG: ("Nemo", "Words", [("1", "p", " ".join(MANY))]),
         HECTOR: ("Homer", "Hector", [("1", "l", "Ἕκτωρ ἵππος Ἕκτωρ")]),
         QUEEN: ("Vergil", "Dido", [("1", "l", "Regina equus")])}


class PartsTest(unittest.TestCase):
    """Which parts a text has (texts/passages.parts_of)."""

    def test_books(self):
        self.assertEqual(parts_of(["1.1", "1.2", "2.1", "10.1", "2.2"]), {"1": [0, 1], "2": [2, 4], "10": [3]})
        self.assertEqual(parts_of(["1.1.1", "1.2.1", "2.1.1"]), {"1": [0, 1], "2": [2]})

    def test_a_passage_with_no_cite_goes_with_what_is_before_it(self):
        self.assertEqual(parts_of(["", "1.1", None, "2.1", ""]), {"1": [0, 1, 2], "2": [3, 4]})

    def test_a_text_without_any(self):
        for cites in (["1", "2", "3"], ["17a", "18a"], ["1.1", "1.2"], [], [""]):
            self.assertEqual(parts_of(cites), {}, cites)


class ToLearnTest(unittest.TestCase):
    """How far a text's words take you."""

    def test_enough(self):
        w = ToLearn("la", [("a", 30), ("b", 15), ("c", 4), ("d", 1)], {}, 50, 100)
        self.assertEqual([w.enough(p) for p in (40, 50, 51, 80, 81, 95, 96, 98, 99, 100)], [0, 0, 1, 1, 2, 2, 3, 3, 3, 4])
        self.assertEqual((w.pct(), w.pct([0, 2]), w.pct(range(4))), (50, 84, 100))

    def test_nothing_to_learn_or_to_read(self):
        self.assertEqual((ToLearn("la", [], {}, 7, 7).pct(), ToLearn("la", [], {}, 7, 7).enough(98)), (100, 0))
        self.assertEqual((ToLearn("la", [], {}, 0, 0).pct(), ToLearn("la", [], {}, 0, 0).enough(90)), (100, 0))


class WindowTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("1000x700")
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append("".join(traceback.format_exception(*e)))
        for p in (*(mock.patch.object(m, "style_window", lambda top: top.attributes("-alpha", 0.02))
                    for m in (reader, reader_dialogs)),
                  *(mock.patch.object(m, "bring_forward", lambda *a, **k: None) for m in (reader, reader_dialogs))):
            p.start()
            self.addCleanup(p.stop)
        self.app = test_places_window.App(self.root, tmp.name, TEXTS)
        self.store, self.vocab = self.app.store, self.app.vocab

    def tearDown(self):
        self.root.update()
        self.app.close()
        self.root.destroy()
        self.assertFalse(self.errors, "\n".join(self.errors))

    def open(self, urn) -> reader_dialogs.PreReadDialog:
        """The window as the Library opens it."""
        page = NS(app=self.app, mgr=NS(top=self.root), selected=urn, frame=self.root, refresh=lambda: None,
                  works={w["urn"]: w for w in self.app.library.works()})
        d = LibraryPage.preread(page)
        self.root.update()
        return d

    def ticked(self, d) -> list[str]:
        return [d.words.words[i][0][2:] for i in sorted(d.on)]

    def targets(self, d) -> list[str]:
        return [b.cget("text") for b in d.targets.shown if b.cget("text")[0].isdigit()]

    # ---- the counting
    def test_the_parts_add_up_to_the_text(self):
        whole = self.vocab.coverage(EPIC)
        parts = [self.vocab.part_coverage(EPIC, p) for p in self.app.library.parts(EPIC)]
        self.assertEqual([dict(p.counts) for p in parts],
                         [{"L:ἵππος": 6, "L:λόγος": 3, "L:ὁδός": 1}, {"L:θεός": 5, "L:λόγος": 2, "L:ὁδός": 1, "L:πόλις": 2}])
        self.assertEqual(sum((p.counts for p in parts), Counter()), whole.counts)
        self.assertEqual(self.app.library.parts(PLAY), [])

    def test_a_headword_you_chose_counts_in_its_own_part(self):
        seq = next(s for s, cite, *_ in self.app.library.passages(EPIC) if cite == "2.2")
        self.store.set_lemma_fix("ὁδός", "ὁδός", "πόλις", "NOUN", EPIC, seq, len("λόγος θεός "))
        one, two = (self.vocab.part_coverage(EPIC, p) for p in "12")
        self.assertEqual((one.counts["L:ὁδός"], two.counts["L:ὁδός"], two.counts["L:πόλις"]), (1, 0, 3))
        self.assertEqual(one.counts + two.counts, self.vocab.coverage(EPIC).counts)

    def test_a_greek_name_the_model_took_for_a_noun(self):
        with self.app.library.db as db:                         # headwords as the importer leaves them
            for key, head in (("ἕκτωρ", "Ἕκτωρ"), ("regina", "Regina")):
                self.assertEqual(db.execute("UPDATE lemmas SET lemma = ? WHERE key = ?", (head, key)).rowcount, 1)
        self.app.library.reload()
        words = lambda urn: dict(self.vocab.coverage(urn).counts)
        self.assertEqual(words(HECTOR), {"L:ἵππος": 1}, "Ἕκτωρ isn't the word for holding fast")
        self.assertEqual(self.vocab.kind("Ἕκτωρ", "NOUN"), "name")
        self.assertEqual(self.vocab.kind("Ἀθηναῖος", "ADJ"), "word")
        self.assertEqual(len(words(QUEEN)), 2, "in Latin a capital doesn't tell: LatinCy gives regina one")
        self.assertEqual(self.names(HECTOR), ["name", "word", "name"], "the reader says so too")
        self.store.set_lemma_fix("ἕκτωρ", "ἕκτωρ", "Ἕκτωρ", "NOUN")     # you said it's a word: so it is
        self.assertEqual(words(HECTOR), {"L:ἕκτωρ": 2, "L:ἵππος": 1})
        self.assertEqual(self.names(HECTOR), ["word"] * 3)

    def names(self, urn) -> list[str]:
        r = self.app.open_reader(urn)
        self.root.update()
        kinds = [info["kind"] for _, _, info in r.spans]
        r.close()
        return kinds

    # ---- the window
    def test_the_line_follows_the_ticks(self):
        self.store.add("λόγος", "word")                         # 5 of the 20 words
        d = self.open(EPIC)
        self.assertEqual(self.ticked(d), ["ἵππος", "θεός", "ὁδός", "πόλις"])
        self.assertEqual(d.gain.cget("text"), "In your cards: 25% of the text → 100% with these 4")
        for i, said in ((3, "25% of the text → 90% with these 3"), (2, "25% of the text → 80% with these 2"),
                        (0, "25% of the text → 50% with this one"), (1, "25% of the text")):
            d._set(i, False)
            d._count()
            self.assertEqual(d.gain.cget("text"), "In your cards: " + said)
        self.assertEqual(d.add_btn.cget("text"), "Add 0 cards")
        d._all(True)
        self.assertTrue(d.gain.cget("text").endswith("100% with these 4"))
        d.top.destroy()

    def test_enough_for_a_target(self):
        self.store.add("λόγος", "word")
        self.store.set_setting("new_per_day", 2)
        d = self.open(EPIC)
        self.assertEqual(self.targets(d), ["90%  ·  3 words  ·  2 days", "95%  ·  4 words  ·  2 days",
                                           "98%  ·  4 words  ·  2 days"])
        d.targets.shown[1].command()
        self.assertEqual(self.ticked(d), ["ἵππος", "θεός", "ὁδός"], "the commonest, whatever was ticked before")
        self.assertTrue(d.gain.cget("text").endswith("→ 90% with these 3"))
        self.assertEqual(d.pace.cget("text"), "At 2 new cards a day that's 2 days. Another new card is waiting too.")
        d.save()
        self.assertEqual([tuple(r) for r in self.store.q("SELECT front, deck FROM cards WHERE deck != 'Default'")],
                         [("ἵππος", "Pre-read::Iliad"), ("θεός", "Pre-read::Iliad"), ("ὁδός", "Pre-read::Iliad")])
        self.assertEqual(self.vocab.coverage(EPIC).pct(1, tokens=True), 90, "just what the window said")
        d = self.open(EPIC)
        self.assertEqual(self.targets(d), ["95%  ·  1 word  ·  1 day", "98%  ·  1 word  ·  1 day"], "90% is reached")
        d.top.destroy()

    def test_one_book(self):
        self.store.add("λόγος", "word")
        d = self.open(EPIC)
        self.assertEqual(list(d.part.cget("values")), ["The whole text", "1", "2"])
        d.choose_part("2")
        self.assertEqual(self.ticked(d), ["θεός", "πόλις", "ὁδός"])
        self.assertEqual(d.gain.cget("text"), "In your cards: 20% of this part → 100% with these 3")
        self.assertEqual((d.title.cget("text"), d.deck.get()), ("Most common new words in Iliad 2", "Pre-read::Iliad::2"))
        d.choose_part("1")
        self.assertEqual((self.ticked(d), d.deck.get()), (["ἵππος", "ὁδός"], "Pre-read::Iliad::1"))
        d.deck.set("Mine")
        d.choose_part("2")
        self.assertEqual(d.deck.get(), "Mine", "a deck of your own stays")
        d.choose_part("The whole text")
        self.assertEqual(len(d.words.words), 4)
        d.top.destroy()

    def test_a_play_has_no_parts(self):
        d = self.open(PLAY)
        self.assertFalse(d.part.winfo_manager())
        d.top.destroy()

    def test_a_long_list_is_all_there(self):
        d = self.open(LONG)
        self.assertEqual((len(d.words.words), len(d.on)), (500, 40))
        self.assertEqual(self.targets(d)[0], "90%  ·  450 words  ·  45 days")
        d.targets.shown[1].command()                            # before the list has filled up
        end = time.time() + 10
        while d.filling and time.time() < end:
            self.root.update()
        rows = d.tree.get_children()
        self.assertEqual(len(rows), 500)
        marks = [d.tree.item(r, "values")[0][0] for r in rows]
        self.assertEqual((marks.count("☑"), marks[449], marks[450]), (450, "☑", "☐"))
        d.save()
        self.assertEqual(self.store.q("SELECT COUNT(*) FROM cards").fetchone()[0], 450)

    def test_closing_it_while_it_fills(self):
        d = self.open(LONG)
        d.show(None)                                            # from the top again: only the first rows are there
        self.assertTrue(d.filling)
        d.top.destroy()
        self.root.update()
        time.sleep(0.05)
        self.root.update()                                      # (tearDown looks for errors)

    def test_a_limit_for_the_language(self):
        self.store.set_setting("new_by_language", 1)
        self.store.set_new_limits({"grc": 1, "la": 9})
        for w in ("ᾠδή", "ἄναξ"):
            self.store.add(w, "x")
        self.store.add("equus", "horse")
        d = self.open(EPIC)
        self.assertEqual(d.pace.cget("text"), "At 1 new card a day that's 5 days. 2 other new cards are waiting too.")
        self.store.set_new_limits({"grc": 0, "la": 9})
        d._count()
        self.assertIn("0 a day in Settings", d.pace.cget("text"))
        d.top.destroy()

    def test_everything_known(self):
        for w in ("λόγος", "θεός"):
            self.store.add(w, "x")
        with mock.patch("scriptorium.ui.library_page.messagebox") as box:
            self.assertIsNone(self.open(PLAY))
        self.assertTrue(box.showinfo.called)

    def test_a_page_in_the_reader(self):
        self.store.add("λόγος", "word")
        r = self.app.open_reader(EPIC)
        self.root.update()
        r.alone = False
        here = Counter(info["form"] for _, _, info in r.spans)
        d = r.preread_page()
        self.root.update()
        self.assertEqual(self.ticked(d), [w for w in dict.fromkeys(i["form"] for _, _, i in r.spans) if w != "λόγος"],
                         "all of them, in the order they're read")
        have, total = here["λόγος"], sum(here.values())
        self.assertTrue(d.gain.cget("text").startswith(f"In your cards: {100 * have / total:.0f}% of this page → 100%"))
        self.assertEqual((self.targets(d), bool(d.part.winfo_manager())), ([], False), "a page has no targets")
        self.assertEqual(d.tree.item("0", "values")[2], str(here["ἵππος"]))
        d.top.destroy()


if __name__ == "__main__":
    unittest.main()
