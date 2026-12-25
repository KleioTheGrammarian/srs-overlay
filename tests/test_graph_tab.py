"""The Notes graph tab (ui/graph): putting things on a graph, moving, sizing and connecting them with the mouse, writing
in them, undoing, and what other programs and the Notes tab do to the files meanwhile. As in test_notes_page.py, whose
stand-ins it uses.

Run with:  python -m unittest tests.test_graph_tab -v
"""
import json
import os
import random
import sys
import unittest
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook import arrange
from scriptorium.notebook.graph import FRAME, HEADING, NOTE, TEXT, Edge, Graph, Node, new_id, read
from scriptorium.ui.graph import kinds, menus, pane
from scriptorium.ui.graph.pane import GraphPane
from tests.test_notes_page import ILIAD, PageTest

SHIFT, CTRL = 0x1, 0x4


class GraphTest(PageTest):
    """Each test has a graph open, 1 to 1."""

    def setUp(self):
        super().setUp()
        p = mock.patch.object(menus, "menu", self.menu)
        p.start()
        self.addCleanup(p.stop)
        self.mgr.show_sidebar = lambda on: None

    def draw(self, *nodes, edges=(), **notes) -> GraphPane:
        """The tab, with a graph that has these: each (its id, its kind, where, its text)."""
        g = Graph()
        for i, kind, box, text, *more in nodes:
            g.nodes[i] = Node(i, kind, *box, text, *more)
        for i, a, b in edges:
            g.edges[i] = Edge(i, a, b)
        self.app.store.set_setting("notes_tab", "graph")
        self.app.store.set_setting("graph_list", "0")
        self.app.store.set_setting("graph_map", "0")
        p = self.show(**notes)
        path = self.book.new_note("", "Map", g.dump(), ".canvas")
        p.desk.look(now=True)
        self.settle()
        p.open(path)
        self.g, self.b, self.c = p.graph, p.graph.board, p.graph.board.c
        self.settle(.05)
        self.look_at(200, 150)
        return p.graph

    def look_at(self, x: float, y: float, zoom: float = 1.0):
        """Have this place in the middle."""
        self.b.camera.look_at((x, y), zoom)
        self.b.draw()
        self.root.update()

    def spot(self, x: float, y: float) -> tuple[int, int]:
        """Where a place of the plane is in the window."""
        px, py = self.b.camera.out((x, y))
        ox, oy = self.b.camera.origin
        return round(px - ox), round(py - oy)

    def press(self, *args, **more):
        """Press the mouse at a place of the plane; or as PageTest has it, keys."""
        if not isinstance(args[0], (int, float)):
            super().press(*args)
            return
        x, y = self.spot(*args)
        for what in ("<Motion>", "<ButtonPress-1>"):
            self.c.event_generate(what, x=x, y=y, time=self.later(), **more)
        self.root.update()

    def later(self, by: int = 5000) -> int:
        """The time of an event: a while after the last."""
        self.clock = getattr(self, "clock", 0) + by
        return self.clock

    def drag(self, x: float, y: float, x2: float, y2: float, hold: bool = False, **more):
        """Drag from one place of the plane to another."""
        a, z = self.spot(x, y), self.spot(x2, y2)
        self.c.event_generate("<Motion>", x=a[0], y=a[1])
        self.c.event_generate("<ButtonPress-1>", x=a[0], y=a[1], time=self.later(), **more)
        for t in (.2, .6, 1):
            self.c.event_generate("<B1-Motion>", x=round(a[0] + (z[0] - a[0]) * t), y=round(a[1] + (z[1] - a[1]) * t),
                                  state=0x100 | more.get("state", 0))
            self.root.update()
        if not hold:
            self.c.event_generate("<ButtonRelease-1>", x=z[0], y=z[1], **more)
            self.root.update()

    def tap(self, x: float, y: float, times: int = 1, gap: int = 700, off: int = 7, **more):
        """Click at a place of the plane, or twice: so many thousandths of a second after each other, and this many pixels off.
        Each goes to what's there on the screen by then."""
        a = self.spot(x, y)
        self.c.event_generate("<Motion>", x=a[0], y=a[1])
        at, when = (self.c.winfo_rootx() + a[0], self.c.winfo_rooty() + a[1]), self.later()
        self.root.update()
        for n in range(times):
            w = self.on_screen(*at) if n else self.c
            x, y = at[0] - w.winfo_rootx(), at[1] - w.winfo_rooty()
            for seq in ("<ButtonPress-1>", "<ButtonRelease-1>"):
                w.event_generate(seq, x=x, y=y, rootx=at[0], rooty=at[1], time=when + n * gap, **more)
            self.root.update()
            at = at[0] + off, at[1]

    def on_screen(self, x: int, y: int):
        """The widget of the page that's at a place of the screen: the canvas, or the word's panel under it."""
        area = self.g.words.area
        return area if area.winfo_ismapped() and y >= area.winfo_rooty() else self.c

    def right(self, x: float, y: float):
        """Right-click there: the menu that opens."""
        a = self.spot(x, y)
        self.c.event_generate("<ButtonPress-3>", x=a[0], y=a[1])
        self.c.event_generate("<ButtonRelease-3>", x=a[0], y=a[1])
        self.root.update()
        return next(m for m in reversed(self.menus) if m.shown)

    def box(self, i: str) -> tuple:
        """Where a node is, as whole numbers."""
        return tuple(round(v) for v in self.g.graph.nodes[i].box)

    def file(self) -> Graph:
        """The graph as its file has it, once it's saved."""
        self.assertTrue(self.g.save())
        return read(self.book.read(self.g.path).text)

    def write(self, text: str):
        """Type in what's open to be written in."""
        w = self.g.writer
        box = w.box if w._boxed() else w.editor.t
        if box is w.box:
            box.delete(0, "end")
        box.insert("insert", text)
        self.root.update()

    def word_spot(self, i: str, word: str) -> tuple[float, float]:
        """A place of the plane that's on a word."""
        for item, (node, piece, font) in self.b.painter.pieces.items():
            if node == i and word in piece.text and self.c.type(item):
                x, y = self.c.coords(item)
                x += self.b.painter.width(font, piece.text[:piece.text.index(word)]) + 4
                return self.b.camera.into(x, y + 8)
        self.fail(f"{word} isn't drawn")


