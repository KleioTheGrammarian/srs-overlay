"""The Practice page's Letters tab: the letters of Greek and Latin and their marks, with how each was said, in plain words
(speech/letters.py), and a quiz on them, a group at a time.

There's nothing to hear yet. A recording of a letter, once there is one, goes where letters.recording() looks for it."""
from __future__ import annotations

import random
import tkinter as tk

from scriptorium.core.first_weeks import LETTERS, FirstWeeks
from scriptorium.lang.languages import LANG_NAMES
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.speech.letters import ALPHABETS, Group, Letter, question
from scriptorium.ui.graph.send import send_button
from scriptorium.ui.library_shelf import panel_width
from scriptorium.ui.scroller import Scroller, wrapped
from scriptorium.ui.theme import (BG, F_LABEL, F_SMALL, F_SMALL_BOLD, F_UI, GOOD, MUTED, SURFACE, SURFACE_HI, TEXT,
                                  TEXT_DIM, WARN, Chip, Clickable, FlatButton, Flow, greek_family, ui_font,
                                  ui_semibold)

TITLE = "Letters"


class Quiz:
    """A group's letters, asked until each has been known. `letter` is the one that's asked now, or None at the end;
    `first` counts those known the first time."""

    def __init__(self, group: Group, rng: random.Random | None = None):
        self.group, self.rng = group, rng or random.Random()
        self.left = list(group.letters)
        self.rng.shuffle(self.left)
        self.missed: set[str] = set()
        self.first = 0
        self.answer = ""                                # what's been answered to this one
        self.choices: list[str] = []
        self._ask()

    @property
    def letter(self) -> Letter | None:
        """The one that's asked."""
        return self.left[0] if self.left else None

    @property
    def right(self) -> bool:
        """Whether it was answered, and rightly."""
        return self.letter is not None and self.answer == self.letter.like

    def _ask(self):
        self.answer = ""
        self.choices = question(self.letter, self.group, self.rng) if self.letter else []

    def say(self, choice: str):
        """Answer. Only the first answer counts."""
        if self.answer or self.letter is None:
            return
        self.answer = choice
        if self.right:
            self.first += self.letter.key not in self.missed
        else:
            self.missed.add(self.letter.key)

    def next(self):
        """Go on to the next one. One that wasn't known comes again, after some others."""
        if not self.answer:
            return
        letter, right = self.left[0], self.right
        del self.left[0]
        if not right:
            self.left.insert(min(4, len(self.left)), letter)
        self._ask()


