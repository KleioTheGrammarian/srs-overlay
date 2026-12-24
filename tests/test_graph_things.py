"""The app's own things on the notes graph (ui/graph/sources.py, chooser.py, send.py), and lines from single words: with
the mouse, as in test_graph_tab.py.

Run with:  python -m unittest tests.test_graph_things -v
"""
import os
import sys
import unittest
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.core.vocab import Vocab
from scriptorium.forms.words import Forms
from scriptorium.notebook.graph import APP, NOTE, TEXT, Edge, Graph, Node, read
from scriptorium.notebook.nodes import KINDS
from scriptorium.notebook.nodes.texts import between
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.my_translations import MyTranslations
from scriptorium.texts.notes import part_of
from scriptorium.texts.quotes import Quotes
from scriptorium.ui.graph import chooser, send
from tests.tables import make_forms
from tests.test_graph_tab import CTRL, GraphTest
from tests.test_grammar_links import make_grammar
from tests.test_notes_page import ILIAD


class ThingsTest(GraphTest):
    def setUp(self):
        super().setUp()
        make_forms(self.dir)
        make_grammar(os.path.join(self.dir, "grammar.db"))
        app = self.app
        app.lexicon = Lexicon(os.path.join(self.dir, "lexicon.db"))
        app.forms, app.vocab = Forms(app.lexicon), Vocab(app.store, app.library, app.lexicon)
        app.quotes, app.my_translations = Quotes(app.store), MyTranslations(app.store)
        self.addCleanup(lambda: [p.db.close() for p in app.lexicon.parts.values() if p.db is not None])
        p = mock.patch.object(send, "menu", self.menu)
        p.start()
        self.addCleanup(p.stop)

    def put(self, of: dict, x: float, y: float) -> str:
        """Put something on the graph with its corner here: its id."""
        n = self.g.sources.made(of)
        i = self.g.put_node(replace(n, x=float(x), y=float(y)), placed=True)
        self.b.choose(())
        self.look_at(*self.b.camera.center)
        self.settle()
        return i

    def node(self, i: str) -> Node:
        return self.g.graph.nodes[i]

    def seen(self, i: str) -> str:
        """The words of a node that are on the canvas."""
        its = [self.c.itemcget(k, "text") for k in self.c.find_withtag(self.b.tag(i)) if self.c.type(k) == "text"]
        return " ".join(" ".join(its).split())

    def passage(self, first: int = 0, last: int = 1) -> dict:
        rows = self.app.library.passages(ILIAD)
        return between(ILIAD, (rows[first][0], 0), (rows[last][0], 10 ** 6), rows[first][3][:20])

    def quote(self):
        """A quote you've saved."""
        lib = self.app.library
        rows = lib.passages(ILIAD)
        return self.app.quotes.add({**lib.work(ILIAD), "urn": ILIAD}, part_of(rows, {}, (0, 0), (0, len(rows[0][3])),
                                                                              lib.lemmas()))


