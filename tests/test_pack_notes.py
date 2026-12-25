"""Notes and graphs in class packs (notebook/packing.py, core/pack.py): what goes with them, where they come in somebody else's
notes, and that nothing about whoever made the pack is in it.

Run with:  python -m unittest tests.test_pack_notes -v"""
import json
import os
import random
import tempfile
import unittest
import zipfile

from scriptorium.core import pack
from scriptorium.core.pack import BadPack, Pack, can_go
from scriptorium.core.store import Store
from scriptorium.notebook import graph, packing
from scriptorium.notebook.files import Notebook
from scriptorium.notebook.graph import APP, FILE, NOTE, TEXT, Graph, Node
from scriptorium.notebook.scripts import Shelf
from tests.test_cutouts import png


def a_graph(*nodes: Node) -> str:
    g = Graph()
    g.change(nodes)
    return g.dump()


def node(i: str, kind: str, text: str, **more) -> Node:
    return Node(i, kind, 0.0, 0.0, 200.0, 100.0, text, **more)


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.top, self.path = tmp.name, os.path.join(tmp.name, "class.scriptorium")
        self.teacher, self.student = (Notebook(os.path.join(tmp.name, who, "notes")) for who in ("teacher", "student"))
        self.store = Store(os.path.join(tmp.name, "cards.db"))
        self.addCleanup(self.store.db.close)

    def write(self, path: str, text: str | bytes, book: Notebook | None = None):
        book = book or self.teacher
        os.makedirs(os.path.dirname(book.full(path)), exist_ok=True)
        book.write(path, text if isinstance(text, bytes) else text.encode())

    def make(self, *paths: str, name: str = "Greek: 101") -> Pack:
        """The teacher puts these in a pack, and this is what's read from the file."""
        its = Pack(name)
        self.left = packing.gather(self.teacher, paths, its)
        pack.save(its, self.path)
        return pack.read(self.path)

    def there(self) -> dict[str, str]:
        """The student's notes and graphs."""
        return {e.path: self.student.read(e.path).text for e in self.student.walk() if not e.folder}


