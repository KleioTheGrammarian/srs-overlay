"""Nodes of manuscripts: a whole page, fetched from the website of the library that has it, and what you've read on one."""
from __future__ import annotations

from scriptorium.lang.languages import lang_of_urn
from scriptorium.manuscripts import catalogue
from scriptorium.notebook.markdown import ITALIC, Link
from scriptorium.notebook.nodes.base import Offer, Shown, Source, Things, number, para, run, short, text
from scriptorium.notebook.nodes.reading import part_of, places
from scriptorium.texts.page_readings import PageReadings
from scriptorium.texts.transcribe import DIFFERS, EXTRA, MISSING, OUTSIDE, SHORT, SPELLED, Printed

COLORS = {DIFFERS: "yellow", MISSING: "pink", SHORT: "blue", SPELLED: "blue"}      # behind what isn't the same


def entry_of(urn: str, manifest: str) -> dict | None:
    """A text's manuscript, by the address of its list of pages."""
    return next((m for m in catalogue.shared().of(urn) if m["manifest"] == manifest), None)


def named(entry: dict) -> str:
    """What a manuscript is called: Venetus A."""
    return entry.get("name") or entry.get("shelfmark") or "Manuscript"


class PageNode(Source):
    """A page of a manuscript. The picture is put among the notes' own, so the graph keeps it."""
    kind, name = "page", "Manuscript page"
    about = "Fetched from the library's site"
    known_as = "whole manuscript page scan photo"
    what = "The page with which line? For example Il. 1.1"
    nothing = "Name a place in a text that has a manuscript listed."
    size = (360.0, 520.0)
    highest = 900.0
    waits = "Fetching the page from the library that has it…"

    @staticmethod
    def of(urn: str, manifest: str, canvas: str = "", at: tuple[int, int] | None = None) -> dict:
        """What a node says that is of a page, by its id; or of the page with a place of the text."""
        return {"kind": "page", "urn": urn, "manifest": manifest, **({"canvas": canvas} if canvas else {}),
                **({"at": list(at)} if at is not None else {})}

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        urn, address, canvas, file = text(of, "urn"), text(of, "manifest"), text(of, "canvas", ""), text(of, "file", "")
        entry = entry_of(urn, address)
        if entry is None:
            return None
        keep, title = {}, named(entry)
        if not file:
            its = things.helpers.page_picture(entry, of, self._which(things, entry, of))
            if isinstance(its, str):
                return Shown(title, [para(run(its, ITALIC, "muted"), run("  "), run("Get it", link=Link("get", "")))],
                             opens=("page", urn, address, canvas))
            man, k, picture = its
            page = man.pages[k]
            file = things.helpers.picture(f"{title} {page.label}", picture)
            canvas = page.id
            credit = " · ".join(x for x in (man.credit, man.rights) if x)
            keep = {"canvas": canvas, "file": file, "label": page.label[:60], "credit": credit[:300]}
        said = {**of, **keep}
        label = text(said, "label", "")
        blocks = [para(run(file, link=Link("image", file)))]
        blocks.append(para(run(" · ".join(x for x in (entry.get("shelfmark", ""), text(said, "credit", "")) if x),
                               look="muted")))
        return Shown(" ".join(x for x in (title, label) if x), blocks, opens=("page", urn, address, canvas), keep=keep)

    @staticmethod
    def _which(things: Things, entry: dict, of: dict):
        """What says which page of the manifest it is."""
        canvas = text(of, "canvas", "")
        if canvas:
            return lambda man: man.index_of(canvas)
        urn, (seq, letter) = of["urn"], (number({"n": of["at"][0]}, "n"), number({"n": of["at"][1]}, "n"))
        lib = things.app.library
        rows = lib.passages(urn)
        starts, _, at, total = catalogue.text_places(rows, lib.sections(urn))
        i = next((k for k, r in enumerate(rows) if r[0] >= seq), 0)
        own, pos = lib.manuscript_marks(urn, entry["manifest"]), starts[i] + letter

        def which(man) -> int | None:
            got = catalogue.Placement(entry, man, at, total, own).page_of(pos)
            return got[0] if got is not None else None
        return which

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        out = []
        for of in places(things, text, 4) if any(c.isdigit() for c in text) else ():
            part = part_of(things, of)
            for m in catalogue.shared().of(of["urn"]):
                out.append(Offer(self.of(of["urn"], m["manifest"], at=tuple(of["from"])), f"{named(m)}, {part.quote.source} "
                                                                                          f"{part.quote.cite.split('–')[0]}",
                                 short(" · ".join(x for x in (m.get("shelfmark", ""), m.get("date", "")) if x), 90)))
        return out[:most]


