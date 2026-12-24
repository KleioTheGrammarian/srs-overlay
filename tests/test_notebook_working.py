"""The working nodes (notebook/nodes/working.py) and Grow (growing.py), without a window: what's connected to one, what each
makes of it, and what each kind of node can grow into. On the made-up things of test_notebook_nodes.py.

Run with:  python -m unittest tests.test_notebook_working -v
"""
import json
import os
import random
import sys
import unittest
from collections import Counter
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook.export import as_html
from scriptorium.notebook.graph import APP, FRAME, HEADING, NOTE, TEXT, Edge, Graph, Node
from scriptorium.notebook.markdown import parse, written
from scriptorium.notebook.nodes import KINDS, WORKING as SOURCES, did_of, options, shown
from scriptorium.notebook.nodes.growing import growths
from scriptorium.notebook.nodes.working import WORKING, connected, flat, words_of
from tests.test_notebook_nodes import CAESAR, FIRST, HOMER, PLATO, NodesTest, fill

A = {"kind": "passage", "urn": HOMER, "from": [1, 0], "to": [2, 40], "opening": "οὐλομένην"}
B = {"kind": "passage", "urn": PLATO, "from": [1, 0], "to": [3, 90], "opening": "ὁ λόγος"}


def app(of: dict, i: str = "x", **more) -> dict:
    """Something of the app's, connected."""
    return {"id": i, "kind": APP, "of": of, "text": "", "title": i, **more}


def text(words: str, kind: str = TEXT, title: str = "", **more) -> dict:
    """A text, a note or a heading, connected."""
    return {"id": words[:9], "kind": kind, "text": words, "title": title, **more}


class WorkingTest(NodesTest):
    def made(self, kind: str, *entries, **more) -> str:
        """What a working node shows with these connected."""
        s = shown(self.things, json.loads(json.dumps({"kind": kind, **more, "with": list(entries)})))
        self.assertIsNotNone(s)
        self.said = s
        return f"{s.title}\n{written(s.blocks)}"

    def do(self, kind: str, what: str, *entries, **more):
        """What comes of clicking something in it."""
        return did_of(self.things, {"kind": kind, **more, "with": list(entries)}, what)


for name in [n for n in dir(NodesTest) if n.startswith("test_")]:
    setattr(WorkingTest, name, None)


class ConnectedTest(unittest.TestCase):
    """What's connected to what on a graph."""

    def graph(self, nodes: dict, *edges) -> Graph:
        g = Graph()
        for i, (kind, box, words, *of) in nodes.items():
            g.nodes[i] = Node(i, kind, *(float(v) for v in box), words, of=of[0] if of else {})
        for n, (a, b) in enumerate(edges):
            g.edges[f"e{n}"] = Edge(f"e{n}", a, b)
        return g

    def ids(self, its: list[dict]) -> list:
        return [(e["id"], self.ids(e["in"])) if "in" in e else (e["id"],
                                                                self.ids(e["with"])) if "with" in e else e["id"] for e in its]

    def test_in_the_order_you_would_read_them(self):
        g = self.graph({"w": (APP, (0, 0, 9, 9), "", {"kind": "outline"}), "c": (TEXT, (500, 10, 50, 50), "c"),
                        "a": (NOTE, (100, 0, 50, 50), "a.md"), "d": (HEADING, (0, 400, 50, 50), "d"),
                        "no": (TEXT, (0, 0, 5, 5), "no")},
                       ("c", "w"), ("w", "a"), ("d", "w"))
        its = connected(g, "w", lambda n: n.text)
        self.assertEqual(self.ids(its), ["a", "c", "d"])
        self.assertEqual((its[0]["title"], its[1]["text"]), ("a", "c"))
        self.assertEqual(self.ids(connected(g, "w", lambda n: n.text, True)), ["no", "a", "c", "d"], "everything on the graph")

    def test_a_frame_has_what_is_in_it(self):
        g = self.graph({"w": (APP, (900, 0, 9, 9), "", {"kind": "outline"}), "f": (FRAME, (0, 0, 500, 500), "One"),
                        "in": (FRAME, (10, 200, 300, 250), "Two"), "a": (TEXT, (20, 20, 50, 50), "a"),
                        "b": (TEXT, (20, 250, 50, 50), "b"),
                        "x": (TEXT, (600, 0, 50, 50), "x")}, ("f", "w"), ("a", "w"))
        its = connected(g, "w", lambda n: n.text)
        self.assertEqual(self.ids(its), [("f", ["a", ("in", ["b"])])], "what's connected and in the frame is there once")
        self.assertEqual([e["id"] for e in flat(its)], ["a", "b"])

    def test_working_nodes_one_after_another(self):
        """Only a line from the one to the other counts, and they can't go round in a circle."""
        w = {"kind": "inwords"}
        g = self.graph({"a": (TEXT, (0, 0, 9, 9), "a"), "u": (APP, (50, 0, 9, 9), "", w), "v": (APP, (99, 0, 9, 9), "",
                                                                                                {"kind": "quiz"})},
                       ("a", "u"), ("u", "v"))
        self.assertEqual(self.ids(connected(g, "v", lambda n: n.text)), [("u", ["a"])])
        self.assertEqual(self.ids(connected(g, "u", lambda n: n.text)), ["a"])
        g.edges["back"] = Edge("back", "v", "u")
        self.assertEqual(self.ids(connected(g, "u", lambda n: n.text)), ["a", ("v", [])])
        ring = self.graph({str(n): (APP, (n, 0, 9, 9), "", w) for n in range(30)},
                          *((str(a), str(b)) for a in range(30) for b in
                                                                                     (a + 1, a + 2) if b < 30), ("29", "0"))
        connected(ring, "29", lambda n: n.text)


