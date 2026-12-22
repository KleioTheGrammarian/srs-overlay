"""library.db, as the importer writes it (texts/library.py is how the app reads it)."""
from __future__ import annotations

import json
import time
from collections import Counter

from scriptorium.importing.lemmatizers import Lookup
from scriptorium.importing.tei import PARSER
from scriptorium.lang.greek import nfc
from scriptorium.lang.languages import LANGUAGES, lang_of_urn, match_key, word_re
from scriptorium.lang.tis import SOMEONE
from scriptorium.texts import mend, schema
from scriptorium.texts.moves import moves, page_now


class LibraryWriter:
    """Writes to library.db for the import tool. Headwords and parses are kept once each in tables of their
    own, and a text's words point to them by number."""

    def __init__(self, path: str):
        self.db = schema.connect(path, wait=30)
        self.lemma_ids = {k: i for i, k in self.db.execute("SELECT id, key FROM lemmas")}
        self.morph_ids = {(p, f): i for i, p, f in self.db.execute("SELECT id, pos, feats FROM morphs")}

    def lemma_id(self, lemma: str, pos: str) -> int:
        """The number of a headword, added if it's new."""
        key = match_key(lemma)
        i = self.lemma_ids.get(key)
        if i is None:
            cur = self.db.execute("INSERT INTO lemmas (lemma, key, pos) VALUES (?, ?, ?)",
                                  (nfc(lemma), key, pos))
            i = self.lemma_ids[key] = cur.lastrowid
        return i

    def morph_id(self, pos: str, feats: str) -> int:
        """The number of a parse (a part of speech and its features), added if it's new."""
        i = self.morph_ids.get((pos, feats))
        if i is None:
            cur = self.db.execute("INSERT INTO morphs (pos, feats) VALUES (?, ?)", (pos, feats))
            i = self.morph_ids[(pos, feats)] = cur.lastrowid
        return i

    def lookup_table(self) -> dict:
        """form key -> (lemma, pos, frequency), from the treebank frequency table"""
        return {k: (l, p, f) for k, l, p, f in self.db.execute("SELECT form_key, lemma, pos, freq FROM lookup")}

    def names(self) -> dict[str, str]:
        """{author's id: Greek name} for the authors whose Greek names are known."""
        return dict(self.db.execute("SELECT id, grc FROM names"))

    def store_lookup(self, table_path: str):
        """Copy the frequency table into library.db, where the app uses it, unless it's there already."""
        if self.db.execute("SELECT COUNT(*) FROM lookup").fetchone()[0]:
            return
        lk = Lookup(table_path)
        self.db.executemany("INSERT OR REPLACE INTO lookup VALUES (?, ?, ?, ?)",
                            [(k, SOMEONE if r[0] == nfc("τὶς") else r[0], r[1], r[3]) for k, r in lk.keyed.items()])
        self.db.commit()

    def _follow(self, urn: str, after: list):
        """Before a text's passages are replaced by these: keep your place in it, and note where they went, for what
        the app keeps about them (core/carry.py)."""
        db = self.db
        before = [(*row, []) for row in db.execute(
            "SELECT seq, COALESCE(cite, ''), kind, text FROM passages WHERE urn=? ORDER BY seq", (urn,))]
        if not before:
            return
        runs = moves(before, after)
        place = db.execute("SELECT page FROM positions WHERE urn=?", (urn,)).fetchone()
        if place:
            db.execute("UPDATE positions SET page=? WHERE urn=?", (page_now(before, after, runs, place[0]), urn))
        if runs == [(0, len(before), 0, 0)]:                # nothing moved, whatever came after it
            return
        key = f"moved:{urn}"
        noted = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()     # the app hasn't seen it yet
        steps = [*(json.loads(noted[0]) if noted else []), runs]
        db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, json.dumps(steps)))

    def save_work(self, urn, meta, edition, source, passages, tokens, engine, sections=None):
        """Save a text with its words, in place of an earlier copy, and return how many words it has. Your
        place in it and your categories stay. Speaker names and headings are kept, but their words aren't
        counted."""
        db = self.db
        self._follow(urn, [(seq, *p, []) for seq, p in enumerate(passages)])
        db.execute("DELETE FROM passages WHERE urn=?", (urn,))
        db.execute("DELETE FROM sections WHERE urn=?", (urn,))
        db.executemany("INSERT INTO sections VALUES (?, ?, ?, ?)",
                       [(urn, seq, at, n) for seq, marks in (sections or {}).items() for at, n in marks])
        db.execute("DELETE FROM work_forms WHERE urn=?", (urn,))
        forms: Counter = Counter()
        n_tokens = 0
        rows = []
        words = word_re(lang_of_urn(urn))
        for seq, ((cite, kind, text), toks) in enumerate(zip(passages, tokens)):
            packed = []
            for start, end, form, lemma, pos, feats in toks:
                if kind in ("sp", "h") or not words.fullmatch(form):
                    continue
                lid = self.lemma_id(lemma, pos)
                packed.append([start, end, lid, self.morph_id(pos, feats)])
                forms[(lid, match_key(form), pos)] += 1
                n_tokens += 1
            rows.append((urn, seq, cite, kind, text, json.dumps(packed, separators=(",", ":"))))
        db.executemany("INSERT INTO passages (urn, seq, cite, kind, text, toks) "
                       "VALUES (?, ?, ?, ?, ?, ?)", rows)
        db.executemany("INSERT INTO work_forms VALUES (?, ?, ?, ?, ?)",
                       [(urn, lid, fk, pos, n) for (lid, fk, pos), n in forms.items()])
        db.execute("INSERT OR REPLACE INTO works (urn, author, title, edition, source, n_tokens, engine, "
                   "imported, author_grc, title_grc, grade_info, parser) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (urn, meta["author"], meta["title"], edition, source, n_tokens, engine,
                    time.time(), meta.get("author_grc", ""), meta.get("title_grc", ""),
                    meta.get("grade_info"), PARSER))
        if LANGUAGES[lang_of_urn(urn)].capital_is_name:
            mend.capitals(db, urn)
        db.commit()
        return n_tokens
