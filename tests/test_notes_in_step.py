"""Your notes and graphs on two computers (notebook/in_step.py): made-up computers with a folder that both can see, and no
window. Beside a test for each thing that can happen, random computers do anything in any order, with files that arrive late and
rounds that break off half way, and in the end they must have the same, with nothing lost.

Run with:  python -m unittest tests.test_notes_in_step -v"""
import json
import os
import random
import shutil
import tempfile
import time
import unittest
import zlib
from unittest import mock

from scriptorium.notebook import in_step
from scriptorium.notebook.files import TRASH, NameProblem, Notebook
from scriptorium.notebook.in_step import FILES, LIST, NotesInStep, joined, key_of, sound


def graph(*words: str, copy: str = "") -> bytes:
    """A graph with a text for each word, and if `copy` says so, a card that keeps a copy of what it shows."""
    nodes = [{"id": w, "type": "text", "x": 0, "y": 0, "width": 90, "height": 40, "text": w} for w in words]
    if copy:
        nodes.append({"id": "card", "type": "text", "x": 0, "y": 90, "width": 90, "height": 40, "text": f"λόγος\n\n{copy}",
                      "scriptorium": {"kind": "app", "of": {"kind": "card", "id": 1, "front": "λόγος"}, "title": "λόγος"}})
    return json.dumps({"nodes": nodes, "edges": []}).encode()


class Computer:
    """One, with notes of its own."""

    def __init__(self, top: str, name: str):
        self.book = Notebook(os.path.join(top, name, "notes"))
        os.makedirs(self.book.folder)
        self.shared, self.me = os.path.join(top, "shared"), (f"id{name.lower()}", name)
        self.start()

    def start(self):
        """Scriptorium has been started again."""
        self.step = NotesInStep(self.book)

    def round(self, now: float | None = None):
        return self.step.round(self.shared, self.me, now)

    def write(self, path: str, text: str | bytes, when: float = 0.0):
        os.makedirs(os.path.dirname(self.book.full(path)), exist_ok=True)
        self.book.write(path, text.encode() if isinstance(text, str) else text)
        if when:
            os.utime(self.book.full(path), (when, when))

    def files(self) -> dict[str, bytes]:
        """{a path: what's in it}, with folders as "Folder/"."""
        out = {}
        for where, inner, names in os.walk(self.book.folder):
            inner[:] = [d for d in inner if not d.startswith(".")]
            for n in names:
                if not n.startswith("."):
                    path = os.path.join(where, n)
                    with open(path, "rb") as f:
                        out[os.path.relpath(path, self.book.folder).replace(os.sep, "/")] = f.read()
            for d in inner:
                out[os.path.relpath(os.path.join(where, d), self.book.folder).replace(os.sep, "/") + "/"] = b""
        return out

    def trash(self) -> set[bytes]:
        """What's in the files in the trash."""
        out = set()
        for where, _, names in os.walk(os.path.join(self.book.folder, TRASH)):
            for n in names:
                with open(os.path.join(where, n), "rb") as f:
                    out.add(f.read())
        return out


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.top = tmp.name
        os.mkdir(os.path.join(tmp.name, "shared"))
        self.a, self.b = Computer(tmp.name, "Desk"), Computer(tmp.name, "Laptop")

    def same(self, *these: Computer, rounds: int = 3) -> dict[str, bytes]:
        """Go round till they have the same. What that is."""
        these = these or (self.a, self.b)
        for _ in range(rounds):
            for c in these:
                self.assertEqual(c.round().failed, {})
        for c in these:
            self.assertEqual(c.files(), these[0].files())
            done = c.round()
            self.assertEqual((done.changed, done.twice, done.sent), (set(), [], False))
        return these[0].files()


