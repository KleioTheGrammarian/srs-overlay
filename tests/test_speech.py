"""How Greek sounds (speech/): spelling into sounds, and the lengths the spelling doesn't show, with a small made-up
dictionary in a temporary folder.

Run with:  python -m unittest tests.test_speech -v
"""
import json
import os
import sqlite3
import tempfile
import unicodedata
import unittest
import zlib

from scriptorium.lang.greek import BREVE, MACRON, bare, match_key
from scriptorium.lang.lemmafix import MORPH_VERSION
from scriptorium.lang.meter import LONG, SHORT, accent_hints, letters_of, nuclei_of
from scriptorium.speech import known_lengths, lengths
from scriptorium.speech.__main__ import report
from scriptorium.speech.lengths import ACCENT, DICTIONARY, ENDING, FAMILY, HEART, STEM, VowelLengths
from scriptorium.speech.sounds import GUESS, WRITTEN, Length, ipa, pronounce
from scriptorium.speech.spelling import accent_of, marks_of
from scriptorium.texts.dictionaries import Dictionaries

# what each shows -> a text and how it sounds, where the spelling and the accent alone are enough
SOUNDS = {
    "φ θ χ are p t k with a breath": ("φόβος θεός χορός", "pʰó.bos tʰe.ós kʰo.rós"),
    "ζ is zd, and parts the syllables": ("νομίζω Ζεύς", "no.míz.dɔː zděu̯s"),
    "γ before γ κ χ ξ and μ is ng": ("ἄγγελος ὄγκος πρᾶγμα", "áŋ.ɡe.los‿óŋ.kos prâːŋ.ma"),
    "σ before β γ δ μ is z": ("κόσμος", "kóz.mos"),
    "κ before β γ δ is g": ("ἐκβάλλω ἐκ δέ", "eɡ.bál.lɔː eɡ dé"),
    "ρ is breathy at the start, and the second of two": ("ῥήτωρ Πύρρος", "r̥ɛ̌ː.tɔːr pýr.r̥os"),
    "ει and ου are single vowels": ("εἰμί οὐρανός", "eː.mí uː.ra.nós"),
    "the other diphthongs glide, and an iota below is said": ("αἰεί τῷ λόγῳ εὖ", "ai̯.ěː tɔ̂ːi̯ ló.ɡɔːi̯ êu̯"),
    "an accent on two beats rises, or rises and falls": ("ῥώμη δῶρον", "r̥ɔ̌ː.mɛː dɔ̂ː.ron"),
    "a grave is held down": ("θεὸς ἦν", "tʰe.òs‿ɛ̂ːn"),
    "the rough breathing is h": ("ὁδός ἡμῶν", "ho.dós hɛː.mɔ̂ːn"),
    "a stop and a liquid stay together, not β γ δ before λ μ ν": ("πατρός ἔδνα ὕδρος", "pa.trós‿éd.na hý.dros"),
    "two words run into one have a long vowel": ("κἀγώ", "kaː.ɡɔ̌ː"),
    "ἐν, σύν and the article take after the next word": ("τὸν πόλεμον ἐν κακοῖς τὴν γῆν",
                                                      "tòm pó.le.mon‿eŋ ka.kôi̯s tɛ̀ːŋ ɡɛ̂ːn"),
    "an elided word leans on the next": ("ἀλλ’ ἐγώ", "all‿e.ɡɔ̌ː"),
    "and its breath isn't said twice": ("ἀφ’ οὗ", "apʰ‿ûː"),
    "the voice rests at a comma, and longer at a stop": ("λέγω, ἦλθον. οἶδα· ἐγώ",
                                                         "lé.ɡɔː | ɛ̂ːl.tʰon ‖ ôi̯.da ‖ e.ɡɔ̌ː"),
}


