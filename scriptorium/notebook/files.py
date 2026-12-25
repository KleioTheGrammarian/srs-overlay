"""Your notes as files: Markdown (.md) in ordinary folders, so any other program can open them too, and among them your
graphs (.canvas, notebook/graph.py), which are looked after in the same way. A graph's handwriting is in a file beside it
(Map.ink by Map.canvas), which goes wherever the graph does.

A Notebook looks after one folder and everything in it. A note is called by its path from there, with / between the
folders ("Homer/Iliad 1.md"); "" is the folder itself. Names that begin with a dot are left alone and never listed:
they're other programs' (Obsidian's .obsidian), or the trash (.trash).

Nothing is ever written over that hasn't been read: if another program changed a note while it was open here, save()
keeps the other version beside it. A note is written under another name first and put in place when it's all there, so
being stopped halfway leaves the one from before. Deleting puts things in the trash, which only empty_trash() empties.
"""
from __future__ import annotations

import os
import re
import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass

from scriptorium.lang.greek import nfc
from scriptorium.texts.shelf import natural_key

NOTE, GRAPH, INK = ".md", ".canvas", ".ink"
TRASH = ".trash"
MOST_NAME = 120                                         # letters in a name
MOST_READ = 8 * 1024 * 1024                             # a file larger than this isn't a note anyone wrote
FORBIDDEN = '\\/:*?"<>|'                                # what Windows doesn't allow in a name
IN_LINKS = "[]#^"                                       # what a [[link]] couldn't be made to
RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)       # Windows' own names
BINNED = re.compile(r"(\d{8}-\d{6})(?:-\d+)?\.(\d+)")   # a folder of the trash: when, and how many names the path has
STAMP = "%Y%m%d-%H%M%S"
PART = ".scriptorium-part"                              # a note being written, until it's all there
TRIES, WAIT = 6, 0.05                                   # a file another program has open for a moment is tried again


class NameProblem(ValueError):
    """A name a note or folder can't have; its text says why."""


@dataclass(frozen=True)
class Entry:
    """A note, a graph or a folder."""
    path: str
    folder: bool
    stamp: tuple[int, int] = (0, 0)                     # when it was changed (in ns), and its size

    @property
    def name(self) -> str:
        """What it's called, a note without its .md."""
        return title(self.path) if not self.folder else self.path.rpartition("/")[2]

    @property
    def graph(self) -> bool:
        """Whether it's a graph."""
        return not self.folder and is_graph(self.path)


@dataclass(frozen=True)
class Page:
    """A note as it was read or saved: its text, with \\n at the end of each line whatever the file has."""
    text: str
    stamp: tuple[int, int]
    ending: str = "\n"
    mark: bool = False                                  # does the file begin with a byte order mark?
    sound: bool = True                                  # False: it isn't text in UTF-8, so it's only for reading


@dataclass(frozen=True)
class Saved:
    """What came of saving: the note as it is now, and where the other version went if there was one."""
    page: Page
    other: str = ""


@dataclass(frozen=True)
class Binned:
    """Something in the trash."""
    id: str                                             # its folder in the trash
    path: str                                           # where it was
    folder: bool
    when: float


def ending(path: str) -> str:
    """What a note's or a graph's file name ends in, .md or .canvas; "" for anything else, such as a folder."""
    return next((path[-len(end):] for end in (NOTE, GRAPH) if path.lower().endswith(end)), "")


def is_graph(path: str) -> bool:
    """Whether a path is a graph's."""
    return path.lower().endswith(GRAPH)


def ink_of(path: str) -> str:
    """Where a graph's handwriting is: beside it."""
    return path[:-len(GRAPH)] + INK


def title(path: str) -> str:
    """The name of a note or a graph, without its folders and its ending: "Homer/Iliad 1.md" is "Iliad 1"."""
    name = path.rpartition("/")[2]
    return name[:len(name) - len(ending(name))]


def parent(path: str) -> str:
    """The folder something is in ("" at the top)."""
    return path.rpartition("/")[0]


