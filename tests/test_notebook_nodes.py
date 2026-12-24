"""What the app's own things show on a graph (notebook/nodes), without a window: every kind of node, on small made-up texts and
dictionaries; what's left of it when its source is gone; and what a stranger's graph may say.

Run with:  python -m unittest tests.test_notebook_nodes -v
"""
import json
import os
import random
import sqlite3
import sys
import tempfile
import time
import unittest
from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.core.reading import ReadingLog
from scriptorium.core.store import Store
from scriptorium.core.vocab import Vocab
from scriptorium.forms.words import Forms
from scriptorium.notebook import graph as graphs
from scriptorium.notebook.graph import APP, TEXT, Edge, Graph, Node, about, read, relinked
from scriptorium.notebook.markdown import parse, written
from scriptorium.notebook.nodes import KINDS, Things, base, shown
from scriptorium.notebook.nodes.base import NOT_HERE, NOWHERE
from scriptorium.notebook.nodes.texts import between, passage_of
from scriptorium.notebook.references import References
from scriptorium.texts.cutouts import Cutouts
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.finished import Finished
from scriptorium.texts.library import Library
from scriptorium.texts.my_translations import MyTranslations
from scriptorium.texts.notes import Notes, part_of
from scriptorium.texts.quotes import Quotes
from scriptorium.texts.translations import Block as English
from scriptorium.texts.translations import Lined, Mark, Translation
from tests.tables import make_forms
from tests.test_concordance import make_library
from tests.test_grammar_links import make_grammar

PLATO, HOMER, CAESAR, MEDEA = ("urn:cts:greekLit:tlg0059.tlg030", "urn:cts:greekLit:tlg0012.tlg001",
                               "urn:cts:latinLit:phi0448.phi001", "urn:cts:greekLit:tlg0006.tlg003")
TEXTS = {
    PLATO: ("Plato", "Republic", [
        ("", "h", "ΠΟΛΙΤΕΙΑ"), ("327a", "p", "ὁ λόγος ἐστὶ καλός. καὶ λόγον λέγει ὁ θεός."),
        ("327b", "p", "ἔστιν ἀγαθὸς ὁ ἄνθρωπος καὶ καλός."), ("327c", "p", "ὁ λόγος ἀγαθός.")]),
    HOMER: ("Homer", "Iliad", [(f"1.{n}", "l", line) for n, line in enumerate((
        "μῆνιν ἄειδε θεὰ", "οὐλομένην, ἣ λόγον ἔθηκε,", "καὶ λόγος ἐστί. ἄλλα δὲ", "πολλὰ ἔπαθεν.", "Ἀχιλῆος ἄλγεα",
        "ἐξ οὗ δὴ τὰ πρῶτα", "διαστήτην ἐρίσαντε", "Ἀτρεΐδης τε"), 1)]),
    CAESAR: ("Caesar", "Gallic War", [("1.1", "p", "Gallia est omnis divisa in partes tres."), ("1.2", "p", "rex amat.")]),
    MEDEA: ("Euripides", "Medea", [("", "sp", "ΤΡΟΦΟΣ"), ("1", "l", "εἴθ’ ὤφελ’ Ἀργοῦς"), ("2", "l", "Κόλχων ἐς αἶαν"),
                                  ("", "sp", "ΜΗΔΕΙΑ"), ("3", "l", "ἰώ, δύστανος ἐγὼ")]),
}
WORDS = {"λόγος": ("λόγος", "NOUN", "Case=Nom|Number=Sing"), "λόγον": ("λόγος", "NOUN", "Case=Acc|Number=Sing"),
         "ἐστὶ": ("εἰμί", "VERB"), "ἐστί": ("εἰμί", "VERB"), "ἔστιν": ("εἰμί", "VERB"), "λέγει": ("λέγω", "VERB"),
         "rex": ("rēx", "NOUN", "Case=Nom|Number=Sing"), "amat": ("amō", "VERB")}
