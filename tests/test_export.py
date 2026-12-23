"""Exporting a text with its headwords and parses (texts/export.py), and the window for it. Small made-up libraries in a
temporary folder.

Run with:  python -m unittest tests.test_export -v

A small window opens while it runs, nearly see-through."""
import csv
import os
import threading
import unittest
import xml.etree.ElementTree as ET
import zipfile
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.lang.languages import match_key
from scriptorium.texts import export
from scriptorium.texts.parsed import Fixes
from scriptorium.ui import library_page, text_export_dialog
from tests.test_quotes_window import APOLOGY, WindowTest
from tests.test_search import CAESAR, HOMER, PLATO, WORDS, Base

ABOUT = export.About(PLATO, "Plato", "Republic", "perseus-grc2", "Perseus", "OdyCy")
CELL = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def cells(path: str, sheet: int = 1) -> list[list[str]]:
    """What a spreadsheet's sheet says."""
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            ET.fromstring(z.read(name))                         # (every part of it can be read)
        root = ET.fromstring(z.read(f"xl/worksheets/sheet{sheet}.xml"))
    return [["".join(c.itertext()) for c in row] for row in root.iter(f"{CELL}row")]


class ExportTest(Base):
    def export(self, urn=PLATO, ending=".conllu", lang="grc", fixes=Fixes(), span=None):
        path = os.path.join(os.path.dirname(self.path), f"out{ending}")
        its = export.sentences(self.path, urn, self.parsed(lang, fixes), span)
        export.write(path, ending, its, lang, ABOUT, lambda w: "word, <speech> & \x01reason" if w == "λόγος" else "")
        return path

    def lines(self, **kw) -> list[str]:
        with open(self.export(**kw), encoding="utf-8", newline="") as f:
            return f.read().split("\n")

    def test_conllu(self):
        got = self.lines()
        self.assertEqual(got[:6], ["# newdoc id = " + PLATO, "# author = Plato", "# title = Republic", "# edition = perseus-grc2",
                                   "# source = Perseus", "# annotation = OdyCy, with corrections by hand"])
        self.assertEqual(got[6:13], [
            "# sent_id = tlg0059.tlg030-1", "# text = ὁ λόγος καλός.",
            "1\tὁ\tὁ\tDET\t_\tCase=Nom|Gender=Masc|Number=Sing\t_\t_\t_\tRef=327a",
            "2\tλόγος\tλόγος\tNOUN\t_\tCase=Nom|Gender=Masc|Number=Sing\t_\t_\t_\tRef=327a",
            "3\tκαλός\tκαλός\tNOUN\t_\t_\t_\t_\t_\tRef=327a|SpaceAfter=No", "4\t.\t.\tPUNCT\t_\t_\t_\t_\t_\tRef=327a", ""])
        self.assertEqual(sum(x.startswith("# sent_id") for x in got), 7)
        self.assertNotIn("ΠΟΛΙΤΕΙΑ", "\n".join(got))                        # a heading's no sentence

    def test_a_sentence_over_two_lines_and_a_mark_before_a_word(self):
        got = self.lines(urn=HOMER)
        self.assertIn("# text = μῆνιν μὴ θεὰ λέγῃ, ἣ λόγον ἔθηκε.", got)
        self.assertEqual([x.split("\t")[9] for x in got if x.startswith(("3\t", "4\t"))][:2], ["Ref=1.1", "Ref=1.2|SpaceAfter=No"])

    def test_words_written_as_one_and_marks_of_length(self):
        its = [export.Sentence("arma virumque «cano»", [
            export.Word("1", "arma", "arma", "NOUN", "", False, True), export.Word("1", "virum", "vir", "NOUN", "", False, True),
            export.Word("1", "que", "que", "CCONJ", "", True, True), export.Word("1", "«", "«", "PUNCT", "", False, False),
            export.Word("1", "cano", "canō", "VERB", "", True, True), export.Word("1", "»", "»", "PUNCT", "", True, False)])]
        rows = [x.rstrip("\n").split("\t") for x in export.conllu(iter(its), ABOUT) if x[0].isdigit()]
        self.assertEqual([(r[0], r[1], r[2], r[9]) for r in rows], [
            ("1", "arma", "arma", "Ref=1"), ("2-3", "virumque", "_", "_"), ("2", "virum", "vir", "Ref=1"), ("3", "que", "que", "Ref=1"),
            ("4", "«", "«", "Ref=1|SpaceAfter=No"), ("5", "cano", "cano", "Ref=1|SpaceAfter=No"), ("6", "»", "»", "Ref=1")])
        self.assertEqual({len(r) for r in rows}, {10})

    def test_tables(self):
        path = self.export(ending=".csv")
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[0], ["Place", "Sentence", "Word", "Headword", "Meaning", "Part of speech", "Parse", "Case", "Number", "Gender",
                                   "Person", "Tense", "Mood", "Voice", "Degree", "You corrected"])
        self.assertEqual(rows[2], ["327a", "1", "λόγος", "λόγος", "word, <speech> & \x01reason", "noun", "nominative masculine singular",
                                   "nominative", "singular", "masculine", "", "", "", "", "", ""])
        told = next(r for r in rows if r[2] == "ἐλέχθη")
        self.assertEqual(told[6:15], ["aorist indicative passive 3rd singular", "", "singular", "", "3rd", "aorist", "indicative", "passive", ""])
        sheet = cells(self.export(ending=".xlsx"))
        self.assertEqual([[x.replace("\x01", "") for x in r] for r in rows], sheet)
        self.assertEqual(cells(self.export(ending=".xlsx"), 2)[0], ["Text", "Plato, Republic"])
        self.assertEqual(cells(self.export(CAESAR, ".xlsx", "la"))[2][:4], ["1.1.1", "1", "ut", "ut"])

    def test_your_corrections_and_a_part(self):
        feats = WORDS["λόγος"][2]
        genitive = "Case=Gen|Gender=Masc|Number=Sing"
        fixes = Fixes({}, {(PLATO, 2, 0): ("οὔ", "ADV")}, {(match_key("λόγος"),) * 2 + ("NOUN", feats): ("NOUN", genitive)}, {})
        rows = cells(self.export(ending=".xlsx", fixes=fixes, span=(2, 2)))
        self.assertEqual({r[0] for r in rows[1:]}, {"327b"})
        self.assertEqual([(r[2], r[3], r[-1]) for r in rows[1:3]], [("ἐλέχθη", "λέγω", ""), ("λόγος", "λόγος", "parse")])
        self.assertEqual(rows[2][7], "genitive")
        whole = cells(self.export(ending=".xlsx", fixes=fixes))
        self.assertIn(("οὐκ", "οὔ", "headword"), [(r[2], r[3], r[-1]) for r in whole])

    def test_a_file_is_whole_or_not_there(self):
        path = self.export(ending=".csv")
        size, stop = os.path.getsize(path), threading.Event()

        def broken():
            yield export.Sentence("a", [])
            raise OSError("the disk is full")
        with self.assertRaises(OSError):
            export.write(path, ".csv", broken(), "grc", ABOUT, str)
        stop.set()
        export.write(path, ".csv", iter([]), "grc", ABOUT, str, stop)
        self.assertEqual((os.path.getsize(path), sorted(x for x in os.listdir(os.path.dirname(path)) if "out" in x)), (size, ["out.csv"]))
        self.assertEqual(list(export.sentences(self.path, PLATO, self.parsed("grc"), stop=stop)), [])


