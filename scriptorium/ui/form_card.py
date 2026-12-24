"""The window that makes a card of a form of a word: ἔλυσα, with what it is and which word it's from. It has its own schedule,
and doesn't count as knowing the word (its kind is "form": core/store.KINDS)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from scriptorium.lang.dialect import Dialect
from scriptorium.lang.languages import match_key
from scriptorium.ui import keys
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.theme import BG, F_LABEL, F_SMALL, MUTED, WARN, FlatButton, greek_family, text_box, ui_font

DECK = "Forms"


def sides(form: str, lemma: str, said: list[str], gloss: str, sentence: str = "", cite: str = "",
          dialect: Dialect | None = None) -> tuple[str, str]:
    """(front, back) for a card that asks what a form is. said: what it can be, in words. dialect: what it is in Attic, if
    it's a form of another dialect."""
    of = f"of {lemma}" + (f": {gloss}" if gloss else "")
    lines = said + [of if match_key(form) != match_key(lemma) else gloss]
    if dialect:
        lines.append(f"{dialect.name}. In Attic: {dialect.attic}")
    if sentence:
        lines += ["", f"“{sentence}”" + (f" ({cite})" if cite else "")]
    return form, "\n".join(x for k, x in enumerate(lines) if x or k > len(said))


def turned_round(form: str, lemma: str, said: list[str], gloss: str, dialect: Dialect | None = None) -> tuple[str, str]:
    """(front, back) for a card that asks for the form."""
    where = f" ({dialect.name})" if dialect else ""
    return f"{lemma}{f' ({gloss})' if gloss else ''}\n{'; or '.join(said)}{where}", form


class FormCardDialog:
    """Make a card of a form, and if you like one that asks for it, the other way round."""

    def __init__(self, app, parent: tk.Misc, lang: str, form: str, lemma: str, said: list[str], sentence: str = "",
                 cite: str = "", on_done=None, dialect: Dialect | None = None):
        self.app, self.on_done, self.dialect = app, on_done, dialect
        self.its = (form, lemma, said, app.lexicon.gloss(lemma))
        s, family = app.scale, greek_family(app.root)
        front, back = sides(*self.its, sentence, cite, dialect)
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Make a card of this form")
        top.transient(parent)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(5, weight=1)
        tk.Label(top, text="Deck", bg=BG, fg=MUTED, font=F_LABEL).grid(row=0, column=0, sticky="w")
        default, decks = app.store.setting("forms_deck") or DECK, app.store.decks()
        self.deck = ttk.Combobox(top, values=([default] if default not in decks else []) + decks, font=ui_font(11))
        self.deck.set(default)
        self.deck.grid(row=1, column=0, sticky="ew", pady=(4, 14))
        tk.Label(top, text="Front", bg=BG, fg=MUTED, font=F_LABEL).grid(row=2, column=0, sticky="w")
        self.front = text_box(top, 1)
        self.front.configure(font=(family, 14))
        self.front.grid(row=3, column=0, sticky="ew", pady=(4, 14))
        self.front.insert("1.0", front)
        tk.Label(top, text="Back", bg=BG, fg=MUTED, font=F_LABEL).grid(row=4, column=0, sticky="w")
        self.back = text_box(top, 7)
        self.back.configure(font=(family, 12))
        self.back.grid(row=5, column=0, sticky="nsew", pady=(4, 6))
        self.back.insert("1.0", back)
        self.also = tk.BooleanVar(value=app.store.setting("forms_reverse") == "1")
        ttk.Checkbutton(top, text="Also make one that asks for the form", variable=self.also).grid(
            row=6, column=0, sticky="w", pady=(4, 8))
        self.status = tk.Label(top, text="Edit anything before saving" + keys.said("every.done", " · ", " saves"),
                               bg=BG, fg=MUTED, font=F_SMALL)
        self.status.grid(row=7, column=0, sticky="w", pady=(0, 10))
        bar = tk.Frame(top, bg=BG)
        bar.grid(row=8, column=0, sticky="e")
        FlatButton(bar, "Cancel", top.destroy, kind="ghost").pack(side="left", padx=(0, 8))
        FlatButton(bar, "Add card", self.save, kind="primary").pack(side="left")
        keys.bind(top, "every.done", lambda e: (self.save(), "break")[1])
        top.bind("<Escape>", lambda e: top.destroy())
        place_center(top, int(540 * s), int(510 * s), parent)
        style_window(top)
        bring_forward(top, self.back)

    def save(self):
        """Add the card, or both, and close. The deck, and whether there are two, are remembered."""
        front, back = (box.get("1.0", "end").strip() for box in (self.front, self.back))
        deck, store = self.deck.get().strip() or DECK, self.app.store
        if not front or not back:
            self.status.config(text="Both sides need some text.", fg=WARN)
            return
        store.add(front, back, deck, kind="form")
        if self.also.get():
            form, lemma, said, gloss = self.its
            store.add(*turned_round(front if "\n" not in front else form, lemma, said, gloss, self.dialect), deck,
                      kind="form")
        store.set_setting("forms_deck", deck)
        store.set_setting("forms_reverse", "1" if self.also.get() else "0")
        self.top.destroy()
        self.app.changed()
        if self.on_done:
            self.on_done()
