"""MnemoType's keyboard cheatsheet: how to type polytonic Greek on Windows, a Mac and Linux, one keyboard at a
time, picked from a list.

A drawing of the keyboard, with what each key types, and a table of every mark with the keys that put it on. The
layouts are lang/greek_keyboards.py's. A mark's colour is MnemoType's for getting it wrong, so a breathing you
missed there is the same green here.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from scriptorium.core import mnemotype as mt
from scriptorium.lang import greek_keyboards as gk
from scriptorium.ui.dialogs import bring_forward, style_window
from scriptorium.ui.mnemotype_page import COLORS, NAMES
from scriptorium.ui.platform import MAC, WINDOWS, notches
from scriptorium.ui.theme import (BG, F_SMALL, F_SMALL_BOLD, F_TITLE, F_UI, LINE, MUTED, SURFACE, SURFACE_HI, TEXT,
                                  TEXT_DIM, Clickable, greek_family, ui_font)

# a US keyboard's rows: (key, its width in keys); the keys named with a capital type nothing here
ROWS = (
    tuple((k, 1.0) for k in "`1234567890-=") + (("Backspace", 2.0),),
    (("Tab", 1.5),) + tuple((k, 1.0) for k in "qwertyuiop[]") + (("\\", 1.5),),
    (("Caps", 1.75),) + tuple((k, 1.0) for k in "asdfghjkl;'") + (("Enter", 2.25),),
    (("Shift", 2.25),) + tuple((k, 1.0) for k in "zxcvbnm,./") + (("Shift", 2.75),),
)
KINDS = (mt.IOTA, mt.DIAERESIS, mt.BREATHING, mt.ACCENT, mt.LENGTH)     # a key's colour: its first mark of these
THIS_SYSTEM = "Mac" if MAC else "Windows" if WINDOWS else "Linux"


def kind_of(marks: str) -> str:
    """The mistake a dead key's marks go with in MnemoType, for its colour: of several, the iota subscript first,
    then a diaeresis, a breathing, an accent, a long or short mark."""
    kinds = {mt.MARKS[m] for m in marks}
    return next(k for k in KINDS if k in kinds)


def legend(out, letter: str = "α") -> tuple[str, str]:
    """What a key shows for what it types, and its colour: a dead key shows its marks on α (on ι with a
    diaeresis)."""
    if isinstance(out, gk.Dead):
        base = "ι" if gk.DIAERESIS in out.marks else letter
        return gk.with_marks(base, out.marks), COLORS[kind_of(out.marks)]
    return out, TEXT if out.isalpha() else TEXT_DIM


class KeyboardSheet:
    """The cheatsheet's window. There's one: asking again brings it forward."""
    _open: KeyboardSheet | None = None

    @classmethod
    def show(cls, app, layouts: tuple, parent=None) -> KeyboardSheet:
        """Open the window with these layouts in its list, or bring it forward."""
        w = cls._open
        if w is not None and w.top.winfo_exists():
            w.top.deiconify()
            bring_forward(w.top, w.pick)
            return w
        w = cls._open = cls(app, layouts, parent)
        return w

    def __init__(self, app, layouts: tuple, parent=None):
        self.app, self.layouts = app, layouts
        s = self.s = app.scale
        self.family = greek_family(app.root)
        self.alt = False                    # the drawing shows AltGr's (Option's) level, and Shift+AltGr's
        self.u, self.kh, self.gap = int(54 * s), int(44 * s), max(2, int(4 * s))
        width = int(15 * self.u)

        top = self.top = tk.Toplevel(parent or app.root, bg=BG)
        top.title("Greek keyboards")
        top.resizable(False, True)
        top.protocol("WM_DELETE_WINDOW", self.close)
        if parent is not None:
            top.transient(parent)           # above MnemoType, to look at while typing
        # it scrolls where the screen is shorter than it
        self.room = top.winfo_screenheight() - int(110 * s)
        self.view = tk.Canvas(top, bg=BG, highlightthickness=0, bd=0, yscrollincrement=int(20 * s))
        self.bar = ttk.Scrollbar(top, orient="vertical", command=self.view.yview)
        self.view.configure(yscrollcommand=self.bar.set)
        self.view.pack(side="left", fill="both", expand=True)
        f = self.body = tk.Frame(self.view, bg=BG, padx=int(22 * s), pady=int(16 * s))
        self.view.create_window(0, 0, window=f, anchor="nw")
        f.bind("<Configure>", lambda e: self._fit())
        top.bind("<MouseWheel>", self._wheel)
        f.columnconfigure(0, weight=1)

        head = tk.Frame(f, bg=BG)
        head.grid(row=0, column=0, sticky="ew")
        tk.Label(head, text="Greek keyboards", bg=BG, fg=TEXT, font=F_TITLE).pack(side="left")
        self.pick = ttk.Combobox(head, state="readonly", width=42, font=F_UI,
                                 values=[layout.name for layout in layouts])
        self.pick.pack(side="right")
        self.pick.bind("<<ComboboxSelected>>", lambda e: self.choose(self.pick.current()))
        tk.Label(head, text="Keyboard", bg=BG, fg=MUTED, font=F_SMALL).pack(side="right", padx=(0, 8))

        self.how = tk.Label(f, bg=BG, fg=TEXT_DIM, font=F_UI, anchor="w", justify="left", wraplength=width)
        self.how.grid(row=1, column=0, sticky="ew", pady=(int(10 * s), int(8 * s)))

        bar = tk.Frame(f, bg=BG)
        bar.grid(row=2, column=0, sticky="ew", pady=(0, int(5 * s)))
        tk.Label(bar, text="SHOWING", bg=BG, fg=MUTED, font=F_SMALL_BOLD).pack(side="left", padx=(0, 6))
        self.chips = [self._chip(bar, False), self._chip(bar, True)]
        tk.Label(bar, text="small, at the top: with Shift too", bg=BG, fg=MUTED, font=F_SMALL).pack(side="right")

        self.canvas = tk.Canvas(f, bg=BG, highlightthickness=0, width=width + 1,
                                height=len(ROWS) * (self.kh + self.gap) - self.gap + 1)
        self.canvas.grid(row=3, column=0, sticky="w")

        key = tk.Frame(f, bg=BG)
        key.grid(row=4, column=0, sticky="w", pady=(int(6 * s), 0))
        for kind in KINDS:
            tk.Label(key, text="■", bg=BG, fg=COLORS[kind], font=F_SMALL).pack(side="left")
            tk.Label(key, text=NAMES[kind], bg=BG, fg=MUTED, font=F_SMALL).pack(side="left", padx=(2, 12))
        tk.Label(key, text="press a coloured key, then the letter", bg=BG, fg=TEXT_DIM, font=F_SMALL).pack(
            side="left", padx=(6, 0))

        self.table = tk.Frame(f, bg=BG)
        self.table.grid(row=5, column=0, sticky="ew", pady=(int(14 * s), 0))
        self.setup = tk.Label(f, bg=BG, fg=MUTED, font=F_SMALL, anchor="w", justify="left", wraplength=width)
        self.setup.grid(row=6, column=0, sticky="ew", pady=(int(12 * s), 0))
        self.source = tk.Label(f, bg=BG, fg=MUTED, font=ui_font(8), anchor="w", justify="left",
                               wraplength=width)
        self.source.grid(row=7, column=0, sticky="ew", pady=(int(3 * s), 0))

        top.bind("<Escape>", lambda e: self.close())
        keys = [layout.key for layout in layouts]
        chosen = app.store.setting("mnemotype_keyboard")
        own = gk.OWN[THIS_SYSTEM].key
        self.choose(keys.index(chosen) if chosen in keys else keys.index(own) if own in keys else 0, keep=False)
        self._place(parent)
        style_window(top)
        bring_forward(top, self.pick)

    # ------------------------------------------------------------ choosing
    def _chip(self, parent, alt: bool) -> tk.Label:
        c = Clickable(parent, bg=BG, fg=MUTED, font=F_SMALL_BOLD, cursor="hand2", padx=int(10 * self.s),
                     pady=int(3 * self.s))
        c.pack(side="left", padx=(0, 2))
        c.bind("<ButtonRelease-1>", lambda e: self.show_alt(alt))
        return c

    def choose(self, i: int, keep: bool = True):
        """Show the i-th layout of the list (and, with keep, remember it for next time)."""
        layout = self.layout = self.layouts[i]
        self.pick.current(i)
        self.pick.selection_clear()
        if keep:
            self.app.store.set_setting("mnemotype_keyboard", layout.key)
        self.how.config(text=layout.how)
        self.setup.config(text=layout.setup)
        self.source.config(text=layout.source)
        self.chips[0].config(text="keys alone")
        self.chips[1].config(text=f"with {layout.alt}")
        self.show_alt(self.alt)
        self._fill_table()

    def show_alt(self, alt: bool):
        """Draw the keys' first two levels, or (alt) their AltGr (Option) ones."""
        self.alt = alt
        for on, c in zip((not alt, alt), self.chips):
            c.config(bg=SURFACE_HI if on else BG, fg=TEXT if on else MUTED)
        self._draw()

    # ------------------------------------------------------------ the keyboard
    def _draw(self):
        c, u, kh, gap = self.canvas, self.u, self.kh, self.gap
        c.delete("all")
        level = 2 if self.alt else 0
        for r, row in enumerate(ROWS):
            x, y = 0, r * (kh + gap)
            for key, width in row:
                w = int(width * u) - gap
                outs = self.layout.keys.get(key, ())
                below = outs[level] if len(outs) > level else None
                above = outs[level + 1] if len(outs) > level + 1 else None
                self._key(x, y, w, key, below, above)
                x += int(width * u)

    def _key(self, x: int, y: int, w: int, key: str, below, above):
        """One key: its name on a US keyboard, small, top left; what it types, big; with Shift, small, top
        right."""
        c, kh, s = self.canvas, self.kh, self.s
        named = len(key) > 1                # Shift, Tab…: nothing of Greek's
        c.create_rectangle(x, y, x + w, y + kh, fill=BG if named else SURFACE, outline=LINE)
        if named:
            c.create_text(x + int(7 * s), y + kh // 2, text=key, anchor="w", fill=MUTED, font=ui_font(8))
            return
        c.create_text(x + int(5 * s), y + int(3 * s), text=key.upper(), anchor="nw", fill=MUTED, font=ui_font(8))
        if below:
            text, color = legend(below)
            c.create_text(x + w // 2, y + int(kh * 0.6), text=text, fill=color, font=(self.family, 16))
        if above:
            text, color = legend(above)
            c.create_text(x + w - int(5 * s), y + int(2 * s), text=text, anchor="ne", fill=color,
                          font=(self.family, 12))

    # ------------------------------------------------------------ the table
    def _fill_table(self):
        for w in self.table.winfo_children():
            w.destroy()
        layout = self.layout
        columns = [(head, [(ch, gk.name_of(ch, gk.IOTA if i == 1 and ch != "ᾳ" else ""), layout.keystrokes(ch))
                           for ch in letters]) for i, (head, letters) in enumerate(gk.TABLE)]
        columns[-1][1].extend((ch, name, presses) for ch, name, presses in layout.punctuation)
        for i, (head, rows) in enumerate(columns):
            col = tk.Frame(self.table, bg=BG)
            col.grid(row=0, column=i, sticky="nw", padx=(0, int(26 * self.s)))
            tk.Label(col, text=head.upper(), bg=BG, fg=MUTED, font=F_SMALL_BOLD).grid(
                row=0, column=0, columnspan=3, sticky="w", pady=(0, int(4 * self.s)))
            for r, (ch, name, presses) in enumerate(rows, 1):
                marks = gk.split(ch)[1]
                color = COLORS[kind_of(marks)] if marks else TEXT_DIM     # (punctuation has none)
                tk.Label(col, text=ch, bg=BG, fg=color, font=(self.family, 13), width=2, pady=0).grid(
                    row=r, column=0, sticky="w")
                caps = tk.Frame(col, bg=BG)
                caps.grid(row=r, column=1, sticky="w", padx=(int(4 * self.s), int(10 * self.s)))
                for p in presses or ():
                    tk.Label(caps, text=p, bg=SURFACE_HI, fg=TEXT, font=F_SMALL, padx=int(5 * self.s),
                             pady=0).pack(side="left", padx=(0, int(3 * self.s)))
                if not presses:
                    tk.Label(caps, text="no key found for it", bg=BG, fg=MUTED, font=F_SMALL).pack(side="left")
                tk.Label(col, text=name, bg=BG, fg=MUTED, font=F_SMALL).grid(row=r, column=2, sticky="w")

    # ------------------------------------------------------------ the window
    def _fit(self):
        """Make the window as big as what's in it, but no taller than the screen has room for, with a
        scrollbar then."""
        v, f = self.view, self.body
        w, h = f.winfo_reqwidth(), f.winfo_reqheight()
        v.configure(scrollregion=(0, 0, w, h), width=w, height=min(h, self.room))
        if h > self.room:
            if not self.bar.winfo_ismapped():
                self.bar.pack(side="right", fill="y", before=v)
        elif self.bar.winfo_ismapped():
            self.bar.pack_forget()
            v.yview_moveto(0)

    def _wheel(self, e):
        if (self.bar.winfo_ismapped() and isinstance(e.widget, tk.Misc)
                and e.widget.winfo_class() != "TCombobox"):
            self.view.yview_scroll(int(-notches(e)) * 3, "units")

    def _place(self, parent):
        """Beside MnemoType's window where the screen has room, else over its bottom right corner."""
        top = self.top
        top.update_idletasks()
        self._fit()
        top.update_idletasks()
        w, h = top.winfo_reqwidth(), top.winfo_reqheight()
        sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
        if parent is not None and parent.winfo_viewable():
            px, py, pw, ph = parent.winfo_rootx(), parent.winfo_rooty(), parent.winfo_width(), parent.winfo_height()
            if px + pw + 8 + w <= sw:
                x, y = px + pw + 8, py
            elif px - 8 - w >= 0:
                x, y = px - 8 - w, py
            else:
                x, y = px + pw - w - 16, py + ph - h - 16
        else:
            x, y = (sw - w) // 2, (sh - h) // 3
        top.geometry(f"+{max(0, min(x, sw - w))}+{max(0, min(y, sh - h - 40))}")

    def close(self):
        """Close the window."""
        if KeyboardSheet._open is self:
            KeyboardSheet._open = None
        self.top.destroy()
