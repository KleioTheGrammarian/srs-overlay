"""The reader's side panel: the word you chose, its card, and its entry in a dictionary, the grammar or its family."""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from scriptorium.core import scheduler
from scriptorium.core.vocab import LEVEL_NAMES, norm_form, parse_unit, should_split
from scriptorium.lang.greek import nfc
from scriptorium.lang.languages import LANG_NAMES, bare, lang_of, match_key
from scriptorium.lang.parses import UNCASED, describe_morph
from scriptorium.texts.names import who
from scriptorium.ui.across_line import AcrossLine, to_other
from scriptorium.ui.in_notes_line import InNotesLine
from scriptorium.ui.bookview import LATIN_STYLES, clean_word, word_choices, word_links
from scriptorium.ui.dialect_line import DialectLine
from scriptorium.ui.family_tab import FamilyTab
from scriptorium.ui.forget_button import ForgetButton
from scriptorium.ui.grammar_tab import GrammarTab
from scriptorium.ui.language_ui import UI
from scriptorium.ui.platform import shortcut_held
from scriptorium.ui.terms_window import ParseLine
from scriptorium.ui.translators_window import TranslatorsWindow
from scriptorium.ui.theme import (ACCENT, ACCENT_HI, F_SMALL, F_SMALL_BOLD, F_UI, GOLD, LINE, MUTED, SURFACE,
                                  SURFACE_HI, TEXT, TEXT_DIM, Clickable, FlatButton, entry, ui_font, ui_semibold)

if TYPE_CHECKING:
    from scriptorium.ui.text_words import TextWords

UNINFLECTED = UNCASED - {"ADV"}             # words with just one form, whose parse can't be wrong


