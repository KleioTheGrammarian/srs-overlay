"""Read access to the reading library (library.db) and the dictionaries
(lexicon.db). Both files are built by the scripts in tools/."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import zlib

import grade
from greek import bare, lang_of, lang_of_urn, match_key, nfc, sort_key
from latin import tidy_card
from lemmafix import Morph

LATIN_ID_BASE = 10_000_000      # Latin dictionary entries are numbered from here (latin.db)

# Parts of speech that don't count as vocabulary: names, unrecognised words.
EXCLUDED_POS = {"PROPN", "X", "PUNCT", "SYM", "SPACE", ""}
NOT_WORDS = {"PUNCT", "SYM", "SPACE", ""}


def natural_key(name: str):
    """Sort key that puts 'Year 2' before 'Year 10'."""
    return [(0, int(p), "") if p.isdigit() else (1, 0, sort_key(p)) for p in re.split(r"(\d+)", name.lower()) if p]


def group_of(urn: str) -> str:
    """'urn:cts:greekLit:tlg0032.tlg006' -> 'tlg0032'"""
    return urn.split(":")[-1].split(".")[0]


def both_names(greek: str, english: str) -> str:
    """'Ξενοφῶν (Xenophon)': the Greek name first, the English in brackets."""
    greek, english = (greek or "").strip(), (english or "").strip()
    if greek and english and greek != english:
        return f"{greek} ({english})"
    return greek or english


def work_names(w: dict) -> tuple[str, str]:
    """(author, title) as shown: Greek first, English in brackets."""
    return both_names(w.get("author_grc"), w.get("author")), both_names(w.get("title_grc"), w.get("title"))


def use_wal(db: sqlite3.Connection, timeout_ms: int) -> None:
    """library.db is shared with the import tool (tools/build_library.py): in WAL mode
    reading never waits for it saving a text, nor it for the window reading. The mode
    stays with the file; if the tool is busy with it just now, it's set next time."""
    try:
        db.execute("PRAGMA busy_timeout = 1000")
        db.execute("PRAGMA journal_mode = WAL")
    except sqlite3.OperationalError:
        pass
    finally:
        db.execute(f"PRAGMA busy_timeout = {timeout_ms}")


