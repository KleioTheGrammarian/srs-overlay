"""What a sentence on the Sentences tab can be compared with: the published English translation of its place, and what
each of its words means. It's shown when you ask for it, so you can try first.

The translation is the one the translation window would show (translation_window.py). It's got in the background, and
downloaded the first time."""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
import urllib.error
from tkinter import ttk

from scriptorium.importing import translation_tei
from scriptorium.lang.parses import describe_morph
from scriptorium.texts import translations
from scriptorium.texts.numbering import Numbering
from scriptorium.texts.passages import cite_range
from scriptorium.ui.production_page import short_gloss
from scriptorium.ui.quote_words import QuoteWords
from scriptorium.ui.theme import (BG, F_SMALL, GOLD, MUTED, TEXT, TEXT_DIM, greek_family, ui_font, ui_semibold)
from scriptorium.ui.translation_window import FOLDER, credit, picked

NONE_THERE = "None of the translations the app can get is of this text."


def where_in(about: float) -> str:
    """About where in a passage a place is, from 0 to 1, in words."""
    return ("near its start" if about < 0.2 else "in its first half" if about < 0.45 else "about halfway through it"
            if about < 0.6 else "in its second half" if about < 0.85 else "near its end")


class SentenceAnswers:
    """The box they're shown in. show() fills it for a sentence, and clear() empties it."""

    def __init__(self, app, parent: tk.Misc):
        self.app = app
        s = self.s = app.scale
        self.frame = tk.Frame(parent, bg=BG)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(0, weight=1)
        family = greek_family(app.root)
        t = self.text = tk.Text(self.frame, wrap="word", bg=BG, fg=TEXT, relief="flat", bd=0, width=10, height=4, padx=2,
                                pady=int(6 * s), highlightthickness=0, insertwidth=0, cursor="arrow", state="disabled",
                                font=ui_font(11), spacing2=int(2 * s))
        t.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Scrollbar(self.frame, orient="vertical", command=t.yview)
        bar.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=bar.set)
        t.tag_configure("head", font=ui_semibold(10), foreground=MUTED, spacing1=int(8 * s), spacing3=int(3 * s))
        t.tag_configure("p", font=(family, 13), spacing3=int(4 * s))
        t.tag_configure("said", font=F_SMALL, foreground=TEXT_DIM, spacing3=int(3 * s))
        t.tag_configure("credit", font=F_SMALL, foreground=MUTED, spacing1=int(2 * s))
        t.tag_configure("line", lmargin2=int(20 * s), spacing3=int(3 * s))
        t.tag_configure("word", font=(family, 13, "bold"))
        t.tag_configure("gloss", foreground=GOLD)
        t.tag_configure("parse", font=F_SMALL, foreground=TEXT_DIM)
        t.tag_raise("sel")
        self._lined: dict[str, translations.Lined] = {}     # by the translation's file, for the library as it is now
        self._stamp = 0
        self._results: queue.Queue = queue.Queue()
        self._asked = 0                         # which sentence is wanted: the answers for earlier ones are dropped
        self.words: QuoteWords | None = None
        self.said = ""                          # in place of the translation

    def color(self, bg: str):
        """Have this background, that of what it's in."""
        for w in (self.frame, self.text):
            w.config(bg=bg)

    def clear(self):
        """Show nothing."""
        self._asked += 1
        self.words = None
        self._fill([])

    def show(self, words: QuoteWords):
        """Show what there is for the sentence these are the words of."""
        self._asked += 1
        self.words = words
        entries = translations.shared().of(words.quote.urn)
        file = picked(self.app.store).get(words.quote.urn)
        entry = next((e for e in entries if e.file == file), entries[0] if entries else None)
        if self._stamp != self.app.library.stamp:
            self._stamp, self._lined = self.app.library.stamp, {}
        if entry is None or not words.urn:              # (its text is no longer in the library)
            self._fill([("The published translation\n", "head"), (NONE_THERE + "\n", "said")] if entry is None else [])
            return
        if entry.file in self._lined:
            self._translated(entry, self._lined[entry.file])
            return
        folder = os.path.join(self.app.dir, FOLDER)
        there = translation_tei.kept(entry, folder)
        self._fill([("The published translation\n", "head"),
                    ("Opening it…\n" if there else "Downloading it. It's kept, so this is only the first time…\n", "said")])
        threading.Thread(target=self._get, args=(self._asked, entry, folder, words.passages, words.sections), daemon=True,
                         name="sentence translation").start()
        self._poll(self._asked)

    def _get(self, asked: int, entry: translations.Listed, folder: str, passages, sections):
        """In the background: download it if need be, read it, and line it up."""
        try:
            translation = translation_tei.get(entry, folder)
            lined = translations.Lined(Numbering(passages, sections), translation, entry.levels, entry.numbers)
            self._results.put((asked, entry, lined, ""))
        except Exception as e:  # noqa: BLE001  (no network, or a file that can't be read: it's said in the box)
            why = e.reason if isinstance(e, urllib.error.URLError) and not isinstance(e, urllib.error.HTTPError) else e
            self._results.put((asked, entry, None, f"Couldn't get the translation: {why}"))

    def _poll(self, asked: int):
        """Show what was asked for once it's there."""
        if not self.frame.winfo_exists():
            return
        while not self._results.empty():
            its, entry, lined, error = self._results.get()
            if lined is not None:
                self._lined[entry.file] = lined
            if its == self._asked:
                if lined is None:
                    self._fill([("The published translation\n", "head"), (error + "\n", "said")])
                else:
                    self._translated(entry, lined)
                return
        if asked == self._asked:
            self.app.root.after(60, lambda: self._poll(asked))

    def _translated(self, entry: translations.Listed, lined: translations.Lined):
        """Show the translation's passage for the sentence."""
        numbering, ((i, a), (j, b)) = lined.numbering, self.words.part
        found = lined.passage(numbering.holding(i, a), numbering.holding(j, b - 1)) if numbering.places else None
        head = ("The published translation\n", "head")
        if found is None:
            self._fill([head, (f"This translation doesn't have {self.words.quote.cite or 'this place'}, or doesn't mark "
                               "it.\n", "said")])
            return
        blocks, m = found
        cites, whole = numbering.cites, []
        first, last = numbering.holding(i, a), numbering.holding(j, b - 1)
        if (m.first, m.last) != (first, last):
            whole = [(f"This translates {cite_range(cites[m.first], cites[m.last])} and isn't divided more finely: your "
                      f"sentence is {where_in(m.about)}.\n", "said")]
        text = [(block.text + "\n", "p") for block in blocks]
        self._fill([head, *whole, *text, (credit(entry, lined.translation.about) + "\n", "credit")])

    def _fill(self, published: list[tuple[str, str]]):
        """Put in the translation, or what's said about it, and under it the words of the sentence."""
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        for text, tag in published:
            t.insert("end", text, (tag,))
        if self.words is not None:
            t.insert("end", "Word by word\n", ("head",))
            for _, _, info in self.words.spans:
                if info["kind"] != "skip":
                    self._word(info)
        t.configure(state="disabled")

    def _word(self, info: dict):
        t, lemma = self.text, info["lemma"] or info["form"]
        parse = describe_morph(info["pos"], info["feats"], self.words.lang) if info["pos"] not in ("", "X") else ""
        gloss = self.words.about_name(info) if info["kind"] == "name" else short_gloss(self.words.lex.gloss(lemma), 60)
        t.insert("end", info["form"], ("line", "word"))
        if gloss:
            t.insert("end", "  " + gloss, ("line", "gloss"))
        rest = " · ".join(filter(None, ("" if lemma == info["form"] else f"from {lemma}", parse)))
        t.insert("end", ("   " + rest if rest else "") + "\n", ("line", "parse"))
