"""The list of digitized manuscripts of the library's texts (manuscripts.json in
resources/manuscripts; the README there has its format): which manuscripts each text has, and how much of
the text the best of them holds, for the Manuscript column of Import texts.

The list comes with the program. The manuscripts' pictures don't: the libraries that
hold them serve them. A text the list doesn't name hasn't been looked into yet (a blank
cell); one listed with no manuscripts was looked into, and none is digitized (None)."""
from __future__ import annotations

import json
import os

from scriptorium import paths

LIST = os.path.join(paths.RESOURCES, "manuscripts", "manuscripts.json")
MARKS = "marks"             # beside the list: marks from projects that place a text page by page
COVERS = ("full", "partial", "fragments")       # how much of the text a manuscript holds
RANK = {"full": 3, "partial": 2, "fragments": 1, "none": 0}
LABELS = {"full": "Full", "partial": "Partial", "fragments": "Fragments", "none": "None"}


def usable(m) -> bool:
    """An entry the app can use: a manifest to open, and how much of the text it holds."""
    return (isinstance(m, dict) and isinstance(m.get("manifest"), str)
            and m["manifest"].startswith("https://") and m.get("covers") in COVERS)


class Manuscripts:
    """The list, read again whenever the file changes."""

    def __init__(self, path: str = LIST):
        self.path = path
        self.marks_dir = os.path.join(os.path.dirname(path), MARKS)
        self.error = ""                 # why the list couldn't be read, if it couldn't
        self._stamp: tuple | None = None
        self._texts: dict[str, dict] = {}
        self._marks: dict[tuple[str, str], dict] = {}      # (urn, manifest) -> its marks file

    def _texts_now(self) -> dict[str, dict]:
        try:
            st = os.stat(self.path)
            stamp = (st.st_mtime_ns, st.st_size)
        except OSError:
            stamp = None
        if stamp is not None:
            try:
                for name in sorted(os.listdir(self.marks_dir)):
                    st = os.stat(os.path.join(self.marks_dir, name))
                    stamp += (name, st.st_mtime_ns, st.st_size)
            except OSError:
                pass
        if stamp != self._stamp:
            self._stamp, self._texts, self._marks, self.error = stamp, {}, {}, ""
            if stamp is not None:
                self._read()
                self._read_marks()
        return self._texts

    def _read_marks(self):
        """The marks files (resources/manuscripts/marks/*.json; the README there has their format).
        One that can't be read is left out: the manuscript is then placed as if it weren't there."""
        try:
            names = sorted(n for n in os.listdir(self.marks_dir) if n.endswith(".json"))
        except OSError:
            return
        for name in names:
            try:
                with open(os.path.join(self.marks_dir, name), encoding="utf-8") as f:
                    d = json.load(f)
            except (OSError, ValueError):
                continue
            if (isinstance(d, dict) and d.get("version") == 1 and isinstance(d.get("urn"), str)
                    and isinstance(d.get("manifest"), str) and isinstance(d.get("marks"), list)):
                self._marks[(d["urn"], d["manifest"])] = d

    def _read(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            self.error = f"{os.path.basename(self.path)} can't be read: {e}"
            return
        if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("texts"), list):
            self.error = f"{os.path.basename(self.path)} isn't a version 1 manuscript list"
            return
        for t in data["texts"]:
            if isinstance(t, dict) and isinstance(t.get("urn"), str) and isinstance(t.get("manuscripts"), list):
                self._texts[t["urn"]] = t

    def __len__(self) -> int:
        return len(self._texts_now())

    def marked(self) -> int:
        """How many manuscripts have a marks file."""
        self._texts_now()
        return len(self._marks)

    def of(self, urn: str) -> list[dict]:
        """A text's manuscripts the app can open, in the list's order. One with a marks file
        has the file's marks ("project_marks"), its page order ("pages"), whether its marks
        are "complete", and where they come from ("marks_source")."""
        t = self._texts_now().get(urn)
        out = []
        for m in (t["manuscripts"] if t else []):
            if not usable(m):
                continue
            f = self._marks.get((urn, m["manifest"]))
            if f is not None:
                m = {**m, "project_marks": f["marks"], "pages": f.get("pages") or [],
                     "marks_complete": f.get("complete") is True,
                     "marks_source": {k: str(f.get(k, "")) for k in ("source", "url", "licence")}}
            out.append(m)
        return out

    def coverage(self, urn: str) -> str | None:
        """"full", "partial" or "fragments" (the best of its manuscripts), "none" (looked
        into, none digitized), or None (not looked into yet, or only unusable entries)."""
        t = self._texts_now().get(urn)
        if t is None:
            return None
        if not t["manuscripts"]:
            return "none"
        mss = self.of(urn)
        return max((m["covers"] for m in mss), key=RANK.__getitem__) if mss else None

    def label(self, urn: str) -> str:
        """What the Library page's manuscripts column says for a text (see LABELS), or nothing if it hasn't
        been looked into."""
        return LABELS.get(self.coverage(urn) or "", "")

    def rank(self, urn: str) -> int:
        """For sorting: Full 3 … None 0, and -1 for texts not looked into yet."""
        return RANK.get(self.coverage(urn) or "", -1)


_shared: Manuscripts | None = None


def shared() -> Manuscripts:
    """The program's copy of the list."""
    global _shared
    if _shared is None:
        _shared = Manuscripts()
    return _shared


# ---------------------------------------------------------------- where the text is in a manuscript