class ReadingNode(Source):
    """What you've read on a manuscript's page, beside the printed text."""
    kind, name = "read", "Transcription"
    about = "What you read, beside the printed text"
    known_as = "your manuscript reading"
    what = "Which text, or which words of yours?"
    nothing = "You haven’t read a manuscript’s page yet."
    size = (420.0, 260.0)
    waits = "Comparing it with the printed text…"

    @staticmethod
    def of(page: tuple[str, str, str]) -> dict:
        """What a node says that is of the reading of this page (texts/page_readings.py)."""
        return {"kind": "read", "urn": page[0], "manifest": page[1], "canvas": page[2]}

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        page = text(of, "urn"), text(of, "manifest"), text(of, "canvas")
        typed, lib = PageReadings(things.app.store).get(page), things.app.library
        if not typed:
            return None
        urn, entry = page[0], entry_of(page[0], page[1])
        man = things.helpers.manifest(entry) if entry is not None else None
        k = man.index_of(page[2]) if man is not None else None
        label = man.pages[k].label if k is not None else ""
        title = " ".join(x for x in ("What you read:", named(entry) if entry is not None else "", label) if x)
        opens = ("page", urn, page[1], page[2])
        if things.work(urn) is None:
            return Shown(title, [para(line, gap=not n) for n, line in enumerate(typed.split("\n"))], opens=opens)

        def begin():
            rows = lib.passages(urn)
            return lambda stop: (lambda its: (its, rows[its.place[0]][0]) if its is not None else None)(
                Printed(rows, lang_of_urn(urn)).read(typed))
        got = things.helpers.later(("read", *page), (lib.stamp, typed), begin)
        if got is None:
            return Shown(title, [*(para(line, gap=not n) for n, line in enumerate(typed.split("\n"))),
                                 para(run("It wasn’t found in the printed text.", ITALIC, "muted"))], opens=opens)
        its, _ = got
        blocks = [para(run(f"{its.cites[0]}–{its.cites[1]}".strip("–") if its.cites[0] != its.cites[1] else its.cites[0],
                           link=Link("text", urn, its.cites[0])),
                       run(f"  {its.same} of its {its.letters} letters are as they’re printed", look="muted")), para(gap=True)]
        for words, state in its.pieces:
            for n, line in enumerate(words.split("\n")):
                if n:
                    blocks.append(para(gap=False))
                if line:
                    blocks[-1].runs.append(run(line, look="muted" if state == OUTSIDE else "",
                                               back=things.paint.get(COLORS.get(state, ""), "")))
        others = [w for w in its.words if w.state in (DIFFERS, SPELLED, EXTRA)]
        if others:
            blocks.append(para(run("You have: ", look="muted"), run(", ".join(
                f"{w.mine} for {w.printed}" if w.printed else w.mine for w in others[:20]))))
        return Shown(title, blocks, opens=opens)

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        want, out = text.casefold().split(), []
        for page, typed in PageReadings(things.app.store).all():
            work, entry = things.work(page[0]), entry_of(page[0], page[1])
            name = ", ".join(x for x in (things.called(work) if work is not None else "", named(entry) if entry else "") if x)
            if all(w in f"{name} {typed}".casefold() for w in want):
                out.append(Offer(self.of(page), name or "A manuscript", short(typed, 90)))
        return out[:most]


SOURCES = [ReadingNode(), PageNode()]
