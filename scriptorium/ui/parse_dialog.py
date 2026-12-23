"""The window for correcting a word's parse in the reader: its form as the wrong case, say, when it could be two."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from scriptorium.lang.parses import asked_of, describe_morph, parse_asked
from scriptorium.texts.parsed import as_was, can_be
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.parse_picker import ParseWindow
from scriptorium.ui.scroller import wrapped
from scriptorium.ui.theme import (ACCENT, BG, F_LABEL, F_SMALL, F_UI, MUTED, ON_ACCENT, SURFACE, TEXT, TEXT_DIM, WARN,
                                  FlatButton, ui_font)

if TYPE_CHECKING:
    from scriptorium.ui.text_words import TextWords


class FixParseDialog:
    """Choose what form a word is in: from what the tables of forms say it can be, or, if that's not among them, by saying
    it. The choice is for this one word, or for wherever the form was read the same way. `rows` are the parses offered,
    (part of speech, features)."""

    def __init__(self, reader: TextWords, info: dict):
        self.reader, self.info, self.app = reader, info, reader.app
        s, form = self.app.scale, info["form"]
        parsed = self.parsed = reader.parsed()
        self.was = parsed.before(form, info["lid"], info["mid"], reader.urn, info["seq"], info["start"])
        self.now = info["pos"], info["feats"]
        self.rows = can_be(parsed.morph, form, info["key"], info["pos"], reader.lang)

        top = self.top = tk.Toplevel(reader.top, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Choose the parse")
        top.transient(reader.top)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(3, weight=1)
        tk.Label(top, text=form, bg=BG, fg=TEXT, font=(reader.family, 20, "bold"), anchor="w").grid(row=0, column=0, sticky="ew")
        said = f"It was read as: {self.said(*self.was[2:4])}."
        if info["parse_fixed"]:
            said += f" You chose: {self.said(*self.now)}" + (", for this word." if info["parse_fixed"] == "here" else ".")
        wrapped(top, said, fg=TEXT_DIM, font=F_UI).grid(row=1, column=0, sticky="ew", pady=(int(2 * s), int(10 * s)))
        lemma = info["lemma"] or form
        hint = f"As a form of {lemma}, it can be:" if self.rows else ("The tables of forms don't have it. Say what it is with "
                                                                      "the button below.")
        if len(self.rows) < 2 and reader.can_fix:
            hint = f"If it isn't from {lemma} at all, close this and choose its headword instead. " + hint
        self.hint = wrapped(top, hint, fg=MUTED, font=F_SMALL)
        self.hint.grid(row=2, column=0, sticky="ew", pady=(0, int(4 * s)))
        wrap = tk.Frame(top, bg=BG)
        wrap.grid(row=3, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        lb = self.list = tk.Listbox(wrap, bg=SURFACE, fg=TEXT, selectbackground=ACCENT, selectforeground=ON_ACCENT,
                                    font=ui_font(11), relief="flat", bd=0, highlightthickness=0, activestyle="none", height=7,
                                    exportselection=False)
        lb.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Scrollbar(wrap, orient="vertical", command=lb.yview)
        bar.grid(row=0, column=1, sticky="ns")
        lb.configure(yscrollcommand=bar.set)
        lb.bind("<Double-Button-1>", lambda e: self.save())
        FlatButton(top, "Another parse…", self.another, kind="ghost", font=F_SMALL, padx=int(8 * s), pady=int(4 * s)
                   ).grid(row=4, column=0, sticky="w", pady=(int(4 * s), 0))

        tk.Label(top, text="Use it", bg=BG, fg=MUTED, font=F_LABEL).grid(row=5, column=0, sticky="w", pady=(int(8 * s), 2))
        self.scope = tk.StringVar(value="everywhere" if info["parse_fixed"] == "everywhere" else "here")
        ttk.Radiobutton(top, text="Only for this word here", value="here", variable=self.scope,
                        style="TCheckbutton").grid(row=6, column=0, sticky="w")
        ttk.Radiobutton(top, text=f"Everywhere {form} was read as that", value="everywhere", variable=self.scope,
                        style="TCheckbutton").grid(row=7, column=0, sticky="w")
        self.status = tk.Label(top, bg=BG, fg=WARN, font=F_SMALL, anchor="w")
        self.status.grid(row=8, column=0, sticky="ew", pady=(int(6 * s), int(4 * s)))
        foot = tk.Frame(top, bg=BG)
        foot.grid(row=9, column=0, sticky="ew")
        if info["parse_fixed"]:
            FlatButton(foot, "Back to what it was", self.reset, kind="ghost").pack(side="left")
        FlatButton(foot, "Save", self.save, kind="primary").pack(side="right")
        FlatButton(foot, "Cancel", top.destroy, kind="ghost").pack(side="right", padx=(0, 8))
        top.bind("<Return>", lambda e: self.save())
        top.bind("<Escape>", lambda e: top.destroy())
        self._fill(self.now)
        place_center(top, int(540 * s), int(520 * s), reader.top)
        style_window(top)
        bring_forward(top, lb)

    def said(self, pos: str, feats: str) -> str:
        """A parse in words."""
        return describe_morph(pos, feats, self.reader.lang) or "nothing"

    def _fill(self, chosen: tuple[str, str]):
        """List the parses, with this one chosen if it's among them."""
        self.list.delete(0, "end")
        for row in self.rows:
            self.list.insert("end", f" {self.said(*row)}")
        said = [self.said(*row) for row in self.rows]
        if self.said(*chosen) in said:
            i = said.index(self.said(*chosen))
            self.list.selection_set(i)
            self.list.see(i)

    def another(self):
        """Say what it is, in the window that searches use for it."""
        def done(asked):
            parse = parse_asked(asked, self.reader.lang, self.info["pos"])
            if asked:
                self.rows = [r for r in self.rows if self.said(*r) != self.said(*parse)] + [parse]
                self._fill(parse)
        ParseWindow(self.app, self.top, self.reader.lang, asked_of(*self.now, self.reader.lang), done)

    def _clear(self):
        """Take back the choice there is."""
        info, store = self.info, self.app.store
        if info["parse_fixed"] == "here":
            store.set_parse_fix(info["form_key"], info["key"], None, urn=self.reader.urn, seq=info["seq"], start=info["start"])
        elif info["parse_fixed"]:
            store.set_parse_fix(info["form_key"], info["key"], None, as_was(*self.was[2:4]))

    def save(self):
        """Keep the parse chosen, for this word or everywhere, and close."""
        at = self.list.curselection()
        if not at:
            self.status.config(text="Pick a parse from the list first.")
            return
        parse, info = self.rows[at[0]], self.info
        here = self.scope.get() == "here"
        if here and info["parse_fixed"] == "everywhere":
            pass                                                # (that one stays for the other places)
        else:
            self._clear()
        everywhere = (info["form_key"], info["key"], *self.was[2:4]) in self.parsed.fixes.parses
        if here and (parse != tuple(self.was[2:4]) or everywhere):
            self.app.store.set_parse_fix(info["form_key"], info["key"], parse, urn=self.reader.urn, seq=info["seq"],
                                         start=info["start"])
        elif not here and parse != tuple(self.was[2:4]):
            self.app.store.set_parse_fix(info["form_key"], info["key"], parse, as_was(*self.was[2:4]))
        self._done()

    def reset(self):
        """Go back to the parse it had, and close."""
        self._clear()
        self._done()

    def _done(self):
        self.top.destroy()
        self.reader.fixed(self.info)
