"""Highlights and notes in the reader, and what's finished and read there: against small made-up texts in a temporary
folder. Nothing real is read or written.

Run with:  python -m unittest tests.test_reader_notes -v

Small windows open while it runs, nearly see-through."""
import time
import unittest
from unittest import mock

from scriptorium.texts.notes import COLORS
from scriptorium.ui import reader_progress
from tests.test_quotes_window import APOLOGY, ILIAD, WindowTest
from tests.test_places_window import FILLER


class NotesTest(WindowTest):
    def painted(self, r, tag: str) -> list[str]:
        """What has a tag, a piece at a time."""
        where = [str(i) for i in r.text.tag_ranges(tag)]
        return [r.text.get(a, b) for a, b in zip(where[::2], where[1::2])]

    def test_highlighting_what_was_dragged_over(self):
        r = self.open(ILIAD)
        self.drag(r, "θεὰ", "οὐλομένην")
        items = self.right_click(r, "Ἀχιλῆος")
        self.assertEqual(list(items["Highlight"].items), list(COLORS.values()))
        items["Highlight"].items["Green"]()
        note, = self.app.notes.all()
        self.assertEqual((note.quote.text, note.color, note.text), ("θεὰ Πηληϊάδεω Ἀχιλῆος\nοὐλομένην", "green", ""))
        self.assertEqual(self.painted(r, "Hgreen"), ["θεὰ Πηληϊάδεω Ἀχιλῆος", "οὐλομένην"])      # not the line's number
        self.assertEqual(self.painted(r, "Ngreen"), [])
        self.assertFalse(r.text.tag_ranges("sel"))
        self.assertIn("Highlighted in green", r.status.cget("text"))
        self.assertIn("notes", self.app.told)

    def test_a_note_on_one_word(self):
        r = self.open(ILIAD)
        self.right_click(r, "ἄειδε")["Write a note…"]()
        box = r.notes.box
        self.assertTrue(box.is_open and box.frame.winfo_manager())
        box.text.insert("1.0", "imperative")
        box.save()
        self.assertEqual([(n.quote.text, n.color, n.text) for n in self.app.notes.all()], [("ἄειδε", "yellow", "imperative")])
        self.assertEqual(self.painted(r, "Nyellow"), ["ἄειδε"])
        r.select(r.find(r.sel["pidx"], 0))                          # another word: the box goes
        self.assertFalse(box.is_open)
        r.select(1)                                                 # that one again: it comes back
        self.assertEqual(box.text.get("1.0", "end-1c"), "imperative")
        r.hover_k = None
        r._said_until = 0
        r._set_hover(1)
        self.assertIn("your note: imperative", r.status.cget("text"))
        self.assertIn("Change your note…", self.right_click(r, "ἄειδε"))

    def test_a_highlight_made_to_write_on_goes_if_nothing_is_written(self):
        r = self.open(ILIAD)
        r.select(1)
        r.notes.write()
        self.assertEqual(len(self.app.notes.all()), 1)
        r.notes.box.close()
        self.assertEqual(self.app.notes.all(), [])
        self.assertEqual(self.painted(r, "Hyellow"), [])
        r.notes.highlight("pink")                                   # one that was there stays
        r.notes.write()
        r.notes.box.close()
        self.assertEqual([n.color for n in self.app.notes.all()], ["pink"])

    def test_the_colours_of_the_box_and_the_keys(self):
        r = self.open(ILIAD)
        r.select(1)
        r.notes.write()
        r.notes.box.text.insert("1.0", "sing!")
        r.notes.box.recolor("blue")
        self.assertEqual([(n.color, n.text) for n in self.app.notes.all()], [("blue", "sing!")])
        self.assertEqual(self.painted(r, "Hblue"), ["ἄειδε"])
        self.assertEqual(r.notes.box.dots.dots["blue"].cget("text"), "●")
        r.notes.box.close()
        r.select(2)
        r.notes.write()                                             # the colour that was used last
        r.notes.box.text.insert("1.0", "x")
        r.notes.box.close()
        self.assertEqual({n.quote.text: n.color for n in self.app.notes.all()}, {"ἄειδε": "blue", "θεὰ": "blue"})
        self.assertLessEqual({"<Control-Key-1>", "<Control-Key-4>", "<Control-Key-n>"}, set(r.top.bind()))

    def test_removing(self):
        r = self.open(ILIAD)
        r.select(1)
        r.notes.highlight("yellow")
        items = self.right_click(r, "ἄειδε")
        self.assertIn("Highlight in another colour", items)
        items["Remove highlight"]()
        self.assertEqual((self.app.notes.all(), self.asked), ([], []))          # nothing written: nothing asked
        r.notes.write()
        r.notes.box.text.insert("1.0", "mine")
        r.notes.box.save()
        self.yes = False
        r.notes.box.remove()
        self.assertEqual(len(self.app.notes.all()), 1)
        self.assertIn("mine", self.asked[-1])
        self.yes = True
        r.notes.box.remove()
        self.assertEqual((self.app.notes.all(), r.notes.box.is_open), ([], False))

    def test_an_empty_note_isnt_left_behind_when_another_opens(self):
        r = self.open(ILIAD)
        r.select(0)
        r.notes.write()
        r.notes.box.text.insert("1.0", "wrath")
        r.notes.box.close()
        r.select(2)
        r.notes.write()                                             # nothing's written on this one
        r.select(0)                                                 # and this one has a note, which opens instead
        self.assertEqual([n.text for n in self.app.notes.all()], ["wrath"])
        self.assertEqual((r.notes.box.is_open, r.notes.box.note.text), (True, "wrath"))
        r.notes.box.close()
        self.assertEqual([n.text for n in self.app.notes.all()], ["wrath"])

    def test_a_highlight_given_a_colour_in_the_box_stays(self):
        r = self.open(ILIAD)
        r.select(1)
        r.notes.write()
        r.notes.box.recolor("pink")
        r.notes.box.close()
        self.assertEqual([(n.color, n.text) for n in self.app.notes.all()], [("pink", "")])

    def test_typing_in_the_box_doesnt_turn_pages(self):
        r = self.open(ILIAD)
        r.select(1)
        r.notes.write()
        turned = []
        with mock.patch.object(r, "turn", turned.append):
            event = mock.Mock(widget=r.notes.box.text)
            self.assertIsNone(r._nav_key(event, 1))
            self.assertEqual(r._nav_key(mock.Mock(widget=r.text), 1), "break")
        self.assertEqual(turned, [1])

    def test_whats_shared_shows_the_shorter_one(self):
        r = self.open(ILIAD)
        self.drag(r, "μῆνιν", "Πηληϊάδεω")
        r.notes.highlight("yellow")
        r.clear_selection()
        r.select(2)
        r.notes.highlight("pink")                                   # (the whole highlight, as the word is in one)
        self.assertEqual({n.color for n in self.app.notes.all()}, {"pink"})
        at = r.text.search("ἄειδε", "1.0")
        r.text.tag_add("sel", at, f"{at}+5c")                       # (a word that's double-clicked)
        r.notes.highlight("blue")
        self.assertEqual((self.painted(r, "Hpink"), self.painted(r, "Hblue")), (["μῆνιν ", " θεὰ Πηληϊάδεω"], ["ἄειδε"]))
        self.right_click(r, "ἄειδε")["Remove highlight"]()
        self.assertEqual((self.painted(r, "Hpink"), self.painted(r, "Hblue")), (["μῆνιν ἄειδε θεὰ Πηληϊάδεω"], []))

    def test_the_text_is_read_again(self):
        r = self.open(APOLOGY)
        self.drag(r, "ἀγαθὸς", "ἀνήρ")
        r.notes.highlight("green")
        with self.app.library.db as db:
            db.execute("UPDATE passages SET seq = seq + 1 WHERE urn = ?", (APOLOGY,))
            db.execute("INSERT INTO passages (urn, seq, cite, kind, text, toks) VALUES (?, 0, '16a', 'p', 'νέον.', '[[0,4,1,1]]')",
                       (APOLOGY,))
            db.execute("UPDATE works SET imported = 5 WHERE urn = ?", (APOLOGY,))
        r._read_again()
        self.assertEqual(self.painted(r, "Hgreen"), ["ἀγαθὸς ἀνήρ"])


