"""Whole sentences from your texts, and how many words in each are new to you: what the Practice page's Sentences tab
gives you to read, and where a card finds a sentence to be shown in.

cut() divides a text into its sentences and says which are whole. They're listed in sentences.db, in the data folder,
with the words of each: a list made from library.db, that can be deleted and is made again. Sentences keeps it up to
date in the background. What you know isn't in it: readable() and with_word() work that out when they're asked, from
your cards as they are then (a snapshot of Vocab).

A sentence is whole when it starts where the last one ended, ends with a full stop or its like, has a verb, and has
none of the marks editors put where the text is damaged or doubtful."""
from __future__ import annotations

import bisect
import copy
import functools
import json
import os
import random
import re
import sqlite3
import threading
from array import array
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import NamedTuple

from scriptorium.core.vocab import KNOWN_FROM, Vocab, parse_unit
from scriptorium.lang.languages import LANGUAGES, bare, lang_of, lang_of_urn, match_key
from scriptorium.texts.library import NOT_WORDS
from scriptorium.texts.quotes import Quote, excerpt

FILE = "sentences.db"
FORMAT = "3"                    # change it when cut() or the tables do, and the list is made again
SHORTEST, LONGEST = 3, 30       # words in a sentence
MOST_NEW = 3                    # new words in one: more isn't for reading
FEW = 20                        # with fewer sentences than this to choose from, you're running short of them
LOOK_AT = 300                   # sentences with a word in them that with_word() chooses from
CHOOSE_FROM = 40                # and with_form(), which needs just one

CLOSING = "”’»\"')\\]"
MARKS = re.compile(r"[\[\]<>{}†‡*…=|\d]|\.\s*\.")
PAIRS = {"“": "”", "‘": "’", "«": "»", "(": ")"}


class Rules(NamedTuple):
    """How a language's printed texts end their sentences: the marks that do, the words after a question or a quotation
    that go on with the same sentence (“Quid?” inquit), and which words before a full stop are only cut short (M.)."""
    marks: str
    says: frozenset[str]
    cut_short: Callable[[str], bool]


# (what's cut short that isn't one letter, or without a vowel)
_LATIN_SHORT = frozenset("Ap App Aug Cal Coss Dec Febr Ian Id Iul Iun Kal Mai Mam Mart Non Nov Oct Opet Quint Sept "
                         "Ser Sex Sext Tib".split())


def _latin_cut_short(word: str) -> bool:
    return (len(word) == 1 or word in _LATIN_SHORT or LANGUAGES["la"].text.numeral(word) is not None
            or not re.search(r"[aeiouyāēīōūȳæœ]", word.lower()))


RULES = {
    "grc": Rules(".;\u037e!?", frozenset(("εφη", "εφην", "εφασαν", "η", "ην", "φησι", "φησιν", "φημι")),
                 lambda word: False),
    "la": Rules(".?!", frozenset(("inquit", "inquam", "inquis", "inquiunt", "ait")), _latin_cut_short),
}


@functools.cache
def _ends(lang: str) -> re.Pattern:
    """What can end a sentence in a language: its marks, with what closes a quotation or a bracket after them."""
    return re.compile(rf"[{RULES[lang].marks}]+[{CLOSING}]*(?=[^\W\d_]|\s|$|[“‘«—-])")


class Cut(NamedTuple):
    """A sentence of a text: from (a passage's seq, letter in it) to (seq, the letter after its last), its words, as the
    library's tokens but by where they are in `text`, and whether it's whole."""
    start: tuple[int, int]
    end: tuple[int, int]
    text: str
    words: list
    whole: bool


class _Run(NamedTuple):
    """Lines or paragraphs that follow each other with nothing between, as one text: where each starts in it."""
    text: str
    starts: list[int]
    seqs: list[int]
    words: list                     # (start, end, lemma id, morph id), the places in `text`


def _runs(passages) -> Iterator[_Run]:
    here: list = []

    def run():
        starts, words, parts, at = [], [], [], 0
        for _, _, _, line, toks in here:
            starts.append(at)
            words += [(a + at, b + at, lid, mid) for a, b, lid, mid in toks]
            parts.append(line)
            at += len(line) + 1
        return _Run(" ".join(parts), starts, [p[0] for p in here], words)

    for p in passages:
        if p[2] in ("p", "l"):
            here.append(p)
        elif here:
            yield run()
            here.clear()
    if here:
        yield run()


def _next_letter(text: str, at: int) -> str:
    return next((c for c in text[at:at + 30] if c.isalpha()), "")


