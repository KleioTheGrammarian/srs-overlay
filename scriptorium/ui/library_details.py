"""The Library page's details: how much of the text you picked you know, and the words you don't."""
from __future__ import annotations

import sys
import time
import tkinter as tk
from datetime import datetime
from tkinter import ttk
from typing import TYPE_CHECKING

from scriptorium.core.look import pick
from scriptorium.core.vocab import KNOWN_FROM, LEVEL_COLORS, LEVEL_HINTS, LEVEL_NAMES, level_colors, parse_unit
from scriptorium.importing.sources import SOURCE_NAMES
from scriptorium.lang import grade
from scriptorium.lang.languages import lang_of_urn
from scriptorium.texts import own
from scriptorium.texts.finished import percent
from scriptorium.texts.library import work_names
from scriptorium.ui.library_categories import CategoryButtons
from scriptorium.ui.library_shelf import panel_width
from scriptorium.ui.theme import (ACCENT_HI, F_SMALL, F_SMALL_BOLD, F_UI, GOOD, MUTED, SURFACE, SURFACE_HI, TEXT, TEXT_DIM,
                                  FlatButton, menu, ui_semibold)

if TYPE_CHECKING:
    from scriptorium.ui.library_page import LibraryPage

BAR_COLORS = [*LEVEL_COLORS[:-1], pick("#E6E7EC", "#4A4C55")]       # Known: plain text's colour, a little quieter


def unit_label(cov, unit: str) -> tuple[str, str]:
    """(word as shown, headword) for a word in a text's coverage."""
    lemma, form, _ = cov.sample.get(unit, ("", "", ""))
    k, f = parse_unit(unit)
    if f:
        return f"{form}  ({lemma})", lemma
    return lemma or k, lemma or k


