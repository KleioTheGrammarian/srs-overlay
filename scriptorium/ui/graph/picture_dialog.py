"""Saving a graph, or a part of it, as a picture: a PNG as large as is wanted, or an SVG, which stays sharp however large it's
printed. It's drawn on a sheet of its own (sheet.py), and written in the background (notebook/drawing.py)."""
from __future__ import annotations

import os
import re
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from scriptorium.core import look
from scriptorium.notebook import drawing
from scriptorium.notebook.arrange import around
from scriptorium.notebook.files import title
from scriptorium.notebook.graph import FRAME, Graph
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.graph.colors import BOARD
from scriptorium.ui.graph.sheet import ROOM, Sheet, part_of
from scriptorium.ui.platform import system
from scriptorium.ui.scroller import wrapped
from scriptorium.ui.theme import BG, F_LABEL, F_SMALL, MUTED, TEXT, TEXT_DIM, FlatButton, ui_semibold

if TYPE_CHECKING:
    from scriptorium.ui.graph.pane import GraphPane

SIZES = {"As on the screen": 1.0, "Large, for a document": 2.0, "Very large, for a poster": 4.0}
MOST = 60_000_000                                       # pixels of a PNG
LONGEST = 30_000                                        # and to a side
FILES = {"png": ("PNG picture", "*.png"), "svg": ("SVG picture", "*.svg")}
_fonts: drawing.Fonts | None = None                     # (their files are looked through once)


def fonts() -> drawing.Fonts:
    """The files of the fonts that this computer has."""
    global _fonts
    if _fonts is None:
        _fonts = drawing.Fonts(system.font_folders())
    return _fonts


