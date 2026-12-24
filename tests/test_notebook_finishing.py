"""The last parts of the notes, without a window: the link map (notebook/link_map.py), what's shown when a graph is presented
(present.py), templates (templates.py), a drawing as a file (drawing.py), and which notes have a word (in_notes.py).

Run with:  python -m unittest tests.test_notebook_finishing -v"""
import math
import os
import random
import tempfile
import unittest
import xml.dom.minidom

from scriptorium.notebook import drawing, templates
from scriptorium.notebook.drawing import Fonts, Shape, arrowhead, outline, svg
from scriptorium.notebook.files import Notebook
from scriptorium.notebook.graph import FRAME, TEXT, Edge, Graph, Node, read, same_graph
from scriptorium.notebook.in_notes import forms_of, having, named
from scriptorium.notebook.index import Found, Index
from scriptorium.notebook.ink import BROAD
from scriptorium.notebook.link_map import APART, Dot, LinkMap
from scriptorium.notebook.nodes import KINDS
from scriptorium.notebook.present import box_of, stops
from scriptorium.notebook.templates import FOLDER, TEMPLATES, Ask, Plan, understood
from tests.test_notebook_nodes import NodesTest


class LinkMapTest(unittest.TestCase):
    def make(self, n: int, links) -> LinkMap:
        return LinkMap([Dot(str(i), "note", str(i)) for i in range(n)], [(str(a), str(b)) for a, b in links])

    def test_lines(self):
        m = self.make(5, [(0, 1), (1, 0), (1, 1), (1, 2), (2, 9)])
        self.assertEqual(m.lines, [("0", "1"), ("1", "2")])
        self.assertEqual({d.id for d in m.alone}, {"3", "4"})
        self.assertEqual((m.around("0", 1), m.around("0"), m.around("3"), m.around("9")), ({"0", "1"}, {"0", "1", "2"},
                                                                                           {"3"}, set()))

    def test_what_s_linked_is_near(self):
        rng = random.Random(3)
        links = [(c * 20 + a, c * 20 + rng.randrange(a)) for c in range(5) for a in range(1, 20)] + [(20 * c,
                                                                                                      20 * c + 20) for c in range(4)]
        m = self.make(103, links)
        m.begin()
        m.settle()

        def far(a: str, b: str) -> float:
            return math.dist((m.dots[a].x, m.dots[a].y), (m.dots[b].x, m.dots[b].y))
        joined = [far(a, b) for a, b in m.lines]
        its = [d.id for d in m.dots.values() if d.near]
        others = [far(*rng.sample(its, 2)) for _ in range(300)]
        self.assertLess(sum(joined) / len(joined), .5 * sum(others) / len(others))
        self.assertGreater(min(far(a, b) for n, a in enumerate(its) for b in its[:n]), APART / 5)       # none on another
        low = max(m.dots[i].y for i in its)
        self.assertTrue(all(d.y > low for d in m.alone))                    # (and those without links are under them)

    def test_the_same_again(self):
        a, b = (self.make(30, [(n, n // 3) for n in range(1, 30)]) for _ in range(2))
        for m in (a, b):
            m.begin()
            m.settle(steps=30)
        self.assertEqual(a.places(), b.places())
        c = self.make(31, [(n, n // 3) for n in range(1, 31)])              # with one more, the rest hardly move
        c.begin(a.places())
        c.settle(steps=30, warm=.2)
        moved = [math.dist(c.places()[i], p) for i, p in a.places().items()]
        self.assertLess(sum(moved) / len(moved), APART)

    def test_stopping_and_nothing(self):
        m = self.make(20, [(0, 1)])
        m.begin()
        done = []
        m.settle(stop=lambda: len(done) >= 3, after=lambda: done.append(1))
        self.assertEqual(len(done), 3)
        for n in (0, 1, 12):
            m = self.make(n, [])
            m.begin()
            m.settle()
            self.assertEqual(len(set(m.places().values())), n)


class PresentTest(unittest.TestCase):
    def graph(self, *nodes, edges=()) -> Graph:
        g = Graph()
        g.change([Node(i, kind, *map(float, box), i) for i, kind, box in nodes] + [Edge(f"{a}{b}", a, b) for a, b in edges])
        return g

    def ids(self, g: Graph) -> str:
        return " ".join(n.id for n in stops(g))

    def test_as_it_would_be_read(self):
        g = self.graph(("d", FRAME, (500, 420, 300, 200)), ("b", FRAME, (400, 30, 300, 200)), ("a", FRAME, (0, 0, 300, 260)),
                       ("c", FRAME, (0, 400, 300, 200)), ("text", TEXT, (10, 10, 50, 50)))
        self.assertEqual(self.ids(g), "a b c d")

    def test_lines_say_the_order(self):
        its = [(i, FRAME, (400 * n, 0, 300, 200)) for n, i in enumerate("abcd")]
        self.assertEqual(self.ids(self.graph(*its, edges=("cb", "ba"))), "c b a d")
        # (round in a circle: d is led to by none)
        self.assertEqual(self.ids(self.graph(*its, edges=("ab", "bc", "ca"))), "d a b c")
        self.assertEqual(self.ids(self.graph(*its, edges=("db", "dc"))), "a d b c")

    def test_frames_in_frames(self):
        g = self.graph(("in2", FRAME, (300, 50, 100, 100)), ("in1", FRAME, (50, 50, 100, 100)), ("deep", FRAME,
                                                                                                 (60, 60, 20, 20)),
                       ("after", FRAME, (900, 0, 100, 100)), ("out", FRAME, (0, 0, 600, 300)))
        self.assertEqual(self.ids(g), "out in1 deep in2 after")

    def test_without_frames(self):
        g = self.graph(("b", TEXT, (300, 0, 100, 50)), ("a", TEXT, (0, 0, 100, 50)))
        self.assertEqual((self.ids(g), stops(Graph())), ("a b", []))
        f = Node("f", FRAME, 0.0, 0.0, 100.0, 50.0, "Its title")
        self.assertLess(box_of(f)[1], 0)

    def test_everything_once(self):
        rng = random.Random(2)
        for _ in range(60):
            n = rng.randrange(1, 14)
            its = [(str(i), FRAME, (rng.randrange(900), rng.randrange(900), rng.randrange(50, 500), rng.randrange(50,
                                                                                                                  500))) for i in range(n)]
            edges = [tuple(map(str, rng.choices(range(n), k=2))) for _ in range(rng.randrange(8))]
            g = self.graph(*its, edges=edges)
            self.assertEqual(sorted(x.id for x in stops(g)), sorted(g.nodes))


class TemplateTest(NodesTest):
    TYPED = {"passage": "Il. 1.1-3", "one": "Il. 1.1-2", "other": "Il. 1.4", "word": "λόγος", "subject": "Anger & <grief>"}

    def got(self, t) -> dict:
        return {a.key: understood(self.things, a, self.TYPED[a.key]) for a in t.asks}

    def test_each_can_be_made(self):
        for t in TEMPLATES:
            with self.subTest(t.key):
                got = self.got(t)
                self.assertNotIn(None, got.values())
                made = t.make(self.things, got)
                if not t.graph:
                    self.assertIsInstance(made, str)
                    self.assertTrue(made.strip())
                    continue
                self.assertIsInstance(made, Plan)
                items = {i.key: i for row in made.rows for f in row for c in f.columns for i in c}
                # each key once
                self.assertEqual(len(items), sum(len(c) for row in made.rows for f in row for c in f.columns))
                for a, b, _ in made.lines:
                    self.assertTrue(a in items and b in items, (a, b))
                for i in items.values():
                    if isinstance(i.its, dict):
                        self.assertIn(i.its["kind"], KINDS)
                self.assertTrue(templates.name_for(t, got))

    def test_what_s_typed(self):
        ask = Ask("passage", "", "passage")
        self.assertEqual(understood(self.things, ask, "Il. 1.1-3").name, "Homer, Iliad 1.1–3")
        for typed in ("", "  ", "no such text 5"):
            self.assertIsNone(understood(self.things, ask, typed))
        word = Ask("word", "", "word")
        self.assertEqual(understood(self.things, word, "lo/gos").its, "λόγος")
        self.assertIsNone(understood(self.things, word, "zzzz"))

    def test_the_passage_is_in_the_note(self):
        t = next(t for t in TEMPLATES if t.key == "passage notes")
        self.assertIn("> μῆνιν ἄειδε", t.make(self.things, self.got(t)))

    def test_names(self):
        t = next(t for t in TEMPLATES if t.key == "essay")
        self.assertEqual(templates.name_for(t, self.got(t)), "Anger & grief")
        self.assertEqual(templates.name_for(t, {"subject": templates.Got("?", "???")}), "Essay plan")

    def test_your_own(self):
        with tempfile.TemporaryDirectory() as top:
            book = Notebook(os.path.join(top, "notes"))
            self.assertEqual(templates.yours(book), [])
            book.new_note("Latin", "Lesson", "# {{name}}\n{{date}} {{other}}")
            g = Graph()
            g.change([Node("a", TEXT, 0.0, 0.0, 100.0, 50.0, "{{name}}")])
            book.new_note("", "Map", g.dump(), ".canvas")
            book.write("Map.ink", b'{"strokes": []}')
            self.assertEqual(templates.keep(book, "Latin/Lesson.md"), f"{FOLDER}/Lesson.md")
            self.assertEqual(templates.keep(book, "Latin/Lesson.md"), f"{FOLDER}/Lesson 2.md")
            templates.keep(book, "Map.canvas")
            self.assertEqual(book.read_ink(f"{FOLDER}/Map.canvas").text, '{"strokes": []}')
            self.assertEqual([(t.name, t.graph) for t in templates.yours(book)], [("Lesson", False), ("Lesson 2", False),
                                                                                  ("Map", True)])
            made = templates.filled(book.read("Latin/Lesson.md").text, "Week 1", False)
            self.assertRegex(made, r"^# Week 1\n\d+ \w+ \d{4} \{\{other\}\}$")
            made = templates.filled(book.read("Map.canvas").text, 'A "name" \\ of mine', True)
            self.assertEqual(read(made).nodes["a"].text, 'A "name" \\ of mine')


class SameGraphTest(unittest.TestCase):
    def test_copies_don_t_count(self):
        def graph(text="λόγος", h=50.0, **of) -> str:
            g = Graph()
            g.change([Node("c", "app", 0.0, 0.0, 100.0, h, text, of={"kind": "card", "id": 1, **of}), Node("t", TEXT, 0.0,
                                                                                                           0.0, 9.0, 9.0,
                                                                                                           "x")])
            return g.dump()
        self.assertTrue(same_graph(graph(), graph("λόγος ● Known", 90.0, file="p.png")))
        self.assertFalse(same_graph(graph(), graph(id=2)))
        self.assertFalse(same_graph(graph(file="a.png"), graph(file="b.png")))
        self.assertFalse(same_graph(graph(answer="mine"), graph()))
        self.assertFalse(same_graph(graph(), Graph().dump()))
        self.assertFalse(same_graph(graph(), "nonsense"))


class DrawingTest(unittest.TestCase):
    SHAPES = [Shape("box", (10, 10, 90, 60), "#FF0000", "#000000", 2), Shape("oval", (100, 10, 140, 50), "#00FF00"),
              Shape("line", (10, 80, 60, 80, 60, 120, 120, 120), "#0000FF", width=3, curved=True),
              Shape("line", (10, 140, 150, 140), "#0000FF", width=2, dash=(6, 4)), Shape("area", (10, 150, 30, 150, 20,
                                                                                                  170), "#FF00FF"),
              Shape("text", (12, 40), "#FFFFFF", text='a < b & "λόγος"', font=("Segoe UI", 14, "bold", "underline"), wide=80),
              Shape("ink", (100, 100, 4, 120, 110, 6, 140, 90, 4), "#123456"),
              Shape("ink", (100, 160, 9, 120, 170, 9, 140, 150, 9), "#654321", nib=BROAD, clip=(100, 150, 130, 180))]

    def test_svg(self):
        text = svg(self.SHAPES, 200, 200, "#FFFFFF")
        its = xml.dom.minidom.parseString(text)
        self.assertEqual([len(its.getElementsByTagName(t)) for t in ("ellipse", "text", "clipPath", "circle")], [1, 1, 1, 2])
        self.assertEqual(its.getElementsByTagName("text")[0].firstChild.data, 'a < b & "λόγος"')

    @unittest.skipIf(drawing.Image is None, "Pillow isn't here")
    def test_png(self):
        fonts = Fonts([])                               # (without any fonts, letters are left out and nothing goes wrong)
        im = drawing.png(self.SHAPES, 200, 200, "#FFFFFF", fonts)
        self.assertEqual((im.size, im.getpixel((50, 55)), im.getpixel((120, 30)), im.getpixel((195, 195))),
                         ((200, 200), (255, 0, 0), (0, 255, 0), (255, 255, 255)))
        self.assertEqual(im.getpixel((20, 155)), (255, 0, 255))
        self.assertNotEqual(im.getpixel((121, 168)), (255, 255, 255))
        self.assertEqual(im.getpixel((137, 154)), (255, 255, 255))          # (cut off)
        self.assertIsNone(drawing.png(self.SHAPES, 200, 200, "#FFFFFF", fonts, lambda: True))

    @unittest.skipIf(drawing.Image is None, "Pillow isn't here")
    def test_in_parts_is_the_same_as_whole(self):
        from unittest import mock
        whole = drawing.png(self.SHAPES, 200, 200, "#FFFFFF", Fonts([]))
        with mock.patch.object(drawing, "TILE", 37):
            parts = drawing.png(self.SHAPES, 200, 200, "#FFFFFF", Fonts([]))
        differ = sum(a != b for a, b in zip(whole.tobytes(), parts.tobytes()))
        self.assertLess(differ, 200)                        # (of 120,000: where a line is cut its edge can fall otherwise)

    def test_shapes(self):
        tip = arrowhead((100, 0), (0, 0), 10, 2)
        self.assertEqual((tip[:2], tip[4:6]), ((100, 0), (90, 0)))
        self.assertEqual(tip[3], -tip[7])
        for its in outline((0, 0, 10, 50, 5, 10, 100, 40, 10, 60, 90, 10), BROAD):      # all the same way round
            area = sum(its[n] * its[(n + 3) % 8] - its[(n + 2) % 8] * its[n + 1] for n in range(0, 8, 2))
            self.assertGreaterEqual(area, 0)


class InNotesTest(unittest.TestCase):
    LATIN = frozenset("ira iram irae saevae memorem Iunonis ob multa quoque pater me in est".casefold().split())

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.book = Notebook(os.path.join(tmp.name, "notes"))
        self.index = Index(os.path.join(tmp.name, "notes.db"), self.book)
        self.addCleanup(self.index.close)

    def find(self, word: str, *forms: str, **notes) -> list[str]:
        for name, text in notes.items():
            self.book.new_note("", name, text)
        self.index.refresh()
        found, _ = having(self.index, word, {word, *forms}, lambda w: w.casefold() in self.LATIN)
        return sorted(f.path[:-3] for f in found)

    def test_greek(self):
        self.assertEqual(self.find("μῆνις", "μῆνιν", a="The word μῆνιν here", b="μηνὶν is no form of it", c="ΜΗΝΙΣ",
                                   d="nothing", e="- μῆνις, wrath"),
                         ["a", "e"])
        self.assertEqual(self.find("ὁ", "ἡ", "τό", f="ἢ and ἤ and ᾗ aren't", g="ἡ ὁδός"), ["g"])

    def test_latin_and_not_english(self):
        self.assertEqual(self.find("ira", "iram", "irae", a="They were irate, and ira is a word I said",
                                   b="compare *iram* here",
                                   c="saevae memorem Iunonis ob iram", d="- ira, anger",
                                   e="| ira | anger |\n| --- | --- |", f="[[ira]] is a note"),
                         ["b", "c", "d", "e", "f"])
        self.assertEqual(self.find("ego", "me", g="Tell me in English", h="*me*"), ["h"])

    def test_graphs_and_changes(self):
        g = Graph()
        g.change([Node("a", TEXT, 0.0, 0.0, 100.0, 50.0, "the λόγος here")])
        self.book.new_note("", "Map", g.dump(), ".canvas")
        self.index.refresh()
        self.assertEqual(self.index.with_any({"λογοσ"}), ["Map.canvas"])
        self.index.put("Map.canvas", self.book.save("Map.canvas", Graph().dump(), self.book.read("Map.canvas")).page)
        self.assertEqual(self.index.with_any({"λογοσ"}), [])
        self.assertEqual(self.index._all("SELECT count(*) FROM words"), [(0,)])
        self.assertEqual(self.index.with_any([]), [])

    def test_saying_it(self):
        its = [Found(f"Homer/{n}.md") for n in ("Anger", "Fate", "Grief", "Glory", "Iliad 1")] + [Found("Map.canvas")]
        self.assertEqual(named(its[:2], False), "Anger, Fate")
        self.assertEqual(named(its, False), "Anger, Fate, Grief and 3 more")
        self.assertEqual(named(its, True), "Anger, Fate, Grief and 3+ more")
        self.assertEqual(named(its[-1:], True), "Map and more")
        self.assertEqual(forms_of(None, "λόγος"), {"λόγος"})

    def test_links_and_tags(self):
        for path, text in (("Homer/a", "[[b]] [[c]] [x](../d.md) [[nowhere]] #Epic"), ("Homer/b", "[[a]] #epic/Greek"),
                           ("c", "[[Homer/a]] [[c]]"), ("d", "")):
            folder, _, name = path.rpartition("/")
            self.book.new_note(folder, name, text)
        g = Graph()
        g.change([Node("n", "note", 0.0, 0.0, 9.0, 9.0, "d.md"), Node("m", "note", 0.0, 0.0, 9.0, 9.0, "gone.md")])
        self.book.new_note("", "Map", g.dump(), ".canvas")
        self.index.refresh()
        self.assertEqual(set(self.index.links_between()), {("Homer/a.md", "Homer/b.md"), ("Homer/a.md", "c.md"),
                                                           ("Homer/a.md", "d.md"),
                                                          ("Homer/b.md", "Homer/a.md"), ("c.md", "Homer/a.md"),
                                                          ("Map.canvas", "d.md")})
        self.assertEqual(set(self.index.tagged()), {("Homer/a.md", "#Epic"), ("Homer/b.md", "#epic/Greek")})


if __name__ == "__main__":
    unittest.main()