class TextDetails:
    """The panel beside the list: a text's level, its words by how well you know them, the commonest new ones."""

    def __init__(self, page: LibraryPage, f: tk.Frame):
        self.page, self.app = page, page.app
        s = self.s = page.s
        d = self.detail = tk.Frame(f, bg=SURFACE, width=int(440 * s), padx=int(18 * s), pady=int(14 * s))
        d.grid(row=3, column=1, sticky="ns", padx=(int(14 * s), 0))
        d.grid_propagate(False)
        d.columnconfigure(0, weight=1)
        d.rowconfigure(0, weight=1)
        # its buttons stay at the bottom, whatever the rest leaves room for
        bottom, d = d, tk.Frame(d, bg=SURFACE)
        d.grid(row=0, column=0, sticky="nsew")
        d.columnconfigure(0, weight=1)
        d.rowconfigure(7, weight=1)
        wl = int(400 * s)
        tf = tk.Frame(d, bg=SURFACE)
        tf.grid(row=0, column=0, sticky="ew")
        self.d_title = tk.Label(tf, bg=SURFACE, fg=TEXT, font=ui_semibold(13), anchor="w",
                                justify="left", wraplength=wl)
        self.d_title.pack(fill="x")
        self.d_level = tk.Label(tf, bg=SURFACE, fg=ACCENT_HI, font=F_SMALL_BOLD, anchor="w", justify="left",
                                wraplength=wl)
        self.d_level.pack(fill="x", pady=(2, 0))
        self.d_why = tk.Label(tf, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL, anchor="w", justify="left",
                              wraplength=wl)
        self.d_why.pack(fill="x", pady=(0, 4))
        self.d_meta = tk.Label(d, bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="w", justify="left", wraplength=wl)
        self.d_meta.grid(row=1, column=0, sticky="ew")
        done = tk.Frame(d, bg=SURFACE)
        done.grid(row=2, column=0, sticky="ew", pady=(int(6 * s), 0))
        FlatButton(done, "Finished…", self.page.mark_finished, kind="ghost", font=F_SMALL, padx=int(8 * s),
                   pady=int(3 * s)).pack(side="right")
        self.d_done = tk.Label(done, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL, anchor="w", justify="left")
        self.d_done.pack(side="left", fill="x", expand=True)
        self.d_done.bind("<Configure>", lambda e: self.d_done.config(wraplength=max(80, e.width - 4)))
        self.bar = tk.Canvas(d, height=int(16 * s), bg=SURFACE, highlightthickness=0)
        self.bar.grid(row=3, column=0, sticky="ew", pady=(int(12 * s), int(6 * s)))
        self.bar.bind("<Configure>", lambda e: self._draw_bar())
        leg = tk.Frame(d, bg=SURFACE)
        leg.grid(row=4, column=0, sticky="ew")
        self.leg, self.leg_squares = [], []
        for lvl in (4, 3, 2, 1, 0):
            row = tk.Frame(leg, bg=SURFACE)
            row.pack(fill="x")
            sq = tk.Label(row, text="■", bg=SURFACE, fg=BAR_COLORS[lvl], font=F_UI)
            sq.pack(side="left")
            self.leg_squares.append(sq)
            name = tk.Label(row, text=LEVEL_NAMES[lvl], bg=SURFACE, fg=TEXT_DIM, font=F_SMALL)
            name.pack(side="left", padx=(4, 0))
            n = tk.Label(row, bg=SURFACE, fg=TEXT, font=F_SMALL)
            n.pack(side="right")
            if LEVEL_HINTS[lvl]:
                name.bind("<Enter>", lambda e, w=name, l=lvl: w.config(text=f"{LEVEL_NAMES[l]} · {LEVEL_HINTS[l]}"))
                name.bind("<Leave>", lambda e, w=name, l=lvl: w.config(text=LEVEL_NAMES[l]))
            self.leg.append((lvl, n))
        self.d_running = tk.Label(d, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL, anchor="w", justify="left",
                                  wraplength=wl)
        self.d_running.grid(row=5, column=0, sticky="ew", pady=(8, 0))
        unk_head = tk.Label(d, text="MOST COMMON WORDS NOT IN YOUR CARDS", bg=SURFACE, fg=MUTED,
                            font=F_SMALL_BOLD, anchor="w")
        unk_head.grid(row=6, column=0, sticky="ew", pady=(int(14 * s), 4))
        uw = tk.Frame(d, bg=SURFACE)
        uw.grid(row=7, column=0, sticky="nsew")
        uw.rowconfigure(0, weight=1)
        uw.columnconfigure(0, weight=1)
        u = self.unknown = ttk.Treeview(uw, columns=("word", "gloss", "n"), show="", selectmode="none")
        u.column("word", width=int(130 * s), anchor="w")
        u.column("gloss", width=int(200 * s), anchor="w")
        u.column("n", width=int(50 * s), anchor="e", stretch=False)
        u.grid(row=0, column=0, sticky="nsew")
        usb = ttk.Scrollbar(uw, orient="vertical", command=u.yview)
        usb.grid(row=0, column=1, sticky="ns")
        u.configure(yscrollcommand=usb.set)
        btns = tk.Frame(bottom, bg=SURFACE)
        btns.grid(row=1, column=0, sticky="ew", pady=(int(12 * s), 0))
        FlatButton(btns, "Read", self.page.read, kind="primary").pack(side="left")
        FlatButton(btns, "Pre-read deck…", self.page.preread).pack(side="left", padx=(8, 0))
        self.more_btn = FlatButton(btns, "More ▾", self.more, kind="ghost", font=F_SMALL, padx=int(8 * s))
        self.more_btn.pack(side="left", padx=(4, 0))
        self._bar_levels = [0] * 5
        self.colors_changed()               # the bar's colours: yours or the usual ones
        # a category selected: its own buttons in place of the text's details
        self._text_parts = [done, self.bar, leg, self.d_running, unk_head, uw, btns]
        self.cat_btns = CategoryButtons(bottom, page)
        self.cat_btns.grid(row=1, column=0, sticky="ew", pady=(int(12 * s), 0))
        self.cat_btns.grid_remove()
        f.bind("<Configure>", self._fit, add=True)

    def _fit(self, e):
        """Be narrower in a narrow window, to leave room for the list."""
        width = panel_width(e.width, self.s)
        if width != int(self.detail.cget("width")):
            self.detail.config(width=width)
            for lbl in (self.d_title, self.d_level, self.d_why, self.d_meta, self.d_running):
                lbl.config(wraplength=width - int(40 * self.s))
            self.unknown.column("gloss", width=width - int(240 * self.s))       # the counts stay inside the panel

    def show(self, urn):
        """Show a text, or a category, or with None, nothing."""
        self.page.selected = urn
        u = self.unknown
        u.delete(*u.get_children())
        if self.page.list.cat_id(urn) is not None:
            self._show_category(urn)
            return
        if self.cat_btns.winfo_ismapped() or not self.bar.winfo_manager():
            self.cat_btns.grid_remove()
            for w in self._text_parts:
                w.grid()
        if not urn:
            self.d_title.config(text="")
            self.d_level.config(text="")
            self.d_why.config(text="")
            self.d_meta.config(text="")
            self.d_running.config(text="")
            self.d_done.config(text="")
            self._bar_levels = [0] * 5
            self._draw_bar()
            for _, n in self.leg:
                n.config(text="")
            return
        w, c = self.page.works[urn], self.page.covs.get(urn)
        self.show_finished()
        author, title = work_names(w)
        self.d_title.config(text=title)
        g = self.page.grades.get(urn)
        lvl = grade.level(g)
        if lvl:
            self.d_level.config(text=f"LEVEL {int(lvl)} OF 10 · {grade.label(lvl).upper()}")
            self.d_why.config(text=grade.explain(g))
        else:
            self.d_level.config(text="")
            self.d_why.config(text="Working out its level…" if g is None and lang_of_urn(urn) in self.page.cores else
                              ("Too short to give a level." if g is not None else ""))
        if c is None:
            self.d_meta.config(text=" · ".join(filter(None, (author, f"{w['n_tokens']:,} words"))))
            self.d_running.config(text="Counting this text's words…")
            self._bar_levels = [0] * 5
            self._draw_bar()
            for _, n in self.leg:
                n.config(text="")
            return
        src = SOURCE_NAMES.get(w["source"], w["source"])
        when = time.strftime("%d %b %Y", time.localtime(w["imported"])) if w["imported"] else ""
        lines = ((author, f"{w['n_tokens']:,} words, {c.unique:,} different", src),
                 ((w["edition"] or "").split(":")[-1], w["engine"], f"imported {when}"))
        self.d_meta.config(text="\n".join(" · ".join(filter(None, line)) for line in lines))
        self._bar_levels = list(c.unique_by_level)
        self._draw_bar()
        for lvl, n in self.leg:
            k = c.unique_by_level[lvl]
            n.config(text=f"{k:,}  ({100 * k / c.unique:.0f}%)" if c.unique else "0")
        unrec = ""
        if c.unrec:
            n_u, t_u = len(c.unrec), sum(c.unrec.values())
            one = n_u == 1
            unrec = (f"\n{n_u:,} word{'' if one else 's'} ({t_u:,} time{'' if t_u == 1 else 's'} in the text) "
                     f"{'has' if one else 'have'} a headword no dictionary has, so "
                     f"{'it isn' if one else 'they aren'}'t counted: underlined in the reader, where you "
                     "can choose the right headword.")
        self.d_running.config(
            text=f"Counting every word as you'd read it (repeats too): {c.pct(1, tokens=True):.0f}% of the "
                 f"text is words in your cards, {c.pct(KNOWN_FROM, tokens=True):.0f}% words you know." + unrec)
        lex = self.app.lexicon
        ready = lex.available_for(lang_of_urn(urn))
        for unit, n in self.app.vocab.unknown(c, limit=150):
            word, lemma = unit_label(c, unit)
            u.insert("", "end", values=(word, (lex.short(lemma) or lex.gloss(lemma)) if ready else "", n))

    def more(self):
        """The menu of what else can be done with the text."""
        m, at = menu(self.detail), self.more_btn
        m.add_command(label="Rare words…", command=self.page.rare_words)
        for says, do in self.page.of_both():
            m.add_command(label=says, command=do)
        m.add_command(label="Compare with another edition…", command=self.page.compare_editions)
        m.add_command(label="Export with parses…", command=self.page.export_text)
        if own.is_own(self.page.selected or ""):
            m.add_command(label="Change its text…", command=self.page.change_own)
        m.add_separator()
        m.add_command(label="Remove from library…", command=self.page.remove)
        m.tk_popup(at.winfo_rootx(), at.winfo_rooty() + at.winfo_height())

    def show_finished(self):
        """Say how much of the text you've finished."""
        urn = self.page.selected
        if urn not in self.page.works:
            return
        share = self.page.finished.get(urn, 0.0)
        its = list(self.app.library.part_spans(urn).values()) if 0 < share < 1 else []
        n = sum(x == 1 for x in self.app.finished.shares(self.app.library, urn, its)) if its else 0
        if share == 1:
            when = self.app.finished.when(urn, 0, sys.maxsize)
            text = f"✓ You finished it on {datetime.fromtimestamp(when):%d %b %Y}".replace(" 0", " ")
        elif share:
            text = f"You've finished {percent(share)} of it" + (f": {n} of its {len(its)} parts" if n else "")
        else:
            text = "You haven't finished any of it"
        self.d_done.config(text=text + ".", fg=GOOD if share == 1 else TEXT_DIM)

    def _show_category(self, gid):
        t = self.page.list.tree
        members = [u for u in self.page.list.below(gid) if u in self.page.works]
        summary = self.page.list.summary_of(gid) if gid != "cat:0" else self.page.list.cat_summary(members)
        self.d_title.config(text=t.set(gid, "author").strip())
        self.d_level.config(text=f"CATEGORY · {summary.upper()}")
        words = sum(self.page.works[u]["n_tokens"] or 0 for u in members)
        self.d_why.config(text=(f"{words:,} words in all." if members else "") +
                          (" Drag a text onto a category to put it there, or right-click a text. Drag a "
                           "category onto another to put it inside. Click a category to fold it; "
                           "right-click it to rename, move or delete it."))
        self.d_meta.config(text="")
        for w in self._text_parts:
            w.grid_remove()
        if self.page.list.cat_id(gid):                       # a category of yours (not "Not in a category")
            self.cat_btns.grid()
        else:
            self.cat_btns.grid_remove()

    def colors_changed(self):
        """Your reader colours (Settings) colour the bar and its legend too."""
        self.colors = [mine or usual for mine, usual in zip(level_colors(self.app.store), BAR_COLORS)]
        for sq, lvl in zip(self.leg_squares, (4, 3, 2, 1, 0)):
            sq.config(fg=self.colors[lvl])
        self._draw_bar()

    def _draw_bar(self):
        cv = self.bar
        cv.delete("all")
        w, h = cv.winfo_width(), cv.winfo_height()
        total = sum(self._bar_levels)
        if w < 4:
            return
        if not total:
            cv.create_rectangle(0, 0, w, h, fill=SURFACE_HI, width=0)
            return
        x = 0.0
        for lvl in (4, 3, 2, 1, 0):
            part = w * self._bar_levels[lvl] / total
            if part > 0:
                cv.create_rectangle(x, 0, x + part, h, fill=self.colors[lvl], width=0)
                x += part
