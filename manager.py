"""The management window: decks, cards, statistics and settings."""
from __future__ import annotations

import glob
import json
import os
import re
import time
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

import win32 as w32
from charts import BarChart
import ankifile
from dialogs import (AnkiImportDialog, CreditsWindow, ImportDialog, ask_text, set_start_with_windows,
                     starts_with_windows, style_window)
from dictionary_page import DictionaryPage
from grammar_page import GrammarPage
from library_page import LibraryPage
from mnemotype_page import MnemoTypePage
from production_page import ProductionPage
from scheduler import (DAY, RATING_LABELS, STRUGGLING_DIFFICULTY, band_name, format_gap,
                       recall_chance)
from store import deck_order
from vocab import LEVEL_HINTS, LEVEL_NAMES, level_colors
from theme import (ACCENT, BG, F_LABEL, F_SMALL, F_SMALL_BOLD, F_TITLE, F_UI, LINE, MUTED,
                   ON_COLOR, RATING_COLORS, SURFACE, SURFACE_HI, TEXT, TEXT_DIM, FlatButton,
                   check_images, entry, text_box)

SIDEBAR = "#16171B"
ALL = "__all__"
FILTER_CHIPS = [("all", "All"), ("due", "Due"), ("new", "New"), ("learning", "Learning"),
                ("review", "Review"), ("struggling", "Struggling"), ("off", "Turned off")]
OFF_FG = "#6B6D78"          # rows of cards and decks that are turned off
COLUMNS = [  # key, title, width, stretch
    ("front", "Front", 230, True), ("back", "Back", 230, True), ("deck", "Deck", 120, False),
    ("next", "Next", 72, False), ("gap", "Gap", 70, False), ("difficulty", "Difficulty", 70, False),
    ("reps", "Reviews", 62, False), ("lapses", "Lapses", 56, False),
]


def one_line(text: str, limit: int = 80) -> str:
    t = " ⏎ ".join(line.strip() for line in text.splitlines() if line.strip())
    return t if len(t) <= limit else t[: limit - 1] + "…"


def pretty_deck(name: str) -> str:
    return name.replace("::", " › ")


def short_deck(name: str) -> str:
    return name.split("::")[-1]


def menu(parent) -> tk.Menu:
    return tk.Menu(parent, tearoff=0, bg=SURFACE, fg=TEXT, activebackground=ACCENT,
                   activeforeground="#FFFFFF", font=F_UI, bd=0, relief="flat")


class Chip(tk.Label):
    """Toggle chip used for the card filters and the sidebar navigation."""

    def __init__(self, parent, text, command, bg_off, **kw):
        super().__init__(parent, text=text, bg=bg_off, fg=MUTED, cursor="hand2", **kw)
        self.bg_off, self.on, self.command = bg_off, False, command
        self.bind("<Enter>", lambda e: self.on or self.config(fg=TEXT))
        self.bind("<Leave>", lambda e: self.on or self.config(fg=MUTED))
        self.bind("<ButtonRelease-1>", lambda e: self.command())

    def set(self, on: bool):
        self.on = on
        self.config(bg=SURFACE_HI if on else self.bg_off, fg=TEXT if on else MUTED)


