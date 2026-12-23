"""English translations: reading their files, lining them up with a text, the list of them and the download, all on small
made-up ones. Nothing is downloaded.

Run with:  python -m unittest tests.test_translations -v"""
import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

from maintenance.translation_numbers import FILES, HEBREW, numbers_of, psalms
from scriptorium.importing import translation_tei
from scriptorium.importing.sources import SOURCES
from scriptorium.importing.translation_tei import get, kept, page, parse_translation
from scriptorium.texts.numbering import Numbering
from scriptorium.texts.translations import (LIST, OWN_LINE, Block, Lined, Listed, Mark, Translation, Translations,
                                            renumbering)


def tei(body: str, head: str = "", kind: str = "translation") -> bytes:
    return (f'<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc>{head}</fileDesc></teiHeader>'
            f'<text><body><div type="{kind}" n="urn:cts:x">{body}</div></body></text></TEI>').encode()


def div(unit: str, n, inside: str) -> str:
    return f'<div type="textpart" subtype="{unit}" n="{n}">{inside}</div>'


def text(*cites) -> Numbering:
    """An original with these numbers."""
    return Numbering([(i, c, "l", "x" * 10, []) for i, c in enumerate(cites)])


def marked(*paths) -> Translation:
    """A translation with a paragraph for each part: "book 1/chapter 2"."""
    marks = [Mark(tuple(tuple(x.rsplit(" ", 1)) for x in p.split("/")), b, 0) for b, p in enumerate(paths)]
    return Translation([Block("p", f"part {i}") for i in range(len(paths))], marks, {})


