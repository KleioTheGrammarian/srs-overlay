"""The Practice page's Forms tab, the window that makes a card of a form, that card in the pop-ups, and the line that says
what a form of another dialect is in Attic. A small made-up library and cards, in a temporary folder.

Run with:  python -m unittest tests.test_forms_window -v

Small windows open while it runs, nearly see-through."""
import os
import random
import threading
import tkinter as tk
from tkinter import font as tkfont
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core.form_drill import GIVE, NAME, NEARLY, RIGHT, TABLE, Maker, Misses, Question
from scriptorium.core.vocab import lemma_unit
from scriptorium.forms.model import CASE, GENDER, MOOD, NUMBER
from scriptorium.forms.words import Forms
from scriptorium.lang.dialect import Dialect
from scriptorium.lang.languages import match_key
from scriptorium.texts.sentences import Sentences
from scriptorium.ui import form_card, forms_page
from scriptorium.ui.dialect_line import DialectLine
from scriptorium.ui.form_card import FormCardDialog, sides, turned_round
from scriptorium.ui.form_questions import FormTable, in_a_table
from scriptorium.ui.theme import apply_ttk_style
from tests import test_gaps, test_places_window
from tests.tables import make_forms
from tests.test_concordance import make_library
from tests.test_form_drill import HERODOTUS, TEXTS, WORDS
from tests.test_quotes_window import WindowTest
from tests.test_sentences import PLATO

IONIC = Dialect("Ionic", "πόλεως", "-ιος for -εως", ("268 D",))


class App(test_places_window.App):
    """What the tab uses of the app, with the forms of a few words."""

    def __init__(self, root, folder):
        make_forms(folder)
        make_library(os.path.join(folder, "library.db"), TEXTS, [], WORDS)
        super().__init__(root, folder, None)
        with self.library.db as db:
            db.execute("UPDATE works SET edition = urn || '.perseus', source = 'greekLit', engine = 'lookup'")
        self.sentences, self.forms = Sentences(folder, self.library.path), Forms(self.lexicon)
        self.sentences.bring_up_to_date(self.library.stamp)
        self.sentences._thread.join(20)
        self.vocab.refresh()

    def close(self):
        for lang in ("grc", "la"):
            if self.forms.available(lang):
                maker, morph = self.forms._part(lang)
                for db in {maker.db, morph.db, self.lexicon.part(lang).db} | ({maker.heads.db} if lang == "grc" else set()):
                    db.close()
        self.sentences.close()
        super().close()


class Base(WindowTest):
    def setUp(self):
        super().setUp()
        self.app.close()
        folder = os.path.join(self.app.dir, "its")
        os.mkdir(folder)
        self.app = App(self.root, folder)
        self.store = self.app.store
        apply_ttk_style(self.root, 1.0)
        for p in (mock.patch.object(form_card, "style_window", lambda top: top.attributes("-alpha", 0.02)),
                  mock.patch.object(form_card, "bring_forward", lambda *a: None)):
            p.start()
            self.addCleanup(p.stop)

    def know(self, *words):
        for word in words:
            card = self.store.add(word, "x", "Default")
            self.store.q("UPDATE cards SET state='review', interval=60, difficulty=5, reps=3, word=? WHERE id=?",
                         (lemma_unit(match_key(word)), card))
        self.store.db.commit()
        self.store.version += 1


