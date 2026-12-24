"""The windows for class packs (ui/pack_windows.py), the list with tick boxes they use (ui/tick_tree.py), and the one for
reading sets of your own (ui/reading_set_dialog.py).

Run with:  python -m unittest tests.test_pack_windows -v
"""
import json
import os
import sys
import unittest
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.core import pack
from scriptorium.texts.reading_sets import MySets, ReadingSet, SetText
from scriptorium.ui import pack_windows, reading_set_dialog
from scriptorium.ui.pack_windows import MakePack, OpenPack
from scriptorium.ui.reading_set_dialog import ReadingSetDialog
from scriptorium.ui.theme import retype, typed
from scriptorium.ui.tick_tree import Row, TickTree
from tests.computers import ILIAD, MEDEA, WAR
from tests.test_in_step import Case as TwoApps


class Case(TwoApps):
    """a is the teacher's and b the student's."""

    def setUp(self):
        super().setUp()
        for module in (pack_windows, reading_set_dialog):
            for p in (mock.patch.object(module, "style_window", lambda top: top.attributes("-alpha", 0.02)),
                      mock.patch.object(module, "bring_forward", lambda *a, **k: None)):
                p.start()
                self.addCleanup(p.stop)
        self.path = os.path.join(self.shared, "class.scriptorium")
        self.told = []
        for p in (mock.patch.object(pack_windows.messagebox, "showinfo", lambda title, text, **k: self.told.append(text)),
                  mock.patch.object(pack_windows.messagebox, "showerror", lambda title, text, **k: self.told.append(text)),
                  mock.patch.object(pack_windows.filedialog, "asksaveasfilename", lambda **k: self.path),
                  mock.patch.object(pack_windows.filedialog, "askopenfilename", lambda **k: self.path)):
            p.start()
            self.addCleanup(p.stop)

    def fill(self):
        """Something of everything on the teacher's."""
        store = self.a.store
        for deck in ("Greek", "Greek::One", "Greek::Two", "Latin"):
            store.add(f"λόγος {deck}", "word", deck)
        self.own = self.a.desk.own.save("grc", "Me", "Mine", "ὁ λόγος", False)
        self.a.desk.note(ILIAD, 3, "Notice this.")
        self.set = MySets(store).save(ReadingSet("", "la", "Caesar", "", (SetText(WAR, "", "Short words."),)))


