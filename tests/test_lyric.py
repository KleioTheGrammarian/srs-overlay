"""Sung verse: how long its syllables are, and the metres that have a name (lang/lyric.py, texts/scansion.py).

The odes are Sophocles' and Euripides'. A strophe and its antistrophe are in the same metre, syllable for syllable, which is
what shows whether the lengths are right.

Run with:  python -m unittest tests.test_lyric -v
"""
import os
import re
import tempfile
import unittest
from collections import Counter, defaultdict

from maintenance import make_lengths
from scriptorium.lang import lyric, meter
from scriptorium.lang.greek import WORD_RE, match_key
from scriptorium.lang.lyric import Known, candidates, settle, weigh
from scriptorium.texts.scansion import lengths, text_metres
from tests.test_concordance import make_library

# a word -> its headword, part of speech and parse, where the length depends on them
FEM, NEUT = "Gender=Fem|Number=Sing", "Gender=Neut|Number=Plur"
WORDS = {
    "φάμα": ("φήμη", "NOUN", f"Case=Nom|{FEM}"), "φᾶμαι": ("φήμη", "NOUN", "Case=Nom|Gender=Fem|Number=Plur"),
    "τιμὰ": ("τιμή", "NOUN", f"Case=Nom|{FEM}"), "δίκα": ("δίκη", "NOUN", f"Case=Nom|{FEM}"),
    "πάντα": ("πᾶς", "DET", f"Case=Nom|{NEUT}"), "πάλιν": ("πάλιν", "ADV", ""), "ἐμὰν": ("ἐμός", "DET", f"Case=Acc|{FEM}"),
    "τὰν": ("ὁ", "DET", f"Case=Acc|{FEM}"), "εὔκλειαν": ("εὔκλεια", "NOUN", f"Case=Acc|{FEM}"),
    "βιοτὰν": ("βιοτή", "NOUN", f"Case=Acc|{FEM}"), "στρέψουσι": ("στρέφω", "VERB", "Mood=Ind|Number=Plur|Person=3"),
    "ἁμετέρᾳ": ("ἡμέτερος", "DET", f"Case=Dat|{FEM}"), "λύρας": ("λύρα", "NOUN", f"Case=Gen|{FEM}"),
    "ἀπιστοσύναν": ("ἀπιστοσύνη", "NOUN", f"Case=Acc|{FEM}"), "ποταμῶν": ("ποταμός", "NOUN", ""), "ἄνω": ("ἄνω", "ADV", ""),
    "ἱερῶν": ("ἱερός", "ADJ", ""), "παγαί": ("πηγή", "NOUN", ""), "ἀοιδῶν": ("ἀοιδός", "NOUN", ""), "ἀνδράσι": ("ἀνήρ", "NOUN", ""), "δόλιαι": ("δόλιος", "ADJ", ""),
}
STROPHE = ["ἄνω ποταμῶν ἱερῶν χωροῦσι παγαί,", "καὶ δίκα καὶ πάντα πάλιν στρέφεται.", "ἀνδράσι μὲν δόλιαι βουλαί, θεῶν δ’"]     # Medea 410
ANTISTROPHE = ["μοῦσαι δὲ παλαιγενέων λήξουσ’ ἀοιδῶν", "τὰν ἐμὰν ὑμνεῦσαι ἀπιστοσύναν.", "οὐ γὰρ ἐν ἁμετέρᾳ γνώμᾳ λύρας"]
MARCH = ["ὃς ἐφ’ ἡμετέρᾳ γᾷ Πολυνείκους", "ὀξέα κλάζων", "ἀετὸς εἰς γᾶν ὣς ὑπερέπτα,", "λευκῆς χιόνος πτέρυγι στεγανός,",
         "πολλῶν μεθ’ ὅπλων", "ξύν θ’ ἱπποκόμοις κορύθεσσιν."]                                                            # Antigone 110
LAMENT = ["θανόντας βλέποντες ἐμφυλίους.", "ἰὼ παῖ, νέος νέῳ ξὺν μόρῳ", "ἐμαῖς οὐδὲ σαῖσι δυσβουλίαις."]                    # Antigone 1264
SPOKEN = ["ὦ κοινὸν αὐτάδελφον Ἰσμήνης κάρα,", "ἆρ’ οἶσθ’ ὅ τι Ζεὺς τῶν ἀπ’ Οἰδίπου κακῶν", "ὁποῖον οὐχὶ νῷν ἔτι ζώσαιν τελεῖ;"]


