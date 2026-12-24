"""The working nodes and Grow on the graph (ui/graph/sources.py, doing.py): connecting things to them with the mouse, clicking
what they have to click, and what the window does then. As in test_graph_things.py, whose stand-ins these use.

Run with:  python -m unittest tests.test_graph_working -v
"""
import os
import sys
import unittest
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook.graph import APP, FRAME, HEADING, NOTE, TEXT
from scriptorium.notebook.nodes import KINDS
from scriptorium.ui import reader_dialogs
from scriptorium.ui.graph import doing
from tests.test_graph_things5 import LaterTest


class WorkingTest(LaterTest):
    @property
    def other(self) -> str:
        """Another word than λόγος that the made-up dictionary has."""
        return next(w for w in ("ἄνθρωπος", "ἀγαθός", "εἰμί") if self.app.lexicon.gloss(w))

    def press_in(self, i: str, words: str):
        """Click what's to be clicked in a node, by its words."""
        n = self.node(i)
        self.look_at(n.x + n.w / 2, n.y + n.h - 120)
        k = next(k for k,
                 (n, p, _) in self.b.painter.pieces.items() if n == i and p.link is not None and p.link.kind == "do" and
                 p.text.strip() == words and self.c.type(k) == "text")
        x, y = self.c.coords(k)
        ox, oy = self.b.camera.origin
        for what in ("<Motion>", "<ButtonPress-1>", "<ButtonRelease-1>"):
            self.c.event_generate(what, x=round(x - ox) + 4, y=round(y - oy) + 6, time=self.later())
        self.settle()

    def working(self, kind: str, x: float = 600, y: float = 0, **more) -> str:
        return self.put({"kind": kind, **more}, x, y)

    def cards(self) -> list[int]:
        """Two cards, one of them due."""
        store = self.app.store
        its = [store.add("λόγος", "word", "Mine"), store.add("θεός", "god", "Mine")]
        store.db.execute("UPDATE cards SET state='review', interval=5, due=1 WHERE id=?", (its[0],))
        store.db.commit()
        return its


class ConnectingTest(WorkingTest):
    def test_it_follows_what_is_connected(self):
        """Pulling a line fills it, and taking the line or the text away empties it; its height goes with it. It's no step."""
        g, word = self.draw(("a", TEXT, (0, 0, 200, 60), f"λόγος {self.other}")), self.other
        w = self.working("inwords")
        self.assertIn("Connect passages to it", self.seen(w))
        before = self.node(w).h
        self.b.choose({"a"})
        self.look_at(400, 100)
        self.drag(213, 30, 700, 60)
        self.settle()
        self.assertIn("λόγος", self.seen(w))
        self.assertNotEqual(self.node(w).h, before)
        self.assertAlmostEqual(self.node(w).h, self.b.full_height(self.node(w)), delta=1)
        g.change([replace(self.node("a"), text="λόγος")])
        self.settle()
        self.assertNotIn(word, self.seen(w))
        g.undo()
        self.settle()
        self.assertIn(word, self.seen(w))
        g.undo()
        self.settle()
        self.assertIn("Connect passages to it", self.seen(w))
        g.redo()
        self.settle()
        self.assertIn("λόγος", self.seen(w))
        self.assertIn("λόγος", self.file().nodes[w].text, "and it has a copy for other programs")
        self.assertNotIn("with", self.file().nodes[w].of)

    def test_a_height_of_your_own_stays(self):
        g = self.draw(("a", TEXT, (0, 0, 200, 60), "λόγος"), ("b", TEXT, (0, 100, 200, 60), "θεός μῆνις ἄνθρωπος"))
        w = self.working("inwords")
        g.connect("a", w)
        self.settle()
        g.change([replace(self.node(w), h=333.0)])
        g.connect("b", w)
        self.settle()
        self.assertEqual(self.node(w).h, 333.0)

    def test_a_note_that_is_written_in(self):
        g = self.draw(("n", NOTE, (0, 0, 300, 160), "Mine.md"), Mine="λόγος")
        w = self.working("inwords")
        g.connect("n", w)
        self.settle()
        self.assertNotIn(self.other, self.seen(w))
        g.write("n")
        self.write(f" and {self.other}")
        self.press(g.writer.editor.t, "<Escape>")
        self.settle()
        self.assertIn(self.other, self.seen(w))

    def test_from_what_is_chosen(self):
        """Use them in: a node beside them, with a line from each. One step to undo."""
        g = self.draw(("a", TEXT, (0, 0, 200, 60), "λόγος"), ("b", TEXT, (0, 100, 200, 60), "λόγος θεός"))
        self.b.choose({"a", "b"})
        self.right(150, 50).items["Use them in"].click("Compare words")
        self.settle()
        [w] = [n for n in g.graph.nodes.values() if n.kind == APP]
        self.assertEqual({(e.a, e.b) for e in g.graph.edges.values()}, {("a", w.id), ("b", w.id)})
        self.assertIn("In both", self.seen(w.id))
        self.assertGreater(w.x, 200)
        g.undo()
        self.assertEqual((set(g.graph.nodes), g.graph.edges), ({"a", "b"}, {}))

    def test_one_after_another(self):
        g = self.draw(("a", TEXT, (0, 0, 200, 60), "λόγος"))
        w, q = self.working("inwords", 300, 0), self.working("quiz", 800, 0)
        g.connect("a", w)
        g.connect(w, q)
        self.settle()
        self.assertIn("1 to ask", self.seen(q))
        g.change([replace(self.node("a"), text=f"λόγος {self.other}")])
        self.settle()
        self.assertIn("2 to ask", self.seen(q))
        g.connect(q, w)                                 # round in a circle: nothing comes of it
        self.settle()
        self.assertIn("2 to ask", self.seen(q))