class WordsTest(WorkingTest):
    def test_words_as_the_reader_counts_them(self):
        its, times = words_of(self.things, [app(A), app(B, "y")])
        self.assertEqual([w.lemma for w in its.values()][:1], ["λόγος"])
        self.assertEqual(times[next(iter(its))], 5)
        again, twice = words_of(self.things, [app(A), app(A | {"kind": "scan"}, "y")])
        self.assertEqual(max(twice.values()), 2, "the same lines, connected twice")
        said = self.made("inwords", app(A), app(B, "y"))
        self.assertRegex(said, r"\| λόγος \| [^|]*\| 5 \|")

    def test_only_some_words(self):
        for which, there, gone in (("VERB", "ἐστὶ", "| λόγος"), ("NOUN", "λόγος", "| ἐστ"), ("new", "λόγος", "zzz")):
            its = self.made("inwords", app(B), which=which)
            self.assertIn(f"| {there} |", its, which)
            self.assertNotIn(gone, its, which)
        self.app.store.add("λόγος", "word", "Mine")
        self.assertNotIn("| λόγος", self.made("inwords", app(B), which="new"))
        self.made("inwords", app(B), order="abc")
        self.assertEqual([row[1][0].text for row in self.said.blocks[1].rows[1:]], ["ἀγαθὸς", "ἄνθρωπος", "ἐστὶ", "λόγος",
                                                                                    "ὁ"])

    def test_from_a_note(self):
        """A note's words are looked up; its English isn't Greek."""
        its = self.made("inwords", text("See **λόγον** and ἐστί, or so. [λόγος](https://x.example)", NOTE, "On words"))
        self.assertIn("| λόγος |", its)
        self.assertIn("2 different words, in 2", its)
        self.assertIn("nothing it can use", self.made("inwords", text("Only English.")))
        self.assertIn("Connect passages to it", self.made("inwords"))

    def test_counting(self):
        its = self.made("count", app(A))
        bars = {b[0]: b[1] for b in self.said.chart.bars}
        part = self.things.part(HOMER, (1, 0), (2, 40), "οὐλομένην")
        cases = Counter(w.read.feats.split("Case=")[1][:3] for w in part.words if "Case=" in w.read.feats)
        self.assertEqual(bars, {{"Nom": "nominative", "Acc": "accusative"}[k]: n for k, n in cases.items()})
        self.assertIn("Count forms: case", its)
        self.assertIn("|  | x | y |", self.made("count", app(A), app(B, "y"), by="pos"))
        self.assertIsNone(self.said.chart)
        self.assertIsNone(shown(self.things, {"kind": "count", "by": "nonsense", "with": [app(A)]}))

    def test_comparing(self):
        its = self.made("compare", app(A), app(B, "y"))
        self.assertIn("**In both: 1**\nλόγος", its)
        self.assertIn("**Only in y: ", its)
        self.assertIn("Connect another", self.made("compare", app(A)))
        self.assertIn("In all of them", self.made("compare", app(A), app(B, "y"), text("λόγος", title="z")))
        got = KINDS["compare"].gives(self.things, {"kind": "compare", "with": [app(A), app(B, "y")]})
        self.assertEqual(got.words, ["λόγος"])

    def test_one_after_another(self):
        """Verbs in a passage, to a quiz."""
        verbs = app({"kind": "inwords", "which": "VERB"}, "verbs", **{"with": [app(B)]})
        asked = [q for q, _ in KINDS["quiz"].asked(self.things, {"with": [verbs]})]
        self.assertEqual(asked, ["εἰμί"])


