"""Two editions of a text side by side: yours, from the library, and another, from the collections or one you've pasted.
Where they differ is in colour (texts/collate.py finds that), and every difference can be listed.

It turns with the reader's pages, and can be turned by itself too. The first time, an edition from the collections is
downloaded, in the background; it's kept in the data folder (importing/other_edition.py)."""
from __future__ import annotations

import json
import os
import queue
import threading
import tkinter as tk
import urllib.error
from tkinter import filedialog, messagebox, ttk

from scriptorium.core import textfile
from scriptorium.importing import other_edition
from scriptorium.importing.plain import read_plain
from scriptorium.lang.languages import LANG_NAMES, lang_of_urn
from scriptorium.notebook.nodes.texts import between
from scriptorium.texts.collate import CITE, DIFFERS, GONE, LACKS, MARKS, Collation, Difference, Row, with_speakers
from scriptorium.texts.editions import collection, printed
from scriptorium.texts.library import work_names
from scriptorium.texts.other_editions import Listed, Pasted, PastedEditions, listed
from scriptorium.texts.passages import is_verse, paginate
from scriptorium.ui import keys
from scriptorium.ui.dialogs import bring_forward, place_center, style_window, within_screen
from scriptorium.ui.graph.send import send_button
from scriptorium.ui.scroller import wrapped
from scriptorium.ui.theme import (ACCENT_HI, BG, F_LABEL, F_SMALL, F_UI, GOLD, MUTED, SURFACE, TEXT, TEXT_DIM, WARN, Chip,
                                  FlatButton, entry, greek_family, mix, text_box, ui_font, ui_semibold)

SIZES = (9, 28)
UNLIKE = 0.25           # when less than this of the shorter one matches, it's another text
AT_ONCE = 400           # differences listed at a time
PAGES, LIST = "pages", "list"
VIEWS = {PAGES: "Side by side", LIST: "Every difference"}


def picked(store) -> dict[str, str]:
    """The edition you last compared each text with: {urn: its key}"""
    try:
        its = json.loads(store.setting("compare_picked") or "{}")
    except ValueError:
        its = {}
    return its if isinstance(its, dict) else {}


def called(work: dict) -> str:
    """Whose edition a text of the library is."""
    book = printed(work.get("edition") or "")
    if book is None:
        return "Your text" if work.get("source") == "own" else collection(work.get("edition") or "")
    return ", ".join(x for x in (" and ".join(book.editors) or book.title, book.year) if x)


def editions_of(app, urn: str) -> list[Listed | Pasted]:
    """The editions there are to compare a text with: the collections', and those you've pasted."""
    work = app.library.work(urn) or {}
    return [*listed(urn, work.get("edition") or ""), *PastedEditions(app.store).of(urn)]


def edition_name(e: Listed | Pasted, folder: str) -> str:
    """An edition, as the list calls it."""
    if isinstance(e, Pasted):
        return f"{e.name} (pasted)"
    whose = other_edition.whose(e, folder)
    its = f"{collection(e.file)}, {e.file.split('.')[-1]}"
    if not whose and other_edition.kept(e, folder):
        whose = "Editor not named"
    return f"{whose} ({its})" if whose else its


def beside(e: Listed | Pasted, folder: str, mine: list, lang: str, verse: bool) -> Collation:
    """Your text beside another edition, which is downloaded if it isn't here. For the background."""
    return Collation(mine, _plain(e.text, lang, verse, mine) if isinstance(e, Pasted) else other_edition.get(e, folder,
                                                                                                             lang), lang)


def _plain(text: str, lang: str, verse: bool, mine: list) -> list[tuple[str, str, str]]:
    """The passages of a pasted edition. If it has no numbers of its own, it has none here."""
    read = read_plain(text, lang, verse)
    return with_speakers([(cite if read.numbered else "", kind, words) for cite, kind, words in read.passages], mine)


