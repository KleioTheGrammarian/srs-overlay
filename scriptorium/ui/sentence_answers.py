"""What a sentence on the Sentences tab can be compared with: the published English translation of its place, and what
each of its words means. It's shown when you ask for it, so you can try first.

The translation is the one the translation window would show (translation_window.py). It's got in the background, and
downloaded the first time. What it has of a chapter or a section is shown, with your sentence's part of it marked
(texts/in_translation.py)."""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
import urllib.error
from collections.abc import Callable
from tkinter import ttk

from scriptorium.importing import translation_tei
from scriptorium.lang.parses import describe_morph
from scriptorium.texts import translations
from scriptorium.texts.in_translation import Finder
from scriptorium.texts.numbering import Numbering
from scriptorium.texts.passages import cite_range
from scriptorium.ui.production_page import short_gloss
from scriptorium.ui.quote_words import QuoteWords
from scriptorium.ui.theme import (BG, F_SMALL, GOLD, MUTED, SELECT_BG, TEXT, TEXT_DIM, greek_family, ui_font,
                                  ui_semibold)
from scriptorium.ui.translation_window import FOLDER, credit, picked

HEAD = ("The published translation\n", "head")
NONE_THERE = "None of the translations the app can get is of this text."


def where_in(about: float) -> str:
    """About where in a passage a place is, from 0 to 1, in words."""
    return ("near its start" if about < 0.2 else "in its first half" if about < 0.45 else "about halfway through it"
            if about < 0.6 else "in its second half" if about < 0.85 else "near its end")


def in_it(finder: Finder, entry: translations.Listed, part, cite: str, lemmas: dict,
          gloss: Callable[[str], str]) -> list[tuple[str, tuple[str, ...] | str]]:
    """What's shown of a translation for a sentence, as [(text, its tags)]: the passage that has it, with the sentence's
    own part marked. part: where the sentence is in the text, from (passage, letter) to (passage, letter)."""
    lined, numbering, ((i, a), (j, b)) = finder.lined, finder.lined.numbering, part
    passage = lined.passage(numbering.holding(i, a), numbering.holding(j, b - 1)) if numbering.places else None
    if passage is None:
        return [HEAD, (f"This translation doesn't have {cite or 'this place'}, or doesn't mark it.\n", "said")]
    blocks, match = passage
    found = finder.find(blocks, match, (i, a), lemmas, gloss)
    where, said, marked = found.where, [], []
    if where is not None:
        for k, (_, text) in enumerate(blocks):
            x = 0 if k > where.start[0] else where.start[1] if k == where.start[0] else len(text)
            y = len(text) if k < where.end[0] else where.end[1] if k == where.end[0] else 0
            marked += [(text[:x], ("p", "around")), (text[x:y], ("p", "yours")), (text[y:] + "\n", ("p", "around"))]
    if where is not None and not any(text.strip() for text, tags in marked if "around" in tags) or found.alone:
        marked = []                                     # all of it is yours
    else:
        whole = cite_range(numbering.cites[match.first], numbering.cites[match.last])
        said = [(f"This translates all of {whole}. " + (
            "The marked part is your sentence, as near as the app can tell." if marked else
            f"The app can't tell which part is your sentence. It should be {where_in(found.about)}.") + "\n", "said")]
    its = marked or [(block.text + "\n", "p") for block in blocks]
    return [HEAD, *said, *its, (credit(entry, lined.translation.about) + "\n", "credit")]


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
        t.tag_configure("around", foreground=MUTED)
        t.tag_configure("yours", background=SELECT_BG)
        t.tag_configure("said", font=F_SMALL, foreground=TEXT_DIM, spacing3=int(3 * s))
        t.tag_configure("credit", font=F_SMALL, foreground=MUTED, spacing1=int(2 * s))
        t.tag_configure("line", lmargin2=int(20 * s), spacing3=int(3 * s))
        t.tag_configure("word", font=(family, 13, "bold"))
        t.tag_configure("gloss", foreground=GOLD)
        t.tag_configure("parse", font=F_SMALL, foreground=TEXT_DIM)
        t.tag_raise("sel")
        self._finders: dict[str, Finder] = {}   # by the translation's file, for the library as it is now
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
            self._stamp, self._finders = self.app.library.stamp, {}
        if entry is None or not words.urn:              # (its text is no longer in the library)
            self._fill([("The published translation\n", "head"), (NONE_THERE + "\n", "said")] if entry is None else [])
            return
        folder, finder = os.path.join(self.app.dir, FOLDER), self._finders.get(entry.file)
        if finder is None:
            there = translation_tei.kept(entry, folder)
            self._fill([HEAD, ("Opening it…\n" if there else
                               "Downloading it. It's kept, so this is only the first time…\n", "said")])
        asked = (self._asked, entry, folder, finder, words.lang, words.passages, words.sections, words.part,
                 words.quote.cite, self.app.library.lemmas())
        threading.Thread(target=self._get, args=asked, daemon=True, name="sentence translation").start()
        self._poll(self._asked)

    def _get(self, asked: int, entry: translations.Listed, folder: str, finder: Finder | None, lang: str, passages,
             sections, part, cite: str, lemmas: dict):
        """In the background: download it if need be, read it, line it up, and find the sentence in it."""
        try:
            if finder is None:
                translation = translation_tei.get(entry, folder)
                finder = Finder(translations.Lined(Numbering(passages, sections), translation, entry.levels,
                                                   entry.numbers), lang)
            its = self.app.lexicon.part(lang).reopened()        # (a database is for the thread that opened it)
            try:
                self._results.put((asked, entry, finder, in_it(finder, entry, part, cite, lemmas, its.gloss)))
            finally:
                if its.db is not None:
                    its.db.close()
        except Exception as e:  # noqa: BLE001  (no network, or a file that can't be read: it's said in the box)
            why = e.reason if isinstance(e, urllib.error.URLError) and not isinstance(e, urllib.error.HTTPError) else e
            self._results.put((asked, entry, finder, [HEAD, (f"Couldn't get the translation: {why}\n", "said")]))

    def _poll(self, asked: int):
        """Show what was asked for once it's there."""
        if not self.frame.winfo_exists():
            return
        while not self._results.empty():
            its, entry, finder, published = self._results.get()
            if finder is not None:
                self._finders[entry.file] = finder
            if its == self._asked:
                self._fill(published)
                self.app.root.after_idle(self._go_to_yours)
                return
        if asked == self._asked:
            self.app.root.after(30, lambda: self._poll(asked))

    def _go_to_yours(self):
        """In a long passage, scroll to the part that's your sentence."""
        if not self.frame.winfo_exists():
            return
        t = self.text
        t.update_idletasks()
        its = t.tag_ranges("yours")
        if its and not (t.bbox(its[0]) and t.bbox(f"{its[-1]} - 1c")):
            t.yview(f"{its[0]} - 1 displaylines")

    def _fill(self, published: list[tuple[str, tuple[str, ...] | str]]):
        """Put in the translation, or what's said about it, and under it the words of the sentence."""
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        for text, tags in published:
            t.insert("end", text, tags)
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
