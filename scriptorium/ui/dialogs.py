"""Small windows: add/edit card, import, text prompt, credits."""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox, ttk

from scriptorium.core import look, textfile
from scriptorium.core.store import parse_card_text
from scriptorium.ui import keys
from scriptorium.ui.platform import notches, system
from scriptorium.ui.theme import (ACCENT, ACCENT_HI, BG, F_LABEL, F_SMALL, LINE, MUTED, ON_ACCENT, SURFACE, TEXT,
                                  TEXT_DIM, WARN, FlatButton, entry, text_box, ui_font, ui_semibold)


# ---------------------------------------------------------------- helpers

def style_window(win: tk.Toplevel):
    """Give a window a title bar in the app's theme, dark or light."""
    win.update_idletasks()
    system.title_bar(win, look.is_light())


def within_screen(win: tk.Misc, w: int, h: int) -> tuple[int, int]:
    """This size, or as much of it as the screen has room for (with its taskbar and a title bar)."""
    return min(w, win.winfo_screenwidth() - 20), min(h, win.winfo_screenheight() - 80)


def place_center(win: tk.Toplevel, w: int, h: int, parent: tk.Misc | None = None):
    """Make a window this size, in the middle of another, a little above centre, or of the screen if that one
    isn't showing. One too big for the screen is made to fit it."""
    w, h = within_screen(win, w, h)
    if parent is not None and parent.winfo_viewable():
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 3
    else:
        x = (win.winfo_screenwidth() - w) // 2
        y = (win.winfo_screenheight() - h) // 3
    win.geometry(f"{w}x{h}+{x}+{y}")


def bring_forward(win: tk.Toplevel, focus: tk.Widget | None = None):
    """Put a window in front of everything and give it the keyboard, even when another program has it. It only
    stays on top for a moment."""
    win.attributes("-topmost", True)
    win.lift()
    win.focus_force()
    (focus or win).focus_set()
    # (the main window's timer: a timer of a window closed before it goes off is left calling a name tkinter
    # may give something else, a button's hover say, which then gets called without its event)
    win._root().after(400, lambda: win.winfo_exists() and win.attributes("-topmost", False))


