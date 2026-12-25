"""Your notes and graphs in a class pack (core/pack.py makes the file, and says what can be in one): which files go with those
you choose, and putting what's in somebody else's pack among your own notes.

What a graph's nodes keep of you stays out: how well you know a word, and your statistics. In a pack that's opened everything
goes in a folder named after it, and nothing that's there already is ever changed. What has been brought in once isn't brought
in again, even if you've changed it since, or deleted it.

The scripts that a graph's own nodes are of go along with it. Among yours they don't run until you say so (scripts.py), and one
that's called what one of yours is gets another name."""
from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Callable, Collection, Iterable
from dataclasses import replace

from scriptorium.core.pack import LONG_PAPER, LONG_SCRIPT, MOST_PICTURE, MOST_SIDE, SHOWN, Pack, Paper, can_go
from scriptorium.notebook import graph
from scriptorium.notebook.files import NameProblem, Notebook, clean_name, ending, ink_of, is_graph, join, parent, title
from scriptorium.notebook.graph import APP, NotAGraph
from scriptorium.notebook.markdown import mentions
from scriptorium.notebook.scripts import Shelf, renamed_in
from scriptorium.texts.cutouts import picture_kind, picture_size

BROUGHT, MOST_BROUGHT = "pack_papers", 4000             # the setting with what was brought in before, and how much of it
ABOUT_YOU = ("stats", "week", "goal", "next", "text")   # nodes that say how you're getting on
OF_YOU = re.compile(r"\b(?:level|known)\b")               # in a script: it may show how well you know something
LEVEL = re.compile(r"^● .*(?:\n|$)", re.MULTILINE)
DOT = re.compile(r"● ?")


def without_you(text: str, script: Callable[[str], str | None] = lambda name: None) -> str:
    """A graph's file without what its nodes keep of you. `script` gives what a script says, by its name."""
    try:
        g = graph.read(text)
    except NotAGraph:
        return text
    for n in list(g.nodes.values()):
        if n.kind == APP:
            about = n.of.get("kind") in ABOUT_YOU or n.of.get("kind") == "script" and OF_YOU.search(script(_script(n.of)) or "level")
            its = "" if about else DOT.sub("", LEVEL.sub("", n.text)).rstrip("\n")
            of = {k: v for k, v in n.of.items() if k != "answer"}
            if its != n.text or of != n.of:
                g.nodes[n.id] = replace(n, text=its, of=of)
    return g.dump(lambda e: graph.written_sides(text, e))


def _script(of: dict) -> str:
    return of["script"] if isinstance(of.get("script"), str) else ""


def _scripts_in(text: str) -> list[str]:
    """The names of the scripts that a graph's nodes are of."""
    try:
        return list(dict.fromkeys(_script(n.of) for n in graph.read(text).nodes.values()
                                  if n.kind == APP and n.of.get("kind") == "script" and _script(n.of)))
    except NotAGraph:
        return []


def gather(book: Notebook, chosen: Iterable[str], out: Pack) -> list[str]:
    """Put these notes and graphs in a pack, with their pictures and the scripts of their nodes. What couldn't go in is what it
    gives."""
    files, wanted, left = book.other_files(), {}, []
    shelf = Shelf(book)
    shelf.look()
    for path in chosen:
        try:
            page = book.read(path)
            its = book.read_ink(path) if is_graph(path) else None
        except (OSError, NameProblem):                  # (it's gone meanwhile)
            continue
        if not page.sound or not can_go(path) or len(page.text) > LONG_PAPER:
            left.append(path)
            continue
        text = without_you(page.text, shelf.text) if is_graph(path) else page.text
        for name in _scripts_in(page.text) if is_graph(path) else ():
            its_text, script = shelf.text(name), shelf.get(name)
            if script is not None and its_text is not None and len(its_text) <= LONG_SCRIPT and can_go(f"{script.name}.lua", (".lua",)):
                out.scripts[script.name] = its_text
        out.papers.append(Paper(path, text, its.text if its is not None else ""))
        links = [target for target, _ in graph.links(page.text)] if is_graph(path) else [m.target for m in mentions(text)]
        for target in links:
            at = book.beside(target, path, files)
            if at is not None:
                wanted[at] = None
    for path in wanted:
        try:
            with open(book.full(path), "rb") as f:
                data = f.read(MOST_PICTURE + 1)
            kind = picture_kind(data)
            if len(data) > MOST_PICTURE or not can_go(path, SHOWN) or not all(0 < n <= MOST_SIDE for n in picture_size(data)):
                raise ValueError(path)
        except (OSError, ValueError, NameProblem):
            left.append(path)
            continue
        name = f"{hashlib.sha256(data).hexdigest()}.{kind}"
        out.pictures[name] = data
        out.shown[path] = name
    return left


def _uid(path: str, text: str) -> str:
    return hashlib.sha256("|".join(("paper", path, text)).encode("utf-8", "surrogatepass")).hexdigest()[:16]


def _before(store) -> list[str]:
    try:
        its = json.loads(store.setting(BROUGHT) or "[]")
        return [x for x in its if isinstance(x, str)] if isinstance(its, list) else []
    except ValueError:
        return []