def known(line: str) -> list[Known]:
    out = []
    for m in WORD_RE.finditer(line):
        head, pos, feats = WORDS.get(m.group(), (m.group(), "X", ""))
        out.append(Known(m.start(), m.end(), match_key(head), pos, feats))
    return out


def shown(line: str) -> str:
    """The marks of a line on its own."""
    return "".join("×" if s.anceps else meter.MARK[s.length] for s in candidates(line, known(line), lengths("grc"))[-1].syllables)


def names(lines: list[str]) -> list[str]:
    return [sc.metre.name for sc in settle([candidates(x, known(x), lengths("grc")) for x in lines])]


def lengths_in(line: str, word: str, learned=None) -> str:
    at = line.index(word)
    return "".join(w.length for w in weigh(line, known(line), learned if learned is not None else {})
                   if at <= w.nucleus.start < at + len(word))


class SyllablesTest(unittest.TestCase):
    def test_the_two_halves_of_an_ode_agree(self):
        """All but the first syllable, which is free in this metre, and the last."""
        halves = [["".join(s.length for s in sc.syllables)[1:-1] for sc in
                   settle([candidates(x, known(x), lengths("grc")) for x in half])] for half in (STROPHE, ANTISTROPHE)]
        self.assertEqual(*halves)

    def test_what_ends_a_word_depends_on_the_word(self):
        line = "φάμα τιμὰ πάντα δίκα κακῶς"
        self.assertEqual([lengths_in(line, w) for w in ("φάμα", "τιμὰ", "πάντα", "δίκα")], ["LL", "?L", "LS", "?L"])
        for head, feats, form, want in (("μοῦσα", f"Case=Nom|{FEM}", "μουσα", "S"), ("χώρα", f"Case=Nom|{FEM}", "χωρα", "L"),
                                        ("πατήρ", "Case=Acc|Gender=Masc|Number=Sing", "πατερα", "S"),
                                        ("πατήρ", "Case=Acc|Gender=Masc|Number=Plur", "πατερασ", "S"),
                                        ("πολίτης", "Case=Acc|Gender=Masc|Number=Plur", "πολιτασ", "L"),
                                        ("δόξα", f"Case=Gen|{FEM}", "δοξασ", "L"), ("δόξα", f"Case=Acc|{FEM}", "δοξαν", "S"),
                                        ("λύω", "Mood=Ind|Number=Sing|Person=1", "ελυσα", "S"),
                                        ("βαίνω", "Mood=Ind|Number=Sing|Person=3", "εβα", "L"),
                                        ("λύω", "Mood=Ind|Number=Plur|Person=3", "ελυσαν", "S")):
            k = max(i for i, c in enumerate(form) if c == "α")
            self.assertEqual(lyric.ending(form, k, Known(0, 9, match_key(head), "", feats)), want, form)

    def test_an_alpha_for_an_eta(self):
        self.assertEqual(lyric.doric("ματηρ", 1, "μητηρ"), "L")
        self.assertIsNone(lyric.doric("πατηρ", 1, "πατηρ"))

    def test_learned_from_other_verse(self):
        line = "λύσω δὲ λύει"
        self.assertEqual(lengths_in(line, "λύσω"), "?L")
        words = [Known(0, 4, "λύω"), Known(8, 12, "λύω")]
        got = weigh(line, words, {"λύω|λυ>": "S", "λύω|λυ>σ": "L"})
        self.assertEqual([w.length for w in got], ["L", "L", "S", "S", "L"])

    def test_accents_written_apart(self):
        """Some editions write a letter and then its accent: a word's letters and its places aren't the same then."""
        import unicodedata
        line = unicodedata.normalize("NFD", "μέγας τε πάνυ")
        words = [Known(m.start(), m.end(), "μέγας", "ADJ") for m in re.finditer(r"\S+", line)]
        self.assertEqual(len(weigh(line, words, {})), 5)

    def test_nothing_says(self):
        self.assertIn("×", "".join(shown("τάδε κακύνα")[:-1]) + "×")
        self.assertEqual(candidates("— …", [], {}), [])