def capitals_begin(texts: list[str], lang: str) -> bool:
    """Whether a text, in these pieces, begins its sentences with a capital. Many Greek ones, and some Latin, don't."""
    after = [c for text in texts for m in _ends(lang).finditer(text) if (c := _next_letter(text, m.end()))]
    return bool(after) and sum(c.isupper() for c in after) > 0.7 * len(after)


def _goes_on(text: str, m: re.Match, rules: Rules, capitals: bool) -> bool:
    """Whether a mark that ends sentences doesn't end one here."""
    stop = text[m.start()] == "."
    if stop and text[m.start() + 1:m.end()] in ("", "]"):           # (M. [et P.] M. Pisone consulibus)
        word = re.search(r"[^\W\d_]+$", text[max(0, m.start() - 16):m.start()])
        if word and rules.cut_short(word.group()):
            return True
    after = _next_letter(text, m.end())
    if capitals and after.islower():
        return True
    if not stop or m.end() - m.start() > 1:
        word = re.match(r"[^\w]*([^\W\d_]+)", text[m.end():m.end() + 30])
        return bool(word) and bare(word.group(1)) in rules.says
    return False


def ends_in(text: str, lang: str, capitals: bool) -> list[int]:
    """Where the sentences of a piece of text end: the place after each one's last mark. capitals: what capitals_begin()
    says of the text it's from."""
    rules = RULES[lang]
    return [m.end() for m in _ends(lang).finditer(text) if not _goes_on(text, m, rules, capitals)]


def _without_loose_marks(text: str, a: int, b: int) -> tuple[int, int]:
    """A sentence's ends, without a quotation mark whose other one is outside it."""
    for mark, other in PAIRS.items():
        if mark == "(":
            continue
        if text[a] == mark and other not in text[a:b]:
            a += 1
        elif text[b - 1] == other and mark not in text[a:b] and (other != "’" or not text[b - 2].isalpha()):
            b -= 1
    for mark in "\"'":
        if text[a] == mark and text.count(mark, a, b) % 2:
            a += 1
        elif text[b - 1] == mark and text.count(mark, a, b) % 2:
            b -= 1
    return a, b


def cut(passages, lang: str) -> Iterator[Cut]:
    """A text's sentences, in order: passages as Library.passages() gives them. In verse they run over from line to
    line, and in prose from paragraph to paragraph, but not past a heading or into another speaker's words."""
    runs = list(_runs(passages))
    capitals = capitals_begin([r.text for r in runs], lang)
    for run in runs:
        text, k, done = run.text, 0, 0

        def place(at: int) -> tuple[int, int]:
            i = bisect.bisect_right(run.starts, at) - 1
            return run.seqs[i], at - run.starts[i]

        for end in ends_in(text, lang, capitals):
            a = done + len(text[done:end]) - len(text[done:end].lstrip(" —-\n\t"))
            words = []
            while k < len(run.words) and run.words[k][0] < end:
                words.append(run.words[k])
                k += 1
            if words:
                a, b = _without_loose_marks(text, a, end)
                its = text[a:b]
                whole = (not MARKS.search(its) and all(its.count(x) == its.count(y) for x, y in ("()", "“”", "«»"))
                         and not (capitals and _next_letter(text, a).islower()))
                (i, x), (j, y) = place(a), place(b - 1)
                yield Cut((i, x), (j, y + 1), its, [(s - a, e - a, *ids) for s, e, *ids in words], whole)
            done = end


def _finite(feats: str) -> bool:
    return "VerbForm=Fin" in feats or ("Mood=" in feats and "VerbForm=" not in feats)


def whole_sentences(passages, lang: str, lemmas: dict, morphs: dict) -> Iterator[tuple[Cut, list[tuple]]]:
    """The whole sentences of a text that are neither very short nor very long, each with its words: (headword, its key,
    part of speech, the form's key). Numbers in letters (XV) aren't among them."""
    numeral = LANGUAGES[lang].text.numeral
    found, verbs = [], False
    for c in cut(passages, lang):
        verb = any(_finite(morphs.get(mid, ("", ""))[1]) for _, _, _, mid in c.words)
        verbs = verbs or verb
        if c.whole:
            found.append((c, verb))
    for c, verb in found:
        if verbs and not verb:                  # (a text read without a model may not say which forms are finite)
            continue
        words = []
        for a, b, lid, mid in c.words:
            lemma, key, lpos = lemmas.get(lid, ("", "", ""))
            pos = morphs.get(mid, ("", ""))[0] or lpos
            form = c.text[a:b]
            if pos in NOT_WORDS or numeral(form) is not None and (len(form) > 1 or pos == "NUM"):
                continue
            words.append((lemma, key, pos, match_key(form)))
        if SHORTEST <= len(words) <= LONGEST:
            yield c, words


