"""The last parts of the notes, in their windows: a graph on a graph, presenting, saving as a picture, templates, the link
map, and the side panel's line that says which notes have a word.

Run with:  python -m unittest tests.test_graph_finishing -v"""
import os
import sys
import time
import unittest
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.core import look
from scriptorium.notebook import drawing
from scriptorium.notebook.graph import APP, FILE, FRAME, HEADING, NOTE, PAD, TEXT, Graph, Node, read
from scriptorium.notebook.ink import BROAD, Stroke
from scriptorium.ui import link_map_pane, template_dialog
from scriptorium.ui.graph import picture_dialog, present
from scriptorium.ui.graph.picture_dialog import PictureDialog
from scriptorium.ui.graph.sheet import part_of
from scriptorium.ui.in_notes_line import InNotesLine
from scriptorium.ui.template_dialog import TemplateDialog
from tests.test_graph_things import ThingsTest
from tests.test_notes_page import PageTest


def a_graph(*nodes: Node) -> str:
    g = Graph()
    g.change(nodes)
    return g.dump()


class Case(ThingsTest):
    def setUp(self):
        super().setUp()
        for module in (picture_dialog, template_dialog):
            for name, instead in (("style_window", lambda top: top.attributes("-alpha", 0.02)), ("bring_forward",
                                                                                                 lambda *a, **k: None)):
                p = mock.patch.object(module, name, instead)
                p.start()
                self.addCleanup(p.stop)

    def texts(self, tag: str = "all") -> str:
        return " ".join(self.c.itemcget(k, "text") for k in self.c.find_withtag(tag) if self.c.type(k) == "text")


class NestedTest(Case):
    def test_a_graph_on_a_graph(self):
        inner = self.book.new_note("In", "Inner", a_graph(Node("h", HEADING, 0.0, 0.0, 300.0, 60.0, "Its heading"),
                                                         Node("t", TEXT, 0.0, 100.0, 300.0, 200.0, "**Some** words")),
                                                         ".canvas")
        g = self.draw(("a", TEXT, (0, 0, 100, 60), "x"))
        self.assertTrue(g.dropped(inner, self.c.winfo_rootx() + 300, self.c.winfo_rooty() + 200))
        n = next(n for n in g.graph.nodes.values() if n.kind == FILE)
        self.assertTrue(n.nested and not n.picture)
        self.look_at(n.x + n.w / 2, n.y + n.h / 2, 1.5)
        said = self.seen(n.id)
        self.assertTrue(said.startswith("Inner"), said)
        self.assertIn("Its heading", said)
        self.assertIn("Some words", said)
        outer = g.path
        self.assertTrue(g.save())
        self.assertEqual([f.path for f in self.page.desk.index.backlinks(inner)], [outer])
        g.write(n.id)                                                   # (as a double click does)
        self.settle()
        self.assertEqual((g.path, g.came_from), (inner, [outer]))
        self.assertTrue(g.back_btn.winfo_ismapped())
        self.assertEqual((g.back_btn.text, g.back_btn.lbl.cget("text")), ("Map", "Map"))
        g.go_back()
        self.assertEqual((g.path, g.came_from, g.back_btn.winfo_manager()), (outer, [], ""))

    def test_it_changes_and_goes(self):
        inner = self.book.new_note("", "Inner", a_graph(), ".canvas")
        g = self.draw()
        g.add_graph(inner, (200, 150))
        n = next(iter(g.graph.nodes.values()))
        self.assertIn("There's nothing on it yet.", self.seen(n.id))
        self.outside(inner, a_graph(Node("h", HEADING, 0.0, 0.0, 300.0, 60.0, "New words")))
        self.look_at(200, 150)
        self.assertIn("New words", self.seen(n.id))
        self.page.rename(inner, "Another")                              # (what's on the graph follows)
        self.assertEqual(g.graph.nodes[n.id].text, "Another.canvas")
        self.outside("Another.canvas", None)
        self.look_at(200, 150)
        self.assertIn("isn't there any more", self.seen(n.id))
        g.enter(g.graph.nodes[n.id])
        self.assertIn("isn't there any more", self.page.said.cget("text"))

    def test_not_on_itself(self):
        g = self.draw()
        g.add_graph(g.path)
        self.assertEqual(g.graph.nodes, {})
        self.assertIn("can't be put on itself", self.page.said.cget("text"))