SECTIONS = [(PLATO, 2, 13, "327b2")]
PAINT = {"yellow": "#443808", "green": "#113F2C", "blue": "#1D3866", "pink": "#552145"}
ENTRY = [["λόγος", "h"], [", ὁ, ", ""], ["I. ", "n"], ["word", "tr"], [", speech ", ""], ["1. ", "n"], ["story", "tr"],
         ["2. ", "n"],
         ["reason", "tr"], [" ", ""], ["Il. 1.1", "b"], ["II. ", "n"], ["account", "tr"]]


FIRST = """passage quote highlight word cutout text entry meaning card words forms name section term written translation
    stats""".split()                                    # the kinds that fill() has one of


def make_app(folder: str) -> NS:
    """The app's things, as nodes use them, on small files of their own."""
    make_library(os.path.join(folder, "library.db"), TEXTS, SECTIONS, WORDS)
    make_forms(folder)
    make_grammar(os.path.join(folder, "grammar.db"))
    import zlib
    with closing(sqlite3.connect(os.path.join(folder, "lexicon.db"))) as db:
        db.execute("DELETE FROM entries WHERE head = 'λόγος'")
        for name, gloss in (("ml", "word"), ("lsj", "computation")):
            db.execute("INSERT INTO entries (dict, head, key, bare, forms, gloss, runs) VALUES "
                       "(?, 'λόγος', 'λογοσ', 'λογοσ', '', ?, ?)",
                       (name, gloss, zlib.compress(json.dumps(ENTRY).encode())))
        db.commit()
    store, lib = Store(os.path.join(folder, "cards.db")), Library(os.path.join(folder, "library.db"))
    lex = Lexicon(os.path.join(folder, "lexicon.db"))
    return NS(dir=folder, store=store, library=lib, lexicon=lex, vocab=Vocab(store, lib, lex), forms=Forms(lex),
              quotes=Quotes(store),
              notes=Notes(store), cutouts=Cutouts(store), finished=Finished(store), reading=ReadingLog(store),
              my_translations=MyTranslations(store))


def close_app(app: NS):
    """Let go of its files."""
    for db in (app.store.db, app.library.db, *(p.db for p in app.lexicon.parts.values()),
               *(p.morph.db for p in app.lexicon.parts.values() if getattr(p.morph, "db", None) is not None)):
        if db is not None:
            db.close()


def fill(app: NS) -> dict[str, dict]:
    """Something of your own of each kind, and what a node is of that's of it: {its kind: of}."""
    lib, store = app.library, app.store
    rows, lemmas = lib.passages(HOMER), lib.lemmas()
    work = {**lib.work(HOMER), "urn": HOMER}
    part = part_of(rows, {}, (0, 0), (1, 9), lemmas)
    quote = app.quotes.add(work, part)
    note = app.notes.add(work, rows, part_of(rows, {}, (0, 6), (0, 11), lemmas), "blue", "the first verb\nand more")
    sentence = replace(quote, id=0, text=rows[3][3], words=[(s, e, "") for s, e, *_ in rows[3][4]], cite="1.4",
                       start=(3, 0), end=(3, 13))
    mine = app.my_translations.save(sentence, "He suffered much.")
    word = store.add("λόγος", "word; story", "Mine::One")
    store.add("rēx", "king", "Mine::Two")
    written_id = store.save_composition("grc", "ὁ λόγος καλός.")
    from tests.test_cutouts import png
    cut = app.cutouts.add(png(60, 20), work, {"name": "Venetus A", "shelfmark": "Gr. 454", "manifest": "m"},
                          ("c1", "12r"), (1, 2, 60, 20),
                          "1.1", "μῆνιν")
    app.reading.add(HOMER, "Iliad", "1.1", 90, 40)
    return {
        "passage": between(HOMER, (0, 0), (2, 15), "μῆνιν ἄειδε"), "quote": KINDS["quote"].of(quote),
        "highlight": KINDS["highlight"].of(note), "word": KINDS["word"].of(HOMER, 1, 13, "λόγον"),
        "cutout": KINDS["cutout"].of(cut, "Venetus A 12r 1.png"), "text": {"kind": "text", "urn": HOMER},
        "entry": KINDS["entry"].of({"dict": "ml", "head": "λόγος", "gloss": "word"}), "meaning": KINDS["meaning"].of("λόγος"),
        "card": KINDS["card"].of(store.get(word)), "words": {"kind": "words", "deck": "Mine"},
        "forms": KINDS["forms"].of("grc", "λόγος", "NOUN", "λόγον"), "name": KINDS["name"].of("Ἀχιλλεύς", "Ἀχιλῆος", HOMER),
        "section": KINDS["section"].of("smyth", "1824"), "term": KINDS["term"].of("aorist"),
        "written": KINDS["written"].of(store.compositions()[0], ["A finding"]), "translation": KINDS["translation"].of(mine),
        "stats": KINDS["stats"].of("known", HOMER), "written_id": written_id}


class NodesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.app = make_app(tmp.name)
        self.addCleanup(close_app, self.app)
        refs = References([(u, a, t) for u, (a, t, _) in TEXTS.items()])
        self.english = ""
        self.things = Things(self.app, PAINT, {}, lambda urn: self.english, refs.find)

    def show(self, of: dict):
        """What a node shows; it has been in a file first."""
        its = shown(self.things, json.loads(json.dumps(of)))
        self.assertIsNotNone(its, of)
        return its

    @staticmethod
    def words(its) -> str:
        """All that a node shows, as plain text."""
        def text(blocks) -> list[str]:
            out = []
            for b in blocks:
                for column in b.columns:
                    out += text(column)
                rows = [" | ".join("".join(r.text for r in cell) for cell in row) for row in b.rows]
                out += rows or [b.text] * (not b.columns)
            return out
        return "\n".join(text(its.blocks))


class EveryKindTest(NodesTest):
    def test_each_shows_and_can_be_copied(self):
        of = fill(self.app)
        for kind in FIRST:                              # (the others are in test_notebook_nodes5.py)
            with self.subTest(kind):
                its = self.show(of[kind])
                self.assertTrue(its.blocks and its.opens)
                self.assertTrue(self.words(its).strip())
                copy = written(its.blocks)
                words = " ".join("".join(r.text for r in b.runs) if not b.rows else " ".join(
                    r.text for row in b.rows for cell in row for r in cell) for b in parse(copy)).split()
                if kind != "cutout":
                    self.assertEqual(words, " ".join(self.words(its).replace("|", " ").split()).split())

    def test_each_can_be_found_and_changed(self):
        fill(self.app)
        for kind, typed in {"passage": "Il. 1.2-3", "quote": "μηνιν", "highlight": "first", "word": "Il. 1.2",
                            "cutout": "venetus",
                            "text": "hom", "entry": "lo/gos", "meaning": "λόγος", "card": "λόγος", "words": "mine",
                            "forms": "λόγου",
                            "name": "Ἀχιλλεύς", "section": "1824", "term": "aor", "written": "λόγος",
                            "translation": "suffered",
                            "stats": "due"}.items():
            with self.subTest(kind):
                offers = KINDS[kind].offers(self.things, typed)
                self.assertTrue(offers and offers[0].name)
                of = offers[0].of | ({"file": "x.png"} if kind == "cutout" else {})
                self.show(of)
                for o in KINDS[kind].options(self.things, of):
                    self.show(o.of)
                KINDS[kind].offers(self.things, "")
                self.assertEqual(KINDS[kind].offers(self.things, "ζζζ qqq"), [])

    def test_what_is_gone_shows_nothing(self):
        """(The graph keeps a copy for that.)"""
        of, app = fill(self.app), self.app
        app.quotes.remove(f"quote:{of['quote']['id']}")
        app.notes.remove(app.notes.all()[0].id)
        app.cutouts.remove("cutout:1")
        app.store.delete_composition(of["written_id"])
        app.my_translations.remove(app.my_translations.all()[0].id)
        for kind in ("quote", "highlight", "cutout", "written", "translation"):
            self.assertIsNone(shown(self.things, of[kind]), kind)
        app.store.delete_deck("Mine")
        for kind in ("card", "words"):
            self.assertIsNone(shown(self.things, of[kind]), kind)
        app.library.delete_work(HOMER)
        app.library.reload()
        for kind in ("passage", "word", "text", "stats"):
            self.assertIsNone(shown(self.things, of[kind]), kind)
        for d, key in (("entry", "dict"), ("section", "book")):
            self.assertIsNone(shown(self.things, of[d] | {key: "other"}))
        self.assertIsNone(shown(self.things, of["entry"] | {"head": "nothing"}))

    def test_a_strangers_graph_can_say_anything(self):
        of, rng = fill(self.app), random.Random(4)
        odd = [None, "", "x", -1, 10 ** 30, 1.5, True, [], {}, [[]], ["a", 2], "ζ" * 5000, float("nan"), [0, 0], {"a": 1}]
        for _ in range(4000):
            its = dict(of[rng.choice(FIRST)])
            for _ in range(rng.randrange(1, 3)):
                its[rng.choice([*its, "sense", "tables", "only", "said", "english", "words", "deck"])] = rng.choice(odd)
            shown(self.things, its)
        self.assertIsNone(shown(self.things, {"kind": "a later version's"}))
        self.assertIsNone(shown(self.things, {}))