class PackTest(Case):
    def test_what_goes_in_and_where_it_comes(self):
        self.write("Homer/Iliad 1.md", "See [[Words]] and ![[anger.png]] and ![](../Pictures/map%20one.png), not ![](https://x.org/a.png)")
        self.write("Homer/Words.md", "μῆνις")
        self.write("Homer/Not this.md", "private")
        self.write("Pictures/anger.png", png(30, 20))
        self.write("Pictures/map one.png", png(31, 20))
        self.write("Pictures/other.png", png(32, 20))
        self.write("Homer/Map.canvas", a_graph(node("a", NOTE, "Homer/Words.md"), node("b", FILE, "Pictures/anger.png"),
                                              node("c", TEXT, "on [[Iliad 1]]"), node("d", NOTE, "Homer/Not this.md")))
        self.write("Homer/Map.ink", '{"strokes": []}')
        its = self.make("Homer/Iliad 1.md", "Homer/Words.md", "Homer/Map.canvas")
        self.assertEqual((sorted(its.shown), self.left), (["Pictures/anger.png", "Pictures/map one.png"], []))
        self.assertEqual(packing.look(its, self.student, self.store), (3, 0))
        got = packing.bring_in(its, self.student, self.store)
        self.assertEqual(got, ["Greek 101/Homer/Iliad 1.md", "Greek 101/Homer/Words.md", "Greek 101/Homer/Map.canvas"])
        self.assertEqual(set(self.there()), set(got))
        self.assertEqual(self.there()["Greek 101/Homer/Iliad 1.md"], self.teacher.read("Homer/Iliad 1.md").text)
        g = graph.read(self.there()["Greek 101/Homer/Map.canvas"])
        self.assertEqual([g.nodes[i].text for i in "abc"], ["Greek 101/Homer/Words.md", "Greek 101/Pictures/anger.png", "on [[Iliad 1]]"])
        self.assertEqual(self.student.read_ink("Greek 101/Homer/Map.canvas").text, '{"strokes": []}')
        others = self.student.other_files()
        for target in ("anger.png", "../Pictures/map one.png"):
            self.assertIsNotNone(self.student.beside(target, "Greek 101/Homer/Iliad 1.md", others), target)

    def test_once_is_enough(self):
        self.write("a.md", "one")
        self.write("b.md", "two")
        self.write("c.md", "three")
        its = self.make("a.md", "b.md", "c.md")
        packing.bring_in(its, self.student, self.store)
        self.write("Greek 101/a.md", "the student's own by now", self.student)
        self.student.delete("Greek 101/b.md")
        before = self.there()
        self.assertEqual(packing.look(its, self.student, self.store), (0, 3))
        self.assertEqual(packing.bring_in(its, self.student, self.store), [])
        self.assertEqual(self.there(), before)
        self.write("a.md", "one, put right by the teacher")              # another pack, with one note changed
        its = self.make("a.md", "b.md", "c.md")
        self.assertEqual(packing.bring_in(its, self.student, self.store), ["Greek 101/a 2.md"])
        self.assertEqual(self.there()["Greek 101/a.md"], "the student's own by now")

    def test_a_name_that_s_taken(self):
        """The folder was there already, with other things of the same names in it: the pack's links lead to its own."""
        self.write("Words.md", "the teacher's")
        self.write("Pictures/p.png", png(30, 20))
        self.write("Map.canvas", a_graph(node("a", NOTE, "Words.md"), node("b", FILE, "Pictures/p.png")))
        self.write("x.md", "[[Words]] ![[p.png]] [w](Words.md) ![p](Pictures/p.png)")
        self.write("Greek 101/Words.md", "the student's", self.student)
        self.write("Greek 101/Pictures/p.png", png(99, 20), self.student)
        packing.bring_in(self.make("Words.md", "Map.canvas", "x.md"), self.student, self.store)
        its = self.there()
        self.assertEqual((its["Greek 101/Words.md"], its["Greek 101/Words 2.md"]), ("the student's", "the teacher's"))
        self.assertEqual(its["Greek 101/x.md"], "[[Words 2]] ![[p 2.png]] [w](Words%202.md) ![p](Pictures/p%202.png)")
        g = graph.read(its["Greek 101/Map.canvas"])
        self.assertEqual([n.text for n in g.nodes.values()], ["Greek 101/Words 2.md", "Greek 101/Pictures/p 2.png"])

    def test_nothing_about_you(self):
        level = "## λόγος\n\n● Known  ·  in 40 days"
        self.write("Map.canvas", a_graph(
            node("card", APP, level, title="", of={"kind": "card", "id": 5, "uid": "ab", "front": "λόγος"}),
            node("stats", APP, "1,234 words learned", title="Words learned", of={"kind": "stats", "which": "learned"}),
            node("list", APP, "|  | Word |\n| --- | --- |\n| ● | λόγος |", title="Mine", of={"kind": "words", "deck": "Mine"}),
            node("exercise", APP, "The question", title="x", of={"kind": "exercise", "id": "c1", "answer": "what I wrote"}),
            node("mine", TEXT, "● a dot of my own")))
        self.make("Map.canvas")
        with zipfile.ZipFile(self.path) as z:
            said = z.read("pack.json").decode()
        for gone in ("Known", "40 days", "1,234", "what I wrote", "| ● |"):
            self.assertNotIn(gone, said)
        for stays in ("λόγος", "The question", "● a dot of my own"):
            self.assertIn(stays, said)

    def test_what_can_t_go_in(self):
        self.write("x.md", "![[film.gif]] ![[huge.png]] ![[gone.png]]")
        self.write("film.gif", b"GIF89a....")
        self.write("huge.png", png(30, 20) + b"\0" * pack.MOST_PICTURE)
        self.write("odd.md", b"\xff\xfe\0\0")
        self.make("x.md", "odd.md", "not there.md")
        self.assertEqual(sorted(self.left), ["film.gif", "huge.png", "odd.md"])

    def test_the_folder_s_name(self):
        for name, folder in (("Greek: 101", "Greek 101"), ("..", "Class pack"), ("", "Class pack"), ("con", "Class pack"),
                             ("a/b\\c", "a b c"), ("x" * 300, "x" * 80), ("Λατινικά?", "Λατινικά")):
            self.assertEqual(packing.folder_of(Pack(name)), folder)


