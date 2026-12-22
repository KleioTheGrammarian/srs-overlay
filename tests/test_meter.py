"""Scansion (lang/meter.py, lang/latin_meter.py) and which metre a text is in (texts/scansion.py), on lines
every textbook scans.

Run with:  python -m unittest tests.test_meter -v
"""
import unittest

from scriptorium.lang import latin_meter, meter
from scriptorium.texts.scansion import text_metres

D, S = "– ⏑ ⏑", "– –"                               # a dactyl, a spondee
I, J = "⏑ – ⏑ –", "– – ⏑ –"                         # an iambic metron, with a short or a long first syllable


def hexameter(feet: str) -> str:
    return " | ".join({"D": D, "S": S}[f] for f in feet)


ILIAD = {
    "μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος": "DDSDDS",
    "οὐλομένην, ἣ μυρί’ Ἀχαιοῖς ἄλγε’ ἔθηκε,": "DSDSDS",
    "πολλὰς δ’ ἰφθίμους ψυχὰς Ἄϊδι προΐαψεν": "SSSDDS",
    "ἡρώων, αὐτοὺς δὲ ἑλώρια τεῦχε κύνεσσιν": "SSDDDS",
    "οἰωνοῖσί τε πᾶσι, Διὸς δ’ ἐτελείετο βουλή,": "SDDDDS",
    "ἐξ οὗ δὴ τὰ πρῶτα διαστήτην ἐρίσαντε": "SSDSDS",
    "Ἀτρεΐδης τε ἄναξ ἀνδρῶν καὶ δῖος Ἀχιλλεύς.": "DDSSDS",
}
MEDEA = {
    "εἴθ’ ὤφελ’ Ἀργοῦς μὴ διαπτάσθαι σκάφος": [J, J, J],
    "μηδ’ ἐν νάπαισι Πηλίου πεσεῖν ποτε": [J, I, I],
    "τμηθεῖσα πεύκη, μηδ’ ἐρετμῶσαι χέρας": [J, J, J],
}
AENEID = {
    "Arma virumque cano, Troiae qui primus ab oris": "DDSSDS",
    "litora, multum ille et terris iactatus et alto": "DSSSDS",
    "vi superum saevae memorem Iunonis ob iram;": "DSDSDS",
}
CATULLUS = ["Vivamus mea Lesbia, atque amemus,", "rumoresque senum severiorum", "omnes unius aestimemus assis!",
            "soles occidere et redire possunt:"]
HENDECASYLLABLE = "– – | – ⏑ ⏑ – | ⏑ – ⏑ – –"


def passages(*parts):
    """What a reader has of a text: (id, cite, kind, text, words)"""
    return [(i, cite, kind, text, []) for i, (cite, kind, text) in enumerate(parts)]


class GreekTest(unittest.TestCase):
    def test_hexameters(self):
        self.assertEqual(meter.detect(list(ILIAD)), ["hexameter"])
        for line, feet in ILIAD.items():
            self.assertEqual(meter.scan_line(line, ["hexameter"]).pattern(), hexameter(feet), line)

    def test_trimeters(self):
        self.assertEqual(meter.detect(list(MEDEA)), ["trimeter"])
        for line, metra in MEDEA.items():
            self.assertEqual(meter.scan_line(line, ["trimeter"]).pattern(), " | ".join(metra), line)

    def test_syllables_are_where_they_are_in_the_line(self):
        line = next(iter(ILIAD))
        vowels = [line[s.start:s.end] for s in meter.scan_line(line, ["hexameter"]).syllables]
        self.assertEqual(vowels[:7], ["ῆ", "ι", "ἄ", "ει", "ε", "ε", "ὰ"])

    def test_a_capitals_iota_is_one_syllable_with_it_in_hades_but_not_in_homer(self):
        self.assertEqual([n.nature for n in meter.nuclei_of(meter.letters_of("Ἅιδης"))], [meter.LONG] * 2)
        self.assertEqual(len(meter.nuclei_of(meter.letters_of("Ἀίδης"))), 3)

    def test_the_caesura(self):
        """Not before a word that belongs to the one before it, if there's a better place after it (Iliad 1)."""
        for line in ("μῆνιν ἄειδε θεὰ ‖ Πηληϊάδεω Ἀχιλῆος",
                     "ἡρώων, αὐτοὺς δὲ ‖ ἑλώρια τεῦχε κύνεσσιν",
                     "Ἀτρεΐδης τε ἄναξ ‖ ἀνδρῶν καὶ δῖος Ἀχιλλεύς.",
                     "ὡς δὴ τοῦδ’ ἕνεκά σφιν ‖ ἑκηβόλος ἄλγεα τεύχει,",
                     "ἀνστήτην, λῦσαν δ’ ‖ ἀγορὴν παρὰ νηυσὶν Ἀχαιῶν·",      # δ’ has no syllable of its own
                     "πρὸς Τρώων· τῶν οὔ τι ‖ μετατρέπῃ οὐδ’ ἀλεγίζεις·"):
            before, after = line.split(" ‖ ")
            whole = f"{before} {after}"
            self.assertEqual(whole[:meter.scan_line(whole, ["hexameter"]).caesura], before)
        line = "εἴθ’ ὤφελ’ Ἀργοῦς μὴ διαπτάσθαι σκάφος"
        self.assertEqual(line[:meter.scan_line(line, ["trimeter"]).caesura], "εἴθ’ ὤφελ’ Ἀργοῦς")

    def test_prose_and_broken_lines_do_not_scan(self):
        self.assertEqual(meter.detect(["ὅτι μὲν ὑμεῖς, ὦ ἄνδρες Ἀθηναῖοι, πεπόνθατε ὑπὸ τῶν ἐμῶν κατηγόρων"] * 5), [])
        self.assertIsNone(meter.scan_line("μῆνιν ἄειδε", ["hexameter"]))
        self.assertEqual(meter.detect([]), [])


