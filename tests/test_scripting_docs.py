"""The documentation of the scripts (resources/scripting): that every example in it runs and gives what it says, that every
function is in it, and nothing that isn't there. And the editor's knowledge of Lua (scripting/lexer.py).

Run with:  python -m unittest tests.test_scripting_docs -v
"""
import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook.markdown import parse
from scriptorium.scripting import lexer, reference
from scriptorium.scripting.sandbox import Sandbox
from tests.lua import FOLDER, needs_lua

with open(os.path.join(reference.FOLDER, "sample.json"), encoding="utf-8") as f_:
    SAMPLE = json.load(f_)
CODE = re.compile(r"```lua\n(.*?)```", re.DOTALL)
SAYS = re.compile(r"^(.+?)\s+--> (.+)$")
ANSWERS = {                                             # what the app would say
    "passage": lambda ref: json.loads(json.dumps(SAMPLE["Aen. 1.1-7"]["passages"][0])), "meaning": lambda word: f"what {word} means",
    "entry": lambda word, which=None: {"word": word, "dictionary": "Lewis", "text": "…", "meaning": "…"},
    "forms": lambda word: {"word": word, "kind": "2nd declension", "all": [word], "tables": [
        {"title": "Its cases", "rows": [["Its cases", "Singular"], ["Nominative", word]]}]},
    "parse": lambda form: [{"form": form, "lemma": form, "pos": "noun", "meaning": "…"}],
    "level": lambda word: {"level": 0, "known": False}, "texts": lambda: [], "today": lambda: "2026-12-24",
    "translation": lambda ref: "Sing, goddess", "search": lambda words, most=None: [
        {"title": "Vergil, Aeneid", "cite": "1.1", "text": "Arma virumque cano", "language": "la"}],
    "scan": lambda ref: [{"cite": "1.1", "text": "…", "scans": True, "metre": "Dactylic hexameter", "syllables": [
        {"text": "Ar", "long": True, "short": False, "foot": False, "caesura": False},
        {"text": "ma", "long": False, "short": True, "foot": True, "caesura": False}]}]}


def sample(*names) -> list[dict]:
    """What's connected in the examples: the beginning of the Iliad, and for two passages the Aeneid's."""
    return json.loads(json.dumps([SAMPLE[n] for n in names or ("Il. 1.1-7",)]))


@needs_lua
class ExamplesTest(unittest.TestCase):
    def setUp(self):
        self.said, self.asked = [], set()
        self.sandbox = Sandbox(self.answer, self.said.append, FOLDER)

    def answer(self, what, args):
        self.asked.add(what)
        return ANSWERS[what](*args)

    def go(self, source: str, items=None, **more) -> dict:
        its = self.sandbox.run(source, sample() if items is None else items, more.get("settings", {}), more.get("state", {}),
                               more.get("click"))
        self.assertNotIn("message", its, source)
        return its

    def test_every_example_in_the_text(self):
        """A whole script runs. A line that ends in --> says what it gives, and --: what's printed."""
        whole = lines = 0
        for page in reference.pages():
            for code in CODE.findall(page.text):
                with self.subTest(page.name, code=code[:60]):
                    if "function show" in code:
                        whole += 1
                        its = self.go(code)
                        self.assertTrue(its["blocks"])
                        for s in its["settings"]:
                            for c in s.get("choices", ()):
                                self.go(code, settings={s["key"]: c})
                        if "function click" in code:
                            for b in its["blocks"]:
                                for r in b.get("runs", ()):
                                    if "do" in r:
                                        self.go(code, click=r["do"])
                        continue
                    self.said.clear()
                    says = [x.strip() for x in re.findall(r"--: (.*)$", code, re.MULTILINE)]
                    out, expected = [], []
                    for line in code.split("\n"):
                        m = SAYS.match(line)
                        out.append(f"RESULTS[#RESULTS + 1] = tostring({m[1]})" if m else line)
                        expected += [m[2].strip()] if m else []
                    body = "\n".join(out)
                    its = self.go(f"function show(input)\nlocal RESULTS = {{}}\n{body}\nreturn table.concat(RESULTS, '\\1')\nend")
                    lines += len(expected) + len(says)
                    if expected:
                        self.assertEqual(its["blocks"][0]["runs"][0]["t"].split("\1"), expected)
                    if says:
                        self.assertEqual(self.said[:len(says)], says)
        self.assertGreater((whole, lines), (20, 30))

    def test_the_whole_scripts(self):
        its = reference.examples()
        self.assertGreaterEqual(len(its), 9)
        for name, about, text in its:
            with self.subTest(name):
                self.assertTrue(about and not about.endswith("."), about)
                items = sample("Il. 1.1-7", "Aen. 1.1-7") if "two passages" in text else None
                got = self.go(text, items)
                self.assertTrue(got["blocks"] and not got.get("needs"))
                self.go(text, [])                       # (with nothing connected it asks for something, and doesn't fail)
                for s in got["settings"]:
                    for v in s.get("choices") or {"yesno": [True, False], "number": [1, 5]}.get(s["kind"], ["x"]):
                        self.go(text, items, settings={s["key"]: v})
                self.assertEqual(max(map(len, text.split("\n"))) <= 104, True, "it fits in the editor")
                self.assertEqual(lexer.ends_needed(text), 0)

    def test_every_function_is_in_it(self):
        """What a script finds is what the pages say, no more and no less."""
        its = self.go("""function show()
  local out = {}
  for _, k in ipairs { "text", "app", "setting" } do for name in pairs(_G[k]) do out[#out + 1] = k .. "." .. name end end
  for name, x in pairs(_G) do if type(x) == "function" then out[#out + 1] = name end end
  draw(1, 1, function(d) for name, x in pairs(d) do if type(x) == "function" then out[#out + 1] = "d." .. name end end end)
  return table.concat(out, " ")
end""")
        there = set(its["blocks"][0]["runs"][0]["t"].split())
        lua = set("""assert error getmetatable ipairs next pairs pcall rawequal rawget rawlen rawset select setmetatable tonumber
            tostring type unpack xpcall show""".split())
        self.assertEqual(there - lua, set(reference.functions()))

    def test_what_a_word_has(self):
        """The parts of a word and a passage that the page on them names are those there are."""
        page = next(p.text for p in reference.pages() if p.name == "What a script gets")
        named = set(re.findall(r"\bw\.(\w+)`", page))
        have = {k for its in SAMPLE.values() for w in its["passages"][0]["words"] for k in w} | {"degree"}
        self.assertEqual(named - {"line"}, have - {"line"})
        self.assertEqual(set(re.findall(r"\bp\.(\w+)`", page)), {"title", "source", "cite", "language", "verse", "text", "words", "lines"})


