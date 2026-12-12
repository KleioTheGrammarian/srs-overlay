"""Small windows: add/edit card, import, text prompt; plus the startup setting."""
from __future__ import annotations

import os
import sys
import tkinter as tk
import winreg
from tkinter import ttk

import win32 as w32
from theme import (ACCENT, ACCENT_HI, BG, F_LABEL, F_SMALL, LINE, MUTED, SURFACE, TEXT, TEXT_DIM,
                   FlatButton, entry, text_box)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "Scriptorium"
OLD_RUN_NAME = "SRS Overlay"        # the sign-in entry's name before the app was renamed
WARN = "#EE7D45"


# ---------------------------------------------------------------- startup

def launch_command() -> str:
    """How Windows starts the app at sign-in: quietly, in the tray (--tray)."""
    if getattr(sys, "frozen", False):           # the packaged Scriptorium.exe
        return f'"{sys.executable}" --tray'
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Scriptorium.pyw")
    return f'"{pyw}" "{script}" --tray'


def startup_command(name: str = RUN_NAME) -> str | None:
    """The sign-in entry as it stands, or None when there isn't one."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return str(winreg.QueryValueEx(k, name)[0])
    except OSError:
        return None


def keep_startup_entry(wanted: bool) -> None:
    """At start-up: put the sign-in entry back if it's wanted and missing, and bring
    an older version's up to date: one without --tray (which would open the window at
    every sign-in) or one under the app's old name (which would start it twice)."""
    old = startup_command(OLD_RUN_NAME)
    entry = startup_command()
    if (wanted or is_ours(entry) or old is not None) and entry != launch_command():
        set_start_with_windows(True)
    if old is not None:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, OLD_RUN_NAME)


def is_ours(entry: str | None) -> bool:
    """Is a sign-in entry this kind of copy's (the packaged program's, or one run from the
    sources)? Then it's brought up to date; the other kind's is left alone, so an installed
    copy and one run from the sources (which keep separate data) don't take it from each other."""
    if entry is None:
        return False
    packaged = ".pyw" not in entry.lower() and "app.py" not in entry.lower()
    return packaged == bool(getattr(sys, "frozen", False))


def starts_with_windows() -> bool:
    return startup_command() is not None


