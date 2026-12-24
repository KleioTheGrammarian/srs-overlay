"""Saved quotes: passages you've picked out in the reader, kept in cards.db with your other work.

A quote has its own copy of the words and of its text's name, so it stays as it was when the text is removed
from the library or read again. Where it was found is kept too, to open the text there (locate). Quotes are
a Shelf, like the library's texts, with categories and an order of their own.

whole_words() and excerpt() make a quote from the part of a text that was selected; matches() and narrow() are the
Saved Quotes tab's search and filters."""
from __future__ import annotations

import json
import sqlite3
import time
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import cached_property

from scriptorium.lang.languages import bare, lang_of, lang_of_urn
from scriptorium.texts.library import work_names
from scriptorium.texts.passages import cite_at, cite_range
from scriptorium.texts.shelf import Shelf

CLOSING = ",.;·:!?)]”»…"          # what a quote doesn't start with
OPENERS = "([“«"                  # or end with
OPENING = 60            # letters of its beginning a quote is found again by, if its text has changed


@dataclass
class Excerpt:
    """Part of a text, cut out to be saved. Places are (passage's seq, letter in it)."""
    text: str                               # a line for each line of verse or paragraph
    words: list[tuple[int, int, str]]       # where each word is in `text`, and its headword
    cite: str                               # 1.1–3
    verse: bool
    start: tuple[int, int]                  # where it starts in the text
    end: tuple[int, int]                    # and where it ends
    opening: str                            # how it starts in the text, without a speaker's name


def whole_words(passages, first: tuple[int, int], last: tuple[int, int]
                ) -> tuple[tuple[int, int], tuple[int, int]] | None:
    """What was selected in a text, by whole words: from `first` to `last`, each (index in passages, letter), moved
    out to the ends of the words they're in, and in over spaces and over punctuation that belongs to what's
    outside (a full stop before it, a bracket opening after it). None if there's no word in it."""
    (i, a), (j, b) = first, last
    while i <= j:                                       # from the first letter or opening quotation mark
        text = passages[i][3]
        while a < (b if i == j else len(text)) and (text[a].isspace() or text[a] in CLOSING):
            a += 1
        if passages[i][2] in ("l", "p") and a < len(text):
            break
        i, a = i + 1, 0
    while j >= i:
        text = passages[j][3]
        while b > (a if i == j else 0) and (text[b - 1].isspace() or text[b - 1] in OPENERS):
            b -= 1
        if passages[j][2] in ("l", "p") and b > 0:
            break
        j -= 1
        b = len(passages[j][3]) if j >= i else 0
    if (i, a) >= (j, b) or not any(ch.isalnum() for k in range(i, j + 1) for ch in
                                   passages[k][3][a if k == i else 0:b if k == j else None]):
        return None
    for s, e, *_ in passages[i][4]:                     # words as the text was read: with their elision (δ’)
        if s < a < e:
            a = s
    for s, e, *_ in passages[j][4]:
        if s < b < e:
            b = e
    text = passages[i][3]
    while 0 < a and _in_word(text[a - 1]) and _in_word(text[a]):
        a -= 1
    text = passages[j][3]
    while b < len(text) and _in_word(text[b - 1]) and _in_word(text[b]):
        b += 1
    return (i, a), (j, b)


def _in_word(ch: str) -> bool:
    return ch.isalnum() or bool(unicodedata.combining(ch))


