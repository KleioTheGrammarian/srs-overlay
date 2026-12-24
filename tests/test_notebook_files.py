"""Notes as files (notebook/files.py): saving, what other programs change, names, moving, and the trash."""
import os
import random
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook import files
from scriptorium.notebook.files import NameProblem, Notebook, clean_name, title


class InAFolder(unittest.TestCase):
    """Each test has a notebook in a folder of its own."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="notebook-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.book = Notebook(os.path.join(self.dir, "notes"))

    def paths(self) -> list[str]:
        """Every note and folder there is, a folder with a / after it."""
        return [e.path + "/" * e.folder for e in self.book.walk()]

    def raw(self, path: str) -> bytes:
        """What's in the file."""
        with open(self.book.full(path), "rb") as f:
            return f.read()

    def outside(self, path: str, data: bytes):
        """Another program writes a file, a while later."""
        full = self.book.full(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)
        later = os.stat(full).st_mtime + 5
        os.utime(full, (later, later))


class SavingTest(InAFolder):
    def test_there_and_back(self):
        self.assertEqual(self.book.walk(), [])          # (there's no folder yet)
        path = self.book.new_note("", "Μῆνις", "a\n")
        self.assertEqual(path, "Μῆνις.md")
        page = self.book.read(path)
        self.assertEqual((page.text, page.sound), ("a\n", True))
        saved = self.book.save(path, "a\nμῆνιν ἄειδε\n", page)
        self.assertEqual(saved.other, "")
        self.assertEqual(self.raw(path).decode(), "a\nμῆνιν ἄειδε\n")
        self.assertEqual(self.book.read(path), saved.page)
        self.assertEqual(os.listdir(self.book.folder), ["Μῆνις.md"])        # nothing's left over

    def test_line_ends_and_mark_stay(self):
        self.outside("a.md", b"\xef\xbb\xbfone\r\ntwo\r\n")
        page = self.book.read("a.md")
        self.assertEqual(page.text, "one\ntwo\n")
        self.book.save("a.md", "one\ntwo\nthree\n", page)
        self.assertEqual(self.raw("a.md"), b"\xef\xbb\xbfone\r\ntwo\r\nthree\r\n")

    def test_not_text(self):
        self.outside("a.md", b"caf\xe9 \x00")
        page = self.book.read("a.md")
        self.assertFalse(page.sound)
        with self.assertRaises(NameProblem):
            self.book.save("a.md", "x", page)
        self.assertEqual(self.raw("a.md"), b"caf\xe9 \x00")

    def test_changed_by_another_program(self):
        path = self.book.new_note("Homer", "Il", "mine")
        page = self.book.read(path)
        self.outside(path, b"theirs")
        saved = self.book.save(path, "mine too", page)
        self.assertEqual(self.raw(path), b"mine too")
        self.assertRegex(saved.other, r"^Homer/Il \(changed elsewhere \d{4}-\d\d-\d\d \d\d\.\d\d\)\.md$")
        self.assertEqual(self.raw(saved.other), b"theirs")
        self.assertEqual(self.book.save(path, "again", saved.page).other, "")

    def test_touched_but_not_changed(self):
        path = self.book.new_note("", "a", "one\ntwo")
        page = self.book.read(path)
        self.outside(path, b"one\r\ntwo")               # (another program's line ends don't make it another note)
        self.assertEqual(self.book.save(path, "three", page).other, "")
        self.outside(path, b"four")
        self.assertEqual(self.book.save(path, "four", page).other, "")      # they wrote what we're writing
        self.assertEqual(self.paths(), ["a.md"])

    def test_deleted_by_another_program(self):
        path = self.book.new_note("In here", "a", "one")
        page = self.book.read(path)
        shutil.rmtree(self.book.full("In here"))
        self.assertEqual(self.book.save(path, "two", page).other, "")
        self.assertEqual(self.raw(path), b"two")

    def test_made_by_another_program_meanwhile(self):
        self.outside("a.md", b"theirs")
        saved = self.book.save("a.md", "mine")
        self.assertEqual(self.raw(saved.other), b"theirs")

    def test_stopped_while_saving(self):
        path = self.book.new_note("", "a", "the one from before")
        page = self.book.read(path)
        for at in ("fsync", "replace"):
            with mock.patch.object(files.os, at, side_effect=OSError("stopped")), self.assertRaises(OSError):
                self.book.save(path, "half of", page)
            self.assertEqual(self.raw(path), b"the one from before")
            self.assertEqual(self.paths(), ["a.md"])

    def test_what_a_cut_short_save_left(self):
        path = self.book.new_note("H", "a", "one")
        for name in (".a.md", ".other.part"):
            self.outside(f"H/{name}{files.PART if name == '.a.md' else ''}", b"hal")
        self.book.tidy()
        self.assertEqual(len(os.listdir(self.book.full("H"))), 3)          # it may be being written now
        self.book.tidy(-60)
        self.assertEqual(sorted(os.listdir(self.book.full("H"))), [".other.part", "a.md"])
        self.assertEqual(self.raw(path), b"one")

    def test_a_file_in_use_is_tried_again(self):
        path = self.book.new_note("", "a", "one")
        real, calls = os.replace, []

        def busy(*args):
            calls.append(args)
            if len(calls) < 3:
                raise PermissionError
            real(*args)
        with mock.patch.object(files.os, "replace", busy), mock.patch.object(files.time, "sleep"):
            self.book.save(path, "two", self.book.read(path))
        self.assertEqual((self.raw(path), len(calls)), (b"two", 3))


