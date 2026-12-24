"""Your notes on two computers: the files in the notes folder, kept the same through the folder both can see (core/sync.py does
the cards, and says how that folder is laid out).

Each computer writes down in its own part of the folder what it has: a list of its notes, graphs, pictures and folders, and the
files themselves, each named by its checksum. The others read that and make theirs the same. Of each file the list says which
change every computer made to it last, that this version goes on from. So it's known whether one of two versions was made
knowing the other: then it takes its place. If it wasn't, both were changed at once: the later one keeps the name, and the
other is put beside it, called after the computer it's from. Nothing written is ever lost to a rule: what's deleted elsewhere
goes to the trash here, and a file that was changed on one computer and deleted on the other stays.

A round() can run in a thread. It looks at each file again just before it touches it, so what's being written in the app
meanwhile is safe: that file waits for the next round. What's known of the files here is in a file of its own beside the notes
folder. If that's lost, everything is put together as if for the first time: files that are the same are the same, and of
those that aren't both are kept."""
from __future__ import annotations

import hashlib
import json
import os
import time
import zlib
from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass, field

from scriptorium.core.sync import KEEP_OLD, NAME, put_whole, safe_name
from scriptorium.lang.greek import nfc
from scriptorium.notebook.files import GRAPH, INK, TRASH, NameProblem, Notebook, ending, ink_of, inside, is_graph, join
from scriptorium.notebook.graph import same_graph

FORMAT = 1
LIST, FILES = "notes.list", "notes"             # in a computer's own part of the folder
KNOWN = "notes-in-step.json"                    # beside the notes folder: what was there after the last round
LARGEST = 100 * 2 ** 20                         # bytes: a file larger than this stays where it is
MOST_LIST = 200 * 2 ** 20                       # bytes of a list, unpacked
PACKED = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp3", ".mp4", ".pdf", ".zip")     # what doesn't get smaller

Stamp = tuple                                   # (when a file was changed, its size)


def key_of(path: str, folder: bool = False) -> str:
    """What a file or a folder goes by: on one computer Homer.md and homer.md are two files, and on another they're one."""
    return nfc(path).casefold() + "/" * folder


# ---------------------------------------------------------------- what's known of a file, and two versions of it

# A record is a dict: "v", {a computer: its last change to the file that this version goes on from, in thousandths of a second};
# "p", its path; and "s", the checksum of what's in it, with "i", that of a graph's handwriting; or "d", it's a folder; or "x",
# it has been deleted.

def alive(rec: dict | None) -> bool:
    """Whether there's still such a file or folder."""
    return rec is not None and "x" not in rec


def what(rec: dict) -> tuple:
    """What's in a file, by which two versions are the same."""
    return rec.get("s"), rec.get("i", ""), rec.get("d"), rec.get("x")


def goes_on(a: dict, b: dict) -> bool:
    """Whether a version was made knowing the other."""
    return all(a["v"].get(who, 0) >= n for who, n in b["v"].items())


def last(rec: dict) -> tuple[int, str]:
    """When a version was made, and on which computer."""
    return max((n, who) for who, n in rec["v"].items())


def joined(a: dict | None, b: dict | None) -> tuple[dict, dict | None]:
    """Two versions of a file as one: (what counts, the other one if both were changed at once and it must be kept). It's the
    same whichever comes first."""
    if a is None or b is None or a == b:
        return b if a is None else a, None
    for x, y in ((a, b), (b, a)):
        if goes_on(x, y) and (not goes_on(y, x) or (*map(str, what(x)), x["p"]) >= (*map(str, what(y)), y["p"])):
            return x, None
    first, second = sorted((a, b), key=lambda r: (alive(r), last(r), *map(str, what(r)), r["p"]), reverse=True)
    lost = second if alive(second) and what(first) != what(second) else None
    return first | {"v": {who: max(a["v"].get(who, 0), b["v"].get(who, 0)) for who in a["v"].keys() | b["v"].keys()}}, lost


