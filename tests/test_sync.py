"""Two computers in step (core/sync.py, sync_tables.py, sync_state.py): each thing somebody can do on one of them, and
what's on the other after. (Many days of it at random: test_sync_days.py.)

Run with:  python -m unittest tests.test_sync -v"""
import contextlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
import unittest
from unittest import mock

from scriptorium.core import sync, sync_state, sync_tables
from scriptorium.core.store import DEFAULT_SETTINGS, SCHEMA, Store
from scriptorium.core.sync_state import State, join, make
from tests.computers import ILIAD, MANUSCRIPT, MEDEA, START, TEXTS, WAR, Clock, Desk, contents, png

DAY = 86400.0
# The settings that belong to a computer and stay there. A new one goes here, or in sync_tables.py if it's about you
STAY = """across_line auto_backup batch_size both_part check_updates compare_font compare_marks compare_picked compare_window
cutout_deck cutout_reverse cutouts_loose_folded exercise_kinds exercise_level find_forms first_weeks_lang forms_deck
forms_drill forms_lang forms_reverse forms_topics graph_add graph_bar graph_kinds graph_last graph_list graph_map graph_nodes
graph_pen graph_recent graph_side graph_sides graph_tints graph_tools
graph_views keys letters_lang library_lang library_tab links_alone links_tags manuscript_window mnemotype_custom
mnemotype_keyboard mnemotype_lang mnemotype_seconds note_color notes_greek notes_last notes_line notes_open notes_tab
notes_tutorial pack_last pack_papers popup_minutes popup_screen practice_popups practice_tab production_lang production_mode quotes_loose_folded
reader_alone reader_colors reader_font reader_scansion reading_deck reading_log recommend_have recommend_lang scan_kinds
scan_lang scan_way scheduler script_last script_try search_query seeded sentences_from sentences_kind sentences_lang sentences_new setup_offered
setup_pending sheet_at_end sheet_names sheet_space sheet_words skip_fullscreen start_with_windows stats_span stats_tab sync_folder
sync_last sync_library sync_me sync_mine sync_on sync_seen sync_serial sync_texts text_size theme translation_font
translation_picked translation_window type_accents type_answers update_checked update_found update_skipped update_told
words_engine words_version""".split()
SHELVES = {"quote_arrangement", "category_quotes", "cutout_arrangement", "category_cutouts"}       # (Places, by their classes)


class TwoDesks(unittest.TestCase):
    """Two computers that share a folder."""
    maxDiff = None

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.shared = os.path.join(self.tmp.name, "shared")
        os.mkdir(self.shared)
        self.clock = Clock()
        running = self.clock.running()
        running.__enter__()
        self.addCleanup(running.__exit__, None, None, None)
        self.desks = []
        self.a, self.b = self.desk("Desktop"), self.desk("Laptop")

    def desk(self, name: str, texts=TEXTS) -> Desk:
        its = Desk(self.tmp.name, name, texts)
        self.desks.append(its)
        self.addCleanup(lambda: its.stop())
        return its

    def begin(self):
        """Both turn it on, one after the other, and then have everything."""
        for d in self.desks:
            d.turn_on(self.shared)
        self.desks[0].sync()

    def rounds(self, n: int = 2):
        """So many rounds on each."""
        for _ in range(n):
            for d in self.desks:
                self.clock.go_on(60)
                d.sync()

    def same(self, places: bool = True) -> dict:
        """All have the same, nobody has anything more to say; what that is."""
        its = [contents(d, places) for d in self.desks]
        for one in its[1:]:
            for part in its[0]:
                self.assertEqual(its[0][part], one[part], part)
        for d in self.desks:
            before = {c.id: c.serial for c in sync.computers(d.step.folder)}
            done = d.sync()
            self.assertEqual((done.new, done.changed, done.waiting), (set(), set(), []))
            self.assertEqual({c.id: c.serial for c in sync.computers(d.step.folder)}, before)
        return its[0]


