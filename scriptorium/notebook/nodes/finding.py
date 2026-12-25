"""Nodes of what's found in your texts: a search, your highlights of a colour, a text's rare words, and examples of a rule."""
from __future__ import annotations

from collections import Counter
from itertools import zip_longest

from scriptorium.core.vocab import parse_unit
from scriptorium.grammar import links
from scriptorium.lang.languages import LANG_NAMES, LANGUAGES, lang_of, lang_of_urn
from scriptorium.notebook.markdown import BOLD, ITALIC, Block, Link
from scriptorium.notebook.nodes.base import (Gives, Offer, Option, Shown, Source, Things, bold, number, of_quote, para, run,
                                             short, table, text)
from scriptorium.notebook.nodes.kin import all_back, leaving_out, left_out
from scriptorium.notebook.nodes.learning import BOOKS, Section
from scriptorium.notebook.nodes.texts import matching
from scriptorium.texts import notes as highlights
from scriptorium.texts import search
from scriptorium.texts.passages import shorten
from scriptorium.texts.rare import FEW, by_headword, rare_words

SHOWN, MORE, MOST = 8, 8, 40                            # places a node shows at first, how many more at a time, and at most
ENOUGH = 6                                              # texts that examples of a rule are taken from
MOST_NOTES = 60                                         # highlights
RARE_SHOWN, RARE_MOST = 20, 200


def place_block(place, urn_named: bool = False, called: str = "") -> Block:
    """A place in a text (texts/concordance.py: Place): where it is, and its sentence with the words that were looked for."""
    said, words = shorten(" ".join(place.sentence.split("\n")), place.words or [(0, 0)], every=True)
    runs, at = [run(f"{called} {place.cite}".strip() or "Here", link=Link("text", place.urn, place.cite)), run("  ")], 0
    for a, b in words:
        if b > a >= at:
            runs += [run(said[at:a], look="dim"), run(said[a:b], BOLD)]
            at = b
    return para(*runs, run(said[at:], look="dim"))


def gather(its, enough: int = 0) -> tuple[list, int, int]:
    """What a search in the background tells: (the first places of every text, how many there are in all, in how many
    texts). The places are in the order to show them in when there isn't room for all: a first one from each text, then a
    second one. With `enough`, no more texts are looked in than have that many places each; then how many there are in all
    isn't known: -1."""
    by_text: dict[str, list] = {}
    times = texts = 0
    for kind, *more in its:
        if kind == "place":
            mine = by_text.setdefault(more[0].urn, [])
            if len(mine) < MOST:
                mine.append(more[0])
        elif kind == "work":
            times, texts = times + more[1], texts + 1
            if enough and texts >= enough and sum(map(len, by_text.values())) >= MOST:
                times = -1
                break
    rounds = zip_longest(*by_text.values())
    return [p for turn in rounds for p in turn if p is not None][:MOST], times, texts


def places_blocks(things: Things, found: tuple, most: int, none: str) -> list[Block]:
    """The places that were found, by text."""
    places, times, texts = found
    if not places:
        return [para(run(none, ITALIC, "muted"))]
    out = [para(run(f"{times:,} place{'s' * (times != 1)} in {texts} text{'s' * (texts != 1)}" if times >= 0 else
                    f"Some of the places in {texts} of your texts", look="muted"))]
    order, before = list(dict.fromkeys(p.urn for p in places)), ""
    for p in sorted(places[:most], key=lambda p: (order.index(p.urn), p.pidx, p.start)):
        if p.urn != before and texts > 1:
            work = things.work(p.urn)
            out.append(para(bold(things.called(work) if work is not None else p.urn)))
        before = p.urn
        out.append(place_block(p))
    if times < 0 or times > len(places[:most]):
        out.append(para(run("…", look="muted")))
    return out


def how_many(of: dict, usual: int = SHOWN, most: int = MOST) -> int:
    """How many places a node is to show."""
    return number(of, "most", 1, most) if "most" in of else usual


def more_fewer(of: dict, usual: int, step: int, most: int, there: int | None = None) -> list[Option]:
    """The two lines of a menu that have a node show more of what it has, or fewer."""
    now, out = how_many(of, usual, most), []
    if now < most and (there is None or there > now):
        out.append(Option("Show more", {**of, "most": min(most, now + step)}))
    if now > step:
        out.append(Option("Show fewer", {**of, "most": now - step}))
    return out


