"""What can be put on a graph, all of it, in LISTED: the graph's own things (BASICS), what there is of the app's, by its
categories (notebook/nodes), and the nodes that you've written (list_scripts)."""
from __future__ import annotations

from typing import NamedTuple

from scriptorium.notebook.nodes import CATEGORIES, KINDS, WORKING
from scriptorium.notebook.scripts import Script


class Thing(NamedTuple):
    """Something that can be put on a graph: a `kind` of node, what it's called and what that is, and other `words` that it's
    found by."""
    kind: str
    name: str
    about: str
    words: str
    category: str
    icon: str


BASICS = [Thing(kind, name, about, words, "basics", {"textbox": "text"}.get(kind, kind)) for kind, name, about, words in (
    ("note", "Note", "A new one, or one you have", "write"),
    ("textbox", "Text box", "A few words, only on this graph", "quick text type write"),
    ("heading", "Heading", "Large words, readable from far away", "title"),
    ("frame", "Frame", "A box around things that belong together", "group area"),
    ("question", "Question", "The answer is hidden until you click", "answer hide cover"),
    ("pad", "Sketchpad", "Paper to write or draw on by hand", "pad handwriting draw ink"),
    ("picture", "Image", "From a file", "picture photo"),
    ("web", "Link", "A web page", "web url address"),
    ("graph", "Graph", "Another graph, inside this one", "nested canvas"))]
LISTED: dict[str, tuple[str, str, list[Thing]]] = {
    "basics": ("Basics", "To write, draw and arrange", BASICS),
    **{c.key: (c.name, c.about, [Thing(k, KINDS[k].name, KINDS[k].about, KINDS[k].known_as, c.key, c.key) for k in c.kinds])
       for c in CATEGORIES.values()}}
NEW_SCRIPT = Thing("new script", "Write one…", "In Lua, on the Scripting tab", "script lua code own", "mine", "add")
OF_SCRIPT = "script:"                                   # what the kind of a script's Thing begins with, before its name
LISTED["mine"] = (*LISTED["mine"][:2], [NEW_SCRIPT])
THINGS: dict[str, Thing] = {t.kind: t for _, _, its in LISTED.values() for t in its}
USING = {w.kind for w in WORKING}                       # those that use what's connected to them


def list_scripts(scripts: list[Script]):
    """These are the scripts there are now."""
    for kind in [k for k in THINGS if k.startswith(OF_SCRIPT)]:
        del THINGS[kind]
    its = [Thing(OF_SCRIPT + s.name, s.name, s.about, "script lua my own", "mine", "mine") for s in scripts]
    LISTED["mine"][2][:] = [*its, NEW_SCRIPT]
    THINGS.update((t.kind, t) for t in its)


def ranked(text: str) -> list[Thing]:
    """The things that what's typed is part of the name of, or of another word for: the likeliest first."""
    typed, out = text.casefold().strip(), []
    for n, t in enumerate(THINGS.values()):
        name = t.name.casefold()
        how = 0 if name.startswith(typed) else 1 if any(w.startswith(typed) for w in name.split()) else \
            2 if any(w.startswith(typed) for w in t.words.split()) or f" {typed}" in f" {t.words}" else \
            3 if len(typed) > 2 and typed in t.about.casefold() else 9
        if typed and how < 9:
            out.append((how, n, t))
    return [t for _, _, t in sorted(out, key=lambda x: x[:2])]
