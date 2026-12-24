"""Drills on the forms of words (Practice, Forms): name this form, give the form, fill in the table.

Maker thinks up the questions, in the background, as a verb takes a while to conjugate. Round asks them, each until it's
been known. What you didn't know is kept (Misses, in cards.db) and comes first in later rounds, till you know it the first
time it's asked.

A right answer must never be called wrong. So everything the word's paradigm or the table of forms allows is accepted, and
only what both have is asked for (Paradigm.sure).

Nothing here changes when a card is due."""
from __future__ import annotations

import functools
import os
import random
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from itertools import islice
from typing import NamedTuple

from scriptorium.core import shipped_decks
from scriptorium.core.typed import slips
from scriptorium.core.vocab import KNOWN_FROM, Vocab, parse_unit
from scriptorium.forms.model import (CASE, GENDER, LETTERS, MOOD, NAMES, NUMBER, PERSON, TENSE, VOICE, Paradigm, Table, asked,
                                     plain, say, say_all)
from scriptorium.forms.words import LETTERS as TAG_LETTERS
from scriptorium.forms.words import Forms
from scriptorium.lang.greek import beta_to_unicode, nfc
from scriptorium.lang.languages import LANGUAGES, bare, lang_of, match_key
from scriptorium.lang.lemmafix import has_accent
from scriptorium.texts import sentences

NAME, GIVE, TABLE = "name", "give", "table"
DRILLS = {NAME: "Name the form", GIVE: "Give the form", TABLE: "Fill in the table"}
SIZE = {NAME: 10, GIVE: 10, TABLE: 4}           # questions in a round
BACK_AFTER = 3                                  # others are asked before one that wasn't known comes back
FROM_BEFORE = 0.4                               # at most so much of a round is what you didn't know in earlier ones

# {a topic: its name in each language}
TOPICS = {
    "nouns": {"grc": "Nouns, 1st and 2nd declension", "la": "Nouns, 1st and 2nd declension"},
    "nouns3": {"grc": "Nouns, 3rd declension", "la": "Nouns, 3rd to 5th declension"},
    "adjectives": {"grc": "Adjectives", "la": "Adjectives"},
    "pronouns": {"grc": "Article, pronouns, numerals", "la": "Pronouns, numerals"},
    "present": {"grc": "Present, imperfect", "la": "Present, imperfect, future"},
    "tenses": {"grc": "Future, aorist, perfect", "la": "Perfect tenses"},
    "moods": {"grc": "Subjunctive, optative, imperative", "la": "Subjunctive, imperative"},
    "infinitives": {"grc": "Infinitives, participles", "la": "Infinitives, participles, gerund"},
}
PRESENT = {"grc": "pi", "la": "pif"}            # the tenses of the topic "present"
TOPICS_OF = {"n": ("nouns", "nouns3"), "a": ("adjectives",), "p": ("pronouns",),
             "v": ("present", "tenses", "moods", "infinitives")}
RARELY = {"l": 0.4, "t": 0.12}                  # how often a tense is asked for, next to the others
FULL = 0.8                                      # a table to fill in has at least so many forms that can be asked for
KNOWN_ENOUGH = 60                               # with fewer words than this, the commonest are added to those you know
COMMON = 150                                    # so many of them at a time
MOST_TRIES = 500                                # words looked at for one question
DECKS = {"grc": "Greek Top 1000", "la": "Latin Top 1000"}


def topic(p: Paradigm, tag: str) -> str:
    """Which topic a form belongs to."""
    if p.pos == "n":
        return "nouns" if p.kind.startswith(("1st", "2nd")) else "nouns3"
    if p.pos != "v":
        return "adjectives" if p.pos == "a" else "pronouns"
    return verb_topic(p.lang, tag)


def verb_topic(lang: str, tag: str) -> str:
    """Which topic a form of a verb belongs to."""
    if tag[0] == "t" or tag[MOOD] in "npgdu-":
        return "infinitives"
    if tag[MOOD] != "i":
        return "moods"
    return "present" if tag[TENSE] in PRESENT[lang] else "tenses"