class Library:
    """The window's view of library.db. Every write is one transaction (`with self.db:`),
    undone if it fails: a write left half-done would keep the file locked, and the import
    tool, unable to save, would lose every text it imported."""

    def __init__(self, path: str):
        self.path = path
        self.db: sqlite3.Connection | None = None
        self.stamp = 0                  # bumped by reload(), so caches know to refresh
        self.reload()

    def reload(self):
        if self.db is not None:
            self.db.close()
            self.db = None
        if os.path.exists(self.path):
            self.db = sqlite3.connect(self.path, timeout=15)
            use_wal(self.db, 15_000)
            with self.db:
                self._setup()
        self._lemmas: dict[int, tuple[str, str, str]] | None = None
        self._morphs: dict[int, tuple[str, str]] | None = None
        self._keys: dict[str, int] | None = None
        self._forms: dict[str, list] = {}
        self._unsectioned: list[str] | None = None
        self.stamp += 1

    def _setup(self):
        """The tables the window adds to what the import tool makes."""
        self.db.execute("CREATE TABLE IF NOT EXISTS positions "
                        "(urn TEXT PRIMARY KEY, page INTEGER NOT NULL, ts REAL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS names (id TEXT PRIMARY KEY, grc TEXT NOT NULL)")
        # your own categories for texts (one each), which can hold categories of their own,
        # and which are folded shut; names are unique among a category's neighbours
        self.db.execute("CREATE TABLE IF NOT EXISTS categories (id INTEGER PRIMARY KEY, "
                        "name TEXT NOT NULL COLLATE NOCASE, parent INTEGER NOT NULL DEFAULT 0, "
                        "collapsed INTEGER NOT NULL DEFAULT 0, UNIQUE (parent, name))")
        if "parent" not in {r[1] for r in self.db.execute("PRAGMA table_info(categories)")}:
            # categories from before they could nest: all at the top level
            self.db.executescript(
                "CREATE TABLE categories_new (id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE, "
                "parent INTEGER NOT NULL DEFAULT 0, collapsed INTEGER NOT NULL DEFAULT 0, "
                "UNIQUE (parent, name));"
                "INSERT INTO categories_new (id, name, collapsed) SELECT id, name, collapsed FROM categories;"
                "DROP TABLE categories;"
                "ALTER TABLE categories_new RENAME TO categories;")
        self.db.execute("CREATE TABLE IF NOT EXISTS category_works (urn TEXT PRIMARY KEY, "
                        "category INTEGER NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
        # your order of the Library page: texts (urn), categories ("cat:<id>") and Not in a
        # category ("cat:0"), each placed among what's with it (see layout)
        self.db.execute("CREATE TABLE IF NOT EXISTS arrangement (item TEXT PRIMARY KEY, pos INTEGER NOT NULL)")
        # where a section starts inside a paragraph (Plato's 173b–d in a speech from 173a)
        self.db.execute("CREATE TABLE IF NOT EXISTS sections (urn TEXT NOT NULL, seq INTEGER NOT NULL, "
                        "at INTEGER NOT NULL, n TEXT NOT NULL)")
        self.db.execute("CREATE INDEX IF NOT EXISTS sections_urn ON sections(urn, seq)")
        # your own marks in a text's manuscripts: the page (its canvas id in the manifest)
        # where a section of the text starts. Kept apart from the shipped list
        # (manuscripts.py), so a new list never overwrites them; they stay when the text is
        # removed from the library, ready for when it comes back.
        self.db.execute("CREATE TABLE IF NOT EXISTS manuscript_marks (urn TEXT NOT NULL, "
                        "manifest TEXT NOT NULL, page TEXT NOT NULL, section TEXT NOT NULL, ts REAL, "
                        "PRIMARY KEY (urn, manifest, page))")
        if self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='work_forms'").fetchone():
            try:                    # which texts have a word in them (concordance.py), made once
                self.db.execute("CREATE INDEX IF NOT EXISTS work_forms_lemma ON work_forms(lemma_id)")
            except sqlite3.OperationalError:        # busy just now: made next time (searches work without)
                pass
        for table in ("works", "catalog"):        # Greek names and grades, added later
            have = {r[1] for r in self.db.execute(f"PRAGMA table_info({table})")}
            for col in ("author_grc", "title_grc", "grade_info"):
                if have and col not in have:
                    self.db.execute(f"ALTER TABLE {table} ADD COLUMN {col} TEXT")
            if table == "works" and have and "parser" not in have:      # what read it (see sections)
                self.db.execute("ALTER TABLE works ADD COLUMN parser INTEGER")

    @property
    def available(self) -> bool:
        return self.db is not None and bool(self.q("SELECT 1 FROM works LIMIT 1").fetchone())

    def q(self, sql, args=()):
        return self.db.execute(sql, args)

    # works ----------------------------------------------------------------
    def works(self) -> list[dict]:
        """Every imported work, with Greek names where they're known (from the
        catalog and the author list for works imported before they were)."""
        if self.db is None:
            return []
        cols = ["urn", "author", "title", "edition", "source", "n_tokens", "engine", "imported",
                "author_grc", "title_grc", "grade_info", "parser"]
        out = [dict(zip(cols, r)) for r in self.q(
            f"SELECT {', '.join(cols)} FROM works ORDER BY author COLLATE NOCASE, title COLLATE NOCASE")]
        if any(not w["author_grc"] or not w["title_grc"] for w in out):
            names = dict(self.q("SELECT id, grc FROM names"))
            try:
                cat = {u: t for u, t in self.q("SELECT urn, title_grc FROM catalog WHERE title_grc != ''")}
            except sqlite3.OperationalError:        # no catalog downloaded yet
                cat = {}
            for w in out:
                w["author_grc"] = w["author_grc"] or names.get(group_of(w["urn"]), "")
                w["title_grc"] = w["title_grc"] or cat.get(w["urn"], "")
        return out

    def work(self, urn: str) -> dict | None:
        return next((w for w in self.works() if w["urn"] == urn), None)

    def delete_work(self, urn: str):
        with self.db:
            for t in ("works", "passages", "work_forms", "positions", "category_works", "sections"):
                self.q(f"DELETE FROM {t} WHERE urn=?", (urn,))
            self.q("DELETE FROM arrangement WHERE item=?", (urn,))
        self._forms.pop(urn, None)
        self._unsectioned = None
        self.stamp += 1

    # categories -----------------------------------------------------------
    # A category groups texts on the Library page, and can hold categories of its own
    # (Greek > Poetry > Homer). A text is in one category or none. NONE (id 0) stands
    # for "not in a category", which can be folded shut too, and as a parent for the top level.
    NONE = 0

    def categories(self) -> list[dict]:
        """[{id, name, parent, collapsed}], in name order (numbers in names count as
        numbers); parent is NONE for a category at the top level."""
        if self.db is None:
            return []
        rows = [{"id": i, "name": n, "parent": p, "collapsed": bool(c)}
                for i, n, p, c in self.q("SELECT id, name, parent, collapsed FROM categories")]
        ids = {r["id"] for r in rows}
        for r in rows:
            if r["parent"] not in ids:          # its parent went missing: top level
                r["parent"] = self.NONE
        return sorted(rows, key=lambda r: natural_key(r["name"]))

    def category_of(self) -> dict[str, int]:
        """urn -> category id, for texts that are in one."""
        return dict(self.q("SELECT urn, category FROM category_works")) if self.db is not None else {}

    def add_category(self, name: str, parent: int = NONE) -> int:
        """A new category goes after the other categories where it's made (first, if there
        are none): above the texts there, and categories made one after another in that order."""
        with self.db:
            cur = self.q("INSERT INTO categories (name, parent) VALUES (?, ?)", (name.strip(), parent))
        new = f"cat:{cur.lastrowid}"
        items = [i for i in self.layout().get(self.container(parent), []) if i != new]
        last = max((k for k, i in enumerate(items) if i.startswith("cat:") and i != "cat:0"), default=-1)
        self.arrange(items[:last + 1] + [new] + items[last + 1:])
        return cur.lastrowid

    def find_category(self, name: str, parent: int = NONE) -> int | None:
        """The category of that name directly in `parent` (NONE: at the top level)."""
        row = self.q("SELECT id FROM categories WHERE name=? AND parent=?", (name.strip(), parent)).fetchone()
        return row[0] if row else None

    def rename_category(self, cid: int, name: str):
        with self.db:
            self.q("UPDATE categories SET name=? WHERE id=?", (name.strip(), cid))

    def category_parent(self, cid: int) -> int:
        row = self.q("SELECT parent FROM categories WHERE id=?", (cid,)).fetchone()
        return row[0] if row else self.NONE

    def inside(self, cid: int) -> set[int]:
        """The categories inside a category, all the way down."""
        kids: dict[int, list[int]] = {}
        for i, p in self.q("SELECT id, parent FROM categories"):
            kids.setdefault(p, []).append(i)
        out, todo = set(), list(kids.get(cid, []))
        while todo:
            i = todo.pop()
            if i not in out:
                out.add(i)
                todo.extend(kids.get(i, []))
        return out

    def can_move_category(self, cid: int, parent: int) -> bool:
        """Can a category go inside `parent`? Not inside itself, or inside a category it holds."""
        return parent != cid and parent not in self.inside(cid)

    def move_category(self, cid: int, parent: int):
        """Put a category inside another (NONE: at the top level). Check can_move_category
        and that `parent` has no category of the same name first."""
        with self.db:
            self.q("UPDATE categories SET parent=? WHERE id=?", (parent, cid))

    def delete_category(self, cid: int):
        """The category goes; what was in it (texts and categories) moves up into its
        parent, where it was. At the top level its texts end up in no category (last there),
        and its categories at the top level. A category that meets one of the same name
        there is merged into it."""
        parent = self.category_parent(cid)
        before = self.layout()
        with self.db:
            self._empty_into(cid, parent)
            self.q("DELETE FROM categories WHERE id=?", (cid,))
            self.q("DELETE FROM arrangement WHERE item=?", (f"cat:{cid}",))
        after = self.layout()
        where = self.container(parent)
        spliced = []
        for i in before.get(where, []):
            spliced += before.get(f"cat:{cid}", []) if i == f"cat:{cid}" else [i]
        order = []
        for key, start in ((where, spliced), ("cat:0", before.get("cat:0", []) + spliced)):
            now = after.get(key, [])
            order += [i for i in dict.fromkeys(start) if i in now] + [i for i in now if i not in start]
        self.arrange(order)

    def _empty_into(self, cid: int, dest: int):
        """Move what's in category `cid` into category `dest` (NONE: out of categories)."""
        if dest == self.NONE:
            self.q("DELETE FROM category_works WHERE category=?", (cid,))
        else:
            self.q("UPDATE category_works SET category=? WHERE category=?", (dest, cid))
        for (child, name) in self.q("SELECT id, name FROM categories WHERE parent=?", (cid,)).fetchall():
            same = self.find_category(name, dest)
            if same is None:
                self.q("UPDATE categories SET parent=? WHERE id=?", (dest, child))
            else:                                   # Poetry meets Poetry: one category
                self._empty_into(child, same)
                self.q("DELETE FROM categories WHERE id=?", (child,))

    # your order -----------------------------------------------------------
    @staticmethod
    def container(cid: int) -> str:
        """Where a category's contents are listed in layout(): "" for the top level (NONE)."""
        return f"cat:{cid}" if cid else ""

    def arrangement(self) -> dict[str, int]:
        return dict(self.q("SELECT item, pos FROM arrangement")) if self.db is not None else {}

    def arrange(self, items: list[str]):
        """Put these in this order, first to last, among what's with each of them: texts
        (urns), categories ("cat:<id>") and Not in a category ("cat:0")."""
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO arrangement VALUES (?, ?)",
                                [(it, i) for i, it in enumerate(items)])

    def layout(self, text_key=None) -> dict[str, list[str]]:
        """What the Library page lists, and where, in your order: "" (the top level) ->
        its categories ("cat:<id>") and "cat:0" (Not in a category); "cat:<id>" -> the
        categories and texts in it; "cat:0" -> the texts in no category. Every text, of
        every language. What you haven't placed comes after what you have: categories by
        name, then texts by text_key(work) (else by author and title)."""
        if self.db is None:
            return {}
        cats = self.categories()
        kids: dict[int, list[int]] = {}
        for c in cats:
            kids.setdefault(c["parent"], []).append(c["id"])
        reach, todo = set(), list(kids.get(self.NONE, []))
        while todo:                                     # categories in a loop are left out
            i = todo.pop()
            if i not in reach:
                reach.add(i)
                todo += kids.get(i, [])
        out: dict[str, list[str]] = {"": [], "cat:0": []}
        for c in cats:
            if c["id"] in reach:
                out.setdefault(self.container(c["parent"]), []).append(f"cat:{c['id']}")
        out[""].append("cat:0")
        of = self.category_of()
        works = self.works()
        if text_key:
            works.sort(key=text_key)
        for w in works:
            cid = of.get(w["urn"])
            out.setdefault(f"cat:{cid}" if cid in reach else "cat:0", []).append(w["urn"])
        pos = self.arrangement()
        last = float("inf")
        for items in out.values():
            items.sort(key=lambda i: pos.get(i, last))   # stable: the rest keep their order
        return out

    def set_category(self, urns, cid: int):
        """Put texts in a category (NONE: take them out of theirs)."""
        urns = list(urns)
        with self.db:
            self.db.executemany("DELETE FROM category_works WHERE urn=?", [(u,) for u in urns])
            if cid != self.NONE:
                self.db.executemany("INSERT INTO category_works VALUES (?, ?)", [(u, cid) for u in urns])

    def collapsed_none(self) -> bool:
        row = self.q("SELECT value FROM meta WHERE key='uncategorized_collapsed'").fetchone()
        return bool(row and row[0] == "1")

    def set_collapsed(self, cid: int, collapsed: bool):
        with self.db:
            if cid == self.NONE:
                self.q("INSERT OR REPLACE INTO meta VALUES ('uncategorized_collapsed', ?)",
                       ("1" if collapsed else "0",))
            else:
                self.q("UPDATE categories SET collapsed=? WHERE id=?", (int(collapsed), cid))

    # grades ---------------------------------------------------------------
    def grade(self, urn: str) -> dict | None:
        """The numbers a work's level comes from (see grade.py); {} for a text too
        short to grade, None when it hasn't been graded yet."""
        row = self.q("SELECT grade_info FROM works WHERE urn=?", (urn,)).fetchone() if self.db else None
        return grade.load(row[0]) if row and row[0] else None

    def compute_grade(self, urn: str, core: set[str], lang: str | None = None) -> dict:
        """Grade a work from its own lemmatized words (against the core vocabulary
        of its language) and keep the result."""
        lem, mor = self.lemmas(), self.morphs()

        def items():
            for _, _, kind, text, toks in self.passages(urn):
                keys = []
                for _, _, lid, mid in toks:
                    lemma, key, lpos = lem.get(lid, ("", "", ""))
                    pos = (mor.get(mid) or ("", ""))[0] or lpos
                    if pos in NOT_WORDS or pos == "PROPN" or not lemma or lemma[:1].isupper():
                        continue
                    keys.append(key)
                yield kind, text, keys

        m = grade.measure(items(), core, lang or lang_of_urn(urn)) or {}
        if core:                            # without the dictionaries there's nothing to keep
            with self.db:
                self.q("UPDATE works SET grade_info=? WHERE urn=?", (json.dumps(m, separators=(",", ":")), urn))
        return m

    def engine(self) -> str:
        if self.db is None:
            return ""
        row = self.q("SELECT value FROM meta WHERE key='engine'").fetchone()
        return row[0] if row else ""

    # words ----------------------------------------------------------------
    def lemmas(self) -> dict[int, tuple[str, str, str]]:
        """lemma id -> (lemma, key, part of speech)"""
        if self._lemmas is None:
            self._lemmas = {} if self.db is None else {
                i: (l, k, p or "") for i, l, k, p in self.q("SELECT id, lemma, key, pos FROM lemmas")}
        return self._lemmas

    def lemma_keys(self) -> dict[str, int]:
        """Keys of real headwords (not unrecognised words) -> lemma id."""
        if self._keys is None:
            self._keys = {k: i for i, (_, k, p) in self.lemmas().items() if p not in ("X", "")}
        return self._keys

    def morphs(self) -> dict[int, tuple[str, str]]:
        if self._morphs is None:
            self._morphs = {} if self.db is None else {
                i: (p, f) for i, p, f in self.q("SELECT id, pos, feats FROM morphs")}
        return self._morphs

    def work_forms(self, urn: str) -> list[tuple[int, str, str, int]]:
        """[(lemma id, form key, part of speech, count)] for every spelling in a work."""
        if urn not in self._forms:
            self._forms[urn] = self.q("SELECT lemma_id, form_key, pos, count FROM work_forms "
                                      "WHERE urn=?", (urn,)).fetchall()
        return self._forms[urn]

    def lookup(self, form: str) -> tuple[str, str] | None:
        """Most frequent headword for a spelling, from the frequency table."""
        if self.db is None:
            return None
        row = self.q("SELECT lemma, pos FROM lookup WHERE form_key=?", (match_key(form),)).fetchone()
        return (row[0], row[1] or "") if row else None

    # text -----------------------------------------------------------------
    def passages(self, urn: str) -> list[tuple[int, str, str, str, list]]:
        """[(seq, cite, kind, text, tokens)]; tokens are [start, end, lemma id, morph id]."""
        return [(seq, cite or "", kind, text, json.loads(toks)) for seq, cite, kind, text, toks in self.q(
            "SELECT seq, cite, kind, text, toks FROM passages WHERE urn=? ORDER BY seq", (urn,))]

    def sections(self, urn: str) -> dict[int, list[tuple[int, str]]]:
        """{passage seq: [(offset, section)]}: the sections that start inside a paragraph
        (its cite is the one it starts in), in order."""
        out: dict[int, list[tuple[int, str]]] = {}
        if self.db is not None:
            for seq, at, n in self.q("SELECT seq, at, n FROM sections WHERE urn=? ORDER BY seq, at", (urn,)):
                out.setdefault(seq, []).append((at, n))
        return out

    # works read before sections inside paragraphs were kept, that have them (Stephanus-
    # style cites: 173a). Plain sections (Xenophon's 1.1.1) were always paragraphs of their own.
    PARSER = 2

    def unsectioned(self) -> list[str]:
        """Works to read again to see every section number (see sections)."""
        if self._unsectioned is None:
            self._unsectioned = [u for (u,) in self.q(
                "SELECT urn FROM works w WHERE COALESCE(parser, 0) < ? AND EXISTS (SELECT 1 FROM passages p "
                "WHERE p.urn = w.urn AND p.kind = 'p' AND p.cite GLOB '*[0-9][a-z]')", (self.PARSER,))] \
                if self.db is not None else []
        return self._unsectioned

    def lines(self, urn: str) -> list[tuple[int, str, str]]:
        """[(seq, cite, text)] of a work's verse lines and paragraphs (no headings or speakers)."""
        if self.db is None:
            return []
        return [(seq, cite or "", text) for seq, cite, text in self.q(
            "SELECT seq, cite, text FROM passages WHERE urn=? AND kind IN ('l', 'p') ORDER BY seq", (urn,))]

    def position(self, urn: str) -> int:
        row = self.q("SELECT page FROM positions WHERE urn=?", (urn,)).fetchone() if self.db else None
        return row[0] if row else 0

    def manuscript_marks(self, urn: str, manifest: str) -> list[tuple[str, str]]:
        """[(page, section)]: your marks in one manuscript of a text, oldest first."""
        if self.db is None:
            return []
        return [tuple(r) for r in self.q("SELECT page, section FROM manuscript_marks "
                                         "WHERE urn=? AND manifest=? ORDER BY ts, rowid", (urn, manifest))]

    def set_manuscript_mark(self, urn: str, manifest: str, page: str, section: str):
        """This page starts at this section (one mark per page: a new one replaces it)."""
        if self.db is not None:
            with self.db:
                self.q("INSERT OR REPLACE INTO manuscript_marks VALUES (?, ?, ?, ?, ?)",
                       (urn, manifest, page, section, time.time()))

    def delete_manuscript_mark(self, urn: str, manifest: str, page: str):
        if self.db is not None:
            with self.db:
                self.q("DELETE FROM manuscript_marks WHERE urn=? AND manifest=? AND page=?",
                       (urn, manifest, page))

    def set_position(self, urn: str, page: int):
        if self.db is not None:
            try:
                with self.db:
                    self.q("INSERT OR REPLACE INTO positions VALUES (?, ?, ?)", (urn, page, time.time()))
            except sqlite3.OperationalError:    # busy just now (an import saving): kept at the next page
                pass


