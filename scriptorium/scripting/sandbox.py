"""Runs a script, in Lua (through Lupa), with nothing of Python's or the computer's in its reach: resources/scripting/prelude.lua
says what it can use, and gives back what it shows as JSON. tools/run_scripts.py has one of these, in a process of its own.

What a script is given is plain values, and so is what it gives back. It never gets a Python object: Lupa's own table is taken
away, no attribute of anything can be read, and the functions it calls are Lua's, around Python's."""
from __future__ import annotations

import difflib
import importlib
import json
import math
import os
import re
import sys
import time
import unicodedata
from collections.abc import Callable

from scriptorium.lang.greek import beta_to_unicode
from scriptorium.lang.languages import bare, lang_of, sort_key
from scriptorium.paths import RESOURCES
from scriptorium.scripting import reference

PRELUDE = os.path.join(RESOURCES, "scripting", "prelude.lua")
LUA = "lupa.lua54"                                      # the version of Lua, of those that Lupa has
MEMORY = 96_000_000                                     # bytes a script can use
SECONDS = 4.0                                           # that it can take, but for what it waits for
WORD = re.compile(r"[^\W\d_]+(?:[\u0300-\u036f]+[^\W\d_]*)*(?:['’᾽ʼ](?![^\W\d_]))?")
FIELDS = ("id", "message", "line")


class NoLua(ImportError):
    """Lupa isn't here. (The installed app has it; from the sources it's added: jobs/lua.py.)"""


def lua_module(folder: str = ""):
    """Lupa with the Lua that's used here, from a folder that it was put in, if it isn't among Python's own packages."""
    try:
        return importlib.import_module(LUA)
    except ImportError:
        if folder and os.path.isdir(folder) and folder not in sys.path:
            sys.path.append(folder)
            importlib.invalidate_caches()
            sys.modules.pop("lupa", None)
            try:
                return importlib.import_module(LUA)
            except ImportError:
                pass
        raise NoLua("Lupa isn't here") from None


def letters(text: str) -> list[str]:
    """A text's letters, each with its accents, whether they're of one piece with it or not."""
    out: list[str] = []
    for c in unicodedata.normalize("NFC", text):
        if out and unicodedata.combining(c):
            out[-1] += c
        else:
            out.append(c)
    return out


def _meant(message: str) -> str:
    """What was meant by a name that there isn't, if it's nearly one that there is."""
    m = re.search(r"attempt to (?:call|index) a nil value \((global|field|method) '(\w+)'\)", message)
    if m is None:
        return ""
    names = {f.rpartition(".")[2]: f for f in reference.functions() if (m[1] == "global") == ("." not in f)}
    near = difflib.get_close_matches(m[2], [n for n in names if n != m[2]], 1, .7)
    return f". Did you mean {names[near[0]]}?" if near else ""


def _denied(_obj, name, _setting):
    raise AttributeError(f"{name} can't be used in a script")


class Sandbox:
    """`ask(what, args)` answers what a script wants to know of the app; `say(text)` is for what it prints."""

    def __init__(self, ask: Callable[[str, list], object], say: Callable[[str], None], folder: str = "", seconds: float = SECONDS,
                 memory: int = MEMORY):
        self.lupa = lua_module(folder)
        self.seconds, self.memory, self._ask, self._say = seconds, memory, ask, say
        with open(PRELUDE, encoding="utf-8") as f:
            self.prelude = f.read()
        self._until = math.inf

    def _late(self) -> bool:
        return time.monotonic() > self._until

    @property
    def overdue(self) -> float:
        """For how many seconds the script that's being run has had no time left. Lua sees to that itself, within a moment,
        unless it can't get out of one of its own functions: a search for a pattern, say."""
        return time.monotonic() - self._until

    def run(self, source: str, given: list[dict] | None, settings: dict, state: dict, click: str | None = None) -> dict:
        """Run a script on what's connected to its node, an entry for each thing; None to find out only what it says of itself.
        What it gives back, or {"message": what's wrong, "line": where}."""
        its = self._run(source, given, settings, state, click)
        if "message" in its:
            its["message"] += _meant(its["message"])
        if "message" in its and "line" not in its and not self._late():
            # (Lua doesn't know the line of `return color(x, "pink")`: go through it once more, a line at a time)
            say, self._say = self._say, lambda text: None
            its |= {k: v for k, v in self._run(source, given, settings, state, click, True).items() if k == "line"}
            self._say = say
        self._until = math.inf
        return its

    def _run(self, source: str, given: list[dict] | None, settings: dict, state: dict, click: str | None, trace: bool = False
             ) -> dict:
        lua = self.lupa.LuaRuntime(unpack_returned_tuples=True, register_eval=False, register_builtins=False,
                                   attribute_filter=_denied, max_memory=self.memory)
        lua.globals().python = None

        def ask(what, args):
            began, until, self._until = time.monotonic(), self._until, math.inf      # (the app's time isn't the script's)
            try:
                ok, its = True, self._ask(what, [args[k] if args[k] is not False else None for k in sorted(args)])
            except LookupError as e:
                ok, its = False, str(e.args[0] if e.args else e)
            finally:
                self._until = until + time.monotonic() - began
            return ok, table(its)

        def table(x):
            return lua.table_from(x, recursive=True) if isinstance(x, (dict, list)) else x

        def safe(do):
            """Something that's done with a text, which mustn't fail: what it can't do anything with stays as it is."""
            def its(text, *more):
                try:
                    return do(text, *more)
                except (ValueError, KeyError, IndexError):
                    return text
            return its
        self._until = time.monotonic() + self.seconds
        host = lua.table_from({
            "late": self._late, "say": lambda text: self._say(text), "ask": ask, "bare": safe(bare), "lower": str.lower, "upper": str.upper,
            "beta": safe(beta_to_unicode), "language": safe(lang_of), "sort_key": safe(sort_key),
            "letters": lambda text: table(letters(text)), "words": lambda text: table(WORD.findall(text))})
        try:
            start = lua.execute(self.prelude, host, source, trace)
            got = start(table(given) if given is not None else None, table(settings), table(state), click)
        except MemoryError:                             # (Lupa's own error for it is one too)
            return {"message": "It needs more memory than a script can have. Is there a list that keeps growing?"}
        except self.lupa.LuaError as e:
            return {"message": str(e)}
        if not got[0]:
            its = {"message": str(got[1])}
            if len(got) > 2 and got[2]:
                its["line"] = int(got[2])
            if "not enough memory" in its["message"]:
                its["message"] = "It needs more memory than a script can have. Is there a list that keeps growing?"
            return its
        return json.loads(got[1])