class Manager:
    def __init__(self, app):
        self.app = app
        s = self.s = app.scale
        self.deck: str | None = None          # selected deck (None = all cards)
        self.page = "cards"
        self.filter = "all"
        self.sort, self.sort_desc = "next", False
        self._search_job = None
        self._open_nodes: set[str] | None = None

        top = self.top = tk.Toplevel(app.root, bg=BG)
        top.title("Scriptorium")
        top.minsize(int(980 * s), int(560 * s))
        top.protocol("WM_DELETE_WINDOW", self.hide)
        top.columnconfigure(1, weight=1)
        top.rowconfigure(0, weight=1)
        self._style()

        self._build_sidebar()
        self.main = tk.Frame(top, bg=BG)
        self.main.grid(row=0, column=1, sticky="nsew")
        self.main.rowconfigure(0, weight=1)
        self.main.columnconfigure(0, weight=1)
        self.pages = {
            "typing": MnemoTypePage(self, self.main),
            "production": ProductionPage(self, self.main),
            "cards": CardsPage(self, self.main),
            "library": LibraryPage(self, self.main),
            "dicts": DictionaryPage(self, self.main),
            "grammars": GrammarPage(self, self.main),
            "stats": StatsPage(self, self.main),
            "settings": SettingsPage(self, self.main),
        }
        for p in self.pages.values():
            p.frame.grid(row=0, column=0, sticky="nsew")

        top.bind("<Control-f>", lambda e: self._find())
        top.bind("<Control-n>", lambda e: self.app.open_card_dialog(deck=self.deck))
        w, h = int(1240 * s), int(760 * s)
        top.geometry(f"{w}x{h}+{(top.winfo_screenwidth() - w) // 2}"
                     f"+{max(0, (top.winfo_screenheight() - h) // 3)}")
        style_window(top)
        self.show_page("cards")

    def _style(self):
        st = ttk.Style(self.top)
        s = self.s
        st.configure("Side.Treeview", background=SIDEBAR, fieldbackground=SIDEBAR, foreground=TEXT_DIM,
                     rowheight=int(28 * s), font=F_UI, indent=int(14 * s), borderwidth=0)
        st.map("Side.Treeview", background=[("selected", SURFACE_HI)],
               foreground=[("selected", TEXT)])
        st.layout("Side.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

    # ------------------------------------------------------------ sidebar
    def _build_sidebar(self):
        s = self.s
        sb = self.sidebar = tk.Frame(self.top, bg=SIDEBAR, width=int(270 * s), padx=int(14 * s),
                                     pady=int(16 * s))
        sb.grid(row=0, column=0, sticky="ns")
        sb.grid_propagate(False)
        sb.columnconfigure(0, weight=1)
        sb.rowconfigure(4, weight=1)

        tk.Label(sb, text="Scriptorium", bg=SIDEBAR, fg=TEXT, font=("Segoe UI Semibold", 13)
                 ).grid(row=0, column=0, sticky="w", padx=(4, 0))
        rv = tk.Frame(sb, bg=SIDEBAR)
        rv.grid(row=1, column=0, sticky="ew", pady=(int(14 * s), int(10 * s)))
        self.review_btn = FlatButton(rv, "Review now", lambda: self.app.review_now(deck=self.deck),
                                     kind="primary", pady=int(7 * s))
        self.review_btn.pack(fill="x")
        # cards you've studied only, never new ones; when none are due, practice
        self.seen_btn = FlatButton(rv, "Review seen cards", lambda: self.app.review_seen(deck=self.deck),
                                   font=F_SMALL, pady=int(4 * s))
        self.seen_btn.pack(fill="x", pady=(int(6 * s), 0))

        nav = tk.Frame(sb, bg=SIDEBAR)
        nav.grid(row=2, column=0, sticky="ew")
        self.nav = {}
        for key, text in (("typing", "MnemoType"), ("production", "Production [EXPERIMENTAL]"), ("cards", "Cards"),
                          ("library", "Library"), ("dicts", "Dictionaries"),
                          ("grammars", "Grammars"), ("stats", "Statistics"), ("settings", "Settings")):
            c = Chip(nav, text, lambda k=key: self.show_page(k), SIDEBAR, font=F_UI,
                     anchor="w", padx=int(10 * s), pady=int(5 * s))
            c.pack(fill="x", pady=1)
            self.nav[key] = c

        head = tk.Frame(sb, bg=SIDEBAR)
        head.grid(row=3, column=0, sticky="ew", pady=(int(18 * s), int(4 * s)))
        tk.Label(head, text="DECKS", bg=SIDEBAR, fg=MUTED, font=F_SMALL_BOLD).pack(side="left", padx=(4, 0))
        tk.Label(head, text="due  total", bg=SIDEBAR, fg=MUTED, font=F_SMALL).pack(side="right", padx=(0, 4))
        imp = FlatButton(head, "+ Import", self.import_menu, kind="ghost", font=F_SMALL, padx=6, pady=1)
        imp.pack(side="right", padx=(0, 8))

        wrap = tk.Frame(sb, bg=SIDEBAR)
        wrap.grid(row=4, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.chk = check_images(self.top, s)        # tick boxes: unticked = turned off
        self._deck_state: dict[str, str] = {}
        t = self.tree = ttk.Treeview(wrap, style="Side.Treeview", columns=("due", "total"),
                                     show="tree", selectmode="browse")
        t.column("#0", width=int(150 * s), stretch=True)
        t.column("due", width=int(36 * s), anchor="e", stretch=False)
        t.column("total", width=int(42 * s), anchor="e", stretch=False)
        t.tag_configure("paused", foreground=OFF_FG)
        t.tag_configure("all", font=("Segoe UI Semibold", 10))
        t.grid(row=0, column=0, sticky="nsew")
        ysb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=lambda a, b: (ysb.grid() if float(b) - float(a) < 1 else ysb.grid_remove(),
                                                ysb.set(a, b)))
        ysb.grid(row=0, column=1, sticky="ns")
        t.bind("<<TreeviewSelect>>", self._deck_selected)
        t.bind("<Button-3>", self._deck_menu)
        t.bind("<Button-1>", self._deck_click)

        self.pause_lbl = tk.Label(sb, bg=SIDEBAR, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        self.pause_lbl.grid(row=5, column=0, sticky="ew", pady=(int(10 * s), 0), padx=(4, 0))
        self.pause_btn = FlatButton(sb, "", self._toggle_pause, kind="normal", font=F_SMALL, pady=3)
        self.pause_btn.grid(row=6, column=0, sticky="w", pady=(4, 0), padx=(4, 0))

    def refresh_tree(self):
        t, store, now = self.tree, self.app.store, time.time()
        counts = store.deck_counts(now)
        paused = store.paused()
        if self._open_nodes is None:
            self._open_nodes = set()
            first_time = True
        else:
            self._open_nodes = {i for i in self._all_items() if t.item(i, "open")}
            first_time = False

        agg: dict[str, list] = {}
        leaf_paused: dict[str, list[bool]] = {}
        for deck, (due, new, total, _off) in counts.items():
            parts = deck.split("::")
            for i in range(1, len(parts) + 1):
                node = "::".join(parts[:i])
                a = agg.setdefault(node, [0, 0, 0])
                a[0] += due
                a[1] += new
                a[2] += total
                leaf_paused.setdefault(node, []).append(deck in paused)

        t.delete(*t.get_children())
        tot = [sum(v[0] for v in counts.values()), sum(v[2] for v in counts.values())]
        t.insert("", "end", iid=ALL, text=" All cards", image=self.chk["blank"],
                 values=(tot[0] or "", tot[1]), tags=("all",))
        self._deck_state = {}
        for node in sorted(agg, key=deck_order):
            parent = node.rsplit("::", 1)[0] if "::" in node else ""
            due, _, total = agg[node]
            offs = leaf_paused[node]
            state = "off" if all(offs) else "mixed" if any(offs) else "on"
            self._deck_state[node] = state
            t.insert(parent, "end", iid=node, text=" " + short_deck(node), image=self.chk[state],
                     values=(due or "", total), tags=("paused",) if state == "off" else (),
                     open=first_time or node in self._open_nodes)
        sel = self.deck or ALL
        if t.exists(sel):
            t.selection_set(sel)
            t.see(sel)
        else:
            self.deck = None
            t.selection_set(ALL)

    def _all_items(self, parent=""):
        for i in self.tree.get_children(parent):
            yield i
            yield from self._all_items(i)

    def _deck_selected(self, _=None):
        sel = self.tree.selection()
        new = None if not sel or sel[0] == ALL else sel[0]
        if new != self.deck:
            self.deck = new
            self.refresh_page()

    def _deck_click(self, e):
        """A click on a deck's tick box turns the deck (and the decks under it) on or off."""
        t = self.tree
        row = t.identify_row(e.y)
        if not row or row == ALL or t.identify_element(e.x, e.y) != "image":
            return None
        self.set_paused(row, self._deck_state.get(row) == "on")
        return "break"

    def _deck_menu(self, e):
        row = self.tree.identify_row(e.y)
        if not row:
            return
        self.tree.selection_set(row)
        self._deck_selected()
        m = menu(self.top)
        if row == ALL:
            m.add_command(label="Review now", command=lambda: self.app.review_now())
            m.add_command(label="Review seen cards", command=lambda: self.app.review_seen())
            m.add_command(label="Export all cards…", command=lambda: self.export(None))
            m.add_command(label="Export all for Anki…", command=lambda: self.export_anki(None))
        else:
            on = self._deck_state.get(row) == "on"
            m.add_command(label="Review this deck now", command=lambda: self.app.review_now(deck=row))
            m.add_command(label="Review its seen cards", command=lambda: self.app.review_seen(deck=row))
            m.add_command(label="Add card here…", command=lambda: self.app.open_card_dialog(deck=row))
            m.add_separator()
            m.add_command(label="Turn this deck off" if on else "Turn this deck on",
                          command=lambda: self.set_paused(row, on))
            m.add_command(label="Rename…", command=lambda: self.rename_deck(row))
            m.add_command(label="Export…", command=lambda: self.export(row))
            m.add_command(label="Export for Anki…", command=lambda: self.export_anki(row))
            m.add_command(label="Reset progress…", command=lambda: self.reset_deck(row))
            m.add_separator()
            m.add_command(label="Delete deck…", command=lambda: self.delete_deck(row))
        m.tk_popup(e.x_root, e.y_root)

    # ------------------------------------------------------------ deck actions
    def set_paused(self, deck: str, on: bool):
        self.app.store.set_paused(deck, on)
        self.app.changed()

    def rename_deck(self, deck: str):
        new = ask_text(self.app, self.top, "Rename deck",
                       "New name (use :: to nest decks, e.g. Greek::Chapter 1)", deck)
        if new and new != deck:
            self.app.store.rename_deck(deck, new)
            if self.deck and (self.deck == deck or self.deck.startswith(deck + "::")):
                self.deck = new + self.deck[len(deck):]
            self.app.changed()

    def reset_deck(self, deck: str):
        ids = self.app.store.card_ids(deck)
        if messagebox.askyesno("Reset progress", f"Make all {len(ids)} cards in "
                               f"“{pretty_deck(deck)}” new again?\nTheir past reviews stay "
                               "in the statistics.", parent=self.top):
            self.app.store.reset(ids)
            self.app.changed()

    def delete_deck(self, deck: str):
        n = len(self.app.store.card_ids(deck))
        if messagebox.askyesno("Delete deck", f"Delete “{pretty_deck(deck)}” and its {n} cards, "
                               "including their review history?\nThis can't be undone.",
                               icon="warning", parent=self.top):
            self.app.store.delete_deck(deck)
            self.deck = None
            self.app.changed()

    def export(self, deck: str | None):
        name = (short_deck(deck) if deck else "all cards") + ".tsv"
        path = filedialog.asksaveasfilename(parent=self.top, title="Export cards", initialfile=name,
                                            defaultextension=".tsv",
                                            filetypes=[("Tab-separated", "*.tsv")])
        if path:
            n = self.app.store.export_tsv(path, deck)
            messagebox.showinfo("Export", f"Saved {n} cards to\n{path}", parent=self.top)

    def export_anki(self, deck: str | None):
        """An .apkg that Anki (desktop, AnkiDroid, AnkiMobile) imports: the words
        only, as new cards in decks of the same names."""
        cards = self.app.store.card_texts(deck)
        if not cards:
            messagebox.showinfo("Export for Anki", "There are no cards to export.", parent=self.top)
            return
        stem = short_deck(deck) if deck else "all cards"
        stem = re.sub(r'[\\/:*?"<>|]', "_", stem if stem.startswith("[anki-") else f"[anki-{stem}]")
        path = filedialog.asksaveasfilename(parent=self.top, title="Export for Anki",
                                            initialfile=stem + ".apkg", defaultextension=".apkg",
                                            filetypes=[("Anki deck package", "*.apkg")])
        if not path:
            return
        try:
            n = ankifile.write_package(path, cards)
        except OSError as e:
            messagebox.showerror("Export for Anki", f"Couldn't save the file:\n{e}", parent=self.top)
            return
        messagebox.showinfo("Export for Anki", f"Saved {n} cards to\n{path}\n\nOpen it with Anki, or "
                            "import it in AnkiDroid or AnkiMobile. The cards start as new there: "
                            "progress isn't included.", parent=self.top)

    def import_menu(self, widget=None):
        m = menu(self.top)
        m.add_command(label="Files…", command=self.import_files)
        m.add_command(label="A whole folder…", command=self.import_folder)
        m.add_separator()
        m.add_command(label="From Anki (.apkg, .txt)…", command=self.import_anki)
        x, y = self.top.winfo_pointerxy()
        m.tk_popup(x, y)

    def import_anki(self):
        paths = filedialog.askopenfilenames(
            parent=self.top, title="Import from Anki",
            filetypes=[("Anki decks", "*.apkg *.colpkg *.txt"), ("All files", "*.*")])
        if not paths:
            return
        found, problems = [], []
        self.top.configure(cursor="watch")
        self.top.update_idletasks()
        try:
            for p in paths:
                try:
                    found.append((p, ankifile.read_file(p)))
                except Exception as e:          # a damaged or foreign file: say so, keep the rest
                    problems.append(f"{os.path.basename(p)}: {e}")
        finally:
            self.top.configure(cursor="")
        if not any(r.cards for _, r in found):
            messagebox.showinfo("Import from Anki", "\n".join(problems) or "No cards found in "
                                + ("that file." if len(paths) == 1 else "those files."), parent=self.top)
            return
        AnkiImportDialog(self.app, self.top, [f for f in found if f[1].cards], problems)

    def import_files(self):
        paths = filedialog.askopenfilenames(
            parent=self.top, title="Import cards",
            filetypes=[("Card files", "*.csv *.tsv *.txt"), ("All files", "*.*")])
        if paths:
            ImportDialog(self.app, self.top, list(paths), os.path.basename(os.path.dirname(paths[0])))

    def import_folder(self):
        folder = filedialog.askdirectory(parent=self.top, title="Import every card file in a folder")
        if not folder:
            return
        paths = sorted(p for ext in ("csv", "tsv", "txt") for p in glob.glob(os.path.join(folder, f"*.{ext}")))
        if not paths:
            messagebox.showinfo("Import", "No .csv, .tsv or .txt files in that folder.", parent=self.top)
            return
        ImportDialog(self.app, self.top, paths, os.path.basename(folder))

    # ------------------------------------------------------------ pause
    def _toggle_pause(self):
        self.app.toggle_pause()

    def refresh_pause(self):
        if self.app.is_paused():
            until = datetime.fromtimestamp(self.app.paused_until).strftime("%H:%M")
            self.pause_lbl.config(text=f"Pop-ups paused until {until}")
            self.pause_btn.config(text="Resume")
        else:
            nxt = self.app.next_popup_at - time.time()
            when = "soon" if nxt <= 60 else f"in {format_gap(nxt)}"
            if self.app.held_back:
                self.pause_lbl.config(text=f"Cards waiting: {self.app.held_back}")
            else:
                self.pause_lbl.config(text=f"Pop-ups on · next check {when}")
            self.pause_btn.config(text="Pause for 1 hour")

    # ------------------------------------------------------------ pages
    def show_page(self, key: str):
        self.page = key
        for k, chip in self.nav.items():
            chip.set(k == key)
        self.pages[key].frame.tkraise()
        self.refresh_page()

    def _find(self):
        """Ctrl+F: the search box of the dictionary or grammar being read, else the cards'."""
        page = self.pages.get(self.page)
        if self.page in ("dicts", "grammars") and page.showing == "view":
            page.focus_search()
        elif self.page == "production":
            return                          # (nothing to search, and the box may be being typed in)
        else:
            self.pages["cards"].focus_search()

    def refresh_page(self):
        self.pages[self.page].refresh()

    def refresh(self):
        due = self.app.store.due_count(time.time(), self.deck) if self.deck else \
            self.app.store.due_count(time.time())
        self.review_btn.config(text=f"Review now  ·  {due} for today" if due else "Review now")
        seen = self.app.store.seen_due_count(time.time(), self.deck or None)
        self.seen_btn.config(text=f"Review seen cards  ·  {seen} due" if seen else "Practise seen cards")
        self.refresh_tree()
        self.refresh_pause()
        self.refresh_page()

    def show(self):
        self.refresh()
        self.top.deiconify()
        self.top.lift()
        self.top.focus_force()

    def hide(self):
        self.top.withdraw()
        if not self.app.told_about_tray:
            self.app.told_about_tray = True
            self.app.shell.balloon("Still running", "Scriptorium keeps popping up cards "
                                   "from the tray. Right-click the icon to quit.")


# ====================================================================== cards

class CardsPage:
    def __init__(self, mgr: Manager, parent):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        f = self.frame = tk.Frame(parent, bg=BG, padx=int(22 * s), pady=int(16 * s))
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=1)
        self.loaded: tuple | None = None     # (id, front, back, deck) shown in the editor

        head = tk.Frame(f, bg=BG)
        head.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.title = tk.Label(head, bg=BG, fg=TEXT, font=F_TITLE, anchor="w")
        self.title.pack(side="left")
        self.sub = tk.Label(head, bg=BG, fg=MUTED, font=F_UI)
        self.sub.pack(side="left", padx=(14, 0), pady=(6, 0))
        FlatButton(head, "Add card", lambda: self.app.open_card_dialog(deck=self.mgr.deck),
                   kind="primary").pack(side="right")
        FlatButton(head, "Import…", self.mgr.import_menu).pack(side="right", padx=(0, 8))

        bar = tk.Frame(f, bg=BG)
        bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(int(14 * s), int(10 * s)))
        self.search = entry(bar, width=28)
        self.search.pack(side="left", ipady=5, ipadx=6)
        self._placeholder("Search  (Ctrl+F)")
        self.search.bind("<KeyRelease>", self._search_changed)
        self.search.bind("<Escape>", lambda e: (self.search.delete(0, "end"), self.refresh()))
        chips = tk.Frame(bar, bg=BG)
        chips.pack(side="left", padx=(int(14 * s), 0))
        self.chips = {}
        for key, text in FILTER_CHIPS:
            c = Chip(chips, text, lambda k=key: self.set_filter(k), BG, font=F_SMALL,
                     padx=int(9 * s), pady=int(4 * s))
            c.pack(side="left", padx=(0, 2))
            self.chips[key] = c
        self.chips["all"].set(True)
        self.count = tk.Label(bar, bg=BG, fg=MUTED, font=F_SMALL)
        self.count.pack(side="right")

        table = tk.Frame(f, bg=SURFACE)
        table.grid(row=2, column=0, sticky="nsew")
        table.columnconfigure(0, weight=1)
        table.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(table, columns=[c[0] for c in COLUMNS], show="tree headings",
                                 selectmode="extended")
        # the tree column holds just the tick box: unticked = turned off
        self.tree.column("#0", width=int(44 * s), minwidth=int(44 * s), stretch=False)
        self.tree.heading("#0", text="On", anchor="w")
        for key, title, width, stretch in COLUMNS:
            self.tree.heading(key, text=title, anchor="w", command=lambda k=key: self.sort_by(k))
            self.tree.column(key, width=int(width * s), minwidth=int(40 * s), anchor="w",
                             stretch=stretch)
        self.tree.tag_configure("struggling", foreground="#F2A33C")
        self.tree.tag_configure("off", foreground=OFF_FG)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.load_editor())
        self.tree.bind("<Delete>", lambda e: self.delete())
        self.tree.bind("<Button-1>", self._click)
        self.tree.bind("<space>", lambda e: (self.toggle_selected(), "break")[1])
        self.empty = tk.Label(table, bg=SURFACE, fg=MUTED, font=("Segoe UI", 10, "italic"))

        self.editor = Editor(self, f)
        self.editor.frame.grid(row=2, column=1, sticky="nsew", padx=(int(14 * s), 0))
        self._sort_headings()

    def _placeholder(self, text):
        e = self.search

        def show(_=None):
            if not e.get():
                e.insert(0, text)
                e.config(fg=MUTED)
                e._ph = True

        def hide(_=None):
            if getattr(e, "_ph", False):
                e.delete(0, "end")
                e.config(fg=TEXT)
                e._ph = False

        e.bind("<FocusIn>", hide, add="+")
        e.bind("<FocusOut>", show, add="+")
        show()

    def focus_search(self):
        self.mgr.show_page("cards")
        self.search.focus_set()

    def search_text(self) -> str:
        return "" if getattr(self.search, "_ph", False) else self.search.get().strip()

    def _search_changed(self, _=None):
        if self.mgr._search_job:
            self.frame.after_cancel(self.mgr._search_job)
        self.mgr._search_job = self.frame.after(150, self.refresh)

    def set_filter(self, key):
        self.mgr.filter = key
        for k, c in self.chips.items():
            c.set(k == key)
        self.refresh()

    def sort_by(self, key):
        m = self.mgr
        if m.sort == key:
            m.sort_desc = not m.sort_desc
        else:
            m.sort, m.sort_desc = key, False
        self._sort_headings()
        self.refresh()

    def _sort_headings(self):
        for key, title, *_ in COLUMNS:
            arrow = (" ▼" if self.mgr.sort_desc else " ▲") if key == self.mgr.sort else ""
            self.tree.heading(key, text=title + arrow)

    def refresh(self):
        m, store, now = self.mgr, self.app.store, time.time()
        deck = m.deck
        self.title.config(text=pretty_deck(deck) if deck else "All cards")
        st = store.stats(now, deck)
        paused_decks = store.paused()
        paused = deck and all(d in paused_decks for d in store.decks()
                              if d == deck or d.startswith(deck + "::"))
        bits = [f"{st['total']} cards", f"{st['review_due']} due", f"{st['new']} not started"]
        if paused:
            bits.append("turned off")
        self.sub.config(text="  ·  ".join(bits))

        sel = set(self.tree.selection())
        yview = self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        cards = store.search(self.search_text(), deck, m.filter, m.sort, m.sort_desc, now)
        for c in cards:
            sc = c.sched
            if sc.state == "new":
                nxt, gap, diff = "new", "", ""
            else:
                nxt = "now" if sc.due <= now else format_gap(sc.due - now)
                gap = format_gap(sc.interval * DAY) if sc.state == "review" else "learning"
                diff = f"{sc.difficulty:.1f}"
            struggling = sc.lapses >= 3 or (sc.state == "review" and sc.difficulty >= STRUGGLING_DIFFICULTY)
            off = c.off or c.deck in paused_decks
            tags = ("off",) if off else ("struggling",) if struggling else ()
            self.tree.insert("", "end", iid=str(c.id), tags=tags, image=self.mgr.chk["off" if off else "on"],
                             values=(one_line(c.front), one_line(c.back, 70), short_deck(c.deck),
                                     nxt, gap, diff, sc.reps or "", sc.lapses or ""))
        keep = [i for i in sel if self.tree.exists(i)]
        if keep:
            self.tree.selection_set(keep)
        self.tree.yview_moveto(yview)
        self.count.config(text=f"Showing {len(cards)}")
        if cards:
            self.empty.place_forget()
        else:
            msg = ("No cards match." if self.search_text() or m.filter != "all"
                   else "No cards here yet. Add one, or import a file.")
            self.empty.config(text=msg)
            self.empty.place(relx=0.5, rely=0.35, anchor="center")
        self.load_editor(keep_dirty=True)

    def selected_ids(self) -> list[int]:
        return [int(i) for i in self.tree.selection()]

    def _click(self, e):
        """A click on a card's tick box turns it on or off (the row isn't selected)."""
        t = self.tree
        row = t.identify_row(e.y)
        if not row or t.identify_element(e.x, e.y) != "image":
            return None
        self.set_off([int(row)], "off" not in t.item(row, "tags"))
        return "break"

    def toggle_selected(self):
        ids = self.selected_ids()
        if ids:
            any_on = any("off" not in self.tree.item(str(i), "tags") for i in ids)
            self.set_off(ids, any_on)

    def set_off(self, ids: list[int], off: bool):
        store = self.app.store
        if not off:
            paused = store.paused()
            blocked = sorted({c.deck for c in map(store.get, ids) if c and c.deck in paused})
            if blocked:
                self.count.config(text=f"{short_deck(blocked[0])} is turned off: tick it in the deck list")
                return
        store.set_off(ids, off)
        self.app.changed()

    def load_editor(self, keep_dirty: bool = False):
        self.editor.load(self.selected_ids(), keep_dirty)

    def delete(self, ids=None):
        ids = ids or self.selected_ids()
        if not ids:
            return
        what = "this card" if len(ids) == 1 else f"these {len(ids)} cards"
        if messagebox.askyesno("Delete", f"Delete {what} and their review history?\n"
                               "This can't be undone.", icon="warning", parent=self.mgr.top):
            self.app.store.delete(ids)
            self.app.changed()


