"""Saying what parse a word has to have: rows of buttons for its part of speech, tense, mood, case and so on. The Search
tab asks for one with it, and the window for correcting a parse has it for a form that isn't in its list."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from scriptorium.lang.languages import LANGUAGES
from scriptorium.lang.parses import ASKED_NAMES, can_ask, describe_asked
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.scroller import Scroller, wrapped
from scriptorium.ui.theme import (BG, F_SMALL, F_SMALL_BOLD, MUTED, TEXT, Chip, FlatButton, Flow, ui_semibold)

NOUNS = {"number", "gender", "case"}
VERBS = {"tense", "mood", "voice", "person"} | NOUNS
# what else can be said of each part of speech, and of a verb once its mood is known
HAS = {"VERB": VERBS, "NOUN": NOUNS, "PROPN": NOUNS, "PRON": NOUNS | {"person"}, "ADJ": NOUNS | {"degree"},
       "DET": NOUNS, "NUM": NOUNS, "ADV": {"degree"}}
FINITE = {"Ind", "Sub", "Opt", "Imp"}


def fits(asked: dict[str, str]) -> set[str]:
    """What can be asked for together with what already is: a subjunctive has no case, a noun no tense."""
    pos, mood = asked.get("pos"), asked.get("mood")
    its = set(ASKED_NAMES) if pos is None else HAS.get(pos, set()) | {"pos"}
    if mood in FINITE:
        its -= {"gender", "case", "degree"}
    elif mood == "Inf":
        its -= {"person", "number", "gender", "case", "degree"}
    elif mood:
        its -= {"person", "degree"}
    if asked.keys() & {"tense", "mood", "voice", "person"}:
        its -= {"degree"}
    if asked.keys() & {"degree"} or "case" in asked and pos is None:
        its -= {"person"}
    return its | {k for k in asked if k in ("pos", "mood")}


class ParsePicker(tk.Frame):
    """The buttons. `asked` is what's chosen, as parses.parse_is() has it."""

    def __init__(self, parent, lang: str, asked: dict[str, str], scale: float, changed: Callable[[], None] = lambda: None):
        super().__init__(parent, bg=parent.cget("bg"))
        self.lang, self.asked, self.changed = lang, dict(asked), changed
        self.columnconfigure(1, weight=1)
        self.rows: dict[str, tuple[tk.Label, Flow, dict[str, Chip]]] = {}
        for i, (key, values) in enumerate(can_ask(lang).items()):
            lbl = tk.Label(self, text=ASKED_NAMES[key], bg=self.cget("bg"), fg=MUTED, font=F_SMALL_BOLD, anchor="nw")
            lbl.grid(row=i, column=0, sticky="nw", padx=(0, int(12 * scale)), pady=int(5 * scale))
            flow = Flow(self, gap=int(4 * scale))
            flow.grid(row=i, column=1, sticky="ew", pady=int(2 * scale))
            chips = {v: Chip(flow, name, lambda k=key, v=v: self.choose(k, v), self.cget("bg"), font=F_SMALL,
                             padx=int(8 * scale), pady=int(3 * scale)) for v, name in values.items()}
            flow.show(*chips.values())
            self.rows[key] = lbl, flow, chips
        self._show()

    def choose(self, key: str, value: str):
        """Ask for this, or, if it was, for nothing in particular. What can't go with it is no longer asked for."""
        if self.asked.get(key) == value:
            del self.asked[key]
        else:
            self.asked[key] = value
        its = fits({k: v for k, v in self.asked.items() if k == "pos"} | ({key: value} if key in self.asked else {}))
        self.asked = {k: v for k, v in self.asked.items() if k in its}
        self.asked = {k: v for k, v in self.asked.items() if k in fits(self.asked)}
        self._show()
        self.changed()

    def clear(self):
        """Ask for nothing."""
        self.asked = {}
        self._show()
        self.changed()

    def _show(self):
        its = fits(self.asked)
        for key, (lbl, flow, chips) in self.rows.items():
            for v, chip in chips.items():
                chip.set(self.asked.get(key) == v)
            for w in (lbl, flow):
                w.grid() if key in its else w.grid_remove()


class ParseWindow:
    """The buttons in a window of their own, for a word of a search. done: what to call with what was chosen."""

    def __init__(self, app, parent, lang: str, asked: dict[str, str], done: Callable[[dict[str, str]], None]):
        self.done = done
        s = app.scale
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("What form it has to be")
        top.transient(parent)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(2, weight=1)
        top.minsize(int(360 * s), int(300 * s))
        self.said = wrapped(top, fg=TEXT, font=ui_semibold(13))
        self.said.grid(row=0, column=0, sticky="ew")
        wrapped(top, "Choose as much or as little as you like. Click something again to leave it open.", fg=MUTED,
                font=F_SMALL).grid(row=1, column=0, sticky="ew", pady=(int(2 * s), int(10 * s)))
        box = Scroller(top)
        box.grid(row=2, column=0, sticky="nsew")
        self.picker = ParsePicker(box.body, lang, asked, s, self._say)
        self.picker.pack(fill="x")
        foot = tk.Frame(top, bg=BG)
        foot.grid(row=3, column=0, sticky="ew", pady=(int(12 * s), 0))
        FlatButton(foot, "Any form", self.any, kind="ghost").pack(side="left")
        FlatButton(foot, "Done", self.close, kind="primary").pack(side="right")
        FlatButton(foot, "Cancel", top.destroy, kind="ghost").pack(side="right", padx=(0, 8))
        top.bind("<Return>", lambda e: self.close())
        top.bind("<Escape>", lambda e: top.destroy())
        self._say()
        place_center(top, int(600 * s), int(520 * s), parent)
        style_window(top)
        bring_forward(top)

    def _say(self):
        asked = self.picker.asked
        said = describe_asked(asked, self.picker.lang)
        self.said.config(text=said[:1].upper() + said[1:] if said else
                         f"Any form of any {LANGUAGES[self.picker.lang].name} word")

    def any(self):
        """Ask for nothing in particular, and close."""
        self.picker.clear()
        self.close()

    def close(self):
        """Close it, with what's chosen."""
        self.top.destroy()
        self.done(self.picker.asked)