A, B = ("a", TEXT, (0, 0, 100, 60), "one"), ("b", TEXT, (300, 0, 100, 60), "two")


class MovingTest(GraphTest):
    def test_moving_and_undoing(self):
        g = self.draw(A, B, edges=[("e", "a", "b")])
        with mock.patch.object(pane, "SAVE_AFTER", 60_000):                # (not saved yet, on a slow computer either)
            self.drag(50, 45, 80, 145)
        self.assertEqual((self.box("a"), self.b.chosen, g.dirty), ((30, 100, 130, 160), {"a"}, True))
        self.assertEqual(self.file().nodes, g.graph.nodes)
        self.press(self.c, "<Control-z>")
        self.assertEqual(self.box("a"), (0, 0, 100, 60))
        self.press(self.c, "<Control-y>")
        self.assertEqual(self.box("a"), (30, 100, 130, 160))
        self.press(self.c, "<Right>", "<Right>", "<Shift-Down>")
        self.assertEqual(self.box("a"), (50, 150, 150, 210))
        self.press(self.c, "<Control-z>")
        self.assertEqual(self.box("a"), (30, 100, 130, 160), "nudging is one step")

    def test_lining_up(self):
        self.draw(A, B)
        self.drag(50, 45, 345, 204, hold=True)          # its left side comes near that of the other
        self.assertEqual(len(self.b.guides), 1)
        a = self.spot(345, 204)
        self.c.event_generate("<ButtonRelease-1>", x=a[0], y=a[1])
        self.assertEqual((self.box("a")[0], self.b.guides), (300, []))

    def test_past_the_side(self):
        """What's dragged to the side of the canvas goes on, with the view."""
        self.draw(A)
        self.drag(50, 45, 50, 45 + 340, hold=True)
        a = self.b.camera.size[0] // 2, self.b.camera.size[1] - 4
        self.c.event_generate("<B1-Motion>", x=a[0], y=a[1], state=0x100)
        was = self.b.camera.y
        self.settle(.4)
        self.assertGreater(self.b.camera.y - was, 60)
        self.c.event_generate("<ButtonRelease-1>", x=a[0], y=a[1])
        stopped = self.b.camera.y
        self.settle(.1)
        self.assertEqual(self.b.camera.y, stopped)
        self.assertGreater(self.box("a")[1], 400)

    def test_a_frame_carries(self):
        g = self.draw(("f", FRAME, (-20, -20, 200, 120), "Frame"), A, B)
        self.drag(150, -30, 150, 170)                   # by the strip along its top
        self.assertEqual((self.box("f")[1], self.box("a")[1], self.box("b")[1]), (180, 200, 0))
        self.tap(100, 290)                              # inside it, beside what's there: nothing
        self.assertEqual(self.b.chosen, set())
        g.undo()
        self.assertEqual((self.box("f")[1], self.box("a")[1]), (-20, 0))

    def test_sizing(self):
        self.draw(A, ("h", HEADING, (0, 150, 200, 60), "Head"))
        self.drag(99, 59, 159, 99)
        self.assertEqual(self.box("a"), (0, 0, 160, 100))
        self.drag(1, 50, 600, 50)                       # no smaller than can be seen
        self.assertEqual(self.box("a"), (90, 0, 160, 100))
        self.drag(159, 99, 229, 99, state=SHIFT)        # with Shift, all that's in it too
        n = self.g.graph.nodes["a"]
        self.assertEqual((round(n.w), round(n.h), round(n.scale, 3)), (140, 200, 2))
        self.drag(199, 209, 299, 239)
        self.assertEqual(round(self.g.graph.nodes["h"].scale, 3), 1.5)
        self.assertEqual(self.file().nodes, self.g.graph.nodes)

    def test_choosing(self):
        g = self.draw(A, B, ("c", TEXT, (0, 200, 100, 60), "three"))
        self.drag(-30, -30, 450, 90)
        self.assertEqual(self.b.chosen, {"a", "b"})
        self.tap(50, 230, state=SHIFT)
        self.assertEqual(self.b.chosen, {"a", "b", "c"})
        self.tap(50, 45, state=CTRL)
        self.assertEqual(self.b.chosen, {"b", "c"})
        self.press(self.c, "<Control-a>", "<Delete>")
        self.assertEqual((g.graph.nodes, g.hint.winfo_ismapped()), ({}, 1))
        self.press(self.c, "<Control-z>")
        self.assertEqual(len(g.graph.nodes), 3)

    def test_the_view(self):
        g = self.draw(A)
        cam = self.b.camera
        x, y = self.spot(0, 0)
        self.c.event_generate("<MouseWheel>", x=x, y=y, delta=240)
        self.root.update()
        self.assertAlmostEqual(cam.zoom, 1.44)
        for now, was in zip(self.spot(0, 0), (x, y)):
            self.assertAlmostEqual(now, was, delta=1, msg="what's under the pointer stays there")
        x, y = self.spot(0, 0)
        self.c.event_generate("<ButtonPress-3>", x=100, y=100)
        for at in (120, 160):
            self.c.event_generate("<B3-Motion>", x=at, y=at)
        self.c.event_generate("<ButtonRelease-3>", x=160, y=160)
        self.assertEqual((self.spot(0, 0), self.menus), ((x + 60, y + 60), []))
        g.mouse.hand = True
        self.drag(500, 500, 510, 520)
        self.assertEqual(self.box("a"), (0, 0, 100, 60))
        for _ in range(80):
            self.b.zoom_at(300, 200, 2)
        self.b.draw()
        self.assertEqual((round(cam.zoom), g.toolbar.zoom_said.cget("text")), (1000000, "1,000,000×"))
        for _ in range(200):
            self.b.zoom_at(300, 200, .5)
        self.b.draw()
        self.assertEqual(g.toolbar.zoom_said.cget("text"), "1/1,000,000")
        self.press(self.c, "<Home>")
        self.root.update()
        self.assertAlmostEqual(cam.zoom, 1)
        view = [round(v) for v in cam.center]
        self.page.close()
        g.views().pop("Map.canvas")                    # (it's remembered)
        self.assertEqual([round(v) for v in g.views()["Map.canvas"][:2]], view)

    def test_small_things_far_in(self):
        """What's put on the graph from very near is as large as it always is, and comes back just where it was."""
        g = self.draw(A)
        self.look_at(50.123, 30.456, 50_000)
        g.new_text()
        self.write("μῆνις")
        self.press(g.writer.editor.t, "<Escape>")
        n = list(g.graph.nodes.values())[-1]
        self.assertLess(n.w, .01)
        self.assertEqual(self.file().nodes[n.id], n)
        self.assertTrue(any(p[1].text == "μῆνις" for p in self.b.painter.pieces.values()))


    def test_a_heading_too_far_off_to_be_drawn(self):
        g = self.draw(A, ("h", HEADING, (0, 100, 60, 30), "Head"), B)
        self.look_at(200, 100, .01)
        self.assertFalse(self.c.find_withtag(self.b.tag("h")))
        self.b.choose({"a"})
        self.b.choose({"h", "a"})
        g.undo()
        self.b.redraw(["a", "h"])
        self.assertEqual(self.b.chosen, {"h", "a"})


