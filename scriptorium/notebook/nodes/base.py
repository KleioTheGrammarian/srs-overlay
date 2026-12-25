"""What every node made of something in the app has in common.

A node says in `of` what it's of (`kind`, and what tells which one: a card's id, a place in a text) and keeps a copy to
read. Its Source makes what's shown out of the app as it is now, so a card on a graph has its level of today. When what
it's of is gone, the copy is shown. So `of` has nothing in it but what can be written in a file, and nothing in it is
trusted: it may come from a stranger's graph."""
from __future__ import annotations

import threading
from bisect import bisect_left
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import NamedTuple

from scriptorium.core.vocab import LEVEL_NAMES, case_colors, level_colors, pos_colors
from scriptorium.lang.languages import lang_of_urn, match_key
from scriptorium.lang.parses import case_of, word_class
from scriptorium.notebook.markdown import BOLD, Block, Link, Run
from scriptorium.scripting.host import wait
from scriptorium.texts.library import work_names
from scriptorium.texts.numbering import Numbering
from scriptorium.texts.parsed import Read
from scriptorium.texts.quotes import Quote, excerpt, locate

NOWHERE = -10 ** 9                                      # a run's `at`, when it's no part of what the words are looked up in
MANY = 10 ** 8                                          # letters: a run of a node's second quote is this many further on
NOT_HERE = "The translation isn’t on this computer yet."
BEFORE, MOST_PASSAGES = 60, 400                         # passages: read before a part, for who's speaking; and in it at most
# places: a poem or a chapter with fewer is shown whole, of a book the first ten
LONG_PLACE, BEGINNING = 60, 10
BY_LEVEL, BY_CASE, BY_POS, PLAIN = "1", "2", "3", "0"   # what words are coloured by: the reader_colors setting


REST = "rest"                                           # a bar's colour: of what there's still to do
CHART_HIGH, SHARE_HIGH, LEGEND_HIGH = 118, 34, 40       # units: room for a chart; for one that lies on its side, and its names
ROW_HIGH = 21                                           # a bar of a chart that has one to a line


class Chart(NamedTuple):
    """Numbers to draw under a node's words. `bars` has for each (what's under it, how high it is, its colour or "", what it
    says in words). With `share`, they're parts of one bar that lies on its side; with `rows`, each lies on a line of its own,
    with its name before it and its number after it."""
    bars: tuple[tuple[str, float, str, str], ...]
    share: bool = False
    rows: bool = False
    whole: float | None = 0.0                           # what their shares, in rows, are of: 0: all of them together; None: not said

    def high(self) -> float:
        """How much room it needs."""
        if self.share:
            return SHARE_HIGH + LEGEND_HIGH * bool(self.bars[0][0])
        return 8 + ROW_HIGH * len(self.bars) if self.rows else CHART_HIGH

    def room(self, wide: float) -> tuple[float, float]:
        """How wide and how high it is, among other blocks, if there's this much width."""
        return wide, self.high()

    def said(self) -> list[str]:
        """What it shows, in words."""
        return [f"{label}: {n:,g}" for label, n, _, _ in self.bars if label]


class Mark(NamedTuple):
    """Something in a drawing: a "line" through `points` (x, y in a row), an "area", a "box" or an "oval" (the corners that it's
    in), or a "text". `size` is a text's, in points, and `side` which side of its place it's on."""
    kind: str
    points: tuple[float, ...]
    color: str = ""
    fill: str = ""
    width: float = 1.4
    dash: bool = False
    arrow: bool = False
    text: str = ""
    size: float = 10
    side: str = "left"
    bold: bool = False


class Drawing(NamedTuple):
    """A drawing in a node, so wide and so high. It's made smaller if there isn't as much room."""
    wide: float
    tall: float
    marks: tuple[Mark, ...]

    def room(self, wide: float) -> tuple[float, float]:
        """How wide and how high it is, if there's this much width."""
        k = min(1.0, wide / self.wide)
        return self.wide * k, self.tall * k

    def said(self) -> list[str]:
        """What's written in it."""
        its = " ".join(m.text for m in self.marks if m.kind == "text" and m.text.strip())
        return [its] if its else []