class Dictionaries:
    """One language's dictionaries: for Greek Middle Liddell, LSJ and short definitions."""
    LANG = "grc"
    DICTS = {"ml": "Middle Liddell", "lsj": "LSJ"}
    SMALL, BIG = "ml", "lsj"            # the one opened first, and the full one

    def __init__(self, path: str, morph_path: str | None = None):
        self.path = path
        self.db = sqlite3.connect(path, timeout=15) if os.path.exists(path) else None
        self._short: dict[str, str | None] = {}
        self._known: dict[str, bool] = {}          # headword as written -> in a dictionary?
        self._keys: set[str] | None = None         # every dictionary key, loaded once
        self.morph_path = morph_path or os.path.join(os.path.dirname(path), "morph.db")
        self._morph: Morph | None = None
        self._core: set[str] | None = None

    @property
    def available(self) -> bool:
        return self.db is not None

    def core(self) -> set[str]:
        """Keys of the core vocabulary (Wilfred Major's list), which grades are measured against."""
        if self._core is None:
            self._core = grade.core_keys(self.db)
        return self._core

    def _rows(self, sql_where: str, word: str, extra: str = "", args=()):
        k = match_key(word)
        rows = self.db.execute(f"SELECT {sql_where} WHERE key=? {extra}", (k, *args)).fetchall()
        if not rows:
            rows = self.db.execute(f"SELECT {sql_where} WHERE bare=? {extra}", (bare(word), *args)).fetchall()
        return rows

    def short(self, lemma: str) -> str | None:
        """A short gloss ('say, speak') for flashcards and hover text."""
        if self.db is None:
            return None
        if lemma not in self._short:
            rows = self._rows("gloss FROM shortdefs", lemma, "ORDER BY rank LIMIT 1")
            self._short[lemma] = rows[0][0] if rows else None
        return self._short[lemma]

    def is_headword(self, word: str) -> bool:
        """A main headword with a short definition of its own (exact spelling)."""
        return self.db is not None and self.db.execute(
            "SELECT 1 FROM shortdefs WHERE key=? LIMIT 1", (match_key(word),)).fetchone() is not None

    def known(self, lemma: str) -> bool:
        """Is this headword in Middle Liddell, LSJ or the short definitions?
        (True when there are no dictionaries to check against.)"""
        if self.db is None:
            return True
        hit = self._known.get(lemma)
        if hit is None:
            if self._keys is None:      # one pass over the key indexes beats a query per word
                keys = {r[0] for r in self.db.execute("SELECT key FROM shortdefs")}
                keys.update(r[0] for r in self.db.execute("SELECT key FROM entries"))
                self._keys = keys
            hit = self._known[lemma] = match_key(lemma) in self._keys
        return hit

    def _new_morph(self):
        return Morph(self.morph_path)

    @property
    def morph(self) -> Morph:
        if self._morph is None or (not self._morph.available and os.path.exists(self.morph_path)):
            self._morph = self._new_morph()
        return self._morph

    def candidates(self, form: str) -> list[tuple[str, str, str]]:
        """[(headword, part of speech, gloss)] that Morpheus says a form can come from."""
        out = []
        for lemma, pos in self.morph.headwords(form):
            out.append((lemma, pos, self.gloss(lemma) if self.db is not None else ""))
        out.sort(key=lambda c: (not self.known(c[0]), c[0][:1].isupper()))
        return out

    def entries(self, word: str, dict_name: str | None = None) -> list[dict]:
        if self.db is None:
            return []
        extra, args = ("AND dict=? ORDER BY hom, id", (dict_name,)) if dict_name else ("ORDER BY hom, id", ())
        cols = ["id", "dict", "head", "hom", "forms", "gloss"]
        return [dict(zip(cols, r)) for r in self._rows(f"{', '.join(cols)} FROM entries", word, extra, args)]

    def runs(self, entry_id: int) -> list[list[str]]:
        row = self.db.execute("SELECT runs FROM entries WHERE id=?", (entry_id,)).fetchone()
        return json.loads(zlib.decompress(row[0])) if row else []

    def gloss(self, lemma: str) -> str:
        """Best one-line gloss: short definition, else Middle Liddell, else LSJ."""
        g = self.short(lemma)
        if g:
            return g
        for d in self.DICTS:
            for e in self.entries(lemma, d):
                if e["gloss"] and not e["gloss"].startswith("see "):
                    return e["gloss"]
        for e in self.entries(lemma):
            if e["gloss"]:
                return e["gloss"]
        return ""

    def lsj_forms(self, lemma: str) -> tuple[list[str], str]:
        """(endings, article) from LSJ: (['οῦ'], 'ὁ') for ἀγρός, (['ή', 'όν'], '') for ἀγαθός.
        For Latin, from Lewis: (['rēgis'], 'm') for rēx."""
        for e in self.entries(lemma, self.BIG if self.LANG == "grc" else self.SMALL):
            if e["forms"]:
                ends, _, art = e["forms"].partition("|")
                return [x.strip() for x in ends.split(",") if x.strip()], art.strip()
        return [], ""

    def search(self, text: str, limit: int = 30) -> list[str]:
        """Headwords starting with text (accents ignored)."""
        if self.db is None or not text.strip():
            return []
        b = bare(nfc(text.strip()))
        rows = self.db.execute("SELECT DISTINCT head FROM entries WHERE bare >= ? AND bare < ? "
                               "ORDER BY bare, head LIMIT ?", (b, b + "￿", limit)).fetchall()
        return [r[0] for r in rows]


