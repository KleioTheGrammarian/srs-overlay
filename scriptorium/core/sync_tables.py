"""Two computers in step: everything of yours in cards.db and library.db as records (sync_state.py), and records back into
the files.

It's all done on copies of the files in memory (Files), so it can run in a thread while the app is being used. What's
written there is taken down, statement by statement, and the app then does the same to the real files at once, if nothing
in them has changed meanwhile (sync.py).

Rows have numbers of their own in each computer's file, so here they go by something that's the same on all of them: a
card or a note by its permanent id, a quote by its words and where they're from, a category by its name and those it's
in."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from scriptorium.core import fitting, scheduler
from scriptorium.core.store import DEFAULT_SETTINGS, SCHEMA, STATE_FIELDS
from scriptorium.core.sync_state import (NEVER, Stamp, State, alive, answer_key, answer_of, basis, fields, gone, live, make,
                                         root, short, unsettled, value)
from scriptorium.lang.languages import LANGUAGES, lang_of_card
from scriptorium.texts.cutouts import COLUMNS as CUTOUT_COLUMNS
from scriptorium.texts.cutouts import Cutouts
from scriptorium.texts.library import Library
from scriptorium.texts.quotes import COLUMNS as QUOTE_COLUMNS
from scriptorium.texts.quotes import Quotes

SEP, LEVEL = "\x1f", "\x1e"         # between the parts of a key, and the levels of a category
MINE = "sync"                       # this file's own row in library.db's meta table (Files.library_is)
LIBRARY_TABLES = {"categories": "id, name, parent, collapsed", "category_works": "urn, category",
                  "arrangement": "item, pos", "positions": "urn, page, ts",
                  "manuscript_marks": "urn, manifest, page, section, ts", "meta": "key, value"}

# ---------------------------------------------------------------- settings that are about you, not about the computer
PLAIN = ("retention", "own_schedule", "new_per_day", "new_by_language", "new_order", "first_weeks", "catch_up",
         "catch_up_waved", "level_colors", "level_colors_light")
# those with several things in them, which count one by one: {the setting: how it's written}
SEVERAL = {"languages": ",", "recommend_hidden": " ", "shipped_decks": "list", "new_limits": "dict",
           "sentences_read": "dict", "mnemotype_places": "dict", "mnemotype_best": "dict", "case_colors": "dict",
           "pos_colors": "dict", "case_colors_light": "dict", "pos_colors_light": "dict", "first_weeks_ticked": "lists",
           "exercises_done": "lists", "my_reading_sets": "dict"}


def taken_apart(name: str, text: str) -> dict[str, object]:
    """A setting as the fields of a record."""
    how = SEVERAL.get(name)
    if how is None:
        return {"": text}
    try:
        if how in (",", " "):
            return {x: 1 for x in text.split(how) if x}
        its = json.loads(text or ("[]" if how == "list" else "{}"))
        if how == "list":
            return {str(x): 1 for x in its}
        if how == "lists":
            return {f"{k}/{x}": 1 for k, them in its.items() for x in them}
        return dict(its.items())
    except (ValueError, AttributeError, TypeError):         # (it makes no sense: the app takes it for nothing, too)
        return {}


def put_together(name: str, its: dict[str, object]) -> str:
    """And the other way round."""
    how = SEVERAL.get(name)
    if how is None:
        return its.get("", DEFAULT_SETTINGS[name])
    its = {k: v for k, v in its.items() if v is not None}
    if name == "languages":
        return ",".join(x for x in LANGUAGES if x in its) or DEFAULT_SETTINGS[name]
    if how in (",", " "):
        return how.join(sorted(its))
    if how == "list":
        return json.dumps(sorted(its), ensure_ascii=False)
    if how == "lists":
        out: dict[str, list[str]] = {}
        for x in sorted(its):
            k, _, rest = x.partition("/")
            out.setdefault(k, []).append(rest)
        return json.dumps(out, ensure_ascii=False)
    return json.dumps(dict(sorted(its.items())), ensure_ascii=False)


# ---------------------------------------------------------------- the files
def lower(name: str) -> str:
    """As SQLite sees a name that's the same whatever its capitals."""
    return "".join(c.lower() if c.isascii() else c for c in name)


def picture_name(data: bytes) -> str:
    """What a picture is called: a checksum of it."""
    return hashlib.sha256(data).hexdigest()


