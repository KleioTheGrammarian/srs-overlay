"""Two editions side by side: how their words are matched (texts/collate.py), which editions there are and where they're
kept (texts/other_editions.py, importing/other_edition.py), and the window (ui/compare_window.py). Nothing is downloaded,
and nothing real is read or written.

Run with:  python -m unittest tests.test_compare -v

Small windows open while it runs."""
import os
import random
import re
import tempfile
import time
import tkinter as tk
import unittest
from unittest import mock

from scriptorium.core.store import Store
from scriptorium.importing import other_edition
from scriptorium.lang.same_word import alike
from scriptorium.texts import other_editions
from scriptorium.texts.collate import CITE, DIFFERS, GONE, LACKS, MARKS, Collation, align, with_speakers
from scriptorium.texts.other_editions import Listed, PastedEditions, listed
from scriptorium.ui import compare_window
from tests.test_places_window import App

ILIAD = [("1", "l", "μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος"), ("2", "l", "οὐλομένην, ἣ μυρί’ Ἀχαιοῖς ἄλγε’ ἔθηκε,"),
         ("3", "l", "πολλὰς δ’ ἰφθίμους ψυχὰς Ἄϊδι προΐαψεν"), ("4", "l", "ἡρώων, αὐτοὺς δὲ ἑλώρια τεῦχε κύνεσσιν"),
         ("5", "l", "οἰωνοῖσί τε πᾶσι, Διὸς δ’ ἐτελείετο βουλή,")]
OTHER = [("1", "l", "μῆνιν ἄειδε, θεά, Πηληϊάδεω Ἀχιλῆος"), ("2", "l", "οὐλομένην, ἣ μυρία Ἀχαιοῖς ἔθηκε,"),
         ("3", "l", "πολλὰς δ’ ἰφθίμους κεφαλὰς Ἄϊδι προΐαψεν"), ("3a", "l", "ἄνδρας ἀγαθοὺς καὶ καλούς"),
         ("4", "l", "ἡρώων, αὐτοὺς δὲ ἑλώρια τεῦχε κύνεσσιν"), ("5", "l", "οἰωνοῖσί τε δαῖτα, Διὸς δ’ ἐτελείετο βουλή,")]
WORDS = ("ἄνθρωπος λόγος πόλις ναῦς θεός ἀνήρ γυνή παῖς ὁδός ἔργον χείρ ἡμέρα νύξ ὕδωρ πῦρ γῆ οὐρανός ἥλιος θάλασσα "
         "ἵππος κύων λέων δένδρον οἶκος ξένος φίλος πόλεμος εἰρήνη νόμος δίκη").split()


def marked(cell) -> str:
    """What a cell shows, with {} round what differs, ~ round marks, and [] for what's lacking."""
    signs = {"": "%s", DIFFERS: "{%s}", MARKS: "~%s~", LACKS: "[]", CITE: "<%s>", GONE: "(%s)"}
    return "".join(signs[g] % t if "%s" in signs[g] else signs[g] for t, g in cell.pieces)


