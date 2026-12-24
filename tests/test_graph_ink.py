"""Writing by hand on the notes graph (ui/graph/pen.py, ink.py), and pictures and web links on it (pictures.py): with the
mouse, as in test_graph_tab.py.

Run with:  python -m unittest tests.test_graph_ink -v
"""
import io
import json
import math
import os
import random
import sys
import tkinter as tk
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook.graph import FILE, FRAME, NOTE, PAD, TEXT, WEB, Graph, Node, read
from scriptorium.notebook.ink import Stroke
from scriptorium.ui import notes_desk
from scriptorium.ui.graph import ink, pane
from scriptorium.ui.graph.contents import called
from scriptorium.ui.platform import system
from tests.test_graph_tab import GraphTest

try:
    from PIL import Image
except ImportError:
    Image = None

A, P = ("a", TEXT, (0, 0, 100, 60), "one"), ("p", PAD, (200, 0, 240, 200), "ruled")


def loop(x: float, y: float, r: float, n: int = 24) -> list[tuple[float, float]]:
    """The places a hand goes through that draws a circle."""
    return [(x + r * math.cos(i * 6.3 / n), y + r * math.sin(i * 6.3 / n)) for i in range(n + 1)]


class InkTest(GraphTest):
    def hand(self, *places, up: bool = True):
        """Go through these places of the plane with the button down."""
        its = [self.spot(*p) for p in places]
        self.c.event_generate("<Motion>", x=its[0][0], y=its[0][1])
        self.c.event_generate("<ButtonPress-1>", x=its[0][0], y=its[0][1], time=self.later())
        for x, y in its[1:]:
            self.c.event_generate("<B1-Motion>", x=x, y=y, state=0x100, time=self.later(8))
        if up:
            self.c.event_generate("<ButtonRelease-1>", x=its[-1][0], y=its[-1][1], time=self.later(8))
        self.root.update()

    @property
    def strokes(self) -> list[Stroke]:
        return list(self.g.graph.strokes.values())

    def ink_box(self, s: Stroke) -> tuple:
        return tuple(round(v) for v in s.box)

    def kept(self) -> Graph:
        """The graph as its files have it, once it's saved."""
        g = self.file()
        its = self.book.read_ink(self.g.path)
        if its is not None:
            g.read_ink(its.text)
        return g