class LatinDictionaries(Dictionaries):
    """Lewis, Lewis & Short, short definitions and Whitaker's word forms (latin.db)."""
    LANG = "la"
    DICTS = {"lewis": "Lewis", "ls": "Lewis & Short"}
    SMALL, BIG = "lewis", "ls"

    def __init__(self, path: str):
        super().__init__(path, morph_path=path)

    def _new_morph(self):
        from latin_morph import LatinMorph
        return LatinMorph(self.path)

    def card_front(self, lemma: str) -> str:
        """A Latin card's front: the dictionary form ('rēx, rēgis, m.', 'amō, -āre',
        'bonus, -a, -um'), from the core list, else from Lewis."""
        k = match_key(lemma)
        row = self.db.execute("SELECT card FROM core WHERE key=?", (k,)).fetchone() if self.db else None
        if row and row[0]:
            return tidy_card(row[0])
        ends, gen = self.lsj_forms(lemma)
        head = next((e["head"] for e in self.entries(lemma, self.SMALL) if match_key(e["head"]) == k), lemma)
        if not ends:
            return head
        out = f"{head}, {', '.join(ends)}"
        return f"{out}, {gen}." if gen in ("m", "f", "n") else out

    @property
    def morph(self):
        if self._morph is None or (not self._morph.available and os.path.exists(self.path)):
            self._morph = self._new_morph()
        return self._morph


