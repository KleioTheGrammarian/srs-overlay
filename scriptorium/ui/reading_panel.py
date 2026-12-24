"""Read the manuscript yourself: type what you see, and compare it with the printed text (texts/transcribe.py). A panel under
the page in the manuscript window (manuscript_window.py), and a window with a cutout and the same panel, which opens from
the Library page's Cutouts tab."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from scriptorium.lang.languages import lang_of_urn
from scriptorium.texts.cutouts import Cutout
from scriptorium.texts.page_readings import PageReadings
from scriptorium.texts.transcribe import (DIFFERS, EXTRA, LEAST, MISSING, OUTSIDE, SHORT, SPELLED, Printed, Reading)
from scriptorium.ui.dialogs import bring_forward, place_center, style_window, within_screen
from scriptorium.ui.pictures import pictures_of
from scriptorium.ui.platform import bind_shortcut
from scriptorium.ui.scroller import wrapped
from scriptorium.ui.theme import (ACCENT_HI, BG, F_SMALL, F_SMALL_BOLD, GOLD, MUTED, SURFACE, TEXT, TEXT_DIM, WARN, Chip, FitLabel,
                                  FlatButton, greek_family, mix, text_box, ui_font)

SAYS = {SHORT: "written short", SPELLED: "can be the scribe's spelling: look again",
        DIFFERS: "a slip, or another word here", MISSING: "you don't have this", EXTRA: "not in the printed text"}
SHOWN = 60              # words that differ, listed at most


def near_passage(passages: list, section: str) -> int | None:
    """The passage a section starts at ("1.5", or the first of a chapter's), or None if there's no such one."""
    if not section:
        return None
    return next((n for n, p in enumerate(passages) if p[1] == section or p[1].startswith(section + ".")), None)


class ReadingPanel(tk.Frame):
    """The box to type in, and what comes of comparing. keep(text) keeps what's typed, whenever it has changed and it's
    left. close: what the ✕ does; without it there's none."""

    def __init__(self, parent, app, keep: Callable[[str], None], close: Callable[[], None] | None = None):
        s = self.s = app.scale
        super().__init__(parent, bg=BG, padx=int(16 * s))
        self.app, self._keep = app, keep
        self.urn = self.section = self._kept = ""
        self.reading: Reading | None = None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        head = tk.Frame(self, bg=BG)
        head.grid(row=0, column=0, sticky="ew", pady=(int(8 * s), int(5 * s)))
        small = {"font": F_SMALL, "padx": int(10 * s), "pady": int(3 * s)}
        if close is not None:
            FlatButton(head, "✕", close, kind="ghost", **small).pack(side="right")
        FlatButton(head, "Compare", self.compare, kind="primary", **small).pack(side="right", padx=int(8 * s))
        hint = FitLabel(head, bg=BG, fg=MUTED, font=F_SMALL, anchor="w")
        hint.pack(side="left", fill="x", expand=True)
        hint.say("Type what you see. Accents, capitals and spaces don't matter.", "Type what you see, without accents.",
                 "Type what you see.")
        family = greek_family(app.root)
        self.box = text_box(self, 3)
        self.box.configure(font=(family, 14), width=20, padx=int(10 * s), pady=int(6 * s))
        self.box.grid(row=1, column=0, sticky="ew")
        self.box.bind("<FocusOut>", lambda e: self.save(), add="+")
        bind_shortcut(self.box, "<Control-Return>", lambda e: (self.compare(), "break")[1])
        self.said = wrapped(self, fg=TEXT_DIM, font=F_SMALL)
        self.said.grid(row=2, column=0, sticky="ew", pady=(int(6 * s), int(6 * s)))
        self.result = tk.Frame(self, bg=SURFACE)
        self.result.columnconfigure(0, weight=1)
        self.result.rowconfigure(0, weight=1)
        t = self.text = tk.Text(self.result, height=8, width=20, wrap="word", bg=SURFACE, fg=TEXT, relief="flat", bd=0,
                                padx=int(12 * s), pady=int(8 * s), font=(family, 14), highlightthickness=0, insertwidth=0,
                                spacing2=int(3 * s), state="disabled", cursor="arrow")
        t.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Scrollbar(self.result, orient="vertical", command=t.yview)
        bar.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=bar.set)
        t.tag_configure(DIFFERS, foreground=GOLD, underline=True)
        t.tag_configure(MISSING, foreground=GOLD, background=mix(SURFACE, GOLD, 0.18))
        for tag in (SHORT, SPELLED):
            t.tag_configure(tag, foreground=ACCENT_HI)
        t.tag_configure(OUTSIDE, foreground=MUTED)
        t.tag_configure("mine", font=(family, 13), foreground=TEXT)
        t.tag_configure("why", font=F_SMALL, foreground=MUTED)
        t.tag_configure("head", font=F_SMALL_BOLD, foreground=MUTED, spacing1=int(8 * s))
        t.tag_configure("row", spacing1=int(3 * s), lmargin2=int(24 * s))
        t.tag_raise("sel")

    def show(self, urn: str, section: str, typed: str):
        """A page or a cutout: the text it's of, the section it's thought to start at, and what you've typed for it."""
        self.save()
        self.urn, self.section, self._kept, self.reading = urn, section, typed.strip(), None
        self.box.delete("1.0", "end")
        self.box.insert("1.0", typed)
        self.box.edit_reset()
        self.result.grid_remove()
        self._say("")

    @property
    def typed(self) -> str:
        """What's in the box."""
        return self.box.get("1.0", "end").strip()

    def save(self):
        """Keep what's typed, if it's changed."""
        if self.urn and self.typed != self._kept:
            self._kept = self.typed
            self._keep(self._kept)

    def _say(self, text: str, fg: str = TEXT_DIM):
        self.said.config(text=text, fg=fg)

    def compare(self):
        """Find what's typed in the printed text, and show how the two differ."""
        self.save()
        self.reading = None
        self.result.grid_remove()
        passages = self.app.library.passages(self.urn) if self.app.library.work(self.urn) else []
        if not passages:
            self._say("This text isn't in your library any more, so there's nothing to compare with.", WARN)
            return
        text = Printed(passages, lang_of_urn(self.urn))
        if len(text.hand.letters(self.typed)) < LEAST:
            self._say(f"Type a little more: it takes at least {LEAST} letters to find the place." if self.typed else
                      "Type a line of it first.", WARN)
            self.box.focus_set()
            return
        self.reading = text.read(self.typed, near_passage(passages, self.section))
        if self.reading is None:
            self._say("That isn't in the printed text, or too much of it differs. Look at a few of the letters again, or type "
                      "a longer piece. A note in the margin isn't in the printed text either.", WARN)
            return
        self._show(self.reading)

    def _show(self, r: Reading):
        a, b = r.cites
        where = " to ".join(dict.fromkeys(x for x in (a, b) if x))
        self._say(f"{where}{': ' if where else ''}" + (
            "every letter is as printed." if r.same == r.letters and not r.words else
            f"you have {r.same} of the {r.letters} letters printed there."), TEXT)
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        for text, state in r.pieces:
            t.insert("end", text, (state,) if state else ())
        if r.words:
            t.insert("end", "\nYOURS, THEN THE PRINTED TEXT", "head")
        for w in r.words[:SHOWN]:
            t.insert("end", "\n", "row", w.mine or "–", ("row", "mine"), "  →  ", ("row", "why"), w.printed or "–",
                     ("row", "mine", w.state), "   " + SAYS[w.state], ("row", "why"))
        if len(r.words) > SHOWN:
            t.insert("end", f"\nand {len(r.words) - SHOWN} more", ("row", "why"))
        t.configure(state="disabled")
        t.yview_moveto(0)
        self.result.grid(row=3, column=0, sticky="nsew", pady=(0, int(8 * self.s)))