class PresentTest(Case):
    def start(self, *nodes, edges=()):
        g = self.draw(*nodes, edges=edges)
        with mock.patch.object(present.Present, "_full", lambda p: p.top.attributes("-alpha", 0.02)), mock.patch.object(present, "SECONDS", 0.01):
            g.present()
        p = g.presenting
        self.root.update()
        return p

    def over(self, p):
        end = time.time() + 5
        while p._job is not None and time.time() < end:
            self.root.update()
        self.root.update()

    def test_from_frame_to_frame(self):
        with mock.patch.object(present, "SECONDS", 0.01):
            p = self.start(("one", FRAME, (0, 0, 600, 400), "First"), ("two", FRAME, (3000, 0, 600, 400), "Second"),
                           ("t", TEXT, (50, 50, 200, 80), "words"))
            self.assertEqual(([n.id for n in p.its], p.at), (["one", "two"], -1))
            self.assertIn("goes on", p.said.cget("text"))
            p.next()
            self.over(p)
            self.assertEqual((p.at, p.said.cget("text")), (0, "First   1 / 2"))
            view = p.board.camera.seen()
            self.assertTrue(view[0] <= 0 and view[1] <= 0 and view[2] >= 600 and view[3] >= 400 and view[2] < 3000, view)
            p.next()
            p.next()                                                    # (there's no more)
            self.over(p)
            self.assertEqual(p.at, 1)
            p.back()
            p.back()
            p.back()
            self.over(p)
            self.assertEqual(p.at, -1)
        p.close()
        self.assertIsNone(self.g.presenting)

    def test_an_answer_comes_first(self):
        with mock.patch.object(present, "SECONDS", 0.01):
            p = self.start(("one", FRAME, (0, 0, 600, 400), "First"), ("two", FRAME, (900, 0, 600, 400), "Second"),
                           ("q", TEXT, (50, 50, 300, 160), "Who?\n\n---\n\nAchilles", "", 1.0, {}, "", {}, True))
            p.show(0, at_once=True)

            def seen() -> str:
                c = p.board.c
                return " ".join(c.itemcget(k, "text") for k in c.find_withtag(p.board.tag("q")) if c.type(k) == "text")
            self.assertNotIn("Achilles", seen())
            p.next()
            self.assertEqual(p.at, 0)
            self.assertIn("Achilles", seen())
            self.assertNotIn("Achilles", self.seen("q"))                # (on the graph itself it's still hidden)
            p.next()
            self.over(p)
            self.assertEqual(p.at, 1)
        p.close()

    def test_nothing_on_it(self):
        p = self.start()
        self.assertIn("nothing on this graph", p.said.cget("text"))
        p.next()
        p.back()
        p.close()