class ConnectingTest(GraphTest):
    def test_pulling_a_line(self):
        g = self.draw(A, B, ("c", TEXT, (300, 200, 100, 60), "three"))
        self.tap(50, 45)
        self.drag(113, 30, 350, 40)
        [e] = g.graph.edges.values()
        self.assertEqual((e.a, e.b, self.b.chosen, self.b.sides(e)), ("a", "b", {e.id}, ("right", "left")))
        self.drag(300, 30, 350, 230)                    # its end, pulled to another
        self.assertEqual([(e.a, e.b) for e in g.graph.edges.values()], [("a", "c")])
        out = json.loads(self.file().dump(self.b.sides))["edges"][0]
        self.assertEqual((out["fromSide"], out["toSide"], out["scriptorium"]), ("right", "left", {"nearest": ["from", "to"]}))
        self.press(self.c, "<Delete>")
        self.assertEqual((g.graph.edges, len(g.graph.nodes)), ({}, 3))

    def add(self, name: str):
        """Choose something by its name in the menu that's open."""
        next(r for r in self.g.adder.menu.list.rows if r.name == name).do()
        self.root.update()

    def test_pulling_to_an_empty_place(self):
        g = self.draw(A)
        self.tap(50, 45)
        self.drag(113, 30, 250, 130)
        self.add("Text box")
        self.write("two")
        self.press(g.writer.editor.t, "<Escape>")
        [e] = g.graph.edges.values()
        n = g.graph.nodes[e.b]
        self.assertEqual((n.text, round(n.x), round(n.y + 30)), ("two", 250, 130))
        g.undo()
        self.assertEqual((len(g.graph.nodes), g.graph.edges), (1, {}), "one step")

    def test_choosing_sides(self):
        g = self.draw(("a", TEXT, (300, 100, 120, 60), "One"), ("b", TEXT, (0, 100, 120, 60), "Two"))
        self.b.choose({"a"})
        self.drag(433, 130, 60, 130)                    # from the right of one to the other, which is to the left of it
        e, = g.graph.edges.values()
        self.assertEqual((e.a_side, e.b_side, self.b.sides(e)), ("", "", ("left", "right")))
        g.undo()
        self.press(self.c, "<s>")
        self.assertTrue(g.sides_on)
        self.b.choose({"a"})
        self.drag(433, 130, 118, 135)                   # and with this on, from its right side to the other's
        e, = g.graph.edges.values()
        self.assertEqual((e.a_side, e.b_side, self.b.sides(e)), ("right",) * 2 + (("right", "right"),))
        self.assertEqual([x.b_side for x in self.file().edges.values()], ["right"])
        g.change([replace(g.graph.nodes["a"], x=300, y=400)])
        self.assertEqual(self.b.sides(e), ("right", "right"))               # it stays there when they're moved
        g.undo()
        self.b.choose({e.id})
        its = self.b.path(e)
        self.drag(*its[6:], -8, 131)                    # its end is pulled to another side
        e, = g.graph.edges.values()
        self.assertEqual((e.a_side, e.b_side), ("right", "left"))
        self.b.choose({"a"})
        self.drag(433, 130, 60, 98)                     # another line, between other sides of the same two
        self.assertEqual(sorted((x.a_side, x.b_side) for x in g.graph.edges.values()), [("right", "left"), ("right", "top")])
        self.b.choose({"a"})
        self.drag(433, 130, 60, 98)
        self.assertEqual((len(g.graph.edges), g.notes.said.cget("text")), (2, "They're connected already."))
        g.undo()
        self.press(self.c, "<s>")
        self.assertFalse(g.sides_on)
        m = self.right(*arrange.on_curve(self.b.path(e), .5))
        m.items["Goes to"].click(next(k for k in m.items["Goes to"].items if "The bottom" in k))
        self.assertEqual(g.graph.edges[e.id].b_side, "bottom")
        self.right(*arrange.on_curve(self.b.path(g.graph.edges[e.id]), .5)).click("Go between the nearest sides")
        e = g.graph.edges[e.id]
        self.assertEqual((e.a_side, e.b_side, self.b.sides(e)), ("", "", ("left", "right")))
        self.right(*arrange.on_curve(self.b.path(e), .5)).click("Keep the sides it's on now")
        self.assertEqual((g.graph.edges[e.id].a_side, g.graph.edges[e.id].b_side), ("left", "right"))
        g.change(gone=[e.id])
        self.b.choose({"a"})
        self.drag(433, 130, 60, 98, state=SHIFT)        # Shift does it for one line
        e, = g.graph.edges.values()
        self.assertEqual((e.a_side, e.b_side), ("right", "top"))

    def test_a_line_that_was_there_takes_the_sides(self):
        g = self.draw(("a", TEXT, (300, 100, 120, 60), "One"), ("b", TEXT, (0, 100, 120, 60), "Two"), edges=[("e", "a", "b")])
        g.toggle_sides()
        self.b.choose({"a"})
        self.drag(433, 130, 60, 172)
        self.assertEqual([(x.id, x.a_side, x.b_side) for x in g.graph.edges.values()], [("e", "right", "bottom")])

    def test_a_new_thing_at_a_side(self):
        g = self.draw(("a", TEXT, (100, 100, 120, 60), "One"))
        g.toggle_sides()
        self.b.choose({"a"})
        self.drag(160, 173, 200, 300)
        self.add("Heading")
        e, = g.graph.edges.values()
        self.assertEqual((e.a_side, e.b_side), ("bottom", "top"))

    def test_what_a_line_says(self):
        g = self.draw(A, B, edges=[("e", "a", "b")])
        m = self.right(200, 30)
        m.click("Kind") if callable(m.items["Kind"]) else m.items["Kind"].click("contrasts with")
        e = g.graph.edges["e"]
        self.assertEqual((e.label, e.color, e.line), ("contrasts with", "2", "dashed"))
        self.right(200, 30).items["Arrow"].click("    At both")
        self.right(200, 30).click("Turn it round")
        self.assertEqual((g.graph.edges["e"].a, g.graph.edges["e"].a_arrow), ("b", True))
        self.tap(200, 30, times=2)
        self.write("so")
        self.press(g.writer.box, "<Return>")
        self.assertEqual((g.graph.edges["e"].label, self.file().edges["e"]), ("so", g.graph.edges["e"]))

    def test_kinds_of_your_own(self):
        store = self.draw(A).app.store
        self.assertEqual(kinds.kinds(store), kinds.USUAL)
        got = []
        w = kinds.KindsWindow(self.app, self.root, got.append)
        w.name.insert(0, "parodies")
        w.pick(color="1", line="dotted", arrow=False)
        w.add()
        self.assertEqual((got, kinds.kinds(store)[-1]), ([{"name": "parodies", "color": "1", "line": "dotted",
                                                           "arrow": False}],) + (got[0],))
        w = kinds.KindsWindow(self.app, self.root)
        w.remove(0)
        self.assertEqual(kinds.kinds(store)[0]["name"], "contrasts with")
        w.top.destroy()
        for wrong in ("x", '{"a":1}', '[1, {"name": 5}, {"name": "ok", "line": "?", "color": 7}]'):
            store.set_setting("graph_kinds", wrong)
            for k in kinds.kinds(store):
                Edge("e", "a", "b", **menus.as_edge(k))


