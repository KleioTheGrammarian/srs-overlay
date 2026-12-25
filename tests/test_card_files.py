"""Cards out to a file and in again: what Scriptorium wrote comes back whole, other files are read in whatever encoding they
were saved, and the import window shows the first cards before anything's added. And decks put together, and searching the
cards. Everything is in a temporary folder.

Run with:  python -m unittest tests.test_card_files -v

A small window opens while it runs, nearly see-through."""
import os
import random
import tempfile
import tkinter as tk
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core import ankifile, textfile
from scriptorium.core.store import Store, parse_card_text
from scriptorium.ui import dialogs, manager

GREEK = "λόγος\tword\nἀγρός\tfield\nἵππος, ἵππου, ὁ\thorse\n"
MONOTONIC = "λόγος\tword\nαγρός\tfield\nίππος\thorse, or a mare\n"          # (what Windows's Greek encoding can hold)


class Files(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.store = Store(os.path.join(tmp.name, "cards.db"))
        self.addCleanup(lambda: self.store.db.close())

    def rows(self, store=None) -> list:
        return [tuple(r) for r in (store or self.store).q("SELECT front, back, deck, kind FROM cards ORDER BY deck, created, id")]


class ThereAndBackTest(Files):
    """A file that Scriptorium wrote."""

    def back(self) -> Store:
        """The cards after going out to a file and into an empty collection."""
        path = os.path.join(self.dir, "out.tsv")
        n = self.store.export_tsv(path)
        text = textfile.read(path)
        self.assertEqual(self.store.import_text(text, "Default"), (0, n), "they're all recognized here")
        other = Store(":memory:")
        self.addCleanup(other.db.close)
        self.assertEqual(other.import_text(text, "Default"), (n, 0))
        return other

    def test_awkward_cards(self):
        for front, back in (("# not a comment", "a card"), ("one", "first line\n# second line\nthird"), ("two", "a\n\nb\n\n\nc"),
                            ("say \"hello\"", "\"quoted\""), ('"', "a quotation mark"), ("a, b, c", "x,y,z\n1,2,3,4,5,6"),
                            ("front", "back"), ("tab\there", "and\tthere"), ("λόγος : word", "ὁ λόγος, λόγου, ὁ"), ("'", "’")):
            self.store.add(front, back, "A::B")
        self.store.add("ἔλυσε", "3rd singular", "Forms", kind="form")
        self.assertEqual(self.rows(self.back()), self.rows())

    def test_a_card_from_the_reader(self):
        self.store.add("ὁ ἀγρός", "field, land\n\nἀγροῦ: genitive singular\n“ἐκ τοῦ ἀγροῦ” (Il. 1.1)", "Reading::Iliad")
        self.assertEqual(self.rows(self.back()), self.rows())

    def test_any_cards(self):
        rng = random.Random(3)
        for _ in range(400):
            sides = ["".join(rng.choice("ab#,;:\"' \t\n\nλόγ") for _ in range(rng.randint(1, 14))).strip() for _ in range(2)]
            if all(sides):
                self.store.add(*sides, rng.choice(("A", "B::C", "Default")))
        self.store.q("DELETE FROM cards WHERE id NOT IN (SELECT MIN(id) FROM cards GROUP BY front, back, deck)")
        self.assertEqual(self.rows(self.back()), self.rows())


class OtherFilesTest(unittest.TestCase):
    """Files made by hand, or by another program."""

    def test_comments_and_empty_lines(self):
        text = "# Chapter 1, nouns\n\nfront,back\nλόγος,word\n  # Chapter 2\nἀγρός,field\n"
        self.assertEqual([c[:2] for c in parse_card_text(text)], [("λόγος", "word"), ("ἀγρός", "field")])

    def test_a_side_with_several_lines(self):
        text = 'front\tback\nλόγος\t"word\n\n# reason, account, speech, story"\nἀγρός\tfield\n'
        self.assertEqual([c[:2] for c in parse_card_text(text)],
                         [("λόγος", "word\n\n# reason, account, speech, story"), ("ἀγρός", "field")])

    def test_a_quotation_mark_never_closed(self):
        text = 'λόγος\t"word\nἀγρός\tfield\nἵππος\thorse\n'
        self.assertEqual([c[:2] for c in parse_card_text(text)], [("λόγος", '"word'), ("ἀγρός", "field"), ("ἵππος", "horse")])

    def test_the_other_ways_to_write_them(self):
        self.assertEqual(parse_card_text("# mine\nλόγος : word\nἀγρός : field: land"),
                         [("λόγος", "word", None, "word"), ("ἀγρός", "field: land", None, "word")])
        self.assertEqual(parse_card_text("sum, esse, fuī, futūrum\tbe\nferō, ferre\tbear"),
                         [("sum, esse, fuī, futūrum", "be", None, "word"), ("ferō, ferre", "bear", None, "word")])
        self.assertEqual(parse_card_text("a\tb\tMy deck\r\nc\td\r\n"), [("a", "b", "My deck", "word"), ("c", "d", None, "word")])


class EncodingTest(unittest.TestCase):
    def test_greek_and_western(self):
        for name in ("utf-8", "utf-8-sig", "utf-16", "utf-16-le", "utf-16-be", "utf-32"):
            self.assertEqual(textfile.decode(GREEK.encode(name)), GREEK, name)
        for text in (MONOTONIC, "ο λόγος\n", "Κεφάλαιο 1\nλέξη;σημασία\n"):
            self.assertEqual(textfile.decode(text.encode("cp1253")), text)
        for text in ("Mädchen\tpuella\nKönig\trex\nGröße, Straße\tmagnitudo", "château\tcastellum\ncréée\tcreata", "“word” – a dash…"):
            self.assertEqual(textfile.decode(text.encode("cp1252")), text)
        self.assertEqual(textfile.decode(b""), "")
        self.assertEqual(textfile.decode(b"plain\tascii"), "plain\tascii")

    def test_what_isnt_text(self):
        for data in (b"PK\x03\x04" + bytes(range(256)) * 8, b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + b"\0\1\2\xff" * 50):
            self.assertIn("\0", textfile.decode(data), "so whoever asked can tell")

    def test_ankis_own_text_files(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("utf-8", "utf-16", "cp1253"):
                path = os.path.join(folder, f"{name}.txt")
                with open(path, "wb") as f:
                    f.write(MONOTONIC.replace("\n", "\r\n").encode(name))
                self.assertEqual([c.front for c in ankifile.read_file(path).cards], ["λόγος", "αγρός", "ίππος"], name)


class TogetherTest(Files):
    """Two decks made into one: no card you're learning stops coming up."""

    def deck(self, name, *fronts, off=False):
        for front in fronts:
            self.store.add(front, "x", name)
        if off:
            self.store.set_paused(name, True)

    def comes_up(self) -> set:
        return {c.front for c in self.store.due_cards(9e9, 100)}

    def test_one_thats_on_into_one_thats_off(self):
        self.deck("Mine", "a")
        self.deck("Shipped", "b", off=True)
        self.store.rename_deck("Mine", "Shipped")
        self.assertEqual((self.comes_up(), self.store.paused(), self.store.decks()), ({"a", "b"}, set(), ["Shipped"]))

    def test_one_thats_off_into_one_thats_on(self):
        self.deck("Mine", "a")
        self.deck("Shipped", "b", off=True)
        self.store.rename_deck("Shipped", "Mine")
        self.assertEqual((self.comes_up(), self.store.paused()), ({"a", "b"}, set()))

    def test_both_off(self):
        self.deck("Mine", "a", off=True)
        self.deck("Shipped", "b", off=True)
        self.store.rename_deck("Mine", "Shipped")
        self.assertEqual((self.comes_up(), self.store.paused()), (set(), {"Shipped"}))

    def test_with_decks_inside(self):
        self.deck("A::1", "a1")
        self.deck("A::2", "a2", off=True)
        self.deck("B::1", "b1", off=True)
        self.deck("B::3", "b3", off=True)
        self.store.rename_deck("A", "B")
        self.assertEqual((self.comes_up(), self.store.paused()), ({"a1", "b1"}, {"B::2", "B::3"}))

    def test_a_new_name_keeps_it_as_it_was(self):
        self.deck("A::1", "a1", off=True)
        self.deck("A::2", "a2")
        self.store.rename_deck("A", "A::Old")
        self.assertEqual((self.store.decks(), self.store.paused()), (["A::Old::1", "A::Old::2"], {"A::Old::1"}))

    def test_a_deck_made_again_is_on(self):
        self.deck("A", "a", off=True)
        self.store.delete(self.store.card_ids("A"))
        self.deck("A", "b")
        self.assertEqual(self.comes_up(), {"b"})
        self.deck("C", "c", off=True)
        self.store.move(self.store.card_ids("C"), "A")
        self.deck("C", "d")
        self.assertEqual(self.comes_up(), {"b", "c", "d"})

    def test_the_window_asks(self):
        self.deck("Mine", "a")
        self.deck("Shipped", "b", "c", off=True)
        asked, answers = [], []
        box = NS(askyesno=lambda title, text, **_: (asked.append(text), answers.pop())[1])
        its = NS(app=NS(store=self.store, changed=lambda: None), top=None, deck="Mine")
        its._put_together = lambda *a: manager.Manager._put_together(its, *a)
        for new, answer, decks in ((" Shipped ", False, ["Mine", "Shipped"]), ("Mine again", None, ["Mine again", "Shipped"])):
            answers.append(answer)
            with mock.patch.object(manager, "messagebox", box), mock.patch.object(manager, "ask_text", lambda *a: new):
                manager.Manager.rename_deck(its, "Mine")
            self.assertEqual(self.store.decks(), decks)
        self.assertEqual(len(asked), 1)
        self.assertIn("a deck called “Shipped” already, with 2 cards", asked[0])
        self.assertIn("“Shipped” is turned off", asked[0])
        self.assertEqual(its.deck, "Mine again")


class SearchTest(Files):
    def setUp(self):
        super().setUp()
        for front, back in (("λόγος, λόγου, ὁ", "word"), ("ferō, ferre, tulī, lātum", "bear, carry"), ("Ἀθῆναι", "Athens"),
                            ("iuvenis", "a young man"), ("100%", "all of it"), ("under_score", "a line")):
            self.store.add(front, back)

    def find(self, text, **kw) -> list:
        return [c.front.split(",")[0] for c in self.store.search(text, sort="added", **kw)]

    def test_marks_and_capitals_make_no_difference(self):
        for text in ("λογος", "ΛΌΓΟΣ", "λόγοσ", "λόγος", "  λογου "):
            self.assertEqual(self.find(text), ["λόγος"], text)
        for text in ("fero", "FERŌ", "tuli", "lātum"):
            self.assertEqual(self.find(text), ["ferō"], text)
        self.assertEqual([self.find(text) for text in ("αθηναι", "athens", "juuenis")], [["Ἀθῆναι"], ["Ἀθῆναι"], ["iuvenis"]])

    def test_signs_are_themselves(self):
        self.assertEqual((self.find("%"), self.find("_"), self.find("")), (["100%"], ["under_score"], self.find("")))
        self.assertEqual(len(self.find("")), 6)

    def test_a_card_thats_been_changed(self):
        self.assertEqual(self.find("bear"), ["ferō"])
        its = self.store.search("bear")[0]
        self.store.update_text(its.id, "portō", "carry", "Default")
        self.assertEqual((self.find("bear"), self.find("porto")), ([], ["portō"]))


class WindowTest(Files):
    """The import window."""

    def setUp(self):
        super().setUp()
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.addCleanup(self.root.destroy)
        for p in (mock.patch.object(dialogs, "style_window", lambda top: top.attributes("-alpha", 0.02)),
                  mock.patch.object(dialogs, "bring_forward", lambda *a, **k: None),
                  mock.patch.object(tk.Misc, "grab_set", lambda w: None)):
            p.start()
            self.addCleanup(p.stop)
        self.app = NS(root=self.root, scale=1.0, store=self.store, changed=lambda: None)

    def open(self, **files):
        paths = []
        for name, data in files.items():
            paths.append(os.path.join(self.dir, f"{name}.txt"))
            with open(paths[-1], "wb") as f:
                f.write(data)
        d = dialogs.ImportDialog(self.app, self.root, paths, "folder")
        self.root.update()
        return d

    def shown(self, d) -> list:
        return [[cell.winfo_children()[0].cget("text") for cell in row.winfo_children()] for row in d.first.winfo_children()]

    def test_the_first_cards_are_shown(self):
        d = self.open(cards=(GREEK + "μῆλον\tapple\n").encode("utf-16"))
        self.assertEqual(d.result.cget("text"), "4 cards, such as:")
        self.assertEqual(self.shown(d), [["λόγος", "word"], ["ἀγρός", "field"], ["ἵππος, ἵππου, ὁ", "horse"]])
        self.assertEqual(self.rows(), [], "nothing's been added yet")
        d.run()
        self.assertEqual(len(self.rows()), 4)
        self.assertIn("Imported 4 cards", d.result.cget("text"))

    def test_no_cards(self):
        d = self.open(notes=b"just some words\nand more of them")
        self.assertIn("There are no cards in it", d.result.cget("text"))
        self.assertFalse(d.first.winfo_manager())

    def test_a_file_that_cant_be_read(self):
        d = dialogs.ImportDialog(self.app, self.root, [os.path.join(self.dir, "gone.txt")], "folder")
        self.assertIn("Couldn't read gone.txt", d.result.cget("text"))
        d.run()
        self.assertEqual(self.rows(), [])


if __name__ == "__main__":
    unittest.main()
