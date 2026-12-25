"""The management window: decks, cards, statistics and settings."""
from __future__ import annotations

import glob
import os
import re
import time
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

from scriptorium.core import ankifile, look
from scriptorium.core.scheduler import format_gap
from scriptorium.core.store import clean_deck, deck_order, pretty_deck, short_deck
from scriptorium.lang.first_forms import GRAMMAR
from scriptorium.texts.cutouts import picture_kind
from scriptorium.ui import keys
from scriptorium.ui import pack_windows
from scriptorium.ui.cards_page import CardsPage
from scriptorium.ui.catch_up_dialog import CatchUpButton
from scriptorium.ui.dialogs import AnkiImportDialog, ImportDialog, ask_text, style_window, within_screen
from scriptorium.ui.dictionary_page import DictionaryPage
from scriptorium.ui.grammar_page import GrammarPage
from scriptorium.ui.graph.send import add_send
from scriptorium.ui.library_page import LibraryPage
from scriptorium.ui.notes_page import NotesPage
from scriptorium.ui.platform import bind_right_click, system
from scriptorium.ui.practice_page import PracticePage
from scriptorium.ui.settings_page import SettingsPage
from scriptorium.ui.stats_page import StatsPage
from scriptorium.ui.theme import (ACCENT, BG, F_SMALL, F_SMALL_BOLD, F_UI, MUTED, OFF_FG, SIDEBAR, SURFACE, SURFACE_HI,
                                  TEXT, TEXT_DIM, Chip, FlatButton, check_images, menu, ui_semibold)

ALL = "__all__"