class WritingTest(GraphTest):
    def test_a_quick_text(self):
        g = self.draw(A)
        self.tap(200, 200, times=2)
        self.assertTrue(g.writer.id and g.writer.new)
        self.write("some words\n" * 8)
        self.tap(-100, 250)                             # clicking elsewhere is enough
        n = list(g.graph.nodes.values())[-1]
        self.assertEqual((n.text, g.writer.id, n.h > 150), ("some words\n" * 8, "", True))
        self.assertEqual(self.file().nodes[n.id], n)
        g.undo()
        self.assertEqual(len(g.graph.nodes), 1, "one step")
        self.tap(200, 200, times=2)
        self.press(g.writer.editor.t, "<Escape>")       # with nothing written, nothing's left
        self.assertEqual((len(g.graph.nodes), g.graph.can_undo), (1, False))

    def test_double_clicks(self):
        """They needn't be quick, or in quite the same place, and a word that opens in between doesn't get in the way."""
        g = self.draw(("a", TEXT, (0, 0, 300, 100), "some English words"), ("b", TEXT, (0, 230, 300, 100),
                                                                            "then μῆνιν and more"))
        for gap, off, does in ((150, 0, True), (850, 11, True), (1200, 0, False), (300, 40, False)):
            with self.subTest(gap=gap, off=off):
                self.tap(-150, 40, times=2, gap=gap, off=off)
                self.assertEqual(bool(g.writer.id), does)
                self.assertTrue(g.writer.finish())
        self.tap(-150, 40, times=3, gap=200)            # a third doesn't end what the second began
        self.assertTrue(g.writer.id)
        g.writer.finish()
        self.tap(*self.word_spot("b", "μῆνιν"))
        self.assertTrue(g.words.area.winfo_ismapped())
        g.words.close_word()
        self.look_at(200, 150)
        self.tap(*self.word_spot("b", "μῆνιν"), times=2)
        self.assertEqual((g.writer.id, bool(g.words.word), g.writer.editor.cursor() in range(4, 8)), ("b", False, True))

    def test_clicking_in(self):
        """The first click chooses, the next writes, with the cursor there."""
        g = self.draw(("a", TEXT, (0, 0, 300, 100), "some English words"))
        self.tap(*self.word_spot("a", "English"))
        self.assertEqual((g.writer.id, self.b.chosen), ("", {"a"}))
        self.tap(*self.word_spot("a", "English"))
        self.assertEqual((g.writer.id, g.writer.editor.cursor()), ("a", 5))
        self.press(g.writer.editor.t, "<Escape>")
        self.look_at(150, 50, .5)
        self.tap(150, 80)
        self.assertEqual(g.writer.id, "", "not from afar")

    def test_a_note(self):
        g = self.draw(("n", NOTE, (0, 0, 300, 200), "H/Il.md"), ("m", NOTE, (400, 0, 300, 200), "H/Il.md"),
                      H__Il="# One\n\ntwo")
        self.tap(150, 150, times=2)
        self.write("!")
        self.settle(1.1)
        self.assertEqual(self.book.read("H/Il.md").text, "# One\n\ntwo!")
        self.press(g.writer.editor.t, "<Escape>")
        self.assertEqual({n for n, p, _ in self.b.painter.pieces.values() if p.text == "two!"}, {"n", "m"})
        self.assertFalse(g.graph.can_undo, "the note is a file of its own")

    def test_a_new_note(self):
        g = self.draw(A)
        g.new_note((200, 150))
        self.write("Fate")
        self.press(g.writer.box, "<Return>")
        self.assertEqual((g.writer.naming, bool(g.writer.id)), (False, True))
        self.write("moira")
        self.tap(-100, 280)
        n = list(g.graph.nodes.values())[-1]
        self.assertEqual((n.kind, n.text, self.book.read("Fate.md").text), (NOTE, "Fate.md", "moira"))
        self.assertEqual(self.file().nodes[n.id].text, "Fate.md")

    def test_headings_and_frames(self):
        g = self.draw(A)
        g.new_heading((0, 200))
        self.write("Head")
        self.press(g.writer.box, "<Return>")
        self.b.choose({"a"})
        g.frame_chosen()
        self.write("Frame")
        self.press(g.writer.box, "<Return>")
        self.assertEqual([(n.kind, n.text) for n in g.graph.nodes.values()], [(FRAME, "Frame"), (TEXT, "one"),
                                                                              (HEADING, "Head")])
        f = next(iter(g.graph.nodes.values()))
        self.assertEqual([round(v) for v in f.box], [-24, -24, 124, 84])
        g.new_heading((0, 300))
        self.write("")
        self.press(g.writer.box, "<Return>")
        self.assertEqual(len(g.graph.nodes), 3)

    def test_words_and_links(self):
        g = self.draw(("a", TEXT, (0, 0, 400, 160), "say μῆνιν\n\nIl. 1.2 [[Il]] [[None]]\n\n- [ ] do it"),
                      ("n", NOTE, (0, 200, 200, 80), "Il.md"), Il="x")
        self.tap(*self.word_spot("a", "μῆνιν"))
        self.assertEqual((g.words.word.sel["form"], bool(self.c.find_withtag("word"))), ("μῆνιν", True))
        g.words.close_word()
        self.look_at(200, 150)
        self.tap(*self.word_spot("a", "Il. 1.2"))
        self.assertEqual(self.app.opened, [ILIAD])
        self.tap(*self.word_spot("a", "Il"))            # (the first is the place in the Iliad)
        g.follow(g.graph.nodes["a"], next(p.link for _, p,
                                          _ in self.b.painter.pieces.values() if p.link and p.link.target == "Il"))
        self.assertEqual(self.b.chosen, {"n"})
        self.look_at(200, 150)
        self.tap(*self.word_spot("a", "☐"))
        self.assertTrue(g.graph.nodes["a"].text.endswith("[x] do it"))
        self.tap(*self.word_spot("a", "None"))
        self.assertIn("no note called", self.page.said.cget("text"))
        m = self.right(*self.word_spot("a", "say"))
        self.assertIn("Copy word", m.items)

    def test_text_to_note(self):
        g = self.draw(("a", TEXT, (0, 0, 300, 100), "# The wrath: a start\n\nmore"))
        self.right(150, 90).click("Make it a note of its own")
        n = g.graph.nodes["a"]
        self.assertEqual((n.kind, n.text, self.book.read(n.text).text), (NOTE, "The wrath a start.md",
                                                                         "# The wrath: a start\n\nmore"))
        g.undo()
        self.assertEqual(g.graph.nodes["a"].kind, TEXT)