def excerpt(passages, sections: dict, first: tuple[int, int], last: tuple[int, int],
            words: Iterable[tuple[int, int, int, str]] = ()) -> Excerpt:
    """Cut out a text from `first` to `last`, each (index in passages, letter); see whole_words(). `words` are the
    words in it: (index in passages, start, end, headword).

    Only what's in the text itself is taken: no line numbers, and no headings. Where the speaker changes
    inside it, each speech has its speaker's name in front, the first one too."""
    (i, start), (j, end) = first, last
    here: dict[int, list] = {}
    for k, a, b, headword in words:
        here.setdefault(k, []).append((a, b, headword))
    speaker = ""
    if any(passages[k][2] == "sp" for k in range(i, j)):
        speaker = next((passages[k][3] for k in range(i - 1, -1, -1) if passages[k][2] == "sp"), "")
    out, marks = "", []
    for k in range(i, j + 1):
        _, _, kind, text, _ = passages[k]
        if kind == "sp":
            speaker = text
        if kind not in ("l", "p"):
            continue
        a = start if k == i else len(text) - len(text.lstrip())
        b = end if k == j else len(text.rstrip())
        out += "\n" if out else ""
        if speaker:
            out += speaker + ("\n" if kind == "l" else " ")
            speaker = ""
        marks += [(len(out) + s - a, len(out) + e - a, headword) for s, e, headword in here.get(k, ())]
        out += text[a:b]

    def cite(k, letter):
        return cite_at(passages[k][1], sections.get(passages[k][0], ()), letter)

    text = passages[i][3]
    return Excerpt(out, marks, cite_range(cite(i, start), cite(j, max(0, end - 1))), passages[i][2] == "l",
                   (passages[i][0], start), (passages[j][0], end),
                   text[start:min(start + OPENING, end if i == j else len(text))])


@dataclass
class Quote:
    """A saved quote."""
    id: int
    urn: str                        # the text it's from
    work: dict = field(repr=False)  # that text's names: author, title, author_grc and title_grc
    cite: str
    verse: bool
    text: str
    words: list[tuple[int, int, str]] = field(repr=False)       # see Excerpt
    start: tuple[int, int]
    end: tuple[int, int]
    opening: str = field(repr=False)
    created: float

    @property
    def item(self) -> str:
        """What it's called on its Shelf: "quote:12"."""
        return f"quote:{self.id}"

    @property
    def lang(self) -> str:
        """The language of its text: grc or la."""
        return lang_of_urn(self.urn)

    @property
    def names(self) -> tuple[str, str]:
        """(author, title), as the Library page shows them."""
        return work_names(self.work)

    @property
    def source(self) -> str:
        """Who it's by and the text it's from, in short: "Plato, Apology"."""
        return ", ".join(x for x in (self.work["author"] or self.work["author_grc"],
                                     self.work["title"] or self.work["title_grc"]) if x)

    @property
    def line(self) -> str:
        """All of it on one line, with / between lines of verse."""
        return (" / " if self.verse else " ").join(self.text.split("\n"))

    @property
    def plain(self) -> str:
        """Its words to be read as sentences: each speech or paragraph on a line of its own, its lines of verse run
        on, and no speakers' names."""
        out, at = [""], 0
        for line in self.text.split("\n"):
            first = next((s - at for s, e, _ in self.words if at <= s < at + len(line)
                          and any(ch.isalpha() for ch in self.text[s:e])), None)
            at += len(line) + 1
            if self.verse:
                if first is None:                       # who speaks next
                    out.append("")
                else:
                    out[-1] = f"{out[-1]} {line.strip()}".strip()
                continue
            before = line[:first or 0]                  # who's speaking, and an opening quotation mark
            if any(ch.isalpha() for ch in before) and lang_of(before) == self.lang:     # (not Greek in Pliny)
                line = line[before.rfind(" ") + 1:]
            out.append(line.strip())
        return "\n".join(x for x in out if x)

    def cited(self) -> str:
        """Its words, and under them where they're from, to paste somewhere else."""
        return f"{self.text}\n— {self.source} {self.cite}".rstrip()

    @cached_property
    def _names_bare(self) -> str:
        return _bare(" ".join(v for v in self.work.values() if v))

    @cached_property
    def _words_bare(self) -> str:
        return _bare(self.text + " " + " ".join(w for _, _, w in self.words))