@dataclass
class Shown:
    """What a node shows. `quote` is the part of a text that its words are from: a run's `at` is a letter of it, or of one
    of the `others`, MANY letters further on for each. `opens` is where it is in the app: a kind of place, and what tells which
    (ui/graph/sources.py goes there). `keep` is what was found out that `of` should say from now on, so that it needn't be
    found out again. While it's being worked out, it's `waiting`: there's nothing to keep a copy of yet."""
    title: str
    blocks: list[Block]
    quote: Quote | None = None
    chart: Chart | None = None
    opens: tuple = ()
    others: tuple[Quote, ...] = ()
    keep: dict = field(default_factory=dict)
    waiting: bool = False
    wide: float = 0.0                                   # how wide it would like to be when it's put down, if that's not as usual

    def quoted(self, at: int) -> tuple[Quote, int] | None:
        """(the quote, which letter of it), for a run's letter that's in a word of one."""
        if at < 0:
            return None
        n, letter = divmod(at, MANY)
        its = (self.quote, *self.others)
        q = its[n] if n < len(its) else None
        return (q, letter) if q is not None and any(a <= letter < b for a, b, _ in q.words) else None


class Offer(NamedTuple):
    """Something that can be chosen to be put on a graph."""
    of: dict
    name: str
    about: str = ""


class Option(NamedTuple):
    """Something about a node that can be changed: what the menu says, what `of` is then, and whether it's so already. If
    something has to be typed for it, `ask` has (what's asked, what's there now, what `of` is with what was typed)."""
    name: str
    of: dict
    on: bool = False
    under: str = ""                                     # the submenu it's in
    ask: tuple[str, str, Callable[[str], dict]] | None = None


@dataclass
class Gives:
    """What there is in a node for a working node that's connected to it: parts of texts, with their words as they stand there;
    headwords; the numbers of cards; quotes and texts, to be cited, and sections of a grammar, each (the book, its number)."""
    parts: list[Part] = field(default_factory=list)
    words: list[str] = field(default_factory=list)
    cards: list[int] = field(default_factory=list)
    quotes: list[Quote] = field(default_factory=list)
    urns: list[str] = field(default_factory=list)
    sections: list[tuple[str, str]] = field(default_factory=list)


class NotYet(Exception):
    """What a node shows is being worked out in the background. It's asked for again when that's done."""


class Failed(Exception):
    """It couldn't be worked out just now: no network, or a database that's busy. Its text says why."""


class Source:
    """A kind of node. `about` says what it is in a few words, and `known_as` has other words that it's found by, such as
    what it used to be called. `size` is how large one is at first, `what` what's asked for to choose one, and `nothing`
    what's said when there's none. `waits` is what one says while it's being worked out, and `writes` which part of `of`
    is what you write in it, if you can."""
    kind = ""
    name = ""
    about = ""
    known_as = ""
    what = "Search"
    nothing = "Type something to look for."
    size = (320.0, 160.0)
    highest = 520.0                                     # how high one is at most when it's put down, and at least
    lowest = 44.0
    waits = ""
    writes = ""

    def shown(self, things: Things, of: dict) -> Shown | None:
        """What it shows; None if it isn't there any more."""
        raise NotImplementedError

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """What there is to choose from, by what's been typed."""
        raise NotImplementedError

    def options(self, things: Things, of: dict) -> list[Option]:
        """What can be changed about one."""
        return []

    def options_at(self, things: Things, of: dict, block: Block) -> list[Option]:
        """What can be changed about the paragraph of it that was clicked."""
        return []

    def gives(self, things: Things, of: dict) -> Gives:
        """What there is in it for a working node (working.py)."""
        return Gives()


class Word(NamedTuple):
    """A word of a text: where it is in the text shown, in its passage, and what's known of it."""
    at: int
    k: int
    start: int
    end: int
    form: str
    read: Read
    level: int | None                                   # None: a name, or not a word


