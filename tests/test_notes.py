"""Highlights and notes (texts/notes.py), and how they stay on the same words when their text is read again
(texts/anchors.py): with passages the old copy lacked, divided in other places, and with words changed, dropped or
printed twice around them. A small library in a temporary folder.

Run with:  python -m unittest tests.test_notes -v"""
import contextlib
import os
import random
import tempfile
import unittest

from scriptorium.core.carry import carry_over
from scriptorium.core.store import Store
from scriptorium.importing.writer import LibraryWriter
from scriptorium.lang.languages import word_re
from scriptorium.texts import anchors
from scriptorium.texts.library import Library
from scriptorium.texts.notes import Notes, at, matches, narrow, part_of, topmost
from scriptorium.texts.quotes import whole_words

HEROD = "urn:cts:greekLit:tlg0016.tlg001"
GAUL = "urn:cts:latinLit:phi0448.phi001"
WORDS = word_re("grc")
TEXT = [("1.1.1", "p", "Περσέων μέν νυν οἱ λόγιοι Φοίνικας αἰτίους φασὶ γενέσθαι τῆς διαφορῆς. τούτους γὰρ ἀπὸ τῆς "
                       "Ἐρυθρῆς καλεομένης θαλάσσης ἀπικομένους ἐπὶ τήνδε τὴν θάλασσαν, καὶ οἰκήσαντας τοῦτον τὸν χῶρον."),
        ("1.1.2", "p", "τὸ δὲ Ἄργος τοῦτον τὸν χρόνον προεῖχε ἅπασι τῶν ἐν τῇ νῦν Ἑλλάδι καλεομένῃ χωρῇ. ἀπικομένους δὲ "
                       "τοὺς Φοίνικας ἐς δὴ τὸ Ἄργος τοῦτο διατίθεσθαι τὸν φόρτον."),
        ("1.1.3", "p", "πέμπτῃ δὲ ἢ ἕκτῃ ἡμέρῃ ἀπ’ ἧς ἀπίκοντο, ἐξεμπολημένων σφι σχεδὸν πάντων, ἐλθεῖν ἐπὶ τὴν "
                       "θάλασσαν γυναῖκας ἄλλας τε πολλὰς καὶ δὴ καὶ τοῦ βασιλέος θυγατέρα."),
        ("1.1.4", "p", "ταύτας στάσας κατὰ πρύμνην τῆς νεὸς ὠνέεσθαι τῶν φορτίων τῶν σφι ἦν θυμὸς μάλιστα, καὶ τοὺς "
                       "Φοίνικας διακελευσαμένους ὁρμῆσαι ἐπ’ αὐτάς."),
        ("1.2.1", "p", "οὕτω μὲν Ἰοῦν ἐς Αἴγυπτον ἀπικέσθαι λέγουσι Πέρσαι, οὐκ ὡς Ἕλληνές, καὶ τῶν ἀδικημάτων πρῶτον "
                       "τοῦτο ἄρξαι. μετὰ δὲ ταῦτα Ἑλλήνων τινάς φασι τῆς Φοινίκης ἐς Τύρον προσσχόντας ἁρπάσαι.")]
FORMULA = "ἦμος δ’ ἠριγένεια φάνη ῥοδοδάκτυλος Ἠώς,"
MORE = [("0.1", "p", "Ἡροδότου Ἁλικαρνησσέος ἱστορίης ἀπόδεξις ἥδε, ὡς μήτε τὰ γενόμενα ἐξ ἀνθρώπων ἐξίτηλα γένηται."),
        ("0.2", "p", "μήτε ἔργα μεγάλα τε καὶ θωμαστά, τὰ μὲν Ἕλλησι τὰ δὲ βαρβάροισι ἀποδεχθέντα, ἀκλεᾶ γένηται.")]


def passages(rows) -> list:
    """As Library.passages() has them."""
    return [(i, *row, [[m.start(), m.end(), 0, 0] for m in WORDS.finditer(row[2])]) for i, row in enumerate(rows)]


def place(text: list, words: str, nth: int = 0):
    """Where these words are in a text's passages: the nth time they come."""
    for i, p in enumerate(text):
        found = p[3].find(words)
        while found >= 0:
            if nth == 0:
                return (i, found), (i, found + len(words))
            nth -= 1
            found = p[3].find(words, found + 1)
    raise AssertionError(words)


