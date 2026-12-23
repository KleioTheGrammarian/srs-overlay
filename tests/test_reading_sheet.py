"""The reading sheet: the page it makes (texts/reading_sheet.py), and what the reader's window puts on it
(ui/reading_sheet.py), against small made-up texts in a temporary folder. No browser opens.

Run with:  python -m unittest tests.test_reading_sheet -v

Small windows open while it runs, nearly see-through."""
import re
import tempfile
import unittest
from unittest import mock

from scriptorium.texts.reading_sheet import MOST, Row, Sheet, as_html, blocks, numbered, shorter
from scriptorium.ui import reading_sheet
from tests.test_quotes_window import APOLOGY, WindowTest


def lines(*places, kind="l") -> list[Row]:
    return [Row(kind, str(p), [("λόγος ", 0), ("καλός", 1), (".", 0)]) for p in places]


def text_of(rows) -> str:
    return "".join(piece for r in rows for piece, _ in r.parts)


class PageTest(unittest.TestCase):
    """What's made of the rows."""

    def test_verse_is_in_parts_of_ten_lines(self):
        parts = blocks(lines(*range(1, 46)))
        self.assertEqual([p[-1].place for p in parts], ["10", "20", "30", "40", "45"])
        self.assertEqual([len(p) for p in blocks(lines(*range(1, 14)))], [10, 3])

    def test_a_speakers_name_goes_with_what_they_say(self):
        rows = lines(*range(1, 11)) + [Row("sp", "", [("Μήδεια", 0)])] + lines(*range(11, 15))
        parts = blocks(rows)
        self.assertEqual([p[0].kind for p in parts], ["l", "sp"])
        rows = [Row("p", "1", [("λόγος " * 60, 0)]), Row("h", "", [("Β", 0)]), Row("p", "2", [("λόγος " * 60, 0)])]
        self.assertEqual([[r.kind for r in p] for p in blocks(rows)], [["p"], ["h", "p"]])

    def test_a_long_paragraph_is_divided_after_sentences(self):
        parts = []
        for n in range(1, 41):
            parts += [(f"ὁ λόγος καλὸς ἦν τοῖς ἀνδράσι{n}", n), (". " if n % 2 else "; ", 0)]
        its = shorter(Row("p", "17a", parts))
        self.assertGreater(len(its), 2)
        self.assertEqual([r.place for r in its], ["17a"] + [""] * (len(its) - 1))
        self.assertTrue(all(r.size() <= MOST for r in its))
        self.assertTrue(all(text_of([r]).rstrip()[-1] in ".;" for r in its))
        self.assertEqual(" ".join(text_of(its).split()).replace(" ", ""), text_of([Row("p", "", parts)]).replace(" ", ""))
        self.assertEqual([n for r in its for _, n in r.parts if n], list(range(1, 41)), "each word keeps its number")

    def test_one_without_sentences_is_left_whole(self):
        row = Row("p", "1", [("λόγος " * 300, 0)])
        self.assertEqual(len(shorter(row)), 1)

    def test_which_lines_show_their_number(self):
        self.assertEqual(numbered(lines(3, 4, 5, 6, 10)), ["3", "", "5", "", "10"])
        self.assertEqual(numbered(lines(1, 1, 2, 2, 2, 3)), ["1", "", "2", "", "", "3"], "verses of several lines")
        self.assertEqual(numbered(lines("1a", "2b", kind="p")), ["1a", "2b"])

    def test_the_page(self):
        rows = lines(1, 2) + [Row("l", "3", [("<νέος>", 2), (" & ", 0), ("καλός", 1)])]
        sheet = Sheet("grc", "Homer, Iliad", "1.1–3", rows, [("καλός, -ή, -όν", "beautiful"), ("νέος", "")], "Text from <there>.")
        page = as_html(sheet)
        self.assertIn("<title>Homer, Iliad 1.1–3</title>", page)
        self.assertIn('<span>λόγος καλός<sup>1</sup>.</span>', page)
        self.assertIn("&lt;νέος&gt;<sup>2</sup> &amp; καλός<sup>1</sup>", page)
        self.assertIn('<li value="1"><b lang="grc">καλός, -ή, -όν</b> beautiful</li>', page)
        self.assertIn('<li value="2"><b lang="grc">νέος</b></li>', page)
        self.assertIn("Text from &lt;there&gt;.", page)
        self.assertIn("line-height: 2.7", page)

    def test_a_word_is_listed_where_it_first_comes(self):
        rows = [Row("l", str(n), [("καλός", 1 if n < 20 else 2)]) for n in range(1, 31)]
        sheet = Sheet("grc", "T", "", rows, [("καλός", "a"), ("νέος", "b")])
        listed = [re.findall(r'<li value="(\d)"', part) for part in as_html(sheet).split('<div class="part">')[1:]]
        self.assertEqual(listed, [["1"], ["2"], []])
        sheet.at_end = True
        page = as_html(sheet)
        self.assertNotIn('<div class="part">', page)
        self.assertEqual(re.findall(r'<li value="(\d)"', page), ["1", "2"])


