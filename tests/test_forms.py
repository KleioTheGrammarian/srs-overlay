"""Making the forms of a word (scriptorium/forms): whole paradigms as Smyth and Allen & Greenough print them, and words
that once came out wrong. The tables of forms have only the words of data/forms.json.

Run with:  python -m unittest tests.test_forms -v
"""
import os
import tempfile
import unittest

from scriptorium.forms.greek_accents import BACK, Placer, accent_of, letters
from scriptorium.forms.greek_heads import Heads
from scriptorium.forms.greek_verbs import augmented, reduplicated, with_augment, without_augment
from scriptorium.forms.model import plain, say, say_all, terms
from scriptorium.forms.words import Forms
from scriptorium.lang.greek import nfc
from scriptorium.texts.dictionaries import Lexicon
from tests.tables import make_forms

# nominative, genitive, dative, accusative | the same in the plural: Smyth 211 to 275
GREEK_NOUNS = """
χώρα χώρας χώρᾳ χώραν | χῶραι χωρῶν χώραις χώρας
τιμή τιμῆς τιμῇ τιμήν | τιμαί τιμῶν τιμαῖς τιμάς
θάλασσα θαλάσσης θαλάσσῃ θάλασσαν | θάλασσαι θαλασσῶν θαλάσσαις θαλάσσας
πολίτης πολίτου πολίτῃ πολίτην | πολῖται πολιτῶν πολίταις πολίτας
λόγος λόγου λόγῳ λόγον | λόγοι λόγων λόγοις λόγους
ὁδός ὁδοῦ ὁδῷ ὁδόν | ὁδοί ὁδῶν ὁδοῖς ὁδούς
δῶρον δώρου δώρῳ δῶρον | δῶρα δώρων δώροις δῶρα
νοῦς νοῦ νῷ νοῦν | νοῖ νῶν νοῖς νοῦς
φύλαξ φύλακος φύλακι φύλακα | φύλακες φυλάκων φύλαξι φύλακας
ἐλπίς ἐλπίδος ἐλπίδι ἐλπίδα | ἐλπίδες ἐλπίδων ἐλπίσι ἐλπίδας
πρᾶγμα πράγματος πράγματι πρᾶγμα | πράγματα πραγμάτων πράγμασι πράγματα
ἀνήρ ἀνδρός ἀνδρί ἄνδρα | ἄνδρες ἀνδρῶν ἀνδράσι ἄνδρας
τριήρης τριήρους τριήρει τριήρη | τριήρεις τριήρων τριήρεσι τριήρεις
γένος γένους γένει γένος | γένη γενῶν γένεσι γένη
πόλις πόλεως πόλει πόλιν | πόλεις πόλεων πόλεσι πόλεις
βασιλεύς βασιλέως βασιλεῖ βασιλέα | βασιλεῖς βασιλέων βασιλεῦσι βασιλέας
ναῦς νεώς νηΐ ναῦν | νῆες νεῶν ναυσί ναῦς
δαίς δαιτός δαιτί δαῖτα | δαῖτες δαιτῶν δαισί δαῖτας"""
# nominative, genitive, dative, accusative, ablative | the plural: Allen & Greenough 41 to 98
LATIN_NOUNS = """
stella stellae stellae stellam stellā | stellae stellārum stellīs stellās stellīs
servus servī servō servum servō | servī servōrum servīs servōs servīs
puer puerī puerō puerum puerō | puerī puerōrum puerīs puerōs puerīs
bellum bellī bellō bellum bellō | bella bellōrum bellīs bella bellīs
fīlius fīlī fīliō fīlium fīliō | fīliī fīliōrum fīliīs fīliōs fīliīs
deus deī deō deum deō | dī deōrum dīs deōs dīs
rēx rēgis rēgī rēgem rēge | rēgēs rēgum rēgibus rēgēs rēgibus
urbs urbis urbī urbem urbe | urbēs urbium urbibus urbīs urbibus
mare maris marī mare marī | maria marium maribus maria maribus
vīs vīs vī vim vī | vīrēs vīrium vīribus vīrēs vīribus
domus domūs domuī domum domō | domūs domōrum domibus domōs domibus
manus manūs manuī manum manū | manūs manuum manibus manūs manibus
cornū cornūs cornū cornū cornū | cornua cornuum cornibus cornua cornibus
diēs diēī diēī diem diē | diēs diērum diēbus diēs diēbus"""


class FormsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        make_forms(cls.tmp.name)
        cls.lexicon = Lexicon(os.path.join(cls.tmp.name, "lexicon.db"))
        cls.forms = Forms(cls.lexicon)

    @classmethod
    def tearDownClass(cls):
        for lang in ("grc", "la"):
            maker, morph = cls.forms._part(lang)
            for db in {maker.db, morph.db, cls.lexicon.part(lang).db} | ({maker.heads.db} if lang == "grc" else set()):
                db.close()
        cls.tmp.cleanup()

    def of(self, lang, word, pos=""):
        p = self.forms.paradigm(lang, word, pos)
        self.assertIsNotNone(p, word)
        return p

    def has(self, p, tag, form):
        """One of the forms there is this one."""
        self.assertIn(nfc(form), [nfc(f) for f in p.forms.get(tag, ())], (p.lemma, tag))

    def row(self, p, start, end, cells, line):
        """A row of a paradigm: a letter of `cells` for each form of the line; . for none."""
        for k, form in zip(cells, line.split(), strict=True):
            if form != ".":
                self.has(p, start + k + end, form)


class GreekTest(FormsTest):
    def persons(self, lemma, middle, line):
        """1st, 2nd, 3rd singular, and the plural, of a tense, mood and voice."""
        p = self.of("grc", lemma, "VERB")
        for who, form in zip(("1s", "2s", "3s", "1p", "2p", "3p"), line.split(), strict=True):
            if form != ".":
                self.has(p, f"v{who}{middle}---", form)

    def test_nouns(self):
        for line in GREEK_NOUNS.strip().split("\n"):
            with self.subTest(line.split()[0]):
                p = self.of("grc", line.split()[0], "NOUN")
                gender = next(iter(p.forms))[6]
                for number, forms in zip("sp", line.split("|"), strict=True):
                    self.row(p, f"n-{number}---{gender}", "-", "ngda", forms)

    def test_genders(self):
        """As the dictionary has them, where Morpheus gives more than one."""
        for word, gender in (("ὁδός", "f"), ("σκότος", "m"), ("τάφος", "m"), ("πρᾶγμα", "n"), ("ἄνθρωπος", "m")):
            with self.subTest(word):
                self.assertEqual({t[6] for t in self.of("grc", word, "NOUN").forms}, {gender})

    def test_better_none_than_a_wrong_one(self):
        """Morpheus has too few forms of these, and they fitted another declension: ὑπομνήμης, μυριώς."""
        for word in ("ὑπόμνημα", "μυριάς"):
            self.assertIsNone(self.forms.paradigm("grc", word, "NOUN"), word)
        self.has(self.of("grc", "νεότης", "NOUN"), "n-s---fg-", "νεότητος")

    def test_adjectives(self):
        """The nominatives, masculine, feminine and neuter, and the genitive plural."""
        for line in ("ἀγαθός ἀγαθή ἀγαθόν ἀγαθῶν", "δίκαιος δικαία δίκαιον δικαίων", "μέγας μεγάλη μέγα μεγάλων",
                     "ἡδύς ἡδεῖα ἡδύ ἡδέων", "πᾶς πᾶσα πᾶν πάντων", "ἀληθής ἀληθής ἀληθές ἀληθῶν",
                     "ἀθάνατος ἀθάνατος ἀθάνατον ἀθανάτων", "ὅσος ὅση ὅσον ὅσων", "ὅμοιος ὁμοία ὅμοιον ὁμοίων",
                     "σεμνός σεμνή σεμνόν σεμνῶν", "πατρῷος πατρῴα πατρῷον πατρῴων", "ἑός ἑή ἑόν ἑῶν",
                     "πέμπτος πέμπτη πέμπτον πέμπτων", "πρότερος προτέρα πρότερον προτέρων"):
            with self.subTest(line.split()[0]):
                p, (*nominatives, genitive) = self.of("grc", line.split()[0], "ADJ"), line.split()
                self.row(p, "a-s---", "n-", "mfn", " ".join(nominatives))
                self.has(p, "a-p---mg-", genitive)

    def test_pronouns_and_numerals(self):
        for word, start, line in (("ὁ", "-s---m", "ὁ τοῦ τῷ τόν"), ("οὗτος", "-s---f", "αὕτη ταύτης ταύτῃ ταύτην"),
                                  ("οὗτος", "-p---n", "ταῦτα τούτων τούτοις ταῦτα"), ("τίς", "-s---m", "τίς τίνος τίνι τίνα"),
                                  ("τίς", "-s---m", "τίς τοῦ τῷ τίνα"), ("ὅστις", "-s---m", "ὅστις οὗτινος ᾧτινι ὅντινα"),
                                  ("τηλικοῦτος", "-s---f", "τηλικαύτη τηλικαύτης τηλικαύτῃ τηλικαύτην"),
                                  ("ὅδε", "-p---m", "οἵδε τῶνδε τοῖσδε τούσδε"), ("τρεῖς", "-p---n", "τρία τριῶν τρισί τρία"),
                                  ("εἷς", "-s---f", "μία μιᾶς μιᾷ μίαν")):
            with self.subTest(word + start):
                p = self.of("grc", word)
                its = next(iter(p.forms))[0]
                self.row(p, its + start, "-", "ngda", line)

    def test_a_regular_verb(self):
        """Smyth 383."""
        for middle, line in (("pia", "λύω λύεις λύει λύομεν λύετε λύουσι"), ("iia", "ἔλυον ἔλυες ἔλυε ἐλύομεν ἐλύετε ἔλυον"),
                             ("fia", "λύσω λύσεις λύσει λύσομεν λύσετε λύσουσι"),
                             ("aia", "ἔλυσα ἔλυσας ἔλυσε ἐλύσαμεν ἐλύσατε ἔλυσαν"),
                             ("ria", "λέλυκα λέλυκας λέλυκε λελύκαμεν λελύκατε λελύκασι"),
                             ("psa", "λύω λύῃς λύῃ λύωμεν λύητε λύωσι"), ("poa", "λύοιμι λύοις λύοι λύοιμεν λύοιτε λύοιεν"),
                             ("aoa", "λύσαιμι λύσειας λύσειε λύσαιμεν λύσαιτε λύσειαν"),
                             ("pie", "λύομαι λύῃ λύεται λυόμεθα λύεσθε λύονται"),
                             ("aim", "ἐλυσάμην ἐλύσω ἐλύσατο ἐλυσάμεθα ἐλύσασθε ἐλύσαντο"),
                             ("aip", "ἐλύθην ἐλύθης ἐλύθη ἐλύθημεν ἐλύθητε ἐλύθησαν"),
                             ("asp", "λυθῶ λυθῇς λυθῇ λυθῶμεν λυθῆτε λυθῶσι"),
                             ("rie", "λέλυμαι λέλυσαι λέλυται λελύμεθα λέλυσθε λέλυνται"),
                             ("ama", ". λῦσον λυσάτω . λύσατε λυσάντων")):
            with self.subTest(middle):
                self.persons("λύω", middle, line)
        p = self.of("grc", "λύω", "VERB")
        for tag, form in (("v--pna---", "λύειν"), ("v--ana---", "λῦσαι"), ("v--rna---", "λελυκέναι"), ("v--rne---", "λελύσθαι"),
                          ("v--anp---", "λυθῆναι")):
            self.has(p, tag, form)

    def test_contracted_verbs(self):
        """Smyth 385."""
        for verb, middle, line in (("τιμάω", "pia", "τιμῶ τιμᾷς τιμᾷ τιμῶμεν τιμᾶτε τιμῶσι"),
                                   ("ποιέω", "pia", "ποιῶ ποιεῖς ποιεῖ ποιοῦμεν ποιεῖτε ποιοῦσι"),
                                   ("ποιέω", "iia", "ἐποίουν ἐποίεις ἐποίει ἐποιοῦμεν ἐποιεῖτε ἐποίουν"),
                                   ("τιμάω", "iie", "ἐτιμώμην ἐτιμῶ ἐτιμᾶτο ἐτιμώμεθα ἐτιμᾶσθε ἐτιμῶντο")):
            with self.subTest(verb + middle):
                self.persons(verb, middle, line)

    def test_verbs_in_mi(self):
        """Smyth 416 and 768 to 794."""
        for verb, middle, line in (("δίδωμι", "pia", "δίδωμι δίδως δίδωσι δίδομεν δίδοτε διδόασι"),
                                   ("δίδωμι", "aia", "ἔδωκα ἔδωκας ἔδωκε ἔδομεν ἔδοτε ἔδοσαν"),
                                   ("ἵστημι", "pia", "ἵστημι ἵστης ἵστησι ἵσταμεν ἵστατε ἱστᾶσι"),
                                   ("ἵστημι", "aia", "ἔστην ἔστης ἔστη ἔστημεν ἔστητε ἔστησαν"),
                                   ("εἰμί", "pia", "εἰμί εἶ ἐστί ἐσμέν ἐστέ εἰσί"), ("φημί", "pia", "φημί φής φησί φαμέν φατέ φασί"),
                                   ("οἶδα", "ria", "οἶδα οἶσθα οἶδε ἴσμεν ἴστε ἴσασι"),
                                   ("ἀφίημι", "pia", "ἀφίημι ἀφίης ἀφίησι ἀφίεμεν ἀφίετε ἀφιᾶσι")):
            with self.subTest(verb + middle):
                self.persons(verb, middle, line)

    def test_second_aorists_and_perfects(self):
        for verb, middle, line in (("λείπω", "aia", "ἔλιπον ἔλιπες ἔλιπε ἐλίπομεν ἐλίπετε ἔλιπον"),
                                   ("γίγνομαι", "aim", "ἐγενόμην ἐγένου ἐγένετο ἐγενόμεθα ἐγένεσθε ἐγένοντο"),
                                   ("ἔρχομαι", "aia", "ἦλθον ἦλθες ἦλθε ἤλθομεν ἤλθετε ἦλθον"),
                                   ("φαίνω", "aia", "ἔφηνα ἔφηνας ἔφηνε ἐφήναμεν ἐφήνατε ἔφηναν"),
                                   ("ἀφικνέομαι", "aim", "ἀφικόμην ἀφίκου ἀφίκετο ἀφικόμεθα ἀφίκεσθε ἀφίκοντο"),
                                   ("ἀνέχω", "aim", "ἠνεσχόμην . . . . .")):
            with self.subTest(verb):
                self.persons(verb, middle, line)
        self.has(self.of("grc", "ἀκούω", "VERB"), "t-srpafn-", "ἀκηκουῖα")

    def test_a_verb_without_a_present(self):
        """τλάω is only the dictionary's headword. (Morpheus's present for it, τλῆς, is the aorist.)"""
        p = self.of("grc", "τλάω", "VERB")
        self.assertFalse([t for t in p.forms if t[0] in "vt" and t[3] in "pi"])
        self.has(p, "v3saia---", "ἔτλη")

    def test_only_what_morpheus_has_is_sure(self):
        for word in ("λύω", "ἀγαθός", "λόγος", "δίδωμι"):
            p = self.of("grc", word)
            self.assertTrue(p.sure <= set(p.forms))
            for t in p.sure:
                self.assertTrue(any(self.forms.in_table(p, f) or " " in f for f in p.forms[t]), (word, t, p.forms[t]))

    def test_what_the_dictionary_says_after_a_headword(self):
        heads = Heads(os.path.join(self.tmp.name, "lexicon.db"))
        self.addCleanup(heads.db.close)
        self.assertEqual([heads.endings(w) for w in ("δίκαιος", "ἀθάνατος", "ὅσος", "ξξξ")], [3, 2, 3, 0])
        self.assertEqual([heads.gender(w) for w in ("ὁδός", "σκότος", "πρᾶγμα", "ξξξ")], ["f", "m", "n", ""])
        self.assertIn("ατοσ", heads.genitives("ὑπόμνημα"))
        self.assertEqual(heads.genitives("λόγος"), ())
        self.assertEqual(Heads("").gender("ὁδός"), "")

    def test_accents(self):
        placer = Placer(["λύσων", "δῶρα"])
        for stem, ending, form in (("λυσ", "ω", "λύσω"), ("δωρ", "ον", "δῶρον"), ("ανθρωπ", "ου", "ανθρώπου"),
                                   ("ανθρωπ", "οι", "άνθρωποι")):
            with self.subTest(form):
                self.assertIn(nfc(form), [nfc(f) for f in placer.word(stem, ending, BACK)])
        self.assertEqual(accent_of("λόγος")[0], accent_of("πόλις")[0])
        self.assertNotEqual(accent_of("τιμή"), accent_of("τιμῆς"))
        self.assertEqual(nfc(letters("λόγου")), "λογου")

    def test_augments(self):
        for stem, there in (("λυ", "ἐλυ"), ("αγ", "ηγ"), ("οικ", "ῳκ"), ("εχ", "ειχ")):
            self.assertIn(there, map(nfc, augmented(stem)), stem)
        for there, stem in (("ἐλυσ", "λυσ"), ("ἠγαγ", "ἀγαγ"), ("ἀπεστειλ", "ἀποστειλ")):
            self.assertIn(nfc(stem), [nfc(s.text) for s in without_augment(letters(there))])
        for stem, there in (("λυσ", "ἐλυσ"), ("ἀποστελ", "ἀπεστελ")):
            self.assertIn(nfc(there), [nfc(s.text) for s in with_augment(letters(stem))])
        self.assertEqual([nfc(reduplicated(r)) for r in ("λυ", "φιλη", "γραφ", "στελ")], ["λελυ", "πεφιλη", "γεγραφ", "ἐστελ"])