@unittest.skipIf(drawing.Image is None, "Pillow isn't here")
class PictureTest(Case):
    def fill(self):
        g = self.draw(("f", FRAME, (0, 0, 500, 300), "A frame", "4"), ("t", TEXT, (20, 40, 300, 120),
                                                                       "**Greek** λόγος and *more*"),
                      ("out", TEXT, (700, 0, 200, 80), "outside", "1"), ("p", PAD, (700, 200, 200, 120), "ruled"),
                      ("h", HEADING, (0, -90, 400, 60), "A heading"), edges=(("e", "t", "out"),))
        g.change([Stroke("s", 10.0, 320.0, (0.0, 0.0, 4.0, 60.0, 20.0, 5.0, 120.0, 0.0, 4.0)),
                  Stroke("b", 10.0, 10.0, (0.0, 0.0, 9.0, 60.0, 20.0, 9.0), "2", "p", BROAD)])
        return g

    def tearDown(self):
        for w in self.root.winfo_children():
            if w.winfo_class() == "Toplevel":
                w.destroy()
        super().tearDown()

    def test_what_s_drawn(self):
        d = PictureDialog(self.fill())
        shapes, size, back = d.drawn()
        self.assertEqual((d.k, back), (2.0, look.light_for("#17181C")))
        said = " ".join(s.text for s in shapes if s.kind == "text")
        for word in ("A frame", "Greek", "λόγος", "outside", "A heading"):
            self.assertIn(word, said)
        self.assertEqual([s.nib for s in shapes if s.kind == "ink"], [BROAD, ""])
        self.assertTrue(all(0 <= s.box()[0] + 9 and s.box()[2] - 9 <= size[0] for s in shapes if s.kind == "text"))
        self.assertFalse([k for k in self.c.master.winfo_children() if k is not self.c and k.winfo_class() == "Canvas" and
                          k.winfo_width() > 5000])                      # (the sheet is gone)
        im = drawing.png(shapes, *size, back, drawing.Fonts([]))
        self.assertEqual(im.size, size)
        self.assertEqual(im.getpixel((5, 5)), (255, 255, 255))

    def test_the_colours_of_paper(self):
        d = PictureDialog(self.fill())
        light, _, _ = d.drawn()
        d.light.set(False)
        dark, _, back = d.drawn()
        self.assertEqual(len(light), len(dark))

        def bright(color: str) -> float:
            return sum(int(color[i:i + 2], 16) for i in (1, 3, 5)) / 765
        texts = [(a, b) for a, b in zip(light, dark) if a.kind == "text"]
        self.assertTrue(all(bright(a.fill) < .62 < 1.6 * bright(b.fill) for a, b in texts),
                        [(a.fill, b.fill, a.text) for a, b in texts])
        self.assertLess(bright(back), .2)

    def test_a_part_of_it(self):
        g = self.fill()
        self.b.choose({"f"})
        d = PictureDialog(g)
        self.assertEqual(list(d.parts), ["The whole graph", "The frame “A frame”"])
        shapes, _, _ = d.drawn()
        said = " ".join(s.text for s in shapes)
        self.assertIn("λόγος", said)
        self.assertNotIn("outside", said)
        its = part_of(g.graph, {"t", "out", "s"})
        self.assertEqual((set(its.nodes), set(its.edges), set(its.strokes)), ({"t", "out"}, {"e"}, {"s"}))

    def test_saving(self):
        g = self.fill()
        for kind, begins in (("png", b"\x89PNG"), ("svg", b"<svg")):
            path = os.path.join(self.dir, f"out.{kind}")
            d = PictureDialog(g)
            d.kind.set(kind)
            with mock.patch.object(picture_dialog.filedialog, "asksaveasfilename", return_value=path), \
                    mock.patch.object(picture_dialog, "fonts", return_value=drawing.Fonts([])):
                d.save()
                end = time.time() + 20
                while d.saving and time.time() < end:
                    self.root.update()
                    time.sleep(.01)
            with open(path, "rb") as f:
                self.assertTrue(f.read(5).startswith(begins))
            self.assertFalse(os.path.exists(path + ".part"))
            self.assertIn("Saved as out", self.page.said.cget("text"))
            self.assertFalse(d.top.winfo_exists())

    def test_as_large_as_it_can_be(self):
        d = PictureDialog(self.draw(("a", TEXT, (0, 0, 100, 50), "x"), ("b", TEXT, (90_000, 20_000, 100, 50), "y")))
        w, h = (round((d.box()[n + 2] - d.box()[n] + 48) * d.scale()) for n in (0, 1))
        self.assertLessEqual(max(w, h), picture_dialog.LONGEST + 1)
        self.assertIn("the largest it can be", d.said.cget("text"))
        d.kind.set("svg")
        self.assertEqual(d.scale(), 1.0)


