"""Card storage in a single SQLite file.

Decks nest with '::' in their names ("Greek Top 1000::1–100"). Anything that
takes a `deck` argument means that deck and every deck below it.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import random
import re
import secrets
import sqlite3
import time
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, fields, replace
from datetime import date
from typing import NamedTuple

from scriptorium.core import catch_up, fitting, scheduler
from scriptorium.core.scheduler import STRUGGLING_GAP, STRUGGLING_LAPSES, CardState, day_start_after
from scriptorium.lang.languages import LANGUAGES, bare, lang_of_card

SCHEMA = """
CREATE TABLE IF NOT EXISTS cards (
    id          INTEGER PRIMARY KEY,
    deck        TEXT NOT NULL DEFAULT 'Default',
    front       TEXT NOT NULL,
    back        TEXT NOT NULL,
    created     REAL NOT NULL,
    state       TEXT NOT NULL DEFAULT 'new',
    interval    REAL NOT NULL DEFAULT 0,
    ease        REAL NOT NULL DEFAULT 2.5,   -- the old scheduler's; unused since FSRS
    reps        INTEGER NOT NULL DEFAULT 0,
    lapses      INTEGER NOT NULL DEFAULT 0,
    due         REAL NOT NULL DEFAULT 0,
    last_review REAL,
    stability   REAL NOT NULL DEFAULT 0,
    difficulty  REAL NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS cards_due ON cards(due);
CREATE INDEX IF NOT EXISTS cards_deck ON cards(deck);
CREATE TABLE IF NOT EXISTS reviews (
    id        INTEGER PRIMARY KEY,
    card_id   INTEGER NOT NULL,
    ts        REAL NOT NULL,
    rating    INTEGER NOT NULL,
    interval  REAL NOT NULL,
    ease      REAL NOT NULL,      -- the old scheduler's; 0 since FSRS
    prev_state TEXT,              -- the card's state before this answer
    stability REAL,               -- after this answer
    difficulty REAL
);
CREATE INDEX IF NOT EXISTS reviews_ts ON reviews(ts);
CREATE INDEX IF NOT EXISTS reviews_card ON reviews(card_id);
-- the answers you gave to cards you've deleted, counted by the day, so that what you did stays in the statistics. asked:
-- those to cards in review; remembered: as many of these as you knew; ratings: how many of each, 1 to 10, as JSON
CREATE TABLE IF NOT EXISTS past_days (
    uid TEXT PRIMARY KEY, day TEXT NOT NULL, answers INTEGER NOT NULL, asked INTEGER NOT NULL,
    remembered INTEGER NOT NULL, ratings TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS paused_decks (name TEXT PRIMARY KEY);
-- practice (cards studied but not due, from Review seen cards or practice pop-ups):
-- when each card was last practised and whether you missed it then. Never a review:
-- it doesn't change when the card is due, or count in the statistics.
CREATE TABLE IF NOT EXISTS practice (
    card_id INTEGER PRIMARY KEY, ts REAL NOT NULL, missed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS form_rules (
    lemma_key TEXT NOT NULL, form TEXT NOT NULL, split INTEGER NOT NULL,
    PRIMARY KEY (lemma_key, form));
-- headwords you chose in the reader. Everywhere: urn '' (the form wherever the
-- lemmatizer gave it this headword); just one word: urn, passage and offset.
CREATE TABLE IF NOT EXISTS lemma_fixes (
    form_key TEXT NOT NULL, orig_key TEXT NOT NULL, urn TEXT NOT NULL DEFAULT '',
    seq INTEGER NOT NULL DEFAULT -1, start INTEGER NOT NULL DEFAULT -1,
    lemma TEXT NOT NULL, pos TEXT NOT NULL, created REAL,
    PRIMARY KEY (form_key, orig_key, urn, seq, start));
-- parses you chose in the reader, in the same way: for a form of a headword (as it counts once your headword fixes are
-- made) everywhere it has the parse in was ("NOUN Case=Dat|Number=Sing"), or, with was '', just for one word.
CREATE TABLE IF NOT EXISTS parse_fixes (
    form_key TEXT NOT NULL, lemma_key TEXT NOT NULL, was TEXT NOT NULL DEFAULT '', urn TEXT NOT NULL DEFAULT '',
    seq INTEGER NOT NULL DEFAULT -1, start INTEGER NOT NULL DEFAULT -1,
    pos TEXT NOT NULL, feats TEXT NOT NULL, created REAL,
    PRIMARY KEY (form_key, lemma_key, was, urn, seq, start));
-- searches of your texts that you saved (texts/search.py: Query.text())
CREATE TABLE IF NOT EXISTS searches (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, query TEXT NOT NULL, created REAL NOT NULL);
-- sentences of your own, saved on the Production page
CREATE TABLE IF NOT EXISTS compositions (
    id INTEGER PRIMARY KEY, lang TEXT NOT NULL, text TEXT NOT NULL,
    created REAL NOT NULL, changed REAL NOT NULL);
-- quotes saved in the reader (texts/quotes.py): the words, the names of the text they're from, and
-- where they were in it (passage and letter). They stay when the text is removed from the library.
CREATE TABLE IF NOT EXISTS quotes (
    id INTEGER PRIMARY KEY, urn TEXT NOT NULL,
    author TEXT, title TEXT, author_grc TEXT, title_grc TEXT,
    cite TEXT NOT NULL, verse INTEGER NOT NULL, text TEXT NOT NULL,
    words TEXT NOT NULL,        -- [[start, end, headword], …] in text
    seq INTEGER NOT NULL, start INTEGER NOT NULL, end_seq INTEGER NOT NULL, stop INTEGER NOT NULL,
    opening TEXT NOT NULL,      -- how it starts, to find it again in a text that has changed
    created REAL NOT NULL);
-- your own translations of sentences from the texts (Practice, Sentences): the sentence as a quote is kept, and yours
CREATE TABLE IF NOT EXISTS my_translations (
    id INTEGER PRIMARY KEY, urn TEXT NOT NULL,
    author TEXT, title TEXT, author_grc TEXT, title_grc TEXT,
    cite TEXT NOT NULL, verse INTEGER NOT NULL, text TEXT NOT NULL, words TEXT NOT NULL,
    seq INTEGER NOT NULL, start INTEGER NOT NULL, end_seq INTEGER NOT NULL, stop INTEGER NOT NULL,
    opening TEXT NOT NULL, created REAL NOT NULL, mine TEXT NOT NULL, changed REAL NOT NULL);
-- your highlights and notes in the texts (texts/notes.py): the words as a quote is kept, their colour, what you wrote,
-- and what's around them, to find them again when the text is read again. copy: which copy of the text they're placed
-- in (when it was imported); lost: that copy doesn't have them
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY, uid TEXT NOT NULL UNIQUE, urn TEXT NOT NULL,
    author TEXT, title TEXT, author_grc TEXT, title_grc TEXT,
    cite TEXT NOT NULL, verse INTEGER NOT NULL, text TEXT NOT NULL, words TEXT NOT NULL,
    seq INTEGER NOT NULL, start INTEGER NOT NULL, end_seq INTEGER NOT NULL, stop INTEGER NOT NULL,
    opening TEXT NOT NULL, created REAL NOT NULL,
    color TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', changed REAL NOT NULL,
    raw TEXT NOT NULL, before TEXT NOT NULL, after TEXT NOT NULL,
    copy REAL NOT NULL DEFAULT 0, lost INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS notes_urn ON notes(urn);
-- what you've finished reading (texts/finished.py), by the first and the last passage of each part; 0 and -1: all of it.
-- copy and lost: as for notes
CREATE TABLE IF NOT EXISTS finished (
    id INTEGER PRIMARY KEY, urn TEXT NOT NULL, seq INTEGER NOT NULL, end_seq INTEGER NOT NULL,
    cite TEXT NOT NULL DEFAULT '', end_cite TEXT NOT NULL DEFAULT '',      -- their numbers
    copy REAL NOT NULL DEFAULT 0, at REAL NOT NULL, lost INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS finished_urn ON finished(urn);
-- the reading log (core/reading.py): each time you were on a page, how long, and its words once you'd read it
CREATE TABLE IF NOT EXISTS reading (
    id INTEGER PRIMARY KEY, uid TEXT NOT NULL UNIQUE, at REAL NOT NULL, urn TEXT NOT NULL,
    title TEXT NOT NULL,        -- the text's name, for when it isn't in the library any more
    place TEXT NOT NULL,        -- what was on the page: "1.1–8"
    seconds REAL NOT NULL, words INTEGER NOT NULL, pages INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS reading_at ON reading(at);
-- forms you didn't know in the drills (core/form_drill.py), till you know them the first time they're asked. what: the
-- form, what it is, or the table's name, as the drill has it
CREATE TABLE IF NOT EXISTS form_misses (
    lang TEXT NOT NULL, drill TEXT NOT NULL, lemma TEXT NOT NULL, pos TEXT NOT NULL, what TEXT NOT NULL,
    times INTEGER NOT NULL DEFAULT 1, at REAL NOT NULL, PRIMARY KEY (lang, drill, lemma, pos, what));
-- the quotes' categories and order, like those of the texts in library.db (texts/schema.py); a quote is
-- called "quote:<id>" in both tables
CREATE TABLE IF NOT EXISTS quote_categories (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE, parent INTEGER NOT NULL DEFAULT 0,
    collapsed INTEGER NOT NULL DEFAULT 0, UNIQUE (parent, name));
CREATE TABLE IF NOT EXISTS category_quotes (quote TEXT PRIMARY KEY, category INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS quote_arrangement (item TEXT PRIMARY KEY, pos INTEGER NOT NULL);
-- parts of manuscript pages cut out in the manuscript window (texts/cutouts.py): the picture itself, what it's
-- of (the text, the manuscript, the page and where on it), the library's credit, and what you say it reads
CREATE TABLE IF NOT EXISTS cutouts (
    id INTEGER PRIMARY KEY, urn TEXT NOT NULL,
    author TEXT, title TEXT, author_grc TEXT, title_grc TEXT,
    ms TEXT NOT NULL,           -- the manuscript's name, as the list has it: "Venetus A (A)"
    shelfmark TEXT NOT NULL DEFAULT '',
    manifest TEXT NOT NULL,     -- the library's list of its pages
    canvas TEXT NOT NULL,       -- the page, by the list's id for it
    page TEXT NOT NULL DEFAULT '',      -- and its name: "12r"
    x INTEGER NOT NULL, y INTEGER NOT NULL, w INTEGER NOT NULL, h INTEGER NOT NULL,  -- in the page's pixels
    place TEXT NOT NULL DEFAULT '',     -- the section that page starts at, if it was known
    label TEXT NOT NULL DEFAULT '',     -- what it says, as you read it
    credit TEXT NOT NULL DEFAULT '', rights TEXT NOT NULL DEFAULT '', homepage TEXT NOT NULL DEFAULT '',
    picture BLOB NOT NULL,      -- JPEG, or PNG
    pw INTEGER NOT NULL, ph INTEGER NOT NULL,   -- its size in pixels
    created REAL NOT NULL);
-- their categories and order, like the quotes'; a cutout is called "cutout:<id>"
CREATE TABLE IF NOT EXISTS cutout_categories (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE, parent INTEGER NOT NULL DEFAULT 0,
    collapsed INTEGER NOT NULL DEFAULT 0, UNIQUE (parent, name));
CREATE TABLE IF NOT EXISTS category_cutouts (cutout TEXT PRIMARY KEY, category INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS cutout_arrangement (item TEXT PRIMARY KEY, pos INTEGER NOT NULL);
-- a cutout shown on a side of a card ('front' or 'back'), one at most on each
CREATE TABLE IF NOT EXISTS card_pictures (
    card_id INTEGER NOT NULL, side TEXT NOT NULL, cutout INTEGER NOT NULL, PRIMARY KEY (card_id, side));
CREATE INDEX IF NOT EXISTS card_pictures_cutout ON card_pictures(cutout);
-- an image of your own on a side of a card, one at most on each, besides any cutout (ui/pictures.py makes it)
CREATE TABLE IF NOT EXISTS card_images (
    card_id INTEGER NOT NULL, side TEXT NOT NULL, image BLOB NOT NULL, PRIMARY KEY (card_id, side));
-- texts of your own, as you pasted them (texts/own.py). The library has them as it has the others, but these can't be
-- downloaded again
CREATE TABLE IF NOT EXISTS own_texts (
    urn TEXT PRIMARY KEY, author TEXT NOT NULL, title TEXT NOT NULL, text TEXT NOT NULL, verse INTEGER NOT NULL,
    created REAL NOT NULL, changed REAL NOT NULL);
-- other editions of a text, as you pasted them to compare it with (texts/other_editions.py)
CREATE TABLE IF NOT EXISTS pasted_editions (
    id INTEGER PRIMARY KEY, urn TEXT NOT NULL, name TEXT NOT NULL, text TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS page_readings (
    urn TEXT NOT NULL, manifest TEXT NOT NULL, canvas TEXT NOT NULL, text TEXT NOT NULL, changed REAL NOT NULL,
    PRIMARY KEY (urn, manifest, canvas));
-- two computers in step (core/sync.py), when that's on: everything of yours as it was the last time, in pieces, to tell
-- what you've changed since; and, where you'd changed the same thing on both, the one that wasn't kept
CREATE TABLE IF NOT EXISTS sync_state (bucket TEXT PRIMARY KEY, sum TEXT NOT NULL, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS sync_kept (
    id TEXT PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL, field TEXT NOT NULL, text TEXT NOT NULL,
    computer TEXT NOT NULL, at REAL NOT NULL);
"""

DEFAULT_SETTINGS = {
    "mnemotype_seconds": "30",      # the typing test's length: 15, 30, 60, custom or challenge
    "setup_offered": "",            # 1 = the welcome window (first-run setup) has been shown
    "setup_pending": "",            # setup steps not finished when the app quit ("dicts:grc,texts:grc")
    "mnemotype_best": "{}",         # longest challenge run in each language: {lang: seconds}
    "mnemotype_custom": "120",      # seconds, when custom
    "mnemotype_lang": "",           # grc or la ('' = the first language you study)
    "mnemotype_keyboard": "",       # the keyboard cheatsheet's layout (lang/greek_keyboards.py; '' = this system's)
    "mnemotype_places": "{}",       # where you stopped in each text: {urn: [seq, word]}
    "practice_tab": "",             # what the Practice page shows (ui/practice_page.TABS; '' = its first tab)
    "first_weeks": "",              # its First weeks tab: 1 = shown, 0 = hidden, '' = shown to new learners
    "first_weeks_lang": "",         # its language ('' = the first you're new to),
    "first_weeks_ticked": "",       # the steps there you've ticked yourself: JSON, {"grc": ["letters"]}
    "sentences_read": "",           # sentences read, counted for it: JSON, {"grc": 4}, up to first_weeks.WANTED
    "letters_lang": "",             # the Letters tab's language ('' = the first you study)
    "forms_lang": "",               # the Forms tab's, its drill (form_drill.DRILLS; '' = the first),
    "forms_drill": "",
    "forms_topics": "",             # and what's asked for there: form_drill.TOPICS, with commas ('' = everything)
    "forms_deck": "Forms",          # the deck cards made of forms go in (ui/form_card.py), the last one chosen
    "forms_reverse": "0",           # 1 = such a card comes with one that asks for the form
    "scan_lang": "",                # the Scansion tab's language, the way to practise (scansion_drill.WAYS; '' = the first),
    "scan_way": "",
    "scan_kinds": "",               # and the metres asked for: scansion_drill.KINDS, with commas ('' = every one)
    "production_lang": "",          # the Production tab's language ('' = the first you study)
    "production_mode": "own",       # own = sentences of your own, exercises = those the app has
    "exercise_kinds": "",           # which exercises: exercises.KINDS, with commas ('' = all), and a level (0 = all)
    "exercise_level": "0",
    "exercises_done": "",           # those you've done: JSON, {"grc": ["c1", "t4"]}
    "sentences_lang": "",           # the Sentences tab's
    "sentences_new": "1",           # how many words of a sentence there are new to you
    "sentences_kind": "",           # verse, prose, or '' for both
    "sentences_from": "",           # where they're from: a text's name, cat:<id> for a category, '' = anywhere
    "languages": "grc,la",          # the languages you study (Settings), by their codes (lang/languages.py)
    "library_lang": "all",          # the Library page's All / Greek / Latin choice
    "stats_tab": "cards",           # and the Statistics page: cards, reading or week
    "stats_span": "month",          # how far back its chart of reviews goes: month or year
    "library_tab": "texts",         # what the Library page shows: texts, recommended, quotes, notes, cutouts or search
    "notes_last": "",               # the note that was open last on the Notes page, by its path (notebook/files.py),
    "notes_tutorial": "",           # 1 once the page has been opened, so the tutorial isn't put there again,
    "notes_open": "[]",             # the folders there that are open: JSON, their paths, and
    "notes_tab": "notes",           # the page's tab: notes or graph
    "graph_last": "",               # the graph that was open last, by its path,
    "graph_views": "{}",            # which part of each was seen: JSON, {its path: [across, down, zoom]}, and
    "graph_list": "1",              # 1 = the folders show beside it,
    "graph_map": "1",               # and the little map in its corner
    "graph_pen": "",                # the pen's colour and width, and the eraser: JSON (ui/graph/pen.py)
    "graph_sides": "0",             # 1 = lines keep the sides they're put on, not the nearest ones
    "graph_kinds": "",              # your kinds of line on graphs: JSON (ui/graph/kinds.py; "" = the usual ones)
    "notes_greek": "0",             # 1 = what's typed in a note is turned into Greek letters as you type
    "search_query": "",             # the last search of its Search tab (texts/search.py: Query.text())
    "recommend_lang": "",           # its Recommended tab's language ('' = the first you study),
    "recommend_have": "0",          # 1 = recommend only texts that are in the library, and
    "recommend_hidden": "",         # those not to recommend any more, by their urns
    "note_color": "yellow",         # the colour a note is given (texts/notes.COLORS): the last one used
    "sheet_words": "new",           # a reading sheet: which words it lists (ui/reading_sheet.WHICH), 1 = names too,
    "sheet_names": "1",
    "sheet_space": "wide",          # the room between its lines (texts/reading_sheet.SPACES), and
    "sheet_at_end": "0",            # 1 = one list after the text, 0 = one below each part of it
    "reading_log": "1",             # 1 = keep a log of what you read, and for how long (core/reading.py)
    "quotes_loose_folded": "",      # 1 = Not in a category is folded on the Saved Quotes tab
    "cutouts_loose_folded": "",     # and on the Cutouts tab
    "cutout_deck": "Manuscripts",   # the deck cards made from cutouts go in, the last one chosen
    "cutout_reverse": "0",          # 1 = a card made from a cutout comes with one the other way round
    "popup_minutes": "15",      # how often a batch may pop up
    "batch_size": "3",          # cards per pop-up
    "popup_screen": "main",     # the screen pop-ups come up on: main, or used (the one with the window you're in)
    "skip_fullscreen": "0",     # 1 = hold cards back while a fullscreen app is in front
    "type_answers": "0",        # 1 = a box to type the answers in, in a review you start yourself
    "type_accents": "0",        # 1 = accents and breathings count in it
    "practice_popups": "0",     # 1 = when nothing is due, pop-ups bring studied cards as practice
    "theme": "dark",            # dark, light, or system: whichever the system uses (core/look.py)
    "text_size": "100",         # how big everything is, in %: one of look.SIZES
    "level_colors": "",         # your reader colours: JSON list, one per level ("" = the usual one)
    "case_colors": "",          # and by case: JSON, {"Gen": "#F08A4B"}, with only the ones you changed
    "pos_colors": "",           # and by part of speech: the same, {"VERB": "#E8627A"}
    "level_colors_light": "",   # the same three for the light theme (look.setting)
    "case_colors_light": "",
    "pos_colors_light": "",
    "new_per_day": "10",        # new cards introduced per day (it used to be 20: see Store._keep_pace)
    "new_by_language": "0",     # 1 = each language you study has a limit of its own instead
    "new_limits": "",           # those limits: JSON, {"grc": 5, "la": 5} ("" = new_per_day shared out)
    "new_order": "added",       # added | random
    "catch_up": "",             # catching up after a break: so many cards a day (catch_up.CatchUp.to_text; "" = not)
    "catch_up_waved": "0",      # when you last said Not now to it, or stopped (unix time)
    "seeded": "0",              # welcome deck added on first run
    "shipped_decks": "",        # JSON list of the decks in decks/ already added (shipped_decks.py)
    "reader_font": "17",        # reader text size (points)
    "reader_colors": "1",       # colour words: 1 = by how well you know them, 2 = by case, 3 = by part of speech,
                                # 0 = not
    "reader_scansion": "1",     # mark long and short syllables over verse
    "pack_papers": "[]",        # the notes and graphs that class packs have brought in already (notebook/packing.py)
    "links_tags": "0",          # whether the Notes page's Link map shows tags,
    "links_alone": "1",         # and the notes without any links
    "graph_tools": "side",      # where the graph's buttons are, and how something's added (ui/graph/choices.py)
    "graph_nodes": "menus",
    "graph_add": "search",
    "graph_side": "nodes",      # what's beside the graph, with graph_nodes "panel": that, or "files"
    "graph_bar": "1",           # whether there's a small bar over what's selected
    "graph_tints": "1",         # and whether a node's title has the colour of its category
    "graph_recent": "",         # the kinds of node put on a graph last, as JSON
    "script_last": "",          # the script that was open last on the Scripting tab, by its name,
    "script_try": "Il. 1.1-7",  # and what's connected to the node that shows what it does
    "keys": "",                 # the shortcuts you've given other keys (core/keys.py), as JSON
    "notes_line": "1",          # whether the side panel says which of your notes have a word
    "both_part": "match",       # the part of Practice → Greek and Latin that's shown
    "across_line": "1",         # the reader's side panel says the Latin for a Greek word, and the other way round
    "reader_alone": "0",        # 1 = show only the line or section gone to, not the rest of its page
    "find_forms": "0",          # 1 = Ctrl+F in the reader finds every form of a word
    "manuscript_window": "",    # where the manuscript window was last (Tk geometry), if anywhere
    "translation_window": "",   # and the translation window
    "translation_font": "13",   # its text size (points)
    "compare_picked": "{}",         # the edition you last compared each text with: JSON, {urn: Listed.key}
    "compare_marks": "0",           # 1 = accents and small spellings are marked there too
    "compare_font": "13",
    "compare_window": "",           # where its window was
    "translation_picked": "",   # the translation you chose of a text that has several: JSON, {urn: its file}
    "reading_deck": "",         # last deck words were added to from the reader
    "words_engine": "",         # lemmatizer the cached card words were worked out with
    "words_version": "",            # vocab.WORDS_VERSION the cards' words were worked out with
    "start_with_windows": "",   # 1 = start when you sign in (the Run entry is put back if it's missing)
    "check_updates": "1",       # 1 = ask GitHub once a day whether there's a newer version (jobs/updates.py)
    "update_checked": "0",      # when GitHub last answered (unix time)
    "update_skipped": "",       # a version you chose not to hear about ("1.3.3")
    "update_found": "",         # the newer version on offer, kept till the next check (updates.Release.to_text)
    "update_told": "",          # the version the tray icon last told you of: each only once
    "auto_backup": "1",         # 1 = copy the cards once a day, if they've changed (backups.py)
    "retention": "90",          # % chance of recall a card's next gap is aimed at
    "scheduler": "",            # scheduler.VERSION the cards were last worked out with
    "own_schedule": "",         # the schedule fitted to your answers (fitting.to_text; "" = the standard one)
    "my_reading_sets": "{}",    # those you've made, or got in a class pack (texts/reading_sets.py: MySets)
    "pack_last": "",            # what you put in a class pack the last time: JSON (ui/pack_windows.py)
    "sync_on": "0",             # 1 = keep in step with another computer (core/sync.py), by this folder
    "sync_folder": "",
    "sync_mine": "0",           # 1 = the first time, what cards say here counts, and not what they say there
    "sync_me": "",              # which computer this is: JSON, its id, its name and where these files are on it
    "sync_serial": "0",         # how many times it's written down what it has
    "sync_seen": "{}",          # when each of the others last had, of what's been brought in: JSON, {id: unix time}
    "sync_texts": "{}",         # the texts there were in the library then (sync_tables.Files.texts)
    "sync_library": "",         # and which library.db that was
    "sync_last": "0",           # when it was last done
}

STATE_FIELDS = [f.name for f in fields(CardState)]
# cards that can come up for review: not turned off, and their deck not turned off
ACTIVE = "(cards.off = 0 AND cards.deck NOT IN (SELECT name FROM paused_decks))"
SORTS = {
    "front": "front COLLATE NOCASE", "back": "back COLLATE NOCASE",
    "deck": "deck COLLATE NOCASE, created, id",
    "next": "CASE state WHEN 'new' THEN 1 ELSE 0 END, due, created, id",
    "gap": "interval", "difficulty": "difficulty", "reps": "reps", "lapses": "lapses",
    "added": "created, id",
}
FILTERS = {
    "all": "1=1",
    "due": f"(state != 'new' AND due <= ? AND {ACTIVE})",
    "new": "state = 'new'",
    "learning": "state IN ('learning', 'relearning')",
    "review": "state = 'review'",
    "struggling": f"(lapses >= {STRUGGLING_LAPSES} AND NOT (state = 'review' AND interval >= {STRUGGLING_GAP}))",
    "off": f"NOT {ACTIVE}",
}


def struggling(card: Card) -> bool:
    """Whether a card won't stick: the same as the "struggling" filter, for one card."""
    return scheduler.struggling(card.sched.state, card.sched.interval, card.sched.lapses)


# a card you've answered today that comes back the same day (the ? is when today began)
AGAIN_TODAY = "(state IN ('learning', 'relearning') AND COALESCE(last_review, 0) >= ?)"
SIDES = ("front", "back")        # a card's sides, as card_pictures and card_images call them
# what a card asks for. "word": an ordinary card, for a word or a phrase; "form": a form of a word, or what a form is;
# "gap": the word missing from a sentence. Only a card of the first kind makes a word one you know (vocab.py).
KINDS = ("word", "form", "gap")


@dataclass
class Card:
    """One flashcard with its schedule."""
    id: int
    deck: str
    front: str
    back: str
    created: float
    sched: CardState
    off: bool = False             # turned off: never comes up for review
    practice: bool = False        # shown as practice (not due): answering it changes nothing
    kind: str = "word"            # one of KINDS
    uid: str = ""                 # the card's id for good, the same in every copy of cards.db (`id` is this file's)
    gap: bool = False             # shown as a sentence from your texts with its word missing (texts/gaps.py)
    hint: str = ""                # your own, for a card that won't stick (ui/stuck_card.py)


class StudyDay(NamedTuple):
    """What was done on a day: how many answers, how many of those to cards in review, and how many of these were
    remembered."""
    day: date
    start: float                # when it began (4 in the morning)
    answers: int
    asked: int
    remembered: int


@dataclass(frozen=True)
class Answered:
    """An answer as it was saved, with what undo_answer() needs to take it back."""
    card_id: int
    rating: int
    before: CardState               # the card's schedule before it
    after: CardState                # and after: practice leaves it as it was
    review: int | None = None       # its line in the card's history; practice has none
    practised: tuple | None = None      # the card's row in the practice log before it, if it was practice
    logged: tuple | None = None         # and the row it left there

    @property
    def practice(self) -> bool:
        """Whether it was practice."""
        return self.logged is not None


def _row_to_card(row: sqlite3.Row) -> Card:
    return Card(row["id"], row["deck"], row["front"], row["back"], row["created"],
                CardState(**{k: row[k] for k in STATE_FIELDS}), bool(row["off"]), kind=row["kind"], uid=row["uid"],
                gap=bool(row["gap"]), hint=row["hint"])


def _old_card_uid(card_id: int, created: float) -> str:
    """The id for good of a card that hasn't one yet, being older than they are or added by an older version. It's
    worked out from what never changes about a card, so two copies of the same file come to the same one."""
    return hashlib.sha256(f"{card_id} {created!r}".encode()).hexdigest()[:20]


def _in_deck(deck: str | None, col: str = "cards.deck") -> tuple[str, list]:
    """SQL condition (and args) for 'in this deck or a deck below it'."""
    if not deck:
        return "1=1", []
    return (f"({col} = ? OR substr({col}, 1, ?) = ?)",
            [deck, len(deck) + 2, deck + "::"])


class Store:
    """cards.db: the cards, their reviews, the settings, and what you've changed about words. Every change is
    saved straight away, and adds one to `version`, so that what's been worked out from the cards knows
    it's out of date."""

    def __init__(self, path: str):
        self.path = path
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        older = self.db.execute("SELECT 1 FROM sqlite_master WHERE name = 'settings'").fetchone() is not None
        self.db.executescript(SCHEMA)
        self._keep_pace(older)
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(cards)")}
        if older and "uid" not in cols and self.setting("scheduler") == scheduler.VERSION:
            self._back_up_before("card-ids")    # (a file from before FSRS has its own backup: _move_to_fsrs)
        if "word" not in cols:       # dictionary word a card teaches (see vocab.py)
            self.db.execute("ALTER TABLE cards ADD COLUMN word TEXT")
        if "off" not in cols:        # 1 = turned off: kept, but never comes up for review
            self.db.execute("ALTER TABLE cards ADD COLUMN off INTEGER NOT NULL DEFAULT 0")
        if "lang" not in cols:       # the language it's about (lang_of_card), for a limit for each language
            self.db.execute("ALTER TABLE cards ADD COLUMN lang TEXT")
        self.db.create_function("lang_of_card", 2, lang_of_card, deterministic=True)
        self.db.execute("UPDATE cards SET lang = lang_of_card(front, back) WHERE lang IS NULL")
        if "kind" not in cols:       # what it asks for (KINDS)
            self.db.execute("ALTER TABLE cards ADD COLUMN kind TEXT NOT NULL DEFAULT 'word'")
        if "gap" not in cols:        # 1 = shown as a sentence with its word missing
            self.db.execute("ALTER TABLE cards ADD COLUMN gap INTEGER NOT NULL DEFAULT 0")
        if "hint" not in cols:       # your own hint for it
            self.db.execute("ALTER TABLE cards ADD COLUMN hint TEXT NOT NULL DEFAULT ''")
        if "uid" not in cols:        # its id for good
            self.db.execute("ALTER TABLE cards ADD COLUMN uid TEXT")
        self.db.create_function("old_card_uid", 2, _old_card_uid, deterministic=True)
        self.db.execute("UPDATE cards SET uid = old_card_uid(id, created) WHERE uid IS NULL")
        self.db.execute("CREATE UNIQUE INDEX IF NOT EXISTS cards_uid ON cards(uid)")
        if "marked" not in {r[1] for r in self.db.execute("PRAGMA table_info(reviews)")}:
            # 1 = marked as forgotten (forget()), not answered: the statistics leave it out
            self.db.execute("ALTER TABLE reviews ADD COLUMN marked INTEGER NOT NULL DEFAULT 0")
        self.version = 0              # bumped on every change, so caches know to refresh
        self._searched: dict[int, tuple] = {}       # a card's id -> its sides, and how they're searched (_letters)
        self._memory = ("", scheduler.STANDARD)     # the own_schedule setting, and the memory it stands for
        self._forget_empty_decks()
        self._commit()
        if self.setting("scheduler") != scheduler.VERSION:
            self._move_to_fsrs()

    def _keep_pace(self, older: bool) -> None:
        """Write down how many new cards a day there are, if that isn't saved yet. It used to be 20, and saved only
        once you'd changed it: a file from then (`older`) goes on with 20, and a new one starts with 10."""
        self.q("INSERT OR IGNORE INTO settings VALUES ('new_per_day', ?)",
               ("20" if older else DEFAULT_SETTINGS["new_per_day"],))

    def _back_up_before(self, what: str) -> None:
        """Copy the file into backups/ before it's changed for good, once for each `what`: cards.db.before-<what>.bak.
        One with no cards in it isn't worth it."""
        if not os.path.exists(self.path) or self.q("SELECT 1 FROM cards LIMIT 1").fetchone() is None:
            return
        folder = os.path.join(os.path.dirname(os.path.abspath(self.path)), "backups")
        os.makedirs(folder, exist_ok=True)
        bak = os.path.join(folder, f"{os.path.basename(self.path)}.before-{what}.bak")
        if not os.path.exists(bak):
            self.db.commit()
            dst = sqlite3.connect(bak)
            self.db.backup(dst)
            dst.close()

    def _move_to_fsrs(self) -> None:
        """Move cards from the old ease-based scheduler to FSRS, or to a newer
        scheduler.VERSION: back the file up (data/backups/cards.db.before-fsrs.bak
        the first time), add the new columns, then work out every card's memory
        again by replaying its answers in order."""
        if self.q("SELECT 1 FROM reviews LIMIT 1").fetchone() is not None:
            self._back_up_before("fsrs" if not self.setting("scheduler") else scheduler.VERSION.replace("/", "-"))
        for table, col, decl in (("cards", "stability", "REAL NOT NULL DEFAULT 0"),
                                 ("cards", "difficulty", "REAL NOT NULL DEFAULT 0"),
                                 ("reviews", "prev_state", "TEXT"),
                                 ("reviews", "stability", "REAL"),
                                 ("reviews", "difficulty", "REAL")):
            if col not in {r[1] for r in self.db.execute(f"PRAGMA table_info({table})")}:
                self.db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
        self.replay_all()
        self.q("INSERT OR REPLACE INTO settings VALUES ('scheduler', ?)", (scheduler.VERSION,))
        self._commit()

    def replay_all(self) -> None:
        """Work out every card's state again from its answers. Only the answers
        since a card was last reset count; earlier ones are replayed on their own,
        just to fill in the history columns."""
        retention, retry, memory = self.retention(), self.setting_int("popup_minutes"), self.memory()
        for card, before_reset, since in answers_by_card(self.db):
            cid = card["id"]
            if card["state"] != "new" and not before_reset and not since:       # answered, but no history: guess
                self.q("UPDATE cards SET stability=?, difficulty=? WHERE id=?",
                       (max(card["interval"], 1.0), 5.0, cid))
                continue
            for seg, live in ((before_reset, False), (since, True)):
                if not seg:
                    continue
                final, trail = scheduler.replay_memory([(r["ts"], r["rating"]) for r in seg], retention, retry, cid, memory)
                self.db.executemany(
                    "UPDATE reviews SET prev_state=?, stability=?, difficulty=? WHERE id=?",
                    [(*after, r["id"]) for r, after in zip(seg, trail)])
                if live:
                    sets = ", ".join(f"{k}=?" for k in STATE_FIELDS)
                    self.q(f"UPDATE cards SET {sets} WHERE id=?",
                           [getattr(final, k) for k in STATE_FIELDS] + [cid])

    def save(self) -> None:
        """Save what was changed with q()."""
        self._commit()

    def _commit(self) -> None:
        self.version += 1
        self.db.commit()

    def q(self, sql: str, args=()):
        """Run one SQL statement. It doesn't save: a change needs _commit() after it."""
        return self.db.execute(sql, args)

    # settings -----------------------------------------------------------
    def setting(self, key: str) -> str:
        """A setting as text, or its default if it was never set."""
        row = self.q("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row[0] if row else DEFAULT_SETTINGS[key]

    def languages(self) -> list[str]:
        """The languages you study, in order: ['grc', 'la'], ['grc'] or ['la']."""
        return [x for x in LANGUAGES if x in self.setting("languages").split(",")] or list(LANGUAGES)

    def retention(self) -> float:
        """The chance of recall the scheduler aims each gap at (Settings)."""
        return min(scheduler.MAX_RETENTION, max(scheduler.MIN_RETENTION, self.setting_int("retention") / 100))

    # the schedule: standard, or fitted to you ----------------------------
    def memory(self) -> scheduler.Memory:
        """The memory model the gaps come from: the standard one, or the one fitted to your answers."""
        text = self.setting("own_schedule")
        if text != self._memory[0]:
            self._memory = (text, fitting.from_text(text)[0])
        return self._memory[1]

    def after_answer(self, card: Card, rating: int, now: float) -> CardState:
        """A card's schedule after this answer, going by your settings. It doesn't save it: save_review() does."""
        return scheduler.schedule(card.sched, rating, now, None, self.retention(), self.setting_int("popup_minutes"),
                                  card.id, self.memory())

    def previews(self, card: Card, now: float) -> dict[int, str]:
        """When the card would come back after each rating: {7: "3 days"}."""
        return scheduler.preview(card.sched, now, self.retention(), self.setting_int("popup_minutes"), card.id,
                                 self.memory())

    def recall_chance(self, card: Card, now: float) -> float | None:
        """Your chance of remembering a card right now, or None for a new one."""
        return scheduler.recall_chance(card.sched, now, self.memory())

    def use_schedule(self, own: str) -> None:
        """Go by this schedule from now on (fitting.to_text(), or "" for the standard one), and work out every card
        you've studied again with it, so they all move to their new dates."""
        try:
            self.q("INSERT OR REPLACE INTO settings VALUES ('own_schedule', ?)", (own,))
            self.replay_all()
        except BaseException:
            self.db.rollback()
            raise
        self._commit()

    def due_with(self, memory: scheduler.Memory, now: float) -> int:
        """How many studied cards would be due now with that memory (waiting() is how many are)."""
        retention, retry = self.retention(), self.setting_int("popup_minutes")
        active = {r[0] for r in self.q(f"SELECT id FROM cards WHERE state != 'new' AND {ACTIVE}")}
        return sum(scheduler.replay_memory([(r["ts"], r["rating"]) for r in since], retention, retry, card["id"], memory
                                           )[0].due <= now
                   for card, _, since in answers_by_card(self.db) if since and card["id"] in active)

    def setting_int(self, key: str) -> int:
        """A setting as a whole number, or its default if what's saved isn't one."""
        try:
            return int(self.setting(key))
        except ValueError:
            return int(DEFAULT_SETTINGS[key])

    # how many new cards a day --------------------------------------------
    def new_limits(self) -> dict[str, int]:
        """How many new cards a day for each language, {"grc": 5, "la": 5}, when each has a limit of its own
        (Settings → New cards). Empty when one limit holds for all of them, or you study only one language."""
        langs = self.languages()
        if self.setting("new_by_language") != "1" or len(langs) < 2:
            return {}
        try:
            saved = json.loads(self.setting("new_limits") or "{}")
        except ValueError:
            saved = {}
        saved = saved if isinstance(saved, dict) else {}
        share, over = divmod(self.setting_int("new_per_day"), len(langs))       # to begin with, shared out evenly
        return {l: n if isinstance(n := saved.get(l), int) and n >= 0 else share + (i < over)
                for i, l in enumerate(langs)}

    def set_new_limits(self, limits: dict[str, int]) -> None:
        """Save a limit for each language."""
        self.set_setting("new_limits", json.dumps(limits))

    def new_pace(self, lang: str | None = None) -> int:
        """How many new cards a day there can be: in one language, or in all."""
        limits = self.new_limits()
        if not limits:
            return self.setting_int("new_per_day")
        return sum(limits.values()) if lang is None else limits.get(lang, self.setting_int("new_per_day"))

    def new_waiting(self, lang: str | None = None) -> int:
        """How many new cards there are that could come up: in one language, or in all."""
        return self.q(f"SELECT COUNT(*) FROM cards WHERE state = 'new' AND {ACTIVE} AND (? IS NULL OR lang = ?)",
                      (lang, lang)).fetchone()[0]

    def _new_room(self, now: float) -> list[tuple[str, list, int]]:
        """How many more new cards there can be today: (which cards, as SQL with its args, how many), once for
        all of them or for each language."""
        limits, every = self.new_limits(), self.setting_int("new_per_day")
        plan = self.catching_up()
        if plan and not plan.new_too:
            return [("1=1", [], 0)]
        if not limits:
            return [("1=1", [], max(0, every - self.new_seen_today(now)))]
        rooms = [("cards.lang = ?", [l], max(0, n - self.new_seen_today(now, l))) for l, n in limits.items()]
        for l in LANGUAGES:                 # cards in a language you don't study still come up, as they always have
            if l not in limits:
                rooms.append(("cards.lang = ?", [l], max(0, every - self.new_seen_today(now, l))))
        return rooms

    def set_setting(self, key: str, value) -> None:
        """Save a setting. Whatever it is, it's kept as text."""
        self.q("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, str(value)))
        self._commit()

    # sentences of your own ------------------------------------------------
    def compositions(self) -> list[dict]:
        """Saved on the Production page, the latest first."""
        return [dict(r) for r in self.q("SELECT * FROM compositions ORDER BY changed DESC, id DESC")]

    def save_composition(self, lang: str, text: str, comp_id: int | None = None) -> int:
        """Keep a text: a new one, or one saved before, changed."""
        now = time.time()
        if comp_id is not None and self.q("UPDATE compositions SET lang=?, text=?, changed=? WHERE id=?",
                                          (lang, text, now, comp_id)).rowcount:
            self._commit()
            return comp_id
        cur = self.q("INSERT INTO compositions (lang, text, created, changed) VALUES (?, ?, ?, ?)",
                     (lang, text, now, now))
        self._commit()
        return cur.lastrowid

    def delete_composition(self, comp_id: int) -> None:
        """Delete one of the texts saved on the Production page."""
        self.q("DELETE FROM compositions WHERE id=?", (comp_id,))
        self._commit()

    # cards --------------------------------------------------------------
    def add(self, front: str, back: str, deck: str = "Default", now: float | None = None,
            commit: bool = True, word: str | None = None, kind: str = "word", uid: str = "") -> int:
        """Add a card, due at once, and return its id. With commit=False, saving is up to the caller, which is
        much faster for many cards. `word` is the word it teaches, if that's known already (see vocab.py), and
        `kind` what it asks for, one of KINDS. `uid`: its id for good, if it's to have a certain one."""
        if kind not in KINDS:
            raise ValueError(f"no kind of card called {kind!r}")
        now = time.time() if now is None else now
        cur = self.q("INSERT INTO cards (deck, front, back, created, due, word, lang, kind, uid) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (clean_deck(deck), front.strip(), back.strip(), now, now, word if kind == "word" else "",
                      lang_of_card(front, back), kind, uid or secrets.token_hex(10)))
        if commit:
            self._commit()
        return cur.lastrowid

    def update_text(self, card_id: int, front: str, back: str, deck: str) -> None:
        """Change a card's text and deck, and keep its schedule."""
        # a new front may teach a different word: let vocab.py work it out again
        self.q("UPDATE cards SET word = CASE WHEN front = ? THEN word ELSE NULL END, "
               "front=?, back=?, deck=?, lang=? WHERE id=?",
               (front.strip(), front.strip(), back.strip(), clean_deck(deck), lang_of_card(front, back), card_id))
        self._forget_empty_decks()
        self._commit()

    def wake(self, card_id: int, front: str, back: str, deck: str, commit: bool = True) -> None:
        """Have a card that was turned off come up: with these sides, in this deck, turned on. The word it teaches stays."""
        self.q("UPDATE cards SET front=?, back=?, deck=?, off=0, lang=? WHERE id=?",
               (front.strip(), back.strip(), clean_deck(deck), lang_of_card(front, back), card_id))
        if commit:
            self._forget_empty_decks()
            self._commit()

    def set_texts(self, texts: list[tuple[int, str, str]]) -> None:
        """Change the two sides of many cards at once: [(id, front, back)]. Their schedules stay, and the words they
        teach: this is for writing the same word differently."""
        self.db.executemany("UPDATE cards SET front=?, back=? WHERE id=?",
                            [(front.strip(), back.strip(), i) for i, front, back in texts])
        self._commit()

    def delete(self, card_ids: list[int]) -> None:
        """Delete cards, with their reviews, their images, and which cutouts they showed (the cutouts stay).
        There's no undo. How much you answered on each day is kept, for the statistics."""
        self._keep_days(card_ids)
        self.db.executemany("DELETE FROM cards WHERE id=?", [(i,) for i in card_ids])
        self.db.executemany("DELETE FROM reviews WHERE card_id=?", [(i,) for i in card_ids])
        self.db.executemany("DELETE FROM practice WHERE card_id=?", [(i,) for i in card_ids])
        self.db.executemany("DELETE FROM card_pictures WHERE card_id=?", [(i,) for i in card_ids])
        self.db.executemany("DELETE FROM card_images WHERE card_id=?", [(i,) for i in card_ids])
        self._forget_empty_decks()
        self._commit()

    def _keep_days(self, card_ids: list[int]) -> None:
        """Add up the answers to cards that are about to go, by the day."""
        days: dict[str, list] = {}
        for i in card_ids:
            for ts, rating, before in self.q("SELECT ts, rating, prev_state FROM reviews WHERE card_id = ? AND marked = 0", (i,)):
                its = days.setdefault(scheduler.study_day(ts).isoformat(), [0, 0, 0, [0] * 10])
                its[0] += 1
                its[1] += before == "review"
                its[2] += before == "review" and rating >= scheduler.PASS
                its[3][rating - 1] += 1
        self.db.executemany("INSERT INTO past_days VALUES (?, ?, ?, ?, ?, ?)", [
            (secrets.token_hex(10), day, *its[:3], json.dumps(its[3])) for day, its in days.items()])

    # pictures on cards (cutouts from manuscripts: texts/cutouts.py) --------------
    def card_pictures(self, card_id: int) -> dict[str, int]:
        """The cutouts a card shows: {"front": cutout id, "back": cutout id}, each only if it has one."""
        return {side: cut for side, cut in self.q("SELECT side, cutout FROM card_pictures WHERE card_id=?",
                                                    (card_id,))}

    def set_card_pictures(self, card_id: int, pictures: dict[str, int | None]) -> None:
        """Show a cutout on a side of a card, in place of any it showed; None takes the picture off that side.
        Sides not named stay as they are."""
        for side, cut in pictures.items():
            if side not in SIDES:
                raise ValueError(f"no side of a card called {side!r}")
            if cut is None:
                self.q("DELETE FROM card_pictures WHERE card_id=? AND side=?", (card_id, side))
            else:
                self.q("INSERT OR REPLACE INTO card_pictures VALUES (?, ?, ?)", (card_id, side, cut))
        self._commit()

    def all_card_pictures(self) -> dict[int, dict[str, int]]:
        """{card id: its pictures, as card_pictures gives them}, for every card that has one."""
        out: dict[int, dict[str, int]] = {}
        for card_id, side, cut in self.q("SELECT card_id, side, cutout FROM card_pictures"):
            out.setdefault(card_id, {})[side] = cut
        return out

    def cards_showing(self, cutout: int) -> list[int]:
        """The ids of the cards that show a cutout, on either side."""
        return sorted({r[0] for r in self.q("SELECT card_id FROM card_pictures WHERE cutout=?", (cutout,))})

    # images of your own on cards (a picture file, or one copied) ----------------
    def card_images(self, card_id: int) -> dict[str, bytes]:
        """A card's own images: {"front": the picture, "back": the picture}, each only if it has one."""
        return {side: bytes(image) for side, image in self.q("SELECT side, image FROM card_images WHERE card_id=?",
                                                             (card_id,))}

    def set_card_images(self, card_id: int, images: dict[str, bytes | None]) -> None:
        """Put an image (a PNG or JPEG, made by ui/pictures.py) on a side of a card, in place of any it had; None
        takes it off that side. Sides not named stay as they are."""
        for side, image in images.items():
            if side not in SIDES:
                raise ValueError(f"no side of a card called {side!r}")
            if image is None:
                self.q("DELETE FROM card_images WHERE card_id=? AND side=?", (card_id, side))
            else:
                self.q("INSERT OR REPLACE INTO card_images VALUES (?, ?, ?)", (card_id, side, image))
        self._commit()

    def all_card_image_sides(self) -> dict[int, set[str]]:
        """{card id: the sides with an image of their own}, for every card that has one; without the images."""
        out: dict[int, set[str]] = {}
        for card_id, side in self.q("SELECT card_id, side FROM card_images"):
            out.setdefault(card_id, set()).add(side)
        return out

    def move(self, card_ids: list[int], deck: str) -> None:
        """Put cards in another deck, which is made if there's no such deck."""
        self.db.executemany("UPDATE cards SET deck=? WHERE id=?",
                            [(clean_deck(deck), i) for i in card_ids])
        self._forget_empty_decks()
        self._commit()

    def reset(self, card_ids: list[int]) -> None:
        """Make cards new again (their past reviews stay in the statistics)."""
        now = time.time()
        self.db.executemany(
            "UPDATE cards SET state='new', interval=0, stability=0, difficulty=0, reps=0, lapses=0, "
            "due=?, last_review=NULL WHERE id=?", [(now, i) for i in card_ids])
        self._commit()

    def regap_all(self) -> None:
        """Give every review card the gap the current retention aim asks for."""
        retention, memory = self.retention(), self.memory()
        sets = ", ".join(f"{k}=?" for k in STATE_FIELDS)
        rows = self.q("SELECT * FROM cards WHERE state = 'review'").fetchall()
        for r in rows:
            new = scheduler.regap(CardState(**{k: r[k] for k in STATE_FIELDS}), retention, r["id"], memory)
            self.q(f"UPDATE cards SET {sets} WHERE id=?", [getattr(new, k) for k in STATE_FIELDS] + [r["id"]])
        self._commit()

    def get(self, card_id: int) -> Card | None:
        """The card with this id, or None if it's gone."""
        row = self.q("SELECT * FROM cards WHERE id=?", (card_id,)).fetchone()
        return _row_to_card(row) if row else None

    def history(self, card_id: int) -> list[sqlite3.Row]:
        """A card's reviews, newest first: when, the rating, the gap in days it gave, and whether it was marked
        as forgotten rather than answered."""
        return self.q("SELECT ts, rating, interval, marked FROM reviews WHERE card_id=? ORDER BY ts DESC, id DESC",
                      (card_id,)).fetchall()

    def save_review(self, card: Card, new: CardState, rating: int) -> Answered:
        """Save an answer: the card's new schedule, and a line in its history. Returns what undo_answer() needs."""
        review = self._add_review(card, new, rating)
        self._commit()
        return Answered(card.id, rating, card.sched, new, review)

    def _add_review(self, card: Card, new: CardState, rating: int, marked: bool = False) -> int:
        sets = ", ".join(f"{k}=?" for k in STATE_FIELDS)
        self.q(f"UPDATE cards SET {sets} WHERE id=?",
               [getattr(new, k) for k in STATE_FIELDS] + [card.id])
        return self.q("INSERT INTO reviews (card_id, ts, rating, interval, ease, prev_state, stability, "
                      "difficulty, marked) VALUES (?,?,?,?,0,?,?,?,?)",
                      (card.id, new.last_review, rating, new.interval, card.sched.state,
                       new.stability, new.difficulty, int(marked))).lastrowid

    def forget(self, card_ids: list[int], now: float | None = None) -> list[tuple[int, CardState, int]]:
        """Mark cards you've studied as forgotten, as if you'd answered them Forgot: each comes back in the
        pop-ups, as soon as a failed card does, to be learned again, and once you pass it its gap starts again
        from what a forgotten card gets. New cards are left alone (they come up anyway). It goes in the card's
        history marked, so the statistics, which count what you answered, leave it out. Returns what
        undo_forget() needs to put them back: (card id, its schedule before, the line added to its history)."""
        now = time.time() if now is None else now
        undo = []
        for cid in card_ids:
            card = self.get(cid)
            if card is None or card.sched.state == "new":
                continue
            new = self.after_answer(card, scheduler.FORGOT, now)
            undo.append((cid, card.sched, self._add_review(card, new, scheduler.FORGOT, marked=True)))
        self._commit()
        return undo

    def undo_forget(self, undo: list[tuple[int, CardState, int]]) -> None:
        """Put cards marked as forgotten back as they were (forget() gave `undo`). A card answered since is left
        as it is: putting it back would lose that answer."""
        for cid, before, review in undo:
            if self._last_review(cid) == review:
                self._take_back(cid, before, review)
        self._commit()

    def _last_review(self, card_id: int) -> int | None:
        return self.q("SELECT MAX(id) FROM reviews WHERE card_id=?", (card_id,)).fetchone()[0]

    def _take_back(self, card_id: int, before: CardState, review: int) -> None:
        """Take the last line out of a card's history, and give it the schedule it had before that."""
        sets = ", ".join(f"{k}=?" for k in STATE_FIELDS)
        self.q("DELETE FROM reviews WHERE id=?", (review,))
        self.q(f"UPDATE cards SET {sets} WHERE id=?", [getattr(before, k) for k in STATE_FIELDS] + [card_id])

    def can_undo(self, answered: Answered) -> bool:
        """Whether an answer can be taken back: only while the card's schedule is just as the answer left it. Once
        it's been answered again, reset, marked as forgotten or deleted, taking it back would undo that as well."""
        card = self.get(answered.card_id)
        if card is None:
            return False
        if answered.practice:
            return self._practised(card.id) == answered.logged
        return card.sched == answered.after and self._last_review(card.id) == answered.review

    def undo_answer(self, answered: Answered) -> bool:
        """Take back an answer (save_review() or save_practice() gave it): the card and its history are as if it had
        never been given. False, and nothing done, if the card has changed since."""
        if not self.can_undo(answered):
            return False
        if not answered.practice:
            self._take_back(answered.card_id, answered.before, answered.review)
        elif answered.practised is None:
            self.q("DELETE FROM practice WHERE card_id=?", (answered.card_id,))
        else:
            self.q("INSERT OR REPLACE INTO practice VALUES (?, ?, ?)", (answered.card_id, *answered.practised))
        self._commit()
        return True

    # words (see vocab.py) -----------------------------------------------
    def word_rows(self) -> list[sqlite3.Row]:
        """Every card with only what vocab.py needs to work out which word it teaches and how well you know
        it."""
        return self.q("SELECT id, deck, front, back, word, state, interval, due, kind, off FROM cards").fetchall()

    def set_words(self, pairs: list[tuple[str, int]]) -> None:
        """Cache the word each card teaches; [(word, card_id)]. Not a user-visible
        change, so the version stays put."""
        self.db.executemany("UPDATE cards SET word=? WHERE id=?", pairs)
        self.db.commit()

    def form_rules(self) -> dict[tuple[str, str], bool]:
        """{(headword key, form): True or False} for the forms you've switched yourself: True counts the form
        as a word of its own."""
        return {(r[0], r[1]): bool(r[2]) for r in self.q("SELECT lemma_key, form, split FROM form_rules")}

    def set_form_rule(self, lemma_key: str, form: str, split: bool | None) -> None:
        """Remember whether a form counts as a word of its own, or with None, forget it and go back to the
        default."""
        if split is None:
            self.q("DELETE FROM form_rules WHERE lemma_key=? AND form=?", (lemma_key, form))
        else:
            self.q("INSERT OR REPLACE INTO form_rules VALUES (?, ?, ?)", (lemma_key, form, int(split)))
        self._commit()

    def lemma_fixes(self) -> list[sqlite3.Row]:
        """The headwords you've corrected in the reader: some for a form everywhere, some for one place in one
        text."""
        return self.q("SELECT form_key, orig_key, urn, seq, start, lemma, pos, created FROM lemma_fixes").fetchall()

    def set_lemma_fix(self, form_key: str, orig_key: str, lemma: str | None, pos: str = "",
                      urn: str = "", seq: int = -1, start: int = -1) -> None:
        """Use `lemma` for this form (lemma None: back to what the lemmatizer said).
        With urn/seq/start only for that one word; otherwise wherever the
        lemmatizer gave this form the headword orig_key."""
        where = (form_key, orig_key, urn, seq, start)
        self.q("DELETE FROM lemma_fixes WHERE form_key=? AND orig_key=? AND urn=? AND seq=? AND start=?",
               where)
        if lemma is not None:
            self.q("INSERT INTO lemma_fixes VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   (*where, lemma, pos, time.time()))
        self._commit()

    def move_lemma_fixes(self, moved: list) -> None:
        """Put headwords chosen for single words elsewhere in their text: [(a row of lemma_fixes(), (passage,
        letter))], or None in place of where if the word is gone."""
        for fix, _ in moved:                # all of them first, as one can go where another was
            self.q("DELETE FROM lemma_fixes WHERE form_key=? AND orig_key=? AND urn=? AND seq=? AND start=?",
                   (fix["form_key"], fix["orig_key"], fix["urn"], fix["seq"], fix["start"]))
        for fix, at in moved:
            if at is not None:
                self.q("INSERT OR REPLACE INTO lemma_fixes VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                       (fix["form_key"], fix["orig_key"], fix["urn"], *at, fix["lemma"], fix["pos"], fix["created"]))
        if moved:
            self._commit()

    def rekey_lemma_fixes(self, pairs: list[tuple[str, str]]) -> None:
        """The headwords and parses you chose for a form everywhere follow it when the texts now give that form another headword
        ([(before, now)], as Library.rekeyed() has it), so your choice still counts. Where you've chosen for both,
        both stay."""
        for before, now in pairs:
            self.q("INSERT OR IGNORE INTO lemma_fixes (form_key, orig_key, urn, seq, start, lemma, pos, created) "
                   "SELECT form_key, ?, urn, seq, start, lemma, pos, created FROM lemma_fixes "
                   "WHERE orig_key = ? AND urn = ''", (now, before))
            self.q("INSERT OR IGNORE INTO parse_fixes (form_key, lemma_key, was, urn, seq, start, pos, feats, created) "
                   "SELECT form_key, ?, was, urn, seq, start, pos, feats, created FROM parse_fixes "
                   "WHERE lemma_key = ? AND urn = ''", (now, before))
            self.q("UPDATE OR REPLACE parse_fixes SET lemma_key = ? WHERE lemma_key = ? AND urn != ''", (now, before))
        if pairs:
            self._commit()

    def parse_fixes(self) -> list[sqlite3.Row]:
        """The parses you've corrected in the reader: some for a form everywhere, some for one place in one text."""
        return self.q("SELECT form_key, lemma_key, was, urn, seq, start, pos, feats, created FROM parse_fixes").fetchall()

    def set_parse_fix(self, form_key: str, lemma_key: str, parse: tuple[str, str] | None, was: str = "",
                      urn: str = "", seq: int = -1, start: int = -1) -> None:
        """Use this parse, (part of speech, features), for this form of this headword (None: back to what it was). With
        urn/seq/start only for that one word; otherwise wherever its parse is `was`."""
        where = (form_key, lemma_key, was, urn, seq, start)
        self.q("DELETE FROM parse_fixes WHERE form_key=? AND lemma_key=? AND was=? AND urn=? AND seq=? AND start=?", where)
        if parse is not None:
            self.q("INSERT INTO parse_fixes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (*where, *parse, time.time()))
        self._commit()

    def move_parse_fixes(self, moved: list) -> None:
        """Put parses chosen for single words elsewhere in their text, as move_lemma_fixes() does with headwords."""
        for fix, _ in moved:
            self.q("DELETE FROM parse_fixes WHERE form_key=? AND lemma_key=? AND urn=? AND seq=? AND start=?",
                   (fix["form_key"], fix["lemma_key"], fix["urn"], fix["seq"], fix["start"]))
        for fix, at in moved:
            if at is not None:
                self.q("INSERT OR REPLACE INTO parse_fixes VALUES (?, ?, '', ?, ?, ?, ?, ?, ?)",
                       (fix["form_key"], fix["lemma_key"], fix["urn"], *at, fix["pos"], fix["feats"], fix["created"]))
        if moved:
            self._commit()

    # searches of your texts -------------------------------------------------
    def searches(self) -> list[sqlite3.Row]:
        """The searches you saved, by name."""
        return self.q("SELECT id, name, query FROM searches ORDER BY name COLLATE NOCASE, id").fetchall()

    def save_search(self, name: str, query: str) -> int:
        """Save a search by this name, in place of one that has it already."""
        self.q("DELETE FROM searches WHERE name = ? COLLATE NOCASE", (name,))
        i = self.q("INSERT INTO searches (name, query, created) VALUES (?, ?, ?)", (name, query, time.time())).lastrowid
        self._commit()
        return i

    def delete_search(self, search_id: int) -> None:
        """Forget a search you saved."""
        self.q("DELETE FROM searches WHERE id = ?", (search_id,))
        self._commit()

    # catching up after a break (catch_up.py) -------------------------------
    def catching_up(self) -> catch_up.CatchUp | None:
        """How you're catching up, or None when you aren't."""
        return catch_up.from_text(self.setting("catch_up"))

    def start_catching_up(self, per_day: int, new_too: bool, now: float) -> None:
        """From now on, bring up so many of the cards waiting each day, till none are left over. With new_too, new
        cards come up as well."""
        plan = self.catching_up()
        since = plan.since if plan else now             # (changing the pace: today's answers still count)
        self.set_setting("catch_up", catch_up.CatchUp(per_day, since, new_too).to_text())

    def stop_catching_up(self, now: float, done: bool = False) -> None:
        """Bring up everything that's due again. Unless you're done, it isn't offered again for a week."""
        self.set_setting("catch_up", "")
        self.set_setting("catch_up_waved", "0" if done else int(now))

    def more_today(self, now: float) -> int:
        """How many cards More today adds: half a day's share, or as many as are left over."""
        plan = self.catching_up()
        return min(max(10, plan.per_day // 2), self.held_back(now)) if plan else 0

    def add_more_today(self, now: float) -> None:
        """Bring up that many more today."""
        plan, day = self.catching_up(), day_start_after(now, 0)
        if plan:
            more = plan.share(day) - plan.per_day + self.more_today(now)
            self.set_setting("catch_up", replace(plan, more=more, more_day=day).to_text())

    def caught_up(self, now: float) -> bool:
        """Whether you've been catching up and nothing is left over any more."""
        return self.catching_up() is not None and not self.held_back(now)

    def held_back(self, now: float, deck: str | None = None) -> int:
        """How many cards that are due wait for another day, as you're catching up."""
        return self.waiting(now, deck) - self.seen_due_count(now, deck)

    def usual_day(self, now: float) -> float:
        """How many answers you give on a day you study, by the last 90 days. 0 when there are none."""
        start = day_start_after(now, 0)
        n, days = self.q("SELECT COUNT(*), COUNT(DISTINCT CAST((ts - ?) / 86400 AS INTEGER)) FROM reviews "
                         "WHERE marked = 0 AND ts >= ?", (start - 90 * 86400, start - 90 * 86400)).fetchone()
        return n / days if days else 0.0

    def offers_catching_up(self, now: float) -> bool:
        """Whether so much is waiting that it's worth offering, and you haven't said no in the last week."""
        if self.catching_up():
            return False
        since_no = now - self.setting_int("catch_up_waved")
        return not 0 <= since_no < catch_up.ASK_AGAIN and catch_up.is_big(self.waiting(now), self.usual_day(now))

    def ways_to_catch_up(self, now: float, new_too: bool, pace: int = 0) -> list[tuple[int, int | None]]:
        """The paces to choose from: [(cards a day, about how many days it takes)], and `pace` with them if it's
        given. None for the days: longer than two months."""
        return self.catching_up_sums(now, new_too, pace)()

    def catching_up_sums(self, now: float, new_too: bool, pace: int = 0) -> Callable[[], list[tuple[int, int | None]]]:
        """What works out ways_to_catch_up(), with all it needs to know already taken from here: with many thousands of cards
        that takes seconds, so it can be done in a thread."""
        cards = [(c.id, c.sched) for c in map(_row_to_card, self.q(
            f"SELECT * FROM cards WHERE state != 'new' AND {ACTIVE}"))]
        new = (self.new_pace(), self.new_waiting()) if new_too else (0, 0)
        waiting, how = self.waiting(now), (self.retention(), self.setting_int("popup_minutes"), self.memory(), new)

        def sums() -> list[tuple[int, int | None]]:
            def needed(per_day):
                return catch_up.days_needed(cards, per_day, now, *how)
            ways = dict(catch_up.choices(waiting, needed))
            if pace and pace not in ways:
                ways[pace] = needed(pace)
            return sorted(ways.items())
        return sums

    def _share_left(self, now: float) -> int | None:
        """How many more of the cards waiting come up today. None: all of them, as you aren't catching up."""
        plan = self.catching_up()
        if plan is None:
            return None
        day = day_start_after(now, 0)
        done = self.q("SELECT COUNT(DISTINCT card_id) FROM reviews WHERE ts >= ? AND marked = 0 AND card_id NOT IN "
                      "(SELECT card_id FROM reviews WHERE ts >= ? AND prev_state = 'new')",
                      (max(day, plan.since), day)).fetchone()[0]
        return max(0, plan.share(day) - done)

    # due cards ----------------------------------------------------------
    def new_seen_today(self, now: float, lang: str | None = None) -> int:
        """New cards answered for the first time today (a card you reset counts again), in one language or all."""
        start = day_start_after(now, 0)
        return self.q("SELECT COUNT(DISTINCT card_id) FROM reviews WHERE ts >= ? AND prev_state = 'new' "
                      "AND (? IS NULL OR card_id IN (SELECT id FROM cards WHERE lang = ?))",
                      (start, lang, lang)).fetchone()[0]

    def due_cards(self, now: float, limit: int, deck: str | None = None) -> list[Card]:
        """Cards to show now: failed cards first, then reviews, then new cards
        (capped by the daily limit, or each language's). Cards and decks you turned off are skipped."""
        cond, args = _in_deck(deck)
        active = ACTIVE
        cards = self._due_again(now, limit, deck)
        if len(cards) < limit:
            shuffled, new = self.setting("new_order") == "random", []
            for which, which_args, room in self._new_room(now):
                rows = self.q(f"SELECT * FROM cards WHERE state = 'new' AND {cond} AND {active} AND {which} "
                              f"ORDER BY {'random()' if shuffled else 'created, id'} LIMIT ?",
                              [*args, *which_args, min(room, limit - len(cards))]).fetchall()
                new += [_row_to_card(r) for r in rows]
            random.shuffle(new) if shuffled else new.sort(key=lambda c: (c.created, c.id))
            cards += new[:limit - len(cards)]
        return cards

    def _due_again(self, now: float, limit: int, deck: str | None) -> list[Card]:
        """The studied cards to show now, failed ones first, then those waiting longest. Catching up, only today's
        share of them, besides the ones you've failed today."""
        cond, args = _in_deck(deck)
        left = self._share_left(now)

        def rows(which: str, which_args: list, most: int) -> list[Card]:
            return [_row_to_card(r) for r in self.q(
                f"SELECT * FROM cards WHERE state != 'new' AND due <= ? AND {cond} AND {ACTIVE} AND {which} "
                "ORDER BY CASE WHEN state IN ('learning','relearning') THEN 0 ELSE 1 END, due LIMIT ?",
                [now, *args, *which_args, most])]
        if left is None:
            return rows("1=1", [], limit)
        today = [day_start_after(now, 0)]
        cards = rows(AGAIN_TODAY, today, limit)
        return cards + rows(f"NOT {AGAIN_TODAY}", today, min(left, limit - len(cards)))

    def seen_cards(self, now: float, limit: int, deck: str | None = None) -> list[Card]:
        """Cards you've studied, never new ones (Review seen cards; pop-ups when nothing is
        due): the ones due first, as reviews (failed cards first). Then, to fill the batch,
        ones not due yet, as practice (card.practice): one you missed in practice first,
        then the ones practised longest ago, or never, the nearest to due first."""
        cond, args = _in_deck(deck)
        cards = self._due_again(now, limit, deck)
        if len(cards) < limit:
            rows = self.q(
                f"SELECT cards.* FROM cards LEFT JOIN practice p ON p.card_id = cards.id "
                f"WHERE state != 'new' AND due > ? AND {cond} AND {ACTIVE} "
                "ORDER BY COALESCE(p.missed, 0) DESC, COALESCE(p.ts, 0), due, cards.id LIMIT ?",
                [now, *args, limit - len(cards)]).fetchall()
            for r in rows:
                card = _row_to_card(r)
                card.practice = True
                cards.append(card)
        return cards

    def waiting(self, now: float, deck: str | None = None) -> int:
        """Studied cards that are due, those held back while you catch up too."""
        cond, args = _in_deck(deck)
        return self.q(f"SELECT COUNT(*) FROM cards WHERE state != 'new' AND due <= ? AND {cond} AND {ACTIVE}",
                      [now, *args]).fetchone()[0]

    def seen_due_count(self, now: float, deck: str | None = None) -> int:
        """Studied cards to review now (what Review seen cards has, before practice)."""
        n, left = self.waiting(now, deck), self._share_left(now)
        if left is None:
            return n
        cond, args = _in_deck(deck)
        again = self.q(f"SELECT COUNT(*) FROM cards WHERE due <= ? AND {cond} AND {ACTIVE} AND {AGAIN_TODAY}",
                       [now, *args, day_start_after(now, 0)]).fetchone()[0]
        return again + min(left, n - again)

    def has_seen(self, deck: str | None = None) -> bool:
        """Is there a studied card that can come up (for practice)?"""
        cond, args = _in_deck(deck)
        return self.q(f"SELECT 1 FROM cards WHERE state != 'new' AND {cond} AND {ACTIVE} LIMIT 1",
                      args).fetchone() is not None

    def save_practice(self, card: Card, rating: int, now: float) -> Answered:
        """A practice answer: remembered for picking the next practice cards, nothing else. Returns what
        undo_answer() needs."""
        before = self._practised(card.id)
        self.q("INSERT OR REPLACE INTO practice VALUES (?, ?, ?)",
               (card.id, now, int(scheduler.grade(rating) == scheduler.AGAIN)))
        self._commit()
        return Answered(card.id, rating, card.sched, card.sched, None, before, self._practised(card.id))

    def _practised(self, card_id: int) -> tuple | None:
        """When a card was last practised and whether you missed it, or None if it never was."""
        row = self.q("SELECT ts, missed FROM practice WHERE card_id=?", (card_id,)).fetchone()
        return tuple(row) if row else None

    def due_count(self, now: float, deck: str | None = None) -> int:
        """How many cards there are to do: the ones due, and as many new ones as today still has room for. Cards
        turned off and paused decks don't count."""
        return self.seen_due_count(now, deck) + self._new_due_count(now, deck)

    def _new_due_count(self, now: float, deck: str | None) -> int:
        """As many new cards as today still has room for."""
        cond, args = _in_deck(deck)
        return sum(min(room, self.q(f"SELECT COUNT(*) FROM cards WHERE state='new' AND {cond} AND {ACTIVE} "
                                    f"AND {which}", [*args, *which_args]).fetchone()[0])
                   for which, which_args, room in self._new_room(now))

    def next_due(self) -> float | None:
        """When the next card that isn't new comes up (unix time, perhaps already past), or None if there
        isn't one."""
        return self.q(f"SELECT MIN(due) FROM cards WHERE state != 'new' AND {ACTIVE}").fetchone()[0]

    # decks --------------------------------------------------------------
    def decks(self) -> list[str]:
        """The name of every deck with a card in it, in the order the app lists them."""
        return sorted((r[0] for r in self.q("SELECT DISTINCT deck FROM cards")), key=deck_order)

    def deck_counts(self, now: float) -> dict[str, tuple[int, int, int]]:
        """deck -> (cards due for review now, new cards, total cards, cards turned off),
        own cards only. Due and new leave out cards that are turned off."""
        return {r[0]: (r[1], r[2], r[3], r[4]) for r in self.q(
            f"SELECT deck, SUM(state != 'new' AND due <= ? AND {ACTIVE}), SUM(state = 'new' AND {ACTIVE}), "
            "COUNT(*), SUM(off) FROM cards GROUP BY deck", (now,))}

    def paused(self) -> set[str]:
        """The names of the paused decks."""
        return {r[0] for r in self.q("SELECT name FROM paused_decks")}

    def set_paused(self, deck: str, on: bool) -> None:
        """Pause a deck and every deck below it, or start them again."""
        cond, args = _in_deck(deck, "deck")
        names = [r[0] for r in self.q(f"SELECT DISTINCT deck FROM cards WHERE {cond}", args)]
        if on:
            self.db.executemany("INSERT OR IGNORE INTO paused_decks VALUES (?)", [(n,) for n in names])
        else:
            self.db.executemany("DELETE FROM paused_decks WHERE name=?", [(n,) for n in names])
        self._commit()

    def set_off(self, ids: list[int], off: bool) -> None:
        """Turn cards off (kept, with their progress, but never shown) or back on."""
        self.db.executemany("UPDATE cards SET off=? WHERE id=?", [(int(off), i) for i in ids])
        self._commit()

    def set_gap(self, ids: list[int], on: bool) -> None:
        """Show cards as a sentence with their word missing, or as they are written again. Their schedules stay."""
        self.db.executemany("UPDATE cards SET gap=? WHERE id=?", [(int(on), i) for i in ids])
        self._commit()

    def has_gaps(self) -> bool:
        """Whether any card is shown as a sentence with its word missing."""
        return self.q("SELECT 1 FROM cards WHERE gap = 1 LIMIT 1").fetchone() is not None

    def set_hint(self, card_id: int, hint: str) -> None:
        """Keep your own hint for a card; with nothing in it, it has none."""
        self.q("UPDATE cards SET hint=? WHERE id=?", (hint.strip(), card_id))
        self._commit()

    def rename_deck(self, old: str, new: str) -> None:
        """Rename a deck, and the decks below it with it. A name that's taken puts the two together: the deck is on then, if
        either of them was, so that no card you're learning stops coming up."""
        new, paused = clean_deck(new), self.paused()
        cond, args = _in_deck(old, "deck")
        moved = {d: new + d[len(old):] for d, in self.q(f"SELECT DISTINCT deck FROM cards WHERE {cond}", args)}
        together: dict[str, list[str]] = {}                 # each deck there'll be -> those it's made of
        for d in self.decks():
            together.setdefault(moved.get(d, d), []).append(d)
        self.q(f"UPDATE cards SET deck = ? || substr(deck, ?) WHERE {cond}", (new, len(old) + 1, *args))
        self.q("DELETE FROM paused_decks")
        self.db.executemany("INSERT INTO paused_decks VALUES (?)", [
            (d,) for d, its in together.items() if all(x in paused for x in its)])
        self._commit()

    def _forget_empty_decks(self) -> None:
        """A deck with no cards left is gone, turned off or not: one made later by the same name is a new one, and on."""
        self.q("DELETE FROM paused_decks WHERE name NOT IN (SELECT deck FROM cards)")

    def delete_deck(self, deck: str) -> int:
        """Delete a deck and those below it with all their cards, and return how many cards that was."""
        cond, args = _in_deck(deck, "deck")
        ids = [r[0] for r in self.q(f"SELECT id FROM cards WHERE {cond}", args)]
        self.delete(ids)
        return len(ids)

    def card_ids(self, deck: str | None) -> list[int]:
        """The ids of the cards in a deck and the decks below it. None is every deck."""
        cond, args = _in_deck(deck, "deck")
        return [r[0] for r in self.q(f"SELECT id FROM cards WHERE {cond}", args)]

    # browsing -----------------------------------------------------------
    def search(self, text: str = "", deck: str | None = None, filt: str = "all",
               sort: str = "next", descending: bool = False, now: float | None = None) -> list[Card]:
        """The cards whose front or back has this text in it, for the Cards page: capitals, accents and long marks make no
        difference, nor do v and u or j and i. `filt` is a key of FILTERS, `sort` a key of SORTS."""
        cond, args = _in_deck(deck)
        f_sql = FILTERS.get(filt, "1=1")
        sql = f"SELECT * FROM cards WHERE {cond} AND {f_sql}"
        args += [now or time.time()] * f_sql.count("?")
        order = SORTS.get(sort, SORTS["next"])
        if descending:
            order = ", ".join(f"{part} DESC" for part in order.split(", "))
        rows, wanted = self.q(f"{sql} ORDER BY {order}", args), bare(text.strip())
        return [_row_to_card(r) for r in rows if not wanted or any(wanted in side for side in self._letters(r))]

    def _letters(self, row: sqlite3.Row) -> tuple[str, str]:
        """A card's sides as they're searched. They're kept, as working them out takes longest."""
        front, back = row["front"], row["back"]
        its = self._searched.get(row["id"])
        if its is None or its[0] != front or its[1] != back:
            its = self._searched[row["id"]] = front, back, (bare(front), bare(back))
        return its[2]

    def counts(self, now: float, deck: str | None = None) -> tuple[int, int, int]:
        """How many cards a deck has (None: there are), how many of them are due, and how many you haven't started."""
        cond, args = _in_deck(deck)
        total, new = self.q(f"SELECT COUNT(*), TOTAL(state = 'new') FROM cards WHERE {cond}", args).fetchone()
        return total, self.seen_due_count(now, deck), int(new)

    def matches(self, card_id: int, deck: str | None, filt: str, now: float) -> bool:
        """Whether a card is in this deck and one that this filter shows (FILTERS)."""
        cond, args = _in_deck(deck)
        f_sql = FILTERS.get(filt, "1=1")
        return self.q(f"SELECT 1 FROM cards WHERE id = ? AND {cond} AND {f_sql}",
                      [card_id, *args, *[now] * f_sql.count("?")]).fetchone() is not None

    # statistics ---------------------------------------------------------
    def days(self, now: float, n: int, deck: str | None = None) -> list[StudyDay]:
        """What you did on each of the last n days, today last, for one deck or for all your cards. All of them counts the
        cards you've deleted, too."""
        starts = [day_start_after(now, i) for i in range(1 - n, 2)]
        cond, args = self._of_deck(deck)
        out = [[0, 0, 0] for _ in range(n)]
        # (by the quarter of an hour, as a day starts on one in every time zone)
        for quarter, *its in self.q(
                f"SELECT CAST(ts / 900 AS INTEGER), COUNT(*), TOTAL(prev_state = 'review'), TOTAL(prev_state = 'review' AND "
                f"rating >= {scheduler.PASS}) FROM reviews INDEXED BY reviews_ts WHERE ts >= ? AND marked = 0{cond} GROUP BY 1",
                [starts[0], *args]):
            i = bisect_right(starts, quarter * 900) - 1
            if 0 <= i < n:
                out[i] = [a + int(b) for a, b in zip(out[i], its)]
        dates = [scheduler.study_day(start) for start in starts[:-1]]
        if not deck:
            at = {day.isoformat(): i for i, day in enumerate(dates)}
            for day, *its in self.q("SELECT day, SUM(answers), SUM(asked), SUM(remembered) FROM past_days WHERE day >= ? "
                                    "GROUP BY day", (dates[0].isoformat(),)):
                if day in at:
                    out[at[day]] = [a + b for a, b in zip(out[at[day]], its)]
        return [StudyDay(day, start, *its) for day, start, its in zip(dates, starts, out)]

    @staticmethod
    def _of_deck(deck: str | None) -> tuple[str, list]:
        """SQL (and args) to add to a query of the answers, for those to the cards in a deck."""
        cond, args = _in_deck(deck, "deck")
        return (f" AND card_id IN (SELECT id FROM cards WHERE {cond})", args) if deck else ("", [])

    def _streak(self, now: float) -> int:
        """How many days in a row you've studied, up to today, or yesterday if today isn't done yet."""
        past = {day for day, in self.q("SELECT DISTINCT day FROM past_days")}

        def studied(ago: int) -> bool:
            start, end = day_start_after(now, -ago), day_start_after(now, 1 - ago)
            return scheduler.study_day(start).isoformat() in past or self.q(
                "SELECT 1 FROM reviews WHERE ts >= ? AND ts < ? AND marked = 0 LIMIT 1", (start, end)).fetchone() is not None
        first = 0 if studied(0) else 1
        ago = first
        while studied(ago):
            ago += 1
        return ago - first

    def export_answers(self, path: str, deck: str | None = None) -> int:
        """Write every answer you've given to a CSV file, the oldest first, for a deck's cards or all of them; how many. Of
        cards you've deleted there's only a number for each day, so they aren't in it."""
        cond, args = _in_deck(deck)
        rows = self.q("SELECT r.ts, cards.deck, cards.front, cards.back, r.rating, r.prev_state, r.interval, r.marked "
                      f"FROM reviews r JOIN cards ON cards.id = r.card_id WHERE {cond} ORDER BY r.ts, r.id", args)
        n = 0
        with open(path, "w", encoding="utf-8-sig", newline="") as f:          # (so that Excel sees it's UTF-8)
            w = csv.writer(f)
            w.writerow(["when", "deck", "front", "back", "rating", "grade", "card was", "gap in days", "marked as forgotten"])
            for ts, its_deck, front, back, rating, before, gap, marked in rows:
                w.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)), its_deck, front, back,
                            "" if marked else rating, scheduler.band_name(rating), before or "", f"{gap:g}",
                            "yes" if marked else ""])
                n += 1
        return n

    def stats(self, now: float, deck: str | None = None) -> dict:
        """Everything the Stats page shows, for one deck or all: how many cards are new, being learned and in
        review, what was answered today and on each of the last 30 days, how often review cards were
        remembered, the streak, and what's coming."""
        cond, args = _in_deck(deck)
        start = day_start_after(now, 0)
        counts = dict(self.q(
            f"SELECT CASE WHEN state IN ('learning','relearning') THEN 'learning' ELSE state END, "
            f"COUNT(*) FROM cards WHERE {cond} GROUP BY 1", args).fetchall())
        days = self.days(now, 30, deck)
        month = days[0].start
        ratings = {r: 0 for r in range(1, 11)}
        of_deck, its_args = self._of_deck(deck)
        ratings.update(dict(self.q("SELECT rating, COUNT(*) FROM reviews INDEXED BY reviews_ts WHERE ts >= ? AND marked = 0"
                                   f"{of_deck} GROUP BY rating", [month, *its_args]).fetchall()))
        for its, in () if deck else self.q("SELECT ratings FROM past_days WHERE day >= ?", (days[0].day.isoformat(),)):
            for r, times in enumerate(json.loads(its), 1):
                ratings[r] += times
        # retention: how often review cards were remembered when they came up
        n, ok = sum(d.asked for d in days), sum(d.remembered for d in days)
        recall = ok / n if n else None

        forecast = [0] * 14
        for (due,) in self.q(f"SELECT due FROM cards WHERE state != 'new' AND {cond} AND {ACTIVE} "
                             "AND due < ?", [*args, start + 14 * 86400]):
            forecast[max(0, int((due - start) // 86400))] += 1

        seen = self.seen_due_count(now, deck)
        return {
            "review_due": seen, "held_back": self.waiting(now, deck) - seen if self.catching_up() else 0,
            "total": sum(counts.values()),
            "new": counts.get("new", 0), "learning": counts.get("learning", 0),
            "review": counts.get("review", 0),
            "due": seen + self._new_due_count(now, deck),
            "reviewed_today": days[-1].answers, "streak": self._streak(now), "recall": recall, "recall_n": n,
            "retention": self.retention(),
            "ratings": ratings, "per_day": [d.answers for d in days], "month_start": month,
            "forecast": forecast, "today_start": start,
        }

    # import / export ----------------------------------------------------
    def import_text(self, text: str, default_deck: str, reverse: bool = False) -> tuple[int, int]:
        """Import cards from text. Understands:
          * CSV or tab-separated:  front, back[, deck[, kind]]   (a 'front,back' header is skipped)
          * 'front : back' lines, with '#' comment lines
        Returns (added, skipped as duplicates)."""
        rows = parse_card_text(text)
        existing = {(r[0], r[1], r[2]) for r in self.q("SELECT front, back, deck FROM cards")}
        added = dupes = 0
        now = time.time()
        for front, back, deck, kind in rows:
            deck = clean_deck(deck or default_deck)
            pairs = [(front, back)] + ([(back, front)] if reverse else [])
            for f, b in pairs:
                key = (f, b, deck)
                if key in existing:
                    dupes += 1
                    continue
                existing.add(key)
                # keep file order: each card a hair later than the one before
                self.add(f, b, deck, now=now + added * 1e-3, commit=False, kind=kind)
                added += 1
        self._commit()
        return added, dupes

    def import_cards(self, cards) -> tuple[int, int]:
        """Add cards given as (front, back, deck, off), in order, skipping any
        already here with the same front, back and deck. Cards with `off` set
        come in turned off. Returns (added, skipped as duplicates)."""
        existing = {(r[0], r[1], r[2]) for r in self.q("SELECT front, back, deck FROM cards")}
        added = dupes = 0
        now = time.time()
        off_ids = []
        for front, back, deck, off in cards:
            key = (front.strip(), back.strip(), clean_deck(deck))
            if key in existing:
                dupes += 1
                continue
            existing.add(key)
            card_id = self.add(*key, now=now + added * 1e-3, commit=False)
            if off:
                off_ids.append(card_id)
            added += 1
        self.db.executemany("UPDATE cards SET off=1 WHERE id=?", [(i,) for i in off_ids])
        self._commit()
        return added, dupes

    def card_texts(self, deck: str | None = None) -> list[tuple[str, str, str]]:
        """(front, back, deck) of every card in a deck and its sub-decks (all cards for None)."""
        cond, args = _in_deck(deck, "deck")
        return [tuple(r) for r in self.q(
            f"SELECT front, back, deck FROM cards WHERE {cond} ORDER BY deck, created, id", args)]

    def cards_to_export(self, deck: str | None = None) -> list[tuple[int, str, str, str]]:
        """(id, front, back, deck) of every card in a deck and its sub-decks (all cards for None), in the order
        card_texts() gives them."""
        cond, args = _in_deck(deck, "deck")
        return [tuple(r) for r in self.q(
            f"SELECT id, front, back, deck FROM cards WHERE {cond} ORDER BY deck, created, id", args)]

    def export_tsv(self, path: str, deck: str | None = None) -> int:
        """Write a deck's cards, or all of them, to a tab-separated file that import_text() can read, and
        return how many. The schedule isn't in it."""
        cond, args = _in_deck(deck, "deck")
        rows = self.q(f"SELECT front, back, deck, kind FROM cards WHERE {cond} ORDER BY deck, created, id",
                      args).fetchall()
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(EXPORTED)
            w.writerows([tuple(r) for r in rows])
        return len(rows)

    def backup(self, folder: str, name: str = "cards") -> str:
        """Copy cards.db into a folder, named by the date and time, and return the copy's path. It's safe
        while the app is running."""
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name + time.strftime("-%Y%m%d-%H%M%S.db"))
        dst = sqlite3.connect(path)
        self.db.backup(dst)
        dst.close()
        return path


def answers_by_card(db: sqlite3.Connection):
    """Each card (its id, state, reps and interval) with its answers, the oldest first: the ones before it was last
    reset, if it was, and the ones since (`reps` counts those)."""
    db.row_factory = sqlite3.Row
    answers = defaultdict(list)
    marked = "marked" if "marked" in {r[1] for r in db.execute("PRAGMA table_info(reviews)")} else "0 AS marked"
    for r in db.execute(f"SELECT id, card_id, ts, rating, {marked} FROM reviews ORDER BY card_id, ts, id"):
        answers[r["card_id"]].append(r)
    for card in db.execute("SELECT id, state, reps, interval FROM cards").fetchall():
        rows = answers.get(card["id"], [])
        since = len(rows) - (0 if card["state"] == "new" else min(card["reps"], len(rows)))
        yield card, rows[:since], rows[since:]


def clean_deck(name: str) -> str:
    """A deck's name tidied: no spaces round the :: between levels, no empty levels, and "Default" if
    nothing's left."""
    parts = [p.strip() for p in (name or "").split("::") if p.strip()]
    return "::".join(parts) or "Default"


_COLON = re.compile(r"\s+:\s+")


EXPORTED = ["front", "back", "deck", "kind"]       # the first line of a file that export_tsv() wrote


def _records(text: str, delimiter: str, comments: bool):
    """The rows of a table. A side can have several lines, and what's in it is left as it is: only between one row and the
    next are empty lines skipped, and with `comments` those that start with #."""
    starts = True

    def lines():
        nonlocal starts
        for line in io.StringIO(text):
            if starts and (not line.strip() or comments and line.lstrip().startswith("#")):
                continue
            starts = False
            yield line
    # (a quotation mark that's never closed would take in everything after it: then they're letters like any other)
    rows = csv.reader(lines(), delimiter=delimiter, quoting=csv.QUOTE_NONE if text.count('"') % 2 else csv.QUOTE_MINIMAL)
    while True:
        starts = True
        row = next(rows, None)
        if row is None:
            return
        yield [c.strip() for c in row]


def parse_card_text(text: str) -> list[tuple[str, str, str | None, str]]:
    """The cards in a piece of text, as (front, back, deck or None, kind). A file that export_tsv() wrote is read just as it
    was written. Of any other, its first 50 lines tell whether it's tab-separated, CSV or lines of 'front : back'; comment
    lines, a header line and lines without both sides are skipped. The kind is "word" unless there's a column for it."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if text.partition("\n")[0].split("\t") == EXPORTED:
        return [(front, back, deck or None, kind if kind in KINDS else "word") for front, back, deck, kind in (
            (row + ["", "", ""])[:4] for row in list(_records(text, "\t", False))[1:]) if front and back]
    lines = [l for l in text.splitlines() if l.strip()]
    body = [l for l in lines if not l.lstrip().startswith("#")]
    sample = "\n".join(body[:50])
    if sample.count("\t") == 0 and sum(bool(_COLON.search(l)) for l in body[:50]) >= len(body[:50]) / 2:
        out = []
        for l in body:
            parts = _COLON.split(l.strip(), maxsplit=1)
            if len(parts) == 2 and parts[0] and parts[1]:
                out.append((parts[0].strip(), parts[1].strip(), None, "word"))
        return out
    # tab-separated when every line has a tab, even if the cards have more commas
    # ('sum, esse, fuī, futūrum<tab>be'), or a header has; otherwise whichever there's more of
    tabbed = all("\t" in l for l in body[:50]) or [c.strip().lower() for c in "".join(body[:1]).split("\t")][:2] == EXPORTED[:2]
    delimiter = "\t" if tabbed or sample.count("\t") >= sample.count(",") else ","
    out = []
    kinds = False
    for i, row in enumerate(_records(text, delimiter, True)):
        if len(row) < 2 or not row[0] or not row[1]:
            continue
        if i == 0 and row[0].lower() == "front" and row[1].lower() == "back":
            kinds = [c.lower() for c in row[3:]] == ["kind"]
            continue
        kind = row[3] if kinds and len(row) > 3 and row[3] in KINDS else "word"
        out.append((row[0], row[1], row[2] if len(row) > 2 and row[2] else None, kind))
    return out


def deck_order(deck: str):
    """Sort key for deck names: level by level ('::'), numbers by value, so
    'Ch 2' comes before 'Ch 10' and '1–100' before '101–200'."""
    return [[(0, int(p), "") if p.isdigit() else (1, 0, p) for p in re.split(r"(\d+)", part.lower()) if p]
            for part in deck.split("::")]


WELCOME_CARDS = [
    ("How does the 1-10 rating scale work?",
     "1-3, forgot: it comes back in minutes.\n"
     "4-5, hard: you remembered it, but the gap grows less.\n"
     "6-9, good: you remembered it. This is the usual answer.\n"
     "10, easy: instant. The gap grows almost twice as much as for good."),
    ("What does rating a card 7 mean?",
     "Good: right, with normal effort. 6, 7, 8 and 9 all do the same thing, "
     "so pick the one that fits best."),
    ("How do you answer a card with the keyboard?",
     "Click the card or press {review}. Then Space shows the answer, 1-9 and "
     "0 (for 10) rate it, and Esc puts it away."),
    ("How do you add a card from any app?",
     "Press {add}."),
    ("Where do you edit, import or delete cards?",
     "Click the tray icon, or right-click it and choose Manage cards."),
]


# what two of them said before, when each number did something different (until 1.3.2)
OLD_WELCOME = {
    "How does the 1-10 rating scale work?":
        "1-3: you didn't remember it, so it comes back in minutes.\n"
        "4-10: you remembered it. The higher the number, the easier it felt "
        "and the longer until you see it again.",
    "What does rating a card 7 mean?":
        "Right, with normal effort. 7 is neutral: the card's growth rate stays "
        "the same. Above 7 speeds it up, below 7 slows it down.",
}


def correct_welcome(store: Store) -> int:
    """Put right the welcome cards that explain the old rating scale, where you've left them as they were; one
    you've edited is yours. When they come up doesn't change. How many were corrected."""
    now = dict(WELCOME_CARDS)
    n = sum(store.q("UPDATE cards SET back = ? WHERE front = ? AND back = ?", (now[front], front, was)).rowcount
            for front, was in OLD_WELCOME.items())
    if n:
        store._commit()
    return n


def seed_welcome(store: Store, review_key: str, add_key: str) -> None:
    """Add the few cards that show a new user round, with their own shortcuts filled in."""
    for front, back in WELCOME_CARDS:
        store.add(front, back.format(review=review_key, add=add_key), "Welcome")


def pretty_deck(name: str) -> str:
    """A deck's whole name as the app shows it: Greek::Verbs is Greek › Verbs."""
    return name.replace("::", " › ")


def short_deck(name: str) -> str:
    """Only the last part of a deck's name: Greek::Verbs is Verbs."""
    return name.split("::")[-1]