class Search(Source):
    """A search of your texts, that's done again when they change."""
    kind, name = "search", "Search results"
    about = "Kept up to date"
    known_as = "find concordance"
    what = "Which words? One, or up to three that are near each other"
    nothing = "Type a word, or a few."
    size = (470.0, 300.0)
    waits = "Searching…"

    @staticmethod
    def of(query: search.Query) -> dict:
        """What a node says that is of this search."""
        return {"kind": "search", "query": query.text()}

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        q = search.from_text(text(of, "query"))
        if q is None or q.lang not in LANGUAGES:
            return None
        most, title = how_many(of), q.said()
        found = self.found(things, of)
        blocks = [para(run(found, ITALIC, "muted"))] if isinstance(found, str) else \
            places_blocks(things, found, most, "None of the texts searched has that.")
        where = {"text": lambda: things.called(things.work(q.scope[1]) or {})}.get(q.scope[0], lambda: q.scope[1])()
        return Shown(f"{title}, in {where}" if where else f"{title}: your texts", blocks, opens=("search", q.text()))

    @staticmethod
    def found(things: Things, of: dict) -> tuple[list, int, int] | str:
        """What gather() makes of the search, or why nothing can be found."""
        q, lib = search.from_text(text(of, "query")), things.app.library

        def begin():
            things.app.vocab.refresh()
            parsed, urns, path = things.app.vocab.parsed(q.lang), search.in_scope(lib, q.scope), lib.path

            def do(stop):
                try:
                    return gather(search.find(path, q, parsed, urns, None, stop))
                except search.Unknown as e:
                    return f"None of your {LANG_NAMES[q.lang]} texts has the word {e}."
            return do
        return things.helpers.later(("search", q), (lib.stamp, things.app.vocab.parsed(q.lang)), begin)

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        return more_fewer(of, SHOWN, MORE, MOST)

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        words, out = text.replace("+", " ").split()[:search.MOST], []
        last = search.from_text(things.app.store.setting("search_query") or "")
        if not words and last is not None:
            return [Offer(self.of(last), last.said(), "What you searched for last, on the Library page")]
        lex = things.app.lexicon
        langs = [lang_of(text)] if not text.isascii() else sorted(
            (x for x in things.app.store.languages() if x in LANGUAGES),
            key=lambda x: not (words and lex.available_for(x) and lex.part(x).candidates(search.typed(words[0], x))))
        for lang in langs if words else ():
            name = LANG_NAMES[lang]
            its = [search.typed(w, lang) for w in words]
            if len(its) > 1:
                parts = tuple(search.Part(w) for w in its)
                exact = tuple(search.Part(w, True) for w in its)
                out += [Offer(self.of(search.Query(lang, exact, "next", ordered=True)), " ".join(its),
                              f"These words next to each other, as they’re typed · {name}"),
                        Offer(self.of(search.Query(lang, parts, "within", 10)), " + ".join(its),
                              f"In any form, within ten words of each other · {name}"),
                        Offer(self.of(search.Query(lang, parts, "sentence")), " + ".join(its),
                              f"In any form, in one sentence · {name}")]
            else:
                out += [Offer(self.of(search.Query(lang, (search.Part(its[0]),))), its[0], f"In any form · {name}"),
                        Offer(self.of(search.Query(lang, (search.Part(its[0], True),))), its[0],
                              f"Just as it’s typed; * stands for any letters · {name}")]
        return out[:most]


