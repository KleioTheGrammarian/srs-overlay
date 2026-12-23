"""Ready-made reading sets: a few texts, or books of them, on a theme (the trial of Socrates, Caesar in Gaul), to be put in
the library together. They're in resources/reading_sets.json, which is there to be added to: a set has an id of its own, a
language, a name, a line about it, and its texts in the order they're to be read, each with its urn, a part of it if it
isn't all of it ("1": book 1) and why it's there."""
from __future__ import annotations

import json
import os
from functools import lru_cache
from typing import NamedTuple

from scriptorium import paths

PATH = os.path.join(paths.RESOURCES, "reading_sets.json")


class SetText(NamedTuple):
    """A text of a set, or a part of one ("" for all of it)."""
    urn: str
    part: str
    why: str


class ReadingSet(NamedTuple):
    """A set."""
    id: str
    lang: str
    name: str
    about: str
    texts: tuple[SetText, ...]

    def urns(self) -> list[str]:
        """Its texts, each once, in order."""
        return list(dict.fromkeys(t.urn for t in self.texts))


@lru_cache(maxsize=None)
def the_sets(path: str = PATH) -> tuple[ReadingSet, ...]:
    """Every set there is, in the file's order. A file that can't be read has none."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            rows = json.load(f)["sets"]
        return tuple(ReadingSet(r["id"], r["lang"], r["name"], r["about"], tuple(
            SetText(t["urn"], t.get("part", ""), t["why"]) for t in r["texts"])) for r in rows)
    except (OSError, ValueError, KeyError, TypeError):
        return ()


def sets_in(lang: str) -> list[ReadingSet]:
    """The sets in a language."""
    return [s for s in the_sets() if s.lang == lang]


def put_in_category(library, its: ReadingSet) -> int:
    """Make a category of a set's name, if there's none, with its texts in it, in their order; the category's id. A text
    that you've put in a category yourself stays there. It works before the texts are in the library: that's where they'll
    be when they are."""
    cid = library.find_category(its.name)
    if cid is None:
        cid = library.add_category(its.name)
    where = library.category_of()
    loose = [u for u in its.urns() if u not in where]
    if loose:
        library.set_category(loose, cid)
        have = [i for i in library.layout().get(library.container(cid), []) if i not in loose]
        library.arrange(have + loose)
    return cid
