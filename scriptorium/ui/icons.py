"""Small line icons, and a button that's one. They're drawn here from lines and circles, eight times as large and then
made small, so there's no font or file they need. That takes Pillow: without it, a button says its name instead.

    IconButton(bar, "find", "Find on the graph", do, key="every.find")"""
from __future__ import annotations

import math
import tkinter as tk
import tkinter.font as tkfont
from collections.abc import Callable

from scriptorium.ui import keys
from scriptorium.ui.theme import (ACCENT, ACCENT_HI, F_SMALL, HOVER, LINE, MUTED, OFF_FG, ON_ACCENT, RING, SURFACE_HI,
                                  TEXT, TEXT_DIM, by_key, mix, ui_font)

try:
    from PIL import Image, ImageDraw, ImageTk
except ImportError:                                     # run from the sources without Pillow
    Image = None

FIELD, FINE = 24, 8                                     # an icon is drawn on a field of 24 by 24, so many times as large
WEIGHT = 1.7                                            # how thick its lines are, on that
TIP_AFTER = 550                                         # thousandths of a second over a button before its name is shown

# What each is made of: L a line through these places, P an area, S a curve through them, R a box (left, top, right, bottom,
# how round its corners are), C a circle (its middle, how far it reaches), D one that's filled, B a filled box, A part of a
# circle (its box, from which angle to which)
ICONS = {
    "select": "P 6,3.5 6,19 10,15.4 12.6,21 15,19.9 12.5,14.4 17.8,14.2",
    "pan": "L 12,3 12,21; L 3,12 21,12; L 9.2,5.6 12,2.8 14.8,5.6; L 9.2,18.4 12,21.2 14.8,18.4; L 5.6,9.2 2.8,12 5.6,14.8; "
           "L 18.4,9.2 21.2,12 18.4,14.8",
    "pen": "L 4,20 5.2,15.4 16.2,4.4 19.6,7.8 8.6,18.8 4,20; L 13.8,6.8 17.2,10.2",
    "eraser": "L 9,19 3.8,13.8 13.2,4.4 20,11.2 12.2,19 9,19; L 8.4,9.2 15.2,16; L 9,19.2 20,19.2",
    "add": "L 12,4 12,20; L 4,12 20,12",
    "undo": "S 5.2,10.6 9,7.4 14,7.4 18.4,10.4 19.4,17; L 5.4,5.4 5.2,10.6 10.4,11",
    "redo": "S 18.8,10.6 15,7.4 10,7.4 5.6,10.4 4.6,17; L 18.6,5.4 18.8,10.6 13.6,11",
    "find": "C 10.5,10.5 6.2; L 15,15 20.4,20.4",
    "files": "L 3,18.8 3,5.2 9,5.2 11,7.6 21,7.6 21,18.8 3,18.8",
    "map": "R 3,5 21,19 2; B 12,12 18.4,16.6",
    "full": "L 4,9 4,4 9,4; L 15,4 20,4 20,9; L 20,15 20,20 15,20; L 9,20 4,20 4,15",
    "fit": "L 3,8 3,4 7,4; L 17,4 21,4 21,8; L 21,16 21,20 17,20; L 7,20 3,20 3,16; B 8,8.6 16,15.4",
    "present": "R 3,4 21,16 2; P 10,7 10,13 15,10; L 12,16 12,20; L 8,20.4 16,20.4",
    "more": "D 5,12 1.7; D 12,12 1.7; D 19,12 1.7",
    "down": "L 7,10 12,15 17,10",
    "right": "L 10,7 15,12 10,17",
    "back": "L 14,6 8,12 14,18",
    "less": "L 5,12 19,12",
    # what can be put on a graph
    "note": "L 5,3.4 14.5,3.4 19,8 19,20.6 5,20.6 5,3.4; L 14,3.8 14,8.4 18.6,8.4; L 8,12.4 16,12.4; L 8,16.2 14,16.2",
    "text": "L 5,7 5,4.6 19,4.6 19,7; L 12,4.6 12,19.4; L 9,19.4 15,19.4",
    "heading": "L 6,4 6,20; L 18,4 18,20; L 6,12 18,12; L 6.9,4 6.9,20; L 17.1,4 17.1,20",
    "frame": "L 4,8.4 4,5 7.4,5; L 10.4,5 13.6,5; L 16.6,5 20,5 20,8.4; L 20,10.8 20,13.2; L 20,15.6 20,19 16.6,19; "
             "L 13.6,19 10.4,19; L 7.4,19 4,19 4,15.6; L 4,13.2 4,10.8",
    "question": "S 7.6,8.4 8.6,5 12,3.6 15.6,5 16.4,8 14.6,10.8 12.4,12.8 12,15.8; D 12,19.4 1.4",
    "pad": "R 3.4,4 20.6,20 2; S 6.6,14.6 9,9.4 11,14.4 13.4,10 15,13.6 17.4,12.4",
    "picture": "R 3.4,4.6 20.6,19.4 2; D 8.6,9.6 1.7; L 4.6,18 10.4,13 13,15.4 16.4,11.4 20,15.6",
    "web": "A 2.6,8 13,16 60,300; A 11,8 21.4,16 240,480; L 8.4,12 15.6,12",
    "graph": "C 5.6,6.4 2.5; C 18.4,8 2.5; C 10.4,18 2.5; L 8,6.9 16,7.7; L 6.5,8.7 9.6,15.7; L 16.9,10 12.2,16.2",
    # and the categories of it
    "basics": "L 4,5 13,5; L 8.5,5 8.5,19; R 14.4,12.4 20.6,18.8 1",
    "texts": "L 12,6.4 9,4.8 3,4.8 3,18.4 9,18.4 12,20; L 12,6.4 15,4.8 21,4.8 21,18.4 15,18.4 12,20; L 12,6.4 12,20",
    "words": "S 18,6 15.4,12.4 12.4,16.6 8.8,18 5.6,16 4.6,12 6,8 9,6 12,7.4 14.4,12 16.4,16.6 19,17.6",
    "grammar": "R 3.4,4 20.6,20 1; L 3.4,9.4 20.6,9.4; L 3.4,14.8 20.6,14.8; L 9.6,4 9.6,20",
    "pages": "L 7,4.4 18.4,4.4 18.4,16; L 7,3 7,19.6 16,19.6; A 4,2.6 10,8 90,270; C 17.6,17.8 1.9; L 10,8.6 15.6,8.6; "
             "L 10,12.2 15.6,12.2",
    "study": "L 4,4 4,20 20.6,20; L 7.4,16 11,11.4 14,13.6 19.4,6.8",
    "actions": "C 5.6,7 2.4; C 5.6,17 2.4; L 8,7 12,7 12,17 8,17; L 12,12 15,12; P 14.6,8.4 14.6,15.6 20.8,12",
    "mine": "L 8,7 3.4,12 8,17; L 16,7 20.6,12 16,17; L 13.4,5.6 10.6,18.4",
    # what can be done with what's chosen
    "color": "D 12,12 7.4",
    "connect": "C 5.5,17.5 2.6; C 18.5,6.5 2.6; L 8,17.5 12,17.5 12,6.5 16,6.5",
    "related": "C 6,12 2.6; C 18,6 2.2; C 18,18 2.2; L 8.6,11 15.8,7; L 8.6,13 15.8,17",
    "open": "L 13,4 20,4 20,11; L 20,4 11,13; L 10,5 4.6,5 4.6,19.4 19,19.4 19,14",
    "write": "L 4,20 5.2,15.4 16.2,4.4 19.6,7.8 8.6,18.8 4,20",
    "copy": "R 8,8 20,20.4 2; L 5,16 4,16 4,3.8 16,3.8 16,5",
    "delete": "L 4.6,6.4 19.4,6.4; L 9,6.4 9,3.8 15,3.8 15,6.4; L 6.4,6.4 7.4,20.4 16.6,20.4 17.6,6.4; L 10.2,10 10.2,17; "
              "L 13.8,10 13.8,17",
    "line_up": "L 4,3 4,21; R 7,5 20,10 1; R 7,14 15,19 1"}


