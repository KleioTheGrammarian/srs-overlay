"""The Notes page (ui/notes_page.py): writing, reading, links, folders, search, the trash, and what other programs do to the
files meanwhile. A small made-up library in a temporary folder; the clipboard is left alone.

Run with:  python -m unittest tests.test_notes_page -v
"""
import os
import sys
import tempfile
import time
import tkinter as tk
import traceback
import unittest
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook.files import Notebook
from scriptorium.notebook.markdown import Link
from scriptorium.ui import note_pane, note_words, notes_desk, notes_page, notes_trash, quote_words
from scriptorium.ui.notes_page import NotesPage
from scriptorium.ui.theme import typed
from tests import test_places_window
from tests.test_cutouts import png
from tests.test_library_page import FakeMenu

ILIAD = "urn:cts:greekLit:tlg0012.tlg001"
TEXTS = {ILIAD: ("Homer", "Iliad", [("1.1", "l", "μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος"), ("1.2", "l", "οὐλομένην, ἣ μυρί Ἀχαιοῖς ἄλγε ἔθηκε,")])}


class PageTest(unittest.TestCase):
    """The page in a window of its own, with stand-ins for the main window, menus, message boxes and the clipboard."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("1000x700")
        self.root.rowconfigure(0, weight=1)
        self.root.columnconfigure(0, weight=1)
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append("".join(traceback.format_exception(*e)))
        self.menus, self.asked, self.copied, self.web, self.opened, self.sections, self.yes = [], [], [], [], [], [], True

        def say(title, text, **_):
            self.asked.append(text)
            return self.yes
        box = NS(showinfo=say, askyesno=say, showerror=say)
        for p in (*(mock.patch.object(m, "messagebox", box) for m in (notes_desk, notes_trash)),
                  *(mock.patch.object(m, "menu", self.menu) for m in (notes_page, note_pane, note_words, quote_words)),
                  mock.patch.object(notes_trash, "style_window", lambda top: top.attributes("-alpha", 0.02)),
                  mock.patch.object(notes_desk.webbrowser, "open", self.web.append),
                  mock.patch.object(notes_desk.system, "open_path", self.opened.append),
                  mock.patch.object(tk.Misc, "clipboard_clear", lambda *a, **k: None),
                  mock.patch.object(tk.Misc, "clipboard_append", lambda w, text, **_: self.copied.append(text))):
            p.start()
            self.addCleanup(p.stop)
        self.app = test_places_window.App(self.root, self.dir, TEXTS)
        self.app.log_text = self.errors.append
        self.app.store.set_setting("notes_tutorial", "1")       # (it's there the first time only: test_the_tutorial)
        self.imported = []
        self.mgr = NS(app=self.app, s=1.0, top=self.root, page="notes", open_grammar=lambda *a: self.sections.append(a),
                      pages={"library": NS(open_import=lambda urns: self.imported.append(urns))})
        self.book = Notebook(os.path.join(self.dir, "notes"))
        self.page = None

    def tearDown(self):
        self.root.update()
        if self.page is not None:
            self.page.close()
        self.app.close()
        for job in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.tk.call("after", "cancel", job)
        self.root.destroy()
        self.assertFalse(self.errors, "\n".join(self.errors))

    def menu(self, *_):
        self.menus.append(FakeMenu())
        return self.menus[-1]

    def test_the_plus_leaves_the_word_count(self):
        p = self.show()
        p.say_count("12 words")
        p._open_new()
        self.assertEqual(p.counted.cget("text"), "12 words")

    def show(self, **notes) -> NotesPage:
        """The page, over notes written beforehand (a__b is b in the folder a), all read in."""
        for name, text in notes.items():
            folder, _, name = name.rpartition("__")
            self.book.new_note(folder.replace("__", "/"), name.replace("_", " "), text)
        self.page = NotesPage(self.mgr, self.root)
        self.page.frame.grid(row=0, column=0, sticky="nsew")
        self.page.refresh()
        self.settle()
        return self.page

    def settle(self, sec: float = 0.0):
        """Let the window catch up, and the thread that reads the notes finish."""
        end = time.time() + sec
        while True:
            self.root.update()
            if time.time() >= end and self.page.desk.thread is None:
                break
            time.sleep(0.005)
        self.root.update()

    def outside(self, path: str, text: str | None):
        """Another program writes a note, or deletes it, and the window is come back to."""
        full = self.book.full(path)
        if text is None:
            os.remove(full)
        else:
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            later = time.time() + 5 + len(self.menus)
            os.utime(full, (later, later))
        self.page.desk.look(now=True)
        self.settle()

    def shown(self) -> str:
        """The formatted note's words."""
        return self.page.note.view.t.get("1.0", "end-1c")

    def click(self, words: str, button: int = 1, letter: int = 1, double: bool = False):
        """Click on some words of the formatted note."""
        t = self.page.note.view.t
        at = t.search(words, "1.0")
        self.assertTrue(at, words)
        at = f"{at}+{letter}c"
        t.see(at)
        self.root.update()
        x, y, w, h = t.bbox(at)
        x, y = x + w // 2, y + h // 2
        self.clock = getattr(self, "clock", 0) + 5000   # (each click is a while after the last)
        for n, what in enumerate(["Motion", *[f"ButtonPress-{button}", f"ButtonRelease-{button}"] * (1 + double)]):
            t.event_generate(f"<{what}>", x=x, y=y, time=self.clock + (n > 2) * 700)
        self.root.update()

    def type(self, text: str):
        """Type in the editor, a key at a time."""
        t = self.page.note.editor.t
        t.focus_force()
        self.root.update()
        for c in text:
            if c == "\n":
                t.event_generate("<Return>")
            else:
                t.event_generate("<KeyPress>", keysym=self.KEYSYMS.get(c, c), **({"state": 1} if c.isupper() else {}))
                t.event_generate("<KeyRelease>", keysym=self.KEYSYMS.get(c, c))
        self.root.update()

    def press(self, widget, *keys: str):
        """Press keys, or combinations of them, in a widget."""
        widget.focus_force()
        self.root.update()
        for k in keys:
            widget.event_generate(k)
            self.root.update()
    KEYSYMS = {" ": "space", "[": "bracketleft", "]": "bracketright", "/": "slash", ")": "parenright", "(": "parenleft",
               "=": "equal", "|": "bar", "-": "minus", "*": "asterisk", "#": "numbersign", ".": "period", ",": "comma"}

    def rows(self) -> list[str]:
        """The rows of the tree, those in open folders too."""
        t, out = self.page.tree.tree, []

        def look(parent):
            for i in t.get_children(parent):
                out.append(i)
                if t.item(i, "open"):
                    look(i)
        look("")
        return out