class Reading(unittest.TestCase):
    """What a file has in it."""

    def test_chapters_and_sections(self):
        t = parse_translation(tei(div("book", 1, "<head>Book One</head>" + div("chapter", 1, "<p>All Gaul is <hi>divided</hi>.</p>")
                                      + div("chapter", 2, '<p>Among <note>leave this out</note>them, <milestone unit="section" '
                                            'n="2"/> Orgetorix was richest.</p>'))))
        self.assertEqual(t.blocks, [("h", "Book One"), ("p", "All Gaul is divided."),
                                    ("p", "Among them, Orgetorix was richest.")])
        self.assertEqual(t.marks, [((("book", "1"),), 0, 0), ((("book", "1"), ("chapter", "1")), 1, 0),
                                   ((("book", "1"), ("chapter", "2")), 2, 0),
                                   ((("book", "1"), ("chapter", "2"), ("section", "2")), 2, 12)])

    def test_verse(self):
        t = parse_translation(tei(div("book", 1, '<milestone unit="card" n="1"/><lg><l n="1">Arms and the man</l>'
                                      '<l>I sing</l></lg>') + "<sp><speaker>Guard</speaker><p>Here she is.</p></sp>"))
        self.assertEqual([b.kind for b in t.blocks], ["l", "l", "sp", "p"])
        self.assertIn(((("book", "1"), ("card", "1")), 0, 0), t.marks)
        self.assertIn(((("book", "1"), (OWN_LINE, "1")), 0, 0), t.marks)

    def test_a_mark_at_the_end_of_a_paragraph_is_the_next_ones(self):
        t = parse_translation(tei('<p>The end. <milestone unit="section" n="2"/></p><p>The start.</p>'))
        self.assertEqual(t.marks, [((("section", "2"),), 1, 0)])

    def test_words_run_together_where_a_part_starts(self):
        t = parse_translation(tei('<p>To be safe.<milestone unit="section" n="2"/>When Pel<milestone unit="page" n="3"/>eus '
                                  'came.<milestone unit="para"/>Then<milestone unit="line" n="4"/>he “<milestone '
                                  'unit="section" n="5"/>spoke”<milestone unit="section" n="6"/>.</p>'))
        self.assertEqual(t.blocks, [Block("p", "To be safe. When Peleus came. Then he “spoke”.")])
        self.assertEqual([t.blocks[0].text[m.at:][:4] for m in t.marks], ["When", "he “", "spok", "."])

    def test_a_plays_songs_arent_its_numbers(self):
        t = parse_translation(tei(div("strophe", 1, "<p>O light</p>") + div("episode", 1, "<p>Come out</p>")))
        self.assertEqual((len(t.blocks), t.marks), (2, []))

    def test_a_third_book_that_says_its_the_first(self):
        t = parse_translation(tei("".join(div("book", n, "<p>Words.</p>") for n in (1, 2, 1))))
        self.assertEqual([m.path[0][1] for m in t.marks], ["1", "2", "3"])

    def test_letters_by_their_numbers(self):
        t = parse_translation(tei(div("letter", "text=F:book=5:letter=7", "<p>If you are well</p>")))
        self.assertEqual(t.marks[0].path, (("letter", "5.7"),))

    def test_a_letter_of_another_collections(self):
        t = parse_translation(tei("".join(
            div("letter", f"text={c}:book=1:letter={n}", '<milestone unit="section" n="1"/><p>If you are well</p>')
            for c, n in (("F", 1), ("Q FR", 1), ("F", 2)))))
        self.assertEqual([m.path for m in t.marks if len(m.path) == 1], [(("letter", "1.1"),), (("letter", "1.2"),)])
        self.assertEqual((len(t.marks), len(t.blocks)), (4, 3))             # its words are there, but none of its numbers

    def test_a_poem_that_doesnt_say_its_one(self):
        t = parse_translation(tei(div("poem", 1, "<l>One</l>") + '<div type="textpart" subtype="textpart" n="2"><l>Two</l></div>'))
        self.assertEqual([m.path for m in t.marks], [(("poem", "1"),), (("poem", "2"),)])

    def test_where_on_the_map_a_place_is(self):
        t = parse_translation(tei("<p>To <name><reg>Samos [26.8,37.75] (island)</reg>Samos</name>, <reg>it</reg> is said.</p>"))
        self.assertEqual(t.blocks[0].text, "To Samos, it is said.")

    def test_characters_by_name(self):
        self.assertEqual(parse_translation(tei("<p>Caf&eacute; and tea</p>")).blocks[0].text.split()[-1], "tea")

    def test_whose_it_is(self):
        head = ('<titleStmt><title>Works</title><author>Pliny</author><editor role="translator">Riley, H.T., Esq., B.A.</editor>'
                '<editor role="translator">John Bostock, M.D., F.R.S.</editor></titleStmt><publicationStmt><availability>'
                '<licence target="https://creativecommons.org/licenses/by-sa/4.0/">CC</licence></availability></publicationStmt>'
                '<sourceDesc><publisher>Taylor and Francis</publisher><date>1855-57</date></sourceDesc>')
        self.assertEqual(parse_translation(tei("<p>x</p>", head)).about, {
            "title": "Works", "translator": "H.T. Riley and John Bostock", "year": "1855–57", "publisher": "Taylor and Francis",
            "licence": "https://creativecommons.org/licenses/by-sa/4.0/"})

    def test_a_file_that_names_nobody(self):
        head = "<titleStmt><title>Works</title><editor>unknown</editor></titleStmt><sourceDesc><p/></sourceDesc>"
        about = parse_translation(tei("<p>x</p>", head)).about
        self.assertEqual((about["translator"], about["year"], about["licence"]), ("", "", ""))
        self.assertEqual(Listed("u", "greekLit", "f", "", "").name(), "Translator not named")