class PictureDialog:
    """The window. `what` is which part of the graph is saved, `kind` "png" or "svg", `size` one of SIZES."""

    def __init__(self, pane: GraphPane):
        self.pane, s = pane, pane.s
        g, chosen = pane.graph, pane.board.chosen
        self.parts: dict[str, Graph] = {"The whole graph": g}
        ids = pane.board.carried(chosen) | pane.board.carried_ink(chosen)
        if ids:
            one = g.nodes.get(next(iter(chosen))) if len(chosen) == 1 else None
            name = f"The frame “{one.text}”" if one is not None and one.kind == FRAME and one.text else "Only what's chosen"
            self.parts[name] = part_of(g, ids)
        top = self.top = tk.Toplevel(pane.mgr.top, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Save as a picture")
        top.transient(pane.mgr.top)
        top.resizable(False, False)
        tk.Label(top, text="Save as a picture", bg=BG, fg=TEXT, font=ui_semibold(14)).pack(anchor="w")
        self.what = tk.StringVar(top, list(self.parts)[-1])
        self.kind = tk.StringVar(top, "png" if drawing.Image is not None else "svg")
        self.size = tk.StringVar(top, list(SIZES)[1])
        self.light = tk.BooleanVar(top, not look.is_light())
        if len(self.parts) > 1:
            self._choice("What", self.what, {name: name for name in self.parts})
        if drawing.Image is not None:
            self._choice("As", self.kind, {"PNG, which every program can open": "png",
                                           "SVG, which stays sharp however large it's printed": "svg"})
        self.sizes = self._choice("How large", self.size, {name: name for name in SIZES})
        if not look.is_light():
            ttk.Checkbutton(top, text="On white, for printing", variable=self.light, style="TCheckbutton").pack(
                anchor="w", pady=(int(12 * s), 0))
        self.said = wrapped(top, "", fg=MUTED, font=F_SMALL)
        self.said.pack(fill="x", pady=(int(10 * s), 0))
        bar = tk.Frame(top, bg=BG)
        bar.pack(fill="x", pady=(int(16 * s), 0))
        self.save_btn = FlatButton(bar, "Save…", self.save, kind="primary")
        self.save_btn.pack(side="right")
        FlatButton(bar, "Cancel", self.close, kind="ghost").pack(side="right", padx=(0, int(8 * s)))
        for v in (self.what, self.kind, self.size):
            v.trace_add("write", lambda *_: self.show())
        top.bind("<Escape>", lambda e: self.close())
        top.protocol("WM_DELETE_WINDOW", self.close)
        self.stopped, self.saving = False, False
        self.show()
        top.update_idletasks()
        place_center(top, max(int(400 * s), top.winfo_reqwidth()), top.winfo_reqheight(), pane.mgr.top)
        style_window(top)
        bring_forward(top)

    def _choice(self, name: str, var: tk.StringVar, its: dict[str, str]) -> list[ttk.Radiobutton]:
        s = self.pane.s
        tk.Label(self.top, text=name, bg=BG, fg=TEXT_DIM, font=F_LABEL).pack(anchor="w", pady=(int(12 * s), int(2 * s)))
        out = []
        for text, value in its.items():
            b = ttk.Radiobutton(self.top, text=text, value=value, variable=var, style="TCheckbutton")
            b.pack(anchor="w", pady=int(1 * s))
            out.append(b)
        return out

    def box(self) -> tuple[float, float, float, float]:
        """The part of the plane that's saved."""
        g, measure = self.parts[self.what.get()], self.pane.board.ink.box
        its = [n.box for n in g.nodes.values()] + [measure(s) for s in g.strokes.values() if not s.pad]
        for n in g.nodes.values():
            if n.kind == FRAME and n.text:              # (its title is over it)
                its.append((n.x, n.y - 28 * n.scale, n.x + 1, n.y))
        return around(its) if its else (0.0, 0.0, 1.0, 1.0)

    def scale(self) -> float:
        """How many pixels a unit takes: as was chosen, or as many as there can be."""
        if self.kind.get() == "svg":
            return 1.0
        b = self.box()
        w, h = b[2] - b[0] + 2 * ROOM, b[3] - b[1] + 2 * ROOM
        return min(SIZES[self.size.get()], (MOST / w / h) ** .5, LONGEST / max(w, h))

    def show(self):
        """Say how large it will be."""
        png = self.kind.get() == "png"
        for b in self.sizes:
            b.state(["!disabled" if png else "disabled"])
        if not png:
            self.said.config(text="An SVG has no size of its own. Browsers open it, and Word, Inkscape and Illustrator "
                                  "take it in.")
            return
        b, k = self.box(), self.scale()
        w, h = round((b[2] - b[0] + 2 * ROOM) * k), round((b[3] - b[1] + 2 * ROOM) * k)
        less = k < SIZES[self.size.get()] * .999
        self.said.config(text=f"{w:,} by {h:,} pixels" + (", the largest it can be." if less else "."))

    # ------------------------------------------------------------ saving it
    def save(self):
        """Ask where, and save it."""
        if self.saving:
            return
        kind = self.kind.get()
        name = re.sub(r'[\\/:*?"<>|]', " ", title(self.pane.path)).strip() or "Graph"
        path = filedialog.asksaveasfilename(parent=self.top, title="Save the picture", defaultextension=f".{kind}",
                                            filetypes=[FILES[kind]], initialfile=f"{name}.{kind}")
        if not path:
            return
        self.saving = True
        self.save_btn.config(text="Saving…")
        self.top.update_idletasks()
        shapes, size, back = self.drawn()
        wrong: list[Exception] = []

        def work():
            part = f"{path}.part"
            try:
                if kind == "svg":
                    with open(part, "w", encoding="utf-8") as f:
                        f.write(drawing.svg(shapes, *size, back))
                else:
                    its = drawing.png(shapes, *size, back, fonts(), lambda: self.stopped)
                    if its is None:
                        return
                    its.save(part, "PNG", dpi=(96 * self.k, 96 * self.k))
                os.replace(part, path)
            except (OSError, ValueError, MemoryError) as e:
                wrong.append(e)
            finally:
                if os.path.exists(part):
                    os.remove(part)
        thread = threading.Thread(target=work, name="saving a picture", daemon=True)
        thread.start()
        self._wait(thread, path, wrong)

    def drawn(self) -> tuple[list[drawing.Shape], tuple[int, int], str]:
        """(the shapes, how large they are, the colour behind them), as was chosen."""
        self.k = self.scale()
        sheet = Sheet(self.pane.body, self.pane.desk.family, self.pane.contents, self.parts[self.what.get()], self.box(),
                      self.k)
        try:
            shapes, size = sheet.shapes(), sheet.size
        finally:
            sheet.close()
        if self.light.get() and not look.is_light():
            return drawing.recolored(shapes, look.light_for), size, look.light_for(BOARD)
        return shapes, size, BOARD

    def _wait(self, thread: threading.Thread, path: str, wrong: list[Exception]):
        if thread.is_alive():
            self.pane.frame.after(50, lambda: self._wait(thread, path, wrong))
            return
        self.saving = False
        if self.stopped:
            return
        if wrong:
            self.save_btn.config(text="Save…")
            messagebox.showerror("Save as a picture",
                                 f"It couldn't be saved: {getattr(wrong[0], 'strerror', None) or wrong[0]}",
                                 parent=self.top)
            return
        self.top.destroy()
        self.pane.notes.say(f"Saved as {os.path.basename(path)}.", ("Open it", lambda: system.open_path(path)))

    def close(self):
        """Close it. What's being saved is stopped."""
        self.stopped = True
        self.top.destroy()
