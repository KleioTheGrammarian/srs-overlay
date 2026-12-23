"""A text in the reader that an older version imported, and one imported again while it's open. A small made-up
library in a temporary folder; nothing is downloaded.

Run with:  python -m unittest tests.test_reader_copy -v

Small windows open while it runs, nearly see-through."""
import tempfile
import tkinter as tk
import unittest
from unittest import mock

from scriptorium.jobs.models import can_read_again
from scriptorium.importing.tei import PARSER
from scriptorium.texts import old_copies
from scriptorium.ui import reader
from tests import test_places_window

REPUBLIC, ILIAD = "urn:cts:greekLit:tlg0059.tlg030", "urn:cts:greekLit:tlg0012.tlg001"
PARAGRAPH = "τὴν παιδείαν ὅτι δεῖ ταῦτα εἰς τὸ γεννᾶν"
TEXTS = {REPUBLIC: ("Plato", "Republic", [("4.423a", "p", "ἀγαθὸς ἀνήρ. " * 300), ("4.424a", "p", PARAGRAPH)]),
         ILIAD: ("Homer", "Iliad", [("1.1", "l", "μῆνιν ἄειδε θεὰ")])}


class CopyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tk.Tk()
        self.root.withdraw()
        self.errors, self.imports = [], []
        self.root.report_callback_exception = lambda *e: self.errors.append(e)
        for p in (mock.patch.object(reader, "style_window", lambda top: top.attributes("-alpha", 0.02)),
                  mock.patch.object(reader, "bring_forward", lambda *a, **k: None),
                  mock.patch.object(reader, "ImportDialog", lambda app, parent, urns: self.imports.append(urns))):
            p.start()
            self.addCleanup(p.stop)
        self.app = test_places_window.App(self.root, tmp.name, TEXTS)
        self.lib = self.app.library
        with self.lib.db as db:                 # as version 1.0.0 left them
            db.execute("UPDATE works SET engine = 'lookup', imported = 1, parser = NULL")

    def tearDown(self):
        self.root.update()
        self.app.close()
        for job in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.after_cancel(job)
        self.root.destroy()
        self.assertEqual(self.errors, [])

    def import_again(self):
        """What importing the Republic again does to the library, and what the app does when it's finished."""
        with self.lib.db as db:
            seq, = db.execute("SELECT seq FROM passages WHERE cite = '4.424a'").fetchone()
            db.execute("UPDATE passages SET cite = '4.423e' WHERE cite = '4.424a'")
            db.executemany("INSERT INTO sections VALUES (?, ?, ?, ?)",
                           [(REPUBLIC, seq, PARAGRAPH.index(word), n) for word, n in (("δεῖ", "424a"), ("γεννᾶν", "424b"))])
            db.execute("UPDATE works SET imported = 2, parser = 3 WHERE urn = ?", (REPUBLIC,))
        self.lib.reload()
        for r in list(self.app.readers.values()):
            r.cards_changed()

    def shown(self, r) -> bool:
        return bool(r.old_bar.winfo_manager())

    def test_an_old_copy_says_so_and_offers_to_be_read_again(self):
        r = self.app.open_reader(REPUBLIC)
        self.assertTrue(self.shown(r))
        self.assertIn("only the first section letter", r.old_lbl.cget("text"))
        self.root.update()
        r.old_btn.event_generate("<ButtonPress-1>", x=3, y=3)
        r.old_btn.event_generate("<ButtonRelease-1>", x=3, y=3)
        self.assertEqual(self.imports, [[REPUBLIC]])
        self.assertFalse(self.shown(self.app.open_reader(ILIAD)))           # lines have no letters to lose

    def test_what_each_version_got_wrong(self):
        """Every copy that should be read again is found, with what's wrong with it, and no other."""
        line, para = ("l", "μῆνιν ἄειδε θεὰ"), ("p", PARAGRAPH)
        play = [("1", *line), ("", "sp", "Χορός"), ("410", *line)]
        texts = {"urn:cts:greekLit:play": (2, play, []), "urn:cts:latinLit:play": (2, play, []),       # (Latin ones were whole)
                 "urn:cts:greekLit:new": (3, play, []), "urn:cts:greekLit:dialogue": (2, [("173a", *para), ("", "sp", "ΣΩ.")], []),
                 "urn:cts:latinLit:sallust": (2, [("1", *para), ("2", *para)], [(0, 5, "2")]),
                 "urn:cts:greekLit:plato": (2, [("173a", *para)], [(0, 5, "173b")]),
                 "urn:cts:greekLit:john": (2, [("1.23", *para), ("", *line)], []),
                 "urn:cts:latinLit:satires": (2, [(str(n), *line) for _ in range(3) for n in range(1, 31)], []),
                 "urn:cts:latinLit:phi1348.abo022": (2, [("1.1", *para)], []),      # (Domitian: no sign of it in the copy)
                 "urn:cts:latinLit:phi0474.phi013": (3, [("1.3", "p", "maximus, Ti. Titum Gracchum")], []),
                 "urn:cts:latinLit:phi0588.abo001": (3, [("4", "p", "ferretur, GaiumC. Flaminium")], []),
                 "urn:cts:latinLit:phi0588.abo002": (3, [("1", "p", "Themistocles, Neocli filius")], []),
                 "urn:cts:latinLit:phi0119.phi001": (PARSER, [("1", "l", "Si in me exerciturus es")], []),
                 "urn:cts:greekLit:tlg4036.tlg023": (3, [("1", "p", "ὁ δὲ λόγος")], []),
                 "urn:cts:latinLit:good": (2, [(str(n), *line) for n in (1, 2, 2, 3)], [])}
        with self.lib.db as db:
            for urn, (parser, passages, sections) in texts.items():
                db.execute("INSERT INTO works (urn, author, title, parser) VALUES (?, '', '', ?)", (urn, parser))
                db.executemany("INSERT INTO passages (urn, seq, cite, kind, text, toks) VALUES (?, ?, ?, ?, ?, '[]')",
                               [(urn, i, *p) for i, p in enumerate(passages)])
                db.executemany("INSERT INTO sections VALUES (?, ?, ?, ?)", [(urn, *s) for s in sections])
        self.lib.reload()
        self.assertEqual(self.lib.outdated(), {
            REPUBLIC: old_copies.LETTERS, "urn:cts:greekLit:play": old_copies.SPEECHES,
            "urn:cts:latinLit:phi1348.abo022": old_copies.PASSAGES, "urn:cts:greekLit:tlg4036.tlg023": old_copies.TWICE,
            "urn:cts:latinLit:phi0474.phi013": old_copies.TWICE, "urn:cts:latinLit:phi0588.abo001": old_copies.TWICE,
            **{f"urn:cts:{name}": old_copies.NUMBERS for name in ("latinLit:sallust", "greekLit:john", "latinLit:satires")}})
        r = self.app.open_reader("urn:cts:greekLit:play")
        self.assertIn("left out some of its speeches", r.old_lbl.cget("text"))
        self.assertIn("has some words in it twice", self.app.open_reader("urn:cts:latinLit:phi0474.phi013").old_lbl.cget("text"))
        self.assertFalse(self.shown(self.app.open_reader("urn:cts:greekLit:new")))

    def test_numbers_beside_the_lines(self):
        """Every fifth line has its number. A verse that has several lines (the Psalms) has it once, at the first."""
        line = ("l", "μῆνιν ἄειδε θεὰ")
        texts = {"urn:cts:greekLit:homer": [(f"1.{n}", *line) for n in range(1, 12)],
                 "urn:cts:greekLit:psalms": [(f"22.{n}", *line) for n in range(1, 4) for _ in range(3)],
                 "urn:cts:greekLit:john": [("12.39", "p", PARAGRAPH * 9), *[("12.41", *line)] * 2, ("12.42", "p", PARAGRAPH * 9)]}
        with self.lib.db as db:
            for urn, passages in texts.items():
                db.execute("INSERT INTO works (urn, author, title, parser) VALUES (?, '', '', 3)", (urn,))
                db.executemany("INSERT INTO passages (urn, seq, cite, kind, text, toks) VALUES (?, ?, ?, ?, ?, '[]')",
                               [(urn, i, *p) for i, p in enumerate(passages)])
        self.lib.reload()
        beside = {}
        for urn in texts:
            r = self.app.open_reader(urn)
            got = [r.text.get(*at).strip() for at in zip(*[iter(r.text.tag_ranges("lnum"))] * 2)]
            beside[urn.split(":")[-1]] = " ".join(got).split()
        self.assertEqual(beside, {"homer": ["1", "5", "10"], "psalms": ["1", "2", "3"], "john": ["41"]})

    def test_an_open_text_that_is_imported_again_shows_the_new_copy(self):
        r, other = self.app.open_reader(REPUBLIC), self.app.open_reader(ILIAD)
        r.show_page(1)
        r.select(0)
        self.assertEqual((r.labels[1], r.loc.get()), ("4.424a", "4.424a"))
        before = other.passages
        self.import_again()
        self.assertIs(self.app.open_reader(REPUBLIC), r)                    # the same window
        self.assertEqual((r.page, r.labels[1], r.loc.get()), (1, "4.423e–424b", "4.423e–424b"))
        self.assertEqual(r.text.get("1.0", "end").split("\n")[0],
                         "4.423e  τὴν παιδείαν ὅτι 424a δεῖ ταῦτα εἰς τὸ 424b γεννᾶν")
        self.assertIsNone(r.sel)
        self.assertFalse(self.shown(r))
        self.assertIs(other.passages, before)                               # only the text that was imported

    def test_a_review_leaves_the_chosen_word_alone(self):
        r = self.app.open_reader(REPUBLIC)
        r.show_page(1)
        r.select(0)
        passages = r.passages
        self.app.changed()
        r.cards_changed()
        self.assertEqual((r.sel["form"], r.passages is passages), ("τὴν", True))

    def test_one_that_a_model_read_waits_for_it(self):
        with self.lib.db as db:
            db.execute("UPDATE works SET engine = 'odycy'")
        self.assertFalse(can_read_again(self.app, self.lib.work(REPUBLIC)))
        r = self.app.open_reader(REPUBLIC)
        self.assertTrue(self.shown(r))
        self.assertIn("OdyCy read it but doesn't load now", r.old_lbl.cget("text"))
        self.assertFalse(r.old_btn.winfo_manager())
        self.app.model_ok["grc"] = True
        self.assertTrue(can_read_again(self.app, self.lib.work(REPUBLIC)))


if __name__ == "__main__":
    unittest.main()
