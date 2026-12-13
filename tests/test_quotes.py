"""Saved quotes: cutting one out of a text, keeping them in categories and in order, finding one again in its
text, and the search and filters. No windows; everything is in memory.

Run with:  python -m unittest tests.test_quotes -v"""
import unittest

from scriptorium.core.store import Store
from scriptorium.texts.quotes import (Quotes, by_itself, excerpt, found_words, in_text, locate, matches, narrow,
                                       whole_words)

ILIAD = {"urn": "urn:cts:greekLit:tlg0012.tlg001", "author": "Homer", "title": "Iliad",
         "author_grc": "Ὅμηρος", "title_grc": "Ἰλιάς"}
GAUL = {"urn": "urn:cts:latinLit:phi0448.phi001", "author": "Caesar", "title": "Gallic War"}


def passages(*rows) -> list:
    """A text as the library gives it, (cite, kind, text) at a time, with a token for each word and its elision."""
    out = []
    for seq, (cite, kind, text) in enumerate(rows):
        toks, at = [], 0
        for word in text.split(" "):
            bare = word.strip(",.·;:()[]“”")
            if bare:
                start = text.index(bare, at)
                toks.append((start, start + len(bare), None, None))
            at += len(word) + 1
        out.append((seq, cite, kind, text, toks))
    return out


VERSE = passages(("", "h", "ΙΛΙΑΔΟΣ Α"), ("1.1", "l", "μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος"),
                 ("1.2", "l", "οὐλομένην, ἣ μυρί’ Ἀχαιοῖς ἄλγε’ ἔθηκε,"),
                 ("1.3", "l", "πολλὰς δ’ ἰφθίμους ψυχὰς Ἄϊδι προΐαψεν"))
PLAY = passages(("", "sp", "ΚΡΕΩΝ"), ("1", "l", "ἥδ’ οὖν ἐκείνη."), ("2", "l", "τίς εἶ;"), ("", "sp", "ΧΟΡΟΣ"),
                ("3", "l", "φεῦ φεῦ."))
PROSE = passages(("1.1.1", "p", "Gallia est omnis divisa in partes tres. Hi omnes lingua (inter se) differunt."),
                 ("1.1.3", "p", " Horum omnium fortissimi sunt Belgae. "))