class NamesTest(InAFolder):
    def test_clean_name(self):
        self.assertEqual(clean_name("  Iliad \n 1 "), "Iliad 1")
        self.assertEqual(clean_name("ἄ"), "ἄ")
        for bad in ("", "  ", "a/b", "a\\b", "a:b", "what?", "[a]", "a#b", "a|b", ".hidden", "a.", "CON", "com1.txt",
                    "x" * 121):
            with self.subTest(bad), self.assertRaises(NameProblem):
                clean_name(bad)

    def test_title(self):
        self.assertEqual([title(p) for p in ("a/Iliad 1.md", "B.MD", "a.b", "")], ["Iliad 1", "B", "a.b", ""])

    def test_numbered(self):
        got = [self.book.new_note(), self.book.new_note(), self.book.new_note("", "untitled")]
        self.assertEqual(got, ["Untitled.md", "Untitled 2.md", "untitled 3.md"])
        self.assertEqual([self.book.new_folder(), self.book.new_folder()], ["New folder", "New folder 2"])

    def test_graphs(self):
        """A graph is kept as a note is, and keeps its ending."""
        a, b = self.book.new_note("", "Il", "x"), self.book.new_note("", "Il", "{}", files.GRAPH)
        self.assertEqual((a, b, self.book.new_note("", "Il", "{}", files.GRAPH)), ("Il.md", "Il.canvas", "Il 2.canvas"))
        self.assertEqual([(e.path, e.name, e.graph) for e in self.book.walk()],
                         [("Il.md", "Il", False), ("Il.canvas", "Il", True), ("Il 2.canvas", "Il 2", True)])
        self.assertEqual(self.book.rename(b, "Od"), "Od.canvas")
        page = self.book.read("Od.canvas")
        self.outside("Od.canvas", b'{"a":1}')
        self.assertRegex(self.book.save("Od.canvas", "{}\n", page).other, r"^Od \(changed elsewhere .*\)\.canvas$")

    def test_no_way_out(self):
        for bad in ("../a.md", "a/../../b", "/etc", "C:/x", "a//b", "a\\..\\b", "."):
            with self.subTest(bad), self.assertRaises(NameProblem):
                self.book.full(bad)

    def test_order(self):
        for name in ("Book 10", "book 2", "Alpha"):
            self.book.new_note("", name)
        self.book.new_folder("", "Zeta")
        self.outside(".obsidian/x.md", b"")
        self.outside("picture.png", b"")
        self.assertEqual(self.paths(), ["Zeta/", "Alpha.md", "book 2.md", "Book 10.md"])


class MovingTest(InAFolder):
    def test_rename(self):
        path = self.book.new_note("H", "iliad", "x")
        path = self.book.rename(path, "Iliad")          # only its capitals
        self.assertEqual(self.paths(), ["H/", "H/Iliad.md"])
        self.book.new_note("H", "Odyssey")
        with self.assertRaisesRegex(NameProblem, "already"):
            self.book.rename(path, "ODYSSEY")
        self.assertEqual(self.book.rename("H", "Homer"), "Homer")
        self.assertEqual(self.paths(), ["Homer/", "Homer/Iliad.md", "Homer/Odyssey.md"])

    def test_move(self):
        a, b = self.book.new_note("", "a", "1"), self.book.new_note("X/Y", "a", "2")
        self.assertEqual(self.book.move(a, "X/Y"), "X/Y/a 2.md")
        self.assertEqual((self.raw(b), self.raw("X/Y/a 2.md")), (b"2", b"1"))
        self.assertEqual(self.book.move("X/Y", ""), "Y")
        for into in ("Y", "Y/Z"):
            with self.assertRaises(NameProblem):
                self.book.move("Y", into)
        self.assertEqual(self.book.move("Y", ""), "Y")
        self.assertEqual(self.paths(), ["X/", "Y/", "Y/a.md", "Y/a 2.md"])