class Manager:
    """The main window: the decks at the left, and one page at a time beside them (`pages`, by the keys
    show_page() takes). Closing it only hides it, so there's one for as long as the app runs."""

    def __init__(self, app):
        self.app = app
        s = self.s = app.scale
        self.deck: str | None = None          # selected deck (None = all cards)
        self.page = "cards"
        self.filter = "all"
        self.sort, self.sort_desc = "next", False
        self.search_job = None
        self._open_nodes: set[str] | None = None

        top = self.top = tk.Toplevel(app.root, bg=BG)
        top.title("Scriptorium")
        top.minsize(*within_screen(top, int(look.LEAST_WIDTH * s), int(look.LEAST_HEIGHT * s)))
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
            "practice": PracticePage(self, self.main),
            "cards": CardsPage(self, self.main),
            "library": LibraryPage(self, self.main),
            "notes": NotesPage(self, self.main),
            "dicts": DictionaryPage(self, self.main),
            "grammars": GrammarPage(self, self.main),
            "stats": StatsPage(self, self.main),
            "settings": SettingsPage(self, self.main),
        }
        for p in self.pages.values():
            p.frame.grid(row=0, column=0, sticky="nsew")

        keys.bind(top, "every.find", lambda e: self._find())
        keys.bind(top, "every.new", lambda e: self._new())
        w, h = within_screen(top, int(1240 * s), int(760 * s))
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

        tk.Label(sb, text="Scriptorium", bg=SIDEBAR, fg=TEXT, font=ui_semibold(13)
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
        self.catch_up_btn = CatchUpButton(self.app, rv, fill="x", pady=(int(6 * s), 0))

        nav = tk.Frame(sb, bg=SIDEBAR)
        nav.grid(row=2, column=0, sticky="ew")
        self.nav = {}
        for key, text in (("practice", "Practice"), ("cards", "Cards"), ("library", "Library"),
                          ("notes", "Notes"), ("dicts", "Dictionaries"), ("grammars", "Grammars"), ("stats", "Statistics"),
                          ("settings", "Settings")):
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
        t.tag_configure("all", font=ui_semibold(10))
        t.grid(row=0, column=0, sticky="nsew")
        ysb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=lambda a, b: (ysb.grid() if float(b) - float(a) < 1 else ysb.grid_remove(),
                                                ysb.set(a, b)))
        ysb.grid(row=0, column=1, sticky="ns")
        t.bind("<<TreeviewSelect>>", self._deck_selected)
        bind_right_click(t, self._deck_menu)
        t.bind("<Button-1>", self._deck_click)

        self.pause_lbl = tk.Label(sb, bg=SIDEBAR, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        self.pause_lbl.grid(row=5, column=0, sticky="ew", pady=(int(10 * s), 0), padx=(4, 0))
        self.pause_btn = FlatButton(sb, "", self._toggle_pause, kind="normal", font=F_SMALL, pady=3)
        self.pause_btn.grid(row=6, column=0, sticky="w", pady=(4, 0), padx=(4, 0))

        # a newer version, when there is one (app.newer, jobs/updates.py): its page, or Skip
        up = self.update_box = tk.Frame(sb, bg=SURFACE, padx=int(10 * s), pady=int(8 * s), highlightthickness=1,
                                        highlightbackground=ACCENT, highlightcolor=ACCENT)
        self.update_lbl = tk.Label(up, bg=SURFACE, fg=TEXT, font=F_SMALL, anchor="w", justify="left")
        self.update_lbl.pack(fill="x")
        btns = tk.Frame(up, bg=SURFACE)
        btns.pack(fill="x", pady=(int(6 * s), 0))
        FlatButton(btns, "See what's new", lambda: self.app.open_update_page(), kind="primary", font=F_SMALL,
                   padx=8, pady=3).pack(side="left")
        FlatButton(btns, "Skip this version", lambda: self.app.skip_update(), kind="ghost", font=F_SMALL, padx=6,
                   pady=3).pack(side="left", padx=(6, 0))
        up.grid(row=7, column=0, sticky="ew", pady=(int(12 * s), 0))
        up.grid_remove()

    def refresh_tree(self):
        """Fill the deck list again, with the same decks open and the same one chosen."""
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
            add_send(m, self.app, {"kind": "words", "deck": row}, self.top)
            m.add_command(label="Reset progress…", command=lambda: self.reset_deck(row))
            m.add_separator()
            m.add_command(label="Delete deck…", command=lambda: self.delete_deck(row))
        m.tk_popup(e.x_root, e.y_root)

    # ------------------------------------------------------------ deck actions
    def set_paused(self, deck: str, on: bool):
        """Turn a deck, and those inside it, off or on."""
        self.app.store.set_paused(deck, on)
        self.app.changed()

    def rename_deck(self, deck: str):
        """Ask for a deck's new name, and rename it and those inside it."""
        new = ask_text(self.app, self.top, "Rename deck",
                       "New name (use :: to nest decks, e.g. Greek::Chapter 1)", deck)
        if new and clean_deck(new) != deck:
            new = clean_deck(new)
            if not self._put_together(deck, new):
                return
            self.app.store.rename_deck(deck, new)
            if self.deck and (self.deck == deck or self.deck.startswith(deck + "::")):
                self.deck = new + self.deck[len(deck):]
            self.app.changed()

    def _put_together(self, deck: str, other: str) -> bool:
        """Whether to give a deck this name: asks, if there's a deck by it already, as the two become one."""
        store = self.app.store
        mine, its = set(store.card_ids(deck)), set(store.card_ids(other))
        if not its - mine or other.startswith(deck + "::"):
            return True
        paused = store.paused()
        off = [{d for d in store.decks() if d == x or d.startswith(x + "::")} <= paused for x in (deck, other)]
        says = ("" if off[0] == off[1] else
                f"\n\n“{pretty_deck(deck if off[0] else other)}” is turned off. Those of its cards that end up in one deck with "
                "cards that aren't will come up for review.")
        return messagebox.askyesno("Put two decks together", f"There's a deck called “{pretty_deck(other)}” already, with "
                                   f"{len(its - mine):,} card{'s' if len(its - mine) != 1 else ''}. Put the "
                                   f"{len(mine):,} from “{pretty_deck(deck)}” in with them? They can't be told apart "
                                   f"after.{says}", parent=self.top)

    def reset_deck(self, deck: str):
        """Make every card in a deck new again, after asking."""
        ids = self.app.store.card_ids(deck)
        if messagebox.askyesno("Reset progress", f"Make all {len(ids)} cards in "
                               f"“{pretty_deck(deck)}” new again?\nTheir past reviews stay "
                               "in the statistics.", parent=self.top):
            self.app.store.reset(ids)
            self.app.changed()

    def delete_deck(self, deck: str):
        """Delete a deck with its cards, after asking."""
        n = len(self.app.store.card_ids(deck))
        if messagebox.askyesno("Delete deck", f"Delete “{pretty_deck(deck)}” and its {n} cards, "
                               "including their review history?\nThis can't be undone.",
                               icon="warning", parent=self.top):
            self.app.store.delete_deck(deck)
            self.deck = None
            self.app.changed()

    def export(self, deck: str | None):
        """Save a deck's cards, or all of them, to a file you choose."""
        name = (short_deck(deck) if deck else "all cards") + ".tsv"
        path = filedialog.asksaveasfilename(parent=self.top, title="Export cards", initialfile=name,
                                            defaultextension=".tsv",
                                            filetypes=[("Tab-separated", "*.tsv")])
        if path:
            n = self.app.store.export_tsv(path, deck)
            pics, imgs = self.app.store.all_card_pictures(), self.app.store.all_card_image_sides()
            with_pics = sum(1 for card_id, *_ in self.app.store.cards_to_export(deck)
                            if card_id in pics or card_id in imgs)
            note = (f"\n\n{with_pics} of them have pictures, which a text file can't hold: only their text is in it."
                    if with_pics else "")
            messagebox.showinfo("Export", f"Saved {n} cards to\n{path}{note}", parent=self.top)

    def export_anki(self, deck: str | None):
        """An .apkg that Anki (desktop, AnkiDroid, AnkiMobile) imports: the words
        and the cards' pictures, as new cards in decks of the same names."""
        rows = self.app.store.cards_to_export(deck)
        cards = [(front, back, d) for _, front, back, d in rows]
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
        on_cards, with_images = self.app.store.all_card_pictures(), self.app.store.all_card_image_sides()
        pictures: dict[int, dict[str, list]] = {}       # {card's place: {side: [its cutout, its image]}}
        cutouts = False
        for i, (card_id, *_) in enumerate(rows):
            for side, cutout_id in on_cards.get(card_id, {}).items():
                cut, data = self.app.cutouts.by_id(cutout_id), self.app.cutouts.picture(cutout_id)
                if cut is not None and data:
                    name = f"scriptorium-cutout-{cut.id}.{picture_kind(data)}"
                    pictures.setdefault(i, {}).setdefault(side, []).append(ankifile.Picture(name, data, cut.caption))
                    cutouts = True
            if card_id in with_images:
                for side, data in self.app.store.card_images(card_id).items():
                    name = f"scriptorium-image-{card_id}-{side}.{picture_kind(data)}"
                    pictures.setdefault(i, {}).setdefault(side, []).append(ankifile.Picture(name, data))
        try:
            n = ankifile.write_package(path, cards, pictures)
        except OSError as e:
            messagebox.showerror("Export for Anki", f"Couldn't save the file:\n{e}", parent=self.top)
            return
        note = ("\n\nThe pictures cut out of manuscripts go with their cards, each with its library's credit. "
                "Before you share them, check what the library's licence allows." if cutouts else
                "\n\nThe cards' images go with them." if pictures else "")
        messagebox.showinfo("Export for Anki", f"Saved {n} cards to\n{path}\n\nOpen it with Anki, or "
                            "import it in AnkiDroid or AnkiMobile. The cards start as new there: "
                            f"progress isn't included.{note}", parent=self.top)

    def import_menu(self, widget=None):
        """Show the menu of things cards can be imported from."""
        m = menu(self.top)
        m.add_command(label="Files…", command=self.import_files)
        m.add_command(label="A whole folder…", command=self.import_folder)
        m.add_separator()
        m.add_command(label="From Anki (.apkg, .txt)…", command=self.import_anki)
        m.add_command(label="A class pack…", command=self.open_pack)
        x, y = self.top.winfo_pointerxy()
        m.tk_popup(x, y)

    def open_pack(self):
        """Choose a class pack, and show what's in it before anything's added."""
        pack_windows.open_pack(self.app, self.top, lambda urns: self.pages["library"].open_import(urns=urns))

    def import_anki(self):
        """Choose Anki files, read them, and show what's in them before importing. One that can't be read
        doesn't stop the others."""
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
        """Choose card files and open the window for importing them."""
        paths = filedialog.askopenfilenames(
            parent=self.top, title="Import cards",
            filetypes=[("Card files", "*.csv *.tsv *.txt"), ("All files", "*.*")])
        if paths:
            ImportDialog(self.app, self.top, list(paths), os.path.basename(os.path.dirname(paths[0])))

    def import_folder(self):
        """Choose a folder and open the window for importing every card file in it. Folders inside it aren't
        looked in."""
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
        """Say whether pop-ups are paused, and until when, or when the next check is."""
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
        self.refresh_update()

    def refresh_update(self):
        """Show the newer version, if there is one, at the bottom of the sidebar; otherwise nothing."""
        newer = getattr(self.app, "newer", None)
        if newer is None:
            self.update_box.grid_remove()
        else:
            self.update_lbl.config(text=f"Scriptorium {newer.name} is out")
            self.update_box.grid()

    # ------------------------------------------------------------ pages
    def show_page(self, key: str):
        """Show a page: "practice", "cards", "library", "notes", "dicts", "grammars", "stats" or "settings"."""
        if self.page == "notes" and key != "notes":
            if not self.pages["notes"].leave():
                return                                  # (what's been written couldn't be saved: the page says so)
            self.pages["notes"].graph.set_full(False)
        self.page = key
        for k, chip in self.nav.items():
            chip.set(k == key)
        self.pages[key].frame.tkraise()
        self.refresh_page()

    def open_practice(self, tab: str):
        """Show a tab of the Practice page (one of practice_page.TABS), and return the tab's own page."""
        practice = self.pages["practice"]
        practice.choose(tab)
        self.show_page("practice")
        return practice.page(tab)

    def show_deck(self, deck: str):
        """Show a deck's cards."""
        if self.tree.exists(deck):
            self.tree.selection_set(deck)
            self.tree.see(deck)
        self.show_page("cards")

    def open_grammar(self, lang: str, section: str):
        """Open a language's grammar at a section, by its number."""
        page = self.pages["grammars"]
        self.show_page("grammars")
        book = GRAMMAR[lang]
        ord_ = page.gram.find_number(book, section) if book in page.gram.books() else None
        if ord_ is not None:                        # (without the grammar, the page offers to get it)
            page.open_at(book, ord_)

    def showing(self, tab: str) -> bool:
        """Whether this tab of the Practice page is the one showing."""
        return self.page == "practice" and self.pages["practice"].tab == tab

    def _find(self):
        """Ctrl+F: the search box of the dictionary or grammar being read, or of your quotes, else the cards'."""
        page = self.pages.get(self.page)
        if self.page in ("dicts", "grammars") and page.showing == "view":
            page.focus_search()
        elif self.page == "library" and page.tab == "quotes":
            page.quotes.focus_search()
        elif self.page == "library" and page.tab == "cutouts":
            page.cutouts.focus_search()
        elif self.page == "library" and page.tab == "notes":
            page.notes.focus_search()
        elif self.page == "notes":
            page.focus_search()
        elif self.page == "practice":
            return                          # (nothing to search, and you may be typing in it)
        else:
            self.pages["cards"].focus_search()

    def show_sidebar(self, on: bool):
        """Show the column at the left, or give its room to the page."""
        if on:
            self.sidebar.grid()
        else:
            self.sidebar.grid_remove()

    def _new(self):
        """Ctrl+N: a new note or graph on the Notes page, a new card anywhere else."""
        if self.page == "notes":
            self.pages["notes"].new()
        else:
            self.app.open_card_dialog(deck=self.deck)

    def refresh_page(self):
        """Have the page that's showing bring itself up to date."""
        self.pages[self.page].refresh()

    def reading_changed(self, by=None):
        """Something was read or marked as finished: show it, if a page that tells it is showing (and it wasn't done
        there: `by`). The others look when they're opened."""
        page = self.pages[self.page]
        if self.page in ("library", "stats") and page is not by:
            page.reading_changed()

    def settings_changed(self, languages: bool, colors: bool):
        """Settings came from another computer (ui/in_step.py): the Settings page shows them, and if the languages you
        study or your colours are among them, the other pages follow."""
        old = self.pages["settings"]
        new = self.pages["settings"] = SettingsPage(self, self.main)
        new.frame.grid(row=0, column=0, sticky="nsew")
        new.show_category(old.category)
        old.frame.destroy()
        self.pages[self.page].frame.tkraise()
        for key in ("library", "notes", "dicts", "grammars", "practice") if languages else ():
            self.pages[key].languages_changed()
        if colors:
            self.pages["library"].colors_changed()

    def refresh(self):
        """Bring everything in the window up to date: the buttons, the decks and the page that's showing."""
        due = self.app.store.due_count(time.time(), self.deck) if self.deck else \
            self.app.store.due_count(time.time())
        self.review_btn.config(text=f"Review now  ·  {due} for today" if due else "Review now")
        seen = self.app.store.seen_due_count(time.time(), self.deck or None)
        self.seen_btn.config(text=f"Review seen cards  ·  {seen} due" if seen else "Practise seen cards")
        self.catch_up_btn.refresh()
        self.refresh_tree()
        self.refresh_pause()
        self.refresh_page()

    def show(self):
        """Show the window, up to date and in front."""
        self.refresh()
        self.top.deiconify()
        self.top.lift()
        self.top.focus_force()

    def hide(self):
        """Hide the window and keep running in the tray (a Mac's menu bar), which it says the first time. (Where
        nothing shows the icon, it says how to get the window back, and Settings has Quit.)"""
        self.pages["notes"].leave()
        self.top.withdraw()
        if not self.app.told_about_tray:
            self.app.told_about_tray = True
            if self.app.shell.has_icon:
                self.app.shell.balloon("Still running", f"Scriptorium keeps popping up cards "
                                       f"from {system.TRAY}. {system.TRAY_QUIT}")
            else:
                self.app.shell.balloon("Still running", "Scriptorium keeps popping up cards. Start it again "
                                       "to get its window back; Settings has Quit.")
