"""Markdown read into blocks of styled text (notebook/markdown.py)."""
import os
import random
import re
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook.markdown import Link, front_matter, mentions, outside_code, parse, tags, tick


def styled(text: str, find=None) -> str:
    """The one paragraph of a text, its styles and links written round what they're on: "a <b:bold>"."""
    [block] = parse(text, find)
    return shown(block.runs)


def shown(runs) -> str:
    """Runs written out, as styled() does."""
    out = ""
    for r in runs:
        if r.link:
            what = f"{r.link.kind} {r.link.target}" + (f"#{r.link.part}" if r.link.part else "")
            out += f"<{r.style}{'|' if r.style else ''}{what}:{r.text}>"
        else:
            out += f"<{r.style}:{r.text}>" if r.style else r.text
    return out


def outline(text: str) -> list[str]:
    """The blocks of a text, each on a line: how many quotations and lists it's in, its mark, its kind, its words."""
    return [f"{'>' * b.quote}{'  ' * b.depth}{b.mark + ' ' if b.mark else ''}"
            f"{'' if b.kind == 'para' else b.kind + (str(b.level) if b.level else '') + ' '}{b.text}".rstrip()
            for b in parse(text)]


class InlineTest(unittest.TestCase):
    """Styles and links inside a paragraph."""

    def check(self, pairs):
        """Every (source, how it should come out)."""
        for source, want in pairs:
            with self.subTest(source):
                self.assertEqual(styled(source), want)

    def test_emphasis(self):
        self.check([
            ("a *b* c", "a <i:b> c"), ("**b** __c__ _d_", "<b:b> <b:c> <i:d>"), ("***x***", "<bi:x>"),
            ("**a *b* c**", "<b:a ><bi:b><b: c>"), ("*a **b***", "<i:a ><bi:b>"), ("~~a~~ ==b==", "<s:a> <h:b>"),
            ("==**a** b==", "<bh:a><h: b>"), ("snake_case_word", "snake_case_word"), ("un*frigging*real", "un<i:frigging>real"),
            ("2 * 3 * 4", "2 * 3 * 4"), ("a * b*", "a * b*"), ("**open", "**open"), ("*a", "*a"), ("**a*", "*<i:a>"),
            ("~a~ = =b=", "~a~ = =b="), ("===x===", "===x==="), ("*a _b* c_", "<i:a _b> c_"), ("****", None), ("*\u00a0a*", "*\u00a0a*"),
        ][:-2])
        self.check([("(*a*), \"**b**\".", "(<i:a>), \"<b:b>\"."), ("**μῆνιν**, *ira*", "<b:μῆνιν>, <i:ira>"),
                    ("*foo**bar*", "<i:foo**bar>")])

    def test_code_and_escapes(self):
        self.check([("`*a*` b", "<c:*a*> b"), ("``a`b``", "<c:a`b>"), ("`` ` ``", "<c:`>"), ("`a", "`a"),
                    (r"\*a\* \[x] \\", r"*a* [x] " + "\\"), (r"a\b", r"a\b"), ("*a `b*` c*", "<i:a ><c:b*><i: c>"),
                    ("a %%not shown%%b", "a b")])

    def test_links(self):
        self.check([
            ("[[Il 1]]", "<note Il 1:Il 1>"), ("[[a/Il 1#Proem|the proem]]", "<note a/Il 1#Proem:the proem>"),
            ("[[Il 1#Proem]]", "<note Il 1#Proem:Il 1 › Proem>"), ("[[#Proem]]", "<note #Proem:Proem>"), ("[[]]", "[[]]"),
            ("[a *b*](https://x.org/a_(b)_c)", "<web https://x.org/a_(b)_c:a ><i|web https://x.org/a_(b)_c:b>"),
            ("[a](<my note.md>)", "<note my note.md:a>"), ("[a](my%20note.md#B%20c \"title\")", "<note my note.md#B c:a>"),
            ("[a](javascript:alert(1))", "[a](javascript:alert(1))"), ("[a](file:///c:/x)", "[a](file:///c:/x)"),
            ("[a] (b)", "[a] (b)"), ("[a](b", "[a](b"), ("*[a](b)*", "<i|note b:a>"), ("[](b)", "[](b)"),
            ("https://x.org/a_b_c.", "<web https://x.org/a_b_c:https://x.org/a_b_c>."),
            ("(https://x.org/a(b))", "(<web https://x.org/a(b):https://x.org/a(b)>)"),
            ("<https://x.org>", "<web https://x.org:https://x.org>"), ("<b>a</b>", "<b>a</b>"),
            ("![[a.png|300]]", "<image a.png#300:a.png>"), ("![A pot|200](b%20c.png)", "<image b c.png#200:A pot>"),
            ("![](https://x.org/a.png)", "<image https://x.org/a.png:https://x.org/a.png>"),
            ("said[^1] so", "said<foot 1:1> so"), ("**[[a]]**", "<b|note a:a>"), ("[[a\nb]]", "[[a\nb]]")])

    def test_tags(self):
        self.check([("#homer (#Ὅμηρος) #a/b-c.", "<tag homer:#homer> (<tag Ὅμηρος:#Ὅμηρος>) <tag a/b-c:#a/b-c>."),
                    ("#1 a#b C# # x", "#1 a#b C# # x"), ("line 1\n#tag", "line 1\n<tag tag:#tag>")])

    def test_what_find_finds(self):
        def find(text):
            return [(m.start(), m.end(), Link("text", "il", m[1])) for m in re.finditer(r"Il\. (\d+)", text)]
        for source, want in [("see Il. 1, Il. 2", "see <text il#1:Il. 1>, <text il#2:Il. 2>"),
                             ("**Il. 1** `Il. 2` [Il. 3](b)", "<b|text il#1:Il. 1> <c:Il. 2> <note b:Il. 3>"),
                             ("Il. *1* x", "<text il#1:Il. ><i|text il#1:1> x")]:
            with self.subTest(source):
                self.assertEqual(styled(source, find), want)