class FilesTest(GraphTest):
    """The files: renamed, changed by others, saved in time."""
    NODES = (("n", NOTE, (0, 0, 300, 200), "Il.md"), A)

    def test_renaming(self):
        g = self.draw(*self.NODES, Il="x")
        self.b.choose({"n"})
        g.delete()
        g.undo()
        self.page.rename("Il.md", "Wrath")
        self.assertEqual((g.graph.nodes["n"].text, self.file().nodes["n"].text), ("Wrath.md", "Wrath.md"))
        g.undo() or g.redo()                            # (a step from before has the new name too)
        self.assertEqual(g.graph.nodes["n"].text if "n" in g.graph.nodes else "Wrath.md", "Wrath.md")
        self.page.rename("Map.canvas", "Chart")
        self.assertEqual((g.path, g.name.box.get()), ("Chart.canvas", "Chart"))
        g.change([replace(g.graph.nodes["a"], text="new")])
        self.assertEqual(self.file().nodes["a"].text, "new")
        self.assertFalse(self.book.exists("Map.canvas"))

    def test_changed_by_others(self):
        g = self.draw(*self.NODES, Il="x")
        self.outside("Il.md", "other words")
        self.assertTrue(any(p.text == "other words" for _, p, _ in self.b.painter.pieces.values()))
        self.outside("Il.md", None)
        self.assertFalse(g.contents.there(g.graph.nodes["n"]))
        text = self.book.read(g.path).text.replace("one", "theirs")
        self.outside(g.path, text)
        self.assertEqual(g.graph.nodes["a"].text, "theirs")
        g.change([replace(g.graph.nodes["a"], text="mine")])
        self.outside(g.path, text.replace("theirs", "theirs again"))
        self.assertTrue(g.save())
        self.settle()
        [other] = [p for p in self.page.graphs() if p != g.path]
        self.assertEqual((read(self.book.read(g.path).text).nodes["a"].text, read(self.book.read(other).text).nodes["a"].text),
                         ("mine", "theirs again"))

    def test_with_the_notes_tab(self):
        """What's written in one tab is there in the other."""
        g = self.draw(*self.NODES, Il="x")
        self.tap(150, 100, times=2)
        self.write("y")
        self.page.show_tab("notes")
        self.assertEqual((g.writer.id, self.book.read("Il.md").text), ("", "xy"))
        self.page.open("Il.md", "edit")
        self.page.note.editor.t.insert("end", "z")
        self.root.update()
        self.page.show_tab("graph")
        self.settle(.05)
        self.assertTrue(any(p.text == "xyz" for _, p, _ in self.b.painter.pieces.values()))
        self.page.show_tab("notes")
        self.page.note.set_mode("read")
        self.assertIn("LINKED FROM 1 GRAPH", self.shown())
        self.click("Map", letter=0)
        self.assertEqual((self.page.tab, g.path), ("graph", "Map.canvas"))

    def test_cannot_be_saved(self):
        g = self.draw(A)
        g.change([replace(g.graph.nodes["a"], text="new")])
        with mock.patch.object(self.page.book, "save", side_effect=PermissionError(13, "in use")):
            self.assertFalse(g.leave())
            self.assertIn("Not saved yet", self.page.said.cget("text"))
            self.assertFalse(self.page.show_tab("notes"))
            self.page.close()
        [kept] = [n for n in os.listdir(self.dir) if n.startswith("Unsaved graph")]
        with open(os.path.join(self.dir, kept), encoding="utf-8") as f:
            self.assertEqual(read(f.read()).nodes["a"].text, "new")
        self.assertTrue(g.save())

    def test_not_a_graph(self):
        self.draw(A)
        self.outside("Bad.canvas", '{"nodes": [')
        self.page.open("Bad.canvas")
        self.root.update()
        self.assertEqual((self.g.path, self.g.empty.winfo_ismapped()), ("", 1))
        self.assertIn("couldn't be opened", self.page.said.cget("text"))
        self.g.close()
        with open(self.book.full("Bad.canvas"), encoding="utf-8") as f:
            self.assertEqual(f.read(), '{"nodes": [')

    def test_from_the_list(self):
        g = self.draw(A, Il="x", H__a="1", H__b="2")
        self.page.show_list(True)
        self.root.update()
        t = self.page.tree.tree
        x, y, w, h = t.bbox("Il.md")
        at = self.spot(200, 200)
        far = self.c.winfo_rootx() + at[0] - t.winfo_rootx(), self.c.winfo_rooty() + at[1] - t.winfo_rooty()
        t.event_generate("<ButtonPress-1>", x=x + w // 2, y=y + h // 2)
        t.event_generate("<B1-Motion>", x=x + w // 2 + 20, y=y)
        t.event_generate("<B1-Motion>", x=far[0], y=far[1])
        t.event_generate("<ButtonRelease-1>", x=far[0], y=far[1], rootx=t.winfo_rootx() + far[0],
                         rooty=t.winfo_rooty() + far[1])
        self.root.update()
        self.assertEqual([n.text for n in g.graph.nodes.values()], ["one", "Il.md"])
        self.b.choose(())
        self.page._row_menu(NS(x_root=0, y_root=0), "Il.md")
        self.menus[-1].click("Show it on the graph")
        self.assertEqual([g.graph.nodes[i].text for i in self.b.chosen], ["Il.md"])
        self.page._row_menu(NS(x_root=0, y_root=0), "H/a.md")
        self.assertNotIn("Show it on the graph", self.menus[-1].items)
        self.menus[-1].click("Put it on the graph")
        self.assertIn("H/a.md", [n.text for n in g.graph.nodes.values()])
        c = self.c
        self.assertTrue(g.dropped("H", c.winfo_rootx() + 30, c.winfo_rooty() + 30))
        self.assertEqual(len(g.graph.nodes), 5)

    def test_a_click_in_the_list_opens_the_right_tab(self):
        g = self.draw(A, Il="x", H__a="1")
        p, its = self.page, self.g.path
        p.show_list(True)

        def click(path):
            p.tree.choose(path)
            self.root.update()
            x, y, w, h = p.tree.tree.bbox(path)
            for what in ("<ButtonPress-1>", "<ButtonRelease-1>"):
                p.tree.tree.event_generate(what, x=x + w // 2, y=y + h // 2)
            self.root.update()
            return p.tab, p.pane.path, p.tree.chosen
        for tab in ("graph", "notes", "links"):
            for path, its_tab in (("Il.md", "notes"), (its, "graph"), ("H/a.md", "notes")):
                with self.subTest(tab=tab, path=path):
                    p.show_tab(tab)
                    self.root.update()
                    self.assertEqual(click(path), (its_tab, path, path))
        self.assertEqual([n.text for n in g.graph.nodes.values()], ["one"])          # (nothing was put on it)

    def test_copying(self):
        g = self.draw(A, B, edges=[("e", "a", "b")])
        self.press(self.c, "<Control-a>", "<Control-c>")
        with mock.patch.object(self.root, "clipboard_get", lambda: self.copied[-1]):
            self.press(self.c, "<Control-v>")
        self.assertEqual((len(g.graph.nodes), len(g.graph.edges), len(self.b.chosen)), (4, 2, 2))
        with mock.patch.object(self.root, "clipboard_get", lambda: "words from\nelsewhere"):
            self.press(self.c, "<Control-v>")
        self.assertEqual(list(g.graph.nodes.values())[-1].text, "words from\nelsewhere")
        self.press(self.c, "<Control-a>", "<Control-x>")
        self.assertEqual(g.graph.nodes, {})

    def test_finding(self):
        g = self.draw(A, ("b", TEXT, (5000, 0, 100, 60), "μῆνιν"), ("n", NOTE, (0, 9000, 300, 200), "Il.md"), Il="μῆνις")
        g.find("μηνι")
        self.assertEqual((g.finder.said.cget("text"), self.b.chosen), ("1 of 2", {"b"}))
        g.finder.step(1)
        self.assertEqual(self.b.chosen, {"n"})
        self.assertTrue(set(self.b._shown) == {"n"})
        self.press(g.finder.box, "<Escape>")
        self.assertFalse(g.finder.is_open)
        self.page.show_tab("notes")
        self.page.search_for("one")
        self.page.found.open(0)
        self.assertEqual((self.page.tab, self.b.chosen), ("graph", {"a"}))

    def test_the_tutorials_graphs(self):
        """Each opens, with its notes and graphs there; without the texts and dictionaries too, which there are none of here."""
        g = self.draw()
        self.page.open_tutorial()
        self.settle()
        self.assertEqual((g.path, self.page.tab), ("Tutorial/4 A first graph.canvas", "graph"))
        for path in [e.path for e in self.page.book.walk() if e.graph and e.path.startswith("Tutorial/")]:
            with self.subTest(path):
                self.page.open(path)
                self.settle()
                self.assertGreater(len(g.graph.nodes), 10)
                self.assertTrue(all(g.contents.there(n) for n in g.graph.nodes.values() if n.kind != "app"))
                self.assertFalse(self.page.said.cget("text"))
        self.page.open("Tutorial/Homer and Vergil/The two openings.canvas")
        self.settle()
        n = next(n for n in g.graph.nodes.values() if n.of.get("kind") == "passage" and "Aeneid" in n.title)
        self.assertEqual(g.contents.name(n), f"{n.title} · not in your library")
        g.sources.open_node(n)
        self.assertIn("isn't in your library", self.page.said.cget("text"))
        g.sources.open_node(next(n for n in g.graph.nodes.values() if n.of.get("kind") == "meaning"))
        self.assertIn("dictionaries", self.page.said.cget("text"))


class AnythingTest(GraphTest):
    def test_the_canvas_is_right_after_anything(self):
        """Whatever is done, what's on the canvas is what drawing it all afresh gives, and undoing it all gives back the
        start."""
        rng = random.Random(5)
        g = self.draw(*[(f"n{k}", rng.choice([TEXT, TEXT, FRAME, HEADING]), (rng.randrange(-300, 600), rng.randrange(-200,
                                                                                                                     400),
                        rng.randrange(60, 300), rng.randrange(40, 200)), f"word {k}") for k in range(14)])
        first = g.graph.nodes.copy()

        def drawn():
            """What's drawn, in its order, with each item where it is (but the grid, and what shows what's chosen)."""
            c, out = self.c, []
            for i in c.find_all():
                tags = c.gettags(i)
                if not {"grid", "over", "word"} & set(tags):
                    out.append((c.type(i), tuple(round(v) for v in c.coords(i)), c.itemcget(i, "fill"),
                                next(self.b._ids[t] for t in tags if t in self.b._ids)))
            return out
        for step in range(120):
            its = list(g.graph.nodes)
            do = rng.randrange(9)
            some = rng.sample(its, min(len(its), rng.randrange(1, 4)))
            if do == 0:
                self.b.pan(rng.randrange(-300, 300), rng.randrange(-300, 300))
            elif do == 1:
                self.b.zoom_at(300, 300, rng.choice([.5, .8, 1.3, 2]))
            elif do == 2 and its:
                nodes = [g.graph.nodes[i] for i in some]
                self.b.show_moving([replace(n, x=n.x + 40 / self.b.camera.k) for n in nodes], (40, 0))
                self.b.moving = {}
                g.change([replace(n, x=n.x + 40 / self.b.camera.k) for n in nodes])
            elif do == 3 and len(its) > 1:
                g.connect(*rng.sample(its, 2))
            elif do == 4 and its:
                g.change(gone=some[:1])
            elif do == 5:
                g.change([Node(new_id(), rng.choice([TEXT, FRAME]), rng.randrange(-300, 600), rng.randrange(-200, 400),
                               150, 90, f"s{step}")])
            elif do == 6 and its:
                self.b.choose(some)
                g.reorder(rng.random() < .5)
            elif do == 7:
                rng.choice([g.undo, g.redo])()
            elif its:
                self.b.choose(some)
            if not .02 < self.b.camera.zoom < 20:
                self.b.fit()
            self.root.update()
            while self.b._job or self.b._draw_job:
                self.root.update()
            now = drawn()
            self.b.draw()
            while self.b._job:
                self.root.update()
            self.assertEqual({x[3] for x in now}, {x[3] for x in drawn()}, (step, do))
            order = [x[3] for x in now if g.graph.nodes.get(x[3]) and g.graph.nodes[x[3]].kind != FRAME]
            again = [x[3] for x in drawn() if g.graph.nodes.get(x[3]) and g.graph.nodes[x[3]].kind != FRAME]
            self.assertEqual(order, again, (step, do))
        while g.graph.undo():
            pass
        self.assertEqual((g.graph.nodes, g.graph.edges), (first, {}))


if __name__ == "__main__":
    unittest.main()