# ---------------------------------------------------------------- questions

class Row(NamedTuple):
    """One thing to choose when naming a form: which of a tag's letters it is, and those there are."""
    slot: int
    letters: str


RIGHT, NEARLY, WRONG = "right", "nearly", "wrong"


ALLOWED = "The table of forms has that too, so it counts. But it isn't the usual one."


class Verdict(NamedTuple):
    """What an answer came to, and what to say of it."""
    how: str                        # RIGHT, NEARLY (only the accents are wrong, when they count) or WRONG
    said: str


@dataclass
class Question:
    """Something to be asked: a form to name (`form`; `can_be` is what it is), a form to give (`tag`) or a table to fill in
    (`table`). `found` is a sentence of your texts with the form in it, if there is one."""
    drill: str
    paradigm: Paradigm
    form: str = ""
    can_be: set[str] = field(default_factory=set)       # by the paradigm: what's shown
    also: set[str] = field(default_factory=set)         # and by the table of forms: as right, but not shown
    tag: str = ""
    table: Table | None = None
    pos: str = ""                                       # the part of speech, as a text's parse has it, if from a text
    listed: sentences.Form | None = None
    found: sentences.Found | None = None
    before: bool = False                                # you didn't know it in an earlier round

    @property
    def what(self) -> str:
        """What tells it from the other questions about its word."""
        return self.form if self.drill == NAME else self.tag if self.drill == GIVE else self.table.title

    @property
    def key(self) -> tuple[str, str, str, str]:
        """What tells it from any other question of its drill."""
        return self.paradigm.lang, self.paradigm.lemma, self.pos or self.paradigm.pos, self.what

    # -------------------------------------------------------- naming a form
    def moods(self) -> str:
        """The moods to choose from, by their letters; "" for a word that isn't a verb."""
        return LETTERS[self.paradigm.lang][MOOD] if self.paradigm.pos == "v" else ""

    def rows(self, mood: str = "") -> list[Row]:
        """What's to be chosen to name the form: for a verb the mood first, and then what goes with the one chosen."""
        p, letters = self.paradigm, LETTERS[self.paradigm.lang]
        if p.pos != "v":
            slots = asked(p.pos)
        elif not mood:
            return [Row(MOOD, self.moods())]
        else:
            slots = [MOOD] + asked(("t" if mood in "pg" else "v") + "---" + mood)
        if p.either_voice:
            slots = [x for x in slots if x != VOICE]
        if p.pos != "v" and all(t[GENDER] == "-" for t in p.forms):
            slots = [x for x in slots if x != GENDER]
        return [Row(slot, self._letters(slot, mood, letters[slot])) for slot in slots]

    def _letters(self, slot: int, mood: str, every: str) -> str:
        """The letters to choose from: those any form of the language has with this mood."""
        if slot == VOICE:
            return every.replace("e", "")
        if slot != TENSE:
            return every
        some = {"grc": {"s": "par", "o": "pfar", "m": "par", "n": "pfart", "p": "pfart"},
                "la": {"s": "pirl", "m": "pf", "n": "prf", "p": "prf"}}[self.paradigm.lang].get(mood, every)
        it_has = {t[TENSE] for t in self.right if t[MOOD] == mood}
        return "".join(x for x in every if x in some or x in it_has)

    @functools.cached_property
    def right(self) -> set[str]:
        """Everything the form can be, one thing at a time (plain)."""
        return {x for t in self.can_be | self.also for x in plain(t, self.paradigm.either_voice)}

    def nearest(self, answer: dict[int, str]) -> str:
        """What the form is, of all it can be, that's nearest to an answer: {which letter: what was chosen}."""
        shown = {x for t in self.can_be for x in plain(t, self.paradigm.either_voice)}
        return max(sorted(self.right), key=lambda t: (sum(t[slot] == x for slot, x in answer.items()), t in shown))

    def named(self, answer: dict[int, str]) -> bool:
        """Whether an answer is right: the form can be that."""
        its = self.nearest(answer)
        return all(its[slot] == x for slot, x in answer.items())

    def said(self) -> list[str]:
        """What the form can be, in words."""
        return say_all(self.can_be or self.also, self.paradigm.either_voice)

    # -------------------------------------------------------- giving one
    def wanted(self) -> str:
        """The form that's asked for, in words."""
        return say(self.tag, self.paradigm.either_voice)

    def in_short(self) -> str:
        """The question with its answer, in a line."""
        lemma = self.paradigm.lemma
        if self.drill == NAME:
            return f"{self.form}: {'; '.join(self.said())}"
        if self.drill == GIVE:
            return f"{self.paradigm.form(self.tag)}: {self.wanted()} of {lemma}"
        return f"{lemma}: {self.table.title[:1].lower()}{self.table.title[1:]}"