class AlignTest(unittest.TestCase):
    def test_it_matches_what_it_can(self):
        self.assertEqual(align("a b c d".split(), "a x c d".split()), [(0, 0, 1), (2, 2, 2)])
        self.assertEqual(align([], ["a"]), [])
        self.assertEqual(align("a b".split(), "a b".split()), [(0, 0, 2)])

    def test_a_long_text_with_changes(self):
        """What was changed is found, and nothing else, in a text too long to compare every word with every other."""
        rnd = random.Random(2)
        a = [rnd.choice(WORDS) + str(rnd.randrange(60)) for _ in range(9000)]
        changed = sorted(rnd.sample(range(5, 8990, 3), 300))
        b = list(a)
        for i in changed:
            b[i] = "ἄλλο"
        del b[7000:7100]
        same = align(a, b)
        got = {i + k for i, _, n in same for k in range(n)}
        self.assertTrue(all(a[i + k] == b[j + k] for i, j, n in same for k in range(n)))
        lost = set(range(9000)) - got - set(changed) - set(range(7000, 7100))
        self.assertEqual(lost, set())
        self.assertEqual([x for x in changed if x in got], [])

    def test_the_same_word(self):
        for a, b, same in (("ἀλλ’", "ἀλλὰ", True), ("ἀφ’", "ἀπὸ", True), ("ἐστί", "ἐστὶν", True), ("Amīcus", "amicus", True),
                           ("quom", "cum", True), ("quoiusque", "cuiusque", True), ("adpetens", "appetens", True),
                           ("inmūtāta", "immutata", True), ("Volgus", "vulgus", True), ("expecto", "exspectō", True),
                           ("suom", "suum", True), ("optinendas", "obtinendas", True), ("numquam", "nunquam", True),
                           ("maxumus", "maximus", True), ("sequuntur", "secuntur", True), ("contemptus", "contemtus", True),
                           ("contemptus", "contentus", False), ("excidit", "exscidit", False), ("exstinctus", "extinctus", True),
                           ("externa", "exsterna", False), ("quod", "quot", False),
                           ("omnis", "omnes", False), ("uti", "ut", False), ("vivos", "vivus", False), ("illum", "illim", False),
                           ("tundit", "tendit", False), ("adeo", "ideo", False),
                           ("δ’", "δὲ", True), ("δ’", "διὰ", False), ("uir", "vir", True), ("ὁ", "ὃς", False), ("’", "ἡ", False)):
            self.assertEqual(alike(a, b), same, (a, b))