class PassageTest(NodesTest):
    def passage(self, urn: str, loc: str, **more) -> dict:
        return passage_of(self.things.part(urn, *self.things.span(urn, loc)), **more)

    def test_places(self):
        for urn, loc, title, text in (
                (HOMER, "1.2", "Homer, Iliad 1.2", "οὐλομένην, ἣ λόγον ἔθηκε,"), (HOMER, "1.7-1.99", "Homer, Iliad 1.7–8",
                                                                                  None),
                (HOMER, "1.4-1.5", "Homer, Iliad 1.4–5", "πολλὰ ἔπαθεν.\nἈχιλῆος ἄλγεα"),
                (PLATO, "327b2", "Plato, Republic 327b2", "327b2 ὁ ἄνθρωπος καὶ καλός."),
                (PLATO, "327a", "Plato, Republic 327a", "327a  ὁ λόγος ἐστὶ καλός. καὶ λόγον λέγει ὁ θεός."),
                (CAESAR, "1.2", "Caesar, Gallic War 1.2", "1.2  rex amat.")):
            with self.subTest(loc=loc, urn=urn):
                its = self.show(self.passage(urn, loc))
                self.assertEqual(its.title, title)
                if text is not None:
                    self.assertEqual(self.words(its), text)
        self.assertIsNone(self.things.span("urn:cts:greekLit:none", "1.1"))

    def test_a_whole_poem_or_chapter(self):
        """A number that's short for several places is all of them, and of something long, how it begins."""
        self.assertEqual(self.show(self.passage(HOMER, "1")).title, "Homer, Iliad 1.1–8")
        with mock.patch.object(base, "LONG_PLACE", 5), mock.patch.object(base, "BEGINNING", 3):
            self.assertEqual(self.show(self.passage(HOMER, "1")).title, "Homer, Iliad 1.1–3")
            self.assertEqual(self.show(self.passage(HOMER, "1.1-1.8")).title, "Homer, Iliad 1.1–8")

    def test_verse_has_numbers_and_who_speaks(self):
        its = self.show(self.passage(HOMER, "1.3-1.6"))
        self.assertEqual([b.mark for b in its.blocks], ["3", "", "5", ""])
        self.assertEqual(self.words(self.show(self.passage(MEDEA, "2-3"))), "ΤΡΟΦΟΣ\nΚόλχων ἐς αἶαν\nΜΗΔΕΙΑ\nἰώ, δύστανος ἐγὼ")

    def test_its_words_can_be_clicked(self):
        """Each run of a word knows which letter of the quote it is, whatever's between: numbers, speakers, sections."""
        for urn, loc in ((HOMER, "1.1-1.8"), (MEDEA, "1-3"), (PLATO, "327a-327c"), (CAESAR, "1.1-1.2")):
            its = self.show(self.passage(urn, loc))
            runs = [r for b in its.blocks for r in b.runs if r.at != NOWHERE]
            self.assertEqual([(r.at, r.at + len(r.text)) for r in runs], [(a, b) for a, b, _ in its.quote.words])
            self.assertTrue(all(its.quote.text[r.at:r.at + len(r.text)] == r.text for r in runs))

    def test_colours_and_highlights(self):
        of = fill(self.app)
        its = self.show(of["passage"])
        runs = {r.text: r for b in its.blocks for r in b.runs}
        self.assertEqual((runs["ἄειδε"].back, runs["μῆνιν"].back), (PAINT["blue"], ""))
        self.assertTrue(runs["λόγον"].look.startswith("#"))
        self.assertIn("the first verb", self.words(its))
        plain = self.show(of["passage"] | {"notes": False, "colors": False})
        self.assertEqual({(r.look, r.back) for b in plain.blocks for r in b.runs}, {("", "")})
        self.app.store.set_setting("reader_colors", "2")
        cases = {r.text: r.look for b in self.show(of["passage"]).blocks for r in b.runs}
        self.assertTrue(cases["λόγον"] != cases["λόγος"] and cases["ἄειδε"] == "")

    def test_more_lines_and_fewer(self):
        source, of = KINDS["passage"], self.passage(HOMER, "1.2-1.3", notes=False)
        more = source.longer(self.things, of, 4)
        self.assertEqual((self.show(more).title, more["notes"]), ("Homer, Iliad 1.2–7", False))
        self.assertEqual(self.show(source.longer(self.things, more, 5)).title, "Homer, Iliad 1.2–8", "to its end")
        self.assertIsNone(source.longer(self.things, source.longer(self.things, more, 5), 5))
        self.assertEqual(self.show(source.longer(self.things, more, -5)).title, "Homer, Iliad 1.2")
        self.assertIsNone(source.longer(self.things, self.passage(HOMER, "1.2"), -5))

    def test_when_the_text_has_been_read_again(self):
        """It's found by how it begins, wherever that is now."""
        of = self.passage(HOMER, "1.4-1.5")
        with self.app.library.db as db:
            work = "work_id = (SELECT id FROM works WHERE urn = ?)" if self._has("passages", "work_id") else "urn = ?"
            db.execute(f"UPDATE passages SET seq = seq + 100 WHERE {work}", (HOMER,))
        self.app.library.reload()
        self.assertEqual(self.words(self.show(of)), "πολλὰ ἔπαθεν.\nἈχιλῆος ἄλγεα")
        self.assertIsNone(shown(self.things, of | {"opening": "other words"}))

    def _has(self, table: str, column: str) -> bool:
        return column in [r[1] for r in self.app.library.db.execute(f"PRAGMA table_info({table})")]

    def test_the_english(self):
        of = self.passage(HOMER, "1.2-1.3", english="below")
        self.english = None
        self.assertIn("Getting the translation", self.words(self.show(of)))
        self.english = NOT_HERE
        self.assertEqual([r.link.kind for b in self.show(of).blocks for r in b.runs if r.link], ["get"])
        rows = [English("l", f"line {n}") for n in range(1, 9)]
        its = Translation(rows, [Mark((("book", "1"), ("line", str(n))), n - 1, 0) for n in range(1, 9)], {})
        self.english = Lined(self.things.numbering(HOMER), its)
        got = self.words(self.show(of))
        self.assertTrue(got.endswith("line 2\nline 3"), got)
        beside = self.show(of | {"english": "beside"})
        self.assertEqual([b.kind for b in beside.blocks], ["beside"])
        self.assertIn("line 2", written(beside.blocks))

    def test_a_word_in_its_place(self):
        its = self.show(KINDS["word"].of(HOMER, 1, 13, "λόγον"))
        said = self.words(its)
        self.assertTrue(said.startswith("λόγον\nλόγος  "), said)
        self.assertIn("accusative singular", said)
        self.assertEqual([r.text for b in its.blocks for r in b.runs if r.style == "b" and r.at != NOWHERE], ["λόγον"])
        self.show(KINDS["word"].of(HOMER, 4, 2, "λόγον"))         # not where it was: the nearest
        self.assertIsNone(shown(self.things, KINDS["word"].of(HOMER, 1, 13, "ἄνδρα")))