class FindTest(unittest.TestCase):
    """anchors.find(), without a library."""

    def check(self, words: str, new: list, now: str | None = "", nth: int = 0, now_nth: int | None = None, near=None,
              old: list = TEXT):
        """Highlighted in `old`, the words are at `now` (or the same words, if that's "") in `new`."""
        before, after = passages(old), passages(new)
        first, last = place(before, words, nth)
        got = anchors.find(anchors.anchor(before, first, last), after, near)
        if now is None:
            self.assertIsNone(got)
        else:
            self.assertEqual(got, place(after, now or words, nth if now_nth is None else now_nth))

    def changed(self, *pairs) -> list:
        """The text with some of its words changed."""
        out = []
        for cite, kind, text in TEXT:
            for a, b in pairs:
                text = text.replace(a, b)
            out.append((cite, kind, text))
        self.assertNotEqual(out, TEXT)
        return out

    def test_the_same_text(self):
        self.check("καὶ", TEXT, nth=2)
        self.check("τῶν φορτίων τῶν σφι", TEXT)

    def test_passages_that_were_missing(self):
        for words, nth in (("καὶ", 0), ("καὶ", 3), ("τὸν", 1), ("ἄλλας τε πολλὰς", 0)):
            self.check(words, [*MORE, *TEXT], nth=nth, now_nth=nth + (words == "καὶ"))
            self.check(words, [*TEXT[:1], *MORE, *TEXT[1:]], nth=nth, now_nth=nth + (words == "καὶ" and nth > 0))

    def test_divided_in_other_places(self):
        """All of it in one paragraph, and each sentence in its own."""
        one = [("1", "p", " ".join(t for _, _, t in TEXT))]
        each = [(str(k), "p", s.strip() + ".") for k, s in enumerate(" ".join(t for _, _, t in TEXT).split(".")) if s.strip()]
        for words, nth in (("καὶ", 1), ("τὴν", 1), ("Φοίνικας ἐς δὴ τὸ Ἄργος", 0), ("ὁρμῆσαι ἐπ’ αὐτάς.", 0)):
            self.check(words, one, nth=nth)
            self.check(words, each, nth=nth)

    def test_words_spelled_and_marked_otherwise(self):
        new = self.changed(("’", "ʼ"), ("ὰ", "ά"), ("ὶ", "ί"), (",", " ,"), ("  ", " "))
        self.check("καὶ δὴ", new, "καί δὴ")
        self.check("ἀπ’ ἧς ἀπίκοντο", new, "ἀπʼ ἧς ἀπίκοντο")

    def test_a_word_beside_it_changed(self):
        self.check("πολλὰς", self.changed(("ἄλλας τε", "ἄλλας")))
        self.check("πολλὰς", self.changed(("ἄλλας τε πολλὰς", "τε καὶ ἄλλας πολλὰς")))
        self.check("πολλὰς", self.changed(("πολλὰς καὶ δὴ", "πολλὰς δὴ")))

    def test_a_word_printed_twice(self):
        """What an older version made of an abbreviation: the letters it had, and then the word."""
        twice = self.changed(("Φοίνικας ἐς", "Φοίν Φοίνικας ἐς"))
        self.check("Φοίνικας ἐς δὴ", twice)
        old = twice
        self.check("Φοίνικας ἐς δὴ", TEXT, old=old)
        self.check("τοὺς Φοίν Φοίνικας ἐς", TEXT, "τοὺς Φοίνικας ἐς", old=old)

    def test_its_own_words_changed(self):
        self.check("ἐξεμπολημένων", self.changed(("ἐξεμπολημένων", "ἐξημπολημένων")), "ἐξημπολημένων")
        self.check("τῶν ἀδικημάτων πρῶτον", self.changed(("ἀδικημάτων", "ἀδίκων")), "τῶν ἀδίκων πρῶτον")
        self.check("θυμὸς", self.changed(("ἦν θυμὸς μάλιστα", "ἦν νόος μάλιστα")), "νόος")     # another in its place

    def test_words_that_are_gone(self):
        self.check("θυμὸς", self.changed(("ἦν θυμὸς μάλιστα", "ἦν μάλιστα")), None)
        self.check("καὶ", self.changed(("πολλὰς καὶ δὴ", "πολλὰς δὴ")), None, nth=1)         # (there are others)
        self.check("ἐλθεῖν ἐπὶ τὴν θάλασσαν", TEXT[:2] + TEXT[3:], None)
        self.check("καὶ", [("1", "p", "ἄλλος τις λόγος καὶ ἄλλα.")], None)
        self.check("καὶ", [], None)

    def test_lines_that_are_repeated(self):
        """The same line, with the same around it, in several places: the one that's where it's likely to be."""
        line = lambda n: [(f"{n}.{k}", "l", t) for k, t in enumerate((                                    # noqa: E731
            "ὣς οἳ μὲν κατὰ δῶμα περικλυτοῦ Ἀλκινόοιο", FORMULA, "καὶ τότ’ ἄρ’ ἐξ εὐνῆς ὄρνυτο φαίδιμος ἥρως"))]
        old = [*line(1), ("1.9", "l", "ἄλλο τι"), *line(2), ("2.9", "l", "ἕτερόν τι"), *line(3)]
        new = [*MORE, *old]
        for n in range(3):
            i = 4 * n + 1
            self.check("φάνη", new, nth=n, old=old, near=(i + len(MORE), 0))

    def test_more_than_one_passage(self):
        before = passages(TEXT)
        first, last = place(before, "καλεομένῃ χωρῇ")[0], place(before, "πολλὰς καὶ")[1]
        its = anchors.anchor(before, first, last)
        self.assertEqual(its.words.count("\n"), 1)
        for rows in ([*MORE, *TEXT], [*TEXT[:2], *MORE, *TEXT[2:]],
                     [TEXT[0], ("1.1.2", "p", f"{TEXT[1][2]} {TEXT[2][2]}"), *TEXT[3:]]):
            after = passages(rows)
            self.assertEqual(anchors.find(its, after), (place(after, "καλεομένῃ χωρῇ")[0], place(after, "πολλὰς καὶ")[1]))

    def test_changes_by_chance(self):
        """Every word of the text, after changes made anywhere in it: on the same word or, now and then, on none, but
        never on another."""
        rnd = random.Random(4)
        before = passages(TEXT)
        right = lost = 0
        for _ in range(7):
            rows, keep = [], []                                 # keep: which word of the old text each new one is
            number = 0
            for cite, kind, text in TEXT:
                if rnd.random() < 0.3:
                    rows.append(rnd.choice(MORE))
                    keep.append([None] * len(rows[-1][2].split()))
                words, its = text.split(), []
                new = []
                for w in words:
                    chance = rnd.random()
                    if chance < 0.02:                           # dropped
                        number += 1
                        continue
                    if chance < 0.04:                           # its first letters printed before it
                        new.append(w[:3])
                        its.append(None)
                    new.append(w.replace("’", "ʼ").rstrip("·,") if chance > 0.5 else w)
                    its.append(number)
                    number += 1
                rows.append((cite, kind, " ".join(new)))
                keep.append(its)
            after = passages(rows)
            where = {n: (i, sum(len(w) + 1 for w in rows[i][2].split()[:k])) for i, its in enumerate(keep)
                     for k, n in enumerate(its) if n is not None}
            number = 0
            for i, p in enumerate(before):
                start = 0
                for w in p[3].split():
                    ends = whole_words(before, (i, start), (i, start + len(w)))
                    got = anchors.find(anchors.anchor(before, *ends), after)
                    if got is not None and number in where:
                        self.assertEqual(got[0], where[number], (w, rows))
                    right += got is not None
                    lost += got is None and number in where
                    start += len(w) + 1
                    number += 1
        self.assertGreater(right, 600)
        self.assertLess(lost, 0.01 * right)


