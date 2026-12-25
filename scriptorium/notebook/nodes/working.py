"""Working nodes: they use what's connected to them. Connect passages to Count and it counts their cases; connect cards to
Review these and it reviews just those.

What's connected is in a node's `of` as `with`, when it's asked what it shows: a list of what connected() makes of the graph.
That's never in the file, where the lines themselves say it. Each kind of node says what it has for these (Source.gives): parts
of texts, headwords, cards, quotes. A note or a quick text has its words.

What a node like these can do is a link in what it shows, of the kind "do". do() says what comes of it: something else to show,
or something for the window to do (ui/graph/doing.py)."""
from __future__ import annotations

import random
import re
from collections import Counter
from collections.abc import Callable, Iterable
from typing import NamedTuple

from scriptorium.core.vocab import KNOWN_FROM, ToLearn, card_level, case_colors, parse_unit, pos_colors
from scriptorium.lang.languages import LANG_NAMES, LANGUAGES, lang_of, lang_of_urn, match_key, sort_key
from scriptorium.lang.latin import LATIN_WORD
from scriptorium.lang.parses import asked_of, can_ask, word_class
from scriptorium.notebook.arrange import within
from scriptorium.notebook.files import title
from scriptorium.notebook.graph import APP, FRAME, HEADING, NOTE, TEXT, Graph, Node
from scriptorium.notebook.markdown import ITALIC, Block, Link, Run, parse
from scriptorium.notebook.nodes.base import (Chart, Failed, Gives, NotYet, Offer, Option, Shown, Source, Things, bold,
                                             head, para, run, short, table, text)
from scriptorium.notebook.nodes.finding import how_many, more_fewer
from scriptorium.notebook.nodes.reading import CONTENT, EVERYWHERE
from scriptorium.notebook.words import by_script, headwords

# the kinds that use what's connected to them: those below, and those of documents.py
WORKING = frozenset("inwords count compare tocards review quiz outline references sheet script".split())
DEEPEST = 6                                             # working nodes that use each other, one after another, at most
GREEK_WORD = re.compile(r"[Ͱ-ϡἀ-῿][Ͱ-ϡἀ-῿̀-ͯ]*[’'ʼ]?")
KNOWN_WELL = 4                                          # the level of words that a quiz on a passage needn't ask
MOST_IN = 400                                           # nodes that are looked at


class Item(NamedTuple):
    """A word of what's connected: as Vocab counts it, its headword, and one place's part of speech, form and parse."""
    unit: str
    lemma: str
    pos: str
    form: str
    feats: str
    level: int


class Did(NamedTuple):
    """What comes of something that was clicked in a working node: what it shows now, if that's something else, and what the
    window is to do, a name and what it needs."""
    now: dict | None = None
    act: tuple = ()


# ---------------------------------------------------------------- what's connected

def connected(graph: Graph, i: str, text_of: Callable[[Node], str], everything: bool = False,
              seen: frozenset[str] = frozenset()
              ) -> list[dict]:
    """What a working node has to use: the nodes with a line to or from it, or with `everything` all of the graph's, in the
    order you'd read them, from the top left. A frame has what's in it. Of another working node, only a line that comes from
    there counts, and it can't be one that uses this one in its turn."""
    seen = seen | {i}
    ids: dict[str, None] = {}
    for e in graph.edges.values():
        other = e.b if e.a == i else e.a if e.b == i else ""
        n = graph.nodes.get(other)
        if n is not None and other not in seen and (not works(n) or e.b == i):
            ids[other] = None
    if everything:
        ids = {k: None for k, n in graph.nodes.items() if k not in seen and not works(n)}
    its = [graph.nodes[k] for k in ids]
    frames = [n for n in its if n.kind == FRAME]
    inside = {f.id: [n for n in graph.nodes.values() if n.id != f.id and n.id not in seen and not works(n) and
                     within(n.box, f.box)] for f in frames}
    held = {n.id for f in frames for n in inside[f.id]}
    return [_entry(graph, n, text_of, seen, inside.get(n.id, ())) for n in _in_order(n for n in its if n.id not in held)]


