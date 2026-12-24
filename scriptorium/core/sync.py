"""Two computers in step, through a folder both can see (Settings → Two computers): one that OneDrive or Dropbox keeps the
same on both, one on the network, or a USB stick.

Each computer has a folder of its own in it and never writes in another's, so nothing can be saved over by two at once.
There it writes down what it has (sync_state.State): its pieces, each in a file named by its checksum, the pictures, and
last an index that says which pieces belong together. The others read that, join it with what they have, and change their
own files to match. A piece that isn't there yet, or not all of it, means the folder is still being brought up to date:
that computer is left for the next time, as a whole. While the folder can't be reached (the stick is out), a round still
notes what changed here and when, so that it's known later which of two changes came last.

Once round is begin(), in the app's own thread; prepare(), which only reads, on copies in memory, and can run in another;
commit(), which changes the files, in the app's own again and only if nothing in them changed meanwhile; and send(), which
writes in the folder, and can take its time in another. (ui/in_step.py does that while the app is running.)
"""
from __future__ import annotations

import json
import os
import platform
import re
import secrets
import sqlite3
import time
import zlib
from dataclasses import dataclass, field

from scriptorium.core import sync_state, sync_tables
from scriptorium.core.sync_state import FORMAT, State, Watch, alive, checksum, short, value
from scriptorium.core.sync_tables import MINE, Files, open_quietly, picture_name, pictures_in

FOLDER = "Scriptorium in step"          # made in the folder you choose
INDEX, PIECES, PICTURES = "index.json", "pieces", "pictures"
NAME = re.compile(r"[0-9a-f]{64}")
MANY = 25                               # cards deleted at once: the file is copied first
KEEP_OLD = 2 * 86400                    # how long pieces that aren't used any more stay, for computers that read slowly
ABOUT = """This folder keeps Scriptorium in step on several computers (Settings, Two computers).
Each computer has a folder of its own here. They aren't backups, and there's nothing in them to open or change.
"""


@dataclass(frozen=True)
class Computer:
    """A computer, as its index in the folder has it."""
    id: str
    name: str
    folder: str
    time: float                         # everything changed on it till then is in it
    serial: int
    seen: dict[str, float]              # till when it has what the others changed: {id: time}
    pieces: dict[str, str]              # {a piece's name: its checksum}
    counts: dict[str, int]              # how many cards it has, and so on (counts_of)
    format: int = FORMAT
    texts: tuple[str, ...] = ()         # the texts in its library, which aren't sent


@dataclass(frozen=True)
class Begun:
    """What a round goes by, taken down before it goes to another thread (InStep.begin)."""
    written: tuple                      # how much the app had written then
    folder: str
    me: tuple[str, str]
    looking: bool                       # only to see how it would be, with a folder that isn't in use yet


@dataclass
class Round:
    """What prepare() found, for commit() and send()."""
    files: Files
    state: State
    pieces: dict[str, bytes]
    sums: dict[str, str]
    now: float
    me: tuple[str, str]
    folder: str
    at: Begun
    serial: int
    seen: dict[str, float]
    others: list[Computer]
    here: dict[str, int] = field(default_factory=dict)  # how much there is here now (counts_of)
    changed: set[str] = field(default_factory=set)      # the kinds of things that change here
    new: set[str] = field(default_factory=set)          # the pieces that aren't as they were in cards.db,
    gone: set[str] = field(default_factory=set)         # and those there aren't any more
    looked: tuple = ()                                  # the others' indexes when it began (InStep._look)
    first: bool = False                         # nothing was known of these files before
    waiting: list[str] = field(default_factory=list)    # the computers whose files haven't all arrived
    newer: list[str] = field(default_factory=list)      # and those with a later Scriptorium, that this one can't read
    deleted: int = 0                            # how many cards go
    differ: int = 0                             # how many cards say something else on another computer (first only)
    alone: bool = False                         # the folder wasn't there: only what changed here was noted
    papers: tuple = ()                          # how many notes and graphs there are, as notebook/in_step.py counts them


class Busy(Exception):
    """A text was just read again, and what's kept about its places hasn't followed yet (core/carry.py)."""