class Editor:
    """Right-hand panel: edit one card, or act on several."""

    def __init__(self, page: CardsPage, parent):
        self.page, self.app = page, page.app
        s = self.s = page.s
        f = self.frame = tk.Frame(parent, bg=SURFACE, width=int(330 * s), padx=int(16 * s),
                                  pady=int(14 * s))
        f.grid_propagate(False)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=1)
        self.loaded = None

        self.empty = tk.Label(f, text="Select a card to edit it.\nShift- or Ctrl-click to "
                              "select several.", bg=SURFACE, fg=MUTED, font=F_UI, justify="center")

        # single card
        one = self.one = tk.Frame(f, bg=SURFACE)
        one.columnconfigure(0, weight=1)
        self.badge = tk.Label(one, bg=SURFACE, fg=MUTED, font=F_SMALL_BOLD, anchor="w")
        self.badge.grid(row=0, column=0, sticky="ew")
        tk.Label(one, text="Deck", bg=SURFACE, fg=MUTED, font=F_SMALL).grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.deck = ttk.Combobox(one)
        self.deck.grid(row=2, column=0, sticky="ew", pady=(3, 8))
        tk.Label(one, text="Front", bg=SURFACE, fg=MUTED, font=F_SMALL).grid(row=3, column=0, sticky="w")
        self.front = text_box(one, 3)
        self.front.configure(bg=BG, font=("Segoe UI", 12))
        self.front.grid(row=4, column=0, sticky="ew", pady=(3, 8))
        tk.Label(one, text="Back", bg=SURFACE, fg=MUTED, font=F_SMALL).grid(row=5, column=0, sticky="w")
        self.back = text_box(one, 4)
        self.back.configure(bg=BG)
        self.back.grid(row=6, column=0, sticky="ew", pady=(3, 8))
        row = tk.Frame(one, bg=SURFACE)
        row.grid(row=7, column=0, sticky="ew")
        btns = tk.Frame(row, bg=SURFACE)
        btns.pack(fill="x")
        self.save_btn = FlatButton(btns, "Save", self.save, kind="primary", pady=4)
        self.save_btn.pack(side="left")
        self.status = tk.Label(btns, text="Ctrl+S", bg=SURFACE, fg=MUTED, font=F_SMALL)
        self.status.pack(side="left", padx=(10, 0))
        # every sentence in your texts with the card's word in it (places_window.py)
        self.find_btn = FlatButton(btns, "Find in texts", self.find_in_texts, pady=4)
        self.find_btn.pack(side="right")
        self.find_btn.bind("<Enter>", lambda e: self._find_hint(True), add="+")
        self.find_btn.bind("<Leave>", lambda e: self._find_hint(False), add="+")
        self.find_note = tk.Label(row, bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="w", justify="left",
                                  wraplength=int(290 * s))
        self.find_unit, self.find_why = "", ""
        for w in (self.front, self.back):
            w.bind("<Control-s>", lambda e: (self.save(), "break")[1])
            w.bind("<KeyRelease>", lambda e: self._dirty_hint())
        self.deck.bind("<Control-s>", lambda e: (self.save(), "break")[1])

        self.info = tk.Frame(one, bg=SURFACE)
        self.info.grid(row=8, column=0, sticky="ew", pady=(14, 0))
        tk.Label(one, text="HISTORY", bg=SURFACE, fg=MUTED, font=F_SMALL_BOLD).grid(
            row=9, column=0, sticky="w", pady=(14, 4))
        self.hist = tk.Frame(one, bg=SURFACE)
        self.hist.grid(row=10, column=0, sticky="ew")
        acts = tk.Frame(one, bg=SURFACE)
        acts.grid(row=11, column=0, sticky="ew", pady=(14, 0))
        FlatButton(acts, "Reset progress", lambda: self.reset(), kind="ghost", font=F_SMALL,
                   padx=8, pady=3).pack(side="left")
        FlatButton(acts, "Delete", lambda: self.page.delete(), kind="ghost", font=F_SMALL,
                   padx=8, pady=3).pack(side="right")

        # several cards
        many = self.many = tk.Frame(f, bg=SURFACE)
        many.columnconfigure(0, weight=1)
        self.many_lbl = tk.Label(many, bg=SURFACE, fg=TEXT, font=("Segoe UI Semibold", 12), anchor="w")
        self.many_lbl.grid(row=0, column=0, sticky="ew")
        tk.Label(many, text="Move to deck", bg=SURFACE, fg=MUTED, font=F_SMALL).grid(
            row=1, column=0, sticky="w", pady=(14, 0))
        self.move_deck = ttk.Combobox(many)
        self.move_deck.grid(row=2, column=0, sticky="ew", pady=(3, 6))
        FlatButton(many, "Move", self.move, pady=4).grid(row=3, column=0, sticky="w")
        offs = tk.Frame(many, bg=SURFACE)
        offs.grid(row=6, column=0, sticky="w", pady=(18, 0))
        FlatButton(offs, "Turn off", lambda: self.page.set_off(self.page.selected_ids(), True),
                   pady=4).pack(side="left")
        FlatButton(offs, "Turn on", lambda: self.page.set_off(self.page.selected_ids(), False),
                   pady=4).pack(side="left", padx=(6, 0))
        FlatButton(many, "Reset progress", lambda: self.reset(), pady=4).grid(
            row=4, column=0, sticky="w", pady=(18, 6))
        FlatButton(many, "Delete", lambda: self.page.delete(), pady=4).grid(row=5, column=0, sticky="w")

    def _show(self, which):
        for w in (self.empty, self.one, self.many):
            w.grid_forget()
        if which is self.empty:
            which.grid(row=0, column=0)
        else:
            which.grid(row=0, column=0, sticky="new")

    def is_dirty(self) -> bool:
        if not self.loaded:
            return False
        _, front, back, deck = self.loaded
        return (self.front.get("1.0", "end-1c").strip() != front
                or self.back.get("1.0", "end-1c").strip() != back
                or self.deck.get().strip() != deck)

    def _dirty_hint(self):
        self.status.config(text="Unsaved changes" if self.is_dirty() else "Ctrl+S",
                           fg=TEXT if self.is_dirty() else MUTED)

    def load(self, ids: list[int], keep_dirty: bool = False):
        decks = self.app.store.decks()
        if not ids:
            self.loaded = None
            self._show(self.empty)
            return
        if len(ids) > 1:
            self.loaded = None
            self.many_lbl.config(text=f"{len(ids)} cards selected")
            self.move_deck.config(values=decks)
            self._show(self.many)
            return
        card = self.app.store.get(ids[0])
        if not card:
            self._show(self.empty)
            return
        same = self.loaded and self.loaded[0] == card.id
        if not (same and keep_dirty and self.is_dirty()):
            self.deck.config(values=decks)
            self.deck.set(card.deck)
            for w, text in ((self.front, card.front), (self.back, card.back)):
                w.delete("1.0", "end")
                w.insert("1.0", text)
                w.edit_reset()
            self.loaded = (card.id, card.front, card.back, card.deck)
            self._dirty_hint()
        self._info(card)
        self._find_state(card)
        self._show(self.one)

    def _find_state(self, card):
        """Find in texts is there for a card that teaches one Greek or Latin word, once
        there are texts to look in; otherwise greyed out, saying why when pointed at."""
        lib = self.app.library
        if not lib.available:
            unit, why = "", "Import a text on the Library page first: there's nothing to look in yet."
        else:
            unit = self.app.vocab.unit_of(card.id)
            why = "" if unit else "This card isn't one Greek or Latin word, so there's nothing to look for."
        self.find_unit, self.find_why = unit, why
        b = self.find_btn
        b._bg, b._hover = (SURFACE_HI, "#3B3C47") if unit else (SURFACE, SURFACE)
        b.config(bg=b._bg, fg=TEXT if unit else MUTED, cursor="hand2" if unit else "arrow")
        if unit:
            self.find_note.pack_forget()

    def _find_hint(self, on: bool):
        if on and self.find_why:
            self.find_note.config(text=self.find_why)
            self.find_note.pack(fill="x", pady=(6, 0))
        else:
            self.find_note.pack_forget()

    def find_in_texts(self):
        if not self.find_unit:
            self._find_hint(True)
            return
        from places_window import PlacesWindow
        PlacesWindow.show(self.app, self.find_unit, self.page.mgr.top)

    def _info(self, card):
        sc, now = card.sched, time.time()
        state = {"new": "NEW", "learning": "LEARNING", "relearning": "RELEARNING",
                 "review": "REVIEW"}[sc.state]
        off = " · TURNED OFF" if card.off or card.deck in self.app.store.paused() else ""
        self.badge.config(text=f"{state}  ·  added {datetime.fromtimestamp(card.created):%d %b %Y}{off}")
        for w in self.info.winfo_children():
            w.destroy()
        rows = [("Next", "not started" if sc.state == "new" else
                 ("now" if sc.due <= now else f"in {format_gap(sc.due - now)}")),
                ("Gap", format_gap(sc.interval * DAY) if sc.state == "review" else "—"),
                ("Difficulty", "—" if sc.state == "new" else f"{sc.difficulty:.1f} of 10"),
                ("Recall now", "—" if recall_chance(sc, now) is None
                 else f"{recall_chance(sc, now) * 100:.0f}%"),
                ("Reviews", str(sc.reps)), ("Lapses", str(sc.lapses))]
        for i, (k, v) in enumerate(rows):
            tk.Label(self.info, text=k, bg=SURFACE, fg=MUTED, font=F_SMALL).grid(row=i // 2, column=(i % 2) * 2,
                                                                                 sticky="w")
            tk.Label(self.info, text=v, bg=SURFACE, fg=TEXT, font=F_SMALL).grid(
                row=i // 2, column=(i % 2) * 2 + 1, sticky="w", padx=(6, 18))
        for w in self.hist.winfo_children():
            w.destroy()
        hist = self.app.store.history(card.id)
        if not hist:
            tk.Label(self.hist, text="Not reviewed yet.", bg=SURFACE, fg=MUTED, font=F_SMALL).pack(anchor="w")
        for r in hist[:8]:
            row = tk.Frame(self.hist, bg=SURFACE)
            row.pack(fill="x", pady=1)
            tk.Label(row, text=str(r["rating"]), bg=RATING_COLORS[r["rating"]], fg=ON_COLOR,
                     font=F_SMALL_BOLD, width=3).pack(side="left")
            when = datetime.fromtimestamp(r["ts"]).strftime("%d %b, %H:%M")
            tk.Label(row, text=when, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL).pack(side="left", padx=(8, 0))
            tk.Label(row, text=f"{RATING_LABELS[r['rating']]} · {band_name(r['rating'])}", bg=SURFACE,
                     fg=MUTED, font=F_SMALL).pack(side="right")
        if len(hist) > 8:
            tk.Label(self.hist, text=f"and {len(hist) - 8} earlier", bg=SURFACE, fg=MUTED,
                     font=F_SMALL).pack(anchor="w", pady=(2, 0))

    def save(self):
        if not self.loaded:
            return
        front = self.front.get("1.0", "end-1c").strip()
        back = self.back.get("1.0", "end-1c").strip()
        deck = self.deck.get().strip() or "Default"
        if not front or not back:
            self.status.config(text="Both sides need text", fg="#EE7D45")
            return
        self.app.store.update_text(self.loaded[0], front, back, deck)
        self.loaded = (self.loaded[0], front, back, deck)
        self.app.changed()
        self.status.config(text="Saved", fg=MUTED)

    def move(self):
        deck = self.move_deck.get().strip()
        ids = self.page.selected_ids()
        if deck and ids:
            self.app.store.move(ids, deck)
            self.app.changed()

    def reset(self):
        ids = self.page.selected_ids()
        if ids and messagebox.askyesno("Reset progress", f"Make {len(ids)} card"
                                       f"{'s' if len(ids) > 1 else ''} new again?",
                                       parent=self.page.mgr.top):
            self.app.store.reset(ids)
            self.app.changed()


# ====================================================================== stats

class StatsPage:
    def __init__(self, mgr: Manager, parent):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        f = self.frame = tk.Frame(parent, bg=BG, padx=int(22 * s), pady=int(16 * s))
        f.columnconfigure((0, 1), weight=1, uniform="half")
        f.rowconfigure(3, weight=1)

        head = tk.Frame(f, bg=BG)
        head.grid(row=0, column=0, columnspan=2, sticky="ew")
        tk.Label(head, text="Statistics", bg=BG, fg=TEXT, font=F_TITLE).pack(side="left")
        self.scope = tk.Label(head, bg=BG, fg=MUTED, font=F_UI)
        self.scope.pack(side="left", padx=(14, 0), pady=(6, 0))

        tiles = tk.Frame(f, bg=BG)
        tiles.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(int(14 * s), int(14 * s)))
        self.tiles = {}
        for i, key in enumerate(("due", "today", "streak", "recall", "cards")):
            tiles.columnconfigure(i, weight=1, uniform="tile")
            t = tk.Frame(tiles, bg=SURFACE, padx=int(14 * s), pady=int(10 * s))
            t.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else int(10 * s), 0))
            val = tk.Label(t, bg=SURFACE, fg=TEXT, font=("Segoe UI Semibold", 20), anchor="w")
            val.pack(fill="x")
            lbl = tk.Label(t, bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
            lbl.pack(fill="x")
            self.tiles[key] = (val, lbl)

        self.forecast = self._panel(f, 2, 0, "Due in the next 14 days")
        self.ratings = self._panel(f, 2, 1, "How you rated cards, last 30 days")
        self.per_day = self._panel(f, 3, 0, "Reviews per day, last 30 days", span=2)

    def _panel(self, parent, row, col, title, span=1) -> BarChart:
        s = self.s
        p = tk.Frame(parent, bg=SURFACE, padx=int(14 * s), pady=int(10 * s))
        p.grid(row=row, column=col, columnspan=span, sticky="nsew",
               padx=(0 if col == 0 else int(10 * s), 0), pady=(0, int(12 * s)))
        tk.Label(p, text=title, bg=SURFACE, fg=TEXT, font=F_LABEL, anchor="w").pack(fill="x")
        chart = BarChart(p, s, height=170)
        chart.pack(fill="both", expand=True, pady=(int(6 * s), 0))
        return chart

    def refresh(self):
        deck, now = self.mgr.deck, time.time()
        st = self.app.store.stats(now, deck)
        self.scope.config(text=pretty_deck(deck) if deck else "All cards")
        recall = "—" if st["recall"] is None else f"{st['recall'] * 100:.0f}%"
        values = {
            "due": (st["due"], f"for today · {st['review_due']} due + "
                               f"{st['due'] - st['review_due']} new"),
            "today": (st["reviewed_today"], "reviewed today"),
            "streak": (st["streak"], "day streak"),
            "recall": (recall, f"remembered when due, 30 days · aiming for {st['retention'] * 100:.0f}%"),
            "cards": (st["total"], f"cards · {st['new']} new · {st['learning']} learning · "
                                   f"{st['review']} review"),
        }
        for key, (v, label) in values.items():
            val, lbl = self.tiles[key]
            val.config(text=str(v))
            lbl.config(text=label, wraplength=max(100, lbl.winfo_width() - 4))

        start = st["today_start"]
        fc = []
        for i, n in enumerate(st["forecast"]):
            d = datetime.fromtimestamp(start + i * DAY + 3600 * 12)
            label = "Today" if i == 0 else d.strftime("%a")
            fc.append((label if i % 2 == 0 else "", n, ACCENT,
                       f"{'Today (incl. overdue)' if i == 0 else d.strftime('%a %d %b')}: "
                       f"{n} card{'s' if n != 1 else ''}"))
        self.forecast.set_data(fc)

        total = sum(st["ratings"].values()) or 1
        self.ratings.set_data([
            (str(r), n, RATING_COLORS[r],
             f"{r} · {RATING_LABELS[r]} ({band_name(r)}): {n} ({n / total * 100:.0f}%)")
            for r, n in sorted(st["ratings"].items())])

        pd = []
        for i, n in enumerate(st["per_day"]):
            d = datetime.fromtimestamp(st["month_start"] + i * DAY + 3600 * 12)
            pd.append((d.strftime("%d %b") if i % 5 == 4 or i == 29 else "", n, ACCENT,
                       f"{d:%a %d %b}: {n} review{'s' if n != 1 else ''}"))
        self.per_day.set_data(pd)


# ====================================================================== settings

class SettingsPage:
    def __init__(self, mgr: Manager, parent):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        store = self.app.store
        # the page scrolls: it's taller than the window's usual height
        outer = self.frame = tk.Frame(parent, bg=BG)
        canvas = tk.Canvas(outer, bg=BG, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        f = tk.Frame(canvas, bg=BG, padx=int(22 * s), pady=int(16 * s))
        item = canvas.create_window(0, 0, window=f, anchor="nw")

        def fit(_=None):
            canvas.configure(scrollregion=(0, 0, f.winfo_reqwidth(), f.winfo_reqheight()))
            if f.winfo_reqheight() > canvas.winfo_height() > 1:
                if not sb.winfo_ismapped():
                    sb.pack(side="right", fill="y", before=canvas)
            elif sb.winfo_ismapped():
                sb.pack_forget()
                canvas.yview_moveto(0)

        def wheel(e):
            if not isinstance(e.widget, tk.Misc) or not str(e.widget).startswith(str(canvas)):
                return                          # (somewhere else: another page or window)
            if sb.winfo_ismapped() and e.widget.winfo_class() not in ("TCombobox", "Spinbox", "TSpinbox"):
                canvas.yview_scroll(int(-e.delta / 120) * 3, "units")

        f.bind("<Configure>", fit)
        canvas.bind("<Configure>", lambda e: (canvas.itemconfigure(item, width=e.width), fit()))
        canvas.bind_all("<MouseWheel>", wheel, add="+")
        tk.Label(f, text="Settings", bg=BG, fg=TEXT, font=F_TITLE).pack(anchor="w")
        body = tk.Frame(f, bg=BG)
        body.pack(fill="x", pady=(int(10 * s), 0))
        body.columnconfigure(1, weight=1)
        self.row = 0

        self._section(body, "Pop-ups")
        self._spin(body, "Pop up every", "popup_minutes", 1, 240, "minutes")
        self._spin(body, "Cards per pop-up", "batch_size", 1, 20)
        self.fullscreen = tk.BooleanVar(value=store.setting("skip_fullscreen") == "1")
        self._check(body, "Hold cards back while a fullscreen app is in front "
                          "(games, videos)", self.fullscreen,
                    lambda: store.set_setting("skip_fullscreen", int(self.fullscreen.get())))
        self.practice = tk.BooleanVar(value=store.setting("practice_popups") == "1")
        self._check(body, "When nothing is due, keep popping up cards you've already studied, as practice",
                    self.practice, lambda: (store.set_setting("practice_popups", int(self.practice.get())),
                                            self.app.changed()))
        tk.Label(body, text="So you can review all day: once the day's reviews and new cards are done, each "
                            "pop-up brings studied cards, the ones you missed in practice first, then the "
                            "ones practised longest ago. Practice never changes when a card is due, and "
                            "isn't counted in your statistics. Review seen cards, under Review now, does the "
                            "same whenever you like (due cards first).",
                 bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(560 * s)
                 ).grid(row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1

        self._section(body, "Languages I study")
        langs = store.languages()
        self.lang_vars = {"grc": tk.BooleanVar(value="grc" in langs), "la": tk.BooleanVar(value="la" in langs)}
        wrap = tk.Frame(body, bg=BG)
        wrap.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=4)
        for key, name in (("grc", "Ancient Greek"), ("la", "Latin")):
            ttk.Checkbutton(wrap, text=name, variable=self.lang_vars[key],
                            command=lambda k=key: self._set_languages(k)).pack(side="left", padx=(0, 18))
        self.row += 1
        tk.Label(body, text="The Library, Dictionaries, Grammars and Production show only these languages. "
                            "Your cards stay as they are.", bg=BG, fg=MUTED, font=F_SMALL, justify="left"
                 ).grid(row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1

        self.model_lbl, self.model_btns = {}, {}
        for lang, name in (("grc", "Greek lemmatizer"), ("la", "Latin lemmatizer")):
            self._section(body, name)
            lbl = self.model_lbl[lang] = tk.Label(body, bg=BG, fg=TEXT, font=F_UI, justify="left", anchor="w",
                                                  wraplength=int(560 * s))
            lbl.grid(row=self.row, column=0, columnspan=2, sticky="w")
            self.row += 1
            btns = self.model_btns[lang] = tk.Frame(body, bg=BG)
            btns.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(8, 0))
            self.row += 1
            self.show_model(lang)

        self._section(body, "Reviews")
        self._spin(body, "Aim to remember", "retention", 70, 97, "% of cards when they come up",
                   on_change=self._retention_changed)
        tk.Label(body, text="Each card comes back when your chance of remembering it has fallen to this. "
                            "Higher means shorter gaps and more reviews; lower means fewer reviews and "
                            "more forgetting. 90% is the usual choice. Changing it moves the cards "
                            "you've already studied to their new dates.",
                 bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(560 * s)
                 ).grid(row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1

        self._section(body, "New cards")
        self._spin(body, "New cards per day", "new_per_day", 0, 500, step=5)
        self._label(body, "Order")
        self.order = ttk.Combobox(body, state="readonly", width=26,
                                  values=["In the order they were added", "Shuffled"])
        self.order.set("Shuffled" if store.setting("new_order") == "random"
                       else "In the order they were added")
        self.order.bind("<<ComboboxSelected>>", lambda e: store.set_setting(
            "new_order", "random" if self.order.get() == "Shuffled" else "added"))
        self.order.grid(row=self.row, column=1, sticky="w", pady=4)
        self.row += 1

        self._section(body, "Reader colours")
        tk.Label(body, text="Words in the reader are coloured by how well you know them, and the Library's "
                            "bars use the same colours. Click a colour to change it.",
                 bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(560 * s)
                 ).grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self.row += 1
        self.swatches = []
        for lvl in range(5):
            self._label(body, LEVEL_NAMES[lvl])
            wrap = tk.Frame(body, bg=BG)
            wrap.grid(row=self.row, column=1, sticky="w", pady=3)
            sw = tk.Label(wrap, width=5, bg=BG, cursor="hand2", highlightthickness=1, highlightbackground=LINE)
            sw.pack(side="left", ipady=int(2 * s))
            code = tk.Label(wrap, bg=BG, fg=TEXT_DIM, font=F_SMALL, cursor="hand2", width=10, anchor="w")
            code.pack(side="left", padx=(8, 0))
            if LEVEL_HINTS[lvl]:
                tk.Label(wrap, text=LEVEL_HINTS[lvl], bg=BG, fg=MUTED, font=F_SMALL).pack(side="left", padx=(4, 0))
            for w in (sw, code):
                w.bind("<ButtonRelease-1>", lambda e, l=lvl: self.pick_color(l))
            self.swatches.append((sw, code))
            self.row += 1
        # how they look on the reader's page, one word for each level
        self.sample = tk.Frame(body, bg=BG, highlightthickness=1, highlightbackground=LINE,
                               padx=int(14 * s), pady=int(8 * s))
        self.sample.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(int(8 * s), 0))
        self.row += 1
        self.sample_words = []
        self._sample_text()
        FlatButton(body, "Use the usual colours", lambda: self.save_colors([""] * 5), kind="ghost",
                   font=F_SMALL).grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.row += 1
        self.show_colors()

        self._section(body, "Shortcuts")
        self.keys = tk.Label(body, bg=BG, fg=TEXT, font=F_UI, justify="left", anchor="w")
        self.keys.grid(row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1

        self._section(body, "Windows")
        self.startup = tk.BooleanVar(value=starts_with_windows())
        self._check(body, "Start Scriptorium when you sign in", self.startup, self._toggle_startup)

        self._section(body, "Your data")
        tk.Label(body, text=self.app.dir, bg=BG, fg=TEXT_DIM, font=F_SMALL).grid(
            row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1
        btns = tk.Frame(body, bg=BG)
        btns.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(8, 0))
        FlatButton(btns, "Open data folder", lambda: os.startfile(self.app.dir)).pack(side="left")
        FlatButton(btns, "Back up now", self.backup).pack(side="left", padx=(8, 0))
        FlatButton(btns, "Export all cards…", lambda: self.mgr.export(None)).pack(side="left", padx=(8, 0))
        FlatButton(btns, "Export for Anki…", lambda: self.mgr.export_anki(None)).pack(side="left", padx=(8, 0))
        self.data_status = tk.Label(body, bg=BG, fg=MUTED, font=F_SMALL)
        self.data_status.grid(row=self.row + 1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.row += 2
        # manuscript pages kept for reading offline (manuscript.py)
        pics = tk.Frame(body, bg=BG)
        pics.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.ms_cache = tk.Label(pics, bg=BG, fg=TEXT_DIM, font=F_SMALL)
        self.ms_cache.pack(side="left")
        FlatButton(pics, "Clear", self.clear_manuscript_pages, kind="ghost", font=F_SMALL, pady=3
                   ).pack(side="left", padx=(8, 0))
        self.row += 1
        self.show_manuscript_cache()

        self._section(body, "About")
        tk.Label(body, text="Scriptorium is free software under the GNU GPL, version 3 or later, and comes "
                 "with no warranty. It's built on dictionaries, texts and tools their makers share freely; "
                 "some are for non-commercial use only.", bg=BG, fg=TEXT_DIM, font=F_SMALL,
                 wraplength=int(520 * self.s), justify="left").grid(
            row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1
        FlatButton(body, "Credits and licenses", lambda: CreditsWindow.show(self.app, self.mgr.top)).grid(
            row=self.row, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.row += 1

    def show_manuscript_cache(self):
        import manuscript
        mb = manuscript.fetcher(self.app).size() / 2 ** 20
        self.ms_cache.config(text=f"Manuscript pages kept for reading offline: {mb:.1f} MB "
                                  f"(at most {manuscript.CACHE_LIMIT // 2 ** 20} MB; the oldest go first)")

    def clear_manuscript_pages(self):
        import manuscript
        manuscript.fetcher(self.app).clear()
        self.show_manuscript_cache()

    def _section(self, parent, title):
        s = self.s
        tk.Label(parent, text=title.upper(), bg=BG, fg=MUTED, font=F_SMALL_BOLD).grid(
            row=self.row, column=0, columnspan=2, sticky="w", pady=(int(18 * s), int(6 * s)))
        self.row += 1

    def _label(self, parent, text):
        tk.Label(parent, text=text, bg=BG, fg=TEXT, font=F_UI).grid(
            row=self.row, column=0, sticky="w", padx=(0, int(24 * self.s)), pady=4)

    def _spin(self, parent, label, key, lo, hi, unit="", step=1, on_change=None):
        store = self.app.store
        self._label(parent, label)
        wrap = tk.Frame(parent, bg=BG)
        wrap.grid(row=self.row, column=1, sticky="w", pady=4)
        var = tk.StringVar(value=store.setting(key))

        def save(_=None):
            try:
                v = max(lo, min(hi, int(float(var.get()))))
            except ValueError:
                v = store.setting_int(key)
            var.set(str(v))
            if v == store.setting_int(key) and store.setting(key) == str(v):
                return
            store.set_setting(key, v)
            if on_change:
                on_change()
            self.app.changed()

        sp = ttk.Spinbox(wrap, from_=lo, to=hi, increment=step, width=5, textvariable=var, command=save)
        sp.pack(side="left")
        sp.bind("<FocusOut>", save)
        sp.bind("<Return>", save)
        if unit:
            tk.Label(wrap, text=unit, bg=BG, fg=MUTED, font=F_UI).pack(side="left", padx=(8, 0))
        self.row += 1

    def _retention_changed(self):
        self.app.store.regap_all()

    # ------------------------------------------------------------ OdyCy
    # ------------------------------------------------------------ reader colours
    def _sample_text(self):
        """A line in the reader's font, its words coloured one level each."""
        from reader import greek_family
        for w in self.sample_words:
            w.destroy()
        langs = self.app.store.languages()
        words = ("ἐν ἀρχῇ ἦν ὁ λόγος" if "grc" in langs else "arma virumque canō Trōiae quī").split()
        font = (greek_family(self.app.root), max(11, self.app.store.setting_int("reader_font") - 2))
        self.sample_words = [tk.Label(self.sample, text=w, bg=BG, font=font) for w in words]
        for w in self.sample_words:
            w.pack(side="left", padx=(0, int(8 * self.s)))

    def _my_colors(self) -> list[str]:
        try:
            mine = json.loads(self.app.store.setting("level_colors") or "[]")
        except ValueError:
            mine = []
        mine = [c if isinstance(c, str) else "" for c in (mine if isinstance(mine, list) else [])]
        return (mine + [""] * 5)[:5]

    def show_colors(self):
        colors = level_colors(self.app.store)
        for lvl, (sw, code) in enumerate(self.swatches):
            sw.config(bg=colors[lvl] or TEXT)
            code.config(text=colors[lvl].upper() if colors[lvl] else "plain text")
        for lvl, w in enumerate(self.sample_words):
            w.config(fg=colors[lvl] or TEXT)

    def pick_color(self, lvl: int):
        from tkinter import colorchooser
        now = level_colors(self.app.store)[lvl] or TEXT
        _, picked = colorchooser.askcolor(color=now, parent=self.mgr.top,
                                          title=f"Colour for {LEVEL_NAMES[lvl].lower()}")
        if picked:
            mine = self._my_colors()
            mine[lvl] = picked.upper()
            self.save_colors(mine)

    def save_colors(self, mine: list[str]):
        """Keep your colours ("" for the usual one) and show them everywhere at once."""
        self.app.store.set_setting("level_colors", json.dumps(mine) if any(mine) else "")
        self.show_colors()
        for r in list(self.app.readers.values()):
            if r.top.winfo_exists():
                r.colors_changed()
        lib = self.mgr.pages.get("library")
        if lib is not None:
            lib.colors_changed()

    def show_model(self, lang: str):
        """What matches a language's words to their headwords, and a button to change it."""
        from firstrun import MODEL_STEPS, SetupWindow, model_installed
        from library_page import MODELS, check_model
        lbl, btns, (name, attr, _) = self.model_lbl[lang], self.model_btns[lang], MODELS[lang]
        for w in btns.winfo_children():
            w.destroy()
        st = MODEL_STEPS[lang]
        texts = {"grc": "Greek texts", "la": "Latin texts"}[lang]
        without = {"grc": "the lookup table", "la": "Whitaker's Words alone"}[lang]
        setup = getattr(self.app, "setup", None)
        if setup is not None and setup.state.get(st) in ("waiting", "running"):
            text = f"Installing {name}…"
            FlatButton(btns, "Show progress", lambda: SetupWindow(self.app)).pack(side="left")
        elif model_installed(lang):
            ok = getattr(self.app, attr, None)
            if ok is None:                  # not checked yet: find out, then show it again
                check_model(self.app, lang, lambda _: lbl.winfo_exists() and self.show_model(lang))
            if ok is False:
                text = f"{name} is installed but doesn't load, so {texts} are read with {without}."
                FlatButton(btns, f"Repair {name}", lambda: SetupWindow(self.app, [st]),
                           kind="primary").pack(side="left", padx=(0, 8))
            else:
                text = {"grc": "OdyCy: it reads each word in its sentence, so far fewer words get the wrong "
                               "headword. New Greek texts are read with it, and the Production page checks your "
                               "sentences with it.",
                        "la": "LatinCy: it reads each word in its sentence, and Whitaker's Words says which forms the "
                              "word can have. New Latin texts are read with it, and the Production page checks your "
                              "sentences with it."}[lang]
            FlatButton(btns, f"Remove {name}…", lambda: self.remove_model(lang)).pack(side="left")
        else:
            text = {"grc": "The lookup table: it takes each word on its own, without its sentence, so some forms "
                           "get the wrong headword. OdyCy reads each word in its sentence: about 130 MB to "
                           "download and a couple of minutes, with nothing else to install. The Production page "
                           "needs it.",
                    "la": "Whitaker's Words: it takes each word on its own, without its sentence, so it can't tell "
                          "rosa from rosā. LatinCy reads each word in its sentence: about 155 MB to download and a "
                          "couple of minutes, with nothing else to install. The Production page needs it for Latin."
                    }[lang]
            FlatButton(btns, f"Install {name}", lambda: SetupWindow(self.app, [st]),
                       kind="primary").pack(side="left")
        lbl.config(text=text)

    def remove_model(self, lang: str):
        from firstrun import STEPS, MODEL_STEPS, let_go, refresh_pages
        from library_page import MODELS, ToolJob
        top = self.mgr.top
        name, attr, _ = MODELS[lang]
        if getattr(self.app, "import_job", None) or getattr(self.app, "setup", None):
            messagebox.showinfo(f"Remove {name}", "Wait for the import or setup that's running to finish first.",
                                parent=top)
            return
        without = {"grc": "new Greek texts will be read with the lookup table",
                   "la": "new Latin texts will be read with Whitaker's Words alone"}[lang]
        if not messagebox.askyesno(
                f"Remove {name}", f"Remove {name} (about {'320' if lang == 'grc' else '280'} MB)? Texts it has read "
                f"keep their headwords; {without}, and the Production page can't check "
                f"{'Greek' if lang == 'grc' else 'Latin'} sentences without it. You can install it again from here.",
                parent=top):
            return
        self.model_lbl[lang].config(text=f"Removing {name}…")
        for w in self.model_btns[lang].winfo_children():
            w.destroy()
        let_go(self.app, lang)

        def done(code):
            setattr(self.app, attr, None)
            refresh_pages(self.app)
            if code != 0:
                self.model_lbl[lang].config(text=f"Some of {name} couldn't be removed (is a file of it open?).")

        ToolJob(self.app, STEPS[MODEL_STEPS[lang]]["tool"], ["--remove"], lambda line: None, done)

    def languages_changed(self):
        """The welcome window chose languages, or setup installed or removed something."""
        langs = self.app.store.languages()
        for key, var in self.lang_vars.items():
            var.set(key in langs)
        for lang in self.model_lbl:
            self.show_model(lang)

    def _check(self, parent, text, var, command):
        ttk.Checkbutton(parent, text=text, variable=var, command=command).grid(
            row=self.row, column=0, columnspan=2, sticky="w", pady=4)
        self.row += 1

    def _set_languages(self, changed: str):
        on = [k for k in ("grc", "la") if self.lang_vars[k].get()]
        if not on:                              # one at least: undo unticking the last
            self.lang_vars[changed].set(True)
            on = [changed]
        self.app.store.set_setting("languages", ",".join(on))
        self._sample_text()                     # the colours' sample line, in a language you study
        self.show_colors()
        for key in ("library", "dicts", "grammars", "typing", "production"):
            page = self.mgr.pages.get(key)
            if page is not None and hasattr(page, "languages_changed"):
                page.languages_changed()

    def _toggle_startup(self):
        try:
            set_start_with_windows(self.startup.get())
            self.app.store.set_setting("start_with_windows", "1" if self.startup.get() else "0")
        except OSError as e:
            messagebox.showerror("Scriptorium", f"Couldn't change the startup setting:\n{e}",
                                 parent=self.mgr.top)
            self.startup.set(starts_with_windows())

    def backup(self):
        path = self.app.store.backup(os.path.join(self.app.dir, "backups"))
        self.data_status.config(text=f"Saved {os.path.basename(path)} in the backups folder.")

    def refresh(self):
        review = self.app.hotkey(w32.HOTKEY_REVIEW) or "none free"
        add = self.app.hotkey(w32.HOTKEY_ADD) or "none free"
        self.keys.config(text=f"Review now / answer with keys:   {review}\n"
                              f"Add a card from any app:   {add}\n"
                              "Inside the card:   Space shows the answer · 1–9, 0 = 10 · E edits · Esc closes")
        self.show_manuscript_cache()