class ExportDialogTest(WindowTest):
    def setUp(self):
        super().setUp()
        for name in ("style_window", "bring_forward"):
            p = mock.patch.object(text_export_dialog, name, lambda top, *a: top.attributes("-alpha", 0.02))
            p.start()
            self.addCleanup(p.stop)
        self.told = []
        box = NS(showinfo=lambda t, text, **k: self.told.append(text), showerror=lambda t, text, **k: self.told.append(text))
        p = mock.patch.object(text_export_dialog, "messagebox", box)
        p.start()
        self.addCleanup(p.stop)
        self.page = library_page.LibraryPage(NS(app=self.app, s=1.0, top=self.root, page="library", pages={}), self.root)
        self.page.refresh()
        self.page.details.show(APOLOGY)

    def save(self, d, path):
        with mock.patch.object(text_export_dialog, "filedialog", NS(asksaveasfilename=lambda **k: path)):
            d.save()
            self.wait(lambda: d.done.is_set() or not path, "it never saves")

    def test_saving_one(self):
        d = self.page.export_text()
        self.assertEqual(d.file_name(), "Apology.xlsx")
        self.save(d, "")                                                # Cancel in the window for choosing a place
        self.assertEqual(d.save_btn.cget("text"), "Save as…")
        path = os.path.join(self.app.dir, "Apology.xlsx")
        self.save(d, path)
        self.assertEqual([r[2] for r in cells(path)[1:4]], ["ὁ", "λόγος", "ἐστὶ"])
        self.assertIn("is saved in Apology.xlsx", self.told[0])
        self.assertFalse(d.top.winfo_exists())

    def test_where_it_cannot_be_saved(self):
        d = self.page.export_text()
        d.ending.set(".conllu")
        self.save(d, os.path.join(self.app.dir, "nowhere", "x.conllu"))
        self.assertIn("couldn't be saved there", self.told[0])
        self.assertTrue(d.top.winfo_exists())
        d.close()


if __name__ == "__main__":
    unittest.main()