# ---------------------------------------------------------------- the list

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS texts(urn TEXT PRIMARY KEY, stamp TEXT);
CREATE TABLE IF NOT EXISTS words(id INTEGER PRIMARY KEY, lemma TEXT, key TEXT, pos TEXT, form TEXT,
                                 UNIQUE(lemma, pos, form));
CREATE INDEX IF NOT EXISTS words_key ON words(key);
CREATE TABLE IF NOT EXISTS sentences(id INTEGER PRIMARY KEY, urn TEXT, lang TEXT, verse INTEGER, seq INTEGER,
at INTEGER,
                                     seq2 INTEGER, at2 INTEGER, n INTEGER, words BLOB);
CREATE INDEX IF NOT EXISTS sentences_urn ON sentences(urn);
CREATE TABLE IF NOT EXISTS uses(word INTEGER, sentence INTEGER, PRIMARY KEY(word, sentence)) WITHOUT ROWID;
"""
TRIES = 3                                               # at bringing the list up to date, if something's in the way
COLUMNS = "id, urn, verse, seq, at, seq2, at2, n, words"


@dataclass(slots=True)
class Found:
    """A sentence on the list: where it is, (a passage's seq, letter in it) to (seq, the letter after its last), how
    many words it has, and those of them that are new to you, as Vocab counts words."""
    id: int
    urn: str
    verse: bool
    start: tuple[int, int]
    end: tuple[int, int]
    n: int
    new: tuple[str, ...]


def reading(path: str) -> sqlite3.Connection | None:
    """Open the list to read it. None if it isn't made yet, or has to be made again. (Only update() does that. If whoever
    reads it began it too, the two could be in each other's way, and there'd be no list.)"""
    if not os.path.exists(path):
        return None
    db = sqlite3.connect(path, timeout=15)
    try:
        db.execute("PRAGMA query_only = 1")
        db.execute("BEGIN")                             # (all of it as it is now, whatever is added meanwhile)
        if db.execute("SELECT value FROM meta WHERE key = 'format'").fetchone() == (FORMAT,):
            return db
    except sqlite3.OperationalError as e:
        if "no such table" not in str(e):
            db.close()
            raise
    except sqlite3.DatabaseError:                       # (it's damaged)
        pass
    db.close()
    return None


def connect(path: str) -> sqlite3.Connection:
    """Open the list to change it. One made by another version, or that can't be read, is started again: it's all in
    library.db."""
    for last in (False, True):
        db = sqlite3.connect(path, timeout=15)
        try:
            db.execute("PRAGMA journal_mode = WAL")
            db.execute("PRAGMA synchronous = NORMAL")
            has = db.execute("SELECT 1 FROM sqlite_master WHERE name = 'meta'").fetchone()
            made_by = has and db.execute("SELECT value FROM meta WHERE key = 'format'").fetchone()
            if has and (made_by or ("",))[0] != FORMAT:
                with db:
                    for table in ("uses", "sentences", "words", "texts", "meta"):
                        db.execute(f"DROP TABLE IF EXISTS {table}")
            db.executescript(SCHEMA)
            with db:
                db.execute("INSERT OR REPLACE INTO meta VALUES ('format', ?)", (FORMAT,))
            return db
        except sqlite3.OperationalError:
            db.close()
            raise
        except sqlite3.DatabaseError:
            db.close()
            if last:
                raise
            for end in ("", "-wal", "-shm"):
                if os.path.exists(path + end):
                    os.remove(path + end)
    raise AssertionError


def _stamps(library: sqlite3.Connection) -> dict[str, str]:
    """{urn: what its sentences depend on}: when and how each text of the library was read."""
    version = library.execute("PRAGMA user_version").fetchone()[0]
    return {urn: f"{version}|{when}|{engine}|{parser}" for urn, when, engine, parser in
            library.execute("SELECT urn, imported, engine, parser FROM works")}


def update(path: str, library_path: str, stop: threading.Event | None = None,
           progress: Callable[[int, int], None] = lambda done, of: None) -> int:
    """Bring the list up to date with the library: texts that were imported, or imported again, are gone through, and
    those that were removed are taken off. How many texts there were to do."""
    if not os.path.exists(library_path):
        return 0
    library = sqlite3.connect(library_path, timeout=15)
    db = connect(path)
    try:
        library.execute("PRAGMA query_only = 1")
        now, had = _stamps(library), dict(db.execute("SELECT urn, stamp FROM texts"))
        gone = [u for u in had if u not in now]
        todo = [u for u in now if had.get(u) != now[u]]
        for urn in gone:
            with db:
                _take_off(db, urn)
        if not todo:
            return len(gone)
        lemmas = {i: (l, k, p or "") for i, l, k, p in library.execute("SELECT id, lemma, key, pos FROM lemmas")}
        morphs = {i: (p or "", f or "") for i, p, f in library.execute("SELECT id, pos, feats FROM morphs")}
        ids = {(l, p, f): i for i, l, p, f in db.execute("SELECT id, lemma, pos, form FROM words")}
        for k, urn in enumerate(todo):
            if stop is not None and stop.is_set():
                break
            progress(k, len(todo))
            passages = [(seq, cite or "", kind, text, json.loads(toks)) for seq, cite, kind, text, toks in library.execute(
                "SELECT seq, cite, kind, text, toks FROM passages WHERE urn = ? ORDER BY seq", (urn,))]
            kinds = {p[0]: p[2] for p in passages}
            lang = lang_of_urn(urn)
            with db:
                _take_off(db, urn)
                for c, words in whole_sentences(passages, lang, lemmas, morphs):
                    its = array("I")
                    for lemma, key, pos, form in words:
                        w = ids.get((lemma, pos, form))
                        if w is None:
                            w = ids[lemma, pos, form] = db.execute(
                                "INSERT INTO words(lemma, key, pos, form) VALUES (?, ?, ?, ?)",
                                (lemma, key, pos, form)).lastrowid
                        its.append(w)
                    row = db.execute("INSERT INTO sentences(urn, lang, verse, seq, at, seq2, at2, n, words) "
                                     "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                     (urn, lang, kinds[c.start[0]] == "l", *c.start, *c.end, len(words), its.tobytes()))
                    db.executemany("INSERT INTO uses VALUES (?, ?)", [(w, row.lastrowid) for w in set(its)])
                db.execute("INSERT OR REPLACE INTO texts VALUES (?, ?)", (urn, now[urn]))
        return len(gone) + len(todo)
    finally:
        library.close()
        db.close()


def _take_off(db: sqlite3.Connection, urn: str):
    """Take a text's sentences off the list."""
    db.execute("DELETE FROM uses WHERE sentence IN (SELECT id FROM sentences WHERE urn = ?)", (urn,))
    db.execute("DELETE FROM sentences WHERE urn = ?", (urn,))
    db.execute("DELETE FROM texts WHERE urn = ?", (urn,))