class RoundTest(Case):
    def test_what_s_new_goes_to_the_other(self):
        self.a.write("Homer/Iliad 1.md", "μῆνις")
        self.a.write("Homer/Map.canvas", graph("x"))
        self.a.write("Homer/Map.ink", "ink")
        self.a.write("Pictures/p.png", b"\x89PNG\0")
        self.a.book.new_folder("", "Empty")
        self.b.write("Latin.md", "arma")
        its = self.same()
        self.assertEqual(set(its), {"Homer/", "Homer/Iliad 1.md", "Homer/Map.canvas", "Homer/Map.ink", "Pictures/", "Pictures/p.png",
                                    "Empty/", "Latin.md"})
        self.assertEqual(its["Homer/Map.ink"], b"ink")

    def test_changed_deleted_and_changed_back(self):
        self.a.write("x.md", "one")
        self.same()
        self.b.write("x.md", "two")
        self.assertEqual(self.same()["x.md"], b"two")
        self.a.book.delete("x.md")
        self.assertEqual(self.same(), {})
        self.assertIn(b"two", self.b.trash())                           # (it can be had back there too)
        self.a.book.restore(self.a.book.trashed()[0].id)
        self.assertEqual(self.same()["x.md"], b"two")

    def test_changed_on_both(self):
        self.a.write("Homer/x.md", "first")
        self.same()
        now = time.time()
        self.a.write("Homer/x.md", "at the desk", now + 10)
        self.b.write("Homer/x.md", "on the laptop, later", now + 20)
        self.a.round(now + 30)
        done = self.b.round(now + 40)
        (path, other, whose), = done.twice
        self.assertEqual((path, whose), ("Homer/x.md", "Desk"))
        self.assertRegex(other, r"^Homer/x \(Desk, \d{4}-\d\d-\d\d\)\.md$")
        its = self.same()
        self.assertEqual((its["Homer/x.md"], its[other], len(its)), (b"on the laptop, later", b"at the desk", 3))

    def test_the_same_change_on_both(self):
        for c in (self.a, self.b):
            c.write("x.md", "the same")
        self.assertEqual(self.same(), {"x.md": b"the same"})

    def test_changed_twice_in_a_day(self):
        """The versions that are put beside it never take each other's place."""
        now = time.time()
        for n in range(4):
            self.a.write("x.md", f"desk {n}", now + 10 * n)
            self.b.write("x.md", f"laptop {n}", now + 10 * n + 5)
            self.same()
        self.assertEqual(len(self.same()), 5)
        self.assertEqual(set(self.same().values()), {b"laptop 3", *(f"desk {n}".encode() for n in range(4))})

    def test_changed_on_one_and_deleted_on_the_other(self):
        self.a.write("x.md", "one")
        self.same()
        self.a.book.delete("x.md")
        self.b.write("x.md", "still wanted")
        self.assertEqual(self.same()["x.md"], b"still wanted")

    def test_a_folder_renamed_with_a_note_changed_in_it(self):
        for n in range(3):
            self.a.write(f"Old/{n}.md", f"note {n}")
        self.same()
        self.a.book.rename("Old", "New")
        self.b.write("Old/1.md", "changed meanwhile")
        its = self.same()
        self.assertEqual(its["New/0.md"], b"note 0")
        self.assertIn(b"changed meanwhile", its.values())
        self.assertEqual(self.b.trash(), set())                         # (what's only moved doesn't go through the trash)

    def test_a_folder_deleted_whole(self):
        for path in ("Old/1.md", "Old/2.md", "Old/In/3.md"):
            self.a.write(path, path)
        self.same()
        self.a.book.delete("Old")
        self.assertEqual(self.same(), {})
        its, = self.b.book.trashed()                                    # one thing in the trash, not four
        self.assertEqual((its.path, its.folder), ("Old", True))
        self.a.write("Old/new.md", "again")                             # and something new in a folder of that name
        self.assertEqual(self.same(), {"Old/": b"", "Old/new.md": b"again"})

    def test_a_folder_deleted_with_something_new_in_it(self):
        self.a.write("Old/1.md", "one")
        self.same()
        self.a.book.delete("Old")
        self.b.write("Old/2.md", "new")
        self.assertEqual(self.same(), {"Old/": b"", "Old/2.md": b"new"})

    def test_only_the_capitals_changed(self):
        self.a.write("homer/iliad.md", "x")
        self.same()
        self.a.book.rename("homer/iliad.md", "Iliad")
        self.a.book.rename("homer", "Homer")
        self.assertEqual(self.same(), {"Homer/": b"", "Homer/Iliad.md": b"x"})
        self.assertEqual((self.a.trash(), self.b.trash()), (set(), set()))

    def test_a_graph_that_only_keeps_other_copies(self):
        """A graph that was looked at on both has another copy of a card's level on each: that's no change of yours."""
        self.a.write("Map.canvas", graph("a"))
        self.same()
        now = time.time()
        self.a.write("Map.canvas", graph("a", copy="● New"), now + 1)
        self.b.write("Map.canvas", graph("a", copy="● Known"), now + 2)
        self.assertEqual(set(self.same()), {"Map.canvas"})
        self.a.write("Map.canvas", graph("a", "b", copy="● New"), now + 3)
        self.b.write("Map.canvas", graph("a", "c", copy="● Known"), now + 4)
        self.assertEqual(len(self.same()), 2)                           # but this is

    def test_three_computers(self):
        c = Computer(self.top, "Tablet")
        self.a.write("x.md", "one")
        self.same(self.a, self.b, c)
        now = time.time()
        for n, computer in enumerate((self.a, self.b, c)):
            computer.write("x.md", f"from {n}", now + n)
        its = self.same(self.a, self.b, c, rounds=4)
        self.assertEqual((its["x.md"], set(its.values())), (b"from 2", {b"from 0", b"from 1", b"from 2"}))