class Older(Exception):
    """This cards.db is older than what this computer last wrote in the folder: a backup was put back."""


class NoFolder(Exception):
    """The folder isn't there the first time: a stick that isn't in, a drive that isn't connected."""


def the_folder(chosen: str) -> str:
    """Where everything goes, given the folder you chose: in one of its own there, unless you chose that one."""
    chosen = os.path.normpath(chosen)
    return chosen if os.path.basename(chosen) == FOLDER else os.path.join(chosen, FOLDER)


def there(folder: str) -> bool:
    """Whether the folder can be reached now."""
    return os.path.isdir(folder)


def counts_of(state: State) -> dict[str, int]:
    """How much there is, to show before two computers are put together."""
    def n(kind: str) -> int:
        return sum(alive(r) for r in state.records[kind].values())
    answers = sum(len(a) for uid, a in state.answers.items() if alive(state.records["cards"].get(uid)))
    return {"cards": n("cards"), "answers": answers, "notes": n("notes"), "quotes": n("quotes"), "cutouts": n("cutouts"),
            "texts": n("own")}


# ---------------------------------------------------------------- the folder
def computers(folder: str) -> list[Computer]:
    """Every computer that has written in the folder. One whose index can't be read (it's arriving) isn't there yet."""
    out = []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    for name in names:
        try:
            with open(os.path.join(folder, name, INDEX), encoding="utf-8") as f:
                its = json.load(f)
            out.append(Computer(str(its["computer"]), str(its["name"]), os.path.join(folder, name), float(its["time"]),
                                int(its["serial"]), {str(k): float(v) for k, v in its["seen"].items()},
                                {str(k): str(v) for k, v in its["pieces"].items()},
                                {str(k): int(v) for k, v in its["counts"].items()}, int(its["format"]),
                                tuple(str(u) for u in its.get("texts", ()))))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return out


def put_whole(path: str, data: bytes):
    """Write a file so that it's never there half."""
    part = path + ".part"
    with open(part, "wb") as f:
        f.write(data)
    os.replace(part, path)


def _state_of(computer: Computer, pieces: dict[str, dict], sums: dict[str, str], known: dict[str, dict]) -> State:
    """What another computer has. Pieces that are the same as ours needn't be read. An OSError or a ValueError if one
    isn't there, or isn't whole."""
    out = State()
    for name, its_sum in computer.pieces.items():
        if sums.get(name) == its_sum:
            out.take(name, pieces[name])
            continue
        if its_sum not in known:
            if not NAME.fullmatch(its_sum):
                raise ValueError(f"no piece is called {its_sum[:80]!r}")
            with open(os.path.join(computer.folder, PIECES, its_sum), "rb") as f:
                try:
                    data = zlib.decompress(f.read())
                except zlib.error as e:
                    raise ValueError(f"{name} isn't whole") from e
            if checksum(data) != its_sum:
                raise ValueError(f"{name} isn't whole")
            known[its_sum] = sync_state.read(data)
        out.take(name, known[its_sum])
    return out


def _pictures_from(folder: str, names: set[str]) -> dict[str, bytes]:
    """Pictures by their names, from whichever computer has put them in the folder. An OSError if one isn't there."""
    out = {}
    for name in names:
        if not NAME.fullmatch(name):
            raise ValueError(f"no picture is called {name[:80]!r}")
        for computer in os.listdir(folder):
            try:
                with open(os.path.join(folder, computer, PICTURES, name), "rb") as f:
                    data = f.read()
            except OSError:
                continue
            if picture_name(data) == name:
                out[name] = data
                break
        else:
            raise FileNotFoundError(f"the picture {name} hasn't arrived")
    return out