# ---------------------------------------------------------------- what's new in them

def snapshot(vocab: Vocab) -> Vocab:
    """What you know just now, to be read in the background: Vocab makes everything new when your cards change, and
    leaves what this has as it was."""
    vocab.refresh()
    for lang in LANGUAGES:
        vocab.lexicon.part(lang).known("")          # (it reads its headwords the first time)
    return copy.copy(vocab)


def _unit(vocab: Vocab, lemma: str, key: str, pos: str, form: str) -> str | None:
    """The word this counts as; "" for a name, which doesn't count, or None if no dictionary has its headword."""
    lemma, key, pos, how = vocab.resolve(lemma, key, pos, form)
    kind = vocab.kind(lemma, pos, bool(how))
    if kind == "word" and key:
        return vocab.unit_for(key, form)
    return None if kind in ("unrec", "word") else ""


def _new_words(db: sqlite3.Connection, vocab: Vocab, ids: set[int] | None = None) -> dict[int, str | None]:
    """{a word's number on the list: "" if you know it, or it doesn't count; the word it is if it's new to you; None if
    it can't be told}. ids: just these."""
    if ids is None:
        rows = db.execute("SELECT id, lemma, key, pos, form FROM words")
    else:
        rows = (r for i in ids for r in db.execute("SELECT id, lemma, key, pos, form FROM words WHERE id = ?", (i,)))
    out = {}
    for i, lemma, key, pos, form in rows:
        unit = _unit(vocab, lemma, key, pos, form)
        out[i] = "" if unit and vocab.level(unit) >= KNOWN_FROM else unit
    return out


