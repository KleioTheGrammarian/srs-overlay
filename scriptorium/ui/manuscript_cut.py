"""Cutting out part of a manuscript page, in the manuscript window (manuscript_window.py): the Cut out button, the
box you drag over the page, and the bar beside it that keeps what's in the box as a cutout (texts/cutouts.py), on
its own or with a card made of it at once.

The picture is asked of the library already cut out, at the sharpness the library has, however far the page is
zoomed. A page without an image server is cut out here, from the picture of it that's shown. The tool also outlines
a cutout you've saved, when the Cutouts tab opens one in its manuscript."""
from __future__ import annotations

import io
import tkinter as tk
from typing import TYPE_CHECKING

from scriptorium.texts.cutouts import picture_size
from scriptorium.ui.theme import BG, F_SMALL, LINE, MUTED, SURFACE, TEXT, TEXT_DIM, WARN, Chip, FlatButton, entry, typed

if TYPE_CHECKING:
    from scriptorium.ui.manuscript_window import ManuscriptWindow

MIN_DRAG = 6            # screen pixels a box has to be, each way, to count
MAX_SIDE = 2400         # the longest side a cutout's picture is asked for at, in pixels
DRAWN = "#F2C14E"       # the box being dragged
SAVED = "#7FD18B"       # a cutout of yours, opened from the Cutouts tab
SHIFT = 0x0001


