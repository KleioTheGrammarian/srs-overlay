"""The Cards page: what you type in the editor is never lost without a word, whatever else happens in the meantime; and the
Add card window, which asks before it drops what you've written, and points out a card you have. Cards in a temporary
folder.

Run with:  python -m unittest tests.test_cards_page -v

Small windows open while it runs, nearly see-through."""
import tempfile
import time
import tkinter as tk
import traceback
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core.scheduler import format_gap
from scriptorium.ui import card_pictures, cards_page, dialogs, reader_dialogs
from tests import test_places_window
from tests.test_cutouts_window import type_in


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("1100x700")
        self.errors, self.asked, self.yes = [], [], False
        self.root.report_callback_exception = lambda *e: self.errors.append("".join(traceback.format_exception(*e)))

        def ask(title, text, **_):
            self.asked.append(text)
            return self.yes
        for p in (*(mock.patch.object(m, "messagebox", NS(askyesno=ask, showinfo=ask)) for m in (cards_page, dialogs)),
                  *(mock.patch.object(m, "style_window", lambda top: top.attributes("-alpha", 0.02))
                    for m in (dialogs, card_pictures, reader_dialogs)),
                  *(mock.patch.object(m, "bring_forward", lambda *a, **k: None)
                    for m in (dialogs, card_pictures, reader_dialogs))):
            p.start()
            self.addCleanup(p.stop)
        self.app = test_places_window.App(self.root, tmp.name)
        self.store = self.app.store
        self.app.last_answer, self.app.last_deck = lambda: None, "Default"
        self.app.sentences = NS(busy=False)

    def tearDown(self):
        self.root.update()
        self.app.close()
        for job in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.tk.call("after", "cancel", job)
        self.root.destroy()
        self.assertFalse(self.errors, "\n".join(self.errors))