def sound(key: str, rec: object, book: Notebook) -> bool:
    """Whether a record from the folder is one, and its path one that can be here. (It could be anybody's folder.)"""
    if not isinstance(rec, dict) or not isinstance(rec.get("p"), str) or not isinstance(rec.get("v"), dict) or not rec["v"]:
        return False
    if not all(isinstance(who, str) and type(n) is int and 0 <= n < 2 ** 53 for who, n in rec["v"].items()):
        return False
    path = rec["p"]
    if not path or len(path) > 1000 or key != key_of(path, "d" in rec) and not ("x" in rec and key == key_of(path, True)):
        return False
    try:
        book.full(path)
    except NameProblem:
        return False
    if any(part.startswith(".") or part != part.rstrip(" .") for part in path.split("/")):     # (Windows drops those)
        return False
    if "x" in rec or "d" in rec:
        return True
    return isinstance(rec.get("s"), str) and bool(NAME.fullmatch(rec["s"])) and (
        not rec.get("i") or isinstance(rec["i"], str) and bool(NAME.fullmatch(rec["i"])))


@dataclass(frozen=True)
class Theirs:
    """Another computer's notes, as its list has them."""
    id: str
    name: str
    folder: str
    records: dict[str, dict]


@dataclass
class Done:
    """What came of a round. changed: the paths here that are different now. twice: what was changed on two computers at once,
    (its path, where the other version is, whose that was). waiting: the computers whose files haven't all arrived, and newer
    those with a later Scriptorium. failed: what couldn't be done, {a path: why}. large: the files that are too large. missing:
    how many files aren't in the folder yet, though a list names them."""
    changed: set[str] = field(default_factory=set)
    twice: list[tuple[str, str, str]] = field(default_factory=list)
    waiting: list[str] = field(default_factory=list)
    newer: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)
    large: list[str] = field(default_factory=list)
    missing: int = 0
    sent: bool = False


@dataclass
class _There:
    """A file or a folder as it's on this computer now."""
    path: str
    stamp: Stamp = ()
    ink: Stamp = ()
    kept: bool = False


