"""The Practice page's Sentences tab: what it gives you to read, its words, and translations of your own. A small made-up
library and cards, in a temporary folder; nothing is downloaded.

Run with:  python -m unittest tests.test_sentences_window -v

Small windows open while it runs, nearly see-through."""
import os
import sys
import threading
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core.first_weeks import FirstWeeks
from scriptorium.core.vocab import lemma_unit
from scriptorium.importing import translation_tei
from scriptorium.lang.languages import match_key
from scriptorium.texts import in_translation, translations
from scriptorium.texts import sentences as texts_sentences
from scriptorium.texts.my_translations import MyTranslations
from scriptorium.texts.sentences import Sentences
from scriptorium.ui import quote_words, sentence_answers, sentences_page
from scriptorium.ui.theme import apply_ttk_style
from tests import test_places_window
from tests.test_concordance import make_library
from tests.test_quotes_window import WindowTest
from tests.test_sentences import FIN, HOMER, PLATO

WORDS = {"λόγον": ("λόγος", "NOUN"), "λέγει": ("λέγω", "VERB", FIN), "ἔχει": ("ἔχω", "VERB", FIN), "ὁ": ("ὁ", "DET"),
         "καὶ": ("καί", "CCONJ"), "Σωκράτης": ("Σωκράτης", "PROPN"), "ἄειδε": ("ἀείδω", "VERB", FIN)}
TEXTS = {PLATO: ("Plato", "Republic", [("327a", "p", "ὁ λόγος λέγει καλός. καὶ λόγον ἔχει ὁ Σωκράτης. ὁ θεὸς λόγον"),
                                       ("327b", "p", "ἔχει καλός. ὁ ἀνὴρ λόγον λέγει κακός.")]),
         HOMER: ("Homer", "Iliad", [("1.1", "l", "ὁ θεὸς ἄειδε"), ("1.2", "l", "λόγον καλός.")])}
ENGLISH = translations.Translation(
    [translations.Block("p", "The word speaks well. And Socrates has a word."), translations.Block("p", "The god has one.")],
    [translations.Mark((("section", "327a"),), 0, 0), translations.Mark((("section", "327b"),), 1, 0)],
    {"publisher": "A Press", "licence": ""})


class App(test_places_window.App):
    def __init__(self, root, folder):
        make_library(os.path.join(folder, "library.db"), TEXTS, [], WORDS)
        super().__init__(root, folder, None)
        with self.library.db as db:
            db.execute("UPDATE works SET edition = urn || '.perseus', source = 'greekLit', engine = 'lookup'")
        self.sentences = Sentences(folder, self.library.path)
        self.my_translations = MyTranslations(self.store)
        self.vocab.refresh()

    def close(self):
        self.sentences.close()
        super().close()


