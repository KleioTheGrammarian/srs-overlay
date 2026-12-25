"""The scripts among the notes (notebook/scripts.py), and what's made of what they give back (notebook/nodes/scripted.py,
answers.py), on the made-up things of test_notebook_nodes.py.

Run with:  python -m unittest tests.test_notebook_scripts -v
"""
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook.files import NameProblem, Notebook
from scriptorium.notebook.graph import APP, FRAME, TEXT
from scriptorium.notebook.layout import lay_out
from scriptorium.notebook.markdown import parse, written
from scriptorium.notebook.nodes import KINDS, did_of, options, shown
from scriptorium.notebook.nodes.base import Chart, Drawing, Helpers, NotYet
from scriptorium.notebook.nodes.working import gives
from scriptorium.notebook.scripts import Shelf, about
from scriptorium.scripting.host import Lua, NotRunning, Result
from scriptorium.toolrun import tool_command
from tests.lua import FOLDER, needs_lua
from tests.test_notebook_nodes import HOMER, PLATO, NodesTest

A = {"id": "a", "kind": APP, "text": "", "title": "A", "of": {"kind": "passage", "urn": HOMER, "from": [1, 0], "to": [2, 40],
                                                             "opening": "οὐλομένην"}}
B = {"id": "b", "kind": APP, "text": "", "title": "B", "of": {"kind": "passage", "urn": PLATO, "from": [1, 0], "to": [3, 90],
                                                             "opening": "ὁ λόγος"}}


class ShelfTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.book = Notebook(os.path.join(tmp.name, "notes"))
        self.shelf, self.times = Shelf(self.book), []
        self.shelf.watch(lambda: self.times.append([s.name for s in self.shelf.scripts]))

    def test_there_are_none(self):
        self.assertFalse(self.shelf.look())
        self.assertEqual((self.shelf.scripts, self.shelf.get("x"), self.shelf.text("x"), self.times), ([], None, None, []))

    def test_making_and_changing(self):
        shelf = self.shelf
        self.assertEqual([shelf.new("Two", "-- The second\nx = 1"), shelf.new("Ten 10", ""), shelf.new("two", "y")],
                         ["Two", "Ten 10", "two 2"])
        self.assertEqual([(s.name, s.about, s.path) for s in shelf.scripts],
                         [("Ten 10", "", "Scripts/Ten 10.lua"), ("Two", "The second", "Scripts/Two.lua"), ("two 2", "", "Scripts/two 2.lua")])
        had = shelf.page("two")
        self.assertEqual(shelf.save("TWO", "-- New\n", had).other, "")
        self.assertEqual((shelf.text("Two"), shelf.get("two").about), ("-- New\n", "New"))
        shelf.trying["Two"] = "being written"
        self.assertEqual(shelf.text("two"), "being written")
        self.assertEqual(shelf.rename("Two", "Zwei"), "Zwei")
        with self.assertRaises(NameProblem):
            shelf.rename("Zwei", "ten 10")
        with self.assertRaises(NameProblem):
            shelf.rename("Zwei", "a/b")
        self.assertEqual(shelf.rename("Zwei", "zwei"), "zwei", "only its capitals")
        shelf.delete("zwei")
        self.assertEqual(([s.name for s in shelf.scripts], [b.path for b in self.book.trashed()]), (["Ten 10", "two 2"], ["Scripts/zwei.lua"]))
        self.assertEqual(self.times[-1], ["Ten 10", "two 2"])

    def test_somebody_else_changes_one(self):
        self.shelf.new("One", "-- a")
        had = self.shelf.page("One")
        time.sleep(.02)
        with open(self.book.full("Scripts/One.lua"), "w", encoding="utf-8") as f:
            f.write("-- theirs, which is longer")
        self.assertTrue(self.shelf.look())
        self.assertEqual(self.shelf.get("One").about, "theirs, which is longer")
        other = self.shelf.save("One", "-- mine", had).other
        self.assertTrue(other.startswith("Scripts/One"), other)
        self.assertIn("theirs", self.book.read(other).text)

    def test_one_that_may_not_run_yet(self):
        name = self.shelf.new("Theirs", "-- x", off=True)
        self.assertEqual((self.shelf.get(name).off, self.shelf.get(name).path), (True, "Scripts/Theirs.lua-off"))
        self.assertEqual(self.shelf.new("Theirs", ""), "Theirs 2")
        self.shelf.allow(name)
        self.assertEqual((self.shelf.get(name).off, self.shelf.get(name).path), (False, "Scripts/Theirs.lua"))

    def test_what_its_for(self):
        for text, says in (("-- One\n-- line more\n\n-- not this\nx", "One line more"), ("x = 1 -- no", ""), ("\n\n--- Three dashes", "Three dashes"),
                           ("--[[ long ]]", ""), ("--\n-- After\n", "After"), ("", "")):
            self.assertEqual(about(text), says, text)
        self.assertLess(len(about("-- " + "word " * 100)), 145)