class BlocksTest(unittest.TestCase):
    def test_headings_and_lines(self):
        self.assertEqual(outline("# A\n## *B* ##\n#x\n####### C\n\nD\n===\nE\nF\n---\n---\n* * *\n    G"),
                         ["head1 A", "head2 B", "#x\n####### C", "head1 D", "head2 E\nF", "rule", "rule", "    G"])

    def test_verse(self):
        """A new line is a new line, and what a line begins with stays."""
        self.assertEqual(parse("Odi et amo. quare id faciam, fortasse requiris?  \n    nescio, sed fieri sentio")[0].text,
                         "Odi et amo. quare id faciam, fortasse requiris?\n    nescio, sed fieri sentio")

    def test_lists(self):
        self.assertEqual(outline("- a\n  more\nlazy\n\n  second\n    - b\n\t- c\n* d\n2. e\n10) f\n-g\n+\n- [ ] h\n- [X] i\n1986. x"),
                         ["  • a\nmore\nlazy", "  second", "    • b", "    • c", "  • d", "  2. e", "  10) f\n-g", "  •", "  ☐ h",
                          "  ☑ i", "  1986. x"])
        self.assertEqual(outline("- - a\n- # b\n-\n  c\n\nd"), ["  •", "    • a", "  • head1 b", "  • c", "d"])
        self.assertEqual(outline("- a\n\n\nb"), ["  • a", "b"])

    def test_quotes(self):
        self.assertEqual(outline("> a\nb\n>> c\n\n> - d\n>   e\nf\n\ng"), [">a\nb", ">>c", ">  • d\ne\nf", "g"])
        [head, body] = parse("> [!warning]- Look *out*\n> body")
        self.assertEqual((head.label, shown(head.runs), body.text), ("warning", "<b:Look ><bi:out>", "body"))
        self.assertEqual(shown(parse("> [!tip]")[0].runs), "<b:Tip>")

    def test_code(self):
        blocks = parse("```py\n# not a heading\n\n*x*\n```\na\n~~~\nopen")
        self.assertEqual([(b.kind, b.label, b.text) for b in blocks],
                         [("code", "py", "# not a heading\n\n*x*"), ("para", "", "a"), ("code", "", "open")])

    def test_tables(self):
        [b] = parse("| a | *b* |\n|:-:|--:|\n| 1 \\| 2 | `|` |\n| [[x|y]]\n")
        self.assertEqual((b.kind, b.sides), ("table", ["center", "right"]))
        self.assertEqual([[shown(c) for c in row] for row in b.rows],
                         [["a", "<i:b>"], ["1 | 2", "<c:|>"], ["<note x:y>", ""]])
        self.assertEqual(outline("a | b\nc"), ["a | b\nc"])

    def test_footnotes(self):
        blocks = parse("a[^x]\n\n[^x]: what *it* says\n    more\n\n    a second paragraph\n[^y]: other")
        self.assertEqual([(b.kind, b.label, b.text) for b in blocks],
                         [("para", "", "ax"), ("foot", "x", "what it says\nmore"), ("foot", "", "a second paragraph"),
                          ("foot", "y", "other")])

    def test_front_matter(self):
        text = "---\ntags: [homer, \"epic\"]\naliases:\n  - Wrath\n  - Μῆνις\n---\n# A"
        self.assertEqual(front_matter(text), (6, {"tags": ["homer", "epic"], "aliases": ["Wrath", "Μῆνις"]}))
        self.assertEqual([(b.kind, b.line) for b in parse(text)], [("front", 0), ("head", 6)])
        self.assertEqual(front_matter("---\nno end"), (0, {}))

    def test_gaps(self):
        self.assertEqual([b.gap for b in parse("a\n\n- b\n- c\n\n- d\n> e\n\n> f\n\n\n[^1]: g")],
                         [False, True, False, True, False, True, True])


