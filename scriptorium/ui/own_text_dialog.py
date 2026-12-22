"""The window for adding a text of your own to the library, or changing one: paste it or open a file, and say what it is.
Under the box it says how the text will be divided and numbered (importing/plain.py reads it here as the importer will).
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from scriptorium.importing.plain import Plain, guess_lang, guess_verse, read_plain
from scriptorium.lang.languages import LANG_NAMES, word_re
from scriptorium.texts.own import OwnText, OwnTexts
from scriptorium.texts.passages import cite_range, with_section
from scriptorium.ui.dialogs import bring_forward, place_center, read_text_file, style_window
from scriptorium.ui.language_ui import UI
from scriptorium.ui.platform import bind_shortcut
from scriptorium.ui.theme import (BG, F_LABEL, F_SMALL, F_UI, MUTED, TEXT, TEXT_DIM, WARN, FlatButton, entry,
                                  greek_family, text_box, ui_font, ui_semibold)

WAIT = 350                      # milliseconds after the last key before the text is looked at again
KINDS = {False: ("Prose", "paragraph"), True: ("Verse", "line")}


def summary(read: Plain, lang: str) -> str:
    """What a text will be like in the library: "Prose: 12 paragraphs, 640 words, numbered 1.1–1.12 as in the text"."""
    cites = []
    for i, (cite, kind, _) in enumerate(read.passages):
        if kind in ("p", "l"):
            cites += [cite, *(with_section(cite, n) for _, n in read.sections.get(i, ()))]
    words = sum(len(word_re(lang).findall(text)) for _, kind, text in read.passages if kind in ("p", "l"))
    verse = any(kind == "l" for _, kind, _ in read.passages)
    n = len([k for _, k, _ in read.passages if k == "l"]) if verse else len(dict.fromkeys(cites))
    what = "line" if verse else "section" if read.numbered else "paragraph"
    return (f"{n:,} {what}{'s' if n != 1 else ''}, {words:,} word{'s' if words != 1 else ''}, "
            f"numbered {cite_range(cites[0], cites[-1])}" + (" as in the text." if read.numbered else "."))


class OwnTextDialog:
    """Paste a text, name it, and add it. done(the OwnText) is called once it's kept with your cards: the window that
    opened this one imports it. `text` is one of yours, to be changed."""

    def __init__(self, app, parent, langs: list[str], done, text: OwnText | None = None):
        self.app, self.langs, self.done, self.own = app, langs, done, text
        self.read: Plain | None = None
        self._after = None
        s = app.scale
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Change your text" if text else "Add your own text")
        top.transient(parent)
        top.minsize(int(560 * s), int(460 * s))
        top.columnconfigure((0, 1), weight=1, uniform="names")
        top.rowconfigure(5, weight=1)
        tk.Label(top, text=top.title(), bg=BG, fg=TEXT, font=ui_semibold(14), anchor="w").grid(
            row=0, column=0, columnspan=2, sticky="ew")
        self.about = tk.Label(
            top, bg=BG, fg=MUTED, font=F_UI, anchor="w", justify="left",
            text="Paste a text or open a file. Its words get their headwords as in any other text, so its cards, level and "
                 "grammar work too. Numbers in it are taken for its chapters, sections or lines ([1] 2 …, 1.1, 17a); if "
                 "it has none, its paragraphs or lines are numbered. A line that starts with # is a heading.")
        self.about.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, int(12 * s)))
        top.bind("<Configure>", lambda e: e.widget is top and self._fit(e.width))

        self.title, self.author = entry(top), entry(top)
        for col, name, box, had in ((0, "Title", self.title, text and text.title),
                                    (1, "Author (can be left out)", self.author, text and text.author)):
            pad = (0, int(8 * s)) if col == 0 else (int(8 * s), 0)
            tk.Label(top, text=name, bg=BG, fg=MUTED, font=F_LABEL).grid(row=2, column=col, sticky="w", padx=pad)
            box.configure(font=ui_font(11))
            box.grid(row=3, column=col, sticky="ew", padx=pad, pady=(4, int(12 * s)), ipady=5, ipadx=6)
            box.insert(0, had or "")

        bar = tk.Frame(top, bg=BG)
        bar.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(0, int(6 * s)))
        self.lang = tk.StringVar(top, text.lang if text else langs[0])
        self.verse = tk.BooleanVar(top, text.verse if text else False)
        self.chose = {"lang": bool(text), "verse": bool(text)}      # what you've said yourself isn't guessed any more
        if len(langs) > 1:
            for l in langs:
                ttk.Radiobutton(bar, text=LANG_NAMES[l], value=l, variable=self.lang, style="TCheckbutton",
                                command=lambda: self._chosen("lang")).pack(side="left", padx=(0, int(10 * s)))
            tk.Frame(bar, bg=BG, width=int(18 * s)).pack(side="left")
        for verse, (name, _) in KINDS.items():
            ttk.Radiobutton(bar, text=name, value=verse, variable=self.verse, style="TCheckbutton",
                            command=lambda: self._chosen("verse")).pack(side="left", padx=(0, int(10 * s)))
        FlatButton(bar, "Open a file…", self.open_file, font=F_SMALL, pady=4).pack(side="right")

        wrap = tk.Frame(top, bg=BG)
        wrap.grid(row=5, column=0, columnspan=2, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.box = text_box(wrap, 10)
        self.box.configure(font=(greek_family(app.root), 14))
        self.box.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.box.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.box.configure(yscrollcommand=sb.set)
        self.box.insert("1.0", text.text if text else "")
        self.box.edit_reset()
        self.box.edit_modified(False)
        self.box.bind("<<Modified>>", self._changed)

        self.said = tk.Label(top, bg=BG, fg=TEXT_DIM, font=F_SMALL, anchor="w", justify="left")
        self.said.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(int(8 * s), int(10 * s)))
        foot = tk.Frame(top, bg=BG)
        foot.grid(row=7, column=0, columnspan=2, sticky="e")
        FlatButton(foot, "Cancel", self.close, kind="ghost").pack(side="left", padx=(0, 8))
        FlatButton(foot, "Save" if text else "Add to the library", self.save, kind="primary").pack(side="left")
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.bind("<Escape>", lambda e: self.close())
        bind_shortcut(top, "<Control-Return>", lambda e: (self.save(), "break")[1])
        self.look()
        place_center(top, int(820 * s), int(680 * s), parent)
        style_window(top)
        bring_forward(top, self.box if text else self.title)

    def _fit(self, width: int):
        for lbl in (self.about, self.said):
            lbl.config(wraplength=max(200, width - int(46 * self.app.scale)))

    # ------------------------------------------------------------ the text
    def _changed(self, _=None):
        """The text was changed: look at it once you've stopped for a moment."""
        if not self.box.edit_modified():
            return
        self.box.edit_modified(False)
        root = self.app.root                    # (not the window's own timer: it can be closed before it goes off)
        if self._after:
            root.after_cancel(self._after)
        self._after = root.after(WAIT, lambda: self.top.winfo_exists() and self.look())

    def _chosen(self, what: str):
        self.chose[what] = True
        self.look()

    def text(self) -> str:
        """What's in the box."""
        return self.box.get("1.0", "end-1c")

    def look(self):
        """Read the text as the importer would, and say what will come of it. The language and whether it's verse are
        guessed until you say."""
        self._after = None
        text = self.text()
        if not text.strip():
            self.read = None
            self.said.config(text="", fg=TEXT_DIM)
            return
        if not self.chose["lang"]:
            guess = guess_lang(text)
            self.lang.set(guess if guess in self.langs else self.langs[0])
        if not self.chose["verse"]:
            self.verse.set(guess_verse(text))
        lang = self.lang.get()
        self.read = read_plain(text, lang, self.verse.get())
        if self.read.passages:
            self.said.config(text=summary(self.read, lang), fg=TEXT_DIM)
        else:
            self.said.config(text=f"There are no {LANG_NAMES[lang]} words in it.", fg=WARN)

    def open_file(self):
        """Put a text file's contents in the box, in place of what's there, and its name as the title if there's none."""
        path = filedialog.askopenfilename(parent=self.top, title="Open a text file", filetypes=[
            ("Text files", "*.txt *.text *.md"), ("All files", "*.*")])
        if not path:
            return
        try:
            text = read_text_file(path)
        except (OSError, UnicodeError) as e:
            messagebox.showwarning("Open a file", f"That file can't be read as text ({e}). Save it as plain text (.txt, "
                                   "UTF-8) first.", parent=self.top)
            return
        if "\x00" in text:
            messagebox.showwarning("Open a file", "That isn't a plain text file. From Word or a PDF, save it as plain text "
                                   "(.txt, UTF-8) first, or copy the text and paste it here.", parent=self.top)
            return
        self.box.delete("1.0", "end")
        self.box.insert("1.0", text)
        self.box.see("1.0")
        if not self.title.get().strip():
            self.title.insert(0, os.path.splitext(os.path.basename(path))[0])
        self.look()

    # ------------------------------------------------------------ the end
    def save(self):
        """Keep the text with your cards, and hand it on to be imported."""
        self.look()
        lang = self.lang.get()
        if self.read is None or not self.read.passages:
            self.said.config(text=f"There are no {LANG_NAMES[lang]} words in it yet." if self.read else "Paste a text first.",
                             fg=WARN)
            self.box.focus_set()
        elif not self.title.get().strip():
            self.said.config(text="Give it a title first.", fg=WARN)
            self.title.focus_set()
        elif UI[lang].needs_dictionaries and not self.app.lexicon.available_for(lang):
            self.said.config(text=f"The {LANG_NAMES[lang]} dictionaries aren't set up yet, and the words are matched to "
                                  "headwords with them. Set them up on the Dictionaries page first.", fg=WARN)
        else:
            own = OwnTexts(self.app.store).save(lang, self.author.get(), self.title.get(), self.text(),
                                                self.verse.get(), self.own and self.own.urn)
            self.top.destroy()
            self.done(own)

    def close(self):
        """Close the window without adding anything, after asking if there's a text in it that would be lost."""
        if self.text().strip() != (self.own.text.strip() if self.own else "") and not messagebox.askyesno(
                "Your own text", "Close without saving this text?", parent=self.top):
            return
        self.top.destroy()