class CollationTest(unittest.TestCase):
    def test_how_latin_is_spelled(self):
        """Two editions of Sallust: what's only their spelling is marked apart from what they read."""
        mine = [("1", "p", "Sed quom novom quoiusque ingenium per iram qua re sic vivos suom volgus adcedebat, aequom arduos.")]
        other = [("1", "p", "Sed cum novum cuiusque ingenium ad iram quare sic vivus suum vulgus accedebat, aequum arduos.")]
        c = Collation(mine, other, "la")
        self.assertEqual([(d.mine, d.other) for d in c.differences if not d.only_marks], [("per", "ad")])
        self.assertEqual(marked(c.rows[0].mine), "Sed ~quom~ ~novom~ ~quoiusque~ ingenium {per} iram ~qua~ ~re~ sic ~vivos~ ~suom~ "
                                                 "~volgus~ ~adcedebat~, ~aequom~ arduos.")
        c = Collation([("1", "p", "Is vivos vidit.")], [("1", "p", "Is vivus vidit.")], "la")         # an edition that has -um
        self.assertEqual([(d.mine, d.other, d.only_marks) for d in c.differences], [("vivos", "vivus", False)])

    def test_side_by_side(self):
        c = Collation(ILIAD, OTHER, "grc")
        self.assertEqual([(marked(r.mine), marked(r.other)) for r in c.rows], [
            ("μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος", "μῆνιν ἄειδε, θεά, Πηληϊάδεω Ἀχιλῆος"),
            ("οὐλομένην, ἣ ~μυρί’~ Ἀχαιοῖς {ἄλγε’} ἔθηκε,", "οὐλομένην, ἣ ~μυρία~ Ἀχαιοῖς [] ἔθηκε,"),
            ("πολλὰς δ’ ἰφθίμους {ψυχὰς} Ἄϊδι προΐαψεν", "πολλὰς δ’ ἰφθίμους {κεφαλὰς} Ἄϊδι προΐαψεν"),
            ("[]", "{ἄνδρας} {ἀγαθοὺς} {καὶ} {καλούς}"),
            ("ἡρώων, αὐτοὺς δὲ ἑλώρια τεῦχε κύνεσσιν", "ἡρώων, αὐτοὺς δὲ ἑλώρια τεῦχε κύνεσσιν"),
            ("οἰωνοῖσί τε {πᾶσι}, Διὸς δ’ ἐτελείετο βουλή,", "οἰωνοῖσί τε {δαῖτα}, Διὸς δ’ ἐτελείετο βουλή,")])
        self.assertEqual([(d.cite, d.mine, d.other, d.only_marks) for d in c.differences], [
            ("2", "μυρί’", "μυρία", True), ("2", "ἄλγε’", "", False), ("3", "ψυχὰς", "κεφαλὰς", False),
            ("3a", "", "ἄνδρας ἀγαθοὺς καὶ καλούς", False), ("5", "πᾶσι", "δαῖτα", False)])
        self.assertEqual((c.covers, c.first_row), ((0, 4), [0, 1, 2, 4, 5, 6]))

    def test_other_divisions(self):
        """The words are what counts, not where the other edition's paragraphs begin."""
        mine = [("1", "p", "Gallia est omnis divisa in partes tres."), ("2", "p", "Quarum unam incolunt Belgae.")]
        c = Collation(mine, [("1.1", "p", "Gallia est omnis"), ("1.2", "p", "divisa in partīs tres. Quarum unam incolunt"),
                             ("1.3", "p", "Belgae.")], "la")
        self.assertEqual([marked(r.other) for r in c.rows], ["Gallia est omnis <1.2 >divisa in {partīs} tres. ",
                                                             "Quarum unam incolunt <1.3 >Belgae."])
        self.assertEqual([(d.mine, d.other) for d in c.differences], [("partes", "partīs")])

    def test_words_that_run_together(self):
        c = Collation([("1", "p", "Quo minus petieruntque pacem impetrarent.")],
                      [("1", "p", "Quominus petierunt que pacem impetrarent.")], "la")
        self.assertTrue(c.differences and all(d.only_marks for d in c.differences))

    def test_an_old_way_to_write_an_apostrophe(self):
        """The first Perseus texts have a smooth breathing there."""
        c = Collation([("1", "p", "ἀλλ’ οὐδ’ ἐγὼ τοῦτ’ ἔφην")], [("1", "p", "ἀλλ\u0313 οὐδ\u0313 ἐγὼ τοῦτ\u0313 ἔφην")], "grc")
        self.assertEqual(c.differences, [])

    def test_only_a_part(self):
        mine = [(str(n), "p", " ".join(f"{w}{'αβγδεζηθικλμνξοπρστυφχψω'[n]}" for w in WORDS)) for n in range(20)]
        other = [("", "p", mine[8][2]), ("", "p", mine[9][2].replace("λόγοςκ", "μῦθος"))]
        c = Collation(mine, other, "grc")
        self.assertEqual((c.covers, c.words, c.same), ((8, 9), 60, 59))
        self.assertEqual([(d.cite, d.mine, d.other) for d in c.differences], [("9", "λόγοςκ", "μῦθος")])
        self.assertEqual([r.passage for r in c.rows if r.other.pieces], [8, 9], "and nothing is said to be missing elsewhere")

    def test_a_long_gap_is_no_reading(self):
        mine = [(str(n), "p", " ".join(f"{w}{'αβγδεζηθικ'[n]}" for w in WORDS)) for n in range(10)]
        c = Collation(mine, mine[:3] + mine[8:], "grc")
        self.assertEqual({g for r in c.rows[3:8] for _, g in r.mine.pieces} - {""}, {GONE})
        self.assertEqual(len(c.differences), 1)

    def test_another_text_altogether(self):
        c = Collation(ILIAD, [("1", "l", "ἄνδρα μοι ἔννεπε Μοῦσα πολύτροπον ὃς μάλα πολλὰ πλάγχθη ἐπεὶ Τροίης ἱερὸν πτολίεθρον")], "grc")
        self.assertLess(c.alike, compare_window.UNLIKE)
        mine = [(str(n), "l", " ".join(random.Random(n).choices(WORDS, k=9))) for n in range(90)]
        c = Collation(mine, [mine[0], *((str(n), "l", "ἄλλο τι ποίημα περὶ ἄλλων πραγμάτων γεγραμμένον") for n in range(90))], "grc")
        self.assertLess(c.alike, compare_window.UNLIKE, "though it begins with the same line")
        self.assertEqual(Collation(ILIAD, [], "grc").alike, 0)
        self.assertEqual(len(Collation(ILIAD, [], "grc").rows), 5)

    def test_every_word_is_shown_once(self):
        rnd = random.Random(7)
        mine = [(str(n), "l", " ".join(rnd.choice(WORDS) for _ in range(7))) for n in range(300)]
        other = []
        for cite, kind, text in mine:
            x = rnd.random()
            ws = [w for w in text.split() if rnd.random() > .05]
            if x < .05:
                other.append(("", "l", "ἄλλος στίχος ἐνθάδε κεῖται"))
            if x < .9 and ws:
                other.append(("", "l", " ".join(ws)))
        c = Collation(mine, other, "grc")
        shown = " ".join("".join(t for t, g in r.other.pieces if g not in (LACKS, CITE)) for r in c.rows)
        self.assertEqual(shown.split(), " ".join(t for _, _, t in other).split())
        self.assertEqual(" ".join(r.mine.text for r in c.rows if r.passage is not None).split(),
                         " ".join(t for _, _, t in mine).split())
        self.assertEqual(c.first_row, sorted(c.first_row))

    def test_who_speaks(self):
        mine = [("", "sp", "Κρέων"), ("1", "l", "οὐκ οἶσθα καὶ νῦν ὡς ἀνιαρῶς λέγεις;"), ("", "sp", "Φύλαξ"), ("2", "l", "ἐν τοῖσιν ὠσὶν ἢ ’πὶ τῇ ψυχῇ δάκνει;"),
                ("3", "l", "ὁ δρῶν σ’ ἀνιᾷ τὰς φρένας")]
        pasted = [("1", "l", "ΚΡ."), ("2", "l", "οὐκ οἶσθα καὶ νῦν ὡς ἀνιαρῶς λέγεις;"), ("3", "l", "ΦΥ. ἐν τοῖσιν ὠσὶν ἢ ’πὶ τῇ ψυχῇ δάκνει;"),
                  ("4", "l", "ΚΡ. ὁ δρῶν σ’ ἀνιᾷ τὰς φρένας")]
        other = with_speakers(pasted, mine)
        self.assertEqual([k for _, k, _ in other], ["sp", "l", "sp", "l", "sp", "l"])
        c = Collation(mine, other, "grc")
        self.assertEqual(c.differences, [])
        self.assertEqual([marked(r.other) for r in c.rows if r.kind == "sp"], ["ΚΡ.", "ΦΥ."])
        self.assertTrue(marked(c.rows[-1].other).startswith("<ΚΡ.  >ὁ δρῶν"), "one that yours doesn't have there")
        self.assertEqual(with_speakers(pasted, ILIAD), pasted, "in a text where nobody speaks, no line is a name")