class LatinTest(FormsTest):
    def persons(self, lemma, middle, line):
        p = self.of("la", lemma, "VERB")
        for who, form in zip(("1s", "2s", "3s", "1p", "2p", "3p"), line.split(), strict=True):
            if form != ".":
                self.has(p, f"v{who}{middle}---", form.replace("_", " "))

    def test_nouns(self):
        for line in LATIN_NOUNS.strip().split("\n"):
            with self.subTest(line.split()[0]):
                p = self.of("la", line.split()[0], "NOUN")
                gender = next(iter(p.forms))[6]
                for number, forms in zip("sp", line.split("|"), strict=True):
                    self.row(p, f"n-{number}---{gender}", "-", "ngdab", forms)

    def test_adjectives(self):
        for word, start, line in (("bonus", "s---f", "bona bonae bonae bonam bonā"), ("miser", "s---m", "miser miserī miserō . ."),
                                  ("ācer", "s---f", "ācris ācris ācrī ācrem ācrī"), ("levis", "p---n", "levia levium levibus levia ."),
                                  ("vetus", "p---m", "veterēs veterum veteribus veterēs ."),
                                  ("tōtus", "s---m", "tōtus tōtīus tōtī tōtum tōtō"), ("dexter", "p---f", "dextrae . dextrīs dextrās ."),
                                  ("praesēns", "s---m", "praesēns praesentis praesentī praesentem ."),
                                  ("duo", "p---f", "duae duārum duābus duās duābus"), ("trēs", "p---n", "tria trium tribus tria tribus"),
                                  ("vānus", "s---m", "vānus vānī vānō vānum vānō")):
            with self.subTest(word):
                p = self.of("la", word)
                self.row(p, next(iter(p.forms))[:2] + start, "-", "ngdab", line)

    def test_pronouns(self):
        for word, start, line in (("hic", "s---f", "haec huius huic hanc hāc"), ("is", "p---m", "eī eōrum eīs eōs eīs"),
                                  ("īdem", "s---n", "idem eiusdem eīdem idem eōdem"), ("quī", "p---f", "quae quārum quibus quās quibus"),
                                  ("aliquis", "s---m", "aliquis alicuius alicui aliquem aliquō")):
            with self.subTest(word):
                p = self.of("la", word)
                self.row(p, next(iter(p.forms))[:2] + start, "-", "ngdab", line)

    def test_the_conjugations(self):
        """Allen & Greenough 184 to 188."""
        for verb, middle, line in (("amō", "pia", "amō amās amat amāmus amātis amant"),
                                   ("moneō", "fia", "monēbō monēbis monēbit monēbimus monēbitis monēbunt"),
                                   ("regō", "fia", "regam regēs reget regēmus regētis regent"),
                                   ("capiō", "pia", "capiō capis capit capimus capitis capiunt"),
                                   ("audiō", "iia", "audiēbam audiēbās audiēbat audiēbāmus audiēbātis audiēbant"),
                                   ("amō", "psa", "amem amēs amet amēmus amētis ament"),
                                   ("regō", "isa", "regerem regerēs regeret regerēmus regerētis regerent"),
                                   ("moneō", "ria", "monuī monuistī monuit monuimus monuistis monuērunt"),
                                   ("amō", "pip", "amor amāris amātur amāmur amāminī amantur"),
                                   ("capiō", "pip", "capior caperis capitur capimur capiminī capiuntur"),
                                   ("regō", "rip", "rēctus_sum rēctus_es rēctus_est rēctī_sumus rēctī_estis rēctī_sunt"),
                                   ("hortor", "pip", "hortor hortāris hortātur hortāmur hortāminī hortantur")):
            with self.subTest(verb + middle):
                self.persons(verb, middle, line)

    def test_irregular_verbs(self):
        """Allen & Greenough 197 to 206."""
        for verb, middle, line in (("sum", "pia", "sum es est sumus estis sunt"), ("sum", "iia", "eram erās erat erāmus erātis erant"),
                                   ("possum", "pia", "possum potes potest possumus potestis possunt"),
                                   ("eō", "pia", "eō īs it īmus ītis eunt"), ("volō", "pia", "volō vīs vult volumus vultis volunt"),
                                   ("ferō", "pia", "ferō fers fert ferimus fertis ferunt"),
                                   ("fīō", "pia", "fīō fīs fit . . fīunt"), ("edō", "pia", "edō ēs ēst edimus ēstis edunt"),
                                   ("edō", "pia", "edō edis edit edimus editis edunt"),
                                   ("edō", "isa", "ēssem ēssēs ēsset ēssēmus ēssētis ēssent"),
                                   ("ēdō", "pia", "ēdō ēdis ēdit ēdimus ēditis ēdunt")):
            with self.subTest(verb + middle):
                self.persons(verb, middle, line)

    def parts(self, verb, line):
        """The present infinitive, the perfect, the supine and the future participle."""
        p = self.of("la", verb, "VERB")
        for tag, form in zip(("v--pna---", "v1sria---", "v-s-u-na-", "t-sfpamn-"), line.split(), strict=True):
            if form != ".":
                self.has(p, tag, form)

    def test_principal_parts(self):
        """Verbs that are alike but for the length of a vowel, and those with a part of their own."""
        for verb, line in (("trādō", "trādere trādidī trāditum trāditūrus"), ("ēdō", "ēdere ēdidī ēditum ēditūrus"),
                           ("edō", "edere ēdī ēsum ēsūrus"), ("incidō", "incidere incidī . incāsūrus"),
                           ("incīdō", "incīdere incīdī incīsum incīsūrus"), ("sonō", "sonāre sonuī sonitum sonātūrus"),
                           ("appellō", "appellāre appellāvī . ."), ("absum", "abesse āfuī . āfutūrus"),
                           ("caveō", "cavēre cāvī cautum cautūrus")):
            with self.subTest(verb):
                self.parts(verb, line)

    def test_shorter_perfects(self):
        """§ 181: amāsse, audiī; but not cāsse from cāvisse, whose v is the present's own."""
        for verb, tag, forms in (("amō", "v--rna---", "amāvisse amāsse"), ("audiō", "v--rna---", "audīvisse audīsse audiisse"),
                                 ("moveō", "v--rna---", "mōvisse mōsse"), ("caveō", "v--rna---", "cāvisse"),
                                 ("servō", "v--rna---", "servāvisse servāsse"), ("eō", "v--rna---", "īsse iisse īvisse"),
                                 ("exeō", "v1plsa---", "exīssēmus exiissēmus exīvissēmus")):
            with self.subTest(verb):
                self.assertEqual(sorted(self.of("la", verb, "VERB").forms[tag]), sorted(forms.split()))

    def test_only_in_the_perfect(self):
        for verb, form in (("coepī", "coepisse"), ("meminī", "meminisse")):
            p = self.of("la", verb, "VERB")
            self.has(p, "v--rna---", form)
            self.assertFalse([t for t in p.forms if t[:1] == "v" and t[3] == "p" and t[4] == "i"], verb)

    def test_a_verb_without_persons(self):
        self.assertEqual({t[1:3] for t in self.of("la", "licet", "VERB").forms if t[4] == "i"}, {"3s"})

    def test_which_of_two_words(self):
        """The deck's, unless the part of speech says otherwise."""
        self.assertEqual([self.of("la", w).pos for w in ("errō", "volō", "levis")], ["v", "v", "a"])
        self.assertEqual(self.of("la", "errō", "NOUN").form("n-s---mg-"), "errōnis")
        self.assertTrue(self.forms.usual("la", "volō", "v"))
        self.assertFalse(self.forms.usual("la", "volō", "n"))
        self.assertEqual(self.of("la", "sinus", "NOUN").form("n-s---mg-"), "sinūs")
        self.assertEqual(self.of("la", "solum", "NOUN").form("n-s---ng-"), "solī")         # sōlum is the deck's adverb

    def test_two_spellings(self):
        for tag, forms in (("n-p---nn-", ("mīlia", "mīllia")), ("n-p---nb-", ("mīlibus", "mīllibus"))):
            self.assertEqual(self.of("la", "mīlle", "NOUN").forms[tag], forms)


