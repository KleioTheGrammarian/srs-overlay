"""A note set in a box for the graph (notebook/layout.py), and the sums of where things go (notebook/arrange.py)."""
import itertools
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook import arrange
from scriptorium.notebook.layout import lay_out, line_height
from scriptorium.notebook.markdown import parse
from tests.test_notebook_markdown import SourceTest


def measure(text, level, style, greek):
    """Every letter is 10 wide, and 20 in a heading."""
    return len(text) * (20 if level in (1, 2, 3) else 10)


def said(page) -> list[str]:
    """The lines of a page, each with where it starts: "24 one two"."""
    return [f"{line.pieces[0].x:.0f} " + "|".join(p.text for p in line.pieces) if line.pieces else "" for line in page.lines]


class LayoutTest(unittest.TestCase):
    def set(self, text: str, width: float = 200, **more):
        return lay_out(parse(text), width, measure, **more)

    def test_wrapping(self):
        self.assertEqual(said(self.set("one two three four five six")), ["0 one two three four ", "0 five six"])
        # with its comma
        self.assertEqual(said(self.set("aaaaaaaaaaaaaa **bbbbb**, cc")), ["0 aaaaaaaaaaaaaa ", "0 bbbbb|, cc"])
        self.assertEqual(said(self.set("x " + "a" * 45)), ["0 x ", "0 " + "a" * 20, "0 " + "a" * 20, "0 aaaaa"])
        self.assertEqual(said(self.set("Odi et amo\n    nescio")), ["0 Odi et amo", "24 nescio"])

    def test_blocks(self):
        page = self.set("# Head\n\n- one two three four five\n  1. x\n- [x] y\n\n> q\n\n```\na  b\n```\n---\nz")
        self.assertEqual(said(page), ["0 Head", "0 •|one two three ", "24 four five", "24 1.|x", "0 ☑|y", "18 q",
                                      "10 a  b", "0 z"])
        self.assertEqual([(s.rule, s.w) for s in page.shades], [(False, 200), (False, 200), (True, 200)])
        for a, b in zip(page.lines, page.lines[1:]):
            self.assertGreaterEqual(b.y, a.y + a.h)
        self.assertGreaterEqual(page.height, page.lines[-1].y + page.lines[-1].h)
        self.assertEqual(page.lines[0].h, line_height(1))
        self.assertEqual((self.set("").lines, self.set("").height), ([], 0))

    def test_tables(self):
        page = self.set("|a|b|\n|-|-:|\n|one|2|")
        self.assertEqual(said(page), ["0 a|b", "0 one|2"])
        self.assertEqual([p.x for p in page.lines[1].pieces], [0, 50])
        page = self.set("|a|b|\n|-|-|\n|one two three four five|x|")
        self.assertEqual(said(page), ["0 a|b", "0 one two three |x", "0 four five"])
        self.assertLessEqual(max(p.x + len(p.text.rstrip()) * 10 for line in page.lines for p in line.pieces), 201)

    def test_looks(self):
        page = self.set("> a [[b]] #c\n\n- [x] d\n\nmμῆνιν `k` *ira*", 900, leads=lambda link: False,
                        latin=lambda text, alone: alone and text == "ira")
        its = {p.text.strip(): p for line in page.lines for p in line.pieces}
        self.assertEqual([its[k].look for k in ("a", "b", "#c", "d", "m")], ["dim", "nowhere", "tag", "muted", ""])
        self.assertEqual((its["μῆνιν"].greek, its["ira"].latin, its["m"].latin, its["☑"].link.kind), (True, True, False,
                                                                                                      "tick"))

    def test_every_piece_says_where_it_is(self):
        """Of anything at all: each piece is in the source and among its paragraph's words where it says, nothing is left out,
        and nothing goes past the side."""
        rng = random.Random(8)
        for n in range(1500):
            text = "".join(rng.choice(SourceTest.PIECES) for _ in range(rng.randrange(1, 40)))
            wide = rng.choice([60, 150, 400])
            blocks = parse(text)
            page = lay_out(blocks, wide, measure)
            whole = "".join("".join(r.text for r in [*b.runs,
                                                     *(r for row in b.rows for cell in row for r in cell)]) for b in blocks)
            shown = "".join(p.text for line in page.lines for p in line.pieces if p.look != "muted" and (not p.link or p.link.kind != "tick"))
            if not any(b.kind in ("front", "foot", "table") or b.mark for b in blocks):
                self.assertEqual("".join(shown.split()), "".join(whole.split()), (n, text))
            for line in page.lines:
                for p in line.pieces:
                    if p.look == "muted" or p.link and p.link.kind == "tick":
                        continue
                    self.assertEqual(page.texts[p.block][p.start:p.start + len(p.text)], p.text, (n, text))
                    if "table" not in {b.kind for b in blocks} and len(p.text.rstrip()) > 1 and wide > 60:
                        self.assertLessEqual(p.x + measure(p.text.rstrip(), p.level, "", False), wide + 1, (n, text, p))