class ScriptsTest(Case):
    def test_they_go_along(self):
        """Also one that hasn't been allowed, which isn't allowed on the other computer either, until it is on one."""
        self.a.write("Scripts/One.lua", "-- μῆνις")
        self.a.write("Scripts/Theirs.lua-off", "x")
        self.assertEqual(self.same(), {"Scripts/": b"", "Scripts/One.lua": "-- μῆνις".encode(), "Scripts/Theirs.lua-off": b"x"} | {
            "Scripts/": self.same()["Scripts/"]})
        os.rename(self.b.book.full("Scripts/Theirs.lua-off"), self.b.book.full("Scripts/Theirs.lua"))
        self.assertEqual({k for k in self.same() if not k.endswith("/")}, {"Scripts/One.lua", "Scripts/Theirs.lua"})

    def test_changed_on_both(self):
        self.a.write("Scripts/One.lua", "-- a")
        self.same()
        self.a.write("Scripts/One.lua", "-- from the desk")
        self.b.write("Scripts/One.lua", "-- from the laptop")
        its = {k: v for k, v in self.same().items() if not k.endswith("/")}
        self.assertEqual(set(its.values()), {b"-- from the desk", b"-- from the laptop"})
        self.assertTrue(all(k.endswith(".lua") for k in its), its)


class NothingLostTest(Case):
    def test_what_s_known_is_lost(self):
        """The file that says what was there is gone: it's as if for the first time, and nothing is."""
        self.a.write("x.md", "one")
        self.a.write("y.md", "two")
        self.same()
        os.remove(self.a.step.known)
        self.a.start()
        self.a.write("x.md", "three")
        self.assertEqual(self.same(), {"x.md": b"three", "y.md": b"two"})

    def test_all_the_notes_are_gone(self):
        """A notes folder that's empty, though nothing was put in the trash, is no wish to delete everything everywhere."""
        self.a.write("Homer/x.md", "one")
        self.a.write("y.md", "two")
        self.same()
        shutil.rmtree(self.a.book.folder)
        self.a.start()
        self.a.round()
        self.assertEqual(len(self.a.files()), 3)
        self.assertEqual(len(self.same()), 3)

    def test_what_s_being_written_meanwhile(self):
        """A note is saved in the app while a round is under way: it's left for the next one."""
        self.a.write("x.md", "one")
        self.same()
        self.b.write("x.md", "two")
        self.b.round()
        real = self.a.step._join

        def join(*args):
            self.a.write("x.md", "just typed")
            return real(*args)
        with mock.patch.object(self.a.step, "_join", join):
            self.a.round()
        self.assertEqual(self.a.files()["x.md"], b"just typed")
        self.assertEqual(set(self.same().values()), {b"two", b"just typed"})

    def test_not_everything_has_arrived(self):
        self.a.write("x.md", "one")
        self.a.write("y.md", "two")
        self.a.round()
        files = os.path.join(self.a.shared, "Desk-iddesk", FILES)
        its = sorted(os.listdir(files))
        away = os.path.join(self.top, "away")
        os.rename(os.path.join(files, its[0]), away)
        with open(os.path.join(files, its[1]), "rb") as f:
            data = f.read()
        with open(os.path.join(files, its[1]), "wb") as f:
            f.write(data[:5])                                          # (half of it)
        done = self.b.round()
        self.assertEqual((done.missing, self.b.files()), (2, {}))
        os.rename(away, os.path.join(files, its[0]))
        with open(os.path.join(files, its[1]), "wb") as f:
            f.write(data)
        self.assertEqual(self.same(), {"x.md": b"one", "y.md": b"two"})

    def test_a_list_that_s_half_there(self):
        self.a.write("x.md", "one")
        self.a.round()
        path = os.path.join(self.a.shared, "Desk-iddesk", LIST)
        with open(path, "rb") as f:
            data = f.read()
        with open(path, "wb") as f:
            f.write(data[:20])
        done = self.b.round()
        self.assertEqual((done.waiting, self.b.files()), (["Desk"], {}))

    def test_a_newer_scriptorium(self):
        self.a.write("x.md", "one")
        self.a.round()
        with open(os.path.join(self.a.shared, "Desk-iddesk", LIST), "wb") as f:
            f.write(zlib.compress(json.dumps({"format": 99, "name": "Desk"}).encode()))
        self.assertEqual(self.b.round().newer, ["Desk"])

    def test_too_large(self):
        self.a.write("x.md", "one")
        self.same()
        with mock.patch.object(in_step, "LARGEST", 10):
            self.a.write("film.mp4", b"0" * 11)
            self.a.write("x.md", "it has grown")
            done = self.a.round()
            self.assertEqual((sorted(done.large), done.failed), (["film.mp4", "x.md"], {}))
            self.b.write("x.md", "two")
            self.b.round()
            self.a.round()
            self.assertEqual(self.a.files()["x.md"], b"it has grown")       # (nothing takes its place)
        self.assertEqual(set(self.same().values()), {b"0" * 11, b"it has grown", b"two"})

    def test_a_folder_that_can_t_be_looked_at(self):
        """What can't be seen isn't taken for deleted."""
        self.a.write("Homer/x.md", "one")
        self.same()
        real = os.scandir

        def scandir(path):
            if str(path).endswith("Homer"):
                raise PermissionError(13, "no")
            return real(path)
        with mock.patch.object(in_step.os, "scandir", scandir), self.assertRaises(OSError):
            self.a.round()
        self.assertEqual(len(self.same()), 2)