class ExcerptTest(unittest.TestCase):
    """From what was selected to the words that are saved."""

    def cut(self, text, first, last, sections=None, words=()):
        ends = whole_words(text, first, last)
        return None if ends is None else excerpt(text, sections or {}, *ends, words)

    def test_half_a_word_is_the_whole_word(self):
        self.assertEqual(self.cut(VERSE, (1, 8), (1, 13)).text, "ἄειδε θεὰ")

    def test_lines_of_verse_stay_lines(self):
        part = self.cut(VERSE, (1, 0), (3, 9))
        self.assertEqual(part.text, "μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος\n"
                                    "οὐλομένην, ἣ μυρί’ Ἀχαιοῖς ἄλγε’ ἔθηκε,\nπολλὰς δ’")
        self.assertEqual((part.cite, part.verse), ("1.1–3", True))

    def test_a_word_keeps_its_apostrophe(self):
        self.assertEqual(self.cut(VERSE, (2, 13), (2, 16)).text, "μυρί’")

    def test_punctuation_is_kept_where_it_was_selected(self):
        self.assertEqual(self.cut(VERSE, (2, 0), (2, 9)).text, "οὐλομένην")
        self.assertEqual(self.cut(VERSE, (2, 0), (2, 11)).text, "οὐλομένην,")
        text = PROSE[0][3]
        self.assertEqual(self.cut(PROSE, (0, text.index("tres") + 4), (0, text.index("inter"))).text,
                         "Hi omnes lingua")             # not the full stop before it, nor the bracket after it
        self.assertEqual(self.cut(PROSE, (0, text.index("(")), (0, text.index(")") + 1)).text, "(inter se)")

    def test_headings_are_left_out(self):
        self.assertEqual(self.cut(VERSE, (0, 0), (1, 5)).text, "μῆνιν")
        self.assertIsNone(self.cut(VERSE, (0, 0), (0, 7)))

    def test_nothing_to_save(self):
        self.assertIsNone(self.cut(VERSE, (1, 5), (1, 6)))          # a space
        self.assertIsNone(self.cut(VERSE, (2, 9), (2, 11)))         # a comma

    def test_speakers_are_named_when_they_change(self):
        self.assertEqual(self.cut(PLAY, (1, 0), (2, 7)).text, "ἥδ’ οὖν ἐκείνη.\nτίς εἶ;")
        self.assertEqual(self.cut(PLAY, (2, 0), (4, 8)).text, "ΚΡΕΩΝ\nτίς εἶ;\nΧΟΡΟΣ\nφεῦ φεῦ.")
        self.assertEqual(self.cut(PLAY, (2, 0), (3, 4)).text, "τίς εἶ;")        # the name only, nothing they say

    def test_a_paragraph_s_sections_are_cited(self):
        text = PROSE[0][3]
        sections = {0: [(text.index("Hi"), "2")]}
        self.assertEqual(self.cut(PROSE, (0, 0), (0, 6), sections).cite, "1.1.1")
        self.assertEqual(self.cut(PROSE, (0, 0), (1, 8), sections).cite, "1.1.1–3")
        self.assertEqual(self.cut(PROSE, (0, text.index("lingua")), (0, len(text)), sections).cite, "1.1.2")

    def test_where_its_words_are(self):
        part = self.cut(PLAY, (2, 0), (4, 8), words=[(2, 0, 3, "τίς"), (2, 4, 6, "εἰμί"), (4, 0, 3, "φεῦ")])
        self.assertEqual([(part.text[a:b], w) for a, b, w in part.words],
                         [("τίς", "τίς"), ("εἶ", "εἰμί"), ("φεῦ", "φεῦ")])


