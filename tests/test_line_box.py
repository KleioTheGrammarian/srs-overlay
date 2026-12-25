"""The box in the reader's header that goes to a line or a section, on a small made-up library in a temporary folder.

Run with:  python -m unittest tests.test_line_box -v

Small windows open while it runs, nearly see-through. They don't take the keyboard, so what a key does is called."""
import tempfile
import time
import tkinter as tk
import unittest
from unittest import mock

from scriptorium.ui import line_box, reader
from tests import test_places_window

ILIAD, PLATO = "urn:cts:greekLit:tlg0012.tlg001", "urn:cts:greekLit:tlg0059.tlg011"
MEDEA = "urn:cts:greekLit:tlg0006.tlg003"
LONG = "ἀγαθὸς ἀνήρ. " * 120                    # a page has room for two of these
SPEECH = "τὴν παιδείαν ὅτι δεῖ ταῦτα εἰς τὸ γεννᾶν"
TEXTS = {ILIAD: ("Homer", "Iliad", [(f"{book}.{n}", "l", "μῆνιν ἄειδε θεὰ") for book in (1, 2) for n in range(1, 61)]),
         PLATO: ("Plato", "Symposium", [("172a", "p", LONG), ("173a", "p", LONG), ("174a", "p", LONG), ("", "sp", "ΣΩ."),
                                        ("175a", "p", SPEECH), ("", "sp", "ΑΓ."), ("175c", "p", "ἀγαθὸς ἀνήρ."),
                                        ("176a", "p", LONG)]),
         # line 44 is the last on its page, and the other speaker says the rest of it on the next
         MEDEA: ("Euripides", "Medea", [("", "sp", "ΜΗΔΕΙΑ")] + [(str(n), "l", "μῆνιν ἄειδε θεὰ") for n in range(1, 44)] +
                 [("44", "l", "ἀγαθὸς ἀνήρ,"), ("", "sp", "ΤΡΟΦΟΣ"), ("44", "l", "ὁ λόγος ἐστὶ καλός.")] +
                 [(str(n), "l", "μῆνιν ἄειδε θεὰ") for n in range(45, 60)])}
SECTIONS = (("δεῖ", "175b"), ("γεννᾶν", "175c"))


class LineBoxTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tk.Tk()
        self.root.withdraw()
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append(e)
        for p in (mock.patch.object(reader, "style_window", lambda top: top.attributes("-alpha", 0.02)),
                  mock.patch.object(reader, "bring_forward", lambda *a, **k: None),
                  mock.patch.object(line_box, "HOLD", 60_000), mock.patch.object(line_box, "FADE", 60),
                  mock.patch.object(line_box, "STEP", 20)):
            p.start()
            self.addCleanup(p.stop)
        self.app = test_places_window.App(self.root, tmp.name, TEXTS)
        with self.app.library.db as db:
            seq, = db.execute("SELECT seq FROM passages WHERE cite = '175a'").fetchone()
            db.executemany("INSERT INTO sections VALUES (?, ?, ?, ?)",
                           [(PLATO, seq, SPEECH.index(word), n) for word, n in SECTIONS])

    def tearDown(self):
        self.root.update()
        self.app.close()
        for job in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.after_cancel(job)
        self.root.destroy()
        self.assertEqual(self.errors, [])

    def open(self, urn):
        r = self.app.open_reader(urn)
        self.root.update()
        return r, r.line_box

    def type(self, b, text):
        """Type in the box and press Enter."""
        b._enter()
        b.box.set(text)
        b._typed()

    def lit(self, r) -> list[str]:
        """The parts of the page that are lit up."""
        at = r.text.tag_ranges("glow")
        return [r.text.get(a, b) for a, b in zip(at[::2], at[1::2])]

    def test_it_lists_every_number(self):
        r, b = self.open(PLATO)
        self.assertEqual(list(b.box.cget("values")), ["172a", "173a", "174a", "175a", "175b", "175c", "176a"])
        self.assertEqual((b.box.get(), str(b.box.cget("state"))), (line_box.HINT, "normal"))
        self.assertEqual(len(self.open(ILIAD)[1].box.cget("values")), 120)

    def test_typing_a_number_goes_there_and_lights_it_up(self):
        r, b = self.open(PLATO)
        self.type(b, "175b")
        self.assertGreater(r.page, 0)
        self.assertEqual(self.lit(r), ["175b δεῖ ταῦτα εἰς τὸ "])
        at = r.text.tag_ranges("glow")[0]                   # (the light goes out by itself after a while)
        self.assertEqual(self.app.library.position(PLATO), r.page)          # your place, as when you turn pages
        self.root.update()
        self.assertIsNotNone(r.text.dlineinfo(at))    # it has been scrolled to
        self.assertEqual(b.box.get(), "175b")

    def test_a_section_that_goes_on_in_the_next_speech(self):
        r, b = self.open(PLATO)
        self.type(b, "175c")
        self.assertEqual(self.lit(r), ["175c γεννᾶν", "ΑΓ.  ἀγαθὸς ἀνήρ."])

    @mock.patch.object(line_box, "HOLD", 500)
    def test_the_light_goes_out(self):
        r, b = self.open(ILIAD)
        self.type(b, "2.7")
        self.assertEqual(len(self.lit(r)), 1)
        self.type(b, "2.8")                                                 # only the last one stays lit
        self.assertEqual(len(self.lit(r)), 1)
        end = time.time() + 5
        while self.lit(r) and time.time() < end:
            self.root.update()
            time.sleep(0.01)
        self.assertEqual(self.lit(r), [])
        self.assertIsNone(b._fading)

    def test_a_line_of_the_book_you_are_in(self):
        r, b = self.open(ILIAD)
        self.type(b, "2.50")
        self.type(b, "7")
        self.assertEqual(b.box.get(), "2.7")
        self.type(b, "1.7")
        self.type(b, "9")
        self.assertEqual((b.box.get(), r.page), ("1.9", 0))

    def test_choosing_from_the_list(self):
        r, b = self.open(ILIAD)
        b.box.current(119)
        b.box.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual((r.page, b.box.get()), (len(r.pages) - 1, "2.60"))
        self.assertEqual(self.lit(r), ["\t60\tμῆνιν ἄειδε θεὰ"])

    def test_the_list_opens_at_where_you_are(self):
        r, b = self.open(ILIAD)
        r.show_page(len(r.pages) - 1)
        b._open()
        self.assertEqual(b.box.get(), b.numbering.cites[b.here()])
        self.assertEqual(b.numbering.places[b.here()].passage, r.pages[-1][0])
        b.box.set("1.3")                                                    # something has been typed: there
        b._open()
        self.assertEqual(b.box.current(), 2)

    def test_a_number_the_text_hasnt_got(self):
        r, b = self.open(PLATO)
        self.type(b, "300a")
        self.assertEqual((r.page, self.lit(r)), (0, []))
        self.assertIn("“300a” isn't in this text: its numbers go from 172a to 176a", r.status.cget("text"))
        self.type(b, "173c")
        self.assertEqual(b.box.get(), "173a")
        self.assertIn("doesn't mark 173c: this is 173a", r.status.cget("text"))
        self.type(b, "174a")
        self.assertNotIn("173c", r.status.cget("text"))                     # (it's about the last one)

    def test_turning_the_page_empties_it(self):
        r, b = self.open(ILIAD)
        self.type(b, "1.5")
        r.render()
        self.assertEqual(b.box.get(), "1.5")
        r.show_page(1)
        self.assertEqual((b.box.get(), b.last), (line_box.HINT, None))
        b._enter()
        self.assertEqual(b.box.get(), "")                                   # ready to be typed in
        b._leave()
        self.assertEqual(b.box.get(), line_box.HINT)
        self.type(b, "")
        self.assertEqual(r.page, 1)

    def test_a_text_that_is_read_again_is_listed_again(self):
        r, b = self.open(PLATO)
        with self.app.library.db as db:
            db.execute("UPDATE passages SET cite = '172e' WHERE cite = '173a'")
        self.app.library.reload()
        r._read_again()
        self.assertEqual(b.box.cget("values")[1], "172e")

    # ------------------------------------------------------------ only the place gone to
    def only(self, r) -> str:
        """Tick the box, or untick it; what's on the page then."""
        r.line_box.only.set(not r.line_box.only.get())
        r.line_box._ticked()
        return self.page(r)

    def page(self, r) -> str:
        self.root.update()
        return r.text.get("1.0", "end").strip()

    def test_only_the_section_gone_to(self):
        r, b = self.open(PLATO)
        before = self.page(r)
        self.assertEqual((self.only(r), r.alone), (before, None))           # nothing has been gone to yet
        self.assertIn("go to a line or section", r.status.cget("text"))
        self.type(b, "175b")
        self.assertEqual(self.page(r), "175b  δεῖ ταῦτα εἰς τὸ")
        self.assertEqual([w["form"] for _, _, w in r.spans], ["δεῖ", "ταῦτα", "εἰς", "τὸ"])
        self.assertEqual((self.lit(r), b.box.get()), ([], "175b"))
        self.type(b, "175a")
        self.assertEqual(self.page(r), "175a  ΣΩ.  τὴν παιδείαν ὅτι")
        self.type(b, "175c")                                                # it goes on in what the next one says
        self.assertEqual(self.page(r), "175c  γεννᾶν\nΑΓ.  ἀγαθὸς ἀνήρ.")
        r.render()                                                          # (a card was added, say)
        self.assertEqual(self.page(r), "175c  γεννᾶν\nΑΓ.  ἀγαθὸς ἀνήρ.")

    def test_unticked_it_shows_the_page_again(self):
        r, b = self.open(PLATO)
        self.only(r)
        with mock.patch.object(line_box, "HOLD", 60_000):                   # (on a busy computer it'd be out before it's looked at)
            self.type(b, "175b")
            self.assertIn("176a", self.only(r))
        self.assertEqual((self.lit(r), b.box.get()), (["175b δεῖ ταῦτα εἰς τὸ "], "175b"))
        self.assertEqual(self.only(r), "175b  δεῖ ταῦτα εἰς τὸ")            # and ticked again, only that

    def test_the_arrows_go_from_one_to_the_next(self):
        r, b = self.open(PLATO)
        self.only(r)
        self.type(b, "173a")
        n = r.page
        for d, cite in ((1, "174a"), (1, "175a"), (1, "175b"), (1, "175c"), (1, "176a"), (1, "176a"), (-1, "175c")):
            r.turn(d)
            self.assertEqual((b.box.get(), self.page(r)[:4]), (cite, cite))
        self.assertGreater(r.page, n)                                       # and the page with them
        self.assertEqual(self.app.library.position(PLATO), r.page)

    def test_turning_to_a_page_or_a_word_shows_the_page(self):
        r, b = self.open(ILIAD)
        self.only(r)
        self.type(b, "1.5")
        self.assertEqual(self.page(r), "5\tμῆνιν ἄειδε θεὰ")
        r.loc.current(0)                                                    # the page it's on
        r.loc.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual((r.alone, b.box.get()), (None, line_box.HINT))
        self.assertIn("40\tμῆνιν", self.page(r))
        r.turn(1)                                                           # a page again, as nothing is gone to
        self.assertEqual((r.page, r.alone), (1, None))
        self.type(b, "1.5")
        r.go_to(20, 0)                                                      # a search's result, or a saved quote
        self.assertEqual((r.alone, r.sel["pidx"]), (None, 20))

    def test_a_line_that_two_speakers_share(self):
        """Its halves are on two pages."""
        self.app.store.set_setting("reader_scansion", "0")                  # (the marks over a line have a row of their own)
        r, b = self.open(MEDEA)
        self.assertEqual(r.passages[r.pages[0][1]][3], "ΤΡΟΦΟΣ")
        self.only(r)
        self.type(b, "44")
        self.assertEqual(self.page(r), "44\tἀγαθὸς ἀνήρ,\nΤΡΟΦΟΣ\n\t\tὁ λόγος ἐστὶ καλός.")
        r.select(len(r.spans) - 1)
        self.assertIn("λόγος ἐστὶ καλός", r.context(r.sel)[0])
        self.type(b, "1")
        self.assertEqual(self.page(r), "ΜΗΔΕΙΑ\n\t1\tμῆνιν ἄειδε θεὰ")

    def test_what_shows_is_called_what_it_is(self):
        r, b = self.open(PLATO)
        r.top.maxsize(4000, 4000)                   # (as below)
        r.top.geometry("1500x700")
        self.assertEqual(r.preread_btn.cget("text"), "Pre-read this page…")
        self.only(r)
        self.type(b, "175b")
        self.root.update()
        self.assertEqual((r.PAGE, r.preread_btn.cget("text")), ("this section", "Pre-read this section…"))
        self.assertIn("←/→ go to the next section", r.status.cget("text"))
        r, b = self.open(ILIAD)                                             # it's remembered, for every text
        self.assertTrue(b.only.get())
        self.type(b, "2.7")
        self.assertEqual((r.PAGE, r.TEXT), ("this line", "the text"))
        self.only(r)
        self.assertEqual(r.PAGE, "this page")
        self.assertIn("←/→ turn pages", r.status.cget("text"))

    def test_a_narrow_window_leaves_things_out_rather_than_cut_them(self):
        r, b = self.open(ILIAD)
        r.top.maxsize(4000, 4000)                   # Tk keeps a window to the screen's size, and GitHub's screen is smaller
        for width, shown in ((1500, True), (900, False)):
            r.top.geometry(f"{width}x700")
            end = time.time() + 5
            while time.time() < end and (bool(r.author_lbl.winfo_manager()) != shown or r.top.winfo_width() != width):
                self.root.update()
                time.sleep(0.01)
            self.root.update()
            self.assertEqual(bool(r.author_lbl.winfo_manager()), shown, width)
            for w in r.nav.pack_slaves() + r.nav.master.pack_slaves():
                self.assertGreaterEqual(w.winfo_width(), w.winfo_reqwidth(), w)


if __name__ == "__main__":
    unittest.main()
