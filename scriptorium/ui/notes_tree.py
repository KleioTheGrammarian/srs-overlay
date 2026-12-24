"""The left side of the Notes page: the folders and notes as a tree, whose rows can be dragged into folders and renamed
in place, and what a search finds."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from scriptorium.notebook.files import Entry, inside, is_graph, parent, title
from scriptorium.notebook.index import Found
from scriptorium.notebook.words import by_script
from scriptorium.ui import keys
from scriptorium.ui.bookview import HIT_BG
from scriptorium.ui.platform import bind_right_click
from scriptorium.ui.theme import (ACCENT, ACCENT_HI, BG, F_SMALL, F_UI, MUTED, ON_ACCENT, SELECT_BG, SURFACE, SURFACE_HI,
                                  TEXT, TEXT_DIM,
                                  entry, ui_semibold)

STILL = 6                                               # pixels a press can move and still be a click


class NoteTree:
    """The tree (`tree`, in `frame`). A row's name in it is its path; "" is the top.

    `on_open(path)` is called when a note is clicked, `on_menu(event, path)` on a right-click, `on_rename(path, name)` and
    `on_move(path, folder)` for what they say, `on_delete(path)` for the Delete key, `on_fold()` when a folder was opened
    or shut. `on_drop(path, x, y)` is asked first when something is let go of beside the tree, at this place of the
    screen: it says whether it took it."""

    def __init__(self, parent_frame, s: float, on_open: Callable[[str], None], on_menu: Callable, on_rename: Callable,
                 on_move: Callable, on_delete: Callable, on_fold: Callable,
                 on_drop: Callable[[str, int, int], bool] = lambda path, x, y: False):
        self.s, self.on_drop = s, on_drop
        self.on_open, self.on_rename, self.on_move, self.on_fold = on_open, on_rename, on_move, on_fold
        f = self.frame = tk.Frame(parent_frame, bg=BG)
        f.rowconfigure(0, weight=1)
        f.columnconfigure(0, weight=1)
        st = ttk.Style(f)
        st.configure("Notes.Treeview", background=BG, fieldbackground=BG, foreground=TEXT_DIM, rowheight=int(26 * s),
                     font=F_UI, indent=int(16 * s), borderwidth=0)
        st.map("Notes.Treeview", background=[("selected", SURFACE_HI)], foreground=[("selected", TEXT)])
        st.layout("Notes.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        t = self.tree = ttk.Treeview(f, style="Notes.Treeview", show="tree", selectmode="browse")
        t.column("#0", width=int(200 * s), stretch=True)
        t.tag_configure("folder", font=ui_semibold(10), foreground=TEXT)
        t.tag_configure("graph", foreground=ACCENT_HI)
        t.tag_configure("drop", font=ui_semibold(10), background=ACCENT, foreground=ON_ACCENT)
        t.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(f, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=lambda a, b: (sb.grid(row=0, column=1, sticky="ns") if float(b) - float(a) < 1 else
                                                sb.grid_remove(), sb.set(a, b)))
        self.folders: set[str] = set()
        self.shown: list[tuple[str, bool]] = []
        self._drag: dict | None = None
        self._lit = ""
        self._box: tk.Entry | None = None
        t.bind("<ButtonPress-1>", self._press)
        t.bind("<B1-Motion>", self._motion)
        t.bind("<ButtonRelease-1>", self._release)
        t.bind("<Double-Button-1>", lambda e: "break")
        t.bind("<Return>", lambda e: self._return())
        keys.bind(t, "list.rename", lambda e: self.chosen and self.rename(self.chosen))
        keys.bind(t, "list.delete", lambda e: self.chosen and on_delete(self.chosen))
        t.bind("<<TreeviewOpen>>", lambda e: t.after_idle(on_fold))
        t.bind("<<TreeviewClose>>", lambda e: t.after_idle(on_fold))
        bind_right_click(t, lambda e: self._menu(e, on_menu))

    @property
    def chosen(self) -> str:
        """The row chosen, by its path, or "" if there's none."""
        return (self.tree.selection() or ("",))[0]

    def open_folders(self) -> list[str]:
        """The folders that are open."""
        return [p for p in self.folders if self.tree.item(p, "open")]

    def fill(self, entries: list[Entry], opened: set[str]):
        """Show these folders and notes, with these folders open. Nothing's touched if it shows them already."""
        now = [(e.path, e.folder) for e in entries]
        if now == self.shown:
            return
        t, chosen, top = self.tree, self.chosen, self.tree.yview()[0]
        self.end_rename()
        t.delete(*t.get_children())
        self.shown = now
        self.folders = {p for p, folder in now if folder}
        for path, folder in now:
            name = path.rpartition("/")[2] if folder else title(path)
            t.insert(parent(path), "end", iid=path, text=f" {name}", open=folder and path in opened,
                     tags=("folder",) if folder else ("graph",) if is_graph(path) else ())
        if chosen and t.exists(chosen):
            t.selection_set(chosen)
        t.update_idletasks()
        t.yview_moveto(top)

    def choose(self, path: str):
        """Light up a row, with the folders it's in open."""
        t = self.tree
        if not path or not t.exists(path):
            t.selection_set(())
            return
        t.selection_set(path)
        t.focus(path)
        t.see(path)

    def _return(self):
        if self.chosen in self.folders:
            self._fold(self.chosen)
        elif self.chosen:
            self.on_open(self.chosen)

    def _fold(self, path: str):
        self.tree.item(path, open=not self.tree.item(path, "open"))
        self.on_fold()

    def _menu(self, e, on_menu):
        path = self.tree.identify_row(e.y)
        self.tree.selection_set(path or ())
        on_menu(e, path)

    # ------------------------------------------------------------ dragging
    def _press(self, e):
        t = self.tree
        row = t.identify_row(e.y)
        self.end_rename()
        self._drag = None
        t.focus_set()
        if row and not (row in self.folders and "indicator" in t.identify_element(e.x, e.y)):
            self._drag = {"row": row, "x": e.x, "y": e.y, "on": False}

    def _motion(self, e):
        d, t = self._drag, self.tree
        if d is None:
            return None
        if not d["on"]:
            if abs(e.x - d["x"]) < STILL and abs(e.y - d["y"]) < STILL:
                return "break"
            d["on"] = True
            t.configure(cursor="hand2")
        if e.y < 24:                                    # near the edges: scroll
            t.yview_scroll(-1, "units")
        elif e.y > t.winfo_height() - 24:
            t.yview_scroll(1, "units")
        outside = not 0 <= e.x < t.winfo_width()
        self._light(self.folder_at(e.y) if not outside and self.can_go(d["row"], e.y) else "")
        return "break"

    def _release(self, e):
        d, self._drag = self._drag, None
        if d is None:
            return None
        row = d["row"]
        self._light("")
        self.tree.configure(cursor="")
        if not self.tree.exists(row):
            return None
        if d["on"]:
            if not 0 <= e.x < self.tree.winfo_width():
                self.on_drop(row, e.x_root, e.y_root)
            elif self.can_go(row, e.y):
                self.on_move(row, self.folder_at(e.y))
        elif row in self.folders:
            self._fold(row)
        else:
            self.on_open(row)
        return "break"

    def folder_at(self, y: int) -> str:
        """The folder that something let go of at this height would go in."""
        row = self.tree.identify_row(y)
        return row if row in self.folders else parent(row)

    def can_go(self, path: str, y: int) -> bool:
        """Whether something can be let go of there: not where it is already, nor a folder inside itself."""
        folder = self.folder_at(y)
        return folder != parent(path) and not (path in self.folders and inside(folder, path) and folder)

    def _light(self, folder: str):
        """Light up the folder that something would go in."""
        if self._lit and self._lit != folder and self.tree.exists(self._lit):
            self.tree.item(self._lit, tags=("folder",))
        self._lit = folder
        if folder:
            self.tree.item(folder, tags=("drop",))

    # ------------------------------------------------------------ renaming in place
    def rename(self, path: str):
        """Put a box over a row to type its new name in."""
        t = self.tree
        self.end_rename()
        t.see(path)
        t.update_idletasks()
        spot = t.bbox(path, "#0")
        if not spot:
            return
        depth = path.count("/") + 1
        x = int(spot[0]) if spot[0] > 0 else int(16 * self.s * depth)
        box = self._box = entry(t)
        box.insert(0, path.rpartition("/")[2] if path in self.folders else title(path))
        box.select_range(0, "end")
        box.place(x=x, y=spot[1], width=max(80, t.winfo_width() - x - 2), height=spot[3])
        box.focus_set()

        def done(_=None):
            if self._box is not box:
                return
            name = box.get()
            self.end_rename()
            self.on_rename(path, name)
        box.bind("<Return>", done)
        box.bind("<FocusOut>", done)
        box.bind("<Escape>", lambda e: (self.end_rename(), t.focus_set(), "break")[2])

    def end_rename(self):
        """Take the box away."""
        box, self._box = self._box, None
        if box is not None:
            box.destroy()


