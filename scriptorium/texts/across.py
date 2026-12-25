"""From Greek to Latin and back: two dictionaries of the app's own, which say of every pair of words how it's known.

They come with the program, in one file (resources/greek_latin/across.db; the README there says how it was made, and
maintenance/build_greek_latin.py makes it). A pair can be the usual one, chosen by hand for the commonest words; one that
a dictionary states; one word taken from the other language; two words of one origin; or one that translators used,
counted in the Greek and the Latin Bible. All the rest are guesses from the words' English, and are called that wherever
they're shown.

The file has the Bible too, with the words that go together, for the window that shows every way a word was put
(ui/translators_window.py)."""
from __future__ import annotations

import json
import lzma
import os
import re
import sqlite3
from functools import lru_cache
from itertools import accumulate
from typing import NamedTuple

from scriptorium import paths
from scriptorium.lang.languages import bare, lang_of, match_key
from scriptorium.lang.shared import Shared
from scriptorium.texts.dictionaries import Dictionaries

PATH = os.path.join(paths.RESOURCES, "greek_latin", "across.db")
VERSION = 1
FIRST_ID = 20_000_000           # these dictionaries' entries are numbered from here
IN_A_BOOK = 10_000              # a verse's number is its book's times this, and its place there
# how a pair is known
USUAL, STATED, FROM_GREEK, FROM_LATIN, KIN, BIBLE, GUESS = (1 << n for n in range(7))
SURE = USUAL | STATED | FROM_GREEK | FROM_LATIN | BIBLE
NAMES = {USUAL: "usual", STATED: "stated", FROM_GREEK: "from Greek", FROM_LATIN: "from Latin", KIN: "kin", BIBLE: "Bible",
         GUESS: "guess"}
SCHEMA = f"""
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE words (id INTEGER PRIMARY KEY, lang TEXT NOT NULL, key TEXT NOT NULL, bare TEXT NOT NULL, head TEXT NOT NULL,
                    about TEXT, gloss TEXT, note TEXT, phrases TEXT, greek INTEGER, hebrew INTEGER);
CREATE TABLE pairs (g INTEGER NOT NULL, l INTEGER NOT NULL, how INTEGER NOT NULL, said TEXT, greek INTEGER, hebrew INTEGER,
                    worth_g REAL, worth_l REAL, places BLOB);
CREATE TABLE books (id INTEGER PRIMARY KEY, book TEXT, "by" TEXT, cites BLOB, greek BLOB, latin BLOB, links BLOB);
CREATE INDEX words_key ON words(key);
CREATE INDEX words_bare ON words(bare);
CREATE INDEX pairs_g ON pairs(g);
CREATE INDEX pairs_l ON pairs(l);
CREATE VIEW entries AS SELECT id + {FIRST_ID} AS id, CASE lang WHEN 'grc' THEN 'gl' ELSE 'lg' END AS dict, head,
NULL AS hom, key,
                              bare, about AS forms, gloss FROM words;
"""
SAME = {"a": "ab", "abs": "ab", "e": "ex", "ec": "ex"}          # Latin words that are another one, before some letters


class Side(NamedTuple):
    """What's different between going from Greek and going from Latin. dictionary, name: the dictionary's short name, and
    what it's called in a row of dictionaries of its own language. other: the language it goes to. mine, theirs: the
    columns of a pair. bold, plain: the styles that language's words are in. taken: the mark of a word it took over from
    this one, and what's said of one; given: the mark of a word that this one took from it, and what's said of that. over:
    the heading for the first kind. spells: whether a pair may say how the other language's word is spelled. here: where
    it keeps that word's own meaning."""
    dictionary: str
    name: str
    other: str
    mine: str
    theirs: str
    bold: str
    plain: str
    taken: tuple[int, str]
    given: tuple[int, str]
    over: str
    spells: bool
    here: str


