"""The scripts that nodes are written in: Lua files in the notes' folder Scripts, so that whatever keeps the notes (the backup,
another computer) keeps them too. A script is called what its file is, and what it's for is in the comment it begins with.

One that came from somebody else (a class pack) has a file that ends in .lua-off until you've said it may run."""
from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, replace

from scriptorium.lang.greek import nfc
from scriptorium.notebook.files import NameProblem, Notebook, Page, Saved, clean_name, join
from scriptorium.notebook.graph import APP, NotAGraph, read
from scriptorium.texts.shelf import natural_key

FOLDER, LUA, OFF = "Scripts", ".lua", ".lua-off"
MOST_ABOUT = 140                                        # letters of what a script is for, where it's listed


@dataclass(frozen=True)
class Script:
    """A script: its name, its file among the notes, what it says it's for, and whether it may be run."""
    name: str
    path: str
    about: str = ""
    off: bool = False
    stamp: tuple[int, int] = (0, 0)


def about(text: str) -> str:
    """What a script says it's for: the comment that it begins with."""
    out = []
    for line in text.lstrip("\ufeff \t\r\n").split("\n"):
        m = re.match(r"\s*--+(?!\[\[)\s?(.*)$", line)
        if m is None or not m[1].strip() and out:
            break
        out.append(m[1].strip())
    its = " ".join(x for x in out if x)
    return its if len(its) <= MOST_ABOUT else its[:MOST_ABOUT].rsplit(" ", 1)[0] + "…"


class Shelf:
    """The scripts there are. `trying` has the text of one that's being written, which isn't in its file yet; `known` what each
    has said of its settings, the last time that it was run."""

    def __init__(self, book: Notebook):
        self.book = book
        self.scripts: list[Script] = []
        self.trying: dict[str, str] = {}
        self.known: dict[str, list[dict]] = {}
        self._texts: dict[str, tuple[tuple, str]] = {}
        self._watch: list[Callable[[], None]] = []

    # ------------------------------------------------------------ what there is
    def watch(self, do: Callable[[], None]):
        """Have this called when there are others, or one is different."""
        self._watch.append(do)

    def look(self) -> bool:
        """Look in the folder. Whether anything has changed since the last time."""
        out = []
        try:
            with os.scandir(self.book.full(FOLDER)) as found:
                its = [e for e in found if not e.name.startswith(".") and e.name.lower().endswith((LUA, OFF)) and e.is_file()]
                its = [(nfc(e.name), e.stat()) for e in its]
        except OSError:
            its = []
        for file, st in its:
            off = file.lower().endswith(OFF)
            name, path, stamp = file[:-len(OFF if off else LUA)], join(FOLDER, file), (st.st_mtime_ns, st.st_size)
            text = self._read(path, stamp)
            if name and text is not None and not (off and any(o.lower() == (name + LUA).lower() for o, _ in its)):
                out.append(Script(name, path, about(text), off, stamp))
        out.sort(key=lambda s: natural_key(s.name))
        if out == self.scripts:
            return False
        self.scripts = out
        for do in self._watch:
            do()
        return True

    def _read(self, path: str, stamp: tuple) -> str | None:
        got = self._texts.get(path)
        if got is None or got[0] != stamp:
            try:
                got = self._texts[path] = stamp, self.book.read(path).text
            except (OSError, NameProblem):
                return None
        return got[1]

    def get(self, name: str) -> Script | None:
        """A script by its name, whatever its capitals."""
        key = nfc(name).casefold()
        return next((s for s in self.scripts if s.name.casefold() == key), None)

    def text(self, name: str) -> str | None:
        """What a script says: as it's being written, if it is."""
        its = self.get(name)
        if its is None:
            return self.trying.get(name)
        return self.trying.get(its.name, self._read(its.path, its.stamp))

    # ------------------------------------------------------------ changing them
    def page(self, name: str) -> Page:
        """A script's file, to be written in. OSError if it can't be read."""
        return self.book.read(self.get(name).path)

    def save(self, name: str, text: str, had: Page | None) -> Saved:
        """Write a script. If somebody else has changed it, theirs is kept beside it (Notebook.save)."""
        saved = self.book.save(self.get(name).path, text, had)
        self.look()
        return saved

    def _path(self, name: str, but: str = "", ending: str = LUA) -> str:
        """The file for a script of this name. NameProblem if there's one already, or it can't be a name."""
        name = clean_name(name)
        its = self.get(name)
        if its is not None and its.name != but:
            raise NameProblem("There’s a script of that name already.")
        return join(FOLDER, name + ending)

    def free(self, name: str) -> str:
        """The name, with a number after it if there's a script of that name."""
        out, n = clean_name(name), 2
        while self.get(out) is not None:
            out, n = f"{clean_name(name)} {n}", n + 1
        return out

    def new(self, name: str, text: str, off: bool = False) -> str:
        """Make a script; its name, with a number after it if there was one of that name."""
        name = self.free(name)
        self.book.write(self._path(name, ending=OFF if off else LUA), text.encode("utf-8"))
        self.look()
        return name

    def rename(self, name: str, new: str) -> str:
        """Call a script something else; NameProblem if it can't be called that."""
        its = self.get(name)
        path = self._path(new, its.name, OFF if its.off else LUA)
        if path != its.path:
            os.rename(self.book.full(its.path), self.book.full(path))
            self.look()
        return clean_name(new)

    def allow(self, name: str):
        """It may be run, though it came from somebody else."""
        its = self.get(name)
        if its is not None and its.off:
            os.rename(self.book.full(its.path), self.book.full(join(FOLDER, its.name + LUA)))
            self.look()

    def delete(self, name: str) -> str:
        """Put a script in the notes' trash: what it's called there."""
        its = self.get(name)
        self.trying.pop(its.name, None)
        gone = self.book.delete(its.path)
        self.look()
        return gone


def renamed_in(text: str, old: str, new: str) -> str:
    """A graph's file, with the nodes of the script `old` being of `new`."""
    if json.dumps(old)[1:-1] not in text and old not in text:
        return text
    try:
        g = read(text)
    except NotAGraph:
        return text
    its = [replace(n, of={**n.of, "script": new}, title=new if n.title == old else n.title) for n in g.nodes.values()
           if n.kind == APP and n.of.get("kind") == "script" and n.of.get("script") == old]
    if not its:
        return text
    g.change(its)
    return g.dump()