def _bare(text: str) -> str:
    """Every word of a text without its marks and in small letters (see languages.bare)."""
    return " ".join(bare(w) for w in text.split())


COLUMNS = ("urn", "author", "title", "author_grc", "title_grc", "cite", "verse", "text", "words", "seq", "start",
           "end_seq", "stop", "opening", "created")             # of the tables that part of a text is kept in


def to_row(work: dict, part: Excerpt, now: float | None = None) -> tuple:
    """Part of a text (a work from Library.works), as COLUMNS has it."""
    return (work["urn"], *(work.get(k) or "" for k in ("author", "title", "author_grc", "title_grc")), part.cite,
            int(part.verse), part.text, json.dumps(part.words, ensure_ascii=False, separators=(",", ":")),
            *part.start, *part.end, part.opening, time.time() if now is None else now)


def from_row(r) -> Quote:
    """A row of a table with COLUMNS and an id."""
    return Quote(r["id"], r["urn"], {k: r[k] or "" for k in ("author", "title", "author_grc", "title_grc")}, r["cite"],
                 bool(r["verse"]), r["text"], [tuple(w) for w in json.loads(r["words"])], (r["seq"], r["start"]),
                 (r["end_seq"], r["stop"]), r["opening"], r["created"])


class Quotes(Shelf):
    """Your saved quotes, and their categories and order. New ones come first until you put them in an order.

    Saving one doesn't count as a change to your cards (Store.version), so nothing has to be counted again."""
    CATEGORIES, MEMBERS, ORDER = "quote_categories", ("category_quotes", "quote"), "quote_arrangement"
    LOOSE = ("settings", "quotes_loose_folded")
    NEW_FIRST = True

    def __init__(self, store):
        self.db: sqlite3.Connection | None = store.db
        self._all: list[Quote] | None = None

    def read_again(self):
        """They were changed somewhere else (core/sync.py)."""
        self._all = None

    def all(self) -> list[Quote]:
        """Every quote, the latest first."""
        if self._all is None:
            self._all = [from_row(r) for r in self.q("SELECT * FROM quotes ORDER BY created DESC, id DESC")]
        return self._all

    def _listed(self, key=None) -> list[str]:
        return [q.item for q in self.all()]

    def find(self, urn: str, part: Excerpt) -> Quote | None:
        """The quote that's these same words from the same place in a text, if you've saved them already."""
        return next((q for q in self.all() if q.urn == urn and q.text == part.text and q.cite == part.cite), None)

    def add(self, work: dict, part: Excerpt, cid: int = Shelf.NONE, now: float | None = None) -> Quote:
        """Save part of a text (a work from Library.works) in a category, or in none. If you have it already,
        it's that quote you get, moved to the category if one's given."""
        urn = work["urn"]
        have = self.find(urn, part)
        if have is None:
            with self.db:
                self.q(f"INSERT INTO quotes ({', '.join(COLUMNS)}) VALUES ({', '.join('?' * len(COLUMNS))})",
                       to_row(work, part, now))
            self._all = None
            have = self.find(urn, part)
        if cid != self.NONE:
            self.set_category([have.item], cid)
        return have

    def get(self, item: str | None) -> Quote | None:
        """A quote by its name on the Shelf ("quote:12"), or None if there's no such one."""
        return next((q for q in self.all() if q.item == item), None)

    def remove(self, item: str):
        """Delete a quote, and its place in your categories and order."""
        with self.db:
            self.q("DELETE FROM quotes WHERE id=?", (int(item.split(":")[1]),))
            self.q("DELETE FROM category_quotes WHERE quote=?", (item,))
            self.q("DELETE FROM quote_arrangement WHERE item=?", (item,))
        self._all = None


