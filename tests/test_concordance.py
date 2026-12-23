"""Finding a card's word in your texts (texts/concordance.py), against a small made-up library in
a temporary folder: no real library or cards are read or written.

Run with:  python -m unittest tests.test_concordance -v
"""
import json
import os
import re
import sqlite3
import tempfile
import threading
import unittest
from collections import Counter

from scriptorium.core.vocab import form_unit, lemma_unit
from scriptorium.lang.languages import match_key
from scriptorium.texts import concordance, schema
from scriptorium.texts.library import Library
from scriptorium.texts.passages import SENTENCE_MAX, sentence_around, shorten

# form -> (headword, part of speech); any other word is a noun of its own
WORDS = {"λόγος": ("λόγος", "NOUN"), "λόγον": ("λόγος", "NOUN"), "λόγου": ("λόγος", "NOUN"),
         "Λόγος": ("λόγος", "PROPN"),           # a name spelt like the word: not the word
         "λόγιον": ("λέγω", "VERB"),            # the lemmatizer's mistake, fixed below
         "λέγει": ("λέγω", "VERB"), "ἐστὶ": ("εἰμί", "VERB"), "ἐστί": ("εἰμί", "VERB"),
         "ἔστιν": ("εἰμί", "VERB"), "εἶναι": ("εἰμί", "VERB"), "ὁ": ("ὁ", "DET"), "καὶ": ("καί", "CCONJ"),
         "est": ("sum", "AUX")}
PLATO, HOMER, CAESAR = ("urn:cts:greekLit:tlg0059.tlg030", "urn:cts:greekLit:tlg0012.tlg001",
                        "urn:cts:latinLit:phi0448.phi001")
LONG = "ἀγαθὸς " * 40 + "λόγος " + "ἀγαθὸς " * 40 + "ἀνήρ."
TEXTS = {
    PLATO: ("Plato", "Republic", [
        ("", "h", "ΠΟΛΙΤΕΙΑ"),
        ("327a", "p", "ὁ λόγος ἐστὶ καλός. καὶ λόγον λέγει ὁ θεὸς καὶ λόγου ἀκούει."),
        ("327b", "p", "Λόγος ἦλθεν. ἔστιν ἀγαθὸς ὁ λόγιον."),
        ("327c", "p", LONG),
        ("328a", "p", "ὁ λόγος ἀγαθός. ὁ λόγος κακὸς εἶναι.")]),
    HOMER: ("Homer", "Iliad", [
        ("1.1", "l", "μῆνιν ἄειδε θεὰ"),
        ("1.2", "l", "οὐλομένην, ἣ λόγον ἔθηκε,"),
        ("1.3", "l", "καὶ λόγος ἐστί. ἄλλα δὲ"),
        ("1.4", "l", "πολλὰ ἔπαθεν.")]),
    CAESAR: ("Caesar", "De bello Gallico", [("1.1.1", "p", "Gallia est omnis divisa in partes tres.")]),
}
SECTIONS = [(PLATO, 3, 100, "327d")]            # 327d starts inside 327c's paragraph
WORD = lemma_unit(match_key("λόγος"))