SIDES = {"grc": Side("gl", "Latin", "la", "g", "l", "lab", "la", (FROM_GREEK, "Latin took it from Greek"),
                     (FROM_LATIN, "the Latin word it comes from"), "Latin also took the word over", True, "gl"),
         "la": Side("lg", "Greek", "grc", "l", "g", "gb", "g", (FROM_LATIN, "Greek took it from Latin"),
                    (FROM_GREEK, "the Greek word it comes from"), "Greek also took the word over", False, "gg")}
STATED_BY = {"ml": "Middle Liddell", "lsj": "LSJ", "lewis": "Lewis", "ls": "Lewis & Short"}
MOST, MOST_GUESSED = 14, 5      # words shown in an entry
WORD = re.compile(r"[^\W\d_]+")


class Word(NamedTuple):
    """A word of these dictionaries. about: its endings and gender. phrases: Latin or Greek for it that's more than one
    word, or a form, as (its place among the rest, itself). greek: how often it's in the books of the Bible that were put
    into Latin from the Greek; hebrew: and in those that both languages have from the Hebrew."""
    id: int
    lang: str
    key: str
    head: str
    about: str
    gloss: str
    note: str
    phrases: list
    greek: int
    hebrew: int


class Link(NamedTuple):
    """A word of the other language for one. how: how it's known, by the marks above. said: {a dictionary that puts the
    two together: the English it says it of, or ""; "as": the Latin word as it's spelled here, where another word is
    spelled the same but for its long vowels (fūror, "steal", for κλέπτω); "gl" and "gg": what the Latin and the Greek
    word mean here, where there are two of the same letters}. greek, hebrew: how often it stands for it in the Bible (see
    Word)."""
    word: Word
    how: int
    said: dict
    greek: int
    hebrew: int

    @property
    def spelled(self) -> str:
        """The word as it's written in this pair."""
        return self.said.get("as") or self.word.head if not SIDES[self.word.lang].spells else self.word.head


class Verse(NamedTuple):
    """A verse of the Bible in both languages. book: by eBible's name for it ("JOH"). cite: "1.1". pairs: where the words
    that go together start, as (in the Greek, in the Latin). by: "grc" if the Latin was put from the Greek."""
    book: str
    cite: str
    by: str
    greek: str
    latin: str
    pairs: list


def names(how: int) -> str:
    """How a pair is known, in words: "usual, Bible"."""
    return ", ".join(name for mark, name in NAMES.items() if how & mark)


def pack(places: list[tuple[int, int, int]]) -> bytes:
    """[(a verse's number, where a word starts in its Greek, and in its Latin)], as the file has them: seven bytes each."""
    return b"".join(n.to_bytes(3, "big") + g.to_bytes(2, "big") + l.to_bytes(2, "big") for n, g, l in places)


def unpack(places: bytes) -> list[tuple[int, int, int]]:
    """What pack() was given."""
    return [(int.from_bytes(places[k:k + 3], "big"), int.from_bytes(places[k + 3:k + 5], "big"),
             int.from_bytes(places[k + 5:k + 7], "big")) for k in range(0, len(places or b""), 7)]


FILTERS = [{"id": lzma.FILTER_LZMA2, "preset": 9 | lzma.PRESET_EXTREME}]


def squeeze(lines: list[str]) -> bytes:
    """Lines of text as the file has them."""
    return lzma.compress("\n".join(lines).encode(), format=lzma.FORMAT_RAW, filters=FILTERS)


def unsqueeze(squeezed: bytes) -> list[str]:
    """What squeeze() was given."""
    return lzma.decompress(squeezed, format=lzma.FORMAT_RAW, filters=FILTERS).decode().split("\n")


def steps(places: list[int]) -> str:
    """Where words start, as how far each is from the last."""
    return " ".join(str(b - a) for a, b in zip([0, *places], places))