class LiningUp(unittest.TestCase):
    """What goes with what."""

    def at(self, lined: Lined, cite: str):
        """What goes with a place: the paragraph, the original's places it translates, and whether that's exact."""
        m = lined.at(lined.numbering.cites.index(cite))
        cites = lined.numbering.cites
        return m and (m.start[0], cites[m.first], cites[m.last], m.exact)

    def test_the_same_numbers(self):
        x = Lined(text("1.1", "1.2", "2.1"), marked("book 1", "book 1/section 1", "book 1/section 2", "book 2",
                                                    "book 2/section 1"))
        self.assertEqual(self.at(x, "1.2"), (2, "1.2", "1.2", True))
        self.assertEqual(self.at(x, "2.1"), (3, "2.1", "2.1", True))        # (with the heading that's over it)

    def test_the_whole_translation_of_a_stretch(self):
        """What the Sentences tab shows: from the first place's to the last one's, without headings."""
        x = Lined(text("1.1", "1.2", "1.3", "2.1"), marked("book 1/section 1", "book 1/section 2", "book 1/section 3"))
        one, both = x.passage(1, 1), x.passage(0, 1)
        self.assertEqual((one[1].first, one[1].last, both[1].first, both[1].last), (1, 1, 0, 1))
        self.assertEqual([b.text for b in both[0]], [b.text for b in x.passage(0, 0)[0] + one[0]])
        self.assertIsNone(x.passage(3, 3))
        t = Translation([Block("p", "They are ready."), Block("p", "Chorus")], [Mark((("line", "1"),), 0, 0)], {})
        self.assertEqual([b.text for b in Lined(text("1"), t).passage(0, 0)[0]], ["They are ready."])

    def test_only_chapters(self):
        x = Lined(text(*(f"1.{c}.{s}" for c in (1, 2) for s in (1, 2, 3, 4))), marked("book 1/chapter 1", "book 1/chapter 2"))
        self.assertEqual(self.at(x, "1.1.1"), (0, "1.1.1", "1.1.4", False))
        self.assertEqual(self.at(x, "1.2.3"), (1, "1.2.1", "1.2.4", False))
        self.assertEqual(x.at(6).about, 0.5)

    def test_some_thirty_lines_at_a_time(self):
        x = Lined(text(*(f"{b}.{n}" for b in (1, 2) for n in range(1, 101))),
                  marked("book 1/card 1", "book 1/card 34", "book 1/card 70", "book 2/card 1", "book 2/card 51"))
        self.assertEqual(self.at(x, "1.50"), (1, "1.34", "1.69", False))
        self.assertEqual(self.at(x, "1.100"), (2, "1.70", "1.100", False))  # not on into the next book

    def test_a_line_the_original_leaves_out(self):
        x = Lined(text("1", "2", "4", "5"), marked("card 1", "card 3"))
        self.assertEqual(self.at(x, "4"), (1, "4", "5", False))

    def test_a_page_and_its_letters(self):
        x = Lined(text("1.327a", "1.327b", "1.328a"), marked("book 1/page 327/section 327a", "book 1/page 327/section 327b",
                                                             "book 1/page 328/section 328a"))
        self.assertEqual([self.at(x, c)[0] for c in ("1.327a", "1.327b", "1.328a")], [0, 1, 2])

    def test_sections_that_run_on_through_chapters(self):
        x = Lined(text(*map(str, range(1, 13))),
                  marked(*(f"chapter {(n + 1) // 2}/section {n}" for n in range(1, 13))))
        self.assertEqual(self.at(x, "7"), (6, "7", "7", True))

    def test_finer_than_the_original(self):
        # section 3 of chapter 2 isn't chapter 3
        x = Lined(text("1.1", "1.2", "1.3"), marked("book 1/chapter 1", "book 1/chapter 2", "book 1/chapter 2/section 3",
                                                    "book 1/chapter 3"))
        self.assertEqual(self.at(x, "1.3"), (3, "1.3", "1.3", True))

    def test_a_book_it_doesnt_have(self):
        x = Lined(text("1.1", "2.1", "3.1"), marked("book 1/chapter 1", "book 3/chapter 1"))
        self.assertIsNone(self.at(x, "2.1"))
        self.assertIsNone(self.at(Lined(text("1", "2"), marked("chapter 2")), "1"))

    def test_a_misprinted_number(self):
        x = Lined(text(*map(str, range(1, 41))), marked("section 1", "section 2", "section 33", "section 4", "section 5"))
        self.assertEqual(self.at(x, "4"), (3, "4", "4", True))
        self.assertEqual(self.at(x, "33")[0], 4)                            # (somewhere after the last one)

    def test_letters_by_their_dates(self):
        order = [5, 1, 9, 3, 7, 2, 8, 4, 6]
        x = Lined(text(*(f"1.{n}" for n in range(1, 10))), marked(*(f"letter 1.{n}" for n in order)))
        self.assertEqual([self.at(x, f"1.{n}")[0] for n in order], list(range(9)))

    def test_numbers_on_the_translations_own_lines(self):
        numbers = [("card 1", *(f"card 1/{OWN_LINE} {n}" for n in range(5, 40, 5))),
                   ("card 31", *(f"card 31/{OWN_LINE} {n}" for n in range(40, 80, 5)))]
        x = Lined(text(*map(str, range(1, 61))), marked(*numbers[0], *numbers[1]))
        self.assertEqual(x.numbering.cites[x.places[1]], "31")              # its own count: 40 isn't the original's
        self.assertEqual(len(x.places), 2)

    def test_livys_volumes(self):
        x = Lined(text(*(f"{v}.{b}.{c}" for v, b in ((1, 1), (1, 2), (2, 3), (2, 4)) for c in (1, 2, 3))),
                  marked(*(f"book {b}/chapter {c}" for b in (1, 2, 3, 4) for c in (1, 2, 3))))
        self.assertEqual(self.at(x, "2.3.2"), (7, "2.3.2", "2.3.2", True))

    def test_a_plays_lines_count_through_its_acts(self):
        cites = [f"{act}.{(act - 1) * 20 + n}" for act in range(1, 6) for n in range(1, 21)]
        x = Lined(text(*cites), marked("line 1", "line 33", "line 75"))
        self.assertEqual(self.at(x, "2.35"), (1, "2.33", "4.74", False))

    def test_fewer_levels(self):
        t = marked("book 1", "book 1/chapter 1", "book 1/chapter 2", "book 2", "book 2/chapter 1")
        self.assertEqual(Lined(text("1.1", "1.2", "2.1"), t, levels=1).places, [0, 2])

    def test_an_introduction_isnt_the_first_section(self):
        t = Translation([Block("h", "The First Oration"), Block("p", "The Argument. " * 60), Block("p", "How long?"),
                         Block("p", "Shame on the age!"), Block("h", "The Second Oration"), Block("p", "At length, O Romans")],
                        [Mark(p, b, 0) for p, b in (((("speech", "1"),), 0), ((("speech", "1"), ("section", "1")), 2),
                                                    ((("speech", "1"), ("section", "2")), 3), ((("speech", "2"),), 4),
                                                    ((("speech", "2"), ("section", "1")), 5))], {})
        x = Lined(text("1.1", "1.2", "2.1"), t)
        self.assertEqual([(x.at(k).start[0], x.at(k).end[0]) for k in range(3)], [(2, 3), (3, 4), (4, 5)])  # (a heading is)

    def test_a_passage_doesnt_stop_at_its_heading(self):
        t = Translation([Block("h", "Book 5"), Block("l", "While Perseus tells"), Block("h", "Chorus"), Block("l", "Many are")],
                        [Mark((("book", "5"),), 0, 0), Mark((("book", "5"), ("card", "1")), 1, 0),
                         Mark((("book", "5"), ("card", "3")), 2, 0), Mark((("book", "5"), ("line", "3")), 3, 0)], {})
        x = Lined(text("5.1", "5.2", "5.3", "5.4"), t)
        self.assertEqual([(x.at(k).start, x.at(k).end) for k in (1, 3)], [((0, 0), (2, 0)), ((2, 0), (3, 8))])

    def test_an_ancient_summary_isnt_the_book(self):
        x = Lined(text("1.1", "2s", "2.1", "2.2"), marked("book 1", "book 2", "book 2/chapter 2"))
        self.assertEqual(self.at(x, "2.1"), (1, "2.1", "2.1", True))
        self.assertIsNone(self.at(x, "2s"))

    def test_numbers_that_are_different(self):
        self.assertEqual(renumbering({"7.11-13": "7.1", "a.1-2": None, "26": "33"}),
                         {"7.11": "7.1", "7.12": "7.2", "7.13": "7.3", "a.1": None, "a.2": None, "26": "33"})
        t = marked("psalm 9", "psalm 9/verse 1", "psalm 10/verse 1", "psalm 10/verse 2", "psalm 11/verse 1")
        x = Lined(text("9.1", "9.2", "9.3", "10.1"), t, 0, {"10.1-2": "9.2", "11": "10"})
        self.assertEqual([self.at(x, c)[0] for c in ("9.1", "9.2", "9.3", "10.1")], [0, 2, 3, 4])
        x = Lined(text("1", "2", "3"), marked("section 1", "section 2", "section 3"), 0, {"2": None})
        self.assertEqual(self.at(x, "2"), (0, "1", "2", False))

    def test_no_numbers_at_all(self):
        x = Lined(text("1", "2"), Translation([Block("p", "words")], [], {}))
        self.assertEqual((x.places, x.at(0)), ([], None))


