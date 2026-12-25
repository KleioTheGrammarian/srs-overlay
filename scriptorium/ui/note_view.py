"""A note as it reads: its Markdown (notebook/markdown.py) set as headings, lists, tables and pictures, with its links,
its Greek and Latin words to click, and the notes that link to it at the end."""
from __future__ import annotations

import bisect
import tkinter as tk
import tkinter.font as tkfont
from collections.abc import Callable
from dataclasses import dataclass

from scriptorium.core.look import pick
from scriptorium.lang.latin import LATIN_WORD
from scriptorium.notebook.files import is_graph, parent, title
from scriptorium.notebook.index import Found
from scriptorium.notebook.layout import LIST_IN, QUOTE_IN, SMALL, lines_of
from scriptorium.notebook.markdown import BOLD, CODE, DONE, ITALIC, MARKED, STRUCK, TODO, Block, Link, Run, parse
from scriptorium.notebook.words import by_script
from scriptorium.ui.bookview import GREEK_WORD, HIT_BG, LinkText
from scriptorium.ui.clicks import TwoClicks
from scriptorium.ui.note_fonts import NoteFonts
from scriptorium.ui.pictures import photo
from scriptorium.ui.theme import (ACCENT_HI, F_SMALL_BOLD, GOLD, GOOD, LINE, MUTED, SELECT_BG, SURFACE, SURFACE_HI, TEXT,
                                  TEXT_DIM, WARN, ui_font)

CALLOUTS = {"warning": WARN, "caution": WARN, "danger": WARN, "bug": WARN, "failure": WARN, "tip": GOOD, "success": GOOD,
            "example": GOLD, "question": GOLD}          # the colours of callouts' names; the rest have ACCENT_HI
CODE_FG = pick("#B9C4F0", "#3A4A8A")
FLAT = {"spacing1": 0, "spacing2": 0, "spacing3": 0}
MOST_PICTURE = 4000                                     # pixels high


@dataclass(frozen=True)
class Surroundings:
    """What the view asks about a note's surroundings."""
    find: Callable                                      # references.References.find
    leads: Callable[[Link], bool]                       # does a link lead somewhere?
    latin: Callable[[str, bool], bool]                  # is this Latin? (words.is_latin)
    picture: Callable[[str], bytes | None]              # a picture's file, or None if there isn't one


