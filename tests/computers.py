"""Made-up computers for the tests of two in step (core/sync.py): each has files of its own, and they share a folder and
a clock. contents() says what's in one's files by plain SQL, so that it doesn't rest on the code it's there to test."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
from types import SimpleNamespace
from unittest import mock

from scriptorium.core.carry import carry_over
from scriptorium.core.form_drill import Misses
from scriptorium.core.reading import ReadingLog
from scriptorium.core.store import STATE_FIELDS, Store
from scriptorium.core.sync import InStep
from scriptorium.importing.writer import LibraryWriter
from scriptorium.texts.cutouts import Cutouts
from scriptorium.texts.finished import Finished
from scriptorium.texts.library import Library
from scriptorium.texts.my_translations import MyTranslations
from scriptorium.texts.notes import Notes
from scriptorium.texts.other_editions import PastedEditions
from scriptorium.texts.own import OwnTexts
from scriptorium.texts.page_readings import PageReadings
from scriptorium.texts.quotes import Excerpt, Quotes, excerpt

START = 1_790_000_000.0                 # (a time after the app was made)
TEXTS = {"urn:cts:greekLit:tlg0012.tlg001": "Iliad", "urn:cts:greekLit:tlg0006.tlg003": "Medea",
         "urn:cts:latinLit:phi0448.phi001": "Gallic War"}
ILIAD, MEDEA, WAR = TEXTS
MANUSCRIPT = {"name": "Venetus A", "siglum": "A", "shelfmark": "gr. Z. 454", "manifest": "https://library.example/a"}


def alone() -> SimpleNamespace:
    """The app's keeper (ui/in_step.py) on a computer that isn't kept in step with another, for tests of other things."""
    return SimpleNamespace(step=SimpleNamespace(on=False, moved=False), shows=None)


def png(n: int) -> bytes:
    """A picture (its first bytes, which are all anything looks at here), another for each number."""
    return (b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + (40).to_bytes(4, "big") + (20).to_bytes(4, "big") + b"\x08\x02\0\0\0"
            + str(n).encode())


def passages(name: str, extra: int = 0) -> list:
    """A text's lines, as the importer has them. extra: so many more at the start, as another version read it."""
    def own(n: int) -> str:                 # (a word no other line has: notes find their lines by the letters)
        return "αβγδεζηθικλμνξοπρστυφ"[n] * 3 + "ος"
    return ([(f"0.{n}", "l", f"πρόλογος {own(n)}") for n in range(extra)]
            + [(f"1.{n}", "l", f"{name} στίχος {own(n)} καὶ λόγος") for n in range(1, 21)])


class Clock:
    """The time, for every module, while it's in use. It goes on by itself, a little each time it's asked."""

    def __init__(self, now: float = START):
        self.now = now

    def __call__(self) -> float:
        self.now += 0.013
        return self.now

    def go_on(self, seconds: float):
        """Later."""
        self.now += seconds

    @contextlib.contextmanager
    def running(self):
        """What the time is, for everybody."""
        with mock.patch("time.time", self):
            yield self