class StrangerTest(Case):
    """What's in the folder needn't be what a Scriptorium wrote."""

    def test_records(self):
        ok = {"v": {"id": 5}, "p": "Homer/x.md", "s": "0" * 64}
        self.assertTrue(sound("homer/x.md", ok, self.a.book))
        self.assertTrue(sound("homer/", {"v": {"id": 5}, "p": "Homer", "d": 1}, self.a.book))
        self.assertTrue(sound("homer/x.md", {"v": {"id": 5}, "p": "Homer/x.md", "x": 1}, self.a.book))
        for key, change in (("../x.md", {"p": "../x.md"}), ("c:/x.md", {"p": "C:/x.md"}), (".git/x", {"p": ".git/x"}), ("a//b", {"p": "a//b"}),
                            ("homer/y.md", {}), ("homer/x.md", {"s": "../../x"}), ("homer/x.md", {"i": 5}), ("homer/x.md", {"v": {}}),
                            ("homer/x.md", {"v": {"id": "5"}}), ("homer/x.md", {"v": {"id": True}}), ("homer/x.md", {"p": None}),
                            ("x.", {"p": "x."}), ("a /b", {"p": "a /b"}), ("a\\b", {"p": "a\\b"}), ("", {"p": ""})):
            self.assertFalse(sound(key, ok | change, self.a.book), change)
        for rec in (None, 5, [], "x", {}):
            self.assertFalse(sound("x", rec, self.a.book))

    def test_nonsense_in_the_folder(self):
        self.a.write("x.md", "one")
        self.a.round()
        path = os.path.join(self.a.shared, "Desk-iddesk", LIST)
        rng = random.Random(3)
        with open(path, "rb") as f:
            its = json.loads(zlib.decompress(f.read()))
        junk = (None, 5, "", "x" * 3000, [], {}, {"id": 1}, True, -1, 2 ** 70, "..", "C:\\x")
        for _ in range(300):
            bad = json.loads(json.dumps(its))
            for _ in range(rng.randint(1, 3)):
                at = rng.choice((bad, bad["notes"] if isinstance(bad.get("notes"), dict) else bad,
                                 (bad["notes"] if isinstance(bad.get("notes"), dict) else {}).get("x.md") or bad))
                at = at if isinstance(at, dict) else bad
                at[rng.choice([*at, "p", "s", "v", "../y.md"])] = rng.choice(junk)
            with open(path, "wb") as f:
                f.write(zlib.compress(json.dumps(bad).encode()))
            self.b.round()
        self.assertLessEqual(set(os.listdir(os.path.join(self.top, "Laptop"))), {"notes", "notes-in-step.json"})


