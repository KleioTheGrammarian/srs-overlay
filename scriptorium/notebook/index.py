"""What's in your notes, kept in notes.db so that thousands of them can be searched at once: their words, the links
between them, and their #tags. Of a graph it has what's written on it, and the notes that are on it count as links. The
files are the notes; this can always be made again from them, and is if it's lost or broken.

refresh() goes through the folder and reads what's new, in a thread of its own; the window tells it at once about what it
saves, moves and deletes itself. A search takes no notice of accents, capitals and breathings.
"""
from __future__ import annotations

import os
import re
import sqlite3
import threading
from collections import Counter
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from urllib.parse import quote

from scriptorium.lang.greek import ELISION, nfc
from scriptorium.lang.languages import bare
from scriptorium.notebook import graph
from scriptorium.notebook.files import NOTE, Entry, NameProblem, Notebook, Page, inside, is_graph, parent, title
from scriptorium.notebook.markdown import mentions, parse, tags

MADE_BY = 3                                             # goes up when what's kept changes: then it's made again
AT_ONCE, READERS = 100, 8                               # notes read before what they say is put down, and by how many at once
MOST_FOUND = 200                                        # of a search
AROUND = 60                                             # letters of a line shown before and after what's found
LETTERS = re.compile(r"[^\W\d_]")
SCHEMA = """
CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, path TEXT UNIQUE, key TEXT, changed INTEGER, size INTEGER,
  text TEXT, bare TEXT);
CREATE INDEX IF NOT EXISTS notes_key ON notes(key);
CREATE TABLE IF NOT EXISTS links(note INTEGER, target TEXT, key TEXT, wiki INTEGER);
CREATE INDEX IF NOT EXISTS links_key ON links(key);
CREATE INDEX IF NOT EXISTS links_note ON links(note);
CREATE TABLE IF NOT EXISTS tags(note INTEGER, tag TEXT, shown TEXT);
CREATE INDEX IF NOT EXISTS tags_note ON tags(note);
CREATE TABLE IF NOT EXISTS words(word TEXT, note INTEGER, PRIMARY KEY(word, note)) WITHOUT ROWID;
"""
TOKEN = re.compile(r"[^\W\d_]+")
SKIPPED = frozenset(                                      # (in nearly every English note, and none is worth keeping)
    "a an and are as at be but by for from has have he her his i if in is it its no not of on or she so that the their them then "
    "there they this to was we were what when which who will with you your".split()
    ) - {"a", "at", "an", "in", "is", "me", "no", "he"}


@dataclass(frozen=True)
class Found:
    """A note that a search found, or one that links here: the line where, and what in it (its letters from and to)."""
    path: str
    line: str = ""
    marks: list[tuple[int, int]] = field(default_factory=list)
    number: int = -1                                    # the line of the note, from 0; -1 if it's only in its name


def called(path: str) -> str:
    """A path as a link says it: a note's without its .md, a graph's whole."""
    return path[:-len(NOTE)] if path.lower().endswith(NOTE) else path


def key_of(name: str) -> str:
    """What two names have in common if they're one name: capitals, and how accents are stored, don't count."""
    return nfc(name).casefold()


class _Bare(dict):
    """For str.translate: each letter without its accents and capitals. What isn't a letter stays."""

    def __missing__(self, code: int) -> str:
        c = chr(code)
        if c in ELISION:
            out = "'"
        else:
            out = bare(c) or ("" if LETTERS.match(c) or not c.isprintable() and c != "\n" else c)
        self[code] = out
        return out


_BARE = _Bare()


def _last(path: str) -> str:
    """What a note's path and a link to it have in common, whatever folder they say: the key of the name at the end."""
    return key_of(called(path.replace("\\", "/")).rpartition("/")[2])


def plain(text: str) -> str:
    """A text for searching: without accents, breathings and capitals. Its lines stay lines."""
    return nfc(text).translate(_BARE)


def tokens(text: str) -> set[str]:
    """The words in a (plain) text."""
    return {w for w in TOKEN.findall(text) if w not in SKIPPED}


def words_of(line: str) -> str:
    """A line of Markdown as it reads, without the marks, and a row of a table without its lines."""
    out = []
    if line.lstrip().startswith("|"):
        line = "   ".join(cell.strip() for cell in line.strip().strip("|").split("|"))
    for b in parse(line):
        out += ["".join(r.text for r in cell) for row in b.rows for cell in row] or [b.text]
    return " ".join(" ".join(out).split())