def _in_order(its: Iterable[Node]) -> list[Node]:
    return sorted(its, key=lambda n: (round(n.y / (100 * n.scale)) * n.scale, n.x))


def _entry(graph: Graph, n: Node, text_of: Callable[[Node], str], seen: frozenset[str], inside: Iterable[Node]) -> dict:
    out = {"id": n.id, "kind": n.kind, "text": text_of(n), "title": title(n.text) if n.kind == NOTE else n.title}
    if n.cover:
        out["cover"] = True
    if n.kind == APP:
        out["of"] = n.of
        if works(n) and len(seen) < DEEPEST:
            out["with"] = connected(graph, n.id, text_of, n.of.get("all") is True, seen)
    elif n.kind == FRAME:
        frames = [f for f in inside if f.kind == FRAME]
        its = {f.id: [k for k in inside if k.id != f.id and within(k.box, f.box)] for f in frames}
        held = {k.id for f in frames for k in its[f.id]}
        out["in"] = [_entry(graph, k, text_of, seen, its.get(k.id, ())) for k in _in_order(k for k in inside
                                                                                           if k.id not in held)]
    return out


def works(n: Node) -> bool:
    """Whether a node is one that uses what's connected to it."""
    return n.kind == APP and isinstance(n.of.get("kind"), str) and n.of["kind"] in WORKING


def flat(entries: list[dict]) -> list[dict]:
    """What's connected, with what's in frames instead of the frames."""
    out = []
    for e in entries:
        out += flat(e["in"]) if "in" in e else [e]
    return out[:MOST_IN]


def gives(things: Things, entry: dict) -> Gives:
    """What there is in a connected node."""
    from scriptorium.notebook.nodes import KINDS, WRONG
    if entry["kind"] != APP:
        return Gives()
    source, of = KINDS.get(entry["of"].get("kind")), entry["of"] | ({"with": entry["with"]} if "with" in entry else {})
    try:
        return source.gives(things, of) if source is not None else Gives()
    except (NotYet, Failed, *WRONG):
        return Gives()


def all_gives(things: Things, entry: dict) -> list[Gives]:
    """The same of all that's in a frame, or of the one that it is."""
    return [gives(things, e) for e in flat([entry])]


def loose(things: Things, entry: dict, its: Gives) -> list[tuple[str, str, str]]:
    """The Greek and Latin words of a note or a quick text, or of the copy of something that isn't there any more, as they
    come: [(the form, the headword it most likely has, its part of speech)]."""
    if entry["kind"] not in (NOTE, TEXT):
        some = its.parts or its.words or its.cards or its.quotes or entry["kind"] != APP
        if some or entry["of"].get("kind") != "written" and not _gone(things, entry):
            return []
    out, lex = [], things.app.lexicon
    for b in parse(entry["text"]):
        cells = [cell for row in b.rows for cell in row] or [b.runs]
        for runs in cells:
            latin = things.is_latin("".join(r.text for r in runs), False)
            for r in runs:
                if r.link is not None and r.link.kind in ("web", "image", "tag"):
                    continue
                for part, greek in by_script(r.text):
                    if greek:
                        found = GREEK_WORD.findall(part)
                    else:
                        found = LATIN_WORD.findall(part) if latin or ITALIC in r.style and things.is_latin(part, True) else ()
                    for form in found:
                        if lex.available_for(lang_of(form)):
                            head = headwords(lex, form)[0]
                            pos = next((p for h, p, _ in lex.part(lang_of(form)).candidates(form) if h == head), "")
                            out.append((form, head, pos))
    return out


def _gone(things: Things, entry: dict) -> bool:
    from scriptorium.notebook.nodes import shown
    of = entry["of"] | ({"with": entry["with"]} if "with" in entry else {})
    return bool(entry["text"]) and shown(things, of) is None


