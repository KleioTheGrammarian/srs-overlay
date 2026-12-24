"""A text's line and section numbers, and finding the one that's typed.

Run with:  python -m unittest tests.test_numbering -v"""
import unittest

from scriptorium.manuscripts.catalogue import text_places
from scriptorium.texts.numbering import Numbering, parts_of
from scriptorium.texts.passages import cite_at, with_section


def text(*cites, kind="l"):
    """Passages of ten letters with these numbers."""
    return [(i * 10, c, kind, "x" * 10, []) for i, c in enumerate(cites)]


# a dialogue: three speeches, with sections that start inside them
PLATO = [(0, "", "h", "ΣΥΜΠΟΣΙΟΝ", []), (1, "172a", "p", "a" * 30, []), (2, "", "sp", "ΣΩ.", []),
         (3, "172b", "p", "b" * 10, []), (4, "172b", "p", "c" * 20, []), (5, "173e", "p", "d" * 10, [])]
PLATO_SECTIONS = {1: [(20, "172b")], 4: [(5, "172c"), (12, "173a")]}
HOMER = text(*(f"{book}.{n}" for book in (1, 2, 3) for n in range(1, 41 if book == 2 else 21)))


class Numbers(unittest.TestCase):
    """The list of them."""

    def test_every_section_once_and_in_order(self):
        n = Numbering(PLATO, PLATO_SECTIONS)
        self.assertEqual(n.places, [("172a", 1, 0), ("172b", 1, 20), ("172c", 4, 5), ("173a", 4, 12), ("173e", 5, 0)])

    def test_what_each_covers(self):
        n = Numbering(PLATO, PLATO_SECTIONS)
        self.assertEqual([n.extent(k) for k in range(5)],
                         [[(1, 0, 20)], [(1, 20, 30), (3, 0, 10), (4, 0, 5)], [(4, 5, 12)], [(4, 12, 20)], [(5, 0, 10)]])
        self.assertEqual(Numbering(HOMER).extent(20), [(20, 0, 10)])

    def test_lines_without_a_number_are_left_out(self):
        n = Numbering(text("1", "", "2"))
        self.assertEqual(n.cites, ["1", "2"])
        self.assertEqual(n.extent(0), [(0, 0, 10), (1, 0, 10)])         # the one without is part of what it follows

    def test_one_ends_where_an_earlier_number_comes_back(self):
        """Lines an editor has moved: 2 is only itself, not the second 1 as well."""
        n = Numbering(text("1", "2", "1", "3"))
        self.assertEqual([n.extent(k) for k in range(3)], [[(0, 0, 10)], [(1, 0, 10)], [(3, 0, 10)]])

    def test_sections_of_a_chapter(self):
        """Sallust's 1.2 is section 2 of chapter 1; Plato's 173b takes the place of 173a."""
        self.assertEqual([with_section(*x) for x in (("1.1", "2"), ("173a", "173b"), ("1.327a", "327c"), ("", "5"))],
                         ["1.2", "173b", "1.327c", "5"])
        marks = [(5, "2"), (8, "3")]
        self.assertEqual([cite_at("38.1", marks, at) for at in (0, 6, 9)], ["38.1", "38.2", "38.3"])
        sallust = text("1.1", "1.5", "2.1", kind="p")
        marks = {0: marks, 10: [(4, "6")]}
        cites = ["1.1", "1.2", "1.3", "1.5", "1.6", "2.1"]
        self.assertEqual(Numbering(sallust, marks).cites, cites)
        self.assertEqual(text_places(sallust, marks)[1], cites)

    def test_where_you_are(self):
        n = Numbering(PLATO, PLATO_SECTIONS)
        self.assertEqual([n.cites[n.on_page(a, b)] for a, b in ((0, 3), (3, 5), (5, 6))], ["172a", "172c", "173e"])
        self.assertEqual(n.cites[n.on_page(3, 4)], "172b")              # nothing starts there: what it's in the middle of

    def test_taken_apart(self):
        self.assertEqual(parts_of("1.343a"), ((1, ""), (343, "a")))
        self.assertEqual(parts_of(" 343 B "), ((343, "b"),))
        self.assertEqual(parts_of("2.prologus.3"), ((2, ""), (-1, "prologus"), (3, "")))

    def test_a_text_without_numbers(self):
        n = Numbering([(0, "", "p", "x", [])])
        self.assertEqual((n.places, n.find("3"), n.on_page(0, 1)), ([], None, 0))