class TemplatesTest(Case):
    def test_a_graph(self):
        self.draw()
        d = TemplateDialog(self.page, "")
        self.assertEqual(d.chosen.key, "passage")
        d.make()
        self.assertIn("It needs to know that first", d.wrong.cget("text"))
        box, said = d.boxes["passage"]
        box.insert(0, "Il. 9.99")
        self.assertFalse(d.look())
        self.assertIn("None of your texts", said.cget("text"))
        box.delete(0, "end")
        box.insert(0, "Il. 1.1-2")
        self.assertTrue(d.look())
        self.assertIn("Homer, Iliad 1.1–2", said.cget("text"))
        d.make()
        self.settle(.2)
        g = self.page.graph
        self.assertEqual(g.path, "Homer, Iliad 1.1–2.canvas")
        kinds = [n.of.get("kind") for n in g.graph.nodes.values() if n.kind == APP]
        self.assertEqual(kinds, ["passage", "scan", "inwords", "tocards"])
        frames = [n for n in g.graph.nodes.values() if n.kind == FRAME]
        self.assertEqual(len(frames), 4)
        others = [n for n in g.graph.nodes.values() if n.kind not in (FRAME, HEADING)]
        for n in others:                                                # each is in a frame, and none lies on another
            self.assertTrue(any(f.x <= n.x and f.y <= n.y and n.x + n.w <= f.x + f.w and n.y + n.h <= f.y + f.h + 1 for f in frames), n)
            for m in others:
                self.assertTrue(m is n or m.x >= n.x + n.w or n.x >= m.x + m.w or m.y >= n.y + n.h or n.y >= m.y + m.h, (m, n))
        self.assertTrue(g.save())
        self.assertEqual(len(read(self.book.read(g.path).text).nodes), len(g.graph.nodes))

    def test_a_note_and_one_of_your_own(self):
        self.draw()
        d = TemplateDialog(self.page, "")
        d.choose("journal")
        d.boxes["name"][0].delete(0, "end")
        d.boxes["name"][0].insert(0, "a/b")
        d.make()
        self.assertIn("can't have /", d.wrong.cget("text"))
        d.boxes["name"][0].delete(0, "end")
        d.boxes["name"][0].insert(0, "Monday")
        d.make()
        self.assertEqual((self.page.tab, self.page.note.path), ("notes", "Monday.md"))
        self.page.keep_template("Monday.md")
        self.assertIn("is a template now", self.page.said.cget("text"))
        self.page.keep_template("Map.canvas")
        d = TemplateDialog(self.page, "")
        self.assertLessEqual({"mine:Templates/Monday.md", "mine:Templates/Map.canvas"}, set(d.its))
        d.choose("mine:Templates/Map.canvas")
        d.boxes["name"][0].delete(0, "end")
        d.boxes["name"][0].insert(0, "Another map")
        d.make()
        self.assertEqual((self.page.tab, self.page.graph.path), ("graph", "Another map.canvas"))