# ---------------------------------------------------------------- this computer
class InStep:
    """This computer's part. `computer` and `place` say which it is, for the tests: its name, and where its files are."""

    def __init__(self, store, library, backups: str, computer: str = "", place: str = ""):
        self.store, self.library, self.backups = store, library, backups
        self.computer = computer or platform.node() or "This computer"
        self.place = place or os.path.dirname(os.path.abspath(store.path))
        self._known: dict[str, dict] = {}           # pieces of the others that were read the last time
        self._indexes: tuple = ()                   # the others' indexes then: whether they've written since
        self._written: tuple | None = None          # how much had been written here then

    # ------------------------------------------------------------ settings
    @property
    def on(self) -> bool:
        """Whether it's turned on, and for this computer: not in a copy of the files that came from another one."""
        return self.store.setting("sync_on") == "1" and not self.moved

    @property
    def me(self) -> tuple[str, str]:
        """(this computer's id, its name), or ("", "") before it has one."""
        try:
            its_id, name, _ = json.loads(self.store.setting("sync_me") or "null")
            return its_id, name
        except (ValueError, TypeError):
            return "", ""

    @property
    def moved(self) -> bool:
        """Whether these files were in another place, or on another computer, when it was turned on: they're a copy. It
        would write in the folder as if it were that one, so it has to be turned on again here."""
        try:
            _, name, place = json.loads(self.store.setting("sync_me") or "null")
        except (ValueError, TypeError):
            return False
        return os.path.normcase(place) != os.path.normcase(self.place) or name.split(".")[0] != self.computer.split(".")[0]

    @property
    def folder(self) -> str:
        """The folder everything is in."""
        return self.store.setting("sync_folder")

    @property
    def last(self) -> float:
        """When it was last done (0: never)."""
        try:
            return float(self.store.setting("sync_last"))
        except ValueError:
            return 0.0

    def turn_on(self, chosen: str, mine: bool = False):
        """Begin keeping in step through this folder. The next round does the rest. (mine: see prepare.)"""
        folder = the_folder(chosen)
        os.makedirs(folder, exist_ok=True)
        put_whole(os.path.join(folder, "About this folder.txt"), ABOUT.encode())
        known = self.me[0]
        if not known or self.moved:
            self.store.set_setting("sync_me", json.dumps([secrets.token_hex(4), self.computer, self.place]))
            self.store.set_setting("sync_serial", 0)
        self.store.set_setting("sync_folder", folder)
        self.store.set_setting("sync_mine", int(mine))
        self.store.set_setting("sync_on", 1)
        self._indexes, self._written = (), None

    def turn_off(self):
        """Stop. What's in the folder stays, and what's known here too, for when it's turned on again."""
        self.store.set_setting("sync_on", 0)

    # ------------------------------------------------------------ whether there's anything to do
    def written(self) -> tuple:
        """How much has been written to the files since the app opened them: whether anything has been."""
        lib = self.library.db
        return self.store.db.total_changes, lib.total_changes if lib is not None else -1, self.library.stamp

    @property
    def changed_here(self) -> bool:
        """Whether you've changed anything since the last round."""
        return self._written != self.written()

    @property
    def to_send(self) -> bool:
        """Whether something was done that isn't in the folder yet."""
        return self._indexes is None

    def changed_there(self, begun: Begun) -> bool:
        """Whether another computer has written in the folder since, or this one still has to. (It looks in the folder, so
        not in the app's own thread: a drive that isn't answering can take a while.)"""
        return there(begun.folder) and self._look(begun) != self._indexes

    def _look(self, begun: Begun) -> tuple:
        out = []
        try:
            for name in sorted(os.listdir(begun.folder)):
                if not name.endswith(f"-{begun.me[0]}"):
                    path = os.path.join(begun.folder, name, INDEX)
                    if os.path.exists(path):
                        its = os.stat(path)
                        out.append((name, its.st_mtime_ns, its.st_size))
        except OSError:
            return ()
        return tuple(out)

    # ------------------------------------------------------------ once round
    def begin(self, chosen: str = "") -> Begun:
        """Begin a round. chosen: only to see how it would be with this folder, when it isn't on."""
        if self.library.moved():
            raise Busy
        me = self.me if self.me[0] and not self.moved else ("new", self.computer)
        return Begun(self.written(), the_folder(chosen) if chosen else self.folder, me, bool(chosen))

    def prepare(self, begun: Begun, now: float | None = None, mine: bool = False, back: str = "") -> Round:
        """Work out what there is to do; nothing is written anywhere. mine: the first time, where a card says something
        else here than on the others, it's what it says here that counts, and not there (or say so in turn_on). back: what to
        do if a backup was put back ("" is an Older): "theirs", bring it up to date; "mine", the others go back to how it is
        here."""
        now, folder, me = time.time() if now is None else now, begun.folder, begun.me
        alone = not begun.looking and not there(folder)
        looked = self._look(begun)
        cards = open_quietly(self.store.path)
        library = open_quietly(self.library.path) if os.path.exists(self.library.path) else None
        try:
            its = dict(cards.execute("SELECT key, value FROM settings WHERE key GLOB 'sync_*'"))
            files = Files(cards, library, json.loads(its.get("sync_texts") or "{}"), its.get("sync_library") or "")
            old, had = State(), {}
            for name, its_sum, data in cards.execute("SELECT bucket, sum, data FROM sync_state"):
                old.take(name, sync_state.read(zlib.decompress(data)))
                had[name] = its_sum
            retry = int(dict(cards.execute("SELECT key, value FROM settings WHERE key = 'popup_minutes'")
                             ).get("popup_minutes") or 15)
            mine = mine or its.get("sync_mine") == "1"
            # (later than whatever the others changed, but not where nothing was set here; or before anything they did)
            first = None if had else (now, -2.0) if mine else (-now, sync_state.WEAK)
            if alone and first:
                raise NoFolder(folder)
            seen = sync_tables.scan(files, old, now, me[0], first)
        finally:
            cards.close()
        serial = int(its.get("sync_serial") or 0)
        everyone = computers(folder)
        here = next((c for c in everyone if c.id == me[0]), None)
        if here is not None and here.serial > serial and not back and not begun.looking:
            files.close()
            raise Older
        others = [c for c in everyone if c is not here or back]
        saw = {str(k): float(v) for k, v in json.loads(its.get("sync_seen") or "{}").items()}
        out = Round(files, seen.state, {}, {}, now, me, folder, begun, max(serial, here.serial if here else 0), dict(saw),
                    [c for c in everyone if c is not here], counts_of(seen.state), first=first is not None, alone=alone)
        self._join(out, others, saw, retry, back == "mine")
        out.deleted = sum(alive(r) and not alive(out.state.records["cards"].get(sync_state.root(out.state.same, u)))
                          for u, r in seen.state.records["cards"].items())
        out.changed = sync_tables.write(files, seen, out.state, retry)
        out.pieces = {name: sync_state.written(piece) for name, piece in out.state.pieces().items()}
        out.sums = {name: checksum(data) for name, data in out.pieces.items()}
        out.new = {name for name, its_sum in out.sums.items() if had.get(name) != its_sum}
        out.gone = had.keys() - out.sums.keys()
        out.looked = looked
        return out

    def _join(self, out: Round, others: list[Computer], saw: dict[str, float], retry: int, mine: bool):
        """Join what the others have with what's here."""
        here = out.state
        pieces = here.pieces()
        sums = {name: checksum(sync_state.written(piece)) for name, piece in pieces.items()}
        lost = []
        names = {c.id: c.name for c in others} | {out.me[0]: out.me[1]}
        for other in others:
            if other.format > FORMAT:
                out.newer.append(other.name)
                continue
            try:
                theirs = _state_of(other, pieces, sums, self._known)
                watch = Watch(out.me[0], other.id, saw.get(other.id, 0.0), other.seen.get(out.me[0], 0.0))
                joined = sync_state.join(out.state, theirs, None if out.first or other.id == out.me[0] else watch)
                wanted = pictures_in(joined) - out.files.found.keys() - out.files.pictures.keys()
                out.files.pictures |= _pictures_from(out.folder, wanted)
            except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
                out.waiting.append(other.name)
                continue
            if out.first:
                out.differ += _differ(here, theirs)
            out.state = joined
            lost += watch.lost
            if other.id != out.me[0]:
                out.seen[other.id] = max(other.time, saw.get(other.id, 0.0))
        wanted = {its_sum for other in others for its_sum in other.pieces.values()}
        self._known = {its_sum: piece for its_sum, piece in self._known.items() if its_sum in wanted}
        if mine:
            out.state = sync_tables.as_here(here, out.state, out.now, out.me[0])
        if out.state is not here:
            before, after = (value(s.records["settings"].get("own_schedule"), "") or "" for s in (here, out.state))
            also = set()
            if before != after:             # another way to work out schedules: those that are from here follow it
                also = {uid for uid, its in out.state.sched.items() if "q" in its and its == here.sched.get(uid)}
            sync_tables.settle(out.state, retry, also)
        for kind, key, name, text, stamp, record, _ in lost:
            its_id = short("|".join((kind, key, name, repr(stamp))))
            if its_id not in out.state.records["kept"]:
                out.state.records["kept"][its_id] = sync_state.make({f: (v, [stamp[0], ""]) for f, v in {
                    "id": its_id, "kind": kind, "name": _label(kind, record), "field": name, "text": text,
                    "computer": names.get(stamp[1], ""), "at": stamp[0]}.items()})

    def commit(self, done: Round) -> bool:
        """Change the files. False, and nothing done, if something in them has changed since: do it again. In the app's
        own thread; an OperationalError if an import is just saving to library.db."""
        if self.written() != done.at.written:
            return False
        if done.first or done.deleted >= MANY:
            self._back_up(done)
        lib, token = self.library.db, done.files.library_is()
        if lib is not None and (any(x for x, _, _ in done.files.log) or not token or done.files.new_library):
            name, _, n = token.partition(":")
            token = f"{name if n else secrets.token_hex(4)}:{int(n or 0) + 1}"
            with lib:
                for sql, args in ((s, a) for x, s, a in done.files.log if x):
                    lib.execute(sql, args)
                lib.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (MINE, token))
        db = self.store.db
        if not done.alone:                      # (or an older copy of the file could catch up with the folder unseen)
            done.serial += 1
        try:
            for sql, args in ((s, a) for x, s, a in done.files.log if not x):
                db.execute(sql, args)
            db.executemany("DELETE FROM sync_state WHERE bucket = ?", [(name,) for name in done.gone])
            db.executemany("INSERT OR REPLACE INTO sync_state VALUES (?, ?, ?)",
                           [(name, done.sums[name], zlib.compress(done.pieces[name])) for name in done.new])
            db.executemany("INSERT OR REPLACE INTO settings VALUES (?, ?)", [
                ("sync_serial", str(done.serial)), ("sync_seen", json.dumps(done.seen)),
                ("sync_texts", json.dumps(done.files.texts)), ("sync_library", token),
                ("sync_last", self.store.setting("sync_last") if done.alone else repr(done.now))])
        except BaseException:
            db.rollback()
            raise
        if done.changed:
            self.store.save()
        else:
            db.commit()
        self._indexes, self._written = None, self.written()         # (till it's in the folder)
        return True

    def _back_up(self, done: Round):
        self.store.backup(self.backups, "cards-before-in-step")
        if self.library.db is not None and done.first:          # (your part of it: the texts can be had again)
            copy = sqlite3.connect(os.path.join(self.backups, time.strftime("library-before-in-step-%Y%m%d-%H%M%S.db")))
            for table, cols in sync_tables.LIBRARY_TABLES.items():
                if table != "meta":
                    copy.execute(f"CREATE TABLE IF NOT EXISTS {table} ({cols})")
                    copy.executemany(f"INSERT INTO {table} VALUES ({', '.join('?' * (cols.count(',') + 1))})",
                                     self.library.q(f"SELECT {cols} FROM {table}").fetchall())
            copy.commit()
            copy.close()

    def send(self, done: Round) -> bool:
        """Write down what this computer has, for the others, if it isn't there yet. Whether anything was written. An
        OSError if it can't be (the folder's full, or it isn't there any more)."""
        if done.alone:
            return False
        wrote = self._send(done)
        self._indexes = done.looked
        return wrote

    def _send(self, done: Round) -> bool:
        mine = next((c for c in computers(done.folder) if c.id == done.me[0]), None)
        its = mine.folder if mine else os.path.join(done.folder, f"{safe_name(done.me[1])}-{done.me[0]}")
        for sub in (PIECES, PICTURES):
            os.makedirs(os.path.join(its, sub), exist_ok=True)
        there = set(os.listdir(os.path.join(its, PIECES)))
        missing = {its_sum: name for name, its_sum in done.sums.items() if its_sum not in there}
        everywhere = {p for c in os.listdir(done.folder) for p in _listed(os.path.join(done.folder, c, PICTURES))}
        pictures = pictures_in(done.state) - everywhere
        if mine and not missing and not pictures and mine.pieces == done.sums and mine.serial <= done.serial:
            return False
        for name in pictures:
            data = done.files.picture(name)
            if data is not None:
                put_whole(os.path.join(its, PICTURES, name), data)
        for its_sum, name in missing.items():
            put_whole(os.path.join(its, PIECES, its_sum), zlib.compress(done.pieces[name]))
        put_whole(os.path.join(its, INDEX), json.dumps({
            "format": FORMAT, "computer": done.me[0], "name": done.me[1], "serial": done.serial,
            "time": max(done.now, done.state.latest(done.me[0])), "seen": done.seen, "counts": counts_of(done.state),
            "texts": sorted(done.files.texts), "pieces": done.sums}, ensure_ascii=False, indent=1).encode())
        _tidy(os.path.join(its, PIECES), set(done.sums.values()) | set(mine.pieces.values() if mine else ()), done.now)
        _tidy(os.path.join(its, PICTURES), pictures_in(done.state), done.now)
        return True

    def round(self, now: float | None = None, mine: bool = False, back: str = "") -> Round:
        """All of it at once, for when nothing else is going on: the app is closing, or it's a test."""
        while True:
            done = self.prepare(self.begin(), now, mine=mine, back=back)
            try:
                if self.commit(done):
                    self.send(done)
                    return done
            finally:
                done.files.close()

    def dismiss(self, ids: list[str]):
        """Forget the other version of something you'd changed on two computers: you've seen it."""
        self.store.db.executemany("DELETE FROM sync_kept WHERE id = ?", [(i,) for i in ids])
        self.store.save()

    def kept(self) -> list[dict]:
        """What was changed on two computers at once: the versions that didn't count, the latest first."""
        return [dict(r) for r in self.store.q("SELECT * FROM sync_kept ORDER BY at DESC, id")]