@dataclass
class Part:
    """A part of a text, as it's in the library now. `passages` are Library.passages()' rows, from a while before it on."""
    urn: str
    quote: Quote
    passages: list
    first: tuple[int, int]                              # (index in passages, letter)
    last: tuple[int, int]
    words: list[Word] = field(default_factory=list)


class Helpers:
    """What nodes need of whoever shows them, for what takes long or is outside the app. This one does it all at once, and has
    no network; the graph's (ui/graph/helpers.py) works in the background, and raises NotYet meanwhile."""

    def later(self, key: tuple, version: object, begin: Callable[[], Callable[[threading.Event], object]]) -> object:
        """What begin()'s function gives, which is run in the background; it's told when to stop. It's kept by its key, and
        found out again if the version is another. begin() is called here, so it can read the databases."""
        return begin()(threading.Event())

    def steps(self, key: tuple, version: object, begin: Callable[[], Iterator]) -> object:
        """The same for what has to read the app's own databases: an iterator, that's gone through a step at a time and returns
        what's wanted. It gives WAITING if there's nothing it could do just now."""
        return wait(begin())

    def tokens(self, lang: str, text: str) -> list | str:
        """What the language's model makes of a sentence; or why it can't be asked."""
        return ""

    def editions(self, urn: str) -> list[tuple[str, str]]:
        """The editions a text can be compared with: [(its key, what it's called)]"""
        return []

    def collated(self, urn: str, key: str) -> object:
        """A text beside one of those (texts/collate.py: Collation), or why that can't be."""
        return "The other edition isn't here."

    def manifest(self, entry: dict) -> object:
        """The list of a manuscript's pages (manuscripts/iiif.py: Manifest), if it has been fetched before, or None."""
        return None

    def page_picture(self, entry: dict, of: dict, which: Callable[[object], int | None]) -> object:
        """A manuscript's page: (its list of pages, which it is, the picture as a file's bytes), or why it can't be had.
        `which` says which of the manifest's pages is the one that a node is `of`."""
        return "The page isn't here."

    def picture(self, name: str, data: bytes) -> str:
        """Put a picture among the notes' own: what its file is called."""
        return name


