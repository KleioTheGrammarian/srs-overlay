"""Graphs as files, and undoing (notebook/graph.py)."""
import json
import os
import random
import sys
import unittest
from dataclasses import replace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook.graph import (FILE, FRAME, HEADING, NOTE, TEXT, WEB, Edge, Graph, Node, NotAGraph, about, added, bounds,
                                        copied, links, new_id, pasted, read, relinked)

OBSIDIAN = """{
	"nodes":[
		{"id":"g","type":"group","x":-300,"y":-40,"width":800,"height":500,"color":"4","label":"Openings","background":"a.png"},
		{"id":"t","type":"text","text":"# Wrath\\nsee [[Il 1]]","x":0,"y":0,"width":250,"height":60},
		{"id":"f","type":"file","file":"Homer/Il 1.md","subpath":"#Proem","x":300,"y":0,"width":400,"height":400,"color":"#ff0000"},
		{"id":"p","type":"file","file":"pot.png","x":300,"y":500,"width":400,"height":400},
		{"id":"w","type":"link","url":"https://x.org","x":-300,"y":0,"width":200,"height":200},
		{"id":"z","type":"something new","x":0,"y":900,"width":10,"height":10,"what":[1,2]}
	],
	"edges":[
		{"id":"e","fromNode":"t","fromSide":"right","toNode":"f","toSide":"left","label":"begins"},
		{"id":"n","fromNode":"t","toNode":"w","fromEnd":"arrow","toEnd":"none","color":"2","extra":true}
	],
	"metadata":{"version":"1.0"}
}"""


def some(rng, n: int = 6) -> Graph:
    """A graph with anything at all on it."""
    g = Graph()
    for _ in range(n):
        at = [rng.choice([rng.randrange(-500, 500), rng.uniform(-1e6, 1e6), rng.uniform(-1, 1)]) for _ in range(2)]
        size = [rng.choice([rng.randrange(1, 600), rng.uniform(1e-6, 1e5)]) for _ in range(2)]
        node = Node(new_id(), rng.choice([NOTE, TEXT, HEADING, FRAME, WEB, FILE]), *at, *size,
                    rng.choice(["a", "μῆνις\n\"x\"", "# b"]),
                    rng.choice(["", "3", "#12AB34"]), rng.choice([1, .001, 250.5]), rng.choice([{}, {"k": [1, None]}]))
        if node.kind == NOTE:
            node = replace(node, text=node.text.replace("\n", "") + ".md")
        g.nodes[node.id] = node
    for _ in range(n):
        a, b = rng.choices(list(g.nodes), k=2)
        e = Edge(new_id(), a, b, rng.choice(["", "top"]), rng.choice(["", "left"]), rng.random() < .5, rng.random() < .5,
                 rng.choice(["", "so"]), rng.choice(["", "1"]), rng.choice(["", "dashed", "dotted"]))
        g.edges[e.id] = e
    return g


class FileTest(unittest.TestCase):
    def test_another_programs(self):
        """What Obsidian writes is read, and comes back as it was, with what isn't known here."""
        g = read(OBSIDIAN)
        self.assertEqual([(n.id, n.kind, n.text) for n in g.nodes.values()],
                         [("g", FRAME, "Openings"), ("t", TEXT, "# Wrath\nsee [[Il 1]]"), ("f", NOTE, "Homer/Il 1.md"),
                          ("p", FILE, "pot.png"), ("w", WEB, "https://x.org"), ("z", "something new", "")])
        self.assertEqual([(e.a_side, e.b_side, e.a_arrow, e.b_arrow, e.label, e.color) for e in g.edges.values()],
                         [("right", "left", False, True, "begins", ""), ("", "", True, False, "", "2")])
        self.assertEqual(json.loads(g.dump()), json.loads(OBSIDIAN))

    def test_there_and_back(self):
        """Anything comes back exactly, however small or far away, and whatever sides are said for other programs."""
        rng = random.Random(4)
        for _ in range(200):
            g = some(rng)
            for sides in (None, lambda e: (e.a_side or "bottom", e.b_side or "right")):
                back = read(g.dump(sides))
                self.assertEqual((list(back.nodes.values()), back.edges, back.rest), (list(g.nodes.values()), g.edges,
                                                                                      ([], [])))

    def test_the_format(self):
        """What's written keeps to the format's own rules: whole numbers, and only the kinds it has."""
        for raw in json.loads(some(random.Random(1), 30).dump())["nodes"]:
            self.assertIn(raw["type"], ("text", "file", "link", "group"))
            for k in ("x", "y", "width", "height"):
                self.assertIsInstance(raw[k], int)
            self.assertGreater(min(raw["width"], raw["height"]), 0)

    def test_moved_by_another_program(self):
        g = Graph()
        g.nodes["a"] = Node("a", TEXT, 1.25, 2, 100.5, 50, "x")
        raw = json.loads(g.dump())
        self.assertEqual(read(json.dumps(raw)).nodes["a"], g.nodes["a"])
        raw["nodes"][0]["x"] = 40
        self.assertEqual(read(json.dumps(raw)).nodes["a"].box, (40, 2, 140, 52))

    def test_what_cannot_be_shown_is_kept(self):
        raw = {"nodes": [{"id": "a", "type": "text", "text": "x", "x": 0, "y": 0, "width": 9, "height": 9},
                         {"id": "a", "type": "text"},
                         {"id": "b", "type": "text", "x": "far", "y": 0, "width": 9, "height": 9}, 5,
                         {"id": "c", "type": "text", "x": 0, "y": 0, "width": -9, "height": 9}],
               "edges": [{"id": "e", "fromNode": "a", "toNode": "nobody"}, "x"]}
        g = read(json.dumps(raw))
        self.assertEqual((list(g.nodes), list(g.edges)), (["a"], []))
        back = json.loads(g.dump())
        self.assertEqual((back["nodes"], back["edges"]), (raw["nodes"], raw["edges"]))

    def test_not_a_graph(self):
        self.assertEqual((read("").nodes, read(" \n").nodes, read("{}").nodes), ({}, {}, {}))
        for text in ("x", "[]", '{"nodes":5}', "[" * 100000):
            with self.subTest(text[:9]), self.assertRaises(NotAGraph):
                read(text)

    def test_links(self):
        self.assertEqual(links(OBSIDIAN), [("Homer/Il 1.md", 2), ("pot.png", 2), ("Il 1", 1)])
        self.assertEqual(about(OBSIDIAN)[0], "Openings\n# Wrath\nsee [[Il 1]]\nhttps://x.org\nbegins")
        for empty in ("", "\n"):
            self.assertEqual(read(relinked(empty, lambda target, kind: "x")).nodes, {}, "an empty file is an empty graph")
            self.assertEqual(list(read(added(empty, read(OBSIDIAN).nodes["t"])).nodes), ["t"])
        new = relinked(OBSIDIAN, lambda target, kind: {"Homer/Il 1.md": "H/Il 1.md", "Il 1": "H/Il 1"}.get(target))
        want = OBSIDIAN.replace("Homer/", "H/").replace("[[Il 1]]", "[[H/Il 1]]")
        self.assertEqual(json.loads(new), json.loads(want))
        self.assertEqual(about("x"), ("", []))