def join(folder: str, name: str) -> str:
    """The path of a name in a folder."""
    return f"{folder}/{name}" if folder else name


def inside(path: str, folder: str) -> bool:
    """Whether a path is that folder, or somewhere in it."""
    return not folder or path == folder or path.startswith(folder + "/")


def same_name(a: str, b: str) -> bool:
    """Whether two names would be one file on some computer: capitals and how accents are stored don't count."""
    return nfc(a).casefold() == nfc(b).casefold()


def clean_name(name: str) -> str:
    """A name as typed, made ready for a note or a folder. NameProblem if there can't be one called that."""
    name = nfc(re.sub(r"\s+", " ", name)).strip()
    if not name:
        raise NameProblem("It needs a name.")
    bad = sorted({c for c in name if c in FORBIDDEN + IN_LINKS or ord(c) < 32})
    if bad:
        raise NameProblem(f"A name can't have {' '.join(bad)} in it.")
    if name.startswith("."):
        raise NameProblem("A name can't begin with a dot.")
    if name.endswith("."):
        raise NameProblem("A name can't end with a dot.")
    if RESERVED.fullmatch(name):
        raise NameProblem(f"Windows keeps the name {name} for itself.")
    if len(name) > MOST_NAME:
        raise NameProblem(f"A name can be at most {MOST_NAME} letters long.")
    return name


def _patiently(do: Callable, *args):
    """Do something with a file, trying again for a moment if another program (a virus scanner, OneDrive) has it."""
    for left in range(TRIES - 1, -1, -1):
        try:
            return do(*args)
        except PermissionError:
            if not left:
                raise
            time.sleep(WAIT)