def _new_in(words: bytes, new: dict[int, str | None], most: int) -> tuple[str, ...] | None:
    """The words of a sentence that are new to you, in order; None if there are more than `most`, or it has a word that
    nothing can be said of."""
    out: list[str] = []
    for w in array("I", words):
        unit = new[w]
        if unit is None:
            return None
        if unit and unit not in out:
            if len(out) == most:
                return None
            out.append(unit)
    return tuple(out)


def _found(row, new: tuple[str, ...]) -> Found:
    i, urn, verse, seq, at, seq2, at2, n, _ = row
    return Found(i, urn, bool(verse), (seq, at), (seq2, at2), n, new)


def readable(path: str, vocab: Vocab, lang: str, most: int = MOST_NEW) -> list[Found]:
    """The sentences in a language with at most this many words that are new to you, in no order. One that's word for
    word like another is there once. vocab: a snapshot(), as this is for the background."""
    db = reading(path)
    if db is None:
        return []
    try:
        new, seen, out = _new_words(db, vocab), set(), []
        for row in db.execute(f"SELECT {COLUMNS} FROM sentences WHERE lang = ?", (lang,)):
            its = _new_in(row[-1], new, most)
            if its is not None and row[-1] not in seen:
                seen.add(row[-1])
                out.append(_found(row, its))
        return out
    finally:
        db.close()


def with_word(path: str, vocab: Vocab, unit: str, limit: int = 40, rng=random) -> list[Found]:
    """Sentences with a word in it, those with the fewest others that are new to you first, and the shorter ones first
    among those. Quick enough to be asked while you wait."""
    key, _ = parse_unit(unit)
    db = reading(path) if key else None
    if db is None:
        return []
    try:
        where = [("key = ?", (key,))] + [("key = ? AND form = ?", (was, form)) for (form, was), (lemma, _) in
                                         vocab.fixes.items() if match_key(lemma) == key]
        ids = {r[0] for cond, args in where for r in db.execute(
            f"SELECT id, lemma, key, pos, form FROM words WHERE {cond}", args) if _unit(vocab, *r[1:]) == unit}
        if not ids:
            return []
        rows = db.execute(f"SELECT {COLUMNS} FROM sentences WHERE id IN (SELECT sentence FROM uses WHERE word IN "
                          f"({','.join(map(str, ids))}))").fetchall()
        if len(rows) > LOOK_AT:
            rows = rng.sample(rows, LOOK_AT)
        new = _new_words(db, vocab, {w for r in rows for w in array("I", r[-1])})
        out, seen = [], set()
        for row in rows:
            its = _new_in(row[-1], new, LONGEST)
            if its is not None and row[-1] not in seen:
                seen.add(row[-1])
                out.append(_found(row, tuple(u for u in its if u != unit)))
        out.sort(key=lambda f: (len(f.new), f.n))
        return out[:limit]
    finally:
        db.close()


class Form(NamedTuple):
    """A form your texts have: its number on the list, the headword the text gives it, that headword with your fixes, its
    part of speech, its key, and the word it counts as."""
    id: int
    listed: str
    lemma: str
    pos: str
    form: str
    unit: str


def forms(path: str, vocab: Vocab, lang: str) -> list[Form]:
    """Every form of a language's words in the whole sentences of your texts, in no order: for the background."""
    db, out = reading(path), []
    if db is None:
        return []
    try:
        for i, listed, key, pos, form in db.execute("SELECT id, lemma, key, pos, form FROM words"):
            if lang_of(listed) == lang and (unit := _unit(vocab, listed, key, pos, form)):
                lemma, _, pos, _ = vocab.resolve(listed, key, pos, form)
                out.append(Form(i, listed, lemma, pos, form, unit))
        return out
    finally:
        db.close()


def with_form(path: str, vocab: Vocab, form: Form, rng=random) -> Found | None:
    """A sentence with this form in it, one of those with the fewest words that are new to you."""
    db = reading(path)
    if db is None:
        return None
    try:
        rows = db.execute(f"SELECT {COLUMNS} FROM sentences WHERE id IN (SELECT sentence FROM uses WHERE word = ?) "
                          "LIMIT ?", (form.id, LOOK_AT)).fetchall()
        if len(rows) > CHOOSE_FROM:
            rows = rng.sample(rows, CHOOSE_FROM)
        new = _new_words(db, vocab, {w for r in rows for w in array("I", r[-1])})
        found = [_found(row, its) for row in rows if (its := _new_in(row[-1], new, LONGEST)) is not None]
        fewest = min((len(f.new) for f in found), default=0)
        best = [f for f in found if len(f.new) == fewest]
        return rng.choice(best) if best else None
    finally:
        db.close()


