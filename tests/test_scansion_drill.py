"""Scanning lines yourself: which lines are asked (scriptorium/texts/scansion_drill.py), why a syllable is long or short
(lang/scan_help.py), and the Practice page's Scansion tab. A small made-up library and cards, in a temporary folder.

Run with:  python -m unittest tests.test_scansion_drill -v

A small window opens while it runs, nearly see-through."""
import os
import random
import unittest
from types import SimpleNamespace as NS

from scriptorium.lang import latin_meter, meter, scan_help
from scriptorium.texts import scansion_drill
from scriptorium.texts.library import Library
from scriptorium.texts.scansion import text_metres
from scriptorium.texts.scansion_drill import FEET, MARK, Line, lines, sure
from scriptorium.ui import scansion_page
from tests import test_places_window
from tests.test_concordance import make_library
from tests.test_quotes_window import WindowTest

ILIAD, OVID, PROSE = "urn:cts:greekLit:tlg0012.tlg001", "urn:cts:latinLit:phi0959.phi001", "urn:cts:greekLit:tlg0059.tlg002"
HOMER = """μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος
οὐλομένην, ἣ μυρί’ Ἀχαιοῖς ἄλγε’ ἔθηκε,
πολλὰς δ’ ἰφθίμους ψυχὰς Ἄϊδι προΐαψεν
ἡρώων, αὐτοὺς δὲ ἑλώρια τεῦχε κύνεσσιν
οἰωνοῖσί τε πᾶσι, Διὸς δ’ ἐτελείετο βουλή,
ἐξ οὗ δὴ τὰ πρῶτα διαστήτην ἐρίσαντε
Ἀτρεΐδης τε ἄναξ ἀνδρῶν καὶ δῖος Ἀχιλλεύς.
Τίς τ’ ἄρ σφωε θεῶν ἔριδι ξυνέηκε μάχεσθαι;
Λητοῦς καὶ Διὸς υἱός· ὃ γὰρ βασιλῆϊ χολωθεὶς
νοῦσον ἀνὰ στρατὸν ὄρσε κακήν, ὀλέκοντο δὲ λαοί,""".split("\n")
AMORES = """Arma gravi numero violentaque bella parabam
edere, materia conveniente modis.
par erat inferior versus; risisse Cupido
dicitur atque unum surripuisse pedem.
“Quis tibi, saeve puer, dedit hoc in carmina iuris?
Pieridum vates, non tua turba sumus.""".split("\n")
TEXTS = {ILIAD: ("Homer", "Iliad", [(f"1.{n}", "l", x) for n, x in enumerate(HOMER, 1)]),
         OVID: ("Ovid", "Amores", [(f"1.1.{n}", "l", x) for n, x in enumerate(AMORES, 1)]),
         PROSE: ("Plato", "Apology", [("17a", "p", "ὅ τι μὲν ὑμεῖς πεπόνθατε οὐκ οἶδα.")])}


def scanned(text, lang, metre):
    metres = scan_help.SOUNDS[lang].metres
    return Line("", 0, "", lang, text, text, meter.scan(text, metres[metre]) if metres is meter.METRES
                else latin_meter.scan(text, metre))


class WhyTest(unittest.TestCase):
    def why(self, line, nth):
        return line.why(nth)

    def test_greek(self):
        line = scanned(HOMER[0], "grc", "hexameter")
        self.assertEqual(line.why(0), "“ῆ”: η is always long.")
        self.assertEqual(line.why(3), "“ει”: a diphthong, long.")
        self.assertEqual(line.why(4), "“ε”: ε is always short, and only one consonant follows.")
        self.assertIn("read as one long syllable", next(line.why(k) for k, s in enumerate(line.scansion.syllables)
                                                        if s.end - s.start == 2 and HOMER[0][s.start:s.end] == "εω"))
        self.assertEqual(line.why(len(line.scansion.syllables) - 1), "The last syllable of a line may be either.")
        line = scanned(HOMER[2], "grc", "hexameter")
        self.assertEqual(line.why(0), "Two consonants after “ο” (λλ) make it long.")
        self.assertIn("short", line.why([s.length for s in line.scansion.syllables].index("S")))

    def test_latin(self):
        text = "lītora, multum ille et terrīs iactātus et altō"
        line = scanned(text, "la", "hexameter")
        whys = {text[s.start:s.end] + str(s.start): line.why(k) for k, s in enumerate(line.scansion.syllables)}
        self.assertEqual(whys["ī1"], "“ī” is long in this word.")
        self.assertEqual(whys["i15"], "“u” before it isn't heard, as the next word begins with a vowel. Two consonants after "
                                      "“i” (ll) make it long.")
        self.assertIn("Two consonants after “e” (tt) make it long, though one is in the next word.", whys["e20"])
        self.assertEqual([text[a:b] for a, b in scan_help.unheard(text, "la", line.scansion)], ["um", "e"])

    def test_every_syllable_has_a_reason(self):
        for text in HOMER:
            line = scanned(text, "grc", "hexameter")
            for k in range(len(line.scansion.syllables)):
                self.assertRegex(line.why(k), r"^[“A-Z].*\.$")

    def test_a_place_that_may_be_either(self):
        text = "vivamus mea Lesbia atque amemus"
        line = scanned(text, "la", "hendecasyllable")
        self.assertTrue(line.right(len(line.scansion.syllables) - 1, "S") and line.right(len(line.scansion.syllables) - 1, "L"))
        free = scanned("ἄριστα πάντων, οὐδὲ πῆμ’ οὐδὲν τόδε.", "grc", "trimeter")
        self.assertIn(0, free.either, "nothing says how long its ἄ is, and it's in a free place")
        self.assertIn("either", free.why(0))

    def test_readings(self):
        """The cheapest of all the ways a line can be read is the one the scansion finds."""
        for text in HOMER:
            _, nuc = scan_help.SOUNDS["grc"].prepare(text)
            its = meter.readings(nuc, meter.HEXAMETER)
            sc = meter.scan(text, meter.HEXAMETER)
            best = min(its, key=its.get)
            self.assertAlmostEqual(its[best], sc.cost, msg=text)
            self.assertEqual("".join(x for _, x in best)[:-1], "".join(s.length for s in sc.syllables)[:-1])

    def test_shapes(self):
        self.assertIn("Six feet", scan_help.shape(meter.HEXAMETER))
        self.assertEqual(scan_help.shape(latin_meter.METRES["sapphic"]), "Always – ⏑ – × | – ⏑ ⏑ – | ⏑ – ×, where × may be either.")
        for metres in (meter.METRES, latin_meter.METRES):
            for metre in metres.values():
                self.assertIn("either", scan_help.shape(metre))