class DoingTest(WorkingTest):
    def test_reviewing(self):
        a, b = self.cards()
        self.app.overlay = NS(visible=False, present=mock.Mock())
        g = self.draw()
        its = [self.put(KINDS["card"].of(self.app.store.get(i)), 0, 200 * n) for n, i in enumerate((a, b))]
        w = self.working("review")
        for i in its:
            g.connect(i, w)
        self.settle()
        self.press_in(w, "Review the 1 due")
        cards, more = self.app.overlay.present.call_args
        self.assertEqual(([c.id for c in cards[0]], cards[0][0].practice, more["engage"]), ([a], False, True))
        self.press_in(w, "Learn 1 new")
        self.assertEqual([c.id for c in self.app.overlay.present.call_args[0][0]], [b])
        self.app.overlay.visible = True
        self.press_in(w, "Learn 1 new")
        self.assertIn("up already", g.notes.said.cget("text"))

    def test_making_cards(self):
        g = self.draw(("a", TEXT, (0, 0, 200, 60), "λόγος"))
        w = self.working("tocards")
        g.connect("a", w)
        self.settle()
        with mock.patch.object(doing, "PreReadDialog") as dialog:
            self.press_in(w, "Make cards of them…")
        offer = dialog.call_args[0][2](None)
        self.assertEqual((offer.deck, [offer.words.sample[u][0] for u, _ in offer.words.words]), ("Graphs::Map", ["λόγος"]))
        d = reader_dialogs.PreReadDialog(self.app, self.root, lambda _: offer, on_done=g.things_changed, page=True)
        d.save()
        self.settle()
        self.assertEqual([c.front for c in self.app.store.search("λόγος")][:1], [self.app.vocab.card_text("L:λόγος",
                                                                                                          "λόγος", "NOUN")[0]])
        self.assertIn("Every word of it is in your cards", self.seen(w))

    def test_a_quiz(self):
        g = self.draw(("a", TEXT, (0, 0, 200, 60), "λόγος"))
        w = self.working("quiz")
        g.connect("a", w)
        self.settle()
        high = self.node(w).h
        self.press_in(w, "Begin")
        self.assertIn("λόγος", self.seen(w))
        self.press_in(w, "Show the answer")
        self.press_in(w, "I knew it")
        self.assertIn("1 of 1 known", self.seen(w))
        self.assertEqual(self.node(w).h, high)
        self.assertIn("1 to ask", self.file().nodes[w].text, "how far you are isn't kept")

    def test_an_outline(self):
        g = self.draw(("f", FRAME, (0, 0, 500, 300), "Part one"), ("h", HEADING, (20, 20, 200, 40), "Words"),
                      ("a", TEXT, (20, 100, 200, 60), "On **λόγος**"))
        w = self.working("outline")
        g.connect("f", w)
        g.write(w)                                      # its title
        self.write("My essay")
        self.press(g.writer.editor.t, "<Escape>")
        self.assertIn("My essay", self.seen(w))
        path = os.path.join(self.dir, "Out.html")
        with mock.patch.object(doing.filedialog, "asksaveasfilename", return_value=path) as ask:
            self.press_in(w, "Save it…")
        self.assertEqual(ask.call_args[1]["initialfile"], "My essay.html")
        with open(path, encoding="utf-8") as f:
            page = f.read()
        self.assertIn("<h1>My essay</h1>", page)
        self.assertLess(page.index("Part one"), page.index("Words"))
        self.assertIn("On <b>λόγος</b>", page)
        with mock.patch.object(doing.filedialog, "asksaveasfilename", return_value=os.path.join(self.dir, "no", "Out.md")):
            self.press_in(w, "Save it…")
        self.assertIn("couldn't be saved", g.notes.said.cget("text"))
        self.press_in(w, "Make a note of it")
        self.assertIn("## Part one", self.book.read("My essay.md").text)

    def test_references_and_a_sheet(self):
        g = self.draw()
        a = self.put(self.passage(), 0, 0)
        w, sheet = self.working("references"), self.working("sheet", 600, 500)
        g.connect(a, w)
        g.connect(a, sheet)
        self.look_at(700, 400)
        self.settle()
        with mock.patch.object(g.desk, "copy") as copy:
            self.press_in(w, "Copy")
        self.assertIn("Homer, Iliad", copy.call_args[0][0])
        path = os.path.join(self.dir, "Q.txt")
        with mock.patch.object(doing.filedialog, "asksaveasfilename", return_value=path):
            self.press_in(w, "Save with the quotes…")
        with open(path, encoding="utf-8-sig") as f:
            self.assertIn("μῆνιν", f.read())
        with mock.patch.object(doing, "open_sheet") as opened:
            self.press_in(sheet, "Open it to print")
        its = opened.call_args[0][0]
        self.assertEqual((its.place, "".join(t for r in its.rows[:1] for t, _ in r.parts)[:5]), ("1.1–2", "μῆνιν"))