class NotesTest(unittest.TestCase):
    """Notes in cards.db, with texts imported by the import tool's own writer."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "library.db")
        self.store = Store(os.path.join(tmp.name, "cards.db"))
        self.addCleanup(self.store.db.close)
        self.notes = Notes(self.store)
        self.read(TEXT)
        self.lib = Library(self.path)
        self.addCleanup(lambda: self.lib.db.close())

    def read(self, rows, urn=HEROD, author="Herodotus", title="Histories"):
        """What the import tool does with a text."""
        writer = LibraryWriter(self.path)
        with contextlib.closing(writer.db):
            words = [[(m.start(), m.end(), m[0], m[0], "NOUN", "") for m in WORDS.finditer(r[2])] for r in rows]
            writer.save_work(urn, {"author": author, "title": title}, "ed", "perseus", rows, words, "lookup")

    def read_again(self, rows):
        """It's imported again, and then the app looks at the library again."""
        self.read(rows)
        self.lib.reload()
        carry_over(self.store, self.lib)

    def add(self, words: str, nth: int = 0, urn=HEROD, **more):
        ps = self.lib.passages(urn)
        ends = place(ps, words, nth)
        return self.notes.add(self.lib.work(urn), ps, part_of(ps, {}, *ends, self.lib.lemmas()), **more)

    def words(self, note) -> str:
        """What the text has now where a note is."""
        note = self.notes.get(note.id)
        (i, a), (j, b) = note.quote.start, note.quote.end
        ps = self.lib.passages(note.urn)
        return ps[i][3][a:b] if i == j else ps[i][3][a:] + "\n" + ps[j][3][:b]

    def test_making_and_changing_one(self):
        version = self.store.version
        note = self.add("Φοίνικας αἰτίους", color="blue", text="  Γιατί;  ")
        self.assertEqual((note.color, note.text, note.quote.text, note.quote.cite, note.lost),
                         ("blue", "Γιατί;", "Φοίνικας αἰτίους", "1.1.1", False))
        self.assertEqual([w for _, _, w in note.quote.words], ["Φοίνικας", "αἰτίους"])
        again = self.add("Φοίνικας αἰτίους", color="pink")          # the same words: another colour
        self.assertEqual((again.id, again.color, again.text), (note.id, "pink", "Γιατί;"))
        self.assertEqual(self.notes.change(note.id, text="").text, "")
        self.assertEqual(len(self.notes.all()), 1)
        self.notes.remove(note.id)
        self.assertEqual((self.notes.all(), self.store.version), ([], version))
        self.assertIsNone(self.notes.change(note.id, color="blue"))

    def test_which_one_shows(self):
        long, short = self.add("οἱ λόγιοι Φοίνικας αἰτίους φασὶ"), self.add("Φοίνικας", color="green")
        mine = self.notes.of(HEROD)
        letter = TEXT[0][2].index("Φοίνικας")
        self.assertEqual(at(mine, 0, letter).id, short.id)
        self.assertEqual(at(mine, 0, letter + len("Φοίνικας")).id, long.id)
        self.assertIsNone(at(mine, 0, 0))
        self.assertEqual([n.id for n in topmost(mine)], [short.id, long.id])

    def test_they_stay_on_their_words(self):
        its = [self.add("καὶ", n, text=str(n)) for n in range(4)] + [self.add("ὁρμῆσαι ἐπ’ αὐτάς.")]
        self.read_again([MORE[0], *TEXT[:2], ("1.1.3", "p", f"{TEXT[2][2]} {TEXT[3][2]}"), *TEXT[4:]])
        got = [self.notes.get(n.id) for n in its]
        self.assertEqual([self.words(n) for n in its], ["καὶ"] * 4 + ["ὁρμῆσαι ἐπ’ αὐτάς."])
        self.assertEqual([n.quote.start[0] for n in got], [1, 3, 3, 3, 3])
        self.assertEqual([n.quote.cite for n in got], ["1.1.1", "1.1.3", "1.1.3", "1.1.3", "1.1.3"])
        self.assertEqual([n.text for n in got[:4]], list("0123"))
        self.assertEqual(self.notes.settle(self.lib), 0)            # once is enough

    def test_words_that_are_gone_and_come_back(self):
        note = self.add("ἐλθεῖν ἐπὶ τὴν θάλασσαν", text="kept")
        self.read_again(TEXT[:2] + TEXT[3:])
        got = self.notes.get(note.id)
        self.assertTrue(got.lost)
        self.assertEqual((got.text, got.quote.text, got.quote.cite), ("kept", "ἐλθεῖν ἐπὶ τὴν θάλασσαν", "1.1.3"))
        self.assertIsNone(at([got], 2, 60))
        self.read_again([*MORE, *TEXT])
        self.assertFalse(self.notes.get(note.id).lost)
        self.assertEqual(self.words(note), "ἐλθεῖν ἐπὶ τὴν θάλασσαν")

    def test_a_text_that_was_removed_and_imported_again(self):
        """Then nothing says where its passages went."""
        note = self.add("καὶ", 2)
        self.lib.delete_work(HEROD)
        carry_over(self.store, self.lib)
        self.assertFalse(self.notes.get(note.id).lost)
        self.read_again([*MORE, *TEXT])
        self.assertEqual((self.words(note), self.notes.get(note.id).quote.start),
                         ("καὶ", (4, place(passages(TEXT), "καὶ", 2)[0][1])))

    def test_only_the_text_that_was_read_again(self):
        self.read([("1.1", "p", "Gallia est omnis divisa in partes tres.")], GAUL, "Caesar", "Gallic War")
        self.lib.reload()
        carry_over(self.store, self.lib)
        gaul, mine = self.add("omnis divisa", urn=GAUL), self.add("Φοίνικας")
        self.read([*MORE, *TEXT])
        self.lib.reload()
        self.assertEqual(self.notes.settle(self.lib, but={HEROD}), 0)
        self.assertEqual(self.notes.settle(self.lib), 1)
        self.assertEqual((self.words(gaul), self.words(mine)), ("omnis divisa", "Φοίνικας"))

    def test_looking_for_one(self):
        a = self.add("Φοίνικας αἰτίους", text="Whose fault was it?")
        b = self.add("ἐς Τύρον", color="green")
        self.assertTrue(matches(a, "φοινικας") and matches(a, "FAULT") and matches(a, "herodotus fault") and matches(a, ""))
        self.assertFalse(matches(a, "τυρον") or matches(b, "fault"))
        both = [a, b]
        self.assertEqual(narrow(both, written=True), [a])
        self.assertEqual(narrow(both, color="green"), [b])
        self.assertEqual(narrow(both, "herodotus", urn=HEROD), both)
        self.assertEqual(narrow(both, lang="la"), [])


if __name__ == "__main__":
    unittest.main()