class CardsTest(TwoDesks):
    def test_cards_that_only_one_had(self):
        a, b = self.a.card("λόγος", "word"), self.b.card("ἵππος", "horse")
        self.begin()
        self.assertEqual({(c["front"], c["back"]) for c in self.same()["cards"].values()},
                         {("λόγος", "word"), ("ἵππος", "horse")})
        self.assertEqual((self.a.get(b).back, self.b.get(a).back), ("horse", "word"))

    def test_the_same_deck_on_both_isnt_there_twice(self):
        """The decks Scriptorium comes with were added on each computer by itself."""
        for d in self.desks:
            for i in range(30):
                d.store.add(f"word {i}", f"meaning {i}", "Greek Top 1000::1–100")
            d.store.set_paused("Greek Top 1000", True)
        self.b.store.set_paused("Greek Top 1000", False)            # started on this one only
        first = self.b.store.search("word 3", sort="added")[0]
        self.b.answer(first.uid, 7, self.clock())
        self.b.store.set_texts([(self.b.store.search("word 5")[0].id, "word 5", "a better meaning")])
        self.begin()
        its = self.same()
        self.assertEqual(len(its["cards"]), 30)
        self.assertEqual(its["paused"], [])                         # it goes on where it was started
        self.assertEqual(len(its["answers"]), 1)
        self.assertEqual([c["state"] for c in its["cards"].values() if c["front"] == "word 3"], ["review"])
        self.assertEqual([c["back"] for c in its["cards"].values() if c["front"] == "word 5"], ["meaning 5"])

    def test_what_this_computer_says_can_count_the_first_time(self):
        for d, back in ((self.a, "horse"), (self.b, "a horse")):
            d.card("ἵππος", back)
        self.a.turn_on(self.shared)
        looked = self.b.step.prepare(self.b.step.begin(self.shared))
        self.assertEqual((looked.differ, [c.counts["cards"] for c in looked.others]), (1, [1]))
        self.assertEqual(sync.counts_of(looked.state)["cards"], 1)
        looked.files.close()
        self.assertEqual(self.b.step.on, False)                     # (only looked)
        self.b.turn_on(self.shared, mine=True)
        self.rounds(1)
        self.assertEqual([c["back"] for c in self.same()["cards"].values()], ["a horse"])

    def test_changes_go_both_ways(self):
        uid, other = self.a.card("λόγος", "word"), self.a.card("ἵππος", "horse")
        self.begin()
        self.a.store.update_text(self.a.id_of(uid), "ὁ λόγος", "word, speech", "Greek::Nouns")
        self.b.store.set_hint(self.b.id_of(uid), "logic")
        self.b.store.set_off([self.b.id_of(other)], True)
        self.b.store.set_gap([self.b.id_of(uid)], True)
        self.rounds()
        its = self.same()["cards"]
        self.assertEqual([its[uid][k] for k in ("front", "back", "deck", "hint", "gap")],
                         ["ὁ λόγος", "word, speech", "Greek::Nouns", "logic", 1])
        self.assertEqual(its[other]["off"], 1)

    def test_a_deleted_card(self):
        uid, stays = self.a.card("λόγος"), self.a.card("ἵππος")
        self.begin()
        self.b.answer(uid, 7, self.clock())
        self.b.sync()
        self.a.store.delete([self.a.id_of(uid)])
        self.rounds()
        its = self.same()
        self.assertEqual(list(its["cards"]), [stays])
        self.assertEqual(its["answers"], [])

    def test_a_card_changed_after_it_was_deleted_elsewhere_stays(self):
        uid = self.a.card("λόγος")
        self.begin()
        for n in range(3):
            self.a.answer(uid, 7, self.clock())
            self.clock.go_on(40 * DAY)
            self.rounds(1)
        self.a.store.delete([self.a.id_of(uid)])
        self.a.sync()
        self.clock.go_on(60)
        self.b.store.update_text(self.b.id_of(uid), "λόγος", "speech", "Greek")
        self.rounds()
        its = self.same()
        self.assertEqual(its["cards"][uid]["back"], "speech")
        self.assertEqual(len(its["answers"]), 3)                    # with everything it had

    def test_decks(self):
        for i in range(3):
            self.a.card(f"word {i}", deck="Greek::Ch 1")
        self.begin()
        self.a.store.rename_deck("Greek", "Ancient Greek")
        self.b.store.set_paused("Greek", True)
        self.rounds()
        self.assertEqual({c["deck"] for c in self.same()["cards"].values()}, {"Ancient Greek::Ch 1"})
        self.b.store.set_paused("Ancient Greek", True)
        self.rounds()
        self.assertEqual(self.same()["paused"], ["Ancient Greek::Ch 1"])
        self.a.store.set_paused("Ancient Greek", False)
        self.rounds()
        self.assertEqual(self.same()["paused"], [])

    def test_pictures(self):
        uid = self.a.card("λόγος")
        self.begin()
        cut = self.a.cutout(1)
        self.a.store.set_card_pictures(self.a.id_of(uid), {"front": cut.id})
        self.a.store.set_card_images(self.a.id_of(uid), {"back": png(7)})
        self.b.cutout(2)
        self.rounds()
        its = self.same()
        self.assertEqual((len(its["cutouts"]), len(its["cutouts on cards"]), its["images"]), (2, 1, [(uid, "back", png(7))]))
        self.b.store.set_card_images(self.b.id_of(uid), {"back": png(8)})
        self.b.cutouts.remove(next(c.item for c in self.b.cutouts.all() if c.page == "1r"))
        self.a.cutouts.set_label(cut.id, "μῆνιν")
        self.rounds()
        its = self.same()
        self.assertEqual((its["images"], its["cutouts on cards"]), ([(uid, "back", png(8))], []))
        self.b.store.set_card_images(self.b.id_of(uid), {"back": None})
        self.rounds()
        self.assertEqual(self.same()["images"], [])

    def test_the_same_word_is_still_worked_out(self):
        """What a card teaches is worked out on each computer, so it mustn't stay what another front taught."""
        uid = self.a.card("λόγος")
        self.begin()
        for d in self.desks:
            d.store.set_words([("λόγος", d.id_of(uid))])
        self.a.store.update_text(self.a.id_of(uid), "ἵππος", "horse", "Greek")
        self.rounds()
        self.assertEqual(self.b.store.q("SELECT word FROM cards").fetchone()[0], None)


