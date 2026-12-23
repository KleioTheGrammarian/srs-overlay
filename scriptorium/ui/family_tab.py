"""The side panel's Family tab: what a word comes from, what's made from it, the words it belongs with, and its English
relatives. texts/families.py knows them; this only shows them."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from scriptorium.core.vocab import lemma_unit
from scriptorium.lang.languages import lang_of, match_key
from scriptorium.texts.families import PREFIXES, Family, families
from scriptorium.ui.theme import (ACCENT, ACCENT_HI, MUTED, ON_ACCENT, SURFACE, TEXT, TEXT_DIM, ui_font, ui_semibold)

if TYPE_CHECKING:
    from scriptorium.ui.word_panel import WordPanel

SHOWN = 8               # words of a list shown before "all of them"
MEANING = 64            # letters of a word's meaning
AKIN = "akin: "         # in the English words: what follows doesn't come from the word


class FamilyTab:
    """The Family tab of a WordPanel, `panel`. Each word opens its entry, and the dot before it has the colour of
    how well you know it."""

    def __init__(self, panel: WordPanel, parent: tk.Widget):
        self.panel, s = panel, panel.s
        self.word = ""
        self.found: Family | None = None
        self.whole: set[str] = set()                # the lists shown to their end, by their titles
        self.links: dict[str, str] = {}             # {a tag of the text: the word it opens}
        f = self.frame = tk.Frame(parent, bg=SURFACE, padx=int(8 * s))
        f.rowconfigure(0, weight=1)
        f.columnconfigure(0, weight=1)
        t = self.t = tk.Text(f, wrap="word", bg=SURFACE, fg=TEXT_DIM, relief="flat", bd=0, padx=int(10 * s), pady=int(10 * s),
                             highlightthickness=0, font=ui_font(10), cursor="arrow", insertwidth=0, selectbackground=ACCENT,
                             selectforeground=ON_ACCENT, spacing3=int(3 * s))
        t.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Scrollbar(f, orient="vertical", command=t.yview)
        bar.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=bar.set)
        t.tag_configure("title", font=ui_semibold(10), foreground=MUTED, spacing1=int(12 * s), spacing3=int(4 * s))
        t.tag_configure("first", spacing1=0)
        t.tag_configure("line", lmargin1=int(6 * s), lmargin2=int(24 * s))
        t.tag_configure("old", font=(panel.family, 12), foreground=TEXT)
        t.tag_configure("link", foreground=ACCENT_HI)
        t.tag_configure("english", font=ui_font(11), foreground=TEXT)
        t.tag_configure("dim", foreground=MUTED)
        for tag in ("link", "all"):
            t.tag_bind(tag, "<Enter>", lambda e: t.config(cursor="hand2"))
            t.tag_bind(tag, "<Leave>", lambda e: t.config(cursor="arrow"))
        t.tag_bind("link", "<ButtonRelease-1>", self._open)
        t.tag_raise("sel")
        t.configure(state="disabled")

    def show(self, word: str):
        """The family of a headword ("": of none)."""
        if word != self.word:
            self.whole.clear()
        self.word = word
        self.found = families(lang_of(word)).of(word) if word else None
        self._fill()
        self.t.yview_moveto(0)

    def _fill(self):
        t, found = self.t, self.found
        t.configure(state="normal")
        t.delete("1.0", "end")
        for tag in self.links:
            t.tag_delete(tag)
        self.links.clear()
        if found is None:
            t.insert("end", "Click a word to see its relatives here.")
        elif not found:
            t.insert("end", f"The dictionaries don't say where {self.word} comes from, or what comes from it.")
        else:
            self._english(found)
            self._origins(found)
            self._words("Made from it", found.made)
            self._words("Of the same root", found.akin)
            for top, words in found.others:
                self._words(f"Others that go back to {top}", words)
        t.configure(state="disabled")

    def _title(self, text: str):
        self.t.insert("end", text + "\n", ("title", "first") if self.t.index("end-1c") == "1.0" else ("title",))

    def _english(self, found: Family):
        """The English words, those of the word itself first. The same one isn't said twice."""
        if not found.english:
            return
        self._title("English relatives")
        said: set[str] = set()
        for word, text in found.english:
            from_it, _, only_akin = text.partition(AKIN)
            its = [e for e in from_it.strip("; ").split(", ") if e and e not in said]
            said.update(its)
            if not its and not only_akin:
                continue
            self.t.insert("end", "", ("line",))
            if match_key(word) != match_key(self.word):
                self.t.insert("end", "from ", ("line", "dim"))
                self._link(word)
                self.t.insert("end", "  ", ("line",))
            self.t.insert("end", ", ".join(its), ("line", "english"))
            if only_akin:
                self.t.insert("end", ("; " if its else "") + "akin to ", ("line", "dim"))
                self.t.insert("end", only_akin, ("line", "english"))
            self.t.insert("end", "\n", ("line",))

    def _origins(self, found: Family):
        """What it comes from, a line for each part, and what that comes from in its turn."""
        akin = [o for o in found.origins if o.kind == "akin"]
        parts = [o for o in found.origins if o.kind != "akin"]
        if parts:
            self._title("Comes from")
        for o in parts:
            if o.kind == "prefix":
                self.t.insert("end", o.word, ("line", "old"))
                self.t.insert("end", f"  {PREFIXES.get(o.word, '')}\n", ("line",))
            else:
                self._word(o.word)
        for word in found.further:
            self._word(word, "which is from ")
        if akin:
            self._title("Of the same root" if not found.akin else "Akin to")
            for o in akin:
                self._word(o.word)

    def _words(self, title: str, words: tuple[str, ...]):
        """A list of words with their meanings, the commonest first."""
        if not words:
            return
        self._title(title)
        shown = words if title in self.whole or len(words) <= SHOWN + 1 else words[:SHOWN]
        for word in shown:
            self._word(word)
        if len(shown) < len(words):
            tag = f"all{len(self.links)}"
            self.links[tag] = ""
            self.t.insert("end", f"All {len(words)}…\n", ("line", "link", "all", tag))
            self.t.tag_bind(tag, "<ButtonRelease-1>", lambda e, what=title: self._show_all(what))

    def _show_all(self, title: str):
        self.whole.add(title)
        top = self.t.yview()[0]
        self._fill()
        self.t.update_idletasks()
        self.t.yview_moveto(top)

    def _word(self, word: str, before: str = ""):
        """A line with a word, a dot in the colour of how well you know it, and what it means."""
        panel = self.panel
        level = panel.vocab.level(lemma_unit(match_key(word)))
        self.t.tag_configure(f"dot{level}", foreground=panel.r.level_colors[level] or TEXT, font=ui_font(8))
        self.t.insert("end", "● ", ("line", f"dot{level}"))
        if before:
            self.t.insert("end", before, ("line", "dim"))
        self._link(word)
        self.t.insert("end", f"  {short(panel.lex.gloss(word))}\n", ("line",))

    def _link(self, word: str):
        tag = f"w{len(self.links)}"
        self.links[tag] = word
        self.t.insert("end", word, ("line", "old", "link", tag))

    def _open(self, e):
        """Look up the word that was clicked."""
        for tag in self.t.tag_names(f"@{e.x},{e.y}"):
            if self.links.get(tag) and not self.t.tag_ranges("sel"):
                self.panel.lookup(self.links[tag])
                return


def short(meaning: str) -> str:
    """A meaning in at most MEANING letters."""
    if len(meaning) <= MEANING:
        return meaning
    cut = max(meaning.rfind(mark, 0, MEANING) for mark in (";", ",", " "))
    return meaning[:cut if cut > MEANING // 2 else MEANING].rstrip(" ,;:(") + "…"