class EditorTest(Base):
    """The page as it is in the main window, with two cards."""

    def setUp(self):
        super().setUp()
        self.field, self.horse = self.store.add("ἀγρός", "field", "Greek"), self.store.add("ἵππος", "horse", "Greek")
        blank = tk.PhotoImage(master=self.root, width=1, height=1)
        self.mgr = NS(app=self.app, s=1.0, top=self.root, deck=None, filter="all", sort="added", sort_desc=False,
                      search_job=None, chk={"on": blank, "off": blank}, import_menu=lambda: None)
        self.page = cards_page.CardsPage(self.mgr, self.root)
        self.page.frame.pack(fill="both", expand=True)
        self.app.changed = self.changed
        self.page.refresh()
        self.choose(self.field)
        self.ed = self.page.editor

    def changed(self):
        """The main window, when something about the cards has changed."""
        self.store.version += 1
        self.page.refresh()

    def choose(self, *cards):
        self.page.tree.selection_set(*map(str, cards))
        self.root.update()                                  # (the list says what's chosen a moment later)

    def type(self, text: str, box=None):
        box = box or self.ed.back
        box.delete("1.0", "end")
        box.insert("1.0", text)
        self.ed._dirty_hint()
        self.root.update()

    def typed(self) -> str:
        return self.ed.back.get("1.0", "end-1c")

    def back(self, card: int) -> str:
        return self.store.get(card).back

    def test_a_card_is_answered_meanwhile(self):
        self.type("field, land")
        self.assertEqual(self.ed.status.cget("text"), "Unsaved changes")
        card = self.store.get(self.horse)
        self.store.save_review(card, self.store.after_answer(card, 7, 1.8e9), 7)
        for _ in range(3):
            self.changed()
            self.root.update()
        self.assertEqual((self.typed(), self.back(self.field)), ("field, land", "field"))
        self.assertTrue(self.ed.is_dirty())
        self.ed.save()
        self.root.update()
        self.assertEqual((self.back(self.field), self.ed.is_dirty()), ("field, land", False))

    def test_another_page_and_back(self):
        self.type("field, land")
        self.page.frame.pack_forget()
        self.root.update()
        self.page.frame.pack(fill="both", expand=True)
        self.page.refresh()
        self.root.update()
        self.assertEqual(self.typed(), "field, land")

    def test_a_search_that_leaves_it_out(self):
        self.type("field, land")
        type_in(self.page.search, "ἵππος")
        self.page.refresh()
        self.root.update()
        self.assertEqual(self.page.tree.get_children(), (str(self.horse),))
        self.assertEqual((self.typed(), self.ed.is_dirty()), ("field, land", True), "it's still there, and not saved")
        self.choose(self.horse)
        self.assertEqual((self.typed(), self.back(self.field)), ("horse", "field, land"))

    def test_choosing_another_card_saves_it_and_can_be_undone(self):
        self.type("field, land")
        self.choose(self.horse)
        self.assertEqual((self.typed(), self.back(self.field), self.back(self.horse)), ("horse", "field, land", "horse"))
        self.assertTrue(self.ed.left_note.winfo_manager())
        self.assertIn("“ἀγρός” are saved", self.ed.left_said.cget("text"))
        self.changed()
        self.root.update()
        self.assertTrue(self.ed.left_note.winfo_manager(), "it stays while this card does")
        self.ed.left_undo.command()
        self.root.update()
        self.assertEqual((self.back(self.field), self.typed()), ("field", "horse"))
        self.choose(self.field)
        self.assertEqual((self.typed(), self.ed.left_note.winfo_manager()), ("field", ""))

    def test_several_chosen(self):
        self.type("field, land")
        self.choose(self.field, self.horse)
        self.assertEqual(self.back(self.field), "field, land")
        self.assertEqual(self.ed.many_lbl.cget("text"), "2 cards selected")

    def test_one_that_cant_be_saved_stays(self):
        self.type("")
        self.choose(self.horse)
        self.root.update()
        self.assertEqual(self.page.selected_ids(), [self.field])
        self.assertEqual((self.typed(), self.back(self.field)), ("", "field"))
        self.assertIn("Each side needs", self.ed.status.cget("text"))
        self.ed.revert_btn.command()
        self.assertEqual((self.typed(), self.ed.is_dirty()), ("field", False))
        self.choose(self.horse)
        self.assertEqual(self.typed(), "horse")

    def test_put_back(self):
        self.assertTrue(self.ed.find_btn.winfo_manager() and not self.ed.revert_btn.winfo_manager())
        self.type("field, land")
        self.assertTrue(self.ed.revert_btn.winfo_manager() and not self.ed.find_btn.winfo_manager())
        self.ed.revert_btn.command()
        self.assertEqual((self.typed(), self.back(self.field)), ("field", "field"))
        self.assertTrue(self.ed.find_btn.winfo_manager() and not self.ed.revert_btn.winfo_manager())

    def test_deleting_it(self):
        self.type("field, land")
        self.yes = True
        self.page.delete()
        self.root.update()
        self.assertEqual((self.store.get(self.field), self.ed.loaded), (None, None))

    # ---- a card is answered while the page is open
    def study(self, card: int, rating: int = 7):
        """Answer it, as the pop-up does, and have the window told of just that."""
        its = self.store.get(card)
        self.store.save_review(its, self.store.after_answer(its, rating, time.time()), rating)
        self.page.answered(card)
        self.root.update()

    def test_an_answer_changes_its_own_row(self):
        with mock.patch.object(self.store, "search", side_effect=AssertionError("the list was filled again")):
            self.study(self.horse)
        row = self.page.tree.item(str(self.horse), "values")
        sched = self.store.get(self.horse).sched            # (two days on from the evening is "1 day" to the morning it's due)
        self.assertEqual(row[3:5], (format_gap(sched.due - time.time()), "2 days"))
        self.assertEqual(self.page.tree.get_children(), (str(self.field), str(self.horse)))
        self.assertIn("2 cards  ·  0 due  ·  1 not started", self.page.sub.texts[0])
        its = {i: self.page.tree.item(i) for i in self.page.tree.get_children()}
        self.page.refresh()
        self.assertEqual({i: self.page.tree.item(i) for i in self.page.tree.get_children()}, its, "as if it had been")

    def test_the_card_in_the_editor_is_answered(self):
        self.study(self.field)
        self.assertIn("REVIEW", self.ed.badge.cget("text"))
        self.type("field, land")
        self.study(self.field)
        self.assertEqual(self.typed(), "field, land")

    def test_a_filter_it_no_longer_fits(self):
        self.page.set_filter("new")
        self.root.update()
        self.study(self.horse)
        self.assertEqual(self.page.tree.get_children(), (str(self.field),))
        self.assertEqual(self.page.count.texts[0], "Showing 1")
        self.page.set_filter("review")
        self.assertEqual(self.page.tree.get_children(), (str(self.horse),))
        self.study(self.field)
        self.assertEqual(set(self.page.tree.get_children()), {str(self.horse), str(self.field)}, "and one that now does")

    def test_the_line_over_the_list_is_what_the_statistics_say(self):
        for i in range(5):
            self.store.add(f"w{i}", "x", "Greek::More" if i % 2 else "Latin")
        self.store.q("UPDATE cards SET state = 'review', due = 1, last_review = 0 WHERE id % 3 = 0")
        for deck in (None, "Greek", "Greek::More", "Latin", "none"):
            st = self.store.stats(time.time(), deck)
            self.assertEqual(self.store.counts(time.time(), deck), (st["total"], st["review_due"], st["new"]), deck)

    def test_the_app_closes(self):
        self.type("field, land")
        self.page.close()
        self.assertEqual(self.back(self.field), "field, land")