class NotesInStep:
    """This computer's part. `book` has the notes; what's known of them is kept in a file beside them."""

    def __init__(self, book: Notebook, known: str = ""):
        self.book = book
        self.known = known or os.path.join(os.path.dirname(book.folder), KNOWN)
        self._looked: tuple | None = None               # the others' lists when they were last read

    # ------------------------------------------------------------ what's known
    def _load(self, me: str) -> tuple[dict[str, dict], dict[str, list]]:
        """({a key: its record}, {a key: [its path here, its stamp, its handwriting's]}) as the last round left them."""
        try:
            with open(self.known, encoding="utf-8") as f:
                its = json.load(f)
            if its["format"] == FORMAT and its["me"] == me:
                return dict(its["records"]), dict(its["here"])
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return {}, {}

    def _save(self, me: str, records: dict, here: dict):
        put_whole(self.known, json.dumps({"format": FORMAT, "me": me, "records": records, "here": here},
                                         ensure_ascii=False, separators=(",", ":")).encode("utf-8", "surrogatepass"))

    # ------------------------------------------------------------ this computer's files
    def _walk(self) -> Iterator[tuple[str, _There]]:
        """Everything in the notes folder but what begins with a dot. An OSError if a part of it can't be looked at: what
        can't be seen mustn't be taken for deleted."""
        def look(folder: str, where: str):
            with os.scandir(where) as found:
                its = sorted((e for e in found if not e.name.startswith(".")), key=lambda e: e.name)
            names = {e.name for e in its}
            for e in its:
                path = join(folder, e.name)
                if e.is_dir(follow_symlinks=False):
                    yield key_of(path, True), _There(path)
                    yield from look(path, e.path)
                elif e.is_file(follow_symlinks=False):
                    if e.name.lower().endswith(INK) and e.name[:-len(INK)] + GRAPH in names:
                        continue                        # (it goes with its graph)
                    st = e.stat()
                    ink = self.book.stamp(ink_of(path)) if is_graph(path) else None
                    yield key_of(path), _There(path, (st.st_mtime_ns, st.st_size), ink or ())
        if os.path.isdir(self.book.folder):
            yield from look("", self.book.folder)

    def read(self, path: str) -> bytes:
        """What's in a file here."""
        with open(self.book.full(path), "rb") as f:
            return f.read()

    def _sum(self, path: str) -> str:
        """The checksum of a file."""
        its = hashlib.sha256()
        with open(self.book.full(path), "rb") as f:
            while data := f.read(1 << 20):
                its.update(data)
        return its.hexdigest()

    def _scan(self, me: str, records: dict[str, dict], here: dict[str, list], now: float, out: Done) -> dict[str, _There]:
        """See what was done here since the last round, and put it in the records. What's there now; what can't be read, or is
        too large, is `kept`: nothing is done with it."""
        there: dict[str, _There] = {}
        for key, its in self._walk():
            if key in there:                            # (two names that are one elsewhere: only the first is sent)
                out.failed[its.path] = f"There's {there[key].path} beside it, which is the same name on some computers."
                continue
            there[key] = its
        if here and not there and not os.path.isdir(os.path.join(self.book.folder, TRASH)):
            records.clear()                             # (all of it is gone, and not to the trash: nobody meant to delete it)
            here.clear()
        ms = int(now * 1000)
        for key, its in there.items():
            rec, had = records.get(key), here.get(key)
            if had is not None and had == [its.path, list(its.stamp), list(its.ink)]:
                continue
            if key.endswith("/"):
                new = {"p": nfc(its.path), "d": 1}
            else:
                if its.stamp[1] > LARGEST:
                    out.large.append(its.path)
                    its.kept = True
                    continue
                try:
                    ink = self._sum(ink_of(its.path)) if its.ink else ""
                    new = {"p": nfc(its.path), "s": self._sum(its.path), **({"i": ink} if ink else {})}
                except OSError as e:                    # (another program has it: next time)
                    out.failed[its.path] = e.strerror or str(e)
                    its.kept = True
                    continue
            if not sound(key, new | {"v": {me: 0}}, self.book):
                out.failed[its.path] = "Not every computer can have a file of that name."
                its.kept = True
                continue
            if rec is None or what(rec) != what(new) or had is not None and had[0] != its.path:
                # (what it goes on from is what was here before, if there was anything, and not what's only known of)
                was = rec["v"] if rec is not None and (had is not None or not alive(rec)) else {}
                when = min(ms, its.stamp[0] // 1_000_000) if its.stamp else ms
                records[key] = new | {"v": {**was, me: max(when, was.get(me, 0) + 1)}}
            here[key] = [its.path, list(its.stamp), list(its.ink)]
        for key in [k for k in here if k not in there]:
            if alive(records.get(key)):
                was = records[key]
                records[key] = {"p": was["p"], "x": 1, "v": {**was["v"], me: max(ms, was["v"].get(me, 0) + 1)}}
            del here[key]
        return there

    # ------------------------------------------------------------ the other computers
    def look(self, folder: str, me: str) -> tuple:
        """What the others' lists are like now: whether they've written since."""
        out = []
        try:
            for name in sorted(os.listdir(folder)):
                if not name.endswith(f"-{me}"):
                    try:
                        its = os.stat(os.path.join(folder, name, LIST))
                    except OSError:
                        continue
                    out.append((name, its.st_mtime_ns, its.st_size))
        except OSError:
            return ()
        return tuple(out)

    def changed_there(self, folder: str, me: str) -> bool:
        """Whether another computer has written since the last round."""
        return self.look(folder, me) != (self._looked or ())

    def _lists(self, folder: str, out: Done) -> list[Theirs]:
        """Every computer's notes, this one's own too. One whose list is still arriving is left for the next time."""
        its = []
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name, LIST)
            try:
                with open(path, "rb") as f:
                    unpack = zlib.decompressobj()
                    data = unpack.decompress(f.read(), MOST_LIST)
                raw = json.loads(data.decode("utf-8", "surrogatepass"))
                if raw["format"] > FORMAT:
                    out.newer.append(str(raw["name"]))
                    continue
                records = {k: r for k, r in raw["notes"].items() if sound(k, r, self.book)}
                its.append(Theirs(str(raw["computer"]), str(raw["name"]), os.path.join(folder, name), records))
            except FileNotFoundError:                   # (it has an older Scriptorium, or it's no computer's)
                continue
            except (OSError, ValueError, KeyError, TypeError, AttributeError, zlib.error):
                out.waiting.append(name.rpartition("-")[0] or name)
        return its

    @staticmethod
    def file(folder: str, its_sum: str) -> bytes | None:
        """What's in a file, by its checksum, from whichever computer has put it in the folder; None if it isn't there, or not
        all of it yet."""
        for name in os.listdir(folder):
            try:
                with open(os.path.join(folder, name, FILES, its_sum), "rb") as f:
                    data = zlib.decompressobj().decompress(f.read(), LARGEST + 1)
            except (OSError, zlib.error):
                continue
            if hashlib.sha256(data).hexdigest() == its_sum:
                return data
        return None

    # ------------------------------------------------------------ putting them together
    @staticmethod
    def _join(records: dict[str, dict], lists: list[Theirs], names: dict[str, str]
              ) -> tuple[dict[str, dict], list[tuple[str, str, str]]]:
        """Everything that everybody has as one, with the other version of what was changed twice beside it: (the records,
        [(the key of what was changed twice, that of the other version, whose it was)])."""
        out, twice = dict(records), []
        for its in lists:
            for key, rec in its.records.items():
                got, lost = joined(out.get(key), rec)
                out[key] = got
                if lost is None:
                    continue
                when, who = last(lost)
                stem, end = os.path.splitext(got["p"])
                day, whose = time.strftime("%Y-%m-%d", time.gmtime(when / 1000)), safe_name(names.get(who, who))
                # (as if a computer of its own had made it: it goes on from nothing, and nothing that had its name before goes on
                # from it. Whichever computer does this, it's the same version with the same name.)
                v, n = {f"{lost['s'][:16]}{lost.get('i', '')[:8]}": when}, 1
                while True:
                    path = f"{stem} ({whose}, {day}{f' {n}' if n > 1 else ''}){end}"
                    other = out.get(key_of(path))
                    if not alive(other) or what(other) == what(lost):
                        break
                    n += 1
                out[key_of(path)] = lost | {"p": path, "v": (other["v"] if other is not None else {}) | v}
                twice.append((key, key_of(path), whose))
        return out, twice

    def round(self, folder: str, me: tuple[str, str], now: float | None = None) -> Done:
        """Once round: what was done here is noted, what the others have is taken in, and what's here is written in the folder.
        An OSError if the folder can't be written in, or the notes can't be looked through."""
        now, out = time.time() if now is None else now, Done()
        records, here = self._load(me[0])
        before = json.dumps([records, here], sort_keys=True)
        looked = self.look(folder, me[0])
        lists = self._lists(folder, out)
        there = self._scan(me[0], records, here, now, out)
        names = {x.id: x.name for x in lists} | {me[0]: me[1]}
        mine = next((x for x in lists if x.id == me[0]), None)
        # (so whatever is here is in the folder before anything takes its place)
        if mine is None or mine.records != records:
            self._send_files(folder, me, records, here)
        wanted, twice = self._join(records, lists, names)
        steps = _Steps(self, folder, records, here, there, wanted, out)
        steps.go({key: other for key, other, _ in twice})
        out.twice = [(records[a]["p"], records[b]["p"], whose) for a, b, whose in twice
                     if a in steps.did and b in steps.did and alive(records.get(a)) and alive(records.get(b))]
        if json.dumps([records, here], sort_keys=True) != before:
            self._save(me[0], records, here)
        if mine is None or mine.records != records:
            self._send(folder, me, records, here, now)
            out.sent = True
        self._looked = looked
        return out

    def count(self, folder: str, me: tuple[str, str]) -> tuple[int, dict[str, int], int]:
        """How many notes and graphs there are, before anything is put together: (here, {on each other computer}, in all)."""
        out = Done()
        records, here = self._load(me[0])
        self._scan(me[0], records, here, time.time(), out)
        lists = self._lists(folder, out) if os.path.isdir(folder) else []
        whole, _ = self._join(records, lists, {x.id: x.name for x in lists} | {me[0]: me[1]})

        def n(its: dict) -> int:
            return sum(alive(r) and "s" in r and bool(ending(r["p"])) for r in its.values())
        return n(records), {x.name: n(x.records) for x in lists if x.id != me[0]}, n(whole)

    # ------------------------------------------------------------ what this computer has, for the others
    @staticmethod
    def _mine(folder: str, me: tuple[str, str]) -> str:
        """This computer's own part of the folder."""
        return next((os.path.join(folder, n) for n in os.listdir(folder) if n.endswith(f"-{me[0]}")),
                    os.path.join(folder, f"{safe_name(me[1])}-{me[0]}"))

    def _send_files(self, folder: str, me: tuple[str, str], records: dict[str, dict], here: dict[str, list]
                    ) -> tuple[set[str], set[str]]:
        """Write the files that aren't in the folder yet: (the checksums of what's here, those of all that's in the folder)."""
        kept = os.path.join(self._mine(folder, me), FILES)
        os.makedirs(kept, exist_ok=True)
        have = {n for name in os.listdir(folder) for n in _listed(os.path.join(folder, name, FILES))}
        needed = set()
        for key, rec in records.items():
            for which, path in ((rec.get("s"), here[key][0]), (rec.get("i"), ink_of(here[key][0]))) if key in here and \
                    "s" in rec else ():
                if not which:
                    continue
                needed.add(which)
                if which in have:
                    continue
                data = self.read(path)
                if hashlib.sha256(data).hexdigest() == which:       # (or it has just been changed: the next round sends it)
                    put_whole(os.path.join(kept, which), zlib.compress(data, 1 if path.lower().endswith(PACKED) else 6))
                    have.add(which)
        return needed, have

    def _send(self, folder: str, me: tuple[str, str], records: dict[str, dict], here: dict[str, list], now: float):
        """Write down what's here, with the files that aren't in the folder yet."""
        needed, have = self._send_files(folder, me, records, here)
        mine = self._mine(folder, me)
        kept = os.path.join(mine, FILES)
        whole = {k: r for k, r in records.items() if {r.get("s"), r.get("i")} - {None, ""} <= have}
        put_whole(os.path.join(mine, LIST), zlib.compress(json.dumps(        # (it never names a file that isn't there)
            {"format": FORMAT, "computer": me[0], "name": me[1], "time": now, "notes": whole},
            ensure_ascii=False, separators=(",", ":")).encode("utf-8", "surrogatepass")))
        for name in set(_listed(kept)) - needed:        # what nothing uses now, once nobody can be reading it any more
            try:
                if now - os.stat(os.path.join(kept, name)).st_mtime > KEEP_OLD:
                    os.remove(os.path.join(kept, name))
            except OSError:
                continue