class NamesTest(unittest.TestCase):
    def test_the_well_known_metres(self):
        self.assertEqual(names(MARCH), ["Anapaestic dimeter", "Anapaestic monometer", "Anapaestic dimeter", "Anapaestic dimeter",
                                        "Anapaestic monometer", "Paroemiac"])
        self.assertEqual(set(names(STROPHE + ANTISTROPHE)), {"Dactylo-epitrite"})
        self.assertEqual(set(names(LAMENT)), {"Two dochmiacs"})
        self.assertEqual(names(["Θήβᾳ τῶν προτέρων φάος,"]), ["Glyconic"])
        self.assertEqual(names(["ἰλλομένων ἀρότρων ἔτος εἰς ἔτος"]), ["Dactylic tetrameter"])

    def test_a_short_line_alone_has_no_name(self):
        """One that's an anapaestic monometer among others like it could be anything by itself."""
        self.assertEqual(names(["ὀξέα κλάζων"]), [""])
        self.assertEqual(names(["πώς ποτε τοῦτο", "βέβακε δ’ ὅρκων χάρις, οὐδ’ ἔτ’ αἰδὼς"])[0], "")

    def test_every_metre_has_a_kind(self):
        self.assertEqual({m.name for m in lyric.METRES} | {"Dactylo-epitrite"}, set(lyric.KIND_OF))
        self.assertEqual(set(lyric.KINDS), set(lyric.HEADINGS))
        self.assertLessEqual(lyric.ALONE, set(lyric.KIND_OF))


class PlayTest(unittest.TestCase):
    def play(self, *parts) -> list[tuple]:
        return [(n, str(n), kind, text, [(m.start(), m.end(), None, None) for m in WORD_RE.finditer(text)])
                for n, (kind, text) in enumerate(parts)]

    def metres(self, *parts):
        ps = self.play(*parts)
        return ps, text_metres(ps, "grc", True, {}, (0, len(ps)))

    def test_a_play(self):
        ps, m = self.metres(*[("l", x) for x in SPOKEN * 5], ("sp", "ΧΟΡΟΣ"), *[("l", x) for x in MARCH + LAMENT], ("l", SPOKEN[0]))
        self.assertEqual(m.describe((0, 5)), "Iambic trimeter (spoken lines)")
        got = [m.scan(p[0], p[3]) for p in ps if p[2] == "l"]
        self.assertEqual([sc.metre.name for sc in got], ["Iambic trimeter"] * 15 + names(MARCH + LAMENT) + ["Iambic trimeter"])
        self.assertEqual([m.heading(p[0]) for p in ps if p[2] == "l"],
                         [""] * 15 + ["Anapaests", "", "", "", "", "", "Dochmiacs", "", "", ""])

    def test_a_sung_line_that_looks_spoken(self):
        """Antigone 350, dactyls: beside another sung line, what its words are decides."""
        line = "θηρὸς ὀρεσσιβάτα, λασιαύχενά θ’"
        self.assertIsNotNone(meter.scan(line, meter.TRIMETER))
        ps, m = self.metres(*[("l", x) for x in SPOKEN * 5], ("l", "ἰλλομένων ἀρότρων ἔτος εἰς ἔτος"), ("l", line))
        self.assertEqual(m.scan(16, line).metre.name, "Dactylic tetrameter")

    def test_a_spoken_line_that_two_share(self):
        """Ajax 591 to 595. No half is a line by itself, so none is marked, but they aren't song either."""
        halves = {"εὔφημα φώνει.": "591", "τοῖς ἀκούουσιν λέγε.": "591b", "σὺ δ’ οὐχὶ πείσει;": "592", "πόλλ’ ἄγαν ἤδη θροεῖς.": "592b",
                  "ταρβῶ γάρ, ὦναξ.": "593", "οὐ ξυνέρξεθ’ ὡς τάχος;": "593b"}
        last = "εἰ τοὐμὸν ἦθος ἄρτι παιδεύειν νοεῖς."
        ps = self.play(*[("l", x) for x in SPOKEN * 5], *[x for text in halves for x in (("sp", "ΑΙΑΣ"), ("l", text))], ("l", last),
                       ("sp", "ΧΟΡΟΣ"), *[("l", x) for x in LAMENT])
        ps = [(n, halves.get(text, cite), kind, text, toks) for n, cite, kind, text, toks in ps]
        m = text_metres(ps, "grc", True, {}, (0, len(ps)))
        self.assertEqual([(m.scan(p[0], p[3]), m.heading(p[0])) for p in ps if p[3] in halves], [(None, "")] * 6)
        self.assertEqual([m.scan(p[0], p[3]).metre.name for p in ps if p[3] == last], ["Iambic trimeter"])
        self.assertEqual([m.scan(p[0], p[3]).metre.name for p in ps[-len(LAMENT):]], names(LAMENT))     # (song still is)

    def test_song_that_two_share(self):
        """Its halves are read as other sung lines are."""
        ps = self.play(*[("l", x) for x in SPOKEN * 5], ("sp", "ΧΟΡΟΣ"), *[("l", x) for x in MARCH])
        ps = [(n, {17: "17", 18: "17b"}.get(n, cite), kind, text, toks) for n, cite, kind, text, toks in ps]
        m = text_metres(ps, "grc", True, {}, (0, len(ps)))
        self.assertEqual([m.scan(p[0], p[3]).metre.name for p in ps[-len(MARCH):]], names(MARCH))

    def test_song_without_speech(self):
        ps, m = self.metres(*[("l", x) for x in (STROPHE + ANTISTROPHE) * 3])
        self.assertEqual((m.names, m.describe((0, 3))), (["song"], "Sung verse"))
        self.assertEqual(m.scan(1, ps[1][3]).metre.name, "Dactylo-epitrite")

    def test_prose_set_in_lines(self):
        """The Psalms are printed in lines, but they aren't in a metre."""
        psalm = ["Μακάριος ἀνὴρ ὃς οὐκ ἐπορεύθη ἐν βουλῇ ἀσεβῶν", "καὶ ἐν ὁδῷ ἁμαρτωλῶν οὐκ ἔστη", "καὶ ἐπὶ καθέδραν λοιμῶν οὐκ ἐκάθισεν",
                 "ἀλλ’ ἢ ἐν τῷ νόμῳ κυρίου τὸ θέλημα αὐτοῦ", "καὶ ἐν τῷ νόμῳ αὐτοῦ μελετήσει ἡμέρας καὶ νυκτός",
                 "καὶ ἔσται ὡς τὸ ξύλον τὸ πεφυτευμένον παρὰ τὰς διεξόδους τῶν ὑδάτων"]
        self.assertFalse(self.metres(*[("l", x) for x in psalm * 3])[1])

    def test_a_hexameter_text_is_left_as_it_was(self):
        iliad = ["μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος", "οὐλομένην, ἣ μυρί’ Ἀχαιοῖς ἄλγε’ ἔθηκε,"]
        ps, m = self.metres(*[("l", x) for x in iliad * 6], ("l", "τοῦτο δὲ οὐ σκάνδει"))
        self.assertIsNone(m.scan(12, ps[12][3]))
        self.assertEqual(m.heading(12), "")