class Files:
    """Copies of the two files, in memory. run() changes them, and keeps what it did in `log`: for each statement, whether
    it's for library.db, the SQL and its values.

    texts: {a text's urn: [when it was imported here, a checksum of its words, if that was wanted]}, now and as it was
    the last time (`before`). new_library: library.db isn't the one there was then, so what isn't in it wasn't deleted.
    The library's connection is this one's from now on."""

    def __init__(self, cards: sqlite3.Connection, library: sqlite3.Connection | None, before: dict[str, list],
                 library_was: str = ""):
        self.db = sqlite3.connect(":memory:", check_same_thread=False)      # (made in one thread, sent from another)
        cards.backup(self.db)
        self.db.executescript(SCHEMA)
        self.lib: sqlite3.Connection | None = None
        self._library, self.library_was, self.before = library, library_was, before
        self.texts: dict[str, list] = {}
        self._words: Callable[[str], list] = lambda urn: []
        if library is not None:
            self._copy_library(library)
        # (a file made anew, or an older copy put back: its token isn't the one it had, or it's fallen behind)
        token, _, n = self.library_is().partition(":")
        was, _, then = library_was.partition(":")
        self.new_library = self.lib is not None and (not token or token != was or int(n) < int(then))
        self.log: list[tuple[bool, str, tuple]] = []
        self.pictures: dict[str, bytes] = {}            # those that came from another computer
        self.found: dict[str, tuple[str, tuple]] = {}   # and where the ones here are: {name: a query for it}
        self.ids: dict[str, dict[str, int]] = {}        # {kind: {key: the row's number here}}
        self.again: dict[tuple[str, str], list[int]] = {}       # and of any others with the same key
        self.shelves = {"quotes": Places(self, Quotes), "cutouts": Places(self, Cutouts), "texts": Places(self, Library)}

    def _copy_library(self, library: sqlite3.Connection):
        self.lib = sqlite3.connect(":memory:", check_same_thread=False)
        self.lib.executescript("""
            CREATE TABLE categories (id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE, parent INTEGER NOT NULL
                DEFAULT 0, collapsed INTEGER NOT NULL DEFAULT 0, UNIQUE (parent, name));
            CREATE TABLE category_works (urn TEXT PRIMARY KEY, category INTEGER NOT NULL);
            CREATE TABLE arrangement (item TEXT PRIMARY KEY, pos INTEGER NOT NULL);
            CREATE TABLE positions (urn TEXT PRIMARY KEY, page INTEGER NOT NULL, ts REAL);
            CREATE TABLE manuscript_marks (urn TEXT NOT NULL, manifest TEXT NOT NULL, page TEXT NOT NULL,
                section TEXT NOT NULL, ts REAL, PRIMARY KEY (urn, manifest, page));
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);""")
        for table, cols in LIBRARY_TABLES.items():
            where = f" WHERE key = '{MINE}'" if table == "meta" else ""
            rows = library.execute(f"SELECT rowid, {cols} FROM {table}{where}").fetchall()
            marks = ", ".join("?" * (cols.count(",") + 2))
            if table == "categories":                       # (its id is its rowid)
                rows, marks = [r[1:] for r in rows], ", ".join("?" * (cols.count(",") + 1))
                self.lib.executemany(f"INSERT INTO {table} ({cols}) VALUES ({marks})", rows)
            else:
                self.lib.executemany(f"INSERT INTO {table} (rowid, {cols}) VALUES ({marks})", rows)
        self.texts = {urn: [when or 0.0, ""] for urn, when in library.execute("SELECT urn, imported FROM works")}
        self._words = lambda urn: library.execute("SELECT cite, text FROM passages WHERE urn = ? ORDER BY seq",
                                                  (urn,)).fetchall()

    def library_is(self) -> str:
        """Which library.db this is, as "<its name>:<how many times it's been brought in step>", or ""."""
        row = self.lib.execute("SELECT value FROM meta WHERE key = ?", (MINE,)).fetchone() if self.lib else None
        return row[0] if row else ""

    def copy_of(self, urn: str) -> str:
        """A checksum of a text as the library has it, or "" if it hasn't: whether a word's place in it on another
        computer is its place here."""
        its = self.texts.get(urn)
        if its is None:
            return ""
        if not its[1]:
            was = self.before.get(urn)
            its[1] = (was[1] if was and was[0] == its[0] and was[1] else
                      hashlib.sha256(json.dumps(self._words(urn)).encode()).hexdigest()[:10])
        return its[1]

    def run(self, sql: str, args: tuple = (), lib: bool = False) -> sqlite3.Cursor:
        """Do something to one of the files, and take it down."""
        self.log.append((lib, sql, args))
        return (self.lib if lib else self.db).execute(sql, args)

    def picture(self, name: str) -> bytes | None:
        """A picture by its name, from here or from another computer."""
        if name in self.pictures:
            return self.pictures[name]
        if name not in self.found:
            return None
        row = self.db.execute(*self.found[name]).fetchone()
        return bytes(row[0]) if row else None

    def close(self):
        """Let the copies go."""
        self.db.close()
        if self._library is not None:
            self._library.close()
        if self.lib is not None:
            self.lib.close()


class Places:
    """The categories of a Shelf by their names: "Poetry", and "Poetry\\x1eHomer" for one inside it, whatever their capitals.
    And where each item is."""

    def __init__(self, files: Files, shelf):
        self.files, self.shelf = files, shelf
        self.lib = shelf is Library
        self.ids: dict[str, int] = {}
        self.names: dict[int, str] = {}
        self._load()

    @property
    def db(self) -> sqlite3.Connection | None:
        """The file they're in."""
        return self.files.lib if self.lib else self.files.db

    def _load(self):
        rows = {} if self.db is None else {i: (n, p) for i, n, p in self.db.execute(
            f"SELECT id, name, parent FROM {self.shelf.CATEGORIES}")}
        self.ids, self.names, self.paths = {}, {}, {}
        for i in rows:
            path, at, seen = [], i, set()
            while at in rows and at not in seen:
                seen.add(at)
                path.insert(0, rows[at][0])
                at = rows[at][1]
            self.paths[i] = LEVEL.join(path)
            self.ids[lower(self.paths[i])] = i
            self.names[i] = rows[i][0]

    def everything(self) -> tuple[dict[str, str], dict[str, int]]:
        """({item: its category}, {item: its place in the order}), as the tables have them."""
        if self.db is None:
            return {}, {}
        table, item = self.shelf.MEMBERS
        return ({it: self.paths[c] for it, c in self.db.execute(f"SELECT {item}, category FROM {table}") if c in self.paths},
                dict(self.db.execute(f"SELECT item, pos FROM {self.shelf.ORDER}")))

    def make(self, path: str, name: str = "") -> int:
        """The number of a category, made if there isn't one, with those it's in."""
        if not path:
            return 0
        if lower(path) not in self.ids:
            up, _, last = path.rpartition(LEVEL)
            its = self.files.run(f"INSERT INTO {self.shelf.CATEGORIES} (name, parent) VALUES (?, ?)",
                                 (name or last, self.make(up)), self.lib).lastrowid
            self.ids[lower(path)], self.names[its], self.paths[its] = its, name or last, path
        return self.ids[lower(path)]

    def put(self, item: str, path: str | None):
        """Put an item in a category, or in none."""
        table, col = self.shelf.MEMBERS
        if path is None:
            self.files.run(f"DELETE FROM {table} WHERE {col} = ?", (item,), self.lib)
        else:
            self.files.run(f"INSERT OR REPLACE INTO {table} VALUES (?, ?)", (item, self.make(path)), self.lib)

    def order(self, item: str, pos: int | None):
        """Give an item its place in the order, or none."""
        if pos is None:
            self.files.run(f"DELETE FROM {self.shelf.ORDER} WHERE item = ?", (item,), self.lib)
        else:
            self.files.run(f"INSERT OR REPLACE INTO {self.shelf.ORDER} VALUES (?, ?)", (item, pos), self.lib)

    def remove(self, path: str):
        """Take a category away, if there's nothing in it (there may be something new, from here)."""
        its = self.ids.get(path)
        if its is None:
            return
        table = self.shelf.MEMBERS[0]
        if (self.db.execute(f"SELECT 1 FROM {table} WHERE category = ? LIMIT 1", (its,)).fetchone()
                or self.db.execute(f"SELECT 1 FROM {self.shelf.CATEGORIES} WHERE parent = ? LIMIT 1", (its,)).fetchone()):
            return
        self.files.run(f"DELETE FROM {self.shelf.CATEGORIES} WHERE id = ?", (its,), self.lib)
        self.order(f"cat:{its}", None)
        del self.ids[path]