class CutTool:
    """The Cut out button (`button`, a Chip), and the box and its bar on the page. `box` is the box: (x0, y0, x1,
    y1) on the page's picture, in its pixels, or None. `saved_at` is a cutout of yours to outline: (page id,
    region), and `zoom_pending` says to zoom to it once its page is shown."""

    def __init__(self, win: ManuscriptWindow, parent: tk.Frame):
        self.win, self.app = win, win.app
        s = self.s = win.s
        self.on = False
        self.box: tuple[float, float, float, float] | None = None
        self.saving = None                      # the download of the cutout being saved (a Job)
        self.saved_at: tuple[str, tuple[int, int, int, int]] | None = None
        self.zoom_pending = False
        self._from: tuple[float, float] | None = None       # where a drag began
        self._after_toast = None
        self.button = Chip(parent, "Cut out", self.toggle, BG, font=F_SMALL, padx=int(8 * s), pady=int(3 * s))
        c = win.canvas
        bar = self.bar = tk.Frame(c, bg=SURFACE, padx=int(10 * s), pady=int(8 * s), highlightthickness=1,
                                  highlightbackground=LINE, highlightcolor=LINE)
        tk.Label(bar, text="What does it say? (You can leave it empty.)", bg=SURFACE, fg=MUTED, font=F_SMALL
                 ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, int(3 * s)))
        self.say = entry(bar, width=24)
        self.say.grid(row=1, column=0, columnspan=3, sticky="ew", ipady=4, ipadx=4, pady=(0, int(6 * s)))
        self.say.bind("<Return>", lambda e: (self.save(), "break")[1])
        self.say.bind("<Escape>", lambda e: (self.cancel(), "break")[1])
        small = {"font": F_SMALL, "padx": int(10 * s), "pady": int(4 * s)}
        self.save_btn = FlatButton(bar, "Save", self.save, kind="primary", **small)
        self.save_btn.grid(row=2, column=0, sticky="w")
        self.card_btn = FlatButton(bar, "Save and make a card…", lambda: self.save(card=True), **small)
        self.card_btn.grid(row=2, column=1, sticky="w", padx=(int(6 * s), 0))
        FlatButton(bar, "Cancel", self.cancel, kind="ghost", **small).grid(row=2, column=2, sticky="e",
                                                                           padx=(int(6 * s), 0))
        self.bar_msg = tk.Label(bar, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL, anchor="w", justify="left")
        self.hint = tk.Label(c, bg=SURFACE, fg=TEXT, font=F_SMALL, padx=int(10 * s), pady=int(5 * s),
                             text="Drag over the part of the page you want to keep. Esc stops.")
        self.toast = tk.Label(c, bg=SURFACE, fg=TEXT, font=F_SMALL, padx=int(12 * s), pady=int(6 * s))

    # ------------------------------------------------------------ the button
    def toggle(self):
        """Turn cutting out on (a drag over the page draws a box) or off (a drag moves the page)."""
        self.on = not self.on
        self.button.set(self.on)
        self.win.canvas.config(cursor="crosshair" if self.on else "fleur")
        if not self.on:
            self.cancel()
        self._show_hint()

    def _show_hint(self):
        if self.on and self.box is None and self.win.page is not None:
            self.hint.place(x=int(10 * self.s), y=int(10 * self.s))
        else:
            self.hint.place_forget()

    def escape(self) -> bool:
        """Esc: the box goes, or else cutting out stops. Whether it did anything (else the window closes)."""
        if self.box is not None or self._from is not None:
            self.cancel()
            return True
        if self.on:
            self.toggle()
            return True
        return False

    # ------------------------------------------------------------ the mouse
    def _at(self, e) -> tuple[float, float]:
        """Where the pointer is on the page's picture, in its pixels, kept inside the page."""
        p, s = self.win.page, self.win.page_scale()
        x0, y0 = self.win.page_origin()
        return min(max(x0 + e.x / s, 0.0), float(p.width)), min(max(y0 + e.y / s, 0.0), float(p.height))

    def press(self, e) -> bool:
        """The mouse went down on the page: start a box, if cutting out is on or Shift is held. Whether it did (else
        the page is dragged)."""
        p = self.win.page
        if p is None or not p.width or not (self.on or getattr(e, "state", 0) & SHIFT) or self.saving is not None:
            return False
        self._from = self._at(e)
        self.box = None
        self.redraw()
        return True

    def motion(self, e) -> bool:
        """The mouse moved with its button down: the box follows it. Whether it's drawing a box."""
        if self._from is None:
            return False
        (ax, ay), (bx, by) = self._from, self._at(e)
        self.box = (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))
        self.redraw()
        return True

    def release(self, e) -> bool:
        """The button came up: the box is done, and its bar shows, unless it's too small to be meant."""
        if self._from is None:
            return False
        self.motion(e)
        self._from = None
        s = self.win.page_scale()
        if self.box is not None and min(self.box[2] - self.box[0], self.box[3] - self.box[1]) * s < MIN_DRAG:
            self.box = None
        self.bar_msg.grid_remove()
        self.redraw()
        if self.box is not None:
            self.say.focus_set()
        return True

    # ------------------------------------------------------------ drawing
    def _screen(self, x0, y0, x1, y1) -> tuple[float, float, float, float]:
        """A box on the page's picture, where it is in the window."""
        s = self.win.page_scale()
        ox, oy = self.win.page_origin()
        return (x0 - ox) * s, (y0 - oy) * s, (x1 - ox) * s, (y1 - oy) * s

    def redraw(self):
        """Draw the box and place its bar again, after the page moved, zoomed or was drawn again; and the outline
        of a cutout of yours on its page."""
        w, c = self.win, self.win.canvas
        c.delete("cut")
        p = w.page
        if p is None or not p.width:
            self.bar.place_forget()
            self._show_hint()
            return
        if self.saved_at and self.saved_at[0] == p.id:
            x, y, rw, rh = self.saved_at[1]
            c.create_rectangle(*self._screen(x, y, x + rw, y + rh), outline=SAVED, width=2, tags=("cut",))
        if self.box is not None:
            x0, y0, x1, y1 = self._screen(*self.box)
            c.create_rectangle(x0, y0, x1, y1, outline="#000000", width=3, tags=("cut",))
            c.create_rectangle(x0, y0, x1, y1, outline=DRAWN, width=2, dash=(6, 3), tags=("cut",))
            if self._from is None:
                self._place_bar(x0, y0, x1, y1)
            else:
                self.bar.place_forget()
        else:
            self.bar.place_forget()
        self._show_hint()

    def _place_bar(self, x0, y0, x1, y1):
        """The bar under the box, or over it if there's no room under it, and inside the window."""
        self.bar.update_idletasks()
        bw, bh = self.bar.winfo_reqwidth(), self.bar.winfo_reqheight()
        room_w, room_h = self.win.room
        gap = int(8 * self.s)
        y = y1 + gap if y1 + gap + bh <= room_h else (y0 - gap - bh if y0 - gap - bh >= 0 else room_h - bh - gap)
        x = min(max(x0, gap), max(gap, room_w - bw - gap))
        self.bar.place(x=int(x), y=int(max(0, y)))
        self.bar.lift()

    def cancel(self):
        """Take the box away (a cutout being saved still is)."""
        self.box = self._from = None
        self.say.delete(0, "end")
        self.bar_msg.grid_remove()
        self.redraw()
        if self.win.top.winfo_exists():
            self.win.canvas.focus_set()

    def page_changed(self):
        """Another page is showing: no box on it, and no outline unless it's that cutout's page."""
        self.box = self._from = None
        p = self.win.page
        if self.saved_at and (p is None or p.id != self.saved_at[0]):
            self.saved_at = None
            self.zoom_pending = False
        self.bar.place_forget()
        self._show_hint()

    def _say(self, text: str, fg: str = TEXT_DIM):
        """A line in the bar, under its buttons."""
        self.bar_msg.config(text=text, fg=fg, wraplength=max(200, self.bar.winfo_reqwidth() - int(20 * self.s)))
        self.bar_msg.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(int(6 * self.s), 0))
        if self.box is not None:
            self._place_bar(*self._screen(*self.box))

    def show_toast(self, text: str):
        """Say something at the foot of the page for a few seconds."""
        if self._after_toast:
            self.win.top.after_cancel(self._after_toast)
        self.toast.config(text=text)
        self.toast.place(relx=0.5, rely=1.0, y=-int(12 * self.s), anchor="s")
        self.toast.lift()
        self._after_toast = self.win.top.after(3500, self._hide_toast)

    def _hide_toast(self):
        self._after_toast = None
        if self.toast.winfo_exists():
            self.toast.place_forget()

    def close(self):
        """The window is closing: nothing more to say."""
        if self._after_toast:
            self.win.top.after_cancel(self._after_toast)
            self._after_toast = None

    # ------------------------------------------------------------ saving
    def region(self) -> tuple[int, int, int, int] | None:
        """The box as a part of the page's picture: (x, y, w, h) in whole pixels, inside the picture."""
        p = self.win.page
        if self.box is None or p is None or not p.width:
            return None
        x0, y0 = int(self.box[0]), int(self.box[1])
        x1, y1 = min(p.width, round(self.box[2] + 0.5)), min(p.height, round(self.box[3] + 0.5))
        return x0, y0, max(1, x1 - x0), max(1, y1 - y0)

    def page_mark(self) -> str:
        """The section the page that's showing starts at, if it's marked (by you, the list or a project)."""
        w, p = self.win, self.win.page
        if w.placement is not None:
            mark = w.placement.marks.get(w.page_i)
            return mark[0] if mark else ""
        m = w.entries[w.ms_i]
        own = [sec for page, sec in w.app.library.manuscript_marks(w.urn, m["manifest"]) if page == p.id]
        if own:
            return own[-1]
        for key in ("marks", "project_marks"):
            for mark in m.get(key) or []:
                if isinstance(mark, list) and len(mark) == 2 and mark[0] in (p.id, p.label):
                    return str(mark[1])
        return ""

    def save(self, card: bool = False):
        """Keep what's in the box as a cutout, with what you've said it reads; with `card`, then make a card of
        it. The picture is asked of the library, so this finishes when it comes (saved())."""
        from scriptorium.ui.manuscript_window import FORMAT, Image, Job     # (it imports this)
        w, p = self.win, self.win.page
        region = self.region()
        if region is None or self.saving is not None or w.manifest is None:
            return
        man = w.manifest
        about = {"page": p, "region": region, "card": card, "label": typed(self.say), "urn": w.urn,
                 "entry": w.entries[w.ms_i], "place": self.page_mark(),
                 "source": (man.credit, man.rights, man.homepage)}
        if not p.service:                       # cut out here, from the picture that's shown
            if Image is None or not w.plain_pic or w.plain_pic[0] is not p:
                self._say("This page's picture isn't here to cut out from. Wait until it's shown.")
                return
            x, y, rw, rh = region
            part = w.plain_pic[1].crop((x, y, x + rw, y + rh))
            buf = io.BytesIO()
            part.save(buf, "JPEG", quality=92)
            self._keep(buf.getvalue(), about)
            return
        k = min(1.0, MAX_SIDE / max(region[2], region[3]))
        self.saving = Job("cut", width=max(1, round(region[2] * k)), fmt=FORMAT, **about)
        w.loader.add(self.saving)
        for b in (self.save_btn, self.card_btn):
            b.config(fg=MUTED)
        self._say("Saving: asking the library for it…")

    def saved(self, job, ok: bool, value):
        """The picture of a cutout being saved has come, or couldn't."""
        self.saving = None
        for b in (self.save_btn, self.card_btn):
            b.config(fg=TEXT)
        if ok:
            try:
                picture_size(value)
            except ValueError:
                ok, value = False, "the library didn't send a picture"
        if not ok:
            if self.box is not None:
                self._say(f"It couldn't be saved: {value}. Try again, or later.", fg=WARN)
            else:
                self.show_toast(f"The cutout couldn't be saved: {value}")
            return
        self._keep(value, job.__dict__)

    def _keep(self, picture: bytes, about: dict):
        """Save a cutout's picture, with what it's of."""
        app, w = self.app, self.win
        urn = about["urn"]
        work = dict(app.library.work(urn) or {"author": "", "title": urn}, urn=urn)
        page = about["page"]
        cut = app.cutouts.add(picture, work, about["entry"], (page.id, page.label), about["region"], about["place"],
                              about["label"], about["source"])
        if w.page is page and self.region() == about["region"]:
            self.cancel()
        app.cutouts_changed()
        self.show_toast(f"Saved to the Library's Cutouts tab{': ' + cut.label if cut.label else ''}.")
        if about["card"]:
            app.open_card_dialog(pictures={"front": cut.id}, back=cut.label, from_cutout=True)

    # ------------------------------------------------------------ a cutout of yours
    def go_saved(self) -> bool:
        """Turn to the page of the cutout to outline, if it's in the manuscript showing. Whether it did."""
        w = self.win
        if self.saved_at is None or w.manifest is None:
            return False
        i = w.manifest.index_of(self.saved_at[0])
        if i is None:
            self.saved_at, self.zoom_pending = None, False
            self.show_toast("That page isn't in the library's list any more.")
            return False
        w.page_i = -1 if i == w.page_i else w.page_i        # (shown again, to zoom)
        w.go(i)
        return True

    def page_shown(self):
        """The whole page has been drawn: zoom to the cutout, if one is waiting to be shown on it."""
        p = self.win.page
        if self.zoom_pending and self.saved_at and p is not None and p.id == self.saved_at[0]:
            self.zoom_pending = False
            self.win.zoom_to(self.saved_at[1])
        self.redraw()