def make_library(path: str, texts: dict = TEXTS, sections=SECTIONS, words: dict = WORDS) -> dict:
    """A library.db like the import tool's; the lemma id of each headword. words: what each form is, (headword, part of
    speech) and, if it says, its parse."""
    db = sqlite3.connect(path)
    schema.prepare(db)
    lemmas: dict[str, int] = {}
    morphs: dict[tuple, int] = {}

    def lemma_id(lemma, pos):
        k = match_key(lemma)
        if k not in lemmas:
            lemmas[k] = len(lemmas) + 1
            db.execute("INSERT INTO lemmas VALUES (?, ?, ?, ?)", (lemmas[k], lemma, k, pos))
        return lemmas[k]

    def morph_id(pos, feats=""):
        if (pos, feats) not in morphs:
            morphs[pos, feats] = len(morphs) + 1
            db.execute("INSERT INTO morphs VALUES (?, ?, ?)", (morphs[pos, feats], pos, feats))
        return morphs[pos, feats]

    for urn, (author, title, passages) in texts.items():
        forms = Counter()
        n = 0
        for seq, (cite, kind, text) in enumerate(passages):
            toks = []
            if kind != "h":
                for m in re.finditer(r"\w+", text):
                    lemma, pos, *feats = words.get(m.group(), (m.group().lower(), "NOUN"))
                    lid = lemma_id(lemma, "NOUN" if pos == "PROPN" else pos)
                    toks.append([m.start(), m.end(), lid, morph_id(pos, *feats)])
                    forms[(lid, match_key(m.group()), pos)] += 1
                    n += 1
            db.execute("INSERT INTO passages (urn, seq, cite, kind, text, toks) VALUES (?, ?, ?, ?, ?, ?)",
                       (urn, seq, cite, kind, text, json.dumps(toks, separators=(",", ":"))))
        db.execute("INSERT INTO works (urn, author, title, n_tokens) VALUES (?, ?, ?, ?)", (urn, author, title, n))
        db.executemany("INSERT INTO work_forms VALUES (?, ?, ?, ?, ?)",
                       [(urn, lid, fk, pos, c) for (lid, fk, pos), c in forms.items()])
    db.executemany("INSERT INTO sections VALUES (?, ?, ?, ?)", sections)
    db.commit()
    db.close()
    return lemmas


class ConcordanceTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "library.db")
        make_library(self.path)
        self.lib = Library(self.path)
        # your fixes in the reader: λόγιον is λόγος everywhere; the first λόγος of 328a is λέγω
        self.fixes = {(match_key("λόγιον"), match_key("λέγω")): ("λόγος", "NOUN")}
        self.fixes_here = {(PLATO, 4, 2): ("λέγω", "VERB", match_key("λόγος"), match_key("λόγος"))}

    def tearDown(self):
        self.lib.db.close()
        self.dir.cleanup()

    def search(self, unit=WORD, **kw):
        kw.setdefault("fixes", self.fixes)
        kw.setdefault("fixes_here", self.fixes_here)
        return list(concordance.search(self.path, unit, self.lib.lemmas(), self.lib.morphs(), **kw))

    def places(self, events):
        return [e[1] for e in events if e[0] == "place"]

    def test_a_headword_card_finds_every_form(self):
        events = self.search()
        texts = [(p.urn, p.text(), p.cite) for p in self.places(events)]
        self.assertEqual(texts[0], (HOMER, "μῆνιν ἄειδε θεὰ οὐλομένην, ἣ [λόγον] ἔθηκε, καὶ [λόγος] ἐστί.", "1.2"),
                         "a sentence over three lines, the word twice in it: one row, both in brackets")
        self.assertEqual(texts[1:4], [
            (PLATO, "ὁ [λόγος] ἐστὶ καλός.", "327a"),
            (PLATO, "καὶ [λόγον] λέγει ὁ θεὸς καὶ [λόγου] ἀκούει.", "327a"),
            (PLATO, "ἔστιν ἀγαθὸς ὁ [λόγιον].", "327b")])           # your fix: λόγος everywhere
        urn, long, cite = texts[4]
        self.assertEqual((urn, cite), (PLATO, "327d"), "the cite of the section the word is in")
        self.assertTrue(long.startswith("…") and long.endswith("…") and "[λόγος]" in long)
        self.assertLessEqual(len(long), SENTENCE_MAX)
        self.assertEqual(texts[5], (PLATO, "ὁ [λόγος] κακὸς εἶναι.", "328a"),
                         "the λόγος you made λέγω is left out; the other is there")
        self.assertEqual(len(texts), 6, "the name Λόγος isn't the word")
        self.assertEqual([e for e in events if e[0] == "work"], [("work", HOMER, 2), ("work", PLATO, 6)])
        self.assertNotIn(("more",), events)
        p = self.places(events)[1]
        self.assertEqual((p.pidx, p.start, p.form), (1, 2, "λόγος"))
        self.assertEqual(p.text(brackets=False), "ὁ λόγος ἐστὶ καλός.")

    def test_without_your_fixes(self):
        texts = [p.text() for p in self.places(self.search(fixes={}, fixes_here={}))]
        self.assertNotIn("ἔστιν ἀγαθὸς ὁ [λόγιον].", texts)
        self.assertIn("ὁ [λόγος] ἀγαθός.", texts)

    def test_a_form_card_finds_just_that_form(self):
        unit = form_unit(match_key("εἰμί"), "εστι")
        texts = [p.text() for p in self.places(self.search(unit))]
        self.assertEqual(texts, ["μῆνιν ἄειδε θεὰ οὐλομένην, ἣ λόγον ἔθηκε, καὶ λόγος [ἐστί].",
                                 "ὁ λόγος [ἐστὶ] καλός.", "[ἔστιν] ἀγαθὸς ὁ λόγιον."])
        every = [p.text() for p in self.places(self.search(lemma_unit(match_key("εἰμί"))))]
        self.assertIn("ὁ λόγος κακὸς [εἶναι].", every)
        self.assertEqual(len(every), 4)

    def test_latin(self):
        texts = [(p.text(), p.cite) for p in self.places(self.search(lemma_unit(match_key("sum"))))]
        self.assertEqual(texts, [("Gallia [est] omnis divisa in partes tres.", "1.1.1")])

    def test_the_limit_counts_everything_but_lists_the_first(self):
        events = self.search(limit=2)
        self.assertEqual(len(self.places(events)), 2)
        self.assertEqual(events[-1], ("more",))
        self.assertEqual([e for e in events if e[0] == "work"], [("work", HOMER, 2), ("work", PLATO, 6)])
        self.assertNotIn(("more",), self.search(limit=6))

    def test_one_text(self):
        events = self.search(urns=[PLATO], limit=None)
        self.assertEqual({p.urn for p in self.places(events)}, {PLATO})
        self.assertEqual([e for e in events if e[0] == "work"], [("work", PLATO, 6)])

    def test_stopped(self):
        stop = threading.Event()
        stop.set()
        self.assertEqual(self.search(stop=stop), [])

    def test_a_word_in_no_text(self):
        self.assertEqual(self.search(lemma_unit(match_key("θάλασσα"))), [])
        self.assertEqual(self.search(""), [])

    def test_the_library_gets_an_index_for_it(self):
        db = sqlite3.connect(self.path)
        db.execute("DROP INDEX work_forms_lemma")       # a library from before
        db.commit()
        db.close()
        self.lib.reload()
        names = {r[1] for r in self.lib.db.execute("PRAGMA index_list(work_forms)")}
        self.assertIn("work_forms_lemma", names)