class PuttingTest(ThingsTest):
    def test_put_saved_and_opened_again(self):
        g = self.draw()
        i = g.sources.put(self.passage())
        n = self.node(i)
        self.assertEqual((n.kind, n.title, self.b.chosen), (APP, "Homer, Iliad 1.1–2", {i}))
        self.assertIn("μῆνιν", n.text)
        self.assertIn("μῆνιν", self.seen(i))
        self.assertIn("Homer, Iliad 1.1–2", self.seen(i))
        self.assertGreaterEqual(n.h, self.b.full_height(n) - 1)
        self.assertEqual(self.file().nodes, g.graph.nodes)
        path = g.path
        g.shut()
        g.open(path)
        self.settle()
        self.assertIn("μῆνιν", self.seen(i))
        self.assertFalse(g.dirty)
        g.undo()
        self.assertIn(i, g.graph.nodes, "nothing to undo in a graph that was just opened")

    def test_when_its_source_goes(self):
        """The copy stays, says so, and is what's saved from then on."""
        g = self.draw()
        q = self.quote()
        i = self.put(KINDS["quote"].of(q), 0, 0)
        words = self.node(i).text
        self.app.quotes.remove(q.item)
        g.things_changed()
        self.settle()
        self.assertIn("μῆνιν", self.seen(i))
        self.assertIn("any more", self.seen(i))
        boxes = [k for k in self.c.find_withtag(self.b.tag(i)) if self.c.type(k) == "rectangle"]
        self.assertTrue(any(self.c.itemcget(k, "dash") for k in boxes))
        self.drag(20, 40, 60, 80)
        self.assertEqual((self.file().nodes[i].text, self.file().nodes[i].title), (words, "Homer, Iliad 1.1"))
        self.tap(80, 60, times=2)
        self.assertIn("isn't in Scriptorium any more", g.notes.said.cget("text"))

    def test_it_follows_what_its_of(self):
        """A card's level, and the copy that's kept, are as they are now."""
        g = self.draw()
        its_id = self.app.store.add("λόγος", "word", "Mine")
        i = self.put(KINDS["card"].of(self.app.store.get(its_id)), 0, 0)
        self.assertIn("λόγος", self.seen(i))
        g.save()
        self.app.store.update_text(its_id, "λόγος, ὁ", "word", "Mine")
        g.cards_changed()
        self.settle()
        self.assertIn("λόγος, ὁ", self.seen(i))
        self.assertFalse(g.dirty, "looking isn't changing")
        self.put(KINDS["term"].of("aorist"), 400, 0)
        self.assertIn("λόγος, ὁ", self.file().nodes[i].text)
        while g.graph.can_undo:
            g.undo()
        self.assertEqual(g.graph.nodes, {})

    def test_a_card_is_turned_by_a_click(self):
        g = self.draw()
        card = self.app.store.get(self.app.store.add("λόγος", "word\nstory\ntale\naccount\nreckoning", "Mine"))
        i = self.put(KINDS["card"].of(card), 0, 0)
        self.tap(100, 20)
        self.assertIn("reckoning", self.seen(i))
        self.tap(100, 20)
        self.assertNotIn("reckoning", self.seen(i))
        self.tap(100, 20)
        self.assertNotIn("reckoning", self.file().nodes[i].text, "the copy is of its front")
        self.assertEqual(g.writer.id, "")

    def test_a_word_of_a_passage(self):
        """It's read as in the reader, with the parse it has in its text."""
        g = self.draw()
        i = self.put(self.passage(), 0, 0)
        self.tap(*self.word_spot(i, "ἄειδε"))
        self.assertIsNotNone(g.words.word)
        self.assertEqual((g.words.word.sel["form"], g.words.word.urn, g.words.word.can_fix), ("ἄειδε", ILIAD, True))
        self.assertTrue(self.c.find_withtag("word"))
        labels = self.right(*self.word_spot(i, "ἄειδε")).items
        self.assertTrue({"Open it in the reader", "Copy word", "Pull a line from “ἄειδε”"} <= set(labels), list(labels))

    def test_options(self):
        g = self.draw()
        i = self.put(self.passage(0, 0), 0, 0)
        m = self.right(100, 15)
        m.items["More lines"]()
        self.assertEqual(self.node(i).title.split()[-1][:4], "1.1–")
        high = self.node(i).h
        g.undo()
        self.assertLess(self.node(i).h, high)
        self.right(100, 15).items["Make it a text of its own"]()
        n = self.node(i)
        self.assertEqual((n.kind, n.of, n.title), (TEXT, {}, ""))
        self.assertTrue(n.text.startswith("**Homer, Iliad 1.1**\n\nμῆνιν"))

    def test_pulled_higher_there_are_more_lines(self):
        self.draw()
        i = self.put(self.passage(0, 0), 0, -100)
        n = self.node(i)
        self.drag(n.w / 2, n.y + n.h - 1, n.w / 2, n.y + n.h + 120)
        after = self.node(i)
        self.assertGreater(after.of["to"], n.of["to"])
        self.assertLessEqual(self.b.full_height(after), after.h + 1)
        self.g.undo()
        self.assertEqual(self.node(i), n, "one step")

    def test_finding_one(self):
        g = self.draw()
        i = self.put(self.passage(), 0, 0)
        g.find("μηνιν")
        self.assertEqual(g.finder.found, [i])


class ChooserTest(ThingsTest):
    def open(self, **more) -> chooser.Chooser:
        for name in ("style_window", "bring_forward"):
            p = mock.patch.object(chooser, name, lambda top, *_: top.attributes("-alpha", 0.02))
            p.start()
            self.addCleanup(p.stop)
        made = []
        o = chooser.Chooser.__init__
        with mock.patch.object(chooser.Chooser, "__init__", lambda c, *a, **k: (made.append(c), o(c, *a, **k))[1]):
            self.g.sources.choose(**more)
        self.root.update()
        return made[0]

    def test_every_kind_can_be_looked_through(self):
        self.draw()
        self.quote()
        w = self.open()
        for kind in KINDS:
            w.kinds.selection_set(kind)
            self.root.update()
            self.assertEqual(w.kind, kind)
            self.assertTrue(w.offers or w.said.cget("text"), kind)
        w.close()

    def test_choosing(self):
        g = self.draw()
        w = self.open()
        w.kinds.selection_set("passage")
        self.root.update()
        w.box.insert(0, "Il. 1.1-2")
        w.look()
        w.put()
        self.assertEqual([n.title for n in g.graph.nodes.values()], ["Homer, Iliad 1.1–2"])
        self.assertIn("on the graph", w.said.cget("text"))
        w.box.delete(0, "end")
        w.box.insert(0, "nothing 99")
        w.look()
        w.put()
        self.assertEqual(len(g.graph.nodes), 1)
        w.close()

    def test_at_the_end_of_a_line(self):
        g = self.draw(("a", TEXT, (0, 0, 100, 60), "one"))
        w = self.open(at=(300, 30), connect=("a", "right"))
        w.kinds.selection_set("term")
        self.root.update()
        w.put()
        self.assertFalse(w.top.winfo_exists())
        self.assertEqual([e.a for e in g.graph.edges.values()], ["a"])
        self.assertAlmostEqual(next(n for n in g.graph.nodes.values() if n.kind == APP).x, 300, delta=1)