class PageReading:
    """The panel in the manuscript window, for the page that's showing, and the button that opens it."""

    def __init__(self, win, nav: tk.Frame, row: int):
        self.win, self.row, self.on = win, row, False
        self._kept: PageReadings | None = None
        self.page: tuple[str, str, str] | None = None
        s = win.s
        self.button = Chip(nav, "Read it", self.toggle, BG, font=F_SMALL, padx=int(8 * s), pady=int(3 * s))
        self.panel = ReadingPanel(win.top, win.app, self._keep, self.toggle)
        self.panel.result.bind("<Map>", lambda e: win.top.rowconfigure(row, weight=1))      # (else the page has the room)
        self.panel.result.bind("<Unmap>", lambda e: win.top.rowconfigure(row, weight=0))
        self._least = win.top.minsize()
        self._room = int(640 * s)

    def toggle(self):
        """Open the panel, or put it away."""
        self.on = not self.on
        self.button.set(self.on)
        top = self.win.top
        if self.on:
            self._kept = self._kept or PageReadings(self.win.app.store)
            self.panel.grid(row=self.row, column=0, sticky="nsew")
            self.win.place_bar.grid_remove()                # (room for the page)
            least = self._least[0], min(self._room, within_screen(top, 0, self._room)[1])
            top.minsize(*least)
            top.update_idletasks()
            if top.winfo_height() < least[1]:
                top.geometry(f"{top.winfo_width()}x{least[1]}")
            self.page_changed()
            self.panel.box.focus_set()
        else:
            self.panel.save()
            self.panel.grid_remove()
            self.win.place_bar.grid()
            top.minsize(*self._least)
            self.win.canvas.focus_set()

    def escape(self) -> bool:
        """Esc puts the panel away. Whether it was there."""
        if self.on:
            self.toggle()
            return True
        return False

    def page_changed(self):
        """Another page is showing, or another text's: what you've typed for that one."""
        w = self.win
        if not self.on:
            return
        page = (w.urn, w.entries[w.ms_i]["manifest"], w.page.id) if w.page is not None and w.entries else None
        if page is None:
            self.panel.save()
        elif page != self.page:
            self.panel.save()                               # (what was typed for the one before)
            self.page = page
            self.panel.show(w.urn, w.starts_at(), self._kept.get(page))
        self.panel.section = w.starts_at() if page is not None else ""

    def _keep(self, text: str):
        if self.page is not None:
            self._kept.keep(self.page, text)

    def close(self):
        """The window is closing."""
        self.panel.save()