class WordsTest(NodesTest):
    def test_the_senses_of_an_entry(self):
        source, of = KINDS["entry"], KINDS["entry"].of({"dict": "ml", "head": "λόγος", "gloss": "word"})
        its = self.show(of)
        self.assertEqual([b.sense for b in its.blocks], ["", "I.", "1.", "2.", "II."])
        only = [o.of for o in source.options(self.things, of) if o.name.startswith("2.")][0]
        self.assertEqual(self.words(self.show(only)), "λόγος\n2. reason Il. 1.1")
        others = {o.name for o in source.options(self.things, of) if o.under == "Dictionary"}
        self.assertEqual(others, {"Middle Liddell", "LSJ"})
        self.assertEqual(self.words(self.show(of | {"sense": "IX."})), self.words(its), "no such sense: all of it")

    def test_a_long_entry(self):
        runs = [["λόγος", "h"]] + [x for n in range(1, 300) for x in ([f"{n}. ", "n"], ["words " * 30, ""])]
        import zlib
        with self.app.lexicon.part("grc").db as db:
            db.execute("UPDATE entries SET runs = ? WHERE dict = 'lsj' AND head = 'λόγος'",
                       (zlib.compress(json.dumps(runs).encode()),))
        its = self.show({"kind": "entry", "dict": "lsj", "head": "λόγος", "gloss": ""})
        self.assertLess(len(self.words(its)), 6000)
        self.assertTrue(self.words(its).endswith("The rest is in the dictionary."))

    def test_a_card(self):
        of, store = fill(self.app)["card"], self.app.store
        self.assertNotIn("story", self.words(self.show(of)))
        self.assertIn("story", self.words(self.show(of | {"turned": True})))
        self.assertIn("not studied yet", self.words(self.show(of)))
        card = store.get(of["id"])
        store.save_review(card, store.after_answer(card, 8, time.time()), 8)
        self.assertNotIn("not studied yet", self.words(self.show(of)))
        other = store.add("ἄλλος", "another", "Mine")
        its = self.show(of | {"id": other})                       # in another copy of the cards its number is another's
        self.assertEqual(its.opens, ("card", card.id))

    def test_forms(self):
        source = KINDS["forms"]
        its = self.show(source.of("grc", "λόγος", "NOUN", "λόγον"))
        lit = [r.text for b in its.blocks for row in b.rows for cell in row for r in cell if r.back]
        self.assertEqual(lit, ["λόγον"])
        verb = source.of("la", "amō", "VERB", "amābat")
        self.assertIn("Imperfect indicative active", self.words(self.show(verb)))
        options = source.options(self.things, verb)
        self.assertEqual([o.name for o in options if o.on], ["Imperfect indicative active"])
        both = next(o.of for o in options if o.name == "Present indicative active")
        self.assertEqual(sum(bool(b.rows) for b in self.show(both).blocks), 2)
        self.assertIsNone(shown(self.things, source.of("xx", "amō")))

    def test_a_list(self):
        fill(self.app)
        its = self.show({"kind": "words", "words": ["λόγος", "rēx"]})
        self.assertEqual((its.title, "meaning of λόγος" in self.words(its)), ("2 words", True))
        self.assertIn("king", self.words(self.show({"kind": "words", "deck": "Mine::Two"})))
        offer = KINDS["words"].offers(self.things, "λόγος, rex")[0]
        self.assertEqual(offer.of["words"], ["λόγος", "rēx"])


