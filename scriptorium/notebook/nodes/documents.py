"""Working nodes that make something to keep of what's connected to them: an outline as one document, a list of works
cited, and a reading sheet to print."""
from __future__ import annotations

import re

from scriptorium.core.vocab import KNOWN_FROM
from scriptorium.lang.languages import match_key
from scriptorium.notebook.graph import APP, FRAME, HEADING, NOTE, PAD, TEXT, WEB
from scriptorium.notebook.markdown import BOLD, Block, Run, escaped, parse
from scriptorium.notebook.nodes.base import NOWHERE, Option, Shown, Things, para, run, short, text
from scriptorium.notebook.nodes.working import Did, Working, button, buttons, called, flat, gives, words_of
from scriptorium.texts import quote_export
from scriptorium.texts.quotes import Quote

GRAMMARS = {"smyth": "Smyth, Herbert Weir. *A Greek Grammar for Colleges*. New York: American Book Company, 1920.",
            "ag": "Greenough, J. B., et al., eds. *Allen and Greenough’s New Latin Grammar for Schools and Colleges*. Boston: Ginn, "
                  "1903."}


def cited(things: Things, entries: list[dict]) -> tuple[list[Quote], list[str], dict[str, list[str]]]:
    """(the quotes and passages in what's connected, the texts that are cited, {a grammar: its sections})"""
    quotes, urns, sections = [], {}, {}
    for entry in flat(entries):
        got = gives(things, entry)
        quotes += got.quotes
        urns.update(dict.fromkeys([*(q.urn for q in got.quotes), *got.urns]))
        for book, n in got.sections:
            if n not in sections.setdefault(book, []):
                sections[book].append(n)
    return quotes, list(urns), sections


def works_cited(things: Things, entries: list[dict]) -> list[tuple[str, str]]:
    """The works that are cited, for a list of them: [(the work and its edition, in Markdown, the places in it)]"""
    quotes, urns, sections = cited(things, entries)
    work_of = {q.urn: q.work for q in quotes}
    out = []
    for urn in urns:
        work = things.work(urn)
        its = work or work_of.get(urn)
        if its is None:
            continue
        said = quote_export.described(quote_export.source(urn, its, (work or {}).get("edition") or ""),
                                      lambda t: f"*{escaped(t)}*", escaped)
        out.append((said, "; ".join(dict.fromkeys(q.cite for q in quotes if q.urn == urn and q.cite))))
    out.sort(key=lambda x: match_key(x[0]))
    return out + [(GRAMMARS[book], "; ".join(f"§ {n}" for n in its)) for book, its in sections.items() if book in GRAMMARS]


def _runs(markdown: str) -> list[Run]:
    """A line of Markdown as runs."""
    its = [r for b in parse(markdown)[:1] for r in b.runs]
    for r in its:
        r.at = NOWHERE
    return its


class References(Working):
    """The works that the quotes and passages that are connected are from, for a list of works cited."""
    kind, name = "references", "Bibliography"
    about = "Works cited"
    known_as = "references citations works cited"
    wants = "quotes, passages or sections of a grammar"
    size = (440.0, 220.0)

    def made(self, things: Things, of: dict, entries: list[dict]) -> Shown | None:
        """See Working."""
        its = works_cited(things, entries)
        if not its:
            return None
        blocks = []
        for said, places in its:
            blocks.append(para(*_runs(said), *([run(f"  {places}", look="muted")] if places and of.get("places") is not False
                                               else [])))
        press = [button("Copy", "copy")] + ([button("Save with the quotes…", "save")] if cited(things, entries)[0] else [])
        return Shown(self.name, [*blocks, buttons(*press)])

    def do(self, things: Things, of: dict, what: str) -> Did | None:
        """See Working."""
        entries = of.get("with") or []
        if what == "save":
            return Did(act=("quotes", cited(things, entries)[0]))
        lines = ["".join(r.text for r in _runs(said)) + (f" [{places}]" if places and of.get("places") is not False else "")
                 for said, places in works_cited(things, entries)]
        return Did(act=("copy", "\n".join(lines)))

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        on = of.get("places") is not False
        return [Option("The places in each", {**of, "places": not on}, on), *super().options(things, of)]