class Notebook:
    """The folder your notes are in. It's made when the first thing is put in it."""

    def __init__(self, folder: str):
        self.folder = os.path.abspath(folder)

    def full(self, path: str) -> str:
        """Where something is on this computer. A path can't lead out of the folder."""
        parts = path.split("/") if path else []
        if any(p in ("", ".", "..") or "\\" in p or ":" in p or "\0" in p for p in parts):
            raise NameProblem(f"That isn't a place in your notes: {path}")
        return os.path.join(self.folder, *parts)

    def exists(self, path: str) -> bool:
        """Whether there's a note or folder there."""
        return os.path.lexists(self.full(path))

    def is_folder(self, path: str) -> bool:
        """Whether that's a folder."""
        return os.path.isdir(self.full(path))

    def walk(self) -> list[Entry]:
        """Every folder, note and graph: in each folder its folders first, then what's in it, each by name."""
        out: list[Entry] = []

        def look(folder: str, where: str):
            try:
                with os.scandir(where) as found:
                    its = [e for e in found if not e.name.startswith(".")]
            except OSError:                             # gone meanwhile, or not ours to read
                return
            folders = [e for e in its if e.is_dir(follow_symlinks=False)]
            for e in sorted(folders, key=lambda e: natural_key(e.name)):
                path = join(folder, e.name)
                out.append(Entry(path, True))
                look(path, e.path)
            for e in sorted((e for e in its if ending(e.name)), key=lambda e: (natural_key(title(e.name)), is_graph(e.name))):
                try:
                    if e.is_file():
                        st = e.stat()
                        out.append(Entry(join(folder, e.name), False, (st.st_mtime_ns, st.st_size)))
                except OSError:
                    continue
        look("", self.folder)
        return out

    def other_files(self) -> dict[str, str]:
        """{the name of a file that's no note and no graph, whatever its capitals: its path}: the pictures, mostly."""
        out: dict[str, str] = {}
        for where, inner, names in os.walk(self.folder):
            inner[:] = [n for n in inner if not n.startswith(".")]
            for n in names:
                if not ending(n) and not n.startswith(".") and not n.lower().endswith(INK):
                    out.setdefault(n.casefold(), os.path.relpath(os.path.join(where, n), self.folder).replace(os.sep, "/"))
        return out

    def beside(self, target: str, at: str, others: dict[str, str]) -> str | None:
        """The path of a picture, or another file that's no note, that the note `at` calls `target`: beside the note, from the
        top, or anywhere by its name (`others` is what other_files() gave)."""
        if "://" in target or ending(target):
            return None
        for place in (join(parent(at), target), target):
            try:
                if os.path.isfile(self.full(place)):
                    return place
            except NameProblem:
                continue
        return others.get(target.replace("\\", "/").rpartition("/")[2].casefold())

    # ------------------------------------------------------------ reading and writing
    def stamp(self, path: str) -> tuple[int, int] | None:
        """When a note was last changed, and its size; None if it isn't there."""
        try:
            st = os.stat(self.full(path))
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size

    def read(self, path: str) -> Page:
        """A note's text. OSError if it can't be read."""
        full = self.full(path)
        with open(full, "rb") as f:
            st = os.fstat(f.fileno())
            data = f.read(MOST_READ + 1)
        sound = len(data) <= MOST_READ
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text, sound = data.decode("utf-8", "replace"), False
        if "\0" in text:
            text, sound = text.replace("\0", "\ufffd"), False
        mark = text.startswith("\ufeff")
        ending = "\r\n" if "\r\n" in text else "\n"
        return Page(text[mark:].replace("\r\n", "\n").replace("\r", "\n"), (st.st_mtime_ns, st.st_size), ending, mark,
                    sound)

    def save(self, path: str, text: str, had: Page | None = None) -> Saved:
        """Write a note, or make one if it isn't there. `had` is the note as it was last read or saved: if the file
        isn't that any more, somebody else changed it, and what they wrote is kept in a note beside this one."""
        if had is not None and not had.sound:
            raise NameProblem("This file isn't text that can be edited here.")
        other = ""
        if self.stamp(path) not in (None, had.stamp if had is not None else ()):
            there = self.read(path)
            if (had is None or there.text != had.text) and there.text != text:
                other = self._set_aside(path)
        ending, mark = (had.ending, had.mark) if had is not None else ("\n", False)
        self.write(path, (("\ufeff" if mark else "") + text.replace("\n", ending)).encode("utf-8", "replace"))
        return Saved(Page(text, self.stamp(path) or (0, 0), ending, mark), other)

    def write(self, path: str, data: bytes) -> None:
        """Write a file, whatever is there, so that it's never there half."""
        full = self.full(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        part = os.path.join(os.path.dirname(full), f".{os.path.basename(full)[:80]}{PART}")
        try:
            with open(part, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            _patiently(os.replace, part, full)
        except OSError:
            try:
                os.remove(part)
            except OSError:
                pass
            raise

    def tidy(self, older: float = 86400.0) -> None:
        """Delete what's left of saves that were cut short, a day old or more. The notes themselves are as they were before."""
        for where, inner, names in os.walk(self.folder):
            inner[:] = [n for n in inner if not n.startswith(".")]
            for n in names:
                full = os.path.join(where, n)
                try:
                    if n.startswith(".") and n.endswith(PART) and time.time() - os.path.getmtime(full) > older:
                        os.remove(full)
                except OSError:
                    continue

    def read_ink(self, path: str) -> Page | None:
        """A graph's handwriting, or None if it has none. OSError if it can't be read."""
        try:
            return self.read(ink_of(path))
        except FileNotFoundError:
            return None

    def save_graph(self, path: str, text: str, had: Page | None, ink: str, had_ink: Page | None) -> tuple[Saved, Page | None]:
        """Write a graph, and its handwriting if that's different, the handwriting first, so that being stopped between
        the two can't lose any. (What came of it, the handwriting as it is now.) If somebody else changed either, what
        they wrote is kept beside it, both files."""
        its, now = ink_of(path), self.stamp(ink_of(path))
        other = ""
        if self.stamp(path) not in (None, had.stamp if had is not None else ()) or now != (had_ink.stamp if had_ink else None):
            there, there_ink = (self.read(path) if self.exists(path) else None), self.read_ink(path)
            same = there is None or (had is not None and there.text == had.text) or there.text == text
            old_ink, new_ink = had_ink.text if had_ink else "", there_ink.text if there_ink else ""
            if not (same and new_ink in (old_ink, ink)) and there is not None:
                other = self._set_aside(path)
            had = there                                 # (it's kept: ours goes in its place)
            had_ink = there_ink
        if ink and (had_ink is None or had_ink.text != ink):
            had_ink = self.save(its, ink, had_ink).page
        saved = self.save(path, text, had)
        if not ink and had_ink is not None:             # it has all been rubbed out
            _patiently(os.remove, self.full(its))
            had_ink = None
        return Saved(saved.page, other or saved.other), had_ink

    def _set_aside(self, path: str) -> str:
        """Copy the file that's there to a name of its own, and with a graph its handwriting. Its path."""
        name = path.rpartition("/")[2]
        end = ending(path) or os.path.splitext(name)[1]         # (a script's too)
        to = self.free(parent(path), f"{name[:len(name) - len(end)]} (changed elsewhere {time.strftime('%Y-%m-%d %H.%M')}){end}")
        shutil.copy2(self.full(path), self.full(to))
        if is_graph(path) and self.exists(ink_of(path)):
            shutil.copy2(self.full(ink_of(path)), self.full(ink_of(to)))
        return to

    def move_to(self, path: str, to: str) -> None:
        """Move a file or a folder to another path, where there's nothing, and with a graph its handwriting."""
        os.makedirs(os.path.dirname(self.full(to)), exist_ok=True)
        _patiently(os.rename, self.full(path), self.full(to))
        if is_graph(path) and self.exists(ink_of(path)):
            _patiently(os.rename, self.full(ink_of(path)), self.full(ink_of(to)))

    # ------------------------------------------------------------ making, renaming, moving
    def _names(self, folder: str) -> list[str]:
        try:
            return os.listdir(self.full(folder))
        except OSError:
            return []

    def taken(self, path: str) -> bool:
        """Whether there's something of that name in that folder, however its capitals are written."""
        name = path.rpartition("/")[2]
        return any(same_name(n, name) for n in self._names(parent(path)))

    def free(self, folder: str, name: str) -> str:
        """The path for something new of that name in a folder: with a number after it if there is one already."""
        there = {nfc(n).casefold() for n in self._names(folder)}
        ext = ending(name)
        stem = name[:len(name) - len(ext)]
        n, got = 1, name
        while nfc(got).casefold() in there or is_graph(got) and nfc(ink_of(got)).casefold() in there:
            n += 1
            got = f"{stem} {n}{ext}"
        return join(folder, got)

    def new_note(self, folder: str = "", name: str = "Untitled", text: str = "", kind: str = NOTE) -> str:
        """Make a note, or a GRAPH, and return its path. It gets a number if there's one of that name."""
        path = self.free(folder, clean_name(name) + kind)
        os.makedirs(self.full(folder), exist_ok=True)
        with open(self.full(path), "xb") as f:
            f.write(text.encode("utf-8"))
        return path

    def new_folder(self, folder: str = "", name: str = "New folder") -> str:
        """Make a folder, and return its path. It gets a number if there's one of that name."""
        path = self.free(folder, clean_name(name))
        os.makedirs(self.full(path))
        return path

    def rename(self, path: str, name: str) -> str:
        """Give a note, a graph or a folder another name; its new path. NameProblem if that name is taken, or can't be
        one."""
        name = clean_name(name)
        if not self.is_folder(path):
            name += ending(path)
        to = join(parent(path), name)
        if to == path:
            return path
        if self.taken(to) and not same_name(path, to):      # (Iliad to iliad is the same file)
            raise NameProblem(f"There's already something called {title(to)} there.")
        self.move_to(path, to)
        return to

    def move(self, path: str, folder: str) -> str:
        """Put a note or folder in another folder; its new path. It gets a number if the name is taken there."""
        if parent(path) == folder:
            return path
        if self.is_folder(path) and inside(folder, path):
            raise NameProblem("A folder can't go inside itself.")
        to = self.free(folder, path.rpartition("/")[2])
        self.move_to(path, to)
        return to

    def add_file(self, folder: str, name: str, data: bytes) -> str:
        """Put another file among the notes, such as a picture; its path. It gets a number if the name is taken."""
        stem, ext = os.path.splitext(name)
        there = {nfc(n).casefold() for n in self._names(folder)}
        n, got = 1, name
        while nfc(got).casefold() in there:
            n += 1
            got = f"{stem} {n}{ext}"
        path = join(folder, got)
        os.makedirs(self.full(folder), exist_ok=True)
        with open(self.full(path), "xb") as f:
            f.write(data)
        return path

    # ------------------------------------------------------------ the trash
    def delete(self, path: str, now: float | None = None) -> str:
        """Put a note or folder in the trash. Its id there, for restore()."""
        stamp = time.strftime(STAMP, time.localtime(now or time.time()))
        depth, n = path.count("/") + 1, 1
        bin_id = f"{stamp}.{depth}"
        while os.path.lexists(os.path.join(self.folder, TRASH, bin_id)):
            n += 1
            bin_id = f"{stamp}-{n}.{depth}"
        to = os.path.join(self.folder, TRASH, bin_id, *path.split("/"))
        source, its = self.full(path), self.full(ink_of(path)) if is_graph(path) else ""
        os.makedirs(os.path.dirname(to))
        _patiently(os.rename, source, to)
        if its and os.path.isfile(its):
            _patiently(os.rename, its, ink_of(to))
        return bin_id

    def trashed(self) -> list[Binned]:
        """What's in the trash, the latest first."""
        out = []
        bin_ = os.path.join(self.folder, TRASH)
        try:
            names = os.listdir(bin_)
        except OSError:
            return []
        for name in names:
            m = BINNED.fullmatch(name)
            if not m:                                   # put there by another program (Obsidian uses this folder too)
                full = os.path.join(bin_, name)
                try:
                    out.append(Binned(name, name, os.path.isdir(full), os.path.getmtime(full)))
                except OSError:
                    pass
                continue
            path, full = "", os.path.join(bin_, name)
            for _ in range(int(m[2])):
                its = os.listdir(full) if os.path.isdir(full) else []
                if len(its) == 2:                       # a graph and its handwriting
                    its = [n for n in its if is_graph(n) and ink_of(n) in its]
                if len(its) != 1:
                    path = ""
                    break
                path, full = join(path, its[0]), os.path.join(full, its[0])
            if path:
                try:
                    when = time.mktime(time.strptime(m[1], STAMP))
                except (ValueError, OverflowError):
                    when = 0.0
                out.append(Binned(name, path, os.path.isdir(full), when))
        return sorted(out, key=lambda b: (-b.when, b.path))

    def restore(self, bin_id: str) -> str:
        """Put something back from the trash where it was; its path, with a number if its name is taken by now."""
        its = next(b for b in self.trashed() if b.id == bin_id)
        whole = os.path.join(self.folder, TRASH, bin_id)
        source = os.path.join(whole, *its.path.split("/")) if BINNED.fullmatch(bin_id) else whole
        folder = parent(its.path)
        at = folder
        while at:                                       # (a note may have taken a folder's name since)
            if self.exists(at) and not self.is_folder(at):
                folder = ""
                break
            at = parent(at)
        to = self.free(folder, its.path.rpartition("/")[2])
        os.makedirs(self.full(folder), exist_ok=True)
        _patiently(os.rename, source, self.full(to))
        if is_graph(its.path) and os.path.isfile(ink_of(source)):
            _patiently(os.rename, ink_of(source), self.full(ink_of(to)))
        if source != whole:
            shutil.rmtree(whole, ignore_errors=True)    # (only empty folders are left in it)
        return to

    def empty_trash(self) -> None:
        """Delete everything in the trash for good."""
        bin_ = os.path.join(self.folder, TRASH)
        for name in os.listdir(bin_) if os.path.isdir(bin_) else ():
            full = os.path.join(bin_, name)
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full)
            else:
                os.remove(full)
