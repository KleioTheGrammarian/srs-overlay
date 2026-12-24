"""The Library page's Recommended tab, and the import window as it's opened from there, with a scratch library and a
made-up list of the catalog's texts.

Run with:  python -m unittest tests.test_recommended_tab -v

Small windows open while it runs, nearly see-through."""
import os
import tempfile
import time
import tkinter as tk
import traceback
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.texts import profiles, recommend
from scriptorium.texts.profiles import Listed
from scriptorium.texts.reading_sets import MySets, ReadingSet, SetText
from scriptorium.ui import import_dialog, library_recommended
from scriptorium.ui.library_recommended import RecommendedTab, how_much, what_else
from tests.test_places_window import App
from tests.test_recommend import FORMS, of

G, L = "urn:cts:greekLit:tlg0%d.tlg001", "urn:cts:latinLit:phi0%d.phi001"
MINE, LONG = G % 101, G % 102
EASY, NEAR, HARD, LATIN = G % 110, G % 111, G % 112, L % 120
TRIAL = ReadingSet("trial", "grc", "The trial", "About a trial.", (
    SetText(EASY, "", "First."), SetText(MINE, "", "Then this."), SetText(LONG, "2", "And its second book.")))


def text_of(w) -> str:
    """What a part of the window says."""
    own = [str(w.cget("text"))] if isinstance(w, tk.Label) else []
    return "\n".join(own + [text_of(c) for c in w.winfo_children()])


class RecommendedTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("1000x700")
        self.addCleanup(self.root.destroy)
        self.addCleanup(lambda: [self.root.after_cancel(j) for j in self.root.tk.splitlist(self.root.tk.call("after", "info"))])
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append("".join(traceback.format_exception(*e)))
        self.addCleanup(lambda: self.assertFalse(self.errors, "\n".join(self.errors)))
        long_ = [(f"{book}.{line}", "l", of(FORMS[(book - 1) * 45:book * 45] * 2)) for book in (1, 2) for line in range(1, 80)]
        self.app = a = App(self.root, tmp.name, {
            MINE: ("Plato", "Mine", [("1", "p", of(FORMS[:42] * 10))]), LONG: ("Homer", "Long", long_)})
        self.addCleanup(a.close)
        a.vocab.kind = lambda *x, **k: "word"           # (there's no dictionary to say so)

        def words(*its):
            return {f"L:{f}": n for f, n in its}
        folder = os.path.join(tmp.name, "profiles")
        os.mkdir(folder)
        profiles.write(os.path.join(folder, "greek.db"), [
            (Listed(EASY, "Lysias", "Easy", "", "", "greekLit", 1234, 400, None), words(*((f, 10) for f in FORMS[:40]))),
            (Listed(NEAR, "Lysias", "Near", "", "", "greekLit", 12345, 500, None), words(*((f, 10) for f in FORMS[:50]))),
            (Listed(HARD, "Pindar", "Hard", "", "", "greekLit", 2000, 1000, None), words(*((f + x, 5) for f in FORMS for x in "αε")))])
        profiles.write(os.path.join(folder, "latin.db"), [
            (Listed(LATIN, "Caesar", "Latin", "", "", "latinLit", 900, 300, None), {"L:et": 280, "L:gallia": 20})])
        self.know(40)
        self.did = []
        self.page = NS(app=a, s=1.0, mgr=NS(app=a, s=1.0, top=self.root), preread=lambda *x: self.did.append(("learn", *x)),
                       open_import=lambda **k: self.did.append(("get", k["urns"], k["at_once"])))
        for p in (mock.patch.object(profiles, "FOLDER", folder), mock.patch.object(library_recommended, "START", 30),
                  mock.patch.object(library_recommended.reading_sets, "sets_in", lambda lang: [TRIAL] if lang == "grc" else []),
                  mock.patch.object(library_recommended, "shared", lambda: NS(texts=lambda: {EASY}))):
            p.start()
            self.addCleanup(p.stop)
        self.tab = RecommendedTab(self.page, self.root)
        self.tab.frame.pack(fill="both", expand=True)

    def know(self, n):
        self.app.vocab.refresh()
        self.app.vocab.levels = {"L:et": 4} | {f"L:{f}": 3 for f in FORMS[:n]}
        self.app.vocab.refresh = lambda force=False: None
        self.app.store.version += 1

    def look(self):
        """Have it look, and wait until it's done."""
        self.tab.refresh()
        end = time.time() + 10
        while self.tab._looking and time.time() < end:
            self.root.update()
            time.sleep(0.01)
        self.root.update()

    def said(self, urn: str) -> str:
        return text_of(self.tab.rows[urn])

    def urns(self, key: str) -> list[str]:
        return [t.urn for t in getattr(self.tab.lists, key)]

    # ------------------------------------------------------------
    def test_how_much_is_said(self):
        def text(pct, mine=True, **more):
            its = recommend.Known(1000, pct * 10, (5,) * (200 - 2 * pct))
            return recommend.Text(EASY, "", "", "", 4321, its, None, mine, **more)
        self.assertEqual(how_much(text(88)), "You know 88% of it. 4 more words make it 90%.")
        self.assertEqual(how_much(text(88, False)), "You know about 88% of it. About 4 more words make it 90%.")
        self.assertEqual(how_much(text(100)), "You know 100% of it.")
        self.assertEqual(what_else(text(88, translated=True, begun=0.25)),
                         "4,321 words · English translation · you've finished 25% of it")
        self.assertEqual(what_else(text(88, False, liked=True)), "about 4,300 words · by an author you've read")

    def test_what_it_recommends(self):
        self.tab.refresh()
        self.assertIn("Looking at the texts", self.tab.note.cget("text"))
        self.look()
        self.assertEqual((self.urns("now"), self.urns("few")), ([EASY, MINE], [LONG, NEAR]))
        self.assertIn("Homer, Long 1", self.said(LONG), "the book you know most of")
        self.assertIn("You know about 80% of it. About 6 more words make it 90%.", self.said(NEAR))
        self.assertIn("You know 95% of it", self.said(MINE))
        self.assertIn("By the 40 Greek words you know.", self.tab.note.cget("text"))
        self.assertEqual(self.urns("nearest"), [HARD], "as there are so few others")

    def test_sets_of_your_own(self):
        """They come first, with their texts' names, and can be changed or removed."""
        mine = MySets(self.app.store).save(ReadingSet("", "grc", "Term one", "", (
            SetText(MINE, "", "Read this."), SetText(LONG, "2", ""), SetText(NEAR, "", ""))))
        self.look()
        self.assertEqual(list(self.tab.set_rows), [mine.id, TRIAL.id])
        row = self.tab.set_rows[mine.id]
        for text in ("Term one", "Plato, Mine: Read this.", "Homer, Long 2", "Lysias, Near", "Change…", "Remove", "Add the other one"):
            self.assertIn(text, text_of(row))
        self.assertNotIn("Change…", text_of(self.tab.set_rows[TRIAL.id]))
        with mock.patch.object(library_recommended, "ReadingSetDialog") as dialog:
            self.tab.make_set(mine)
        self.assertEqual(dialog.call_args.args[2:], ("grc", self.tab.refresh, mine))
        with mock.patch.object(library_recommended.messagebox, "askyesno", return_value=True):
            self.tab.remove_set(mine)
        self.look()
        self.assertEqual(list(self.tab.set_rows), [TRIAL.id])

    def test_with_hardly_any_words(self):
        """The commonest words come first: with none, a few pages of geometry would be the nearest there is."""
        self.know(20)
        self.look()
        self.assertEqual((list(self.tab.rows), list(self.tab.set_rows)), ([], [TRIAL.id]))
        self.assertIn("once you know 30 Greek words. You know 20 so far.", self.tab.note.cget("text"))
        self.know(40)
        self.look()
        self.assertIn(EASY, self.tab.rows)

    def test_its_buttons(self):
        self.look()
        with mock.patch.object(self.app, "open_reader") as opened:
            for b in self.tab.rows[LONG].buttons[:2]:
                b.command()
        self.assertEqual(self.did, [("learn", LONG, "1")])
        opened.assert_called_once_with(LONG)
        self.tab.rows[NEAR].buttons[0].command()
        self.assertEqual(self.did[1:], [("get", [NEAR], True)])

    def test_a_book_opens_where_it_begins(self):
        reader = mock.Mock()
        with mock.patch.object(self.app, "open_reader", return_value=reader):
            self.tab.read(LONG, "2")
            self.tab.read(MINE)
        reader.go_to.assert_called_once_with(79, 0)

    def test_what_youve_finished_goes(self):
        self.look()
        work = {**self.app.library.work(MINE), "urn": MINE}
        self.app.finished.mark(work, self.app.library.passages(MINE), 0, 0)
        self.look()
        self.assertEqual(self.urns("now"), [EASY])

    def test_hiding_one(self):
        self.look()
        self.tab.rows[EASY].buttons[-1].command()
        self.root.update()
        self.assertEqual(self.urns("now"), [MINE])
        self.assertIn(self.tab.back_btn, self.tab.bar.shown)
        self.tab.bring_back()
        self.assertEqual((self.urns("now"), self.tab.hidden()), ([EASY, MINE], []))
        self.assertNotIn(self.tab.back_btn, self.tab.bar.shown)

    def test_only_what_you_have(self):
        self.tab.toggle_have()
        self.look()
        self.assertEqual(sorted(self.tab.rows), [MINE, LONG])
        self.assertEqual(self.app.store.setting("recommend_have"), "1")

    def test_new_cards(self):
        self.look()
        self.know(50)
        self.look()
        self.assertIn(NEAR, self.urns("now"))

    @mock.patch.object(library_recommended, "START", 1)
    def test_the_other_language(self):
        self.look()
        self.tab.choose_lang("la")
        self.look()
        self.assertEqual((self.urns("now"), list(self.tab.set_rows)), ([LATIN], []))
        self.assertEqual(self.app.store.setting("recommend_lang"), "la")

    def test_a_reading_set(self):
        self.look()
        row = self.tab.set_rows["trial"]
        self.assertIn("Add the other one", text_of(row))
        row.buttons[0].command()
        self.root.update()
        self.assertEqual(self.did, [("get", [EASY], True)])
        lib = self.app.library
        cid = lib.find_category("The trial")
        self.assertEqual(lib.category_of(), {EASY: cid, MINE: cid, LONG: cid})

    def test_a_set_before_theres_a_library(self):
        lib = self.app.library
        db, lib.db = lib.db, None
        with mock.patch.object(lib, "works", lambda: []):
            self.tab.add_set(TRIAL)
        self.assertEqual(self.did, [("get", [EASY, MINE, LONG], True)])
        lib.db = db                                     # it's been imported
        self.look()
        self.assertIsNotNone(lib.find_category("The trial"))

    # ------------------------------------------------------------ the import window
    def window(self, urns, ok=True):
        a, self.ran = self.app, []
        a.import_job, a.model_ok, a.setup = None, {"grc": ok, "la": ok}, None

        class Job:
            def __init__(job, app, args, line, done):
                with open(args[args.index("--works-file") + 1], encoding="utf-8") as f:
                    self.ran.append(f.read().split())
                self.done = done
        for p in (mock.patch.object(import_dialog, "check_models", lambda app, then: then(ok)),
                  mock.patch.object(import_dialog, "model_ok", lambda app, lang: a.model_ok[lang]),
                  mock.patch.object(a.lexicon, "available_for", lambda lang: True, create=True),
                  mock.patch.object(import_dialog, "ImportJob", Job)):
            p.start()
            self.addCleanup(p.stop)
        d = import_dialog.ImportDialog(a, self.root, on_done=lambda: self.did.append("done"), urns=urns, at_once=True)
        self.root.update()
        self.addCleanup(lambda: self.ran and self.done(1))              # (it tidies up after itself)
        return d

    def test_it_begins_at_once(self):
        d = self.window([EASY, NEAR])
        self.assertEqual((self.ran, d.heading.cget("text")), ([[EASY, NEAR]], "Import 2 texts"))
        self.assertEqual([c["title"] for c in d.catalog], ["Easy", "Near"], "named, without a catalog")
        d.have = {EASY, NEAR}
        with mock.patch.object(d, "_load"):
            self.done(0)
        self.assertEqual((d.top.winfo_exists(), self.did), (0, ["done"]))

    def test_it_stays_if_something_went_wrong(self):
        d = self.window([EASY])
        self.done(1)
        self.assertEqual((d.top.winfo_exists(), d.picked), (1, {EASY}))
        d.close()

    def test_it_waits_if_something_is_missing(self):
        """Without OdyCy, Greek is read much worse: that's for you to say."""
        d = self.window([EASY], ok=False)
        self.assertEqual((self.ran, d.picked), ([], {EASY}))
        self.assertTrue(d.model_btn.winfo_ismapped())
        d.start()
        self.app.model_ok["grc"] = True
        d._engine(True)                                 # it's been installed since
        self.assertEqual(self.ran, [[EASY]], "once")
        d.close()

    def test_a_window_thats_open_already(self):
        d = self.window([EASY], ok=False)
        import_dialog.ImportDialog(self.app, self.root, urns=[LATIN], at_once=True)
        self.assertEqual((d.picked, self.ran), ({LATIN, EASY}, []))
        d.close()


if __name__ == "__main__":
    unittest.main()