class Across:
    """The file, opened to be read. Without it there's nothing in it."""

    def __init__(self, path: str = PATH):
        self.path = path
        self.db = None
        if os.path.exists(path):
            # (it's never written, and may be where nothing can be: beside the program)
            uri = path.replace(os.sep, "/").replace("%", "%25").replace("?", "%3f").replace("#", "%23")
            self.db = Shared(sqlite3.connect(f"file:{'' if uri.startswith('/') else '/'}{uri}?mode=ro&immutable=1", uri=True,
                                             check_same_thread=False))

    def close(self):
        """Close the file."""
        if self.db is not None:
            self.db.close()
            self.db = None

    COLUMNS = "id, lang, key, head, about, gloss, note, phrases, greek, hebrew"

    @staticmethod
    def _word(row) -> Word:
        return Word(*row[:7], json.loads(row[7]) if row[7] else [], *row[8:10])

    def word(self, text: str) -> Word | None:
        """A headword, as it's spelled in either language: accents and long marks may be left out if that's enough to tell."""
        if self.db is None or not text.strip():
            return None
        key = match_key(text)
        rows = self.db.execute(f"SELECT {self.COLUMNS} FROM words WHERE key=?", (SAME.get(key, key),)).fetchall()
        if not rows:
            rows = self.db.execute(f"SELECT {self.COLUMNS} FROM words WHERE bare=?", (bare(text),)).fetchall()
            if len({r[2] for r in rows}) > 1:
                rows = [r for r in rows if r[3][:1].isupper() == text[:1].isupper()][:1]
        its = [r for r in rows if r[1] == lang_of(text)]
        return self._word(its[0]) if its else None

    def by_id(self, number: int) -> Word | None:
        """A word by its number."""
        row = self.db.execute(f"SELECT {self.COLUMNS} FROM words WHERE id=?", (number,)).fetchone() if self.db else None
        return self._word(row) if row else None

    def links(self, word: Word, unsure: bool = False) -> list[Link]:
        """The other language's words for one, the likeliest first and the guesses last. `unsure`: with those that only
        turn up in the same verses, too, which are often a slip in the matching."""
        mine, other = SIDES[word.lang][3:5]
        columns = ", ".join(f"w.{c.strip()}" for c in self.COLUMNS.split(","))
        rows = self.db.execute(f"SELECT {columns}, p.how, p.said, p.greek, p.hebrew FROM pairs p JOIN words w ON w.id = p.{other} "
                               f"WHERE p.{mine}=? {'' if unsure else 'AND p.how'} ORDER BY p.worth_{mine} DESC, w.id",
                               (word.id,)).fetchall()
        out = [Link(self._word(r), r[10], json.loads(r[11]) if r[11] else {}, r[12], r[13]) for r in rows]
        return sorted(out, key=lambda x: not x.how & SURE)

    def said_of(self, word: Word, most: int = 4) -> list[str]:
        """The other language's words for one, in a line: only those that are sure, as they're written."""
        its = [x.spelled for x in sort_out(word, self.links(word))[0]]
        for place, phrase in word.phrases:
            its.insert(place, phrase)
        return its[:most]

    def marked(self, lang: str, how: int) -> dict[tuple[str, str, str], list[str]]:
        """{(key, headword, meaning) of a word of this language: the headwords of the other's} for every pair that's known in
        one of these ways, the likeliest of a word's first. But not those that are about another word with the same letters:
        opus is in most texts, and Opūs, the town that's Ὀποῦς, in hardly any; nor those where only the other language's is a
        name."""
        side, out = SIDES[lang], {}
        another = f'%"{SIDES[side.other].here}":%'
        if self.db is None:
            return out
        for key, head, gloss, other in self.db.execute(
                f"SELECT a.key, a.head, a.gloss, b.head FROM pairs p JOIN words a ON a.id = p.{side.mine} "
                f"JOIN words b ON b.id = p.{side.theirs} WHERE p.how & ? AND p.said NOT LIKE ? "
                f"ORDER BY a.id, p.worth_{side.mine} DESC", (how, another)):
            if head[:1].isupper() or not other[:1].isupper():
                out.setdefault((key, head, gloss), []).append(other)
        return out

    # ------------------------------------------------------------ the Bible
    def places(self, a: Word, b: Word) -> list[tuple[int, int, int]]:
        """Where a Greek and a Latin word go together in the Bible, as (a verse's number, where the Greek one starts in
        it, where the Latin one does): a hundred at most from the books put from the Greek, and then as many from the
        rest."""
        row = self.db.execute(f"SELECT places FROM pairs WHERE {SIDES[a.lang].mine}=? AND {SIDES[a.lang].theirs}=?",
                              (a.id, b.id)).fetchone()
        return unpack(row[0]) if row else []

    def verses(self, numbers) -> dict[int, Verse]:
        """Verses by their numbers. The first of a book takes some hundredths of a second, as the file has books whole."""
        out = {}
        for n in numbers:
            book, at = divmod(n, IN_A_BOOK)
            name, by, cites, greek, latin, links = self._book(book)
            pairs = [list(accumulate(map(int, side.split()))) for side in links[at].split("|")] if links[at] else [[], []]
            out[n] = Verse(name, cites[at], by, greek[at], latin[at], list(zip(*pairs)))
        return out

    def verse_at(self, number: int) -> Verse:
        """One verse, by its number."""
        return self.verses([number])[number]

    def length(self, book: int) -> int:
        """How many verses a book has, by its number."""
        return len(self._book(book)[2])

    def chapter(self, code: str, chapter: str) -> list[Verse]:
        """A chapter's verses, by eBible's name for its book."""
        row = self.db.execute("SELECT id FROM books WHERE book=?", (code,)).fetchone() if self.db else None
        if row is None:
            return []
        cites = self._book(row[0])[2]
        its = [k for k, c in enumerate(cites) if c.partition(".")[0] == chapter]
        return list(self.verses(row[0] * IN_A_BOOK + k for k in its).values())

    def chapters(self, code: str) -> list[str]:
        """The chapters of a book."""
        row = self.db.execute("SELECT id FROM books WHERE book=?", (code,)).fetchone() if self.db else None
        return list(dict.fromkeys(c.partition(".")[0] for c in self._book(row[0])[2])) if row else []

    def codes(self) -> list[str]:
        """The books there are, by eBible's names for them, in the Vulgate's order."""
        return [b for (b,) in self.db.execute("SELECT book FROM books ORDER BY id")] if self.db else []

    @lru_cache(maxsize=80)                              # noqa: B019  (there's one of these for as long as the program runs)
    def _book(self, number: int) -> tuple:
        row = self.db.execute('SELECT book, "by", cites, greek, latin, links FROM books WHERE id=?', (number,)).fetchone()
        return (*row[:2], *map(unsqueeze, row[2:]))


