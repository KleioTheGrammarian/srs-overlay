"""Links between texts and grammars (texts/citations.py, grammar/rules.py, grammar/links.py) and the
corrected parses (lemmafix.possible_parse), against a made-up grammar and library in a
temporary folder. Nothing real is read or written.

Run with:  python -m unittest tests.test_grammar_links -v

To check too that every section the rules name is in the real grammars, set
SCRIPTORIUM_TEST_GRAMMAR to a grammar.db with both (it's only read)."""
import json
import os
import sqlite3
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zlib

from scriptorium.grammar import books as grammar, links as grammar_links, rules as grammar_rules
from scriptorium.lang.languages import bare, match_key
from scriptorium.lang.lemmafix import feats_dict, possible_parse
from scriptorium.texts import citations, schema
from scriptorium.texts.library import Library
from scriptorium.texts.parsed import Fixes, Parsed

ANABASIS = "urn:cts:greekLit:tlg0032.tlg006"
APOLOGY = "urn:cts:greekLit:tlg0059.tlg002"
CAESAR = "urn:cts:latinLit:phi0448.phi001"

# a word is form/headword/part of speech/features; anything else is punctuation
NOM, GEN, DAT, ACC = (f"Case={c}|Number=Sing" for c in ("Nom", "Gen", "Dat", "Acc"))
OPT = "Mood=Opt|Number=Sing|Person=3|Tense=Pres|VerbForm=Fin|Voice=Act"
IND = OPT.replace("Opt", "Ind")
TEXTS = {
    ANABASIS: ("Xenophon", "Anabasis", [
        ("1.2.21", "p", f"Κῦρος/Κῦρος/PROPN/{NOM} ἀνέβη/ἀναβαίνω/VERB/{IND.replace('Pres', 'Past')}|Aspect=Perf ἐπὶ/ἐπί/ADP/ "
                        f"τὰ/ὁ/DET/{ACC} ὄρη/ὄρος/NOUN/{ACC} οὐδενὸς/οὐδείς/PRON/{GEN} "
                        f"κωλύοντος/κωλύω/VERB/{GEN}|Tense=Pres|VerbForm=Part|Voice=Act ."),
        ("1.2.22", "p", f"βούλοιτο/βούλομαι/VERB/{OPT} ἂν/ἄν/PART/ λέγειν/λέγω/VERB/Tense=Pres|VerbForm=Inf ; "
                        f"λέγοι/λέγω/VERB/{OPT} . λέγει/λέγω/VERB/{IND} πρὶν/πρίν/SCONJ/ ."),
    ]),
    APOLOGY: ("Plato", "Apology", [
        ("17a", "p", f"οὕτως/οὕτω/ADV/ ἐστὶν/εἰμί/AUX/{IND} καλός/καλός/ADJ/{NOM} . ἂν/ἄν/PART/ ποιοίη/ποιέω/VERB/{OPT} ."),
    ]),
    CAESAR: ("Caesar", "Gallic War", [
        ("1.1", "p", "Gallia/Gallia/PROPN/ est/sum/AUX/ divisa/dīvidō/VERB/VerbForm=Part , urbis/urbs/NOUN/ "
                     "cum/cum/SCONJ/ legione/legiō/NOUN/ venit/veniō/VERB/ ."),
        ("1.2", "p", "quamquam/quisquam/PRON/ qui/quī/PRON/ venit/veniō/VERB/ ."),
        ("1.3", "p", f"filiae/fīlia/NOUN/{DAT} dona/dōnum/NOUN/{GEN} cum/cum/SCONJ/ legione/legiō/NOUN/Case=Abl dat/dō/VERB/ ."),
    ]),
}


def make_library(path: str):
    """A library.db like the import tool's, with each word's parse."""
    db = sqlite3.connect(path)
    schema.prepare(db)
    lemmas, morphs = {}, {}
    for urn, (author, title, passages) in TEXTS.items():
        n = 0
        for seq, (cite, kind, spec) in enumerate(passages):
            text, toks = "", []
            for word in spec.split():
                form, *rest = word.split("/")
                if not rest:
                    text += form
                    continue
                lemma, pos, feats = rest
                text += " " * bool(text)
                lid = lemmas.setdefault((lemma, pos), len(lemmas) + 1)
                mid = morphs.setdefault((pos, feats), len(morphs) + 1)
                toks.append([len(text), len(text) + len(form), lid, mid])
                text += form
                n += 1
            db.execute("INSERT INTO passages (urn, seq, cite, kind, text, toks) VALUES (?, ?, ?, ?, ?, ?)",
                       (urn, seq, cite, kind, text, json.dumps(toks)))
        db.execute("INSERT INTO works (urn, author, title, n_tokens) VALUES (?, ?, ?, ?)", (urn, author, title, n))
    db.executemany("INSERT INTO lemmas VALUES (?, ?, ?, ?)",
                   [(i, lemma, match_key(lemma), pos) for (lemma, pos), i in lemmas.items()])
    db.executemany("INSERT INTO morphs VALUES (?, ?, ?)", [(i, pos, feats) for (pos, feats), i in morphs.items()])
    db.commit()
    db.close()


def p(*runs):
    return ["p", [list(r) for r in runs]]


