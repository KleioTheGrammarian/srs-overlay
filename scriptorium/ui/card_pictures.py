"""Pictures on cards. A side of a card can have two: a cutout from a manuscript (texts/cutouts.py) and an image of
your own (a picture file, or one copied: core/store.py's card_images).

Where a card is written (the add and edit window, the Cards page), PictureSlot is a side's cutout and ImageSlot its
image; CutoutChooser picks one of your cutouts; CardChooser picks a card, and the side, to put a cutout on (the
Cutouts tab's Add to a card…). SideView shows a side where a card is answered: its cutout, its image, its text."""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from scriptorium.core.store import pretty_deck, short_deck
from scriptorium.texts.cutouts import narrow
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.pictures import IMAGE_TYPES, clipboard_image, image_file, pictures_of
from scriptorium.ui.platform import CTRL
from scriptorium.ui.theme import (BG, F_LABEL, F_SMALL, F_UI, MUTED, TEXT, TEXT_DIM, WARN, Chip, FlatButton, entry,
                                  menu, placeholder, typed)

SLOT_ROOM = (200, 64)           # a cutout where a card is written, at most
IMAGE_ROOM = (200, 110)         # an image there
COMPACT_ROOM = {"cutout": (170, 40), "image": (140, 56)}      # the same in the Cards page's narrow editor
LIST_ROOM = (110, 34)           # in a list to choose from
LISTED = 500                    # cards listed to choose from, at most
SIDE_NAMES = {"front": "the front", "back": "the back"}


def side_line(text: str, cutout: bool, image: bool = False) -> str:
    """A side of a card on one line of a list, saying it has a cutout, or an image."""
    marks = ("[cutout] " if cutout else "") + ("[image] " if image else "")
    return f"{marks}{text}".strip()


def _modal(top: tk.Toplevel, parent):
    """Keep a small window over its parent, and the rest of the app waiting, until it closes."""
    top.transient(parent)
    style_window(top)
    bring_forward(top)
    try:
        top.grab_set()
    except tk.TclError:             # not showing (yet)
        pass


class PictureSlot:
    """The cutout on one side of a card, where the card is written: its picture, small (`frame`), with where it's
    from, and Change… and Take it off; or else Add a cutout… (`add_btn`), if you have cutouts to choose from. The
    window puts the two where it wants them (put()), the picture over the side's text as on the card. Nothing is
    saved here: the window saves `cutout` (the chosen one's number, or None) with the card. `on_change` is called
    when it changes. `compact` makes it smaller, with its buttons beside the picture and where it's from left out
    (the picture shows which cutout it is), for a narrow window."""

    def __init__(self, app, parent: tk.Widget, bg: str, on_change=None, compact: bool = False):
        self.app, self.on_change, self.bg = app, on_change, bg
        self.cutout: int | None = None
        self.placed = False
        s = self.s = app.scale
        room = COMPACT_ROOM["cutout"] if compact else SLOT_ROOM
        self.room = (int(room[0] * s), int(room[1] * s))
        f = self.frame = tk.Frame(parent, bg=bg)
        self.pic = tk.Label(f, bg=bg, anchor="w")
        self.cap = tk.Label(f, bg=bg, fg=MUTED, font=F_SMALL, anchor="w", justify="left", wraplength=int(280 * s))
        btns = _buttons_beside(f, self.pic, None if compact else self.cap, bg, s, compact)
        small = {"kind": "ghost", "font": F_SMALL, "padx": int(6 * s), "pady": int(2 * s)}
        FlatButton(btns, "Change…", self.choose, **small).pack(side="top" if compact else "left", anchor="w")
        FlatButton(btns, "Take it off", lambda: self.set(None, changed=True), **small
                   ).pack(side="top" if compact else "left", anchor="w")
        self.add_btn = FlatButton(parent, "Add a cutout…", self.choose, **small)

    def put(self, picture: dict, button: dict):
        """Put the picture and the Add a cutout… button in the window's grid (each by its grid options), and show
        whichever is wanted."""
        self.frame.grid(**picture)
        self.add_btn.grid(**button)
        self.placed = True
        self.set(self.cutout)

    def set(self, cutout_id: int | None, changed: bool = False):
        """Show this cutout (None: no picture). `changed` says it's your doing, not the card's being loaded."""
        cut = self.app.cutouts.by_id(cutout_id) if cutout_id is not None else None
        self.cutout = cut.id if cut else None
        if cut is not None:
            photo = pictures_of(self.app).get(cut.id, self.room, self.s)
            self.pic.config(image=photo or "", text="" if photo else "(can't be shown)", fg=MUTED, font=F_SMALL)
            self.pic.image = photo
            self.cap.config(text=" · ".join(x for x in (cut.label, cut.source) if x))
        if not self.placed:
            pass
        elif cut is not None:
            self.frame.grid()
            self.add_btn.grid_remove()
        else:
            self.frame.grid_remove()
            self.add_btn.grid() if self.app.cutouts.all() else self.add_btn.grid_remove()
        if changed and self.on_change:
            self.on_change()

    def choose(self):
        """Choose a picture from your cutouts."""
        CutoutChooser(self.app, self.frame.winfo_toplevel(), self.cutout, lambda c: self.set(c, changed=True))