class GrowTest(WorkingTest):
    def test_a_word(self):
        """What it brings is beside it, a line to each, in one step; what's there already only gets a line."""
        g = self.draw()
        a = self.put(KINDS["meaning"].of("λόγος"), 0, 0)
        entry = self.put(KINDS["entry"].offers(g.sources.things, "λόγος")[0].of, 600, 600)
        self.look_at(200, 150)
        m = self.right(100, 10).items["Bring in what's related"]
        m.click("Its forms")
        self.settle()
        [forms] = [n for n in g.graph.nodes.values() if n.of["kind"] == "forms"]
        self.assertGreater(forms.x, self.node(a).x + self.node(a).w)
        self.assertEqual([(e.a, e.b) for e in g.graph.edges.values()], [(a, forms.id)])
        m.click("Its entry in the dictionary")
        self.assertEqual({e.b for e in g.graph.edges.values()}, {forms.id, entry})
        m.click("Its entry in the dictionary")
        self.assertIn("already", g.notes.said.cget("text"))
        g.undo()
        g.undo()
        self.assertEqual((len(g.graph.nodes), g.graph.edges), (2, {}))

    def test_a_note(self):
        g = self.draw(("n", NOTE, (0, 0, 300, 160), "A.md"), A="To [[B]] and Il. 1.1", B="Back to [[A]]", C="To [[A]] too")
        m = self.right(150, 10).items["Bring in what's related"]
        m.click("The notes it links to")
        self.assertEqual([n.text for n in g.graph.nodes.values()], ["A.md", "B.md"])
        m.click(next(k for k in m.items if k.startswith("The notes that link to it")))
        self.settle()
        self.assertEqual([n.text for n in g.graph.nodes.values()], ["A.md", "B.md", "C.md"])
        self.assertEqual(len(g.graph.edges), 2)
        m.click("The passages and sections it names")
        self.assertEqual([n.of["kind"] for n in g.graph.nodes.values() if n.kind == APP], ["passage"])
        boxes = [n.box for n in g.graph.nodes.values()]
        for k, a in enumerate(boxes):
            for b in boxes[k + 1:]:
                self.assertFalse(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3], "nothing lies on another")


if __name__ == "__main__":
    unittest.main()