TEI = """<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><titleStmt><title>Agamemnon</title></titleStmt>
<sourceDesc><biblStruct><monogr><editor>Weir Smyth, Herbert</editor><imprint><date>1926</date></imprint></monogr></biblStruct>
</sourceDesc></fileDesc></teiHeader><text><body><div type="edition" n="urn:cts:greekLit:tlg0085.tlg005.x-grc1">
<l n="1">θεοὺς μὲν αἰτῶ τῶνδ’ ἀπαλλαγὴν πόνων</l><l n="2">φρουρᾶς ἐτείας μῆκος, ἣν κοιμώμενος</l></div></body></text></TEI>"""


class EditionsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def test_the_list(self):
        its = listed("urn:cts:greekLit:tlg0085.tlg005", "urn:cts:greekLit:tlg0085.tlg005.perseus-grc2")
        self.assertEqual([(e.file, e.source) for e in its], [("tlg0085.tlg005.1st1K-grc1", "first1k")])
        self.assertEqual(listed("urn:cts:greekLit:tlg0085.tlg005", its[0].file), [], "not the one you have")
        every = [e for es in other_editions._the_list().values() for e in es]
        self.assertGreater(len(every), 100)
        self.assertTrue(all(re.fullmatch(r"[\w-]+\.[\w-]+\.[\w-]+", e.file) and e.source in other_edition.SOURCES and e.size > 3000
                            for e in every))

    def test_how_the_list_is_made(self):
        """maintenance/list_editions.py --others: the editions that the catalog didn't choose."""
        import contextlib
        import importlib.util
        import io
        import json
        import sqlite3
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "maintenance", "list_editions.py")
        spec = importlib.util.spec_from_file_location("list_editions", path)
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        library, out = os.path.join(self.dir, "library.db"), os.path.join(self.dir, "others.tsv")
        db = sqlite3.connect(library)
        db.execute("CREATE TABLE catalog (urn TEXT, edition TEXT)")
        db.executemany("INSERT INTO catalog VALUES (?, ?)", [("urn:cts:greekLit:tlg1.tlg1", "tlg1.tlg1.p-grc2"),
                                                             ("urn:cts:latinLit:phi1.phi1", "phi1.phi1.p-lat1")])
        db.commit()
        db.close()
        for name, its in (("canonical-greekLit", ("tlg1/tlg1/tlg1.tlg1.p-grc1", "tlg1/tlg1/tlg1.tlg1.p-grc2", "tlg1/tlg1/tlg1.tlg1.p-eng1",
                                                  "tlg2/tlg1/tlg2.tlg1.p-grc1")), ("First1KGreek", ("tlg1/tlg1/tlg1.tlg1.x-grc1",)),
                          ("canonical-latinLit", ("phi1/phi1/phi1.phi1.p-lat1",))):
            with open(os.path.join(self.dir, name + ".json"), "w", encoding="utf-8") as f:
                json.dump({"tree": [{"path": f"data/{x}.xml", "size": 9000} for x in its]
                           + [{"path": "data/tlg1/tlg1/tlg1.tlg1.y-grc9.xml", "size": 10}, {"path": "data"}]}, f)
        with contextlib.redirect_stdout(io.StringIO()):
            tool.others(library, self.dir, out)
        with open(out, encoding="utf-8") as f:
            self.assertEqual(f.read().splitlines()[1:], ["tlg1.tlg1.p-grc1\tgreekLit\t9000", "tlg1.tlg1.x-grc1\tfirst1k\t9000"])

    def test_one_is_downloaded_once(self):
        e = Listed("tlg0085.tlg005.1st1K-grc1", "first1k", 253000)
        self.assertEqual((other_edition.kept(e, self.dir), other_edition.whose(e, self.dir)), (False, ""))
        with mock.patch.object(other_edition, "fetch", return_value=TEI.encode()) as fetch:
            for _ in range(2):
                its = other_edition.get(e, self.dir, "grc")
                self.assertEqual(its[1], ("2", "l", "φρουρᾶς ἐτείας μῆκος, ἣν κοιμώμενος"))
        fetch.assert_called_once_with("https://raw.githubusercontent.com/OpenGreekAndLatin/First1KGreek/master/data/"
                                      "tlg0085/tlg005/tlg0085.tlg005.1st1K-grc1.xml")
        self.assertEqual(other_edition.whose(e, self.dir), "Herbert Weir Smyth, 1926")

    def test_nothing_is_kept_of_one_that_cant_be_read(self):
        e = Listed("tlg0085.tlg005.1st1K-grc1", "first1k", 253000)
        with mock.patch.object(other_edition, "fetch", return_value=b"<html>404"), self.assertRaises(Exception):
            other_edition.get(e, self.dir, "grc")
        self.assertFalse(other_edition.kept(e, self.dir))

    def test_pasted_ones(self):
        store = Store(os.path.join(self.dir, "cards.db"))
        its = PastedEditions(store)
        a, b = its.add("urn:x", " Page ", "ἄνδρα"), its.add("urn:x", "Allen", "μοι")
        its.add("urn:y", "Allen", "ἔννεπε")
        self.assertEqual([(e.name, e.text) for e in its.of("urn:x")], [("Page", "ἄνδρα"), ("Allen", "μοι")])
        its.remove(a.id)
        self.assertEqual(its.of("urn:x"), [b])
        store.db.close()


