"""The graph's later nodes with the mouse and the keyboard: what's worked out in the background (ui/graph/helpers.py),
questions with hidden answers, exercises written on the graph. As in test_graph_things.py, whose stand-ins these use.

Run with:  python -m unittest tests.test_graph_things5 -v
"""
import os
import sys
import threading
import time
import unittest
from dataclasses import replace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.core.reading import ReadingLog
from scriptorium.notebook.graph import TEXT, Graph, Node, read
from scriptorium.notebook.nodes import KINDS, Failed, NotYet
from scriptorium.production import exercises
from scriptorium.texts import search
from scriptorium.texts.finished import Finished
from scriptorium.texts.search import Part, Query
from scriptorium.ui.graph import chooser, helpers
from tests.test_graph_things import ThingsTest
from tests.test_notes_page import ILIAD

LOGOS = KINDS["search"].of(Query("grc", (Part("μῆνιν", True),)))


class LaterTest(ThingsTest):
    def setUp(self):
        super().setUp()
        self.app.finished, self.app.reading = Finished(self.app.store), ReadingLog(self.app.store)

    def wait(self, seconds: float = 8):
        """Until everything has been worked out."""
        its, until = self.g.sources.helpers, time.time() + seconds
        while its.busy and time.time() < until:
            self.root.update()
            time.sleep(.005)
        self.assertFalse(its.busy)
        self.settle(.05)


