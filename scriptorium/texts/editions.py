"""The printed book a text was made from: who edited it, where and when. A paper names it, as line and section numbers
aren't quite the same in every edition. They're in a list that ships with the app (resources/editions/printed.tsv),
made from the headers of the collections' files by maintenance/list_editions.py."""
from __future__ import annotations

import os
from functools import lru_cache
from typing import NamedTuple

from scriptorium import paths

PATH = os.path.join(paths.RESOURCES, "editions", "printed.tsv")
PERSEUS, FIRST1K, EBIBLE = "Perseus Digital Library", "First Thousand Years of Greek", "eBible.org"


class Printed(NamedTuple):
    """A printed book, as its title page has it."""
    title: str
    volume: str = ""
    editors: tuple[str, ...] = ()
    place: str = ""
    publisher: str = ""
    year: str = ""
    series: str = ""
    link: str = ""                  # a scan of it


CLEMENTINE = Printed("Biblia Sacra Vulgatae Editionis (the Clementine Vulgate)", year="1598",
                     link="https://ebible.org/latVUC/")


@lru_cache(maxsize=1)
def the_list() -> dict[str, Printed]:
    """{an edition's name in the collections, "tlg0059.tlg002.perseus-grc2": the book it's from}"""
    out = {}
    try:
        with open(PATH, encoding="utf-8") as f:
            for row in f:
                name, *cells = row.rstrip("\n").split("\t")
                if not row.startswith("#") and len(cells) == len(Printed._fields):
                    book = Printed(*cells)
                    out[name] = book._replace(editors=tuple(e for e in cells[2].split("; ") if e))
    except OSError:
        pass
    return out


def printed(edition: str) -> Printed | None:
    """The book an edition is from, by its urn ("urn:cts:greekLit:tlg0059.tlg002.perseus-grc2"), if it's known."""
    return the_list().get(edition.split(":")[-1]) or (CLEMENTINE if ".ebible-lat" in edition else None)


def only_edition(urn: str) -> str:
    """A work's edition when the list has just one ("urn:cts:greekLit:tlg0059.tlg002" → "….perseus-grc2"), or ""."""
    work = urn.split(":")[-1] + "."
    found = [name for name in the_list() if name.startswith(work)]
    return urn + "." + found[0][len(work):] if len(found) == 1 else ""


def collection(edition: str) -> str:
    """The collection an edition is in, by its urn."""
    return EBIBLE if ".ebible-" in edition else FIRST1K if "1st1K" in edition or ".opp-" in edition else PERSEUS
