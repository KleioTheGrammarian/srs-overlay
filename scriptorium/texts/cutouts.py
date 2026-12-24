"""Cutouts: parts of manuscript pages you've cut out in the manuscript window, kept in cards.db with your other work.

Each keeps its own picture, so it stays when the library's pictures can't be reached, or the manuscript leaves the
list; and what it's of: the text, the manuscript, the page and where on it, and the library's credit and licence. A
cutout can be shown on a side of a card (Store.card_pictures). Cutouts are a Shelf, like the quotes, with categories
and an order of their own.

picture_size() reads a picture's size without Pillow; narrow() is the Cutouts tab's search and filters."""
from __future__ import annotations

import sqlite3
import struct
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import cached_property

from scriptorium.lang.languages import bare, lang_of_urn
from scriptorium.texts.library import work_names
from scriptorium.texts.shelf import Shelf

NAMES = ("author", "title", "author_grc", "title_grc")
# what's kept of each besides the picture, in the order of the table's columns
COLUMNS = ("urn", *NAMES, "ms", "shelfmark", "manifest", "canvas", "page", "x", "y", "w", "h", "place", "label",
           "credit", "rights", "homepage", "pw", "ph", "created")


def picture_size(data: bytes) -> tuple[int, int]:
    """The width and height of a JPEG or PNG picture, read from its header. ValueError if it's neither."""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return struct.unpack(">II", data[16:24])
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 <= len(data):
            if data[i] != 0xFF:
                break
            marker = data[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:     # markers with nothing after them
                i += 2
                continue
            length = struct.unpack(">H", data[i + 2:i + 4])[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):     # a frame: its size
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return w, h
            i += 2 + length
    raise ValueError("not a JPEG or PNG picture")


def picture_kind(data: bytes) -> str:
    """"png" or "jpg": what kind of picture it is, as a file's ending."""
    return "png" if data[:4] == b"\x89PNG" else "jpg"


@dataclass
class Cutout:
    """A part of a manuscript page you've cut out. Its picture is got with Cutouts.picture(), when it's wanted."""
    id: int
    urn: str                        # the text the manuscript is of
    work: dict = field(repr=False)  # that text's names: author, title, author_grc and title_grc
    ms: str                         # the manuscript's name, as the list has it
    shelfmark: str
    manifest: str                   # the library's list of its pages
    canvas: str                     # the page, by that list's id for it
    page: str                       # the page's name: "12r"
    region: tuple[int, int, int, int]       # where on the page's picture it is: x, y, w, h in its pixels
    place: str                      # the section that page starts at, if that was known
    label: str                      # what it says, as you read it
    credit: str = field(repr=False)         # the library's, for its pictures
    rights: str = field(repr=False)         # their licence, often as an address
    homepage: str = field(repr=False)       # the library's page for the manuscript
    size: tuple[int, int]           # the picture's, in pixels
    created: float

    @property
    def item(self) -> str:
        """What it's called on its Shelf: "cutout:12"."""
        return f"cutout:{self.id}"

    @property
    def lang(self) -> str:
        """The language of its text: grc or la."""
        return lang_of_urn(self.urn)

    @property
    def names(self) -> tuple[str, str]:
        """(author, title) of its text, as the Library page shows them."""
        return work_names(self.work)

    @property
    def text_name(self) -> str:
        """Who wrote its text and what it is, in short: "Homer, Iliad"."""
        return ", ".join(x for x in (self.work["author"] or self.work["author_grc"],
                                     self.work["title"] or self.work["title_grc"]) if x)

    @property
    def page_name(self) -> str:
        """Its page as it's called, or else "a page"."""
        return self.page or "a page"

    @property
    def source(self) -> str:
        """The manuscript and the page, in short: "Venetus A, 12r"."""
        return f"{self.ms}, {self.page_name}"

    @property
    def caption(self) -> str:
        """What's said under it on a card: where it's from, and the library's credit."""
        place = f" (the page starts at {self.place})" if self.place else ""
        return " · ".join(x for x in (f"{self.source}{place}", self.credit) if x)

    @cached_property
    def _bare(self) -> str:
        return " ".join(bare(w) for w in " ".join((self.label, self.ms, self.shelfmark, self.page, self.place,
                                                   *(v for v in self.work.values() if v))).split())


class Cutouts(Shelf):
    """Your cutouts, and their categories and order. New ones come first until you put them in an order.

    Saving one doesn't count as a change to your cards (Store.version), so nothing has to be counted again."""
    CATEGORIES, MEMBERS, ORDER = "cutout_categories", ("category_cutouts", "cutout"), "cutout_arrangement"
    LOOSE = ("settings", "cutouts_loose_folded")
    NEW_FIRST = True

    def __init__(self, store):
        self.db: sqlite3.Connection | None = store.db
        self._all: list[Cutout] | None = None

    def read_again(self):
        """They were changed somewhere else (core/sync.py)."""
        self._all = None

    def all(self) -> list[Cutout]:
        """Every cutout, the latest first (without their pictures)."""
        if self._all is None:
            cols = ", ".join(("id", *COLUMNS))
            self._all = [
                Cutout(r["id"], r["urn"], {k: r[k] or "" for k in NAMES}, r["ms"], r["shelfmark"], r["manifest"],
                       r["canvas"], r["page"], (r["x"], r["y"], r["w"], r["h"]), r["place"], r["label"],
                       r["credit"], r["rights"], r["homepage"], (r["pw"], r["ph"]), r["created"])
                for r in self.q(f"SELECT {cols} FROM cutouts ORDER BY created DESC, id DESC")]
        return self._all

    def _listed(self, key=None) -> list[str]:
        return [c.item for c in self.all()]

    def find(self, manifest: str, canvas: str, region) -> Cutout | None:
        """The cutout of just this part of this page, if you've saved it already."""
        region = tuple(int(v) for v in region)
        return next((c for c in self.all() if c.manifest == manifest and c.canvas == canvas
                     and c.region == region), None)

    def add(self, picture: bytes, work: dict, ms: dict, page: tuple[str, str], region, place: str = "",
            label: str = "", source: tuple[str, str, str] = ("", "", ""), cid: int = Shelf.NONE,
            now: float | None = None) -> Cutout:
        """Keep a cutout: its picture (JPEG or PNG); the text it's of (a work from Library.works); the manuscript
        (an entry of the list, with its name, shelfmark and manifest); the page (its id and its name); where on
        the page (x, y, w, h); the section the page starts at; what it says; the library's (credit, licence,
        page). If you have it already, it's that one you get, with the new label if one is given. A category
        puts it there."""
        region = tuple(int(v) for v in region)
        size = picture_size(picture)
        have = self.find(ms["manifest"], page[0], region)
        if have is None:
            name = ms["name"] + (f" ({ms['siglum']})" if ms.get("siglum") else "")
            values = (work["urn"], *(work.get(k) or "" for k in NAMES), name, ms.get("shelfmark", ""),
                      ms["manifest"], page[0], page[1], *region, place, label.strip(), *source, *size,
                      time.time() if now is None else now)
            with self.db:
                self.q(f"INSERT INTO cutouts ({', '.join(COLUMNS)}, picture) "
                       f"VALUES ({', '.join('?' * (len(COLUMNS) + 1))})", (*values, sqlite3.Binary(picture)))
            self._all = None
            have = self.find(ms["manifest"], page[0], region)
        elif label.strip() and label.strip() != have.label:
            self.set_label(have.id, label)
            have = self.by_id(have.id)
        if cid != self.NONE:
            self.set_category([have.item], cid)
        return have

    def get(self, item: str | None) -> Cutout | None:
        """A cutout by its name on the Shelf ("cutout:12"), or None if there's no such one."""
        return next((c for c in self.all() if c.item == item), None)

    def by_id(self, cutout_id: int | None) -> Cutout | None:
        """A cutout by its number, or None if there's no such one."""
        return next((c for c in self.all() if c.id == cutout_id), None)

    def picture(self, cutout_id: int) -> bytes | None:
        """A cutout's picture, as it was saved (JPEG or PNG), or None if there's no such cutout."""
        row = self.q("SELECT picture FROM cutouts WHERE id=?", (cutout_id,)).fetchone()
        return bytes(row[0]) if row else None

    def set_label(self, cutout_id: int, label: str):
        """Say what a cutout reads."""
        with self.db:
            self.q("UPDATE cutouts SET label=? WHERE id=?", (label.strip(), cutout_id))
        self._all = None

    def remove(self, item: str):
        """Delete a cutout, its place in your categories and order, and the cards' use of it (the cards stay)."""
        cutout_id = int(item.split(":")[1])
        with self.db:
            self.q("DELETE FROM cutouts WHERE id=?", (cutout_id,))
            self.q("DELETE FROM category_cutouts WHERE cutout=?", (item,))
            self.q("DELETE FROM cutout_arrangement WHERE item=?", (item,))
            self.q("DELETE FROM card_pictures WHERE cutout=?", (cutout_id,))
        self._all = None


# ---------------------------------------------------------------- search and filters

def matches(cutout: Cutout, text: str) -> bool:
    """Whether every word of a search is in what a cutout reads, its manuscript, its page, the section, or its text's
    names, whatever the accents and capitals."""
    return all(b in cutout._bare for b in (bare(w.strip(".,;:·!?…“”\"()[]")) for w in text.split()) if b)


def narrow(cutouts: Iterable[Cutout], text: str = "", lang: str = "all", ms: str = "", urn: str = "",
           since: float = 0) -> list[Cutout]:
    """The cutouts that pass every filter that's set: a search (see matches), a language, a manuscript (by its
    name), a text, and saved since a time."""
    return [c for c in cutouts if lang in ("all", c.lang) and ms in ("", c.ms) and urn in ("", c.urn)
            and c.created >= since and matches(c, text)]
