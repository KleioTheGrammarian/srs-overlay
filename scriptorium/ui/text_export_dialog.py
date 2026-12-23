"""Export… in a text's details in the Library: the text, or a part of it, with every word's headword and parse, as a file for
other programs (texts/export.py)."""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from scriptorium.importing.sources import SOURCE_NAMES
from scriptorium.lang.languages import LANGUAGES, lang_of_urn
from scriptorium.texts import export
from scriptorium.texts.library import work_names
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.theme import BG, F_LABEL, F_SMALL, F_UI, MUTED, TEXT_DIM, FlatButton

WHOLE = "all of it"


class TextExportDialog:
    """The window for one text. `done` is set when a file has been written, or couldn't be."""

    def __init__(self, app, urn: str, parent):
        self.app, self.urn, self.parent, self.lang = app, urn, parent, lang_of_urn(urn)
        self.work, s = app.library.work(urn), app.scale
        self.title = work_names(self.work)[1]
        self.stop, self.done = threading.Event(), threading.Event()
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(24 * s), pady=int(20 * s))
        top.title("Export a text with its parses")
        top.transient(parent)
        top.resizable(False, False)
        top.protocol("WM_DELETE_WINDOW", self.close)

        def label(text: str, above: int = 0):
            tk.Label(top, text=text, bg=BG, fg=MUTED, font=F_LABEL).pack(anchor="w", pady=(int(above * s), int(4 * s)))
        label("What")
        self.spans = app.library.part_spans(urn)
        what = tk.Frame(top, bg=BG)
        what.pack(anchor="w")
        tk.Label(what, text=self.title, bg=BG, fg=TEXT_DIM, font=F_UI, justify="left", wraplength=int(300 * s)).pack(side="left")
        self.part = tk.StringVar(top, WHOLE)
        if self.spans:
            ttk.Combobox(what, textvariable=self.part, values=[WHOLE, *self.spans], state="readonly", width=10, font=F_UI
                         ).pack(side="left", padx=(int(10 * s), 0))
        label("As", 12)
        self.ending = tk.StringVar(top, ".xlsx")
        for ending, (name, what_for) in export.FORMATS.items():
            ttk.Radiobutton(top, text=f"{name} ({ending}), {what_for}", variable=self.ending, value=ending, style="TCheckbutton"
                            ).pack(anchor="w", pady=int(3 * s))
        self.note = tk.Label(top, text="Every word with its place, headword and parse, as the reader shows them, your "
                             "corrections too. A program read them, so check what you rely on.", bg=BG, fg=TEXT_DIM, font=F_SMALL,
                             justify="left", wraplength=int(400 * s))
        self.note.pack(anchor="w", pady=(int(12 * s), int(16 * s)))
        bar = tk.Frame(top, bg=BG)
        bar.pack(fill="x")
        self.save_btn = FlatButton(bar, "Save as…", self.save, kind="primary")
        self.save_btn.pack(side="right")
        FlatButton(bar, "Cancel", self.close, kind="ghost").pack(side="right", padx=(0, int(8 * s)))
        top.bind("<Return>", lambda e: self.save())
        top.bind("<Escape>", lambda e: self.close())
        top.update_idletasks()
        place_center(top, top.winfo_reqwidth(), top.winfo_reqheight(), parent)
        style_window(top)
        bring_forward(top)

    def file_name(self) -> str:
        """What to call the file: the text's English name, and the part's."""
        part = "" if self.part.get() == WHOLE else f" {self.part.get()}"
        name = "".join(c for c in f"{self.work['title'] or self.title}{part}" if c.isalnum() or c in " -,()'")
        return (name.strip() or "Text") + self.ending.get()

    def meanings(self) -> dict[str, str]:
        """{a headword of the text: its short meaning}. Read now, as the dictionaries can't be read in the background."""
        lex, lib = self.app.lexicon, self.app.library
        if not lex.available_for(self.lang):
            return {}
        its = {lib.lemmas()[row[0]][0] for row in lib.work_forms(self.urn) if row[0] in lib.lemmas()}
        fixes = self.app.vocab.parsed(self.lang).fixes
        its |= {lemma for given in (fixes.heads, fixes.heads_here) for lemma, _ in given.values()}
        return {lemma: lex.short(lemma) or "" for lemma in its}

    def save(self):
        """Ask where, and write it in the background."""
        if self.save_btn.cget("text") != "Save as…":
            return
        ending = self.ending.get()
        path = filedialog.asksaveasfilename(parent=self.top, title="Export a text with its parses", initialfile=self.file_name(),
                                            defaultextension=ending, filetypes=[(export.FORMATS[ending][0], f"*{ending}")])
        if not path:
            return
        self.save_btn.config(text="Saving…")
        self.top.update_idletasks()
        w, meanings, q = self.work, self.meanings(), queue.Queue()
        about = export.About(self.urn, w["author"] or "", w["title"] or "", (w["edition"] or "").rpartition(":")[2],
                             SOURCE_NAMES.get(w["source"], w["source"] or ""), _reader(w["engine"] or "", self.lang))
        its = export.sentences(self.app.library.path, self.urn, self.app.vocab.parsed(self.lang),
                               self.spans.get(self.part.get()), self.stop)

        def write():
            try:
                export.write(path, ending, its, self.lang, about, lambda lemma: meanings.get(lemma, ""), self.stop)
                q.put(None)
            except Exception as e:  # noqa: BLE001 — told in the window, not lost
                q.put(e)
        threading.Thread(target=write, name="text export", daemon=True).start()
        self.top.after(50, lambda: self._poll(q, path))

    def _poll(self, q: queue.Queue, path: str):
        if self.stop.is_set():
            return
        try:
            error = q.get_nowait()
        except queue.Empty:
            self.top.after(50, lambda: self._poll(q, path))
            return
        self.done.set()
        if error is not None:
            self.save_btn.config(text="Save as…")
            messagebox.showerror("Export a text", f"It couldn't be saved there.\n\n{error}", parent=self.top)
            return
        self.close()
        messagebox.showinfo("Export a text", f"{self.title} is saved in {os.path.basename(path)}.", parent=self.parent)

    def close(self):
        """Close it. What's being written stops there."""
        self.stop.set()
        self.top.destroy()


def _reader(engine: str, lang: str) -> str:
    """What read a text's words, by its own name."""
    model = LANGUAGES[lang].model
    return model.name if engine == model.engine else {"lookup": "a table of forms", "whitaker": "Whitaker's Words"}.get(engine, engine)