class SendingTest(ThingsTest):
    def setUp(self):
        super().setUp()
        self.said = []
        p = mock.patch.object(send, "say", lambda near, app, said, path="": self.said.append((said, path)))
        p.start()
        self.addCleanup(p.stop)

    def menu_for(self, its):
        """The menu of Send to graph, for this."""
        self.app.manager = NS(pages={"notes": self.page})
        m = self.menu()
        send.add_send(m, self.app, its, self.root)
        return m.items.get("Send to graph")

    def test_to_the_graph_that_is_open(self):
        g = self.draw()
        self.menu_for(KINDS["term"].of("aorist")).click("Map")
        self.assertEqual([n.of["term"] for n in self.file().nodes.values()], ["aorist"])
        self.assertEqual(self.said[0][1], "Map.canvas")
        g.undo()
        self.assertEqual(g.graph.nodes, {})

    def test_to_another(self):
        """It's written to its file, where there's room, and what's there stays as it is."""
        self.draw()
        other = Graph()
        other.nodes["a"] = Node("a", TEXT, 0, 0, 200, 100, "here already")
        path = self.book.new_note("", "Other", other.dump(), ".canvas")
        m = self.menu_for(KINDS["term"].of("aorist"))
        m.click("Other")
        m.click("Other")
        its = read(self.book.read(path).text).nodes
        self.assertEqual((len(its), its["a"]), (3, other.nodes["a"]))
        boxes = [n.box for n in its.values()]
        self.assertFalse(any(p[0] < q[2] and q[0] < p[2] and p[1] < q[3] and q[1] < p[3] for k,
                             p in enumerate(boxes) for q in boxes[:k]))
        self.assertEqual(self.g.graph.nodes, {})
        self.g.open(path)
        self.settle()
        self.assertEqual(sum("Aorist" in self.seen(i) for i in its), 2)

    def test_to_a_new_one(self):
        self.draw()
        self.menu_for(KINDS["term"].of("aorist")).click("A new graph")
        path = self.said[0][1]
        self.assertEqual(len(read(self.book.read(path).text).nodes), 1)

    def test_what_a_word_can_be_sent_as(self):
        self.draw()
        i = self.put(self.passage(), 0, 0)
        self.tap(*self.word_spot(i, "ἄειδε"))
        its = send.of_word(self.app, self.g.words.word.sel, ILIAD)
        self.assertEqual(its[0][0], "The word in its line")
        m = self.menu_for(its)
        m.items["To which graph"].click("✓ Map")
        m.click("The word in its line")
        self.assertEqual([n.of["kind"] for n in self.g.graph.nodes.values()], ["passage", "word"])

    def test_before_the_main_window_is_open(self):
        self.draw()
        self.app.manager = None
        m = self.menu()
        send.add_send(m, self.app, {"kind": "term", "term": "aorist"}, self.root)
        self.assertEqual(m.items, {})