class _Morphs:
    """Greek words to Morpheus, Latin words to Whitaker's Words."""

    def __init__(self, lex: "Lexicon"):
        self.lex = lex

    @property
    def available(self) -> bool:
        return self.lex.grc.morph.available

    def analyses(self, form: str, loose: bool = False):
        return self.lex.of(form).morph.analyses(form, loose)

    def headwords(self, form: str, loose: bool = True):
        return self.lex.of(form).morph.headwords(form, loose)


class Lexicon:
    """The dictionaries of both languages. Each call goes to the language of the
    word it's given (Greek letters: Middle Liddell and LSJ; Latin letters: Lewis
    and Lewis & Short); calls that name a dictionary go to that one's language."""

    def __init__(self, path: str, latin_path: str | None = None, morph_path: str | None = None):
        self.path = path
        self.grc = Dictionaries(path, morph_path)
        self.la = LatinDictionaries(latin_path or os.path.join(os.path.dirname(path), "latin.db"))
        self.parts = {"grc": self.grc, "la": self.la}
        self._morphs = _Morphs(self)

    # which dictionaries -------------------------------------------------
    def part(self, lang: str) -> Dictionaries:
        return self.parts.get(lang, self.grc)

    def of(self, word: str) -> Dictionaries:
        return self.la if lang_of(word or "") == "la" else self.grc

    def for_dict(self, dict_name: str) -> Dictionaries:
        return self.la if dict_name in self.la.DICTS else self.grc

    @property
    def DICTS(self) -> dict[str, str]:
        return {**self.grc.DICTS, **self.la.DICTS}

    def dicts(self, lang: str) -> dict[str, str]:
        return self.part(lang).DICTS

    @property
    def available(self) -> bool:
        return self.grc.available

    def available_for(self, lang: str) -> bool:
        return self.part(lang).available

    @property
    def db(self):
        return self.grc.db

    def reload_latin(self):
        """latin.db was just built: open it."""
        self.la = LatinDictionaries(self.la.path)
        self.parts["la"] = self.la

    def reload(self, lang: str):
        """A language's dictionaries were just built: open them."""
        if lang == "la":
            self.reload_latin()
        else:
            self.grc = Dictionaries(self.path, self.grc.morph_path)
            self.parts["grc"] = self.grc

    # words ------------------------------------------------------------------
    def core(self, lang: str = "grc") -> set[str]:
        return self.part(lang).core()

    def short(self, lemma: str) -> str | None:
        return self.of(lemma).short(lemma)

    def is_headword(self, word: str) -> bool:
        return self.of(word).is_headword(word)

    def known(self, lemma: str) -> bool:
        return self.of(lemma).known(lemma)

    @property
    def morph(self) -> _Morphs:
        return self._morphs

    def candidates(self, form: str):
        return self.of(form).candidates(form)

    def entries(self, word: str, dict_name: str | None = None) -> list[dict]:
        return (self.for_dict(dict_name) if dict_name else self.of(word)).entries(word, dict_name)

    def runs(self, entry_id: int) -> list[list[str]]:
        return (self.la if entry_id >= LATIN_ID_BASE else self.grc).runs(entry_id)

    def gloss(self, lemma: str) -> str:
        return self.of(lemma).gloss(lemma)

    def lsj_forms(self, lemma: str):
        return self.of(lemma).lsj_forms(lemma)

    def search(self, text: str, limit: int = 30, lang: str | None = None) -> list[str]:
        return (self.part(lang) if lang else self.of(text)).search(text, limit)
