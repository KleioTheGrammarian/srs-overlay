"""What a card teaches besides the headword it's for. The texts have ab where a card has ā, ab, abs, and the lemmatizer
gives ἡμεῖς a headword of its own where a card has ἐγώ, ἐμοῦ, (pl.) ἡμεῖς: whoever knows the card knows those too.

They're in a list written for Scriptorium (resources/other_headwords.tsv), by hand: nothing is guessed from a card's
commas, as factum on the card for faciō is no card for factum, a deed."""
from __future__ import annotations

import os
from functools import lru_cache
from typing import NamedTuple

from scriptorium import paths
from scriptorium.lang.languages import LANGUAGES, lang_of, match_key

PATH = os.path.join(paths.RESOURCES, "other_headwords.tsv")
SAME, KNOWN, IF_THERE = "=", ">", "+"           # what the list's first column says of a line (it says so at the top)


class Table(NamedTuple):
    """The list, by the keys headwords are matched by."""
    same: dict[str, tuple[str, ...]]            # a headword -> the others it's one word with
    known: dict[str, tuple[str, ...]]           # -> those that whoever knows it knows
    if_there: dict[str, tuple[str, ...]]        # -> those that count if the card has them as well


@lru_cache(maxsize=None)
def the_list(path: str = PATH) -> Table:
    """The list, read once."""
    table = Table({}, {}, {})
    with open(path, encoding="utf-8-sig") as f:
        for row in f:
            kind, *words = row.rstrip("\n").split("\t")
            if not words or kind not in (SAME, KNOWN, IF_THERE):
                continue
            keys = [match_key(w) for w in words]
            if kind == SAME:
                for k in keys:
                    table.same[k] = tuple(dict.fromkeys((*table.same.get(k, ()), *(x for x in keys if x != k))))
            else:
                part = table.known if kind == KNOWN else table.if_there
                part[keys[0]] = tuple(dict.fromkeys((*part.get(keys[0], ()), *keys[1:])))
    return table


def _tau(key: str) -> str:
    """A Greek headword with ττ for σσ, or σσ for ττ: θάλαττα for θάλασσα."""
    return key.replace("σσ", "ττ") if "σσ" in key else key.replace("ττ", "σσ")


def taught_too(key: str, front: str, back: str) -> tuple[str, ...]:
    """The keys of the headwords that a card for `key` counts for besides that one."""
    table = the_list()
    out: dict[str, None] = {}

    def add(k: str):
        for x in (k, *table.same.get(k, ()), *((_tau(k),) if "σσ" in k or "ττ" in k else ())):
            if x != key:
                out[x] = None
    add(key)
    for k in table.known.get(key, ()):
        add(k)
    wanted = table.if_there.get(key)
    if wanted:
        text = f"{front} {back}"
        there = {match_key(w) for _, _, w in LANGUAGES[lang_of(key)].text.tokenize(text)}
        for k in wanted:
            if k in there:
                add(k)
    return tuple(out)