class WritingTest(PageTest):
    def test_the_first_note(self):
        p = self.show()
        self.assertTrue(p.note.empty.winfo_ismapped() and p.note.example_btn.winfo_ismapped())
        p.new_note()
        self.settle()
        self.assertEqual((p.note.path, p.note.mode, p.note.name.box.selection_present()), ("Untitled.md", "edit", True))
        self.assertFalse(p.note.empty.winfo_ismapped())
        p.note.name.box.delete(0, "end")
        p.note.name.box.insert(0, "Il. 1")
        self.press(p.note.name.box, "<Return>")
        self.assertEqual((p.note.path, self.rows()), ("Il. 1.md", ["Il. 1.md"]))
        self.type("# Proem\n- one\ntwo\n\nx")
        self.assertEqual(p.note.editor.text, "# Proem\n- one\n- two\nx")
        self.assertTrue(p.note.dirty)
        self.settle(1.2)
        self.assertFalse(p.note.dirty)
        self.assertEqual(self.book.read("Il. 1.md").text, "# Proem\n- one\n- two\nx")
        p.note.set_mode("read")
        self.assertEqual(self.shown().split("\n")[:3], ["Proem", "•\tone", "•\ttwo\nx".split("\n")[0]])
        self.assertEqual(p.counted.cget("text"), "4 words")

    def test_the_tutorial(self):
        """It's there the first time, open at its beginning. Once it's deleted it stays away, until you ask for it."""
        start, graph = "Tutorial/0 Start here.md", "Tutorial/4 A first graph.canvas"
        self.app.store.set_setting("notes_tutorial", "")
        p = self.show()
        self.assertEqual((p.note.path, p.note.mode, self.rows()[0]), (start, "read", "Tutorial"))
        self.assertIn(start, self.rows())
        self.assertNotIn("Tutorial/Homer and Vergil/ira.md", self.rows(), "that folder is closed")
        text = self.shown()
        self.assertIn("☐\t1 Writing a note: bold", text)
        for mark in ("**", "==", "[[", "|", "# "):
            self.assertNotIn(mark, text)
        p.open_menu(p.frame)
        self.assertIn("Open the tutorial", self.menus[-1].items)
        p.show_tab("graph")
        self.settle()
        self.assertEqual(p.graph.path, graph)
        p.delete("Tutorial")
        self.settle()
        self.assertEqual((self.rows(), p.graph.path), ([], ""))
        p.close()
        self.page = None
        self.show()
        self.assertEqual(self.rows(), [])
        self.page.open_menu(self.page.frame)
        self.menus[-1].click("Add the tutorial")                        # (on the Graph tab, so it opens there)
        self.settle()
        self.assertEqual(self.page.graph.path, graph)
        self.page.show_tab("notes")
        self.page.open_tutorial()
        self.assertEqual((self.page.note.path, [r for r in self.rows() if "/" not in r]), (start, ["Tutorial"]))

    def test_no_tutorial_among_your_notes(self):
        self.app.store.set_setting("notes_tutorial", "")
        self.assertEqual((self.show(A="a").note.path, self.rows()), ("", ["A.md"]))
        self.assertEqual(self.app.store.setting("notes_tutorial"), "1")

    def test_saved_when_you_go_elsewhere(self):
        p = self.show(A="a", B="b")
        for n, go in enumerate((lambda: p.open("B.md"), p.leave, lambda: p.note.set_mode("read"), p.close)):
            p.open("A.md", "edit")
            with mock.patch.object(note_pane, "SAVE_AFTER", 60_000):       # (not by itself, on a slow computer)
                p.note.editor.t.insert("end", str(n))
                self.root.update()
            self.assertTrue(p.note.dirty)
            go()
            self.assertEqual(self.book.read("A.md").text, "a" + "0123"[:n + 1])

    def test_opens_where_you_were(self):
        p = self.show(A="a", H__B="b")
        p.open("H/B.md")
        p.tree.choose("H/B.md")
        p._folded()
        p.close()
        p.frame.destroy()
        p = self.show()
        self.assertEqual((p.note.path, self.rows()), ("H/B.md", ["H", "H/B.md", "A.md"]))

    def test_shortcuts_and_marks(self):
        p = self.show(A="one two")
        p.open("A.md", "edit")
        t = p.note.editor.t
        t.mark_set("insert", "1.1")
        self.press(t, "<Control-b>")
        self.assertEqual(p.note.editor.text, "**one** two")
        self.press(t, "<Control-b>", "<Control-i>")
        self.assertEqual(p.note.editor.text, "*one* two")
        self.press(t, "<Control-z>")
        self.assertEqual(p.note.editor.text, "one two")
        self.press(t, "<Control-y>")
        self.assertEqual(p.note.editor.text, "*one* two")
        t.tag_remove("sel", "1.0", "end")
        for kind, want in (("tasks", "- [ ] *one* two"), ("list", "- *one* two"), ("list", "*one* two")):
            p.note.editor.lines(kind)
            self.assertEqual(p.note.editor.text, want)
        p.note.editor.heading()
        self.assertEqual(p.note.editor.text, "# *one* two")
        self.press(t, "<Control-e>")
        self.assertEqual((p.note.mode, self.book.read("A.md").text), ("read", "# *one* two"))

    def test_lists_go_on(self):
        p = self.show(A="")
        self.assertEqual((p.open("A.md"), p.note.mode), (None, "edit"))
        self.type("1. a\nb")
        self.press(p.note.editor.t, "<Tab>")
        self.type("\nc")
        self.press(p.note.editor.t, "<Shift-Tab>")
        self.assertEqual(p.note.editor.text, "1. a\n    2. b\n3. c")

    def test_greek(self):
        p = self.show(A="")
        p.open("A.md")
        self.press(p.note.editor.t, "<Control-g>")
        self.assertTrue(p.note.editor.greek)
        self.type("Mh=nin a)/eide")
        self.assertEqual(p.note.editor.text, "Μῆνιν ἄειδε")
        self.assertEqual(self.app.store.setting("notes_greek"), "1")
        p.note.editor.set_greek(False)
        self.type(" x")
        self.assertEqual(p.note.editor.text, "Μῆνιν ἄειδε x")

    def test_names_are_offered(self):
        p = self.show(A="", Homer__Iliad_1="x", Homer__Iliad_10="x", Vergil__Iliad_1="x", Wrath="x")
        p.open("A.md")
        self.type("see [[il")
        offer = p.note.editor.offer
        self.assertEqual([x[::2] for x in offer.its], [("Iliad 1", "Homer"), ("Iliad 1", "Vergil"), ("Iliad 10", "Homer")])
        self.press(p.note.editor.t, "<KeyPress-Down>", "<KeyRelease-Down>", "<Return>")
        self.assertEqual((p.note.editor.text, offer.is_open), ("see [[Vergil/Iliad 1]]", False))
        self.type(" [[wr")
        self.press(p.note.editor.t, "<KeyPress-Escape>", "<KeyRelease-Escape>")
        self.assertEqual((offer.is_open, p.note.mode), (False, "edit"))
        self.type("a")
        self.assertFalse(offer.is_open)
        self.press(p.note.editor.t, "<KeyPress-Escape>")
        self.assertEqual(p.note.mode, "read")

    def test_double_click_to_edit_there(self):
        p = self.show(A="# Head\n\nsome *words* here\n\nmore")
        p.open("A.md")
        self.click("here", double=True, letter=2)
        self.assertEqual(p.note.mode, "edit")
        self.assertIn(p.note.editor.cursor(), (22, 23))


    def test_after_an_emoji(self):
        """Tk counts some characters as two."""
        p = self.show(A="\U0001f600\U0001f600 say μῆνιν here *now*")
        p.open("A.md")
        self.click("μῆνιν", letter=4)
        self.assertEqual(p.note.words.word.sel["form"], "μῆνιν")
        self.assertEqual(p.note.view.t.get(*p.note.view.t.tag_ranges("word")), "μῆνιν")
        self.click("now", letter=0, double=True)
        self.assertEqual((p.note.mode, p.note.editor.t.get("insert", "end-1c")), ("edit", "now*"))
        p.note.editor.wrap("**")
        self.assertEqual(p.note.editor.text, "\U0001f600\U0001f600 say μῆνιν here ***now***")