def as_quote(found: Found, library) -> Quote | None:
    """A sentence as a quote would be saved, so that its words can be shown and clicked as a quote's are. Its number is
    the sentence's, below 0. None if its text isn't as it was when the list was made."""
    (i, a), (j, b) = found.start, found.end
    work, passages = library.work(found.urn), library.passages(found.urn, (i, j))
    if work is None or [p[0] for p in passages] != list(range(i, j + 1)):
        return None
    lemmas = library.lemmas()
    words = [(k, tok[0], tok[1], lemmas.get(tok[2], ("",))[0]) for k, p in enumerate(passages) for tok in p[4]
             if (k or tok[0] >= a) and (k < j - i or tok[1] <= b)]
    if not words:
        return None
    part = excerpt(passages, library.sections(found.urn), (0, a), (j - i, b), words)
    return Quote(-found.id, found.urn, {k: work.get(k) or "" for k in ("author", "title", "author_grc", "title_grc")},
                 part.cite, part.verse, part.text, part.words, part.start, part.end, part.opening, 0.0)


class Where(NamedTuple):
    """Where a form is: from which letter to which of a sentence, as as_quote() makes it; the passage it's in (its seq) and
    the letter it starts at there; and its parse."""
    start: int
    end: int
    seq: int
    at: int
    feats: str


def form_in(found: Found, quote: Quote, vocab: Vocab, form: Form) -> Where | None:
    """Where a form is in a sentence, the first time if it's there twice. quote: what as_quote() made of it."""
    def is_it(text: str, headword: str) -> bool:
        return headword == form.listed and match_key(text) == form.form
    here = next(((a, b) for a, b, headword in quote.words if is_it(quote.text[a:b], headword)), None)
    if here is None:
        return None
    parsed = vocab.parsed(lang_of(form.listed))
    for seq, _, _, text, toks in vocab.library.passages(found.urn, (found.start[0], found.end[0])):
        for a, b, lid, mid in toks:
            if (seq, a) >= found.start and is_it(text[a:b], parsed.lemmas.get(lid, ("",))[0]):
                return Where(*here, seq, a, parsed.word(text[a:b], lid, mid, found.urn, seq, a).feats)
    return None


def places_of(unit: str, quote: Quote, vocab: Vocab) -> tuple[tuple[int, int], ...]:
    """Where a word is in a sentence: (start, end) in it, for each time."""
    lemmas, known = vocab.library.lemmas(), vocab.library.lemma_keys()
    out = []
    for a, b, headword in quote.words:
        key = match_key(headword)
        pos = lemmas[known[key]][2] if key in known else ""
        if _unit(vocab, headword, key, pos, quote.text[a:b]) == unit:
            out.append((a, b))
    return tuple(out)


class Sentences:
    """The app's list of sentences: `path` is where it is. bring_up_to_date() starts going through the texts that aren't
    on it yet, in the background; while it does, `busy` is true and `done` of `total` texts are finished. `version` goes
    up when it has finished."""

    def __init__(self, folder: str, library_path: str):
        self.path, self.library_path = os.path.join(folder, FILE), library_path
        self.done = self.total = self.version = 0
        self.error = ""
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._again = False
        self._seen: object = None

    @property
    def busy(self) -> bool:
        """Whether it's going through your texts now."""
        return self._thread is not None and self._thread.is_alive()

    def bring_up_to_date(self, stamp: object = None):
        """Go through what's new in the library, unless it's as it was the last time (stamp: Library.stamp)."""
        if stamp is not None and stamp == self._seen:
            return
        self._seen = stamp
        if self.busy:
            self._again = True
            return
        self.done = self.total = 0
        self._thread = threading.Thread(target=self._work, daemon=True, name="sentences")
        self._thread.start()

    def _work(self):
        tries = 0
        while True:
            self._again = False
            try:
                update(self.path, self.library_path, self._stop, self._progress)
                self.error = ""
            except (sqlite3.Error, OSError) as e:       # (a full disk, or a folder that can't be written to)
                tries += 1
                if tries < TRIES and not self._stop.wait(tries / 2):
                    continue
                self.error, self._seen = str(e), None   # (it's tried again when a page next asks)
            self.version += 1
            if not self._again or self._stop.is_set():
                return

    def _progress(self, done: int, of: int):
        self.done, self.total = done, of

    def close(self):
        """Stop, at the end of the text it's at."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