def icon(widget: tk.Misc, name: str, px: int, color: str, weight: float = WEIGHT):
    """An icon this many pixels high, to be a label's image or on a canvas; None without Pillow. It's kept for as long as
    the app runs: there are few, in few colours."""
    if Image is None or px < 1:
        return None
    root = widget._root()
    made = root.__dict__.setdefault("_icons", {})       # (they go with the app's window)
    key = (name, px, color, weight)
    if key not in made:
        im = Image.new("RGBA", (FIELD * FINE,) * 2, (0, 0, 0, 0))
        _draw(ImageDraw.Draw(im), ICONS[name], color, round(weight * FINE))
        made[key] = ImageTk.PhotoImage(im.resize((px, px), Image.LANCZOS), master=root)
    return made[key]


def _draw(d, its: str, color: str, wide: int):
    for part in its.split("; "):
        kind, *places = part.split()
        n = [[float(v) * FINE for v in p.split(",")] for p in places]
        if kind in "LS":
            d.line([tuple(p) for p in (n if kind == "L" else _curve(n))], fill=color, width=wide, joint="curve")
            for x, y in (n[0], n[-1]):                  # (its ends are round)
                r = wide / 2 - .5
                d.ellipse((x - r, y - r, x + r, y + r), fill=color)
        elif kind == "P":
            d.polygon([tuple(p) for p in n], fill=color)
        elif kind == "R":
            d.rounded_rectangle((*n[0], *n[1]), radius=n[2][0], outline=color, width=wide)
        elif kind == "B":
            d.rectangle((*n[0], *n[1]), fill=color)
        elif kind in "CD":
            (x, y), r = n[0], n[1][0]
            d.ellipse((x - r, y - r, x + r, y + r), outline=color, width=wide, fill=color if kind == "D" else None)
        elif kind == "A":
            d.arc((*n[0], *n[1]), n[2][0] / FINE, n[2][1] / FINE, fill=color, width=wide)