class QuotesTest(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.db.close)
        self.quotes = Quotes(self.store)
        self.now = 1000.0

    def save(self, text=VERSE, first=(1, 6), last=(2, 9), work=ILIAD, cid=0, words=()):
        self.now += 1
        return self.quotes.add(work, excerpt(text, {}, first, last, words), cid, now=self.now)

    def loose(self) -> list:
        """The quotes in no category, in the order they're listed."""
        return self.quotes.layout()["cat:0"]

    def test_saving_one(self):
        version = self.store.version
        quote = self.save(words=[(1, 6, 11, "ἀείδω")])
        self.assertEqual(Quotes(self.store).all(), [quote])             # as it's read again from the file
        self.assertEqual((quote.text, quote.cite, quote.verse, quote.lang, quote.source, quote.names),
                         ("ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος\nοὐλομένην", "1.1–2", True, "grc", "Homer, Iliad",
                          ("Ὅμηρος (Homer)", "Ἰλιάς (Iliad)")))
        self.assertEqual(quote.words, [(0, 5, "ἀείδω")])
        self.assertEqual(quote.line, "ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος / οὐλομένην")
        self.assertEqual(quote.cited(), quote.text + "\n— Homer, Iliad 1.1–2")
        self.assertEqual(self.store.version, version)                   # your cards haven't changed

    def test_the_same_words_are_saved_once(self):
        first = self.save()
        war = self.quotes.add_category("War")
        again = self.save(cid=war)
        self.assertEqual((again.id, len(self.quotes.all())), (first.id, 1))
        self.assertEqual(self.quotes.category_of(), {first.item: war})
        self.save(work={**ILIAD, "urn": "urn:cts:greekLit:tlg0012.tlg002"})         # from another text
        self.save(first=(2, 0), last=(2, 9))
        self.assertEqual(len(self.quotes.all()), 3)

    def test_new_ones_come_first_whatever_the_order(self):
        a, b = self.save(), self.save(first=(2, 0))
        self.assertEqual(self.loose(), [b.item, a.item])
        self.quotes.arrange([a.item, b.item])
        self.assertEqual(self.loose(), [a.item, b.item])
        c = self.save(last=(3, 6))
        self.assertEqual(self.loose(), [c.item, a.item, b.item])

    def test_categories_are_apart_from_the_texts(self):
        a = self.save()
        war = self.quotes.add_category("War")
        anger = self.quotes.add_category("Anger", war)
        self.quotes.set_category([a.item], anger)
        self.assertEqual(self.quotes.layout()[f"cat:{anger}"], [a.item])
        self.quotes.delete_category(anger)                  # what's in it moves up
        self.assertEqual(self.quotes.category_of(), {a.item: war})
        self.quotes.set_collapsed(Quotes.NONE, True)
        self.assertTrue(self.quotes.collapsed_none())
        self.assertEqual(self.store.setting("quotes_loose_folded"), "1")

    def test_category_tree(self):
        b, a = self.quotes.add_category("B"), self.quotes.add_category("A")
        inside = self.quotes.add_category("Inside", b)
        self.assertEqual([(c["id"], depth) for c, depth in self.quotes.category_tree()],
                         [(a, 0), (b, 0), (inside, 1)])

    def test_removing_one(self):
        a, b = self.save(), self.save(first=(2, 0))
        self.quotes.set_category([a.item], self.quotes.add_category("War"))
        self.quotes.arrange([a.item, b.item])
        self.quotes.remove(a.item)
        self.assertEqual(self.quotes.all(), [b])
        self.assertIsNone(self.quotes.get(a.item))
        self.assertEqual(self.quotes.category_of(), {})
        self.assertNotIn(a.item, self.quotes.arrangement())

    # ---- finding it again
    def test_locating_one_in_its_text(self):
        quote = self.save()
        self.assertEqual(locate(quote, VERSE), ((1, 6), (2, 9)))

    def test_locating_one_after_the_text_changed(self):
        quote = self.save()
        more = [(n + 3, *rest) for n, *rest in VERSE]                       # three more passages before it
        self.assertEqual(locate(quote, [(0, "0.1", "l", "ἄλλο", [])] + more), ((2, 6), (3, 9)))
        n, cite, kind, text, toks = VERSE[1]
        moved = [VERSE[0], (n, cite, kind, "ὦ " + text, toks), *VERSE[2:]]
        self.assertEqual(locate(quote, moved), ((1, 8), (2, 9)))
        self.assertIsNone(locate(quote, PROSE))

    def test_the_same_words_twice_are_told_apart_by_their_place(self):
        twice = passages(*(r[1:4] for r in VERSE), ("9.1", "l", VERSE[1][3]), ("9.2", "l", VERSE[2][3]))
        quote = self.save(twice, (4, 6), (5, 9))
        self.assertEqual(locate(quote, twice), ((4, 6), (5, 9)))
        self.assertEqual(locate(quote, [(n + 7, *rest) for n, *rest in twice]), ((4, 6), (5, 9)))

    # ---- search and filters
    def all_words(self, text, k: int) -> list:
        """The words of a passage, for save()"""
        return [(k, s, e, text[k][3][s:e]) for s, e, *_ in text[k][4]]

    def test_its_words_in_the_text(self):
        quote = self.save(VERSE, (1, 6), (2, 9), words=self.all_words(VERSE, 1)[1:] + self.all_words(VERSE, 2)[:1])
        words, at = in_text(quote, VERSE, {})
        self.assertEqual([quote.text[a:b] for a, b, _ in words], [VERSE[k][3][t[0]:t[1]] for _, _, (k, t) in words])
        self.assertEqual([(a, b) for a, b, _ in words], [(a, b) for a, b, _ in quote.words])
        self.assertEqual(at, ((1, 6), (2, 9)))
        moved = passages(("1.0", "l", "a line more"), *((c, k, t) for _, c, k, t, _ in VERSE))
        self.assertEqual([k for _, _, (k, _) in in_text(quote, moved, {})[0]], [2, 2, 2, 2, 3])
        other = passages(*((c, k, t.replace("Ἀχιλῆος", "Ἀχιλλῆος")) for _, c, k, t, _ in VERSE))
        self.assertIsNone(in_text(quote, other, {}))            # it starts the same, but isn't the same
        self.assertIsNone(in_text(quote, [], {}))

    def test_one_by_itself(self):
        words = [w for k in (1, 2, 4) for w in self.all_words(PLAY, k)]
        quote = self.save(PLAY, (1, 0), (4, 8), words=words)
        self.assertEqual(quote.text, "ΚΡΕΩΝ\nἥδ’ οὖν ἐκείνη.\nτίς εἶ;\nΧΟΡΟΣ\nφεῦ φεῦ.")
        text = by_itself(quote)
        self.assertEqual([kind for _, _, kind, _, _ in text], ["sp", "l", "l", "sp", "l"])
        self.assertEqual([line[s:e] for _, _, _, line, toks in text for s, e, *_ in toks],
                         [quote.text[a:b] for a, b, _ in quote.words])
        self.assertEqual([n for *_, toks in text for _, _, n, _ in toks], list(range(len(quote.words))))

    def test_its_sentences_to_be_read(self):
        words = [w for k in (1, 2, 4) for w in self.all_words(PLAY, k)]
        self.assertEqual(self.save(PLAY, (1, 0), (4, 8), words=words).plain, "ἥδ’ οὖν ἐκείνη. τίς εἶ;\nφεῦ φεῦ.")
        talk = passages(("", "sp", "ΣΩ."), ("2a", "p", "“τί λέγεις;”"), ("", "sp", "ΕΥΘ."), ("2b", "p", "οὐδέν."))
        words = self.all_words(talk, 1) + self.all_words(talk, 3)
        quote = self.save(talk, (1, 0), (3, 6), words=words)
        self.assertEqual((quote.text, quote.plain), ("ΣΩ. “τί λέγεις;”\nΕΥΘ. οὐδέν.", "“τί λέγεις;”\nοὐδέν."))
        pliny = passages(("2.20.10", "p", "Ἀλλὰ τί in ea civitate."))      # Greek in a Latin text isn't read
        quote = self.save(pliny, (0, 0), (0, 23), GAUL, words=self.all_words(pliny, 0)[2:])
        self.assertEqual(quote.plain, quote.text)
        words = self.all_words(PROSE, 0) + self.all_words(PROSE, 1)
        quote = self.save(PROSE, (0, 0), (1, 37), GAUL, words=words)
        self.assertEqual(quote.plain, quote.text)

    def test_search(self):
        quote = self.save(words=[(1, 6, 11, "ἀείδω"), (1, 12, 15, "θεά"), (2, 0, 9, "οὐλόμενος")])
        for text in ("", "αειδε", "ἈΕΊΔΩ", "θεά", "θε", "Homer", "ομηρος", "ιλιας iliad", "1.1", "1.1 θεα",
                     "“ἄειδε θεὰ,”"):
            self.assertTrue(matches(quote, text), text)
        for text in ("λόγος", "1.2", "θεα λόγος", "Plato"):
            self.assertFalse(matches(quote, text), text)
        self.assertEqual([quote.text[a:b] for a, b in found_words(quote, "ἀείδω ουλομ homer")], ["ἄειδε", "οὐλομένην"])
        self.assertEqual(found_words(quote, ""), [])

    def test_filters(self):
        iliad, gaul = self.save(), self.save(PROSE, (0, 0), (0, 6), GAUL)
        both = [gaul, iliad]
        self.assertEqual(self.quotes.all(), both)
        self.assertEqual(narrow(both), both)
        self.assertEqual(narrow(both, lang="la"), [gaul])
        self.assertEqual(narrow(both, author="Ὅμηρος (Homer)"), [iliad])
        self.assertEqual(narrow(both, urn=GAUL["urn"]), [gaul])
        self.assertEqual((narrow(both, verse=True), narrow(both, verse=False)), ([iliad], [gaul]))
        self.assertEqual(narrow(both, since=gaul.created), [gaul])
        self.assertEqual(narrow(both, "gallia", lang="la", verse=False), [gaul])
        self.assertEqual(narrow(both, "gallia", lang="grc"), [])


if __name__ == "__main__":
    unittest.main()