class BackgroundTest(LaterTest):
    def test_put_down_before_it_is_known(self):
        """A search says it's searching, and is as high as it needs to be once it's done; all of it is one step to undo."""
        g = self.draw()
        go = threading.Event()
        real = search.find

        def slowly(*args, **more):
            go.wait(5)
            yield from real(*args, **more)
        with mock.patch.object(search, "find", slowly):
            i = g.sources.put(LOGOS)
            self.settle()
            self.assertIn("Searching", self.seen(i))
            self.assertEqual(self.file().nodes[i].text, "", "there's nothing to keep a copy of yet")
            go.set()
            self.wait()
        self.assertIn("μῆνιν", self.seen(i))
        n = self.node(i)
        self.assertAlmostEqual(n.h, min(520, self.b.full_height(n)), delta=1)
        self.assertIn("**μῆνιν**", self.file().nodes[i].text)
        g.undo()
        self.assertEqual(g.graph.nodes, {})
        g.redo()
        self.assertEqual(g.graph.nodes[i], n)

    def test_the_old_answer_stays_until_there_is_a_new_one(self):
        g = self.draw()
        i = self.put(LOGOS, 0, 0)
        self.wait()
        its = self.seen(i)
        with mock.patch.object(search, "find", lambda *a, **k: iter([("place", mock.Mock())]) if time.sleep(.2) else iter(())):
            self.app.library.stamp += 1
            g.things_changed()
            self.settle()
            self.assertEqual(self.seen(i), its)
            self.wait()
        self.assertIn("None of the texts", self.seen(i))

    def test_when_it_cannot_be_worked_out(self):
        """The copy stays, and nobody says that it's gone."""
        g = self.draw()
        i = self.put(LOGOS, 0, 0)
        self.wait()
        g.save()
        path = g.path
        g.shut()
        g.sources.helpers._kept.clear()
        with mock.patch.object(search, "find", side_effect=OSError("the disk is busy")):
            g.open(path)
            self.wait()
        self.assertIn("μῆνιν", self.seen(i))
        self.assertNotIn("any more", self.seen(i))
        fresh = None
        with mock.patch.object(search, "find", side_effect=OSError("the disk is busy")):
            fresh = self.put(KINDS["search"].of(Query("grc", (Part("θεὰ", True),))), 600, 0)
            self.wait()
        self.assertIn("the disk is busy", self.seen(fresh))

    def test_another_graph(self):
        """What hasn't been begun for the last graph is let go of."""
        g = self.draw()
        its = g.sources.helpers
        hold = threading.Event()
        with mock.patch.object(search, "find", lambda *a, **k: iter(()) if hold.wait(5) else iter(())):
            for word in ("α", "β", "γ", "δ"):
                g.sources.put(KINDS["search"].of(Query("grc", (Part(word, True),))))
            self.assertEqual(len(its._asked), 4)
            g.save()
            g.shut()
            self.assertLessEqual(len(its._asked), 1)
            hold.set()
            self.wait()
        g.sources.close()
        self.assertTrue(its._ended)

    def test_sent_to_a_graph_that_is_not_open(self):
        """It has no copy yet; when the graph is opened it's worked out, and gets its height."""
        g = self.draw()
        other = self.book.new_note("", "Other", Graph().dump(), ".canvas")
        said, path = self.page.send(LOGOS, other)
        self.assertEqual(path, other)
        g.open(other)
        self.settle()
        self.wait()
        [n] = g.graph.nodes.values()
        self.assertIn("μῆνιν", n.text)
        self.assertAlmostEqual(n.h, min(520, self.b.full_height(n)), delta=1)

    def test_the_chooser_waits(self):
        g = self.draw()
        go = threading.Event()
        with mock.patch.object(helpers, "KEPT", 5), mock.patch("scriptorium.notebook.nodes.kin.Meanings") as Its:
            Its.side_effect = lambda *a: go.wait(5) and mock.Mock(like=lambda *a: [mock.Mock(word="λέγω")], texts={})
            chooser.Chooser.last = "like"
            g.sources.choose()
            w = g.sources.chooser
            self.settle()
            w.box.insert(0, "λόγος")
            w.look()
            self.assertEqual((w.offers, w.said.cget("text")), ([], "Looking…"))
            go.set()
            self.wait()
            self.assertEqual([o.name for o in w.offers], ["λόγος · λέγω"])
            w.close()

    def test_nothing_is_fetched_until_you_ask(self):
        """A stranger's graph with a page of a manuscript on it fetches nothing by itself."""
        page = {"manifest": "https://library.example/a.json", "name": "Venetus A", "covers": "full"}
        of = {"kind": "page", "urn": ILIAD, "manifest": page["manifest"], "canvas": "c1"}
        g = self.draw()
        with mock.patch("scriptorium.manuscripts.catalogue.Manuscripts.of", return_value=[page]), \
                mock.patch.object(helpers, "fetcher") as fetch:
            g.change([Node("a", "app", 0.0, 0.0, 300.0, 200.0, "a copy", title="Venetus A", of=of)])
            self.settle(.1)
            self.wait()
            self.assertIn("isn't on this computer yet", self.seen("a"))
            fetch.assert_not_called()
            fetch.return_value.get.side_effect = OSError("no network")
            n, piece = next((i, p) for i, p, _ in self.b.painter.pieces.values() if p.link is not None and p.link.kind == "get")
            g.follow(self.node(n), piece.link)
            self.settle()
            self.wait()
            self.assertEqual(fetch.return_value.get.call_args[0][0], page["manifest"])

    def test_steps_are_taken_a_few_at_a_time(self):
        its, seen = self.draw().sources.helpers, []

        def begin():
            for k in range(30):
                time.sleep(.002)
                seen.append(k)
                yield
            return "done"
        with self.assertRaises(NotYet):
            its.steps(("x",), 1, begin)
        its._go_on()
        self.assertTrue(0 < len(seen) < 30)
        self.wait()
        self.assertEqual(its.steps(("x",), 1, begin), "done")

        def wrong():
            yield
            raise ValueError("no")
        with self.assertRaises(NotYet), mock.patch("traceback.print_exc"):
            its.steps(("y",), 1, wrong)
        with mock.patch("traceback.print_exc"):
            self.wait()
        with self.assertRaises(Failed):
            its.steps(("y",), 1, wrong)


