"""Making a reading set of your own, or changing one: a few of your texts, or books of them, in the order they're to be read,
and why each is there (texts/reading_sets.py). It shows on the Library's Recommended tab, and can go in a class pack."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk

from scriptorium.lang.languages import LANG_NAMES, lang_of_urn
from scriptorium.texts.library import work_names
from scriptorium.texts.reading_sets import MySets, ReadingSet, SetText
from scriptorium.ui.dialogs import bring_forward, place_center, style_window, within_screen
from scriptorium.ui.scroller import Scroller, wrapped
from scriptorium.ui.theme import (BG, F_SMALL, F_UI, MUTED, SURFACE, TEXT, TEXT_DIM, FlatButton, entry, placeholder, typed,
                                  ui_semibold)

ALL = "all of it"


class ReadingSetDialog:
    """The window. `its` is the set to change, or None for a new one."""

    def __init__(self, app, parent, lang: str, on_done: Callable[[], None], its: ReadingSet | None = None):
        self.app, self.lang, self.on_done, self.its = app, lang, on_done, its
        s = self.s = app.scale
        works = sorted(app.library.works(), key=lambda w: f"{w['author'] or '~'}, {w['title'] or ''}".casefold())
        self.works = {w["urn"]: ", ".join(filter(None, work_names(w))) for w in works if lang_of_urn(w["urn"]) == lang}
        self.texts: list[SetText] = list(its.texts) if its else []
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Reading set")
        top.columnconfigure(1, weight=1)
        top.rowconfigure(5, weight=1)
        top.minsize(int(520 * s), int(420 * s))
        title = "Change the reading set" if its else f"A {LANG_NAMES[lang]} reading set of your own"
        tk.Label(top, text=title, bg=BG, fg=TEXT, font=ui_semibold(14), anchor="w").grid(row=0, column=0, columnspan=2, sticky="ew")
        wrapped(top, "A few texts on a theme, in the order they're to be read. It's listed on the Recommended tab, and you can "
                "put it in a class pack.", fg=TEXT_DIM, font=F_UI).grid(row=1, column=0, columnspan=2, sticky="ew",
                                                                 pady=(int(2 * s), int(12 * s)))
        self.fields = []
        for i, (label, text) in enumerate((("Name", its.name if its else ""), ("About it", its.about if its else "")), 2):
            tk.Label(top, text=label, bg=BG, fg=TEXT, font=F_UI).grid(row=i, column=0, sticky="w", padx=(0, int(14 * s)))
            box = entry(top)
            box.insert(0, text)
            box.grid(row=i, column=1, sticky="ew", ipady=3, pady=(0, int(6 * s)))
            self.fields.append(box)
        pick = tk.Frame(top, bg=BG)
        pick.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(int(8 * s), int(8 * s)))
        pick.columnconfigure(0, weight=1)
        self.names = list(self.works)
        self.pick = ttk.Combobox(pick, values=[self.works[u] for u in self.names], state="readonly", font=F_UI, height=16)
        self.pick.grid(row=0, column=0, sticky="ew")
        if self.names:
            self.pick.current(0)
        FlatButton(pick, "Add this text", self.add, font=F_SMALL, pady=4).grid(row=0, column=1, padx=(int(8 * s), 0))
        self.list = Scroller(top)
        self.list.grid(row=5, column=0, columnspan=2, sticky="nsew")
        foot = tk.Frame(top, bg=BG)
        foot.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(int(14 * s), 0))
        FlatButton(foot, "Save", self.save, kind="primary").pack(side="right")
        FlatButton(foot, "Cancel", top.destroy, kind="ghost").pack(side="right", padx=(0, int(8 * s)))
        top.bind("<Escape>", lambda e: top.destroy())
        self.show()
        place_center(top, *within_screen(top, int(640 * s), int(560 * s)), parent)
        style_window(top)
        bring_forward(top, self.fields[0])

    def show(self):
        """List the texts, each with the part of it that's meant and why it's there."""
        s, body = self.s, self.list.body
        for w in body.winfo_children():
            w.destroy()
        self.rows: list[tuple[ttk.Combobox, tk.Entry]] = []
        if not self.texts:
            wrapped(body, "Choose a text above, and add it." if self.names else
                    f"You have no {LANG_NAMES[self.lang]} texts in the library yet: import some first.", fg=MUTED, font=F_UI
                    ).pack(fill="x", pady=int(6 * s))
        for i, t in enumerate(self.texts):
            row = tk.Frame(body, bg=SURFACE, padx=int(12 * s), pady=int(8 * s))
            row.pack(fill="x", pady=(0, int(6 * s)))
            row.columnconfigure(1, weight=1)
            wrapped(row, f"{i + 1}. {self.works.get(t.urn) or t.urn}", fg=TEXT, font=F_UI
                    ).grid(row=0, column=0, columnspan=2, sticky="ew")
            buttons = tk.Frame(row, bg=SURFACE)
            buttons.grid(row=0, column=2, sticky="e")
            for label, do in (("Move up", self.up), ("Remove", self.remove))[0 if i else 1:]:
                FlatButton(buttons, label, lambda do=do, i=i: do(i), kind="ghost", font=F_SMALL, padx=6, pady=2
                           ).pack(side="left")
            parts = [ALL, *self.app.library.parts(t.urn)]
            part = ttk.Combobox(row, values=parts, state="readonly", font=F_SMALL, width=12, height=14)
            part.set(t.part or ALL)
            part.grid(row=1, column=0, sticky="w", pady=(int(4 * s), 0))
            why = entry(row)
            why.insert(0, t.why)
            placeholder(why, "why it's there")
            why.grid(row=1, column=1, columnspan=2, sticky="ew", ipady=2, padx=(int(8 * s), 0), pady=(int(4 * s), 0))
            self.rows.append((part, why))

    def keep(self):
        """What's typed and chosen in the list goes into `texts`."""
        self.texts = [t._replace(part="" if part.get() == ALL else part.get(), why=typed(why).strip())
                      for t, (part, why) in zip(self.texts, self.rows)]

    def add(self):
        """Put the text chosen at the end."""
        if self.pick.current() >= 0:
            self.keep()
            self.texts.append(SetText(self.names[self.pick.current()], "", ""))
            self.show()
            self.top.after_idle(lambda: self.list.winfo_exists() and self.list.move_to(10 ** 6))

    def up(self, i: int):
        """Put a text before the one above it."""
        self.keep()
        self.texts[i - 1:i + 1] = self.texts[i], self.texts[i - 1]
        self.show()

    def remove(self, i: int):
        """Take a text out of the set."""
        self.keep()
        del self.texts[i]
        self.show()

    def save(self):
        """Keep the set."""
        self.keep()
        name, about = (box.get().strip() for box in self.fields)
        if not name or not self.texts:
            messagebox.showinfo("Reading set", "Add a text first." if name else "Give the set a name first.",
                                parent=self.top)
            return
        MySets(self.app.store).save(ReadingSet(self.its.id if self.its else "", self.lang, name, about, tuple(self.texts)))
        self.top.destroy()
        self.on_done()