class NoteView(LinkText):
    """The formatted note. `on_link(link)` is called when a link is clicked, `on_word(word, event)` when a
    Greek or Latin word is, and `on_edit(a place in the source)` when it's double-clicked beside them."""

    def __init__(self, parent, s: float, family: str, bg: str, about: Surroundings, on_link: Callable[[Link], None],
                 on_word, on_edit: Callable[[int], None]):
        super().__init__(parent, {"": {"font": ui_font(11), "foreground": TEXT}}, s, bg=bg, on_word=on_word,
                         on_ref=lambda n: on_link(self.links[int(n)]), padx=2, pady=6)
        self.about = about
        self.t.configure(fg=TEXT, spacing2=int(3 * s), undo=False)
        self.type = NoteFonts(self.t, family)
        self.links: list[Link] = []
        self.source = ""
        self._pieces: list[tuple[tuple[int, int], int, int]] = []       # (line and letter here, place in the source, length)
        self._blocks: list[tuple[str, str]] = []        # where each block's words start and end here
        self._pictures: list[tk.PhotoImage] = []
        self._width = 0
        self._notes: list[Found] = []
        self._band = ""                                 # what's shaded where it's writing: "quote", a code block's number, ""
        t = self.t
        for tag, kw in (("strike", {"overstrike": True}), ("lit", {"background": HIT_BG}),
                        ("code", {"background": SURFACE_HI, "foreground": CODE_FG}), ("dim", {"foreground": TEXT_DIM}),
                        ("muted", {"foreground": MUTED}), ("link", {"foreground": ACCENT_HI}),
                        ("nowhere", {"foreground": MUTED, "underline": True}), ("tag", {"foreground": GOLD}),
                        ("up", {"offset": int(4 * s), "foreground": ACCENT_HI}),
                        ("la", {}), ("rule", {"font": ui_font(1), "background": LINE, **FLAT}),
                        ("space", {"font": ui_font(4), **FLAT}), ("pad", {"font": ui_font(3), "background": SURFACE, **FLAT}),
                        ("program", {"foreground": CODE_FG}), ("word", {"background": SELECT_BG}),
                        ("from", {"font": F_SMALL_BOLD, "foreground": MUTED, "spacing1": int(18 * s),
                                  "spacing3": int(4 * s)})):
            t.tag_configure(tag, **kw)
        t.tag_raise("sel")
        self._clicks = TwoClicks(s)
        t.bind("<ButtonPress-1>", lambda e: self._double(e, on_edit) if self._clicks.second(e) else None, add="+")
        self.frame.bind("<Configure>", self._resized)

    # ------------------------------------------------------------ writing it
    def show(self, text: str, notes: list[Found] = (), keep: bool = False):
        """Show a note's text, and the notes that link to it. `keep` it scrolled where it was."""
        at = self.t.yview()[0] if keep else 0.0
        self.source, self._notes = text, list(notes)
        self.clear()
        self.links, self._pieces, self._blocks, self._pictures = [], [], [], []
        self._width, self._band = self._room(), ""
        for block in parse(text, self.about.find):
            self._write(block)
        self._shade("")
        self._linked_from()
        self.done()
        if keep:
            self.t.update_idletasks()
            self.t.yview_moveto(at)
        else:
            self.t.yview_moveto(0)

    def _room(self) -> int:
        return max(200, self.t.winfo_width() - 2 * int(str(self.t.cget("padx"))) - 4)

    def _resized(self, e):
        """Pictures are fitted to the width there is."""
        if self._pictures and abs(self._room() - self._width) > 8:
            self.show(self.source, self._notes, keep=True)

    def _layout(self, first: int, rest: int, above: int = 0, below: int = 0, shade: str = "", tabs: tuple = ()) -> str:
        """The tag for a line set in this far (`rest` is where it goes on when it's too long), with this much room above."""
        name = f"in{first}_{rest}_{above}_{below}_{shade}_{'_'.join(map(str, tabs))}"
        if name not in self.t.tag_names():
            more = {"background": shade, "lmargincolor": shade} if shade else {}
            self.t.tag_configure(name, lmargin1=first, lmargin2=rest, spacing1=above, spacing3=below, tabs=tabs or "", **more)
            self.t.tag_lower(name)
        return name

    def _put(self, text: str, *tags: str, at: int | None = None):
        """Add text at the end. `at` is where it is in the source, if it is."""
        if at is not None and text:
            line, letter = self.t.index("end-1c").split(".")
            self._pieces.append(((int(line), int(letter)), at, len(text)))
        self.t.insert("end", text, tags)

    def _shade(self, band: str) -> bool:
        """Begin a shaded part, or end one, with a little of the shade over and under its words. Whether anything changed."""
        if band == self._band:
            return False
        if self._band:
            self._put("\n", "pad")
        if band:
            if self._blocks or self._band:
                self._put("\n", "space")
            self._put("\n", "pad")
        self._band = band
        return True

    def _write(self, b: Block):
        s, t = self.s, self.t
        was = self._band
        new = self._shade("quote" if b.quote else f"code{b.line}" if b.kind == "code" else "")
        left = int((QUOTE_IN * b.quote + LIST_IN * b.depth) * s)
        shade = SURFACE if b.quote or b.kind == "code" else ""
        above = int((10 if b.gap else 2) * s)
        if b.kind == "head":
            above = int(({1: 16, 2: 14, 3: 12}.get(b.level, 10)) * s) if self._blocks else 0
        elif new:
            above = int(8 * s) if was and not self._band else 0
        if b.kind == "rule":
            for tag in ("space", "rule", "space"):
                self._put("\n", tag)
            return
        if b.kind == "table":
            self._table(b, left, above)
            return
        level = b.level if b.kind == "head" else SMALL if b.kind in ("foot", "front") else 0
        extra = ("program",) if b.kind == "code" else ("muted",) if b.kind == "front" or b.mark == DONE else \
            ("dim",) if b.quote else ()
        if b.label and b.kind == "para":
            t.tag_configure(f"call{b.label}", foreground=CALLOUTS.get(b.label, ACCENT_HI))
            extra = (f"call{b.label}",)
        marker = f"{b.label}." if b.kind == "foot" and b.label else b.mark
        if b.kind == "foot":
            left += int(LIST_IN * s)
            if b.label:
                self.mark(f"secfoot{b.label}")
        lines = lines_of(b.runs)
        start = None
        for n, line in enumerate(lines):
            lead = len(line[0].text) - len(line[0].text.lstrip(" \t")) if line and b.kind != "code" else 0
            inner = left + int(lead * 7 * s) + (int(10 * s) if b.kind == "code" else 0)
            begins = n == 0 and marker
            how = self._layout(max(0, left - int(LIST_IN * s)) if begins else inner, inner, above if n == 0 else 0,
                               int((6 if b.kind == "head" else 2) * s) if n == len(lines) - 1 else 0, shade,
                               (inner,) if begins else ())
            if begins:
                if marker in (TODO, DONE):
                    self._put(marker, how, *self._ref(Link("tick", str(b.line))), self.type.tag(level))
                else:
                    self._put(marker, how, "muted", self.type.tag(level))
                self._put("\t", how)
            if start is None:
                start = t.index("end-1c")
            if lead:
                line = [Run(line[0].text.lstrip(" \t"), line[0].style, line[0].link, line[0].at + lead), *line[1:]]
            la = b.kind not in ("code", "front") and self.about.latin("".join(r.text for r in line if not r.link), False)
            for run in line:
                self._run(run, level, (how, *extra), la)
            self._put("\n", how)
        self._blocks.append((start, t.index("end-1c linestart -1c")))

    def _ref(self, link: Link) -> tuple[str, str]:
        """The tags of a link's text."""
        self.links.append(link)
        return "ref", f"R{len(self.links) - 1}"

    def _run(self, run: Run, level: int, tags: tuple, la: bool = False):
        """Write a run, and what it links to."""
        link = run.link
        if link is not None and link.kind == "image" and self._picture(link, tags):
            return
        if link is not None:
            leads = self.about.leads(link)
            level = SMALL if link.kind == "foot" else level
            tags = (*tags, *self._ref(link), "up" if link.kind == "foot" else "tag" if link.kind == "tag" else
                    "link" if leads else "nowhere")
        if STRUCK in run.style:
            tags = (*tags, "strike")
        if MARKED in run.style:
            tags = (*tags, "lit")
        if CODE in run.style:
            self._put(run.text, self.type.tag(level, CODE), *tags, *() if "program" in tags else ("code",), at=run.at)
            return
        if la or ITALIC in run.style and link is None and self.about.latin(run.text, True):
            tags = (*tags, "la")
        at = run.at
        shown = run.text
        for part, greek in by_script(shown):
            self._put(part, self.type.tag(level, run.style, greek), *tags, at=at)
            at += len(part)

    def _picture(self, link: Link, tags: tuple) -> bool:
        """Put a picture in, on a line of its own. Whether it could be: one on the web is only a link."""
        data = self.about.picture(link.target)
        if not data:
            return False
        room = self._width - int(LIST_IN * self.s)
        if link.part.split("x")[0].isdigit():
            room = min(room, max(16, int(int(link.part.split("x")[0]) * self.s)))
        pic = photo(data, (room, MOST_PICTURE), most=self.s if not link.part else 8.0, master=self.t)
        if pic is None:
            return False
        self._pictures.append(pic)
        if self.t.index("end-1c").split(".")[1] != "0":
            self._put("\n", *tags)
        self.t.image_create("end-1c", image=pic, padx=2, pady=int(4 * self.s))
        for tag in (*tags, *self._ref(link)):
            self.t.tag_add(tag, "end-2c", "end-1c")
        return True

    def _table(self, b: Block, left: int, above: int):
        """A table's rows, lined up with tab stops. It never wraps: one that's wider than the page scrolls sideways."""
        s = self.s
        widths = [0] * len(b.sides)
        for n, row in enumerate(b.rows):
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], sum(self._measure(part, 1 if n == 0 else 0, r.style, greek)
                                               for r in cell for part, greek in by_script(r.text)))
        gap, x, stops = int(22 * s), left, []
        for w, side in zip(widths, b.sides):
            stops += [x + w // 2, "center"] if side == "center" else [x + w, "right"] if side == "right" else [x, "left"]
            x += w + gap
        if b.sides[0] == "left":
            stops = stops[2:]                           # (it starts there already)
        how = self._layout(left, left, int(3 * s), int(3 * s), "", tuple(stops))
        self.t.tag_configure(how, wrap="none")
        self._put("\n", self._layout(0, 0, above, 0), "space")
        for n, row in enumerate(b.rows):
            if n == 0 and not any(r.text.strip() for cell in row for r in cell):        # (a table without a heading)
                continue
            start = self.t.index("end-1c")
            for i, cell in enumerate(row):
                if i or b.sides[0] != "left":
                    self._put("\t", how)
                la = self.about.latin("".join(r.text for r in cell if not r.link), False)
                for run in cell:
                    # its first row is its head
                    style = run.style + BOLD if n == 0 and BOLD not in run.style else run.style
                    self._run(Run(run.text, style, run.link, run.at), 0, (how,), la)
            self._put("\n", how)
            self._blocks.append((start, self.t.index("end-1c linestart -1c")))
            if n == 0:
                self._put("\n", "rule")
        self._put("\n", "space")

    def _measure(self, text: str, bold: int, style: str, greek: bool) -> int:
        key = f"{bold}{style}{greek}"
        if key not in self.fonts:
            self.fonts[key] = tkfont.Font(root=self.t, font=self.type.font(0, style + BOLD * bold, greek))
        return self.fonts[key].measure(text)

    def _linked_from(self):
        """The notes that link here."""
        if not self._notes:
            return
        s = self.s
        self._put("\n", "space")
        graphs = sum(is_graph(f.path) for f in self._notes)
        its = ((len(self._notes) - graphs, "NOTE"), (graphs, "GRAPH"))
        many = " AND ".join(f"{n} {what}{'S' if n != 1 else ''}" for n, what in its if n)
        self._put(f"LINKED FROM {many}\n", "from")
        for found in self._notes:
            how = self._layout(0, int(LIST_IN * s), int(4 * s), 0)
            self._put(title(found.path), how, "link", self.type.tag(), *self._ref(Link("at", found.path, str(found.number))))
            where = " · ".join(filter(None, (parent(found.path).replace("/", " › "), "graph" * is_graph(found.path))))
            if where:
                self._put(f"   {where}", how, "muted", self.type.tag(SMALL))
            self._put("\n", how)
            if not found.line:
                continue
            under = self._layout(int(LIST_IN * s), int(LIST_IN * s))
            for part, greek in by_script(found.line):
                self._put(part, under, "muted", self.type.tag(SMALL, "", greek))
            self._put("\n", under)

    # ------------------------------------------------------------ places in it
    def source_at(self, index: str) -> int:
        """The place in the source of what's at an index here."""
        line, letter = map(int, self.t.index(index).split("."))
        k = bisect.bisect_right(self._pieces, (line, letter), key=lambda p: p[0]) - 1
        if k < 0:
            return 0
        (its_line, its_letter), at, length = self._pieces[k]
        at += min(length, self._letters(f"{its_line}.{its_letter}", index)) if line == its_line else length
        return max(0, min(at, len(self.source)))        # (what's left of a tab counts back from the word after it)

    def _letters(self, a: str, b: str) -> int:
        """How many letters are between two indices. (An emoji is one, though Tk's indices count it as two.)"""
        return len(self.t.get(a, b))

    def index_of(self, at: int) -> str:
        """The index here of a place in the source, or of what comes next after it."""
        best = None
        for (line, letter), start, length in self._pieces:
            if start <= at <= start + length:
                return self.t.index(f"{line}.{letter}+{at - start}c")
            if start > at and (best is None or start < best[1]):
                best = (line, letter), start
        return "%d.%d" % best[0] if best else "end-1c"

    def go_to_line(self, number: int):
        """Scroll to a line of the source, and light it up for a moment."""
        at = sum(len(line) + 1 for line in self.source.split("\n")[:number])
        idx = self.index_of(at)
        self.scroll_to(f"{idx} linestart", above=2)
        self.flash(f"{idx} linestart", f"{idx} lineend")

    def go_to_heading(self, name: str) -> bool:
        """Scroll to a heading, by its words. Whether there is one."""
        wanted = " ".join(name.split()).casefold()
        for b in parse(self.source):
            if b.kind == "head" and " ".join(b.text.split()).casefold() == wanted:
                self.go_to_line(b.line)
                return True
        return False

    def go_to_foot(self, label: str):
        """Scroll to what a footnote says."""
        if f"secfoot{label}" in self.t.mark_names():
            self.t.see(f"secfoot{label}")
            self.flash(f"secfoot{label} linestart", f"secfoot{label} lineend")

    def around(self, index: str) -> tuple[str, str]:
        """The words a place here is among: where they start and end. (A paragraph, or a row of a table.)"""
        for a, b in self._blocks:
            if self.t.compare(a, "<=", index) and self.t.compare(index, "<=", b):
                return a, b
        return f"{index} linestart", f"{index} lineend"

    # ------------------------------------------------------------ the pointer
    def word_at(self, index: str, any_letters: bool = False) -> tuple[str, str] | None:
        """Where the Greek or Latin word at an index starts and ends. A word in Latin letters only counts where the note is
        in Latin, or with `any_letters`."""
        line = self.t.index(index).split(".")[0]
        text, letter = self.t.get(f"{line}.0", f"{line}.end"), self._letters(f"{line}.0", index)
        latin = any_letters or "la" in self.t.tag_names(index)
        for pattern in (GREEK_WORD, LATIN_WORD) if latin else (GREEK_WORD,):
            for m in pattern.finditer(text):
                if m.start() <= letter < m.end():
                    return self.t.index(f"{line}.0+{m.start()}c"), self.t.index(f"{line}.0+{m.end()}c")
        return None

    def index_under(self, e) -> str | None:
        """The index of the letter under the pointer, or None if it's beside the text."""
        idx = self.t.index(f"@{e.x},{e.y}")
        box = self.t.bbox(idx)
        if not box or not (box[0] <= e.x <= box[0] + box[2] + 2 and box[1] <= e.y <= box[1] + box[3]):
            return None
        return idx

    def _at(self, e):
        idx = self.index_under(e)
        if idx is None:
            return None, None, None
        tags = self.t.tag_names(idx)
        if "ref" in tags:
            return "ref", self._range(idx, "ref"), tags
        word = self.word_at(idx)
        return ("gw", word, tags) if word else (None, None, None)

    def _double(self, e, on_edit):
        """A double click edits there, unless it's on a word or a link, which have a click of their own."""
        if self._at(e)[0] is None:
            on_edit(self.source_at(f"@{e.x},{e.y}"))
            return "break"
        return None