class TrashTest(InAFolder):
    def test_there_and_back(self):
        path = self.book.new_note("Homer/Books", "Il 1", "x")
        self.book.new_note("Homer/Books", "Il 2", "y")
        note = self.book.delete(path, 1_000_000_000)
        folder = self.book.delete("Homer", 1_000_000_000)
        self.assertEqual(self.paths(), [])
        self.assertEqual({(b.id, b.path, b.folder, b.when) for b in self.book.trashed()},
                         {(note, path, False, 1e9), (folder, "Homer", True, 1e9)})
        self.assertEqual(self.book.restore(note), path)
        self.assertEqual(self.book.restore(folder), "Homer 2")
        self.assertEqual(self.paths(), ["Homer/", "Homer/Books/", "Homer/Books/Il 1.md",
                                        "Homer 2/", "Homer 2/Books/", "Homer 2/Books/Il 2.md"])
        self.assertEqual(self.book.trashed(), [])

    def test_name_taken_since(self):
        first = self.book.delete(self.book.new_note("A", "n", "1"))
        os.rmdir(self.book.full("A"))
        self.outside("A", b"a file with the folder's name")
        self.assertEqual(self.book.restore(first), "n.md")
        second = self.book.delete("n.md")
        self.book.new_note("", "N", "2")
        self.assertEqual(self.book.restore(second), "n 2.md")

    def test_another_programs_trash(self):
        self.outside("x.md", b"1")
        os.makedirs(os.path.join(self.book.folder, ".trash"))
        os.rename(self.book.full("x.md"), os.path.join(self.book.folder, ".trash", "x.md"))
        [it] = self.book.trashed()
        self.assertEqual((it.path, it.folder), ("x.md", False))
        self.assertEqual(self.book.restore(it.id), "x.md")

    def test_empty(self):
        self.book.empty_trash()                         # there's none yet
        self.book.delete(self.book.new_note("", "a"))
        self.book.delete(self.book.new_folder("", "b"))
        self.book.new_note("", "kept")
        self.book.empty_trash()
        self.assertEqual((self.book.trashed(), self.paths()), ([], ["kept.md"]))


class AnythingTest(InAFolder):
    def test_nothing_is_ever_lost(self):
        """A thousand changes, one after another, of every kind: every text that was ever saved last is still there."""
        rng = random.Random(7)
        texts: dict[str, str] = {}                      # path: what's in it
        binned: dict[str, dict[str, str]] = {}          # id: {what it was, from the folder it's in: its text}
        names = ["a", "B", "ζ", "Ζ", "Il 1", "b", "A 2"]

        def under(path):
            return [p for p in texts if files.inside(p, path)]

        def moved(old, new):
            for p in under(old):
                texts[new + p[len(old):]] = texts.pop(p)
        for step in range(1000):
            there = self.book.walk()
            folders = [""] + [e.path for e in there if e.folder]
            notes = [e.path for e in there if not e.folder]
            do = rng.choice(["note", "note", "folder", "save", "save", "rename", "move", "move", "delete", "restore"])
            if do == "note":
                text = f"{step}\n"
                texts[self.book.new_note(rng.choice(folders), rng.choice(names), text)] = text
            elif do == "folder" and len(folders) < 12:
                self.book.new_folder(rng.choice(folders), rng.choice(names))
            elif do == "save" and notes:
                path = rng.choice(notes)
                texts[path] = f"saved {step}"
                self.book.save(path, texts[path], self.book.read(path))
            elif there:
                path = rng.choice(there).path
                try:
                    if do == "rename":
                        moved(path, self.book.rename(path, rng.choice(names)))
                    elif do == "move":
                        moved(path, self.book.move(path, rng.choice(folders)))
                    elif do == "delete" and rng.random() < .5:
                        kept = {p[len(path):]: texts[p] for p in under(path)}
                        binned[self.book.delete(path)] = kept
                        for p in under(path):
                            del texts[p]
                    elif do == "restore" and binned:
                        its = rng.choice(list(binned))
                        path = self.book.restore(its)
                        texts |= {path + rest: text for rest, text in binned.pop(its).items()}
                except NameProblem:
                    pass
            self.assertEqual({e.path for e in self.book.walk() if not e.folder}, set(texts), do)
        self.assertEqual({p: self.book.read(p).text for p in texts}, texts)
        self.assertEqual({b.id for b in self.book.trashed()}, set(binned))
        self.assertGreater(len(texts), 20)


if __name__ == "__main__":
    unittest.main()