class StrangerTest(Case):
    """A pack comes from somebody else."""

    def test_paths(self):
        for path in ("x.md", "Homer/Iliad 1.md", "λόγος/x.canvas", "a.b.md"):
            self.assertTrue(can_go(path), path)
        for path in ("../x.md", "a/../../x.md", "/x.md", "C:/x.md", "a\\x.md", ".trash/x.md", "a//x.md", "a/", "", "x.exe", "x.md.exe", "con.md",
                     "a/aux/x.md", "a /x.md", "a./x.md", " x.md", "x\0.md", "x" * 200 + ".md", "a/" * 400 + "x.md", "x\n.md"):
            self.assertFalse(can_go(path), path)

    def test_things_that_aren_t_right(self):
        self.write("x.md", "one")
        self.write("p.png", png(30, 20))
        self.write("y.md", "![[p.png]]")
        self.make("x.md", "y.md")
        with zipfile.ZipFile(self.path) as z:
            its, picture = json.loads(z.read("pack.json")), next(n for n in z.namelist() if n.startswith("pictures/"))
            data = z.read(picture)

        def read(change) -> Pack:
            bad = json.loads(json.dumps(its))
            change(bad)
            with zipfile.ZipFile(self.path, "w") as z:
                z.writestr("pack.json", json.dumps(bad))
                z.writestr(picture, data)
            return pack.read(self.path)
        self.assertEqual(len(read(lambda b: None).papers), 2)

        def put(where: str, **new):
            return lambda b: b[where][0].update(new)
        for change in (put("papers", path="../../x.md"), put("papers", path="x.exe"), put("papers", path=5), put("papers", text=None),
                       put("papers", text="x" * (pack.LONG_PAPER + 1)), put("papers", ink=[]), put("papers", path="Y.md"),
                       put("shown", path="../p.png"), put("shown", path="p.exe"), put("shown", picture="../x.png"),
                       put("shown", picture="0" * 64 + ".png"), lambda b: b.update(papers={}), lambda b: b.update(papers=[5]),
                       lambda b: b.update(shown=[{}])):
            with self.assertRaises(BadPack):
                read(change)
        read(lambda b: (b.pop("papers"), b.pop("shown")))               # (one made by an older Scriptorium)

    def test_a_graph_that_s_nonsense(self):
        """What isn't a graph is written as it is, and nothing outside the pack's own folder is ever touched."""
        rng = random.Random(4)
        good = json.loads(a_graph(node("a", NOTE, "x.md"), node("b", APP, "● Known", of={"kind": "card"}), node("c", FILE, "p.png")))
        junk = (None, 5, "", [], {}, "../../x.md", "C:\\x", True, "x" * 3000)
        for n in range(150):
            bad = json.loads(json.dumps(good))
            for _ in range(rng.randint(1, 3)):
                at = rng.choice((bad, *(x for x in bad["nodes"] if isinstance(x, dict)))) if isinstance(bad.get("nodes"), list) else bad
                at[rng.choice([*at, "file", "scriptorium"])] = rng.choice(junk)
            self.write(f"{n}.canvas", json.dumps(bad))
        packing.bring_in(self.make(*(f"{n}.canvas" for n in range(150)), name="Odd"), self.student, self.store)
        self.assertEqual(len(self.there()), 150)
        self.assertEqual(os.listdir(self.student.folder), ["Odd"])