class _Steps:
    """Making this computer's files what they should be. Each step is taken only if the file is still as it was seen, and
    noted as it's done, so that being stopped half way does no harm. `did` has the keys of what is as it should be."""

    def __init__(self, step: NotesInStep, folder: str, records: dict[str, dict], here: dict[str, list],
                 there: dict[str, _There], wanted: dict[str, dict], out: Done):
        self.step, self.book, self.folder = step, step.book, folder
        self.records, self.here, self.there, self.wanted, self.out = records, here, there, wanted, out
        self.did: set[str] = set()
        self._where: dict[str, str] = {}                # {a checksum: where that is among the files here}
        for key, (path, *_) in here.items():
            rec = records.get(key, {})
            for which, at in ((rec.get("s"), path), (rec.get("i"), ink_of(path) if is_graph(path) else "")):
                if which:
                    self._where[which] = at

    def go(self, twice: dict[str, str]):
        """Take them all. twice: {what was changed on two computers: the other version of it}. The other version comes first:
        till that's safe, nothing takes its place, and it isn't noted either that the two have been put together."""
        for key, other in list(twice.items()):
            if self._same_graph(key, other):
                if other not in self.records:
                    del self.wanted[other]
                del twice[key]
        others = set(twice.values())
        self._some([k for k in self.wanted if k in others], ())
        wait = {key for key, other in twice.items() if other not in self.did}
        self._some([k for k in self.wanted if k not in others], wait)

    def _some(self, keys: list[str], wait: Collection[str]):
        todo = []
        for key in keys:
            rec, now, its = self.wanted[key], self.records.get(key), self.there.get(key)
            if key in wait or its is not None and its.kept:
                continue
            if now == rec:
                self.did.add(key)
            elif self._is_so(key, now, rec):            # nothing to do but to know it
                self.records[key] = rec
                self.did.add(key)
            else:
                todo.append(key)
        folders = sorted((k for k in todo if k.endswith("/") and alive(self.wanted[k])), key=lambda k: k.count("/"))
        files = [k for k in todo if not k.endswith("/") and alive(self.wanted[k])]
        gone = [k for k in todo if not alive(self.wanted[k])]
        for key in folders:
            self._try(self._folder, key)
        for key in self._moved(files, gone):
            files.remove(key)
        for key in files:
            self._try(self._write, key)
        self._delete([k for k in gone if k not in self.did])

    def _is_so(self, key: str, now: dict | None, rec: dict) -> bool:
        """Whether what's here is as a record says already."""
        if not alive(rec):
            return key not in self.there
        return key in self.here and now is not None and what(now) == what(rec) and now["p"] == rec["p"]

    def _same_graph(self, key: str, other: str) -> bool:
        """Whether two versions of a graph are the same but for the copies its nodes keep of what they show: those are written
        anew on whichever computer looks at it, and that's no change of yours."""
        a, b = self.wanted[key], self.wanted[other]
        if not is_graph(a["p"]) or a.get("i", "") != b.get("i", ""):
            return False
        its = [self._data(x["s"]) for x in (a, b)]
        return None not in its and same_graph(*(x.decode("utf-8", "replace") for x in its))

    def _data(self, which: str) -> bytes | None:
        """What's in a file by its checksum: from the folder both can see, or from here."""
        its = self.step.file(self.folder, which)
        if its is None and which in self._where:
            try:
                its = self.step.read(self._where[which])
            except OSError:
                return None
            if hashlib.sha256(its).hexdigest() != which:
                return None
        return its

    def _try(self, do: Callable[[str], bool], key: str):
        path = self.wanted[key]["p"]
        try:
            if do(key):
                self.records[key] = self.wanted[key]
                self.did.add(key)
                self.out.changed.add(path)
        except (OSError, NameProblem) as e:
            self.out.failed[path] = getattr(e, "strerror", None) or str(e)

    def _as_seen(self, key: str) -> bool:
        """Whether a file is still as it was when this round began, or still isn't there."""
        its = self.there.get(key)
        if its is None:
            return not self.book.exists(self._place(self.wanted[key]["p"]))
        return self.book.stamp(its.path) == its.stamp and (
            not is_graph(its.path) or (self.book.stamp(ink_of(its.path)) or ()) == its.ink)

    def _note(self, key: str, path: str):
        """Something is here now, or is different."""
        ink = self.book.stamp(ink_of(path)) if is_graph(path) else None
        stamp = () if key.endswith("/") else self.book.stamp(path) or ()
        self.there[key] = _There(path, stamp, ink or ())
        self.here[key] = [path, list(stamp), list(ink or ())]

    def _place(self, path: str) -> str:
        """A path with its folders as they're written here."""
        folder, _, name = path.rpartition("/")
        its = self.there.get(key_of(folder, True)) if folder else None
        return join(its.path if its is not None else self._place(folder) if folder else "", name)

    def _folder(self, key: str) -> bool:
        path, its = self._place(self.wanted[key]["p"]), self.there.get(key)
        if its is None:
            os.makedirs(self.book.full(path), exist_ok=True)
        elif its.path != path:                          # only its capitals are different
            was = its.path
            os.rename(self.book.full(was), self.book.full(path))
            for k, x in list(self.there.items()):
                if k != key and inside(x.path, was):
                    kept, moved = x.kept, path + x.path[len(was):]
                    if k in self.here:
                        self._note(k, moved)
                    else:
                        x.path = moved
                    self.there[k].kept = kept
        self._note(key, path)
        return True

    def _moved(self, files: list[str], gone: list[str]) -> list[str]:
        """What was only moved or renamed on the other computer is moved here too, and doesn't go through the trash."""
        by: dict[tuple, list[str]] = {}
        for key in gone:
            if key in self.there and not key.endswith("/") and alive(self.records.get(key)):
                by.setdefault(what(self.records[key]), []).append(key)
        out = []
        for key in files:
            its, rec = self.there.get(key), self.wanted[key]
            old = key if its is not None and what(self.records.get(key, {})) == what(rec) else None
            if its is None and by.get(what(rec)):
                old = by[what(rec)].pop()
            if old is None or not self._as_seen(old) or old != key and not self._as_seen(key):
                continue
            path = self._place(rec["p"])
            try:
                if self.there[old].path != path:
                    self.book.move_to(self.there[old].path, path)
            except (OSError, NameProblem):              # (then it's written, and the old one goes to the trash)
                continue
            if old != key:
                self._forget(old)
            self._note(key, path)
            self.records[key] = rec
            self.did.add(key)
            self.out.changed.add(path)
            for which, at in ((rec["s"], path), (rec.get("i"), ink_of(path) if is_graph(path) else "")):
                if which:
                    self._where[which] = at
            out.append(key)
        return out

    def _write(self, key: str) -> bool:
        rec, its = self.wanted[key], self.there.get(key)
        data, ink = self._data(rec["s"]), self._data(rec["i"]) if rec.get("i") else b""
        if data is None or ink is None:                 # (it's still on its way: this file is left for the next round)
            self.out.missing += 1
            return False
        path = its.path if its is not None else self._place(rec["p"])
        if not self._as_seen(key):
            return False
        if ink:
            self.book.write(ink_of(path), ink)
        self.book.write(path, data)
        if is_graph(path) and not ink and self.book.exists(ink_of(path)):
            os.remove(self.book.full(ink_of(path)))
        self._note(key, path)
        return True

    def _delete(self, gone: list[str]):
        """What was deleted on another computer goes to the trash: a folder whole, if all that's in it goes."""
        going = set(gone)
        for key in sorted((k for k in gone if k.endswith("/")), key=lambda k: k.count("/")):
            if key in self.did:                         # (with the folder it's in)
                continue
            if key not in self.there:
                self._forget(key)
                continue
            path, inner = self.there[key].path, [k for k in self.there if k != key and k.startswith(key)]
            if not all(k in going for k in inner) or not all(self._as_seen(k) for k in inner if not k.endswith("/")):
                continue
            try:
                if any(not k.endswith("/") for k in inner):
                    self.book.delete(path)
                else:                                   # (nothing is in it but folders)
                    for k in sorted(inner, key=len, reverse=True) + [key]:
                        os.rmdir(self.book.full(self.there[k].path))
            except OSError as e:                        # (something was put in it meanwhile)
                self.out.failed[path] = e.strerror or str(e)
                continue
            for k in [*inner, key]:
                self._forget(k)
            self.out.changed.add(path)
        for key in gone:
            if key in self.did or key.endswith("/"):
                continue
            its = self.there.get(key)
            if its is not None:
                if not self._as_seen(key):
                    continue
                try:
                    self.book.delete(its.path)
                except OSError as e:
                    self.out.failed[its.path] = e.strerror or str(e)
                    continue
                self.out.changed.add(its.path)
            self._forget(key)

    def _forget(self, key: str):
        """Something isn't here any more, as it shouldn't be."""
        self.records[key] = self.wanted[key]
        self.there.pop(key, None)
        self.here.pop(key, None)
        self.did.add(key)


def _listed(folder: str) -> list[str]:
    try:
        return [n for n in os.listdir(folder) if NAME.fullmatch(n)]
    except OSError:
        return []