class CardsTest(WorkingTest):
    def test_words_without_a_card(self):
        self.app.store.add("ἀγαθός", "good", "Mine")
        its = self.made("tocards", app(B))
        self.assertIn("not in your cards", its)
        self.assertNotIn("\nἀγαθός", its)
        words = self.do("tocards", "grc", app(B)).act[1]
        self.assertEqual((words.lang, words.total - words.have), ("grc", sum(n for _, n in words.words)))
        self.assertIn("λόγος", [words.sample[u][0] for u, _ in words.words])
        for u, _ in words.words:
            self.assertTrue(self.app.vocab.card_text(u, *words.sample[u])[0])
        self.assertIsNone(self.do("tocards", "la", app(B)))
        latin = {"kind": "passage", "urn": CAESAR, "from": [1, 0], "to": [1, 40], "opening": "rex amat"}
        self.assertIn("Make Latin cards", self.made("tocards", app(B), app(latin, "z")))

    def test_reviewing_only_these(self):
        store = self.app.store
        a, b, c = (store.add(f, g, "Mine") for f, g in (("λόγος", "word"), ("ἀγαθός", "good"), ("rēx", "king")))
        off = store.add("θεός", "god", "Mine")
        store.db.execute("UPDATE cards SET state='review', interval=9, due=? WHERE id=?", (1.0, a))
        store.db.execute("UPDATE cards SET state='review', interval=9, due=? WHERE id=?", (9e12, b))
        store.db.execute("UPDATE cards SET off=1 WHERE id=?", (off,))
        store.db.commit()
        its = [app(KINDS["card"].of(store.get(i)), str(i)) for i in (a, b, c, off)]
        said = self.made("review", *its)
        self.assertIn("**3 cards**  1 due, 1 not studied yet, 1 not due yet", said)
        self.assertEqual([self.do("review", w, *its).act for w in ("review", "learn", "practise")],
                         [("review", [a], False), ("review", [c], False), ("review", [b], True)])
        self.assertEqual(self.do("review", "practise", app(B)).act, ("review", [b], True), "the words of a passage")
        self.assertIsNone(self.do("review", "review", app({"kind": "term", "term": "aorist"})))

    def test_a_quiz(self):
        its = [app(KINDS["meaning"].of("λόγος")), text("What is it?\n\n---\n\nA *word*", cover=True),
               app(KINDS["meaning"].of("εἰμί"), "z")]
        asked = KINDS["quiz"].asked(self.things, {"with": its})
        self.assertEqual([q for q, _ in asked], ["λόγος", "What is it?", "εἰμί"])
        self.assertEqual(asked[1][1], "A word")
        self.assertIn("3 to ask", self.made("quiz", *its))
        now = self.do("quiz", "begin", *its).now
        self.assertEqual(sorted(now["left"]), [0, 1, 2])
        for n, what in enumerate(("knew", "missed-it", "knew")):
            question, answer = asked[now["left"][0]]
            said = self.made("quiz", *its, now=now)
            self.assertIn(f"{n + 1} of 3", said)
            self.assertNotIn(answer, said.replace(question, ""))
            now = self.do("quiz", "open", *its, now=now).now
            self.assertIn(answer.split(";")[0], self.made("quiz", *its, now=now))
            now = self.do("quiz", what, *its, now=now).now
        self.assertIn("2 of 3 known", self.made("quiz", *its, now=now))
        self.assertEqual(self.do("quiz", "missed", *its, now=now).now["left"], now["missed"])
        self.assertIn("to ask", self.made("quiz", its[0], now=now), "something else is connected now: it begins again")
        back = KINDS["quiz"].asked(self.things, {"with": its, "back": True})
        self.assertEqual([a for _, a in back], ["λόγος", "What is it?", "εἰμί"])
        self.assertIsNone(self.do("quiz", "knew", *its))

    def test_a_quiz_on_a_passage(self):
        """What you know well isn't asked, unless you want it."""
        store = self.app.store
        its_id = store.add("λόγος", "word", "Mine")
        store.db.execute("UPDATE cards SET state='review', interval=90, due=9e12 WHERE id=?", (its_id,))
        store.db.commit()
        self.app.vocab.refresh(force=True)
        asked = {easy: [q for q, _ in KINDS["quiz"].asked(self.things, {"with": [app(B)],
                                                                        "easy": easy})] for easy in (False, True)}
        self.assertEqual((set(asked[True]) - set(asked[False])), {"λόγος"})


