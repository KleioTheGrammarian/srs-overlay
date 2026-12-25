"""The Cards page: the list of a deck's cards, and the editor beside it."""
from __future__ import annotations

import time
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from scriptorium.core.scheduler import DAY, RATING_LABELS, band_name, format_gap
from scriptorium.core.store import clean_deck, pretty_deck, short_deck, struggling
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.ui import keys
from scriptorium.ui.card_pictures import ImageSlot, PictureSlot, side_line
from scriptorium.ui.forget_button import ForgetButton
from scriptorium.ui.graph.send import add_send
from scriptorium.ui.parts_button import PartsButton
from scriptorium.ui.platform import CTRL, bind_right_click
from scriptorium.ui.theme import (BG, F_SMALL, F_SMALL_BOLD, F_TITLE, F_UI, HOVER, MUTED, OFF_FG, ON_COLOR,
                                  RATING_COLORS, SURFACE, SURFACE_HI, TEXT, TEXT_DIM, WARN, Chip, FitLabel, FlatButton,
                                  entry, text_box, typed, ui_font, ui_semibold, menu)

if TYPE_CHECKING:
    from scriptorium.ui.manager import Manager


FILTER_CHIPS = [("all", "All"), ("due", "Due"), ("new", "New"), ("learning", "Learning"),
                ("review", "Review"), ("struggling", "Struggling"), ("off", "Turned off")]
COLUMNS = [  # key, title, width, stretch
    ("front", "Front", 230, True), ("back", "Back", 230, True), ("deck", "Deck", 120, False),
    ("next", "Next", 72, False), ("gap", "Gap", 70, False), ("difficulty", "Difficulty", 70, False),
    ("reps", "Reviews", 62, False), ("lapses", "Lapses", 56, False),
]


def one_line(text: str, limit: int = 80) -> str:
    """A card's side on one line of the list, with ⏎ for its line breaks, cut at `limit` letters."""
    t = " ⏎ ".join(line.strip() for line in text.splitlines() if line.strip())
    return t if len(t) <= limit else t[: limit - 1] + "…"

MOST_SENT = 300                         # cards whose words can go on a graph as a list


