"""library.db as the app sees it: the texts, your categories and their order, your place in each.
(schema.py has its tables; importing/writer.py puts texts in.)"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from collections import Counter

from scriptorium.lang import grade
from scriptorium.lang.languages import lang_of_urn, match_key
from scriptorium.texts import schema
from scriptorium.texts.mend import REKEYED
from scriptorium.texts.old_copies import old_copies
from scriptorium.texts.passages import parts_of
from scriptorium.texts.shelf import Shelf

# Parts of speech that don't count as vocabulary: names, unrecognised words.
EXCLUDED_POS = {"PROPN", "X", "PUNCT", "SYM", "SPACE", ""}
NOT_WORDS = {"PUNCT", "SYM", "SPACE", ""}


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


class Library(Shelf):
    """The window's view of library.db: the texts, and as a Shelf, your categories and the
    order you've put them in. Every write is one transaction (`with self.db:`), undone if it
    fails: a write left half-done would keep the file locked, and the import tool, unable to
    save, would lose every text it imported."""
    CATEGORIES, MEMBERS, ORDER = "categories", ("category_works", "urn"), "arrangement"
    LOOSE = ("meta", "uncategorized_collapsed")

    def __init__(self, path: str):
        self.path = path
        self.db: sqlite3.Connection | None = None
        self.stamp = 0                  # bumped by reload(), so caches know to refresh
        self.reload()

    def reload(self):
        """Open library.db again and forget everything read from it, because an import has changed it. Also
        what opens it the first time, if there is one."""
        if self.db is not None:
            self.db.close()
            self.db = None
        if os.path.exists(self.path):
            self.db = schema.connect(self.path, wait=15)
        self._lemmas: dict[int, tuple[str, str, str]] | None = None
        self._morphs: dict[int, tuple[str, str]] | None = None
        self._keys: dict[str, int] | None = None
        self._forms: dict[str, list] = {}
        self._outdated: dict[str, str] | None = None
        self.stamp += 1

    @property
    def available(self) -> bool:
        """Whether there's a library with at least one text in it."""
        return self.db is not None and bool(self.q("SELECT 1 FROM works LIMIT 1").fetchone())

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
        """One work by its urn, as works() gives it, or None if it isn't here."""
        return next((w for w in self.works() if w["urn"] == urn), None)

    def delete_work(self, urn: str):
        """Take a text out of the library, with your place in it and its place in your categories. Your
        headword fixes and cards aren't here, so they stay."""
        with self.db:
            for t in ("works", "passages", "work_forms", "positions", "category_works", "sections"):
                self.q(f"DELETE FROM {t} WHERE urn=?", (urn,))
            self.q("DELETE FROM arrangement WHERE item=?", (urn,))
        self._forms.pop(urn, None)
        self._unsectioned = None
        self.stamp += 1

    def replace_work(self, urn: str, by: str):
        """Take a text out, as another is coming in its place: that one gets its category, its place in the order and the
        page you were on."""
        with self.db:
            for table, column in (("category_works", "urn"), ("arrangement", "item"), ("positions", "urn")):
                self.q(f"UPDATE OR REPLACE {table} SET {column} = ? WHERE {column} = ?", (by, urn))
        self.delete_work(urn)

    # categories and their order --------------------------------------------
    # (what's done with them is in shelf.py)
    def _listed(self, key=None) -> list[str]:
        """Every text's urn, of every language, by key(work), or else by author and title."""
        works = self.works()
        if key:
            works.sort(key=key)
        return [w["urn"] for w in works]

    # grades ---------------------------------------------------------------
    def grade(self, urn: str) -> dict | None:
        """The numbers a work's level comes from (see grade.py), only the version for a text
        too short to grade; None when it hasn't been graded yet."""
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

        m = {**(grade.measure(items(), core, lang or lang_of_urn(urn)) or {}), "v": grade.VERSION}
        if core:                            # without the dictionaries there's nothing to keep
            with self.db:
                self.q("UPDATE works SET grade_info=? WHERE urn=?", (grade.dump(m), urn))
        return m

    def engine(self) -> str:
        """What read the headwords of the texts (see Model.engine in lang/languages.py), or nothing if the
        file doesn't say."""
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
        """{id: (part of speech, features)} for the parses the texts' words point to. Read once and kept."""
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

    def _parts(self, urn: str) -> dict[str, list[int]]:
        """{part: the seqs of its passages} (see passages.parts_of)."""
        if self.db is None:
            return {}
        rows = self.q("SELECT seq, cite FROM passages WHERE urn=? ORDER BY seq", (urn,)).fetchall()
        return {part: [rows[i][0] for i in where] for part, where in parts_of([cite for _, cite in rows]).items()}

    def parts(self, urn: str) -> list[str]:
        """The names of a text's parts, its books usually: ["1", "2", …], or none if it isn't divided."""
        return list(self._parts(urn))

    def part_spans(self, urn: str) -> dict[str, tuple[int, int]]:
        """The first passage and the last of each of a text's parts: {"1": (0, 611), …}."""
        return {name: (its[0], its[-1]) for name, its in self._parts(urn).items()}

    def part_forms(self, urn: str, part: str) -> tuple[list[tuple[int, str, str, int]], set[int]]:
        """What work_forms() gives, for one part of a text, and the seqs of the passages in it."""
        seqs = set(self._parts(urn).get(part, ()))
        if not seqs:
            return [], seqs
        morphs, forms = self.morphs(), Counter()
        for seq, text, toks in self.q("SELECT seq, text, toks FROM passages WHERE urn=? AND seq BETWEEN ? AND ?",
                                      (urn, min(seqs), max(seqs))):
            if seq in seqs:
                for start, end, lid, mid in json.loads(toks):
                    forms[lid, match_key(text[start:end]), morphs.get(mid, ("", ""))[0]] += 1
        return [(*key, n) for key, n in forms.items()], seqs

    def lookup(self, form: str) -> tuple[str, str] | None:
        """Most frequent headword for a spelling, from the frequency table."""
        if self.db is None:
            return None
        row = self.q("SELECT lemma, pos FROM lookup WHERE form_key=?", (match_key(form),)).fetchone()
        return (row[0], row[1] or "") if row else None

    # text -----------------------------------------------------------------
    def passages(self, urn: str, part: tuple[int, int] | None = None) -> list[tuple[int, str, str, str, list]]:
        """[(seq, cite, kind, text, tokens)]; tokens are [start, end, lemma id, morph id]. Nothing if the text
        isn't here. part: only the passages from one seq to another, for when you're waiting."""
        if self.db is None:
            return []
        rows = self.q("SELECT seq, cite, kind, text, toks FROM passages WHERE urn=? "
                      + ("AND seq BETWEEN ? AND ? " if part else "") + "ORDER BY seq", (urn, *(part or ())))
        return [(seq, cite or "", kind, text, json.loads(toks)) for seq, cite, kind, text, toks in rows]

    def sections(self, urn: str) -> dict[int, list[tuple[int, str]]]:
        """{passage seq: [(offset, section)]}: the sections that start inside a paragraph
        (its cite is the one it starts in), in order."""
        out: dict[int, list[tuple[int, str]]] = {}
        if self.db is not None:
            for seq, at, n in self.q("SELECT seq, at, n FROM sections WHERE urn=? ORDER BY seq, at", (urn,)):
                out.setdefault(seq, []).append((at, n))
        return out

    def outdated(self) -> dict[str, str]:
        """{urn: what's wrong} for the copies of texts that should be imported again, because the version that did it
        left something out (see texts/old_copies.py)."""
        if self._outdated is None:
            self._outdated = {} if self.db is None else old_copies(self.db)
        return self._outdated

    def moved(self) -> dict[str, list]:
        """The texts whose passages moved when they were imported again, and where they went: for each time, as
        texts/moves.py has it. Until forget_moves(), which is for when what's kept about their places follows."""
        if self.db is None:
            return {}
        return {key.split(":", 1)[1]: json.loads(value)
                for key, value in self.q("SELECT key, value FROM meta WHERE key GLOB 'moved:*'")}

    def forget_moves(self, urn: str):
        """What's kept about places in this text is being moved: take it off the list."""
        with self.db:
            self.q("DELETE FROM meta WHERE key=?", (f"moved:{urn}",))

    def rekeyed(self) -> list[tuple[str, str]]:
        """Headwords that have changed places in the texts since they were imported (texts/mend.py), [(before, now)],
        for what's kept about them in cards.db to follow. Until forget_rekeyed()."""
        row = self.q("SELECT value FROM meta WHERE key = ?", (REKEYED,)).fetchone() if self.db else None
        return [tuple(pair) for pair in json.loads(row[0])] if row else []

    def forget_rekeyed(self):
        """What's kept about those headwords has followed: that's done."""
        with self.db:
            self.q("DELETE FROM meta WHERE key = ?", (REKEYED,))

    def lines(self, urn: str) -> list[tuple[int, str, str]]:
        """[(seq, cite, text)] of a work's verse lines and paragraphs (no headings or speakers)."""
        if self.db is None:
            return []
        return [(seq, cite or "", text) for seq, cite, text in self.q(
            "SELECT seq, cite, text FROM passages WHERE urn=? AND kind IN ('l', 'p') ORDER BY seq", (urn,))]

    def sizes(self, urn: str) -> list[int]:
        """How many letters each of a text's passages has: none for headings and speakers' names."""
        return [] if self.db is None else [n for n, in self.q(
            "SELECT CASE WHEN kind IN ('l', 'p') THEN LENGTH(text) ELSE 0 END FROM passages WHERE urn=? ORDER BY seq",
            (urn,))]

    def cites(self, urn: str) -> list[str]:
        """The number of each of a text's passages, or "" for one with none."""
        return [] if self.db is None else [c or "" for c, in self.q(
            "SELECT cite FROM passages WHERE urn=? ORDER BY seq", (urn,))]

    def position(self, urn: str) -> int:
        """The page you were last on in a text, counted from 0."""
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
        """Remove your mark from a page of a manuscript."""
        if self.db is not None:
            with self.db:
                self.q("DELETE FROM manuscript_marks WHERE urn=? AND manifest=? AND page=?",
                       (urn, manifest, page))

    def set_position(self, urn: str, page: int):
        """Remember which page you're on in a text. If an import has the file locked just then, it's let go:
        the next page turned saves it."""
        if self.db is not None:
            try:
                with self.db:
                    self.q("INSERT OR REPLACE INTO positions VALUES (?, ?, ?)", (urn, page, time.time()))
            except sqlite3.OperationalError:    # busy just now (an import saving): kept at the next page
                pass