# (heads, [(n, blocks)]): each is a page. Section numbers are Smyth's and A&G's own
SMYTH = [
    ([[1, "The Genitive"]], [("1289", [p(["1289. ", "num"], ["The genitive most commonly limits substantives.", ""])])]),
    ([[1, "ἐπί"]], [("1689", [p(["1689. ", "num"], ["ἐπί", "g"], [" upon", ""])])]),
    ([[2, "1. ἐπί with the Genitive"]], [("", [p(["Local.", ""])])]),
    ([[2, "3. ἐπί with the Accusative"]], [("", [p(["Local: ", ""], ["ἀνέβη ἐπὶ τὰ ὄρη", "g"], [" he went up ", "tr"],
                                                 ["X. A. 1.2.21", "c"], [".", ""])]), ("", [p(["Temporal.", ""])])]),
    ([[1, "Optative with ἄν"]], [
        ("1824", [p(["1824. ", "num"], ["Potential Optative. ", "b"], ["βούλοιτο ἂν λέγειν", "g"], [" he'd like to ", "tr"],
                    ["X. A. 1.2.22", "c"], [", ", ""], ["οὕτω ἐστὶ", "g"], [" so it is ", "tr"], ["P. A. 17a", "c"],
                    [", ", ""], ["ἄλλο", "g"], [" other ", "tr"], ["T. 1.98", "c"], [".", ""])]),
        ("1834", [p(["1834. ", "num"], ["Usually these optatives are not limited.", ""])])]),
    ([[1, "Genitive Absolute"]], [("2070", [p(["2070. ", "num"], ["A participle agreeing with a genitive.", ""])])]),
    ([[1, "Verbs beginning with κ"]], [("", [p(["κωλύω", "gb"], [" hinder", ""])]), ("", [p(["λέγω", "gb"], [" say", ""])])]),
]
AG = [([[1, "Prepositions"]], [("221", [p(["221. ", "num"], ["The uses are:", ""]), p(["Ad", "la"], [", to", ""]),
                                         p(["Cum", "la"], [", with the ablative ", ""], ["cum legiōne", "la"],
                                           [" (", ""], ["B. G. 1.1", "c"], [").", ""])])])]


def make_grammar(path: str, books=(("smyth", SMYTH), ("ag", AG))):
    """A grammar.db like grammar/books.py makes."""
    db = sqlite3.connect(path)
    db.executescript(grammar.SCHEMA)
    for book, pages in books:
        info = grammar.SOURCES[book]
        db.execute("INSERT INTO books VALUES (?,?,?,?,?,?,?,?,?)", (
            book, info["title"], info["short"], info["author"], info["year"], info["about"], info["credit"], 9, 0))
        o = 0
        for i, (heads, sections) in enumerate(pages):
            db.execute("INSERT INTO pages VALUES (?,?,?,?)", (book, i, json.dumps(heads), "[]"))
            db.execute("INSERT INTO toc VALUES (?,?,?,?,?,?,?)", (
                book, i, 0, heads[-1][1], i, sections[0][0], sections[-1][0]))
            for n, blocks in sections:
                text = grammar.plain(blocks)
                db.execute("INSERT INTO sections VALUES (?,?,?,?,?,?,?)", (
                    book, o, n, i, zlib.compress(json.dumps(blocks).encode()), text, bare(text)))
                o += 1
    db.commit()
    db.close()


class FakeMorph:
    """Analyses like Morpheus's: {form: [(headword, tag)]}"""
    available = True

    def __init__(self, table):
        self.table = {match_key(k): v for k, v in table.items()}

    def analyses(self, form, loose=False):
        return self.table.get(match_key(form), [])


class PossibleParseTest(unittest.TestCase):
    """The lemmatizer's parse, where Morpheus knows the form can't be that."""

    def parse(self, table, form, lemma, pos, feats):
        pos, feats = possible_parse(FakeMorph(table), form, match_key(lemma), pos, feats)
        return pos, feats_dict(feats)

    def test_a_possible_parse_stays(self):
        feats = "Case=Gen|Gender=Masc|Number=Sing"
        self.assertEqual(possible_parse(FakeMorph({"λόγου": [("λόγος", "n-s---mg-")]}), "λόγου", match_key("λόγος"),
                                        "NOUN", feats), ("NOUN", feats))

    def test_an_impossible_one_gives_way_to_the_only_reading(self):
        pos, d = self.parse({"λύοι": [("λύω", "v3spoa---")]}, "λύοι", "λύω", "VERB",
                            "Mood=Ind|Number=Sing|Person=3|Tense=Pres|VerbForm=Fin|Voice=Act")
        self.assertEqual((pos, d["Mood"], d["Person"]), ("VERB", "Opt", "3"))

    def test_only_what_the_nearest_readings_share_is_claimed(self):
        _, d = self.parse({"δῶρα": [("δῶρον", "n-p---nn-"), ("δῶρον", "n-p---na-")]}, "δῶρα", "δῶρον", "NOUN",
                          "Case=Gen|Gender=Neut|Number=Sing")
        self.assertEqual(d.get("Number"), "Plur")
        self.assertNotIn("Case", d)

    def test_a_form_of_another_headword_is_left_alone(self):
        feats = "Mood=Ind|Number=Sing|Person=3|Tense=Pres|VerbForm=Fin|Voice=Act"
        table = {"δεῖ": [("δεῖ", "v3spia---"), ("δέω", "v3siia---")]}
        self.assertEqual(possible_parse(FakeMorph(table), "δεῖ", match_key("δέω"), "VERB", feats), ("VERB", feats))

    def test_an_unknown_form_is_left_alone(self):
        self.assertEqual(possible_parse(FakeMorph({}), "ξξξ", "ξξξ", "VERB", "Mood=Opt"), ("VERB", "Mood=Opt"))