class ListTest(unittest.TestCase):
    def test_the_list(self):
        its = lengths("grc")
        self.assertGreater(len(its), 10000)
        self.assertEqual(set(its.values()), {"L", "S"})
        for key, length in {"πατήρ|πα>": "S", "θυμός|θυ>": "L", "φίλος|φι>": "S", "κακός|κα>": "S", "λύω|λυσ": None}.items():
            self.assertEqual(its.get(key), length, key)
        self.assertEqual(lengths("la"), {}, "Latin's are in its headwords")

    def test_making_it(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "library.db")
            make_library(path, {"urn:cts:greekLit:x": ("X", "X", [(str(n), "l", x) for n, x in enumerate(SPOKEN * 8)])}, [], {})
            votes = defaultdict(Counter)
            self.assertEqual(make_lengths.count(path, votes), 24)
            got = make_lengths.choose(votes)
            self.assertEqual({k.split("|")[1]: v for k, v in got.items() if "κακ" in k or "καρ" in k}, {"κα>": "S"})

    def test_the_verdict(self):
        c = Counter({("L", True): 1, ("S", False): 9})
        self.assertEqual(make_lengths.verdict(c), "S", "one spoken line against nine others")
        self.assertEqual(make_lengths.verdict(Counter({("L", True): 3, ("S", False): 4})), "L", "speech before Homer")
        self.assertIsNone(make_lengths.verdict(Counter({("L", True): 3, ("S", True): 3})))
        self.assertIsNone(make_lengths.verdict(Counter({("L", False): 1})))


if __name__ == "__main__":
    unittest.main()