class DocumentTest(WorkingTest):
    def test_an_outline(self):
        frame = {"id": "f", "kind": FRAME, "text": "Part one", "title": "", "in": [text("Some *thoughts*."), app(A, "p")]}
        its = [text("Logos", HEADING), frame, text("Body of it.", NOTE, "My note"), {"id": "w", "kind": "web",
                                                                                     "text": "https://x.example",
                                                                                    "title": "A page"}]
        said = self.made("outline", *its, title="On  words\nmore")
        for line in ("On words more", "1  **Logos**", "2  **Part one**", "2.1  Some thoughts.", "2.2  p", "3  My note"):
            self.assertIn(line, said.replace("\\", ""))
        what, name, md = self.do("outline", "save", *its, title="On words").act
        self.assertEqual((what, name), ("save", "On words"))
        order = [md.index(x) for x in ("# On words", "## Logos", "## Part one", "Some *thoughts*.", "> οὐλομένην",
                                       "> — Homer, Iliad 1\\.2–3",
                                       "## My note", "Body of it.", "[A page](<https://x.example>)")]
        self.assertEqual(order, sorted(order))
        self.assertIn("## Works cited\n\nHomer, *Iliad*", self.do("outline", "note", *its, cited=True).act[2])

    def test_works_cited(self):
        self.app.store.save_composition("grc", "ὁ λόγος")
        its = [app(A), app(A | {"from": [3, 0], "to": [3, 40], "opening": "πολλὰ"}, "b"), app(B, "c"),
               app({"kind": "section", "book": "smyth",
                                                                                                         "n": "1824"}, "s")]
        said = self.made("references", *its)
        self.assertLess(said.index("Homer, *Iliad*"), said.index("Plato, *Republic*"))
        self.assertIn("1.2–3; 1.4", said)
        self.assertIn("*A Greek Grammar for Colleges*. New York", said)
        self.assertEqual(self.do("references", "copy", *its).act[1].count("\n"), 2)
        self.assertEqual(len(self.do("references", "save", *its).act[1]), 3)
        self.assertNotIn("1.4", self.made("references", *its, places=False))
        self.assertIn("nothing it can use", self.made("references", text("λόγος")))

    def test_a_sheet(self):
        self.assertIn("Homer, Iliad 1.2–3", self.made("sheet", app(A), app(B, "y")).replace("\\", ""))
        what, parts, which = self.do("sheet", "sheet", app(A), app(B, "y")).act
        self.assertEqual((what, [p.urn for p in parts], which), ("sheet", [HOMER, PLATO],
                                                                 self.app.store.setting("sheet_words")))

    def test_as_a_page(self):
        md = ("# T <b>\n\nOne *two* **three** `x<y`\nnext\n\n> quoted\n\n- a\n- [x] b\n\n| a | b |\n|-|-|\n| 1 | <i> |\n\n![[p.png]] "
              "[bad](javascript:alert(1)) [ok](https://x.example/?a=1&b=2)\n\n***\n")
        page = as_html("A & B", md, lambda name: os.path.abspath(name))
        for said in ("<title>A &amp; B</title>", "<h1>T &lt;b&gt;</h1>", "<i>two</i>", "<b>three</b>",
                     "<code>x&lt;y</code>", "<br>next",
                     "<blockquote>", "</blockquote>", "• a", "☑ b", "<td>&lt;i&gt;</td>", "p.png\"", "<hr>",
                     '<a href="https://x.example/?a=1&amp;b=2">ok</a>'):
            self.assertIn(said, page)
        self.assertNotIn("href=\"javascript", page)
        self.assertEqual(page.count("<blockquote>"), page.count("</blockquote>"))