class TickTreeTest(Case):
    def setUp(self):
        super().setUp()
        self.changes = []
        self.tree = TickTree(self.root, 1.0, lambda: self.changes.append(1))
        self.tree.pack()
        self.tree.fill([Row("d:", "", "Decks", real=False), Row("d:a", "d:", "a"), Row("d:a::b", "d:a", "b"),
                        Row("d:a::c", "d:a", "c"), Row("d:z", "d:", "z", "12")], {"d:a::b", "d:gone"}, {"d:"})

    def box(self, its_id: str) -> str:
        image = str(self.tree.tree.item(its_id, "image")[0])
        return next(k for k, v in self.tree.boxes.items() if str(v) == image)

    def test_what_s_in_something_goes_with_it(self):
        t = self.tree
        self.assertEqual(t.on, {"d:a::b"})
        self.assertEqual([self.box(i) for i in ("d:", "d:a", "d:a::b", "d:a::c", "d:z")], ["mixed", "mixed", "on", "off", "off"])
        t._toggle("d:a")
        self.assertEqual(t.on, {"d:a", "d:a::b", "d:a::c"})
        self.assertEqual([self.box(i) for i in ("d:", "d:a", "d:z")], ["mixed", "on", "off"])
        t._toggle("d:")
        self.assertEqual(t.on, {"d:a", "d:a::b", "d:a::c", "d:z"})                  # (the heading itself is nothing)
        self.assertEqual(self.box("d:"), "on")
        t._toggle("d:")
        self.assertEqual((t.on, len(self.changes)), (set(), 3))

    def test_the_mouse_and_the_keys(self):
        t = self.tree.tree
        self.root.update()
        x, y, w, h = t.bbox("d:z", "#0")
        for at in range(x, x + 60, 4):                                              # on its box
            if t.identify_element(at, y + h // 2) == "image":
                break
        t.event_generate("<Button-1>", x=at, y=y + h // 2)
        self.assertIn("d:z", self.tree.on)
        t.event_generate("<Button-1>", x=x + w - 20, y=y + h // 2)                  # and beside it
        self.assertNotIn("d:z", self.tree.on)
        x, y, w, h = t.bbox("d:a", "#0")
        t.event_generate("<Button-1>", x=x + w - 20, y=y + h // 2)                  # something with others in it: it opens
        self.assertTrue(t.item("d:a", "open"))
        self.assertEqual(self.tree.on, {"d:a::b"})
        t.focus_force()
        t.focus("d:z")
        self.root.update()
        t.event_generate("<space>")
        self.assertIn("d:z", self.tree.on)


class MakeTest(Case):
    def test_everything_there_is_to_choose(self):
        self.fill()
        win = MakePack(self.a, self.root)
        ids = {i for top in win.tree.tree.get_children() for i in win.tree.below(top)}
        self.assertLessEqual({"deck:Greek", "deck:Greek::One", "deck:Latin", f"text:{MEDEA}", f"note:{ILIAD}", f"set:{self.set.id}"}, ids)
        self.assertEqual(win.tree.tree.item("deck:Greek", "values"), ("3",))
        self.assertEqual(win.said.cget("text"), "Tick what goes in.")
        for its_id in ("deck:Greek", f"note:{ILIAD}", f"set:{self.set.id}"):
            win.tree._toggle(its_id)
        self.assertEqual(win.said.cget("text"), "In the pack: 3 cards, 2 texts to download, 1 highlight, 1 reading set.")
        win.close()

    def test_nothing_to_choose(self):
        win = MakePack(self.b, self.root)
        self.assertNotIn("note:", win.tree.tree.get_children())
        win.save()
        self.assertIn("Give the pack a name", self.told[-1])
        win.fields["name"].insert(0, "Empty")
        win.save()
        self.assertIn("Tick what goes in", self.told[-1])
        self.assertTrue(win.top.winfo_exists())
        win.close()

    def test_saving_it_and_the_next_time(self):
        self.fill()
        win = MakePack(self.a, self.root)
        win.fields["name"].insert(0, "Greek: 101")
        win.fields["by"].insert(0, "A Teacher")
        win.about.insert("1.0", "For term one.")
        win.tree._toggle("deck:Greek::One")
        win.save()
        self.assertFalse(win.top.winfo_exists())
        self.assertIn("Saved class.scriptorium", self.told[-1])
        its = pack.read(self.path)
        self.assertEqual((its.name, its.by, its.about, its.decks()), ("Greek: 101", "A Teacher", "For term one.", {"Greek::One": 1}))
        again = MakePack(self.a, self.root)                                         # the next term
        self.assertEqual((again.fields["name"].get(), again.about.get("1.0", "end").strip(), again.tree.on),
                         ("Greek: 101", "For term one.", {"deck:Greek::One"}))
        again.close()
        self.a.store.delete_deck("Greek::One")                                      # what's gone since isn't ticked
        again = MakePack(self.a, self.root)
        self.assertEqual(again.tree.on, set())
        again.close()

    def test_it_can_t_be_saved_there(self):
        self.fill()
        win = MakePack(self.a, self.root)
        win.fields["name"].insert(0, "x")
        win.tree._toggle("deck:Latin")
        self.path = os.path.join(self.shared, "nowhere", "x.scriptorium")
        win.save()
        self.assertIn("couldn't be saved", self.told[-1])
        self.assertTrue(win.top.winfo_exists())
        win.close()


class OpenTest(Case):
    def setUp(self):
        super().setUp()
        self.fill()
        self.asked_for = []

    def make(self, **chosen):
        pack.save(pack.gather(self.a.store, self.a.library, pack.Chosen("Greek 101", "A Teacher", "For term one.", **chosen)),
                  self.path)

    def open(self) -> OpenPack:
        return pack_windows.open_pack(self.b, self.root, self.asked_for.append)

    def test_it_says_what_s_in_it_and_asks(self):
        self.b.library.delete_work(ILIAD)
        self.b.store.add("λόγος Latin", "word", "Latin")
        self.make(decks={"Greek", "Greek::One", "Latin"}, texts={self.own.urn, MEDEA}, notes={ILIAD}, sets={self.set.id})
        win = self.open()
        said = self.said(win.top)
        for text in ("Greek 101", "By A Teacher · class.scriptorium", "For term one.", "3 cards (2 of them new to you)",
                     "Greek: 1\nGreek › One: 1\nLatin: 1", "1 text, in the pack itself", "Me, Mine", "3 texts from the collections",
                     "A, Gallic War (you have it)\nA, Iliad\nA, Medea (you have it)", "1 highlight in texts", "A, Iliad: 1",
                     "1 reading set", "Caesar"):
            self.assertIn(text, said)
        self.assertEqual(self.b.fronts(), {"λόγος Latin"})                          # nothing yet
        self.press(win.top, "Add it")
        self.assertEqual(self.b.fronts(), {"λόγος Latin", "λόγος Greek", "λόγος Greek::One"})
        self.assertIn("Added 2 cards, 1 highlight, 1 text, 1 reading set.", win.said.cget("text"))
        self.assertIn("2 texts have to be imported now", win.said.cget("text"))
        self.assertIn("cards", self.b.told)
        self.press(win.top, "Import them…")
        self.assertEqual([sorted(x) for x in self.asked_for], [sorted([self.own.urn, ILIAD])])
        self.assertFalse(win.top.winfo_exists())

    def test_notes_and_graphs(self):
        """They're chosen in their folders, and come in a folder with the pack's name."""
        book = pack_windows.notebook(self.a)
        for path in ("Homer/One.md", "Homer/Two.md", "Homer/Map.canvas", "Mine/Private.md"):
            os.makedirs(os.path.dirname(book.full(path)), exist_ok=True)
            book.write(path, b"" if path.endswith(".canvas") else path.encode())
        book.new_folder("", "Nothing in it")
        win = MakePack(self.a, self.root)
        self.assertNotIn("paper:Nothing in it", win.tree.below("paper:"))
        win.fields["name"].insert(0, "Greek 101")
        win.tree._toggle("paper:Homer")
        self.assertEqual(win.said.cget("text"), "In the pack: 3 notes and graphs.")
        win.save()
        came = []
        self.b.manager = NS(pages={"notes": NS(came=came.append)})
        win = pack_windows.open_pack(self.b, self.root, None)
        said = " ".join(self.said(win.top))
        self.assertIn("2 notes and 1 graph, for the folder “Greek 101” on the Notes page", said)
        win.add()
        self.assertIn("Added 3 notes and graphs. The notes are in the folder “Greek 101”", win.said.cget("text"))
        self.assertEqual({e.path for e in pack_windows.notebook(self.b).walk() if not e.folder},
                         {"Greek 101/Homer/One.md", "Greek 101/Homer/Two.md", "Greek 101/Homer/Map.canvas"})
        self.assertEqual(came, [[]])
        win.top.destroy()
        win = pack_windows.open_pack(self.b, self.root, None)
        self.assertIn("You have everything in it already", win.said.cget("text"))
        win.top.destroy()

    def test_saying_no(self):
        self.make(decks={"Greek"})
        win = self.open()
        self.press(win.top, "Not now")
        self.assertEqual(self.b.fronts(), set())

    def test_nothing_new_in_it(self):
        self.make(decks={"Greek"}, sets={self.set.id})
        self.press(self.open().top, "Add it")
        win = self.open()
        self.assertIn("1 card (you have them all)", self.said(win.top))
        self.assertIn("1 reading set (you have it)", self.said(win.top))
        self.assertEqual([b.cget("text") for b in self.buttons(win.top)], ["Close"])
        win.top.destroy()

    def test_a_language_that_isn_t_studied(self):
        self.b.store.set_setting("languages", "grc")
        self.make(sets={self.set.id})
        win = self.open()
        self.assertIn("Some of its texts are in Latin", self.said(win.top))
        win.top.destroy()

    def test_not_a_pack(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("front\tback")
        self.assertIsNone(self.open())
        self.assertIn("isn't a class pack", self.told[-1])

    def test_a_long_one_fits_on_the_screen(self):
        for i in range(60):
            self.a.store.add(f"λόγος{i}", "word", f"Deck {i:02}")
        self.make(decks=set(self.a.store.decks()), texts={w["urn"] for w in self.a.library.works()})
        win = self.open()
        self.root.update()
        self.assertTrue(any("and 56 more" in t for t in self.said(win.top)), self.said(win.top))
        foot = win.bar.winfo_rooty() + win.bar.winfo_height()
        self.assertLessEqual(foot, win.top.winfo_rooty() + win.top.winfo_height())
        win.top.destroy()


class ReadingSetTest(Case):
    def test_making_one(self):
        done = []
        win = ReadingSetDialog(self.a, self.root, "grc", lambda: done.append(1))
        self.assertEqual([win.works[u] for u in win.names], ["A, Iliad", "A, Medea"])      # (no Latin)
        win.save()
        self.assertIn("name", self.asked[-1])
        win.fields[0].insert(0, "Two")
        win.save()
        self.assertIn("Add a text", self.asked[-1])
        for i in (0, 1, 0):
            win.pick.current(i)
            win.add()
        retype(win.rows[1][1], "a play")
        win.up(1)
        win.remove(2)
        self.assertEqual([typed(w) for _, w in win.rows], ["a play", ""])
        win.save()
        self.assertEqual(done, [1])
        its, = MySets(self.a.store).all()
        self.assertEqual((its.lang, its.name, its.texts), ("grc", "Two", (SetText(MEDEA, "", "a play"), SetText(ILIAD, "", ""))))
        with mock.patch.object(self.a.library, "parts", lambda urn: ["1", "2"]):
            win = ReadingSetDialog(self.a, self.root, "grc", lambda: done.append(1), its)      # and changing it
            win.rows[1][0].set("2")
            win.save()
        self.assertEqual([x.texts for x in MySets(self.a.store).all()], [(SetText(MEDEA, "", "a play"), SetText(ILIAD, "2", ""))])

    def setUp(self):
        super().setUp()
        self.asked = []
        p = mock.patch.object(reading_set_dialog.messagebox, "showinfo", lambda title, text, **k: self.asked.append(text))
        p.start()
        self.addCleanup(p.stop)

    def test_kept_in_step(self):
        """A set made on one computer comes to the other."""
        its = MySets(self.a.store).save(ReadingSet("", "grc", "Two", "", (SetText(MEDEA, "", ""),)))
        self.on()
        self.assertEqual(MySets(self.b.store).all(), [its])
        self.assertEqual(json.loads(self.b.store.setting("my_reading_sets"))[its.id]["name"], "Two")


if __name__ == "__main__":
    unittest.main()