class CitationsTest(unittest.TestCase):
    def found(self, book, *runs):
        return [(c.urn.rpartition(":")[2], c.loc, c.quote[:1]) for c in citations.find(book, [p(*runs)])]

    def test_smyth(self):
        self.assertEqual(self.found("smyth", ["οὐδενὸς κωλύοντος", "g"], [" no one hindering ", "tr"], ["X. A. 1.2.22", "c"],
                                    [", ", ""], ["ὣς ἔφατο", "g"], [" so he spoke ", "tr"], ["A 188", "c"]),
                         [("tlg0032.tlg006", "1.2.22", [["ουδενοσ", "κωλυοντοσ"]]),
                          ("tlg0012.tlg001", "1.188", [["ωσ", "εφατο"]])])

    def test_allen_and_greenough(self):
        self.assertEqual(self.found("ag", ["Gallia est dīvīsa", "la"], [" (", ""], ["B. G. 1.1", "c"], ["), ", ""],
                                    ["id quod", "la"], [" (id. 2.3)", ""]),
                         [("phi0448.phi001", "1.1", [["gallia", "est", "diuisa"]]),
                          ("phi0448.phi001", "2.3", [["id", "quod"]])])

    def test_the_words_are_found_where_the_text_has_them(self):
        text = citations.Text("grc", [(0, "17a", "p", "ὁ δ’ ἀνὴρ οὕτως ἐστὶν ἀγαθός. καὶ ὁ λόγος.", []),
                                      (1, "18a", "p", "ὁ λόγος ἐστὶ καλὸς λίαν.", [])])

        def at(loc, *quote):
            got = text.locate(citations.Cite(APOLOGY, loc, 0, 0, 0, [list(quote)]))
            return got and text.passages[got[0]][3][got[1]:got[3]]

        self.assertEqual(at("17a", "ανηρ", "ουτω", "εστι"), "ἀνὴρ οὕτως ἐστὶν", "the ν and ς a word may have")
        self.assertEqual(at("17c", "ο", "λογοσ"), "ὁ λόγος", "no 17c: the last place before it")
        self.assertEqual(at("18a", "λογοσ", "καλοσ", "λιαν"), "λόγος ἐστὶ καλὸς λίαν", "a word left out")
        self.assertIsNone(at("18a", "ναυσ", "ταχεια"))
        self.assertIsNone(at("99", "ουδεν", "αλλο"))

    def test_a_book_that_the_citation_leaves_out(self):
        """Smyth's "P. R. 343a" is 1.343a, A&G's "Ter. And. 12" 1.2.12, and "Verr. 5.27" 2.5.27."""
        def region(text, loc):
            at = text.region(loc)
            return at and [text.passages[text.at[k][0]][1] for k in (at[0], at[1] - 1)]

        def passages(*cites, kind="p", text="Gallia est divisa"):
            return [(i, c, kind, text, []) for i, c in enumerate(cites)]

        plato = citations.Text("grc", passages("1.327a", "1.327c", "1.328a", "2.357a", "2.358b", text="ἀγαθὸς ἀνὴρ καλός"),
                               {3: [(7, "357b")]})
        self.assertEqual(region(plato, "327c"), ["1.327c"] * 2)
        self.assertEqual(region(plato, "357b"), ["2.357a"] * 2)                 # a section inside its paragraph
        self.assertEqual((plato.region("357b"), plato.place("357b")), ((10, 12), (3, 7)))
        self.assertEqual(region(plato, "327b"), ["1.327a"] * 2)                 # not marked: the one before it
        self.assertEqual(region(plato, "358"), ["2.358b"] * 2)                  # the page, where it starts
        self.assertEqual(region(plato, "2"), ["2.357a", "2.358b"])              # the book itself
        self.assertIsNone(region(plato, "12a"))
        terence = citations.Text("la", passages("prologue.1", "1.1.2", "1.1.3", "1.2.12", "2.1.13", kind="l"))
        self.assertEqual([region(terence, n)[0] for n in ("12", "13", "8")], ["1.2.12", "2.1.13", "1.1.3"])
        verres = citations.Text("la", passages("1.1.1", "1.1.2", "2.1.1", "2.1.2", "2.5.26", "2.5.27"))
        self.assertEqual(region(verres, "5.27"), ["2.5.27"] * 2)
        caesar = citations.Text("la", passages("1.1", "1.2", "2.1", "2.2"))     # every book has its own chapters
        self.assertIsNone(region(caesar, "7"))
        self.assertEqual(region(caesar, "2"), ["2.1", "2.2"])

    def test_links_keep_the_text_and_its_styles(self):
        runs = [["he went ", "tr"], ["X. A. 1.2.21", "c"], [".", ""]]
        c, = citations.find("smyth", [p(*runs)])
        cut = citations.linked(runs, [(c.start, c.end, "c1")])
        self.assertEqual("".join(r[0] for r in cut), "he went X. A. 1.2.21.")
        self.assertEqual([r for r in cut if r[1] == "x"], [["X. A. 1.2.21", "x", "c1", "c"]])


