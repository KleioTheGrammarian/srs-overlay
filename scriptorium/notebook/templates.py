"""Templates: graphs and notes to begin with, made for a passage, a word or a subject that's asked for, and your own, which are
the notes and graphs in a folder called Templates.

One for a graph is a Plan: frames beside each other, with columns of things in them. How large the things are is only
known once they're set, so the window (ui/graph/planned.py) puts them in their places."""
from __future__ import annotations

import re
import time
from collections.abc import Callable
from typing import NamedTuple

from scriptorium.lang.languages import LANG_NAMES, lang_of
from scriptorium.notebook.files import GRAPH, INK, Notebook, inside, is_graph
from scriptorium.notebook.nodes import KINDS
from scriptorium.notebook.nodes.base import Things
from scriptorium.notebook.nodes.both import across_of, studies_both
from scriptorium.notebook.nodes.words import looked_up
from scriptorium.texts.across import SIDES
from scriptorium.texts.passages import is_verse

FOLDER = "Templates"                                    # where yours are
FIELD = re.compile(r"\{\{(date|name)\}\}")
MOST_LINES = 60                                         # of a passage, in a note


class Ask(NamedTuple):
    """Something a template wants to know. kind: "passage", "word" or "subject" (anything). It can be left out if it's not
    `needed`."""
    key: str
    says: str
    kind: str
    needed: bool = True


class Got(NamedTuple):
    """What was typed for one, understood: what a node of it is of (or for a word or a subject, its words), and what to call
    it."""
    its: object
    name: str


class Item(NamedTuple):
    """Something to put on a graph: a quick text's Markdown, or what a node of the app's is of. `key` is what lines call it."""
    key: str
    its: str | dict
    wide: float = 0.0


class Frame(NamedTuple):
    """A frame: its title, its colour, and its columns."""
    title: str
    color: str
    columns: list[list[Item]]


class Plan(NamedTuple):
    """A graph to be laid out: rows of frames, and lines (from which item, to which, what's on it)."""
    heading: str
    rows: list[list[Frame]]
    lines: list[tuple[str, str, str]]


class Template(NamedTuple):
    """One of those that come with Scriptorium. `make` gives a Plan, or a note's text; `path` is where one of yours is."""
    key: str
    name: str
    about: str
    graph: bool
    asks: tuple[Ask, ...] = ()
    make: Callable[[Things, dict[str, Got]], Plan | str] | None = None
    path: str = ""


def understood(things: Things, ask: Ask, typed: str) -> Got | None:
    """What was typed for something that's asked; None if it's nothing that's known."""
    typed = typed.strip()
    if not typed:
        return None
    if ask.kind == "passage":
        its = KINDS["passage"].offers(things, typed, 1)
        return Got(its[0].of, its[0].name) if its else None
    if ask.kind == "word":
        words = looked_up(things, typed, 1)
        return Got(words[0], words[0]) if words else None
    return Got(typed, typed)


# ---------------------------------------------------------------- graphs

def _shown(things: Things, of: dict) -> bool:
    return KINDS[of["kind"]].shown(things, of) is not None


def _passage_study(things: Things, got: dict[str, Got]) -> Plan:
    of, name = got["passage"]
    part = things.part(of["urn"], tuple(of["from"]), tuple(of["to"]))
    first = [Item("passage", of)]
    if part is not None and is_verse(part.passages[part.first[0]:part.last[0] + 1]):
        first.append(Item("scan", {**of, "kind": "scan"}))
    return Plan(name, [[
        Frame("The passage", "5", [first]),
        Frame("Its words", "4", [[Item("words", KINDS["inwords"].of())], [Item("cards", KINDS["tocards"].of())]]),
        Frame("What I see", "3", [[
            Item("happens", "**What happens**\n\n"), Item("notable", "**Words that matter, and why**\n\n- "),
            Item("grammar", "**Grammar to look at**\n\n- [ ] ")]]),
        Frame("What I make of it", "6", [[
            Item("means", "**What it's saying**\n\n"), Item("asks", "**What I'd still like to know**\n\n- ")]])]],
        [("passage", "words", ""), ("passage", "cards", ""), ("happens", "means", ""), ("notable", "means", "")])