def marked(line: str, wanted: Iterable[str]) -> tuple[str, list[tuple[int, int]]]:
    """The part of a line round the first of the (plain) words that are wanted, and where they are in it."""
    line = nfc(line)
    chars, where = [], []
    for i, c in enumerate(line):
        for b in _BARE[ord(c)]:
            chars.append(b)
            where.append(i)
    where.append(len(line))
    text, hits = "".join(chars), []
    for w in wanted:
        at = text.find(w)
        while at >= 0 and w:
            end = where[at + len(w) - 1] + 1
            hits.append((where[at], end))
            at = text.find(w, at + len(w))
    hits.sort()
    a = max(0, hits[0][0] - AROUND) if hits else 0
    if a:
        a = line.find(" ", a) + 1 if 0 <= line.find(" ", a) < hits[0][0] else a
    b = min(len(line), (hits[0][1] if hits else 0) + AROUND + AROUND * (not a))
    if b < len(line):
        b = line.rfind(" ", hits[0][1] if hits else 0, b) if line.rfind(" ", hits[0][1] if hits else 0, b) > 0 else b
    before, after = "… " if a else "", " …" if b < len(line) else ""
    merged: list[tuple[int, int]] = []
    for s, e in hits:
        s, e = s - a + len(before), min(e, b) - a + len(before)
        if e <= s:
            continue
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(e, merged[-1][1]))
        else:
            merged.append((s, e))
    return before + line[a:b] + after, merged


def _normal(path: str) -> str | None:
    """A path with its . and .. followed; None if it leads out of the notes."""
    out: list[str] = []
    for p in path.replace("\\", "/").split("/"):
        if p == "..":
            if not out:
                return None
            out.pop()
        elif p not in ("", "."):
            out.append(p)
    return "/".join(out)