class Finding(unittest.TestCase):
    """What's meant by what's typed."""

    def found(self, n, typed, here=None):
        """(its number, whether the text has it), or None."""
        got = n.find(typed, n.cites.index(here) if here else 0)
        return got and (n.cites[got[0]], got[1])

    def test_sections_of_plato(self):
        n = Numbering(PLATO, PLATO_SECTIONS)
        for typed in ("172c", "172 C", " 172c ", "section 172c", "172c-173a", "172c–d", "172ψ"):      # ψ: a Greek keyboard's c
            with self.subTest(typed):
                self.assertEqual(self.found(n, typed), ("172c", True))
        self.assertEqual(self.found(n, "173"), ("173a", True))          # a page: where it starts
        self.assertEqual(self.found(n, "173c"), ("173a", False))        # not marked: the one before it
        for typed in ("171e", "300a", "", "  ", "abc", "…"):
            with self.subTest(typed):
                self.assertIsNone(self.found(n, typed))

    def test_a_page_of_plato_is_found_in_any_book(self):
        n = Numbering(text("1.327a", "1.327b", "4.423a", "4.423e", "5.449a", kind="p"))
        for typed in ("423e", "4.423e", "4 423e", "4.423 e", "2.423e"):                        # (2: the wrong book)
            with self.subTest(typed):
                self.assertEqual(self.found(n, typed, "1.327b"), ("4.423e", True))
        self.assertEqual(self.found(n, "423c", "5.449a"), ("4.423a", False))
        self.assertEqual(self.found(n, "4"), ("4.423a", True))          # only a book

    def test_lines_of_homer(self):
        n = Numbering(HOMER)
        self.assertEqual(self.found(n, "3.7"), ("3.7", True))
        self.assertEqual(self.found(n, "3,7"), ("3.7", True))
        self.assertEqual(self.found(n, "7", "2.12"), ("2.7", True))     # in the book you're in
        self.assertEqual(self.found(n, "line 7", "3.1"), ("3.7", True))
        self.assertEqual(self.found(n, "33", "1.5"), ("2.33", True))    # no book has it but the second
        self.assertIsNone(self.found(n, "3.33"))
        self.assertIsNone(self.found(n, "999"))

    def test_book_chapter_and_section(self):
        n = Numbering(text("1.1.1", "1.1.2", "1.2.1", "1.2.2", "1.2.3", "2.1.1", "2.3.1", "2.3.2", kind="p"))
        self.assertEqual(self.found(n, "2.3"), ("2.3.1", True))         # a chapter, not section 3 of chapter 2
        self.assertEqual(self.found(n, "2", "1.2.3"), ("1.2.2", True))  # a section of the chapter you're in
        self.assertEqual(self.found(n, "3.2", "2.1.1"), ("2.3.2", True))    # no book 3: a chapter and section
        self.assertEqual(self.found(n, "1.2.3"), ("1.2.3", True))

    def test_parts_that_have_names(self):
        n = Numbering(text("1.prologus.1", "1.prologus.2", "1.1.1", "2.prologus.1", "2.prologus.2", "2.1.1",
                           "appendix.1.1"))
        self.assertEqual(self.found(n, "2.prol.2"), ("2.prologus.2", True))
        self.assertEqual(self.found(n, "Prologus", "2.1.1"), ("2.prologus.1", True))
        self.assertEqual(self.found(n, "appendix.1.1"), ("appendix.1.1", True))
        self.assertEqual(self.found(n, "app"), ("appendix.1.1", True))

    def test_lines_the_edition_hasnt_got(self):
        n = Numbering(text("1", "2", "5", "4", "6", "12"))              # 3 is missing, 4 and 5 change places
        self.assertEqual(self.found(n, "3"), ("2", False))
        self.assertEqual(self.found(n, "9"), ("6", False))
        self.assertEqual(self.found(n, "6a"), ("6", False))
        self.assertIsNone(self.found(n, "13"))

    def test_a_reference_with_nothing_to_go_by(self):
        """In a note or on a graph nobody's on a page: 85 is poem 85, and not line 85 of the first long poem."""
        n = Numbering(text(*(f"61.{k}" for k in range(1, 100)), "85.1", "85.2", "101.1"))
        for typed, places in (("85", ("85.1", "85.2")), ("101", ("101.1", "101.1")), ("61.85", ("61.85", "61.85"))):
            self.assertEqual(tuple(n.cites[k] for k in n.meant(typed)), places)
        self.assertEqual(self.found(n, "85", "61.3"), ("61.85", True))  # (in the reader it's still the poem you're in)
        n = Numbering(text("1.327a", "1.327b", "4.423a", kind="p"))
        self.assertEqual([n.cites[k] for k in n.meant("423a")], ["4.423a"] * 2)
        self.assertEqual([n.cites[k] for k in n.meant("327")], ["1.327a"] * 2)          # (a page in some book: where it starts)
        self.assertIsNone(n.meant("999"))


if __name__ == "__main__":
    unittest.main()