def _word_study(things: Things, got: dict[str, Got]) -> Plan:
    word, lang = got["word"].its, lang_of(got["word"].its)
    lex = things.app.lexicon.part(lang)
    entry = next((e for name in (lex.SMALL, lex.BIG) for e in lex.entries(word, name) if e["head"] == word), None)
    first = [Item("entry", KINDS["entry"].of(entry) if entry is not None else KINDS["meaning"].of(word))]
    if things.app.forms.available(lang) and things.app.forms.letters(lang, word):
        first.append(Item("forms", KINDS["forms"].of(lang, word)))
    akin = [Item("family", KINDS["family"].of(word))] if _shown(things, KINDS["family"].of(word)) else []
    akin.append(Item("like", {**KINDS["like"].of([word]), "fill": True}))
    lines = [("entry", akin[0].key, ""), ("there", "sense", "")]
    across = across_of(things) if studies_both(things) else None
    other = across.word(word) if across is not None else None
    said = across.said_of(other, 1) if other is not None else []
    if said:
        pair = {lang: other.head, SIDES[lang].other: said[0]}
        akin.append(Item("across", KINDS["across"].of(*(pair[x] for x in SIDES))))
    used = [[Item("profile", KINDS["profile"].of(word))]] if things.app.library.available else []
    return Plan(word, [[
        Frame("The word", "5", [first]), Frame("Its relatives", "4", [akin]),
        *([Frame("Where it comes", "6", used)] if used else []),
        Frame("What it means", "3", [[
            Item("there", "**Where I met it**\n\n"), Item("sense", "**What it means there, and why not something else**\n\n"),
            Item("mine", "**In my own words**\n\n")]])]], lines)


def _two_passages(things: Things, got: dict[str, Got]) -> Plan:
    a, b = got["one"], got["other"]
    return Plan(f"{a.name} and {b.name}", [[
        Frame("One", "5", [[Item("a", a.its)]]), Frame("The other", "4", [[Item("b", b.its)]]),
        Frame("What they share", "6", [[Item("shared", KINDS["compare"].of())]])],
        [Frame("What it comes to", "3", [
            [Item("same", "**What's the same**\n\n- ")], [Item("other", "**What's different**\n\n- ")],
            [Item("why", "**Why it matters**\n\n")]])]],
        [("a", "shared", ""), ("b", "shared", "")])


def _essay(things: Things, got: dict[str, Got]) -> Plan:
    points = [Frame(f"{n} point", "5", [[
        Item(f"point{k}", f"**{n} point**\n\n"), Item(f"proof{k}",
                                                      "**What shows it**\n\nPut a passage or a quote here, and pull a line "
                                                              "from it."),
        Item(f"but{k}", "**What could be said against it**\n\n")]]) for k, n in enumerate(("First", "Second", "Third"))]
    return Plan(got["subject"].name, [
        [Frame("Opening", "3", [[Item("asks", "**The question**\n\n"), Item("thesis", "**What I'll say**\n\n")]]), *points,
         Frame("Ending", "3", [[Item("end", "**What follows from it**\n\n")]])],
        [Frame("The whole of it", "6", [[Item("outline", {**KINDS["outline"].of(), "title": got["subject"].name})],
                                       [Item("cited", KINDS["references"].of())]])]],
        [("asks", "thesis", ""), *((a, b, "") for a, b in (("thesis", "point0"), ("point0", "point1"), ("point1", "point2"),
                                                          ("point2", "end"))),
         *((x, "outline", "") for x in ("thesis", "point0", "point1", "point2", "end"))])


# ---------------------------------------------------------------- notes

def _quoted(things: Things, of: dict) -> str:
    """A passage as a quotation in Markdown."""
    part = things.part(of["urn"], tuple(of["from"]), tuple(of["to"]))
    if part is None:
        return ""
    rows = [r[3] for r in part.passages[part.first[0]:part.last[0] + 1] if r[2] in ("l", "p")][:MOST_LINES]
    return "\n".join(f"> {' '.join(r.split())}" + "  " * (n + 1 < len(rows)) for n, r in enumerate(rows)) + "\n"