class QuestionTest(LaterTest):
    def test_its_answer_is_hidden_until_it_is_clicked(self):
        g = self.draw()
        g.new_question((100, 100))
        g.writer.editor.t.delete("sel.first", "sel.last")
        self.write("What does μῆνις mean?")
        self.press(g.writer.editor.t, "<Escape>")
        [n] = g.graph.nodes.values()
        self.assertTrue(n.cover)
        self.assertIn("Answer", n.text)
        self.assertIn("Click to see the answer", self.seen(n.id))
        self.assertNotIn("Answer", self.seen(n.id).replace("the answer", ""))
        self.tap(n.x + 200, n.y + n.h - 20)
        self.assertIn("Answer", self.seen(n.id))
        self.tap(n.x + 200, n.y + 20)
        self.assertIn("Click to see the answer", self.seen(n.id))
        self.assertTrue(self.file().nodes[n.id].cover)
        g.undo()
        self.assertEqual(g.graph.nodes, {})

    def test_from_a_text(self):
        g = self.draw(("a", TEXT, (0, 0, 260, 60), "One line"), ("b", TEXT, (0, 200, 260, 120), "Q\n\n---\n\nA λόγος"))
        self.right(40, 220).click("Hide its answer until it’s clicked")
        self.assertIn("Click to see", self.seen("b"))
        self.right(40, 220).click("Show the answer at once")
        self.assertIn("λόγος", self.seen("b"))
        self.right(40, 20).click("Hide its answer until it’s clicked")
        self.assertEqual(g.writer.id, "a", "there's no answer yet: it's written next")
        self.press(g.writer.editor.t, "<Escape>")
        self.assertIn("---", self.node("a").text)
        self.assertEqual(read(g.graph.dump()).nodes["a"], self.node("a"))


class ExerciseTest(LaterTest):
    def test_written_on_the_graph(self):
        g = self.draw()
        x = next(x for x in exercises.exercises("grc") if len(x.answers) == 1 and x.given)
        i = self.put(KINDS["exercise"].of("grc", x.id), 0, 0)
        self.assertIn("Double-click here", self.seen(i))
        n = self.node(i)
        self.tap(n.x + 200, n.y + n.h - 15, times=2)
        self.assertEqual(g.writer.id, i)
        self.write(x.answers[0])
        self.press(g.writer.editor.t, "<Escape>")
        self.assertEqual(g.writer.id, "")
        self.assertIn("That’s it.", self.seen(i))
        self.assertGreaterEqual(self.node(i).h, self.b.full_height(self.node(i)) - 1)
        self.assertEqual(self.file().nodes[i].of["answer"], x.answers[0])
        g.undo()
        self.assertIn("Double-click here", self.seen(i))

    def test_leaving_it_empty(self):
        g = self.draw()
        x = exercises.exercises("la")[0]
        i = self.put(KINDS["exercise"].of("la", x.id), 0, 0)
        g.write(i)
        self.press(g.writer.editor.t, "<Escape>")
        self.assertIn("Double-click here", self.seen(i))


class MenuTest(LaterTest):
    def test_leaving_a_word_out(self):
        g = self.draw()
        i = self.put(KINDS["family"].of("λόγος"), 0, 0)
        x, y = next(((c[0] + 5) - self.b.camera.origin[0], (c[1] + 5) - self.b.camera.origin[1]) for k, (n, p, _) in
                    self.b.painter.pieces.items() if p.text.startswith("λογίζομαι") for c in [self.c.coords(k)])
        self.c.event_generate("<ButtonPress-3>", x=int(x), y=int(y))
        self.c.event_generate("<ButtonRelease-3>", x=int(x), y=int(y))
        self.root.update()
        m = next(m for m in reversed(self.menus) if m.shown)
        m.click("Leave “λογίζομαι” out")
        self.assertNotIn("λογίζομαι", self.seen(i))
        self.right(60, 10).click("Bring back what’s left out")
        self.assertIn("λογίζομαι", self.seen(i))

    def test_scansion_is_drawn_over_the_words(self):
        rows = self.app.library.passages(ILIAD)
        self.draw()
        i = self.put({**self.passage(0, 1), "kind": "scan"}, 0, 0)
        self.wait()
        self.assertIn("μῆνιν", self.seen(i).replace(" ", ""))
        self.assertGreater(len(rows), 1)
        n = replace(self.node(i), w=700.0)
        self.g.change([n])
        self.settle()
        self.assertIn("μῆνιν", self.seen(i).replace(" ", ""))


if __name__ == "__main__":
    unittest.main()