def words_of(things: Things, entries: list[dict], names: bool = False) -> tuple[dict[str, Item], Counter]:
    """The different words of what's connected, in the order they come, as the reader counts them (names, and what no
    dictionary has, aren't among them, but for the names in passages if they're asked for); and how often each comes. A place
    that's connected twice counts once."""
    vocab = things.app.vocab
    vocab.refresh()
    its: dict[str, Item] = {}
    times: Counter = Counter()
    places: set[tuple] = set()

    def add(unit: str, lemma: str, pos: str, form: str, feats: str):
        if unit not in its:
            its[unit] = Item(unit, lemma, pos, form, feats, vocab.level(unit))
        times[unit] += 1
    for entry in flat(entries):
        got = gives(things, entry)
        for part in got.parts:
            for w in part.words:
                place = part.urn, part.passages[w.k][0], w.start
                if place in places or w.level is None and not (
                        names and w.read.key and vocab.kind(w.read.lemma, w.read.pos, bool(w.read.fixed)) == "name"):
                    continue
                places.add(place)
                if w.level is None:
                    add(f"N:{w.read.key}", w.read.lemma, w.read.pos, w.form, w.read.feats)
                else:
                    add(vocab.unit_for(w.read.key, w.form), w.read.lemma, w.read.pos, w.form, w.read.feats)
        for word in got.words:
            add(vocab.unit_for(match_key(word), word), word, "", word, "")
        for card_id in got.cards:
            unit = vocab.unit_of(card_id)
            if unit:
                word = headword(things, parse_unit(unit)[0])
                add(unit, word, "", parse_unit(unit)[1] or word, "")
        for form, word, pos in loose(things, entry, got):
            if vocab.kind(word, pos) == "word":
                add(vocab.unit_for(match_key(word), form), word, pos, form, "")
    return its, times


def headword(things: Things, key: str) -> str:
    """How a dictionary writes the headword with this key: rēx for rex."""
    lex = things.app.lexicon
    its = lex.entries(key) if lex.available_for(lang_of(key)) else []
    return next((e["head"] for e in its if match_key(e["head"]) == key), key)


def cards_of(things: Things, entries: list[dict]) -> list[int]:
    """The cards of what's connected, each once: those that are there themselves, and those of the words in the rest."""
    cards = things.app.vocab.cards
    out: dict[int, None] = {}
    for entry in flat(entries):
        got = gives(things, entry)
        if got.cards:
            out.update(dict.fromkeys(got.cards))
            continue
        for unit in words_of(things, [entry])[0]:
            out.update(dict.fromkeys(cards.get(unit, ())))
    return list(out)


def called(entry: dict) -> str:
    """What to call something that's connected."""
    if entry["kind"] in (HEADING, FRAME):
        return short(entry["text"], 60) or "A frame"
    if entry["title"]:
        return entry["title"]
    return short("".join(r.text for b in parse(entry["text"])[:1] for r in b.runs), 40) or "A text"


# ---------------------------------------------------------------- the nodes

def button(words: str, what: str) -> Run:
    """Something to click in a node. `what` is what do() is told."""
    return run(words, link=Link("do", what))


def buttons(*its: Run) -> Block:
    """Some of those in a row."""
    runs = [x for b in its for x in (b, run("      "))][:-1]
    return para(*runs)


