"""What the app has that can be put on a graph: a passage, a dictionary entry, a card, a statistic. Each kind is a Source
(base.py), and KINDS has them all."""
from __future__ import annotations

from typing import NamedTuple

from scriptorium.notebook.markdown import Block
from scriptorium.notebook.nodes import (both, documents, finding, kin, learning, manuscripts, progress, reading, scripted,
                                            texts, words, working)
from scriptorium.notebook.nodes.base import Chart, Failed, Helpers, NotYet, Offer, Option, Shown, Source, Things, para, run



class Category(NamedTuple):
    """Kinds of node that belong together, in the order they're listed in. `about` says what they are, in a few words."""
    key: str
    name: str
    about: str
    kinds: tuple[str, ...]


WORKING = [*working.SOURCES, *documents.SOURCES, scripted.Scripted()]
KINDS: dict[str, Source] = {s.kind: s for s in (
    *texts.SOURCES, *reading.SOURCES, *finding.SOURCES, *words.SOURCES, *kin.SOURCES, both.PAIR, *learning.GRAMMAR,
    finding.EXAMPLES, progress.LETTER, both.COUNTERPART, *manuscripts.SOURCES, *learning.SOURCES, *progress.SOURCES, *WORKING)}
# (a new kind goes in one of these too, or it isn't listed anywhere)
CATEGORIES: dict[str, Category] = {key: Category(key, name, about, tuple(kinds.split())) for key, name, about, kinds in (
    ("texts", "Texts", "Lines you read, and what's in them",
     "passage quote highlight highlights word clauses scan pair editions search rare text"),
    ("words", "Words", "One word, or several",
     "meaning entry card words forms parts family like mixup profile across name"),
    ("grammar", "Grammar", "Rules, terms and examples", "section term examples counterpart letter"),
    ("pages", "Manuscripts", "Pages, and what you read on them", "page cutout read"),
    ("study", "Study", "Your own work and progress", "written translation exercise goal next week stats"),
    ("actions", "Actions", "Connect things to one, and it does something with them",
     "inwords tocards quiz review compare count outline references sheet"),
    ("mine", "My nodes", "Nodes that you write yourself, in Lua", "script"))}
CATEGORY_OF: dict[str, str] = {kind: c.key for c in CATEGORIES.values() for kind in c.kinds}

__all__ = ["CATEGORIES", "CATEGORY_OF", "KINDS", "Chart", "Failed", "Helpers", "NotYet", "Offer", "Option", "Shown",
           "Source", "Things",
           "options",
           "shown"]
WRONG = (KeyError, ValueError, TypeError, IndexError, AttributeError, OverflowError)     # what a stranger's `of` can lead to


def shown(things: Things, of: dict) -> Shown | None:
    """What a node shows, by what it says it's of; or None if that isn't there any more, or it says something that can't be so
    (a graph can come from anybody): its copy is shown then. While it's still being worked out, it's `waiting`."""
    source = KINDS.get(of.get("kind")) if isinstance(of.get("kind"), str) else None
    if source is None:
        return None
    try:
        return source.shown(things, of)
    except NotYet:
        return Shown(source.name, [para(run(source.waits or "Looking…", look="muted"))], waiting=True)
    except Failed as e:
        return Shown(source.name, [para(run(f"This couldn’t be worked out just now: {e}", look="muted"))], waiting=True)
    except WRONG:
        return None


def options(things: Things, of: dict, blocks: list[Block] | None = None, clicked: int | None = None) -> list[Option]:
    """What can be changed about a node, for its menu: first about the paragraph that was clicked, by its number among those
    of its `blocks`. Nothing, while it's being worked out."""
    source, out = KINDS[of["kind"]], []
    try:
        block = paragraph(blocks or [], clicked) if clicked is not None else None
        out += source.options_at(things, of, block) if block is not None else []
        return out + source.options(things, of)
    except (NotYet, Failed, *WRONG):
        return out


def did_of(things: Things, of: dict, what: str) -> working.Did | None:
    """What comes of something that was clicked in a working node; None if nothing does."""
    source = KINDS.get(of.get("kind")) if isinstance(of.get("kind"), str) else None
    try:
        return source.do(things, of, what) if isinstance(source, working.Working) else None
    except (NotYet, Failed, *WRONG):
        return None


def paragraph(blocks: list[Block], n: int) -> Block | None:
    """The nth paragraph of some blocks, as a page has them set (layout.py: Page.texts). A cell of a table of words is that
    word's."""
    for b in blocks:
        if b.kind == "rule":
            continue
        if b.kind == "table":
            cells = [(row, cell) for row in b.rows for cell in row]
            if n < len(cells):
                row = cells[n][0]
                word = "".join(r.text for r in row[1]) if b.sense == "words" and row is not b.rows[0] and len(row) > 1 else ""
                return Block("para", 0, cells[n][1], sense=word)
            n -= len(cells)
        elif b.kind == "beside":
            for column in b.columns:
                its = paragraph(column, n)
                if its is not None:
                    return its
                n -= _count(column)
        elif n == 0:
            return b
        else:
            n -= 1
    return None


def _count(blocks: list[Block]) -> int:
    return sum(0 if b.kind == "rule" else sum(map(len, b.rows)) if b.kind == "table" else
               sum(map(_count, b.columns)) if b.kind == "beside" else 1 for b in blocks)