def _buttons_beside(f: tk.Frame, pic: tk.Label, cap: tk.Label | None, bg: str, s: float, compact: bool) -> tk.Frame:
    """Lay out a slot's picture, its caption (if it has one) and a frame for its buttons, which is returned: the
    picture, the caption and the buttons one under the other; or, `compact`, the buttons beside the picture."""
    btns = tk.Frame(f, bg=bg)
    if compact:
        pic.grid(row=0, column=0, sticky="nw")
        btns.grid(row=0, column=1, sticky="nw", padx=(int(6 * s), 0))
        if cap is not None:
            cap.grid(row=1, column=0, columnspan=2, sticky="w")
    else:
        pic.pack(anchor="w")
        if cap is not None:
            cap.pack(anchor="w")
        btns.pack(anchor="w", pady=(int(2 * s), 0))
    return btns


class ImageSlot:
    """The image of your own on one side of a card, where the card is written: the image, small (`frame`), with
    Change… and Take it off; or else Add an image… (`add_btn`). Both offer a picture file or the image you've copied;
    so does Ctrl+V in the side's text box, when what's copied is an image (paste_into()). The window puts the two
    where it wants them (put()). Nothing is saved here: the window saves `image` (the picture, ready to keep, or
    None) with the card. `on_change` is called when it changes. `compact` makes it smaller, with its buttons beside
    the picture, for a narrow window."""

    def __init__(self, app, parent: tk.Widget, bg: str, on_change=None, compact: bool = False):
        self.app, self.on_change, self.bg = app, on_change, bg
        self.image: bytes | None = None
        self.placed = False
        s = self.s = app.scale
        room = COMPACT_ROOM["image"] if compact else IMAGE_ROOM
        self.room = (int(room[0] * s), int(room[1] * s))
        f = self.frame = tk.Frame(parent, bg=bg)
        self.pic = tk.Label(f, bg=bg, anchor="w")
        btns = _buttons_beside(f, self.pic, None, bg, s, compact)
        small = {"kind": "ghost", "font": F_SMALL, "padx": int(6 * s), "pady": int(2 * s)}
        self.change_btn = FlatButton(btns, "Change…", lambda: self.ask(self.change_btn), **small)
        self.change_btn.pack(side="top" if compact else "left", anchor="w")
        FlatButton(btns, "Take it off", lambda: self.set(None, changed=True), **small
                   ).pack(side="top" if compact else "left", anchor="w")
        self.add_btn = FlatButton(parent, "Add an image…", lambda: self.ask(self.add_btn), **small)

    def put(self, picture: dict, button: dict):
        """Put the image and the Add an image… button in the window's grid (each by its grid options), and show
        whichever is wanted."""
        self.frame.grid(**picture)
        self.add_btn.grid(**button)
        self.placed = True
        self.set(self.image)

    def set(self, image: bytes | None, changed: bool = False):
        """Show this image (None: none). `changed` says it's your doing, not the card's being loaded."""
        self.image = image or None
        if self.image is not None:
            photo = pictures_of(self.app).image(self.image, self.room, self.s)
            self.pic.config(image=photo or "", text="" if photo else "(can't be shown)", fg=MUTED, font=F_SMALL)
            self.pic.image = photo
        if self.placed:
            (self.frame.grid if self.image is not None else self.frame.grid_remove)()
            (self.add_btn.grid_remove if self.image is not None else self.add_btn.grid)()
        if changed and self.on_change:
            self.on_change()

    def ask(self, under: tk.Widget):
        """Offer a picture file or the copied image, in a menu under a button."""
        m = menu(under)
        m.add_command(label="Choose a picture file…", command=self.from_file)
        m.add_command(label=f"Paste the image you've copied  (or {CTRL}+V in the box)", command=self.paste)
        m.tk_popup(under.winfo_rootx(), under.winfo_rooty() + under.winfo_height())

    def from_file(self) -> bool:
        """Choose a picture file for the image. Whether one was put on."""
        path = filedialog.askopenfilename(parent=self.frame.winfo_toplevel(), title="Choose a picture for the card",
                                          filetypes=IMAGE_TYPES)
        if not path:
            return False
        try:
            data = image_file(path)
        except ValueError as e:
            messagebox.showinfo("Image", str(e), parent=self.frame.winfo_toplevel())
            return False
        self.set(data, changed=True)
        return True

    def paste(self, quiet: bool = False) -> bool:
        """Put on the image you've copied (in a browser, say, or a picture file copied in Explorer). Whether there
        was one; if not, it says so, unless `quiet`."""
        try:
            data = clipboard_image()
        except ValueError as e:
            data, why = None, str(e)
        else:
            why = ("There's no image copied. Copy one first: in a browser, right-click a picture and choose Copy "
                   "image; or copy a picture file in Explorer.")
        if data is None:
            if not quiet:
                messagebox.showinfo("Image", why, parent=self.frame.winfo_toplevel())
            return False
        self.set(data, changed=True)
        return True

    def paste_into(self, box: tk.Text):
        """Ctrl+V in a side's text box puts on the image copied, when what's copied is an image and not text."""
        def pasted(e):
            try:
                e.widget.clipboard_get()            # text: the box pastes it as it always does
                return None
            except tk.TclError:
                return "break" if self.paste(quiet=True) else None
        box.bind("<<Paste>>", pasted, add="+")