class Working(Source):
    """A node that uses what's connected to it. `wants` says what to connect."""
    wants = "passages"
    what = "Put it on the graph, then connect things to it"

    @classmethod
    def of(cls, **more) -> dict:
        """What a node says that is one of these."""
        return {"kind": cls.kind, **more}

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        entries = of.get("with") or []
        its = self.made(things, of, entries) if entries else None
        if its is not None:
            return its
        blocks = [para(f"Connect {self.wants} to it.")]
        if entries:
            blocks = [para(f"There’s nothing it can use in what’s connected. Connect {self.wants} to it.")]
        return Shown(self.name, [*blocks, para(run("Pull a line from one of its dots, or to it.", look="muted"), gap=False)])

    def made(self, things: Things, of: dict, entries: list[dict]) -> Shown | None:
        """What it shows of what's connected; None if there's nothing in that for it."""
        raise NotImplementedError

    def do(self, things: Things, of: dict, what: str) -> Did | None:
        """Something in it was clicked."""
        return None

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        whole = of.get("all") is True
        return [Option("Everything on this graph", {**of, "all": not whole}, whole)]

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        its = [Offer(self.of(), self.name, self.about), *self.more_offers()]
        return [o for o in its if all(w in f"{o.name} {o.about}".casefold() for w in text.casefold().split())][:most]

    def more_offers(self) -> list[Offer]:
        """Others of its kind that there are to choose from."""
        return []


def words_table(things: Things, its: Iterable[Item], times: Counter | None = None) -> Block:
    """A table of words, with how well each is known and what it means."""
    rows = [[[run("")], [run("Word")], [run("Meaning")], *([[run("Times")]] if times else [])]]
    for w in its:
        form = parse_unit(w.unit)[1]
        rows.append([[run("●", look=things.level_run(w.level).look)], [run(w.form if form else w.lemma)],
                     [run(short(things.app.lexicon.gloss(w.lemma), 60), look="dim")],
                     *([[run(f"{times[w.unit]:,}")]] if times else [])])
    t = table(rows, ["left", "left", "left", *["right"] * bool(times)])
    t.sense = "words"
    return t


class InWords(Working):
    """Every word of what's connected, or only some."""
    kind, name = "inwords", "Get words"
    about = "Lists the words of what's connected"
    known_as = "words in this extract vocabulary list"
    size = (380.0, 300.0)
    WHICH = {"": "Every word", "new": "Not in your cards", "learning": "Those you don’t know well", "VERB": "Verbs",
             "NOUN": "Nouns", "ADJ": "Adjectives"}
    ORDER = {"": "As they come", "often": "The commonest first", "abc": "By the alphabet"}
    LETTERS = {"VERB": "v", "NOUN": "n", "ADJ": "a"}

    def _these(self, things: Things, of: dict, entries: list[dict]) -> tuple[list[Item], Counter]:
        which, order = text(of, "which", ""), text(of, "order", "")
        its, times = words_of(things, entries)
        out = [w for w in its.values() if self._wanted(things, w, which)]
        if order == "often":
            out.sort(key=lambda w: -times[w.unit])
        elif order == "abc":
            out.sort(key=lambda w: sort_key(w.lemma))
        return out, times

    def _wanted(self, things: Things, w: Item, which: str) -> bool:
        if which in ("new", "learning"):
            return w.level < (1 if which == "new" else KNOWN_FROM)
        if which not in self.LETTERS:
            return True
        if w.pos:
            return word_class(w.pos, lang_of(w.lemma)) == which
        return self.LETTERS[which] in things.app.forms.letters(lang_of(w.lemma), w.lemma)

    def made(self, things: Things, of: dict, entries: list[dict]) -> Shown | None:
        """See Working."""
        its, times = self._these(things, of, entries)
        every = sum(times.values())
        if not every:
            return None
        which, most = text(of, "which", ""), how_many(of, 40, 300)
        said = f"{len(its):,} different word{'s' * (len(its) != 1)}, in {every:,}" if not which else \
            f"{self.WHICH.get(which, '')}: {len(its):,}"
        blocks = [para(run(said, look="muted"))] + ([words_table(things, its[:most], times)] if its else [])
        if len(its) > most:
            blocks.append(para(run(f"and {len(its) - most:,} more", look="muted")))
        return Shown(self.name, blocks)

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        return Gives(words=[w.lemma for w in self._these(things, of, of.get("with") or [])[0]])

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        return [Option(name, {**of, "which": key}, key == (of.get("which") or ""), "Which words") for key, name in
                self.WHICH.items()] + \
            [Option(name, {**of, "order": key}, key == (of.get("order") or ""), "In which order") for key, name in
             self.ORDER.items()] + more_fewer(of, 40, 40, 300) + super().options(things, of)

    def more_offers(self) -> list[Offer]:
        """See Working."""
        return [Offer(self.of(which=k), f"{self.name}: {name.lower()}", self.about) for k, name in self.WHICH.items() if k]