class SayingTest(unittest.TestCase):
    def test_a_form_in_words(self):
        for tag, said in (("n-s---mg-", "genitive singular"), ("v3spia---", "3rd singular, present indicative active"),
                          ("v--ane---", "aorist infinitive middle/passive"), ("a-p---fd-", "dative plural feminine"),
                          ("t-sppamn-", "present participle active, nominative singular masculine"),
                          ("v-s-u-na-", "supine, accusative")):
            self.assertEqual(say(tag), said)
        self.assertEqual(say("v3saim---", either_voice=True), "3rd singular, aorist indicative")

    def test_several_in_one(self):
        self.assertEqual(say_all(["a-p---mg-", "a-p---ng-"]), ["genitive plural masculine or neuter"])
        self.assertEqual(say_all(["n-p---na-", "n-p---nn-"]), ["nominative plural", "accusative plural"])
        self.assertEqual(say_all(["a-p---mg-", "a-p---fg-", "a-p---ng-"]), ["genitive plural, any gender"])

    def test_one_thing_at_a_time(self):
        self.assertEqual(plain("v3spie---"), {"v3spim---", "v3spip---"})
        self.assertEqual(plain("n-s---mg-"), plain("n-s---fg-"))

    def test_words_and_abbreviations(self):
        for text in ("gen. sg.", "genitive singular", "GEN SING", "singular, genitive of λόγος"):
            self.assertEqual(terms(text), {"genitive", "singular"}, text)
        self.assertEqual(terms("3rd sg. aor. ind. act."), {"3rd", "singular", "aorist", "indicative", "active"})
        self.assertEqual(terms("the king"), set())


if __name__ == "__main__":
    unittest.main()
