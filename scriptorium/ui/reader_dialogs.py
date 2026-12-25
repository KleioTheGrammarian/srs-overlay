"""The reader's dialogs: adding a word to your cards, choosing its headword, the words of the pages ahead."""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING, NamedTuple

from scriptorium.core.vocab import TARGETS, ToLearn
from scriptorium.lang.greek import nfc
from scriptorium.lang.languages import lang_of, match_key
from scriptorium.lang.lemmafix import MORPH_POS
from scriptorium.lang.parses import describe_morph
from scriptorium.ui import keys
from scriptorium.ui.dialogs import bring_forward, place_center, style_window, sure_to_drop
from scriptorium.ui.theme import (ACCENT, BG, F_LABEL, F_SMALL, F_UI, MUTED, OFF_FG, ON_ACCENT, SURFACE, TEXT, TEXT_DIM,
                                  WARN, FlatButton, Flow, entry, text_box, ui_font, ui_semibold)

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
        front, gloss = vocab.offer_text(info["unit"], info["lemma"], info["pos"], info["form"], info["feats"])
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
        self.status = tk.Label(top, text="Edit anything before saving" + keys.said("every.done", " · ", " saves"),
                               bg=BG, fg=MUTED, font=F_SMALL)
        self.status.grid(row=6, column=0, sticky="w", pady=(0, 10))
        bar = tk.Frame(top, bg=BG)
        bar.grid(row=7, column=0, sticky="e")
        FlatButton(bar, "Cancel", top.destroy, kind="ghost").pack(side="left", padx=(0, 8))
        FlatButton(bar, "Add card", self.save, kind="primary").pack(side="left")
        keys.bind(top, "every.done", lambda e: (self.save(), "break")[1])
        top.bind("<Escape>", lambda e: self.leave())
        top.protocol("WM_DELETE_WINDOW", self.leave)
        self.had = self._written()
        place_center(top, int(560 * s), int(520 * s), reader.top)
        style_window(top)
        bring_forward(top, self.back)

    def _written(self) -> tuple[str, str]:
        return self.front.get("1.0", "end").strip(), self.back.get("1.0", "end").strip()

    def leave(self):
        """Esc, or the window's own button: close, after asking if something you've written would be lost."""
        if self._written() == self.had or sure_to_drop(self.top):
            self.top.destroy()

    def save(self):
        """Add the card and close. Its deck is the one offered next time."""
        front, back = self._written()
        deck = self.deck.get().strip() or "Default"
        if not front or not back:
            self.status.config(text="Both sides need some text.", fg=WARN)
            return
        self.app.vocab.learn(self.info["unit"], deck, front, back)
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
                                    selectforeground=ON_ACCENT, font=(fam, 12), relief="flat", bd=0,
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
            who = self.lex.of(self.info["form"]).MORPH_NAME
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
        self.reader.fixed(self.info)


POS_WORDS = {"NOUN": "noun", "VERB": "verb", "ADJ": "adjective", "ADV": "adverb", "PRON": "pronoun",
             "DET": "article", "ADP": "preposition", "CCONJ": "conjunction", "SCONJ": "conjunction",
             "PART": "particle", "NUM": "numeral", "INTJ": "interjection"}


class Offer(NamedTuple):
    """What the pre-read window offers to make cards of."""
    title: str
    what: str               # where the words are from: "the text", "this part", "this page"
    words: ToLearn
    deck: str               # the deck they'd go to