# ---------------------------------------------------------------- each kind of thing
@dataclass
class Row:
    """Something as the files have it. changed: when it was, if they say."""
    fields: dict[str, object]
    changed: float | None = None


class Kind:
    """One kind of record. fixed: its fields that you don't change. They're what they were when it was made, though the
    app may move them (a note's place, in another copy of its text), so they're never compared."""
    name = ""
    fixed: frozenset[str] = frozenset()

    def read(self, files: Files) -> dict[str, Row]:
        """All of them."""
        raise NotImplementedError

    def write(self, files: Files, key: str, its: dict | None, had: dict | None, when: float = 0.0):
        """Make one what it should be (None: gone), having been that (None: it wasn't there). when: it was changed."""
        raise NotImplementedError

    def here(self, files: Files, key: str) -> bool:
        """Whether it could be in these files: if it isn't, that doesn't mean it was deleted."""
        return True

    def came(self, files: Files, key: str) -> bool:
        """Whether it couldn't be in them the last time, but can now: a text was imported."""
        return False

    def usual(self, field: str, val) -> bool:
        """Whether that's only what a field is until you set it."""
        return False

    def same(self, field: str, val, other) -> bool:
        """Whether you haven't changed a field."""
        return val == other


class Rows(Kind):
    """A table. key: the columns a row goes by, and `named`: how that's made of them, if not as they are."""

    def __init__(self, name: str, table: str, key: tuple[str, ...], fixed: tuple[str, ...] = (), yours: tuple[str, ...] = (),
                 changed: str = "", named: Callable[[str], str] = str, lib: bool = False, times: tuple[str, ...] = ()):
        self.name, self.table, self.key, self.named, self.changed, self.lib = name, table, key, named, changed, lib
        self.fixed, self.yours, self.times = frozenset(fixed), yours, times
        self.columns = tuple(dict.fromkeys((*fixed, *yours)))

    def of(self, files: Files) -> sqlite3.Connection | None:
        """The file it's in."""
        return files.lib if self.lib else files.db

    def here(self, files: Files, key: str) -> bool:
        return not (self.lib and files.lib is None)

    def came(self, files: Files, key: str) -> bool:
        return self.lib and files.new_library

    def key_of(self, files: Files, row: dict) -> str:
        """What a row is called."""
        return self.named(SEP.join(str(row[c]) for c in self.key))

    def read(self, files: Files) -> dict[str, Row]:
        db, out = self.of(files), {}
        ids = files.ids[self.name] = {}
        if db is None:
            return out
        cols = tuple(dict.fromkeys((*self.columns, *self.key, *((self.changed,) if self.changed else ()))))
        for rowid, *values in db.execute(f"SELECT rowid, {', '.join(cols)} FROM {self.table} ORDER BY rowid"):
            row = dict(zip(cols, values))
            key = self.key_of(files, row)
            if key not in out:
                ids[key] = rowid
                out[key] = Row(self.more(files, rowid, {c: row[c] for c in self.columns}),
                               row[self.changed] if self.changed else None)
            else:
                files.again.setdefault((self.name, key), []).append(rowid)
        return out

    def more(self, files: Files, rowid: int, its: dict) -> dict:
        """The fields of a row, with those that aren't in the table."""
        return its

    def write(self, files: Files, key: str, its: dict | None, had: dict | None, when: float = 0.0):
        rowid = files.ids[self.name].get(key)
        if its is None:
            for its_id in (rowid, *files.again.get((self.name, key), ())) if rowid is not None else ():
                files.run(f"DELETE FROM {self.table} WHERE rowid = ?", (its_id,), self.lib)
            files.ids[self.name].pop(key, None)
            return
        if rowid is None:
            row = {c: its[c] for c in self.columns if c in its}
            if self.changed and self.changed not in row:
                row[self.changed] = when or its.get("created") or time.time()
            files.ids[self.name][key] = files.run(
                f"INSERT INTO {self.table} ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                tuple(self.stored(files, c, v) for c, v in row.items()), self.lib).lastrowid
            return
        new = {c: its[c] for c in self.yours if c in its and (had is None or its[c] != had.get(c))}
        if new and self.changed and self.changed not in new:
            new[self.changed] = when or time.time()
        if new:
            files.run(f"UPDATE {self.table} SET {', '.join(f'{c} = ?' for c in new)} WHERE rowid = ?",
                      (*new.values(), rowid), self.lib)

    def stored(self, files: Files, col: str, val):
        """What goes in a column for a field."""
        return val


class Shelved(Rows):
    """Quotes and cutouts: in categories, in an order of yours, and with a picture, for a cutout."""

    def read(self, files: Files) -> dict[str, Row]:
        self._in, self._at = files.shelves[self.name].everything()
        return super().read(files)

    def more(self, files: Files, rowid: int, its: dict) -> dict:
        item = f"{self.name[:-1]}:{rowid}"
        if "picture" in its:
            query = ("SELECT picture FROM cutouts WHERE id = ?", (rowid,))
            its["picture"] = _named(files, its["picture"], query)
        return its | {"category": self._in.get(item), "pos": self._at.get(item)}

    def stored(self, files: Files, col: str, val):
        return files.picture(val) if col == "picture" else val

    def usual(self, field: str, val) -> bool:
        return field in ("category", "pos") and val is None

    def same(self, field: str, val, other) -> bool:
        return val == other or field == "category" and _same_category(val, other)

    def write(self, files: Files, key: str, its: dict | None, had: dict | None, when: float = 0.0):
        places, item = files.shelves[self.name], files.ids[self.name].get(key)
        if its is None and item is not None:
            places.put(f"{self.name[:-1]}:{item}", None)
            places.order(f"{self.name[:-1]}:{item}", None)
            if self.name == "cutouts":
                files.run("DELETE FROM card_pictures WHERE cutout = ?", (item,))
        super().write(files, key, its, had, when)
        if its is not None:
            item, had = f"{self.name[:-1]}:{files.ids[self.name][key]}", had or {}
            if its.get("category") != had.get("category"):
                places.put(item, its.get("category"))
            if its.get("pos") != had.get("pos"):
                places.order(item, its.get("pos"))


def _same_category(a: str | None, b: str | None) -> bool:
    return bool(a) and bool(b) and lower(a) == lower(b)


def _named(files: Files, picture: bytes, query: tuple[str, tuple]) -> str:
    name = picture_name(picture)
    files.found.setdefault(name, query)
    return name


class Fixes(Rows):
    """The headwords and the parses you've chosen. One for a single word goes by the word's place, and only counts in a
    copy of the text that's the same as the one it was chosen in."""

    def key_of(self, files: Files, row: dict) -> str:
        return SEP.join((*(str(row[c]) for c in self.key), files.copy_of(row["urn"]) if row["urn"] else ""))

    def _text(self, key: str) -> tuple[str, str]:
        parts = key.split(SEP)
        return parts[self.key.index("urn")], parts[-1]

    def here(self, files: Files, key: str) -> bool:
        urn, copy = self._text(key)
        return not urn or files.copy_of(urn) == copy

    def came(self, files: Files, key: str) -> bool:
        urn, copy = self._text(key)
        return bool(urn) and files.before.get(urn, ["", ""])[1] != copy


class Categories(Kind):
    """The categories of a Shelf, by their names. "" is Not in a category, which has only a place."""

    def __init__(self, name: str, shelf: str):
        self.name, self.shelf = name, shelf

    def here(self, files: Files, key: str) -> bool:
        return files.shelves[self.shelf].db is not None

    def came(self, files: Files, key: str) -> bool:
        return self.shelf == "texts" and files.new_library

    def usual(self, field: str, val) -> bool:
        return val is None

    def read(self, files: Files) -> dict[str, Row]:
        places = files.shelves[self.shelf]
        at = places.everything()[1]
        out = {path: Row({"name": places.names[i], "pos": at.get(f"cat:{i}")}) for path, i in places.ids.items()}
        if "cat:0" in at:
            out[""] = Row({"name": "", "pos": at["cat:0"]})
        return out

    def write(self, files: Files, key: str, its: dict | None, had: dict | None, when: float = 0.0):
        places = files.shelves[self.shelf]
        if its is None:                         # (at the end: what was in it may go somewhere else first)
            return
        cid = places.make(key, its["name"]) if key else 0
        if key and places.names[cid] != its["name"] and lower(its["name"]) == key.split(LEVEL)[-1]:
            files.run(f"UPDATE {places.shelf.CATEGORIES} SET name = ? WHERE id = ?", (its["name"], cid), places.lib)
        if its.get("pos") != (had or {}).get("pos"):
            places.order(f"cat:{cid}", its.get("pos"))


class Texts(Kind):
    """What's yours about each text in the library: its category, its place in the order and the page you're on. A text
    that isn't in this library keeps them, for when it is."""
    name = "texts"

    def here(self, files: Files, key: str) -> bool:
        return key in files.texts

    def came(self, files: Files, key: str) -> bool:
        return key in files.texts and (files.new_library or key not in files.before)

    def usual(self, field: str, val) -> bool:
        return val is None

    def same(self, field: str, val, other) -> bool:
        # (the importer moves your page to where its words are in a new copy: that isn't you turning it)
        return (val == other or field == "page" and bool(val) and bool(other) and val[1] == other[1]
                or field == "category" and _same_category(val, other))

    def read(self, files: Files) -> dict[str, Row]:
        if files.lib is None:
            return {}
        inside, at = files.shelves["texts"].everything()
        pages = {u: [page, ts or 0.0] for u, page, ts in files.lib.execute("SELECT urn, page, ts FROM positions")}
        every = inside.keys() | pages.keys() | {i for i in at if not i.startswith("cat:")}
        return {u: Row({"category": inside.get(u), "pos": at.get(u), "page": pages.get(u)}) for u in every
                if u in files.texts}

    def write(self, files: Files, key: str, its: dict | None, had: dict | None, when: float = 0.0):
        its, had, places = its or {}, had or {}, files.shelves["texts"]
        if its.get("category") != had.get("category"):
            places.put(key, its.get("category"))
        if its.get("pos") != had.get("pos"):
            places.order(key, its.get("pos"))
        if its.get("page") and its["page"] != had.get("page"):
            files.run("INSERT OR REPLACE INTO positions VALUES (?, ?, ?)", (key, *its["page"]), True)


class Settings(Kind):
    """The settings that are about you."""
    name = "settings"

    def read(self, files: Files) -> dict[str, Row]:
        its = dict(files.db.execute("SELECT key, value FROM settings"))
        return {k: Row(taken_apart(k, its[k])) for k in (*PLAIN, *SEVERAL) if k in its}

    def here(self, files: Files, key: str) -> bool:
        return False                            # (never deleted: one that isn't there was never set)

    def write(self, files: Files, key: str, its: dict | None, had: dict | None, when: float = 0.0):
        if its is not None and key in DEFAULT_SETTINGS and (key in PLAIN or key in SEVERAL):
            files.run("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, put_together(key, its)))


class Paused(Kind):
    """Which decks are paused: every deck has one, to say that it isn't."""
    name = "paused"

    def read(self, files: Files) -> dict[str, Row]:
        paused = {n for n, in files.db.execute("SELECT name FROM paused_decks")}
        decks = {n for n, in files.db.execute("SELECT DISTINCT deck FROM cards")}
        return {n: Row({"on": int(n in paused)}) for n in decks | paused}

    def here(self, files: Files, key: str) -> bool:
        return False                            # (a deck with no cards left isn't one that was started again)

    def usual(self, field: str, val) -> bool:
        return val == 1                         # (the decks the app comes with are, till you start them)

    def write(self, files: Files, key: str, its: dict | None, had: dict | None, when: float = 0.0):
        if its and its["on"]:
            files.run("INSERT OR IGNORE INTO paused_decks VALUES (?)", (key,))
        else:
            files.run("DELETE FROM paused_decks WHERE name = ?", (key,))


class Cards(Kind):
    """The cards themselves. (Their schedules and answers: read_sched, write_sched.)"""
    name = "cards"
    COLUMNS = ("deck", "front", "back", "off", "gap", "hint", "kind", "created")
    SIDES = ("front", "back")
    USUAL = {"off": 1, "gap": 0, "hint": ""}        # (off: the decks the app comes with were, once)

    def usual(self, field: str, val) -> bool:
        return val is None or self.USUAL.get(field) == val

    def read(self, files: Files) -> dict[str, Row]:
        ids, out = files.ids.setdefault("cards", {}), {}
        ids.clear()
        for its_id, uid, *values in files.db.execute(f"SELECT id, uid, {', '.join(self.COLUMNS)} FROM cards"):
            ids[uid] = its_id
            out[uid] = Row(dict(zip(self.COLUMNS, values)))
        by_id = {i: out[u].fields for u, i in ids.items()}
        for card, side, image in files.db.execute("SELECT card_id, side, image FROM card_images"):
            if card in by_id:
                by_id[card][f"image:{side}"] = _named(files, image, (
                    "SELECT image FROM card_images WHERE card_id = ? AND side = ?", (card, side)))
        cutouts = {i: key for key, i in files.ids["cutouts"].items()}
        for card, side, cutout in files.db.execute("SELECT card_id, side, cutout FROM card_pictures"):
            if card in by_id and cutout in cutouts:
                by_id[card][f"cutout:{side}"] = cutouts[cutout]
        return out

    def write(self, files: Files, key: str, its: dict | None, had: dict | None, when: float = 0.0):
        ids = files.ids["cards"]
        its_id = ids.get(key)
        if its is None:
            if its_id is not None:
                for table, col in (("cards", "id"), ("reviews", "card_id"), ("practice", "card_id"),
                                   ("card_pictures", "card_id"), ("card_images", "card_id")):
                    files.run(f"DELETE FROM {table} WHERE {col} = ?", (its_id,))
                del ids[key]
            return
        had = had or {}
        if its_id is None:
            row = {"off": 0, "gap": 0, "hint": "", "kind": "word"} | {c: its[c] for c in self.COLUMNS if c in its}
            row |= {"uid": key, "due": row["created"], "lang": lang_of_card(row["front"], row["back"]),
                    "word": None if row["kind"] == "word" else ""}
            ids[key] = its_id = files.run(f"INSERT INTO cards ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                                          tuple(row.values())).lastrowid
        else:
            new = {c: its[c] for c in self.COLUMNS if c in its and its[c] != had.get(c)}
            if "front" in new or "back" in new:
                new["lang"] = lang_of_card(its["front"], its["back"])
            if "front" in new or "kind" in new:         # (which word it teaches is worked out again: vocab.py)
                new["word"] = None if its.get("kind", "word") == "word" else ""
            if new:
                files.run(f"UPDATE cards SET {', '.join(f'{c} = ?' for c in new)} WHERE id = ?", (*new.values(), its_id))
        for side in self.SIDES:
            name = its.get(f"image:{side}")
            if name != had.get(f"image:{side}"):
                picture = files.picture(name) if name else None
                if picture is None:
                    files.run("DELETE FROM card_images WHERE card_id = ? AND side = ?", (its_id, side))
                else:
                    files.run("INSERT OR REPLACE INTO card_images VALUES (?, ?, ?)", (its_id, side, picture))
            name = its.get(f"cutout:{side}")
            if name != had.get(f"cutout:{side}"):
                cutout = files.ids["cutouts"].get(name)
                if cutout is None:
                    files.run("DELETE FROM card_pictures WHERE card_id = ? AND side = ?", (its_id, side))
                else:
                    files.run("INSERT OR REPLACE INTO card_pictures VALUES (?, ?, ?)", (its_id, side, cutout))


_CUTOUT = tuple(c for c in CUTOUT_COLUMNS if c not in ("label", "created"))
_QUOTE = tuple(c for c in QUOTE_COLUMNS if c != "created")      # (what's removed and saved again has another)
KINDS: tuple[Kind, ...] = (             # in the order they're written: what others need comes first
    Settings(),
    Categories("quote_categories", "quotes"), Shelved("quotes", "quotes", ("urn", "cite", "text"), _QUOTE, ("created",), named=short),
    Categories("cutout_categories", "cutouts"),
    Shelved("cutouts", "cutouts", ("manifest", "canvas", "x", "y", "w", "h"), (*_CUTOUT, "picture"), ("label", "created"),
            named=short),
    Categories("categories", "texts"), Texts(),
    Rows("marks", "manuscript_marks", ("urn", "manifest", "page"), ("urn", "manifest", "page"), ("section",), "ts", lib=True),
    Cards(), Paused(),
    Rows("past_days", "past_days", ("uid",), ("uid", "day", "answers", "asked", "remembered", "ratings")),
    Rows("forms", "form_rules", ("lemma_key", "form"), ("lemma_key", "form"), ("split",)),
    Fixes("headwords", "lemma_fixes", ("form_key", "orig_key", "urn", "seq", "start"),
          ("form_key", "orig_key", "urn", "seq", "start"), ("lemma", "pos", "created")),
    Fixes("parses", "parse_fixes", ("form_key", "lemma_key", "was", "urn", "seq", "start"),
          ("form_key", "lemma_key", "was", "urn", "seq", "start"), ("pos", "feats", "created")),
    Rows("searches", "searches", ("name",), (), ("name", "query", "created"), named=lower),
    Rows("written", "compositions", ("created",), ("created",), ("lang", "text"), "changed"),
    Rows("translations", "my_translations", ("urn", "cite", "text"), _QUOTE, ("mine", "created"), "changed",
         named=short),
    Rows("notes", "notes", ("uid",), (*QUOTE_COLUMNS, "uid", "raw", "before", "after", "copy"), ("color", "note"), "changed"),
    Rows("finished", "finished", ("urn", "at", "cite", "end_cite"),
         ("urn", "seq", "end_seq", "cite", "end_cite", "copy", "at")),
    Rows("reading", "reading", ("uid",), ("uid", "urn", "title", "place"), ("at", "seconds", "words", "pages")),
    Rows("misses", "form_misses", ("lang", "drill", "lemma", "pos", "what"), ("lang", "drill", "lemma", "pos", "what"),
         ("times", "at"), "at"),
    Rows("own", "own_texts", ("urn",), ("urn", "created"), ("author", "title", "text", "verse"), "changed"),
    Rows("editions", "pasted_editions", ("urn", "name", "text"), ("urn", "name", "text"), ("created",), named=short),
    Rows("pages", "page_readings", ("urn", "manifest", "canvas"), ("urn", "manifest", "canvas"), ("text",), "changed"),
    Rows("kept", "sync_kept", ("id",), ("id", "kind", "name", "field", "text", "computer", "at")),
)
SHELVES = {"quote_categories": "quotes", "cutout_categories": "cutouts", "categories": "texts"}
PICTURES = {"cards": ("image:front", "image:back"), "cutouts": ("picture",)}


def pictures_in(state: State) -> set[str]:
    """The names of every picture there is."""
    return {name for kind, its in PICTURES.items() for r in state.records[kind].values() for f in its
            if (name := value(r, f))}


# ---------------------------------------------------------------- the files as a State
@dataclass
class Scanned:
    """What was read from the files: the state, now; the rows as they are ({kind: {key: fields}}); what's known of but
    isn't in the files and should be, as its text was imported; and the cards as they are (read_sched)."""
    state: State
    rows: dict[str, dict[str, dict]]
    missing: list[tuple[str, str]] = field(default_factory=list)
    cards: dict[str, HasCard] = field(default_factory=dict)


@dataclass
class HasCard:
    """A card's schedule and answers, as the file has them."""
    values: list                                        # STATE_FIELDS
    answers: dict[str, list[int]] = field(default_factory=dict)     # {its key: the rows it's in}
    anew: set[str] = field(default_factory=set)         # those to a card that had been made new again
    practice: list | None = None


def scan(files: Files, old: State, now: float, me: str, first: tuple[float, float] | None = None) -> Scanned:
    """The files as a State. What isn't as it was (`old`) was changed by you, here, since then, and gets the stamp of now,
    or of when the files say it was. first: nothing is known of these files yet, so there's no telling when anything in
    them was changed. It gets the first of these stamps, and the second if it's only what it is until you set it."""
    out = Scanned(State(), {})
    state = out.state
    state.same = dict(old.same)
    for kind in old.records:
        state.records[kind] = dict(old.records[kind])       # (kinds a later version has are kept, and passed on)
    for kind in KINDS:
        have, was = kind.read(files), old.records.get(kind.name, {})
        its = state.records[kind.name]
        out.rows[kind.name] = {k: r.fields for k, r in have.items()}
        for key, row in have.items():
            before = was.get(key)
            if alive(before) and kind.came(files, key):         # (what isn't set here wasn't taken away)
                row = Row({f: v for f, v in row.fields.items() if not kind.usual(f, v)}, row.changed)
                out.missing.append((kind.name, key))
                record = _changed(kind, before, row, now, me, first, False)
            else:
                record = _changed(kind, before, row, now, me, first)
            if record is not before:
                its[key] = record
        for key in [k for k, r in was.items() if k not in have and alive(r)]:
            if kind.here(files, key):
                if kind.came(files, key):
                    out.missing.append((kind.name, key))
                else:
                    its[key] = gone(_after(now, me, was[key]))
    _read_sched(files, old, out, now, me)
    return out


def _after(now: float, me: str, record: dict, when: float | None = None) -> Stamp:
    """The stamp of a change to a record: later than any it has."""
    last = max(s[0] for _, s in fields(record).values()) if alive(record) else record["x"][0]
    if when is not None and last < when <= now:
        return [when, me]
    return [now if now > last else last + 0.001, me]


def _changed(kind: Kind, was: dict | None, row: Row, now: float, me: str, first: tuple[float, float] | None,
             whole: bool = True) -> dict | None:
    """The record of a row, given the one there was. whole: a field the row hasn't got was taken away."""
    if not alive(was):
        if all(v is None for v in row.fields.values()):
            return was
        if was is not None:                             # (it was deleted, and it's back)
            stamp = _after(now, me, was, row.changed)
            return make({f: (v, stamp) for f, v in row.fields.items() if v is not None})
        if not first:
            stamp = [row.changed if row.changed and row.changed <= now else now, me]
            return make({f: (v, stamp) for f, v in row.fields.items() if v is not None})
        out = {}
        for f, v in row.fields.items():
            if v is not None:
                strong = row.changed if row.changed and f not in kind.fixed else first[0]
                out[f] = (v, [first[1] if kind.usual(f, v) else strong, me])
        return make(out)
    its, new = None, None
    for f in row.fields.keys() | was["f"].keys():
        if f in kind.fixed or f not in row.fields and (not whole or _unknown(kind, f)):
            continue
        v = row.fields.get(f)
        if not kind.same(f, v, was["f"].get(f)):
            its = its or fields(was)
            new = new or _after(now, me, was, row.changed)
            its[f] = (v, new)
    return make(its) if its else was


def _unknown(kind: Kind, f: str) -> bool:
    """Whether a field is one that only a later version has."""
    if isinstance(kind, Rows):
        return f not in kind.columns and f not in ("category", "pos")
    if isinstance(kind, Cards):
        return f not in kind.COLUMNS and f.partition(":")[0] not in ("image", "cutout")
    return isinstance(kind, (Texts, Categories)) and f not in ("category", "pos", "page", "name")


# ---------------------------------------------------------------- schedules
def _read_sched(files: Files, old: State, out: Scanned, now: float, me: str):
    """Every card's answers and its schedule."""
    uids = {i: u for u, i in files.ids["cards"].items()}
    cards = out.cards
    for its_id, *values in files.db.execute(f"SELECT id, {', '.join(STATE_FIELDS)} FROM cards"):
        cards[uids[its_id]] = HasCard(values)
    gaps: dict[str, dict[str, float]] = {}
    for its_id, card, ts, rating, gap, marked, prev in files.db.execute(
            "SELECT id, card_id, ts, rating, interval, marked, prev_state FROM reviews ORDER BY card_id, ts, id"):
        uid = uids.get(card)
        if uid is not None:
            key = answer_key(ts, rating, marked)
            if prev == "new" and cards[uid].answers:
                cards[uid].anew.add(key)
            cards[uid].answers.setdefault(key, []).append(its_id)
            gaps.setdefault(uid, {})[key] = gap
    for card, ts, missed in files.db.execute("SELECT card_id, ts, missed FROM practice"):
        if card in uids:
            cards[uids[card]].practice = [ts, missed]
    state = out.state
    for uid, card in cards.items():
        was, before = old.sched.get(uid, {}), old.answers.get(uid, {})
        answers = gaps.get(uid, {})
        if was or answers or card.values[0] != "new" or card.practice:
            its = _sched(was, before, answers, card, now, me)
            if its:
                state.sched[uid] = its
        if answers:
            state.answers[uid] = before if before == answers else answers
    for uid in old.sched.keys() - cards.keys():         # (deleted: see sync_state.join)
        state.sched[uid] = old.sched[uid]
    for uid in old.answers.keys() - cards.keys():
        state.answers[uid] = old.answers[uid]


def _sched(was: dict, before: dict[str, float], answers: dict[str, float], card: HasCard, now: float, me: str) -> dict:
    """What there is to say of a card's schedule (see sync_state.join_sched)."""
    its: dict = {}
    back = {k: [now, me, 0] for k in before if k not in answers}            # taken back here since
    back |= {k: how for k, how in was.get("x", {}).items() if not (how[2] == 0 and k in answers)}
    back |= {k: [max(now, how[0] + 0.001), me, 1] for k, how in was.get("x", {}).items() if how[2] == 0 and k in answers}
    if back:
        its["x"] = back
    if card.anew or "n" in was:
        its["n"] = sorted(card.anew.union(was.get("n", ())))
    values = dict(zip(STATE_FIELDS, card.values))
    # which answers its schedule comes from: those since it was made new again, of which `reps` says how many there are
    keys = sorted(answers, key=lambda k: (answer_of(k)[0], k))
    n = 0 if values["state"] == "new" else min(values["reps"], len(keys))
    since = 0.0
    if n < len(keys):
        since = answer_of(keys[len(keys) - n - 1])[0]
        if n and answer_of(keys[len(keys) - n])[0] == since:                # (two at the same moment)
            since = 0.0
        elif values["state"] == "new" and values["due"] > since:            # (that's when it was)
            since = values["due"]
    if "r" in was and live(keys, was) == live(keys, {"r": [since]}):
        its["r"] = was["r"]
    elif since or "r" in was:
        its["r"] = [since, [max(now, was["r"][1][0] + 0.001) if "r" in was else now, me]]
    if card.practice or "p" in was:
        its["p"] = max(x for x in (card.practice, was.get("p")) if x)
    if values["state"] != "new":
        now_is, had = basis(live(keys, its)), was.get("q")
        if had and had[1] == now_is and had[0] == card.values:
            its["q"] = had
        else:
            last = values["last_review"] or 0.0
            after = had[2][0] if had else NEVER[0]
            fresh = last if last > after and (not had or had[1] != now_is) else max(now, after + 0.001)
            its["q"] = [card.values, now_is, [fresh, me]]
    return its


def replayer(state: State, retry: int) -> Callable[[str, list[str]], tuple[list, list]]:
    """What works out a schedule from answers, by the settings in the state."""
    text = value(state.records["settings"].get("own_schedule"), "") or ""
    try:
        percent = int(value(state.records["settings"].get("retention"), "") or DEFAULT_SETTINGS["retention"])
    except ValueError:
        percent = int(DEFAULT_SETTINGS["retention"])
    retention = min(scheduler.MAX_RETENTION, max(scheduler.MIN_RETENTION, percent / 100))
    memory = fitting.from_text(text)[0]

    def replay(uid: str, keys: list[str]) -> tuple[list, list]:
        final, trail = scheduler.replay([answer_of(k)[:2] for k in keys], retention, retry, uid, memory)
        return [getattr(final, f) for f in STATE_FIELDS], trail
    return replay


def settle(state: State, retry: int, also: set[str] = frozenset()):
    """Work out the schedules that nobody had all the answers for, and those of `also`. Every computer that does it comes to
    the same, so none of them has to wait for another."""
    replay = replayer(state, retry)
    for uid in {*unsettled(state), *also}:
        its = live(state.answers.get(uid, {}), state.sched.get(uid, {}))
        if its:
            state.sched[uid] = state.sched.get(uid, {}) | {
                "q": [replay(uid, its)[0], basis(its), [answer_of(its[-1])[0], ""]]}


def as_here(here: State, joined: State, now: float, me: str) -> State:
    """What all the computers have, but changed now to how it is on this one: a backup was put back here, and it's what
    you want on the others as well."""
    out = joined.copy()
    for kind, its in joined.records.items():
        for key, record in its.items():
            mine = here.records.get(kind, {}).get(key)
            if record == mine or not alive(mine) and not alive(record):
                continue
            stamp = _after(now, me, record)
            if not alive(mine):
                out.records[kind][key] = gone(stamp)
                continue
            was, new = fields(record), {}
            for f in mine["f"].keys() | was.keys():
                v = mine["f"].get(f)
                new[f] = was[f] if f in was and was[f][0] == v else (v, stamp)
            if alive(record):
                out.records[kind][key] = make(new)
            else:
                out.records[kind][key] = make({f: (v, stamp) for f, v in mine["f"].items()})
    for uid in joined.sched.keys() | joined.answers.keys() | here.sched.keys() | here.answers.keys():
        mine, its = here.sched.get(uid, {}), joined.sched.get(uid, {})
        answers, theirs = here.answers.get(uid, {}), joined.answers.get(uid, {})
        if not alive(out.records["cards"].get(uid)):
            continue
        if mine != its or answers != theirs:
            stamp, new = [max(now, *(s[-1][0] for s in (its.get("q"), its.get("r")) if s), 0.0) + 0.001, me], dict(mine)
            back = dict(its.get("x", {})) | {k: [*stamp, 0] for k in theirs if k not in answers}
            back |= {k: [*stamp, 1] for k in answers if k in back and not back[k][2]}
            if back:
                new["x"] = back
            if "n" in mine or "n" in its:
                new["n"] = sorted({*mine.get("n", ()), *its.get("n", ())})
            if "q" in mine:
                new["q"] = [*mine["q"][:2], stamp]
            if "r" in mine or "r" in its:
                new["r"] = [mine["r"][0] if "r" in mine else 0.0, stamp]
            out.sched[uid], out.answers[uid] = new, answers
    return out


# ---------------------------------------------------------------- and back into them
def write(files: Files, seen: Scanned, after: State, retry: int) -> set[str]:
    """Make the files as this state is, where they aren't. The kinds of things that changed."""
    before, changed = seen.state, set()
    if after.same != before.same:
        _rename(files, seen, after)
    back = {(kind, key) for kind, key in seen.missing}
    for kind in KINDS:
        was, rows = before.records[kind.name], seen.rows[kind.name]
        for key, record in after.records[kind.name].items():
            if (record is was.get(key) or record == was.get(key)) and (kind.name, key) not in back:
                continue
            its, had = record["f"] if alive(record) else None, rows.get(key)
            if its is None and had is None or its is not None and not kind.here(files, key) and kind.name not in (
                    "settings", "paused"):
                continue
            if its is not None and had is not None and all(
                    kind.same(f, its.get(f), had.get(f)) for f in its.keys() | had.keys() if f not in kind.fixed):
                continue
            kind.write(files, key, its, had, max(0.0, max(s[0] for _, s in fields(record).values())) if its else 0.0)
            changed.add(kind.name)
    for name, shelf in SHELVES.items():             # a category that went, once it's empty: those inside others first
        for key in sorted((k for k, r in after.records[name].items() if not alive(r)), key=lambda k: -k.count(LEVEL)):
            if key in files.shelves[shelf].ids:
                files.shelves[shelf].remove(key)
                changed.add(name)
    if _write_sched(files, seen, after, retry):
        changed.add("cards")
    return changed


def _rename(files: Files, seen: Scanned, after: State):
    """Cards that turned out to be the same as another go by that one's id."""
    ids, rows = files.ids["cards"], seen.rows["cards"]
    for old in sorted(uid for uid in ids if uid in after.same):
        now = root(after.same, old)
        if now not in ids:
            files.run("UPDATE cards SET uid = ? WHERE id = ?", (now, ids[old]))
            ids[now] = ids.pop(old)
            rows[now], seen.cards[now] = rows.pop(old), seen.cards.pop(old)
        else:                                       # (both are here: all the answers go to one of them)
            for f in PICTURES["cards"]:
                if (name := rows[old].get(f)) and (picture := files.picture(name)):
                    files.pictures[name] = picture
            files.run("UPDATE reviews SET card_id = ? WHERE card_id = ?", (ids[now], ids[old]))
            for key, its in seen.cards.pop(old).answers.items():
                seen.cards[now].answers.setdefault(key, []).extend(its)
            KIND["cards"].write(files, old, None, rows.pop(old))


def _write_sched(files: Files, seen: Scanned, after: State, retry: int) -> bool:
    replay, before, any_of_them = replayer(after, retry), seen.state, False
    for uid, its_id in files.ids["cards"].items():
        sched, answers = after.sched.get(uid, {}), after.answers.get(uid, {})
        have = seen.cards.get(uid)
        if sched == before.sched.get(uid, {}) and answers == before.answers.get(uid, {}) and (
                have or not sched and not answers):
            continue
        had = have.answers if have else {}
        keys, was = sorted(answers, key=lambda k: (answer_of(k)[0], k)), before.sched.get(uid, {})
        if had.keys() != answers.keys() or keys and any(sched.get(x) != was.get(x) for x in "rn"):
            any_of_them = True
            for key in had.keys() - answers.keys():
                for row in had[key]:
                    files.run("DELETE FROM reviews WHERE id = ?", (row,))
            n = len(keys) - len(live(keys, sched))
            starts = sorted({0, n, len(keys), *(i for i, k in enumerate(keys) if k in sched.get("n", ()))})
            trail = [step for i, j in zip(starts, starts[1:]) for step in replay(uid, keys[i:j])[1]]
            for key, (state_before, then) in zip(keys, trail):
                history = (state_before, then.stability, then.difficulty)
                if key in had:
                    for row in had[key]:
                        files.run("UPDATE reviews SET prev_state = ?, stability = ?, difficulty = ? WHERE id = ?",
                                  (*history, row))
                else:
                    ts, rating, marked = answer_of(key)
                    files.run("INSERT INTO reviews (card_id, ts, rating, interval, ease, prev_state, stability, "
                              "difficulty, marked) VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?)",
                              (its_id, ts, rating, answers[key], *history, marked))
        if "q" in sched:
            values = sched["q"][0]
        else:
            created = value(after.records["cards"].get(uid), "created") or 0.0
            values = ["new", 0.0, 0.0, 0.0, 0, 0, max(created, sched["r"][0] if "r" in sched else 0.0), None]
        if have is None or values != have.values:
            any_of_them = True
            files.run(f"UPDATE cards SET {', '.join(f'{f} = ?' for f in STATE_FIELDS)} WHERE id = ?", (*values, its_id))
        if "p" in sched and (have is None or sched["p"] != have.practice):
            files.run("INSERT OR REPLACE INTO practice VALUES (?, ?, ?)", (its_id, *sched["p"]))
    return any_of_them


KIND = {kind.name: kind for kind in KINDS}


def open_quietly(path: str) -> sqlite3.Connection:
    """A file, only to read it. (Files may be closed in another thread than it was made in.)"""
    return sqlite3.connect(f"{Path(path).absolute().as_uri()}?mode=ro", uri=True, timeout=30, check_same_thread=False)
