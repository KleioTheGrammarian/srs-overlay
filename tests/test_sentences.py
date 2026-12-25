"""Whole sentences from your texts, and what's new in them (texts/sentences.py): how they're cut, the list of them, and
which are given to somebody who knows some of the words. A small made-up library and cards, in a temporary folder.

Run with:  python -m unittest tests.test_sentences -v
"""
import os
import sqlite3
import tempfile
import unittest
from unittest import mock

from scriptorium.core.store import Store
from scriptorium.core.vocab import Vocab, lemma_unit
from scriptorium.lang.languages import match_key
from scriptorium.texts import sentences
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.library import Library
from tests.test_concordance import make_library

FIN = "Mood=Ind|VerbForm=Fin"
PLATO, HOMER, CAESAR = ("urn:cts:greekLit:tlg0059.tlg030", "urn:cts:greekLit:tlg0012.tlg001",
                        "urn:cts:latinLit:phi0448.phi001")
WORDS = {"λόγος": ("λόγος", "NOUN"), "λόγον": ("λόγος", "NOUN"), "λέγει": ("λέγω", "VERB", FIN),
         "λέγειν": ("λέγω", "VERB", "VerbForm=Inf"), "ἔχει": ("ἔχω", "VERB", FIN), "ἔθηκε": ("τίθημι", "VERB", FIN),
         "ὁ": ("ὁ", "DET"), "τὸν": ("ὁ", "DET"), "καὶ": ("καί", "CCONJ"), "Σωκράτης": ("Σωκράτης", "PROPN"),
         "ξβγ": ("ξβγ", "X"), "est": ("sum", "AUX", FIN), "M": ("M", "PROPN"), "Tullius": ("Tullius", "PROPN"), "vidit": ("video", "VERB", FIN), "venit": ("venio", "VERB", FIN)}
TEXTS = {
    PLATO: ("Plato", "Republic", [
        ("", "h", "ΠΟΛΙΤΕΙΑ. Α."),
        ("327a", "p", "ὁ λόγος ἔχει καλός. καὶ λόγον λέγει ὁ Σωκράτης. ὁ λόγος καλός. ὁ θεὸς τὸν λόγον λέγει"),
        ("327b", "p", "καὶ ἄνθρωπος. ὁ ξβγ λόγος ἔχει καλός. ὁ [θεὸς] λέγει καλός. ὁ λόγος ἔχει καλός.")]),
    HOMER: ("Homer", "Iliad", [("1.1", "l", "ὁ θεὸς ἄνθρωπος"), ("1.2", "l", "λόγον ἔθηκε, καὶ"),
                               ("1.3", "l", "λόγος καλός. ὁ")]),
    CAESAR: ("Caesar", "Gallic War", [("1.1", "p", "Hic M. Tullius rex est. Quem puella vidit.")]),
}


def cut(text: str, lang: str = "la", kind: str = "p") -> list[str]:
    """The sentences of a paragraph, or of these lines; one that isn't whole has a ~ before it."""
    import re
    passages = [(n, "", kind, line, [[m.start(), m.end(), 1, 1] for m in re.finditer(r"\w+", line)])
                for n, line in enumerate(text.split("\n"))]
    return [("" if c.whole else "~") + c.text for c in sentences.cut(passages, lang)]


class CuttingTest(unittest.TestCase):
    def test_where_sentences_end(self):
        self.assertEqual(cut("Rex venit. Quis est? Dux!"), ["Rex venit.", "Quis est?", "Dux!"])
        self.assertEqual(cut("ὁ λόγος· καλός. τί; οὔ.", "grc"), ["ὁ λόγος· καλός.", "τί;", "οὔ."])
        self.assertEqual(cut("ὁ λόγος;κἀκεῖνοι.πάντες.", "grc"), ["ὁ λόγος;", "κἀκεῖνοι.", "πάντες."])

    def test_what_isnt_an_end(self):
        whole = ["Dixit M. Tullius in senatu.", "Legio X. pugnavit cum Cn. Pompeio.", "A. d. III. Kal. Ian. venit rex."]
        self.assertEqual(cut(" ".join(whole)), whole)
        self.assertEqual(cut("“Quid est?” inquit. Nihil respondit."), ["“Quid est?” inquit.", "Nihil respondit."])
        self.assertEqual(cut("“τί ἐστιν;” ἔφη ὁ Κῦρος. ὁ δὲ ἀπῆλθεν.", "grc"),
                         ["“τί ἐστιν;” ἔφη ὁ Κῦρος.", "ὁ δὲ ἀπῆλθεν."])

    def test_a_text_that_begins_its_sentences_with_small_letters(self):
        self.assertEqual(cut("quo usque tandem? quam diu etiam? nihil est."),
                         ["quo usque tandem?", "quam diu etiam?", "nihil est."])
        # where they begin with capitals, a small letter goes on with the sentence
        self.assertEqual(cut("Quid? si venit rex. Nihil est. Dux venit. Rex est."),
                         ["Quid? si venit rex.", "Nihil est.", "Dux venit.", "Rex est."])

    def test_sentences_run_over_lines_and_paragraphs(self):
        self.assertEqual(cut("Arma virum\ncano. Troiae qui\nprimus venit.", kind="l"), ["Arma virum cano.", "Troiae qui primus venit."])
        passages = [(0, "1", "p", "rex venit et", [[0, 3, 1, 1]]), (1, "", "h", "II", []), (2, "2", "p", "dux est.", [[0, 3, 1, 1]])]
        c, = sentences.cut(passages, "la")              # (never past a heading)
        self.assertEqual((c.text, c.start, c.end), ("dux est.", (2, 0), (2, 8)))

    def test_quotation_marks_whose_other_one_is_elsewhere(self):
        self.assertEqual(cut("“Veni huc. Rex est.” Dixit rex."), ["Veni huc.", "Rex est.", "Dixit rex."])
        self.assertEqual(cut("“Veni huc.” Rex est."), ["“Veni huc.”", "Rex est."])

    def test_a_mark_in_the_middle_with_no_other_isnt_whole(self):
        self.assertEqual(cut("Rex “Ne fuge” dixit enim. Ne fuge me”—fugiebat enim."),
                         ["Rex “Ne fuge” dixit enim.", "~Ne fuge me”—fugiebat enim."])

    def test_damaged_text_isnt_whole(self):
        self.assertEqual(cut("Rex [venit] huc. Rex ... est. Rex † est. (Rex est. Dux est."),
                         ["~Rex [venit] huc.", "~Rex ... est.", "~Rex † est.", "~(Rex est.", "Dux est."])


class ListTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.library_path, self.path = (os.path.join(self.dir, n) for n in ("library.db", "sentences.db"))
        make_library(self.library_path, TEXTS, [], WORDS)
        self.library, self.store = Library(self.library_path), Store(os.path.join(self.dir, "cards.db"))
        self.vocab = Vocab(self.store, self.library, Lexicon(os.path.join(self.dir, "lexicon.db")))
        self.vocab.refresh()
        self.addCleanup(self.store.db.close)
        self.addCleanup(lambda: self.library.db.close())
        self.assertEqual(sentences.update(self.path, self.library_path), 3)

    def know(self, *lemmas):
        """Have these words in your cards, and know them."""
        for lemma in lemmas:
            card = self.store.add(lemma, "x", "Default")
            self.store.q("UPDATE cards SET state='review', interval=60, difficulty=5, reps=3, word=? WHERE id=?",
                         (lemma_unit(match_key(lemma)), card))
        self.store.db.commit()
        self.store.version += 1

    def text(self, f) -> str:
        passages = self.library.passages(f.urn)
        (i, a), (j, b) = f.start, f.end
        return passages[i][3][a:b] if i == j else " ".join([passages[i][3][a:], *(p[3] for p in passages[i + 1:j]),
                                                            passages[j][3][:b]])

    def readable(self, lang="grc", most=3):
        return {self.text(f): len(f.new) for f in
                sentences.readable(self.path, sentences.snapshot(self.vocab), lang, most)}

    def test_only_whole_sentences_with_a_verb_are_listed(self):
        self.know("ὁ", "λόγος", "λέγω", "ἔχω", "καί", "καλός", "θεός", "ἄνθρωπος", "τίθημι")
        self.assertEqual(self.readable(), {"ὁ λόγος ἔχει καλός.": 0, "καὶ λόγον λέγει ὁ Σωκράτης.": 0,    # (a name isn't new)
                                           "ὁ θεὸς τὸν λόγον λέγει καὶ ἄνθρωπος.": 0,
                                           "ὁ θεὸς ἄνθρωπος λόγον ἔθηκε, καὶ λόγος καλός.": 0})

    def test_how_many_words_are_new(self):
        self.know("ὁ", "λόγος", "λέγω", "καί")
        self.assertEqual(self.readable(), {"ὁ λόγος ἔχει καλός.": 2, "καὶ λόγον λέγει ὁ Σωκράτης.": 0,
                                           "ὁ θεὸς τὸν λόγον λέγει καὶ ἄνθρωπος.": 2})
        self.assertEqual(self.readable(most=1), {"καὶ λόγον λέγει ὁ Σωκράτης.": 0})
        new = {self.text(f): f.new for f in sentences.readable(self.path, sentences.snapshot(self.vocab), "grc")}
        self.assertEqual(new["ὁ λόγος ἔχει καλός."], (lemma_unit(match_key("ἔχω")), lemma_unit(match_key("καλός"))))

    def test_a_card_you_havent_learned_isnt_a_word_you_know(self):
        self.know("ὁ", "λόγος", "λέγω")
        self.store.add("καί", "and", "Default")
        self.assertEqual(self.readable()["καὶ λόγον λέγει ὁ Σωκράτης."], 1)

    def test_your_headword_fixes_count(self):
        self.know("ὁ", "λόγος", "λέγω", "ἔχω", "καλός", "ἀγαθός")
        self.assertEqual(self.readable()["ὁ λόγος ἔχει καλός."], 0)
        self.store.set_lemma_fix(match_key("ξβγ"), match_key("ξβγ"), "ἀγαθός", "ADJ")
        self.store.version += 1
        self.assertEqual(self.readable()["ὁ ξβγ λόγος ἔχει καλός."], 0)

    def test_latin(self):
        self.know("hic", "rex", "sum", "video", "puella", "quem")
        self.assertEqual(self.readable("la"), {"Hic M. Tullius rex est.": 0, "Quem puella vidit.": 0})

    def test_sentences_with_a_word(self):
        self.know("ὁ", "λόγος", "λέγω", "καί")
        found = sentences.with_word(self.path, sentences.snapshot(self.vocab), lemma_unit(match_key("λόγος")))
        self.assertEqual([(self.text(f), len(f.new)) for f in found],
                         [("καὶ λόγον λέγει ὁ Σωκράτης.", 0), ("ὁ λόγος ἔχει καλός.", 2),
                          ("ὁ θεὸς τὸν λόγον λέγει καὶ ἄνθρωπος.", 2),
                          ("ὁ θεὸς ἄνθρωπος λόγον ἔθηκε, καὶ λόγος καλός.", 4)])
        found = sentences.with_word(self.path, sentences.snapshot(self.vocab), lemma_unit(match_key("καλός")))
        self.assertEqual(found[0].new, (lemma_unit(match_key("ἔχω")),))            # the word itself isn't among the new
        self.assertEqual(sentences.with_word(self.path, sentences.snapshot(self.vocab), ""), [])
        self.assertEqual(sentences.with_word(self.path + "x", sentences.snapshot(self.vocab), "L:x"), [])

    def test_only_what_changed_is_gone_through_again(self):
        self.assertEqual(sentences.update(self.path, self.library_path), 0)
        with self.library.db as db:
            db.execute("UPDATE works SET imported = 5 WHERE urn = ?", (HOMER,))
            db.execute("DELETE FROM works WHERE urn = ?", (CAESAR,))
        self.assertEqual(sentences.update(self.path, self.library_path), 2)
        self.assertEqual(sentences.update(self.path, self.library_path), 0)
        self.know("ὁ", "λόγος", "λέγω", "ἔχω", "καί", "καλός", "θεός", "ἄνθρωπος", "τίθημι", "hic", "rex", "sum")
        self.assertEqual((len(self.readable()), self.readable("la")), (4, {}))

    def test_a_list_that_cant_be_read_is_made_again(self):
        for spoil in (self.scribble, self.other_version):
            for end in ("-wal", "-shm"):
                self.assertFalse(os.path.exists(self.path + end))
            spoil()
            self.assertEqual(sentences.update(self.path, self.library_path), 3)

    def test_reading_it_changes_nothing(self):
        """Only update() makes the list. If whoever reads it did as well, the two would be in each other's way."""
        for spoil, size in ((lambda: open(self.path, "wb").close(), 0), (self.scribble, 2100), (self.other_version, None)):
            sentences.update(self.path, self.library_path)
            spoil()
            size = os.path.getsize(self.path) if size is None else size
            self.assertEqual((self.readable(), sentences.with_word(self.path, self.vocab, "λόγος"),
                              sentences.forms(self.path, self.vocab, "grc")), ({}, [], []))
            self.assertEqual(os.path.getsize(self.path), size)
        db = sqlite3.connect(self.path)
        self.assertEqual(db.execute("SELECT count(*) FROM texts").fetchone(), (3,))
        db.close()

    def test_something_in_the_way(self):
        """It's tried again, soon by itself, and then whenever somebody asks."""
        its, update, left = sentences.Sentences(self.dir, self.library_path), sentences.update, [2]
        self.addCleanup(its.close)

        def locked(*args):
            left[0] -= 1
            if left[0] >= 0:
                raise sqlite3.OperationalError("database is locked")
            return update(*args)
        with mock.patch.object(sentences, "update", locked):
            its.bring_up_to_date(1)
            its._thread.join(20)
            self.assertEqual((its.version, its.error, left), (1, "", [-1]))
            left[0] = 3
            its.bring_up_to_date(2)
            its._thread.join(20)
            self.assertEqual((its.version, its.error), (2, "database is locked"))
            its.bring_up_to_date(2)
            its._thread.join(20)
            self.assertEqual((its.version, its.error), (3, ""))

    def scribble(self):
        with open(self.path, "wb") as f:
            f.write(b"not a database at all" * 100)

    def other_version(self):
        db = sqlite3.connect(self.path)
        db.execute("UPDATE meta SET value = '0'")
        db.commit()
        db.close()

    def test_the_apps_list(self):
        its = sentences.Sentences(self.dir, self.library_path)
        self.addCleanup(its.close)
        os.remove(self.path)
        its.bring_up_to_date(1)
        its._thread.join(20)
        self.assertEqual((its.busy, its.version, its.error), (False, 1, ""))
        its.bring_up_to_date(1)                         # nothing has changed since
        self.assertEqual((its.busy, its.version), (False, 1))
        its.bring_up_to_date(2)
        its._thread.join(20)
        self.assertEqual(its.version, 2)


if __name__ == "__main__":
    unittest.main()