def _curve(n: list[list[float]]) -> list[tuple[float, float]]:
    """Many places along a smooth curve through some (Catmull and Rom's)."""
    out, its = [], [n[0], *n, n[-1]]
    for a, b, c, d in zip(its, its[1:], its[2:], its[3:]):
        for k in range(12):
            t = k / 12
            out.append(tuple(.5 * (2 * q + (r - p) * t + (2 * p - 5 * q + 4 * r - s) * t * t
                                   + (3 * q - p - 3 * r + s) * t ** 3) for p, q, r, s in zip(a, b, c, d)))
    return [*out, tuple(n[-1])]


class IconButton(tk.Frame):
    """A button with an icon. `name` says what it does: it's shown when the mouse rests on it, with the key of the action `key`
    (core/keys.py). With `text`, that's beside the icon too, or `under` it. `on` is whether it's lit: True for the tool in use,
    "soft" for something that's shown. `strong` is for the one that matters most. `opens` gives it a small arrow."""

    def __init__(self, parent, icon_name: str, name: str, do: Callable[[], object] | None = None, scale: float = 1.0,
                 text: str = "", under: bool = False, size: int = 18, pad: tuple[int, int] = (7, 6), key: str = "",
                 strong: bool = False, opens: bool = False, color: str = "", font=None, says_key: bool = False):
        self.bg0 = parent.cget("bg")
        super().__init__(parent, bg=self.bg0, padx=round(pad[0] * scale), pady=round(pad[1] * scale), cursor="hand2")
        self.icon, self.name, self.do, self.key, self.s = icon_name, name, do, key, scale
        self._pad = pad[0] * scale
        self.on: bool | str = False
        self.off = False                                # is there nothing for it to do now?
        self.strong, self.color, self.size, self.text = strong, color, round(size * scale), text
        self._over, self._tip, self._job = False, None, None
        side, self._font = "top" if under else "left", font or (ui_font(8) if under else F_SMALL)
        there = icon(self, icon_name, self.size, TEXT) is not None if icon_name else False
        self.pic = tk.Label(self, bd=0)
        self.lbl = tk.Label(self, text=text or name, font=self._font, bd=0)
        self.key_lbl = tk.Label(self, font=ui_font(8), bd=0)
        self.arrow = tk.Label(self, bd=0, text="" if there else "▾", font=ui_font(8))
        self._gap = round(6 * scale) if there and not under else 0
        if there:
            self.pic.pack(side=side)
        self._where = {"side": side, "padx": (self._gap, 0), "pady": (round(2 * scale) if under and there else 0, 0)}
        if text or not there:
            self.lbl.pack(**self._where)
        if says_key:
            keys.follow(self.key_lbl, self._say_key)
        if opens:
            self.arrow.pack(side="left", padx=(round(3 * scale), 0))
        self.its = [self, self.pic, self.lbl, self.key_lbl, self.arrow]
        for w in self.its:
            w.bind("<Enter>", self._enter)
            w.bind("<Leave>", self._leave)
            w.bind("<ButtonRelease-1>", self._click)
        self.bind("<Destroy>", lambda e: self._hide_tip(), add="+")
        by_key(self, self._press, TEXT if strong else ACCENT_HI)
        self.look()

    def _say_key(self):
        said = keys.said(self.key)
        self.key_lbl.config(text=said)
        if said and self.lbl.winfo_manager():
            self.key_lbl.pack(side="left", padx=(round(7 * self.s), 0), after=self.lbl)
        else:
            self.key_lbl.pack_forget()

    def shorten(self, short: bool):
        """Leave out what's written on it, where there's no room, or have it back."""
        if not self.pic.winfo_manager():
            return
        self.config(padx=max(0, round(self._pad * (.65 if short else 1)) - RING))
        if short:
            self.lbl.pack_forget()
        elif self.text and not self.lbl.winfo_manager():
            self.lbl.pack(**self._where, after=self.pic)
        if self.key_lbl.cget("text"):
            self._say_key()

    def look(self):
        """Have the colours that go with how it is now."""
        over = self._over and not self.off
        if self.strong:
            bg, fg = ACCENT_HI if over else ACCENT, ON_ACCENT
        elif self.on is True:
            bg, fg = mix(self.bg0, ACCENT, .4), TEXT
        else:
            bg = (HOVER if self.on else SURFACE_HI) if over else SURFACE_HI if self.on else self.bg0
            fg = OFF_FG if self.off else self.color or (TEXT if over or self.on else TEXT_DIM)
        self.config(bg=bg, highlightbackground=bg, takefocus=int(self.do is not None and not self.off))
        for w in self.its[1:]:
            w.config(bg=bg, fg=fg)
        if self.pic.winfo_manager():
            self.pic.config(image=icon(self, self.icon, self.size, mix(self.bg0, fg, .55) if self.off else fg))
            if self.arrow.winfo_manager():
                self.arrow.config(image=icon(self, "down", round(12 * self.s), fg if self.strong else MUTED, 2.4))
        self.key_lbl.config(fg=mix(ACCENT, ON_ACCENT, .75) if self.strong else MUTED)

    def say(self, text: str, name: str = ""):
        """Have something else written on it."""
        self.text, self.name = text, name or self.name
        self.lbl.config(text=text)

    def set(self, on: bool | str):
        """Light it, or put it out."""
        if on != self.on:
            self.on = on
            self.look()

    def enable(self, on: bool):
        """Whether there's something for it to do."""
        if self.off is on:
            self.off = not on
            self.look()

    def recolor(self, color: str):
        """Give its icon another colour."""
        self.color = color
        self.look()

    def _inside(self, e) -> bool:
        """Whether the pointer is on it."""
        return 0 <= e.x_root - self.winfo_rootx() < self.winfo_width() and \
            0 <= e.y_root - self.winfo_rooty() < self.winfo_height()

    def _click(self, e):
        self._hide_tip()
        if self.do is not None and not self.off and self._inside(e):
            self.do()
        return "break"

    def _press(self):
        """Space or Enter, while it has the keyboard."""
        self._hide_tip()
        if self.do is not None and not self.off:
            self.do()

    # ------------------------------------------------------------ its name, when the mouse rests on it
    def _enter(self, e):
        self._over = True
        self.look()
        if self._job is None and self._tip is None:
            self._job = self.after(TIP_AFTER, self.show_tip)

    def _leave(self, e):
        if not self._inside(e):
            self._over = False
            self.look()
            self._hide_tip()

    def show_tip(self):
        """Show what it's called and its key, beside it or under it."""
        self._hide_tip()
        key = keys.said(self.key) if self.key else ""
        if self.text == self.name and (not key or self.key_lbl.winfo_manager()):
            return                                      # (it says so already)
        s, top = self.s, self.winfo_toplevel()
        f = self._tip = tk.Frame(top, bg=SURFACE_HI, highlightthickness=1, highlightbackground=mix(LINE, TEXT, .15),
                                 padx=round(7 * s), pady=round(3 * s))
        tk.Label(f, text=self.name, bg=SURFACE_HI, fg=TEXT, font=F_SMALL).pack(side="left")
        if key:
            tk.Label(f, text=key, bg=SURFACE_HI, fg=MUTED, font=F_SMALL).pack(side="left", padx=(round(8 * s), 0))
        f.update_idletasks()
        wide, high, gap = f.winfo_reqwidth(), f.winfo_reqheight(), round(5 * s)
        x, y = self.winfo_rootx() - top.winfo_rootx(), self.winfo_rooty() - top.winfo_rooty()
        if self.master and self.tip_beside:
            x, y = x + self.winfo_width() + gap, y + (self.winfo_height() - high) // 2
        else:
            x, y = x + (self.winfo_width() - wide) // 2, y + self.winfo_height() + gap
            if y + high > top.winfo_height():           # (at the bottom of the window it's over it)
                y -= self.winfo_height() + high + 2 * gap
        f.place(x=max(4, min(x, top.winfo_width() - wide - 4)), y=y)
        f.lift()

    tip_beside = False                                  # in a bar that stands upright, its name goes beside it

    def _hide_tip(self):
        if self._job is not None:
            self.after_cancel(self._job)
            self._job = None
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None


def shortened(font: tkfont.Font, text: str, room: float) -> str:
    """As much of a text as there's room for."""
    if font.measure(text) <= room:
        return text
    least, most = 0, len(text)
    while least < most:
        n = math.ceil((least + most) / 2)
        least, most = (n, most) if font.measure(text[:n].rstrip() + "…") <= room else (least, n - 1)
    return text[:least].rstrip(" ,") + "…" if least else ""
