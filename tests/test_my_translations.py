"""Your own translations of sentences (texts/my_translations.py), in a temporary folder.

Run with:  python -m unittest tests.test_my_translations -v"""
import os
import tempfile
import unittest

from scriptorium.core.store import Store
from scriptorium.texts.my_translations import MyTranslations
from scriptorium.texts.quotes import Quote

WORK = {"author": "Plato", "title": "Republic", "author_grc": "Πλάτων", "title_grc": "Πολιτεία"}


def sentence(text: str, cite: str = "327a", at: int = 0) -> Quote:
    return Quote(-5, "urn:cts:greekLit:tlg0059.tlg030", WORK, cite, False, text, [(0, 1, "ὁ")], (3, at), (3, at + len(text)),
                 text[:20], 0.0)


class MyTranslationsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "cards.db")
        self.store = Store(self.path)
        self.addCleanup(lambda: self.store.db.close())
        self.mine = MyTranslations(self.store)

    def test_kept_with_its_sentence(self):
        version, quote = self.store.version, sentence("ὁ λόγος καλός.")
        self.mine.save(quote, "  The word is good. ", now=100)
        self.assertEqual(self.store.version, version, "it isn't a change to your cards")
        self.store.db.close()
        self.store = Store(self.path)
        m, = MyTranslations(self.store).all()
        self.assertEqual((m.mine, m.changed, m.quote.text, m.quote.cite, m.quote.source),
                         ("The word is good.", 100, quote.text, "327a", "Plato, Republic"))
        self.assertEqual((m.quote.words, m.quote.start, m.quote.end), ([(0, 1, "ὁ")], quote.start, quote.end))

    def test_changed_and_listed_by_when(self):
        one, two = sentence("ὁ λόγος."), sentence("ὁ ἵππος.", at=9)
        self.mine.save(one, "The word", now=1)
        self.mine.save(two, "The horse", now=2)
        self.mine.save(one, "The speech", now=3)
        self.assertEqual([m.mine for m in self.mine.all()], ["The speech", "The horse"])
        self.mine.save(two, "The horse", now=4)                     # as it was: it hasn't changed
        self.assertEqual([m.changed for m in self.mine.all()], [3, 2])
        self.assertEqual(self.mine.places(), {(one.urn, 3, 0), (one.urn, 3, 9)})

    def test_the_same_words_somewhere_else_are_another(self):
        self.mine.save(sentence("ταῦτα εἶπεν."), "a", now=1)
        self.assertIsNone(self.mine.of(sentence("").urn, "ταῦτα εἶπεν.", "400b"))
        self.mine.save(sentence("ταῦτα εἶπεν.", "400b"), "b", now=2)
        self.assertEqual(self.mine.count(), 2)

    def test_emptied_its_removed(self):
        quote = sentence("ὁ λόγος.")
        self.assertIsNone(self.mine.save(quote, "  "))
        self.assertEqual(self.mine.count(), 0)
        kept = self.mine.save(quote, "The word")
        self.assertEqual(self.mine.of(quote.urn, quote.text, quote.cite).id, kept.id)
        self.mine.save(quote, "")
        self.assertEqual(self.mine.count(), 0)


if __name__ == "__main__":
    unittest.main()
