"""Nodes of the grammars, of what you've written yourself, and of how you're getting on."""
from __future__ import annotations

import os
import time
from datetime import datetime

from scriptorium.core.look_back import look_back, week
from scriptorium.core.scheduler import DAY, day_start_after
from scriptorium.core.vocab import LEVEL_NAMES, card_level
from scriptorium.grammar import links
from scriptorium.lang.terms import SUBJECTS
from scriptorium.notebook.markdown import BOLD, ITALIC, Block, Link, Run
from scriptorium.notebook.nodes.base import (Chart, Gives, Offer, Option, Shown, Source, Things, head, number, of_quote, para,
                                             run, short, table, text)
from scriptorium.notebook.nodes.texts import matching, quote_blocks
from scriptorium.texts import quotes as saved

BOOKS = {"smyth": ("Smyth", "grc"), "ag": ("Allen & Greenough", "la")}
LANGS = {"grc": "Greek", "la": "Latin"}
# how a grammar's styles are written here: (style, look)
STYLES = {"g": ("", ""), "gb": (BOLD, ""), "la": (ITALIC, ""), "lab": (BOLD, ""), "b": (BOLD, ""), "i": (ITALIC, "dim"),
          "tr": (ITALIC, "dim"), "c": ("", "muted"), "num": (BOLD, "")}