URN = "urn:cts:greekLit:tlg0085.tlg005"
LINES = [(str(n + 1), "l", " ".join(random.Random(n).choices(WORDS, k=6))) for n in range(120)]
LINES[0] = ("1", "l", "θεοὺς μὲν αἰτῶ τῶνδ’ ἀπαλλαγὴν πόνων")


class WindowTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = tk.Tk()
        self.root.withdraw()
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append(e)
        self.app = App(self.root, tmp.name, {URN: ("Aeschylus", "Agamemnon", LINES)})
        p = mock.patch.object(other_edition, "fetch", side_effect=OSError("no internet"))
        self.fetch = p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        w = getattr(self.app, "compare_window", None)
        if w is not None:
            w.close()
        self.app.close()
        self.root.destroy()
        self.assertEqual(self.errors, [])

    def open(self) -> compare_window.CompareWindow:
        return self.settle(compare_window.CompareWindow.show(self.app, URN))

    def settle(self, w):
        end = time.time() + 20
        while (w.its is None and not (w.message.winfo_manager() and "…" not in w.message.cget("text"))) and time.time() < end:
            self.root.update()
            time.sleep(0.01)
        self.root.update()
        return w

    def changed(self) -> str:
        """The text, as one might paste it, with three words changed and a line left out."""
        its = [t for _, _, t in LINES]
        for n in (10, 60, 100):
            its[n] = "ἕτερόν " + its[n].split(" ", 1)[1]
        del its[70]
        return "\n".join(its)

    def test_without_the_internet(self):
        w = self.open()
        self.assertIn("Couldn't get the other edition: no internet", w.message.cget("text"))
        self.assertTrue(w.again_btn.winfo_manager())
        self.fetch.side_effect, self.fetch.return_value = None, TEI.encode()
        w.again_btn.command()
        self.settle(w)
        self.assertEqual((w.its.covers, w.message.winfo_manager()), ((0, 0), ""), "it has one line of this made-up text")

    def test_another_text_altogether(self):
        w = self.open()
        w.pasted("Homer", "ἄνδρα μοι ἔννεπε Μοῦσα πολύτροπον ὃς μάλα πολλὰ πλάγχθη ἐπεὶ Τροίης ἱερὸν πτολίεθρον ἔπερσεν")
        self.settle(w)
        self.assertIn("doesn't look like another edition", w.message.cget("text"))
        w.step(1), w.turn(1), w.set_view(compare_window.LIST), w.toggle_marks()     # (nothing to go to)
        self.assertFalse(w.body.winfo_manager() or w.every.winfo_manager())

    def test_a_pasted_one(self):
        w = self.open()
        w.paste()
        d = next(x for x in w.top.winfo_children() if isinstance(x, tk.Toplevel))
        box, = [x for f in d.winfo_children() for x in f.winfo_children() if isinstance(x, tk.Text)]
        button, = [x for f in d.winfo_children() for x in f.winfo_children() if "text" in x.keys() and x.cget("text") == "Compare"]
        button.command()
        self.assertTrue(d.winfo_exists(), "nothing was pasted yet")
        box.insert("1.0", self.changed())
        button.command()
        self.assertFalse(d.winfo_exists())
        self.settle(w)
        self.assertEqual(w.pick.get(), "Another edition (pasted)", "it wasn't given a name")
        self.assertEqual(w.said.cget("text"), "4 differences in 720 words.")
        self.assertEqual(w.page, 0)
        w.step(1)
        self.assertIn("1 of 4.  11: yours has", w.which.cget("text"))
        self.assertIn("ἕτερόν", w.texts[1].get("11.0", "11.end"))
        self.assertTrue(w.texts[0].tag_ranges("lit") and w.texts[1].tag_ranges("lit"))
        w.step(1)
        self.assertEqual((w.page, self.app.store.setting("compare_picked") != "{}"), (1, True))
        w.step(1)
        self.assertIn("71: yours has", w.which.cget("text"))
        self.assertIn("the other nothing", w.which.cget("text"))
        w.set_view(compare_window.LIST)
        self.assertEqual(w.list.get("1.0", "end").count("ἕτερόν"), 3)
        w.step(1), w.step(1)
        self.assertIn("4 of 4", w.which.cget("text"))
        w.step(-1)
        self.assertIn("3 of 4", w.which.cget("text"))

    def test_a_part_opens_where_it_begins(self):
        """Prose, whose lines are higher or lower as the window's made wider."""
        its = [(f"1.{n + 1}", "p", " ".join(random.Random(n).choices(WORDS, k=20 + n % 30))) for n in range(80)]
        with self.app.library.db as db:
            db.execute("DELETE FROM passages")
            db.executemany("INSERT INTO passages (urn, seq, cite, kind, text, toks) VALUES (?, ?, ?, ?, ?, '[]')",
                           [(URN, n, *p) for n, p in enumerate(its)])
        w = self.open()
        n = w.pages[1][0] + 4
        w.pasted("A part", "\n\n".join(t for _, _, t in its[n:n + 3]))
        self.settle(w)
        w.top.geometry("800x600")
        for _ in range(25):
            self.root.update()
            time.sleep(0.02)
        self.assertEqual(w.page, 1)
        self.assertEqual([t.index("@0,4 linestart") for t in w.texts], ["5.0", "5.0"])
        w._scrolled(0, "0.0", "0.3")                    # (as if said before the lines were measured)
        self.root.update()
        self.assertEqual([t.index("@0,4 linestart") for t in w.texts], ["5.0", "5.0"])

    def test_both_are_scrolled_together(self):
        w = self.open()
        w.pasted("Page", self.changed())
        self.settle(w)
        w.top.geometry("800x400")
        end = time.time() + 20
        while (w._even is not None or w.top.winfo_width() != 800 or w.top_row is None) and time.time() < end:
            self.root.update()
            time.sleep(0.01)
        for col, do in ((0, lambda t: t.event_generate("<MouseWheel>", delta=-360)),
                        (1, lambda t: t.event_generate("<MouseWheel>", delta=-240)),
                        (1, lambda t: t.event_generate("<Next>")), (0, lambda t: w._scroll("moveto", "0.2")),
                        (0, lambda t: t.event_generate("<MouseWheel>", delta=120))):
            t, was = w.texts[col], w.texts[col].yview()[0]
            t.focus_force()
            self.root.update()
            do(t)
            self.root.update()
            here, other = t.yview()[0], w.texts[1 - col].yview()[0]
            self.assertNotEqual(here, was)
            self.assertAlmostEqual(here, other, delta=0.002)

    def test_the_rows_are_as_high_as_each_other(self):
        w = self.open()
        w.pasted("Page", self.changed())
        self.settle(w)
        w.top.geometry("620x500")
        for _ in range(12):
            self.root.update()
            time.sleep(0.02)
        w._evenly()
        for n in range(len(w.rows)):
            a, b = (w._height(t, n) for t in w.texts)
            self.assertEqual(a, b, n)

    def test_it_goes_with_the_reader(self):
        r = self.app.open_reader(URN)
        w = r.compare_editions()
        self.settle(w)
        w.pasted("Page", self.changed())
        self.settle(w)
        r.show_page(2)
        self.assertEqual(w.page, 2)
        self.assertEqual(w.texts[0].get("1.0", "1.end").split("\t")[1], LINES[r.pages[2][0]][0])
        w.turn(-1)
        self.assertEqual((w.page, r.page), (1, 2), "but not the other way")
        r.close()
        self.assertFalse(w.top.winfo_exists())

    def test_one_whose_file_names_no_editor(self):
        """As with Perseus's second Catiline."""
        w = self.open()
        with mock.patch.object(other_edition, "kept", return_value=True):
            self.assertEqual(w.name(w.entries[0]), "Editor not named (First Thousand Years of Greek, 1st1K-grc1)")
        self.assertEqual(w.name(w.entries[0]), "First Thousand Years of Greek, 1st1K-grc1")

    def test_removing_one(self):
        w = self.open()
        w.pasted("Page", self.changed())
        self.settle(w)
        self.assertEqual([w.name(e) for e in w.entries],
                         ["First Thousand Years of Greek, 1st1K-grc1", "Page (pasted)"])
        with mock.patch.object(compare_window.messagebox, "askyesno", return_value=False):
            w.remove()
        self.assertEqual(len(w.entries), 2)
        with mock.patch.object(compare_window.messagebox, "askyesno", return_value=True):
            w.remove()
        self.assertEqual(len(w.entries), 1)
        self.assertFalse(w.remove_btn.winfo_manager())


if __name__ == "__main__":
    unittest.main()
