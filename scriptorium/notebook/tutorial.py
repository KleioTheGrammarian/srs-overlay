"""The tutorial: a folder of notes and graphs that show, by example, what can be done with notes and graphs. Its files are in
resources/tutorial, as they'd be in somebody's notes. Once they're among yours they're ordinary notes, to change or delete."""
from __future__ import annotations

import os

from scriptorium.notebook.files import GRAPH, INK, NOTE, Entry, Notebook, join, parent
from scriptorium.paths import RESOURCES

SOURCE = os.path.join(RESOURCES, "tutorial")
FOLDER = "Tutorial"
FIRST, FIRST_GRAPH = f"0 Start here{NOTE}", f"4 A first graph{GRAPH}"


def files() -> list[str]:
    """The tutorial's notes and graphs, and their handwriting, by their paths in its folder."""
    out = []
    for base, _, names in os.walk(SOURCE):
        inside = os.path.relpath(base, SOURCE).replace(os.sep, "/")
        out += [join("" if inside == "." else inside, n) for n in names if n.endswith((NOTE, GRAPH, INK))]
    return sorted(out)


def find(entries: list[Entry]) -> str | None:
    """The folder that has the tutorial in it, wherever that has been moved to; None if it isn't among these."""
    return next((parent(e.path) for e in entries if not e.folder and e.path.rpartition("/")[2] == FIRST), None)


def add(book: Notebook) -> str:
    """Put the tutorial among the notes, in a new folder; its path. (What's on a graph says where it is from the notes' own
    folder, so that has to be right if there's something else called Tutorial already.)"""
    its = {}
    for path in files():                                # (all of it is read before anything is written)
        with open(os.path.join(SOURCE, *path.split("/")), encoding="utf-8") as f:
            its[path] = f.read()
    folder = book.new_folder("", FOLDER)
    for path, text in its.items():
        if path.endswith(GRAPH):
            text = text.replace(f'"{FOLDER}/', f'"{folder}/')
        book.write(join(folder, path), text.encode("utf-8"))
    return folder