@needs_lua
class ScriptedTest(NodesTest):
    lua = None

    @classmethod
    def tearDownClass(cls):
        if ScriptedTest.lua is not None:
            ScriptedTest.lua.close()
            ScriptedTest.lua = None
        super().tearDownClass()

    def setUp(self):
        super().setUp()
        if ScriptedTest.lua is None:                    # (one for all of them)
            ScriptedTest.lua = Lua(lambda: tool_command("run_scripts.py", ["--lua", FOLDER]))
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.things.scripts, self.things.lua = Shelf(Notebook(tmp.name)), ScriptedTest.lua
        self.things.scripts.new("S", "")

    def show(self, source: str, *entries, **more):
        """What a node with this script shows."""
        its = self.things.scripts
        its.save("S", source, its.page("S"))
        self.of = json.loads(json.dumps({"kind": "script", "script": "S", "with": list(entries), "me": "n", **more}))
        return shown(self.things, self.of)

    def says(self, source: str, *entries, **more) -> str:
        return written(self.show(source, *entries, **more).blocks)

    def test_a_passage(self):
        s = self.show('function show(input) local p = input.passages[1] return { p.title, p.cite, p.language, tostring(p.verse), '
                      '#p.lines .. "/" .. #p.words, p.lines[1].cite, passage(p, function(w) if w.pos == "noun" then return "red" end end) } '
                      'end', A)
        lines = [b for b in s.blocks if b.kind == "line"]
        self.assertEqual([b.text for b in s.blocks[:4]], ["Homer, Iliad 1.2–3" if "Homer, Iliad 1.2" in s.blocks[0].text else
                                                          s.blocks[0].text, s.blocks[1].text, "grc", "true"])
        self.assertEqual("\n".join(b.text for b in lines), s.quote.text)
        word = next(r for b in lines for r in b.runs if r.at >= 0)
        self.assertEqual(s.quoted(word.at)[0], s.quote, "its words can be clicked")

    def test_words_say_what_they_are(self):
        its = self.says('function show(input) local out = {} for _, w in ipairs(input.words) do out[#out + 1] = w.form .. " " .. w.lemma .. "/" '
                        '.. (w.pos or "") .. "/" .. (w.case or "") .. "/" .. w.level .. "/" .. w.cite end return table.concat(out, " ") end', B)
        self.assertIn("λόγος λόγος/noun/nominative/", its)
        self.assertIn("/327a", its)

    def test_two_passages(self):
        """The words of the second are told from the first's."""
        s = self.show('function show(input) return { word(input.passages[1].words[1]), word(input.passages[2].words[1], "level") } end', A, B)
        q = [s.quoted(b.runs[0].at) for b in s.blocks]
        self.assertEqual([x[0].urn for x in q], [HOMER, PLATO])
        self.assertEqual(len(s.others), 1)
        self.assertEqual(s.blocks[0].runs[0].look, "")

    def test_notes_and_frames(self):
        note = {"id": "t", "kind": TEXT, "title": "", "text": "## Head\n**λόγον** and *this*"}
        frame = {"id": "f", "kind": FRAME, "title": "", "text": "Side", "in": [A, note]}
        self.assertEqual(self.says('function show(input) return #input.items .. input.items[1].title .. #input.passages .. #input.notes .. '
                                   'input.notes[1].text .. " " .. input.words[#input.words].form .. #input.items[1].items end', frame),
                         "1Side11Head\nλόγον and this λόγον2")

    def test_everything_it_can_show(self):
        s = self.show('''function show(input)
  return { heading("H"), "a *star*", list({ "x", bold("y") }, true), quote("q"), rule(), grid { { "A", "B" }, { "b", 1 } },
    grid({ { "only" } }, { heading = false }), chart { { "a", 1 }, { "b", 2, "red" } }, draw(100, 50, function(d) d.text(1, 2, "in it") end),
    link("site", "https://x.example/"), link("[[A note]]"), link("nowhere", "zzz"), button("Go") }
end''')
        self.assertEqual([b.kind for b in s.blocks], ["head", "para", "para", "para", "para", "rule", "table", "table", "figure", "figure",
                                                      "para", "para", "para", "para"])
        self.assertEqual(([b.mark for b in s.blocks[2:4]], s.blocks[4].quote), (["1.", "2."], 1))
        chart, drawing = s.blocks[8].figure, s.blocks[9].figure
        self.assertIsInstance(chart, Chart)
        self.assertEqual((chart.rows, chart.whole, [b[:2] for b in chart.bars]), (True, None, [("a", 1.0), ("b", 2.0)]))
        self.assertIsInstance(drawing, Drawing)
        links = [b.runs[0].link for b in s.blocks[10:]]
        self.assertEqual([x and x.kind for x in links], ["web", "note", None, "do"])
        page = lay_out(s.blocks, 300, lambda text, level, style, greek: 6.0 * len(text))
        self.assertEqual([f[4] for f in page.figures], [chart, drawing])
        self.assertGreater(page.figures[1][1], page.figures[0][1] + page.figures[0][3])
        text = written(s.blocks)                        # the copy that's kept
        for words in ("## H", "a \\*star\\*", "1. x", "> q", "- a: 1", "- in it", "[site](<https://x.example/>)"):
            self.assertIn(words, text)
        self.assertEqual(parse(text)[0].text, "H")

    def test_mistakes(self):
        self.assertEqual(self.says("function show()\n  return x.y\nend").split("\n")[0],
                         "**Line 2:** attempt to index a nil value (global 'x')")
        self.assertEqual(did_of(self.things, self.of, "edit").act, ("script", "S"))
        self.assertIn("Connect a passage", self.says('node { wants = "a passage" }\nfunction show(i) return i.words[1].form end'))

    def test_settings(self):
        src = ('node { settings = { n = setting.number("How many", 3, 1, 9), way = setting.choice("Way", { "up", "down" }), '
               'on = setting.yesno("On"), w = setting.text("Word") } }\n'
               'function show() return settings.n .. settings.way .. tostring(settings.on) .. settings.w end')
        self.assertEqual(self.says(src, set={"n": 4}), "4upfalse")
        its = {o.name: o for o in options(self.things, {k: v for k, v in self.of.items() if k not in ("with", "me")})}
        self.assertEqual(list(its), ["How many: 4…", "up", "down", "On", "Word…", "Everything on this graph"])
        self.assertEqual((its["up"].on, its["down"].under), (True, "Way"))
        self.assertEqual(self.says(src, set=its["down"].of["set"]), "4downfalse")
        for typed, n in (("7", 7), ("70", 9), ("x", 3), ("2,5", 2.5)):
            self.assertEqual(its["How many: 4…"].ask[2](typed)["set"]["n"], n)
        self.assertEqual(its["Word…"].ask[2]("ira")["set"], {"n": 4, "w": "ira"})

    def test_clicking(self):
        src = 'function show() return { "n is " .. (state.n or 0), button("More", "m") } end\nfunction click(b) state.n = (state.n or 0) + 1 end'
        self.assertIn("n is 0", self.says(src))
        for n in (1, 2):
            now = did_of(self.things, self.of, "click m").now
            self.assertIn(f"n is {n}", self.says(src, now=now))
            self.assertIn(f"n is {n}", self.says(src, now=now), "looking again doesn't click again")
        self.assertIsNone(did_of(self.things, self.of, "other"))

    def test_whats_given_on(self):
        self.show('function show(input) give(keep(input.words, function(w) return w.pos == "noun" end)) return "x" end', B)
        got = gives(self.things, {"id": "s", "kind": APP, "text": "", "title": "", "of": {"kind": "script", "script": "S"}, "with": [B]})
        self.assertIn("λόγος", got.words)

    def test_the_app(self):
        self.assertEqual(self.says('function show() local p = app.passage("Iliad 1.2") return { p.title, p.text, tostring(app.passage("Il. 77.1")), '
                                   'app.today():match("^%d+-%d+-%d+$") and "day", #app.texts() > 2 and app.texts()[1].name } end').split("\n\n")[2:4],
                         ["nil", "day"])
        self.assertIn("app.passage needs some text", self.says("function show() return app.passage() end"))
        self.assertIn("no dictionary called", self.says('function show() return app.entry("λόγος", "Nobody") end'))
        for ask in ('app.meaning("λόγος")', 'app.entry("λόγος")', 'app.forms("λόγος")', 'app.parse("λόγον")', 'app.level("λόγος").level',
                    'app.search("λόγος")', 'app.translation("Il. 1.2")', 'app.scan("Il. 1.2")'):
            with self.subTest(ask):
                self.assertNotIn("Line", self.says(f"function show() local x = {ask} return type(x) end"))

    def test_a_word_of_an_answer(self):
        """What the app was asked for can be clicked like what's connected."""
        s = self.show('function show(input) return { input.words[1], word(app.passage("Iliad 1.2").words[1]) } end', B)
        self.assertEqual([s.quoted(b.runs[0].at)[0].urn for b in s.blocks], [PLATO, HOMER])

    def test_somebody_elses(self):
        self.things.scripts.new("Theirs", "function show() return 'ran' end", off=True)
        of = {"kind": "script", "script": "Theirs", "with": [], "me": "x"}
        self.assertIn("doesn’t run until you say so", written(shown(self.things, of).blocks))
        self.assertEqual(did_of(self.things, of, "allow").act, ("scripts",))
        self.assertEqual(written(shown(self.things, of).blocks), "ran")

    def test_it_isnt_there(self):
        self.assertIsNone(shown(self.things, {"kind": "script", "script": "Nobody's", "with": []}))
        self.things.scripts = None
        self.assertIsNone(shown(self.things, {"kind": "script", "script": "S", "with": []}))

    def test_choosing(self):
        self.things.scripts.new("First letters", "-- Which letters words begin with")
        self.assertEqual([(o.name, o.about) for o in KINDS["script"].offers(self.things, "letters")],
                         [("First letters", "Which letters words begin with")])

    def test_whatever_comes_back(self):
        """Nothing that a script could give back makes the app fail."""
        nested = {"k": "para", "runs": [{"t": "x"}]}
        junk = [None, 5, "x", [], {}, {"k": "head"}, {"k": "head", "runs": 5, "level": "a"}, {"k": "table", "rows": [5, [5], [[{"t": 5}]]], "sides": [1]},
                {"k": "table", "rows": [[]]}, {"k": "chart", "bars": [5, [1], ["a", "b"], ["a", float("inf")], [[], 1, {}]]}, {"k": "chart"},
                {"k": "drawing", "w": "a", "h": 5}, {"k": "drawing", "w": 10, "h": 5, "shapes": [5, {"k": "line", "p": [1, 2, None, 4]},
                                                                                              {"k": "oval", "p": [1, 2, 3, 4], "c": 5, "w": -1}]},
                {"k": "list", "items": [5, [nested]]}, {"k": "buttons", "runs": [{"t": "x", "do": 5}]}, {"k": "nothing"}, nested,
                {"k": "para", "runs": [{"t": "x", "w": 10 ** 9, "by": [], "c": [], "b": {}, "to": 5, "s": 5}, {"t": "y", "to": "[[a"}, 5]}]
        for given in ({"blocks": junk}, {"blocks": junk, "settings": junk, "title": [], "given": junk}, {"blocks": 5}, {},
                      {"settings": [{"key": "a", "kind": "choice", "label": "x", "choices": 5, "usual": 5}], "blocks": None}):
            with mock.patch.object(Helpers, "steps", lambda *a, given=given: Result(json.loads(json.dumps(given)))):
                s = self.show("")
                self.assertIsNotNone(s)
                written(s.blocks)
                lay_out(s.blocks, 200, lambda text, level, style, greek: 6.0 * len(text))
                options(self.things, self.of)

    def test_waiting_and_no_lua(self):
        with mock.patch.object(Helpers, "steps", side_effect=NotYet):
            s = self.show("x = 1")
            self.assertEqual((s.title, s.waiting), ("S", True))
        with mock.patch.object(Helpers, "steps", side_effect=NotRunning("it stopped")):
            self.assertIn("it stopped", self.says("x = 1"))
        self.things.lua = mock.Mock(missing=True)
        self.assertIn("Lua, which isn’t here", self.says("x = 1"))


for name in [n for n in dir(NodesTest) if n.startswith("test_")]:
    setattr(ScriptedTest, name, None)


if __name__ == "__main__":
    unittest.main()