class CardsPage:
    """The list of a deck's cards, with its search box and filters, and the Editor at its right."""

    def __init__(self, mgr: Manager, parent):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        f = self.frame = tk.Frame(parent, bg=BG, padx=int(22 * s), pady=int(16 * s))
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=1)
        self.loaded: tuple | None = None     # (id, front, back, deck, cutouts, images) shown in the editor

        head = tk.Frame(f, bg=BG)
        head.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.title = tk.Label(head, bg=BG, fg=TEXT, font=F_TITLE, anchor="w")
        self.title.pack(side="left")
        self.sub = FitLabel(head, bg=BG, fg=MUTED, font=F_UI)
        self.sub.pack(side="left", padx=(14, 0), pady=(6, 0))
        FlatButton(head, "Add card", lambda: self.app.open_card_dialog(deck=self.mgr.deck),
                   kind="primary").pack(side="right")
        self.import_btn = FlatButton(head, "Import…", self.mgr.import_menu)
        self.import_btn.pack(side="right", padx=(0, 8))
        # the last answer you gave in the pop-up, taken back; there while it can be
        self.undo_btn = FlatButton(head, "Undo last answer", lambda: self.app.undo_answer(), kind="ghost")

        bar = tk.Frame(f, bg=BG)
        bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(int(14 * s), int(10 * s)))
        self.search = entry(bar, width=28)
        self.search.pack(side="left", ipady=5, ipadx=6)
        keys.search_hint(self.search)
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
        self.count = FitLabel(bar, bg=BG, fg=MUTED, font=F_SMALL)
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
        self.tree.tag_configure("struggling", foreground=RATING_COLORS[4])
        self.tree.tag_configure("off", foreground=OFF_FG)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.load_editor(keep_dirty=True))
        keys.bind(self.tree, "list.delete", lambda e: self.delete())
        self.tree.bind("<Button-1>", self._click)
        bind_right_click(self.tree, self._right_click)
        self.tree.bind("<Configure>", lambda e: self._fit_columns(e.width))
        keys.bind(self.tree, "list.toggle", lambda e: (self.toggle_selected(), "break")[1])
        keys.bind(self.tree, "every.all", lambda e: (self.tree.selection_set(self.tree.get_children()), "break")[1])
        self.empty = tk.Label(table, bg=SURFACE, fg=MUTED, font=ui_font(10, "italic"))

        self.editor = Editor(self, f)
        self.editor.frame.grid(row=2, column=1, sticky="nsew", padx=(int(14 * s), 0))
        self._sort_headings()

    def _fit_columns(self, width: int):
        """Show as many columns as there's room for beside the front and the back, which share what's left."""
        room, shown = width - self.tree.column("#0", "width") - 2 * int(200 * self.s), ["front", "back"]
        for key, _, w, _ in COLUMNS[len(shown):]:
            room -= int(w * self.s)
            if room < 0:
                break
            shown.append(key)
        if self.tree["displaycolumns"] != tuple(shown):
            self.tree.configure(displaycolumns=shown)
        rest = width - sum(self.tree.column(key, "width") for key in ("#0", *shown[2:]))
        for key in shown[:2]:
            self.tree.column(key, width=max(int(40 * self.s), rest // 2))

    def focus_search(self):
        """Show this page with the cursor in its search box (Ctrl+F)."""
        self.mgr.show_page("cards")
        self.search.focus_set()

    def search_text(self) -> str:
        """What's typed in the search box. The grey hint in an empty one doesn't count."""
        return typed(self.search)

    def _search_changed(self, _=None):
        if self.mgr.search_job:
            self.frame.after_cancel(self.mgr.search_job)
        self.mgr.search_job = self.frame.after(150, self.refresh)

    def set_filter(self, key):
        """Show only some of the cards: a key of FILTER_CHIPS."""
        self.mgr.filter = key
        for k, c in self.chips.items():
            c.set(k == key)
        self.refresh()

    def sort_by(self, key):
        """Sort by this column, or the other way round if it's sorted by it already."""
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

    def _head(self, now: float, paused_decks: set[str]):
        """The line over the list: the deck, and how many cards it has."""
        deck, store = self.mgr.deck, self.app.store
        self.title.config(text=pretty_deck(deck) if deck else "All cards")
        total, due, new = store.counts(now, deck)
        paused = deck and all(d in paused_decks for d in store.decks()
                              if d == deck or d.startswith(deck + "::"))
        bits = [f"{total} cards", f"{due} due", f"{new} not started"]
        if paused:
            bits.append("turned off")
        self.sub.say(*("  ·  ".join(bits[:n]) for n in range(len(bits), 0, -1)))
        if self.app.last_answer():
            self.undo_btn.pack(side="right", padx=(0, 4), after=self.import_btn)
        else:
            self.undo_btn.pack_forget()

    def _row(self, c, now: float, paused_decks: set[str], pics: dict, imgs: set) -> dict:
        """A card's row in the list."""
        sc = c.sched
        if sc.state == "new":
            nxt, gap, diff = "new", "", ""
        else:
            nxt = "now" if sc.due <= now else format_gap(sc.due - now)
            gap = format_gap(sc.interval * DAY) if sc.state == "review" else "learning"
            diff = f"{sc.difficulty:.1f}"
        off = c.off or c.deck in paused_decks
        return {"tags": ("off",) if off else ("struggling",) if struggling(c) else (),
                "image": self.mgr.chk["off" if off else "on"],
                "values": (side_line(one_line(c.front), "front" in pics, "front" in imgs),
                           side_line(one_line(c.back, 70), "back" in pics, "back" in imgs),
                           short_deck(c.deck), nxt, gap, diff, sc.reps or "", sc.lapses or "")}

    def answered(self, card_id: int):
        """A card was answered: show it as it is now, in its place. The rest of the list is as it was, so it isn't filled
        again, nor sorted, till something else happens."""
        store, now, row = self.app.store, time.time(), str(card_id)
        there, shown = self.tree.exists(row), store.matches(card_id, self.mgr.deck, self.mgr.filter, now)
        if shown and not there and not self.search_text():
            self.refresh()                      # (one more for the filter that's on)
            return
        paused_decks = store.paused()
        self._head(now, paused_decks)
        if there and shown:
            self.tree.item(row, **self._row(store.get(card_id), now, paused_decks, store.card_pictures(card_id),
                                            set(store.card_images(card_id))))
        elif there:
            self.tree.delete(row)
            n = len(self.tree.get_children())
            self.count.say(f"Showing {n}", str(n))
        if self.editor.shows(card_id):
            self.load_editor(keep_dirty=True)

    def refresh(self):
        """Fill the list again from the cards, with the same rows chosen and at the same place. What's being
        typed in the editor isn't lost."""
        m, store, now = self.mgr, self.app.store, time.time()
        deck, paused_decks = m.deck, store.paused()
        self._head(now, paused_decks)
        sel = set(self.tree.selection())
        yview = self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        cards = store.search(self.search_text(), deck, m.filter, m.sort, m.sort_desc, now)
        pictures, images = store.all_card_pictures(), store.all_card_image_sides()
        for c in cards:
            self.tree.insert("", "end", iid=str(c.id), **self._row(c, now, paused_decks, pictures.get(c.id, {}),
                                                                   images.get(c.id, set())))
        keep = [i for i in sel if self.tree.exists(i)]
        if keep:
            self.tree.selection_set(keep)
        self.tree.yview_moveto(yview)
        self.count.say(f"Showing {len(cards)}", str(len(cards)))
        if cards:
            self.empty.place_forget()
        else:
            msg = ("No cards match." if self.search_text() or m.filter != "all"
                   else "No cards here yet. Add one, or import a file.")
            self.empty.config(text=msg)
            self.empty.place(relx=0.5, rely=0.35, anchor="center")
        self.load_editor(keep_dirty=True)

    def selected_ids(self) -> list[int]:
        """The ids of the cards chosen in the list."""
        return [int(i) for i in self.tree.selection()]

    def _click(self, e):
        """A click on a card's tick box turns it on or off (the row isn't selected)."""
        t = self.tree
        row = t.identify_row(e.y)
        if not row or t.identify_element(e.x, e.y) != "image":
            return None
        self.set_off([int(row)], "off" not in t.item(row, "tags"))
        return "break"

    def _right_click(self, e):
        """The menu of the card that's clicked, or of all that are chosen if it's one of them."""
        row = self.tree.identify_row(e.y)
        if not row:
            return
        if row not in self.tree.selection():
            self.tree.selection_set(row)
        ids = self.selected_ids()
        cards = [c for c in map(self.app.store.get, ids[:MOST_SENT]) if c is not None]
        m = menu(self.tree)
        if len(ids) == 1:
            m.add_command(label="Edit…", command=lambda: self.app.open_card_dialog(card=self.app.store.get(ids[0])))
            add_send(m, self.app, NODES["card"].of(cards[0]), self.tree)
        else:
            words = [w for c in cards if (w := self.app.vocab.card_word(c.front, c.back))]
            if words:
                add_send(m, self.app, [("A list of these words", {"kind": "words", "words": list(dict.fromkeys(words))})],
                         self.tree)
        m.add_command(label="Turn on or off", command=self.toggle_selected)
        m.add_separator()
        m.add_command(label="Delete…", command=self.delete)
        m.tk_popup(e.x_root, e.y_root)

    def toggle_selected(self):
        """Turn the chosen cards off if any of them is on, otherwise on."""
        ids = self.selected_ids()
        if ids:
            any_on = any("off" not in self.tree.item(str(i), "tags") for i in ids)
            self.set_off(ids, any_on)

    def set_off(self, ids: list[int], off: bool):
        """Turn cards off or on. A card in a deck that's turned off can't be turned on alone: the page says
        which deck to tick."""
        store = self.app.store
        if not off:
            paused = store.paused()
            blocked = sorted({c.deck for c in map(store.get, ids) if c and c.deck in paused})
            if blocked:
                self.count.say(f"{short_deck(blocked[0])} is turned off: tick it in the deck list",
                               "Its deck is turned off")
                return
        store.set_off(ids, off)
        self.app.changed()

    def load_editor(self, keep_dirty: bool = False):
        """Show the chosen cards in the editor. With keep_dirty, a card you've started changing stays as you
        have it, until you choose another: then it's saved."""
        self.editor.load(self.selected_ids(), keep_dirty)

    def choose(self, card_id: int):
        """Choose one card in the list, if it's there."""
        if self.tree.exists(str(card_id)):
            self.tree.selection_set(str(card_id))
            self.tree.see(str(card_id))

    def close(self):
        """The app is closing: save what you've changed in the editor."""
        self.editor.leave(quietly=True)

    def delete(self, ids=None):
        """Delete these cards, or the chosen ones, after asking."""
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

        self.empty = tk.Label(f, text=f"Select a card to edit it.\nShift- or {CTRL}-click to "
                              "select several.", bg=SURFACE, fg=MUTED, font=F_UI, justify="center")

        # single card
        one = self.one = tk.Frame(f, bg=SURFACE)
        one.columnconfigure(0, weight=1)
        self.badge = tk.Label(one, bg=SURFACE, fg=MUTED, font=F_SMALL_BOLD, anchor="w")
        self.badge.grid(row=0, column=0, sticky="ew")
        tk.Label(one, text="Deck", bg=SURFACE, fg=MUTED, font=F_SMALL).grid(row=1, column=0, sticky="w", pady=(8, 0))
        # for a card that won't stick (stuck_card.py)
        self.stuck_btn = FlatButton(one, "Not sticking?", self._help, kind="ghost", font=F_SMALL, padx=6, pady=2)
        self.deck = ttk.Combobox(one)
        self.deck.grid(row=2, column=0, sticky="ew", pady=(3, 8))
        # each side: its name, with Add a cutout… and Add an image… at its right; its cutout from a manuscript and
        # its image of your own (card_pictures.py), if it has them; its text
        self.slots, self.images, boxes = {}, {}, {}
        for row, side, name, lines in ((3, "front", "Front", 3), (7, "back", "Back", 4)):
            tk.Label(one, text=name, bg=SURFACE, fg=MUTED, font=F_SMALL).grid(row=row, column=0, sticky="w")
            adds = tk.Frame(one, bg=SURFACE)
            adds.grid(row=row, column=0, sticky="e")
            self.slots[side] = PictureSlot(self.app, one, SURFACE, self._dirty_hint, compact=True)
            self.slots[side].put({"row": row + 1, "column": 0, "sticky": "w", "pady": (4, 0)},
                                 {"in_": adds, "row": 0, "column": 0})
            self.images[side] = ImageSlot(self.app, one, SURFACE, self._dirty_hint, compact=True)
            self.images[side].put({"row": row + 2, "column": 0, "sticky": "w", "pady": (4, 0)},
                                  {"in_": adds, "row": 0, "column": 1})
            box = boxes[side] = text_box(one, lines)
            box.configure(bg=BG)
            box.grid(row=row + 3, column=0, sticky="ew", pady=(3, 8))
            self.images[side].paste_into(box)
        self.front, self.back = boxes["front"], boxes["back"]
        self.front.configure(font=ui_font(12))
        row = tk.Frame(one, bg=SURFACE)
        row.grid(row=11, column=0, sticky="ew")
        btns = tk.Frame(row, bg=SURFACE)
        btns.pack(fill="x")
        self.save_btn = FlatButton(btns, "Save", self.save, kind="primary", pady=4)
        self.save_btn.pack(side="left")
        self.status = tk.Label(btns, bg=SURFACE, fg=MUTED, font=F_SMALL)
        self.status.pack(side="left", padx=(10, 0))
        # while there are changes that aren't saved, in place of Find in texts
        self.revert_btn = FlatButton(btns, "Put back", self.revert, kind="ghost", pady=4)
        # every sentence in your texts with the card's word in it (places_window.py)
        self.find_btn = FlatButton(btns, "Find in texts", self.find_in_texts, pady=4)
        self.find_btn.pack(side="right")
        self.find_btn.bind("<Enter>", lambda e: self._find_hint(True), add="+")
        self.find_btn.bind("<Leave>", lambda e: self._find_hint(False), add="+")
        keys.follow(self.status, self._dirty_hint)
        self.find_note = tk.Label(row, bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="w", justify="left",
                                  wraplength=int(290 * s))
        self.find_unit, self.find_why = "", ""
        self.parts = PartsButton(self.app, row, pady=4)     # there when the card is a Greek verb alone
        # shown as a sentence from your texts with its word missing (texts/gaps.py), for a card that teaches one word
        self.gap_on = tk.BooleanVar()
        self.gap_tick = ttk.Checkbutton(row, text="Ask for it in a sentence, with the word missing",
                                        variable=self.gap_on, command=self._set_gap, style="Surface.TCheckbutton")
        self.gap_note = tk.Label(row, bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="w", justify="left",
                                 wraplength=int(290 * s))
        for w in (self.front, self.back):
            keys.bind(w, "every.save", lambda e: (self.save(), "break")[1])
            w.bind("<KeyRelease>", lambda e: self._dirty_hint())
        keys.bind(self.deck, "every.save", lambda e: (self.save(), "break")[1])

        for slot in (*self.slots.values(), *self.images.values()):
            slot.add_btn.lift()                 # Tab goes from one side to the other, and to these after Save
        # in a short window this is what's cut off first; then the boxes for the two sides are lower
        rest = tk.Frame(one, bg=SURFACE)
        rest.grid(row=12, column=0, sticky="new")
        rest.columnconfigure(0, weight=1)
        one.rowconfigure(12, weight=1000)
        one.rowconfigure((6, 10), weight=1, minsize=int(50 * s))
        self.info = tk.Frame(rest, bg=SURFACE)
        self.info.grid(row=0, column=0, sticky="ew", pady=(14, 0))
        tk.Label(rest, text="HISTORY", bg=SURFACE, fg=MUTED, font=F_SMALL_BOLD).grid(
            row=1, column=0, sticky="w", pady=(14, 4))
        self.hist = tk.Frame(rest, bg=SURFACE)
        self.hist.grid(row=2, column=0, sticky="ew")
        acts = self.acts = tk.Frame(f, bg=SURFACE)          # at the bottom, whatever the rest leaves room for
        FlatButton(acts, "Reset progress", lambda: self.reset(), kind="ghost", font=F_SMALL,
                   padx=8, pady=3).pack(side="left")
        FlatButton(acts, "Delete", lambda: self.page.delete(), kind="ghost", font=F_SMALL,
                   padx=8, pady=3).pack(side="right")
        # forgotten, found out while reading say: back to the pop-ups (forget_button.py), and what that did
        self.forget = ForgetButton(self.app, acts, self._forgot, font=F_SMALL, padx=8, pady=3)
        self.forget_note = tk.Label(f, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL, anchor="w", justify="left",
                                    wraplength=int(290 * s))
        self.note_for = None            # the card forget_note is about
        # choosing another card saved the changes to the last one: what it was, and the cards that were chosen
        self.left: tuple | None = None
        self.left_for: list[int] = []
        self.left_note = tk.Frame(f, bg=SURFACE)
        self.left_said = tk.Label(self.left_note, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL, anchor="w", justify="left",
                                  wraplength=int(220 * s))
        self.left_said.pack(side="left")
        self.left_undo = FlatButton(self.left_note, "Undo", self._unsave, kind="ghost", font=F_SMALL, padx=8, pady=3)
        self.left_undo.pack(side="right")

        # several cards
        many = self.many = tk.Frame(f, bg=SURFACE)
        many.columnconfigure(0, weight=1)
        self.many_lbl = tk.Label(many, bg=SURFACE, fg=TEXT, font=ui_semibold(12), anchor="w")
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
        self.many_parts = PartsButton(self.app, many, pady=4)
        gaps = self.many_gaps = tk.Frame(many, bg=SURFACE)
        self.noted: set[int] = set()        # the cards many_note is about
        tk.Label(gaps, text="Ask for them in a sentence, with the word missing", bg=SURFACE, fg=MUTED, font=F_SMALL
                 ).pack(anchor="w")
        for text, on in (("Yes", True), ("No", False)):
            FlatButton(gaps, text, lambda on=on: self._set_gaps(on), pady=4).pack(side="left", padx=(0, 6), pady=(3, 0))
        self.many_note = tk.Label(many, bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="w", justify="left",
                                  wraplength=int(290 * s))

    def _show(self, which):
        for w in (self.empty, self.one, self.many):
            w.grid_forget()
        if which is self.one:
            self.acts.grid(row=1, column=0, sticky="ew", pady=(14, 0))
        else:
            self.acts.grid_forget()
            self.forget_note.grid_forget()
        if which is self.empty:
            which.grid(row=0, column=0)
        else:
            which.grid(row=0, column=0, sticky="new")

    def pictures(self) -> dict[str, int | None]:
        """The cutout chosen for each side: {"front": cutout id or None, "back": …}."""
        return {side: slot.cutout for side, slot in self.slots.items()}

    def own_images(self) -> dict[str, bytes | None]:
        """The image of your own on each side: {"front": the picture or None, "back": …}."""
        return {side: slot.image for side, slot in self.images.items()}

    def shows(self, card_id: int) -> bool:
        """Whether it's this card that's in it."""
        return bool(self.loaded) and self.loaded[0] == card_id

    def is_dirty(self) -> bool:
        """Whether the card shown has changes you haven't saved."""
        if not self.loaded:
            return False
        _, front, back, deck, pics, imgs = self.loaded
        return (self.front.get("1.0", "end-1c").strip() != front
                or self.back.get("1.0", "end-1c").strip() != back
                or self.deck.get().strip() != deck or self.pictures() != pics or self.own_images() != imgs)

    def _dirty_hint(self):
        dirty = self.is_dirty()
        self.status.config(text="Unsaved changes" if dirty else keys.said("every.save"), fg=TEXT if dirty else MUTED)
        show, hide = (self.revert_btn, self.find_btn) if dirty else (self.find_btn, self.revert_btn)
        if not show.winfo_manager():
            hide.pack_forget()
            show.pack(side="right")

    def revert(self):
        """Put the card back as it was before you started changing it."""
        if self.loaded:
            self.load([self.loaded[0]])

    def leave(self, quietly: bool = False) -> bool:
        """The card is making way for another: save what you've changed, and say so, with a way back. False if it can't be
        saved, as a side has nothing on it. quietly: nothing more is to be shown."""
        if not self.is_dirty():
            return True
        new = self._typed()
        if new is None:
            return False
        was, self.loaded = self.loaded, None
        self._write(was[0], *new)
        if not quietly:
            self.left = was
            self.left_said.config(text=f"Your changes to “{one_line(new[0] or new[1], 24)}” are saved.")
            self.left_undo.pack(side="right")
            self.left_note.grid(row=3, column=0, sticky="ew", pady=(8, 0))
            self.left_for = self.page.selected_ids()
            self.app.changed()
        return True

    def _unsave(self):
        """Put the card that was saved when you left it back as it was."""
        card_id, *was = self.left
        if self.app.store.get(card_id) is not None:
            self._write(card_id, *was)
            self.app.changed()
        self.left_said.config(text="It's as it was before.")
        self.left_undo.pack_forget()

    def load(self, ids: list[int], keep_dirty: bool = False):
        """Show one card to edit, or what can be done with several, or a hint when there are none. With keep_dirty, a card
        you've changed stays while it's the one that's chosen, or while none is, as when a search leaves it out; when it's
        another's turn, it's saved. Without, what you've changed is dropped."""
        if keep_dirty and self.is_dirty() and self.app.store.get(self.loaded[0]) is not None:
            here = self.loaded[0]
            if not ids:
                ids = [here]
            elif ids != [here] and not self.leave():
                self.status.config(text="Each side needs text or a picture", fg=WARN)
                self.page.choose(here)
                return
        if self.left and ids != self.left_for:
            self.left = None
            self.left_note.grid_forget()
        decks = self.app.store.decks()
        if not ids:
            self.loaded = None
            self._show(self.empty)
            return
        if len(ids) > 1:
            self.loaded = None
            self.many_lbl.config(text=f"{len(ids)} cards selected")
            if self.many_parts.show_for(ids):
                self.many_parts.button.grid(row=7, column=0, sticky="w", pady=(18, 0))
            else:
                self.many_parts.button.grid_forget()
            if set(ids) != self.noted:
                self.many_note.grid_forget()
            if self._words(ids):
                self.many_gaps.grid(row=8, column=0, sticky="w", pady=(18, 0))
            else:
                self.many_gaps.grid_forget()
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
            have, own = self.app.store.card_pictures(card.id), self.app.store.card_images(card.id)
            for side, slot in self.slots.items():
                slot.set(have.get(side))
                self.images[side].set(own.get(side))
            self.loaded = (card.id, card.front, card.back, card.deck, self.pictures(), self.own_images())
            self._dirty_hint()
        self._info(card)
        self._find_state(card)
        if self.forget.show_for([card.id]):
            self.forget.button.pack(side="left", padx=(6, 0))
        else:
            self.forget.button.pack_forget()
        if self.parts.show_for([card.id]):
            self.parts.button.pack(anchor="w", pady=(8, 0))
        else:
            self.parts.button.pack_forget()
        self._gap_state(card)
        if struggling(card):
            self.stuck_btn.grid(row=1, column=0, sticky="e", pady=(8, 0))
        else:
            self.stuck_btn.grid_forget()
        if self.note_for != card.id:
            self.forget_note.grid_forget()
        self._show(self.one)

    def _forgot(self, text: str):
        """Mark as forgotten was clicked (or Undo): say what it did, and show the card's new schedule."""
        card = self.app.store.get(self.forget.ids[0])
        self.note_for = card.id if card else None
        self.forget_note.config(text=text)
        self.forget_note.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        if card:
            self._info(card)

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
        b._bg, b._hover = (SURFACE_HI, HOVER) if unit else (SURFACE, SURFACE)
        b.config(bg=b._bg, fg=TEXT if unit else MUTED, cursor="hand2" if unit else "arrow")
        if unit:
            self.find_note.pack_forget()

    def _words(self, ids: list[int]) -> list[int]:
        """The cards among these that teach one word, if there are texts to find sentences in."""
        if not self.app.library.available:
            return []
        self.app.vocab.refresh()
        return [i for i in ids if self.app.vocab.units.get(i)]

    def _gap_state(self, card):
        """The tick for asking in a sentence, and what's to be said of it."""
        self.gap_on.set(card.gap)
        self.gap_tick.pack_forget()
        self.gap_note.pack_forget()
        if not card.gap and not self._words([card.id]):
            return
        self.gap_tick.pack(anchor="w", pady=(8, 0))
        if card.gap:
            self.gap_note.config(text=self._gap_said(card))
            self.gap_note.pack(fill="x", pady=(2, 0))

    def _gap_said(self, card) -> str:
        gap, _ = self.app.gap_for(card)
        if gap is not None:
            return f"Another sentence each time, such as: {gap.quote.line}"
        if self.app.sentences.busy:
            return "Your texts are being gone through for sentences. Until that's done, the card shows as it's written."
        return "None of your texts has a whole sentence with this word, so the card shows as it's written."

    def _set_gap(self):
        if self.loaded:
            self.app.store.set_gap([self.loaded[0]], self.gap_on.get())
            self.app.changed()

    def _set_gaps(self, on: bool):
        ids = self.page.selected_ids()
        words = self._words(ids)
        self.app.store.set_gap(words, on)
        if on:
            self.app.sentences.bring_up_to_date(self.app.library.stamp)
        self.app.changed()
        n = len(words)
        said = f"{n:,} {'card' if n == 1 else 'cards'} will {'' if on else 'no longer '}be asked for in a sentence."
        if n < len(ids):
            rest = len(ids) - n
            said += " The other one doesn't teach one word." if rest == 1 else f" The other {rest:,} don't teach one word."
        self.noted = set(ids)
        self.many_note.config(text=said)
        self.many_note.grid(row=9, column=0, sticky="ew", pady=(6, 0))

    def _help(self):
        if self.loaded:
            self.app.open_stuck_card(self.loaded[0], parent=self.page.mgr.top)

    def _find_hint(self, on: bool):
        if on and self.find_why:
            self.find_note.config(text=self.find_why)
            self.find_note.pack(fill="x", pady=(6, 0))
        else:
            self.find_note.pack_forget()

    def find_in_texts(self):
        """Open the window with every place this card's word is in your texts, or say why it can't."""
        if not self.find_unit:
            self._find_hint(True)
            return
        from scriptorium.ui.places_window import PlacesWindow
        PlacesWindow.show(self.app, self.find_unit, self.page.mgr.top)

    def _info(self, card):
        sc, now = card.sched, time.time()
        chance = self.app.store.recall_chance(card, now)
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
                ("Recall now", "—" if chance is None else f"{chance * 100:.0f}%"),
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
            marked = r["marked"]            # Mark as forgotten, not a number you pressed
            tk.Label(row, text="–" if marked else str(r["rating"]), bg=RATING_COLORS[r["rating"]], fg=ON_COLOR,
                     font=F_SMALL_BOLD, width=3).pack(side="left")
            when = datetime.fromtimestamp(r["ts"]).strftime("%d %b, %H:%M")
            tk.Label(row, text=when, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL).pack(side="left", padx=(8, 0))
            what = "Marked as forgotten" if marked else RATING_LABELS[r["rating"]]
            tk.Label(row, text=f"{what} · {band_name(r['rating'])}", bg=SURFACE,
                     fg=MUTED, font=F_SMALL).pack(side="right")
        if len(hist) > 8:
            tk.Label(self.hist, text=f"and {len(hist) - 8} earlier", bg=SURFACE, fg=MUTED,
                     font=F_SMALL).pack(anchor="w", pady=(2, 0))

    def _typed(self) -> tuple | None:
        """What's in the editor: the two sides, the deck, the cutouts and the images. None if a side has neither text nor
        a picture."""
        front = self.front.get("1.0", "end-1c").strip()
        back = self.back.get("1.0", "end-1c").strip()
        pics, imgs = self.pictures(), self.own_images()
        if any(not text and pics[side] is None and imgs[side] is None
               for side, text in (("front", front), ("back", back))):
            return None
        return front, back, self.deck.get().strip() or "Default", pics, imgs

    def _write(self, card_id: int, front: str, back: str, deck: str, pics: dict, imgs: dict):
        self.app.store.update_text(card_id, front, back, deck)
        self.app.store.set_card_pictures(card_id, pics)
        self.app.store.set_card_images(card_id, imgs)

    def save(self):
        """Save the card. A side left with neither text nor a picture (a cutout or an image) is refused."""
        if not self.loaded:
            return
        new = self._typed()
        if new is None:
            self.status.config(text="Each side needs text or a picture", fg=WARN)
            return
        self._write(self.loaded[0], *new)
        self.loaded = (self.loaded[0], *new)
        self.app.changed()
        self._dirty_hint()
        self.status.config(text="Saved", fg=MUTED)

    def move(self):
        """Move the chosen cards to the deck picked."""
        deck = self.move_deck.get().strip()
        ids = self.page.selected_ids()
        if deck and ids:
            self.app.store.move(ids, deck)
            self.app.changed()
            if clean_deck(deck) in self.app.store.paused():
                self.page.count.say(f"{short_deck(deck)} is turned off, so they won't come up", "Its deck is turned off")

    def reset(self):
        """Make the chosen cards new again, after asking."""
        ids = self.page.selected_ids()
        if ids and messagebox.askyesno("Reset progress", f"Make {len(ids)} card"
                                       f"{'s' if len(ids) > 1 else ''} new again?",
                                       parent=self.page.mgr.top):
            self.app.store.reset(ids)
            self.app.changed()