def text_places(passages, sections) -> tuple[list[int], list[str], dict[str, int], int]:
    """How far into the text (in letters) each passage starts; the text's sections in order
    and where each starts; and the text's length. Headings and speakers' names don't count.
    `passages` and `sections` as the library gives them (Library.passages, .sections)."""
    starts: list[int] = []
    order: list[str] = []
    at: dict[str, int] = {}
    pos = 0
    for seq, cite, kind, text, *_ in passages:
        starts.append(pos)
        if kind not in ("p", "l"):
            continue
        here = [(0, cite)] + [(o, ".".join((cite.split(".") if cite else [])[:-1] + [n]))
                              for o, n in sections.get(seq, ())]
        for off, sec in here:
            if sec and sec not in at:
                at[sec] = pos + off
                order.append(sec)
        pos += len(text)
    return starts, order, at, pos


class Placement:
    """Where a text is in one manuscript, page by page. Positions are letters into the text
    (text_places); pages are places in the manifest's list of pages.

    A mark says a page starts at a section (the first that begins on that page): yours
    first, newest first, then the list's. Between marks on pages next to each other, a
    place is exact; so is anywhere after the first mark when the marks are complete
    (every page where a section starts has one: a project placed the whole text).
    Anywhere else it's a guess, in proportion between the marks and where the list says
    the text starts and ends ("full" and "partial" manuscripts: in fragments, where a page
    falls can't be guessed). A mark that disagrees with ones before it (a later section on
    an earlier page) isn't used."""

    def __init__(self, entry: dict, manifest, at: dict[str, int], total: int,
                 own: list[tuple[str, str]] = ()):
        self.n = len(manifest.pages)
        self.marks: dict[int, tuple[str, str]] = {}  # page -> (section, "yours" | "list" | "project")
        for who, key in (("project", "project_marks"), ("list", "marks")):     # the list's over a project's
            for m in entry.get(key) or []:
                if isinstance(m, list) and len(m) == 2 and isinstance(m[0], str) and m[1] in at:
                    i = (manifest.index_of(m[0]) if m[0].startswith(("https://", "http://"))
                         else manifest.find(m[0])[0])
                    if i is not None:
                        self.marks[i] = (m[1], who)
        newest = []
        for canvas, sec in own:                             # oldest first
            i = manifest.index_of(canvas)
            if sec not in at:       # a whole chapter (5), in a text that has been read again and has its sections (5.1)
                sec = next((x for x in at if x.startswith(sec + ".")), sec)
            if i is not None and sec in at:
                self.marks[i] = (sec, "yours")
                newest.insert(0, i)
        order = list(dict.fromkeys(newest + [i for i, (_, who) in self.marks.items() if who == "list"]
                                   + [i for i, (_, who) in self.marks.items() if who == "project"]))
        wanted = [(at[self.marks[i][0]], float(i), True) for i in order]
        rng = entry.get("range")
        if entry.get("covers") in ("full", "partial") and isinstance(rng, list) and len(rng) == 2:
            a, b = (manifest.find(x)[0] if isinstance(x, str) else None for x in rng)
            if a is not None and b is not None and a <= b:
                wanted += [(0, float(a), False), (total, float(b + 1), False)]
        self.anchors: list[tuple[int, float, bool]] = []    # (position, page, a mark?), in order
        self.ignored: set[int] = set()                      # pages whose mark isn't used
        for pos, x, mark in wanted:
            if all(not (p == pos or (p < pos and px > x) or (p > pos and px < x)) for p, px, _ in self.anchors):
                self.anchors.append((pos, x, mark))
                self.anchors.sort()
            elif mark:
                self.ignored.add(int(x))
        # every page where a section starts is marked (a project that placed the whole text):
        # then between two marks is on the first one's page, and so is all after the last
        self.complete = bool(entry.get("marks_complete")) and not any(
            self.marks[i][1] != "yours" for i in self.ignored)

    def _slope(self) -> float | None:
        """Pages for each letter, over all the anchors."""
        A = self.anchors
        if len(A) < 2 or A[-1][1] == A[0][1]:
            return None
        return (A[-1][1] - A[0][1]) / (A[-1][0] - A[0][0])

    def page_of(self, pos: int) -> tuple[int, bool] | None:
        """The page a place in the text is on, and whether that's known (or a guess);
        None when there's nothing to go by."""
        marks = [(p, x) for p, x, m in self.anchors if m]
        before = [(p, x) for p, x in marks if p <= pos]
        after = [(p, x) for p, x in marks if p > pos]
        if before and (before[-1][0] == pos or self.complete or (after and after[0][1] == before[-1][1] + 1)):
            return int(before[-1][1]), True
        slope = self._slope()
        if slope is None:
            return None
        A = self.anchors
        for (p1, x1, _), (p2, x2, _) in zip(A, A[1:]):
            if p1 <= pos < p2:
                x = x1 + (pos - p1) * (x2 - x1) / (p2 - p1)
                break
        else:
            p0, x0, _ = A[0] if pos < A[0][0] else A[-1]
            x = x0 + (pos - p0) * slope
        return max(0, min(self.n - 1, int(x))), False

    def start_of(self, page: int) -> int | None:
        """Where in the text a page starts: its mark's section, or a guess."""
        if page in self.marks and page not in self.ignored:
            return next(p for p, x, m in self.anchors if m and int(x) == page)
        slope = self._slope()
        if slope is None:
            return None
        A = self.anchors
        for (p1, x1, _), (p2, x2, _) in zip(A, A[1:]):
            if x1 <= page < x2:
                return round(p1 + (page - x1) * (p2 - p1) / (x2 - x1))
        p0, x0, _ = A[0] if page < A[0][1] else A[-1]
        return max(0, round(p0 + (page - x0) / slope))

    def per_page(self) -> float | None:
        """Letters on a page, about."""
        slope = self._slope()
        return 1 / slope if slope else None