class PageTest(Base):
    def setUp(self):
        super().setUp()
        self.sections = []
        self.questions = None                           # those to ask, in place of thinking them up
        p = mock.patch.object(forms_page, "Maker", self.maker)
        p.start()
        self.addCleanup(p.stop)

    def maker(self, *args, **more):
        if self.questions is None:
            return Maker(*args, **more, rng=random.Random(4))
        return NS(questions=lambda drill: iter(self.questions))

    def make(self, drill=NAME, questions=None):
        self.questions = questions
        self.store.set_setting("forms_drill", drill)
        page = forms_page.FormsPage(NS(app=self.app, s=1.0, top=self.root, showing=lambda tab: True,
                                       open_grammar=lambda *at: self.sections.append(at)), self.root)
        page.frame.pack(fill="both", expand=True)
        page.refresh()
        self.addCleanup(page.close)
        self.ready(page)
        return page

    def ready(self, page):
        self.wait(lambda: page.round is None or page.round.all_in, "it never stops looking for forms")

    def of(self, lang, word):
        return self.app.forms.paradigm(lang, word)

    def said(self, frame) -> str:
        """Everything written in a part of the window."""
        self.root.update()
        out = [frame.cget("text")] if isinstance(frame, tk.Label) else []
        return "\n".join(out + [x for x in map(self.said, frame.winfo_children()) if x])

    def panel(self, page):
        return self.said(page.panel.body)

    def test_naming_a_form(self):
        p = self.of("grc", "χώρα")
        page = self.make(questions=[Question(NAME, p, "χώρας", can_be=self.app.forms.in_table(p, "χώρας"))])
        self.assertFalse(page.check_btn.winfo_ismapped())
        page.view.choose(CASE, "g")
        page.enter()                                    # (there's no number yet)
        self.assertIsNone(page.marked)
        page.view.choose(NUMBER, "s")
        self.root.update()
        self.assertTrue(page.check_btn.winfo_ismapped())
        page.enter()
        self.assertTrue(page.marked.right)
        for text in ("That's right.", "•  genitive singular", "•  accusative plural", "χώρα: noun, 1st declension"):
            self.assertIn(text, self.panel(page))
        page.enter()
        self.assertIn("You knew all 1 forms the first time.", self.said(page.scroller.body))

    def test_the_table_has_every_form(self):
        """Also beside one that can have a ν at its end: υἱέσι(ν) beside υἱοῖς, λύσειε(ν) beside λύσαι."""
        for word, tag, form, shown in (("λύω", "v3saoa---", "λύσειεν", "λύσειε(ν), λύσαι"), ("λύω", "v3saia---", "ἔλυσεν", "ἔλυσε(ν)"),
                                       ("λόγος", "n-p---mg-", "λόγων", "λόγων"), ("πᾶς", "a-p---md-", "πᾶσιν", "πᾶσι(ν)")):
            with self.subTest(form):
                p = self.of("grc", word)
                table = next(t for t in p.tables() if tag in t.tags())
                its = FormTable(self.root, p, table, "Segoe UI", {tag})
                self.assertEqual([lbl.cget("text") for lbl, _, lit in its.cells if lit], [shown])
                its.destroy()
        self.assertEqual(in_a_table(("υἱοῖς", "υἱέσι", "υἱέσιν")), "υἱοῖς, υἱέσι(ν)")
        self.assertEqual((in_a_table(("μέν",)), in_a_table(())), ("μέν", "—"))

    def test_a_wrong_answer_comes_back(self):
        p = self.of("grc", "λόγος")
        page = self.make(questions=[Question(NAME, p, "λόγον", can_be=self.app.forms.in_table(p, "λόγον"))])
        page.view.choose(CASE, "d")
        page.view.choose(NUMBER, "s")
        page.check()
        self.assertFalse(page.marked.right)
        chips = page.view.chips[CASE]
        self.assertEqual([chips["a"].cget("text"), chips["d"].cget("text")], ["✓ Accusative", "✗ Dative"])
        page.next()
        self.assertIn("AGAIN", self.said(page.scroller.body))
        page.view.choose(CASE, "a")
        page.view.choose(NUMBER, "s")
        page.check()
        page.next()
        self.assertIn("THESE WILL COME UP AGAIN", self.said(page.scroller.body))
        self.assertEqual([m.what for m in Misses(self.store).of("grc", NAME)], ["λόγον"])

    def test_a_verb_s_rows_follow_its_mood(self):
        p = self.of("grc", "λύω")
        page = self.make(questions=[Question(NAME, p, "λύειν", can_be=self.app.forms.in_table(p, "λύειν"))])
        self.assertEqual(list(page.view.chips), [MOOD])
        page.view.choose(MOOD, "p")
        self.assertIn(CASE, page.view.chips)
        page.view.choose(CASE, "n")
        page.view.choose(MOOD, "n")
        self.assertNotIn(CASE, page.view.chips)
        self.assertEqual(page.view.answer, {MOOD: "n"})
        page.give_up()
        self.assertIn("present infinitive active", self.panel(page))

    def test_giving_a_form(self):
        p = self.of("grc", "λόγος")
        its = [Question(GIVE, p, tag=t) for t in ("n-s---mg-", "n-p---md-", "n-p---ma-")]
        page = self.make(GIVE, its)
        for typed, how, right, said in (("λόγου", RIGHT, True, "That's right."), ("λογοις", NEARLY, True, "accent"),
                                        ("λόγον", "wrong", False, "That's the accusative singular.")):
            page.view.typed.insert(0, typed)
            page.view.typed.event_generate("<KeyRelease>")
            page.enter()
            self.assertEqual(page.marked.right, right, typed)
            self.assertIn(said, self.panel(page))
            page.next()
        self.assertEqual(len(page.round.missed), 1)

    def test_filling_in_a_table(self):
        p = self.of("la", "rēx")
        self.store.set_setting("forms_lang", "la")
        page = self.make(TABLE, [Question(TABLE, p, table=p.tables()[0])])
        view = page.view
        for tag, (_, box) in view.cells.items():
            box.insert(0, "rex" if tag[2] == "s" and tag[7] in "nv" else p.form(tag) if tag != "n-p---mg-" else "rēgērum")
        self.assertTrue(view.ready())
        page.check()
        self.assertIn(f"{len(view.cells) - 1} of {len(view.cells)} right.", self.panel(page))
        self.assertIn("rēgum", self.said(view.cells["n-p---mg-"][0]))

    def test_a_form_that_is_only_allowed(self):
        """Whitaker's table has rēgium: it counts, but the usual one is shown."""
        p = self.of("la", "rēx")
        page = self.make(TABLE, [Question(TABLE, p, table=p.tables()[0])])
        view = page.view
        for tag, (_, box) in view.cells.items():
            box.insert(0, "rēgium" if tag == "n-p---mg-" else p.form(tag))
        page.check()
        self.assertIn("That's all of it.", self.panel(page))
        self.assertIn("rēgum", self.said(view.cells["n-p---mg-"][0]))

    def test_a_table_in_a_narrow_window(self):
        """A right form under a box isn't cut off, and the boxes have more room than what's beside them."""
        self.root.geometry("760x560")
        p = self.of("grc", "ἀγαθός")
        page = self.make(TABLE, [Question(TABLE, p, table=p.tables()[0])])
        self.root.update()
        self.assertGreater(page.left.winfo_width(), page.side.winfo_width())
        page.give_up()
        self.root.update()
        for tag, (cell, box) in page.view.cells.items():
            right = cell.winfo_children()[-1]
            self.assertIsInstance(right, tk.Label)
            self.assertLessEqual(tkfont.Font(font=right.cget("font")).measure(right.cget("text")), cell.winfo_width(), tag)

    def test_forms_from_your_texts(self):
        """The whole way: from what you know, and a sentence of your own text with the form in it."""
        self.know("λόγος", "χώρα", "λύω", "ὁ")
        page = self.make()
        asked = []
        while page.round.question is not None and page.round.question not in asked:      # (till one comes back)
            q = page.round.question
            asked.append(q)
            if q.found:
                self.assertIn("Plato, Republic 327a", self.said(page.scroller.body))
                at = page.view.where
                self.assertEqual(match_key(page.view.quote.text[at.start:at.end]), match_key(q.form))
            page.give_up()
            page.next()
        self.assertTrue([q for q in asked if q.found])

    def test_opening_it_in_its_text(self):
        self.know("λόγος", "χώρα", "λύω", "ὁ")
        page = self.make()
        while not (page.round.question.found and page.view.where):
            page.give_up()
            page.next()
        page.give_up()
        page.open_in_text()
        self.assertEqual(self.app.opened, [PLATO])

    def test_what_you_choose_is_kept(self):
        page = self.make(questions=[])
        self.assertIn("There are no such forms", self.said(page.scroller.body))
        page.choose_lang("la")
        page.choose_drill(GIVE)
        page.toggle_topic("nouns")
        page.toggle_accents()
        self.ready(page)
        self.assertTrue(page.accents())
        self.assertEqual([self.store.setting(k) for k in ("forms_lang", "forms_drill", "forms_topics", "type_accents")],
                         ["la", GIVE, "nouns", "1"])

    def test_without_a_table_of_forms(self):
        with mock.patch.object(self.app.forms, "available", lambda lang: False):
            page = self.make()
            self.assertIsNone(page.round)
            self.assertTrue(self.said(page.scroller.body))

    def test_making_a_card(self):
        p = self.of("grc", "λύω")
        page = self.make(GIVE, [Question(GIVE, p, tag="v3saia---")])
        page.give_up()
        page.make_card()
        dialog = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        self.assertIn("ἔλυσε", "".join(w.get("1.0", "end") for w in dialog.winfo_children() if isinstance(w, tk.Text)))
        dialog.destroy()

    def test_the_grammar_for_a_word_like_it(self):
        page = self.make(GIVE, [Question(GIVE, self.of("grc", "λύω"), tag="v3saia---")])
        page.give_up()
        link = next(w for w in page.panel.body.winfo_children() if isinstance(w, tk.Label) and "A word like it" in w.cget("text"))
        self.root.update()
        link.event_generate("<ButtonRelease-1>")
        self.assertEqual(self.sections, [("grc", page.round.question.paradigm.section)])