class Desk:
    """A computer with Scriptorium on it."""
    made: dict[tuple, bytes] = {}           # libraries with some texts, made once: {the texts: the file}
    empty: list[bytes] = []                 # and a card file with nothing in it

    def __init__(self, folder: str, name: str, texts=TEXTS):
        self.name, self.dir = name, os.path.join(folder, name)
        os.makedirs(self.dir, exist_ok=True)
        self.library_path = os.path.join(self.dir, "library.db")
        if texts and tuple(texts) not in self.made:
            with Clock(START - 3600).running():             # (whichever test is the first to need it)
                for urn in texts:
                    self.import_text(urn)
            with open(self.library_path, "rb") as f:
                self.made[tuple(texts)] = f.read()
        elif texts:
            with open(self.library_path, "wb") as f:
                f.write(self.made[tuple(texts)])
        self.start()

    def start(self):
        """Start the app."""
        path = os.path.join(self.dir, "cards.db")
        if not os.path.exists(path) and self.empty:
            with open(path, "wb") as f:
                f.write(self.empty[0])
        elif not os.path.exists(path):
            with Clock(START - 3600).running():
                Store(path).db.close()
            with open(path, "rb") as f:
                self.empty.append(f.read())
        self.store = Store(path)
        self.library = Library(self.library_path)
        for db in (self.store.db, self.library.db):
            if db is not None:
                db.execute("PRAGMA synchronous = OFF")          # (quicker, and these files needn't outlive a power cut)
        self.quotes, self.cutouts, self.notes = Quotes(self.store), Cutouts(self.store), Notes(self.store)
        self.finished, self.reading = Finished(self.store), ReadingLog(self.store)
        self.translations, self.own, self.pages = (MyTranslations(self.store), OwnTexts(self.store),
                                                   PageReadings(self.store))
        self.editions, self.misses = PastedEditions(self.store), Misses(self.store)
        self.step = InStep(self.store, self.library, os.path.join(self.dir, "backups"), self.name)

    def stop(self):
        """And close it."""
        self.store.db.close()
        if self.library.db is not None:
            self.library.db.close()

    def import_text(self, urn: str, extra: int = 0):
        """Import a text, or read it again."""
        writer, its = LibraryWriter(self.library_path), passages(TEXTS.get(urn, "Mine"), extra)
        writer.save_work(urn, {"author": "A", "title": TEXTS.get(urn, "Mine")}, "", "test", its, [[] for _ in its], "test")
        writer.db.close()

    def read_again(self, urn: str, extra: int = 0):
        """Read a text again, while the app is running: what's kept about its places follows."""
        self.import_text(urn, extra)
        self.library.reload()
        carry_over(self.store, self.library)

    def sync(self, **how):
        """One round, and what it was."""
        done = self.step.round(**how)
        self.quotes.read_again()
        self.cutouts.read_again()
        return done

    def turn_on(self, folder: str, **how):
        """Turn it on, and the first round."""
        self.step.turn_on(folder)
        return self.sync(**how)

    # ------------------------------------------------------------ what somebody does
    def card(self, front: str, back: str = "meaning", deck: str = "Greek") -> str:
        """Add a card: its permanent id."""
        its = self.store.add(front, back, deck)
        return self.store.get(its).uid

    def id_of(self, uid: str) -> int | None:
        """The number of a card in this file."""
        row = self.store.q("SELECT id FROM cards WHERE uid = ?", (uid,)).fetchone()
        return row[0] if row else None

    def get(self, uid: str):
        """A card, or None."""
        its = self.id_of(uid)
        return self.store.get(its) if its else None

    def answer(self, uid: str, rating: int, now: float):
        """Answer a card."""
        card = self.get(uid)
        return self.store.save_review(card, self.store.after_answer(card, rating, now), rating)

    def quote(self, urn: str, line: int, cid: int = 0):
        """Save a line as a quote."""
        return self.quotes.add(self.library.work(urn), self.line(urn, line), cid)

    def line(self, urn: str, line: int) -> Excerpt:
        """A line, as part of its text."""
        its = self.library.passages(urn)
        return excerpt(its, {}, (line, 0), (line, len(its[line][3])))

    def note(self, urn: str, line: int, text: str = "", color: str = "yellow"):
        """Highlight a line."""
        return self.notes.add(self.library.work(urn), self.library.passages(urn), self.line(urn, line), color, text)

    def cutout(self, n: int, cid: int = 0):
        """Cut something out of a manuscript."""
        return self.cutouts.add(png(n), self.library.work(ILIAD), MANUSCRIPT, (f"page {n}", f"{n}r"), (n, n, 40, 20), cid=cid)


def _paths(db, table: str) -> dict[int, str]:
    rows = {i: (n, p) for i, n, p in db.execute(f"SELECT id, name, parent FROM {table}")}

    def path(i):
        return (path(rows[i][1]) + " > " if rows[i][1] in rows else "") + rows[i][0]
    return {i: path(i) for i in rows}