class OthersTest(PageTest):
    """Other programs, and what goes wrong."""

    def test_changed_while_reading(self):
        p = self.show(A="one", B="[[A]]")
        p.open("A.md")
        self.assertIn("LINKED FROM 1 NOTE", self.shown())
        self.outside("A.md", "two")
        self.assertIn("two", self.shown())
        self.outside("New/C.md", "[[A]]")
        self.assertIn("LINKED FROM 2 NOTES", self.shown())
        self.assertIn("New", self.rows())
        self.outside("A.md", None)
        self.assertEqual((p.note.path, p.note.empty.winfo_ismapped()), ("", 1))

    def test_changed_while_writing(self):
        p = self.show(A="one")
        p.open("A.md", "edit")
        p.note.editor.t.insert("end", " mine")
        self.outside("A.md", "theirs")
        self.assertEqual(p.note.editor.text, "one mine")
        self.assertTrue(p.note.save())
        self.settle()
        names = [r for r in self.rows() if r != "A.md"]
        self.assertEqual((self.book.read("A.md").text, self.book.read(names[0]).text), ("one mine", "theirs"))
        self.assertIn("changed this note too", p.said.cget("text"))
        p.note.editor.t.insert("end", "!")
        self.outside("A.md", None)
        p.note.save()
        self.assertEqual(self.book.read("A.md").text, "one mine!")
        self.assertIn("A.md", self.rows())

    def test_changed_while_open_to_edit(self):
        """With nothing typed since the last save, the other program's text simply appears, with the cursor where it was."""
        p = self.show(A="one two")
        p.open("A.md", "edit")
        p.note.editor.t.mark_set("insert", "1.3")
        self.outside("A.md", "one three")
        self.assertEqual((p.note.editor.text, p.note.editor.cursor(), p.note.dirty), ("one three", 3, False))

    def test_cannot_be_saved(self):
        p = self.show(A="one", B="b")
        p.open("A.md", "edit")
        p.note.editor.t.insert("end", " two")
        with mock.patch.object(p.book, "save", side_effect=PermissionError(13, "in use")):
            self.assertFalse(p.note.save())
            self.assertIn("Not saved yet: in use", p.said.cget("text"))
            p.open("B.md")
            self.assertEqual((p.note.path, p.note.editor.text), ("A.md", "one two"))
            p.close()
        [kept] = [n for n in os.listdir(self.dir) if n.startswith("Unsaved note")]
        with open(os.path.join(self.dir, kept), encoding="utf-8") as f:
            self.assertEqual(f.read(), "one two")
        self.assertTrue(p.note.save())
        self.assertEqual((self.book.read("A.md").text, p.said.cget("text")), ("one two", "Saved."))

    def test_not_text(self):
        os.makedirs(self.book.folder)
        with open(self.book.full("A.md"), "wb") as f:
            f.write(b"caf\xe9")
        p = self.show()
        p.open("A.md")
        p.note.set_mode("edit")
        self.assertEqual(p.note.mode, "read")
        self.assertIn("only be read", p.said.cget("text"))
        with open(self.book.full("A.md"), "rb") as f:
            self.assertEqual(f.read(), b"caf\xe9")