class Highlights(Source):
    """All your highlights of a colour, or in a text, or both."""
    kind, name = "highlights", "Highlight list"
    about = "All of one colour, or in one text"
    known_as = "all highlights of a colour marks"
    what = "Which colour, or which text?"
    nothing = "You haven’t highlighted anything yet."
    size = (420.0, 300.0)

    @staticmethod
    def of(color: str = "", urn: str = "") -> dict:
        """What a node says that is of these."""
        return {"kind": "highlights", **({"color": color} if color else {}), **({"urn": urn} if urn else {})}

    @staticmethod
    def _these(things: Things, of: dict) -> list:
        color, urn = text(of, "color", ""), text(of, "urn", "")
        its = highlights.narrow(things.app.notes.all(), urn=urn, color=color)
        return sorted(its, key=lambda n: (n.quote.source, n.quote.start))

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        its, color = self._these(things, of), text(of, "color", "")
        if not its:
            return None
        most = how_many(of, 20, MOST_NOTES)
        what = f"{highlights.COLORS[color]} highlights" if color else "Highlights"
        title = f"{what} in {its[0].quote.source}" if of.get("urn") else what
        blocks, before = [para(run(f"{len(its)} highlight{'s' * (len(its) != 1)}", look="muted"))], ""
        for n in its[:most]:
            if n.quote.source != before and not of.get("urn"):
                blocks.append(para(bold(n.quote.source)))
            before = n.quote.source
            blocks.append(para(run(n.quote.cite, link=Link("text", n.urn, n.quote.cite.split("–")[0])), run("  "),
                               run(short(n.quote.line, 160), back=things.paint.get(n.color, "")),
                               *([run("  " + short(n.text, 200), look="dim")] if n.text.strip() else [])))
        return Shown(title, blocks, opens=("highlights", color, text(of, "urn", "")))

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        its = [of_quote(things, n.quote) for n in self._these(things, of)[:how_many(of, 20, MOST_NOTES)]]
        return Gives(parts=[p for g in its for p in g.parts], quotes=[q for g in its for q in g.quotes])

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        every = {**{k: v for k, v in of.items() if k != "color"}}
        out = [Option("Every colour", every, not of.get("color"), "Colour")]
        out += [Option(name, {**of, "color": key}, of.get("color") == key, "Colour") for key,
                name in highlights.COLORS.items()]
        return out + more_fewer(of, 20, 20, MOST_NOTES, len(self._these(things, of)))

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        its = things.app.notes.all()
        want, out = text.casefold().split(), []
        for key, name in highlights.COLORS.items():
            n = sum(x.color == key for x in its)
            if n and all(w in f"{name} highlights".casefold() for w in want):
                out.append(Offer(self.of(key), f"{name} highlights", f"{n} in all your texts"))
        counts = Counter(x.urn for x in its)
        for work in matching(things, text):
            n = counts.get(work["urn"], 0)
            if n:
                out.append(Offer(self.of(urn=work["urn"]), things.called(work),
                                 f"{n} highlight{'s' * (n != 1)}, of every colour"))
        return out[:most]


class RareWordsNode(Source):
    """The words of a text, or of a book of it, that are in none of your others, or in hardly any."""
    kind, name = "rare", "Rare words"
    about = "In a text, or one book of it"
    known_as = "hapax"
    what = "Which text? With a book’s number, only that: Iliad 1"
    size = (380.0, 320.0)
    waits = "Comparing it with your other texts…"
    WHICH = {"only": "In none of your other texts", "few": "Rare anywhere"}

    @staticmethod
    def of(urn: str, part: str = "", which: str = "only") -> dict:
        """What a node says that is of these."""
        return {"kind": "rare", "urn": urn, "which": which, **({"part": part} if part else {})}

    def _found(self, things: Things, urn: str, part: str):
        """(texts/rare.py: RareWords, {a headword's key: how it's written})"""
        app, lang = things.app, lang_of_urn(urn)

        def begin():
            vocab, others = app.vocab, []
            whole = vocab.coverage(urn)
            mine = vocab.part_coverage(urn, part) if part else whole
            yield
            for w in things.works():
                if w["urn"] != urn and lang_of_urn(w["urn"]) == lang:
                    others.append(vocab.coverage(w["urn"]).counts)
                    yield
            if part:                                    # (the rest of the text is another text to a book of it)
                others.append(by_headword(whole.counts) - by_headword(mine.counts))
            heads = {parse_unit(u)[0]: lemma for u, (lemma, _, _) in mine.sample.items()}
            return rare_words(urn, mine.counts, others), heads
        return things.helpers.steps(("rare", urn, part), app.library.stamp, begin)

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        urn, part, which = text(of, "urn"), text(of, "part", ""), text(of, "which", "only")
        work = things.work(urn)
        if work is None or which not in self.WHICH or part and part not in things.app.library.parts(urn):
            return None
        rare, heads = self._found(things, urn, part)
        without = left_out(of)
        its = [w for w in (rare.only if which == "only" else rare.few) if heads.get(parse_unit(w.unit)[0], "") not in without]
        most = how_many(of, RARE_SHOWN, RARE_MOST)
        rows = [[[run("")], [run("Word")], [run("Meaning")], [run("Times")]]]
        for w in its[:most]:
            head = heads.get(parse_unit(w.unit)[0]) or parse_unit(w.unit)[0]
            level = things.level(head)
            rows.append([[run("●", look=things.level_run(level).look)], [run(head)],
                         [run(short(things.app.lexicon.gloss(head), 60), look="dim")], [run(f"{w.times}")]])
        where = f"none of your {rare.others} other texts" if which == "only" else \
            f"no more than {int(FEW * rare.out_of)} of the catalogue’s {rare.out_of:,}"
        blocks = [para(run(f"{len(its):,} words that are in {where}", look="muted"))]
        if rows[1:]:
            blocks.append(table(rows, ["left", "left", "left", "right"]))
            blocks[-1].sense = "words"
        return Shown(f"Rare words: {things.called(work)}{f' {part}' if part else ''}", blocks, opens=("rare", urn))

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        its = self.shown(things, of)
        rows = next((b.rows for b in its.blocks if b.kind == "table"), []) if its is not None else []
        return Gives(words=["".join(r.text for r in row[1]) for row in rows[1:]])

    def options_at(self, things: Things, of: dict, block: Block) -> list[Option]:
        """See Source."""
        return leaving_out(of, block)

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        now = of.get("which", "only")
        return [Option(name, {**of, "which": key}, key == now, "Which words") for key, name in self.WHICH.items()] + \
            more_fewer(of, RARE_SHOWN, RARE_SHOWN, RARE_MOST) + all_back(of)

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        words, part = text.split(), ""
        if len(words) > 1 and words[-1].isdigit():
            part = words.pop()
        out = []
        for w in matching(things, " ".join(words)):
            if not part or part in things.app.library.parts(w["urn"]):
                out.append(Offer(self.of(w["urn"], part), f"{things.called(w)}{f' {part}' if part else ''}",
                                 f"{w.get('n_tokens') or 0:,} words" if not part else f"Only book {part}"))
        return out[:most]


