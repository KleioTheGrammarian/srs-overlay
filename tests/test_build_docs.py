"""The code reference's way with docstrings and values (maintenance/build_docs.py). Needs no pdoc."""
import unittest

from maintenance.build_docs import LONGEST, markdown, shown


class Docstrings(unittest.TestCase):
    def test_a_lined_up_block_is_kept_as_it_is(self):
        self.assertEqual(markdown("The files:\n  tei.py     a text\n  names.py   <authors>\nThat's all."),
                         "The files:\n\n      tei.py     a text\n      names.py   <authors>\n\nThat's all.")

    def test_a_list_stays_a_list(self):
        text = "Two things:\n  - one, which\n    goes on\n  - two"
        self.assertEqual(markdown(text), text)

    def test_what_markdown_would_swallow(self):
        self.assertEqual(markdown("Into <folder>, not `<folder>`."), "Into &lt;folder>, not `<folder>`.")
        self.assertEqual(markdown("[(word, [forms])]: everything"), "\\[(word, [forms])]: everything")


class Values(unittest.TestCase):
    def test_no_folders_of_this_computer(self):
        folders = {"C:\\Users\\me\\app": "<project>", "C:\\Users\\me": "~"}
        self.assertEqual(shown("C:\\Users\\me\\app\\decks", folders), "<project>\\decks")
        self.assertEqual(shown(repr("C:\\Users\\me\\x"), folders), "'~\\\\x'")

    def test_long_values_are_cut(self):
        self.assertEqual(len(shown("x" * 5000, {})), LONGEST + 2)


if __name__ == "__main__":
    unittest.main()