class AddCardTest(Base):
    """The Add card window."""

    def open(self, **kw):
        d = dialogs.CardDialog(self.app, **kw)
        self.root.update()
        return d

    def fill(self, d, front, back):
        for box, text in ((d.front, front), (d.back, back)):
            box.delete("1.0", "end")
            box.insert("1.0", text)

    def count(self) -> int:
        return self.store.q("SELECT COUNT(*) FROM cards").fetchone()[0]

    def test_escape_asks_if_something_would_be_lost(self):
        d = self.open()
        d.leave()
        self.assertEqual((d.top.winfo_exists(), self.asked), (0, []), "there was nothing in it")
        d = self.open()
        self.fill(d, "ἀγρός", "field")
        d.leave()
        self.assertEqual((d.top.winfo_exists(), len(self.asked)), (1, 1))
        self.yes = True
        d.leave()
        self.assertFalse(d.top.winfo_exists())
        self.assertEqual(self.count(), 0)

    def test_nothing_is_asked_after_adding_one(self):
        d = self.open()
        self.fill(d, "ἀγρός", "field")
        d.save(again=True)
        d.leave()
        self.assertEqual((d.top.winfo_exists(), self.asked, self.count()), (0, [], 1))

    def test_a_card_you_have(self):
        self.store.add("ἀγρός", "field", "Greek::Nouns")
        d = self.open()
        self.fill(d, "ἀγρός", "a field, land")
        d.save()
        self.assertEqual((self.count(), d.top.winfo_exists()), (1, 1))
        self.assertIn("“ἀγρός / field”, in Greek › Nouns", d.status.cget("text"))
        d.save()                                                    # you want it all the same
        self.assertEqual((self.count(), d.top.winfo_exists()), (2, 0))

    def test_one_that_is_turned_off(self):
        self.store.add("ἀγρός", "field", "Shipped")
        self.store.set_paused("Shipped", True)
        d = self.open()
        self.fill(d, "ἀγρός", "field")
        d.save()
        self.assertIn("Shipped, which is turned off", d.status.cget("text"))
        d.close()

    def test_the_same_word_under_another_form(self):
        with mock.patch.object(self.app.vocab, "card_word", lambda front, back="": "L:ἀγρός" if "ἀγρός" in front else ""):
            i = self.store.add("ὁ ἀγρός", "field")
            self.assertEqual(self.app.vocab.already("ἀγρός, ἀγροῦ, ὁ", "field").id, i)
            self.assertIsNone(self.app.vocab.already("λόγος", "word"))

    def test_the_other_way_round_is_another_card(self):
        def word(front, back=""):
            return "L:ἀγρός" if "ἀγρός" in front or "ἀγρός" in back else ""
        with mock.patch.object(self.app.vocab, "card_word", word):
            self.store.add("ὁ ἀγρός", "field")
            self.assertIsNone(self.app.vocab.already("field", "ὁ ἀγρός"))

    def test_editing_a_card_isnt_adding_one(self):
        i = self.store.add("ἀγρός", "field")
        d = self.open(card=self.store.get(i))
        self.fill(d, "ἀγρός", "a field")
        d.save()
        self.assertEqual((self.count(), self.store.get(i).back), (1, "a field"))


if __name__ == "__main__":
    unittest.main()