class ChangingTest(unittest.TestCase):
    def setUp(self):
        self.g = Graph()
        self.g.change([Node(i, TEXT, 0, 0, 9, 9, i) for i in "abc"] + [Edge("e", "a", "b"), Edge("f", "b", "c")])

    def test_steps(self):
        g = self.g
        self.assertEqual(g.change([replace(g.nodes["a"], x=5)], ["b"], name="x"), {"a", "b", "e", "f"})
        self.assertEqual((list(g.nodes), list(g.edges)), (["a", "c"], []))
        g.undo()
        self.assertEqual((list(g.nodes), sorted(g.edges), g.nodes["a"].x), (["a", "b", "c"], ["e", "f"], 0))
        g.redo()
        self.assertEqual((list(g.nodes), g.nodes["a"].x, g.can_redo), (["a", "c"], 5, False))
        g.undo()
        self.assertEqual(g.change(order=["c", "a", "b"]), {"a", "b", "c"})
        self.assertEqual((list(g.nodes), g.can_redo), (["c", "a", "b"], False))
        g.undo()
        self.assertEqual(list(g.nodes), ["a", "b", "c"])
        g.undo()
        self.assertEqual((g.nodes, g.edges, g.undo(), g.can_undo), ({}, {}, None, False))

    def test_nothing_changed(self):
        self.assertEqual(self.g.change([self.g.nodes["a"]], ["nobody"], ["a", "b", "c"]), set())
        self.g.undo()
        self.assertFalse(self.g.can_undo)

    def test_joined(self):
        g = self.g
        for x in range(1, 6):
            g.change([replace(g.nodes["a"], x=x)], name="nudge", joined=True)
        g.change([Node("d", TEXT, 0, 0, 9, 9)], name="nudge", joined=True)
        g.undo()
        self.assertEqual((g.nodes["a"].x, list(g.nodes)), (0, ["a", "b", "c"]))
        g.redo()
        self.assertEqual((g.nodes["a"].x, list(g.nodes)), (5, ["a", "b", "c", "d"]))

    def test_back_to_the_start(self):
        """Hundreds of changes of every kind, undone and done again: each time the graph is what it was."""
        rng = random.Random(9)
        for _ in range(12):
            g = some(rng, 5)
            def now(): return list(g.nodes.items()), g.edges.copy()
            states = [now()]
            for _ in range(60):
                do, its = rng.random(), list(g.nodes)
                name = rng.choice(["x", "y"])
                joined = rng.random() < .2
                steps = len(g._done)
                if do < .3 or len(its) < 3:
                    g.change(some(rng, 2).nodes.values(), name=name, joined=joined)
                elif do < .5:
                    g.change([replace(g.nodes[i], x=rng.random()) for i in rng.sample(its, 2)], name=name, joined=joined)
                elif do < .65:
                    g.change(gone=rng.sample(its, 1), name=name, joined=joined)
                elif do < .8:
                    g.change([Edge(new_id(), *rng.sample(its, 2))], rng.sample(list(g.edges), min(1, len(g.edges))),
                             name=name, joined=joined)
                else:
                    g.change(order=rng.sample(its, len(its)), name=name, joined=joined)
                if len(g._done) > steps:
                    states.append(now())
                else:
                    states[-1] = now()
            for way in (g.undo, g.redo, g.undo):
                its = states[::-1] if way == g.undo else states
                for state in its[1:]:
                    self.assertIsNotNone(way())
                    self.assertEqual(now(), state)
                self.assertIsNone(way())

    def test_copying(self):
        text = copied(self.g, ["a", "b"])
        its = pasted(text, (100, 50))
        self.assertEqual([type(x).__name__ for x in its], ["Node", "Node", "Edge"])
        self.assertEqual((its[2].a, its[2].b), (its[0].id, its[1].id))
        self.assertEqual(bounds(n.box for n in its[:2]), (96, 46, 105, 55))
        self.assertFalse({x.id for x in its} & (set(self.g.nodes) | set(self.g.edges)))
        for text in ("plain", "{", "{}", '{"a":1}'):
            self.assertIsNone(pasted(text, (0, 0)))


if __name__ == "__main__":
    unittest.main()