class TheList(unittest.TestCase):
    """resources/translations/translations.json."""

    def test_the_one_that_comes_with_the_program(self):
        with open(LIST, encoding="utf-8") as f:
            texts = json.load(f)["texts"]
        self.assertGreater(len(texts), 800)
        for urn, its in texts.items():
            self.assertRegex(urn, r"^urn:cts:(greekLit|latinLit):\w+\.\w+$")
            self.assertTrue(its)
            for e in Translations().of(urn):
                self.assertIn(e.source, SOURCES)
                self.assertTrue(e.file.startswith(urn.split(":")[3] + "."), e)
                self.assertRegex(e.file, r"^[\w.-]+$")              # (it's part of a path, and of an address)
                self.assertNotRegex(e.translator, r"[<>]|unknown")
        self.assertEqual(Translations().of("urn:cts:greekLit:tlg0012.tlg001")[0].name(), "Augustus Taber Murray, 1924–1925")

    def test_the_psalms(self):
        n = renumbering(psalms({3: 9, 9: 39, 22: 6, 50: 21, 113: 26, 146: 11}, {3: 8, 9: 20, 10: 18, 23: 6, 51: 19, 114: 8}))
        self.assertEqual([n[x] for x in ("3.1", "9.1", "10.1", "23.4", "51.1", "114.3", "115.1", "147.12")],
                         ["3.2", "9.2", "9.22", "22.4", "50.3", "113.3", "113.9", "147.1"])
        self.assertEqual(renumbering(psalms({15: 11}, {16: 1})), {**renumbering(psalms({}, {})), "16": "15", "16.1": None})

    def test_what_starts_somewhere_else(self):
        n = numbers_of("tlg0527.tlg042.perseus-eng2", text(), None)
        self.assertEqual(n, {"2.1-13": "2.2", "2": None})                   # chapter 2 starts at 2.1, but not of the original's
        self.assertNotIn("praefatio", numbers_of("stoa0054.stoa006.perseus-eng1", text(), None))
        self.assertEqual(numbers_of("tlg0012.tlg001.perseus-eng3", text(), None), {})
        for its in (*HEBREW.values(), *FILES.values()):
            renumbering(its)

    def test_a_text_without_one_or_a_list_thats_missing(self):
        self.assertEqual(Translations().of("urn:cts:greekLit:own.1"), [])
        self.assertEqual(Translations("nowhere.json").of("urn:cts:greekLit:tlg0012.tlg001"), [])