class LinkMapTest(PageTest):
    def show_map(self, **notes):
        p = self.show(**notes)
        p.show_tab("links")
        self.rest()
        return p.links

    def rest(self):
        end = time.time() + 20
        while (self.page.links.busy or self.page.desk.thread is not None) and time.time() < end:
            self.root.update()
            time.sleep(.005)
        self.root.update()

    def test_a_dot_is_found_from_the_list(self):
        m = self.show_map(a="[[b]]", b="")
        self.page._row_menu(NS(x_root=0, y_root=0), "b.md")
        self.menus[-1].click("Show it on the link map")
        self.assertEqual((self.page.tab, m.chosen), ("links", "b.md"))

    def test_what_it_shows(self):
        m = self.show_map(a="[[b]] #x", b="[[c]] #x", c="", d="alone")
        self.assertEqual({d.id for d in m.shown()}, {"a.md", "b.md", "c.md", "d.md"})
        self.assertEqual(self.page.counted.cget("text"), "4 dots, 2 links")
        names = {m.c.itemcget(k, "text") for k in m.c.find_withtag("name")}
        self.assertEqual(names, {"a", "b", "c", "d"})
        m.toggle("alone")
        self.assertEqual({d.id for d in m.shown()}, {"a.md", "b.md", "c.md"})
        m.toggle("tags")
        self.rest()
        self.assertEqual({d.id for d in m.shown() if d.kind == "tag"}, {"#x"})
        self.assertEqual(self.app.store.setting("links_tags"), "1")
        m.toggle("tags")
        self.rest()
        m.choose("a.md")
        self.assertEqual((self.page.counted.cget("text"), self.page.tree.chosen), ("a: 1 link", "a.md"))
        self.assertGreater(len(m.c.find_withtag("lit")), 2)

    def test_the_mouse(self):
        m = self.show_map(a="[[b]]", b="")
        x, y = map(round, m.at["a.md"])
        ev = m.c.event_generate
        ev("<Motion>", x=x, y=y)
        self.assertEqual(m.hovered, "a.md")
        for n in range(2):
            ev("<ButtonPress-1>", x=x, y=y, time=1000 + n * 600)
            ev("<ButtonRelease-1>", x=x, y=y, time=1050 + n * 600)
        self.assertEqual((self.page.tab, self.page.note.path), ("notes", "a.md"))
        self.page.show_tab("links")
        self.rest()
        x, y = map(round, m.at["b.md"])
        before = m.map.dots["b.md"].x
        ev("<ButtonPress-1>", x=x, y=y, time=9000)
        ev("<B1-Motion>", x=x + 30, y=y)
        ev("<ButtonRelease-1>", x=x + 30, y=y, time=9100)
        self.assertGreater(m.map.dots["b.md"].x, before)
        left = m.camera.x
        ev("<ButtonPress-3>", x=3, y=3, time=20000)
        ev("<B3-Motion>", x=43, y=3)
        ev("<ButtonRelease-3>", x=43, y=3, time=20100)
        self.assertLess(m.camera.x, left)

    def test_it_keeps_up(self):
        m = self.show_map(a="[[b]]", b="", c="")
        self.outside("c.md", "[[a]]")
        self.rest()
        self.assertIn("a.md", m.map.dots["c.md"].near)
        self.page.rename("a.md", "z")
        self.rest()
        self.assertEqual(set(m.map.dots), {"z.md", "b.md", "c.md"})
        self.assertEqual(m.map.dots["z.md"].near, {"b.md", "c.md"})
        self.page.delete("z.md")
        self.page.desk.look(now=True)
        self.settle()
        self.rest()
        self.assertEqual(m.map.lines, [])

    def test_only_what_s_round_one_and_onto_a_graph(self):
        m = self.show_map(a="[[b]]", b="[[c]]", c="[[d]]", d="[[e]]", e="", f="[[g]]", g="")
        m.only("a.md")
        self.assertEqual({d.id for d in m.shown()}, {"a.md", "b.md", "c.md"})
        with mock.patch.object(link_map_pane, "MOST_ON_GRAPH", 2):
            m.to_graph()
            self.assertIn("too many", self.page.said.cget("text"))
        m.to_graph()
        self.settle()
        g = self.page.graph
        self.assertEqual((self.page.tab, g.path), ("graph", "Round a.canvas"))
        self.assertEqual({n.text for n in g.graph.nodes.values()}, {"a.md", "b.md", "c.md"})
        self.assertEqual(len(g.graph.edges), 2)
        self.assertTrue(all(n.kind == NOTE for n in g.graph.nodes.values()))

    def test_nothing_yet(self):
        m = self.show_map()
        self.assertEqual(self.page.counted.cget("text"), "0 dots, 0 links")
        m.fit()
        m.go_to("no.md")
        m.to_graph()


class InNotesTest(Case):
    def test_the_line(self):
        self.draw(("a", TEXT, (0, 0, 200, 60), "the λόγου here"))
        self.g.save()
        self.page.new_note("", "Words", "first\n\nτὸν λόγον")
        self.page.new_note("", "Other", "nothing")
        self.page.desk.look(now=True)
        self.settle()
        placed = []
        self.mgr.pages["notes"] = self.page
        self.app.manager, self.app.open_manager = self.mgr, lambda: None
        self.mgr.show_page = lambda name: None
        line = InNotesLine(self.app, self.root, 300, lambda w: placed.append(w))

        def say(word: str) -> str:
            line.say(word)
            self.settle(.15)
            return line.cget("text")
        self.assertEqual(sorted(say("λόγος").removeprefix("In your notes: ").split(", ")), ["Map", "Words"])
        self.assertEqual(placed, [line])
        found = next(f for f in line.found if f.path == "Words.md")
        self.assertEqual((found.line, found.number), ("τὸν λόγον", 2))
        line.open(found)
        self.assertEqual((self.page.tab, self.page.note.path), ("notes", "Words.md"))
        self.assertEqual((say("ἵππος"), say("")), ("", ""))
        self.app.store.set_setting("notes_line", "0")
        self.assertEqual(say("λόγος"), "")
        self.app.manager = None
        self.app.store.set_setting("notes_line", "1")
        self.assertEqual(say("λόγος"), "")


if __name__ == "__main__":
    unittest.main()