def _shelf(db, categories: str, members: str, order: str, name) -> dict:
    """The categories, what's in each, and everything in the order it has: by names, not numbers."""
    paths = _paths(db, categories)

    def item(i: str):
        if i == "cat:0":
            return "not in one"
        if i.startswith("cat:"):                # (one that was deleted may have left its place behind)
            return "cat " + paths[int(i[4:])] if int(i[4:]) in paths else None
        return name(i)
    of = {item(i): paths[c] for i, c in db.execute(f"SELECT * FROM {members}")}
    at = {item(i): pos for i, pos in db.execute(f"SELECT item, pos FROM {order}")}
    return {"categories": sorted(paths.values()), "of": of, "order": {k: v for k, v in at.items() if k is not None}}


def contents(desk: Desk, places: bool = True) -> dict:
    """Everything that should be the same on two computers in step, by names that don't depend on the file. places: also
    where notes are in their texts, which differs when the computers' copies of a text do."""
    db, lib, out = desk.store.db, desk.library.db, {}
    uid = dict(db.execute("SELECT id, uid FROM cards"))
    out["cards"] = {r["uid"]: {k: r[k] for k in ("deck", "front", "back", "created", "off", "gap", "hint", "kind", "lang",
                                                 *STATE_FIELDS) if k != "due" or r["state"] != "new"}
                    for r in db.execute("SELECT * FROM cards")}         # (nothing goes by when a new one is due)
    out["answers"] = sorted((uid.get(r[0], "?"), *r[1:]) for r in db.execute(
        "SELECT card_id, ts, rating, interval, marked, prev_state, stability, difficulty FROM reviews"))
    cut = {r[0]: hashlib.md5(r[1]).hexdigest() for r in db.execute("SELECT id, picture FROM cutouts")}
    out["cutouts on cards"] = sorted((uid[c], side, cut[x]) for c, side, x in db.execute("SELECT * FROM card_pictures"))
    out["images"] = sorted((uid[c], side, bytes(x)) for c, side, x in db.execute("SELECT * FROM card_images"))
    out["practice"] = sorted((uid[c], ts, m) for c, ts, m in db.execute("SELECT * FROM practice"))
    out["paused"] = sorted(n for n, in db.execute("SELECT name FROM paused_decks WHERE name IN (SELECT deck FROM cards)"))
    quote = {f"quote:{r['id']}": (r["urn"], r["cite"], r["text"]) for r in db.execute("SELECT * FROM quotes")}
    out["quotes"] = sorted(quote.values())
    out["quote shelf"] = _shelf(db, "quote_categories", "category_quotes", "quote_arrangement", quote.get)
    out["cutouts"] = {cut[r["id"]]: [r[k] for k in r.keys() if k not in ("id", "picture")]
                      for r in db.execute("SELECT * FROM cutouts")}
    out["cutout shelf"] = _shelf(db, "cutout_categories", "category_cutouts", "cutout_arrangement",
                                 lambda i: cut.get(int(i.split(":")[1])))
    where = {"id", "copy", "lost"} | (set() if places else {"seq", "start", "end_seq", "stop", "raw", "before", "after", "opening"})
    for table, but in (("form_rules", set()), ("lemma_fixes", set()), ("parse_fixes", set()), ("searches", {"id"}),
                       ("compositions", {"id"}), ("my_translations", {"id"}), ("notes", where), ("finished", where),
                       ("reading", {"id"}), ("form_misses", set()), ("own_texts", set()), ("pasted_editions", {"id"}),
                       ("past_days", set()),
                       ("page_readings", set()), ("sync_kept", set())):
        out[table] = [json.dumps([r[k] for k in r.keys() if k not in but], ensure_ascii=False)
                      for r in db.execute(f"SELECT * FROM {table}")]
        out[table] = sorted(set(out[table]) if table == "finished" else out[table])     # (twice is no more than once)
    if lib is not None:
        here = {u for u, in lib.execute("SELECT urn FROM works")}
        out["library"] = _shelf(lib, "categories", "category_works", "arrangement", lambda u: u if u in here else None)
        out["pages"] = sorted(r for r in lib.execute("SELECT urn, page, ts FROM positions"))
        out["marks"] = sorted(lib.execute("SELECT urn, manifest, page, section FROM manuscript_marks"))
    return out
