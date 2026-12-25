"""Scripts in Lua, without the app: what they can use, what's said of their mistakes, what they can't get at (scripting/sandbox.py,
resources/scripting/prelude.lua), and the process they run in, which can always be ended (host.py, tools/run_scripts.py).

Run with:  python -m unittest tests.test_scripting -v
"""
import json
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.scripting import host
from scriptorium.scripting.host import WAITING, Lua, NotRunning, wait
from scriptorium.scripting.sandbox import Sandbox, letters
from scriptorium.toolrun import tool_command
from tests.lua import FOLDER, needs_lua

WORDS = [{"form": f, "lemma": lemma, "pos": pos, "case": case, "known": known, "_at": at, "level": 0} for f, lemma, pos, case,
         known, at in (("μῆνιν", "μῆνις", "noun", "accusative", True, 0), ("ἄειδε", "ἀείδω", "verb", None, False, 6),
                       ("θεὰ", "θεά", "noun", "vocative", True, 12))]
PASSAGE = {"title": "Homer, Iliad 1.1", "verse": True, "words": WORDS,
           "lines": [{"cite": "1.1", "number": "1", "text": "μῆνιν ἄειδε θεὰ.", "pieces": [1, " ", 2, " ", 3, "."]}]}


def passage() -> list[dict]:
    """A passage that's connected, made anew."""
    return json.loads(json.dumps([{"kind": "passage", "title": "Homer, Iliad 1.1", "text": "μῆνιν", "passages": [PASSAGE]}]))


