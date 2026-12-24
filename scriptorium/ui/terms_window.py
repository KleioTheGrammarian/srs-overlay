"""Grammar terms in plain English (lang/terms.py): the parse of a word, whose terms explain themselves when you point at
them, and the window that lists them all, which a click on one opens."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from scriptorium.lang.languages import LANG_NAMES
from scriptorium.lang.terms import SUBJECTS, TERMS, pieces
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.ui.dialogs import bring_forward, style_window, within_screen
from scriptorium.ui.graph.send import send_button
from scriptorium.ui.platform import bind_shortcut
from scriptorium.ui.theme import (BG, F_SMALL, F_TITLE, LINE, MUTED, SURFACE, TEXT, TEXT_DIM, Flow, greek_family, ui_font,
                                  ui_semibold)

WAIT = 300              # thousandths of a second pointed at before a term is explained


class ParseLine(Flow):
    """What a word is: "verb · aorist indicative active". Point at a term to have it explained, or click it for the list
    of them all."""

    def __init__(self, app, parent, lang: str, font, **kw):
        super().__init__(parent, gap=int(4 * app.scale), **kw)
        self.app, self.lang, self.font = app, lang, font
        self.text = ""
        self.card: tk.Frame | None = None
        self._job: str | None = None
        self.bind("<Destroy>", lambda e: self._cancel())

    def say(self, text: str):
        """Show a parse, or something else in words."""
        if text == self.text:
            return
        self.hide()
        self.text = text
        before = self.winfo_children()
        self.show(*(self._word(said, term) for said, term in pieces(text)))
        for w in before:
            w.destroy()

    def _word(self, said: str, term: str) -> tk.Label:
        lbl = tk.Label(self, text=said, bg=self.cget("bg"), fg=MUTED, font=self.font, padx=0, pady=0, bd=0)
        if term:
            lbl.config(cursor="hand2")
            lbl.bind("<Enter>", lambda e: self._point(lbl, term))
            lbl.bind("<Leave>", lambda e: self.hide())
            lbl.bind("<Button-1>", lambda e: (self.hide(), TermsWindow.show(self.app, self.winfo_toplevel(), term)))
        return lbl

    def _point(self, lbl: tk.Label, term: str):
        self.hide()
        lbl.config(fg=TEXT)
        self._job = self.after(WAIT, lambda: self.explain(lbl, term))

    def _cancel(self):
        if self._job:
            self.after_cancel(self._job)
            self._job = None

    def hide(self):
        """Take the explanation away."""
        self._cancel()
        if self.card is not None:
            self.card.destroy()
            self.card = None
        for w in self.winfo_children():
            w.config(fg=MUTED)

    def explain(self, lbl: tk.Label, term: str):
        """Put up a small card about a term under it, inside the window."""
        self._job = None
        s, top = self.app.scale, self.winfo_toplevel()
        self.card = card = tk.Frame(top, bg=LINE, padx=1, pady=1)
        inner = tk.Frame(card, bg=SURFACE, padx=int(14 * s), pady=int(10 * s))
        inner.pack()
        wide = min(int(330 * s), top.winfo_width() - int(50 * s))
        family = greek_family(self.app.root)
        tk.Label(inner, text=term, bg=SURFACE, fg=TEXT, font=ui_semibold(11)).pack(anchor="w")
        tk.Label(inner, text=TERMS[term].what, bg=SURFACE, fg=TEXT_DIM, font=ui_font(10), justify="left",
                 wraplength=wide).pack(anchor="w", pady=(int(3 * s), 0))
        example = TERMS[term].examples.get(self.lang)
        if example:
            tk.Label(inner, text=example, bg=SURFACE, fg=TEXT, font=(family, 12), justify="left",
                     wraplength=wide).pack(anchor="w", pady=(int(6 * s), 0))
        card.update_idletasks()
        w, h = card.winfo_reqwidth(), card.winfo_reqheight()
        x, y = lbl.winfo_rootx() - top.winfo_rootx(), lbl.winfo_rooty() - top.winfo_rooty()
        under = y + lbl.winfo_height() + int(6 * s)
        card.place(x=max(4, min(x, top.winfo_width() - w - 8)),
                   y=under if under + h < top.winfo_height() else max(4, y - h - int(6 * s)))
        card.lift()


class TermsWindow:
    """All the terms, by subject, with the chosen one's explanation. There's one window: show()."""
    now: TermsWindow | None = None

    @classmethod
    def show(cls, app, near: tk.Misc, term: str = "") -> TermsWindow:
        """Open it, or bring it forward, at this term."""
        w = cls.now
        if w is None or w.app is not app or not w.top.winfo_exists():
            w = cls.now = cls(app, near)
        w.choose(term or next(iter(TERMS)))
        bring_forward(w.top)
        return w

    def __init__(self, app, near: tk.Misc):
        s, self.app = app.scale, app
        top = self.top = tk.Toplevel(app.root, bg=BG)
        top.title("Grammar terms")
        top.columnconfigure(1, weight=1)
        top.rowconfigure(0, weight=1)
        side = tk.Frame(top, bg=SURFACE)
        side.grid(row=0, column=0, sticky="ns")
        side.rowconfigure(0, weight=1)
        t = self.tree = ttk.Treeview(side, show="tree", selectmode="browse")
        t.column("#0", width=int(250 * s))
        t.grid(row=0, column=0, sticky="ns", padx=(int(8 * s), 0), pady=int(8 * s))
        bar = ttk.Scrollbar(side, orient="vertical", command=t.yview)
        bar.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=bar.set)
        for subject, terms in SUBJECTS.items():
            t.insert("", "end", "#" + subject, text=subject, open=True, tags=("subject",))
            for name in terms:
                t.insert("#" + subject, "end", name, text=name)
        t.tag_configure("subject", foreground=MUTED)
        t.bind("<<TreeviewSelect>>", lambda e: self._chosen())
        main = tk.Frame(top, bg=BG, padx=int(26 * s), pady=int(22 * s))
        main.grid(row=0, column=1, sticky="nsew")

        def line(font, fg, gap):
            lbl = tk.Label(main, bg=BG, fg=fg, font=font, anchor="w", justify="left")
            lbl.pack(fill="x", pady=(int(gap * s), 0))
            lbl.bind("<Configure>", lambda e: lbl.config(wraplength=max(100, e.width - 4)))
            return lbl
        self.name = line(F_TITLE, TEXT, 0)
        self.what = line(ui_font(11), TEXT, 10)
        self.examples = {lang: (line(F_SMALL, MUTED, 18), line((greek_family(app.root), 14), TEXT, 2)) for lang in LANG_NAMES}
        send_button(main, app, lambda: NODES["term"].of(self.tree.selection()[0]), font=F_SMALL, padx=0).pack(
            side="bottom", anchor="w")
        top.bind("<Escape>", lambda e: top.destroy())
        bind_shortcut(top, "<Control-w>", lambda e: top.destroy())
        w, h = within_screen(top, int(760 * s), int(520 * s))
        top.minsize(*within_screen(top, int(560 * s), int(320 * s)))
        top.geometry(f"{w}x{h}+{max(0, near.winfo_rootx() + int(60 * s))}+{max(0, near.winfo_rooty() + int(60 * s))}")
        style_window(top)

    def choose(self, term: str):
        """Show a term."""
        self.tree.selection_set(term)
        self.tree.focus(term)
        self.tree.see(term)
        self._chosen()

    def _chosen(self):
        chosen = self.tree.selection()
        if not chosen or chosen[0] not in TERMS:
            return
        term = TERMS[chosen[0]]
        self.name.config(text=chosen[0])
        self.what.config(text=term.what)
        for lang, (head, text) in self.examples.items():
            example = term.examples.get(lang, "")
            head.config(text=LANG_NAMES[lang] if example else "")
            text.config(text=example)