class CardTest(Base):
    def dialog(self, *args, **more):
        d = FormCardDialog(self.app, self.root, "grc", *args, **more)
        self.root.update()
        return d

    def cards(self):
        return [self.store.get(i) for (i,) in self.store.q("SELECT id FROM cards ORDER BY id").fetchall()]

    def test_the_sides(self):
        self.assertEqual(sides("ἔλυσε", "λύω", ["3rd singular, aorist indicative active"], "loosen", "ἔλυσε τὸν ἵππον.", "Plato 1"),
                         ("ἔλυσε", "3rd singular, aorist indicative active\nof λύω: loosen\n\n“ἔλυσε τὸν ἵππον.” (Plato 1)"))
        self.assertEqual(sides("πόλιος", "πόλις", ["genitive singular"], "city", dialect=IONIC)[1],
                         "genitive singular\nof πόλις: city\nIonic. In Attic: πόλεως")
        self.assertEqual(turned_round("πόλιος", "πόλις", ["genitive singular"], "city", IONIC),
                         ("πόλις (city)\ngenitive singular (Ionic)", "πόλιος"))

    def test_one_card_and_both(self):
        done = []
        d = self.dialog("λόγου", "λόγος", ["genitive singular"], "ὁ τοῦ λόγου.", "Plato 1", on_done=lambda: done.append(1))
        d.save()
        c, = self.cards()
        self.assertEqual((c.front, c.kind, c.deck), ("λόγου", "form", "Forms"))
        d = self.dialog("λόγον", "λόγος", ["accusative singular"])
        d.also.set(True)
        d.deck.set("My forms")
        d.save()
        cards = self.cards()
        self.assertEqual({(c.front.split("\n")[-1], c.back.split("\n")[0]) for c in cards if c.deck == "My forms"},
                         {("λόγον", "accusative singular"), ("accusative singular", "λόγον")})
        self.assertEqual({c.kind for c in cards}, {"form"})
        self.assertEqual(done, [1])
        d = self.dialog("λόγῳ", "λόγος", ["dative singular"])           # what you chose is there the next time
        self.assertEqual((d.deck.get(), d.also.get()), ("My forms", True))
        d.top.destroy()

    def test_it_is_still_one_when_its_exported_and_imported(self):
        self.store.add("λόγου", "genitive singular\nof λόγος: word", "Forms", kind="form")
        self.store.add("λόγος", "word", "Words")
        path = os.path.join(self.app.dir, "cards.tsv")
        self.assertEqual(self.store.export_tsv(path), 2)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(self.store.import_text(text, "Default"), (0, 2))
        self.store.delete([c.id for c in self.cards()])
        self.assertEqual(self.store.import_text(text, "Default"), (2, 0))
        self.assertEqual([(c.front, c.deck, c.kind) for c in self.cards()], [("λόγου", "Forms", "form"), ("λόγος", "Words", "word")])

    def test_an_empty_side_isnt_saved(self):
        d = self.dialog("λόγου", "λόγος", ["genitive singular"])
        d.back.delete("1.0", "end")
        d.save()
        self.assertEqual(self.cards(), [])
        self.assertIn("Both sides", d.status.cget("text"))
        d.top.destroy()

    def test_it_doesnt_count_as_knowing_the_word(self):
        i = self.store.add("λόγου", "genitive singular\nof λόγος: word", "Forms", kind="form")
        self.store.q("UPDATE cards SET state='review', interval=60, difficulty=5, reps=3 WHERE id=?", (i,))
        self.store.version += 1
        self.app.vocab.refresh()
        self.assertEqual(self.app.vocab.level(lemma_unit(match_key("λόγος"))), 0)