class ProgressTest(WindowTest):
    LONG = "urn:cts:greekLit:tlg0059.tlg030"

    def setUp(self):
        super().setUp()
        # the clock is this test's, and you're always reading
        self.now = time.time()
        clock = mock.Mock(time=lambda: self.now)
        for p in (mock.patch.object(reader_progress, "time", clock),
                  mock.patch.object(reader_progress.Progress, "in_use", lambda _: True),
                  mock.patch.object(reader_progress.system, "idle_ms", lambda: 0)):
            p.start()
            self.addCleanup(p.stop)

    def long(self):
        """A text of three books, 60 words a paragraph and about eight paragraphs a page."""
        rows = [(f"{book}.{n}", "p", FILLER) for book in (1, 2, 3) for n in range(1, 13)]
        from tests.test_concordance import make_library
        import os
        path = os.path.join(self.app.dir, "more.db")
        make_library(path, {self.LONG: ("Plato", "Laws", rows)}, [])
        from scriptorium.texts.library import Library
        self.app.library.db.close()
        self.app.library = Library(path)
        self.app.vocab.library = self.app.library
        return self.open(self.LONG)

    def read(self, r, seconds: float):
        """Time goes by, a few seconds at a time."""
        for _ in range(int(seconds / 5)):
            self.now += 5
            r.progress.tell(self.now)

    def test_a_page_counts_once_its_been_read(self):
        r = self.long()
        words = r.progress.words()
        self.assertGreater(words, 300)
        r.progress.tell(self.now)
        self.read(r, 60 * words / 250 + 10)
        r.turn(1)
        line, = self.app.reading.lines()
        self.assertEqual((line.urn, line.title, line.place, line.words, line.pages), (self.LONG, "Plato, Laws", "1.1–8", words, 1))
        self.assertAlmostEqual(line.seconds, 60 * words / 250 + 10, delta=6)
        self.assertEqual(r.loc.cget("values")[0], "✓ 1.1–8")
        self.assertEqual(r.loc.get(), r.labels[1])
        self.assertIn("1.1–8 is finished", r.status.cget("text"))
        self.assertIn("reading", self.app.told)

    def test_a_page_that_was_only_looked_at(self):
        r = self.long()
        r.progress.tell(self.now)
        self.read(r, 10)
        r.turn(1)
        self.assertEqual(self.app.reading.lines(), [])                          # not worth a line
        self.read(r, 30)
        r.turn(-1)
        line, = self.app.reading.lines()
        self.assertEqual((line.words, line.pages, round(line.seconds, -1)), (0, 0, 30))   # the time, but it isn't read
        self.assertEqual(r.progress.spans, [])
        self.app.store.set_setting("reading_log", "0")
        self.read(r, 600)
        r.turn(1)
        self.assertEqual((len(self.app.reading.lines()), r.progress.spans), (1, []))

    def test_marking_pages_books_and_the_text(self):
        r = self.long()
        said = lambda: [w.cget("text") for w in r.progress.end.shown]           # noqa: E731
        self.assertEqual(said(), ["Mark this page finished", "Reading sheet…", "Next page  ▶"])
        r.progress.finish()
        self.assertEqual(said(), ["✓ Finished", "Undo", "Reading sheet…", "Next page  ▶"])
        r.progress.unfinish_page()
        self.assertEqual(said()[0], "Mark this page finished")
        r.turn(1)
        self.assertEqual(said()[1], "Mark all of Laws 1 finished")
        r.progress.end.shown[1].command()
        self.assertEqual(said(), ["✓ Finished", "Undo", "Reading sheet…", "Next page  ▶"])
        self.assertEqual([v[:1] for v in r.loc.cget("values")], ["✓", "✓", *"2233"])
        r.show_page(len(r.pages) - 1)
        self.assertEqual(said(), ["Mark this page finished", "Mark all of Laws 3 finished", "Reading sheet…"])
        r.progress.end.shown[1].command()
        self.assertEqual(said()[2], "Mark all of Laws finished")
        r.progress.end.shown[2].command()
        self.assertTrue(self.app.finished.is_whole(self.LONG, len(r.passages)))

    def test_undoing_it_stays_undone(self):
        r = self.long()
        r.progress.tell(self.now)
        self.read(r, 600)
        r.progress.finish()
        self.assertEqual(len(self.app.reading.lines()), 1)
        self.read(r, 600)
        r.progress.unfinish_page()
        self.assertEqual(self.app.reading.lines(), [])              # the clock has its time again
        r.turn(1)
        self.assertEqual(r.progress.spans, [])
        self.assertEqual([(x.words, x.pages, round(x.seconds)) for x in self.app.reading.lines()], [(0, 0, 1200)])

    def test_marking_it_again_after_all(self):
        r = self.long()
        words = r.progress.words()
        r.progress.tell(self.now)
        self.read(r, 600)
        for _ in range(2):
            r.progress.finish()
            r.progress.unfinish_page()
        r.progress.finish()
        self.assertEqual([(x.words, round(x.seconds)) for x in self.app.reading.lines()], [(words, 600)])

    def test_the_last_page_counts_when_all_of_it_is_marked(self):
        r = self.long()
        r.show_page(len(r.pages) - 1)
        words = r.progress.words()
        r.progress.tell(self.now)
        self.read(r, 600)
        r.progress.end.shown[1].command()                           # Mark all of Laws 3 finished
        self.assertEqual([(x.words, x.pages, round(x.seconds)) for x in self.app.reading.lines()], [(words, 1, 600)])
        self.assertIn("reading log", r.status.cget("text"))
        self.read(r, 600)
        r.progress.end.shown[2].command()                           # Mark all of Laws finished
        r.close()
        self.assertEqual([(x.words, x.pages, round(x.seconds)) for x in self.app.reading.lines()], [(words, 1, 1200)])

    def test_a_page_isnt_counted_twice(self):
        r = self.long()
        words = r.progress.words()
        r.progress.tell(self.now)
        self.read(r, 600)
        r.progress.finish()
        self.read(r, 600)                                           # you look something up before you go on
        r.turn(1)
        self.assertEqual([(x.words, x.pages, round(x.seconds)) for x in self.app.reading.lines()], [(words, 1, 1200)])
        r.turn(-1)
        self.read(r, 600)
        r.turn(1)                                                   # but reading it again counts again
        self.assertEqual([x.words for x in self.app.reading.lines()], [words, words])

    def test_it_says_so_when_marking_doesnt_count(self):
        r = self.long()
        r.progress.finish()
        self.assertEqual(self.app.reading.lines(), [])
        self.assertIn("not counted in your reading log", r.status.cget("text"))
        self.app.store.set_setting("reading_log", "0")
        r.turn(1)
        r.say("")
        r.progress.finish()
        self.assertNotIn("log", r.status.cget("text"))

    def test_the_buttons_take_no_room_in_the_text(self):
        r = self.open(ILIAD)
        self.assertEqual(r.text.get("1.0", "end").rstrip()[-1:], r.passages[-1][3].rstrip()[-1:])
        r.text.tag_add("sel", "1.0", "end")
        self.assertEqual(r.selection().text.split()[-1], r.passages[-1][3].split()[-1])


if __name__ == "__main__":
    unittest.main()