class GrowTest(WorkingTest):
    def grown(self, of: dict, **more) -> dict[str, list]:
        """{a line of the menu: what it brings}"""
        its = growths(self.things, {"kind": APP, "of": of, "text": "", "title": "", **more})
        self.assertEqual(len({g.name for g in its}), len(its))
        return {g.name: g.its for g in its}

    def test_every_kind(self):
        """Whatever it brings shows something, and isn't itself."""
        its = fill(self.app)
        for kind in FIRST:
            for name, brings in self.grown(its[kind]).items():
                self.assertNotIn(its[kind], brings)
                for of in brings:
                    if of["kind"] not in ("page", "clauses"):
                        self.assertIsNotNone(shown(self.things, json.loads(json.dumps(of))), (kind, name, of))

    def test_a_passage(self):
        its = self.grown(A)
        self.assertEqual(shown(self.things, its["Its scansion"][0]).title, "Homer, Iliad 1.2–3")
        after = shown(self.things, its["What comes after it"][0])
        self.assertEqual(after.title, "Homer, Iliad 1.4–5")
        self.assertIn(KINDS["meaning"].of("λόγος"), its["The words you don’t have cards for"])
        self.assertNotIn("What comes after it", self.grown(A | {"from": [7, 0], "to": [7, 40], "opening": "Ἀτρεΐδης"}))

    def test_a_word(self):
        self.app.store.add("λόγος", "word", "Mine")
        its = self.grown(KINDS["meaning"].of("λόγος"))
        self.assertNotIn("Its meaning, in short", its)
        for name in ("Its entry in the dictionary", "Its card", "Its forms", "Its family", "Every place in your texts"):
            self.assertIn(name, its)

    def test_a_note(self):
        entry = {"kind": NOTE, "text": "Il. 1.1 has λόγος, says Smyth 1824.", "title": "N", "path": "N.md"}
        its = {g.name: g.its for g in growths(self.things, entry, lambda path: (["B.md"], []))}
        self.assertEqual(its["The notes it links to"], ["B.md"])
        self.assertEqual([x["kind"] for x in its["The passages and sections it names"]], ["passage", "section"])
        self.assertNotIn("The notes that link to it", its)


class NonsenseTest(WorkingTest):
    def test_they_are_all_known_to_be_working_nodes(self):
        self.assertEqual({s.kind for s in SOURCES}, WORKING)

    def test_anything(self):
        """What a stranger's graph has connected, and says of it."""
        its, rng = fill(self.app), random.Random(6)
        good = [app(its[k], k) for k in FIRST] + [text("λόγος *ira* Il. 1.1"), text("Q\n\n---\n\nA", cover=True),
                                                  text("H", HEADING),
                                                 {"id": "f", "kind": FRAME, "text": "F", "title": "", "in": [app(A)]}]
        junk = [None, "", -1, 10 ** 12, True, [], {}, "x" * 3000, [None], ["a"], {"left": [5]},
                {"left": [0], "missed": [], "knew": 0}]
        with mock.patch.object(self.things.helpers, "later", side_effect=lambda key, version,
                               begin: begin()(mock.Mock(is_set=lambda: False))):
            for n in range(700):
                source = rng.choice(SOURCES)
                entries = json.loads(json.dumps(rng.sample(good, rng.randint(0, 4))))
                if rng.random() < .3:
                    entries.append(app({"kind": rng.choice(sorted(WORKING))}, "w", **{"with": [rng.choice(good)]}))
                for e in entries:
                    if "of" in e and rng.random() < .3:
                        e["of"][rng.choice(list(e["of"]))] = rng.choice(junk)
                of = {"kind": source.kind, "with": entries}
                for _ in range(rng.randrange(3)):
                    of[rng.choice(("which", "order", "by", "most", "every", "back", "now", "title", "cited",
                                   "places"))] = rng.choice(junk)
                s = shown(self.things, of)
                if s is not None:
                    parse(written(s.blocks))
                options(self.things, of)
                did_of(self.things, of, rng.choice(("begin", "open", "knew", "missed", "missed-it", "save", "copy", "grc",
                                                    "review", "sheet")))


if __name__ == "__main__":
    unittest.main()