class AcrossDictionary(Dictionaries):
    """One of the two, as the app's other dictionaries are: entries(), runs() and the rest. LANG is the language of its
    headwords."""
    FIRST_ID = FIRST_ID

    def __init__(self, across: Across, lang: str):
        self.across, self.LANG = across, lang
        name = SIDES[lang].dictionary
        self.DICTS = {name: SIDES[lang].name}
        self.SMALL = self.BIG = self.LOOKED_UP_IN = name
        super().__init__(across.path)
        if self.db is not None:                         # (that one was opened as if it could be written)
            self.db.close()
        self.db = across.db

    def reopened(self) -> "AcrossDictionary":
        """The same: it's never built while the app is running."""
        return self

    def entries(self, word, dict_name=None):
        """The entry for a word of either language, if it's in the dictionary asked for."""
        its = self.across.word(word)
        if its is None or its.lang != self.LANG:
            return []
        return [{"id": its.id + FIRST_ID, "dict": self.SMALL, "head": its.head, "hom": None, "forms": its.about,
                 "gloss": its.gloss}]

    def runs(self, entry_id):
        """An entry's text, as [text, style] pairs."""
        word = self.across.by_id(entry_id - FIRST_ID)
        return entry_runs(word, self.across.links(word)) if word else []


def evidence(word: Word, link: Link) -> str:
    """How a pair is known, in a line under it."""
    side, out = SIDES[word.lang], []
    if link.how & USUAL:
        out.append("the usual word")
    borrowed = [says for mark, says in (side.taken, side.given) if link.how & mark]
    out += borrowed
    if link.how & KIN and not borrowed:
        out.append("of one origin")
    if link.greek and word.greek:
        out.append(f"in the Bible {times(link.greek, word.greek)}")
    elif link.hebrew and word.hebrew:
        out.append(f"in the Old Testament {times(link.hebrew, word.hebrew)}")
    if by := [STATED_BY[d] for d in STATED_BY if d in link.said and not link.how & (FROM_GREEK | FROM_LATIN)]:
        out.append(", ".join(by))
    return " · ".join(out)


