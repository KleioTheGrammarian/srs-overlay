"""The translation window, beside the reader: on a small made-up library and translations, in a temporary folder. Nothing
is downloaded.

Run with:  python -m unittest tests.test_translation_window -v

Small windows open while it runs, nearly see-through."""
import json
import os
import tempfile
import threading
import time
import tkinter as tk
import unittest
import urllib.error
from unittest import mock

from scriptorium.importing import translation_tei
from scriptorium.texts import translations
from scriptorium.ui import reader, translation_window
from tests import test_places_window
from tests.test_translations import div, tei

CAESAR, ILIAD = "urn:cts:latinLit:phi0448.phi001", "urn:cts:greekLit:tlg0012.tlg001"
PLATO = "urn:cts:greekLit:tlg0059.tlg011"
TEXTS = {CAESAR: ("Caesar", "Gallic War", [(f"1.{c}.{s}", "p", "Gallia est omnis divisa in partes tres. " * 8)
                                           for c in range(1, 7) for s in (1, 2, 3)]),
         ILIAD: ("Homer", "Iliad", [(f"{book}.{n}", "l", "μῆνιν ἄειδε θεὰ") for book in (1, 2) for n in range(1, 61)]),
         PLATO: ("Plato", "Symposium", [("172a", "p", "ὁ λόγος ἐστὶ καλός.")])}
HEAD = '<titleStmt><title>x</title></titleStmt><sourceDesc><publisher>Harper</publisher></sourceDesc>'
GAUL = tei(div("book", 1, "".join(div("chapter", c, f"<p>Chapter {c} of Gaul.</p>") for c in range(1, 7) if c != 4)), HEAD)
WRATH = tei("".join(div("book", b, "".join(f'<milestone unit="card" n="{n}"/><l>Sing {b} {n}</l><l>goddess</l>'
                                           for n in (1, 21, 41))) for b in (1, 2)))
PLAIN = tei("<p>No numbers here.</p>")
FILES = {"gaul": GAUL, "wrath": WRATH, "plain": PLAIN}
LIST = {CAESAR: [["latinLit", "phi0448.phi001.gaul", "W. A. McDevitte", "1869"]],
        ILIAD: [["greekLit", "tlg0012.tlg001.wrath", "Murray", "1924"], ["greekLit", "tlg0012.tlg001.plain", "", ""]]}


class TranslationWindowTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tk.Tk()
        self.root.withdraw()
        self.errors, self.asked, self.offline = [], [], False
        self.root.report_callback_exception = lambda *e: self.errors.append(e)
        self.tmp = tmp.name
        its = self.listed()
        faint = lambda top: top.attributes("-alpha", 0.02)          # there, but barely seen
        for p in (mock.patch.object(reader, "style_window", faint), mock.patch.object(translation_window, "style_window", faint),
                  mock.patch.object(reader, "bring_forward", lambda *a, **k: None),
                  mock.patch.object(translation_window, "bring_forward", lambda *a, **k: None),
                  mock.patch.object(translations, "_shared", translations.Translations(its)),
                  mock.patch.object(translation_tei, "fetch", self.fetch)):
            p.start()
            self.addCleanup(p.stop)
        self.app = test_places_window.App(self.root, tmp.name, TEXTS)

    def listed(self) -> str:
        """A file with the list of translations."""
        its = os.path.join(self.tmp, "list.json")
        with open(its, "w", encoding="utf-8") as f:
            json.dump({"texts": LIST}, f)
        return its

    def tearDown(self):
        self.root.update()
        self.app.close()
        for job in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.after_cancel(job)
        self.root.destroy()
        self.assertEqual(self.errors, [])

    def fetch(self, url):
        self.asked.append(url)
        if self.offline:
            raise urllib.error.URLError("no network")
        return FILES[url.split(".")[-2]]

    def wait(self, until):
        end = time.time() + 10
        while not until() and time.time() < end:
            self.root.update()
            time.sleep(0.01)
        self.assertTrue(until())

    def open(self, urn):
        r = self.app.open_reader(urn)
        self.root.update()
        r.open_translation()
        w = self.app.translation_window
        self.wait(lambda: w.lined is not None or w.again_btn.winfo_manager())
        self.root.update()
        return r, w

    def lit(self, w) -> str:
        at = w.text.tag_ranges("lit")
        return w.text.get(*at[:2]).strip() if at else ""

    def go(self, r, cite):
        r.line_box.go(r.line_box.numbering.cites.index(cite))
        self.root.update()

    def test_the_button_is_there_for_texts_that_have_one(self):
        self.assertIsNotNone(self.app.open_reader(CAESAR).tr_btn)
        self.assertIsNone(self.app.open_reader(PLATO).tr_btn)

    def test_it_lights_up_the_word_you_click(self):
        r, w = self.open(CAESAR)
        self.assertEqual(self.lit(w), "1.1.1 Chapter 1 of Gaul.")
        self.assertIn("1.1.1, is where this passage starts", w.place_lbl.cget("text"))
        numbering = r.line_box.numbering
        k = r.find(numbering.places[numbering.cites.index("1.2.3")].passage, 0)
        r.select(k)
        self.root.update()
        self.assertEqual(self.lit(w), "1.2.1 Chapter 2 of Gaul.")
        self.assertEqual(w.place_lbl.cget("text"),
                         "1.2.3 is somewhere in this passage. It translates 1.2.1–3, and isn't divided more finely.")

    def test_it_follows_the_page_and_the_line_box(self):
        r, w = self.open(ILIAD)
        r.turn(1)
        self.root.update()
        top = r.line_box.numbering.cites[r.line_box.here()]
        self.assertIn(top, w.place_lbl.cget("text"))
        self.go(r, "2.30")
        self.assertEqual(self.lit(w), "2.21\tSing 2 21\n\t\tgoddess")
        self.assertIn("2.30 is somewhere in this passage. It translates 2.21–40", w.place_lbl.cget("text"))

    def test_a_chapter_it_doesnt_mark(self):
        r, w = self.open(CAESAR)
        self.go(r, "1.4.2")                         # (chapter 3's passage runs on to 5's mark, and says so)
        self.assertIn("1.3.1–1.4.3", w.place_lbl.cget("text"))

    def test_the_numbers_dont_move_the_light(self):
        """The numbers put in stand before the letters: what's lit up starts and ends where it should."""
        r, w = self.open(ILIAD)
        for (b, at), k in zip(w.lined.starts, w.lined.places):
            i = w._index((b, at))
            self.assertEqual(w.text.get(i, f"{i} lineend"), w.lined.translation.blocks[b].text[at:])
            j = w._index((b, at), True)
            self.assertTrue(w.text.get(j, f"{j} lineend").strip().startswith(w.lined.numbering.cites[k]))

    def test_downloaded_once(self):
        r, w = self.open(CAESAR)
        w.close()
        self.assertIsNone(self.app.translation_window)
        r.open_translation()
        self.wait(lambda: self.app.translation_window.lined is not None)
        self.assertEqual(len(self.asked), 1)

    def test_no_network(self):
        self.offline = True
        r, w = self.open(CAESAR)
        self.assertEqual(w.message.cget("text"), "Couldn't get the translation: no network")
        self.offline = False
        w.again_btn.command()
        self.wait(lambda: w.lined is not None)
        self.assertEqual((self.lit(w), w.message.winfo_manager(), w.again_btn.winfo_manager()),
                         ("1.1.1 Chapter 1 of Gaul.", "", ""))

    def test_choosing_another_translation_is_remembered(self):
        r, w = self.open(ILIAD)
        self.assertEqual(w.pick.cget("values"), ("Murray, 1924", "Translator not named"))
        w.pick.current(1)
        w._pick()
        self.wait(lambda: w.lined is not None)
        self.assertIn("no numbers to find your place by", w.place_lbl.cget("text"))
        self.assertIn("someone its file doesn’t name", w.credit.cget("text"))
        w.close()
        r.open_translation()
        self.assertEqual(self.app.translation_window.entry.file, "tlg0012.tlg001.plain")

    def test_who_and_where_its_from(self):
        r, w = self.open(CAESAR)
        self.assertEqual(w.credit.cget("text"), "Translated by W. A. McDevitte (Harper, 1869). From the Perseus Digital Library, "
                                                "under the Creative Commons licence Attribution-ShareAlike 4.0.")
        self.assertEqual(w._licence(), "https://creativecommons.org/licenses/by-sa/4.0/")

    def test_the_world_english_bible_isnt_a_person(self):
        LIST[PLATO] = [["greekLit", "tlg0059.tlg011.plain", "World English Bible, from the Hebrew", "2000"]]
        self.addCleanup(LIST.pop, PLATO)
        with mock.patch.object(translations, "_shared", translations.Translations(self.listed())):
            r, w = self.open(PLATO)
        said = w.credit.cget("text")
        self.assertTrue(said.startswith("The World English Bible (2000). From the Perseus Digital Library"), said)
        self.assertIn("made from the Hebrew", said)

    def test_the_title_has_room_in_a_narrow_window(self):
        r, _ = self.open(CAESAR)
        r.top.geometry("x".join(map(str, r.top.minsize())))
        self.wait(lambda: r.head.winfo_width() <= r.top.minsize()[0])
        self.root.update()
        self.assertGreaterEqual(r.title_lbl.winfo_width(), min(r.title_lbl.winfo_reqwidth(), int(100 * r.s)))
        self.assertIn(r.tr_btn.cget("text"), ("Translation", "Transl."))
        self.assertTrue(r.tr_btn.winfo_ismapped())

    def test_another_text_opens_in_the_same_window(self):
        r, w = self.open(CAESAR)
        r2, w2 = self.open(ILIAD)
        self.assertIs(w, w2)
        self.assertEqual((w.urn, self.lit(w)), (ILIAD, "1.1\tSing 1 1\n\t\tgoddess"))
        r.turn(1)                                   # the first text's reader has nothing to do with it now
        self.assertEqual(self.lit(w), "1.1\tSing 1 1\n\t\tgoddess")
        r.close()
        self.assertTrue(w.top.winfo_exists())
        r2.close()
        self.assertIsNone(self.app.translation_window)

    def test_closing_while_it_downloads(self):
        go = threading.Event()
        slow = self.fetch
        with mock.patch.object(translation_tei, "fetch", lambda url: go.wait(5) and slow(url)):
            r = self.app.open_reader(CAESAR)
            r.open_translation()
            self.root.update()
            self.assertEqual(self.app.translation_window.message.cget("text"), "Downloading the translation…")
            r.close()
            go.set()
            for t in threading.enumerate():
                if t.name == "translation":
                    t.join(5)
        self.root.update()

    def test_the_text_imported_again(self):
        r, w = self.open(CAESAR)
        w.new_text()
        self.assertIsNone(w.lined)
        self.wait(lambda: w.lined is not None)
        self.assertEqual(self.lit(w), "1.1.1 Chapter 1 of Gaul.")

    def test_text_size(self):
        r, w = self.open(CAESAR)
        w.zoom(1)
        self.assertEqual(self.app.store.setting("translation_font"), "14")
        for _ in range(30):
            w.zoom(1)
        self.assertEqual(w.size, 28)


if __name__ == "__main__":
    unittest.main()