class Download(unittest.TestCase):
    """Once, and then from the folder."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = os.path.join(tmp.name, "translations")
        self.entry = Listed("urn:cts:greekLit:tlg0012.tlg001", "greekLit", "tlg0012.tlg001.perseus-eng3", "Murray", "1924")
        self.xml, self.asked = tei("<p>The wrath sing, goddess</p>"), []
        p = mock.patch.object(translation_tei, "fetch", lambda url: self.asked.append(url) or self.xml)
        p.start()
        self.addCleanup(p.stop)

    def test_its_kept(self):
        self.assertFalse(kept(self.entry, self.folder))
        for _ in range(2):
            self.assertEqual(get(self.entry, self.folder).blocks, [("p", "The wrath sing, goddess")])
        self.assertEqual(self.asked, [SOURCES["greekLit"] + "/tlg0012/tlg001/tlg0012.tlg001.perseus-eng3.xml"])
        self.assertTrue(kept(self.entry, self.folder))
        self.assertEqual(os.listdir(self.folder), ["tlg0012.tlg001.perseus-eng3.xml"])

    def test_a_copy_thats_damaged_is_downloaded_again(self):
        get(self.entry, self.folder)
        with open(os.path.join(self.folder, self.entry.file + ".xml"), "wb") as f:
            f.write(self.xml[:80])
        self.assertEqual(len(get(self.entry, self.folder).blocks), 1)
        self.assertEqual(len(self.asked), 2)

    def test_what_cant_be_read_isnt_kept(self):
        self.xml = b"<html>Not found"
        with self.assertRaises(ET.ParseError):
            get(self.entry, self.folder)
        self.assertFalse(kept(self.entry, self.folder))

    def test_its_web_page(self):
        self.assertEqual(page(self.entry), "https://github.com/PerseusDL/canonical-greekLit/blob/master/data/"
                                           "tlg0012/tlg001/tlg0012.tlg001.perseus-eng3.xml")


if __name__ == "__main__":
    unittest.main()