class Count(Working):
    """How many words of what's connected are in each case, or tense, or are each part of speech."""
    kind, name = "count", "Count forms"
    about = "A chart of cases, tenses or moods"
    known_as = "count chart cases tenses"
    size = (380.0, 260.0)
    BY = {"case": "Case", "tense": "Tense", "mood": "Mood", "voice": "Voice", "person": "Person", "number": "Number",
          "gender": "Gender", "pos": "Part of speech"}

    def made(self, things: Things, of: dict, entries: list[dict]) -> Shown | None:
        """See Working."""
        by = text(of, "by", "case")
        if by not in self.BY:
            raise ValueError(by)
        counts, keys, places, every = [], {}, set(), 0
        for entry in entries:                           # (a frame is one side of it, with all that's in it)
            mine: Counter = Counter()
            for part in (p for g in all_gives(things, entry) for p in g.parts):
                lang = lang_of_urn(part.urn)
                for w in part.words:
                    place = part.urn, part.passages[w.k][0], w.start
                    if place in places or not w.read.pos:
                        continue
                    places.add(place)
                    every += 1
                    key = _parse(w.read.pos, w.read.feats, lang).get(by)
                    if key:
                        name = can_ask(lang)[by][key]
                        keys.setdefault(name, (list(can_ask(lang)[by]).index(key), key))
                        mine[name] += 1
            if mine:
                counts.append((called(entry), mine))
        if not every:
            return None
        total = sum((c for _, c in counts), Counter())
        order = sorted(total, key=lambda name: keys[name][0])
        colors = {"case": case_colors, "pos": pos_colors}.get(by, lambda store: {})(things.app.store)
        n = sum(total.values())
        blocks = [para(run(f"{n:,} of {every:,} words have one" if by != "pos" else f"{every:,} words", look="muted"))]
        if len(counts) > 1:
            rows = [[[run("")], *([run(short(name, 26))] for name, _ in counts)]]
            for name in order:
                rows.append([[run(name)], *([run(f"{c[name]:,}"), run(f"  {100 * c[name] / sum(c.values()):.0f}%",
                                                                      look="muted")]
                                            for _, c in counts)])
            blocks.append(table(rows, ["left", *["right"] * len(counts)]))
        bars = tuple((name, total[name], colors.get(keys[name][1], ""), f"{name}: {total[name]:,}") for name in order)
        return Shown(f"{self.name}: {self.BY[by].lower()}", blocks, chart=Chart(bars, rows=True) if len(counts) == 1 else None)

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        return [Option(name, {**of, "by": key}, key == of.get("by", "case"), "Count by") for key, name in self.BY.items()] + \
            super().options(things, of)

    def more_offers(self) -> list[Offer]:
        """See Working."""
        return [Offer(self.of(by=k), f"{self.name}: {name.lower()}", self.about) for k, name in self.BY.items() if k != "case"]


_parsed: dict[tuple, dict] = {}


def _parse(pos: str, feats: str, lang: str) -> dict[str, str]:
    """What there is to say of a parse, one thing at a time: {"case": "Gen", …}"""
    got = _parsed.get((pos, feats, lang))
    if got is None:
        got = _parsed[pos, feats, lang] = asked_of(pos, feats, lang)
    return got