@needs_lua
class SandboxTest(unittest.TestCase):
    def setUp(self):
        self.said, self.asked = [], []
        self.sandbox = Sandbox(self.answer, self.said.append, FOLDER, seconds=.4)

    def answer(self, what, args):
        self.asked.append((what, args))
        if what == "passage":
            raise LookupError("There's no such place.")
        return {"meaning": "wrath", "texts": [{"title": "Iliad"}]}.get(what)

    def go(self, source: str, items=None, settings=None, state=None, click=None) -> dict:
        return self.sandbox.run(source, passage() if items is None else items, settings or {}, state or {}, click)

    def blocks(self, body: str, **more) -> list[dict]:
        """What show() makes, from what it returns."""
        its = self.go(f"function show(input)\n  return {body}\nend", **more)
        self.assertNotIn("message", its)
        return its["blocks"]

    def text(self, body: str, **more) -> str:
        return " / ".join("".join(r["t"] for r in b.get("runs", ())) for b in self.blocks(body, **more))

    def wrong(self, source: str, **more) -> tuple:
        its = self.go(source, **more)
        return its.get("message"), its.get("line")

    # ------------------------------------------------------------ what it can do
    def test_text(self):
        self.assertEqual(self.text('text.length("μῆνιν") .. text.first("ἄειδε", 2) .. text.last("θεά")'), "5ἄεά")
        self.assertEqual(self.text('text.bare("Μῆνιν") .. text.upper("ἀείδω") .. text.lower("ΜΗΝΙΣ") .. text.beta("mh=nin")'),
                         "μηνινἈΕΊΔΩμηνιςμῆνιν")
        self.assertEqual(self.text('text.language("μῆνις") .. text.language("ira")'), "grcla")
        self.assertEqual(self.text('table.concat(text.words("μῆνιν ἄειδε, θεά· οὐδ’ arma"), "|")'), "μῆνιν|ἄειδε|θεά|οὐδ’|arma")
        self.assertEqual(self.text('tostring(text.same("Μῆνιν", "μηνιν")) .. tostring(text.has("Μῆνιν", "ηνι"))'), "truetrue")
        self.assertEqual(self.text("text.bare(input.words[1])"), "μηνιν", "a word will do for a text")
        self.assertEqual(letters("ᾧ\u0301x"), ["ᾧ\u0301", "x"])

    def test_what_it_shows(self):
        its = self.blocks('{ heading("H", 1), "plain", bold(color("x", "red")), { "a ", italic("b") }, list { 1, "two" }, rule(), '
                          'quote("q"), { muted("c"), strike("d") } }')
        self.assertEqual([b["k"] for b in its], ["head", "para", "para", "para", "list", "rule", "para", "para"])
        self.assertEqual("".join(r["t"] for r in its[3]["runs"]), "a b")
        self.assertEqual(its[2]["runs"], [{"t": "x", "c": "red", "s": "b"}])
        self.assertEqual(its[-1]["runs"], [{"t": "c", "c": "muted"}, {"t": "d", "s": "s"}], "pieces of text are one line")
        self.assertEqual([[r["t"] for r in x] for x in its[4]["items"]], [["1"], ["two"]])

    def test_words_and_passages(self):
        self.assertEqual(self.blocks('word(input.words[2], "case")')[0]["runs"], [{"t": "ἄειδε", "w": 6, "by": "case"}])
        line, = self.blocks('passage(input.passages[1], function(w) return w.known and "green" end)')
        self.assertEqual([(r["t"], r.get("c"), r.get("by")) for r in line["runs"]],
                         [("μῆνιν", "green", None), (" ", None, None), ("ἄειδε", None, "plain"), (" ", None, None),
                          ("θεὰ", "green", None), (".", None, None)])
        self.assertEqual((line["k"], line["mark"]), ("line", "1"))
        self.assertEqual({r.get("by") for r in self.blocks("passage(input.passages[1])")[0]["runs"]}, {"reader", None})
        self.assertEqual(self.text("input.words[1]"), "μῆνιν")
        self.assertEqual(self.text("#input.items .. #input.passages .. #input.words .. #input.notes"), "1130")

    def test_counting(self):
        self.assertEqual(self.text('ranked(tally(input.words, "pos"))[1][1]'), "noun")
        self.assertEqual(self.text('table.concat(map(sorted(input.words, "form"), "form"), " ")'), "ἄειδε θεὰ μῆνιν")
        self.assertEqual(self.text('table.concat(sorted({3, 1, 2}), "")'), "123")
        self.assertEqual(self.text('#keep(input.words, "known")'), "2")
        its, = self.blocks('chart(tally(input.words, "pos"), { percent = true })')
        self.assertEqual((its["bars"], its["whole"], its["kind"]), ([["noun", 2, ""], ["verb", 1, ""]], 3, "rows"))
        its, = self.blocks('chart({ {"a", 1}, {"b", 2.5, "green"} }, "share")')
        self.assertEqual((its["bars"], its["kind"]), ([["a", 1, ""], ["b", 2.5, "green"]], "share"))

    def test_tables_and_drawings(self):
        its, = self.blocks('grid { {"Word", "n"}, {input.words[1], 3}, {"x", 4} }')
        self.assertEqual((its["sides"], its["rows"][1][0][0]["w"]), (["left", "right"], 0), "numbers stand at the right")
        its, = self.blocks('draw(200, 100, function(d) d.line(0, 0, d.width, 50, { color = "red", arrow = true }) '
                           'd.circle(50, 50, 20, { fill = "blue" }) d.rect(1, 2, 3, 4) d.path({0, 0, 1, 1, 2, 0}, { closed = true }) '
                           'd.text(5, 5, "μῆνις", { side = "center", bold = true }) end)')
        self.assertEqual([s["k"] for s in its["shapes"]], ["line", "oval", "box", "area", "text"])
        self.assertEqual((its["shapes"][0]["p"], its["shapes"][2]["p"]), ([0, 0, 200, 50], [1, 2, 4, 6]))

    def test_settings(self):
        head = ('node { settings = { n = setting.number("How many", 3, 1, 9), way = setting.choice("Way", {"up", "down"}), '
                'on = setting.yesno("On"), w = setting.text("Word", "ira") } }\n')
        show = 'function show() return settings.n .. settings.way .. tostring(settings.on) .. settings.w end'
        self.assertEqual([(s["key"], s["kind"]) for s in self.go(head + show)["settings"]],
                         [("n", "number"), ("way", "choice"), ("on", "yesno"), ("w", "text")], "in the order they're in")
        for given, says in (({}, "3upfalseira"), ({"n": 5, "way": "down", "on": True, "w": "x"}, "5downtruex"),
                            ({"n": 99, "way": "sideways", "on": "yes", "w": 4}, "9upfalseira")):
            with self.subTest(given):
                self.assertEqual(self.go(head + show, settings=given)["blocks"][0]["runs"][0]["t"], says)

    def test_buttons_and_state(self):
        its = 'function show() return { "n " .. (state.n or 0), button("More", "m"), button("Stop") } end\n' \
              'function click(b) state.n = (state.n or 0) + (b == "m" and 1 or 10) end'
        got = self.go(its, state={"n": 4}, click="m")
        self.assertEqual((got["state"], [b["k"] for b in got["blocks"]]), ({"n": 5}, ["para", "buttons"]))
        self.assertEqual([r["do"] for r in got["blocks"][1]["runs"]], ["m", "Stop"])
        self.assertEqual(self.go(its, click="Stop")["state"], {"n": 10})
        self.assertIn("click()", self.wrong("function show() return 1 end", click="x")[0])

    def test_what_it_needs(self):
        its = self.go('node { wants = "a passage" }\nfunction show(input) return input.words[1].form end', items=[])
        self.assertEqual((its["needs"], its["wants"], its["blocks"]), (True, "a passage", []))
        self.assertEqual(self.go("function show(input) return #input.words end", items=[])["blocks"][0]["runs"][0]["t"], "0")

    def test_the_app(self):
        self.assertEqual(self.text('app.meaning(input.words[1]) .. app.texts()[1].title .. tostring(app.entry("x"))'), "wrathIliadnil")
        self.assertEqual(self.asked[0], ("meaning", ["μῆνις"]), "a word is asked for by its headword")
        self.assertEqual(self.wrong('function show()\n  return app.passage("Il. 99.1")\nend'), ("There's no such place.", 2))
        self.assertEqual(self.text('tostring(pcall(app.passage, "x"))'), "false")

    def test_what_it_prints_and_gives(self):
        its = self.go('function show(input) print("a", 1, input.words[1], bold("b")) give(input.words) give { "ira" } title("T") end')
        self.assertEqual(self.said, ["a\t1\tμῆνιν\tb"])
        self.assertEqual((its["given"], its["title"]), (["μῆνις", "ἀείδω", "θεά", "ira"], "T"))
        self.assertIn("nothing", its["blocks"][0]["runs"][0]["t"])

    # ------------------------------------------------------------ what's wrong
    def test_mistakes(self):
        for source, said, line in (
                ("function show(\n  return 1\nend", "expected", 2),
                ("function show(input)\n  local x\n  return x.y\nend", "local 'x'", 3),
                ("function show(input)\n  local a = 1\n  return color('x', 'pink')\nend", "pink", 3),
                ("function show(input)\n\n  return chart { a = 'x' }\nend", "numbers", 3),
                ("function show()\n  return text.first(nil)\nend", "text.first needs some text", 2),
                ("function show()\n  error('mine')\nend", "mine", 2),
                ("function show()\n  return tally(5)\nend", "needs a list, and got a number", 2),
                ("local s = '\u03bc\u1fc6\u03bd\u03b9\u03bd\nfunction show() end", "unfinished string", 1),
                ("x = 1", "There's no show()", None),
                ("function show()\n  return headng('x')\nend", "Did you mean heading?", 2),
                ("function show()\n  return text.frist('x')\nend", "Did you mean text.first?", 2),
                ("function show()\n  return zzz('x')\nend", "(global 'zzz')", 2)):
            with self.subTest(source):
                message, at = self.wrong(source)
                self.assertIn(said, message)
                self.assertEqual(at, line)

    def test_no_end(self):
        for body in ("while true do end", "while true do pcall(function() while true do end end) end",
                     "local f = coroutine.wrap(function() while true do end end) f()", "repeat pcall(error) until false"):
            with self.subTest(body):
                began = time.monotonic()
                self.assertIn("takes too long", self.wrong(f"function show() {body} end")[0])
                self.assertLess(time.monotonic() - began, 3)

    def test_too_much(self):
        self.assertIn("memory", self.wrong("function show() local t = {} for i = 1, 1e9 do t[i] = ('x'):rep(1000) .. i end end")[0])
        self.assertIn("overflow", self.wrong("function show() local function f() return 1 + f() end return f() end")[0])
        self.assertIn("too much", self.wrong("function show() local t = {} for i = 1, 90000 do t[i] = 'x' end return list(t) end")[0])
        self.assertIn("too much", self.wrong("function show() local t = {} t[1] = t state.t = t return 'x' end")[0])

    def test_half_a_letter(self):
        self.assertEqual(self.text("('μ'):sub(1, 1) .. 'x'"), "\ufffdx")

    # ------------------------------------------------------------ what it can't
    def test_nothing_else_is_there(self):
        self.assertEqual(self.text("table.concat({" + ",".join(f"tostring({n})" for n in (
            "python", "io", "require", "package", "debug", "load", "loadfile", "dofile", "loadstring", "collectgarbage", "host", "api",
            "os.execute", "os.remove", "os.rename", "os.getenv", "os.exit", "os.tmpname", "string.dump")) + "})"), "nil" * 19)
        got = self.go("function show() local t = {} for k in pairs(_G) do t[#t + 1] = k end return table.concat(t, ' ') end")
        its = set(got["blocks"][0]["runs"][0]["t"].split())
        self.assertLessEqual(its, set("""_G _VERSION app assert bold button chart click color coroutine draw error getmetatable give grid heading
            ipairs italic keep link list map mark math muted next node os pairs para passage pcall print quote ranked rawequal rawget
            rawlen rawset rule select setmetatable setting settings show sorted state strike string table tally text title tonumber
            tostring type unpack utf8 word xpcall""".split()))

    def test_no_way_out(self):
        """Nothing it's given is one of Python's things, or leads to one."""
        walk = """
        local seen, out = {}, {}
        local function go(x, deep)
          if type(x) == "userdata" or type(x) == "thread" then out[#out + 1] = tostring(x) end
          if type(x) ~= "table" or seen[x] or deep > 9 then return end
          seen[x] = true
          for k, v in pairs(x) do go(k, deep + 1) go(v, deep + 1) end
          go(getmetatable(x), deep + 1)
        end
        go(_G, 0) go(input, 0)
        local ok, err = pcall(app.passage, "x") go(err, 0)
        return #out .. table.concat(out)"""
        self.assertEqual(self.go(f"function show(input) {walk} end")["blocks"][0]["runs"][0]["t"], "0")
        self.assertIn("__gc", self.wrong("function show() setmetatable({}, { __gc = function() end }) end")[0])
        self.assertEqual(self.text("tostring(getmetatable('x'))"), "nil")

    def test_each_run_is_the_first(self):
        self.go("n = 5\nstring.format = nil\nmath.floor = nil\nfunction show() return n end")
        self.assertEqual(self.text("tostring(n) .. string.format('%d', 7) .. math.floor(2.5)"), "nil72")