class LineTest(Base):
    def setUp(self):
        super().setUp()
        self.sections = []
        self.its = DialectLine(self.app, self.root, "Segoe UI", 12, self.sections.append)
        self.its.pack(fill="x")

    def word(self, lemma, form, pos="NOUN", feats=""):
        return {"lemma": lemma, "form": form, "pos": pos, "feats": feats}

    def settled(self, *args):
        before = self.its._asked
        self.its.look_up(*args)
        self.assertGreater(self.its._asked, before)
        done = []
        real = self.its.say
        self.its.say = lambda said: (done.append(said), real(said))
        self.wait(lambda: done, "it never answers")
        self.its.say = real
        return [w.cget("text") for w in self.labels(self.its)]

    def labels(self, w):
        return ([w] if isinstance(w, tk.Label) else []) + [x for c in w.winfo_children() for x in self.labels(c)]

    def test_it_says_what_it_is_in_attic(self):
        its = self.settled(self.word("πόλις", "πόλιος"), "grc", HERODOTUS)
        self.assertEqual(its, ["Ionic. In Attic:", "πόλεως", "-ιος for -εως", "Smyth 268 D"])
        self.labels(self.its)[-1].event_generate("<ButtonRelease-1>")
        self.assertEqual(self.sections, ["268 D"])

    def test_nothing_of_an_attic_word_or_of_latin(self):
        self.assertEqual(self.settled(self.word("λόγος", "λόγου"), "grc", HERODOTUS), [])
        self.its.look_up(self.word("rēx", "rēgis"), "la", "")
        self.its.look_up(None, "grc", "")
        self.assertIsNone(self.its.said)

    def test_only_the_last_word_is_answered(self):
        self.its.look_up(self.word("πόλις", "πόλιος"), "grc", HERODOTUS)
        self.assertEqual(self.settled(self.word("λόγος", "λόγου"), "grc", HERODOTUS), [])
        self.assertIsNone(self.its.said)

    def test_of_words_clicked_fast_only_the_last_is_worked_out(self):
        go, real, asked = threading.Event(), self.app.forms.dialect, []

        def slow(lemma, form, *more):
            asked.append(form)
            go.wait(20)
            return real(lemma, form, *more)
        with mock.patch.object(self.app.forms, "dialect", slow):
            self.its.look_up(self.word("λόγος", "λόγου"), "grc", HERODOTUS)
            self.wait(lambda: asked, "it never begins")
            for _ in range(6):
                self.its.look_up(self.word("λόγος", "λόγῳ"), "grc", HERODOTUS)
            self.its.look_up(self.word("πόλις", "πόλιος"), "grc", HERODOTUS)
            go.set()
            self.wait(lambda: self.its.said, "it never answers")
        self.assertEqual(asked, ["λόγου", "πόλιος"])
        self.assertEqual(self.its.said.attic, "πόλεως")


class PopupTest(test_gaps.PopupTest):
    """A card of a form in the pop-ups."""

    def under(self):
        self.root.update()
        return [w.cget("text") for w in self.ov.front_side.frame.master.winfo_children() if isinstance(w, tk.Label)
                and w.winfo_manager()]

    def test_it_says_what_it_asks(self):
        for front, back, asks in (("λόγου", "genitive singular\nof λόγος: word", "What form is this?"),
                                  ("λόγος (word)\ngenitive singular", "λόγου", "What's the form?")):
            with self.subTest(front):
                i = self.store.add(front, back, "Forms", kind="form")
                self.ov.show_card(self.store.get(i), False) if hasattr(self.ov, "show_card") else self.ov._show_sides(self.store.get(i))
                self.assertIn(asks, self.under())


# only this file's own test of them: the rest are test_gaps's
for name in dir(test_gaps.PopupTest):
    if name.startswith("test_"):
        setattr(PopupTest, name, None)


if __name__ == "__main__":
    import unittest
    unittest.main()