def check(forms: Forms, p: Paradigm, tag: str, typed: str, accents: bool) -> Verdict:
    """A form that was typed, when this one was asked for. accents: whether they and the breathings count."""
    typed = nfc(" ".join(typed.split()).strip(" .,;·!?-"))
    if not typed:
        return Verdict(WRONG, "")
    if LANGUAGES[p.lang].beta_code and typed.isascii():
        typed = nfc(beta_to_unicode(typed))
    wanted = plain(tag, p.either_voice)

    def is_it(tags: set[str]) -> bool:
        return any(wanted & plain(t, p.either_voice) for t in tags)
    if is_it(forms.of(p, typed)):
        return Verdict(RIGHT, "That's right.")
    marked = LANGUAGES[p.lang].any_letters or has_accent(typed)         # (without accents, it finds them all: μου)
    if marked and is_it(forms.in_table(p, typed)):
        return Verdict(RIGHT, ALLOWED)
    if is_it(forms.of(p, typed, loose=True) | forms.in_table(p, typed, loose=True)):
        return (Verdict(NEARLY, "Right, but for the accents or breathings.") if accents
                else Verdict(RIGHT, "That's right (accents aside)."))
    if others := forms.of(p, typed, loose=not accents):
        its = say_all(others, p.either_voice)
        return Verdict(WRONG, f"That's the {its[0]}." if len(its) == 1 else f"That can be the {its[0]}, or the {its[1]}.")
    if len(typed) > 3 and any(slips(bare(typed), bare(f)) == 1 for f in p.forms[tag]):
        return Verdict(WRONG, "One letter off.")
    return Verdict(WRONG, "That isn't it.")


# ---------------------------------------------------------------- what you didn't know

class Missed(NamedTuple):
    """A question that wasn't known: Question.key, how often, and when last."""
    lang: str
    lemma: str
    pos: str
    what: str
    times: int
    at: float


class Misses:
    """What you didn't know in the drills, in cards.db. Changing it doesn't count as a change to your cards."""

    def __init__(self, store):
        self.db = store.db

    def of(self, lang: str, drill: str) -> list[Missed]:
        """Those of a drill, the longest ago first."""
        return [Missed(lang, *r) for r in self.db.execute(
            "SELECT lemma, pos, what, times, at FROM form_misses WHERE lang = ? AND drill = ? ORDER BY at", (lang, drill))]

    def add(self, q: Question, now: float | None = None):
        """A question wasn't known."""
        with self.db:
            self.db.execute("INSERT INTO form_misses(lang, drill, lemma, pos, what, at) VALUES (?, ?, ?, ?, ?, ?) ON "
                            "CONFLICT DO UPDATE SET times = times + 1, at = excluded.at",
                            (q.key[0], q.drill, *q.key[1:], time.time() if now is None else now))

    def known(self, q: Question):
        """It was known the first time it was asked: it needn't come back."""
        with self.db:
            self.db.execute("DELETE FROM form_misses WHERE lang = ? AND drill = ? AND lemma = ? AND pos = ? AND what = ?",
                            (q.key[0], q.drill, *q.key[1:]))


# ---------------------------------------------------------------- a round of questions