class Compare(Working):
    """The words that passages share, and those that only one of them has."""
    kind, name = "compare", "Compare words"
    about = "What passages share, and don't"
    known_as = "compare shared"
    wants = "two or more passages"
    size = (420.0, 320.0)

    def _sides(self, things: Things, of: dict, entries: list[dict]) -> list[tuple[str, dict[str, Item]]]:
        every, out = of.get("every") is True, []
        for entry in entries:
            its, _ = words_of(things, [entry], names=True)
            if not every:
                its = {u: w for u,
                       w in its.items() if match_key(w.lemma) not in EVERYWHERE and (not w.pos or w.pos in CONTENT)}
            if its:
                out.append((called(entry), its))
        return out

    def made(self, things: Things, of: dict, entries: list[dict]) -> Shown | None:
        """See Working."""
        sides, most = self._sides(things, of, entries), how_many(of, 30, 300)
        if not sides:
            return None
        if len(sides) == 1:
            return Shown(self.name, [para(run(sides[0][0], look="muted")), para("Connect another, to compare it with.")])
        shared = self._shared(sides)
        blocks = [para(bold(f"In {'both' if len(sides) == 2 else 'all of them'}: {len(shared)}"))]
        blocks.append(self._list([sides[0][1][u] for u in shared], most) if shared else
                      para(run("No word but the commonest.", ITALIC, "muted"), gap=False))
        for n, (name, its) in enumerate(sides):
            others = {u for k, (_, x) in enumerate(sides) if k != n for u in x}
            only = [w for u, w in its.items() if u not in others]
            blocks.append(para(bold(f"Only in {name}: {len(only)}")))
            if only:
                blocks.append(self._list(only, most))
        return Shown(self.name, blocks)

    @staticmethod
    def _shared(sides: list) -> list[str]:
        return [u for u in sides[0][1] if all(u in its for _, its in sides[1:])]

    @staticmethod
    def _list(its: list[Item], most: int) -> Block:
        return para(run(", ".join(w.lemma for w in its[:most]) + (f" and {len(its) - most} more" if len(its) > most else "")),
                    gap=False)

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source. The words they share."""
        sides = self._sides(things, of, of.get("with") or [])
        return Gives(words=[sides[0][1][u].lemma for u in self._shared(sides)] if len(sides) > 1 else [])

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        on = of.get("every") is True
        return [Option("The commonest words too", {**of, "every": not on}, on), *more_fewer(of, 30, 30, 300),
                *super().options(things, of)]


class ToCards(Working):
    """The words of what's connected that you have no card for, ready to become cards."""
    kind, name = "tocards", "Make flashcards"
    about = "From the words you don't know"
    known_as = "cards from this new"
    wants = "passages, notes or words"
    size = (360.0, 280.0)
    LISTED = 12

    @staticmethod
    def to_learn(things: Things, entries: list[dict]) -> dict[str, ToLearn]:
        """What there is to make cards of, by language."""
        its, times = words_of(things, entries)
        out = {}
        for lang in LANGUAGES:
            mine = [w for w in its.values() if lang_of(w.lemma) == lang]
            if mine:
                new = {w.unit: (w.lemma, w.pos, w.form, w.feats) for w in mine if w.level == 0}
                every = sum(times[w.unit] for w in mine)
                offered = things.app.vocab.offered([(u, times[u]) for u in new])
                out[lang] = ToLearn(lang, offered, new, every - sum(times[u] for u in new), every)
        return out

    def made(self, things: Things, of: dict, entries: list[dict]) -> Shown | None:
        """See Working."""
        found = self.to_learn(things, entries)
        if not found:
            return None
        blocks, press = [], []
        n = sum(len(x.words) for x in found.values())
        blocks.append(para(bold(f"{n:,} word{'s' * (n != 1)}"), run("  not in your cards", look="dim")))
        for lang, its in found.items():
            for unit, _ in its.words[:self.LISTED]:
                front, back = things.app.vocab.offer_text(unit, *its.sample[unit])
                blocks.append(para(run(short(front, 36)), run(f"  {short(back, 70)}", look="dim"), gap=False))
            if len(its.words) > self.LISTED:
                blocks.append(para(run(f"and {len(its.words) - self.LISTED:,} more", look="muted"), gap=False))
            if its.words:
                press.append(button(f"Make {LANG_NAMES[lang] + ' ' if len(found) > 1 else ''}cards of them…", lang))
        if press:
            blocks.append(buttons(*press))
        else:
            blocks.append(para("Every word of it is in your cards.", gap=False))
        return Shown(self.name, blocks)

    def do(self, things: Things, of: dict, what: str) -> Did | None:
        """See Working."""
        its = self.to_learn(things, of.get("with") or []).get(what)
        return Did(act=("cards", its)) if its is not None and its.words else None

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        its = self.to_learn(things, of.get("with") or [])
        return Gives(words=[x.sample[u][0] for x in its.values() for u, _ in x.words])