class PagesTest(unittest.TestCase):
    def test_the_pages(self):
        its = reference.pages()
        self.assertEqual([p.number for p in its], list(range(1, len(its) + 1)))
        names = {p.name for p in its}
        for p in its:
            with self.subTest(p.name):
                self.assertTrue(parse(p.text))
                self.assertNotIn("{{", p.text)
                self.assertEqual(p.text.count("```") % 2, 0)
                for other in re.findall(r"(?:Read|see|under) \*\*([^*]+)\*\*", p.text):
                    self.assertTrue(other in names or other in ("New script", "My nodes"), other)

    def test_the_functions(self):
        its = reference.functions()
        self.assertGreater(len(its), 50)
        for f in its.values():
            self.assertTrue(10 < len(f.about) < 400, (f.name, f.about))
            self.assertNotIn("`", f.about)
        self.assertEqual(its["text.first"].said, "text.first(text, n)")
        self.assertEqual(its["text.first"].about, its["text.last"].about, "they're told of together")
        self.assertIn("text.first(text, n)", reference.pages()[-1].text)
        self.assertIn("function show(input)", reference.as_text())


class LexerTest(unittest.TestCase):
    def kinds(self, text: str) -> list[tuple[str, str]]:
        return [(text[a:b], kind) for a, b, kind in lexer.tokens(text)]

    def test_tokens(self):
        self.assertEqual(self.kinds('local x = "a -- b" -- said\nreturn nil, 0x1F, 2.5e3, text.first(x)'),
                         [("local", "keyword"), ("x", "name"), ('"a -- b"', "string"), ("-- said", "comment"), ("return", "keyword"),
                          ("nil", "value"), ("0x1F", "number"), ("2.5e3", "number"), ("text.first", "name"), ("x", "name")])
        self.assertEqual(self.kinds("--[[ long\none ]] x [==[ a ]] ]==] 'it\\'s' \"open"),
                         [("--[[ long\none ]]", "comment"), ("x", "name"), ("[==[ a ]] ]==]", "string"), ("'it\\'s'", "string"),
                          ('"open', "string")])
        self.assertEqual(self.kinds("--[[ never closed\nx"), [("--[[ never closed\nx", "comment")])
        for _, _, text in reference.examples():
            its = lexer.tokens(text)
            self.assertEqual(its, sorted(its))
            self.assertTrue(all(a < b for a, b, _ in its))

    def test_indents(self):
        for line, far in (("function show(input)", 2), ("  if x then", 4), ("  return x", 2), ("  end", 2), ("x = {", 2),
                          ("draw(1, 2, function(d)", 2), ("if x then y() end", 0), ("  else", 4), ("x = 'then'", 0), ("for a in b do -- all", 2),
                          ("-- if this then", 0), ("local function f(a, b)", 2), ("f(function() return 1 end)", 0)):
            self.assertEqual(len(lexer.next_indent(line)), far, line)
        self.assertEqual([lexer.closes(x) for x in ("  end", "ending = 1", "}", "  else", "x end", "elseif y then")],
                         [True, False, True, True, False, True])

    def test_ends_and_comments(self):
        for text, n in (("function f() if x then", 2), ("for a in b do end", 0), ("if a then b() elseif c then d() else e() end", 0),
                        ("repeat x() until y", 0), ('x = "function"', 0), ("while a do if b then end", 1)):
            self.assertEqual(lexer.ends_needed(text), n, text)
        lines = ["  a", "", "    b"]
        self.assertEqual(lexer.commented(lines), ["  -- a", "", "  --   b"])
        self.assertEqual(lexer.commented(lexer.commented(lines)), lines)


if __name__ == "__main__":
    unittest.main()