class CompareWindow:
    """One for the app: opening it for another text switches it to that text."""

    @classmethod
    def show(cls, app, urn: str, near: tk.Misc | None = None) -> CompareWindow:
        """Show a text beside another edition: in the window that's open, or in a new one."""
        w = getattr(app, "compare_window", None)
        if w is not None and w.top.winfo_exists():
            if w.urn != urn:
                w.open_text(urn)
            w.top.deiconify()
            bring_forward(w.top)
            return w
        app.compare_window = cls(app, urn, near)
        return app.compare_window

    def __init__(self, app, urn: str, near: tk.Misc | None = None):
        self.app, self.s = app, app.scale
        self.urn = self.lang = ""
        self.passages: list = []                        # the library's
        self.pages: list[tuple[int, int]] = []
        self.page = 0
        self.entries: list[Listed | Pasted] = []
        self.entry: Listed | Pasted | None = None       # the one that's showing
        self.its: Collation | None = None               # once it's there
        self.view = PAGES
        self.at: int | None = None                      # the difference that's lit up, by its number in `found`
        self.found: list[Difference] = []               # the differences there are to go through
        self.listed = AT_ONCE
        self.rows: list[Row] = []                       # on this page
        self._results: queue.Queue = queue.Queue()
        self._asked = 0                                 # which one is wanted: the answers to earlier ones are dropped
        self._even = None
        self.top_row: int | None = None         # the row to keep at the top, until it's scrolled
        self.marks = app.store.setting("compare_marks") == "1"
        self.size = max(SIZES[0], min(SIZES[1], app.store.setting_int("compare_font")))
        s = self.s
        top = self.top = tk.Toplevel(app.root, bg=BG)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(2, weight=1)
        top.minsize(*within_screen(top, int(720 * s), int(460 * s)))
        self._build()
        self._place(near)
        style_window(top)
        self.open_text(urn)
        bring_forward(top)

    # ------------------------------------------------------------ layout
    def _build(self):
        s, top = self.s, self.top
        head = tk.Frame(top, bg=BG, padx=int(16 * s), pady=int(10 * s))
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(1, weight=1)
        self.title_lbl = tk.Label(head, bg=BG, fg=TEXT, font=F_LABEL, anchor="w", width=1)
        self.title_lbl.grid(row=0, column=0, columnspan=2, sticky="ew")
        for col, (sign, step) in enumerate((("A−", -1), ("A+", 1)), 2):
            FlatButton(head, sign, lambda step=step: self.zoom(step), kind="ghost", font=F_SMALL, padx=8,
                       pady=3).grid(row=0, column=col, sticky="e")
        pick = tk.Frame(head, bg=BG)
        pick.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(int(6 * s), 0))
        tk.Label(pick, text="Compare with", bg=BG, fg=TEXT_DIM, font=F_UI).pack(side="left", padx=(0, int(8 * s)))
        FlatButton(pick, "Paste another…", self.paste, font=F_SMALL, pady=4).pack(side="right", padx=(int(8 * s), 0))
        self.remove_btn = FlatButton(pick, "Remove…", self.remove, kind="ghost", font=F_SMALL, pady=4)
        self.pick = ttk.Combobox(pick, state="readonly", font=F_UI)
        self.pick.pack(side="left", fill="x", expand=True)
        self.pick.bind("<<ComboboxSelected>>", lambda e: self._pick())

        bar = tk.Frame(top, bg=BG, padx=int(16 * s))
        bar.grid(row=1, column=0, sticky="ew", pady=(0, int(8 * s)))
        self.view_chips = {v: Chip(bar, name, lambda v=v: self.set_view(v), BG, font=F_SMALL, padx=int(9 * s), pady=int(4 * s))
                           for v, name in VIEWS.items()}
        for c in self.view_chips.values():
            c.pack(side="left", padx=(0, int(3 * s)))
        self.marks_chip = Chip(bar, "Accents and spelling too", self.toggle_marks, BG, font=F_SMALL, padx=int(9 * s),
                               pady=int(4 * s))
        self.marks_chip.pack(side="right")
        self.said = tk.Label(bar, bg=BG, fg=MUTED, font=F_SMALL, anchor="w", width=1)
        self.said.pack(side="left", fill="x", expand=True, padx=int(10 * s))

        body = self.body = tk.Frame(top, bg=BG)
        body.grid(row=2, column=0, sticky="nsew")
        body.columnconfigure((0, 1), weight=1, uniform="edition")
        body.rowconfigure(1, weight=1)
        self.names = [tk.Label(body, bg=SURFACE, fg=TEXT_DIM, font=ui_semibold(10), anchor="w", width=1,
                               padx=int(16 * s), pady=int(5 * s)) for _ in range(2)]
        self.bar = ttk.Scrollbar(body, orient="vertical", command=self._scroll)
        self.texts = [self._text(body) for _ in range(2)]
        for col, (lbl, t) in enumerate(zip(self.names, self.texts)):
            lbl.grid(row=0, column=col, sticky="ew", padx=(0, 1) if col == 0 else 0)
            t.grid(row=1, column=col, sticky="nsew")
            t.configure(yscrollcommand=lambda a, b, col=col: self._scrolled(col, a, b))
            t.bind("<Double-Button-1>", lambda e, t=t: self._to_reader(e, t))
        self.bar.grid(row=1, column=2, sticky="ns")
        self.texts[0].bind("<Configure>", lambda e: self._soon())
        for t in self.texts:
            for sequence in ("<MouseWheel>", "<Button>", "<Key>"):
                t.bind(sequence, self._by_hand, add="+")

        every = self.every = tk.Frame(top, bg=BG)
        every.columnconfigure(0, weight=1)
        every.rowconfigure(0, weight=1)
        self.list = self._text(every, cursor="arrow")
        self.list.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(every, orient="vertical", command=self.list.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.list.configure(yscrollcommand=sb.set)
        self.list.bind("<ButtonRelease-1>", self._click_list)
        self.list.bind("<Configure>", lambda e: self._tabs(e.width))
        self._configure_text()

        self.message = tk.Label(top, bg=BG, fg=TEXT_DIM, font=F_UI, justify="center")
        self.again_btn = FlatButton(top, "Try again", lambda: self.choose(self.entries.index(self.entry)))

        foot = tk.Frame(top, bg=SURFACE, padx=int(12 * s), pady=int(8 * s))
        foot.grid(row=3, column=0, sticky="ew")
        foot.columnconfigure(1, weight=1)
        nav = self.nav = tk.Frame(foot, bg=SURFACE)
        nav.grid(row=0, column=0, sticky="w")
        FlatButton(nav, "◀", lambda: self.turn(-1), padx=10, pady=3).pack(side="left")
        self.page_lbl = tk.Label(nav, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL)
        self.page_lbl.pack(side="left", padx=int(8 * s))
        FlatButton(nav, "▶", lambda: self.turn(1), padx=10, pady=3).pack(side="left")
        self.which = tk.Label(foot, bg=SURFACE, fg=TEXT, font=F_SMALL, anchor="w", width=1)
        self.which.grid(row=0, column=1, sticky="ew", padx=int(12 * s))
        go = tk.Frame(foot, bg=SURFACE)
        go.grid(row=0, column=2, sticky="e")
        send_button(go, self.app, self._to_send, font=F_SMALL, pady=5).pack(side="left")
        FlatButton(go, "Previous difference", lambda: self.step(-1), kind="ghost", font=F_SMALL, pady=5).pack(side="left")
        FlatButton(go, "Next difference", lambda: self.step(1), font=F_SMALL, pady=5).pack(side="left", padx=(int(6 * s), 0))
        keys.bind(top, "every.larger", lambda e: self.zoom(1))
        keys.bind(top, "every.smaller", lambda e: self.zoom(-1))
        keys.bind(top, "every.close", lambda e: self.close())
        for action, d in (("reader.back", -1), ("reader.next", 1)):
            keys.bind(top, action, lambda e, d=d: e.widget is not self.pick and self.view == PAGES and self.turn(d))
        top.bind("<Escape>", lambda e: self.close())

    def _text(self, parent, cursor: str = "xterm") -> tk.Text:
        s = self.s
        return tk.Text(parent, wrap="word", bg=BG, fg=TEXT, relief="flat", bd=0, padx=int(16 * s), pady=int(12 * s),
                       cursor=cursor, highlightthickness=0, insertwidth=0, state="disabled", height=5, width=20)

    def _configure_text(self):
        s, size, family = self.s, self.size, greek_family(self.app.root)
        number = self.margin = int((14 + 2.4 * size) * s)
        for t in (*self.texts, self.list):
            t.configure(font=(family, size), spacing1=int(size * 0.12 * s), spacing2=int(size * 0.2 * s))
            t.tag_configure(DIFFERS, foreground=GOLD)
            t.tag_configure(MARKS, underline=True, underlinefg=ACCENT_HI)
            t.tag_configure(LACKS, background=mix(BG, GOLD, 0.35))
            t.tag_configure(GONE, foreground=MUTED)
            t.tag_configure(CITE, font=ui_font(max(8, size - 4)), foreground=MUTED)
        for t in self.texts:
            t.configure(tabs=(number, "right", number + int(12 * s), "left"))
            t.tag_configure("l", lmargin2=number + int(30 * s))
            t.tag_configure("p", lmargin1=0, lmargin2=0)
            t.tag_configure("sp", font=ui_semibold(max(9, size - 3)), foreground=ACCENT_HI, lmargin1=number + int(12 * s))
            t.tag_configure("h", font=(family, size + 1, "bold"))
            t.tag_configure("lit", background=mix(BG, ACCENT_HI, 0.2))
            t.tag_raise(LACKS, "lit")
            t.tag_raise("sel")
        self.list.tag_configure("row", spacing1=int(4 * s), spacing3=int(4 * s))
        self.list.tag_configure("lit", background=mix(BG, ACCENT_HI, 0.2))
        self.list.tag_configure("more", font=F_UI, foreground=ACCENT_HI, spacing1=int(10 * s))
        self._tabs(self.list.winfo_width())

    def _tabs(self, width: int):
        """The columns of the list: a place, what yours has, what the other has."""
        s = self.s
        first = int(76 * s)
        half = first + max(int(150 * s), (width - 2 * int(16 * s) - first) // 2)
        self.list.configure(tabs=(first, "left", half, "left"))
        self.list.tag_configure("row", lmargin2=half)

    def _place(self, near):
        """Where it was last time; the first time, in the middle of the screen."""
        s, top = self.s, self.top
        saved = self.app.store.setting("compare_window") or ""
        try:
            size, x, y = saved.split("+")
            w, h = map(int, size.split("x"))
            if w >= 200 and h >= 200 and 0 <= int(x) < top.winfo_screenwidth() - 100 \
                    and 0 <= int(y) < top.winfo_screenheight() - 100:
                top.geometry(saved)
                return
        except ValueError:
            pass
        place_center(top, *within_screen(top, int(1080 * s), int(760 * s)), near)

    def zoom(self, d: int):
        """Make the letters larger (1) or smaller (-1). It's remembered."""
        self.size = max(SIZES[0], min(SIZES[1], self.size + d))
        self.app.store.set_setting("compare_font", str(self.size))
        self._configure_text()
        self._soon()

    # ------------------------------------------------------------ the text and its editions
    def open_text(self, urn: str):
        """Switch to another text: beside the edition you last compared it with, or the first there is."""
        self.urn, self.lang = urn, lang_of_urn(urn)
        work = self.work = self.app.library.work(urn) or {"author": "", "title": urn}
        author, title = work_names(work)
        self.top.title("Two editions: " + ", ".join(filter(None, (author, title))))
        self.title_lbl.config(text=title)
        self.names[0].config(text="Yours: " + called(work))
        self.passages = self.app.library.passages(urn)
        self.pages = paginate(self.passages)
        reader = self._reader()
        self.page = min(reader.page if reader else self.app.library.position(urn), len(self.pages) - 1)
        self._entries()
        last = picked(self.app.store).get(urn)
        self.choose(next((i for i, e in enumerate(self.entries) if e.key == last), 0))

    @property
    def folder(self) -> str:
        """Where editions from the collections are kept."""
        return other_edition.folder_of(self.app.dir)

    def _entries(self):
        self.entries = editions_of(self.app, self.urn)
        self.pick.config(values=[self.name(e) for e in self.entries])
        if not self.entries:
            self.pick.set("")

    def name(self, e: Listed | Pasted) -> str:
        """An edition, as the list calls it."""
        return edition_name(e, self.folder)

    def _pick(self):
        """One was chosen from the list: compare with it, and next time too."""
        self.choose(self.pick.current())
        self._remember()
        self.texts[0].focus_set()

    def _remember(self):
        self.app.store.set_setting("compare_picked", json.dumps({**picked(self.app.store), self.urn: self.entry.key}))

    def choose(self, i: int):
        """Compare with one of the text's editions, downloading it if it isn't here yet."""
        self.its, self.at, self.found = None, None, []
        self._asked += 1
        self._clear()
        if not self.entries:
            self.entry = None
            self.remove_btn.pack_forget()
            self._say("The collections have no other edition of this text.\n\nIf you have one yourself, as a file or on a web page, "
                      "paste it with “Paste another…”: all of it, or only the part you're reading.")
            return
        e = self.entry = self.entries[i]
        self.pick.current(i)
        pasted = isinstance(e, Pasted)
        if pasted:
            self.remove_btn.pack(side="right", padx=(int(8 * self.s), 0))
        else:
            self.remove_btn.pack_forget()
        self._say("Comparing…" if pasted or other_edition.kept(e, self.folder) else "Downloading the other edition…")
        mine = [p[1:4] for p in self.passages]
        threading.Thread(target=self._get, args=(self._asked, e, self.folder, mine, self.lang, is_verse(self.passages)),
                         daemon=True, name="compare").start()
        self._poll(self._asked)

    def _get(self, asked: int, e: Listed | Pasted, folder: str, mine: list, lang: str, verse: bool):
        """In the background: get it, and match the two."""
        try:
            self._results.put((asked, beside(e, folder, mine, lang, verse), ""))
        except Exception as err:  # noqa: BLE001  (no network, or a file that can't be read: it's said in the window)
            why = err.reason if isinstance(err, urllib.error.URLError) and not isinstance(err, urllib.error.HTTPError) else err
            self._results.put((asked, None, f"Couldn't get the other edition: {why}"))

    def _poll(self, asked: int):
        """Show what was asked for once it's there."""
        if not self.top.winfo_exists() or asked != self._asked:
            return
        while not self._results.empty():
            its, collation, error = self._results.get()
            if its == asked:
                self._come(collation, error)
                return
        self.app.root.after(60, lambda: self._poll(asked))

    def _come(self, its: Collation | None, error: str):
        if its is None:
            self._say(error, again=True)
            return
        if self.entry in self.entries:                          # (its editor is known now)
            i = self.entries.index(self.entry)
            self.pick.config(values=[self.name(e) for e in self.entries])
            self.pick.current(i)
        if its.alike < UNLIKE:
            self._say(f"This doesn't look like another edition of the same text: only {its.same:,} of its {len(its.b):,} words "
                      "could be matched." if its.b else f"There are no {LANG_NAMES[self.lang]} words in it.")
            return
        self.its = its
        self._message_away()
        self.names[1].config(text="The other: " + self.name(self.entry))
        first, last = its.covers
        a, b = self.pages[self.page]
        if last < a or first >= b:                              # it has nothing of this page: go to where it starts
            self.page = next(n for n, (x, y) in enumerate(self.pages) if x <= first < y)
        self._find()
        self._show()
        n = its.first_row[first] - its.first_row[self.pages[self.page][0]]
        if n > 0 and self.view == PAGES:                        # it starts in the middle of the page
            self.top_row = n
            self._soon()

    def _find(self):
        """The differences to go through, and how many there are."""
        its = self.its
        self.found = [d for d in its.differences if self.marks or not d.only_marks]
        n = sum(not d.only_marks for d in its.differences)
        small = len(its.differences) - n
        text = f"{n:,} difference{'s' if n != 1 else ''} in {its.words:,} words"
        if self.marks:
            text += f", and {small:,} in accents or spelling"
        a, b = self.pages[0][0], len(self.passages) - 1
        first, last = its.covers
        if first > a + 3 or last < b - 3:
            text += f". It has {self._cite(first)} to {self._cite(last)}"
        self.said.config(text=text + ".")

    def _cite(self, p: int) -> str:
        return next((x[1] for x in self.passages[p:] if x[1]), "")

    def _to_send(self) -> dict | None:
        """What a graph's node is of that shows where the two differ on this page."""
        if self.its is None:
            return None
        a, b = self.pages[self.page]
        its = [p for p in self.passages[a:b] if p[2] in ("l", "p")]
        return {**between(self.urn, (its[0][0], 0), (its[-1][0], 10 ** 6), its[0][3]), "kind": "editions",
                "other": self.entry.key} if its else None

    def paste(self):
        """Paste another edition to compare with."""
        PasteDialog(self)

    def pasted(self, name: str, text: str):
        """One was pasted: keep it, and compare with it."""
        new = PastedEditions(self.app.store).add(self.urn, name, text)
        self._entries()
        self.choose(next(i for i, e in enumerate(self.entries) if e.key == new.key))
        self._remember()

    def remove(self):
        """Forget the pasted edition that's showing, after asking."""
        if not isinstance(self.entry, Pasted) or not messagebox.askyesno(
                "Remove an edition", f"Remove “{self.entry.name}”? The text you pasted is deleted.", parent=self.top):
            return
        PastedEditions(self.app.store).remove(self.entry.id)
        self._entries()
        self.choose(0)

    # ------------------------------------------------------------ showing them
    def _say(self, text: str, again: bool = False):
        """Say something in place of the two texts, with or without a button to try again."""
        self.body.grid_remove()
        self.every.grid_remove()
        self.message.config(text=text, wraplength=int(440 * self.s))
        self.message.place(relx=0.5, rely=0.5, anchor="s")
        if again:
            self.again_btn.place(relx=0.5, rely=0.5, y=int(14 * self.s), anchor="n")
        else:
            self.again_btn.place_forget()
        self._chips()

    def _message_away(self):
        self.message.place_forget()
        self.again_btn.place_forget()

    def _clear(self):
        self.said.config(text="")
        self.which.config(text="")
        self.page_lbl.config(text="")
        self.names[1].config(text="")

    def _chips(self):
        for v, c in self.view_chips.items():
            c.set(v == self.view)
        self.marks_chip.set(self.marks)

    def set_view(self, view: str):
        """The two side by side, or a list of every difference."""
        self.view = view
        self._chips()
        if self.its is not None:
            self._show()

    def toggle_marks(self):
        """Mark words that differ only in their accents or a small matter of spelling, or no longer. It's remembered."""
        self.marks = not self.marks
        self.app.store.set_setting("compare_marks", "1" if self.marks else "0")
        self._chips()
        if self.its is not None:
            now = self.found[self.at] if self.at is not None else None
            self._find()
            self.at = self.found.index(now) if now in self.found else None
            self._show()

    def _show(self):
        self._chips()
        if self.view == LIST:
            self.body.grid_remove()
            self.nav.grid_remove()
            self.every.grid(row=2, column=0, sticky="nsew")
            self._fill_list()
        else:
            self.every.grid_remove()
            self.nav.grid()
            self.body.grid(row=2, column=0, sticky="nsew")
            self._fill()

    def _fill(self):
        """Put this page in: a line in each text for each row, made as high as the one beside it."""
        self.top_row = None
        its, (a, b) = self.its, self.pages[self.page]
        self.rows = its.rows[its.first_row[a]:its.first_row[b]]
        for col, t in enumerate(self.texts):
            t.configure(state="normal")
            t.delete("1.0", "end")
            pieces: list = []
            for n, row in enumerate(self.rows):
                pieces += [*self._line(row, col, n), "\n", (row.kind, f"r{n}")]
            if pieces:
                t.insert("end", *pieces)
            t.configure(state="disabled")
        cites = [x[1] for x in self.passages[a:b] if x[1]]
        self.page_lbl.config(text=f"{cites[0] if cites else ''}   page {self.page + 1} of {len(self.pages)}")
        self._make_even()
        for t in self.texts:
            t.yview_moveto(0)
        self._light()

    def _by_hand(self, _=None):
        """The wheel or a key: it stays where that takes it."""
        self.top_row = None

    def _line(self, row: Row, col: int, n: int) -> list:
        """A row in one of the texts, as pieces to be put in with their tags."""
        cell, kind = (row.other, row.mine)[col == 0], row.kind
        tags = (kind, f"r{n}")
        out: list = []
        if kind == "l":
            number = cell.cite.split(".")[-1] if n else cell.cite
            out = [f"\t{number}\t", (*tags, CITE)]
        elif kind == "p" and cell.cite:
            out = [f"{cell.cite}  ", (*tags, CITE)]
        for text, tag in cell.pieces:
            shown = "" if tag == MARKS and not self.marks else tag
            out += [text.replace("\n", " "), (*tags, shown) if shown else tags]
        return out

    # ---- both are scrolled together, and each row is as high as the one beside it
    def _soon(self):
        if self._even is None:
            self._even = self.app.root.after(60, self._evenly)

    def _evenly(self):
        self._even = None
        if self.top.winfo_exists() and self.its is not None and self.view == PAGES:
            if self.top_row is None:
                self.top_row = int(self.texts[0].index("@0,0").split(".")[0]) - 1
            self._make_even()
            for t in self.texts:
                t.yview(f"{self.top_row + 1}.0")

    def _make_even(self):
        base = int(self.size * (0.12 if is_verse(self.passages) else 0.7) * self.s)
        for t in self.texts:
            t.update_idletasks()
            for n in range(len(self.rows)):
                t.tag_configure(f"r{n}", spacing3=base)
        heights = [[self._height(t, n) for n in range(len(self.rows))] for t in self.texts]
        for t, mine, its in zip(self.texts, heights, heights[::-1]):
            for n, (h, other) in enumerate(zip(mine, its)):
                if other > h:
                    t.tag_configure(f"r{n}", spacing3=base + other - h)

    @staticmethod
    def _height(t: tk.Text, n: int) -> int:
        h = t.count(f"{n + 1}.0", f"{n + 2}.0", "update", "ypixels")
        return (h[0] if isinstance(h, tuple) else h) or 0

    def _scroll(self, *args):
        self.top_row = None
        for t in self.texts:
            t.yview(*args)

    def _scrolled(self, col: int, first: str, last: str):
        self.bar.set(first, last)
        if self.top_row is not None:                    # (each is put at that row by itself. How far down it is can be from
            return                                      # before all the lines were measured, and would pull the other away)
        other = self.texts[1 - col]
        if abs(other.yview()[0] - float(first)) > 0.0005:
            other.yview_moveto(first)

    def turn(self, d: int):
        """Turn the page, here only."""
        if self.its is not None and 0 <= self.page + d < len(self.pages):
            self.page += d
            self.at = None
            self._fill()

    def follow(self):
        """The reader's page was turned: turn to it."""
        reader = self._reader()
        if reader is not None and self.top.winfo_exists() and reader.page != self.page:
            self.page = reader.page
            self.at = None
            if self.its is not None and self.view == PAGES:
                self._fill()

    def new_text(self):
        """The text was imported again while it was open: compare it as it is now."""
        self.open_text(self.urn)

    def _reader(self):
        return self.app.readers.get(self.urn)

    def _to_reader(self, e, t: tk.Text) -> str:
        """Show the line that was double-clicked in the reader."""
        n = int(t.index(f"@{e.x},{e.y}").split(".")[0]) - 1
        reader = self._reader() or self.app.open_reader(self.urn)
        if reader is not None and 0 <= n < len(self.rows):
            p = next((r.passage for r in self.rows[n::-1] if r.passage is not None), None)
            if p is not None:
                reader.go_to(p, 0)
        return "break"

    # ------------------------------------------------------------ the differences
    def _row_page(self, row: int) -> int:
        """The page a row is on."""
        starts = self.its.first_row
        return next(n for n, (a, b) in enumerate(self.pages) if starts[a] <= row < starts[b])

    def step(self, d: int):
        """Go to the next difference (1), or to the one before (-1)."""
        if self.its is None or not self.found:
            return
        if self.at is not None:
            at = self.at + d
        else:                                   # from the page that's showing
            a, b = (self.its.first_row[x] for x in self.pages[self.page])
            after = next((i for i, x in enumerate(self.found) if x.row >= a), len(self.found))
            at = after if d > 0 else after - 1
        self.go(max(0, min(len(self.found) - 1, at)))

    def go(self, at: int):
        """Show one of the differences."""
        self.at, self.top_row = at, None
        if self.view == LIST:
            if at >= self.listed:
                self.listed = at + AT_ONCE
                self._fill_list()
            self._light()
            return
        page = self._row_page(self.found[at].row)
        if page != self.page:
            self.page = page
            self._fill()
        else:
            self._light()

    def _light(self):
        """Light up the difference that's been gone to, and say what it is."""
        for t in (*self.texts, self.list):
            t.tag_remove("lit", "1.0", "end")
        if self.at is None:
            self.which.config(text="")
            return
        d = self.found[self.at]
        has = [x or "nothing" for x in (d.mine, d.other)]
        self.which.config(text=f"{self.at + 1:,} of {len(self.found):,}.  {d.cite}: yours has {has[0]}, the other {has[1]}")
        if self.view == LIST:
            self.list.tag_add("lit", f"{self.at + 1}.0", f"{self.at + 2}.0")
            self.list.see(f"{self.at + 1}.0")
            return
        n = d.row - self.its.first_row[self.pages[self.page][0]]
        for t in self.texts:
            t.tag_add("lit", f"{n + 1}.0", f"{n + 1}.end")
            t.see(f"{n + 1}.0")

    def _fill_list(self):
        t = self.list
        t.configure(state="normal")
        t.delete("1.0", "end")
        pieces: list = []
        for d in self.found[:self.listed]:
            small = MARKS if d.only_marks else DIFFERS
            pieces += [d.cite, ("row", CITE), "\t", ("row",)]
            for words, end in ((d.mine, "\t"), (d.other, "\n")):
                pieces += [words, ("row", "" if small == MARKS else small)] if words else ["–", ("row", CITE)]
                pieces += [end, ("row",)]
        if len(self.found) > self.listed:
            pieces += [f"Show {min(AT_ONCE, len(self.found) - self.listed):,} more", ("more",)]
        t.insert("end", *(pieces or ["There are none.", ()]))
        t.configure(state="disabled")
        self._light()

    def _click_list(self, e):
        """Show the difference that was clicked where it is in the text."""
        if self.list.tag_ranges("sel"):
            return
        n = int(self.list.index(f"@{e.x},{e.y}").split(".")[0]) - 1
        if n >= self.listed and len(self.found) > self.listed:
            self.listed += AT_ONCE
            self._fill_list()
        elif n < min(self.listed, len(self.found)):
            self.view, self.at = PAGES, n
            self.page = self._row_page(self.found[n].row)
            self._show()

    def close(self):
        """Close the window and remember where it was."""
        if self.top.winfo_exists():
            self._asked += 1
            self.app.store.set_setting("compare_window", self.top.geometry())
            self.top.destroy()
        if getattr(self.app, "compare_window", None) is self:
            self.app.compare_window = None


class PasteDialog:
    """Paste an edition to compare with, and say whose it is."""

    def __init__(self, window: CompareWindow):
        self.window, app = window, window.app
        s = app.scale
        top = self.top = tk.Toplevel(window.top, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Paste another edition")
        top.transient(window.top)
        top.minsize(*within_screen(top, int(520 * s), int(420 * s)))
        top.columnconfigure(0, weight=1)
        top.rowconfigure(4, weight=1)
        tk.Label(top, text="Paste another edition", bg=BG, fg=TEXT, font=ui_semibold(14), anchor="w").grid(
            row=0, column=0, sticky="ew")
        wrapped(top, fg=MUTED, font=F_UI,
                text="All of the text, or only a part. It's matched by its words, so it doesn't matter "
                "whether it has numbers. It's kept with your cards, not put in the library.").grid(
            row=1, column=0, sticky="ew", pady=(2, int(12 * s)))
        bar = tk.Frame(top, bg=BG)
        bar.grid(row=2, column=0, sticky="ew")
        bar.columnconfigure(0, weight=1)
        tk.Label(bar, text="Whose edition is it?", bg=BG, fg=MUTED, font=F_LABEL).grid(row=0, column=0, sticky="w")
        self.name = entry(bar)
        self.name.configure(font=ui_font(11))
        self.name.grid(row=1, column=0, sticky="ew", pady=(4, int(12 * s)), ipady=5, ipadx=6)
        FlatButton(bar, "Open a file…", self.open_file, font=F_SMALL, pady=4).grid(row=1, column=1, sticky="e",
                                                                                   padx=(int(10 * s), 0),
                                                                                   pady=(4, int(12 * s)))
        wrap = tk.Frame(top, bg=BG)
        wrap.grid(row=4, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.box = text_box(wrap, 8)
        self.box.configure(font=(greek_family(app.root), 14))
        self.box.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.box.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.box.configure(yscrollcommand=sb.set)
        foot = tk.Frame(top, bg=BG)
        foot.grid(row=5, column=0, sticky="ew", pady=(int(12 * s), 0))
        self.said = tk.Label(foot, bg=BG, fg=WARN, font=F_SMALL, anchor="w")
        self.said.pack(side="left")
        FlatButton(foot, "Compare", self.done, kind="primary").pack(side="right")
        FlatButton(foot, "Cancel", self.close, kind="ghost").pack(side="right", padx=(0, 8))
        top.bind("<Escape>", lambda e: self.close())
        keys.bind(top, "every.done", lambda e: (self.done(), "break")[1])
        place_center(top, *within_screen(top, int(720 * s), int(560 * s)), window.top)
        style_window(top)
        bring_forward(top, self.name)

    def open_file(self):
        """Put a text file's contents in the box, and its name as the edition's if it has none."""
        path = filedialog.askopenfilename(parent=self.top, title="Open a text file", filetypes=[
            ("Text files", "*.txt *.text *.md"), ("All files", "*.*")])
        if not path:
            return
        try:
            text = textfile.read(path)
        except (OSError, UnicodeError):
            text = "\x00"
        if "\x00" in text:
            self.said.config(text="That can't be read. Save it as plain text (.txt, UTF-8) first.")
            return
        self.box.delete("1.0", "end")
        self.box.insert("1.0", text)
        if not self.name.get().strip():
            self.name.insert(0, os.path.splitext(os.path.basename(path))[0])

    def done(self):
        """Compare with what's been pasted."""
        text, lang = self.box.get("1.0", "end").strip(), self.window.lang
        if not read_plain(text, lang, False).passages:
            self.said.config(text=f"There are no {LANG_NAMES[lang]} words in it yet." if text else "Paste a text first.")
            self.box.focus_set()
            return
        name = self.name.get().strip() or "Another edition"
        self.close()
        self.window.pasted(name, text)

    def close(self):
        """Close it without comparing."""
        self.top.destroy()