class Examples(Source):
    """Places in your own texts that show what a section of a grammar is about."""
    kind, name = "examples", "Examples"
    about = "Of a rule, from your texts"
    known_as = "examples from your texts"
    what = "Which rule? A section’s number, or words to look for"
    size = (470.0, 300.0)
    waits = "Looking for examples…"

    @staticmethod
    def of(it: links.Search) -> dict:
        """What a node says that is of this search from a grammar."""
        return {"kind": "examples", "book": it.book, "ref": it.entry.ref, "title": it.title}

    @staticmethod
    def _search(things: Things, of: dict) -> links.Search | None:
        book, ref, title = text(of, "book"), text(of, "ref"), text(of, "title")
        its = links.opened(things.app.dir, book) if book in BOOKS else None
        ord_ = its.resolve(ref) if its is not None else None
        found = its.searches(ord_) if ord_ is not None else []
        return next((x for x in found if (x.entry.ref, x.title) == (ref, title)), None)

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        it, lib = self._search(things, of), things.app.library
        if it is None:
            return None
        lang = BOOKS[it.book][1]

        def begin():
            parsed, lemmas, morphs = things.app.vocab.parsed(lang), lib.lemmas(), lib.morphs()
            path, folder = lib.path, things.app.dir
            return lambda stop: gather(links.find(path, it, links.morph_for(lang, folder), lemmas, morphs, None, None, stop,
                                                  parsed), ENOUGH)
        found = things.helpers.later(("examples", *it.key()), (lib.stamp, things.app.vocab.parsed(lang)), begin)
        blocks = places_blocks(things, found, how_many(of), "None of your texts has any.")
        return Shown(f"{it.title[:1].upper()}{it.title[1:]}", [para(run(f"{BOOKS[it.book][0]} {it.number}", look="muted")),
                                                               *blocks], opens=("section", lang, it.entry.ref.split("-")[0]))

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        return more_fewer(of, SHOWN, MORE, MOST)

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        out, seen = [], set()
        for o in Section().offers(things, text, 30):
            book = links.opened(things.app.dir, o.of["book"])
            ord_ = book.resolve(o.of["n"])
            for it in book.searches(ord_) if ord_ is not None else ():
                if it.key() not in seen:
                    seen.add(it.key())
                    out.append(Offer(self.of(it), f"{it.title[:1].upper()}{it.title[1:]}", f"{BOOKS[it.book][0]} {it.number}"))
        return out[:most]


SOURCES = [Search(), Highlights(), RareWordsNode()]
EXAMPLES = Examples()