class CutoutChooser:
    """A small window with your cutouts to choose one from, by its picture or what it says. `on_pick` gets the
    chosen one's number."""

    def __init__(self, app, parent, current: int | None, on_pick):
        self.app, self.on_pick = app, on_pick
        s = self.s = app.scale
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(18 * s), pady=int(14 * s))
        top.title("Choose a picture")
        top.columnconfigure(0, weight=1)
        top.rowconfigure(2, weight=1)
        tk.Label(top, text="Your cutouts", bg=BG, fg=TEXT, font=F_LABEL).grid(row=0, column=0, sticky="w")
        self.search = entry(top)
        self.search.grid(row=1, column=0, sticky="ew", pady=(int(6 * s), int(8 * s)), ipady=4, ipadx=4)
        placeholder(self.search, "Search what they say, the manuscript, the text")
        self.search.bind("<KeyRelease>", lambda e: self.fill())
        style = ttk.Style()
        style.configure("Pictures.Treeview", rowheight=int((LIST_ROOM[1] + 8) * s))
        wrap = tk.Frame(top, bg=BG)
        wrap.grid(row=2, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        t = self.tree = ttk.Treeview(wrap, columns=("label", "source"), style="Pictures.Treeview",
                                     selectmode="browse")
        t.heading("#0", text="")
        t.heading("label", text="What it says", anchor="w")
        t.heading("source", text="From", anchor="w")
        t.column("#0", width=int((LIST_ROOM[0] + 24) * s), stretch=False)
        t.column("label", width=int(150 * s))
        t.column("source", width=int(220 * s))
        t.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        sb.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=sb.set)
        t.bind("<Double-1>", lambda e: self.pick())
        t.bind("<Return>", lambda e: self.pick())
        bar = tk.Frame(top, bg=BG)
        bar.grid(row=3, column=0, sticky="e", pady=(int(10 * s), 0))
        FlatButton(bar, "Cancel", top.destroy, kind="ghost").pack(side="left", padx=(0, 8))
        FlatButton(bar, "Choose", self.pick, kind="primary").pack(side="left")
        top.bind("<Escape>", lambda e: top.destroy())
        self.fill(current)
        place_center(top, int(560 * s), int(520 * s), parent)
        _modal(top, parent)
        self.search.focus_set()

    def fill(self, chosen: int | None = None):
        """List the cutouts the search leaves, the latest first."""
        t = self.tree
        if chosen is None and t.selection():
            chosen = int(t.selection()[0])
        t.delete(*t.get_children())
        room = (int(LIST_ROOM[0] * self.s), int(LIST_ROOM[1] * self.s))
        pics = pictures_of(self.app)
        for c in narrow(self.app.cutouts.all(), typed(self.search)):
            t.insert("", "end", iid=str(c.id), image=pics.get(c.id, room, self.s) or "",
                     values=(c.label, f"{c.source} · {c.text_name}"))
        rows = t.get_children()
        if rows:
            first = str(chosen) if chosen is not None and t.exists(str(chosen)) else rows[0]
            t.selection_set(first)
            t.see(first)

    def pick(self):
        """Take the one chosen, and close."""
        sel = self.tree.selection()
        if sel:
            self.top.destroy()
            self.on_pick(int(sel[0]))