class ArrangeTest(unittest.TestCase):
    A = (0, 0, 100, 50)

    def test_lines(self):
        for b, want in (((200, 0, 300, 50), ("right", "left")), ((-200, 90, -100, 95), ("left", "right")),
                        ((0, 200, 100, 250), ("bottom", "top")),
                        ((40, -90, 60, -80), ("top", "bottom")), ((10, 10, 20, 20), ("left", "right"))):
            self.assertEqual(arrange.nearest_sides(self.A, b), want)
        its = arrange.curve((0, 0), "right", (100, 0), "left")
        self.assertEqual((its[:2], its[-2:], arrange.on_curve(its, 0), arrange.on_curve(its, 1)), ((0, 0), (100, 0),
                                                                                                   (0, 0), (100, 0)))
        self.assertEqual(arrange.on_curve(its, .5), (50, 0))

    def test_a_line_round_its_boxes(self):
        rng = random.Random(4)
        round_, tried = 0, 0
        for _ in range(400):
            a, b = ((x, y, x + rng.uniform(40, 400), y + rng.uniform(30, 300)) for x, y in
                    ((rng.uniform(-900, 900), rng.uniform(-900, 900)) for _ in range(2)))
            if arrange.touches(a, b):
                continue
            for p, q in itertools.product(arrange.OUT, repeat=2):
                ends = arrange.on_side(a, p), p, arrange.on_side(b, q), q
                its = arrange.routed(*ends, a, b)
                self.assertEqual((its[:2], its[6:]), (ends[0], ends[2]))
                tried += 1
                round_ += not arrange._crosses(its, a, b)
                if not arrange._crosses(arrange.curve(*ends), a, b):
                    self.assertEqual(its, arrange.curve(*ends))
        self.assertGreater(round_ / tried, .97)
        for box, at, side in (((0, 0, 100, 50), (99, 20), "right"), ((0, 0, 100, 50), (40, 1), "top"),
                              ((0, 0, 100, 50), (50, 90), "bottom"), ((0, 0, 100, 50), (-9, 40), "left")):
            self.assertEqual(arrange.side_at(box, at), side)

    def test_snapping(self):
        dx, dy, lines = arrange.snapped((203, 1, 303, 41), [self.A, (900, 900, 901, 901)], 5)
        self.assertEqual((dx, dy, lines), (0, -1, [((0, 0), (303, 0))]))
        dx, dy, lines = arrange.snapped((3, 100, 97, 140), [self.A], 5)
        # by their middles, which are level already
        self.assertEqual((dx, dy, lines), (0, 0, [((50, 0), (50, 140))]))
        self.assertEqual(arrange.snapped((300, 300, 310, 310), [self.A], 5), (0, 0, []))

    def test_sizing(self):
        self.assertEqual(arrange.resized(self.A, "se", 10, 5, (20, 20)), (0, 0, 110, 55))
        self.assertEqual(arrange.resized(self.A, "nw", 90, 90, (20, 20)), (80, 30, 100, 50))
        self.assertEqual(arrange.resized(self.A, "e", 10, 5, (20, 20)), (0, 0, 110, 50))
        self.assertEqual(arrange.resized(self.A, "se", 100, 0, (20, 20), True), (0, 0, 200, 100))
        self.assertEqual([arrange.fine(1.23456, z) for z in (.2, 1, 3, 50, 1000)], [1, 1, 1.2, 1.23, 1.235])

    def test_several(self):
        its = {"a": self.A, "b": (200, 100, 220, 110), "c": (50, 300, 150, 320)}
        self.assertEqual(arrange.aligned(its, "left"), {"a": (0, 0), "b": (0, 100), "c": (0, 300)})
        self.assertEqual(arrange.aligned(its, "right"), {"a": (120, 0), "b": (200, 100), "c": (120, 300)})
        self.assertEqual(arrange.aligned(its, "middle"), {"a": (0, 135), "b": (200, 155), "c": (50, 150)})
        self.assertEqual(arrange.spread(its, down=True), {"a": (0, 0), "b": (200, 170), "c": (50, 300)})

    def test_a_free_place(self):
        self.assertEqual(arrange.free_place(self.A, [], 20), (0, 0))
        at = arrange.free_place(self.A, [self.A, (120, 0, 220, 50)], 20)
        self.assertFalse(any(arrange.touches((*at, at[0] + 100, at[1] + 50), o) for o in (self.A, (120, 0, 220, 50))))


if __name__ == "__main__":
    unittest.main()
