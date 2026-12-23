"""Export… on the Saved Quotes tab: which quotes, and as what kind of file (texts/quote_export.py)."""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from scriptorium.texts import quote_export
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.theme import BG, F_LABEL, F_SMALL, MUTED, TEXT_DIM, FlatButton


class QuoteExportDialog:
    """`tab` is the QuotesTab."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app
        s, parent = self.app.scale, tab.mgr.top
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(24 * s), pady=int(20 * s))
        top.title("Export quotes")
        top.transient(parent)
        top.resizable(False, False)
        self.which = tk.StringVar(top)
        self.ending = tk.StringVar(top, ".html")
        self._heading("Which")
        self.choices = self._choices()
        for name, said in self.choices.items():
            self._radio(said, self.which, name)
        self.which.set(next(iter(self.choices)))
        self._heading("As", int(12 * s))
        for ending, (name, _) in quote_export.FORMATS.items():
            self._radio(f"{name} ({ending})", self.ending, ending)
        tk.Label(top, text="Each quote has its author, text and place, and the editions are listed at the end, where they're "
                 "known. In BibTeX each text is an entry, with its quotes as notes.", bg=BG, fg=TEXT_DIM, font=F_SMALL,
                 justify="left", wraplength=int(380 * s)).pack(anchor="w", pady=(int(12 * s), int(16 * s)))
        bar = tk.Frame(top, bg=BG)
        bar.pack(fill="x")
        FlatButton(bar, "Save as…", self.save, kind="primary").pack(side="right")
        FlatButton(bar, "Cancel", top.destroy, kind="ghost").pack(side="right", padx=(0, int(8 * s)))
        top.bind("<Return>", lambda e: self.save())
        top.bind("<Escape>", lambda e: top.destroy())
        top.update_idletasks()
        place_center(top, top.winfo_reqwidth(), top.winfo_reqheight(), parent)
        style_window(top)
        bring_forward(top)

    def _heading(self, text: str, above: int = 0):
        tk.Label(self.top, text=text, bg=BG, fg=MUTED, font=F_LABEL).pack(anchor="w", pady=(above, int(4 * self.app.scale)))

    def _radio(self, text: str, variable: tk.StringVar, value: str):
        ttk.Radiobutton(self.top, text=text, variable=variable, value=value, style="TCheckbutton"
                        ).pack(anchor="w", pady=int(3 * self.app.scale))

    def _choices(self) -> dict[str, str]:
        """What there is to choose from: {"quote:3", "cat:4" or "": what it says}."""
        tab = self.tab
        chosen, n = tab.selected, len(tab.shown)
        left = "that your search and filters leave"
        out = {"": f"The {n if n > 1 else 'one'} {left}" if tab.narrowed() else f"All {n}" if n > 1 else "The only one"}
        if chosen in tab.shown:
            out[chosen] = f"The one chosen: {tab.shown[chosen].source} {tab.shown[chosen].cite}".rstrip()
        elif chosen and tab.list.cat_id(chosen) is not None:
            inside = sum(len(quotes) for _, quotes in quote_export.grouped(self.app.quotes, tab.shown, chosen))
            if inside:
                out[chosen] = f"Those in {tab.list.tree.set(chosen, tab.list.NAME).strip()} ({inside})"
        return out

    def groups(self) -> quote_export.Groups:
        """The quotes to export."""
        which, shown = self.which.get(), self.tab.shown
        if which in shown:
            return [("", [shown[which]])]
        return quote_export.grouped(self.app.quotes, shown, which)

    def save(self):
        """Ask where, and write it."""
        ending = self.ending.get()
        path = filedialog.asksaveasfilename(parent=self.top, title="Export quotes", initialfile=f"Quotes{ending}",
                                            defaultextension=ending,
                                            filetypes=[(quote_export.FORMATS[ending][0], f"*{ending}")])
        if not path:
            return
        groups = self.groups()
        editions = {w["urn"]: w["edition"] or "" for w in self.app.library.works()}
        cited = quote_export.sources((q for _, quotes in groups for q in quotes), editions.get)
        try:
            quote_export.write(path, groups, cited, ending)
        except OSError as e:
            messagebox.showerror("Export quotes", f"It couldn't be saved there.\n\n{e}", parent=self.top)
            return
        n = sum(len(quotes) for _, quotes in groups)
        self.top.destroy()
        messagebox.showinfo("Export quotes", f"{n} quote{'' if n == 1 else 's'} saved in {os.path.basename(path)}.",
                            parent=self.tab.mgr.top)