class FoundNotes:
    """What a search found (in `frame`): each note's name, its folder and the line, with the words found lit up. `on_open(a
    Found)` is called for the one that's clicked, and `on_tag(tag)` for a #tag."""

    def __init__(self, parent_frame, s: float, family: str, on_open: Callable[[Found], None], on_tag: Callable[[str], None]):
        self.s, self.on_open, self.on_tag = s, on_open, on_tag
        f = self.frame = tk.Frame(parent_frame, bg=BG)
        f.rowconfigure(0, weight=1)
        f.columnconfigure(0, weight=1)
        t = self.t = tk.Text(f, wrap="word", bg=BG, fg=TEXT_DIM, relief="flat", bd=0, highlightthickness=0, width=10, height=4,
                             font=F_SMALL, cursor="arrow", state="disabled", padx=int(4 * s), pady=int(2 * s), insertwidth=0)
        t.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(f, orient="vertical", command=t.yview)
        sb.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=sb.set)
        t.tag_configure("name", font=ui_semibold(10), foreground=TEXT, spacing1=int(8 * s))
        t.tag_configure("folder", foreground=MUTED)
        t.tag_configure("greek", font=(family, 11))
        t.tag_configure("said", foreground=MUTED, spacing1=int(6 * s), spacing3=int(4 * s))
        t.tag_configure("on", background=SURFACE)
        t.tag_configure("now", background=SELECT_BG)
        t.tag_configure("hit", background=HIT_BG, foreground=TEXT)
        self.its: list = []
        self.now = -1
        t.bind("<Motion>", lambda e: self._light("on", self._under(e)))
        t.bind("<Leave>", lambda e: self._light("on", -1))
        t.bind("<ButtonRelease-1>", lambda e: self.open(self._under(e)))

    def show(self, its: list, said: str):
        """Show what was found: Founds, or (a tag, how many notes have it). `said` goes above them."""
        t = self.t
        self.its, self.now = its, -1
        t.configure(state="normal")
        t.delete("1.0", "end")
        t.insert("end", said + "\n", "said")
        for n, x in enumerate(its):
            row = f"row{n}"
            if isinstance(x, tuple):
                t.insert("end", f"#{x[0]}", ("name", row), f"   {x[1]}\n", ("folder", row))
                continue
            t.insert("end", title(x.path), ("name", row))
            where = " · ".join(filter(None, (parent(x.path).replace("/", " › "), "graph" * is_graph(x.path))))
            if where:
                t.insert("end", "   " + where, ("folder", row))
            t.insert("end", "\n", row)
            if x.line:
                start = t.index("end-1c")
                for part, greek in by_script(x.line):
                    t.insert("end", part, ("greek", row) if greek else (row,))
                for a, b in x.marks:
                    t.tag_add("hit", f"{start}+{a}c", f"{start}+{b}c")
                t.insert("end", "\n", row)
        t.configure(state="disabled")
        t.yview_moveto(0)

    def _under(self, e) -> int:
        return next((int(tag[3:]) for tag in self.t.tag_names(f"@{e.x},{e.y}") if tag.startswith("row")), -1)

    def _light(self, tag: str, n: int):
        t = self.t
        t.tag_remove(tag, "1.0", "end")
        ends = t.tag_ranges(f"row{n}") if n >= 0 else ()
        if ends:
            t.tag_add(tag, ends[0], ends[-1])
        t.config(cursor="hand2" if ends else "arrow")

    def step(self, by: int):
        """Go to the next one, or the one before."""
        if self.its:
            self.now = max(0, min(len(self.its) - 1, self.now + by))
            self._light("now", self.now)
            self.t.see(self.t.tag_ranges(f"row{self.now}")[-1])

    def open(self, n: int | None = None):
        """Open one, by its number, or the one it's at."""
        n = max(0, self.now) if n is None else n
        if not 0 <= n < len(self.its):
            return
        self.now = n
        self._light("now", n)
        its = self.its[n]
        if isinstance(its, tuple):
            self.on_tag(its[0])
        else:
            self.on_open(its)
