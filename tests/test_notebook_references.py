"""References in a note: Il. 1.1, Pl. Ap. 17a, Smyth 1882 (notebook/references.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook.markdown import parse
from scriptorium.notebook.references import TABLE, References, place, span

WORKS = [("urn:cts:greekLit:tlg0011.tlg002", "Sophocles", "Antigone"), ("urn:cts:greekLit:tlg0032.tlg005", "Xenophon", "Apology"),
         ("urn:cts:greekLit:tlg0059.tlg002", "Plato", "Apology"), ("urn:cts:latinLit:own.t1", "Caesar", "Mea Gallia"),
         ("urn:cts:greekLit:tlg0010.tlg027", "Isocrates", "To Philip, 1"), ("urn:cts:greekLit:own.t2", "", "Ἡ ἀρχή")]


class ReferencesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.refs = References(WORKS)

    def found(self, text: str) -> list[str]:
        """What's found in a text: "the words > the work and the place"."""
        out = []
        for a, b, link in self.refs.find(text):
            work = link.target.rpartition(":")[2] if link.kind == "text" else link.target
            out.append(f"{text[a:b]} > {work} {link.part}")
        return out

    def check(self, pairs):
        """Every (text, what's found in it, one after another with ; between)."""
        for text, want in pairs:
            with self.subTest(text):
                self.assertEqual("; ".join(self.found(text)), want)

    def test_texts(self):
        self.check([
            ("Il. 1.1 and Hom. Od. 9.1–10", "Il. 1.1 > tlg0012.tlg001 1.1; Hom. Od. 9.1–10 > tlg0012.tlg002 9.1-9.10"),
            ("(cf. Verg., Aen. 4.1-5).", "Verg., Aen. 4.1-5 > phi0690.phi003 4.1-4.5"),
            ("Aen. IV 9; Aen. IV.9; Il. 1:5", "Aen. IV 9 > phi0690.phi003 4.9; Aen. IV.9 > phi0690.phi003 4.9; Il. 1:5 > tlg0012.tlg001 1.5"),
            ("Pl. Ap. 17a–b, Pl., R. 514a2", "Pl. Ap. 17a–b > tlg0059.tlg002 17a-17b; Pl., R. 514a2 > tlg0059.tlg030 514a2"),
            ("Arist. Eth. Nic. 1094a1-5", "Arist. Eth. Nic. 1094a1-5 > tlg0086.tlg010 1094a1-5"),
            ("Dem. 18.1, Isoc. 4.50, Lys. 1.4", "Dem. 18.1 > tlg0014.tlg018 1; Isoc. 4.50 > tlg0010.tlg011 50; Lys. 1.4 > tlg0540.tlg001 4"),
            ("Hom. Hymn 2.5; Ap. Rhod. 1.1", "Hom. Hymn 2.5 > tlg0013.tlg002 5; Ap. Rhod. 1.1 > tlg0001.tlg001 1.1"),
            ("Caes. BG 1.1, BGall. 5.46, Gallic War 6.11", "Caes. BG 1.1 > phi0448.phi001 1.1; BGall. 5.46 > phi0448.phi001 5.46; "
                                                             "Gallic War 6.11 > phi0448.phi001 6.11"),
            ("John 3:16, 1 Cor. 13.1", "John 3:16 > tlg0031.tlg004 3.16; 1 Cor. 13.1 > tlg0031.tlg007 13.1"),
            ("Tusc 5.10", "Tusc 5.10 > phi0474.phi049 5.10")])

    def test_grammars(self):
        self.check([("Smyth 1882, Smyth §2089", "Smyth 1882 > smyth 1882; Smyth §2089 > smyth 2089"),
                    ("A&G 419, AG 420; Allen and Greenough §560", "A&G 419 > ag 419; AG 420 > ag 420; Allen and Greenough §560 > ag 560")])

    def test_titles_in_the_library(self):
        self.check([("Antigone 571; Mea Gallia 1.2", "Antigone 571 > tlg0011.tlg002 571; Mea Gallia 1.2 > own.t1 1.2"),
                    ("Apology 17a; Plato Apology 17a", "Plato Apology 17a > tlg0059.tlg002 17a"),      # (there are two)
                    ("Ἡ ἀρχή 3", "Ἡ ἀρχή 3 > own.t2 3")])

    def test_what_isnt_one(self):
        for text in ("John 3 times", "Mark 3", "Civil War 1861", "Gen. 3 sg.", "Pers. 3 pl.", "Cat. 5", "Ap. 17a", "in 1999. 1. see",
                     "V. 2; p. 5, l. 10, D. 4", "oil. 1.1", "Smyth", "Dem. 18", "xIl. 1.1", "", "Il.", "Isoc. 99.1"):
            with self.subTest(text):
                self.assertEqual(self.found(text), [])

    def test_in_a_note(self):
        [block] = parse("**Il. 1.1**, `Il. 1.2`, [[Il. 1.3]] and https://x.org/Il.1.4", self.refs.find)
        self.assertEqual([(r.text, r.style, r.link.kind) for r in block.runs if r.link],
                         [("Il. 1.1", "b", "text"), ("Il. 1.3", "", "note"), ("https://x.org/Il.1.4", "", "web")])

    def test_places(self):
        self.assertEqual([place(p) for p in ("1:16", "XIV 2", "iv.3", "17a")], ["1.16", "14.2", "4.3", "17a"])
        self.assertEqual([span("1.1", ""), span("1.1", "5"), span("1.1", "2.3"), span("17a", "b"), span("5", "9")],
                         ["1.1", "1.1-1.5", "1.1-2.3", "17a-17b", "5-9"])

    def test_table(self):
        for name, (urn, _) in TABLE.items():
            self.assertRegex(urn, r"^urn:cts:(greek|latin)Lit:(tlg|phi|stoa)\d{4}\.((tlg|phi|stoa)\d{3})?$", name)
            self.assertNotIn("!", name)


if __name__ == "__main__":
    unittest.main()