class PickingTest(unittest.TestCase):
    def test_a_line_there_is_doubt_about_is_never_asked(self):
        def ask(*texts, lang="grc"):
            rows = [(n, f"1.{n}", "l", t, []) for n, t in enumerate(texts)]
            metres = text_metres(rows, lang, True, {}, (0, len(rows)), {})
            return [sure(metres, i, lang) is not None for i in range(len(rows))]
        self.assertEqual(ask(*HOMER)[1:5], [True, False, True, True], "Ἄϊδι προΐαψεν takes some doing")
        broken = [HOMER[1].replace("μυρί’", "[μυρί’]"), HOMER[4], HOMER[3].replace("ἡρώων", "†ἡρώων"), *HOMER[5:]]
        self.assertEqual(ask(*broken)[:3], [False, True, False], "what an editor marked as doubtful")
        self.assertFalse(ask(*HOMER)[0], "Πηληϊάδεω needs two vowels read as one: not for practice")

    def test_a_line_that_two_metres_fit_is_never_asked(self):
        text = "regalemque domum. Dextra laevaque deorum"
        sc = latin_meter.scan(text, "hexameter")
        self.assertGreater(scan_help.margin(text, "la", sc), scansion_drill.MARGIN, "as a hexameter there's no doubt")
        self.assertLess(scan_help.margin(text, "la", sc, ["hexameter", "senarius"]), scansion_drill.MARGIN)