class SentencesTest(WindowTest):
    def setUp(self):
        super().setUp()
        self.app.close()
        folder = os.path.join(self.app.dir, "its")
        os.mkdir(folder)
        self.app = App(self.root, folder)
        apply_ttk_style(self.root, 1.0)
        for p in (mock.patch.object(quote_words, "menu", self.menu),
                  mock.patch.object(sentences_page, "messagebox", NS(askyesno=lambda *a, **k: self.yes)),
                  mock.patch.object(sentences_page.random, "shuffle", lambda its: its.sort(key=lambda f: (f.urn, -f.id))),
                  mock.patch.object(translations, "shared", lambda: NS(of=self.published)),
                  mock.patch.object(translation_tei, "get", self.download)):
            p.start()
            self.addCleanup(p.stop)
        self.downloads = []
        self.entries = [translations.Listed(PLATO, "greekLit", "rep-eng", "A. Translator", "1900")]
        self.know("ὁ", "λόγος", "λέγω", "ἔχω", "καί")

    def published(self, urn):
        return [e for e in self.entries if e.urn == urn]

    def download(self, entry, folder):
        self.downloads.append(entry.file)
        if entry.translator == "Nobody":
            raise OSError("no network")
        return ENGLISH

    def know(self, *lemmas):
        store = self.app.store
        for lemma in lemmas:
            card = store.add(lemma, "x", "Default")
            store.q("UPDATE cards SET state='review', interval=60, difficulty=5, reps=3, word=? WHERE id=?",
                    (lemma_unit(match_key(lemma)), card))
        store.db.commit()
        store.version += 1

    def make(self):
        page = sentences_page.SentencesPage(NS(app=self.app, s=1.0, top=self.root), self.root)
        page.frame.pack(fill="both", expand=True)
        page.refresh()
        self.settled(page)
        return page

    def settled(self, page):
        self.wait(lambda: not (page._job or page._looking or self.app.sentences.busy), "it never stops looking")

    def shown(self, page) -> str:
        return page.sentence.text.get("1.0", "end-1c")

    def answers(self, page) -> str:
        return page.answers.text.get("1.0", "end-1c")

    def underlined(self, page) -> list[str]:
        t = page.sentence.text
        return [t.get(a, b) for tag in ("new0", "new1") for a, b in zip(*[iter(t.tag_ranges(tag))] * 2)]

    def test_a_sentence_youve_looked_at_counts_as_read(self):
        """For the first weeks: not one you skip at once."""
        page, weeks = self.make(), FirstWeeks(self.app.store)
        page.next()
        self.assertEqual(weeks.sentences_read("grc"), 0)
        with mock.patch.object(sentences_page, "A_LOOK", 0):
            page.next()
        self.assertEqual(weeks.sentences_read("grc"), 1)

    def test_the_search_ends_while_the_page_is_looking(self):
        """Just after the page has seen how far the search is: it looks once more, and doesn't stay without sentences."""
        go, update, say = threading.Event(), texts_sentences.update, sentences_page.SentencesPage._say

        def slow(*args):
            go.wait(20)
            return update(*args)

        def said(page):
            say(page)
            if page._looked and not page._looking and sys._getframe(1).f_code.co_name == "_watch":
                go.set()
                self.app.sentences._thread.join()
        with (mock.patch.object(texts_sentences, "update", slow), mock.patch.object(sentences_page.SentencesPage, "_say", said)):
            self.assertEqual(self.make().counts, [1, 1, 2, 1])

    def test_sentences_by_how_many_words_are_new(self):
        page = self.make()
        self.assertEqual(page.counts, [1, 1, 2, 1])
        self.assertEqual([c.cget("text") for c in page.new_chips], ["None · 1", "One · 1", "Two · 2", "Three · 1"])
        self.assertEqual((self.shown(page), page.sentence.place.cget("text")),
                         ("ὁ λόγος λέγει καλός.", "Plato, Republic 327a"))
        self.assertEqual(self.underlined(page), ["καλός"])
        self.assertIn("not in your cards", page.sentence.hint.cget("text"))
        page.choose_new(0)
        self.assertEqual((self.shown(page), self.underlined(page)), ("καὶ λόγον ἔχει ὁ Σωκράτης.", []))
        self.assertIn("You know every word.", page.sentence.hint.cget("text"))
        self.assertEqual(self.app.store.setting("sentences_new"), "0")
        self.assertIn("There is only one sentence here", page.note.cget("text"))       # few: it says so

    def test_prose_that_runs_on_is_one_sentence_and_verse_has_its_lines(self):
        page = self.make()
        page.choose_new(2)
        first = self.shown(page)
        page.next()
        self.assertEqual({first, self.shown(page)}, {"ὁ θεὸς λόγον ἔχει καλός.", "ὁ ἀνὴρ λόγον λέγει κακός."})
        page.choose_new(3)
        self.assertEqual(self.shown(page), "ὁ θεὸς ἄειδε\nλόγον καλός.")

    def test_choosing_what_they_come_from(self):
        page = self.make()
        page.choose_kind(list(sentences_page.KINDS.values()).index("verse"))
        self.assertEqual((page.counts, self.shown(page)), ([0, 0, 0, 1], ""))
        self.assertIn("There are no sentences here", page.note.cget("text"))
        page.choose_kind(0)
        cid = self.app.library.add_category("Verse")
        self.app.library.set_category([HOMER], cid)
        page.refresh()
        names = [n for n, _ in page.places]
        self.assertEqual(names, ["All your texts", "In Verse", "Homer, Iliad", "Plato, Republic"])
        page.choose_from(1)
        self.assertEqual(page.counts, [0, 0, 0, 1])
        page.choose_from(3)
        self.assertEqual(page.counts, [1, 1, 2, 0])

    def test_going_on_and_back(self):
        page = self.make()
        page.choose_new(2)                              # (there are two)
        first = self.shown(page)
        self.assertNotIn(page.back_btn, page.buttons.shown)
        page.next()
        second = self.shown(page)
        self.assertNotEqual(first, second)
        page.back()
        self.assertEqual(self.shown(page), first)
        for _ in range(4):                              # when all have been shown, they start again
            before = self.shown(page)
            page.next()
            self.assertNotIn(self.shown(page), ("", before))

    def test_a_word_opens_beside_the_sentence(self):
        self.app.store.set_setting("languages", "grc,la")
        page = self.make()
        self.assertTrue(page.sentence.open_word(self.shown(page).index("λόγος")))
        self.root.update()
        panel = page.sentence.word.panel
        self.assertEqual(panel.w_form.cget("text"), "λόγος")
        self.assertEqual(panel.w_across.cget("text"), "Latin: verbum, sermō, ratiō, ōrātiō")
        self.assertTrue(panel.side.winfo_viewable())
        self.assertFalse(page.sentence.hint.winfo_viewable())
        page.next()                                     # another sentence: it's put away
        self.root.update()
        self.assertTrue(page.sentence.hint.winfo_viewable())
        self.assertFalse(panel.side.winfo_viewable())

    def test_learning_a_word_changes_whats_new(self):
        page = self.make()
        here = self.shown(page)
        self.know("καλός")
        page.refresh()
        self.settled(page)
        self.assertEqual((self.shown(page), self.underlined(page)), (here, []))         # what you're reading stays
        self.assertEqual(page.counts, [2, 1, 2, 0])

    def test_comparing_yours_with_the_published_one(self):
        page = self.make()
        self.assertEqual(page.compare_btn.cget("text"), "Show the translation")
        page.box.insert("1.0", "The word is good at speaking.")
        self.root.update()
        self.assertEqual(page.compare_btn.cget("text"), "Compare")
        page.compare()
        self.wait(lambda: "Translated by" in self.answers(page), "the translation never comes")
        text = self.answers(page)
        self.assertIn("The word speaks well. And Socrates has a word.", text)
        self.assertNotIn("The god has one.", text)
        self.assertIn("Translated by A. Translator (A Press, 1900)", text)
        self.assertIn("Word by word", text)
        self.assertEqual([m.mine for m in self.app.my_translations.all()], ["The word is good at speaking."])
        page.next()
        self.assertEqual((page.answers.text.get("1.0", "end-1c"), page.box.get("1.0", "end-1c")), ("", ""))
        page.back()
        page.compare()                                  # it's only read once
        self.wait(lambda: "Translated by" in self.answers(page), "the translation never comes")
        self.assertEqual(self.downloads, ["rep-eng"])

    def test_one_youve_translated_doesnt_come_straight_back(self):
        """The page may look for sentences again while one is showing: your cards changed, or a text was still being gone
        through. When it's the only one, it's then in the queue itself."""
        page = self.make()
        here = self.shown(page)
        self.app.store.version += 1
        page.refresh()
        self.settled(page)
        self.assertEqual((self.shown(page), len(page.queue)), (here, 1))
        page.next()
        self.assertEqual(self.shown(page), here, "it's still to be translated")
        page.box.insert("1.0", "The word is good at speaking.")
        page._line_up()
        page.next()
        self.assertEqual((self.shown(page), page.box.get("1.0", "end-1c")), ("", ""))
        page.back()
        self.assertEqual((self.shown(page), page.box.get("1.0", "end-1c")), (here, "The word is good at speaking."))

    def marked(self, page) -> str:
        """The part of the published translation that's marked as the sentence's."""
        t = page.answers.text
        its = t.tag_ranges("yours")
        return "".join(t.get(a, b) for a, b in zip(its[::2], its[1::2]))

    def test_your_sentences_part_of_the_translation_is_marked(self):
        page = self.make()
        page.choose_new(0)
        self.settled(page)
        if "Σωκράτης" not in self.shown(page):
            page.next()
        self.assertEqual(self.shown(page), "καὶ λόγον ἔχει ὁ Σωκράτης.")
        page.compare()
        self.wait(lambda: "Translated by" in self.answers(page), "the translation never comes")
        self.assertEqual(self.marked(page), "And Socrates has a word.")
        self.assertIn("This translates all of 327a. The marked part is your sentence, as near as the app can tell.",
                      self.answers(page))
        with mock.patch.object(in_translation, "LIKELY", 2):            # it can't tell
            page.compare()
            self.wait(lambda: "can't tell" in self.answers(page), "it never says so")
        self.assertEqual(self.marked(page), "")
        self.assertIn("The app can't tell which part is your sentence. It should be in its first half.", self.answers(page))

    def test_a_long_passage_is_scrolled_to_your_sentence(self):
        before = " ".join(f"The word speaks well, number {n}." for n in range(80))
        page = self.make()
        page.compare()
        self.wait(lambda: "Translated by" in self.answers(page), "the translation never comes")
        page.frame.pack_propagate(False)
        page.answers._fill([sentence_answers.HEAD, (before, ("p", "around")), (" And he has one.\n", ("p", "yours"))])
        self.root.update()
        t = page.answers.text
        page.answers._go_to_yours()
        self.root.update()
        self.assertTrue(t.bbox("yours.first"))
        self.assertGreater(t.yview()[0], 0)

    def test_a_translation_that_cant_be_had(self):
        self.entries = [translations.Listed(PLATO, "greekLit", "rep-eng", "Nobody", "")]
        page = self.make()
        page.compare()
        self.wait(lambda: "Couldn't get" in self.answers(page), "it never says so")
        self.assertIn("Word by word", self.answers(page))
        self.entries = []
        page.compare()
        self.assertIn("None of the translations", self.answers(page))

    def test_yours_are_kept_and_listed(self):
        page = self.make()
        page.choose_new(2)
        first = self.shown(page)
        page.box.insert("1.0", "My first go")
        page.next()                                     # without comparing, too
        page.box.insert("1.0", "My second")
        page.close()
        self.assertEqual([m.mine for m in self.app.my_translations.all()], ["My second", "My first go"])
        page.toggle_mine()
        self.root.update()
        rows = [page.mine.tree.item(i, "values")[1] for i in page.mine.tree.get_children()]
        self.assertEqual(rows, ["My second", "My first go"])
        page.mine.tree.selection_set(page.mine.tree.get_children()[1])
        page.mine.open()
        self.root.update()
        self.assertEqual((self.shown(page), page.box.get("1.0", "end-1c"), page.listing), (first, "My first go", False))
        page.box.delete("1.0", "end")                   # emptied: it's no longer kept
        page.next()
        self.assertEqual(self.app.my_translations.count(), 1)
        page.toggle_mine()
        self.yes = True
        page.mine.remove()
        self.assertEqual(self.app.my_translations.count(), 0)

    def test_yours_stay_when_the_text_goes(self):
        page = self.make()
        page.box.insert("1.0", "Kept")
        page.keep()
        m, = self.app.my_translations.all()
        self.app.library.delete_work(PLATO)
        self.app.library.reload()
        page.show_mine(m)
        self.assertEqual((self.shown(page), page.box.get("1.0", "end-1c")), ("ὁ λόγος λέγει καλός.", "Kept"))
        page.open_in_text()
        self.assertIn("isn't in your library", page.kept_lbl.cget("text"))

    def test_open_in_text(self):
        page = self.make()
        with mock.patch.object(self.app, "open_reader", return_value=mock.Mock()) as opened:
            page.open_in_text()
        opened.assert_called_once_with(PLATO)
        opened.return_value.go_to.assert_called_once_with(0, 0)

    def test_with_no_texts_it_says_what_to_do(self):
        self.app.library.delete_work(PLATO)
        self.app.library.delete_work(HOMER)
        self.app.library.reload()
        page = self.make()
        self.assertIn("Import some on the Library page", page.note.cget("text"))
        self.assertEqual(self.shown(page), "")

    def test_in_a_short_window_the_answers_are_beside_the_sentence(self):
        self.root.geometry("900x400")
        page = self.make()
        page.compare()
        self.wait(lambda: "Translated by" in self.answers(page), "the translation never comes")
        self.assertEqual(page.answers.frame.grid_info()["in"], page.side)
        page.sentence.open_word(0)
        self.root.update()
        self.assertFalse(page.answers.frame.winfo_viewable())
        page.sentence.close_word()
        self.root.update()
        self.assertTrue(page.answers.frame.winfo_viewable())
        self.root.geometry("1200x800")
        self.wait(lambda: page.answers.frame.grid_info()["in"] == page.left, "they never move")


if __name__ == "__main__":
    import unittest
    unittest.main()