class Things:
    """What nodes are made of: the app's own things (`app` has its cards, texts and dictionaries), and what's been read of
    them. `paint` and `strong` are the colours of highlights; `translation(urn)` gives a text's translation lined up with
    it (texts/translations.py: Lined), None while it isn't there yet, or words that say why it can't be."""

    def __init__(self, app, paint: dict[str, str] | None = None, strong: dict[str, str] | None = None,
                 translation: Callable[[str], object] = lambda urn: "", find: Callable[[str], list] = lambda text: [],
                 helpers: Helpers | None = None, is_latin: Callable[[str, bool], bool] = lambda text, alone: False):
        self.app, self.paint, self.strong, self.is_latin = app, paint or {}, strong or {}, is_latin
        self.translation, self.find = translation, find
        self.helpers = helpers or Helpers()
        self.scripts = self.lua = None                  # the scripts there are (notebook/scripts.py), and what runs them
        self._numbers: dict[str, tuple[float, Numbering]] = {}
        self._works: tuple = (None, {})
        self._colors: tuple = (None, ())

    # ------------------------------------------------------------ the library
    def work(self, urn: str) -> dict | None:
        """A text of the library."""
        lib = self.app.library
        if self._works[0] != lib.stamp:
            self._works = lib.stamp, {w["urn"]: w for w in lib.works()}
        return self._works[1].get(urn)

    def works(self) -> list[dict]:
        """All of them."""
        self.work("")
        return list(self._works[1].values())

    def called(self, work: dict) -> str:
        """Who wrote a text and what it is, in short: Homer, Iliad."""
        author, title = work.get("author") or work.get("author_grc"), work.get("title") or work.get("title_grc")
        return ", ".join(x for x in (author, title) if x) or ", ".join(x for x in work_names(work) if x)

    def numbering(self, urn: str) -> Numbering:
        """The numbers of a text's places. (Its passages are all lines or paragraphs: index and letter are Numbering's.)"""
        lib = self.app.library
        got = self._numbers.get(urn)
        if got is None or got[0] != lib.stamp:
            its = Numbering([(seq, cite, "l") for seq, cite, _ in lib.lines(urn)], lib.sections(urn))
            got = self._numbers[urn] = lib.stamp, its
        return got[1]

    def span(self, urn: str, loc: str) -> tuple[tuple[int, int], tuple[int, int]] | None:
        """Where a place like 1.1-1.7 is: from (a passage's seq, a letter) to where the next place starts. A poem or a chapter
        (85, 1.32) is all of it; of something longer, like a book of Homer's, it's how it begins."""
        if self.work(urn) is None:
            return None
        its = self.numbering(urn)
        a, _, b = loc.partition("-")
        found = its.meant(a)
        if found is None:
            return None
        first, last = found
        if b:                                           # (up to a number it hasn't got: to the end of the book)
            found = its.meant(b, first)
            book = its.parts[first][:-1]
            last = max(first, found[1] if found is not None else max(k for k, p in enumerate(its.parts) if p[:-1] == book))
        elif last - first >= LONG_PLACE:
            last = first + BEGINNING - 1
        start, rows = its.places[first], its.passages
        # (a line may go on in passages that have no number of their own)
        after = its.places[last + 1] if last + 1 < len(its.places) else None
        if after is None:
            end = rows[-1][0], 10 ** 6
        elif after.at:
            end = rows[after.passage][0], after.at
        else:
            end = rows[after.passage - 1][0], 10 ** 6
        return (rows[start.passage][0], start.at), end

    def index(self, urn: str, seq: int) -> int:
        """Which of a text's passages has this seq, for its numbering()."""
        rows = self.numbering(urn).passages
        return min(max(0, bisect_left(rows, seq, key=lambda r: r[0])), len(rows) - 1)

    def part(self, urn: str, start: tuple[int, int], end: tuple[int, int], opening: str = "") -> Part | None:
        """The part of a text from one place to another; or if it doesn't begin there with these words any more, as long a part
        from where they are. None if it isn't in the library, or hasn't got them."""
        work, lib = self.work(urn), self.app.library
        if work is None:
            return None
        (seq, letter), (to, stop) = start, end
        to = min(max(to, seq), seq + MOST_PASSAGES)
        rows = lib.passages(urn, (max(0, seq - BEFORE), to))
        i = next((k for k, r in enumerate(rows) if r[0] == seq and r[2] in ("l", "p")), None)
        if i is None or not rows[i][3].startswith(opening, letter):
            rows = lib.passages(urn)
            its = Quote(0, urn, {}, "", False, "", [], (seq, letter), (to, stop), opening, 0.0)
            at = locate(its, rows) if opening else None
            if at is None:
                return None
            (i, letter), (j, stop) = at
        else:
            j = max(k for k, r in enumerate(rows) if r[0] <= to)
        while j > i and rows[j][2] not in ("l", "p"):   # (not a heading that comes after it)
            j, stop = j - 1, 10 ** 6
        stop = min(stop, len(rows[j][3]))
        if (j, stop) <= (i, letter):
            return None
        words = self._words(urn, rows, (i, letter), (j, stop))
        its = excerpt(rows, lib.sections(urn), (i, letter), (j, stop), [(w.k, w.start, w.end, w.read.lemma) for w in words])
        words = [w._replace(at=a) for w, (a, _, _) in zip(words, its.words)]
        names = {k: work.get(k) or "" for k in ("author", "title", "author_grc", "title_grc")}
        quote = Quote(("node", urn, its.start, its.end), urn, names, its.cite, its.verse, its.text, its.words, its.start,
                      its.end,
                      its.opening, 0.0)
        return Part(urn, quote, rows, (i, letter), (j, stop), words)

    def _words(self, urn: str, rows: list, first: tuple[int, int], last: tuple[int, int]) -> list[Word]:
        vocab = self.app.vocab
        vocab.refresh()
        parsed, out = vocab.parsed(lang_of_urn(urn)), []
        for k in range(first[0], last[0] + 1):
            seq, _, kind, text, toks = rows[k]
            done = first[1] if k == first[0] else 0
            for s, e, lid, mid in toks if kind in ("l", "p") else ():
                if s < done or k == last[0] and e > last[1]:
                    continue
                done, form = e, text[s:e]
                read = parsed.word(form, lid, mid, urn, seq, s)
                level = vocab.level(vocab.unit_for(read.key, form)) if read.key and vocab.kind(
                    read.lemma, read.pos, bool(read.fixed)) == "word" else None
                out.append(Word(0, k, s, e, form, read, level))
        return out

    # ------------------------------------------------------------ colours, and words by themselves
    def color(self, w: Word, lang: str, by: str | None = None) -> str:
        """The colour a word of a text has in the reader; `by` is what it goes by, or as the reader does."""
        store = self.app.store
        if self._colors[0] != store.version:
            self._colors = store.version, (level_colors(store), case_colors(store), pos_colors(store),
                                           store.setting("reader_colors"))
        levels, cases, classes, mode = self._colors[1]
        mode = by if by is not None else mode if mode in (BY_CASE, BY_POS, PLAIN) else BY_LEVEL
        if mode == BY_LEVEL:
            return (levels[w.level] if w.level is not None else "") or ""
        if mode == BY_CASE:
            return cases.get(case_of(w.read.pos, w.read.feats).split(",")[0], "")
        return classes.get(word_class(w.read.pos, lang), "") if mode == BY_POS else ""

    def level(self, head: str) -> int:
        """How well you know a headword, from 0 (not in your cards) to 4."""
        vocab = self.app.vocab
        vocab.refresh()
        return vocab.level(vocab.unit_for(match_key(head), head))

    def level_color(self, level: int) -> str:
        """The colour of how well something's known, or "" if it has none of its own."""
        return level_colors(self.app.store)[level] or ""

    def level_run(self, level: int) -> Run:
        """How well something's known, in its colour."""
        return Run(f"● {LEVEL_NAMES[level]}", look=self.level_color(level) or "dim", at=NOWHERE)