class PageTest(WindowTest):
    def setUp(self):
        super().setUp()
        self.app.close()
        folder = os.path.join(self.app.dir, "its")
        os.mkdir(folder)
        make_library(os.path.join(folder, "library.db"), TEXTS, [])
        self.app = test_places_window.App(self.root, folder, None)
        self.store = self.app.store

    def make(self, lang="grc", way=MARK, kinds=""):
        for key, value in (("scan_lang", lang), ("scan_way", way), ("scan_kinds", kinds)):
            self.store.set_setting(key, value)
        page = scansion_page.ScansionPage(NS(app=self.app, s=1.0, top=self.root, showing=lambda tab: True), self.root)
        page.frame.pack(fill="both", expand=True)
        page.refresh()
        self.addCleanup(page.close)
        self.wait(lambda: page.round.all_in, "it never stops looking for lines")
        self.root.update()
        return page

    def mark_all(self, page, wrong=()):
        """Mark the line as it scans, but for these syllables."""
        view = page.view
        for k, syl in enumerate(view.line.scansion.syllables):
            if k not in view.line.either:
                view.at = k
                view.put(syl.length if k not in wrong else {"L": "S", "S": "L"}[syl.length])

    def said(self, page):
        out = []

        def look(w):
            for x in w.winfo_children():
                if x.winfo_class() == "Label":
                    out.append(str(x.cget("text")))
                look(x)
        look(page.above)
        look(page.scroller.body)
        look(page.panel.body)
        return " | ".join(out)

    def test_marking(self):
        page = self.make()
        self.assertEqual({q.urn for q in page.round.left}, {ILIAD})
        self.assertIn("Homer · Iliad 1.", self.said(page))
        self.assertNotIn(page.check_btn, page.buttons.shown, "nothing to check yet")
        self.mark_all(page)
        self.assertIn(page.check_btn, page.buttons.shown)
        page.enter()
        self.assertIn("That's right.", self.said(page))
        first = page.view.line
        page.enter()
        self.assertIsNot(page.view.line, first)
        self.assertEqual(page.round.done, 1)
        self.mark_all(page, wrong=(0, 2))
        page.enter()
        self.assertIn("2 syllables wrong.", self.said(page))
        line = page.view.line
        self.assertIn(line.why(2), self.said(page))
        page.view.click(3)
        self.assertIn(line.why(3), page.told.cget("text"))
        self.assertEqual(page.view.marks[0], "S", "the answer stays as it was")
        page.enter()
        self.assertIn(line, page.round.left, "it comes back")
        self.assertEqual(self.errors, [])

    def test_the_mouse_and_the_keys(self):
        page = self.make()
        view = page.view
        k = view.at
        view.click(k)
        self.assertEqual(view.marks[k], "L")
        view.click(k)
        self.assertEqual(view.marks[k], "S")
        view.put("L")
        self.assertEqual((view.marks[k], view.at > k), ("L", True))
        view.back()
        self.assertEqual((view.marks[k], view.at), ("", k), "Backspace takes the last one back")
        last = len(view.marks) - 1
        view.click(last)
        self.assertEqual(view.marks[last], "", "the last syllable needs no mark")
        page.check()
        self.assertIn("How it scans:", self.said(page))
        self.assertFalse(page.marked, "it was shown, not known")
        self.assertEqual(self.errors, [])

    def test_the_feet(self):
        page = self.make(way=FEET)
        view, line = page.view, page.view.line
        self.assertEqual(len(view.feet), 5)
        for i in line.feet[:-1]:
            view.put_foot(line.foot(i))
        self.assertNotIn(page.check_btn, page.buttons.shown)
        view.put_foot({"LL": "LSS", "LSS": "LL"}[line.foot(4)])
        self.assertIn("1 fewer syllable", page.told.cget("text").replace("syllables", "syllable"))
        page.enter()
        self.assertIn("1 foot wrong.", self.said(page))
        self.assertIn("Foot 5 is – ⏑ ⏑:", self.said(page))
        page.enter()
        view, line = page.view, page.view.line
        for i in line.feet:
            view.put_foot(line.foot(i))
        self.assertEqual((page.told.cget("text"), view.left_over()), ("", 0))
        page.enter()
        self.assertIn("That's right.", self.said(page))

    def test_the_metres(self):
        page = self.make(lang="la", kinds="pentameter")
        self.assertTrue(page.round.there)
        self.assertEqual({x.scansion.metre.name for x in page.round.left}, {"Elegiac pentameter"})
        page.toggle_kind("iambic")
        page.toggle_kind("pentameter")
        self.wait(lambda: page.round.all_in, "it never stops looking")
        self.assertIn("no lines in this metre", self.said(page))
        page.choose_way(FEET)                                   # (a senarius isn't asked for its feet: every metre that is)
        self.wait(lambda: page.round.all_in, "it never stops looking")
        self.assertEqual({x.kind for x in page.round.left}, {"hexameter", "pentameter"})
        self.assertEqual(self.store.setting("scan_kinds"), "iambic", "but it's still chosen for the other way")

    def test_no_verse(self):
        self.app.library.db.execute("DELETE FROM passages WHERE kind = 'l'")
        self.app.library.db.commit()
        page = self.make()
        self.assertIn("no Greek verse among your texts", self.said(page))
        self.assertEqual(self.errors, [])

    def test_a_round_to_the_end(self):
        page = self.make()
        while page.round.question is not None:
            self.mark_all(page)
            page.enter()
            page.enter()
        self.assertIn(f"You scanned all {page.round.there} lines right the first time.", self.said(page))
        self.assertIn(page.again_btn, page.buttons.shown)

    def test_open_in_text(self):
        page = self.make()
        self.mark_all(page)
        page.enter()
        line = page.view.line
        page.open_in_text()
        r = self.app.readers[ILIAD]
        self.assertEqual(self.app.opened, [ILIAD])
        self.assertIsNotNone(r.sel)
        self.assertTrue(line.text.startswith(r.sel["form"]))


class LinesTest(unittest.TestCase):
    def test_they_can_be_found_twice(self):
        """The same lines with the same luck, none twice, and none from prose."""
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "library.db")
            make_library(path, TEXTS, [])
            lib = Library(path)
            try:
                its = [[(x.urn, x.seq) for x in lines(path, "grc", set(), MARK, lib.lemmas(), lib.morphs(), 6,
                                                      rng=random.Random(3))] for _ in range(2)]
            finally:
                lib.db.close()
        self.assertEqual(its[0], its[1])
        self.assertEqual(len(set(its[0])), len(its[0]))
        self.assertEqual({u for u, _ in its[0]}, {ILIAD})


if __name__ == "__main__":
    unittest.main()