def sure_to_drop(parent: tk.Misc, what: str = "this card") -> bool:
    """Whether to close a window with something written in it that isn't saved: asks."""
    return messagebox.askyesno("Close without saving?", f"What you've written for {what} isn't saved. Close it all the same?",
                               icon="warning", default="no", parent=parent)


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
    e.configure(font=ui_font(11))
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
    """Add a new card, or edit one when `card` is given. Each side can have a cutout from a manuscript and an image
    of your own (card_pictures.py). A new card can start with `pictures` ({"front": cutout id}) and text;
    `from_cutout` is for one made from a cutout: it goes in the deck such cards went in last, and can come with one
    the other way round."""

    def __init__(self, app, card=None, on_saved=None, prev_fg: int = 0, deck: str | None = None,
                 pictures: dict[str, int] | None = None, front: str = "", back: str = "", from_cutout: bool = False):
        from scriptorium.ui.card_pictures import ImageSlot, PictureSlot      # (it uses this module's helpers)
        from scriptorium.ui.forget_button import ForgetButton
        self.app, self.card, self.on_saved, self.prev_fg = app, card, on_saved, prev_fg
        self.from_cutout = from_cutout and not card
        s = app.scale
        top = self.top = tk.Toplevel(app.root, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Edit card" if card else "Make a card from a cutout" if self.from_cutout else "Add card")
        top.columnconfigure(0, weight=1)

        tk.Label(top, text="Deck", bg=BG, fg=MUTED, font=F_LABEL).grid(row=0, column=0, sticky="w")
        self.deck = ttk.Combobox(top, values=app.store.decks(), font=ui_font(11))
        self.deck.set(card.deck if card else (deck or (app.store.setting("cutout_deck") if self.from_cutout
                                                       else app.last_deck)))
        self.deck.grid(row=1, column=0, sticky="ew", pady=(4, 14))

        # each side: its name, with Add a cutout… and Add an image… at its right; its cutout and its image, if it
        # has them; its text
        self.slots, self.images, boxes = {}, {}, {}
        have = app.store.card_pictures(card.id) if card else (pictures or {})
        own = app.store.card_images(card.id) if card else {}
        for row, side, name, lines in ((2, "front", "Front", 4), (6, "back", "Back", 5)):
            tk.Label(top, text=name, bg=BG, fg=MUTED, font=F_LABEL).grid(row=row, column=0, sticky="w")
            adds = tk.Frame(top, bg=BG)
            adds.grid(row=row, column=0, sticky="e")
            slot = self.slots[side] = PictureSlot(app, top, BG, self._fit)
            slot.cutout = have.get(side)
            slot.put({"row": row + 1, "column": 0, "sticky": "w", "pady": (6, 0)},
                     {"in_": adds, "row": 0, "column": 0})
            image = self.images[side] = ImageSlot(app, top, BG, self._fit)
            image.image = own.get(side)
            image.put({"row": row + 2, "column": 0, "sticky": "w", "pady": (6, 0)},
                      {"in_": adds, "row": 0, "column": 1})
            box = boxes[side] = text_box(top, lines)
            box.grid(row=row + 3, column=0, sticky="nsew", pady=(4, 14 if side == "front" else 6))
            image.paste_into(box)
            top.rowconfigure(row + 3, weight=1)
        self.front, self.back = boxes["front"], boxes["back"]
        self.front.insert("1.0", card.front if card else front)
        self.back.insert("1.0", card.back if card else back)
        self.reverse = tk.BooleanVar(top, self.from_cutout and app.store.setting("cutout_reverse") == "1")
        if self.from_cutout:
            ttk.Checkbutton(top, variable=self.reverse, text="Also make one the other way round: what it says "
                            "first, then the picture").grid(row=10, column=0, sticky="w", pady=(0, 8))

        for slot in (*self.slots.values(), *self.images.values()):
            slot.add_btn.lift()                 # Tab goes from one side to the other first, and to these after
        self.status = tk.Label(top, text=keys.said("every.done", after=" saves"), bg=BG, fg=MUTED, font=F_SMALL)
        self.status.grid(row=11, column=0, sticky="w", pady=(0, 10))

        bar = tk.Frame(top, bg=BG)
        bar.grid(row=12, column=0, sticky="e")
        FlatButton(bar, "Cancel", self.close, kind="ghost").pack(side="left", padx=(0, 8))
        if not card and not self.from_cutout:
            FlatButton(bar, "Save and add another", lambda: self.save(again=True)
                       ).pack(side="left", padx=(0, 8))
        FlatButton(bar, "Save", self.save, kind="primary").pack(side="left")
        # a card you've studied: Mark as forgotten, at the left (forget_button.py). It's done straight away,
        # whether the rest is saved or not.
        self.forget = ForgetButton(app, top, lambda text: self.status.config(text=text, fg=TEXT_DIM))
        if card and self.forget.show_for([card.id]):
            self.forget.button.grid(row=12, column=0, sticky="w")
        self.status.config(wraplength=int(470 * s), justify="left")

        again = not card and not self.from_cutout
        keys.bind(top, "every.done", lambda e: (self.save(again=again), "break")[1])
        top.bind("<Escape>", lambda e: self.leave())
        top.protocol("WM_DELETE_WINDOW", self.leave)
        self.had, self.told_of = self._written(), None

        top.update_idletasks()
        place_center(top, int(520 * s), max(int(470 * s), top.winfo_reqheight()))
        style_window(top)
        bring_forward(top, self.back if self.from_cutout else self.front)

    def _fit(self):
        """A picture was put on or taken off: grow the window if what's in it no longer fits."""
        top = self.top
        top.update_idletasks()
        need = top.winfo_reqheight()
        if need > top.winfo_height() > 1:
            top.geometry(f"{top.winfo_width()}x{min(need, top.winfo_screenheight() - 80)}")

    def _written(self) -> tuple:
        """What's in the window, to tell whether anything has been changed."""
        return (self.front.get("1.0", "end").strip(), self.back.get("1.0", "end").strip(),
                {k: s.cutout for k, s in self.slots.items()}, {k: s.image for k, s in self.images.items()})

    def _say_already(self, front: str, back: str) -> bool:
        """Say that there's a card for this word already, once: saving it again adds it all the same. Whether it said so."""
        if self.card or self.from_cutout or not front or self.told_of == (front, back):
            return False
        card = self.app.vocab.already(front, back)
        if card is None:
            return False
        self.told_of = front, back
        off = ", which is turned off" if card.off or card.deck in self.app.store.paused() else ""
        its = " / ".join(" ".join(x.split())[:60] for x in (card.front, card.back))
        self.status.config(text=f"You have a card like this: “{its}”, in {card.deck.replace('::', ' › ')}{off}. "
                                "Save again to add this one too.", fg=WARN)
        return True

    def save(self, again: bool = False):
        """Save the card and close. With `again`, for adding several, stay open and empty for the next one. A side
        can be left without text if it has a picture: a cutout, or an image. If you have a card for the word, it says so
        first."""
        front = self.front.get("1.0", "end").strip()
        back = self.back.get("1.0", "end").strip()
        deck = self.deck.get().strip() or "Default"
        pics = {side: slot.cutout for side, slot in self.slots.items()}
        imgs = {side: slot.image for side, slot in self.images.items()}
        if any(not text and pics[side] is None and imgs[side] is None
               for side, text in (("front", front), ("back", back))):
            self.status.config(text="Each side needs some text, or a picture.", fg=WARN)
            return
        if self._say_already(front, back):
            return
        store = self.app.store
        if self.card:
            store.update_text(self.card.id, front, back, deck)
            store.set_card_pictures(self.card.id, pics)
            store.set_card_images(self.card.id, imgs)
        else:
            card_id = store.add(front, back, deck)
            if any(v is not None for v in pics.values()):
                store.set_card_pictures(card_id, pics)
            if any(v is not None for v in imgs.values()):
                store.set_card_images(card_id, imgs)
            if self.reverse.get():
                other = store.add(back, front, deck)
                store.set_card_pictures(other, {"front": pics["back"], "back": pics["front"]})
                store.set_card_images(other, {"front": imgs["back"], "back": imgs["front"]})
        if self.from_cutout:
            cut = self.app.cutouts.by_id(pics["front"])
            if cut is not None and not cut.label and back:      # what it says, from the card
                self.app.cutouts.set_label(cut.id, back.splitlines()[0])
                self.app.cutouts_changed()
            store.set_setting("cutout_deck", deck)
            store.set_setting("cutout_reverse", "1" if self.reverse.get() else "0")
        self.app.last_deck = deck
        if self.on_saved:
            self.on_saved()
        self.app.changed()
        if again:
            self.front.delete("1.0", "end")
            self.back.delete("1.0", "end")
            for slot in (*self.slots.values(), *self.images.values()):
                slot.set(None)
            self.deck.config(values=self.app.store.decks())
            self.status.config(text=f"Added to {deck.replace('::', ' › ')}.", fg=MUTED)
            self.had = self._written()
            self.front.focus_set()
        else:
            self.close()

    def leave(self):
        """Esc, or the window's own button: close, after asking if something you've written would be lost."""
        if self._written() == self.had or sure_to_drop(self.top):
            self.close()

    def close(self):
        """Close without saving, and go back to the window you were in before."""
        self.top.destroy()
        if self.prev_fg:
            system.activate(self.prev_fg)


# ---------------------------------------------------------------- import dialog

SHOWN = 3                       # how many of a file's cards are shown before it's imported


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
        tk.Label(top, text=what, bg=BG, fg=TEXT, font=ui_semibold(12)).pack(anchor="w")
        if len(names) > 1:
            more = ", ".join(names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4 else "")
            tk.Label(top, text=more, bg=BG, fg=MUTED, font=F_SMALL, wraplength=int(420 * s),
                     justify="left").pack(anchor="w", pady=(2, 0))

        tk.Label(top, text="Deck", bg=BG, fg=MUTED, font=F_LABEL).pack(anchor="w", pady=(16, 0))
        self.deck = entry(top, width=44)
        self.deck.configure(font=ui_font(11))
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

        # the first few cards, so that a file read wrongly is seen before anything's added
        self.texts, self.unread = self._read()
        self.found = [c for text in self.texts.values() for c in parse_card_text(text)]
        self.result = tk.Label(top, text=self._says(), bg=BG, fg=MUTED if self.found else WARN, font=F_SMALL,
                               wraplength=int(420 * s), justify="left")
        self.result.pack(anchor="w", pady=(14, 0))
        self.first = tk.Frame(top, bg=SURFACE, padx=int(10 * s), pady=int(6 * s))
        for front, back, *_ in self.found[:SHOWN]:
            row = tk.Frame(self.first, bg=SURFACE)
            row.pack(fill="x")
            for side, color, width in ((front, TEXT, 170), (back, TEXT_DIM, 220)):
                cell = tk.Frame(row, bg=SURFACE, width=int(width * s), height=int(22 * s))
                cell.pack_propagate(False)
                cell.pack(side="left", padx=(0, int(8 * s)))
                tk.Label(cell, text=" ".join(side.split())[:80], bg=SURFACE, fg=color, font=F_SMALL, anchor="w").pack(
                    fill="both")
        if self.found:
            self.first.pack(fill="x", pady=(6, 0))

        self.bar = tk.Frame(top, bg=BG)
        self.bar.pack(anchor="e", pady=(12, 0))
        FlatButton(self.bar, "Cancel", top.destroy, kind="ghost").pack(side="left", padx=(0, 8))
        FlatButton(self.bar, "Import", self.run, kind="primary").pack(side="left")
        top.bind("<Escape>", lambda _: top.destroy())
        style_window(top)
        top.update_idletasks()
        place_center(top, int(470 * s), top.winfo_reqheight() + int(36 * s), parent)
        bring_forward(top, self.deck)
        top.grab_set()

    def _read(self) -> tuple[dict[str, str], list[str]]:
        """What's in each file, and those that couldn't be read."""
        texts, unread = {}, []
        for p in self.paths:
            try:
                texts[p] = textfile.read(p)
            except OSError as e:
                unread.append(f"{os.path.basename(p)}: {e.strerror or e}")
        return texts, unread

    def _says(self) -> str:
        n = len(self.found)
        said = [f"{n:,} card{'s' if n != 1 else ''}" + (", such as:" if n > SHOWN else ":")] if n else [
            "There are no cards in " + ("it" if len(self.paths) == 1 else "them") + ". Lines can be  front, back[, deck]  "
            "(CSV or tab-separated) or  front : back"]
        return "\n".join([*(f"Couldn't read {x}" for x in self.unread), *said])

    def run(self):
        """Import the files, then say how many cards came in and how many you had already."""
        base = self.deck.get().strip() or "Imported"
        added = dupes = 0
        for p, text in self.texts.items():
            stem = os.path.splitext(os.path.basename(p))[0]
            deck = base if len(self.paths) == 1 else f"{base}::{stem}"
            a, d = self.app.store.import_text(text, deck, self.reverse.get())
            added, dupes = added + a, dupes + d
        self.app.changed()
        msg = f"Imported {added} card{'s' if added != 1 else ''}."
        if dupes:
            msg += f" Skipped {dupes} already in your collection."
        if not added and not dupes:
            msg = "No cards found in those files."
        self.result.config(text=msg, fg=TEXT if added else WARN)
        self.first.pack_forget()
        for w in self.bar.winfo_children():
            w.destroy()
        FlatButton(self.bar, "Done", self.top.destroy, kind="primary").pack()


class CreditsWindow:
    """Settings → Credits and licenses: everything Scriptorium is built on (credits.py)."""
    _open: "CreditsWindow | None" = None

    @classmethod
    def show(cls, app, parent):
        """Open the window, or bring it forward if it's open."""
        if cls._open is not None and cls._open.top.winfo_exists():
            bring_forward(cls._open.top)
            return
        cls._open = cls(app, parent)

    def __init__(self, app, parent):
        from scriptorium.credits import CREDITS, INTRO
        s = app.scale
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Credits and licenses")
        top.transient(parent)
        tk.Label(top, text="Credits and licenses", bg=BG, fg=TEXT,
                 font=ui_semibold(13)).pack(anchor="w")

        bar = tk.Frame(top, bg=BG)
        bar.pack(side="bottom", anchor="e", pady=(12, 0))
        FlatButton(bar, "Close", top.destroy, kind="primary").pack()

        box = tk.Frame(top, bg=SURFACE, highlightthickness=1, highlightbackground=LINE, highlightcolor=LINE)
        box.pack(fill="both", expand=True, pady=(10, 0))
        t = tk.Text(box, wrap="word", bg=SURFACE, fg=TEXT, relief="flat", font=ui_font(10),
                    padx=14, pady=10, cursor="arrow", highlightthickness=0,
                    selectbackground=ACCENT, selectforeground=ON_ACCENT, spacing1=1, spacing3=1)
        sb = ttk.Scrollbar(box, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        t.pack(side="left", fill="both", expand=True)
        t.tag_configure("intro", foreground=TEXT_DIM, spacing3=6)
        t.tag_configure("group", font=ui_semibold(9), foreground=MUTED, spacing1=14, spacing3=4)
        t.tag_configure("name", font=ui_semibold(10), spacing1=8)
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
                    t.tag_bind(tag, "<Button-1>", lambda _e, u=url: system.open_path(u))
                    t.tag_bind(tag, "<Enter>", lambda _e: t.configure(cursor="hand2"))
                    t.tag_bind(tag, "<Leave>", lambda _e: t.configure(cursor="arrow"))
        t.configure(state="disabled")
        t.bind("<MouseWheel>", lambda e: (t.yview_scroll(int(-notches(e)) * 3, "units"), "break")[1])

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
        tk.Label(top, text=what, bg=BG, fg=TEXT, font=ui_semibold(12),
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
        tk.Label(top, text="\n".join(lines), bg=BG, fg=TEXT, font=ui_font(10),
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
        """Import the cards, then say how many came in and how many you had already."""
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