def set_start_with_windows(on: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(k, RUN_NAME)
            except FileNotFoundError:
                pass


# ---------------------------------------------------------------- helpers

def style_window(win: tk.Toplevel):
    win.update_idletasks()
    w32.dark_title_bar(w32.top_hwnd(win))


def place_center(win: tk.Toplevel, w: int, h: int, parent: tk.Misc | None = None):
    if parent is not None and parent.winfo_viewable():
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 3
    else:
        x = (win.winfo_screenwidth() - w) // 2
        y = (win.winfo_screenheight() - h) // 3
    win.geometry(f"{w}x{h}+{x}+{y}")


def bring_forward(win: tk.Toplevel, focus: tk.Widget | None = None):
    win.attributes("-topmost", True)
    win.lift()
    win.focus_force()
    (focus or win).focus_set()
    win.after(400, lambda: win.winfo_exists() and win.attributes("-topmost", False))


def ask_text(app, parent, title: str, prompt: str, initial: str = "") -> str | None:
    """A themed one-line text prompt. Returns None if cancelled."""
    s = app.scale
    top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
    top.title(title)
    top.transient(parent)
    top.resizable(False, False)
    result: list[str | None] = [None]
    tk.Label(top, text=prompt, bg=BG, fg=MUTED, font=F_LABEL).pack(anchor="w")
    e = entry(top, width=44)
    e.configure(font=("Segoe UI", 11))
    e.pack(fill="x", pady=(6, 16), ipady=5, ipadx=6)
    e.insert(0, initial)
    e.select_range(0, "end")
    bar = tk.Frame(top, bg=BG)
    bar.pack(anchor="e")

    def ok(_=None):
        result[0] = e.get().strip()
        top.destroy()

    FlatButton(bar, "Cancel", top.destroy, kind="ghost").pack(side="left", padx=(0, 8))
    FlatButton(bar, "OK", ok, kind="primary").pack(side="left")
    top.bind("<Return>", ok)
    top.bind("<Escape>", lambda _: top.destroy())
    place_center(top, int(440 * s), int(150 * s), parent)
    style_window(top)
    bring_forward(top, e)
    top.grab_set()
    top.wait_window()
    return result[0] or None


# ---------------------------------------------------------------- card dialog

class CardDialog:
    """Add a new card, or edit one when `card` is given."""

    def __init__(self, app, card=None, on_saved=None, prev_fg: int = 0, deck: str | None = None):
        self.app, self.card, self.on_saved, self.prev_fg = app, card, on_saved, prev_fg
        s = app.scale
        top = self.top = tk.Toplevel(app.root, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Edit card" if card else "Add card")
        top.columnconfigure(0, weight=1)

        tk.Label(top, text="Deck", bg=BG, fg=MUTED, font=F_LABEL).grid(row=0, column=0, sticky="w")
        self.deck = ttk.Combobox(top, values=app.store.decks(), font=("Segoe UI", 11))
        self.deck.set(card.deck if card else (deck or app.last_deck))
        self.deck.grid(row=1, column=0, sticky="ew", pady=(4, 14))

        tk.Label(top, text="Front", bg=BG, fg=MUTED, font=F_LABEL).grid(row=2, column=0, sticky="w")
        self.front = text_box(top, 4)
        self.front.grid(row=3, column=0, sticky="nsew", pady=(4, 14))
        tk.Label(top, text="Back", bg=BG, fg=MUTED, font=F_LABEL).grid(row=4, column=0, sticky="w")
        self.back = text_box(top, 5)
        self.back.grid(row=5, column=0, sticky="nsew", pady=(4, 6))
        top.rowconfigure(3, weight=1)
        top.rowconfigure(5, weight=1)
        if card:
            self.front.insert("1.0", card.front)
            self.back.insert("1.0", card.back)

        self.status = tk.Label(top, text="Ctrl+Enter saves", bg=BG, fg=MUTED, font=F_SMALL)
        self.status.grid(row=6, column=0, sticky="w", pady=(0, 10))

        bar = tk.Frame(top, bg=BG)
        bar.grid(row=7, column=0, sticky="e")
        FlatButton(bar, "Cancel", self.close, kind="ghost").pack(side="left", padx=(0, 8))
        if not card:
            FlatButton(bar, "Save and add another", lambda: self.save(again=True)
                       ).pack(side="left", padx=(0, 8))
        FlatButton(bar, "Save", self.save, kind="primary").pack(side="left")

        top.bind("<Control-Return>", lambda e: (self.save(again=not card), "break")[1])
        top.bind("<Escape>", lambda e: self.close())
        top.protocol("WM_DELETE_WINDOW", self.close)

        place_center(top, int(520 * s), int(470 * s))
        style_window(top)
        bring_forward(top, self.front)

    def save(self, again: bool = False):
        front = self.front.get("1.0", "end").strip()
        back = self.back.get("1.0", "end").strip()
        deck = self.deck.get().strip() or "Default"
        if not front or not back:
            self.status.config(text="Both sides need some text.", fg=WARN)
            return
        if self.card:
            self.app.store.update_text(self.card.id, front, back, deck)
        else:
            self.app.store.add(front, back, deck)
        self.app.last_deck = deck
        if self.on_saved:
            self.on_saved()
        self.app.changed()
        if again:
            self.front.delete("1.0", "end")
            self.back.delete("1.0", "end")
            self.deck.config(values=self.app.store.decks())
            self.status.config(text=f"Added to {deck.replace('::', ' › ')}.", fg=MUTED)
            self.front.focus_set()
        else:
            self.close()

    def close(self):
        self.top.destroy()
        if self.prev_fg:
            w32.activate(self.prev_fg)


# ---------------------------------------------------------------- import dialog

def read_text_file(path: str) -> str:
    try:
        with open(path, encoding="utf-8-sig") as f:
            return f.read()
    except UnicodeDecodeError:
        with open(path, encoding="cp1252") as f:
            return f.read()


class ImportDialog:
    """Import one or more files. Files that name their own deck keep it; the
    others go into the deck typed here (one sub-deck per file when there are
    several)."""

    def __init__(self, app, parent, paths: list[str], source_name: str):
        self.app, self.paths = app, paths
        s = app.scale
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Import cards")
        top.transient(parent)
        top.resizable(False, False)

        names = [os.path.basename(p) for p in paths]
        what = names[0] if len(names) == 1 else f"{len(names)} files from {source_name}"
        tk.Label(top, text=what, bg=BG, fg=TEXT, font=("Segoe UI Semibold", 12)).pack(anchor="w")
        if len(names) > 1:
            more = ", ".join(names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4 else "")
            tk.Label(top, text=more, bg=BG, fg=MUTED, font=F_SMALL, wraplength=int(420 * s),
                     justify="left").pack(anchor="w", pady=(2, 0))

        tk.Label(top, text="Deck", bg=BG, fg=MUTED, font=F_LABEL).pack(anchor="w", pady=(16, 0))
        self.deck = entry(top, width=44)
        self.deck.configure(font=("Segoe UI", 11))
        self.deck.pack(fill="x", pady=(4, 2), ipady=5, ipadx=6)
        default = os.path.splitext(names[0])[0] if len(names) == 1 else source_name
        self.deck.insert(0, default)
        hint = ("Used for lines that don't name a deck. "
                + ("Each file becomes its own deck inside this one." if len(names) > 1 else ""))
        tk.Label(top, text=hint, bg=BG, fg=MUTED, font=F_SMALL, wraplength=int(420 * s),
                 justify="left").pack(anchor="w")

        self.reverse = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="Also add reversed cards (back → front)",
                        variable=self.reverse).pack(anchor="w", pady=(14, 0))

        self.result = tk.Label(top, text="Lines can be  front, back[, deck]  (CSV or tab-separated) "
                               "or  front : back", bg=BG, fg=MUTED, font=F_SMALL,
                               wraplength=int(420 * s), justify="left")
        self.result.pack(anchor="w", pady=(14, 12))

        self.bar = tk.Frame(top, bg=BG)
        self.bar.pack(anchor="e")
        FlatButton(self.bar, "Cancel", top.destroy, kind="ghost").pack(side="left", padx=(0, 8))
        FlatButton(self.bar, "Import", self.run, kind="primary").pack(side="left")
        top.bind("<Escape>", lambda _: top.destroy())
        style_window(top)
        top.update_idletasks()
        place_center(top, int(470 * s), top.winfo_reqheight() + int(36 * s), parent)
        bring_forward(top, self.deck)
        top.grab_set()

    def run(self):
        base = self.deck.get().strip() or "Imported"
        added = dupes = 0
        for p in self.paths:
            stem = os.path.splitext(os.path.basename(p))[0]
            deck = base if len(self.paths) == 1 else f"{base}::{stem}"
            a, d = self.app.store.import_text(read_text_file(p), deck, self.reverse.get())
            added, dupes = added + a, dupes + d
        self.app.changed()
        msg = f"Imported {added} card{'s' if added != 1 else ''}."
        if dupes:
            msg += f" Skipped {dupes} already in your collection."
        if not added and not dupes:
            msg = "No cards found in those files."
        self.result.config(text=msg, fg=TEXT if added else WARN)
        for w in self.bar.winfo_children():
            w.destroy()
        FlatButton(self.bar, "Done", self.top.destroy, kind="primary").pack()


class CreditsWindow:
    """Settings → Credits and licenses: everything Scriptorium is built on (credits.py)."""
    _open: "CreditsWindow | None" = None

    @classmethod
    def show(cls, app, parent):
        if cls._open is not None and cls._open.top.winfo_exists():
            bring_forward(cls._open.top)
            return
        cls._open = cls(app, parent)

    def __init__(self, app, parent):
        from credits import CREDITS, INTRO
        s = app.scale
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Credits and licenses")
        top.transient(parent)
        tk.Label(top, text="Credits and licenses", bg=BG, fg=TEXT,
                 font=("Segoe UI Semibold", 13)).pack(anchor="w")

        bar = tk.Frame(top, bg=BG)
        bar.pack(side="bottom", anchor="e", pady=(12, 0))
        FlatButton(bar, "Close", top.destroy, kind="primary").pack()

        box = tk.Frame(top, bg=SURFACE, highlightthickness=1, highlightbackground=LINE)
        box.pack(fill="both", expand=True, pady=(10, 0))
        t = tk.Text(box, wrap="word", bg=SURFACE, fg=TEXT, relief="flat", font=("Segoe UI", 10),
                    padx=14, pady=10, cursor="arrow", highlightthickness=0,
                    selectbackground=ACCENT, selectforeground="#FFFFFF", spacing1=1, spacing3=1)
        sb = ttk.Scrollbar(box, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        t.pack(side="left", fill="both", expand=True)
        t.tag_configure("intro", foreground=TEXT_DIM, spacing3=6)
        t.tag_configure("group", font=("Segoe UI Semibold", 9), foreground=MUTED, spacing1=14, spacing3=4)
        t.tag_configure("name", font=("Segoe UI Semibold", 10), spacing1=8)
        t.tag_configure("by", foreground=TEXT_DIM, lmargin1=12, lmargin2=12)
        t.tag_configure("note", foreground=MUTED, lmargin1=12, lmargin2=12)
        t.tag_configure("lic", foreground=TEXT, lmargin1=12, lmargin2=12)
        t.tag_configure("link", foreground=ACCENT_HI, underline=True)
        t.insert("end", INTRO + "\n", "intro")
        for n, (group, items) in enumerate(CREDITS):
            t.insert("end", group.upper() + "\n", "group")
            for i, (name, by, lic, url, note) in enumerate(items):
                tag = f"url{n}_{i}"
                t.insert("end", name, ("name", "link", tag) if url else ("name",))
                t.insert("end", "\n", "name")
                t.insert("end", by + "\n", "by")
                t.insert("end", "License: " + lic + "\n", "lic")
                if note:
                    t.insert("end", note + "\n", "note")
                if url:
                    t.tag_bind(tag, "<Button-1>", lambda _e, u=url: os.startfile(u))
                    t.tag_bind(tag, "<Enter>", lambda _e: t.configure(cursor="hand2"))
                    t.tag_bind(tag, "<Leave>", lambda _e: t.configure(cursor="arrow"))
        t.configure(state="disabled")
        t.bind("<MouseWheel>", lambda e: (t.yview_scroll(int(-e.delta / 120) * 3, "units"), "break")[1])

        top.bind("<Escape>", lambda _: top.destroy())
        style_window(top)
        place_center(top, int(620 * s), int(640 * s), parent)
        bring_forward(top, t)


class AnkiImportDialog:
    """Bring in what was read from Anki files: shows the decks it will make
    (each marked "[anki-…]") and what's left behind, then imports on request."""

    def __init__(self, app, parent, found: list, problems: list[str]):
        self.app = app
        self.cards = [(c.front, c.back, c.deck, c.suspended) for _, r in found for c in r.cards]
        s = app.scale
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Import from Anki")
        top.transient(parent)
        top.resizable(False, False)
        wrap = int(440 * s)

        names = [os.path.basename(p) for p, _ in found]
        what = names[0] if len(names) == 1 else f"{len(names)} Anki files"
        tk.Label(top, text=what, bg=BG, fg=TEXT, font=("Segoe UI Semibold", 12),
                 wraplength=wrap, justify="left").pack(anchor="w")

        counts: dict[str, int] = {}
        for _, _, deck, _ in self.cards:
            counts[deck] = counts.get(deck, 0) + 1
        tk.Label(top, text=f"{len(self.cards)} cards in {len(counts)} deck{'s' if len(counts) != 1 else ''}",
                 bg=BG, fg=MUTED, font=F_LABEL).pack(anchor="w", pady=(14, 4))
        shown = sorted(counts)[:8]
        lines = [f"{d.replace('::', ' › ')}   {counts[d]}" for d in shown]
        if len(counts) > len(shown):
            lines.append(f"and {len(counts) - len(shown)} more")
        tk.Label(top, text="\n".join(lines), bg=BG, fg=TEXT, font=("Segoe UI", 10),
                 wraplength=wrap, justify="left").pack(anchor="w")

        notes = ["Cards come in as new: progress from Anki isn't brought over."]
        suspended = sum(c[3] for c in self.cards)
        if suspended:
            notes.append(f"{suspended} card{'s' if suspended != 1 else ''} suspended in Anki "
                         f"come{'s' if suspended == 1 else ''} in turned off.")
        media = sum(r.media for _, r in found)
        if media:
            notes.append(f"Pictures and sounds are left out ({media}).")
        empty = sum(r.empty for _, r in found)
        if empty:
            notes.append(f"{empty} card{'s' if empty != 1 else ''} with nothing on the front "
                         f"{'are' if empty != 1 else 'is'} skipped.")
        notes += [f"Couldn't read {p}" for p in problems]
        tk.Label(top, text="\n".join(notes), bg=BG, fg=MUTED, font=F_SMALL, wraplength=wrap,
                 justify="left").pack(anchor="w", pady=(14, 0))

        self.result = tk.Label(top, text="", bg=BG, fg=TEXT, font=F_SMALL, wraplength=wrap, justify="left")
        self.result.pack(anchor="w", pady=(10, 12))
        self.bar = tk.Frame(top, bg=BG)
        self.bar.pack(anchor="e")
        FlatButton(self.bar, "Cancel", top.destroy, kind="ghost").pack(side="left", padx=(0, 8))
        FlatButton(self.bar, "Import", self.run, kind="primary").pack(side="left")
        top.bind("<Escape>", lambda _: top.destroy())
        top.bind("<Return>", lambda _: self.run() if self.cards else None)
        style_window(top)
        top.update_idletasks()
        place_center(top, int(490 * s), top.winfo_reqheight() + int(36 * s), parent)
        bring_forward(top)
        top.grab_set()

    def run(self):
        cards, self.cards = self.cards, []
        added, dupes = self.app.store.import_cards(cards)
        self.app.changed()
        msg = f"Imported {added} card{'s' if added != 1 else ''}."
        if dupes:
            msg += f" Skipped {dupes} already in your collection."
        self.result.config(text=msg, fg=TEXT if added else WARN)
        for w in self.bar.winfo_children():
            w.destroy()
        FlatButton(self.bar, "Done", self.top.destroy, kind="primary").pack()
        self.top.bind("<Return>", lambda _: self.top.destroy())