class AnswersTest(TwoDesks):
    def setUp(self):
        super().setUp()
        self.uid = self.a.card("λόγος")
        self.begin()

    def test_answers_from_both_are_put_together(self):
        """Both answered it before hearing from the other: its schedule is what all the answers make it."""
        for d, rating in ((self.a, 7), (self.b, 9), (self.a, 2), (self.b, 7)):
            self.clock.go_on(5 * DAY)
            d.answer(self.uid, rating, self.clock())
        self.rounds()
        its = self.same()
        self.assertEqual([r[2] for r in its["answers"]], [7, 9, 2, 7])
        alone = Desk(self.tmp.name, "Alone", ())
        self.addCleanup(alone.stop)
        card = alone.card("λόγος")
        for _, ts, rating, *_ in its["answers"]:
            alone.answer(card, rating, ts)
        want, got = alone.get(card).sched, self.a.get(self.uid).sched
        for part in ("state", "stability", "difficulty", "reps", "lapses", "last_review"):
            self.assertEqual(getattr(got, part), getattr(want, part), part)
        self.assertLess(abs(got.due - want.due), 5 * DAY)           # (a gap is spread a little, by the card's id)

    def test_answers_on_one_give_the_other_just_that_schedule(self):
        for n in range(4):
            self.a.answer(self.uid, 7, self.clock())
            self.clock.go_on(20 * DAY)
        self.rounds(1)
        self.assertEqual(self.b.get(self.uid).sched, self.a.get(self.uid).sched)
        self.same()
        self.b.answer(self.uid, 8, self.clock())
        self.rounds()
        self.assertEqual(len(self.same()["answers"]), 5)
        self.assertEqual(self.a.get(self.uid).sched.reps, 5)

    def test_an_answer_taken_back(self):
        self.a.answer(self.uid, 7, self.clock())
        self.rounds()
        self.clock.go_on(DAY)
        wrong = self.b.answer(self.uid, 1, self.clock())
        self.rounds()
        self.assertEqual(self.a.get(self.uid).sched.state, "relearning")
        self.assertTrue(self.b.store.undo_answer(wrong))
        self.rounds()
        its = self.same()
        self.assertEqual([r[2] for r in its["answers"]], [7])
        self.assertEqual(its["cards"][self.uid]["state"], "review")

    def test_a_card_made_new_again(self):
        for n in range(3):
            self.a.answer(self.uid, 7, self.clock())
            self.clock.go_on(20 * DAY)
        self.rounds()
        self.b.answer(self.uid, 7, self.clock())            # (before it's made new again, and not known there)
        self.clock.go_on(DAY)
        self.a.store.reset([self.a.id_of(self.uid)])
        self.rounds()
        its = self.same()
        self.assertEqual((its["cards"][self.uid]["state"], its["cards"][self.uid]["reps"], len(its["answers"])), ("new", 0, 4))
        self.clock.go_on(DAY)
        self.b.answer(self.uid, 7, self.clock())
        self.rounds()
        self.assertEqual(self.same()["cards"][self.uid]["reps"], 1)

    def test_a_card_made_new_twice_keeps_its_history(self):
        for n in range(3):
            for _ in range(2):
                self.a.answer(self.uid, 7, self.clock())
                self.clock.go_on(20 * DAY)
            self.a.store.reset([self.a.id_of(self.uid)])
            self.clock.go_on(DAY)
        self.rounds()
        self.assertEqual([r[5] for r in self.same()["answers"]], ["new", "review"] * 3)

    def test_marked_as_forgotten(self):
        self.a.answer(self.uid, 7, self.clock())
        self.rounds()
        self.clock.go_on(DAY)
        self.b.store.forget([self.b.id_of(self.uid)])
        self.rounds()
        its = self.same()
        self.assertEqual([r[4] for r in its["answers"]], [0, 1])
        self.assertEqual(its["cards"][self.uid]["state"], "relearning")

    def test_another_schedule_moves_every_card(self):
        for n in range(3):
            self.a.answer(self.uid, 7, self.clock())
            self.clock.go_on(20 * DAY)
        self.rounds()
        due = self.b.get(self.uid).sched.due
        self.a.store.set_setting("retention", 80)
        self.a.store.regap_all()
        self.rounds()
        self.same()
        self.assertGreater(self.b.get(self.uid).sched.due, due)
        self.assertEqual(self.b.store.setting("retention"), "80")

    def test_practice(self):
        self.a.answer(self.uid, 7, self.clock())
        self.b.sync()
        self.rounds()
        self.b.store.save_practice(self.b.get(self.uid), 2, self.clock())
        self.rounds()
        self.assertEqual([m for _, _, m in self.same()["practice"]], [1])