class Outline(Working):
    """What's connected as one document, in the order it lies on the graph: from the top left, a frame at a time."""
    kind, name = "outline", "Outline"
    about = "Everything in order, to export"
    known_as = "essay document word"
    wants = "notes, texts and quotes, or frames with them,"
    size = (400.0, 320.0)
    writes = "title"
    what = "Put it on the graph, then connect things to it. Double-click it to give it a title"

    def made(self, things: Things, of: dict, entries: list[dict]) -> Shown | None:
        """See Working."""
        blocks, words = [], len(re.findall(r"\w+", self.document(things, of)[1]))
        self._lines(blocks, entries, "", 0)
        blocks.append(para(run(f"About {words:,} words", look="muted")))
        blocks.append(buttons(button("Save it…", "save"), button("Make a note of it", "note")))
        return Shown(self._title(of) or self.name, blocks)

    @staticmethod
    def _title(of: dict) -> str:
        return " ".join(text(of, "title", "").split())[:120]

    def _lines(self, blocks: list[Block], entries: list[dict], before: str, depth: int):
        for n, e in enumerate(entries, 1):
            number_ = f"{before}{n}"
            words = called(e) if e["kind"] not in (TEXT,) else short("".join(r.text for b in parse(e["text"])[:1] for r in b.runs),
                                                                    60) or "A text"
            strong = BOLD if e["kind"] in (HEADING, FRAME) else ""
            blocks.append(para("    " * depth, run(f"{number_}  ", look="muted"), run(words, strong), gap=False))
            self._lines(blocks, e.get("in", []), f"{number_}.", depth + 1)

    def document(self, things: Things, of: dict) -> tuple[str, str]:
        """(its title, all of it in Markdown)"""
        entries, name = of.get("with") or [], self._title(of)
        out = [f"# {escaped(name)}"] if name else []
        self._write(things, out, entries, 2)
        if of.get("cited") is True:
            its = works_cited(things, entries)
            if its:
                out += ["## Works cited", *(said for said, _ in its)]
        return name or "Outline", "\n\n".join(x for x in out if x.strip()) + "\n"

    def _write(self, things: Things, out: list[str], entries: list[dict], level: int):
        for e in entries:
            kind, words = e["kind"], e["text"].strip()
            if kind == HEADING:
                out.append(f"{'#' * min(6, level)} {escaped(words)}")
            elif kind == FRAME:
                out.append(f"{'#' * min(6, level)} {escaped(words)}" if words else "")
                self._write(things, out, e.get("in", []), level + 1)
            elif kind == NOTE:
                out += [f"{'#' * min(6, level)} {escaped(e['title'])}", words]
            elif kind == TEXT:
                out.append(words)
            elif kind == WEB:
                out.append(f"[{escaped(e['title'] or words)}](<{words}>)")
            elif kind == APP:
                out += self._thing(things, e, level)
            elif kind != PAD and words:                 # a picture, or another file
                out.append(f"![[{words}]]")

    @staticmethod
    def _thing(things: Things, e: dict, level: int) -> list[str]:
        """Something of the app's: a quote with where it's from, and the rest under what it's called."""
        got = gives(things, e)
        if got.quotes and e["of"].get("kind") in ("passage", "quote", "highlight"):
            out = []
            for q in got.quotes:
                out.append("\n".join(f"> {escaped(line)}" for line in q.text.split("\n")) + f"\n>\n> — {escaped(q.source)} "
                                                                                            f"{escaped(q.cite)}")
            return out
        return [f"{'#' * min(6, level)} {escaped(e['title'])}" if e["title"] else "", e["text"].strip()]

    def do(self, things: Things, of: dict, what: str) -> Did | None:
        """See Working."""
        return Did(act=(what, *self.document(things, of)))

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        on = of.get("cited") is True
        return [Option("With a list of works cited", {**of, "cited": not on}, on), *super().options(things, of)]


class SheetNode(Working):
    """The passages that are connected on a page to print, with room between the lines and the words you don't know under
    them."""
    kind, name = "sheet", "Print sheet"
    about = "Passages with their meanings, to print"
    known_as = "reading sheet pdf"
    size = (360.0, 200.0)
    WHICH = {"new": "Words that aren’t in your cards", "unknown": "Those too, and those you’re still learning",
             "all": "Every word"}
    BELOW = {"new": 1, "unknown": KNOWN_FROM, "all": 9}

    def parts(self, things: Things, of: dict) -> list:
        """The parts of texts that go on it."""
        return [p for e in flat(of.get("with") or []) for p in gives(things, e).parts]

    def made(self, things: Things, of: dict, entries: list[dict]) -> Shown | None:
        """See Working."""
        parts, which = self.parts(things, of), self._which(things, of)
        if not parts:
            return None
        its, _ = words_of(things, entries)
        n = sum(w.level < self.BELOW[which] and w.pos != "" for w in its.values())
        said = {"new": f"{n} that {'aren’t' if n != 1 else 'isn’t'} in your cards", "unknown": f"{n} you don’t know well",
                "all": f"all {n}"}[which]
        blocks = [para(run(f"{p.quote.source} {p.quote.cite}"), gap=not k) for k, p in enumerate(parts)]
        blocks.append(para(run(f"With what its words mean: {said}", look="dim")))
        return Shown(self.name, [*blocks, buttons(button("Open it to print", "sheet"))])

    def _which(self, things: Things, of: dict) -> str:
        which = text(of, "which", "") or things.app.store.setting("sheet_words")
        return which if which in self.WHICH else "new"

    def do(self, things: Things, of: dict, what: str) -> Did | None:
        """See Working."""
        parts = self.parts(things, of)
        return Did(act=("sheet", parts, self._which(things, of))) if parts else None

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        now = self._which(things, of)
        return [Option(name, {**of, "which": key}, key == now, "Which words") for key, name in self.WHICH.items()] + \
            super().options(things, of)


SOURCES = [Outline(), References(), SheetNode()]