class LinksTest(PageTest):
    def test_notes(self):
        p = self.show(A="see [[B#Two|there]], [[Vergil/Fate]] and [[a:b]]", B="# One\n\nx\n\n# Two\n\ny")
        p.open("A.md")
        self.click("there")
        self.assertEqual(p.note.path, "B.md")
        self.click("A", letter=0)                       # (LINKED FROM: A)
        self.assertEqual(p.note.path, "A.md")
        self.click("Fate")
        self.assertEqual((p.note.path, p.note.mode), ("Vergil/Fate.md", "edit"))
        p.open("A.md", "read")
        self.assertTrue(p.note.view.about.leads(p.note.view.links[1]))
        self.click("a:b")
        self.assertEqual(p.note.path, "A.md")
        self.assertIn("can't have", p.said.cget("text"))

    def test_everything_else(self):
        p = self.show(A="Il. 1.2, Od. 1.1, Smyth 1882, #t [w](https://x.org) said[^1]\n\n- [ ] do\n\n[^1]: foot")
        p.open("A.md")
        self.click("Il. 1.2")
        self.assertEqual(self.app.opened, [ILIAD])
        self.assertEqual(self.app.readers[ILIAD].sel["form"], "οὐλομένην")
        self.click("Od. 1.1")
        self.assertIn("isn't in your library", p.said.cget("text"))
        p.actions.winfo_children()[0].event_generate("<ButtonRelease-1>")
        self.assertEqual(self.imported, [["urn:cts:greekLit:tlg0012.tlg002"]])
        self.click("Smyth")
        self.assertEqual(self.sections, [("grc", "1882")])
        self.click("w ", letter=0)
        self.assertEqual(self.web, ["https://x.org"])
        self.click("☐", letter=0)
        self.assertIn("- [x] do", self.book.read("A.md").text)
        self.assertIn("☑", self.shown())
        self.click("#t")
        self.assertEqual((typed(p.search), len(p.found.its)), ("#t", 1))

    def test_words(self):
        p = self.show(A="The word μῆνιν here.")
        p.open("A.md")
        self.click("μῆνιν")
        self.assertTrue(p.note.words.area.winfo_ismapped())
        self.assertEqual((p.note.words.word.sel["form"], p.note.words.word.context(p.note.words.word.sel)),
                         ("μῆνιν", ("The word μῆνιν here.", "A")))
        self.press(p.note.view.t, "<Escape>")
        self.assertFalse(p.note.words.area.winfo_ismapped())
        self.click("word", button=3)                    # any word can be looked up as Latin by a right-click
        self.assertIn("Copy word", self.menus[-1].items)
        self.menus[-1].click("Edit here")
        self.assertEqual((p.note.mode, p.note.editor.cursor()), ("edit", 5))

    def test_pictures(self):
        os.makedirs(self.book.full("Pots"))
        with open(self.book.full("Pots/pot.png"), "wb") as f:
            f.write(png(40, 30))
        p = self.show(A="x ![[pot.png]] y ![[no.png]] ![z](https://x.org/a.png)")
        p.open("A.md")
        self.assertEqual((len(p.note.view._pictures), p.note.view._pictures[0].width()), (1, 40))
        self.assertIn("no.png", self.shown())
        self.click("z", letter=0)
        self.assertEqual(self.web, ["https://x.org/a.png"])
        p.note.follow(p.note.view.links[0])
        self.assertEqual(self.opened, [self.book.full("Pots/pot.png")])
        with open(self.book.full("Pots/run.exe"), "wb") as f:
            f.write(b"MZ")
        p.desk._pictures = None
        p.note.follow(Link("image", "run.exe"))
        self.assertEqual((len(self.opened), p.said.cget("text")), (1, "run.exe isn't a picture."))
        with mock.patch.object(notes_desk, "clipboard_image", lambda most: png(8, 8)):
            p.note.set_mode("edit")
            self.assertTrue(p.note._put_picture(False))
        [name] = os.listdir(self.book.full("Pictures"))
        self.assertIn(f"![[{name}]]", p.note.editor.text)