class JoinTest(unittest.TestCase):
    def test_the_order_doesn_t_matter(self):
        """Whichever of two is taken first, or of three, the same comes of it."""
        rng = random.Random(5)

        def some() -> dict:
            v = {who: rng.randrange(1, 4) for who in rng.sample("abc", rng.randint(1, 3))}
            return rng.choice(({"x": 1}, {"s": rng.choice("ST")}, {"s": "S", "i": "I"})) | {"p": rng.choice(("x.md", "X.md")), "v": v}
        for _ in range(4000):
            a, b, c = some(), some(), some()
            self.assertEqual(joined(a, b), joined(b, a))
            self.assertEqual(joined(a, a), (a, None))
            both = joined(a, b)[0]
            self.assertEqual(joined(both, b)[0], both)
            left, right = joined(both, c)[0], joined(a, joined(b, c)[0])[0]
            self.assertEqual(left["v"], right["v"])

    def test_names(self):
        self.assertEqual(key_of("Homer/Λόγος.md"), key_of("homer/λόγοσ.md"))
        self.assertNotEqual(key_of("Homer"), key_of("Homer", True))


class RandomTest(unittest.TestCase):
    """Two or three computers do anything, in any order."""
    NAMES = ("Homer", "homer notes", "Iliad 1", "λόγος", "Map", "x", "Essay", "Ab")

    def act(self, rng: random.Random, c: Computer, n: int):
        b, its = c.book, c.book.walk()
        files, folders = [e.path for e in its if not e.folder], ["", *(e.path for e in its if e.folder)]
        k, text = rng.random(), f"text {n} from {c.me[1]}"
        try:
            if k < .3 or not files:
                if rng.random() < .3:
                    path = b.new_note(rng.choice(folders), rng.choice(self.NAMES), graph(text).decode(), ".canvas")
                    if rng.random() < .5:
                        b.write(path[:-7] + ".ink", f"ink {n}".encode())
                else:
                    b.new_note(rng.choice(folders), rng.choice(self.NAMES), text)
            elif k < .62:
                path = rng.choice(files)
                b.write(path, graph(text) if path.endswith(".canvas") else text.encode())
            elif k < .72:
                b.rename(rng.choice(files), rng.choice(self.NAMES))
            elif k < .8:
                b.move(rng.choice(files), rng.choice(folders))
            elif k < .88:
                b.new_folder(rng.choice(folders), rng.choice(self.NAMES))
            elif k < .93 and len(folders) > 1:
                b.rename(rng.choice(folders[1:]), rng.choice(self.NAMES))
            else:
                b.delete(rng.choice(files if k > .96 or len(folders) < 2 else folders[1:]))
        except NameProblem:
            pass

    def go_round(self, rng: random.Random, c: Computer, shared: str):
        """A round, with files that haven't arrived, or that breaks off half way."""
        how, hidden, left = rng.random(), [], [rng.randrange(5)]
        if how < .2:
            for where, _, names in os.walk(shared):
                for n in names:
                    if c.me[0] not in where and rng.random() < .4:
                        os.rename(os.path.join(where, n), os.path.join(where, n + ".late"))
                        hidden.append(os.path.join(where, n))

        def breaks(do):
            def its(*args):
                left[0] -= 1
                if left[0] < 0:
                    raise RuntimeError("it broke off")
                return do(*args)
            return its
        parts = {name: breaks(getattr(c.book, name)) for name in ("write", "move_to", "delete")} if .2 <= how < .4 else {}
        try:
            with mock.patch.multiple(c.book, **parts) if parts else mock.MagicMock():
                self.assertEqual(c.round().failed, {})
        except RuntimeError:
            pass
        for path in hidden:
            os.rename(path + ".late", path)

    def test_random_computers(self):
        for seed in range(14):
            with self.subTest(seed), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as top:
                rng = random.Random(seed)
                os.mkdir(os.path.join(top, "shared"))
                these = [Computer(top, name) for name in ("Desk", "Laptop", "Tablet")[:rng.choice((2, 2, 3))]]
                written, replaced = set(), set()
                for n in range(24):
                    c = rng.choice(these)
                    for k in range(rng.choice((1, 1, 2, 4))):
                        before = c.files()
                        self.act(rng, c, 10 * n + k)
                        after = c.files()
                        written |= set(after.values())
                        replaced |= {text for path, text in before.items() if after.get(path) != text}
                    if rng.random() < .55:
                        self.go_round(rng, rng.choice(these), os.path.join(top, "shared"))
                for _ in range(4):
                    for c in these:
                        c.round()
                for c in these:
                    self.assertEqual(c.files(), these[0].files())
                left = set(these[0].files().values()).union(*(c.trash() for c in these))
                self.assertEqual(written - replaced - left - {b""}, set())


if __name__ == "__main__":
    unittest.main()