class Index:
    """What's in a Notebook's notes. It can be used from any thread."""

    def __init__(self, path: str, book: Notebook):
        self.path, self.book = path, book
        self._lock = threading.RLock()
        self.db: sqlite3.Connection | None = None
        self._open()

    def _open(self):
        try:
            self._connect()
        except sqlite3.DatabaseError:                   # it's broken, or another version's: made again
            self.close()
            for end in ("", "-wal", "-shm", "-journal"):
                try:
                    os.remove(self.path + end)
                except OSError:
                    pass
            self._connect()

    def _connect(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        made_by = self.db.execute("PRAGMA user_version").fetchone()[0]
        if made_by not in (0, MADE_BY):
            raise sqlite3.DatabaseError("made by another version")
        self.db.executescript("PRAGMA synchronous=OFF;" + SCHEMA + f"PRAGMA user_version={MADE_BY};")
        self.db.execute("SELECT count(*), max(bare) FROM notes").fetchone()

    def close(self) -> None:
        """Let go of the file."""
        with self._lock:
            if self.db is not None:
                self.db.close()
                self.db = None

    def _all(self, sql: str, *args) -> list[tuple]:
        with self._lock:
            return self.db.execute(sql, args).fetchall() if self.db is not None else []

    # ------------------------------------------------------------ keeping it up
    def refresh(self, stop: Callable[[], bool] = lambda: False) -> bool:
        """Read every note that's new or has changed, and forget those that have gone. Whether there were any."""
        there = {e.path: e for e in self.book.walk() if not e.folder}
        had = {path: (changed, size) for path, changed, size in self._all("SELECT path, changed, size FROM notes")}
        new = [e for path, e in there.items() if had.get(path) != e.stamp]
        # (one that was made since walk() looked isn't gone)
        gone = [path for path in had if path not in there and self.book.stamp(path) is None]

        def read(e: Entry) -> tuple | None:
            try:
                return None if stop() else self._about(e.path, self.book.read(e.path))
            except OSError:
                return None
        with ThreadPoolExecutor(READERS) as pool:       # (most of the time goes in the virus scanner, which can do several)
            for i in range(0, len(new), AT_ONCE):
                got = [about for about in pool.map(read, new[i:i + AT_ONCE]) if about is not None]
                with self._lock:
                    if self.db is None or stop():
                        return True
                    with self.db:
                        for about in got:
                            self._put(*about)
        with self._lock:
            if self.db is not None and gone:
                with self.db:
                    for path in gone:
                        self._drop(path)
        return bool(new or gone)

    @staticmethod
    def _about(path: str, page: Page) -> tuple:
        if is_graph(path):
            words, found = graph.about(page.text)
            page = replace(page, text=words)
        else:
            found = [(m.target, int(m.wiki)) for m in mentions(page.text)]
        links = [(target, _last(target), kind) for target, kind in found]
        return path, page, plain(page.text), links, [(key_of(t), t) for t in tags(page.text)]

    def _put(self, path: str, page: Page, text: str, links: list[tuple], its_tags: list[tuple]):
        self._drop(path)
        n = self.db.execute("INSERT INTO notes(path, key, changed, size, text, bare) VALUES(?,?,?,?,?,?)",
                            (path, _last(path), *page.stamp, page.text, text)).lastrowid
        self.db.executemany("INSERT INTO words VALUES(?,?)", [(w, n) for w in sorted(tokens(text))])
        self.db.executemany("INSERT INTO links VALUES(?,?,?,?)", [(n, *link) for link in links])
        self.db.executemany("INSERT INTO tags VALUES(?,?,?)", [(n, *tag) for tag in its_tags])

    def _drop(self, path: str):
        for n, text in self.db.execute("SELECT id, bare FROM notes WHERE path=?", (path,)).fetchall():
            self.db.executemany("DELETE FROM words WHERE word=? AND note=?", [(w, n) for w in tokens(text)])
            for table, col in (("notes", "id"), ("links", "note"), ("tags", "note")):
                self.db.execute(f"DELETE FROM {table} WHERE {col}=?", (n,))

    def put(self, path: str, page: Page) -> None:
        """A note was made or saved here."""
        about = self._about(path, page)
        with self._lock:
            if self.db is not None:
                with self.db:
                    self._put(*about)

    def gone(self, path: str) -> None:
        """A note, or a folder with what's in it, was deleted here."""
        with self._lock:
            if self.db is not None:
                with self.db:
                    for p in self._under(path):
                        self._drop(p)

    def moved(self, old: str, new: str) -> None:
        """A note or a folder was moved or renamed here."""
        with self._lock:
            if self.db is None or old == new:
                return
            with self.db:
                for p in self._under(old):
                    to = new + p[len(old):]
                    self._drop(to)
                    self.db.execute("UPDATE notes SET path=?, key=? WHERE path=?", (to, _last(to), p))

    def _under(self, path: str) -> list[str]:
        return [p for p in self.paths() if inside(p, path)]

    def paths(self) -> list[str]:
        """Every note's path."""
        return [p for p, in self._all("SELECT path FROM notes")]

    # ------------------------------------------------------------ links
    def resolve(self, target: str, at: str = "") -> str | None:
        """The note that a link to `target` in the note `at` leads to, or None if there isn't one. (Or the graph, for one
        that says .canvas.)

        A target can be a path (from the notes' folder, or from the note's own), or only a name: then it's the one in
        the note's own folder, or else the one with the shortest path."""
        wanted = called(target.replace("\\", "/").strip())
        if not wanted.strip("/"):
            return None
        near = parent(at)
        its = [p for p, in self._all("SELECT path FROM notes WHERE key=?", key_of(wanted.rpartition("/")[2]))]
        by = {key_of(called(p)): p for p in its}
        for place in (_normal(wanted) if not wanted.startswith(".") else None, _normal(f"{near}/{wanted}")):
            if place and "/" in wanted and key_of(place) in by:
                return by[key_of(place)]
        if wanted.startswith("."):                      # (from the note's own folder: it's there or nowhere)
            return None
        if "/" in wanted.lstrip("./"):                  # (the end of its path is enough, if there is one like that)
            end = "/" + key_of(wanted.lstrip("./"))
            its = [p for p in its if ("/" + key_of(called(p))).endswith(end)]
        return min(its, key=lambda p: (parent(p) != near, p.count("/"), len(p), p), default=None)

    def backlinks(self, path: str) -> list[Found]:
        """The notes that link to this one, by name, each with the line of its first link; and the graphs that it's on, or that
        have a link to it, without one."""
        out = []
        rows = self._all("SELECT DISTINCT n.path, l.target, l.wiki FROM links l JOIN notes n ON n.id=l.note WHERE l.key=?",
                         _last(path))
        its = {}
        for at, target, kind in rows:
            if at != path and (key_of(target) == key_of(path) if kind == 2 else self.resolve(target, at) == path):
                its.setdefault(at, set()).add(target)
        for at in sorted(its, key=lambda p: (is_graph(p), key_of(title(p)))):
            if is_graph(at):
                out.append(Found(at))
                continue
            text = self.text(at)
            m = next((m for m in mentions(text) if m.target in its[at]), None)
            if m is None:
                continue
            number = text.count("\n", 0, m.start)
            line = words_of(text.split("\n")[number])
            out.append(Found(at, line if len(line) <= 4 * AROUND else line[:4 * AROUND].rsplit(" ", 1)[0] + " …",
                             number=number))
        return out

    def links_between(self) -> list[tuple[str, str]]:
        """Every link that leads from a note or a graph to another: (from which, to which)."""
        its, leads = set(self.paths()), {}
        by_key: dict[str, list[str]] = {}
        for p in its:
            by_key.setdefault(key_of(p), []).append(p)
        out: dict[tuple[str, str], None] = {}
        for at, target, kind in self._all("SELECT n.path, l.target, l.wiki FROM links l JOIN notes n ON n.id=l.note"):
            if kind == 2:
                to = target if target in its else next(iter(by_key.get(key_of(target), ())), None)
            else:
                key = target, parent(at)
                if key not in leads:
                    leads[key] = self.resolve(target, at)
                to = leads[key]
            if to is not None and to != at:
                out[at, to] = None
        return list(out)

    def with_any(self, words: Iterable[str]) -> list[str]:
        """The notes with one of these (plain) words in them, those changed last first."""
        its, found = [w for w in words if w], {}
        for i in range(0, len(its), 500):
            some = its[i:i + 500]
            found |= dict(self._all("SELECT DISTINCT n.path, n.changed FROM words w JOIN notes n ON n.id=w.note WHERE w.word IN "
                                    f"({','.join('?' * len(some))})", *some))
        return sorted(found, key=lambda p: (-found[p], p))

    def tagged(self) -> list[tuple[str, str]]:
        """Which note has which #tag: (its path, "#tag"), each tag as it's mostly written."""
        rows = self._all("SELECT n.path, t.tag, t.shown FROM tags t JOIN notes n ON n.id=t.note")
        shown: dict[str, Counter] = {}
        for _, key, said in rows:
            shown.setdefault(key, Counter())[said] += 1
        return list(dict.fromkeys((path, "#" + shown[key].most_common(1)[0][0]) for path, key, _ in rows))

    def text(self, path: str) -> str:
        """A note's text as it was last read or saved; of a graph, what's written on it."""
        return next((t for t, in self._all("SELECT text FROM notes WHERE path=?", path)), "")

    def leading_to(self, path: str, name: str = "") -> dict[str, dict[str, str]]:
        """{a note: {what a link in it says: the note it leads to}}, for every link that moving `path`, or calling it
        `name` (with its ending), could break: those to a note of its name or in it, those to a note of its new name (which
        it might take over), and those of the notes that are in it themselves."""
        its = self._under(path)
        rows = self._all("SELECT n.path, l.target FROM links l JOIN notes n ON n.id=l.note WHERE l.key=?", _last(name))
        for i in range(0, len(its), 500):
            some = its[i:i + 500]
            rows += self._all("SELECT n.path, l.target FROM links l JOIN notes n ON n.id=l.note WHERE l.key IN "
                              f"({','.join('?' * len(some))})", *(_last(p) for p in some))
            rows += self._all("SELECT n.path, l.target FROM links l JOIN notes n ON n.id=l.note WHERE n.path IN "
                              f"({','.join('?' * len(some))})", *some)
        out: dict[str, dict[str, str]] = {}
        for at, target in set(rows):
            to = self.resolve(target, at)
            if to is not None:
                out.setdefault(at, {})[target] = to
        return out

    def relink(self, led: dict[str, dict[str, str]], old: str, new: str) -> dict[str, str]:
        """After `old` became `new` (and moved() was told): {a note or a graph: its file's new text}, for each whose links
        don't lead where they did. `led` is what leading_to(old) said before."""
        def now(path: str) -> str:
            return new + path[len(old):] if inside(path, old) else path
        out = {}
        for note, targets in led.items():
            at = now(note)

            def change(target: str, kind: int, at=at, targets=targets) -> str | None:
                """What a link should say, if it isn't right."""
                to = now(targets[target]) if target in targets else None
                if to is None:
                    return None
                if kind == 2:
                    return to if to != target else None
                right = self.resolve(target, at) == to and (kind == 1 or self._is_path(target, at, to))
                return None if right else self.link_to(to, at, kind == 1)
            if is_graph(at):
                try:
                    text = self.book.read(at).text
                    changed = graph.relinked(text, change)
                except (OSError, NameProblem, graph.NotAGraph):
                    continue
                if graph.links(changed) != graph.links(text):
                    out[at] = changed
                continue
            text, end, parts = self.text(at), 0, []
            for m in mentions(text):
                to = change(m.target, int(m.wiki))
                if to is None:
                    continue
                parts += [text[end:m.start], to]
                end = m.end
            if parts:
                out[at] = "".join(parts) + text[end:]
        return out

    @staticmethod
    def _is_path(target: str, at: str, to: str) -> bool:
        """Whether a [link](like this) in the note `at` is the path to `to`. (By its name alone it's found here, but not by
        other programs.)"""
        return any(place and key_of(place) in (key_of(to), key_of(called(to)))
                   for place in (_normal(target), _normal(f"{parent(at)}/{target}")))

    def link_to(self, path: str, at: str = "", wiki: bool = True) -> str:
        """What to write in the note `at` for a link that leads to a note: its name, or its path if there's another of
        that name (with a / before it if it's in no folder, as its path is only its name too)."""
        if not wiki:
            here, there = parent(at).split("/") if parent(at) else [], path.split("/")
            n = 0
            while n < min(len(here), len(there) - 1) and here[n] == there[n]:
                n += 1
            way = "/".join([".."] * (len(here) - n) + there[n:])
            return quote(way if self.resolve(way, at) == path else "./" + way, safe="/")
        name = called(path.rpartition("/")[2])
        return name if self.resolve(name, at) == path else "/" * ("/" not in path) + called(path)

    # ------------------------------------------------------------ finding
    def tags(self) -> list[tuple[str, int]]:
        """Every #tag, as it's mostly written, and how many notes have it; by name. A tag in another (homer/iliad) counts
        for that one too."""
        shown: dict[str, Counter] = {}
        notes: dict[str, set[int]] = {}
        for n, tag in self._all("SELECT note, shown FROM tags"):
            parts = tag.split("/")
            for i in range(1, len(parts) + 1):
                its = "/".join(parts[:i])
                shown.setdefault(key_of(its), Counter())[its] += 1
                notes.setdefault(key_of(its), set()).add(n)
        return [(shown[k].most_common(1)[0][0], len(notes[k])) for k in sorted(notes, key=lambda k: (plain(k), k))]

    def search(self, query: str) -> list[Found]:
        """The notes with every word of the query in them or in their names, wherever in a word it is: those with them
        in the name first, then the last changed. "A few words" between quotation marks are looked for as they are, and
        #tag finds the notes that have it."""
        with_tags = [key_of(t) for t in re.findall(r"(?:^|(?<=\s))#([\w/-]+)", query)]
        query = re.sub(r"(?:^|(?<=\s))#[\w/-]*", " ", query)
        wanted = [w for w in (" ".join(plain(a or b).split()) for a, b in re.findall(r'"([^"]*)"?|([^\s"]+)', query)) if w]
        if not wanted and not with_tags:
            return []
        sql, args = "SELECT path, key, bare, text FROM notes WHERE 1", []
        for t in with_tags:
            sql += " AND id IN (SELECT note FROM tags WHERE tag=? OR substr(tag, 1, ?)=?)"
            args += [t, len(t) + 1, t + "/"]
        names = {p: plain(title(p)) for p in self.paths()} if wanted else {}
        for w in wanted:
            named = [p for p, name in names.items() if w in name]
            its = ",".join("?" * len(named[:900]))
            sql += f" AND (instr(bare, ?) OR path IN ({its}))"
            args += [w, *named[:900]]
        out = []
        with self._lock:
            if self.db is None:
                return []
            found = self.db.execute(sql + " ORDER BY changed DESC", args)
            for path, _, text, source in found:
                in_name = bool(wanted) and all(w in names.get(path, "") for w in wanted)
                out.append((not in_name, path, text, source))
                if len(out) >= 10 * MOST_FOUND:
                    break
        out.sort(key=lambda x: x[0])                    # (it keeps their order otherwise)
        return [self._shown(path, text, source, wanted) for _, path, text, source in out[:MOST_FOUND]]

    @staticmethod
    def _shown(path: str, text: str, source: str, wanted: list[str]) -> Found:
        """What to show of a note that was found: the line with the most of the words."""
        places = [at for w in wanted if (at := text.find(w)) >= 0]
        if not places:
            line = next((s for s in source.split("\n") if s.strip() and s.strip() != "---"), "")
            return Found(path, marked(words_of(line[:1000]), wanted)[0])
        lines = text.split("\n")
        numbers = {text.count("\n", 0, at) for at in places}
        number = max(numbers, key=lambda n: (sum(w in lines[n] for w in wanted), -n))
        line, marks = marked(words_of(source.split("\n")[number][:20000]), wanted)
        return Found(path, line, marks, number)