@needs_lua
class ProcessTest(unittest.TestCase):
    def setUp(self):
        self.lua = Lua(lambda: tool_command("run_scripts.py", ["--lua", FOLDER]))
        self.addCleanup(self.lua.close)

    def run_it(self, source: str, answer=None, **more):
        return wait(self.lua.running({"source": source, "items": [], "settings": {}, "state": {}, **more}, answer))

    def test_one_after_another(self):
        got = self.run_it("function show() print('μῆνις') return ('μῆνιν'):upper():lower() end")
        self.assertEqual((got.said, got.shows["blocks"][0]["runs"][0]["t"], got.wrong), (["μῆνις"], "μῆνιν", ""),
                         "Lua's own functions leave Greek alone")
        proc = self.lua.proc
        self.assertEqual((self.run_it("x = = 1").line, self.lua.proc), (1, proc), "the same process has the next one")

    def test_asking(self):
        slow = iter([WAITING, WAITING, "wrath"])
        got = self.run_it("function show() return app.meaning('ira') .. #app.search('x') end",
                          lambda what, args: next(slow) if what == "meaning" else [1, 2, 3])
        self.assertEqual(got.shows["blocks"][0]["runs"][0]["t"], "wrath3")
        self.assertIn("can't be asked", self.run_it("function show() return app.today() end").wrong)
        with mock.patch.object(host, "MOST_ASKED", 5):
            self.assertIn("that much", self.run_it("function show() while true do app.today() end end", lambda w, a: "x").wrong)

    def test_one_that_lua_cant_stop(self):
        """A search for a pattern like this takes Lua minutes, and nothing in it can end that: its process is ended."""
        self.run_it("function show() return 1 end")
        proc, began = self.lua.proc, time.monotonic()
        with mock.patch.object(host, "TO_RUN", .5):
            got = self.run_it("function show() return string.find(('a'):rep(40), ('a?'):rep(40) .. ('a'):rep(40)) end")
        self.assertIn("too long", got.wrong)
        self.assertLess(time.monotonic() - began, 5)
        self.assertIsNotNone(proc.poll())
        self.assertEqual(self.run_it("function show() return 'on' end").shows["blocks"][0]["runs"][0]["t"], "on")

    def test_the_process_says_so_itself(self):
        """Before the app has to end it, and what it was."""
        with mock.patch.object(host, "TO_RUN", 30):
            got = self.run_it("function show() return string.find(('a'):rep(40), ('a?'):rep(40) .. ('a'):rep(40)) end")
            self.assertIn("A pattern", got.wrong)
            began = time.monotonic()                        # (the app's time isn't the script's)
            got = self.run_it("function show() return app.meaning('ira') end",
                              lambda what, args: WAITING if time.monotonic() < began + 5 else "wrath")
            self.assertEqual(got.wrong, "")

    def test_the_process_ends(self):
        self.run_it("function show() return 1 end")
        self.lua.proc.kill()
        self.lua.proc.wait()
        self.assertEqual(self.run_it("function show() return 2 end").shows["blocks"][0]["runs"][0]["t"], "2")

    def test_nobody_waits_for_it(self):
        """What was being run when a graph was closed doesn't hold up the next."""
        its = self.lua.running({"source": "function show() while true do app.today() end end", "items": []}, lambda w, a: "x")
        for _ in range(300):
            next(its)
            time.sleep(.002)
        its.close()
        self.assertEqual(self.run_it("function show() return 'next' end").shows["blocks"][0]["runs"][0]["t"], "next")

    def test_two_at_once(self):
        its = [self.lua.running({"source": f"function show() return {n} end", "items": []}) for n in range(3)]
        done, until = {}, time.monotonic() + 20
        while len(done) < 3 and time.monotonic() < until:
            for n, x in enumerate(its):
                if n not in done:
                    try:
                        next(x)
                    except StopIteration as e:
                        done[n] = e.value.shows["blocks"][0]["runs"][0]["t"]
        self.assertEqual(done, {0: "0", 1: "1", 2: "2"})


class NoLuaTest(unittest.TestCase):
    def test_it_says_so(self):
        """Python with none of its own packages, as if Lupa weren't there."""
        its = Lua(lambda: [sys.executable, "-S", "-E", "-u", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                                                    "Scriptorium.pyw"), "--tool", "run_scripts.py"])
        self.addCleanup(its.close)
        with self.assertRaises(NotRunning) as e:
            wait(its.running({"source": "", "items": []}))
        self.assertTrue(e.exception.missing and its.missing)

    def test_it_cant_be_started(self):
        with self.assertRaises(NotRunning):
            wait(Lua(lambda: ["there-is-no-such-program"]).running({"source": "", "items": []}))


if __name__ == "__main__":
    unittest.main()