def dictionary(folder: str) -> Dictionaries:
    """Made-up dictionaries with the ways LSJ and Middle Liddell show a length, and a few of Morpheus's forms."""
    db = sqlite3.connect(os.path.join(folder, "lexicon.db"))
    db.executescript("""
        CREATE TABLE entries (id INTEGER PRIMARY KEY, dict TEXT, head TEXT, hom INTEGER, key TEXT, bare TEXT,
                              forms TEXT, gloss TEXT, runs BLOB);
        CREATE TABLE shortdefs (head TEXT, key TEXT, bare TEXT, gloss TEXT, src TEXT, rank INTEGER);""")
    entries = [("lsj", "χελιδών", "όνος", [["χελῑδών", "h"], [", όνος, ἡ, swallow", ""]]),         # on the word
               ("lsj", "κριθή", "ἡ", [["κριθή", "h"], [" [ῑ], ἡ, barley", ""]]),                    # in a note after it
               ("ml", "νεφρίτης", "νεφρί_της", [["νεφρίτης", "h"], [" of the kidneys", ""]]),       # spelled out
               ("lsj", "πέρδιξ", "ῑκος|ὁ", [["πέρδιξ", "h"], [", partridge", ""]]),                 # in its genitive
               ("lsj", "σινάπι", "τό", [["σῐνάπι", "h"], [", mustard", ""]]),                       # and its family
               ("lsj", "σιναπίζω", "", [["σῐναπίζω", "h"], [", sprinkle mustard", ""]])]
    db.executemany("INSERT INTO entries VALUES (?, ?, ?, 0, ?, ?, ?, '', ?)",
                   [(k, d, head, match_key(head), bare(head), forms, zlib.compress(json.dumps(runs).encode()))
                    for k, (d, head, forms, runs) in enumerate(entries, 1)])
    db.commit()
    db.close()
    db = sqlite3.connect(os.path.join(folder, "morph.db"))
    db.executescript("CREATE TABLE forms (key TEXT, bare TEXT, lemma TEXT, tag TEXT);"
                     "CREATE TABLE meta (key TEXT, value TEXT);")
    db.executemany("INSERT INTO forms VALUES (?, ?, ?, ?)",
                   [(match_key(form), bare(form), lemma, tag) for form, lemma, tag in [
                       ("ἔλυσας", "λύω", "v2saia---"), ("οἰκίας", "οἰκία", "n-p---fa-"),
                       ("οἰκίας", "οἰκία", "n-s---fg-")]])
    db.execute("INSERT INTO meta VALUES ('version', ?)", (MORPH_VERSION,))
    db.commit()
    db.close()
    return Dictionaries(os.path.join(folder, "lexicon.db"))


class SoundsTest(unittest.TestCase):
    def test_sounds(self):
        for what, (text, sounds) in SOUNDS.items():
            with self.subTest(what):
                self.assertEqual(ipa(pronounce(text)), ipa_key(sounds))

    def test_lengths_come_from_outside(self):
        at = "νίκη".index("ί")
        self.assertEqual(ipa(pronounce("νίκη")), ipa_key("ní.kɛː"))
        self.assertEqual(ipa(pronounce("νίκη", {at: Length(True, HEART)})), ipa_key("nǐː.kɛː"))
        self.assertEqual([s.why for s in pronounce("νίκη", {at: Length(True, HEART)})[0].syllables], [HEART, WRITTEN])

    def test_a_question_is_one_with_either_mark(self):
        for mark in (";", ";"):
            self.assertEqual([w.pause for w in pronounce(f"τί λέγεις{mark} οὐδέν.")], ["", "?", "."])
        self.assertEqual([w.pause for w in pronounce("λέγω· λέγω·")], [".", "."])

    def test_everything_knows_where_it_is(self):
        text = "ἀλλ’ ἐγώ, ὦ Σώκρατες"
        words = pronounce(text)
        self.assertEqual([text[w.start:w.end] for w in words], ["ἀλλ’", "ἐγώ", "ὦ", "Σώκρατες"])
        self.assertEqual([text[s.start:s.end] for s in words[3].syllables], ["ώ", "α", "ε"])
        self.assertEqual(pronounce("x 1, 2."), [])


class LengthsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.dictionaries = dictionary(cls.folder.name)
        cls.lengths = VowelLengths(cls.dictionaries)

    @classmethod
    def tearDownClass(cls):
        cls.dictionaries.db.close()
        cls.dictionaries.morph.db.close()
        cls.folder.cleanup()

    def check(self, marked: str, *why: str, lemma: str = "", pos: str = "", feats: str = ""):
        """A word is given the lengths it's written with here (ᾱ ᾰ), and for these reasons."""
        spelled = unicodedata.normalize("NFD", marked).replace(MACRON, "").replace(BREVE, "")
        form = unicodedata.normalize("NFC", spelled)
        letters = letters_of(form)
        at = {l.i: k for k, l in enumerate(letters)}
        found = self.lengths.of_word(form, lemma, pos, feats)
        self.assertEqual(({at[i]: LONG if l.long else SHORT for i, l in found}, [l.why for _, l in found]),
                         (marks_of(marked), list(why)), form)

    def test_by_heart(self):
        self.check("κᾰκῶν", HEART, lemma="κακός")
        self.check("τῐνᾰ", HEART, HEART)                                    # (no accent: ἄνθρωπόν τινα)
        self.check("ἐγένοντο")

    def test_words_by_heart_in_their_other_forms(self):
        self.check("νῑ́κης", HEART, lemma="νίκη", pos="NOUN", feats="Case=Gen|Gender=Fem|Number=Sing")
        self.check("ἔπρᾱξεν", HEART, lemma="πράσσω", pos="VERB", feats="Mood=Ind|VerbForm=Fin")       # (listed with ττ)
        self.check("ἔλᾰβον", HEART, lemma="λαμβάνω", pos="VERB", feats="Mood=Ind|VerbForm=Fin")
        self.check("ἐπελᾰθόμην", HEART, lemma="ἐπιλανθάνομαι", pos="VERB", feats="Mood=Ind|VerbForm=Fin")

    def test_the_accent(self):
        self.check("δῶρᾰ", ACCENT)
        self.check("χώρᾱ", ACCENT)
        self.check("κᾱ̓γώ", ACCENT)

    def test_the_ending_goes_by_the_parse(self):
        self.check("θεᾱ́ς", ENDING, lemma="θεά", pos="NOUN", feats="Case=Acc|Gender=Fem|Number=Plur")
        self.check("ὀδόντᾰς", ENDING, lemma="ὀδών", pos="NOUN", feats="Case=Acc|Gender=Masc|Number=Plur")
        self.check("νοσερᾱ́ς", ENDING, lemma="νοσερός", pos="ADJ", feats="Case=Acc|Gender=Fem|Number=Plur")
        self.check("λελοίπᾱσῐ", ENDING, ACCENT, lemma="λείπω", pos="VERB",
                   feats="Mood=Ind|Number=Plur|Person=3|VerbForm=Fin")
        self.check("λέξᾱσᾰ", ENDING, ACCENT, lemma="λέγω", pos="VERB",
                   feats="Case=Nom|Gender=Fem|Number=Sing|VerbForm=Part")
        self.check("νοσερᾱ́", ENDING, lemma="νοσερός", pos="ADJ", feats="Case=Nom|Gender=Fem|Number=Sing")
        self.check("Ἑλλένᾰς", ENDING, lemma="Ἕλλην", pos="NOUN", feats="Case=Acc|Gender=Masc|Number=Plur")
        self.check("νεωτᾰ́την", ENDING, lemma="νέος", pos="ADJ", feats="Case=Acc|Degree=Sup|Gender=Fem|Number=Sing")

    def test_without_a_parse_morpheus_is_asked(self):
        self.check("ἔλῡσᾰς", STEM, ACCENT)
        self.check("οἰκίᾱς".replace("ί", "ῐ́"), STEM, ENDING)                # (genitive or accusative: long either way)

    def test_a_verbs_stem_changes_with_the_tense(self):
        past = "Mood=Ind|Number=Sing|Person=1|Tense=Past|VerbForm=Fin"
        self.check("ἔλῡσᾰ", STEM, ACCENT, lemma="λύω", pos="VERB", feats=past)
        self.check("λέλῠκᾰ", STEM, ACCENT, lemma="λύω", pos="VERB", feats=past)
        self.check("κρῑ́νω", STEM, lemma="κρίνω", pos="VERB", feats="Mood=Ind|Number=Sing|Person=1|VerbForm=Fin")
        self.check("κρῐνῶ", STEM, lemma="κρίνω", pos="VERB",
                   feats="Mood=Ind|Number=Sing|Person=1|Tense=Fut|VerbForm=Fin")

    def test_the_dictionaries_marks(self):
        self.check("χελῑδόνων", DICTIONARY, lemma="χελιδών", pos="NOUN", feats="Case=Gen|Gender=Fem|Number=Plur")
        self.check("κρῑθῶν", DICTIONARY, lemma="κριθή", pos="NOUN", feats="Case=Gen|Gender=Fem|Number=Plur")
        self.check("νεφρῑ́της", DICTIONARY, lemma="νεφρίτης")
        self.check("πέρδῑκος", DICTIONARY, lemma="πέρδιξ", pos="NOUN", feats="Case=Gen|Gender=Masc|Number=Sing")

    def test_relatives_stems_and_guesses(self):
        self.check("φῐλοσοφούντων", FAMILY, lemma="φιλοσοφέω")              # φῐλόσοφος is known by heart
        self.check("σῐνᾰπη", FAMILY, GUESS, lemma="σιναπη")                 # two entries start so
        self.check("τεχνῑ́της", STEM, lemma="τεχνίτης")
        self.check("κορῠδός", GUESS, lemma="κορυδός")

    def test_a_word_made_with_a_preposition(self):
        self.check("ἐπῐνῑκήσω", HEART, HEART, lemma="ἐπινικάω", pos="VERB", feats="Mood=Ind|Tense=Fut|VerbForm=Fin")

    def test_a_text(self):
        text = "νίκη δ’ ἔλυσας."
        found = self.lengths.of_text(text, {0: ("νίκη", "NOUN", "Case=Nom|Gender=Fem|Number=Sing")})
        self.assertEqual({text[i]: (l.long, l.why) for i, l in found.items()},
                         {"ί": (True, HEART), "υ": (True, STEM), "α": (False, ACCENT)})
        self.assertEqual(ipa(pronounce(text, found)), ipa_key("nǐː.kɛː d‿é.lyː.sas"))

    def test_without_dictionaries(self):
        with tempfile.TemporaryDirectory() as empty:
            found = VowelLengths(Dictionaries(os.path.join(empty, "lexicon.db")))
            self.assertEqual([l for _, l in found.of_word("νίκη")], [Length(True, HEART)])
            self.assertEqual([l for _, l in found.of_word("κορυδός")], [Length(False, GUESS)])
            self.assertEqual(os.listdir(empty), [])

    def test_the_command(self):
        self.assertEqual(report("νίκη", self.lengths), ipa_key("nǐː.kɛː"))
        self.assertEqual(report("νίκη κορυδός", self.lengths).split("\n"),
                         [ipa_key("nǐː.kɛː ko.ry.dós"), "", "Not sure of:", "  κορυδός: υ short (guess)"])


class KnownLengthsTest(unittest.TestCase):
    def test_every_word_by_heart_says_all_its_lengths(self):
        for name in ("FORMS", "HEADWORDS"):
            for w in getattr(known_lengths, name).split():
                letters, marks = letters_of(w), marks_of(w)
                vowels = nuclei_of(letters)
                for n in vowels:
                    if n.nature == "?":
                        n.nature = marks.get(n.first, "?")
                accent_hints(vowels, letters)
                with self.subTest(w):
                    self.assertNotIn("?", [n.nature for n in vowels])
                    self.assertTrue(name == "FORMS" or accent_of(w))

    def test_no_headword_is_there_twice(self):
        words = [match_key(w) for w in known_lengths.HEADWORDS.split()]
        self.assertEqual(sorted(words), sorted(set(words)))

    def test_every_ending_names_one_vowel(self):
        self.assertTrue(all(letter in end and length in (LONG, SHORT) for end, letter, length in lengths.STEMS))


def ipa_key(sounds: str) -> str:
    """Phonetic letters with their accents put together, as ipa() writes them."""
    return unicodedata.normalize("NFC", sounds)


if __name__ == "__main__":
    unittest.main()
