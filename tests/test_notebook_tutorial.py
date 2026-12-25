"""The tutorial that comes with the app (notebook/tutorial.py, resources/tutorial): that all of it leads where it says it does,
and names things as they're named.

Run with:  python -m unittest tests.test_notebook_tutorial -v
"""
import json
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook import tutorial
from scriptorium.notebook.files import GRAPH, NOTE, Notebook, ink_of, is_graph
from scriptorium.notebook.graph import read
from scriptorium.notebook.index import Index
from scriptorium.notebook.nodes import CATEGORIES, KINDS

NOT_YET = {"My first note"}                             # what it asks you to make


class TutorialTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.book = Notebook(os.path.join(tmp.name, "notes"))
        self.index = Index(os.path.join(tmp.name, "notes.db"), self.book)
        self.addCleanup(self.index.close)

    def its(self, folder: str) -> list[str]:
        """The notes and the graphs in a folder, in the index too."""
        paths = [e.path for e in self.book.walk() if not e.folder and e.path.startswith(folder + "/")]
        for p in paths:
            self.index.put(p, self.book.read(p))
        return paths

    def test_everything_leads_somewhere(self):
        """The links, and the notes and graphs that are on graphs, also if the folder has to be called something else."""
        for taken in (False, True):
            if taken:
                self.book.new_folder("", "Tutorial")
            folder = tutorial.add(self.book)
            self.assertEqual(folder, "Tutorial 2" if taken else "Tutorial")
            paths = self.its(folder)
            linked, on_graphs = set(), set()
            for p in paths:
                text = self.book.read(p).text
                self.assertNotIn("\r", text, p)
                if is_graph(p):
                    g = read(text)
                    self.assertTrue(g.nodes, p)
                    on = [x.text for x in g.nodes.values() if x.kind == "note" or x.nested]
                    self.assertLessEqual(set(on), set(paths), p)
                    on_graphs |= set(on)
                    self.assertLessEqual({x.of["kind"] for x in g.nodes.values() if x.of}, set(KINDS), p)
                    ends = {e.a for e in g.edges.values()} | {e.b for e in g.edges.values()}
                    self.assertLessEqual(ends, set(g.nodes), p)
                    continue
                for target in re.findall(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]", re.sub("`[^`\n]*`", "", text)):
                    to = self.index.resolve(target, p)
                    self.assertTrue(target in NOT_YET or (to or "").startswith(folder + "/"), (p, target, to))
                    linked.add(to)
            first = folder + "/" + tutorial.FIRST
            self.assertEqual(set(paths) - linked - {first}, set(), "there's a link to each of them")
            self.assertEqual({p for p in paths if is_graph(p)} - on_graphs, {folder + "/0 Map of the tutorial" + GRAPH},
                             "each graph is on another, but the map of them all")
            self.book.delete(folder)
            self.index.gone(folder)

    def test_whats_in_it(self):
        paths = tutorial.files()
        self.assertEqual((len([p for p in paths if p.endswith(NOTE)]), len([p for p in paths if p.endswith(GRAPH)])), (8, 8))
        self.assertIn(tutorial.FIRST, paths)
        self.assertIn(tutorial.FIRST_GRAPH, paths)
        for p in paths:
            if p.endswith(".ink"):
                self.assertIn(p[:-4] + GRAPH, paths)
                with open(os.path.join(tutorial.SOURCE, p), encoding="utf-8") as f:
                    self.assertGreater(f.read().count('"p":'), 20)
        self.assertEqual(ink_of("7 Pen and paper" + GRAPH), "7 Pen and paper.ink")

    def test_it_calls_things_what_theyre_called(self):
        """The names of nodes and of the menus, where the tutorial has them."""
        with open(os.path.join(tutorial.SOURCE, "8 Actions" + GRAPH), encoding="utf-8") as f:
            said = " ".join(n.get("text", "") for n in json.load(f)["nodes"])
        names = {s.name for s in KINDS.values()}
        for name in ("Quiz", "Count forms", "Compare words", "Outline", "Make flashcards", "Get words", "Review cards",
                     "Bibliography", "Print sheet"):
            self.assertIn(name, said)
            self.assertIn(name, names)
        with open(os.path.join(tutorial.SOURCE, "5 Adding things" + GRAPH), encoding="utf-8") as f:
            frames = {n["label"] for n in json.load(f)["nodes"] if n["type"] == "group"}
        self.assertEqual(frames, {"Basics"} | {c.name for c in CATEGORIES.values() if c.key != "mine"})

    def test_where_it_is(self):
        self.assertIsNone(tutorial.find(self.book.walk()))
        self.book.new_note("", "Tutorial", "mine")
        folder = tutorial.add(self.book)
        self.assertEqual(tutorial.find(self.book.walk()), folder)
        self.book.new_folder("", "Old")
        moved = self.book.move(folder, "Old")
        self.assertEqual(tutorial.find(self.book.walk()), moved)


if __name__ == "__main__":
    unittest.main()
