"""The reader's dialogs: adding a word to your cards, choosing its headword, the words of the pages ahead."""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from scriptorium.lang.greek import nfc
from scriptorium.lang.languages import lang_of, match_key
from scriptorium.lang.lemmafix import MORPH_POS
from scriptorium.lang.parses import describe_morph
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.platform import bind_shortcut
from scriptorium.ui.theme import (ACCENT, BG, F_LABEL, F_SMALL, F_UI, MUTED, SURFACE, TEXT, TEXT_DIM, WARN, FlatButton,
                                  entry, text_box, ui_font, ui_semibold)

if TYPE_CHECKING:
    from scriptorium.ui.text_words import TextWords


class AddWordDialog:
    """Add a word from the reader to the cards. The back starts with a short
    gloss, then the form you met with its parse, then the sentence."""

    def __init__(self, reader: TextWords, info: dict):
        self.reader, self.info = reader, info
        app = self.app = reader.app
        s = app.scale
        vocab = reader.vocab
        front, gloss = vocab.card_text(info["unit"], info["lemma"], info["pos"], info["form"], info["feats"])
        sent, cite = reader.context(info)
        lines = [gloss or "(no short definition: see the dictionary)"]
        extra = []
        parse = describe_morph(info["pos"], info["feats"], reader.lang) if info["feats"] else ""
        if match_key(info["form"]) != match_key(info["lemma"] or "") and parse:
            extra.append(f"{info['form']}: {parse.split(' · ', 1)[-1]}")
        if sent:
            extra.append(f"“{sent}” ({cite})")
        back = "\n".join(lines + ([""] + extra if extra else []))

        top = self.top = tk.Toplevel(reader.top, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Add to cards")
        top.transient(reader.top)
        top.columnconfigure(0, weight=1)
        tk.Label(top, text="Deck", bg=BG, fg=MUTED, font=F_LABEL).grid(row=0, column=0, sticky="w")
        default = app.store.setting("reading_deck") or f"Reading::{reader.work['title']}"
        decks = app.store.decks()
        self.deck = ttk.Combobox(top, values=([default] if default not in decks else []) + decks,
                                 font=ui_font(11))
        self.deck.set(default)
        self.deck.grid(row=1, column=0, sticky="ew", pady=(4, 14))
        tk.Label(top, text="Front", bg=BG, fg=MUTED, font=F_LABEL).grid(row=2, column=0, sticky="w")
        self.front = text_box(top, 2)
        self.front.configure(font=(reader.family, 14))
        self.front.grid(row=3, column=0, sticky="ew", pady=(4, 14))
        self.front.insert("1.0", front)
        tk.Label(top, text="Back", bg=BG, fg=MUTED, font=F_LABEL).grid(row=4, column=0, sticky="w")
        self.back = text_box(top, 8)
        self.back.configure(font=(reader.family, 12))
        self.back.grid(row=5, column=0, sticky="nsew", pady=(4, 6))
        self.back.insert("1.0", back)
        top.rowconfigure(5, weight=1)
        self.status = tk.Label(top, text="Edit anything before saving · Ctrl+Enter saves", bg=BG, fg=MUTED,
                               font=F_SMALL)
        self.status.grid(row=6, column=0, sticky="w", pady=(0, 10))
        bar = tk.Frame(top, bg=BG)
        bar.grid(row=7, column=0, sticky="e")
        FlatButton(bar, "Cancel", top.destroy, kind="ghost").pack(side="left", padx=(0, 8))
        FlatButton(bar, "Add card", self.save, kind="primary").pack(side="left")
        bind_shortcut(top, "<Control-Return>", lambda e: (self.save(), "break")[1])
        top.bind("<Escape>", lambda e: top.destroy())
        place_center(top, int(560 * s), int(520 * s), reader.top)
        style_window(top)
        bring_forward(top, self.back)

    def save(self):
        """Add the card and close. Its deck is the one offered next time."""
        front = self.front.get("1.0", "end").strip()
        back = self.back.get("1.0", "end").strip()
        deck = self.deck.get().strip() or "Default"
        if not front or not back:
            self.status.config(text="Both sides need some text.", fg=WARN)
            return
        self.app.store.add(front, back, deck, word=self.info["unit"])
        self.app.store.set_setting("reading_deck", deck)
        self.top.destroy()
        self.app.changed()
        self.reader.cards_changed()


class FixHeadwordDialog:
    """Choose the headword of a word the lemmatizer got wrong (or couldn't
    place): from what Morpheus (Whitaker's Words for Latin) says the form can be,
    or from the dictionary.
    The choice applies wherever the lemmatizer read this form the same way,
    or to just this one word."""

    def __init__(self, reader: TextWords, info: dict):
        self.reader, self.info = reader, info
        app = self.app = reader.app
        lex = self.lex = reader.lex
        s = app.scale
        fam = reader.family
        form, orig = info["form"], info["orig_lemma"] or info["form"]
        self.cands = lex.candidates(form)               # [(lemma, pos, gloss)]
        self.rows: list[tuple[str, str, str]] = []
        self.choice: tuple[str, str] | None = None

        top = self.top = tk.Toplevel(reader.top, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Choose the headword")
        top.transient(reader.top)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(4, weight=1)
        tk.Label(top, text=form, bg=BG, fg=TEXT, font=(fam, 20, "bold"), anchor="w").grid(
            row=0, column=0, sticky="ew")
        if info["orig_pos"] == "X" or not lex.known(orig):
            said = f"The lemmatizer read it as {orig}, which no dictionary has."
        else:
            said = f"The lemmatizer read it as {orig}."
        if info["fixed"]:
            said += f" You chose {info['lemma']}" + (" for this word." if info["fixed"] == "here" else ".")
        tk.Label(top, text=said, bg=BG, fg=TEXT_DIM, font=F_UI, anchor="w", justify="left",
                 wraplength=int(520 * s)).grid(row=1, column=0, sticky="ew", pady=(2, 12))

        bar = tk.Frame(top, bg=BG)
        bar.grid(row=2, column=0, sticky="ew")
        self.search = entry(bar)
        self.search.configure(font=(fam, 12))
        self.search.pack(side="left", fill="x", expand=True, ipady=4, ipadx=6)
        self.search.bind("<KeyRelease>", lambda e: self._fill())
        self.hint = tk.Label(top, bg=BG, fg=MUTED, font=F_SMALL, anchor="w")
        self.hint.grid(row=3, column=0, sticky="ew", pady=(6, 4))

        wrap = tk.Frame(top, bg=BG)
        wrap.grid(row=4, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        lb = self.list = tk.Listbox(wrap, bg=SURFACE, fg=TEXT, selectbackground=ACCENT,
                                    selectforeground="#FFFFFF", font=(fam, 12), relief="flat", bd=0,
                                    highlightthickness=0, activestyle="none", height=9)
        lb.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=lb.yview)
        sb.grid(row=0, column=1, sticky="ns")
        lb.configure(yscrollcommand=sb.set)
        lb.bind("<<ListboxSelect>>", lambda e: self._pick())
        lb.bind("<Double-Button-1>", lambda e: self.save())

        self.is_name = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="It's a name: leave it out of the word counts", variable=self.is_name,
                        command=self._name_toggled, style="TCheckbutton").grid(row=5, column=0, sticky="w",
                                                                              pady=(10, 0))

        tk.Label(top, text="Use it", bg=BG, fg=MUTED, font=F_LABEL).grid(row=6, column=0, sticky="w",
                                                                       pady=(12, 2))
        n = self._occurrences()
        self.scope = tk.StringVar(value="here" if info["fixed"] == "here" else "everywhere")
        ttk.Radiobutton(top, text=f"Everywhere the lemmatizer read {form} as {orig}"
                                  + (f" ({n:,} times in your texts)" if n > 1 else ""),
                        value="everywhere", variable=self.scope, style="TCheckbutton").grid(
            row=7, column=0, sticky="w")
        ttk.Radiobutton(top, text="Only for this word here", value="here", variable=self.scope,
                        style="TCheckbutton").grid(row=8, column=0, sticky="w")

        self.status = tk.Label(top, bg=BG, fg=MUTED, font=F_SMALL, anchor="w")
        self.status.grid(row=9, column=0, sticky="ew", pady=(10, 6))
        foot = tk.Frame(top, bg=BG)
        foot.grid(row=10, column=0, sticky="ew")
        if info["fixed"]:
            FlatButton(foot, "Back to the lemmatizer's", self.reset, kind="ghost").pack(side="left")
        FlatButton(foot, "Save", self.save, kind="primary").pack(side="right")
        FlatButton(foot, "Cancel", top.destroy, kind="ghost").pack(side="right", padx=(0, 8))
        top.bind("<Return>", lambda e: self.save())
        top.bind("<Escape>", lambda e: top.destroy())
        self._fill()
        place_center(top, int(580 * s), int(620 * s), reader.top)
        style_window(top)
        bring_forward(top, self.search)

    def _occurrences(self) -> int:
        lib, info = self.reader.lib, self.info
        lid = lib.lemma_keys().get(info["orig_key"]) or next(
            (i for i, (_, k, _) in lib.lemmas().items() if k == info["orig_key"]), None)
        if lid is None or lib.db is None:
            return 0
        row = lib.q("SELECT SUM(count) FROM work_forms WHERE form_key=? AND lemma_id=?",
                    (info["form_key"], lid)).fetchone()
        return row[0] or 0

    def _fill(self):
        q = nfc(self.search.get().strip())
        lb = self.list
        lb.delete(0, "end")
        if q:
            heads = self.lex.search(q, 60, lang_of(q))
            self.rows = [(h, "", self.lex.gloss(h)) for h in heads]
            self.hint.config(text=f"Dictionary headwords starting with {q}" if heads else
                             f"No headword starts with {q}.")
        else:
            self.rows = list(self.cands)
            who = "Whitaker's Words" if lang_of(self.info["form"]) == "la" else "Morpheus"
            self.hint.config(text=f"{who} says it can come from:" if self.rows else
                             f"{who} doesn't know this form. Type the headword above to find it.")
        for lemma, pos, gloss in self.rows:
            label = POS_WORDS.get(pos, "")
            lb.insert("end", f"{lemma}" + (f"   {label}" if label else "") + (f"   {gloss[:70]}" if gloss else ""))
        if self.info["lemma"] and not q:
            for i, (lemma, _, _) in enumerate(self.rows):
                if match_key(lemma) == self.info["key"]:
                    lb.selection_set(i)
                    lb.see(i)
                    self._pick()
                    break

    def _pick(self):
        sel = self.list.curselection()
        if not sel or sel[0] >= len(self.rows):
            return
        lemma, pos, _ = self.rows[sel[0]]
        self.choice = (lemma, pos or self._pos_of(lemma))
        self.is_name.set(False)
        self.status.config(text=f"Chosen: {lemma}", fg=TEXT_DIM)

    def _pos_of(self, lemma: str) -> str:
        """A part of speech for a headword picked from the dictionary."""
        k = match_key(lemma)
        for word in (self.info["form"], lemma):
            tags = [t for l, t in self.lex.morph.analyses(word, loose=True) if match_key(l) == k]
            if tags:
                return MORPH_POS.get(tags[0][:1], "NOUN")
        pos = self.info["orig_pos"]
        return pos if pos not in ("X", "PROPN", "") else "NOUN"

    def _name_toggled(self):
        if self.is_name.get():
            self.list.selection_clear(0, "end")
            self.status.config(text="It will count as a name.", fg=TEXT_DIM)

    def _where(self) -> dict:
        info = self.info
        if self.scope.get() == "here":
            return {"urn": self.reader.urn, "seq": info["seq"], "start": info["start"]}
        return {}

    def _clear_current(self):
        info, store = self.info, self.app.store
        if info["fixed"] == "here":
            store.set_lemma_fix(info["form_key"], info["orig_key"], None, urn=self.reader.urn,
                                seq=info["seq"], start=info["start"])
        elif info["fixed"]:
            store.set_lemma_fix(info["form_key"], info["orig_key"], None)

    def save(self):
        """Keep the headword chosen, or that it's a name, for this word or everywhere, and close."""
        info = self.info
        if self.is_name.get():
            lemma = info["orig_lemma"] or info["form"]
            choice = (lemma[:1].upper() + lemma[1:], "PROPN")
        elif self.choice:
            choice = self.choice
        else:
            self.status.config(text="Pick a headword from the list first (or tick “It's a name”).", fg=WARN)
            return
        self._clear_current()
        self.app.store.set_lemma_fix(info["form_key"], info["orig_key"], nfc(choice[0]), choice[1],
                                     **self._where())
        self._done()

    def reset(self):
        """Go back to the headword the lemmatizer gave, and close."""
        self._clear_current()
        self._done()

    def _done(self):
        self.top.destroy()
        self.app.changed()
        self.reader.cards_changed()
        k = self.reader.find(self.info["pidx"], self.info["start"])
        if k is not None:
            self.reader.select(k)


POS_WORDS = {"NOUN": "noun", "VERB": "verb", "ADJ": "adjective", "ADV": "adverb", "PRON": "pronoun",
             "DET": "article", "ADP": "preposition", "CCONJ": "conjunction", "SCONJ": "conjunction",
             "PART": "particle", "NUM": "numeral", "INTJ": "interjection"}


class PreReadDialog:
    """Make cards for a list of words before reading. Every row starts ticked;
    click a row to untick it."""

    def __init__(self, app, parent, title: str, rows: list[dict], deck: str, on_done=None,
                 preselect: int | None = None):
        self.app, self.rows, self.on_done = app, rows, on_done
        s = app.scale
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Pre-read")
        top.transient(parent)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(3, weight=1)
        tk.Label(top, text=title, bg=BG, fg=TEXT, font=ui_semibold(13), anchor="w"
                 ).grid(row=0, column=0, sticky="ew")
        tk.Label(top, text="Words you don't have cards for yet, most useful first. Click a row to tick or "
                           "untick it, then add the ticked ones as new cards.", bg=BG, fg=MUTED, font=F_UI, anchor="w",
                 justify="left", wraplength=int(600 * s)).grid(row=1, column=0, sticky="ew", pady=(2, 10))
        deckrow = tk.Frame(top, bg=BG)
        deckrow.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        tk.Label(deckrow, text="Deck", bg=BG, fg=MUTED, font=F_LABEL).pack(side="left")
        decks = app.store.decks()
        self.deck = ttk.Combobox(deckrow, values=([deck] if deck not in decks else []) + decks,
                                 font=ui_font(11), width=40)
        self.deck.set(deck)
        self.deck.pack(side="left", padx=(10, 0), fill="x", expand=True)

        wrap = tk.Frame(top, bg=BG)
        wrap.grid(row=3, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        cols = ("front", "back", "count")
        t = self.tree = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="none")
        t.heading("front", text="Front", anchor="w")
        t.heading("back", text="Back", anchor="w")
        t.heading("count", text="Times", anchor="e")
        t.column("front", width=int(200 * s), anchor="w")
        t.column("back", width=int(330 * s), anchor="w")
        t.column("count", width=int(60 * s), anchor="e", stretch=False)
        t.tag_configure("off", foreground="#5E606B")
        t.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        sb.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=sb.set)
        self.on = set()
        for i, r in enumerate(rows):
            t.insert("", "end", iid=str(i))
            self._set(i, preselect is None or i < preselect)
        t.bind("<ButtonRelease-1>", self._toggle)

        bar = tk.Frame(top, bg=BG)
        bar.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        FlatButton(bar, "All", lambda: self._all(True), kind="ghost", font=F_SMALL).pack(side="left")
        FlatButton(bar, "None", lambda: self._all(False), kind="ghost", font=F_SMALL).pack(side="left")
        self.add_btn = FlatButton(bar, "", self.save, kind="primary")
        self.add_btn.pack(side="right")
        FlatButton(bar, "Cancel", top.destroy, kind="ghost").pack(side="right", padx=(0, 8))
        self._count()
        top.bind("<Escape>", lambda e: top.destroy())
        place_center(top, int(680 * s), int(620 * s), parent)
        style_window(top)
        bring_forward(top)

    def _set(self, i, on):
        r = self.rows[i]
        (self.on.add if on else self.on.discard)(i)
        self.tree.item(str(i), values=(("☑ " if on else "☐ ") + r["front"], r["back"] or "—",
                                       "" if r["count"] is None else r["count"]),
                       tags=() if on else ("off",))

    def _toggle(self, e):
        iid = self.tree.identify_row(e.y)
        if iid:
            i = int(iid)
            self._set(i, i not in self.on)
            self._count()

    def _all(self, on):
        for i in range(len(self.rows)):
            self._set(i, on)
        self._count()

    def _count(self):
        n = len(self.on)
        self.add_btn.config(text=f"Add {n} card{'s' if n != 1 else ''}")

    def save(self):
        """Add a card for every row that's ticked, in order, and close."""
        deck = self.deck.get().strip() or "Default"
        now = time.time()
        added = 0
        for i in sorted(self.on):
            r = self.rows[i]
            back = r["back"] or "(see the dictionary)"
            self.app.store.add(r["front"], back, deck, now=now + added * 1e-3, commit=False,
                               word=r["unit"])
            added += 1
        self.app.store._commit()
        self.top.destroy()
        self.app.changed()
        if self.on_done:
            self.on_done()