# ---------------------------------------------------------------- making blocks

def run(text: str, style: str = "", look: str = "", link: Link | None = None, back: str = "") -> Run:
    """A stretch of text that's no part of a quote."""
    return Run(text, style, link, NOWHERE, look, back)


def para(*runs: Run | str, gap: bool = True, **more) -> Block:
    """A paragraph."""
    return Block("para", 0, [r if isinstance(r, Run) else run(r) for r in runs], gap=gap, **more)


def head(text: str, level: int = 2) -> Block:
    """Large words."""
    return Block("head", 0, [run(text)], level=level)


def table(rows: list[list[list[Run]]], sides: list[str] | None = None) -> Block:
    """A table, whose first row is its heading."""
    return Block("table", 0, rows=rows, sides=sides or ["left"] * len(rows[0]), gap=True)


def bold(text: str) -> Run:
    """Words in bold."""
    return run(text, BOLD)


def short(text: str, most: int) -> str:
    """A text on one line, cut after a word if it's longer than this."""
    text = " ".join(text.split())
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0].rstrip(",;:·") + "…"


def of_quote(things: Things, q: Quote) -> Gives:
    """What there is in a quote: the part of the text that it's from, if that's in the library, and itself."""
    part = things.part(q.urn, q.start, q.end, q.opening)
    return Gives(parts=[part] if part is not None else [], quotes=[q])


def number(of: dict, name: str, low: int = 0, high: int = 10 ** 9) -> int:
    """A whole number that `of` should have. ValueError if it's anything else."""
    n = of[name]
    if isinstance(n, bool) or not isinstance(n, int) or not low <= n <= high:
        raise ValueError(name)
    return n


def text(of: dict, name: str, usual: str | None = None) -> str:
    """Some words that `of` should have. ValueError if it's anything else."""
    its = of.get(name, usual)
    if not isinstance(its, str) or len(its) > 2000:
        raise ValueError(name)
    return its


def place(of: dict, name: str) -> tuple[int, int]:
    """A place in a text that `of` should have: (a passage's seq, a letter in it). ValueError if it's anything else."""
    a, b = of[name]
    its = {"a": a, "b": b}
    return number(its, "a"), number(its, "b")