class DialogTest(WindowTest):
    """Reading sheet… in the reader."""

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.opened = []
        for obj, name, instead in ((reading_sheet, "style_window", lambda top: top.attributes("-alpha", 0.02)),
                                   (reading_sheet, "bring_forward", lambda *a, **k: None),
                                   (reading_sheet.system, "open_path", self.opened.append),
                                   (reading_sheet.tempfile, "gettempdir", lambda: tmp.name)):
            p = mock.patch.object(obj, name, instead)
            p.start()
            self.addCleanup(p.stop)

    def page(self) -> str:
        with open(self.opened[-1], encoding="utf-8") as f:
            return f.read()

    def test_the_page_thats_showing(self):
        r = self.open(APOLOGY)
        d = r.reading_sheet()
        self.assertEqual(list(d.choices), ["page"])
        self.assertRegex(d.counts["all"].cget("text"), r"^Every word \(\d+\)$")
        d.which.set("all")
        d.space.set("wider")
        d.at_end.set("1")
        d.make()
        self.root.update()
        page = self.page()
        body = page[page.index("<h1"):]
        shown = "".join(re.sub(r"<sup>.*?</sup>|<ol>.*</ol>|<[^>]+>", "", body, flags=re.S).split())
        for i in range(*r.pages[r.page]):
            for word in r.passages[i][3].split():
                self.assertIn(word, shown)
        self.assertIn("line-height: 3.6", page)
        self.assertEqual([self.app.store.setting(k) for k in ("sheet_words", "sheet_space", "sheet_at_end")], ["all", "wider", "1"])
        self.assertIn("browser", r.status.cget("text"))
        self.assertFalse(d.top.winfo_exists())
        self.assertEqual(self.errors, [])

    def test_whats_selected(self):
        r = self.open(APOLOGY)
        first, last = r.spans[1][2], r.spans[3][2]
        a, b = r.spans[1][0], r.spans[3][1]
        r.text.tag_add("sel", f"1.0+{a}c", f"1.0+{b}c")
        d = r.reading_sheet()
        self.assertEqual(list(d.choices), ["selection", "page"])
        self.assertEqual(d.what.get(), "selection")
        its = d._its_words()
        self.assertEqual([info["form"] for infos in its.infos for info in infos], [w["form"] for _, _, w in r.spans[1:4]])
        rows, _ = its.rows("new", True)
        self.assertEqual(text_of(rows).split()[0], first["form"])
        self.assertTrue(text_of(rows).rstrip(" ,.·;").endswith(last["form"]))
        d.what.set("page")
        d._count()
        self.assertGreater(len(d._its_words().infos), 0)
        d.top.destroy()
        self.assertEqual(self.errors, [])

    def test_which_words(self):
        r = self.open(APOLOGY)
        words = reading_sheet.Words(r, reading_sheet.page_spans(r))
        info = next(i for its in words.infos for i in its if i["unit"])
        for level, want in ((0, (True, True)), (1, (False, True)), (2, (False, False))):
            self.assertEqual(tuple(words.wanted({**info, "level": level}, k) for k in ("new", "unknown")), want)
            self.assertTrue(words.wanted({**info, "level": level}, "all"))
        self.assertFalse(words.wanted({**info, "unit": None}, "all"))
        rows, listed = words.rows("all", False)
        self.assertEqual(len(listed), words.count("all"), "each word once")
        self.assertEqual({n for row in rows for _, n in row.parts if n}, set(range(1, len(listed) + 1)))

    def test_it_cant_be_written(self):
        r = self.open(APOLOGY)
        d = r.reading_sheet()
        with mock.patch.object(reading_sheet.system, "open_path", side_effect=OSError("no browser")), \
                mock.patch.object(reading_sheet.messagebox, "showerror") as said:
            d.make()
        self.assertIn("no browser", said.call_args[0][1])
        self.assertTrue(d.top.winfo_exists())
        d.top.destroy()


if __name__ == "__main__":
    unittest.main()