class Review(Working):
    """A review of only the cards that are connected."""
    kind, name = "review", "Review cards"
    about = "Only the ones connected"
    known_as = "review these practise"
    wants = "cards, or words or passages that you have cards for,"
    size = (380.0, 190.0)
    AT_ONCE = 10                                        # new cards

    @staticmethod
    def _sorted(things: Things, entries: list[dict], now: float) -> tuple[list, list, list]:
        """(the cards that are due, those not studied yet, those that aren't due)"""
        due, new, rest = [], [], []
        things.app.vocab.refresh()
        for i in cards_of(things, entries):
            card = things.app.store.get(i)
            if card is not None and not card.off:
                (new if card.sched.state == "new" else due if card.sched.due <= now else rest).append(card)
        return due, new, rest

    def made(self, things: Things, of: dict, entries: list[dict]) -> Shown | None:
        """See Working."""
        import time
        due, new, rest = self._sorted(things, entries, time.time())
        every = [*due, *new, *rest]
        if not every:
            return None
        counts = Counter(0 if c in new else card_level(c.sched.state, c.sched.interval)
                         for c in every)
        said = [f"{len(x)} {name}" for x, name in ((due, "due"), (new, "not studied yet"), (rest, "not due yet")) if x]
        blocks = [para(bold(f"{len(every)} card{'s' * (len(every) != 1)}"), run("  " + ", ".join(said), look="dim"))]
        press = [(due, f"Review the {len(due)} due", "review"), (new, f"Learn {min(len(new), self.AT_ONCE)} new", "learn"),
                 (rest, f"Practise the {len(rest)} not due", "practise")]
        blocks.append(buttons(*(button(name, what) for its, name, what in press if its)))
        if rest:
            blocks.append(para(run("Practice doesn’t change when a card comes up next.", look="muted")))
        names = ("Not studied yet", "New / learning", "Young", "Growing", "Known")
        bars = tuple((names[n], counts[n], things.level_color(n), f"{names[n]}: {counts[n]}") for n in range(4, -1,
                                                                                                             -1) if counts[n])
        return Shown(self.name, blocks, chart=Chart(bars, True))

    def do(self, things: Things, of: dict, what: str) -> Did | None:
        """See Working."""
        import time
        due, new, rest = self._sorted(things, of.get("with") or [], time.time())
        its = {"review": due, "learn": new[:self.AT_ONCE], "practise": rest}.get(what)
        return Did(act=("review", [c.id for c in its], what == "practise")) if its else None