def _passage_notes(things: Things, got: dict[str, Got]) -> str:
    of, name = got["passage"]
    return (f"{_quoted(things, of)}\n{name}\n\n## What happens\n\n\n"
            "## Words\n\n| Word | Here it means |\n| --- | --- |\n|  |  |\n\n## Grammar\n\n- [ ] \n\n## What I make of it\n\n")


def _word_notes(things: Things, got: dict[str, Got]) -> str:
    word = got["word"].its
    gloss = things.app.lexicon.gloss(word) or ""
    return (f"**{word}** ({LANG_NAMES[lang_of(word)]}){': ' + gloss if gloss else ''}\n\n## Where I met it\n\n- \n\n"
            "## What it means there\n\n\n## Words it's near\n\n- \n\n## Not to be mixed up with\n\n- \n")


def _journal(things: Things, got: dict[str, Got]) -> str:
    return (f"*{_today()}*\n\n**Read:** \n\n## What happened\n\n\n## New words\n\n- \n\n"
            "## What was hard\n\n- [ ] \n\n## Next time\n\n")


def _lesson(things: Things, got: dict[str, Got]) -> str:
    return (f"*{_today()}*\n\n## What we did\n\n- \n\n## Rules\n\n\n## Examples\n\n> \n\n## For next time\n\n- [ ] \n")


def _today() -> str:
    return time.strftime("%d %B %Y").lstrip("0")


PASSAGE = Ask("passage", "Which lines? For example Il. 1.1-7", "passage")
WORD = Ask("word", "Which word? Greek, Beta Code or Latin", "word")
TEMPLATES = (
    Template("passage", "Passage study",
             "A passage with its scansion, the words you don't know, ready to become cards, and room for "
             "what you see in it.", True, (PASSAGE,), _passage_study),
    Template("word", "Word study",
             "A word's entry, forms and relatives, words of like meaning, who uses it in your texts, and what "
             "it means where you met it.", True, (WORD,), _word_study),
    Template("two", "Two passages compared",
             "Two passages beside each other, what they share, and what follows from that.", True,
             (PASSAGE._replace(key="one"), PASSAGE._replace(key="other",
                                                            says="And which others? For example Od. 1.1-10")), _two_passages),
    Template("essay", "Essay plan",
             "The question, what you'll say, three points with what shows them, and an outline that writes "
             "itself from those.", True, (Ask("subject", "What's it about?", "subject"),), _essay),
    Template("passage notes", "Passage notes", "The lines themselves, with room for what happens, words and grammar.",
             False, (PASSAGE,),
             _passage_notes),
    Template("word notes", "Word notes", "A word, where you met it, and what it's near.", False, (WORD,), _word_notes),
    Template("journal", "Reading journal", "What you read today, new words, and what was hard.", False, (), _journal),
    Template("lesson", "Lesson notes", "What was done, rules, examples, and what's for next time.", False, (), _lesson))


def yours(book: Notebook) -> list[Template]:
    """Your own: what's in the Templates folder."""
    return [Template(f"mine:{e.path}", e.name, "One of your own.", is_graph(e.path), path=e.path)
            for e in book.walk() if not e.folder and inside(e.path, FOLDER)]


def filled(text: str, name: str, graph: bool) -> str:
    """One of yours with the date and the new name in it, where it says {{date}} and {{name}}."""
    its = {"date": _today(), "name": name}
    safe = {k: v.replace("\\", "\\\\").replace('"', '\\"') if graph else v for k, v in its.items()}
    return FIELD.sub(lambda m: safe[m[1]], text)


def keep(book: Notebook, path: str) -> str:
    """Put a copy of a note or a graph among your templates: where that is."""
    name = path.rpartition("/")[2]
    to = book.free(FOLDER, name)
    page = book.read(path)
    book.write(to, page.text.encode("utf-8"))
    its = book.read_ink(path) if is_graph(path) else None
    if its is not None:
        book.write(to[:-len(GRAPH)] + INK, its.text.encode("utf-8"))
    return to


def name_for(template: Template, got: dict[str, Got]) -> str:
    """What to call what's made: after what was asked for."""
    named = " and ".join(g.name for g in got.values()) or f"{template.name} {time.strftime('%Y-%m-%d')}"
    named = re.sub(r'[\\/:*?"<>|\[\]#^]+', " ", named)
    return " ".join(named.split()).strip(" .")[:80] or template.name