class SentenceTest(unittest.TestCase):
    def test_bracketed(self):
        self.assertEqual(concordance.bracketed("abc def ghi", [(4, 7)]), "abc [def] ghi")
        self.assertEqual(concordance.bracketed("abc def abc", [(8, 11), (0, 3)]), "[abc] def [abc]")

    def test_shorten(self):
        s = "x " * 100 + "WORD" + " y" * 100
        at = s.index("WORD")
        out, words = shorten(s, [(at, at + 4), (2, 3)])
        self.assertLessEqual(len(out), SENTENCE_MAX)
        self.assertEqual([out[a:b] for a, b in words], ["WORD"], "a word cut off is left out")
        self.assertEqual(shorten("short.", [(0, 5)]), ("short.", [(0, 5)]))

    def test_sentence_around(self):
        passages = [(0, "1.1", "l", "ἄνδρα μοι ἔννεπε. μοῦσα", []), (1, "1.2", "l", "πολύτροπον, ὃς μάλα", []),
                    (2, "1.3", "l", "πολλὰ πλάγχθη. ἐπεὶ", [])]
        sent, at, cite, span = sentence_around(passages, 1, 0, 10, (0, 3))
        self.assertEqual(sent, "μοῦσα πολύτροπον, ὃς μάλα πολλὰ πλάγχθη.")
        self.assertEqual(sent[at:at + 10], "πολύτροπον")
        self.assertEqual((cite, span), ("1.2", ((0, 18), (2, 14))))
        # only the lines of the page: a sentence started on the page before isn't looked for there
        sent, _, _, _ = sentence_around(passages, 1, 0, 10, (1, 3))
        self.assertEqual(sent, "πολύτροπον, ὃς μάλα πολλὰ πλάγχθη.")


if __name__ == "__main__":
    unittest.main()
