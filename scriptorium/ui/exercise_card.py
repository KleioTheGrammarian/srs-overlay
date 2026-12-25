"""The exercise over the box of the Production tab (production/exercises.py): what to do, and with which sentence. And after
you've checked your answer, the model one, with what's different in yours."""
from __future__ import annotations

import json
import tkinter as tk

from scriptorium.grammar.links import BOOK_SHORT
from scriptorium.lang.first_forms import GRAMMAR
from scriptorium.lang.languages import LANG_NAMES
from scriptorium.production.exercises import KINDS, LEVELS, Compared, Exercise, choose, compare, exercises
from scriptorium.ui.scroller import wrapped
from scriptorium.ui.theme import (BG, F_SMALL, F_SMALL_BOLD, GOLD, MUTED, SURFACE, TEXT, TEXT_DIM, Chip, Clickable,
                                  Flow, ui_font, ui_semibold)


class ExerciseCard(tk.Frame):
    """What to choose from, and the exercise chosen: `now`, None when there are none for the language. changed() is called
    when it's another one. open_section(number) opens the grammar."""

    def __init__(self, parent, store, s: float, family: str, changed, open_section):
        super().__init__(parent, bg=BG)
        self.store, self.s, self.family, self.changed, self.open_section = store, s, family, changed, open_section
        self.lang, self.now = "", None
        self.showing: dict[str, Exercise] = {}          # the one that was showing in each language
        self.columnconfigure(0, weight=1)
        small = {"font": F_SMALL, "padx": int(9 * s), "pady": int(4 * s)}
        self.bar = Flow(self, gap=int(2 * s))
        self.bar.grid(row=0, column=0, sticky="ew", pady=(0, int(8 * s)))
        self.kind_chips = {k: Chip(self.bar, KINDS.get(k, "Everything"), lambda k=k: self.toggle(k), BG, **small)
                           for k in ("", *KINDS)}
        self.dot = tk.Label(self.bar, text="·", bg=BG, fg=MUTED, font=F_SMALL, pady=int(4 * s))
        self.level_chips = {n: Chip(self.bar, LEVELS.get(n, "Any level"), lambda n=n: self.set_level(n), BG, **small)
                            for n in (0, *LEVELS)}
        self.bar.show(*self.kind_chips.values(), self.dot, *self.level_chips.values())
        card = self.card = tk.Frame(self, bg=SURFACE, padx=int(16 * s), pady=int(12 * s))
        card.grid(row=1, column=0, sticky="ew")
        card.columnconfigure(0, weight=1)
        self.about = tk.Label(card, bg=SURFACE, fg=MUTED, font=F_SMALL_BOLD, anchor="w")
        self.about.grid(row=0, column=0, sticky="w")
        self.section = Clickable(card, bg=SURFACE, fg=MUTED, font=(*F_SMALL[:2], "underline"), cursor="hand2")
        self.section.grid(row=0, column=1, sticky="e")
        self.section.bind("<ButtonRelease-1>", lambda e: self.now and self.open_section(self.now.ref))
        self.task = wrapped(card, fg=TEXT_DIM, font=ui_font(11))
        self.given = wrapped(card, fg=TEXT, font=(family, 17))
        self.words = wrapped(card, fg=TEXT_DIM, font=(family, 12))
        for row, lbl in enumerate((self.task, self.given, self.words), 1):
            lbl.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(int(4 * s), 0))

    # ------------------------------------------------------------ what's chosen
    @property
    def kinds(self) -> set[str]:
        """The kinds asked for, none for all."""
        return {k for k in self.store.setting("exercise_kinds").split(",") if k in KINDS}

    @property
    def level(self) -> int:
        """The level asked for, 0 for any."""
        n = self.store.setting("exercise_level")
        return int(n) if n.isdigit() and int(n) in LEVELS else 0

    def done(self) -> set[str]:
        """The exercises done in this language."""
        return set(self._all_done().get(self.lang, ()))

    def _all_done(self) -> dict[str, list[str]]:
        try:
            its = json.loads(self.store.setting("exercises_done") or "{}")
        except ValueError:
            its = {}
        return its if isinstance(its, dict) else {}

    def mark_done(self):
        """This one's been done: another comes next time."""
        its = self._all_done()
        if self.now is not None and self.now.id not in its.get(self.lang, ()):
            its[self.lang] = [*its.get(self.lang, ()), self.now.id]
            self.store.set_setting("exercises_done", json.dumps(its))
            self._fill()

    def toggle(self, kind: str):
        """Ask for this kind too, or no longer; with "", for every kind."""
        kinds = (self.kinds ^ {kind}) if kind else set()
        self.store.set_setting("exercise_kinds", ",".join(k for k in KINDS if k in kinds) if len(kinds) < len(KINDS) else "")
        self.next(again=True)

    def set_level(self, level: int):
        """Ask for this level."""
        self.store.set_setting("exercise_level", str(level))
        self.next(again=True)

    def set_lang(self, lang: str):
        """Show this language's."""
        if lang != self.lang:
            self.lang, self.now = lang, self.showing.get(lang)
            self.next(again=True)

    def next(self, again: bool = False):
        """Go on to another exercise. again: what's asked for has changed, so this one may still do."""
        its = exercises(self.lang)
        kinds, level = self.kinds, self.level
        if not (again and self.now is not None and (not kinds or self.now.kind in kinds) and level in (0, self.now.level)):
            self.now = choose(its, kinds, level, self.done(), self.now.id if self.now else "")
            if self.now is not None:
                self.showing[self.lang] = self.now
            self.changed()
        self._fill()

    def _fill(self):
        kinds, level, x, done = self.kinds, self.level, self.now, self.done()
        for k, chip in self.kind_chips.items():
            chip.set(k in kinds if k else not kinds)
        for n, chip in self.level_chips.items():
            chip.set(n == level)
        if x is None:
            self.card.grid_remove()
            return
        self.card.grid()
        its = [e for e in exercises(self.lang) if (not kinds or e.kind in kinds) and level in (0, e.level)]
        what = KINDS[x.kind] if x.task else f"{KINDS[x.kind]} into {LANG_NAMES[self.lang]}"
        self.about.config(text=f"{what} · {LEVELS[x.level]} · {sum(e.id in done for e in its)} of {len(its)} done".upper())
        self.section.config(text=f"{BOOK_SHORT[GRAMMAR[self.lang]]} {x.ref}")
        self.task.config(text=x.task)
        self.task.grid() if x.task else self.task.grid_remove()
        self.given.config(text=x.given, font=(self.family, 17) if x.kind != "t" else ui_semibold(14))
        if x.words:
            self.words.config(text="With  " + x.words)
            self.words.grid()
        else:
            self.words.grid_remove()

    # ------------------------------------------------------------ the answer
    def write_answer(self, lt, typed: str) -> bool:
        """Write the model answer into a LinkText, and what's different in yours. Whether yours is one of the answers."""
        x: Exercise = self.now
        found = compare(typed, x, self.lang) if typed.strip() else None
        if found is None:
            self._answers(lt, x, Compared(0, False), "The answer")
            return False
        if not found.same:
            self._answers(lt, x, found, "An answer")
            lt.write("In colour is what yours doesn't have. That needn't be wrong: there may be more ways to say it than are "
                     "given here.\n", "note")
            return False
        if found.moved:
            lt.write("The same words, in another order.\n", "right")
            lt.write("The order of words is free enough for that to be fine, but it can change what's stressed.\n", "note")
        else:
            lt.write("That's it.\n", "right")
        for mine, its in found.accents:
            lt.write("Only look at the accents of ", "item")
            lt.write(mine, "item", "s_g")
            lt.write(": here it's ", "item")
            lt.write(its + "\n", "item", "s_g")
        if found.moved or len(x.answers) > 1:
            self._answers(lt, x, Compared(found.n if found.moved else 0, True), "The answer" if found.moved else "Answers")
        return True

    def _answers(self, lt, x: Exercise, found: Compared, heading: str):
        """The answer yours was compared with, and then the others."""
        lt.write(heading + "\n", "part")
        text, at = x.answers[found.n], 0
        for start, end in (*found.missing, (len(text), len(text))):
            lt.write(text[at:start], "answer")
            lt.write(text[start:end], "answer", "differs")
            at = end
        lt.write("\n", "answer")
        others = [a for n, a in enumerate(x.answers) if n != found.n]
        if others:
            lt.write("or\n", "note")
            for a in others:
                lt.write(a + "\n", "other")


def answer_tags(t: tk.Text, family: str, s: float):
    """How the lines written by write_answer look."""
    t.tag_configure("right", font=ui_semibold(12), foreground=TEXT, spacing1=int(10 * s), spacing3=int(2 * s))
    t.tag_configure("answer", font=(family, 16), foreground=TEXT, spacing1=int(2 * s), spacing3=int(4 * s))
    t.tag_configure("other", font=(family, 13), foreground=TEXT_DIM, spacing3=int(2 * s))
    t.tag_configure("differs", foreground=GOLD)
    t.tag_raise("differs")