def times(n: int, of: int) -> str:
    """"236 of 386 times"."""
    return "every time" if n == of > 1 else "once" if n == of else f"{n:,} of {of:,} times"


def meaning(link: Link) -> str:
    """What a pair is said of, if a dictionary says, or else what the word means."""
    said = next((s for d in ("ml", "lsj", "lewis", "ls") if (s := link.said.get(d))), "")
    here = next((link.said[s.here] for s in SIDES.values() if s.other == link.word.lang and s.here in link.said), "")
    return said or here or ("" if link.spelled != link.word.head else link.word.gloss)


def sort_out(word: Word, links: list[Link]) -> tuple[list[Link], list[Link], list[Link], list[Link]]:
    """A word's links as an entry has them: (the words for it; those the other language took over from it, which mean something
    of their own; those of one origin; the guesses)."""
    mark = SIDES[word.lang].taken[0]
    main = [x for x in links if x.how & SURE and (x.how & SURE & ~mark or not x.how & mark)]
    taken = [x for x in links if x not in main and x.how & mark]
    if taken and not main and not word.phrases:                 # (φιλοσοφία: philosophia is the Latin for it)
        main, taken = taken, []
    return main, taken, [x for x in links if x.how & KIN and not x.how & SURE], [x for x in links if x.how == GUESS]


def entry_runs(word: Word, links: list[Link]) -> list[list[str]]:
    """An entry of these dictionaries, as [text, style] pairs (see Dictionaries.runs)."""
    side, out = SIDES[word.lang], [[word.head, "h"]]
    if word.about:
        out.append([f"  {word.about}", "f"])
    if word.gloss:
        out.append([f"   {word.gloss}", ""])
    if word.note:
        out.append([f"\n{word.note}", "b"])
    main, taken, kin, guessed = sort_out(word, links)
    rows: list = [x for x in main[:MOST]]
    for place, phrase in word.phrases:
        rows.insert(place, phrase)
    if not rows and not taken:
        out.append([f"\n\nNo dictionary gives a {side.name} word for it, and nor does the Bible.", ""])
    for n, x in enumerate(rows, 1):
        out.append([f"\n{n}. ", "n"])
        if isinstance(x, str):
            out += [[x, side.bold], ["\n      the usual way to say it", "b"]]
            continue
        out.append([x.spelled, side.bold])
        if x.word.about and x.spelled == x.word.head:
            out.append([f"  {x.word.about}", "f"])
        if says := meaning(x):
            out.append([f"  {says}", "tr"])
        if not side.spells and x.said.get("as"):
            out.append([f"  for {x.said['as']}", ""])
        if why := evidence(word, x):
            out.append([f"\n      {why}", "b"])
    if len(main) > MOST:
        out.append([f"\n… and {len(main) - MOST} more", ""])
    for its, says in ((taken, side.over),
                      (kin, "Of one origin, with a meaning of its own"),
                      (guessed[:MOST_GUESSED], "Of like meaning: guesses, from the words’ English")):
        if its:
            out.append([f"\n\n{says}\n", "n"])
            for n, x in enumerate(its):
                out += [[", " if n else "", ""], [x.word.head, side.plain]]
                if x.word.gloss:
                    first = re.split(r"[;,(]", x.word.gloss)[0].strip()
                    out.append([f" {first}", "b"])
    return out