class OwnWorkTest(NodesTest):
    def test_what_the_checker_said(self):
        of, store = fill(self.app)["written"], self.app.store
        self.assertIn("A finding", self.words(self.show(of)))
        self.assertIn("found nothing", self.words(self.show(of | {"said": []})))
        store.save_composition("grc", "ὁ λόγος κακός.", of["id"])
        self.assertNotIn("A finding", self.words(self.show(of)), "it's of the sentence as it was")

    def test_statistics(self):
        fill(self.app)
        for which in KINDS["stats"].WHICH:
            its = self.show(KINDS["stats"].of(which, HOMER))
            self.assertTrue(its.chart is not None and all(len(b) == 4 for b in its.chart.bars), which)
        self.assertEqual(len(self.show(KINDS["stats"].of("reading")).chart.bars), 30)
        self.assertEqual(self.show(KINDS["stats"].of("reading")).chart.bars[-1][1], 40)
        self.assertEqual(sum(b[1] for b in self.show(KINDS["stats"].of("levels")).chart.bars), 2)
        self.assertEqual(self.show(KINDS["stats"].of("due", deck="Mine::One")).title, "Cards due: Mine › One")
        self.assertIsNone(shown(self.things, KINDS["stats"].of("due", deck="Not one")))

    def test_a_section_and_part_of_it(self):
        of = KINDS["section"].of("ag", "221")
        self.assertIn("cum legiōne", self.words(self.show(of)))
        options = KINDS["section"].options(self.things, of)
        self.assertEqual(len(options), 4)
        self.assertEqual(self.words(self.show(options[3].of)).split("\n")[0],
                         "Cum, with the ablative cum legiōne (B. G. 1.1).")