class RulesTest(unittest.TestCase):
    def test_every_line_can_be_read(self):
        for book in grammar_rules.BOOKS:
            for t in grammar_links.topics_of(book):
                self.assertTrue(t.by_word or t.feats or t.ending, t.title)
                for e in t.entries:
                    self.assertRegex(e.ref, r"^\d+(-\d+)?(/(gen|dat|acc))?(=\w+)?$", t.title)
                    self.assertTrue(e.text, (t.title, e.ref))
                    self.assertFalse(e.hidden and not e.cues, f"{t.title} {e.ref} would never show")

    @unittest.skipUnless(os.environ.get("SCRIPTORIUM_TEST_GRAMMAR"), "no grammar.db given to check against")
    def test_every_section_is_in_the_grammars(self):
        for book in grammar_rules.BOOKS:
            b = grammar_links.Book(os.environ["SCRIPTORIUM_TEST_GRAMMAR"], book)
            self.assertTrue(b.ok)
            missing = [(t.title, e.ref) for t in grammar_links.topics_of(book) for e in t.entries
                       if b.span(e.ref) is None]
            self.assertEqual(missing, [], book)


def sentence(spec: str) -> list:
    """The words of 'form/headword/part of speech/features ...' as the rules see them."""
    out = []
    for i, word in enumerate(spec.split()):
        form, head, pos, feats = word.split("/")
        out.append(grammar_links.Word(0, i, i + 1, form, match_key(head), pos, [feats_dict(feats)]))
    return out


INF, PART = "Tense=Pres|VerbForm=Inf", "Tense=Pres|VerbForm=Part"


