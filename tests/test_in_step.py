"""Two computers in step while the app is running (ui/in_step.py), and what Settings shows of it (ui/two_computers.py):
two made-up apps on one screen, with a folder both can see.

Run with:  python -m unittest tests.test_in_step -v
"""
import os
import queue
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import tkinter as tk
import unittest
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.core import look, sync
from scriptorium.notebook.in_step import Done
from scriptorium.ui import in_step, two_computers
from scriptorium.ui.in_step import Keeper
from scriptorium.ui.theme import FlatButton, apply_ttk_style
from scriptorium.ui.two_computers import ChangedTwice, JoinWindow, TwoComputers
from tests.computers import ILIAD, MEDEA, TEXTS, Desk


class App:
    """What the keeper and Settings use of the app, on a computer of its own."""

    def __init__(self, root, folder: str, name: str, texts=TEXTS):
        self.root, self.scale = root, 1.0
        desk = self.desk = Desk(folder, name, texts)
        self.dir = desk.dir
        self.backups_dir = os.path.join(self.dir, "backups")
        self.events: queue.Queue = queue.Queue()
        self.readers, self.manager, self.import_job, self.setup = {}, None, None, None
        self.quitting = self.typing = False
        self.overlay = NS(visible=False)
        self.balloons, self.logged, self.told = [], [], []
        self.shell = NS(balloon=lambda title, text: self.balloons.append(title))
        self.started()

    def started(self):
        """The app has started, or started again."""
        desk = self.desk
        self.store, self.library, self.quotes, self.cutouts, self.notes = (desk.store, desk.library, desk.quotes, desk.cutouts,
                                                                           desk.notes)
        self.keeper = Keeper(self)
        self.keeper.step.computer = desk.name

    def _log_exception(self, exc, val, tb):
        self.logged.append(val)

    def changed(self, refresh_manager=True):
        self.told.append("cards")

    def quotes_changed(self):
        self.told.append("quotes")

    def notes_changed(self):
        self.told.append("notes")

    def reading_changed(self, by=None):
        self.told.append("reading")

    def cutouts_changed(self):
        self.told.append("cutouts")

    def fronts(self) -> set[str]:
        return {r[0] for r in self.store.db.execute("SELECT front FROM cards")}


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.shared = os.path.join(tmp.name, "shared")
        os.mkdir(self.shared)
        try:
            self.root = tk.Tk()
        except tk.TclError as e:
            self.skipTest(f"no window here: {e}")
        self.addCleanup(self.root.destroy)
        self.root.attributes("-alpha", 0.02)
        apply_ttk_style(self.root, 1.0)
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append(e)
        for p in (mock.patch.object(two_computers, "style_window", lambda top: top.attributes("-alpha", 0.02)),
                  mock.patch.object(two_computers, "bring_forward", lambda *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)
        self.a, self.b = App(self.root, tmp.name, "Desk"), App(self.root, tmp.name, "Laptop")
        for app in (self.a, self.b):
            self.addCleanup(app.desk.stop)

    def tearDown(self):
        self.root.update()
        self.assertEqual(self.errors, [])

    def settle(self, *apps):
        """Do what the apps' queues say till no round is under way."""
        for app in apps or (self.a, self.b):
            end = time.time() + 30
            while app.keeper.doing or not app.events.empty() or any(t.name == "in step, looking" for t in threading.enumerate()):
                self.assertLess(time.time(), end, "it never ends")
                try:
                    kind, what = app.events.get(timeout=0.05)
                except queue.Empty:
                    continue
                self.assertEqual(kind, "in step")
                what()

    def on(self, *apps, **how):
        """Turn it on, one after the other."""
        for app in apps or (self.a, self.b):
            app.keeper.step.turn_on(self.shared, **how)
            app.keeper.now()
            self.settle(app)

    def said(self, w: tk.Misc) -> list[str]:
        """Everything a part of a window says."""
        out = [str(w.cget("text"))] if isinstance(w, tk.Label) else []
        return out + [t for child in w.winfo_children() for t in self.said(child)]

    def press(self, w: tk.Misc, label: str):
        """Press the button that says this."""
        those = [b for b in self.buttons(w) if b.cget("text") == label]
        self.assertEqual(len(those), 1, [b.cget("text") for b in self.buttons(w)])
        those[0].command()

    def buttons(self, w: tk.Misc) -> list[FlatButton]:
        out = [w] if isinstance(w, FlatButton) else []
        return out + [b for child in w.winfo_children() for b in self.buttons(child)]


class KeeperTest(Case):
    def test_nothing_unless_it_s_turned_on(self):
        self.a.store.add("λόγος", "word", "Greek")
        self.a.keeper.tick()
        self.a.keeper.now()
        self.a.keeper.last()
        self.assertFalse(self.a.keeper.doing)
        self.assertEqual(os.listdir(self.shared), [])

    def test_what_s_done_on_one_comes_to_the_other(self):
        self.a.store.add("λόγος", "word", "Greek")
        self.b.store.add("amor", "love", "Latin")
        self.on()
        self.assertEqual(self.b.fronts(), {"λόγος", "amor"})
        self.a.keeper.tick()                                    # the other wrote something: at once
        self.settle()
        self.assertEqual(self.a.fronts(), {"λόγος", "amor"})
        self.assertIn("cards", self.a.told)
        self.assertEqual((self.a.logged, self.b.logged), ([], []))

    def test_what_you_do_goes_there_every_few_minutes(self):
        self.on(self.a)
        wrote = lambda: sync.computers(self.a.keeper.step.folder)[0].serial     # noqa: E731
        self.a.store.add("λόγος", "word", "Greek")
        before = wrote()
        self.a.keeper.tick()                                    # just done: not yet
        self.settle()
        self.assertEqual(wrote(), before)
        self.a.keeper._not_before = 0.0
        self.a.keeper.tick()
        self.settle()
        self.assertGreater(wrote(), before)
        before = wrote()
        self.a.keeper._not_before = 0.0
        self.a.keeper.tick()                                    # nothing's been done since
        self.settle()
        self.assertEqual(wrote(), before)

    def test_not_while_something_is_going_on(self):
        self.a.store.add("λόγος", "word", "Greek")
        self.on()
        self.b.store.add("amor", "love", "Latin")
        self.b.keeper.now()
        self.settle()
        grabbed = tk.Toplevel(self.root)
        grabbed.attributes("-alpha", 0.02)
        grabbed.update()
        for busy, free in ((lambda: setattr(self.a.overlay, "visible", True), lambda: setattr(self.a.overlay, "visible", False)),
                           (lambda: setattr(self.a, "typing", True), lambda: setattr(self.a, "typing", False)),
                           (lambda: setattr(self.a, "import_job", 1), lambda: setattr(self.a, "import_job", None)),
                           (lambda: setattr(self.a, "setup", 1), lambda: setattr(self.a, "setup", None)),
                           (grabbed.grab_set, grabbed.destroy)):
            busy()
            self.a.keeper.tick()
            self.assertFalse(self.a.keeper.doing)
            free()
        self.a.keeper.tick()
        self.a.overlay.visible = True                           # a pop-up comes while it's working it out
        self.settle()
        self.assertEqual(self.a.fronts(), {"λόγος"})
        self.a.overlay.visible = False
        self.a.keeper.tick()
        self.settle()
        self.assertEqual(self.a.fronts(), {"λόγος", "amor"})

    def test_asked_for_while_a_card_is_up(self):
        """It says so, and is done when the card's been answered, without asking again."""
        self.a.store.add("λόγος", "word", "Greek")
        self.on(self.a)
        wrote = lambda: sync.computers(self.a.keeper.step.folder)[0].serial     # noqa: E731
        section = two_computers.TwoComputers(self.root, self.a, 1.0, lambda urns: None)
        for when in ("before", "meanwhile"):
            before = wrote()
            self.a.store.add(f"νόμος {when}", "law", "Greek")
            self.a.overlay.visible = when == "before"
            self.a.keeper.now()
            self.a.overlay.visible = True
            self.settle()
            self.assertEqual(wrote(), before)
            self.assertIn("as soon as", section.said.cget("text"))
            self.a.overlay.visible = False
            end = time.time() + 20
            while wrote() == before and time.time() < end:
                self.root.update()
                self.settle()
            self.assertGreater(wrote(), before, when)
            self.assertNotIn("as soon as", section.said.cget("text"))
        self.a.overlay.visible = True
        self.a.keeper.now()
        self.a.keeper.step.turn_off()                           # you've changed your mind
        self.a.overlay.visible = False
        self.a.keeper.try_again()
        self.assertFalse(self.a.keeper.doing or self.a.keeper.busy)
        section.destroy()

    def test_something_done_while_it_s_working(self):
        self.a.store.add("λόγος", "word", "Greek")
        self.on()
        self.b.store.add("amor", "love", "Latin")
        self.b.keeper.now()
        self.settle()
        self.a.keeper.tick()
        self.a.store.add("νόμος", "law", "Greek")               # before its answer is heard
        self.settle()
        self.assertEqual(self.a.fronts(), {"λόγος", "amor", "νόμος"})
        self.b.keeper.tick()
        self.settle()
        self.assertEqual(self.b.fronts(), {"λόγος", "amor", "νόμος"})

    def test_what_changed_is_shown(self):
        self.on()
        self.a.desk.finished.mark(self.a.library.work(ILIAD), self.a.library.passages(ILIAD), 0, 4)
        self.a.store.set_setting("languages", "la")
        self.a.store.set_setting(look.setting("case_colors"), '{"Gen": "#112233"}')
        self.a.keeper.now()
        self.settle()
        shown = []
        self.b.manager = NS(settings_changed=lambda **how: shown.append(how))
        reader = NS(top=NS(winfo_exists=lambda: True), colors_changed=lambda: shown.append("reader"))
        self.b.readers[ILIAD] = reader
        self.b.keeper.tick()
        self.settle()
        self.assertEqual(shown, [{"languages": True, "colors": True}, "reader"])
        self.assertEqual(self.b.store.languages(), ["la"])
        self.assertIn("reading", self.b.told)
        self.assertNotIn("quotes", self.b.told)

    def test_a_text_of_yours_removed_there(self):
        self.on()
        own = self.a.desk.own.save("grc", "Me", "Mine", "ὁ λόγος", False)
        self.a.keeper.now()
        self.settle()
        self.b.keeper.tick()
        self.settle()
        self.assertEqual([t.title for t in self.b.desk.own.all()], ["Mine"])
        self.assertEqual(self.b.keeper.texts_there(), [own.urn] if own.urn in self.b.keeper.others[0].texts else [])
        self.b.desk.import_text(own.urn)
        self.b.library.reload()
        closed = []
        self.b.readers[own.urn] = NS(top=NS(winfo_exists=lambda: True, destroy=lambda: closed.append(1)))
        self.a.desk.own.remove(own.urn)
        self.a.keeper.now()
        self.settle()
        self.b.keeper.tick()
        self.settle()
        self.assertEqual((closed, self.b.desk.own.all(), self.b.library.work(own.urn)), ([1], [], None))

    def test_a_backup_put_back(self):
        self.on()
        old = shutil.copy(self.a.store.path, os.path.join(self.shared, "backup.db"))
        self.a.store.add("λόγος", "word", "Greek")
        self.a.keeper.now()
        self.settle()
        self.a.desk.stop()
        os.replace(old, self.a.store.path)
        self.a.desk.start()
        self.a.started()
        self.a.keeper.tick()
        self.settle()
        self.assertEqual((self.a.keeper.said, len(self.a.balloons)), ("older", 1))
        self.a.keeper.tick()                                    # it waits for you
        self.assertFalse(self.a.keeper.doing)
        self.a.keeper.last()
        self.assertEqual(self.a.fronts(), set())
        self.a.keeper.now(back="theirs")
        self.settle()
        self.assertEqual((self.a.keeper.said, self.a.fronts(), self.a.logged), ("", {"λόγος"}, []))

    def test_the_folder_is_away(self):
        self.a.store.add("λόγος", "word", "Greek")
        self.on()
        away = self.shared + " away"
        os.rename(self.shared, away)
        self.a.store.add("νόμος", "law", "Greek")
        self.a.keeper.now()
        self.settle()
        self.assertTrue(self.a.keeper.away)
        self.assertEqual((self.a.keeper.said, self.a.logged), ("", []))
        os.rename(away, self.shared)
        self.a.keeper.now()
        self.b.keeper.tick()
        self.settle()
        self.b.keeper.tick()
        self.settle()
        self.assertFalse(self.a.keeper.away)
        self.assertEqual(self.b.fronts(), {"λόγος", "νόμος"})

    def test_it_can_t_write_there(self):
        self.on()
        self.a.store.add("λόγος", "word", "Greek")
        with mock.patch.object(sync, "put_whole", side_effect=OSError("the disk is full")):
            self.a.keeper.now()
            self.settle()
        self.assertEqual((self.a.keeper.said, [str(e) for e in self.a.logged]), ("folder", ["the disk is full"]))
        self.a.keeper.tick()                                    # (the other's are still looked at, but ours not for an hour)
        self.settle()
        self.a.keeper._not_before = 0.0
        self.a.keeper.now()
        self.settle()
        self.b.keeper.tick()
        self.settle()
        self.assertEqual((self.a.keeper.said, self.b.fronts()), ("", {"λόγος"}))

    def test_the_last_round_as_the_app_closes(self):
        self.on()
        self.a.store.add("λόγος", "word", "Greek")
        self.a.quitting = True
        with mock.patch("gc.disable"):
            self.a.keeper.last()
        self.b.keeper.tick()
        self.settle(self.b)
        self.assertEqual((self.b.fronts(), self.a.logged), ({"λόγος"}, []))

    def test_your_notes_and_graphs(self):
        """They go with the cards, every few minutes, and as the app closes."""
        def write(app, path: str, text: str):
            app.keeper.papers.book.write(path, text.encode())

        def there(app) -> dict[str, str]:
            book = app.keeper.papers.book
            return {e.path: book.read(e.path).text for e in book.walk() if not e.folder}
        for app in (self.a, self.b):
            os.makedirs(app.keeper.papers.book.folder)
        write(self.a, "x.md", "one")
        self.on()
        self.assertEqual(there(self.b), {"x.md": "one"})
        write(self.b, "x.md", "two")
        self.b.keeper.tick()                                    # (it was looked at just now)
        self.settle()
        self.a.keeper.tick()
        self.settle()
        self.assertEqual(there(self.a), {"x.md": "one"})
        self.b.keeper._papers_due = 0.0
        came = []
        self.a.manager = NS(pages={"notes": NS(came=came.append)}, settings_changed=lambda **k: None)
        self.b.keeper.tick()
        self.settle()
        self.a.keeper.tick()                                    # (and what comes from there is taken in at once)
        self.settle()
        self.assertEqual((there(self.a), came), ({"x.md": "two"}, [[]]))
        write(self.a, "x.md", "at the desk")
        write(self.b, "x.md", "on the laptop")
        self.a.keeper.now()                                     # what you ask for is done at once
        self.settle()
        self.b.keeper.now()
        self.settle()
        self.assertEqual(sorted(there(self.b).values()), ["at the desk", "on the laptop"])
        self.assertEqual(len(self.b.keeper.twice), 1)
        write(self.a, "y.md", "as it closes")
        with mock.patch("gc.disable"):
            self.a.keeper.last()
        self.b.keeper.tick()
        self.settle()
        self.assertEqual(there(self.b)["y.md"], "as it closes")
        self.assertEqual((self.a.logged, self.b.logged, self.a.keeper.said, self.b.keeper.said), ([], [], "", ""))

    def test_notes_that_can_t_be_written(self):
        self.on()
        os.makedirs(self.a.keeper.papers.book.folder)
        self.a.keeper.papers.book.write("x.md", b"one")
        with mock.patch.object(self.a.keeper.papers, "round", side_effect=OSError("the disk is full")):
            self.a.keeper.now()
            self.settle()
        self.assertEqual((self.a.keeper.said, len(self.a.logged), self.a.keeper.doing), ("folder", 1, False))
        self.a.keeper.now()
        self.settle()
        self.b.keeper.tick()
        self.settle()
        self.assertEqual((self.a.keeper.said, self.b.keeper.papers.book.read("x.md").text), ("", "one"))

    def test_closing_doesn_t_wait_for_ever(self):
        self.on()
        self.a.store.add("λόγος", "word", "Greek")
        go_on = mock.Mock(side_effect=lambda *a, **k: time.sleep(1))
        with mock.patch.object(self.a.keeper.step, "prepare", go_on), mock.patch.object(in_step, "AT_THE_END", 0.1), \
                mock.patch("gc.disable"):
            began = time.time()
            self.a.keeper.last()
            self.assertLess(time.time() - began, 0.9)
            self.a.keeper._thread.join()


class SettingsTest(Case):
    def part(self, app) -> TwoComputers:
        got = TwoComputers(self.root, app, 1.0, self.asked_for.append)
        got.pack()
        got.show()
        return got

    def setUp(self):
        super().setUp()
        self.asked_for = []

    def test_off(self):
        part = self.part(self.a)
        self.assertEqual([b.cget("text") for b in self.buttons(part)], ["Choose the folder…"])
        self.assertIn("two computers", part.said.cget("text"))

    def test_the_first_computer(self):
        part = self.part(self.a)
        with mock.patch.object(two_computers.filedialog, "askdirectory", return_value=self.shared):
            self.press(part, "Choose the folder…")
        window = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        self.settle()
        self.assertTrue(any("No other computer" in t for t in self.said(window)))
        self.assertEqual(os.listdir(self.shared), [])                               # nothing's done yet
        self.assertFalse(self.a.keeper.step.on)
        self.press(window, "Start")
        self.settle()
        self.assertTrue(self.a.keeper.step.on)
        self.assertIn("No other computer has used the folder yet", part.said.cget("text"))
        self.assertIn("Stop", [b.cget("text") for b in self.buttons(part)])

    def test_the_second_shows_what_would_be_put_together(self):
        self.a.store.add("λόγος", "word", "Greek")
        self.a.store.add("νόμος", "law", "Greek")
        self.b.store.add("amor", "love", "Latin")
        self.on(self.a)
        window = JoinWindow(self.b, self.root, self.shared, lambda: None)
        self.settle()
        said = self.said(window.top)
        at = said.index("Cards")
        self.assertEqual(said[at:at + 4], ["Cards", "1", "2", "3"])
        self.assertIn("Desk", said)
        self.assertNotIn("Saved quotes", said)                                      # (nobody has any)
        self.assertEqual(self.b.fronts(), {"amor"})
        self.root.update()
        self.assertGreaterEqual(window.top.winfo_height(), window.top.winfo_reqheight())    # (more than while it looked)
        self.press(window.top, "Put them together")
        self.settle()
        self.assertEqual(self.b.fronts(), {"λόγος", "νόμος", "amor"})
        self.assertTrue(any(n.startswith("cards-before-in-step") for n in os.listdir(self.b.backups_dir)))

    def test_what_it_says_of_notes(self):
        self.on()
        part, keeper = self.part(self.a), self.a.keeper
        self.assertEqual(part.about_notes(), [])
        keeper.twice = [(f"Homer/{n}.md", f"Homer/{n} (Desk, 2026-12-24).md", "Desk") for n in "abcde"]
        keeper.papers_done = Done(missing=1, large=["film.mp4"], failed={"x?.md": "No."})
        part.show()
        said = " ".join(self.said(part))
        for text in ("“a”, “b”, “c” and 2 more were changed on two computers at once", "1 file of your notes hasn't arrived",
                     "“film.mp4” is larger than 100 MB, so it stays", "“x?” can't be kept in step: No."):
            self.assertIn(text, said)

    def test_which_side_counts(self):
        for mine, back in ((False, "there"), (True, "here")):
            with self.subTest(mine=mine):
                shutil.rmtree(self.shared)
                os.mkdir(self.shared)
                front = f"λόγος{mine}"
                one = self.a.store.add(front, "same", "Greek")
                self.b.store.db.execute("DELETE FROM sync_state")
                self.b.store.save()
                its = self.a.store.db.execute("SELECT uid FROM cards WHERE id = ?", (one,)).fetchone()[0]
                two = self.b.store.add(front, "same", "Greek")
                self.b.store.db.execute("UPDATE cards SET uid = ?, back = 'here' WHERE id = ?", (its, two))
                self.b.store.save()
                self.a.store.db.execute("UPDATE cards SET back = 'there' WHERE id = ?", (one,))
                self.a.store.save()
                self.on(self.a)
                window = JoinWindow(self.b, self.root, self.shared, lambda: None)
                self.settle()
                self.assertTrue(any("something else" in t for t in self.said(window.top)), self.said(window.top))
                window.mine.set(mine)
                self.press(window.top, "Put them together")
                self.settle()
                self.a.keeper.tick()
                self.settle()
                for app in (self.a, self.b):
                    self.assertEqual(app.store.db.execute("SELECT back FROM cards WHERE front = ?", (front,)).fetchone()[0], back)

    def test_a_card_deleted_there(self):
        """Its file came from the other computer, where a card was deleted after that was turned on."""
        self.a.store.add("λόγος", "word", "Greek")
        gone = self.a.store.add("νόμος", "law", "Greek")
        self.b.desk.stop()
        copy = sqlite3.connect(self.b.store.path)
        with copy:
            self.a.store.db.backup(copy)
        copy.close()
        self.b.desk.start()
        self.b.started()
        self.on(self.a)
        self.a.store.delete([gone])
        self.a.keeper.now()
        self.settle()
        window = JoinWindow(self.b, self.root, self.shared, lambda: None)
        self.settle()
        self.assertTrue(any("1 card here has been deleted there" in t for t in self.said(window.top)), self.said(window.top))
        self.press(window.top, "Put them together")
        self.settle()
        self.assertEqual(self.b.fronts(), {"λόγος"})

    def test_not_everything_has_arrived(self):
        self.a.store.add("λόγος", "word", "Greek")
        self.on(self.a)
        pieces = os.path.join(sync.computers(self.a.keeper.step.folder)[0].folder, "pieces")
        os.rename(pieces, pieces + " later")
        window = JoinWindow(self.b, self.root, self.shared, lambda: None)
        self.settle()
        self.assertEqual({b.cget("text") for b in self.buttons(window.top)}, {"Not now", "Look again"})
        os.rename(pieces + " later", pieces)
        self.press(window.top, "Look again")
        self.settle()
        self.assertIn("Put them together", [b.cget("text") for b in self.buttons(window.top)])
        window.top.destroy()

    def test_it_says_how_it_stands(self):
        self.a.store.add("λόγος", "word", "Greek")
        self.on()
        part = self.part(self.b)
        self.assertIn("In step with Desk", part.said.cget("text"))
        buttons = self.buttons(part)
        part.show()
        self.assertEqual(self.buttons(part), buttons)                               # the same ones: nothing's changed
        self.b.keeper.away = True
        self.assertIn("isn't there at the moment", part.how_it_stands())
        self.b.keeper.away, self.b.keeper.waiting = False, ["Desk"]
        self.assertIn("Not everything from Desk", part.how_it_stands())
        self.b.keeper.waiting, self.b.keeper.newer = [], ["Desk"]
        self.assertIn("newer Scriptorium on Desk", part.how_it_stands())
        self.b.keeper.newer = []
        with mock.patch.object(two_computers.messagebox, "askyesno", return_value=True):
            self.press(part, "Stop")
        self.assertFalse(self.b.keeper.step.on)
        self.assertEqual([b.cget("text") for b in self.buttons(part)], ["Choose the folder…"])

    def test_a_backup_put_back(self):
        self.on()
        self.a.keeper.said = "older"
        part = self.part(self.a)
        did = []
        with mock.patch.object(two_computers.messagebox, "askyesno", return_value=True), \
                mock.patch.object(self.a.keeper, "now", lambda **how: did.append(how)):
            self.press(part, "Bring it up to date")
            self.press(part, "Go back everywhere")
        self.assertEqual(did, [{"back": "theirs"}, {"back": "mine"}])

    def test_a_copy_of_the_files(self):
        self.on(self.a)
        self.a.keeper.step.computer = "Another"
        part = self.part(self.a)
        self.assertIn("a copy of another computer's", part.said.cget("text"))

    def test_texts_that_are_only_there(self):
        self.b.library.delete_work(MEDEA)
        self.on()
        part = self.part(self.b)
        self.assertEqual(self.b.keeper.texts_there(), [MEDEA])
        self.press(part, "Get it…")
        self.assertEqual(self.asked_for, [[MEDEA]])
        self.b.store.set_setting("languages", "la")                                 # (it's Greek)
        self.assertEqual(self.b.keeper.texts_there(), [])

    def test_a_text_of_yours_changed_there(self):
        """It has to be read again here."""
        own = self.a.desk.own.save("grc", "Me", "Mine", "ὁ λόγος", False)
        for app in (self.a, self.b):
            app.desk.import_text(own.urn)
            app.library.reload()
        self.on()
        self.assertEqual(self.b.keeper.texts_there(), [])
        self.a.desk.own.save("grc", "Me", "Mine", "ὁ νόμος", False, own.urn)
        self.a.keeper.now()
        self.settle()
        self.b.keeper.tick()
        self.settle()
        self.assertEqual(self.b.keeper.texts_there(), [own.urn])
        self.b.desk.import_text(own.urn)
        self.b.library.reload()
        self.assertEqual(self.b.keeper.texts_there(), [])

    def test_the_others_are_known_from_the_start(self):
        self.b.library.delete_work(MEDEA)
        self.on()
        self.b.started()                                                            # the app starts again
        self.b.keeper.tick()
        self.settle()
        self.assertEqual(self.b.keeper.texts_there(), [MEDEA])

    def test_what_was_changed_on_both(self):
        one = self.a.store.add("λόγος", "word", "Greek")
        self.on()
        self.a.keeper.tick()
        self.settle()
        self.b.store.db.execute("UPDATE cards SET back = 'speech'")
        self.b.store.save()
        self.b.keeper.now()
        self.settle()
        self.a.store.db.execute("UPDATE cards SET back = 'account' WHERE id = ?", (one,))
        self.a.store.save()
        self.a.keeper.now()
        self.settle()
        part = self.part(self.a)
        self.assertTrue(any("1 thing was changed on two" in t for t in self.said(part)), self.said(part))
        window = ChangedTwice(self.a, self.root, part.show)
        self.assertEqual(self.a.keeper.step.kept()[0]["text"], "speech")
        self.assertEqual(window.table.tree.item("0", "values")[:3], ("Card, back", "λόγος", "Laptop"))
        self.assertEqual(window.text.get("1.0", "end").strip(), "speech")
        with mock.patch.object(window.top, "clipboard_clear"), mock.patch.object(window.top, "clipboard_append") as copied:
            window.copy()
        copied.assert_called_once_with("speech")
        window.forget()
        self.assertFalse(window.top.winfo_exists())                                 # nothing's left to show
        self.assertFalse(any("changed on two" in t for t in self.said(part)))


if __name__ == "__main__":
    unittest.main()