class OtherThingsTest(TwoDesks):
    def test_quotes_and_their_categories(self):
        poetry = self.a.quotes.add_category("Poetry")
        homer = self.a.quotes.add_category("Homer", poetry)
        first, second = self.a.quote(ILIAD, 1, homer), self.a.quote(ILIAD, 2, poetry)
        self.b.quote(ILIAD, 1, self.b.quotes.add_category("poetry"))        # the same quote, and the same category
        self.begin()
        its = self.same()
        self.assertEqual((len(its["quotes"]), its["quote shelf"]["categories"]), (2, ["Poetry", "Poetry > Homer"]))
        self.a.quotes.rename_category(homer, "Ὅμηρος")
        self.b.quotes.arrange([self.b.quote(MEDEA, 3).item, *[q.item for q in self.b.quotes.all() if q.urn == ILIAD]])
        self.rounds()
        self.assertEqual(self.same()["quote shelf"]["categories"], ["Poetry", "Poetry > Ὅμηρος"])
        self.a.quotes.remove(second.item)
        self.a.quotes.delete_category(homer)
        self.rounds()
        its = self.same()
        self.assertEqual((len(its["quotes"]), its["quote shelf"]["categories"]), (2, ["Poetry"]))
        self.assertEqual(sorted(its["quote shelf"]["of"].values()), ["Poetry"])

    def test_deleting_a_category_with_one_of_the_same_name_in_it(self):
        """What was in the inner one stays in it: it moves up, where the outer one was."""
        for shelf in (self.a.quotes, self.a.library):
            outer = shelf.add_category("Homer")
            inner = shelf.add_category("Homer", outer)
            last = shelf.add_category("To read", inner)
            shelf.set_category([self.a.quote(ILIAD, 1).item if shelf is self.a.quotes else ILIAD], inner)
            shelf.delete_category(outer)
            self.assertEqual({c["id"]: (c["name"], c["parent"]) for c in shelf.categories()},
                             {inner: ("Homer", 0), last: ("To read", inner)})
            self.assertEqual([getattr(c, "id", c) for c in shelf.category_of().values()], [inner])

    def test_a_category_that_got_something_new_elsewhere_stays(self):
        homer = self.a.quotes.add_category("Homer")
        self.a.quote(ILIAD, 1, homer)
        self.begin()
        self.b.quote(ILIAD, 2, self.b.quotes.find_category("Homer"))
        self.a.quotes.delete_category(homer)
        self.rounds(3)
        its = self.same()["quote shelf"]
        self.assertEqual((its["categories"], [k[1] for k in its["of"]]), (["Homer"], ["1.3"]))

    def test_the_library(self):
        """Its texts aren't sent, but what you've done with them is."""
        self.a.library.set_category([ILIAD], self.a.library.add_category("Poetry"))
        self.a.library.arrange([WAR, MEDEA])
        self.a.library.set_position(ILIAD, 3)
        self.a.library.set_manuscript_mark(ILIAD, MANUSCRIPT["manifest"], "12r", "1.5")
        self.begin()
        its = self.same()
        self.assertEqual((its["library"]["of"], [p[:2] for p in its["pages"]]), ({ILIAD: "Poetry"}, [(ILIAD, 3)]))
        self.clock.go_on(60)
        self.b.library.set_position(ILIAD, 9)
        self.b.library.delete_manuscript_mark(ILIAD, MANUSCRIPT["manifest"], "12r")
        self.rounds()
        its = self.same()
        self.assertEqual(([p[:2] for p in its["pages"]], its["marks"]), ([(ILIAD, 9)], []))

    def test_a_text_removed_from_one_library_stays_in_its_category_on_the_other(self):
        self.a.library.set_category([ILIAD, MEDEA], self.a.library.add_category("Poetry"))
        self.a.library.set_position(MEDEA, 4)
        self.begin()
        self.b.library.delete_work(MEDEA)
        self.rounds()
        self.assertEqual(self.a.library.category_of().keys(), {ILIAD, MEDEA})
        self.assertEqual(self.b.library.category_of().keys(), {ILIAD})
        self.b.import_text(MEDEA)                                   # and there it's put back when the text is
        self.b.library.reload()
        self.rounds()
        self.assertEqual(self.b.library.position(MEDEA), 4)
        self.same()

    def test_a_library_made_anew_deletes_nothing_elsewhere(self):
        self.a.library.set_category([ILIAD], self.a.library.add_category("Poetry"))
        self.begin()
        self.b.stop()
        for name in ("library.db", "library.db-wal", "library.db-shm"):
            if os.path.exists(os.path.join(self.b.dir, name)):
                os.remove(os.path.join(self.b.dir, name))
        self.b.start()
        self.rounds()                                               # (none at all, for a while)
        self.b.import_text(ILIAD)
        self.b.library.reload()
        self.rounds()
        for d in self.desks:
            self.assertEqual([c["name"] for c in d.library.categories()], ["Poetry"])
            self.assertEqual(list(d.library.category_of()), [ILIAD])

    def test_notes_and_what_was_read(self):
        note = self.a.note(ILIAD, 2, "why the dative?")
        self.a.note(MEDEA, 4)
        work, its = self.a.library.work(ILIAD), self.a.library.passages(ILIAD)
        self.a.finished.mark(work, its, 0, 9)
        self.b.finished.mark(self.b.library.work(WAR), self.b.library.passages(WAR), 0, 19)
        self.a.reading.add(ILIAD, "Iliad", "1.1–8", 120, 80)
        line = self.b.reading.add(WAR, "Gallic War", "1.1–8", 60, 70)
        self.begin()
        found = self.same()
        self.assertEqual([len(found[k]) for k in ("notes", "finished", "reading")], [2, 2, 2])
        self.a.notes.change(note.id, text="of interest", color="blue")
        self.b.reading.change(line, 5, 70)
        self.b.notes.remove(next(n.id for n in self.b.notes.all() if n.urn == MEDEA))
        self.a.finished.unmark(work, its, 3, 5)
        self.rounds()
        found = self.same()
        self.assertEqual([len(found[k]) for k in ("notes", "finished", "reading")], [1, 3, 2])
        self.assertEqual(self.b.notes.all()[0].text, "of interest")
        self.assertEqual(self.b.finished.spans(ILIAD, 20), [(0, 2), (6, 9)])

    def test_something_marked_twice_goes_as_one(self):
        """Pages that overlap, and part of both unmarked: what's left of each is the same."""
        work, its = self.a.library.work(ILIAD), self.a.library.passages(ILIAD)
        for d in self.desks:
            d.finished.mark(work, its, 5, 6, now=START)
            d.finished.mark(work, its, 4, 6, now=START)
        self.a.finished.unmark(work, its, 4, 5)
        self.begin()
        self.assertEqual(len(self.same()["finished"]), 3)
        self.a.finished.unmark(work, its, 4, 5)
        self.rounds()
        self.assertEqual(len(self.same()["finished"]), 1)
        self.b.finished.unmark(work, its, 6, 6)
        self.rounds()
        self.assertEqual((self.same()["finished"], self.a.finished.spans(ILIAD, 20)), ([], []))

    def test_a_note_in_another_copy_of_the_text(self):
        """One computer has a copy with three lines more at the start: the note goes where its words are."""
        self.clock.go_on(DAY)
        self.b.read_again(ILIAD, extra=3)
        note = self.a.note(ILIAD, 2, "here")
        self.a.finished.mark(self.a.library.work(ILIAD), self.a.library.passages(ILIAD), 0, 4)
        self.begin()
        self.b.notes.settle(self.b.library)
        self.b.finished.settle(self.b.library)
        there = self.b.notes.all()[0]
        self.assertEqual((there.quote.start[0], there.quote.text, there.lost), (note.quote.start[0] + 3, note.quote.text, False))
        self.assertEqual(self.b.finished.spans(ILIAD, 23), [(3, 7)])
        self.rounds()
        self.assertEqual(self.a.notes.all()[0].quote.start, note.quote.start)
        self.same(places=False)

    def test_a_headword_for_one_word_waits_for_the_same_copy_of_the_text(self):
        self.clock.go_on(DAY)
        self.b.read_again(ILIAD, extra=3)
        self.begin()
        self.a.store.set_lemma_fix("λογος", "λογος", "λέγω", "VERB")
        self.a.store.set_lemma_fix("λογος", "λογος", "λόγος", "NOUN", ILIAD, 2, 10)
        self.rounds()
        self.assertEqual([f["urn"] for f in self.b.store.lemma_fixes()], [""])          # its places aren't these
        self.a.read_again(ILIAD, extra=3)                           # now it's read again here too, and the fix moves
        self.rounds()
        self.assertEqual(sorted((f["urn"], f["seq"]) for f in self.b.store.lemma_fixes()), sorted(
            (f["urn"], f["seq"]) for f in self.a.store.lemma_fixes()))
        self.same(places=False)

    def test_the_rest(self):
        urn = self.a.own.save("grc", "Me", "Mine", "μῆνιν ἄειδε", True).urn
        self.a.store.save_composition("grc", "ὁ παῖς τρέχει.")
        self.a.store.save_search("Datives", "case:Dat")
        self.a.store.set_form_rule("λεγω", "ειπον", True)
        self.a.pages.keep((ILIAD, "m", "c"), "μηνιν")
        self.a.editions.add(ILIAD, "Monro", "μῆνιν")
        self.a.store.set_setting("languages", "grc")
        self.b.store.set_setting("languages", "la")
        self.a.store.set_setting("exercises_done", json.dumps({"grc": ["c1", "t4"]}))
        self.b.store.set_setting("exercises_done", json.dumps({"grc": ["c2"], "la": ["j1"]}))
        self.b.translations.save(self.b.quote(ILIAD, 5), "a word")
        self.a.store.q("INSERT INTO form_misses VALUES ('grc', 'name', 'λύω', 'VERB', 'ἔλυσα', 2, ?)", (self.clock(),))
        self.a.store.save()
        self.begin()
        its = self.same()
        for part in ("own_texts", "compositions", "searches", "form_rules", "page_readings", "pasted_editions",
                     "my_translations", "form_misses"):
            self.assertEqual(len(its[part]), 1, part)
        self.assertEqual(self.a.store.languages(), ["grc", "la"])
        self.assertEqual(json.loads(self.a.store.setting("exercises_done")), {"grc": ["c1", "c2", "t4"], "la": ["j1"]})
        self.b.store.set_setting("languages", "grc")
        self.b.own.save("grc", "Me", "Mine", "μῆνιν ἄειδε θεά", True, urn)
        self.b.store.save_composition("grc", "ὁ παῖς ἔδραμεν.", 1)
        self.b.store.delete_search(1)
        self.b.store.set_form_rule("λεγω", "ειπον", None)
        self.a.store.save_search("datives", "case:Dat pos:NOUN")
        self.a.pages.keep((ILIAD, "m", "c"), "")
        self.rounds()
        its = self.same()
        self.assertEqual([len(its[k]) for k in ("own_texts", "compositions", "form_rules", "page_readings")], [1, 1, 0, 0])
        self.assertEqual(self.a.own.get(urn).text, "μῆνιν ἄειδε θεά")
        self.assertEqual(self.a.store.languages(), ["grc"])

    def test_what_belongs_to_a_computer_stays_there(self):
        self.a.store.set_setting("theme", "light")
        self.a.store.set_setting("popup_minutes", 60)
        self.begin()
        self.assertEqual([self.b.store.setting(k) for k in ("theme", "popup_minutes")], ["dark", "15"])