class WordPanel:
    """Beside the text: a search box, the chosen word, and the Dictionary, Grammar and Family tabs. `r` is the text
    it's beside, a Reader or other TextWords."""
    PAD, OVER_TABS = 18, 16                 # space at its left and right, and over the tabs
    FIX = {"unrec": "Choose its headword…", "name": "Not a name? Choose its headword…",     # what fix_btn says
           "word": "Wrong headword?"}

    def __init__(self, reader: TextWords, body: tk.Frame):
        self.r, self.app = reader, reader.app
        self.lex, self.vocab = reader.lex, reader.vocab
        self.lang, self.family = reader.lang, reader.family
        self.dict_name = self.lex.part(self.lang).SMALL
        self.dict_word = ""
        self.side_tab = "dict"              # what's open: "dict", "grammar" or "family"
        s = self.s = reader.s
        self.pad = pad = int(self.PAD * s)
        side = self.side = self.frame_in(body)
        side.columnconfigure(0, weight=1)
        side.rowconfigure(4, weight=1)
        self.word_head(side)

        tabs = tk.Frame(side, bg=SURFACE, padx=pad)
        tabs.grid(row=2, column=0, sticky="ew", pady=(int(self.OVER_TABS * s), 0))
        self.dict_chips = {}
        others = {d: name for lang in getattr(self.lex, "across", {}) if (its := to_other(self.app, lang))
                  for d, name in its.DICTS.items()}
        for key, name in (self.lex.DICTS | others).items():
            c = Clickable(tabs, text=name, bg=SURFACE, fg=MUTED, font=F_SMALL_BOLD, cursor="hand2",
                         padx=int(10 * s), pady=int(4 * s))
            c.pack(side="left", padx=(0, 4))
            c.bind("<ButtonRelease-1>", lambda e, k=key: self.show_dict(self.dict_word, k))
            self.dict_chips[key] = c
        self.tab_chips = {}                 # those that aren't a dictionary
        for key, name, show in (("grammar", "Grammar", self.show_grammar), ("family", "Family", self.show_family)):
            c = Clickable(tabs, text=name, bg=SURFACE, fg=MUTED, font=F_SMALL_BOLD, cursor="hand2",
                         padx=int(10 * s), pady=int(4 * s))
            c.bind("<ButtonRelease-1>", lambda e, do=show: do())
            self.tab_chips[key] = c
        tk.Frame(side, bg=LINE, height=1).grid(row=3, column=0, sticky="ew", padx=pad, pady=(4, 0))

        self.grammar = GrammarTab(reader, side)
        self.grammar.frame.grid(row=4, column=0, sticky="nsew", pady=(0, int(10 * s)))
        self.relatives = FamilyTab(self, side)
        self.relatives.frame.grid(row=4, column=0, sticky="nsew", pady=(0, int(10 * s)))
        dwrap = self.dict_wrap = tk.Frame(side, bg=SURFACE, padx=int(8 * s))
        dwrap.grid(row=4, column=0, sticky="nsew", pady=(0, int(10 * s)))
        dwrap.rowconfigure(0, weight=1)
        dwrap.columnconfigure(0, weight=1)
        d = self.dict_text = tk.Text(dwrap, wrap="word", bg=SURFACE, fg=TEXT_DIM, relief="flat", bd=0,
                                     padx=int(10 * s), pady=int(10 * s), highlightthickness=0,
                                     font=ui_font(10), cursor="arrow", insertwidth=0,
                                     selectbackground=ACCENT, spacing1=1, spacing3=3)
        d.grid(row=0, column=0, sticky="nsew")
        dsb = ttk.Scrollbar(dwrap, orient="vertical", command=d.yview)
        dsb.grid(row=0, column=1, sticky="ns")
        d.configure(yscrollcommand=dsb.set)
        fam = self.family
        d.tag_configure("d_h", font=(fam, 15, "bold"), foreground=TEXT)
        d.tag_configure("d_g", font=(fam, 12), foreground=TEXT)
        d.tag_configure("d_gb", font=(fam, 12, "bold"), foreground=TEXT)
        d.tag_configure("d_f", font=(fam, 12), foreground=MUTED)
        d.tag_configure("d_la", font=(fam, 12, "italic"), foreground=TEXT)      # Latin in an entry
        d.tag_configure("d_lab", font=(fam, 12, "bold"), foreground=TEXT)
        d.tag_configure("d_tr", font=ui_semibold(10), foreground=GOLD)
        d.tag_configure("d_b", font=ui_font(8), foreground=MUTED)
        d.tag_configure("d_n", font=ui_semibold(10), foreground=ACCENT_HI)
        d.tag_configure("d_", font=ui_font(10), foreground=TEXT_DIM)
        d.tag_configure("d_title", font=F_SMALL_BOLD, foreground=MUTED, spacing1=8)
        d.tag_configure("d_link", font=(fam, 13), foreground=ACCENT_HI, underline=True)
        d.tag_bind("d_link", "<Enter>", lambda e: d.config(cursor="hand2"))
        d.tag_bind("d_link", "<Leave>", lambda e: d.config(cursor="arrow"))
        d.tag_bind("d_link", "<Button-1>", self._dict_link)
        d.tag_configure("d_uses", font=ui_semibold(10), foreground=ACCENT_HI)
        d.tag_bind("d_uses", "<Enter>", lambda e: d.config(cursor="hand2"))
        d.tag_bind("d_uses", "<Leave>", lambda e: d.config(cursor="arrow"))
        d.tag_bind("d_gw", "<Enter>", lambda e: d.config(cursor="hand2"))     # Greek or Latin words in an entry
        d.tag_bind("d_gw", "<Leave>", lambda e: d.config(cursor="arrow"))
        d.tag_bind("d_gw", "<ButtonRelease-1>", self._dict_word)
        d.bind("<Key>", lambda e: None if (shortcut_held(e) and e.keysym.lower() in ("c", "a")) else "break")
        self.show_word(None)
        self._dict_chips()

    # ------------------------------------------------------------ how it's laid out
    def frame_in(self, body: tk.Frame) -> tk.Frame:
        """The panel's frame, put where it goes in what it's beside."""
        side = tk.Frame(body, bg=SURFACE, width=int(420 * self.s))
        side.grid(row=0, column=1, sticky="ns")
        side.grid_propagate(False)
        return side

    def word_head(self, side: tk.Frame):
        """What's over the tabs: the search box, and what's said about the word, with its buttons."""
        s, pad = self.s, self.pad
        look = tk.Frame(side, bg=SURFACE, padx=pad, pady=int(14 * s))
        look.grid(row=0, column=0, sticky="ew")
        self.search = entry(look)
        self.search.configure(font=(self.family, 12))
        self.search.pack(fill="x", ipady=4, ipadx=6)
        self._placeholder(self.search, "Look up a word…")
        self.search.bind("<Return>", lambda e: self.lookup(self.search.get().strip()))

        head = self.word_box = tk.Frame(side, bg=SURFACE, padx=pad)
        head.grid(row=1, column=0, sticky="ew")
        wl = int(380 * s)
        self.w_form = tk.Label(head, bg=SURFACE, fg=TEXT, font=(self.family, 20, "bold"), anchor="w")
        self.w_form.pack(fill="x")
        self.w_lemma = tk.Label(head, bg=SURFACE, fg=TEXT_DIM, font=(self.family, 13), anchor="w",
                                justify="left", wraplength=wl)
        self.w_lemma.pack(fill="x")
        self.w_parse = ParseLine(self.app, head, self.lang, F_UI)
        self.w_parse.pack(fill="x", padx=(2, 0), pady=(2, 0))
        self.w_dialect = DialectLine(self.app, head, self.family, 13, self.open_section)
        self.w_dialect.pack(fill="x", padx=(2, 0))
        self.w_gloss = tk.Label(head, bg=SURFACE, fg=TEXT, font=ui_font(11), anchor="w",
                                justify="left", wraplength=wl)
        self.w_gloss.pack(fill="x", pady=(6, 0))
        self.w_across = AcrossLine(self.app, head, self.family, wl, self.show_across)
        self.w_notes = InNotesLine(self.app, head, wl, self._place_notes)
        st = tk.Frame(head, bg=SURFACE)
        st.pack(fill="x", pady=(8, 0))
        self.w_dot = tk.Label(st, text="●", bg=SURFACE, font=F_UI)
        self.w_dot.pack(side="left")
        self.w_status = tk.Label(st, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL, anchor="w", justify="left",
                                 wraplength=int(360 * s))
        self.w_status.pack(side="left", padx=(4, 0), fill="x")
        btns = tk.Frame(head, bg=SURFACE)
        btns.pack(fill="x", pady=(10, 0))
        self.card_btn = FlatButton(btns, "Add to cards", self.r.add_selected, kind="primary", font=F_SMALL,
                                   pady=5)
        self.card_btn.pack(side="left")
        self.split_btn = FlatButton(btns, "", self.r.toggle_split, kind="ghost", font=F_SMALL, pady=5)
        self.split_btn.pack(side="left", padx=(8, 0))
        fixes = tk.Frame(head, bg=SURFACE)
        fixes.pack(fill="x", pady=(4, 0))
        # a word whose card you've studied, that you find you've forgotten: back to the pop-ups (forget_button.py)
        self.forget = ForgetButton(self.app, fixes, lambda text: self.r.sel and self.show_word(self.r.sel, True),
                                   font=F_SMALL, pady=4, padx=8)
        self.fix_btn = FlatButton(fixes, "Wrong headword?", self.r.fix_headword, kind="ghost", font=F_SMALL,
                                  pady=4, padx=8)
        self.fix_btn.pack(side="left")
        self.parse_btn = FlatButton(fixes, "Wrong parse?", self.r.fix_parse, kind="ghost", font=F_SMALL, pady=4, padx=8)

    def show_buttons(self, *buttons: FlatButton):
        """Show these of the word's buttons (card_btn, split_btn, the forget button, fix_btn and parse_btn), and not the
        others."""
        for b in (self.card_btn, self.split_btn, self.forget.button, self.fix_btn, self.parse_btn):
            b.pack_forget()
            if b in buttons:
                after = b in (self.split_btn, self.parse_btn) or (b is self.fix_btn and self.forget.button in buttons)
                b.pack(side="left", padx=(8 if after else 0, 0))

    def _placeholder(self, e: tk.Entry, text: str):
        def show(_=None):
            if not e.get():
                e.insert(0, text)
                e.config(fg=MUTED)

        def hide(_=None):
            if e.cget("fg") == MUTED:
                e.delete(0, "end")
                e.config(fg=TEXT)

        e.bind("<FocusIn>", hide, add="+")
        e.bind("<FocusOut>", show, add="+")
        show()

    def card_word(self, info) -> str:
        """What a card for this word would teach: the form itself if it's counted on its own, otherwise the
        headword."""
        k, f = parse_unit(info["unit"]) if info["unit"] else ("", None)
        return info["form"] if f else (info["lemma"] or info["form"])

    def split_label(self, info) -> str:
        """What the button for counting a form on its own should say, or nothing if it makes no sense for this
        word."""
        if not info["unit"] or not info["lemma"]:
            return ""
        if norm_form(info["form"]) == norm_form(info["lemma"]):
            return ""
        if self.vocab.is_split(info["key"], info["form"]):
            return f"Count {info['form']} as part of {info['lemma']}"
        return f"Count {info['form']} as a word of its own"

    def say_across(self, word: str):
        """The line with the other language's words for a headword, or none."""
        if self.w_across.say(word):
            self.w_across.pack(fill="x", pady=(3, 0), after=self.w_gloss)
        else:
            self.w_across.pack_forget()

    def _place_notes(self, line: tk.Label):
        """The line that says which of your notes have the word goes under that, or under the meaning."""
        line.pack(fill="x", pady=(3, 0), after=self.w_across if self.w_across.winfo_manager() else self.w_gloss)

    def show_across(self, word: str):
        """A word's entry in the dictionary to the other language."""
        its = to_other(self.app, lang_of(word))
        if its is not None:
            self.show_dict(word, its.SMALL)

    def show_word(self, info, keep_dict: bool = False):
        """Show a word from the text: its form, headword, parse and meaning, its card if there is one, and its
        entry. None clears the panel. With keep_dict, the dictionary stays on what it's showing."""
        ids = self.vocab.cards.get(info["unit"], []) if info and info["unit"] else []
        self.w_dialect.look_up(info, self.lang, self.r.urn or self.r.work.get("urn") or "")
        forgettable = self.forget.show_for(ids)
        if info is None:
            self.w_form.config(text="")
            self.w_lemma.config(text=f"Click a word in {self.r.TEXT}.")
            big = self.lex.part(self.lang)
            self.w_parse.say(f"Right-click it to open {big.DICTS[big.BIG]}, add it to your cards, or count "
                             f"a form like {UI[self.lang].example_form} as a word of its own.")
            self.w_gloss.config(text="")
            self.say_across("")
            self.w_notes.say("")
            self.w_dot.config(fg=SURFACE)
            self.w_status.config(text="")
            self.show_buttons()
            self._show_side("", keep_dict)
            return
        lemma = info["lemma"] or info["form"]
        self.w_form.config(text=info["form"])
        same = match_key(lemma) == match_key(info["form"])
        mine = "   (your choice)" if info["fixed"] else ""
        self.w_lemma.config(text=("" if same else f"from  {lemma}") + (mine if not same else mine.strip()))
        self.w_parse.say((describe_morph(info["pos"], info["feats"], self.lang) if info["pos"] else "")
                         + ("  (your choice)" if info["parse_fixed"] else ""))
        self.w_gloss.config(text=self.r.about_name(info) if info["kind"] == "name"
                            else self.lex.gloss(lemma) if info["pos"] != "X" else "")
        self.say_across(lemma if info["pos"] != "X" else "")
        self.w_notes.say(lemma)
        buttons = []
        if self.r.can_fix and info["kind"] in ("word", "name", "unrec"):
            self.fix_btn.config(text=self.FIX[info["kind"]])
            buttons.append(self.fix_btn)
            if info["kind"] != "unrec" and info["pos"] not in UNINFLECTED:
                buttons.append(self.parse_btn)
        if info["unit"]:
            lvl = info["level"]
            self.w_dot.config(fg=self.r.level_colors[lvl] or TEXT)
            marked = "Marked as forgotten · " if self.forget.undo else ""
            self.w_status.config(text=marked + self.card_status(lvl, ids, info))
            edits = bool(ids) and info["unit"] not in self.vocab.asleep
            self.card_btn.config(text="Edit card" if edits else "Add to cards")
            self.card_btn.command = (lambda: self.r.edit_card(ids[0])) if edits else self.r.add_selected
            buttons.append(self.card_btn)
            if forgettable:
                buttons.append(self.forget.button)
            split = self.split_label(info)
            irregular = self.vocab.is_split(info["key"], info["form"]) or should_split(
                norm_form(info["form"]), bare(info["lemma"]))
            if split and irregular:          # every form is offered on right-click
                self.split_btn.config(text=split)
                buttons.append(self.split_btn)
        else:
            self.w_dot.config(fg=SURFACE)
            self.w_status.config(text="A name: left out of the word counts." if info["kind"] == "name"
                                 else f"No dictionary has the headword “{lemma}”, so this word is left out "
                                      "of the counts." + (" Choose the right one:" if self.r.can_fix else ""))
        self.show_buttons(*buttons)
        self._show_side(lemma, keep_dict)

    def _show_side(self, word: str, keep: bool):
        """The open tab of the side panel, for the word chosen."""
        if self.side_tab == "grammar":
            self.dict_word = word
            self.grammar.show(self.r.sel, keep)
        elif self.side_tab == "family":
            self.dict_word = word
            if not keep:
                self.relatives.show(word)
        elif not keep:
            self.show_dict(word, self.dict_name)

    def show_grammar(self):
        """The Grammar tab, at the chosen word's sections (or the page's quotations)."""
        self.side_tab = "grammar"
        self._dict_chips()
        self.grammar.frame.tkraise()
        self.grammar.show(self.r.sel)

    def show_family(self):
        """The Family tab, at the word whose entry was open."""
        self.side_tab = "family"
        self._dict_chips()
        self.relatives.frame.tkraise()
        self.relatives.show(self.dict_word)

    def open_section(self, number: str):
        """A section of the grammar, by its number, in the Grammar tab."""
        self.show_grammar()
        self.grammar.open_number(number)

    def card_status(self, lvl: int, ids: list[int], info) -> str:
        """How well you know a word, and where its card is and when it's due."""
        k, f = parse_unit(info["unit"])
        what = f"{info['form']} (counted on its own)" if f else (info["lemma"] or info["form"])
        if not ids:
            return f"{what}: not in your cards yet."
        card = self.app.store.get(ids[0])
        if card is None:
            return LEVEL_NAMES[lvl]
        deck = card.deck.replace("::", " › ")
        if info["unit"] in self.vocab.asleep:
            return f"{what}: not one you're learning yet. Its card in {deck} is turned off."
        if card.sched.state == "new":
            when = "not studied yet"
        else:
            gap = card.sched.due - time.time()
            when = "due now" if gap <= 0 else f"next review in {scheduler.format_gap(gap)}"
        more = f" (+{len(ids) - 1} more)" if len(ids) > 1 else ""
        return f"{LEVEL_NAMES[lvl]} · {deck}{more} · {when}"

    def _dict_chips(self):
        """Light the open dictionary's chip; show only the chips of its language."""
        lang = self.lex.for_dict(self.dict_name).LANG
        chips = self.dict_chips | self.tab_chips
        for c in chips.values():
            c.pack_forget()
        for k, c in chips.items():
            if k in self.dict_chips and self.lex.for_dict(k).LANG != lang:
                continue
            on = k == (self.dict_name if self.side_tab == "dict" else self.side_tab)
            c.config(bg=SURFACE_HI if on else SURFACE, fg=TEXT if on else MUTED)
            c.pack(side="left", padx=(0, 4))

    def show_dict(self, word: str, dict_name: str):
        """Show a word's entry in a dictionary. If that one has none, the language's other dictionary is
        tried."""
        # a Greek word in a Latin text (or the other way round) opens its own language's dictionary
        lang = lang_of(word) if word else self.lex.for_dict(dict_name).LANG
        part, across = self.lex.part(lang), getattr(self.lex, "across", {})
        if any(dict_name in p.DICTS for p in across.values()):          # (it stays in the one to the other language)
            part = across[lang]
        if dict_name not in part.DICTS:
            dict_name = part.SMALL
        self.dict_name, self.dict_word = dict_name, word
        if self.side_tab != "dict":
            self.side_tab = "dict"
            self.dict_wrap.tkraise()
        self._dict_chips()
        d = self.dict_text
        d.configure(state="normal")
        d.delete("1.0", "end")
        if not word:
            d.insert("end", "Dictionary entries show here.", ("d_",))
            return
        if part is not across.get(lang) and not self.lex.available_for(lang):
            d.insert("end", f"The {LANG_NAMES[lang]} dictionaries aren't set up yet: set them up on the Dictionaries "
                            "page (Download and set up).", ("d_",))
            return
        entries = self.lex.entries(word, dict_name)
        if not entries:
            other = part.BIG if dict_name == part.SMALL else part.SMALL
            name = part.DICTS[dict_name]
            if other != dict_name and self.lex.entries(word, other):
                d.insert("end", f"No {name} entry for {word}. ", ("d_",))
                d.insert("end", f"Showing {self.lex.DICTS[other]}.\n\n", ("d_title",))
                entries = self.lex.entries(word, other)
            else:
                d.insert("end", f"No entry for {word}." if part is not across.get(lang) else
                         f"There’s no {name} for {word} here yet.", ("d_",))
                near = self.lex.search(word[:max(2, len(word) - 2)], 12, lang)
                if near:
                    d.insert("end", "\n\nClose headwords:\n", ("d_title",))
                    for h in near:
                        d.insert("end", h, ("d_link",))
                        d.insert("end", "   ")
                return
        for n, e in enumerate(entries[:8]):
            if n:
                d.insert("end", "\n\n")
            for text, style in self.lex.runs(e["id"]):
                if style not in ("g", "f", "h") and style not in LATIN_STYLES:
                    d.insert("end", text, (f"d_{style}",))
                    continue
                pos = 0
                for m in word_links(text, style):          # each Greek or Latin word links to its own entry
                    d.insert("end", text[pos:m.start()], (f"d_{style}",))
                    d.insert("end", m.group(), (f"d_{style}", "d_gw"))
                    pos = m.end()
                d.insert("end", text[pos:], (f"d_{style}",))
        if part is across.get(lang) and (its := part.across.word(word)) and its.greek + its.hebrew:
            d.insert("end", "\n\n")
            d.insert("end", "How translators put it…", ("d_uses",))
            d.tag_bind("d_uses", "<Button-1>", lambda e: TranslatorsWindow.show(self.app, its, self.r.top))
        d.yview_moveto(0)

    def _dict_link(self, e):
        idx = self.dict_text.index(f"@{e.x},{e.y}")
        rng = self.dict_text.tag_prevrange("d_link", idx + "+1c")
        if rng:
            self.lookup(self.dict_text.get(*rng))

    def _dict_word(self, e):
        d = self.dict_text
        if d.tag_ranges("sel"):
            return
        idx = d.index(f"@{e.x},{e.y}")
        rng = d.tag_prevrange("d_gw", idx + "+1c")
        if rng and d.compare(rng[0], "<=", idx):
            word = clean_word(d.get(*rng))
            choices = word_choices(self.lex, word, 1)
            self.lookup(choices[0][0] if choices else word)

    def lookup(self, word: str):
        """Look up a word typed in the search box, which needn't be in the text."""
        word = nfc(word)
        if not word or word == "Look up a word…":
            return
        self.r.clear_selection()
        self.w_form.config(text=word)
        self.w_lemma.config(text="")
        self.w_parse.say("")
        self.w_dialect.look_up(None, "", "")
        self.w_gloss.config(text=(who(word, self.lex) if word[:1].isupper() else "") or self.lex.gloss(word))
        self.say_across(word)
        self.w_notes.say(word)
        self.show_dict(word, self.dict_name)