class CuesTest(unittest.TestCase):
    """What in a sentence points to a section, and what's said of it under the text."""

    def there(self, cue: str, spec: str, form: str, lang: str = "grc") -> bool:
        sent = sentence(spec)
        k = next(i for i, w in enumerate(sent) if w.form == form)
        return grammar_links.cues_met([grammar_links._cue(cue)], sent, k, lang) is not None

    def said(self, spec: str, form: str, book: str = "smyth"):
        """The line under the text for a word of a sentence."""
        sent = sentence(spec)
        k = next(i for i, w in enumerate(sent) if w.form == form)

        class Sentence:
            def sentence(self, pidx, k):
                return sent, k
        found = grammar_links.pointer(grammar_links.topics(book, Sentence(), 0, k))
        return found and found[0]

    def test_beside_stops_at_another_verb_or_clause(self):
        self.assertTrue(self.there("beside: βούλομαι", f"βούλομαι/βούλομαι/VERB/{IND} σε/σύ/PRON/{ACC} "
                                                       f"λέγειν/λέγω/VERB/{INF}", "λέγειν"))
        self.assertTrue(self.there("beside: βούλομαι", f"λέγειν/λέγω/VERB/{INF} βούλομαι/βούλομαι/VERB/{IND}", "λέγειν"))
        self.assertFalse(self.there("beside: βούλομαι", f"βούλομαι/βούλομαι/VERB/{IND} δοκεῖν/δοκέω/VERB/{INF} "
                                                        f"λέγειν/λέγω/VERB/{INF}", "λέγειν"), "another verb between")
        self.assertFalse(self.there("beside: βούλομαι", f"βούλομαι/βούλομαι/VERB/{IND} ὅτι/ὅτι/SCONJ/ λέγειν/λέγω/VERB/{INF}",
                                    "λέγειν"), "a conjunction between")
        self.assertFalse(self.there("beside: uolo", f"uult/uolo/VERB/{IND} qui/qui/PRON/{NOM} dicere/dico/VERB/{INF}",
                                    "dicere", "la"), "a relative between")

    def test_next_and_last_pass_over_particles_and_adverbs(self):
        words = (f"ὁ/ὁ/DET/{NOM} δὲ/δέ/CCONJ/ καλῶς/καλῶς/ADV/ λέγων/λέγω/VERB/{NOM}|{PART} "
                 f"ἀνὴρ/ἀνήρ/NOUN/{NOM} γελῶν/γελάω/VERB/{NOM}|{PART}")
        self.assertTrue(self.there("next: @VerbForm=Part", words, "ὁ"))
        self.assertTrue(self.there("last: ὁ", words, "λέγων"))
        self.assertFalse(self.there("last: ὁ", words, "γελῶν"), "there's a noun between")
        self.assertFalse(self.there("next: @VerbForm=Part", f"τὸν/ὁ/DET/{ACC} ἄνδρα/ἀνήρ/NOUN/{ACC} "
                                                            f"λέγοντα/λέγω/VERB/{ACC}|{PART}", "τὸν"))

    def test_everything_that_should_agree_does(self):
        words = f"τοῦ/ὁ/DET/{GEN} ἀνδρὸς/ἀνήρ/NOUN/{GEN} λέγων/λέγω/VERB/{NOM}|{PART}"
        self.assertTrue(self.there("near: @Case==&Number==", words, "τοῦ"))
        self.assertFalse(self.there("@VerbForm=Part&Case==&Number==", words, "τοῦ"), "the number agrees, the case doesn't")

    def test_the_line_under_the_text_keeps_to_what_is_mostly_right(self):
        me = "ἐμοὶ/ἐγώ/PRON/Case=Dat|Number=Sing"
        self.assertEqual(self.said(f"{me} δοκεῖ/δοκέω/VERB/{IND}", "ἐμοὶ"), "personal pronouns", "not a speaker's feeling?")
        found = sentence(f"{me} δοκεῖ/δοκέω/VERB/{IND}")
        topic = next(t for t in grammar_links.topics_of("smyth") if t.title == "Personal pronouns")
        self.assertIn(("1486-1487", True), [(e.ref, met) for e, met in grammar_links._found(
            topic, "sure", found, 0, "grc").entries], "it's still marked in the panel")

    def test_an_infinitive_goes_with_the_verb_beside_it(self):
        words = (f"βούλομαι/βούλομαι/VERB/{IND} λέγειν/λέγω/VERB/{INF} ὅτι/ὅτι/SCONJ/ δεῖ/δεῖ/VERB/{IND} "
                 f"μένειν/μένω/VERB/{INF}")
        self.assertEqual(self.said(words, "λέγειν"), "after verbs of wishing and commanding?")
        self.assertEqual(self.said(words, "μένειν"), "as a subject?")
        self.assertEqual(self.said(f"τὸν/ὁ/DET/{ACC} ἄνδρα/ἀνήρ/NOUN/{ACC} λέγειν/λέγω/VERB/{INF}", "λέγειν"),
                         "the infinitive")
        self.assertEqual(self.said(f"τὸ/ὁ/DET/{ACC}|Gender=Neut λέγειν/λέγω/VERB/{INF}", "λέγειν"), "with the article?")

    def test_a_future_participle_is_the_word_itself(self):
        words = (f"ἦλθεν/ἔρχομαι/VERB/{IND} λύσων/λύω/VERB/{NOM}|Tense=Fut|VerbForm=Part "
                 f"φέρων/φέρω/VERB/{NOM}|{PART}")
        self.assertEqual(self.said(words, "λύσων"), "in order to (future)?")
        self.assertEqual(self.said(words, "φέρων"), "the participle")
        self.assertEqual(self.said(f"ὁ/ὁ/DET/{NOM} λύσων/λύω/VERB/{NOM}|Tense=Fut|VerbForm=Part", "λύσων"),
                         "as an adjective or, with the article, a noun?")

    def test_he_said_isnt_part_of_what_was_said(self):
        past = IND.replace("Pres", "Past") + "|Aspect=Imp"
        self.assertEqual(self.said(f"ἴσως/ἴσως/ADV/ ἂν/ἄν/PART/ ἔφη/φημί/VERB/{past}", "ἔφη"), "φημί")
        self.assertEqual(self.said(f"ἴσως/ἴσως/ADV/ ἂν/ἄν/PART/ ἦλθε/ἔρχομαι/VERB/{past}", "ἦλθε"),
                         "what would have happened?")

    def test_a_cue_can_name_a_part_of_speech(self):
        words = f"cum/cum/ADP/ legione/legio/NOUN/Case=Abl uideret/uideo/VERB/{IND}"
        self.assertTrue(self.there("beside: cum", words, "uideret", "la"))
        self.assertFalse(self.there("beside: cum/SCONJ", words, "uideret", "la"), "with, not when")
        self.assertTrue(self.there("beside: cum/SCONJ", words.replace("ADP", "SCONJ"), "uideret", "la"))

    def test_latin_after_cum_and_ut(self):
        past = "Mood=Sub|Number=Sing|Person=3|Tense=Past|VerbForm=Fin|Voice=Act"
        cum = f"cum/cum/SCONJ/ Caesar/Caesar/PROPN/{NOM} uideret/uideo/VERB/{past}"
        self.assertEqual(self.said(cum, "uideret", "ag"), "after cum: when, since, although?")
        self.assertEqual(self.said(cum, "cum", "ag"), "when, since, although, with the subjunctive?")
        ut = f"uenit/uenio/VERB/{IND} ut/ut/SCONJ/ uideret/uideo/VERB/{past}"
        self.assertEqual(self.said(ut, "uideret", "ag"), "the subjunctive", "purpose, result or command: it can't be told")
        ad = f"ad/ad/ADP/ urbem/urbs/NOUN/{ACC} capiendam/capio/VERB/{ACC}|VerbForm=Gdv est/sum/AUX/{IND}"
        self.assertEqual(self.said(ad, "capiendam", "ag"), "in the accusative, with ad?")
        self.assertEqual(self.said(f"iam/iam/ADV/ uenit/uenio/VERB/{IND}", "uenit", "ag"), "the present")
        self.assertEqual(self.said(f"iam/iam/ADV/ diu/diu/ADV/ uenit/uenio/VERB/{IND}", "uenit", "ag"),
                         "with iam diu, since …?")


class LinksTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "library.db")
        make_library(self.path)
        make_grammar(os.path.join(self.dir.name, "grammar.db"))
        self.lib = Library(self.path)
        self.smyth, self.ag = (grammar_links.Book(os.path.join(self.dir.name, "grammar.db"), b) for b in ("smyth", "ag"))

    def tearDown(self):
        self.lib.db.close()
        self.dir.cleanup()

    def words(self, urn, morph=None, read=None, in_context=False):
        lang = "la" if "latinLit" in urn else "grc"
        return grammar_links.Words(lang, self.lib.passages(urn), self.lib.lemmas(), self.lib.morphs(), morph, read,
                                   in_context)

    def topics(self, urn, pidx, form, morph=None, in_context=False):
        words = self.words(urn, morph, in_context=in_context)
        k = next(k for k, t in enumerate(words.passages[pidx][4]) if words.passages[pidx][3][t[0]:t[1]] == form)
        return grammar_links.topics("la" in urn.split(":")[2] and "ag" or "smyth", words, pidx, k)

    # ------------------------------------------------------------ from a word
    def test_what_points_to_a_section_comes_first(self):
        found = self.topics(ANABASIS, 0, "κωλύοντος")
        participle = next(f for f in found if f.topic.title == "The participle")
        self.assertEqual([(e.ref, met) for e, met in participle.entries][0], ("2070-2075", True))
        self.assertEqual(grammar_links.pointer(found), ("genitive absolute?", "2070-2075"))
        optative = next(f for f in self.topics(ANABASIS, 1, "βούλοιτο") if f.topic.title == "The optative")
        self.assertEqual(optative.entries[0][0].ref, "1824-1834")
        alone = next(f for f in self.topics(ANABASIS, 1, "λέγοι") if f.topic.title == "The optative")
        self.assertFalse(any(met for _, met in alone.entries), "ἄν is in the sentence before")

    def test_a_noun_has_its_prepositions_section(self):
        found = self.topics(ANABASIS, 0, "ὄρη")
        self.assertEqual([(found[0].topic.title, e.ref, met) for e, met in found[0].entries], [("ἐπί", "1689/acc", True)])
        self.assertEqual(grammar_links.pointer(found), ("ἐπί with the accusative", "1689/acc"))
        self.assertNotIn("ἐπί", [f.topic.title for f in self.topics(ANABASIS, 0, "οὐδενὸς")], "that's a genitive")

    def test_latin_gives_every_form_a_word_can_be(self):
        morph = FakeMorph({"urbis": [("urbs", "n-s---fg-"), ("urbs", "n-p---fa-")],
                           "legione": [("legio", "n-s---fb-")], "delenda": [("deleo", "t-sfgpfn-")]})
        found = {f.topic.title: f.sure for f in self.topics(CAESAR, 0, "urbis", morph)}
        self.assertEqual((found.get("The genitive"), found.get("The accusative")), (False, False))
        self.assertIsNone(grammar_links.pointer([f for f in self.topics(CAESAR, 0, "urbis", morph)]),
                          "nothing certain, so nothing said under the text")
        self.assertEqual(self.topics(CAESAR, 0, "cum", morph)[0].topic.title, "cum", "with an ablative: the preposition")
        self.assertIn("221=cum", [e.ref for f in self.topics(CAESAR, 0, "legione", morph) for e, _ in f.entries])
        self.assertEqual(grammar_links.tag_feats("t-sfgpfn-")["VerbForm"], "Gdv")

    def test_urbe_is_no_dative(self):
        """The tables have the dative in -e of old inscriptions."""
        morph = FakeMorph({"urbis": [("urbs", "n-s---fd-"), ("urbs", "n-s---fb-")], "urbe": [
            ("urbs", "n-s---fd-"), ("urbs", "n-s---fb-")], "filiae": [("filia", "n-s---fd-"), ("filia", "n-p---fn-")]})
        w = self.words(CAESAR, morph)
        cases = lambda form, key: [d["Case"] for d in w._readings(form, key, "NOUN", "")[1]]        # noqa: E731
        self.assertEqual(cases("urbe", "urbs"), ["Abl"])
        self.assertEqual(cases("filiae", "filia"), ["Dat", "Nom"])

    FORMS = FakeMorph({"filiae": [("filia", "n-s---fg-"), ("filia", "n-s---fd-"), ("filia", "n-p---fn-")],
                       "dona": [("donum", "n-p---nn-"), ("donum", "n-p---na-")], "legione": [("legio", "n-s---fb-")]})

    def test_a_latin_word_read_in_its_sentence_has_the_form_it_has_there(self):
        found = self.topics(CAESAR, 2, "filiae", self.FORMS, in_context=True)
        self.assertEqual([(f.topic.title, f.sure) for f in found],
                         [("The dative", True), ("The genitive", False), ("The nominative", False)])
        self.assertEqual(grammar_links.pointer(found), ("the dative", "360"))
        self.assertEqual({f.sure for f in self.topics(CAESAR, 2, "filiae", self.FORMS)}, {False},
                         "read by itself, it could be any of them")

    def test_a_reading_the_tables_rule_out_settles_nothing(self):
        found = self.topics(CAESAR, 2, "dona", self.FORMS, in_context=True)        # said to be a genitive
        self.assertEqual({(f.topic.title, f.sure) for f in found}, {("The accusative", False), ("The nominative", False)})

    def test_cum_is_what_its_sentence_made_it(self):
        sent, me = self.words(CAESAR, self.FORMS, in_context=True).sentence(2, 2)
        self.assertEqual(sent[me].pos, "SCONJ")
        sent, me = self.words(CAESAR, self.FORMS).sentence(2, 2)
        self.assertEqual(sent[me].pos, "ADP", "read by itself: with an ablative after it, the preposition")

    def test_a_search_goes_by_how_each_text_was_read(self):
        def found():
            s = next(s for s in (grammar_links.Search("ag", t, t.entries[0]) for t in grammar_links.topics_of("ag"))
                     if s.topic.title == "The dative")
            return [e[1].form for e in grammar_links.find(self.path, s, self.FORMS, self.lib.lemmas(), self.lib.morphs())
                    if e[0] == "place"]
        self.assertEqual(found(), [])
        with self.lib.db as db:
            db.execute("UPDATE works SET engine = 'latincy' WHERE urn = ?", (CAESAR,))
        self.assertEqual(found(), ["filiae"])

    def test_words_written_alike_but_filed_together_are_told_apart(self):
        titles = [f.topic.title for f in self.topics(CAESAR, 1, "quamquam")]
        self.assertNotIn("qui, quae, quod", titles)
        self.assertNotIn("quisquam, quivis, quilibet", titles)
        self.assertIn("qui, quae, quod", [f.topic.title for f in self.topics(CAESAR, 1, "qui")])

    def test_your_headword_counts(self):
        passages = self.lib.passages(ANABASIS)
        def yours(fixes):
            parsed = Parsed("grc", self.lib.lemmas(), self.lib.morphs(), None, fixes)
            return grammar_links.your_words(ANABASIS, passages, parsed)
        words = self.words(ANABASIS, read=yours(Fixes({(match_key("ὄρη"), match_key("ὄρος")): ("θεάομαι", "VERB")})))
        self.assertEqual(words.word(0, 4).key, match_key("θεάομαι"))
        self.assertIsNone(yours(Fixes()))

    def test_your_parse_counts(self):
        passages = self.lib.passages(ANABASIS)
        seq, start = passages[0][0], passages[0][4][4][0]
        parsed = Parsed("grc", self.lib.lemmas(), self.lib.morphs(), None, Fixes(parses_here={
            (ANABASIS, seq, start): ("NOUN", "Case=Voc|Number=Dual", match_key("ὄρος"))}))
        words = self.words(ANABASIS, read=grammar_links.your_words(ANABASIS, passages, parsed))
        self.assertEqual(words.word(0, 4).readings, [{"Case": "Voc", "Number": "Dual"}])
        self.assertNotEqual(self.words(ANABASIS).word(0, 4).readings, [{"Case": "Voc", "Number": "Dual"}])

    # ------------------------------------------------------------ the grammar
    def test_finding_sections(self):
        b = self.smyth
        self.assertEqual(b.resolve("1824-1834"), b.number["1824"])
        self.assertEqual(b.span("1824-1834"), (5, 6))
        self.assertEqual(b.span("1689/acc"), (3, 4))
        self.assertIsNone(b.resolve("1689/dat"), "not in this one")
        self.assertIsNone(b.resolve("9999"))
        self.assertEqual(b.headings(6), ["Optative with ἄν"])
        self.assertEqual(b.n[3], "1689", "under that number")
        self.assertEqual(grammar_links.paragraph(self.ag.blocks([0])[0][2], "cum"), 2)

    def test_the_list_of_verbs(self):
        ord_, name, itself = self.smyth.verb(match_key("κωλύω"))
        self.assertEqual((name, itself), ("κωλύω", True))
        self.assertEqual(self.smyth.verb(match_key("ἀποκωλύω")), (ord_, "κωλύω", False))
        self.assertIsNone(self.smyth.verb(match_key("φαίνω")))

    def test_a_grammar_that_isnt_set_up(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertIsNone(grammar_links.opened(empty, "smyth"))
        self.assertIsNotNone(grammar_links.opened(self.dir.name, "ag"))

    def test_where_a_text_is_quoted(self):
        text = citations.Text("grc", self.lib.passages(ANABASIS))
        quotes = self.smyth.quotes(ANABASIS, text)
        self.assertEqual([(q.cite.loc, text.passages[q.pidx][3][q.start:q.end]) for q in quotes],
                         [("1.2.21", "ἀνέβη ἐπὶ τὰ ὄρη"), ("1.2.22", "βούλοιτο ἂν λέγειν")])
        q = quotes[0]
        self.assertTrue(q.covers(0, q.start, q.start + 5))
        self.assertFalse(q.covers(0, 0, 5), "Κῦρος")
        self.assertFalse(q.covers(1, q.start, q.start + 5))

    def test_what_was_quoted_is_found_in_the_print(self):
        runs = self.smyth.blocks([5])[0][2][0][1]
        cites = citations.find("smyth", [["p", runs]])
        text = "".join(r[0] for r in runs)
        self.assertEqual([text[slice(*citations.printed(runs, c, "grc"))] for c in cites],
                         ["βούλοιτο ἂν λέγειν he'd like to X. A. 1.2.22", "οὕτω ἐστὶ so it is P. A. 17a",
                          "ἄλλο other T. 1.98"])

    # ------------------------------------------------------------ from a section
    def places(self, events):
        events = list(events)
        return [(e[1].cite, e[1].text()) for e in events if e[0] == "place"], [e[1:] for e in events if e[0] != "place"]

    def search(self, title, book=None, **kw):
        s = next(s for o in (book or self.smyth).ords for s in (book or self.smyth).searches(o) if s.title == title)
        return self.places(grammar_links.find(self.path, s, None, self.lib.lemmas(), self.lib.morphs(), **kw))

    def test_looking_for_what_a_section_is_about(self):
        self.assertEqual(self.search("optatives in a sentence with ἄν, κέ"), (
            [("17a", "ἂν [ποιοίη]."), ("1.2.22", "[βούλοιτο] ἂν λέγειν;")], [(APOLOGY, 1), (ANABASIS, 1)]))
        self.assertEqual(self.search("optatives in a sentence with ἄν, κέ", urns=[ANABASIS])[1], [(ANABASIS, 1)])
        self.assertEqual(self.search("participles in the genitive near a noun in the genitive")[0],
                         [("1.2.21", "Κῦρος ἀνέβη ἐπὶ τὰ ὄρη οὐδενὸς [κωλύοντος].")])

    def test_what_a_search_is_called(self):
        def called(title, ref):
            topic = next(t for t in grammar_links.topics_of("smyth") if t.title == title)
            return grammar_links.Search("smyth", topic, next(e for e in topic.entries if e.ref == ref)).title
        self.assertEqual(called("The infinitive", "2453-2457"), "infinitives beside πρίν")
        self.assertEqual(called("The subjunctive", "1800-1804"), "subjunctives in the aorist after μή, μηδέ, μηδείς")
        self.assertEqual(called("The subjunctive", "2337-2339"),
                         "subjunctives beside ἐάν, ἤν in a sentence with a present indicative")
        self.assertEqual(called("The dative", "1488-1494"), "datives near a perfect passive or a gerundive")

    def test_a_search_reads_verbs_by_your_headwords(self):
        def yours(fixes):
            return Parsed("grc", self.lib.lemmas(), self.lib.morphs(), None, Fixes(fixes))
        fixes = {(match_key("καλός"), match_key("καλός")): ("ἄν", "PART")}
        s = next(s for s in self.smyth.searches(5) if s.title.startswith("ἄν"))
        args = (self.path, s, None, self.lib.lemmas(), self.lib.morphs())
        self.assertEqual(self.places(grammar_links.find(*args))[1], self.places(grammar_links.find(*args, parsed=yours({})))[1])
        loose = grammar_links.Search("smyth", s.topic, grammar_links.Entry("1824", "", [], False))
        args = (self.path, loose, *args[2:])
        self.assertEqual(self.places(grammar_links.find(*args))[1], [(APOLOGY, 1), (ANABASIS, 1)])
        self.assertEqual(self.places(grammar_links.find(*args, parsed=yours(fixes)))[1], [(APOLOGY, 2), (ANABASIS, 1)])

    def test_the_quotations_in_a_section(self):
        blocks, cites = grammar_links.with_links("smyth", 5, self.smyth.blocks([5])[0][2], {ANABASIS, APOLOGY})
        self.assertEqual([(r[0], r[2]) for r in blocks[0][1] if r[1] == "x"], [("X. A. 1.2.22", "c5.0"), ("P. A. 17a", "c5.1")])
        self.assertEqual(self.places(grammar_links.quoted(self.path, list(cites.values()), "grc")), (
            [("17a", "[οὕτως ἐστὶν] καλός."), ("1.2.22", "[βούλοιτο ἂν λέγειν];")], [(APOLOGY, 1), (ANABASIS, 1)]))
        same = self.smyth.blocks([5])[0][2]
        self.assertEqual(grammar_links.with_links("smyth", 5, same, {CAESAR}), (same, {}))


class AllenGreenoughTest(unittest.TestCase):
    """Reading Allen & Greenough's file (books.AGBuilder)."""

    def blocks(self, xml):
        root = ET.fromstring(f"<body>{xml}</body>")
        grammar.space_quotes(root)
        return ["".join(r[0] for r in data) for el in root for _, data in grammar.AGBuilder().ag_blocks(el)]

    def test_a_list_in_a_list_is_there_once(self):
        self.assertEqual(self.blocks("<p>Words are—<list><item>Nouns:— <list><item>pars</item><item>nihil</item></list>"
                                     "</item><item>Adverbs</item></list></p>"),
                         ["Words are—", "   Nouns:—", "      pars", "      nihil", "   Adverbs"])

    def test_bold_words_in_a_quotation_keep_their_spaces(self):
        self.assertEqual(self.blocks("<p><quote lang='la'>urbe<emph>ēgressīs</emph>tumulus</quote></p>"),
                         ["urbe ēgressīs tumulus"])
        self.assertEqual(self.blocks("<p><foreign lang='la'>māgnam partem<emph>eōrum</emph>vīdit</foreign></p>"),
                         ["māgnam partem eōrum vīdit"])
        self.assertEqual(self.blocks("<p><quote lang='la'><emph>sceleris</emph>que</quote>, "
                                     "<foreign lang='la'>duc<emph>ibus</emph></foreign>, "
                                     "<foreign lang='la'>amāt<emph>us sum</emph></foreign></p>"),
                         ["scelerisque, ducibus, amātus sum"], "a part of a word")


if __name__ == "__main__":
    unittest.main()