class CardChooser:
    """A small window to put a cutout on a card you have: a search of your cards, and the side it goes on. `on_done`
    is called once it's on one, with the card's number."""

    def __init__(self, app, parent, cutout_id: int, on_done=None):
        self.app, self.cutout, self.on_done = app, cutout_id, on_done
        self.side = "front"
        self.pictures: dict[int, dict[str, int]] = {}
        self.images: dict[int, set[str]] = {}
        s = self.s = app.scale
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(18 * s), pady=int(14 * s))
        top.title("Add the picture to a card")
        top.columnconfigure(0, weight=1)
        top.rowconfigure(3, weight=1)
        head = tk.Frame(top, bg=BG)
        head.grid(row=0, column=0, sticky="ew")
        cut = app.cutouts.by_id(cutout_id)
        photo = pictures_of(app).get(cutout_id, (int(SLOT_ROOM[0] * s), int(SLOT_ROOM[1] * s)), s)
        pic = tk.Label(head, bg=BG, image=photo or "")
        pic.image = photo
        pic.pack(side="left", padx=(0, int(12 * s)))
        tk.Label(head, bg=BG, fg=TEXT_DIM, font=F_SMALL, justify="left", anchor="w", wraplength=int(300 * s),
                 text="Choose the card to put this picture on, and the side it goes on."
                      + (f"\n{cut.label} · {cut.source}" if cut and cut.label else f"\n{cut.source}" if cut else "")
                 ).pack(side="left", fill="x")
        find = tk.Frame(top, bg=BG)
        find.grid(row=1, column=0, sticky="ew", pady=(int(10 * s), int(8 * s)))
        find.columnconfigure(0, weight=1)
        self.search = entry(find)
        self.search.grid(row=0, column=0, sticky="ew", ipady=4, ipadx=4)
        placeholder(self.search, "Search your cards")
        self.search.bind("<KeyRelease>", lambda e: self._later())
        self.decks = ["", *app.store.decks()]
        self.deck_box = ttk.Combobox(find, state="readonly", width=22, font=F_SMALL,
                                     values=["All decks", *(pretty_deck(d) for d in self.decks[1:])])
        self.deck_box.current(0)
        self.deck_box.grid(row=0, column=1, padx=(int(8 * s), 0))
        self.deck_box.bind("<<ComboboxSelected>>", lambda e: self.fill())
        sides = tk.Frame(top, bg=BG)
        sides.grid(row=2, column=0, sticky="ew", pady=(0, int(8 * s)))
        tk.Label(sides, text="Put it on", bg=BG, fg=MUTED, font=F_SMALL).pack(side="left", padx=(0, int(6 * s)))
        self.chips = {}
        for side in ("front", "back"):
            c = self.chips[side] = Chip(sides, SIDE_NAMES[side], lambda k=side: self.set_side(k), BG, font=F_SMALL,
                                        padx=int(10 * s), pady=int(3 * s))
            c.pack(side="left", padx=(0, 2))
        wrap = tk.Frame(top, bg=BG)
        wrap.grid(row=3, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        t = self.tree = ttk.Treeview(wrap, columns=("front", "back", "deck"), show="headings", selectmode="browse")
        for key, title, width in (("front", "Front", 200), ("back", "Back", 200), ("deck", "Deck", 110)):
            t.heading(key, text=title, anchor="w")
            t.column(key, width=int(width * s), stretch=key != "deck")
        t.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        sb.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=sb.set)
        t.bind("<<TreeviewSelect>>", lambda e: self._note())
        t.bind("<Double-1>", lambda e: self.add())
        self.note = tk.Label(top, bg=BG, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        self.note.grid(row=4, column=0, sticky="ew", pady=(int(8 * s), 0))
        bar = tk.Frame(top, bg=BG)
        bar.grid(row=5, column=0, sticky="e", pady=(int(10 * s), 0))
        FlatButton(bar, "Cancel", top.destroy, kind="ghost").pack(side="left", padx=(0, 8))
        FlatButton(bar, "Put it on the card", self.add, kind="primary").pack(side="left")
        top.bind("<Escape>", lambda e: top.destroy())
        self._job = None
        self.set_side("front")
        place_center(top, int(640 * s), int(560 * s), parent)
        _modal(top, parent)
        self.search.focus_set()

    def _later(self):
        if self._job:
            self.top.after_cancel(self._job)
        self._job = self.top.after(150, self.fill)

    def set_side(self, side: str):
        """Put it on the "front" or the "back"."""
        self.side = side
        for k, c in self.chips.items():
            c.set(k == side)
        self.fill()

    def fill(self):
        """List the cards the search and the deck leave (the first LISTED of them)."""
        self._job = None
        t = self.tree
        chosen = t.selection()[0] if t.selection() else None
        t.delete(*t.get_children())
        self.pictures = self.app.store.all_card_pictures()
        self.images = self.app.store.all_card_image_sides()
        deck = self.decks[self.deck_box.current()] or None
        cards = self.app.store.search(typed(self.search), deck, sort="added", descending=True)
        for c in cards[:LISTED]:
            pics, imgs = self.pictures.get(c.id, {}), self.images.get(c.id, set())
            t.insert("", "end", iid=str(c.id), values=(
                side_line(" ".join(c.front.split())[:80], "front" in pics, "front" in imgs),
                side_line(" ".join(c.back.split())[:80], "back" in pics, "back" in imgs), short_deck(c.deck)))
        rows = t.get_children()
        if rows:
            t.selection_set(chosen if chosen and t.exists(chosen) else rows[0])
        self._note(len(cards))

    def _note(self, found: int | None = None):
        sel = self.tree.selection()
        pics = self.pictures.get(int(sel[0]), {}) if sel else {}
        if sel and self.side in pics and pics[self.side] != self.cutout:
            self.note.config(text=f"That card has a cutout on {SIDE_NAMES[self.side]}: this one takes its place.",
                             fg=WARN)
        elif found is not None and found > LISTED:
            self.note.config(text=f"The first {LISTED} of {found} cards are listed: search to find others.", fg=MUTED)
        elif found == 0:
            self.note.config(text="No cards match.", fg=MUTED)
        else:
            self.note.config(text="", fg=MUTED)

    def add(self):
        """Put the picture on the card chosen, and close."""
        sel = self.tree.selection()
        if not sel:
            return
        card_id = int(sel[0])
        self.app.store.set_card_pictures(card_id, {self.side: self.cutout})
        self.top.destroy()
        self.app.changed()
        if self.on_done:
            self.on_done(card_id)


class SideView:
    """A side of a card where it's answered: its cutout, with where it's from under it; its image of your own; and
    its text, each if it has one. `text` is the Label with the text, made by the window it's in. A picture has the
    room (width, height) to itself, or two-thirds of the height when the side has both."""

    BOTH = 2 / 3                    # of the height, for each picture when a side has a cutout and an image

    def __init__(self, app, parent: tk.Widget, text: tk.Label, bg: str, width: int, height: int):
        self.app, self.text = app, text
        self.room = (width, height)
        s = app.scale
        self.frame = tk.Frame(parent, bg=bg)
        self.pic = tk.Label(self.frame, bg=bg, anchor="w")
        self.cap = tk.Label(self.frame, bg=bg, fg=MUTED, font=F_SMALL, anchor="w", justify="left",
                            wraplength=width)
        self.img = tk.Label(self.frame, bg=bg, anchor="w")
        self.gap = int(6 * s)
        text.lift(self.frame)               # (made before the frame it's shown in, it would be under it)
        text.pack(in_=self.frame, fill="x")

    def show(self, text: str, cutout_id: int | None, image: bytes | None = None):
        """Show a side: the picture of this cutout, if it has one, then its image, then its text."""
        for w in (self.pic, self.cap, self.img, self.text):
            w.pack_forget()
        cut = self.app.cutouts.by_id(cutout_id) if cutout_id is not None else None
        w, h = self.room
        room = (w, int(h * self.BOTH)) if cut is not None and image else self.room
        if cut is not None:
            photo = pictures_of(self.app).get(cut.id, room, 2 * self.app.scale)
            self.pic.config(image=photo or "", text="" if photo else "(This picture can't be shown here.)",
                            fg=MUTED, font=F_UI)
            self.pic.image = photo
            self.cap.config(text=cut.caption)
            self.pic.pack(fill="x")
            self.cap.pack(fill="x", pady=(2, self.gap if text or image else 0))
        if image:
            photo = pictures_of(self.app).image(image, room, self.app.scale)
            self.img.config(image=photo or "", text="" if photo else "(This image can't be shown here.)",
                            fg=MUTED, font=F_UI)
            self.img.image = photo
            self.img.pack(fill="x", pady=(0, self.gap if text else 0))
        if text or (cut is None and not image):
            self.text.config(text=text)
            self.text.pack(in_=self.frame, fill="x")
