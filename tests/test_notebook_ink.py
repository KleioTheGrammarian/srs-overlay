"""Handwriting: strokes, rubbing them out, their file, and that it goes with the graph (notebook/ink.py, graph.py,
files.py)."""
import json
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook import files, ink
from scriptorium.notebook.graph import PAD, Graph, Node, copied, pasted, read
from scriptorium.notebook.ink import BROAD, NotInk, Stroke, curve, dump, edge, rubbed, touched, written
from tests.test_notebook_files import InAFolder


def hand(rng, n: int = 40) -> list:
    """Where a hand moves the mouse: whole pixels, every 8 thousandths of a second."""
    a, x, y = rng.uniform(0, 6), rng.uniform(0, 500), rng.uniform(0, 500)
    return [(round(x + i * 3 + 20 * math.sin(a + i / 4)), round(y + 15 * math.cos(a + i / 3)), i * 8.0) for i in range(n)]


def stroke(rng, i: str = "s", unit: float = 1.0, **more) -> Stroke:
    x, y, points = written(hand(rng), 2.4, unit)
    return Stroke(i, x, y, points, **more)


class StrokeTest(unittest.TestCase):
    def test_written(self):
        """What's kept of a stroke has fewer points, and goes where the hand went, at any zoom."""
        rng = random.Random(1)
        for unit in (1, .001, 5000):
            raw = hand(rng)
            x, y, points = written(raw, 2.4, unit)
            s = Stroke("s", x, y, points)
            self.assertLess(len(points) / 3, 38)
            self.assertLess(len(json.dumps(points)), 1000)
            for px, py, _ in raw[3:-3]:
                self.assertTrue(touched(s, px / unit, py / unit, 3 / unit), unit)
            widths = points[2::3]
            self.assertTrue(all(.5 < w * unit < 3 for w in widths))
            self.assertLess(widths[0], max(widths) * .95, "it's finer at its ends")

    def test_a_dot_and_nothing(self):
        x, y, points = written([(5, 6, 0), (5, 6, 9)], 2)
        self.assertEqual((x, y, len(points)), (5, 6, 6))
        self.assertIsNone(written([], 2))

    def test_quick_and_slow(self):
        quick, slow = (written([(i * d, 0, i * 8) for i in range(30)], 3)[2][2::3] for d in (30, 1))
        self.assertLess(min(quick), .75 * min(slow[1:-1] or slow))

    def test_a_broad_nib(self):
        """Its line is as wide everywhere, whatever the speed: what makes it thin or thick is its direction."""
        for d in (1, 9):
            x, y, points = written([(i * d, i % 2, i * 8) for i in range(30)], 10, 1.0, BROAD)
            self.assertEqual(set(points[2::3]), {10})
        dx, dy, thick = edge(10)
        self.assertAlmostEqual(math.hypot(dx, dy), 5)
        self.assertEqual((dx > 0, dy < 0, thick), (True, True, 1))      # from lower left to upper right

    def test_a_nib_of_a_later_version(self):
        text = dump([Stroke("s", 0, 0, (0, 0, 1, 9, 9, 1), nib=BROAD)])
        self.assertEqual(ink.read(text)[0]["s"].nib, BROAD)
        later = text.replace(BROAD, "brush")
        its, _ = ink.read(later)
        self.assertEqual((its["s"].nib, dump(its.values())), ("", later))

    def test_curve(self):
        pts = (0, 0, 2, 30, 0, 4, 30, 40, 4)
        its = curve(pts, 2, 5)
        self.assertEqual((its[0], its[-1]), ((0, 0, 4), (60, 80, 8)))
        self.assertIn((60, 0, 8), its)
        self.assertTrue(all(math.dist(a[:2], b[:2]) < 9 for a, b in zip(its, its[1:])))

    def test_rubbing_out(self):
        s = Stroke("s", 10, 10, (0, 0, 2, 50, 0, 2, 100, 0, 2))
        self.assertIsNone(rubbed(s, 60, 30, 5))
        left, right = rubbed(s, 60, 10, 10)
        self.assertAlmostEqual(left.box[2], 50, delta=3)
        self.assertAlmostEqual(right.box[0], 70, delta=3)
        self.assertEqual([round(v) for v in (left.x, right.box[2])], [10, 111])
        self.assertEqual(rubbed(s, 60, 10, 80), [])
        self.assertEqual(len(rubbed(s, 10, 10, 10)), 1)

    def test_rubbing_leaves_nothing_near(self):
        """After rubbing, no part passes under the eraser, and the parts are where the stroke was."""
        rng = random.Random(3)
        for _ in range(200):
            s = stroke(rng)
            k = 3 * rng.randrange(len(s.points) // 3)
            x, y, r = s.x + s.points[k], s.y + s.points[k + 1], rng.uniform(3, 30)
            for part in rubbed(s, x, y, r):
                self.assertFalse(touched(part, x, y, r * .8))
                for n in range(0, len(part.points), 3):
                    self.assertTrue(touched(s, part.x + part.points[n], part.y + part.points[n + 1], 2))


class FileTest(unittest.TestCase):
    def test_there_and_back(self):
        rng = random.Random(2)
        its = [stroke(rng, str(i), rng.choice([1, .01, 30000]), color=rng.choice(["", "3", "#aabbcc"]),
                      pad=rng.choice(["", "p"]),
                      more=rng.choice([{}, {"later": 1}])) for i in range(60)]
        back, rest = ink.read(dump(its))
        self.assertEqual((list(back.values()), rest), (its, []))
        self.assertEqual(ink.read(""), ({}, []))

    def test_wrong_ones(self):
        good = {"id": "a", "x": 0, "y": 0, "p": [0, 0, 1, 2, 2, 1]}
        bad = [good, {**good, "id": "b", "p": [0, 0]}, {**good, "id": "c", "x": "far"}, {**good, "id": "d", "p": [0, 0, 0,
                                                                                                                  1, 1, 1]}, 7,
               {**good, "id": "e", "p": [0, 0, 1, True, 1, 1]}, {**good, "id": 5}]
        its, rest = ink.read(json.dumps({"strokes": [good, *bad]}))
        self.assertEqual((list(its), rest), (["a"], bad))
        self.assertEqual(json.loads(dump(its.values(), rest))["strokes"], [good, *bad])
        for text in ("x", "[]", "{}", '{"strokes":3}'):
            with self.subTest(text), self.assertRaises(NotInk):
                ink.read(text)


class OnGraphsTest(unittest.TestCase):
    def setUp(self):
        self.g = Graph()
        self.rng = random.Random(4)
        self.g.nodes["p"] = Node("p", PAD, 0, 0, 300, 200, "ruled")
        self.a, self.b = stroke(self.rng, "a"), stroke(self.rng, "b", pad="p")

    def test_undo(self):
        g = self.g
        g.change([self.a, self.b])
        g.change(gone=["p"])
        self.assertEqual((g.nodes, list(g.strokes)), ({}, ["a"]), "what's on a pad goes with it")
        g.undo()
        self.assertEqual((list(g.nodes), sorted(g.strokes)), (["p"], ["a", "b"]))
        g.undo()
        self.assertEqual(g.strokes, {})

    def test_files(self):
        """A pad is a text to other programs; its strokes find it again, and those for a pad that's gone are kept."""
        g = self.g
        g.change([self.a, self.b])
        text = g.dump()
        self.assertEqual(json.loads(text)["nodes"][0]["type"], "text")
        back = read(text)
        back.read_ink(g.dump_ink())
        self.assertEqual((back.nodes, back.strokes), (g.nodes, g.strokes))
        lost = Graph()
        lost.read_ink(g.dump_ink())
        self.assertEqual(list(lost.strokes), ["a"])
        again = read(text)
        again.read_ink(lost.dump_ink())
        self.assertEqual(again.strokes, g.strokes)
        self.assertEqual(Graph().dump_ink(), "")

    def test_copying(self):
        self.g.change([self.a, self.b])
        its = pasted(copied(self.g, ["p", "a"]), (0, 0))
        self.assertEqual(sorted(type(x).__name__ for x in its), ["Node", "Stroke", "Stroke"])
        self.assertEqual([x.pad for x in its if isinstance(x, Stroke)], ["", its[0].id])
        self.assertEqual(its[2].points, self.b.points)
        [alone] = pasted(copied(self.g, ["a"]), (1000, 1000))
        self.assertAlmostEqual((alone.box[0] + alone.box[2]) / 2, 1000, delta=1)

    def test_web_and_titles(self):
        g = Graph()
        g.nodes["w"] = Node("w", "web", 0, 0, 200, 60, "https://x.org", title="A site")
        self.assertEqual(read(g.dump()).nodes, g.nodes)
        self.assertNotIn("Handwriting", g.dump())


class BesideTest(InAFolder):
    """The handwriting's file goes with the graph's."""

    def make(self, folder: str = "", name: str = "Map") -> str:
        path = self.book.new_note(folder, name, "{}", files.GRAPH)
        self.book.save(files.ink_of(path), "ink of " + path)
        return path

    def all(self) -> list[str]:
        return sorted(os.path.relpath(os.path.join(w, n), self.book.folder).replace(os.sep, "/") for w, _, ns in
                      os.walk(self.book.folder) for n in ns if ".trash" not in w)

    def test_with_it(self):
        path = self.make()
        self.assertEqual([e.path for e in self.book.walk()], ["Map.canvas"])
        path = self.book.rename(path, "Chart")
        path = self.book.move(path, "H")
        self.assertEqual(self.all(), ["H/Chart.canvas", "H/Chart.ink"])
        its = self.book.delete(path)
        self.assertEqual((self.all(), [(b.path, b.folder) for b in self.book.trashed()]), ([], [("H/Chart.canvas", False)]))
        self.make("H", "Chart")
        self.assertEqual(self.book.restore(its), "H/Chart 2.canvas")
        self.assertEqual(self.book.read_ink("H/Chart 2.canvas").text, "ink of Map.canvas")
        self.assertEqual((self.book.trashed(), self.book.read_ink("H/Chart.canvas").text), ([], "ink of H/Chart.canvas"))

    def test_not_another_graphs(self):
        """A new graph doesn't get handwriting that happens to be there."""
        self.outside("Map.ink", b"old")
        self.assertEqual(self.book.new_note("", "Map", "{}", files.GRAPH), "Map 2.canvas")

    def test_saving_both(self):
        path = self.book.new_note("", "Map", "{}", files.GRAPH)
        page, its = self.book.read(path), self.book.read_ink(path)
        self.assertIsNone(its)
        saved, its = self.book.save_graph(path, "{1}", page, "ink", its)
        self.assertEqual((saved.other, self.raw(path), self.raw("Map.ink")), ("", b"{1}", b"ink"))
        stamp = self.book.stamp("Map.ink")
        saved, its = self.book.save_graph(path, "{2}", saved.page, "ink", its)
        self.assertEqual(self.book.stamp("Map.ink"), stamp, "not written again if it's the same")
        self.outside("Map.ink", b"theirs")
        saved, its = self.book.save_graph(path, "{3}", saved.page, "ink 2", its)
        self.assertRegex(saved.other, r"^Map \(changed elsewhere .*\)\.canvas$")
        self.assertEqual((self.raw(files.ink_of(saved.other)), self.raw("Map.ink"), self.raw(path)), (b"theirs", b"ink 2",
                                                                                                      b"{3}"))
        self.outside(path, b"{theirs}")
        saved, its = self.book.save_graph(path, "{4}", saved.page, "ink 2", its)
        self.assertEqual((self.raw(saved.other), self.raw(files.ink_of(saved.other))), (b"{theirs}", b"ink 2"))
        saved, its = self.book.save_graph(path, "{5}", saved.page, "", its)
        self.assertEqual((saved.other, its, self.book.exists("Map.ink")), ("", None, False))
        os.remove(self.book.full(path))
        saved, its = self.book.save_graph(path, "{6}", saved.page, "", its)
        self.assertEqual((saved.other, self.raw(path)), ("", b"{6}"))


if __name__ == "__main__":
    unittest.main()
