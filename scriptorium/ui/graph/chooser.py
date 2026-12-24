"""The window to choose something of the app's in, to put it on the graph: what kind of thing at the left, and what there
is of it at the right, by what's typed."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import TYPE_CHECKING

from scriptorium.notebook.nodes import GROUPS, KINDS, Offer
from scriptorium.ui.dialogs import bring_forward, place_center, style_window, within_screen
from scriptorium.ui.theme import (BG, F_SMALL, F_UI, MUTED, SURFACE, SURFACE_HI, TEXT, TEXT_DIM, FlatButton, entry, ui_font,
                                  ui_semibold)

if TYPE_CHECKING:
    from scriptorium.ui.graph.pane import GraphPane

WAIT = 220                                              # thousandths of a second after a key before it's looked for
MOST = 80                                               # offered at a time


class Chooser:
    """The window. `on_chosen(of)` is called with what a node of the thing chosen is of. It stays open for the next,
    unless `once`."""
    last = "passage"                                    # the kind that was looked at last

    def __init__(self, pane: GraphPane, on_chosen: Callable[[dict], None], once: bool = False):
        self.pane, self.on_chosen, self.once = pane, on_chosen, once
        self.offers: list[Offer] = []
        self._job = None
        s = pane.s
        top = self.top = tk.Toplevel(pane.mgr.top, bg=BG, padx=int(18 * s), pady=int(14 * s))
        top.title("Put something from Scriptorium on the graph")
        top.transient(pane.mgr.top)
        top.columnconfigure(1, weight=1)
        top.rowconfigure(0, weight=1)
        st = ttk.Style(top)
        st.configure("Kinds.Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT, font=F_UI, borderwidth=0,
                     rowheight=int(25 * s))
        st.map("Kinds.Treeview", background=[("selected", SURFACE_HI)], foreground=[("selected", TEXT)])
        st.layout("Kinds.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        self._list_kinds(s)

        right = tk.Frame(top, bg=BG)
        right.grid(row=0, column=1, sticky="nsew", padx=(int(14 * s), 0))
        right.columnconfigure(0, weight=1)
        right.rowconfigure(3, weight=1)
        self.about = tk.Label(right, bg=BG, fg=TEXT, font=ui_semibold(12), anchor="w", justify="left")
        self.about.grid(row=0, column=0, sticky="ew")
        self.what = tk.Label(right, bg=BG, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        self.what.grid(row=1, column=0, sticky="ew", pady=(int(2 * s), int(6 * s)))
        for lbl in (self.about, self.what):
            lbl.bind("<Configure>", lambda e: e.widget.config(wraplength=max(80, e.width - 4)))
        self.box = entry(right)
        self.box.grid(row=2, column=0, sticky="ew", ipady=int(4 * s), pady=(0, int(8 * s)))
        self._list_offers(right, s)

        bar = tk.Frame(right, bg=BG)
        bar.grid(row=4, column=0, sticky="ew", pady=(int(10 * s), 0))
        FlatButton(bar, "Put it on the graph", self.put, kind="primary").pack(side="right")
        FlatButton(bar, "Close", self.close, kind="ghost").pack(side="right", padx=(0, int(8 * s)))
        self.said = tk.Label(bar, bg=BG, fg=MUTED, font=F_SMALL, anchor="w")
        self.said.pack(side="left", fill="x", expand=True)
        self.box.bind("<KeyRelease>", self._typed)
        self.box.bind("<Down>", lambda e: self._step(1))
        self.box.bind("<Up>", lambda e: self._step(-1))
        top.bind("<Return>", lambda e: self.put())
        top.bind("<Escape>", lambda e: self.close())
        top.protocol("WM_DELETE_WINDOW", self.close)
        kind = self.last if self.last in KINDS else "passage"
        self.kinds.selection_set(kind)
        self.kinds.see(kind)
        style_window(top)
        place_center(top, *within_screen(top, int(780 * s), int(590 * s)), pane.mgr.top)
        bring_forward(top, self.box)

    def _list_kinds(self, s: float):
        t = self.kinds = ttk.Treeview(self.top, style="Kinds.Treeview", show="tree", selectmode="browse")
        t.column("#0", width=int(210 * s), stretch=False)
        t.tag_configure("group", foreground=MUTED, font=ui_semibold(9))
        for group, sources in GROUPS.items():
            t.insert("", "end", iid=group, text=group.upper(), open=True, tags=("group",))
            for source in sources:
                t.insert("", "end", iid=source.kind, text=f"  {source.name}")
        t.grid(row=0, column=0, sticky="ns")
        sb = ttk.Scrollbar(self.top, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=lambda a, b: (sb.grid(row=0, column=0, sticky="nse") if float(b) - float(a) < 1 else
                                                sb.grid_remove(), sb.set(a, b)))
        t.bind("<<TreeviewSelect>>", lambda e: self._chosen_kind())

    def _list_offers(self, parent, s: float):
        f = tk.Frame(parent, bg=SURFACE)
        f.grid(row=3, column=0, sticky="nsew")
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=1)
        t = self.list = tk.Text(f, bg=SURFACE, fg=TEXT, relief="flat", bd=0, highlightthickness=0, wrap="none", cursor="arrow",
                                padx=int(10 * s), pady=int(6 * s), font=F_UI, takefocus=0, width=20, height=6)
        t.tag_configure("name", font=ui_font(12), spacing1=int(5 * s))
        t.tag_configure("about", font=F_SMALL, foreground=TEXT_DIM, spacing3=int(5 * s))
        t.tag_configure("chosen", background=SURFACE_HI)
        t.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(f, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=lambda a, b: (sb.grid(row=0, column=1, sticky="ns") if float(b) - float(a) < 1 else
                                                sb.grid_remove(), sb.set(a, b)))
        t.bind("<ButtonPress-1>", lambda e: (self.choose((int(t.index(f"@{e.x},{e.y}").split(".")[0]) - 1) // 2), "break")[1])
        t.bind("<Double-Button-1>", lambda e: (self.put(), "break")[1])
        t.bind("<B1-Motion>", lambda e: "break")
        self.at = -1

    # ------------------------------------------------------------ choosing
    @property
    def kind(self) -> str:
        """The kind of thing that's chosen at the left."""
        its = self.kinds.selection()
        return its[0] if its and its[0] in KINDS else self.last

    def _chosen_kind(self):
        its = self.kinds.selection()
        if its and its[0] not in KINDS:                 # a group's name: what's under it
            self.kinds.selection_set(next(s.kind for s in GROUPS[its[0]]))
            return
        source = KINDS[self.kind]
        Chooser.last = source.kind
        self.about.config(text=source.about)
        self.what.config(text=source.what)
        self.box.delete(0, "end")
        self.box.focus_set()
        self.look()

    def _typed(self, e):
        if e.keysym in ("Up", "Down", "Return", "Escape"):
            return
        if self._job is not None:
            self.top.after_cancel(self._job)
        self._job = self.top.after(WAIT, self.look)

    def look(self):
        """Offer what there is, by what's typed."""
        self._job = None
        source = KINDS[self.kind]
        self.offers = source.offers(self.pane.sources.things, self.box.get(), MOST)
        t = self.list
        t.config(state="normal")
        t.delete("1.0", "end")
        for n, o in enumerate(self.offers):
            t.insert("end", "\n" * bool(n) + " ".join(o.name.split()) + "\n", ("name", f"o{n}"),
                     " ".join(o.about.split()) or " ", ("about", f"o{n}"))
        t.config(state="disabled")
        t.yview_moveto(0)
        typed = self.box.get().strip()
        self.said.config(text="" if self.offers else "Nothing goes with that." if typed else self._nothing(source.kind))
        self.choose(0)

    @staticmethod
    def _nothing(kind: str) -> str:
        """What to say when there's nothing to offer, and nothing has been typed."""
        return {"quote": "You haven’t saved any quotes yet.", "highlight": "You haven’t highlighted anything yet.",
                "cutout": "You haven’t cut anything out yet.", "written": "You haven’t saved any sentences yet.",
                "translation": "You haven’t translated any sentences yet.", "text": "There are no texts in your library yet.",
                "words": "There are no decks yet."}.get(kind, "Type something to look for.")

    def choose(self, n: int):
        """Choose what's offered, by its number."""
        t = self.list
        t.tag_remove("chosen", "1.0", "end")
        self.at = n if 0 <= n < len(self.offers) else -1
        if self.at >= 0:
            t.tag_add("chosen", f"{2 * self.at + 1}.0", f"{2 * self.at + 3}.0")
            t.see(f"{2 * self.at + 2}.0")
            t.see(f"{2 * self.at + 1}.0")

    def _step(self, by: int):
        if self.offers:
            self.choose(max(0, min(len(self.offers) - 1, self.at + by)))
        return "break"

    def put(self):
        """Put what's chosen on the graph."""
        if self._job is not None:                       # (Enter, before what was typed has been looked for)
            self.top.after_cancel(self._job)
            self.look()
        if self.at < 0:
            return
        offer = self.offers[self.at]
        self.on_chosen(offer.of)
        if self.once:
            self.close()
        elif self.top.winfo_exists():
            self.said.config(text=f"{' '.join(offer.name.split())[:40]}: it’s on the graph.")
            self.box.focus_set()

    def close(self):
        """Close the window."""
        if self._job is not None:
            self.top.after_cancel(self._job)
            self._job = None
        self.top.destroy()
        self.pane.board.c.focus_set()