class LatinTest(unittest.TestCase):
    def test_hexameters(self):
        self.assertEqual(latin_meter.detect(list(AENEID)), ["hexameter"])
        for line, feet in AENEID.items():
            self.assertEqual(latin_meter.scan_line(line, ["hexameter"]).pattern(), hexameter(feet), line)

    def test_hendecasyllables(self):
        self.assertEqual(latin_meter.detect(CATULLUS), ["hendecasyllable"])
        for line in CATULLUS:
            self.assertEqual(latin_meter.scan_line(line, ["hendecasyllable"]).pattern(), HENDECASYLLABLE, line)

    def test_long_vowels_come_from_the_headword(self):
        marked = latin_meter.mark_line("sola venit", [(0, 4, "sōlus"), (5, 10, "veniō")])
        self.assertEqual(marked, "sōla venit")                          # the headword shows it, and the place stays

    def test_prose_does_not_scan(self):
        self.assertEqual(latin_meter.detect(["Gallia est omnis divisa in partes tres quarum unam incolunt Belgae"] * 5),
                         [])


class TextMetresTest(unittest.TestCase):
    def test_a_greek_text_has_one_metre(self):
        ps = passages(("", "h", "ΡΑΨΩΙΔΙΑ Α"), *((f"1.{n}", "l", l) for n, l in enumerate(ILIAD, 1)))
        m = text_metres(ps, "grc", True, {}, (0, len(ps)))
        self.assertTrue(m)
        self.assertEqual(m.describe((0, len(ps))), "Dactylic hexameter")
        self.assertEqual(m.scan(1, ps[1][3]).pattern(), hexameter("DDSDDS"))
        self.assertIs(m.scan(1, ps[1][3]), m.scan(1, ps[1][3]))         # worked out once

    def test_a_latin_text_changes_metre_from_poem_to_poem(self):
        ps = passages(*((f"5.{n}", "l", l) for n, l in enumerate(CATULLUS, 1)),
                      *((f"62.{n}", "l", l) for n, l in enumerate(AENEID, 1)))
        m = text_metres(ps, "la", True, {}, (0, 4))
        self.assertEqual(m.describe((0, 4)), "Hendecasyllables")
        self.assertEqual(m.describe((4, 7)), "Dactylic hexameter")
        self.assertEqual(m.describe((0, 7)), "Hendecasyllables · Dactylic hexameter")
        self.assertEqual(m.scan(0, ps[0][3]).pattern(), HENDECASYLLABLE)
        self.assertEqual(m.scan(4, ps[4][3]).pattern(), hexameter("DDSSDS"))

    def test_prose_has_none(self):
        ps = passages(("17a", "p", "ὅτι μὲν ὑμεῖς, ὦ ἄνδρες Ἀθηναῖοι, πεπόνθατε"))
        self.assertFalse(text_metres(ps, "grc", False, {}, (0, 1)))
        self.assertFalse(text_metres(ps, "la", False, {}, (0, 1)))


if __name__ == "__main__":
    unittest.main()
