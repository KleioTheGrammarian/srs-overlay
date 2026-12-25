"""Run the scripts of the nodes that people write (docs/scripting), for the app, in a process of its own: one that never ends, or
that Lua can't get out of, is ended with it.

    python -m scriptorium.tools.run_scripts

It says {"ready": "Lua 5.4"} when it can begin, or {"error": why}, and then does what it's told, a line at a time:

    {"id": 1, "source": "function show(input) ...", "items": [...], "settings": {}, "state": {}, "click": null}
    {"id": 1, "done": {"blocks": [...]}, "ms": 2.1}

Meanwhile it says {"id": 1, "say": text} for what the script prints, and asks {"id": 1, "ask": "meaning", "args": ["ira"]} for
what it wants to know of the app, which is answered with {"answer": ...} or {"wrong": why}. It ends when the app closes its input,
or after a while with nothing to do."""
from __future__ import annotations

import argparse
import json
import locale
import os
import sys
import threading
import time

from scriptorium.scripting.sandbox import NoLua, Sandbox

IDLE = 900                                              # seconds with nothing to do, after which it ends
MOST_SAID, LONGEST = 300, 2000                          # what a script prints: lines of it, and letters in one
OVERDUE = .5                                            # seconds after its time that a script is ended with the process
STUCK = ("It takes too long, in one of Lua's own functions. A pattern with several of * + - ? in it can, when it's looked "
         "for in a long text.")


def say(what: dict) -> None:
    """Send the app one line of JSON."""
    sys.stdout.write(json.dumps(what) + "\n")           # (ASCII: nothing to go wrong in a pipe)
    sys.stdout.flush()


class Runner:
    """Does what the app says, one script after another."""

    def __init__(self, folder: str = ""):
        self.id, self.said, self.used = 0, 0, time.monotonic()
        self.sandbox = Sandbox(self._ask, self._print, folder)

    def _print(self, text: str) -> None:
        self.said += 1
        if self.said <= MOST_SAID:
            say({"id": self.id, "say": text[:LONGEST]})
        elif self.said == MOST_SAID + 1:
            say({"id": self.id, "say": "… and more, which isn't shown."})

    def _ask(self, what: str, args: list) -> object:
        say({"id": self.id, "ask": what, "args": args})
        for line in sys.stdin:
            got = json.loads(line)
            if "wrong" in got:
                raise LookupError(got["wrong"])
            if "answer" in got:
                return got["answer"]
        raise SystemExit(0)                             # (the app has gone)

    def go(self) -> None:
        """Until there's nothing more to read."""
        for line in sys.stdin:
            self.used = float("inf")
            if line.strip():
                job = json.loads(line)
                self.id, self.said = job["id"], 0
                began = time.perf_counter()
                its = self.sandbox.run(job["source"], job.get("items"), job.get("settings") or {}, job.get("state") or {},
                                       job.get("click"))
                say({"id": self.id, "done": its, "ms": round(1000 * (time.perf_counter() - began), 1)})
            self.used = time.monotonic()


def _watch(runner: Runner) -> None:
    while True:
        time.sleep(.2)
        if runner.sandbox.overdue > OVERDUE:
            say({"id": runner.id, "done": {"message": STUCK}})
            os._exit(0)
        if time.monotonic() - runner.used > IDLE:
            os._exit(0)


def main() -> None:
    """Begin, say so, and do what's asked."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--lua", default="", help="the folder that Lupa was put in, if Python hasn't got it")
    args = ap.parse_args()
    # (Lua's own functions go by the system's letters otherwise: on Windows they'd break up Greek ones)
    locale.setlocale(locale.LC_ALL, "C")
    try:
        runner = Runner(args.lua)
    except (NoLua, OSError) as e:
        say({"error": str(e), "lua": not isinstance(e, NoLua)})
        raise SystemExit(1) from None
    threading.Thread(target=_watch, args=(runner,), daemon=True).start()
    say({"ready": "Lua 5.4"})
    runner.go()


if __name__ == "__main__":
    main()