class Round:
    """Some questions, one after another, each till it's been known. They're put in as they're thought up (add), so there
    may be none yet to ask (`waiting`). size: how many, if it isn't one of the drills here (ui/scansion_page.py)."""

    def __init__(self, drill: str, misses: Misses | None = None, size: int = 0):
        self.drill, self.misses = drill, misses
        self.size = size or SIZE[drill]
        self.left: list[Question] = []
        self.there = 0                          # questions put in so far
        self.all_in = False                     # there are no more to come
        self.first = 0                          # known the first time
        self.missed: list[Question] = []
        self.answered = False

    @property
    def question(self) -> Question | None:
        """The one that's asked now."""
        return self.left[0] if self.left else None

    @property
    def waiting(self) -> bool:
        """Whether the next question is still being thought up."""
        return not self.left and not self.all_in

    @property
    def done(self) -> int:
        """How many have been known."""
        return self.there - len(self.left)

    def add(self, q: Question | None):
        """Put in a question, or with None, say that was the last one."""
        if q is not None:
            self.left.append(q)
            self.there += 1
        if q is None or self.there == self.size:
            self.all_in = True

    def answer(self, right: bool):
        """The question was answered, rightly or not. Only the first answer counts."""
        q = self.question
        if q is None or self.answered:
            return
        self.answered, self.right = True, right
        again = any(m is q for m in self.missed)
        if not right:
            if not again:
                self.missed.append(q)
            if self.misses:
                self.misses.add(q)
        elif not again:
            self.first += 1
            if self.misses:
                self.misses.known(q)

    def next(self):
        """Go on to the next one. One that wasn't known comes back, after some others."""
        if not self.answered:
            return
        q = self.left.pop(0)
        if not self.right:
            self.left.insert(min(BACK_AFTER, len(self.left)), q)
        self.answered = False


# ---------------------------------------------------------------- thinking them up

@functools.cache
def common(lang: str) -> tuple[str, ...]:
    """The headwords of a language's commonest words, in order: those of the deck the app comes with."""
    out: dict[str, None] = {}
    for path in shipped_decks.available().get(DECKS.get(lang, ""), []):
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                if not line.startswith(("#", "front\t")):
                    head, _ = LANGUAGES[lang].text.headword_from_card(line.split("\t")[0])
                    if head:
                        out[head] = None
    return tuple(out)


def words_known(store, vocab: Vocab, lang: str) -> list[str]:
    """The headwords of the words you know, by your cards."""
    out: dict[str, str] = {}
    headword = LANGUAGES[lang].text.headword_from_card
    for r in store.word_rows():
        unit = vocab.units.get(r["id"], "")
        key, form = parse_unit(unit) if unit else ("", None)
        if not key or form or vocab.level(unit) < KNOWN_FROM:
            continue
        for side in (r["front"], r["back"]):
            head = headword(side)[0] if side and lang_of(side) == lang else None
            if head and match_key(head) == key:
                out.setdefault(key, head)
                break
    return list(out.values())