class WordLinesTest(ThingsTest):
    """Lines from a word and to one."""

    def two(self):
        return self.draw(("a", TEXT, (0, 0, 260, 100), "say μῆνιν and μῆνιν again"), ("b", TEXT, (400, 0, 260, 100),
                                                                                      "here is iram for it"))

    def pull(self, a: str, word: str, b: str, other: str, **more):
        p, q = self.word_spot(a, word), self.word_spot(b, other)
        self.drag(*p, *q, state=CTRL)

    def test_with_ctrl(self):
        g = self.two()
        self.pull("a", "μῆνιν", "b", "iram")
        e = next(iter(g.graph.edges.values()))
        self.assertEqual((e.a, e.a_word, e.b, e.b_word), ("a", ("μῆνιν", 0), "b", ("iram", 0)))
        self.assertEqual(self.file().edges, g.graph.edges)
        self.b.choose(())
        its = self.b.path(e)
        box = self.b.word_box(self.node("a"), e.a_word)
        self.assertTrue(box[0] <= its[0] <= box[2] and (abs(its[1] - box[1]) < 1 or abs(its[1] - box[3]) < 1))
        self.assertEqual(len(self.c.find_withtag("inword")), 3, "the line, and one under each word")
        order = list(self.c.find_all())
        self.assertGreater(order.index(self.c.find_withtag("inword")[0]),
                           max(order.index(k) for k in self.c.find_withtag("node")))
        g.undo()
        self.assertEqual(g.graph.edges, {})

    def test_the_second_of_the_same(self):
        g = self.two()
        self.look_at(200, 50)
        x, y = [(self.c.coords(k)[0] + self.b.painter.width(f, p.text[:p.text.rindex("μῆνιν")]) + 4, self.c.coords(k)[1] + 8)
                for k, (i, p, f) in self.b.painter.pieces.items() if i == "a" and "μῆνιν" in p.text and self.c.type(k)][-1]
        self.assertEqual(self.b.word_at(x, y), ("a", ("μῆνιν", 1)))
        self.drag(*self.b.camera.into(x, y), 420, 90, state=CTRL)
        self.assertEqual([(e.a_word, e.b_word) for e in g.graph.edges.values()], [(("μῆνιν", 1), ())])

    def test_ctrl_and_a_click_still_choose(self):
        g = self.two()
        self.tap(*self.word_spot("a", "say"), state=CTRL)
        self.tap(*self.word_spot("b", "here"), state=CTRL)
        self.assertEqual((self.b.chosen, g.graph.edges), ({"a", "b"}, {}))

    def test_from_the_menu(self):
        g = self.two()
        self.right(*self.word_spot("a", "μῆνιν")).items["Pull a line from “μῆνιν”"]()
        x, y = self.spot(*self.word_spot("b", "iram"))
        self.c.event_generate("<Motion>", x=x, y=y)
        self.assertEqual(len(self.c.find_withtag("pulled")), 2)
        self.tap(*self.word_spot("b", "iram"))
        self.assertEqual([(e.a_word, e.b_word) for e in g.graph.edges.values()], [(("μῆνιν", 0), ("iram", 0))])
        self.right(*self.word_spot("a", "say")).items["Pull a line from “say”"]()
        self.c.event_generate("<Motion>", x=x, y=y)
        self.press(self.c, "<Escape>")
        self.assertEqual((len(g.graph.edges), self.c.find_withtag("pulled")), (1, ()))

    def test_when_the_word_goes(self):
        """The line goes to the box then, and back to the word if that comes back."""
        g = self.two()
        self.pull("a", "μῆνιν", "b", "iram")
        e = next(iter(g.graph.edges.values()))
        was = self.b.path(e)
        g.change([replace(self.node("a"), text="nothing of the kind")])
        self.settle()
        self.assertNotEqual(self.b.path(e)[:2], was[:2])
        self.assertIsNone(self.b.word_box(self.node("a"), e.a_word))
        g.undo()
        self.settle()
        self.assertEqual(self.b.path(e), was)

    def test_it_moves_with_its_box(self):
        g = self.two()
        self.pull("a", "μῆνιν", "b", "iram")
        e = next(iter(g.graph.edges.values()))
        x = self.b.path(e)[0]
        self.drag(5, 90, 45, 130)
        self.assertAlmostEqual(self.b.path(e)[0], x + 40, delta=3)
        self.b.choose([e.id])
        m = self.right(*self.b.path(e)[:2])
        m.items["Turn it round"]()
        self.assertEqual(g.graph.edges[e.id].a_word, ("iram", 0))
        self.right(*self.b.path(g.graph.edges[e.id])[:2]).items["Connect the boxes, not the words"]()
        self.assertEqual((g.graph.edges[e.id].a_word, g.graph.edges[e.id].b_word), ((), ()))

    def test_in_a_passage_and_a_note(self):
        g = self.draw(("n", NOTE, (500, 0, 300, 200), "With.md"), With="# Head\n\nHere is iram.")
        i = self.put(self.passage(), 0, 0)
        g.change([Edge("e", i, "n", a_word=("ἄειδε", 0), b_word=("iram", 0))])
        self.settle()
        for n, word in ((self.node(i), ("ἄειδε", 0)), (self.node("n"), ("iram", 0))):
            box = self.b.word_box(n, word)
            self.assertTrue(box[0] > n.x and box[2] < n.x + n.w and box[1] > n.y and box[3] < n.y + n.h)


if __name__ == "__main__":
    unittest.main()