class Quiz(Working):
    """Asks what the words that are connected mean, one after another. It doesn't count for your cards."""
    kind, name = "quiz", "Quiz"
    about = "Hides the meanings and asks you"
    known_as = "test"
    wants = "words, cards, passages, or questions with their answers"
    size = (360.0, 210.0)
    lowest = 210.0                                      # (room for a question with its answer)
    MOST = 100

    def asked(self, things: Things, of: dict) -> list[tuple[str, str]]:
        """What there is to ask: [(the question, the answer)], as they're on the graph."""
        out: dict[str, str] = {}
        for entry in flat(of.get("with") or []):
            got = gives(things, entry)
            for i in got.cards:
                card = things.app.store.get(i)
                if card is not None:
                    out.setdefault(card.front.strip(), card.back.strip())
            if entry["kind"] == TEXT and entry.get("cover"):
                its = parse(entry["text"])
                cut = next((k for k, b in enumerate(its) if b.kind == "rule" and k), None)
                if cut is not None:
                    out.setdefault("\n".join(b.text for b in its[:cut]).strip(),
                                   "\n".join(b.text for b in its[cut + 1:]).strip())
                    continue
            if not got.cards:
                for w in words_of(things, [entry])[0].values():
                    gloss = things.app.lexicon.gloss(w.lemma)
                    if gloss and (w.level < KNOWN_WELL or of.get("easy") is True or not got.parts):
                        out.setdefault(w.lemma, gloss)
        its = [(q, a) for q, a in out.items() if q and a]
        return [(a, q) for q, a in its] if of.get("back") is True else its

    def made(self, things: Things, of: dict, entries: list[dict]) -> Shown | None:
        """See Working."""
        its = self.asked(things, of)
        if not its:
            return None
        now = of.get("now") or {}
        left, missed, knew = now.get("left"), now.get("missed", []), now.get("knew", 0)
        if left is None or now.get("of") != len(its) or any(k >= len(its) for k in [*left, *missed]):
            # (it hasn't begun, or something else is connected now)
            return Shown(self.name, [para(bold(f"{len(its)} to ask" if len(its) <= self.MOST else
                                               f"{len(its)} to ask, {self.MOST} at a time")),
                                     para(run("It doesn’t change when your cards come up.", look="muted"), gap=False),
                                     buttons(button("Begin", "begin"))])
        done = knew + len(missed)
        if not left:
            blocks = [para(bold(f"{knew} of {done} known"))]
            blocks += [para(run(short(its[k][0], 60)), run(f"  {short(its[k][1], 90)}", look="dim"), gap=not n)
                       for n, k in enumerate(missed[:20])]
            return Shown(self.name, [*blocks, buttons(*([button("Those you missed", "missed")] if missed else []),
                                                      button("All again", "begin"))])
        question, answer = its[left[0]]
        first, *more = question.split("\n")
        blocks = [para(run(f"{done + 1} of {done + len(left)}" + (f"  ·  {knew} known" if done else ""), look="muted")),
                  head(first) if len(first) < 40 else para(bold(first)), *(para(line, gap=False) for line in more)]
        if now.get("open"):
            blocks += [para(line, gap=not n) for n, line in enumerate(answer.split("\n"))]
            blocks.append(buttons(button("I knew it", "knew"), button("I didn’t", "missed-it")))
        else:
            blocks.append(buttons(button("Show the answer", "open")))
        return Shown(self.name, blocks)

    def do(self, things: Things, of: dict, what: str) -> Did | None:
        """See Working."""
        now = dict(of.get("now") or {})
        if what in ("begin", "missed"):
            n = len(self.asked(things, of))
            its = list(range(n)) if what == "begin" else list(now.get("missed", []))
            random.shuffle(its)
            return Did(now={"left": its[:self.MOST], "missed": [], "knew": 0, "of": n})
        if not now.get("left"):
            return None
        if what == "open":
            return Did(now={**now, "open": True})
        k, *left = now["left"]
        if what == "knew":
            return Did(now={**now, "left": left, "open": False, "knew": now["knew"] + 1})
        return Did(now={**now, "left": left, "open": False, "missed": [*now["missed"], k]})

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        on = of.get("back") is True
        easy = of.get("easy") is True
        return [Option("Show the meaning, and ask for the word", {**of, "back": not on}, on),
                Option("Words of a passage that you know well too", {**of, "easy": not easy}, easy),
                *super().options(things, of)]


SOURCES = [InWords(), Count(), Compare(), ToCards(), Review(), Quiz()]