def locate(quote: Quote, passages) -> tuple[tuple[int, int], tuple[int, int]] | None:
    """Where a quote is in its text as the library has it now: where it starts and where it ends, each
    (index in passages, letter). Looked for where it was saved, then, if the text has been read
    again and has changed, wherever it starts with the same words. None if it's nowhere."""
    seq, start = quote.start
    found = []
    for k, (n, cite, kind, text, _) in enumerate(passages):
        if kind not in ("l", "p"):
            continue
        if n == seq and text.startswith(quote.opening, start):
            found = [(False, 0, k, start)]
            break
        at = text.find(quote.opening)
        if at >= 0:
            found.append((cite != quote.cite.split("–")[0], abs(n - seq), k, at))
    if not found or not quote.opening:
        return None
    _, _, k, at = min(found)
    last = min(len(passages) - 1, k + quote.end[0] - seq)
    end = quote.end[1] + (at - start if last == k else 0)
    return (k, at), (last, min(end, len(passages[last][3])))


def in_text(quote: Quote, passages, sections: dict
            ) -> tuple[list[tuple[int, int, tuple[int, list]]], tuple[tuple[int, int], tuple[int, int]]] | None:
    """A quote's words as its text has them, with all that's known of them there: ([(start, end, (index in
    passages, token))], where the quote is), with start and end as in quote.words, the tokens as Library.passages()
    gives them, and the place as locate() does. None if the text doesn't have the quote as it was saved."""
    at = locate(quote, passages)
    if at is None:
        return None
    (i, a), (j, b) = at
    words = []
    for k in range(i, j + 1):
        done = a if k == i else 0
        for tok in passages[k][4]:
            if tok[0] >= done and (k < j or tok[1] <= b):
                words.append((k, tok[0], tok[1], (k, tok)))
                done = tok[1]
    part = excerpt(passages, sections, *at, words)
    return (part.words, at) if part.text == quote.text else None


def by_itself(quote: Quote) -> list[tuple[int, str, str, str, list]]:
    """A quote as a little text of its own, for when its text has gone from the library or changed: passages like
    those Library.passages() gives, one for each of its lines. In place of a headword's and a parse's numbers, a
    token has the word's number in quote.words, twice. A line with no words in it is a speaker's name."""
    out, at = [], 0
    for n, line in enumerate(quote.text.split("\n")):
        toks = [[s - at, e - at, k, k] for k, (s, e, _) in enumerate(quote.words) if at <= s < at + len(line)]
        out.append((n, quote.cite, ("l" if quote.verse else "p") if toks else "sp", line, toks))
        at += len(line) + 1
    return out


# ---------------------------------------------------------------- search and filters

def wanted(text: str) -> list[str]:
    """The words of a search, without their marks or the punctuation around them."""
    return [b for b in (bare(w.strip(".,;:·!?…“”\"()[]")) for w in text.split()) if b]


def matches(quote: Quote, text: str) -> bool:
    """Whether every word of a search is in a quote, whatever the accents and capitals: in its words as they
    stand, in their headwords (λόγος finds λόγου), in its author or title, or as the start of its place."""
    return all(b in quote._words_bare or b in quote._names_bare or quote.cite.startswith(b)
               for b in wanted(text))


def found_words(quote: Quote, text: str) -> list[tuple[int, int]]:
    """Where the words a search found are in the quote, to light them up: [(start, end)]."""
    looked_for = wanted(text)
    return [(s, e) for s, e, headword in quote.words
            if any(b in bare(quote.text[s:e]) or b in bare(headword) for b in looked_for)]


def narrow(quotes: Iterable[Quote], text: str = "", lang: str = "all", author: str = "", urn: str = "",
           verse: bool | None = None, since: float = 0) -> list[Quote]:
    """The quotes that pass every filter that's set: a search (see matches), a language, an author (as names
    gives it), a text, verse (True) or prose (False), and saved since a time."""
    return [q for q in quotes if lang in ("all", q.lang) and author in ("", q.names[0]) and urn in ("", q.urn)
            and verse in (None, q.verse) and q.created >= since and matches(q, text)]