class Section(Source):
    """A section of a grammar, or one paragraph of it."""
    kind, name = "section", "Grammar rule"
    about = "From Smyth or Allen & Greenough"
    known_as = "grammar section smyth"
    what = "Which section? A number, or words to look for"
    size = (420.0, 260.0)

    @staticmethod
    def of(book: str, n: str) -> dict:
        """What a node says that is of this section."""
        return {"kind": "section", "book": book, "n": n}

    @staticmethod
    def _book(things: Things, name: str) -> links.Book | None:
        return links.opened(things.app.dir, name) if name in BOOKS else None

    def _blocks(self, things: Things, of: dict) -> tuple[links.Book, int, list] | None:
        book, n = self._book(things, text(of, "book")), text(of, "n")
        ord_ = book.resolve(n) if book is not None and n else None
        its = book.blocks([ord_]) if ord_ is not None else []
        return (book, ord_, its[0][2]) if its else None

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        its = self._blocks(things, of)
        if its is None:
            return None
        book, ord_, blocks = its
        name, lang = BOOKS[of["book"]]
        only, out = of.get("only"), []
        if isinstance(only, int) and not isinstance(only, bool) and 0 <= only < len(blocks):
            blocks = blocks[only:only + 1]
        for kind, data in blocks:
            if kind == "t":
                wide = max(len(row) for row in data)
                rows = [[[self._run(r, of["book"]) for r in cell] for cell in row] + [[]] * (wide - len(row)) for row in data]
                out.append(table(rows))
            else:
                out.append(Block("head" if kind == "h" else "para", 0, [self._run(r, of["book"]) for r in data],
                                 level=4 if kind == "h" else 0, gap=True))
        headings = book.headings(ord_)
        if headings:
            out.append(para(run(" › ".join(headings[-2:]), look="muted")))
        return Shown(f"{name} {book.number_label(of['n'])}", out, opens=("section", lang, of["n"]))

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        return Gives(sections=[(of["book"], of["n"])] if self._blocks(things, of) is not None else [])

    @staticmethod
    def _run(r: list, book: str) -> Run:
        words, style = r[0], r[1]
        if style == "r" and any(c.isdigit() for c in words):        # to another section: by its number
            n = "".join(c if c.isdigit() else " " for c in words).split()[0]
            return run(words, link=Link("section", book, n))
        if style == "x":
            style = r[3] if len(r) > 3 else ""
        its, look = STYLES.get(style, ("", ""))
        return run(words, its, look)

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        its = self._blocks(things, of)
        if its is None or len(its[2]) < 2:
            return []
        whole = {k: v for k, v in of.items() if k != "only"}
        out = [Option("All of it", whole, "only" not in of, "How much of it")]
        for n, (kind, data) in enumerate(its[2][:30]):
            words = "".join(r[0] for r in data) if kind != "t" else "Table: " + " ".join(r[0] for c in data[0] for r in c)
            out.append(Option(short(words, 60), {**whole, "only": n}, of.get("only") == n, "How much of it"))
        return out

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        from scriptorium.grammar.books import Grammar
        path, out = os.path.join(things.app.dir, "grammar.db"), []
        if not text.strip() or not os.path.exists(path):
            return out
        g = Grammar(path)
        try:
            for book in BOOKS:
                its = self._book(things, book)
                if its is None:
                    continue
                n = "".join(c for c in text if c.isalnum()) if any(c.isdigit() for c in text) else ""
                n = n.removeprefix("Smyth").removeprefix("smyth").removeprefix("AG").removeprefix("ag")
                ord_ = its.resolve(n) if n else None
                found = [(n, ord_)] if ord_ is not None else []
                if not n:
                    found += [(r["n"], r["ord"]) for r in g.search(book, text, most // 2) if r["n"]]
                for number_, o in found:
                    said = "".join(r[0] for _, _, bs in its.blocks([o]) for kind, data in bs[:1] if kind != "t" for r in data)
                    out.append(Offer(self.of(book, number_), f"{BOOKS[book][0]} {its.number_label(number_)}", short(said, 90)))
        finally:
            g.close()
        out.sort(key=lambda o: text.strip().casefold() not in o.about.casefold())       # (those that begin with it)
        return out[:most]


class TermNode(Source):
    """A term of grammar in plain English."""
    kind, name = "term", "Grammar term"
    about = "In plain English"
    known_as = "term in plain english definition"
    what = "Which term?"
    size = (300.0, 150.0)

    @staticmethod
    def of(term: str) -> dict:
        """What a node says that is of this one."""
        return {"kind": "term", "term": term}

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        term = text(of, "term")
        its = next((terms[term] for terms in SUBJECTS.values() if term in terms), None)
        if its is None:
            return None
        study = things.app.store.languages()
        blocks = [head(term[:1].upper() + term[1:], 3), para(its.what)]
        for lang, example in its.examples.items():
            if lang in study:
                blocks.append(para(run(f"{LANGS[lang]}: ", look="muted"), run(example), gap=lang == next(iter(its.examples))))
        return Shown("", blocks, opens=("term", term))

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        want = text.casefold().split()
        its = [(term, t) for terms in SUBJECTS.values() for term, t in terms.items()]
        its = [x for x in its if all(w in x[0].casefold() for w in want)] or [x for x in its if all(w in x[1].what.casefold()
                                                                                                    for w in want)]
        return [Offer(self.of(term), term, short(t.what, 90)) for term, t in its[:most]]


class Written(Source):
    """A sentence you've written and saved on the Production tab, with what the checker said of it."""
    kind, name = "written", "My sentence"
    about = "With what the checker says"
    known_as = "production sentence composition"
    nothing = "You haven’t saved any sentences yet."
    size = (360.0, 170.0)

    @staticmethod
    def of(row: dict, said: list[str] | None = None) -> dict:
        """What a node says that is of this one (as Store.compositions() has it). `said` is what the checker had to say."""
        return {"kind": "written", "id": row["id"], "lang": row["lang"], "text": row["text"][:200],
                **({"said": [s[:400] for s in said[:20]]} if said is not None else {})}

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source. What the checker said only goes with the sentence as it was then."""
        i, begun = number(of, "id"), text(of, "text")
        row = next((r for r in things.app.store.compositions() if r["id"] == i), None)
        if row is None:
            return None
        blocks = [para(line, gap=not k) for k, line in enumerate(row["text"].strip().split("\n"))]
        said = of.get("said")
        if isinstance(said, list) and row["text"][:200] == begun:
            its = [s for s in said if isinstance(s, str)]
            blocks += [Block("para", 0, [run(s, look="dim")], mark="•", depth=1, gap=not k) for k, s in enumerate(its)] or \
                [para(run("The checker found nothing to say.", ITALIC, "muted"))]
        return Shown(f"Your {LANGS.get(row['lang'], '')} sentence".replace("  ", " "), blocks, opens=("written", row["id"]))

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        want = text.casefold().split()
        its = [r for r in things.app.store.compositions() if all(w in r["text"].casefold() for w in want)]
        return [Offer(self.of(r), short(r["text"], 60), LANGS.get(r["lang"], "")) for r in its[:most]]


class Translated(Source):
    """A sentence of a text and what you made of it, from the Sentences tab."""
    kind, name = "translation", "My translation"
    about = "Beside the original"
    known_as = "your translation"
    nothing = "You haven’t translated any sentences yet."
    size = (380.0, 170.0)

    @staticmethod
    def of(m) -> dict:
        """What a node says that is of this one."""
        return {"kind": "translation", "urn": m.quote.urn, "cite": m.quote.cite, "text": m.quote.text}

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        its = of["text"]
        if not isinstance(its, str):
            raise ValueError("text")
        m = things.app.my_translations.of(text(of, "urn"), its, text(of, "cite"))
        if m is None:
            return None
        blocks = quote_blocks(m.quote) + [para(line, gap=not k) for k, line in enumerate(m.mine.strip().split("\n"))]
        q = m.quote
        return Shown(f"{q.source} {q.cite}".strip(), blocks, q, opens=("translation", m.id))

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        its = self.shown(things, of)
        return of_quote(things, its.quote) if its is not None else Gives()

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        its = [m for m in things.app.my_translations.all() if saved.matches(m.quote, text) or
               all(w in m.mine.casefold() for w in text.casefold().split())]
        return [Offer(self.of(m), short(m.quote.line, 60), short(m.mine, 80)) for m in its[:most]]


class Statistic(Source):
    """One of the numbers of the Statistics page, as it is now."""
    kind, name = "stats", "Statistics"
    about = "One number or chart"
    known_as = "chart progress"
    what = "Which one?"
    size = (360.0, 210.0)
    WHICH = {"learned": ("Words learned", "each week, for twelve weeks"), "reading": ("Reading",
                                                                                      "words a day, for thirty days"),
             "reviews": ("Reviews", "answers a day, for thirty days"), "due": ("Cards due", "in the next two weeks"),
             "levels": ("Your cards", "by level: how well you know them"), "known": ("How much of a text you know",
                                                                                     "by its words")}

    @staticmethod
    def of(which: str, urn: str = "", deck: str = "") -> dict:
        """What a node says that is of this one: of a text (`known`), or of a deck and not all your cards (`due`,
        `reviews`)."""
        return {"kind": "stats", "which": which, **({"urn": urn} if urn else {}), **({"deck": deck} if deck else {})}

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        which = text(of, "which")
        if which not in self.WHICH:
            return None
        title, about = self.WHICH[which]
        got = getattr(self, f"_{which}")(things, of)
        if got is None:
            return None
        bars, said = got[:2]
        if which == "known":
            title, about = got[2], "How much of it you know"
        elif which in ("due", "reviews") and of.get("deck"):
            title = f"{title}: {text(of, 'deck').replace('::', ' › ')}"
        return Shown(title, [para(said), para(run(about[:1].upper() + about[1:], look="muted"), gap=False)],
                     chart=Chart(tuple(bars), which in ("levels", "known")),
                     opens=("stats", {"reading": "reading", "learned": "week"}.get(which, "cards")))

    @staticmethod
    def _learned(things: Things, of: dict):
        now, bars, app = time.time(), [], things.app
        app.vocab.refresh()
        for back in range(11, -1, -1):
            a, b = week(now, back)
            n = len(look_back(app.store, a, b, app.vocab.unit_of).learned)
            bars.append((f"{datetime.fromtimestamp(a + DAY / 2):%d %b}" if back % 3 == 2 else "", n, "",
                         f"The week from {datetime.fromtimestamp(a + DAY / 2):%d %b}: {n} words"))
        return bars, f"{bars[-1][1]:.0f} this week, {sum(b[1] for b in bars):.0f} in twelve weeks"

    @staticmethod
    def _days(start: float, its: list, unit: str, now: int) -> list:
        """A bar for each of some days in a row; `now` is which of them is today."""
        bars = []
        for i, n in enumerate(its):
            d = datetime.fromtimestamp(start + i * DAY + DAY / 2)
            bars.append(("Today" if i == now else f"{d:%d %b}" if (i - now) % 7 == 0 else "", n, "",
                         f"{d:%a %d %b}: {n:,} {unit}{'s' * (n != 1)}"))
        return bars

    def _reading(self, things: Things, of: dict):
        now = time.time()
        its = [d.words for d in things.app.reading.days(now, 30)]
        return self._days(day_start_after(now, -29), its, "word", 29), f"{its[-1]:,} words today, {sum(its):,} in thirty days"

    @staticmethod
    def _counted(things: Things, of: dict) -> dict:
        """Store.stats(), of all your cards or of one deck."""
        deck = text(of, "deck", "") or None
        if deck is not None and not things.app.store.card_ids(deck):
            raise ValueError("deck")
        return things.app.store.stats(time.time(), deck)

    def _reviews(self, things: Things, of: dict):
        st = self._counted(things, of)
        return self._days(st["month_start"], st["per_day"], "answer", 29), \
            f"{st['reviewed_today']:,} today, {sum(st['per_day']):,} in thirty days"

    def _due(self, things: Things, of: dict):
        st = self._counted(things, of)
        n = st["review_due"]
        return self._days(st["today_start"], st["forecast"], "card", 0), f"{n:,} card{'s' * (n != 1)} due now"

    @staticmethod
    def _levels(things: Things, of: dict):
        counts = [0] * 5
        for r in things.app.store.q("SELECT state, interval, difficulty, lapses FROM cards WHERE off = 0"):
            counts[0 if r[0] == "new" else card_level(*r)] += 1
        names = ["Not studied yet", *LEVEL_NAMES[1:]]
        bars = [(names[n], c, things.level_color(n), f"{names[n]}: {c:,}") for n, c in reversed(list(enumerate(counts))) if c]
        return (bars, f"{counts[4]:,} known well, of {sum(counts):,}") if bars else None

    @staticmethod
    def _known(things: Things, of: dict):
        urn = text(of, "urn")
        work = things.work(urn)
        if work is None:
            return None
        cov = things.app.vocab.coverage(urn)
        bars = [(LEVEL_NAMES[n], c, things.level_color(n), f"{LEVEL_NAMES[n]}: {c:,}")
                for n, c in reversed(list(enumerate(cov.tokens_by_level))) if c]
        return bars, f"{cov.pct(1, tokens=True):.0f}% of its words are in your cards", things.called(work)

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        want = text.casefold().split()
        out = [Offer(self.of(k), name, about) for k, (name, about) in self.WHICH.items()
               if k != "known" and all(w in f"{name} {about}".casefold() for w in want)]
        return (out + [Offer(self.of("known", w["urn"]), things.called(w), "How much of it you know")
                       for w in matching(things, text)])[:most]


GRAMMAR = [Section(), TermNode()]
SOURCES = [Written(), Translated(), Statistic()]