def folder_of(pack: Pack) -> str:
    """The folder its notes go in: the pack's own name, as far as a folder can have it."""
    name = re.sub(r'[\\/:*?"<>|\[\]#^\x00-\x1f]+', " ", pack.name).strip(" .")[:80].strip(" .")
    try:
        return clean_name(name)
    except NameProblem:
        return "Class pack"


def _new(pack: Pack, book: Notebook, store, folder: str) -> list[Paper]:
    """The notes and graphs that you haven't got from this pack yet."""
    had, out = set(_before(store)), []
    for paper in pack.papers:
        if _uid(paper.path, paper.text) in had:
            continue
        try:
            if book.read(join(folder, paper.path)).text == paper.text:
                continue
        except (OSError, NameProblem):
            pass
        out.append(paper)
    return out


def look(pack: Pack, book: Notebook, store) -> tuple[int, int]:
    """(how many of its notes and graphs are new to you, how many you have)."""
    new = len(_new(pack, book, store, folder_of(pack)))
    return new, len(pack.papers) - new


def bring_in(pack: Pack, book: Notebook, store) -> list[str]:
    """Put a pack's notes and graphs among yours: where they are now. An OSError if they can't be written."""
    folder = folder_of(pack)
    new = _new(pack, book, store, folder)
    if not new:
        return []
    where: dict[str, str] = {}                          # {a path in the pack: the path here}
    for path, name in pack.shown.items():
        where[path] = _picture(book, join(folder, path), pack.pictures[name])
    for paper in new:                                   # (first where they'll be, as graphs say where things are)
        where[paper.path] = _free(book, join(folder, paper.path), where.values())
    for paper in pack.papers:
        where.setdefault(paper.path, join(folder, paper.path))
    called = _bring_scripts(pack, book, new)
    for paper in new:
        to = where[paper.path]
        os.makedirs(os.path.dirname(book.full(to)), exist_ok=True)
        if is_graph(to) and paper.ink:
            book.write(ink_of(to), paper.ink.encode("utf-8"))
        text = _here(paper, where)
        for old, name in called.items():
            if old != name and is_graph(to):
                text = renamed_in(text, old, name)
        book.write(to, text.encode("utf-8"))
    its = {_uid(p.path, p.text) for p in pack.papers}
    store.set_setting(BROUGHT, json.dumps([*(x for x in _before(store) if x not in its), *sorted(its)][-MOST_BROUGHT:]))
    return [where[p.path] for p in new]


def new_scripts(pack: Pack, book: Notebook) -> list[str]:
    """The names of the pack's scripts that you haven't got as they are."""
    shelf = Shelf(book)
    shelf.look()
    return [name for name, text in pack.scripts.items() if shelf.get(name) is None or shelf.text(name) != text]


def _bring_scripts(pack: Pack, book: Notebook, papers: list[Paper]) -> dict[str, str]:
    """Put the scripts that these graphs need among yours, not to be run yet: {what one is called in the pack: what here}."""
    shelf, out = Shelf(book), {}
    shelf.look()
    for name in dict.fromkeys(x for p in papers if is_graph(p.path) for x in _scripts_in(p.text)):
        text = next((t for n, t in pack.scripts.items() if n.casefold() == name.casefold()), None)
        if text is None:
            continue
        same = next((s.name for s in shelf.scripts if shelf.text(s.name) == text and s.name.casefold().startswith(name.casefold())), None)
        out[name] = same or shelf.new(name, text, off=True)
    return out


def _free(book: Notebook, path: str, taken: Collection[str]) -> str:
    """A path that nothing has yet."""
    folder, name = parent(path), path.rpartition("/")[2]
    got, n = book.free(folder, name), 1
    while got in taken:
        n += 1
        got = book.free(folder, f"{title(name)} {n}{ending(name)}")
    return got


def _picture(book: Notebook, path: str, data: bytes) -> str:
    """Put a picture there, if it isn't yet: where it is."""
    try:
        with open(book.full(path), "rb") as f:
            if f.read() == data:
                return path
    except OSError:
        pass
    return book.add_file(parent(path), path.rpartition("/")[2], data)


def _here(paper: Paper, where: dict[str, str]) -> str:
    """What's in a note or a graph, with its links leading to where things are here."""
    def new(target: str, kind: int = 1) -> str | None:
        """What a link should say: the path of a node's file; or a picture's, or a note's, that had to get another name."""
        if kind == 2:
            return where.get(target)
        for path, to in where.items():
            old, name = path.rpartition("/")[2], to.rpartition("/")[2]
            said = target.replace("\\", "/").rpartition("/")[2]
            if old != name and said in (old, title(old)):
                return target[:len(target) - len(said)] + (name if said == old else title(name))
        return None
    if is_graph(paper.path):
        try:
            return graph.relinked(paper.text, new)
        except NotAGraph:
            return paper.text
    end, parts = 0, []
    for m in mentions(paper.text):
        to = new(m.target)
        if to is not None:
            parts += [paper.text[end:m.start], to if m.wiki else to.replace(" ", "%20")]
            end = m.end
    return "".join(parts) + paper.text[end:]