def _listed(folder: str) -> list[str]:
    try:
        return [n for n in os.listdir(folder) if NAME.fullmatch(n)]
    except OSError:
        return []


def _tidy(folder: str, wanted: set[str], now: float):
    """Remove what this computer wrote once and nothing uses now, if it isn't something quite new, which another computer
    may just be reading."""
    for name in set(_listed(folder)) - wanted:
        path = os.path.join(folder, name)
        try:
            if now - os.stat(path).st_mtime > KEEP_OLD:
                os.remove(path)
        except OSError:                     # (open somewhere: next time)
            pass


def safe_name(name: str) -> str:
    """A computer's name as part of a folder's."""
    return re.sub(r"[^\w .-]", "", name).strip(" .")[:40] or "Computer"


def _differ(ours: State, theirs: State) -> int:
    """How many cards are the same card on both and say something else."""
    same: dict[str, str] = {}
    a, b = ours.records["cards"], theirs.records["cards"]
    for x, y in sync_state.made_twice(a, b):
        same[x] = y
    n = 0
    for uid, record in a.items():
        other = b.get(same.get(uid, uid))
        n += alive(record) and alive(other) and any(record["f"].get(f) != other["f"].get(f)
                                                    for f in ("deck", "front", "back", "hint"))
    return n


def _label(kind: str, record: dict) -> str:
    """What something is called, in the list of what was changed twice."""
    its = record.get("f", {})
    text = {"cards": its.get("front"), "own": its.get("title"), "cutouts": f"{its.get('ms', '')}, {its.get('page', '')}",
            "written": its.get("text"), "pages": "a manuscript page"}.get(kind, its.get("text"))
    return " ".join((text or "").split())[:80]