class CutoutReading:
    """A cutout, with the panel under it. What's typed is what the cutout says. One for the app."""

    @classmethod
    def show(cls, app, cutout: Cutout, changed: Callable[[], None], near: tk.Misc | None = None) -> CutoutReading:
        """Open it, in place of the one that's open. changed() is called when what the cutout says has changed."""
        w = getattr(app, "cutout_reading", None)
        if w is not None and w.top.winfo_exists():
            w.close()
        app.cutout_reading = cls(app, cutout, changed, near)
        return app.cutout_reading

    def __init__(self, app, cutout: Cutout, changed: Callable[[], None], near: tk.Misc | None):
        self.app, self.cutout, self.changed = app, cutout, changed
        s = self.s = app.scale
        top = self.top = tk.Toplevel(app.root, bg=BG)
        top.title(f"{cutout.source} – {cutout.text_name}")
        top.columnconfigure(0, weight=1)
        top.rowconfigure(0, weight=3, minsize=int(80 * s))
        top.rowconfigure(1, weight=2)
        top.minsize(*within_screen(top, int(420 * s), int(460 * s)))
        self.pic = tk.Label(top, bg=BG, fg=MUTED, font=ui_font(11), width=1, height=1)
        self.pic.grid(row=0, column=0, sticky="nsew", padx=int(16 * s), pady=(int(14 * s), 0))
        self.pic.bind("<Configure>", self._fit)
        self.panel = ReadingPanel(top, app, self._keep)
        self.panel.grid(row=1, column=0, sticky="nsew")
        self.panel.show(cutout.urn, cutout.place, cutout.label)
        wrapped(top, text=cutout.credit, fg=MUTED, font=F_SMALL).grid(row=2, column=0, sticky="ew", padx=int(16 * s),
                                                                      pady=(0, int(8 * s)))
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.bind("<Escape>", lambda e: self.close())
        bind_shortcut(top, "<Control-w>", lambda e: self.close())
        w, h = cutout.size
        place_center(top, int(760 * s), int((440 + min(300, 728 * h / max(1, w))) * s), near)
        style_window(top)
        bring_forward(top, self.panel.box)

    def _fit(self, e):
        photo = pictures_of(self.app).get(self.cutout.id, (max(80, e.width), max(40, e.height)), 2 * self.s)
        self.pic.config(image=photo or "", text="" if photo else "(This picture can't be shown here.)")
        self.pic.image = photo

    def _keep(self, text: str):
        self.app.cutouts.set_label(self.cutout.id, " ".join(text.split()))
        self.changed()

    def close(self):
        """Close it, and keep what's typed."""
        self.panel.save()
        self.top.destroy()
        if getattr(self.app, "cutout_reading", None) is self:
            self.app.cutout_reading = None
