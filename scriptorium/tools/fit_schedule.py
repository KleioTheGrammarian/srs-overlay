"""Fit the scheduler to your own answers (Settings → Fit the schedule to my answers).

    python -m scriptorium.tools.fit_schedule

It reads your cards (cards.db, in the app's data folder, or in SCRIPTORIUM_DATA), and changes nothing: it prints how far
it is, a line at a time, then what it came to, for the app to show and, if you say so, to use:

    {"done": 0.25}
    {"fit": {"w": [...], "answers": 2310, "better": true, ...}}         (core/fitting.py: Fit; null: too few answers)
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys

from scriptorium import paths
from scriptorium.core import fitting
from scriptorium.core.store import answers_by_card


def histories(path: str) -> list[list[fitting.Answer]]:
    """Every card's answers, from a card file. The ones before a card was reset count as another card's: after that
    you learned it again. The file is only read."""
    name = os.path.abspath(path).replace("%", "%25").replace("?", "%3f").replace("#", "%23")
    db = sqlite3.connect(f"file:{name}?mode=ro", uri=True, timeout=30)
    try:
        return [fitting.history((r["ts"], r["rating"], r["marked"]) for r in rows)
                for _, before_reset, since in answers_by_card(db) for rows in (before_reset, since) if rows]
    finally:
        db.close()


def say(what: dict) -> None:
    """Send the app one line of JSON."""
    sys.stdout.write(json.dumps(what) + "\n")
    sys.stdout.flush()


def main() -> None:
    """Fit the schedule and print what came of it."""
    argparse.ArgumentParser(description=__doc__.split("\n\n")[0]).parse_args()
    told = [0]

    def said(done: float) -> None:
        if int(done * 20) > told[0]:
            told[0] = int(done * 20)
            say({"done": told[0] / 20})

    fit = fitting.fit(histories(os.path.join(paths.data_dir(), "cards.db")), said)
    say({"fit": fit._asdict() if fit else None})


if __name__ == "__main__":
    main()