class FileTest(unittest.TestCase):
    """How such nodes, and lines from words, are kept in a graph's file."""

    def test_there_and_back(self):
        g = Graph()
        g.nodes["a"] = Node("a", APP, 0, 0, 300, 100, "μῆνιν *ἄειδε*", title="Il. 1.1 [x] *y*", of={"kind": "passage",
                                                                                                    "urn": "u",
                                                                                                    "from": [0, 1]})
        g.nodes["b"] = Node("b", APP, 0, 200, 300, 100, "## a", of={"kind": "meaning", "head": "a"})
        g.edges["e"] = Edge("e", "a", "b", a_word=("μῆνιν", 0), b_word=("a", 2))
        g.edges["f"] = Edge("f", "b", "a")
        back = read(g.dump())
        self.assertEqual((back.nodes, back.edges), (g.nodes, g.edges))
        its = {n["id"]: n for n in json.loads(g.dump())["nodes"]}
        self.assertEqual((its["a"]["type"], its["b"]["text"]), ("text", "## a"))
        self.assertTrue(its["a"]["text"].startswith("**Il. 1.1") and "ἄειδε" in its["a"]["text"],
                        "another program can read it")

    def test_changed_by_another_program(self):
        g = Graph()
        g.nodes["a"] = Node("a", APP, 0, 0, 300, 100, "one", title="T", of={"kind": "term", "term": "aorist"})
        raw = json.loads(g.dump())
        raw["nodes"][0]["text"] = "something else"
        self.assertEqual(read(json.dumps(raw)).nodes["a"].text, "something else")
        for odd in (None, 3, [], "x"):
            raw["nodes"][0]["scriptorium"]["of"] = odd
            self.assertEqual(read(json.dumps(raw)).nodes["a"].of, {})
        for odd in (3, ["x"], ["", 1], ["x", -1], ["x", True], [1, 1]):
            text = json.dumps({"nodes": [raw["nodes"][0], {**raw["nodes"][0], "id": "b"}],
                               "edges": [{"id": "e", "fromNode": "a", "toNode": "b", "scriptorium": {"fromWord": odd}}]})
            self.assertEqual(read(text).edges["e"].a_word, ())

    def test_searching_and_links(self):
        g = Graph()
        g.nodes["a"] = Node("a", APP, 0, 0, 300, 100, "![[Cut 1.png]]\n\nμῆνιν", title="Venetus A", of={"kind": "cutout"})
        words, links = about(g.dump())
        self.assertTrue("Venetus A" in words and "μῆνιν" in words and ("Cut 1.png", 1) in links)
        after = read(relinked(g.dump(), lambda what, kind: "Cut 2.png" if what == "Cut 1.png" else None))
        self.assertIn("![[Cut 2.png]]", after.nodes["a"].text)

    def test_adding_one(self):
        g = Graph()
        g.nodes["a"], g.nodes["b"] = Node("a", TEXT, 0, 0, 9, 9, "x"), Node("b", TEXT, 50, 0, 9, 9, "y")
        g.edges["e"] = Edge("e", "a", "b")
        text = g.dump(lambda e: ("right", "left"))
        after = graphs.added(text, Node("c", TEXT, 0, 50, 9, 9, "z"))
        self.assertEqual(set(read(after).nodes), {"a", "b", "c"})
        self.assertEqual(json.loads(after)["edges"], json.loads(text)["edges"])


if __name__ == "__main__":
    unittest.main()