class LettersPage:
    """The tab. At the left the letters, by group; at the right the one that's chosen, or the quiz."""

    def __init__(self, mgr, parent):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        self.weeks = FirstWeeks(self.app.store)
        self.lang = ""
        self.letter: Letter | None = None
        self.quiz: Quiz | None = None
        self.family = greek_family(self.app.root)
        f = self.frame = tk.Frame(parent, bg=BG, padx=int(6 * s), pady=int(8 * s))
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=1)
        bar = self.bar = Flow(f)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew")
        small = {"font": F_SMALL, "padx": int(10 * s), "pady": int(5 * s)}
        self.lang_chips = {lang: Chip(bar, LANG_NAMES[lang], lambda lang=lang: self.choose_lang(lang), BG, **small)
                           for lang in ALPHABETS}
        self.about = wrapped(f, fg=TEXT_DIM, font=F_UI)
        self.about.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(int(4 * s), int(8 * s)))
        self.scroller = Scroller(f)
        self.scroller.grid(row=2, column=0, sticky="nsew")
        side = self.side = tk.Frame(f, bg=SURFACE, width=int(400 * s), padx=int(18 * s), pady=int(14 * s))
        side.grid(row=2, column=1, sticky="ns", padx=(int(16 * s), 0))
        side.grid_propagate(False)
        side.columnconfigure(0, weight=1)
        side.rowconfigure(0, weight=1)
        f.bind("<Configure>", lambda e: side.config(width=panel_width(e.width, s)))
        self.panel = Scroller(side, bg=SURFACE)
        self.panel.grid(row=0, column=0, sticky="nsew")
        self.tiles: dict[str, tk.Label] = {}

    # ------------------------------------------------------------ the letters
    def refresh(self):
        """Called when the tab is shown."""
        langs = [x for x in self.app.store.languages() if x in ALPHABETS] or list(ALPHABETS)
        lang = self.lang or self.app.store.setting("letters_lang")
        lang = lang if lang in langs else langs[0]
        self.bar.show(*([self.lang_chips[x] for x in langs] if len(langs) > 1 else []))
        if lang != self.lang:
            self._set_lang(lang)

    def choose_lang(self, lang: str):
        """Show this language's letters. It's remembered."""
        self.app.store.set_setting("letters_lang", lang)
        self.lang = ""
        self.refresh()

    def _set_lang(self, lang: str):
        self.lang, self.quiz = lang, None
        for code, chip in self.lang_chips.items():
            chip.set(code == lang)
        alphabet, s, body = ALPHABETS[lang], self.s, self.scroller.body
        self.about.config(text=alphabet.about)
        for w in body.winfo_children():
            w.destroy()
        self.tiles, self.quiz_btns = {}, {}
        for group in alphabet.groups:
            head = tk.Frame(body, bg=BG)
            head.pack(fill="x", pady=(int(8 * s), 0))
            tk.Label(head, text=group.name, bg=BG, fg=TEXT, font=ui_semibold(12), anchor="w").pack(side="left")
            if group.quiz:
                b = self.quiz_btns[group.key] = FlatButton(head, "Quiz me", lambda g=group: self.start_quiz(g), font=F_SMALL,
                                                           padx=int(9 * s), pady=int(3 * s))
                b.pack(side="right", padx=(8, int(8 * s)))
            if group.about:
                wrapped(body, group.about, fg=MUTED, font=F_SMALL).pack(fill="x", padx=(0, int(8 * s)))
            row = Flow(body, gap=int(6 * s))
            row.pack(fill="x", pady=(int(6 * s), int(4 * s)))
            tiles = []
            for x in group.letters:
                t = Clickable(row, text=x.shown, bg=SURFACE, fg=TEXT, font=(self.family, 16), padx=int(11 * s),
                             pady=int(5 * s), cursor="hand2")
                t.bind("<ButtonRelease-1>", lambda e, x=x: self.choose(x))
                self.tiles[x.key] = t
                tiles.append(t)
            row.show(*tiles)
        self.scroller.to_top()
        self.choose(alphabet.groups[0].letters[0])

    def open_letter(self, lang: str, key: str):
        """Show one of a language's letters, by its key."""
        self.choose_lang(lang)
        its = next((x for x in ALPHABETS[lang].letters() if x.key == key), None)
        if its is not None:
            self.choose(its)

    def choose(self, letter: Letter):
        """Show how a letter is said. It ends a quiz."""
        self.quiz, self.letter = None, letter
        self._light(letter.key)
        self._clear()
        self._big(letter)
        self._explain(letter)

    def _light(self, key: str):
        for k, t in self.tiles.items():
            t.config(bg=SURFACE_HI if k == key else SURFACE)

    # ------------------------------------------------------------ the panel
    def _clear(self):
        for w in self.panel.body.winfo_children():
            w.destroy()
        self.panel.to_top()

    def _line(self, text: str, font, fg=TEXT, gap: int = 0) -> tk.Label:
        lbl = wrapped(self.panel.body, text, fg=fg, font=font)
        lbl.pack(fill="x", pady=(int(gap * self.s), 0))
        return lbl

    def _big(self, letter: Letter):
        self._line(letter.shown, (self.family, 34 if len(letter.shown) < 8 else 24))

    def _explain(self, letter: Letter):
        """What's known of a letter, under it."""
        self._line(letter.name, F_LABEL, TEXT_DIM)
        self._line(letter.like[0].upper() + letter.like[1:] + ".", ui_font(13), gap=10)
        if letter.more:
            self._line(letter.more, F_UI, TEXT_DIM, gap=4)
        if letter.often:
            self._line(ALPHABETS[self.lang].often.upper(), F_SMALL_BOLD, MUTED, gap=12)
            self._line(letter.often[0].upper() + letter.often[1:] + ".", F_UI, TEXT_DIM)
        if letter.example:
            self._line("FOR EXAMPLE", F_SMALL_BOLD, MUTED, gap=12)
            self._line(letter.example, (self.family, 17))
            self._line(letter.meaning, F_UI, TEXT_DIM)
        if letter.ipa:
            self._line(f"In phonetic letters: {letter.ipa}", F_SMALL, MUTED, gap=12)
        send_button(self.panel.body, self.app, lambda: NODES["letter"].of(self.lang, letter.key), font=F_SMALL, padx=0).pack(
            anchor="w", pady=(int(10 * self.s), 0))

    # ------------------------------------------------------------ the quiz
    def start_quiz(self, group: Group):
        """Ask a group's letters, one after another."""
        self.quiz = Quiz(group)
        self._show_quiz()

    def _show_quiz(self):
        quiz, s = self.quiz, self.s
        self._light("")
        self._clear()
        letter = quiz.letter
        if letter is None:
            self._finish()
            return
        n = len(quiz.group.letters)
        self._line(f"{quiz.group.name.upper()} · {n - len(quiz.left)} OF {n} DONE", F_SMALL_BOLD, MUTED)
        self._big(letter)
        self._line("What does it mean?" if quiz.group.key == "marks" else "How is it said?", F_UI, TEXT_DIM)
        self.answers = {}
        for choice in quiz.choices:
            b = self.answers[choice] = Clickable(
                self.panel.body, text=choice, bg=SURFACE_HI, fg=TEXT, font=F_UI, anchor="w", justify="left", cursor="hand2",
                padx=int(12 * s), pady=int(7 * s))
            b.bind("<Configure>", lambda e, b=b: b.config(wraplength=max(120, e.width - int(26 * s))))
            b.bind("<ButtonRelease-1>", lambda e, c=choice: self.answer(c))
            b.pack(fill="x", pady=(int(6 * s), 0))

    def answer(self, choice: str):
        """Answer the question, and see what's right."""
        quiz, s = self.quiz, self.s
        if quiz is None or quiz.answer or quiz.letter is None:
            return
        quiz.say(choice)
        for c, b in self.answers.items():
            b.config(cursor="arrow")
            if c == quiz.letter.like:
                b.config(text=f"✓ {c}", fg=GOOD)
            elif c == choice:
                b.config(text=f"✗ {c}", fg=WARN)
            else:
                b.config(fg=MUTED)
        row = tk.Frame(self.panel.body, bg=SURFACE)
        row.pack(fill="x", pady=(int(10 * s), 0))
        self.next_btn = FlatButton(row, "Next", self.next, kind="primary", font=F_SMALL, padx=int(14 * s), pady=int(5 * s))
        self.next_btn.pack(side="left")
        self._line(f"{quiz.letter.name}. {quiz.letter.more}", F_SMALL, TEXT_DIM, gap=10)

    def next(self):
        """Ask the next one."""
        if self.quiz is not None:
            self.quiz.next()
            self._show_quiz()

    def _finish(self):
        """All of them have been known."""
        quiz, s, n = self.quiz, self.s, len(self.quiz.group.letters)
        self._line("Done", ui_semibold(15))
        self._line(f"You knew {'all' if quiz.first == n else quiz.first} {'' if quiz.first == n else 'of the '}{n} the first "
                   "time." + ("" if quiz.first == n else " Once more tomorrow, and they'll stay."), F_UI, TEXT_DIM, gap=4)
        if quiz.group.key == ALPHABETS[self.lang].first:
            self.weeks.tick(self.lang, LETTERS)
        row = tk.Frame(self.panel.body, bg=SURFACE)
        row.pack(fill="x", pady=(int(12 * s), 0))
        small = {"font": F_SMALL, "padx": int(12 * s), "pady": int(5 * s)}
        groups = [g for g in ALPHABETS[self.lang].groups if g.quiz]
        k = groups.index(quiz.group)
        if k + 1 < len(groups):
            g = groups[k + 1]
            FlatButton(row, g.name, lambda: self.start_quiz(g), kind="primary", **small).pack(side="left", padx=(0, 6))
        FlatButton(row, "Again", lambda: self.start_quiz(quiz.group), **small).pack(side="left")

    def languages_changed(self):
        """Settings changed the languages you study."""
        self.lang = ""