class PreReadDialog:
    """Make cards for the words of a text, one of its parts or a page before reading it. Click a row to tick or
    untick it: a line under the list says how much of the text is in your cards, and how much would be with the
    ticked words. For a text there are buttons that tick enough for 90, 95 or 98% of it (vocab.TARGETS)."""
    TICKED = 40             # to begin with, in a text; on a page, all of them
    ROWS = 250              # put in the list at a time, as a long text has thousands
    WHOLE = "The whole text"

    def __init__(self, app, parent, offer, parts=(), on_done=None, page: bool = False):
        """`offer` gives the Offer for one of `parts`, or for the whole text with None. For a `page`, there are no
        targets."""
        self.app, self.offer, self.on_done, self.page = app, offer, on_done, page
        self.on: set[int] = set()
        self.cards: dict[int, tuple[str, str]] = {}     # row -> (front, back), once it's been worked out
        self.filling = None             # the job that puts the rest of the rows in the list, while it's at it
        self.usual_deck = ""            # the deck it suggests
        s = app.scale
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Pre-read")
        top.transient(parent)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(4, weight=1)
        self.title = tk.Label(top, bg=BG, fg=TEXT, font=ui_semibold(13), anchor="w")
        self.title.grid(row=0, column=0, sticky="ew")
        order = "in the order they come" if page else "the most common first"
        intro = tk.Label(top, text=f"Words you don't have cards for yet, {order}. Click a row to tick or untick it, "
                                   "then add the ticked ones as new cards. The percentages count every word as you'd "
                                   "read it, repeats too, but not names.", bg=BG, fg=MUTED, font=F_UI, anchor="w",
                         justify="left", wraplength=int(670 * s))
        intro.grid(row=1, column=0, sticky="ew", pady=(2, 10))
        intro.bind("<Configure>", lambda e: intro.config(wraplength=e.width))
        row = tk.Frame(top, bg=BG)
        row.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        self.part = ttk.Combobox(row, values=[self.WHOLE, *parts], font=ui_font(11), width=14, state="readonly")
        self.part.set(self.WHOLE)
        self.part.bind("<<ComboboxSelected>>", lambda e: self.choose_part(self.part.get()))
        if parts:
            tk.Label(row, text="Part", bg=BG, fg=MUTED, font=F_LABEL).pack(side="left")
            self.part.pack(side="left", padx=(10, 18))
        tk.Label(row, text="Deck", bg=BG, fg=MUTED, font=F_LABEL).pack(side="left")
        self.deck = ttk.Combobox(row, font=ui_font(11), width=30)
        self.deck.pack(side="left", padx=(10, 0), fill="x", expand=True)
        self.targets = Flow(top)
        self.targets.grid(row=3, column=0, sticky="ew", pady=(0, 10))
        self.targets_lbl = tk.Label(self.targets, text="Tick enough for", bg=BG, fg=MUTED, font=F_LABEL, pady=4)

        wrap = tk.Frame(top, bg=BG)
        wrap.grid(row=4, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        cols = ("front", "back", "count")
        t = self.tree = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="none", height=6)
        t.heading("front", text="Front", anchor="w")
        t.heading("back", text="Back", anchor="w")
        t.heading("count", text="Times", anchor="e")
        t.column("front", width=int(200 * s), anchor="w")
        t.column("back", width=int(330 * s), anchor="w")
        t.column("count", width=int(60 * s), anchor="e", stretch=False)
        t.tag_configure("off", foreground=OFF_FG)
        t.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        sb.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=sb.set)
        t.bind("<ButtonRelease-1>", self._toggle)

        self.gain = tk.Label(top, bg=BG, fg=TEXT, font=F_UI, anchor="w")
        self.gain.grid(row=5, column=0, sticky="ew", pady=(10, 0))
        self.pace = tk.Label(top, bg=BG, fg=MUTED, font=F_SMALL, anchor="w", justify="left", wraplength=int(670 * s))
        self.pace.bind("<Configure>", lambda e: self.pace.config(wraplength=e.width))
        self.pace.grid(row=6, column=0, sticky="ew", pady=(2, 0))
        bar = tk.Frame(top, bg=BG)
        bar.grid(row=7, column=0, sticky="ew", pady=(12, 0))
        FlatButton(bar, "All", lambda: self._all(True), kind="ghost", font=F_SMALL).pack(side="left")
        FlatButton(bar, "None", lambda: self._all(False), kind="ghost", font=F_SMALL).pack(side="left")
        self.add_btn = FlatButton(bar, "", self.save, kind="primary")
        self.add_btn.pack(side="right")
        FlatButton(bar, "Cancel", top.destroy, kind="ghost").pack(side="right", padx=(0, 8))
        self.show(None)
        top.bind("<Escape>", lambda e: top.destroy())
        top.bind("<Destroy>", lambda e: self._stop_filling() if e.widget is top else None)
        place_center(top, int(720 * s), int(680 * s), parent)
        style_window(top)
        bring_forward(top)

    # ------------------------------------------------------------ what's offered
    def choose_part(self, name: str):
        """Offer the words of one of the text's parts, by its name in the drop-down, or of the whole text."""
        self.part.set(name)
        self.show(None if name == self.WHOLE else name)

    def show(self, part: str | None):
        """Offer the words of a part, or of the whole text. The deck goes with it, unless you've chosen your own."""
        own = self.deck.get().strip() if self.deck.get() != self.usual_deck else ""
        title, self.what, self.words, self.usual_deck = self.offer(part)
        self.title.config(text=title)
        decks = self.app.store.decks()
        self.deck.config(values=([self.usual_deck] if self.usual_deck not in decks else []) + decks)
        self.deck.set(own or self.usual_deck)
        n = len(self.words.words)
        self.on = set(range(n if self.page else min(n, self.TICKED)))
        self.cards.clear()
        self._stop_filling()
        self.tree.delete(*self.tree.get_children())
        self._fill(0)
        self.tree.yview_moveto(0)
        self._show_targets()
        self._count()

    def _fill(self, start: int):
        """Put the rows in the list, some at a time, so a long text's thousands don't hold the window up."""
        self.filling = None
        end = min(len(self.words.words), start + self.ROWS)
        for i in range(start, end):
            self.tree.insert("", "end", iid=str(i), **self._row(i))
        if end < len(self.words.words):
            self.filling = self.top.after(5, lambda: self._fill(end))

    def _stop_filling(self):
        if self.filling:
            self.top.after_cancel(self.filling)
            self.filling = None

    def _card(self, i: int) -> tuple[str, str]:
        """The front and back of a row's card."""
        if i not in self.cards:
            unit = self.words.words[i][0]
            self.cards[i] = self.app.vocab.offer_text(unit, *self.words.sample[unit])
        return self.cards[i]

    def _row(self, i: int) -> dict:
        on, (front, back) = i in self.on, self._card(i)
        return {"values": (("☑ " if on else "☐ ") + front, back or "—", self.words.words[i][1]),
                "tags": () if on else ("off",)}

    # ------------------------------------------------------------ ticking
    def _set(self, i, on):
        if on == (i in self.on):
            return
        (self.on.add if on else self.on.discard)(i)
        if self.tree.exists(str(i)):
            self.tree.item(str(i), **self._row(i))

    def _toggle(self, e):
        iid = self.tree.identify_row(e.y)
        if iid:
            i = int(iid)
            self._set(i, i not in self.on)
            self._count()

    def _all(self, on):
        self.tick(len(self.words.words) if on else 0)

    def tick(self, n: int):
        """Tick this many rows from the top, and none of the others."""
        for i in range(len(self.words.words)):
            self._set(i, i < n)
        self._count()

    # ------------------------------------------------------------ what it comes to
    def _new_pace(self) -> int:
        return self.app.store.new_pace(self.words.lang)

    def _days(self, n: int) -> str:
        days = -(-n // self._new_pace())
        return f"{days:,} day{'s' if days != 1 else ''}"

    def _show_targets(self):
        """A button for each target that isn't reached yet, with how many words it takes and how many days that is."""
        before, buttons = self.targets.shown[1:], []
        for pct in () if self.page else TARGETS:
            if n := self.words.enough(pct):
                days = f"  ·  {self._days(n)}" if self._new_pace() else ""
                buttons.append(FlatButton(self.targets, f"{pct}%  ·  {n:,} word{'s' if n != 1 else ''}{days}",
                                          lambda n=n: self.tick(n), font=F_SMALL, padx=10, pady=4))
        self.targets.show(*([self.targets_lbl, *buttons] if buttons else []))
        for b in before:
            b.destroy()
        self.targets.grid() if buttons else self.targets.grid_remove()

    def _count(self):
        """Say what the ticked words come to: how much of the text they add, and how long they take."""
        n = len(self.on)
        self.add_btn.config(text=f"Add {n:,} card{'s' if n != 1 else ''}")
        now, then = self.words.pct(), self.words.pct(self.on)
        text = f"In your cards: {percent(now, then)} of {self.what}"
        if n:
            text += f" → {percent(then, now)} with {f'these {n:,}' if n > 1 else 'this one'}"
        self.gain.config(text=text)
        self.pace.config(text=self._pace_text(n))

    def _pace_text(self, n: int) -> str:
        if not n:
            return ""
        store, each = self.app.store, self._new_pace()
        if not each:
            return "New cards are set to 0 a day in Settings, under Reviews, so these won't come up until you change that."
        waiting = store.new_waiting(self.words.lang if store.new_limits() else None)
        text = f"At {each:,} new card{'s' if each != 1 else ''} a day that's {self._days(n)}."
        if waiting:
            text += (" Another new card is waiting too." if waiting == 1 else
                     f" {waiting:,} other new cards are waiting too.")
        return text + self._sleeping_text()

    def _sleeping_text(self) -> str:
        """Which of the ticked words have a card already, in a deck that's turned off: it's that one you'll get."""
        vocab, words = self.app.vocab, self.words.words
        its = [ids[0] for i in self.on if (ids := vocab.asleep.get(words[i][0]))]
        if not its:
            return ""
        decks = {card.deck.split("::")[0] for card in map(self.app.store.get, its[:200]) if card is not None}
        where = f"in {next(iter(decks))}, which is turned off" if len(decks) == 1 else "in decks that are turned off"
        if len(its) == 1:
            return f" One of them has a card {where}: that card moves to this deck."
        return f" {len(its):,} of them have cards {where}: those cards move to this deck."

    def save(self):
        """Add a card for every row that's ticked, in order, and close."""
        deck = self.deck.get().strip() or "Default"
        now = time.time()
        for added, i in enumerate(sorted(self.on)):
            front, back = self._card(i)
            self.app.vocab.learn(self.words.words[i][0], deck, front, back or "(see the dictionary)",
                                 now=now + added * 1e-3, commit=False)
        self.app.store._commit()
        self.top.destroy()
        self.app.changed()
        if self.on_done:
            self.on_done()


def percent(pct: float, other: float | None = None) -> str:
    """A percentage as the Library shows it: 77%. Not 100% until it's all of it; and with a decimal when the
    `other` one it's shown beside would look the same but isn't."""
    if 99.5 <= pct < 100:
        return "over 99%"
    if other is not None and pct != other and f"{pct:.0f}" == f"{other:.0f}":
        return f"{pct:.1f}%"
    return f"{pct:.0f}%"