class NothingLostTest(TwoDesks):
    def test_a_note_changed_on_both_at_once_keeps_the_other_version(self):
        self.a.note(ILIAD, 2, "first")
        uid = self.a.card("λόγος", "word")
        self.begin()
        self.a.notes.change(1, text="written on the desktop")
        self.a.store.set_texts([(self.a.id_of(uid), "λόγος", "speech")])
        self.clock.go_on(60)
        self.b.notes.change(1, text="written on the laptop")
        self.b.store.set_texts([(self.b.id_of(uid), "λόγος", "reason")])
        self.b.sync()                   # neither has heard of the other's
        self.rounds()
        self.same()
        self.assertEqual({d.notes.all()[0].text for d in self.desks}, {"written on the laptop"})
        for d in self.desks:
            kept = {(k["kind"], k["text"], k["computer"]) for k in d.step.kept()}
            self.assertIn(("notes", "written on the desktop", "Desktop"), kept)
            self.assertEqual({k[0] for k in kept}, {"notes", "cards"})
            self.assertEqual(len(kept), 2)
        self.a.step.dismiss([k["id"] for k in self.a.step.kept()])
        self.rounds()
        self.assertEqual(self.b.step.kept(), [])

    def test_a_change_after_a_change_isnt_one_at_once(self):
        self.a.note(ILIAD, 2, "first")
        self.begin()
        for n in range(4):
            for d in self.desks:
                d.notes.change(d.notes.all()[0].id, text=f"{n} {d.name}")
                d.sync()
                self.clock.go_on(60)
                (self.b if d is self.a else self.a).sync()
        self.assertEqual(self.a.step.kept(), [])

    def test_what_you_wrote_on_a_card_deleted_elsewhere(self):
        uid = self.a.card("λόγος", "word")
        self.begin()
        self.b.store.set_hint(self.b.id_of(uid), "a long and useful hint")
        self.b.sync()
        self.clock.go_on(60)
        self.a.store.delete([self.a.id_of(uid)])
        self.rounds()
        self.assertEqual(self.same()["cards"], {})
        self.assertEqual([k["text"] for k in self.a.step.kept()], ["a long and useful hint"])

    def test_the_files_are_copied_first(self):
        self.a.card("λόγος")
        self.b.card("ἵππος")
        self.b.library.set_category([ILIAD], self.b.library.add_category("Poetry"))
        self.begin()
        there = os.listdir(self.b.step.backups)
        self.assertEqual(sorted(n.split("-before")[0] for n in there), ["cards", "library"])
        with_it = sqlite3.connect(os.path.join(self.b.step.backups, next(n for n in there if n.startswith("cards"))))
        self.assertEqual([r[0] for r in with_it.execute("SELECT front FROM cards")], ["ἵππος"])
        with_it.close()

    def test_many_deleted_at_once_are_copied_first(self):
        for i in range(30):
            self.a.card(f"word {i}")
        self.begin()
        n = len(os.listdir(self.b.step.backups))
        self.clock.go_on(5)
        self.a.store.delete_deck("Greek")
        with mock.patch("time.strftime", lambda f, *a: f.replace("%Y%m%d-%H%M%S", "later")):
            self.rounds()
        self.assertEqual(self.same()["cards"], {})
        self.assertEqual(len(os.listdir(self.b.step.backups)), n + 1)

    def test_a_backup_put_back_asks_first(self):
        uid, other = self.a.card("λόγος", "word"), self.a.card("ἵππος", "horse")
        self.begin()
        self.a.step.store.backup(self.a.dir, "copy")
        copy = next(os.path.join(self.a.dir, n) for n in os.listdir(self.a.dir) if n.startswith("copy"))
        self.a.answer(uid, 7, self.clock())
        self.a.store.delete([self.a.id_of(other)])
        self.rounds()
        for back, cards, answers in (("mine", 2, 0), ("theirs", 2, 0)):
            self.a.stop()
            shutil.copy(copy, os.path.join(self.a.dir, "cards.db"))
            self.a.start()
            with self.assertRaises(sync.Older):
                self.a.sync()
            self.clock.go_on(60)
            self.a.sync(back=back)
            self.rounds()
            its = self.same()
            self.assertEqual((len(its["cards"]), len(its["answers"])), (cards, answers), back)

    def test_a_backup_brought_up_to_date(self):
        uid, other = self.a.card("λόγος", "word"), self.a.card("ἵππος", "horse")
        self.begin()
        self.a.store.backup(self.a.dir, "copy")
        copy = next(os.path.join(self.a.dir, n) for n in os.listdir(self.a.dir) if n.startswith("copy"))
        self.a.answer(uid, 7, self.clock())
        self.a.store.delete([self.a.id_of(other)])
        self.a.sync()                   # (the other computer hasn't seen it: only this one's own folder has it)
        self.a.stop()
        shutil.copy(copy, os.path.join(self.a.dir, "cards.db"))
        self.a.start()
        self.a.sync(back="theirs")
        self.rounds()
        its = self.same()
        self.assertEqual((list(its["cards"]), len(its["answers"])), ([uid], 1))