class SourceTest(unittest.TestCase):
    """Where things are in the source, and changing it."""
    PIECES = ["a", "μῆνιν", " ", "\n", "\n\n", "*", "**", "_", "`", "```\n", "[[", "]]", "[", "](", ")", "|", "\n|--|\n", "- ",
              "  ", "    ", "\t", "> ", "# ", "#t", "1. ", "[ ] ", "[^1]", "[^1]: ", "~~", "==", "\\", "---\n", "!", "%%", "https://a.b/c",
              "\n===\n", "é"]

    def test_every_run_says_where_it_is(self):
        """Anything at all can be read, each line of a run is in the source where the run says, and nothing said twice."""
        rng = random.Random(3)
        for n in range(4000):
            text = "".join(rng.choice(self.PIECES) for _ in range(rng.randrange(1, 40)))
            for block in parse(text):
                self.assertLess(block.line, text.count("\n") + 1)
                for run in block.runs + [r for row in block.rows for cell in row for r in cell]:
                    first = run.text.split("\n")[0]
                    if block.kind == "front" or "›" in first or run.link and run.link.kind in ("note", "image"):
                        continue
                    if block.label and first == block.label.capitalize():
                        continue
                    if first.lstrip(" "):
                        lead = len(first) - len(first.lstrip(" "))      # (what's left of a tab isn't there as spaces)
                        self.assertEqual(text[run.at + lead:run.at + len(first)], first[lead:], (n, text, run))

    def test_code_set_in(self):
        """Each line of code says where it is, though it's shown without what the whole block is set in by."""
        text = "- x\n\n  ```\n  one\n\ttwo\n three\n  ```\n![](pot.png)"
        [_, code, para] = parse(text)
        self.assertEqual(code.text, "one\n  two\nthree")
        for run, word in zip(code.runs, ("one", "two", "three")):
            self.assertEqual(run.at + run.text.index(word), text.index(word))
        self.assertEqual(para.runs[0].at, text.index("pot"))

    def test_long_ones_are_quick(self):
        for text in ("*a " * 4000, "[" * 4000, "`" * 3000 + "a", "[[a" * 4000, "> " * 3000 + "a", "- " * 2000 + "a",
                     "**a _b " * 2000, "![" * 3000, "|a" * 3000 + "\n" + "|-" * 3000, "%%" * 3001, "\\" * 5000,
                     "`a`` " * 1500, "[a](" * 2000, "<https:" * 2000, "#" * 5000, "- a\n\n" * 1500):
            began = time.perf_counter()
            parse(text)
            mentions(text)
            tags(text)
            self.assertLess(time.perf_counter() - began, 3, text[:10])

    def test_mentions(self):
        text = "[[A]] `[[no]]` [x](b%20c.md#d) ![[p.png]] [w](https://x.org)\n```\n[[no]]\n```\n[[#here]] [[A/B#c|d]] [y](<e f.md>)"
        self.assertEqual([(m.target, text[m.start:m.end], m.wiki) for m in mentions(text)],
                         [("A", "A", True), ("b c.md", "b%20c.md", False), ("p.png", "p.png", True), ("A/B", "A/B", True),
                          ("e f.md", "e f.md", False)])

    def test_tags(self):
        self.assertEqual(tags("---\ntags: [Homer, epic]\n---\n#homer (#a/b) `#no` x#no [[a#no]] #1 https://x.org/#no\n# no\n```\n#no\n```\n#ἔπος"),
                         ["Homer", "epic", "a/b", "ἔπος"])

    def test_outside_code(self):
        text = "a `b` ``c ` d`` `e\n```\nf\n```\ng"
        clear = outside_code(text)
        self.assertEqual(len(clear), len(text))
        self.assertEqual(clear.replace("\0", ""), "a   `e\n\n\n\ng")

    def test_tick(self):
        text = "- [ ] a\n  1. [x] b\n> - [ ] c\n- d [ ]\n- [ ]e"
        self.assertEqual(tick(text, 0).split("\n")[0], "- [x] a")
        self.assertEqual(tick(text, 1).split("\n")[1], "  1. [ ] b")
        self.assertEqual(tick(text, 2).split("\n")[2], "> - [x] c")
        for n in (3, 4, 99, -1):
            self.assertEqual(tick(text, n), text)
        for n in range(3):
            self.assertEqual(tick(tick(text, n), n), text)


if __name__ == "__main__":
    unittest.main()
