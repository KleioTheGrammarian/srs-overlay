"""Has scripts run in a process of their own (tools/run_scripts.py), one after another, without the window waiting for any.

Lua.running() is an iterator to be gone through a step at a time (notebook/nodes/base.py: Helpers.steps): it gives WAITING
while there's nothing to do but wait, and returns what came of the script, a Result. One that takes too long is ended, with its
process if need be, and the next has a new one."""
from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

WAITING = object()                                      # what an iterator gives when there's nothing it could do now
TO_START, TO_RUN = 25.0, 7.0                            # seconds: for the process to be ready; for a script, but for its questions
MOST_ASKED = 400                                        # questions that a script can ask


@dataclass
class Result:
    """What came of a script: what it shows (sandbox.py), what it printed, how many thousandths of a second it took; or
    what's wrong, and in which line."""
    shows: dict = field(default_factory=dict)
    said: list[str] = field(default_factory=list)
    ms: float = 0.0
    wrong: str = ""
    line: int = 0


class NotRunning(Exception):
    """Lua can't be started; its text says why. `missing`: because Lupa isn't there."""

    def __init__(self, why: str, missing: bool = False):
        super().__init__(why)
        self.missing = missing


class Lua:
    """The process. `command()` gives how it's started. Everything here is done in the window's thread, but for reading and
    writing."""

    def __init__(self, command: Callable[[], list[str]]):
        self._command = command
        self.proc: subprocess.Popen | None = None
        self.missing = False                            # was Lupa not there, when it was last tried?
        self._heard: queue.Queue = queue.Queue()
        self._told: queue.Queue = queue.Queue()
        self._line: list[object] = []                   # who's waiting for their turn; the first has it
        self._n = 0
        self._left: tuple[int, float] | None = None     # a script that nobody wants any more, but is still being run

    # ------------------------------------------------------------ the process
    def _start(self) -> None:
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        try:
            self.proc = subprocess.Popen(self._command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, env=env,
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            raise NotRunning(e.strerror or str(e)) from e
        self._heard, self._told, self._left = queue.Queue(), queue.Queue(), None
        threading.Thread(target=self._read, args=(self.proc, self._heard), daemon=True, name="lua says").start()
        threading.Thread(target=self._write, args=(self.proc, self._told), daemon=True, name="lua hears").start()

    @staticmethod
    def _read(proc: subprocess.Popen, heard: queue.Queue) -> None:
        for raw in proc.stdout:
            try:
                got = json.loads(raw)
            except ValueError:
                continue
            if isinstance(got, dict):
                heard.put(got)
        heard.put(None)                                 # (it has ended)

    @staticmethod
    def _write(proc: subprocess.Popen, told: queue.Queue) -> None:
        while (its := told.get()) is not None:
            try:
                proc.stdin.write(its)
                proc.stdin.flush()
            except (OSError, ValueError):
                return
        try:
            proc.stdin.close()
        except OSError:
            pass

    def _tell(self, what: dict) -> None:
        self._told.put((json.dumps(what) + "\n").encode("ascii"))

    def stop(self) -> None:
        """End the process, whatever it's doing."""
        proc, self.proc, self._left = self.proc, None, None
        if proc is not None:
            self._told.put(None)
            proc.kill()
            proc.wait(5)
            proc.stdout.close()

    close = stop

    def _next(self) -> dict | None:
        """What it said, if it said anything. NotRunning if it has ended."""
        try:
            got = self._heard.get_nowait()
        except queue.Empty:
            return None
        if got is None:
            self.stop()
            raise NotRunning("it stopped")
        return got

    def _ready(self) -> Iterator:
        """Wait until it can begin with a script: it has started, and is done with one that nobody waited for."""
        if self.proc is None or self.proc.poll() is not None:
            self.stop()
            self._start()
            until = time.monotonic() + TO_START
            while (got := self._next()) is None:
                if time.monotonic() > until:
                    self.stop()
                    raise NotRunning("it didn't start")
                yield WAITING
            if "ready" not in got:
                self.stop()
                self.missing = not got.get("lua", True)
                raise NotRunning(got.get("error", "it didn't start"), self.missing)
            self.missing = False
        while self._left is not None:
            got, (n, until) = self._next(), self._left
            if got is not None and got.get("id") == n:
                if "ask" in got:
                    self._tell({"wrong": "stopped"})
                elif "done" in got:
                    self._left = None
            elif time.monotonic() > until:
                self.stop()
                yield from self._ready()
            elif got is None:
                yield WAITING

    # ------------------------------------------------------------ a script
    def running(self, job: dict, answer: Callable[[str, list], object] | None = None) -> Iterator:
        """Run a script, by what sandbox.py's run() needs. answer(what, args) says what it asks of the app, or raises a
        LookupError that says why it can't."""
        mine = object()
        self._line.append(mine)
        begun = 0
        try:
            while self._line[0] is not mine:
                yield WAITING
            for again in (True, False):                 # (it may have ended while it had nothing to do)
                try:
                    yield from self._ready()
                    self._n += 1
                    begun = self._n
                    self._tell({"id": begun, **job})
                    its = yield from self._through(begun, answer)
                    begun = 0
                    return its
                except NotRunning as e:
                    begun = 0
                    if not again or str(e) != "it stopped":
                        raise
        finally:
            self._line.remove(mine)
            if begun and self.proc is not None:         # (whoever asked has gone: a graph was closed)
                self._left = begun, time.monotonic() + TO_RUN

    def _through(self, n: int, answer) -> Iterator:
        out, until, asked = Result(), time.monotonic() + TO_RUN, 0
        while True:
            got = self._next()
            if got is None:
                if time.monotonic() > until:
                    self.stop()
                    out.wrong = "It takes too long, so it was stopped. Is there something in it that never ends?"
                    return out
                yield WAITING
            elif got.get("id") != n:
                continue
            elif "say" in got:
                out.said.append(str(got["say"]))
            elif "ask" in got:
                asked, began = asked + 1, time.monotonic()
                try:
                    if answer is None or asked > MOST_ASKED:
                        raise LookupError("A script can't ask that much of the app at once." if answer else
                                          "The app can't be asked here.")
                    while (its := answer(got["ask"], got["args"])) is WAITING:      # (it's being looked up)
                        yield WAITING
                    self._tell({"answer": its})
                except LookupError as e:
                    self._tell({"wrong": str(e.args[0] if e.args else e)})
                until += time.monotonic() - began
                yield None                              # (the window has a moment of its own after each)
            else:
                its = got["done"]
                out.ms = float(got.get("ms", 0))
                if "message" in its:
                    out.wrong, out.line = its["message"], int(its.get("line", 0))
                else:
                    out.shows = its
                return out


def wait(its: Iterator) -> object:
    """Go through one of those iterators until it's done, for whoever can wait."""
    while True:
        try:
            if next(its) is WAITING:
                time.sleep(.002)
        except StopIteration as e:
            return e.value