@dataclass
class Maker:
    """Thinks up questions for a language. What it needs of the app is taken beforehand, so that it can work in the
    background: `vocab` is a sentences.snapshot(), `known` words_known(), `misses` those of the drill."""
    forms: Forms
    vocab: Vocab
    lang: str
    topics: frozenset[str]                      # none: all of them
    known: list[str]
    misses: list[Missed]
    sentences_path: str = ""
    rng: random.Random = field(default_factory=random.Random)
    stopped: Callable[[], bool] = lambda: False

    def questions(self, drill: str) -> Iterator[Question]:
        """Questions for a round: first some of those you didn't know before, then new ones."""
        size, made, used = SIZE[drill], 0, set()
        make = {NAME: self._names, GIVE: self._gives, TABLE: self._tables}[drill]
        for q in islice(self._before(drill), max(1, int(size * FROM_BEFORE))):
            used.add(q.paradigm.lemma)
            made += 1
            yield q
        for q in make(used):
            if made == size or self.stopped():
                return
            used.add(q.paradigm.lemma)
            made += 1
            yield q

    def wanted(self, p: Paradigm, tag: str) -> bool:
        """Whether a form is one of what's been chosen to practise."""
        return not self.topics or topic(p, tag) in self.topics

    def _before(self, drill: str) -> Iterator[Question]:
        for m in self.misses:
            if self.stopped():
                return
            pos = m.pos if len(m.pos) > 1 else ""
            p = self._paradigm(m.lemma, pos or m.pos)
            if p is None:
                continue
            q = None
            if drill == GIVE and m.what in p.sure:
                q = Question(GIVE, p, tag=m.what)
            elif drill == TABLE:
                table = next((t for t in p.tables() if t.title == m.what), None)
                q = Question(TABLE, p, table=table) if table else None
            elif drill == NAME:
                q = self._named(p, m.what, pos, self._listed(m))
            if q and any(self.wanted(p, t) for t in ([q.tag] if q.tag else q.table.tags() if q.table else q.can_be)):
                q.before = True
                yield q

    def _paradigm(self, lemma: str, pos: str) -> Paradigm | None:
        """pos: a text's (NOUN), or a tag's first letter."""
        if len(pos) == 1:
            pos = {"n": "NOUN", "a": "ADJ", "v": "VERB"}.get(pos, "PRON")
        return self.forms.paradigm(self.lang, lemma, pos)

    # -------------------------------------------------------- forms to name
    @functools.cached_property
    def _in_texts(self) -> list[sentences.Form]:
        """The forms in your texts."""
        return sentences.forms(self.sentences_path, self.vocab, self.lang) if self.sentences_path else []

    def _listed(self, m: Missed) -> sentences.Form | None:
        k = match_key(m.what)
        return next((f for f in self._in_texts if f.form == k and f.pos == m.pos and match_key(f.lemma) == match_key(m.lemma)),
                    None)

    def _named(self, p: Paradigm, form: str, pos: str = "", listed: sentences.Form | None = None) -> Question | None:
        """The question what a form is, unless the paradigm doesn't have it."""
        can_be = {t for t in self.forms.of(p, form) if t[CASE] != "l"}
        if not can_be:
            return None
        shown = next(f for t in sorted(can_be) for f in p.forms[t] if match_key(f) == match_key(form))
        also = {t for t in self.forms.in_table(p, form) if t[NUMBER] != "d" and t[CASE] != "l"}
        found = sentences.with_form(self.sentences_path, self.vocab, listed, self.rng) if listed else None
        return Question(NAME, p, shown, can_be, also, pos=pos, listed=listed, found=found)

    def _names(self, used: set[str]) -> Iterator[Question]:
        """Forms from the texts, of words you know, or of the commonest if you don't know many; then any forms."""
        its = [f for f in self._in_texts if f.pos in TAG_LETTERS and f.pos != "PROPN"]
        yours = [f for f in its if self.vocab.level(f.unit) >= KNOWN_FROM]
        if len({f.unit for f in yours}) < KNOWN_ENOUGH:
            often = {match_key(w) for w in common(self.lang)[:2 * COMMON]}
            yours += [f for f in its if match_key(f.lemma) in often and self.vocab.level(f.unit) < KNOWN_FROM]
        for some in (yours, its):
            some = list(some)
            self.rng.shuffle(some)
            for f in some[:MOST_TRIES * SIZE[NAME]]:
                if self.stopped():
                    return
                if f.lemma in used or not self._may_be(f):
                    continue
                p = self.forms.paradigm(self.lang, f.lemma, f.pos)
                q = self._named(p, f.form, f.pos, f) if p and p.lemma not in used else None
                if q and any(self.wanted(p, t) for t in q.can_be) and q.found:
                    used.add(f.lemma)
                    yield q
        for q in self._gives(used):                     # there are no texts, or not enough
            if named := self._named(q.paradigm, q.paradigm.form(q.tag)):
                yield named

    def _may_be(self, f: sentences.Form) -> bool:
        """Whether a form in a text could be one to ask about. (Not a headword itself, for the most part: that's easy. And
        a quick look in the table of forms says if it's of the topics chosen, before the whole word is made.)"""
        if match_key(f.lemma) == f.form and self.rng.random() < 0.9:
            return False
        if not self.topics:
            return True
        letters = TAG_LETTERS[f.pos]
        if not any(t in self.topics for x in letters for t in TOPICS_OF[x]):
            return False
        return letters != "v" or any(t[0] in "vt" and verb_topic(self.lang, t) in self.topics
                                     for _, t in self.forms.analyses(self.lang, f.form))

    # -------------------------------------------------------- forms to give
    def words(self) -> Iterator[str]:
        """The words to ask about, in no order: those you know, with the commonest if they're few; then the others."""
        rest = [w for w in common(self.lang) if w not in set(self.known)]
        some = list(self.known)
        if len(some) < KNOWN_ENOUGH:
            some, rest = some + rest[:COMMON], rest[COMMON:]
        while some:
            self.rng.shuffle(some)
            yield from some
            some, rest = rest[:COMMON], rest[COMMON:]

    def _paradigms(self, used: set[str]) -> Iterator[tuple[str, Paradigm]]:
        """(a topic, a word with forms of it), again and again, each topic as often as the others."""
        topics = [t for t in TOPICS if not self.topics or t in self.topics]
        words = {t: self.words() for t in topics}
        while topics and not self.stopped():
            t = self.rng.choice(topics)
            if p := self._next(t, words[t], used):
                yield t, p
            else:
                topics.remove(t)

    def _next(self, wanted: str, words: Iterable[str], used: set[str]) -> Paradigm | None:
        """The next of these words with forms of a topic, or None if there's none left."""
        letter = next(x for x, topics in TOPICS_OF.items() if wanted in topics)
        for w in words:
            if self.stopped():
                return None
            if w in used or not self.forms.usual(self.lang, w, letter):
                continue
            p = self._paradigm(w, letter)
            if p and p.lemma not in used and any(topic(p, t) == wanted for t in p.sure):
                used.add(w)
                return p
        return None

    def _gives(self, used: set[str]) -> Iterator[Question]:
        for wanted, p in self._paradigms(used):
            tables = [(t, its) for t in p.tables() if (its := [x for x in t.tags() if x in p.sure and topic(p, x) == wanted and
                                                               x != self._headword(p)])]
            if tables:
                table, its = self.rng.choices(tables, [self._weight(t) for t, _ in tables])[0]
                yield Question(GIVE, p, tag=self.rng.choice(its))

    @staticmethod
    def _headword(p: Paradigm) -> str:
        """What the headword is: not to be asked for."""
        k = match_key(p.lemma)
        return next((t for t in sorted(p.forms) if match_key(p.form(t)) == k), "")

    @staticmethod
    def _weight(t: Table) -> float:
        """How often to choose from a table, next to the word's others: a verb has one of infinitives, but one for each
        number of each participle."""
        tag = t.tags()[0]
        often = RARELY.get(tag[TENSE], 1.0) if tag[0] in "vt" else 1.0
        return often * (0.15 if tag[0] == "t" else 1.0)

    # -------------------------------------------------------- tables to fill in
    def _tables(self, used: set[str]) -> Iterator[Question]:
        for wanted, p in self._paradigms(used):
            tables = [t for t in p.tables() if topic(p, t.tags()[0]) == wanted and to_fill_in(p, t)]
            if tables:
                yield Question(TABLE, p, table=self.rng.choices(tables, [self._weight(t) for t in tables])[0])


def to_ask(p: Paradigm, table: Table) -> list[str]:
    """The cells of a table to fill in: those that are sure. (The others are shown.)"""
    return [t for t in table.tags() if t in p.sure]


def to_fill_in(p: Paradigm, table: Table) -> bool:
    """Whether a table is one to fill in: with several forms, nearly all of them sure."""
    cells = [t for t in table.tags() if t[CASE] != "v"]
    return len(cells) > 2 and len(to_ask(p, table)) >= FULL * len(cells)


def names_of(row: Row) -> list[tuple[str, str]]:
    """(its letter, its name) for each thing there is to choose in a row."""
    return [(x, NAMES[row.slot][x]) for x in row.letters]


TITLES = {PERSON: "Person", NUMBER: "Number", TENSE: "Tense", MOOD: "What it is", VOICE: "Voice", GENDER: "Gender",
          CASE: "Case"}
