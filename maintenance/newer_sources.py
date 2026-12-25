"""Which of the repositories that dictionaries, grammars and texts come from have changed since the version named in
scriptorium/upstream.py, and the newer version's number put there.

    python -m maintenance.newer_sources             what has changed, and where to see it
    python -m maintenance.newer_sources --write     and put the new numbers in upstream.py

After --write, delete the `sources` folder of a scratch data folder (SCRIPTORIUM_DATA), set everything up in it again, and
look whether the dictionaries have as many entries as before: a new version may be written in another way."""
from __future__ import annotations

import argparse
import json
import re

from scriptorium import upstream
from scriptorium.importing.download import fetch

COMMIT = re.compile(r"[0-9a-f]{40}")


def newest(repository: str) -> str:
    """The number of a repository's newest version."""
    return json.loads(fetch(f"https://api.github.com/repos/{repository}/commits/HEAD"))["sha"]


def put(source: str, changed: dict[str, str]) -> str:
    """upstream.py's text with these numbers in it: {the one before: the new one}."""
    for was, now in changed.items():
        if source.count(was) != 1 or not COMMIT.fullmatch(now):
            raise ValueError(f"{was} can't be replaced by {now}")
        source = source.replace(was, now)
    return source


def main() -> None:
    """Ask GitHub about each, say what has changed, and write it down if that's asked for."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--write", action="store_true", help="put the new numbers in scriptorium/upstream.py")
    args = ap.parse_args()
    changed = {}
    for repository, was in upstream.COMMITS.items():
        now = newest(repository)
        print(f"{repository}: " + ("no newer version" if now == was else
                                   f"https://github.com/{repository}/compare/{was[:12]}...{now[:12]}"))
        if now != was:
            changed[was] = now
    if args.write and changed:
        with open(upstream.__file__, encoding="utf-8", newline="") as f:
            source = f.read()
        with open(upstream.__file__, "w", encoding="utf-8", newline="") as f:
            f.write(put(source, changed))
        print(f"{len(changed)} written in upstream.py")


if __name__ == "__main__":
    main()