class PenTest(InkTest):
    def test_the_keys_turn_them_on_and_off(self):
        g = self.draw(A)
        self.c.focus_force()
        on = []
        for key in ("b", "b", "b", "e", "e", "E", "B", "Escape"):
            self.press(self.c, f"<Key-{key}>")
            on.append((g.pen.tool, g.toolbar.tools["pen"].on, g.toolbar.tools["eraser"].on,
                       bool(g.toolbar.options.winfo_ismapped())))
        pen, eraser, off = ("pen", True, False, True), ("eraser", False, True, True), ("", False, False, False)
        self.assertEqual(on, [pen, off, pen, eraser, off, eraser, pen, off])
        g.toolbar.tools["pen"].event_generate("<ButtonRelease-1>", x=2, y=2)
        self.assertEqual(g.pen.tool, "pen")
        g.toolbar.tools["pan"].event_generate("<ButtonRelease-1>", x=2, y=2)
        self.assertEqual((g.pen.tool, g.mouse.hand), ("", True))
        g.pen.turn("eraser")
        self.assertFalse(g.mouse.hand)

    def test_the_keys_type_letters_elsewhere(self):
        g = self.draw(A)
        g.write("a")
        self.root.update()
        t = g.writer.editor.t
        t.focus_force()
        self.press(t, "<Key-b>", "<Key-e>")
        self.assertEqual((g.pen.tool, "be" in g.writer.editor.text), ("", True))

    def test_the_keys_in_the_list_of_folders(self):
        g = self.draw(A)
        self.page.show_list(True)
        self.root.update()
        t = g.notes.tree.tree
        t.focus_force()
        self.press(t, "<Key-b>")
        self.assertEqual((g.pen.tool, self.root.focus_get()), ("pen", self.c))

    def test_writing(self):
        g = self.draw(A)
        g.pen.turn("pen")
        self.hand(*loop(150, 150, 40))
        s = self.strokes[0]
        self.assertEqual((len(self.strokes), s.pad, s.color), (1, "", ""))
        for v, wanted in zip(s.box, (110, 110, 190, 190)):
            self.assertAlmostEqual(v, wanted, delta=4)
        self.assertEqual(self.c.find_withtag("wet"), ())
        self.assertEqual(self.box("a"), (0, 0, 100, 60))
        self.hand((40, 30), (41, 30))                   # over a text: it isn't moved or opened
        self.assertEqual((len(self.strokes), g.writer.id, self.b.chosen), (2, "", set()))
        self.assertEqual(self.kept().strokes, g.graph.strokes)
        for wanted in (1, 0, 1, 2):
            (g.undo if len(self.strokes) > wanted else g.redo)()
            self.assertEqual(len(self.strokes), wanted)

    def test_a_dot(self):
        self.draw(A).pen.turn("pen")
        self.hand((150, 150))
        box = self.strokes[0].box
        self.assertTrue(1 < box[2] - box[0] < 8 and 148 < box[0] < 152)

    def test_as_wide_at_any_zoom(self):
        g = self.draw(A)
        g.pen.turn("pen")
        for zoom in (1.0, 40.0, .02):
            self.look_at(0, 0, zoom)
            self.hand(*((x / zoom, 20 / zoom) for x in range(0, 100, 5)))
            s = self.strokes[-1]
            self.assertAlmostEqual((s.box[2] - s.box[0]) * zoom, 95, delta=6)
            self.assertTrue(1.5 < max(s.points[2::3]) * zoom < 5, zoom)

    def test_the_pen_is_remembered(self):
        g = self.draw(A)
        g.pen.turn("pen")
        g.pen.set(color="4", size="thick")
        self.hand((0, 100), (50, 120), (90, 100))
        self.assertEqual(self.strokes[0].color, "4")
        self.assertGreater(max(self.strokes[0].points[2::3]), 4)
        self.assertEqual(json.loads(self.app.store.setting("graph_pen")), {"color": "4", "size": "thick", "nib": "",
                                                                                "part": False})
        for odd in ("[1]", "{", '{"color": 5, "size": "huge", "nib": ["x"], "part": 3}'):
            self.app.store.set_setting("graph_pen", odd)
            pen = pane.Pen(g)
            self.assertEqual((pen.color, pen.size, pen.nib, pen.part), ("", "medium", "", False))

    @unittest.skipUnless(Image, "needs Pillow")
    def test_a_broad_nib(self):
        """Up to the right it writes thin, and down to the right thick; and it's shown so, and kept."""
        g = self.draw(A)
        g.pen.turn("pen")
        self.root.update()
        g.toolbar.nib_opts["broad"].event_generate("<ButtonRelease-1>")
        x, y = self.spot(150, 150)
        self.c.event_generate("<Motion>", x=x, y=y)
        self.assertEqual(len(self.c.find_withtag("rubber")), 1)
        inks = []
        for way in (1, -1):
            self.hand(*((100 + i * 5, 150 + way * i * 5) for i in range(20)), up=False)
            self.assertEqual({self.c.type(i) for i in self.c.find_withtag("wet")}, {"polygon"})
            x, y = self.spot(195, 150 + way * 95)
            self.c.event_generate("<ButtonRelease-1>", x=x, y=y)
            inks.append(sum(sum(its[2].getchannel("A").histogram()[128:]) for its in self.b.ink._tiles.values()))
        self.assertGreater(inks[0], 3 * (inks[1] - inks[0]))
        self.assertEqual([s.nib for s in self.strokes], ["broad"] * 2)
        self.assertEqual(self.kept().strokes, g.graph.strokes)
        self.assertEqual(json.loads(self.app.store.setting("graph_pen"))["nib"], "broad")
        with mock.patch.object(ink, "Image", None):
            self.b.draw()
            self.assertEqual({self.c.type(i) for i in self.c.find_withtag("ink")}, {"polygon"})

    def test_its_choices_in_a_narrow_window(self):
        g = self.draw(A)
        self.root.geometry("460x600")
        self.root.update()
        g.pen.turn("pen")
        self.root.update()
        self.assertLess(g.toolbar.options.winfo_x() + g.toolbar.options.winfo_width(), self.c.winfo_width())

    def test_moving_about_while_the_pen_is_on(self):
        g = self.draw(A)
        g.pen.turn("pen")
        was = self.b.camera.zoom
        self.c.event_generate("<MouseWheel>", x=50, y=50, delta=120)
        self.assertGreater(self.b.camera.zoom, was)
        self.c.focus_force()
        self.press(self.c, "<KeyPress-space>")
        x = self.b.camera.into(0, 0)
        self.hand((0, 0), (30, 30), (60, 60))
        self.assertNotEqual(self.b.camera.into(0, 0), x)
        self.assertEqual(self.strokes, [])

    def test_nothing_is_redrawn_or_saved_meanwhile(self):
        g = self.draw(A)
        g.pen.turn("pen")
        self.hand((0, 100), (30, 110), (60, 100), up=False)
        self.b.draw_soon()
        g._save_now()
        self.press(self.c, "<Control-z>", "<Key-Home>")
        self.settle(.1)
        self.assertEqual(len(self.c.find_withtag("wet")), 3)
        x, y = self.spot(60, 100)
        self.c.event_generate("<ButtonRelease-1>", x=x, y=y)
        self.settle(.15)
        self.assertEqual((len(self.strokes), self.b._draw_job), (1, None))

    def test_handwriting_that_cannot_be_read(self):
        """The graph is shown without it, and the file isn't touched until something else is written; and then it's kept."""
        g = self.draw(A)
        path, full = g.path, self.book.full(g.path[:-len(".canvas")] + ".ink")
        g.shut()
        with open(full, "w", encoding="utf-8") as f:
            f.write("{not ink")
        g.open(path)
        self.assertIn("can't be read", g.notes.said.cget("text"))
        self.settle()
        self.look_at(100, 100)
        self.drag(50, 45, 80, 145)
        step = g.graph.can_undo
        g.look(False)
        self.assertTrue(g.save() and step and g.graph.can_undo)
        with open(full, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{not ink")
        g.pen.turn("pen")
        self.hand((0, 200), (40, 210), (80, 200))
        self.assertEqual(len(self.kept().strokes), 1)
        kept = [n for n in os.listdir(self.book.full("")) if n.endswith(".ink") and "changed elsewhere" in n]
        self.assertEqual(len(kept), 1)

    def test_leaving_in_the_middle_of_a_line(self):
        g = self.draw(A)
        g.pen.turn("pen")
        self.hand((0, 100), (30, 110), (60, 100), up=False)
        self.assertTrue(g.leave())
        self.assertEqual(len(self.kept().strokes), 1)

    def test_what_is_shown(self):
        """The strokes are on the canvas where they were written, whether as tiles or as lines."""
        g = self.draw(A)
        g.pen.turn("pen")
        self.hand(*loop(150, 150, 40))
        for pillow in (True, False):
            if not pillow:
                p = mock.patch.object(ink, "Image", None)
                p.start()
                self.addCleanup(p.stop)
            self.b.draw()
            self.settle(.1)
            its = self.c.find_withtag("ink")
            self.assertTrue(its)
            self.assertEqual({self.c.type(i) for i in its}, {"image" if pillow and Image else "line"})
            self.b.pan(-3000, 0)
            self.assertEqual(self.c.find_withtag("ink"), ())
            self.b.pan(3000, 0)
            self.settle(.1)
            self.assertTrue(self.c.find_withtag("ink"))
            g.undo()
            self.assertEqual(self.c.find_withtag("ink"), ())
            g.redo()
            self.assertTrue(self.c.find_withtag("ink"))


class EraserTest(InkTest):
    def lines(self, *ys):
        """Lines across, at these heights."""
        g = self.draw(A)
        g.pen.turn("pen")
        for y in ys:
            self.hand(*((x, y) for x in range(-100, 101, 10)))
        g.pen.turn("eraser")
        return g

    def test_whole_lines(self):
        g = self.lines(100, 130, 160)
        self.hand((0, 90), (0, 100), (0, 135))          # across two of them: one step to undo
        self.assertEqual([round(s.box[1] / 10) for s in self.strokes], [16])
        g.undo()
        self.assertEqual(len(self.strokes), 3)
        self.hand((0, 145), (5, 145))                   # between two of them
        self.assertEqual(len(self.strokes), 3)
        self.hand((90, 40), (90, 200))                  # so quickly that it was never on them
        self.assertEqual(self.strokes, [])

    def test_each_time_is_a_step(self):
        g = self.lines(100, 130)
        self.hand((0, 100), (5, 100))
        self.hand((0, 130), (5, 130))
        self.assertEqual(self.strokes, [])
        g.undo()
        self.assertEqual(len(self.strokes), 1)

    def test_only_what_its_on(self):
        g = self.lines(100)
        g.pen.set(part=True)
        self.hand((0, 80), (0, 95), (0, 120))
        self.assertEqual(len(self.strokes), 2)
        left, right = sorted(self.strokes, key=lambda s: s.x)
        self.assertTrue(-20 < left.box[2] < -5 and 5 < right.box[0] < 20)
        self.assertEqual(self.kept().strokes, g.graph.strokes)
        g.undo()
        self.assertEqual(len(self.strokes), 1)

    def test_undone_it_lies_where_it_did(self):
        g = self.lines(100, 130, 160)
        its = [s.id for s in self.strokes]
        self.hand((0, 100), (5, 100))
        self.hand((0, 125), (0, 135))
        g.undo()
        g.undo()
        self.assertEqual([s.id for s in self.strokes], its)

    def test_its_circle(self):
        self.lines()
        x, y = self.spot(0, 0)
        self.c.event_generate("<Motion>", x=x, y=y)
        self.assertEqual(len(self.c.find_withtag("rubber")), 1)
        self.g.pen.turn("eraser")
        self.assertEqual(self.c.find_withtag("rubber"), ())

    def test_notes_stay(self):
        g = self.lines(100)
        self.hand((50, 10), (50, 50))
        self.assertIn("a", g.graph.nodes)


class ChoosingTest(InkTest):
    def lines(self):
        g = self.draw(A, ("f", FRAME, (-250, -40, 200, 200), "Frame"))
        g.pen.turn("pen")
        self.hand(*loop(-150, 60, 30))                  # in the frame
        self.hand(*loop(150, 150, 30))
        g.pen.turn("pen")
        return g

    def test_moving_one(self):
        g = self.lines()
        _, s = self.strokes
        self.drag(180, 150, 200, 170)
        self.assertEqual((self.b.chosen, self.b.ink.lifted, self.c.find_withtag("lifted")), ({s.id}, set(), ()))
        self.assertEqual([round(b - a) for a, b in zip(s.box, self.strokes[1].box)], [20] * 4)
        self.press(self.c, "<Right>")
        self.assertEqual(round(self.strokes[1].x - s.x), 30)
        self.press(self.c, "<Control-z>", "<Control-z>")
        self.assertEqual(self.strokes[1], s)
        self.press(self.c, "<Delete>")
        self.assertEqual(len(self.strokes), 1)
        self.assertEqual(self.kept().strokes, g.graph.strokes)

    def test_a_frame_takes_it_along(self):
        self.lines()
        a, b = self.strokes
        self.drag(-100, -50, -100, -10)                 # by the strip along its top
        self.assertEqual([round(s.y - was.y) for s, was in zip(self.strokes, (a, b))], [40, 0])
        self.press(self.c, "<Control-c>")
        with mock.patch.object(tk.Misc, "clipboard_get", lambda *a, **k: self.copied[-1]):
            self.press(self.c, "<Control-v>")
        self.assertEqual((len(self.strokes), len(self.g.graph.nodes)), (3, 3))

    def test_a_box_round_it(self):
        g = self.lines()
        self.drag(110, 110, 200, 200)
        self.assertEqual(self.b.chosen, {self.strokes[1].id})
        m = self.right(180, 150)
        m.items["Colour"].items["    Red"]()
        self.assertEqual([s.color for s in self.strokes], ["", "1"])
        g.frame_chosen()
        frame = [n for n in g.graph.nodes.values() if n.kind == FRAME][0]
        self.assertTrue(frame.x < 120 and frame.x + frame.w > 180)

    def test_choosing_everything(self):
        g = self.lines()
        self.press(self.c, "<Control-a>")
        self.assertEqual(len(self.b.chosen), 4)
        self.assertEqual(tuple(round(v / 50) for v in self.b.extent()), (-5, -1, 4, 4))
        g.delete()
        self.assertEqual((self.strokes, g.graph.nodes), ([], {}))


class PadTest(InkTest):
    def test_whats_written_on_a_pad_goes_with_it(self):
        g = self.draw(A, P)
        g.pen.turn("pen")
        self.hand(*loop(300, 100, 30))
        s = self.strokes[0]
        self.assertEqual((s.pad, self.ink_box(s)[0] // 10), ("p", 6))
        g.pen.turn("pen")
        self.drag(210, 190, 250, 230)
        self.assertEqual((self.box("p")[:2], self.strokes), ((240, 40), [s]))
        self.assertEqual(self.kept().strokes, g.graph.strokes)
        self.assertEqual(self.kept().nodes["p"].kind, PAD)
        self.press(self.c, "<Control-d>")
        pads = [n.id for n in g.graph.nodes.values() if n.kind == PAD]
        self.assertEqual(sorted(s.pad for s in self.strokes), sorted(pads))
        self.press(self.c, "<Delete>")
        self.assertEqual(self.strokes, [s])
        self.b.choose(["p"])
        g.delete()
        self.assertEqual(self.strokes, [])
        g.undo()
        self.assertEqual(self.strokes, [s])

    def test_rubbing_it_all_out_at_once(self):
        """Also when it's a graph that was just opened, and nothing on it has been touched yet."""
        g = self.draw(A, P)
        g.pen.turn("pen")
        self.hand(*loop(300, 100, 30))
        self.hand(*loop(320, 120, 30))
        g.pen.turn("pen")
        self.assertTrue(g.leave())
        path = g.path
        g.shut()
        g.open(path)
        self.assertEqual(len(self.strokes), 2)
        self.right(300, 180).click("Rub it all out")
        self.assertEqual((self.strokes, self.kept().strokes, self.b.ink._pads["p"].on), ([], {}, {}))
        g.undo()
        self.assertEqual(len(self.kept().strokes), 2)

    def test_only_its_own_part_is_rubbed(self):
        g = self.draw(P)
        g.pen.turn("pen")
        self.hand((300, 100), (400, 100), (500, 100))   # beyond the pad's side: there it can't be seen
        g.pen.turn("eraser")
        self.hand((480, 60), (480, 140))
        self.assertEqual(len(self.strokes), 1)
        self.hand((400, 60), (400, 140))
        self.assertEqual(self.strokes, [])

    def test_a_larger_pad(self):
        """Pulled with Shift, what's written on it grows too; without, there's more room."""
        g = self.draw(P)
        g.pen.turn("pen")
        self.hand((220, 20), (260, 60))
        g.pen.turn("pen")
        s = self.strokes[0]
        self.drag(440, 200, 540, 260)
        self.assertEqual((self.box("p"), g.graph.nodes["p"].scale, self.strokes), ((200, 0, 540, 260), 1, [s]))
        self.drag(540, 260, 608, 312, state=0x1)
        self.assertAlmostEqual(g.graph.nodes["p"].scale, 1.2, delta=.02)
        self.assertEqual(self.strokes, [s])
        g.pen.turn("pen")
        self.hand((320, 120), (360, 160))
        self.assertAlmostEqual(self.strokes[1].x, 100, delta=2)

    def test_a_new_pad(self):
        g = self.draw(A)
        g.new_pad((200, 100))
        i = next(n.id for n in g.graph.nodes.values() if n.kind == PAD)
        self.assertEqual((g.pen.tool, g.graph.nodes[i].text), ("pen", ""))
        g.pen.turn("pen")
        m = self.right(200, 150)
        self.assertNotIn("Write in it", m.items)
        m.items["Paper"].items["    Ruled"]()
        self.assertEqual(g.graph.nodes[i].text, "ruled")
        self.tap(200, 150, times=2)                     # a double click: the pen
        self.assertEqual((g.pen.tool, g.writer.id), ("pen", ""))

    def test_the_lines_on_its_paper(self):
        n = Node("p", PAD, 0, 0, 200, 200, "ruled")
        self.assertEqual([round(y) for y, _ in ink.ruling(n, 1, 0, 200)], [32, 64, 96, 128, 160, 192])
        self.assertEqual([round(y) for y, _ in ink.ruling(n, 2, 100, 200)], [128, 192])
        letters = ink.ruling(Node("p", PAD, 0, 0, 200, 300, "letters"), 1, 0, 300)
        self.assertEqual([round(y) for y, strong in letters if strong], [84, 224])
        self.assertEqual((ink.ruling(Node("p", PAD, 0, 0, 9, 9, ""), 1, 0, 9), ink.ruling(n, .01, 0, 9)), ([], []))

    def test_very_near_and_far(self):
        g = self.draw(P)
        g.pen.turn("pen")
        self.hand(*loop(300, 100, 30))
        for zoom in (.001, .1, 3, 50, 4000):
            self.look_at(300, 70, zoom)
            self.settle(.05)
            self.assertLess(len(self.c.find_all()), 400, zoom)


@unittest.skipUnless(Image, "needs Pillow")
class PictureTest(InkTest):
    def picture(self, name: str = "Vase.png", size: tuple[int, int] = (800, 400)) -> str:
        out = io.BytesIO()
        Image.new("RGB", size, "#884422").save(out, "PNG")
        return self.book.add_file("Pictures", name, out.getvalue())

    def test_putting_one_on(self):
        g = self.draw(A)
        path = os.path.join(self.dir, "Chosen.png")
        Image.new("RGB", (800, 400), "#884422").save(path)
        with mock.patch.object(notes_desk.filedialog, "askopenfilename", return_value=path):
            self.assertTrue(g.new_picture((200, 100)))
        n = next(n for n in g.graph.nodes.values() if n.kind == FILE)
        self.assertEqual((n.text[:-4], n.w, n.h, n.picture), ("Pictures/Chosen", 420, 210, True))
        self.assertEqual(self.file().nodes, g.graph.nodes)
        self.assertEqual({self.c.type(i) for i in self.c.find_withtag(self.b.tag(n.id))}, {"image", "rectangle"})
        with mock.patch.object(notes_desk.filedialog, "askopenfilename", return_value=""):
            self.assertFalse(g.new_picture((200, 100)))

    def test_it_keeps_its_proportions(self):
        path = self.picture()
        self.draw(("v", FILE, (0, 0, 200, 100), path))
        self.drag(200, 100, 300, 120)
        x, y, x2, y2 = self.box("v")
        self.assertAlmostEqual((x2 - x) / (y2 - y), 2, delta=.05)
        self.assertGreater(x2, 230)
        self.drag(x2, y2 / 2, x2 + 40, y2 / 2)          # by its side: it's moved
        self.assertAlmostEqual(self.box("v")[2] - self.box("v")[0], x2 - x, delta=1)

    def test_opening_it(self):
        path = self.picture()
        self.draw(("v", FILE, (0, 0, 200, 100), path), ("w", FILE, (0, 200, 200, 100), "Pictures/gone.png"))
        with mock.patch.object(system, "open_path") as opened:
            self.tap(100, 50, times=2)
            opened.assert_called_once_with(self.book.full(path))
            self.tap(100, 250, times=2)
            opened.assert_called_once()

    def test_one_in_a_note(self):
        self.picture()
        self.draw(("n", NOTE, (0, 0, 300, 400), "With.md"), ("t", TEXT, (400, 0, 200, 300), "![[Vase.png|100]]\n\nafter"),
                  With="Before\n\n![[Vase.png]]\n\nAfter")
        got = {node: piece for node, piece, _ in self.b.painter.pieces.values() if piece.look == "picture"}
        self.assertEqual((set(got), got["t"].w), ({"n", "t"}, 100))
        self.assertGreater(got["n"].w, 200)

    def test_one_that_cannot_be_read(self):
        with open(self.book.full(self.book.add_file("Pictures", "Bad.png", b"\x89PNG nothing")), "rb"):
            pass
        self.draw(("v", FILE, (0, 0, 200, 100), "Pictures/Bad.png"), ("t", TEXT, (300, 0, 200, 100), "![[Bad.png]]"),
                  ("u", FILE, (0, 300, 200, 100), "../../secret.png"))
        self.settle(.1)
        self.assertEqual([self.c.type(i) for i in self.c.find_withtag(self.b.tag("v"))][0], "rectangle")

    def test_very_near(self):
        self.draw(("v", FILE, (0, 0, 200, 100), self.picture()))
        for zoom in (.01, 5, 300, 10000):
            self.look_at(100, 50, zoom)
            for i in self.c.find_withtag("node"):
                if self.c.type(i) == "image":
                    img = self.c.itemcget(i, "image")
                    self.assertLess(int(self.root.tk.call("image", "width", img)), 4000)


class WebTest(InkTest):
    ADDRESS = "https://www.example.org/a_long_page/about/*Homer*/and/more?x=1#part"

    def test_putting_one_on(self):
        g = self.draw(A)
        with mock.patch.object(tk.Misc, "clipboard_get", lambda *a, **k: f" {self.ADDRESS} "):
            g.paste((200, 100))
        n = next(n for n in g.graph.nodes.values() if n.kind == WEB)
        self.assertEqual((n.text, g.writer.id), (self.ADDRESS, n.id))
        self.write("Homer online")
        self.assertTrue(g.writer.finish())
        self.assertEqual((g.graph.nodes[n.id].title, self.file().nodes), ("Homer online", g.graph.nodes))
        with mock.patch.object(g.desk, "follow") as follow:
            self.tap(*self.word_spot(n.id, "https"))
            self.assertEqual(follow.call_args[0][0].target, self.ADDRESS)

    def test_what_isnt_an_address(self):
        g = self.draw(A)
        for text in ("", "javascript:alert(1)", "file:///C:/Windows", "two words"):
            with mock.patch.object(pane, "ask_text", return_value=text):
                g.new_web((0, 100))
        self.assertEqual(len(g.graph.nodes), 1)
        with mock.patch.object(pane, "ask_text", return_value="example.org/x"):
            g.new_web((0, 100))
        self.assertEqual([n.text for n in g.graph.nodes.values()][1], "https://example.org/x")

    def test_what_its_called(self):
        for address, name in (("https://www.x.org/", "x.org"), ("http://x.org/a/b?c=d", "x.org/a/b"), ("mailto:a@x.org",
                                                                                                       "a@x.org")):
            self.assertEqual(called(address), name)


class ManyTest(InkTest):
    def test_anything_at_all_can_be_undone(self):
        """Writing, rubbing, moving and deleting at random; then back to the start, and on again."""
        rng = random.Random(8)
        g = self.draw(A, P, ("f", FRAME, (-300, -200, 280, 300), "F"))
        steps = [dict(g.graph.strokes)]
        for _ in range(60):
            what, x, y = rng.randrange(6), rng.uniform(-250, 400), rng.uniform(-150, 200)
            tool = {0: "pen", 1: "pen", 2: "pen", 3: "eraser"}.get(what, "")
            if g.pen.tool != tool:
                g.pen.turn(tool or g.pen.tool)
            if tool:
                g.pen.part = rng.random() < .5
                self.hand(*((x + rng.uniform(-40, 40), y + rng.uniform(-40, 40)) for _ in range(6)))
            elif what == 4:
                self.b.choose(rng.sample([*g.graph.nodes, *g.graph.strokes],
                                         min(3, len(g.graph.nodes) + len(g.graph.strokes))))
                self.press(self.c, "<Right>", "<Down>")
            elif g.graph.strokes:
                self.b.choose([rng.choice([*g.graph.strokes])])
                g.delete()
            steps.append(dict(g.graph.strokes))
        its, nodes = dict(g.graph.strokes), dict(g.graph.nodes)
        self.assertEqual((self.kept().strokes, self.kept().nodes), (its, nodes))
        while g.graph.can_undo:
            g.undo()
        self.assertEqual(g.graph.strokes, {})
        while g.graph.can_redo:
            g.redo()
        self.assertEqual((g.graph.strokes, g.graph.nodes), (its, nodes))
        self.assertEqual(read(g.graph.dump(self.b.sides)).nodes, nodes)


if __name__ == "__main__":
    unittest.main()