class FoldersTest(PageTest):
    def drag(self, row: str, to: str):
        """Drag a row of the tree onto another, or with "" under them all."""
        t = self.page.tree.tree
        self.root.update()
        x, y, w, h = t.bbox(row)
        if to:
            _, y2, _, h2 = t.bbox(to)
            y2 += h2 // 2
        else:
            y2 = t.winfo_height() - 30
        t.event_generate("<ButtonPress-1>", x=x + w // 2, y=y + h // 2)
        t.event_generate("<B1-Motion>", x=x + w // 2, y=(y + y2) // 2 + 8)
        t.event_generate("<B1-Motion>", x=x + w // 2, y=y2)
        t.event_generate("<ButtonRelease-1>", x=x + w // 2, y=y2)
        self.settle()

    def test_dragging_and_links(self):
        p = self.show(A="[[B]] [c](H/C.md)", B="b", H__C="[[B]]", K__D="")
        p.open("A.md")
        self.drag("B.md", "H")
        self.assertEqual(self.rows(), ["H", "H/B.md", "H/C.md", "K", "A.md"])
        self.drag("H", "K")
        self.assertEqual(self.rows(), ["K", "K/H", "K/H/B.md", "K/H/C.md", "K/D.md", "A.md"])
        self.assertEqual(self.book.read("A.md").text, "[[B]] [c](K/H/C.md)")
        self.assertIn("were changed too", p.said.cget("text"))
        self.assertEqual(p.note.page.text, "[[B]] [c](K/H/C.md)")
        self.drag("K", "K/H")                           # not into itself
        self.drag("K/H/B.md", "")
        self.assertEqual(self.rows(), ["K", "K/H", "K/H/C.md", "K/D.md", "A.md", "B.md"])

    def test_clicking(self):
        p = self.show(A="a", H__C="c")
        t = p.tree.tree
        for row in ("H", "H/C.md", "A.md", "H"):
            x, y, w, h = t.bbox(row)
            t.event_generate("<ButtonPress-1>", x=x + w // 2, y=y + h // 2)
            t.event_generate("<ButtonRelease-1>", x=x + w // 2, y=y + h // 2)
            self.root.update()
            if row == "H/C.md":
                self.assertEqual(p.note.path, "H/C.md")
        self.assertEqual((p.note.path, self.rows()), ("A.md", ["H", "A.md"]))
        self.assertEqual(self.app.store.setting("notes_open"), "[]")

    def test_renaming(self):
        p = self.show(A="[[H/C]] [[C]]", H__C="c")
        p.open("H/C.md", "edit")
        p.note.editor.t.insert("end", "!")
        p.tree.rename("H")
        p.tree._box.delete(0, "end")
        p.tree._box.insert(0, "Homer")
        self.press(p.tree._box, "<KeyPress-Return>")
        self.settle()
        self.assertEqual((p.note.path, self.book.read("Homer/C.md").text, self.book.read("A.md").text),
                         ("Homer/C.md", "c!", "[[C]] [[C]]"))
        p.note.name.box.delete(0, "end")
        p.note.name.box.insert(0, "a?")
        p.note.name.box.event_generate("<FocusOut>")
        self.assertEqual((p.note.path, p.note.name.box.get()), ("Homer/C.md", "C"))
        self.assertIn("can't have", p.said.cget("text"))
        p.rename("Homer/C.md", "D")
        self.assertEqual((p.note.name.box.get(), self.book.read("A.md").text), ("D", "[[D]] [[D]]"))

    def test_deleting_and_back(self):
        p = self.show(A="a", H__C="[[A]]", H__K__D="d")
        p.open("H/C.md")
        p.delete("H")
        self.assertEqual((p.note.path, self.rows(), p.desk.index.backlinks("A.md")), ("", ["A.md"], []))
        self.assertIn("in the trash", p.said.cget("text"))
        self.root.update()
        p.actions.winfo_children()[0].event_generate("<ButtonRelease-1>")
        self.assertEqual((sorted(self.rows()), len(p.desk.index.backlinks("A.md"))), (["A.md", "H"], 1))
        p.open("A.md")
        p.tree.choose("A.md")
        self.press(p.tree.tree, "<Delete>")
        self.assertEqual(p.note.path, "")
        w = notes_trash.NotesTrash(self.app, self.root, p.book, p._put_back)
        self.assertEqual([b.path for b in w.its.values()], ["A.md"])
        w.put_back()
        self.assertIn("A.md", self.rows())
        p.delete("A.md")
        w.fill()
        w.empty()
        self.assertEqual((w.its, len(self.asked)), ({}, 1))
        w.top.destroy()

    def test_menus(self):
        p = self.show(H__C="c")
        t = p.tree.tree
        x, y, w, h = t.bbox("H")
        t.event_generate("<ButtonPress-3>", x=x + 5, y=y + 5)
        self.menus[-1].click("New note in it")
        self.assertEqual(p.note.path, "H/Untitled.md")
        t.event_generate("<ButtonPress-3>", x=x + 5, y=y + 5)
        self.menus[-1].click("New folder in it")
        self.assertIn("H/New folder", self.rows())
        p.tree.end_rename()
        p._row_menu(NS(x_root=0, y_root=0), "H/C.md")
        self.menus[-1].click("Copy a link to it")
        self.assertEqual(self.copied[-1], "[[C]]")


class SearchTest(PageTest):
    def test_searching(self):
        p = self.show(A="one\n\n\nμῆνιν ἄειδε", H__B="two #x", C="#x/y")
        p.focus_search()
        p.search_for("μηνιν")
        self.assertEqual([f.path for f in p.found.its], ["A.md"])
        p.found.open(0)
        self.assertEqual(p.note.path, "A.md")
        self.assertTrue(p.note.view.t.tag_ranges("hit"))
        p.search_for("#")
        self.assertEqual(p.found.its, [("x", 2), ("x/y", 1)])
        p.found.open(1)
        self.assertEqual((typed(p.search), [f.path for f in p.found.its]), ("#x/y", ["C.md"]))
        p.search_for("nothing at all")
        self.assertIn("Nothing found", p.found.t.get("1.0", "end"))
        p.clear_search()
        self.root.update()
        self.assertTrue(p.tree.frame.winfo_ismapped())
        self.assertFalse(p.note.view.t.tag_ranges("hit"))


if __name__ == "__main__":
    unittest.main()