class FolderTest(TwoDesks):
    def index(self, desk: Desk) -> str:
        return os.path.join(next(c.folder for c in sync.computers(desk.step.folder) if c.id == desk.step.me[0]), sync.INDEX)

    def test_files_that_havent_all_arrived(self):
        """OneDrive brings a folder's files in any order: a computer whose index is here before the rest waits."""
        self.begin()
        uid = self.a.card("λόγος")
        self.a.store.set_card_images(self.a.id_of(uid), {"front": png(1)})
        self.a.sync()
        there = os.path.dirname(self.index(self.a))
        for sub in (sync.PIECES, sync.PICTURES):
            away = os.path.join(self.tmp.name, "away")
            os.rename(os.path.join(there, sub), away)
            os.mkdir(os.path.join(there, sub))
            self.assertEqual(self.b.sync().waiting, ["Desktop"])
            self.assertIsNone(self.b.get(uid))
            os.rmdir(os.path.join(there, sub))
            os.rename(away, os.path.join(there, sub))
        piece = next(p for p in os.scandir(os.path.join(there, sync.PIECES))
                     if p.name in json.load(open(self.index(self.a), encoding="utf-8"))["pieces"].values()
                     and p.name not in os.listdir(os.path.join(os.path.dirname(self.index(self.b)), sync.PIECES)))
        with open(piece.path, "rb") as f:
            data = f.read()
        with open(piece.path, "wb") as f:
            f.write(data[:-3])                                      # half of it
        self.b.stop()
        self.b.start()                                              # (it needn't read again what it has just read)
        self.assertEqual(self.b.sync().waiting, ["Desktop"])
        with open(piece.path, "wb") as f:
            f.write(data)
        self.assertEqual(self.b.sync().waiting, [])
        self.assertIsNotNone(self.b.get(uid))

    def test_nothing_is_written_when_nothing_changed(self):
        self.a.card("λόγος")
        self.begin()
        self.rounds()
        self.assertFalse(self.a.step.changed_here or self.a.step.changed_there(self.a.step.begin()))
        self.b.card("ἵππος")
        self.assertTrue(self.b.step.changed_here)
        self.b.sync()
        self.assertTrue(self.a.step.changed_there(self.a.step.begin()))
        files = sorted(os.listdir(os.path.dirname(self.index(self.a))))
        self.assertEqual(files, [sync.INDEX, sync.PICTURES, sync.PIECES])

    def test_a_folder_that_isnt_there(self):
        with self.assertRaises(sync.NoFolder):
            self.a.step.store.set_setting("sync_folder", os.path.join(self.tmp.name, "nowhere"))
            self.a.sync()
        uid = self.a.card("λόγος", "word")
        self.begin()
        last = self.a.step.last
        os.rename(self.shared, self.shared + " away")
        self.a.store.set_texts([(self.a.id_of(uid), "λόγος", "the first change")])
        self.assertTrue(self.a.sync().alone)
        self.assertEqual((self.a.step.changed_here, self.a.step.changed_there(self.a.step.begin()), self.a.step.last),
                         (False, False, last))
        self.clock.go_on(60)
        self.b.store.set_texts([(self.b.id_of(uid), "λόγος", "the second change")])
        self.b.sync()
        os.rename(self.shared + " away", self.shared)
        for d in self.desks:                                        # (and what a still has to write there counts)
            self.assertTrue(d.step.changed_there(d.step.begin()))
        self.rounds()
        self.assertEqual(self.same()["cards"][uid]["back"], "the second change")

    def test_a_folder_that_cant_be_written_in(self):
        uid = self.a.card("λόγος", "word")
        self.begin()
        self.a.store.set_hint(self.a.id_of(uid), "logic")
        with mock.patch("scriptorium.core.sync.put_whole", side_effect=OSError("the disk is full")):
            with self.assertRaises(OSError):
                self.a.sync()
        self.assertTrue(self.a.step.changed_there(self.a.step.begin()))
        self.rounds()
        self.assertEqual(self.same()["cards"][uid]["hint"], "logic")

    def test_the_folder_inside_can_be_chosen_too(self):
        self.a.turn_on(self.shared)
        self.b.turn_on(os.path.join(self.shared, sync.FOLDER))
        self.assertEqual(self.a.step.folder, self.b.step.folder)

    def test_a_piece_that_was_removed_is_written_again(self):
        self.a.card("λόγος")
        self.begin()
        there = os.path.join(os.path.dirname(self.index(self.a)), sync.PIECES)
        n = len(os.listdir(there))
        for name in os.listdir(there):
            os.remove(os.path.join(there, name))
        self.a.sync()
        self.assertGreater(len(os.listdir(there)), n // 2)

    def test_an_index_from_a_later_version_is_left(self):
        self.a.card("λόγος")
        self.a.turn_on(self.shared)
        with open(self.index(self.a), encoding="utf-8") as f:
            its = json.load(f)
        with open(self.index(self.a), "w", encoding="utf-8") as f:
            json.dump(its | {"format": sync_state.FORMAT + 1}, f)
        done = self.b.turn_on(self.shared)
        self.assertEqual((done.newer, contents(self.b)["cards"]), (["Desktop"], {}))

    def test_a_name_that_isnt_a_checksum_is_never_opened(self):
        self.a.card("λόγος")
        self.a.turn_on(self.shared)
        with open(self.index(self.a), encoding="utf-8") as f:
            its = json.load(f)
        its["pieces"] = {k: "../../../secret" for k in its["pieces"]}
        with open(self.index(self.a), "w", encoding="utf-8") as f:
            json.dump(its, f)
        self.assertEqual(self.b.turn_on(self.shared).waiting, ["Desktop"])

    def test_a_copy_of_the_files_doesnt_pass_for_this_computer(self):
        self.a.card("λόγος")
        self.begin()
        self.a.stop()
        shutil.copytree(self.a.dir, os.path.join(self.tmp.name, "Copied"))
        self.a.start()
        other = Desk(self.tmp.name, "Copied", ())
        self.addCleanup(lambda: other.stop())
        self.assertTrue(other.step.moved)
        self.assertFalse(other.step.on)
        self.desks.append(other)
        other.card("ἵππος")
        other.turn_on(self.shared)
        self.assertEqual(len({d.step.me[0] for d in self.desks}), 3)
        self.rounds()
        self.assertEqual(len(self.same()["cards"]), 2)

    def test_something_changed_while_it_was_being_worked_out(self):
        self.begin()
        done = self.a.step.prepare(self.a.step.begin())
        self.a.card("λόγος")
        self.assertFalse(self.a.step.commit(done))
        done.files.close()
        self.a.sync()
        self.rounds()
        self.assertEqual(len(self.same()["cards"]), 1)

    def test_what_a_later_version_adds_is_passed_on(self):
        """A kind of thing, and a field of a card, that this version doesn't know."""
        uid = self.a.card("λόγος")
        self.begin()
        its = State()
        for name, piece in self.a.step.prepare(self.a.step.begin()).state.pieces().items():
            its.take(name, piece)
        stamp = [START + 9 * DAY, "later"]
        its.records["songs"]["1"] = make({"tune": ("la la", stamp)})
        its.records["cards"][uid] = sync_state.join_records(its.records["cards"][uid], make({"colour": ("red", stamp)}))
        later = self.desk("Later")
        later.turn_on(self.shared)
        done = later.step.prepare(later.step.begin())
        done.state = join(done.state, its)
        done.pieces = {k: sync_state.written(v) for k, v in done.state.pieces().items()}
        done.sums = {k: sync_state.checksum(v) for k, v in done.pieces.items()}
        done.serial += 1
        later.step.send(done)
        self.desks.remove(later)
        self.a.store.set_hint(self.a.id_of(uid), "a hint")
        self.rounds()
        done = self.b.step.prepare(self.b.step.begin())
        self.assertEqual(sync_state.value(done.state.records["songs"]["1"], "tune"), "la la")
        self.assertEqual([sync_state.value(done.state.records["cards"][uid], f) for f in ("colour", "hint")], ["red", "a hint"])
        self.same()


class ThreeTest(TwoDesks):
    def test_a_card_deleted_answered_and_changed_on_three(self):
        """The change came last, so the card stays: with the answer, though the computer it was given on had deleted
        the card by then."""
        c, uid = self.desk("Tablet"), self.a.card("λόγος", "word")
        self.begin()
        self.b.answer(uid, 7, self.clock())
        self.a.store.delete([self.a.id_of(uid)])
        self.a.sync()
        self.b.sync()
        self.assertIsNone(self.b.get(uid))
        os.rename(self.shared, self.shared + " away")
        self.clock.go_on(60)
        c.store.set_texts([(c.id_of(uid), "λόγος", "speech")])
        c.sync()
        os.rename(self.shared + " away", self.shared)
        self.rounds()
        its = self.same()
        self.assertEqual((its["cards"][uid]["back"], its["cards"][uid]["reps"], len(its["answers"])), ("speech", 1, 1))

    def test_a_text_just_read_again(self):
        self.begin()
        self.a.import_text(ILIAD, extra=2)
        self.a.library.reload()
        with self.assertRaises(sync.Busy):
            self.a.sync()

    def test_three_and_one_that_was_away(self):
        c = self.desk("Tablet", (ILIAD,))
        uid = self.a.card("λόγος")
        self.begin()
        self.rounds()
        self.a.answer(uid, 7, self.clock())
        self.clock.go_on(30 * DAY)
        c.answer(uid, 7, self.clock())
        self.b.store.set_hint(self.b.id_of(uid), "logic")
        self.desks.remove(c)
        self.rounds(3)
        self.desks.append(c)
        self.rounds(3)
        cards = [contents(d)["cards"] for d in self.desks]
        self.assertEqual(cards[0], cards[1])
        self.assertEqual(cards[0], cards[2])
        self.assertEqual((cards[2][uid]["reps"], cards[2][uid]["hint"]), (2, "logic"))


class RulesTest(unittest.TestCase):
    """sync_state.py by itself, and what it's given."""
    def test_a_new_table_or_setting_isnt_forgotten(self):
        """Each is said to be shared or not: one that nobody thought of would quietly stay on its computer."""
        shared = {*sync_tables.PLAIN, *sync_tables.SEVERAL}
        self.assertEqual(shared & set(STAY), set())
        self.assertEqual(shared | set(STAY), set(DEFAULT_SETTINGS))
        with open(sync_tables.__file__, encoding="utf-8") as f:
            named = set(re.findall(r"\w+", f.read()))
        with contextlib.closing(sqlite3.connect(":memory:")) as db:
            db.executescript(SCHEMA)
            tables = {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        self.assertEqual(tables - named, SHELVES)

    def test_the_later_of_each_field(self):
        a = make({"front": ("a", [1.0, "x"]), "back": ("b", [5.0, "x"])})
        b = make({"front": ("c", [2.0, "y"]), "back": ("d", [3.0, "y"])})
        self.assertEqual(sync_state.join_records(a, b)["f"], {"front": "c", "back": "b"})
        self.assertEqual(sync_state.join_records(a, b), sync_state.join_records(b, a))
        self.assertEqual(sync_state.join_records(a, sync_state.gone([5.0, "z"])), sync_state.gone([5.0, "z"]))
        self.assertTrue(sync_state.alive(sync_state.join_records(sync_state.gone([4.0, "z"]), a)))

    def test_cards_made_on_three_computers_are_one(self):
        same = {}
        for a, b in (("c", "b"), ("a", "c"), ("d", "b")):
            sync_state.tie(same, a, b)
        self.assertEqual({sync_state.root(same, u) for u in "abcd"}, {"a"})
        self.assertEqual(sync_state.join_same({"b": "a"}, {"c": "b"}), {"b": "a", "c": "a"})

    def test_which_cards_are_the_same(self):
        def card(deck, front, back):
            return make({f: (v, [1.0, ""]) for f, v in (("deck", deck), ("front", front), ("back", back), ("kind", "word"))})
        a = {"a1": card("D", "x", "1"), "a2": card("D", "x", "2"), "a3": card("D", "y", "3"), "a4": card("E", "z", "4"),
             "a5": card("D", "w", "5"), "both": card("D", "q", "6")}
        b = {"b1": card("D", "x", "2"), "b2": card("D", "y", "33"), "b3": card("F", "z", "4"), "b4": card("F", "w", "55"),
             "both": card("D", "q", "6"), "b5": card("D", "q", "6")}
        self.assertEqual(sorted(sync_state.made_twice(a, b)), [("a2", "b1"), ("a3", "b2"), ("a4", "b3")])

    def test_answers_keep_their_names(self):
        for ts in (START, 1.1e9 + 0.123456, 0.1 + 0.2):
            key = sync_state.answer_key(ts, 10, 1)
            self.assertEqual(sync_state.answer_of(json.loads(json.dumps(key))), (ts, 10, 1))


class UpgradeTest(unittest.TestCase):
    def test_nothing_is_kept_till_its_turned_on(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            store = Store(os.path.join(folder, "cards.db"))
            self.assertEqual([store.setting(k) for k in ("sync_on", "sync_folder")], ["0", ""])
            self.assertEqual(store.q("SELECT count(*) FROM sync_state").fetchone()[0], 0)
            store.db.close()


if __name__ == "__main__":
    unittest.main()
