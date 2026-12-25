"""The documentation of the scripts (resources/scripting/docs), read for the window that shows it and for the editor: its pages,
and each function that a script can use, which a page has under a heading like `### text.first(text, n)`."""
from __future__ import annotations

import os
import re
from functools import lru_cache
from typing import NamedTuple

from scriptorium.paths import RESOURCES

FOLDER = os.path.join(RESOURCES, "scripting")
HEADING = re.compile(r"### ([\w.]+)\((.*)\)$")
EXAMPLES = "{{examples}}"


class Page(NamedTuple):
    """A page: its number, what it's called, and its Markdown."""
    number: int
    name: str
    text: str


class Function(NamedTuple):
    """A function that a script can use: its name, what it's given, what it does in a line or two, and the page it's on."""
    name: str
    given: str
    about: str
    page: str

    @property
    def said(self) -> str:
        """How it's called: text.first(text, n)."""
        return f"{self.name}({self.given})"


@lru_cache(maxsize=1)
def pages() -> list[Page]:
    """All of it, in order; the last is a list of the functions."""
    out, where = [], os.path.join(FOLDER, "docs")
    for name in sorted(os.listdir(where)):
        m = re.fullmatch(r"(\d+) (.+)\.md", name)
        if m is not None:
            with open(os.path.join(where, name), encoding="utf-8") as f:
                out.append(Page(int(m[1]), m[2], f.read().replace(EXAMPLES, _whole())))
    return [*out, Page(out[-1].number + 1, "Every function", _listed(_functions(out)))]


def _whole() -> str:
    """The examples, each with its code."""
    return "\n\n".join(f"## {name}\n\n{about}\n\n```lua\n{text.strip()}\n```" for name, about, text in examples())


@lru_cache(maxsize=1)
def examples() -> list[tuple[str, str, str]]:
    """The scripts that there are to begin from: [(what it's called, what it's for, its text)]"""
    out, where = [], os.path.join(FOLDER, "examples")
    for name in sorted(os.listdir(where), key=str.casefold):
        if name.endswith(".lua"):
            with open(os.path.join(where, name), encoding="utf-8") as f:
                text = f.read()
            out.append((name[:-4], text.partition("\n")[0].lstrip("- ").strip(), text))
    return out


def functions() -> dict[str, Function]:
    """Every function, by its name."""
    return {f.name: f for f in _functions(pages()[:-1])}


def _functions(its: list[Page]) -> list[Function]:
    out: list[Function] = []
    for page in its:
        named: list[tuple[str, str]] = []               # (a few can share what's said of them)
        lines = page.text.split("\n")
        for n, line in enumerate(lines):
            m = HEADING.match(line)
            if m is None:
                continue
            named.append((m[1], m[2]))
            rest = "\n".join(lines[n + 1:]).strip()
            if rest.startswith("### "):
                continue
            about = plain(rest.split("\n\n")[0])
            out += [Function(name, given, about, page.name) for name, given in named]
            named = []
    return out


def plain(text: str) -> str:
    """A paragraph of the documentation without its marks, for a hint."""
    return re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", re.sub(r"[`*]", "", " ".join(text.split())))


def _listed(its: list[Function]) -> str:
    out = ["All of them, by the alphabet. Each is on the page that's named after it.\n"]
    for f in sorted(its, key=lambda f: (f.name.count(".") > 0, f.name.casefold())):
        out.append(f"**{f.said}**  \n{f.about} *{f.page}*\n".replace("  \n", "\n"))
    return "\n".join(out)


def as_text() -> str:
    """The whole of it as one text, for whoever wants to give it to an assistant, or to print it."""
    head = ("# Writing nodes for Scriptorium in Lua\n\nThis is all there is to know to write a script for a node of a graph in "
            "Scriptorium, a program for reading Greek and Latin. A script is one file of Lua 5.4. It has a function show(input) that "
            "returns what the node shows. Only the functions named here are there, and as much of Lua as the page “A little Lua” "
            "says.\n")
    return "\n".join([head, *(f"\n# {p.name}\n\n{p.text.strip()}\n" for p in pages()[:-1])])