class ScriptsTest(Case):
    """The scripts that a graph's own nodes are written in go along with it."""

    def graph(self, *names: str, text: str = "● Known\nshown") -> str:
        return a_graph(*(node(f"n{k}", APP, text, title=name, of={"kind": "script", "script": name, "set": {"n": 3}})
                         for k, name in enumerate(names)))

    def scripts(self, book: Notebook | None = None) -> dict[str, tuple[str, bool]]:
        shelf = Shelf(book or self.student)
        shelf.look()
        return {s.name: (shelf.text(s.name), s.off) for s in shelf.scripts}

    def test_only_those_that_are_used(self):
        for name in ("Mine", "Other", "Private"):
            self.write(f"Scripts/{name}.lua", f"-- {name}: μῆνις")
        self.write("A.canvas", self.graph("Mine", "Other", "Gone"))
        its = self.make("A.canvas")
        self.assertEqual(its.scripts, {"Mine": "-- Mine: μῆνις", "Other": "-- Other: μῆνις"})
        packing.bring_in(its, self.student, self.store)
        self.assertEqual(self.scripts(), {"Mine": ("-- Mine: μῆνις", True), "Other": ("-- Other: μῆνις", True)}, "they don't run yet")
        nodes = graph.read(self.there()["Greek 101/A.canvas"]).nodes.values()
        self.assertEqual([(n.of["script"], n.of["set"]) for n in nodes], [("Mine", {"n": 3}), ("Other", {"n": 3}), ("Gone", {"n": 3})])
        self.assertEqual(packing.bring_in(its, self.student, self.store), [])

    def test_one_that_has_the_name_already(self):
        self.write("Scripts/Mine.lua", "-- the teacher's")
        self.write("Scripts/Same.lua", "-- the same")
        self.write("A.canvas", self.graph("Mine", "Same"))
        self.write("Scripts/mine.lua", "-- the student's", self.student)
        self.write("Scripts/Same.lua", "-- the same", self.student)
        its = self.make("A.canvas")
        self.assertEqual(packing.new_scripts(its, self.student), ["Mine"])
        packing.bring_in(its, self.student, self.store)
        self.assertEqual(self.scripts(), {"mine": ("-- the student's", False), "Mine 2": ("-- the teacher's", True), "Same": ("-- the same", False)})
        self.assertEqual([n.of["script"] for n in graph.read(self.there()["Greek 101/A.canvas"]).nodes.values()], ["Mine 2", "Same"])

    def test_nothing_about_you(self):
        """What a node shows stays out if its script asks how well you know something."""
        self.write("Scripts/Plain.lua", "function show() return 'x' end")
        self.write("Scripts/Levels.lua", "function show(i) return i.words[1].level end")
        self.write("A.canvas", self.graph("Plain", "Levels", "Gone"))
        self.make("A.canvas")
        self.assertEqual([n.text for n in graph.read(pack.read(self.path).papers[0].text).nodes.values()], ["shown", "", ""])

    def test_a_strangers(self):
        self.write("A.canvas", self.graph("Mine"))
        self.write("Scripts/Mine.lua", "x")
        self.make("A.canvas")
        with zipfile.ZipFile(self.path) as z:
            index = json.loads(z.read(pack.INDEX))
        for path in ("../Mine.lua", "a/Mine.lua", "Mine.exe", "con.lua", "", 5):
            with self.subTest(path):
                index["scripts"] = [{"path": path, "text": "x"}]
                with zipfile.ZipFile(self.path, "w") as z:
                    z.writestr(pack.INDEX, json.dumps(index))
                with self.assertRaises(BadPack):
                    pack.read(self.path)
        index["scripts"] = [{"path": "Mine.lua", "text": "x"}, {"path": "mine.lua", "text": "y"}]
        with zipfile.ZipFile(self.path, "w") as z:
            z.writestr(pack.INDEX, json.dumps(index))
        with self.assertRaises(BadPack):
            pack.read(self.path)


if __name__ == "__main__":
    unittest.main()
