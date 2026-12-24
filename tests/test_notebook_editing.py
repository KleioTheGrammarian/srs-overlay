"""What the note editor does to Markdown (notebook/editing.py) and telling Latin and Greek (notebook/words.py)."""
import os
import sys
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook.editing import begun, heading, next_line, set_in, wrapped
from scriptorium.notebook.words import GREEK_PART, headwords, is_latin
from scriptorium.ui.note_editor import colours


class EditingTest(unittest.TestCase):
    def test_next_line(self):
        for line, want in (("- a", "- "), ("  * a", "  * "), ("9. a", "10. "), ("1) a", "2) "), ("- [x] a", "- [ ] "), ("- ", None),
                           ("- [ ] ", None), ("> a", "> "), ("> - a", "> - "), (">", None), ("a", ""), ("", ""), ("-a", "")):
            with self.subTest(line):
                self.assertEqual(next_line(line), want)

    def test_wrapped(self):
        def do(text, mark):
            """|the words chosen| wrapped, and shown the same way"""
            a, b = text.index("|"), text.rindex("|") - 1
            plain = text.replace("|", "")
            x, y, new, u, v = wrapped(plain, a, b, mark)
            out = plain[:x] + new + plain[y:]
            return out[:u] + "|" + out[u:v] + "|" + out[v:]
        for text, mark, want in (("a |b| c", "**", "a **|b|** c"), ("a **|b|** c", "**", "a |b| c"), ("a |**b**| c", "**", "a |b| c"),
                                 ("|a b |c", "*", "*|a b|* c"), ("**|b|**", "*", "***|b|***"), ("***|b|***", "*", "**|b|**"),
                                 ("***|b|***", "**", "*|b|*"), ("a || c", "**", "a **||** c"), ("==|b|==", "==", "|b|")):
            with self.subTest(text, mark=mark):
                self.assertEqual(do(text, mark), want)

    def test_begun(self):
        self.assertEqual(begun(["a", "", "  b"], "list"), ["- a", "", "  - b"])
        self.assertEqual(begun(["- a", "", "  - b"], "list"), ["a", "", "  b"])
        self.assertEqual(begun(["- a", "1. b", "c"], "numbers"), ["1. a", "2. b", "3. c"])
        self.assertEqual(begun(["- a", "- [x] b"], "tasks"), ["- [ ] a", "- [ ] b"])
        self.assertEqual(begun(["a", "> b"], "quote"), ["> a", "> b"])
        self.assertEqual((begun(["> a"], "quote"), begun([""], "tasks"), begun(["- "], "list")), (["a"], ["- [ ] "], [""]))

    def test_heading_and_setting_in(self):
        self.assertEqual([heading(x) for x in ("a", "# a", "## a", "### a", "###### a")], ["# a", "## a", "### a", "a", "a"])
        self.assertEqual([set_in(x, True) for x in ("     a", "  a", "\ta", "a")], [" a", "a", "a", "a"])
        self.assertEqual(set_in("a"), "    a")

    def test_colours(self):
        def said(line, in_code=False):
            return [(line[a:b], level, style, kind) for a, b, level, style, kind in colours(line, in_code)]
        self.assertEqual(said("## A *b* [[c|d]] #e"),
                         [("## ", 2, "", "mark"), ("A ", 2, "", ""), ("*", 2, "", "mark"), ("b", 2, "i", ""), ("* [[c|", 2, "", "mark")][:4]
                         + [("*", 2, "", "mark"), (" ", 2, "", ""), ("[[c|", 2, "", "mark"), ("d", 2, "", "link"), ("]]", 2, "", "mark"),
                            (" ", 2, "", ""), ("#e", 2, "", "tag")])
        self.assertEqual(said("- [ ] a"), [("- [ ] ", 0, "", "mark"), ("a", 0, "", "")])
        self.assertEqual((said("---"), said("---x")), ([("---", 0, "", "mark")], [("---x", 0, "", "")]))
        self.assertEqual((said("*a*", True), said("", True)), ([("*a*", 0, "c", "")], []))


class WordsTest(unittest.TestCase):
    KNOWN = {"arma", "uirum", "virum", "cano", "ira", "in", "a", "me", "is", "est", "genitiue", "do", "res", "medias", "animal"}

    def test_is_latin(self):
        def knows(w):
            return w.lower() in self.KNOWN
        for text, want in (("arma virumque cano", True), ("In medias res", True), ("is it a me", False), ("ira", False), ("", False),
                           ("arma μῆνιν cano", False), ("Vergil says arma", False), ("1. 2.", False), ("ira est ira est foo", True)):
            with self.subTest(text):
                self.assertEqual(is_latin(text, knows), want)
        self.assertTrue(is_latin("ira", knows, alone=True))
        self.assertFalse(is_latin("wrath", knows, alone=True))

    def test_greek_part(self):
        self.assertEqual([m.group() for m in GREEK_PART.finditer("so μῆνιν ἄειδε, θεά· and (λόγος) x ἀ")],
                         ["μῆνιν ἄειδε, θεά", "λόγος", "ἀ"])

    def test_headwords(self):
        table = {"ἦν": ["εἰμί", "ἐάν"], "arma": ["armo", "arma"], "Sol": ["sol", "Sol"], "uirum": ["uir"], "virum": ["vir"]}
        part = NS(candidates=lambda form: [(h, "", "") for h in table.get(form, [])])
        lex = NS(part=lambda lang: part)
        self.assertEqual(headwords(lex, "ἦν"), ["εἰμί", "ἐάν"])
        self.assertEqual(headwords(lex, "arma", {"arma": [1]}), ["arma", "armo"])
        self.assertEqual((headwords(lex, "Sol"), headwords(lex, "virumque"), headwords(lex, "zzz")), (["sol", "Sol"], ["vir"], ["zzz"]))


if __name__ == "__main__":
    unittest.main()
