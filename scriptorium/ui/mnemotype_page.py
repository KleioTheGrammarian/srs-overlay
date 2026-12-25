"""The Practice page's MnemoType tab: a timed typing test on a passage from your library.

Pick a length (15, 30, 60 seconds or your own) and a language, then Random or
a text of your own, and type. Each letter takes the colour of what went wrong
with it, white when it's right; a word with every letter right turns gold.
"""
from __future__ import annotations

import json
import math
import random
import time
import tkinter as tk
from tkinter import ttk

from scriptorium.core import mnemotype as mt
from scriptorium.core.look import pick
from scriptorium.lang import greek_keyboards
from scriptorium.lang.languages import LANG_NAMES, lang_of_urn
from scriptorium.texts.library import work_names
from scriptorium.ui import keys
from scriptorium.ui.language_ui import UI
from scriptorium.ui.theme import (BG, F_SMALL, F_SMALL_BOLD, F_UI, MUTED, SURFACE, SURFACE_HI, TEXT, TEXT_DIM,
                                  Clickable, FitLabel, FlatButton, Flow, greek_family, ui_semibold)

DIM = pick("#646669", "#9A9CA2")        # letters not typed yet
GOLD = pick("#E2B714", "#8A6A00")
COLORS = {
    mt.OK: pick("#FFFFFF", TEXT),
    mt.BREATHING: pick("#6BBA6B", "#2E7A32"),
    mt.ACCENT: pick("#6CA0DC", "#1565C0"),
    mt.IOTA: pick("#B07CF0", "#7B3FD6"),
    mt.DIAERESIS: pick("#4FC1C9", "#007680"),
    mt.LENGTH: pick("#E89A3C", "#A85400"),
    mt.CAPITAL: pick("#E07BB0", "#B0307A"),
    mt.WRONG: pick("#CA4754", "#C01828"),
}
NAMES = {mt.OK: "right", mt.BREATHING: "breathing", mt.ACCENT: "accent", mt.IOTA: "iota subscript",
         mt.DIAERESIS: "diaeresis", mt.LENGTH: "long/short mark", mt.CAPITAL: "capital", mt.WRONG: "wrong letter"}
LEGEND = {"grc": (mt.BREATHING, mt.ACCENT, mt.IOTA, mt.DIAERESIS, mt.CAPITAL, mt.WRONG),
          "la": (mt.LENGTH, mt.CAPITAL, mt.WRONG)}
KEYBOARDS = {"grc": greek_keyboards.LAYOUTS, "la": ()}     # the keyboard cheatsheet's layouts (none: no button)
LENGTHS = ("15", "30", "60", "custom", "challenge")
AHEAD = 60                  # words kept ready past the one you're typing
PICK = "Choose a text…"


class MnemoTypePage:
    """The typing test's tab. The test itself, its clock and its marking are in core/mnemotype.py; this shows
    it and passes the keys on."""

    def __init__(self, mgr, parent):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        self.family = greek_family(self.app.root)
        self.test: mt.Test | None = None
        self.work: dict | None = None       # the text being typed (None: the built-in sample)
        self.random_pick = True
        self.lines: list[tuple[int, str, str]] = []
        self.start_at = (0, 0)              # where this test began: (line, word in the line)
        self.source: mt.Source | None = None
        self.where: list[tuple[int, int]] = []     # where each loaded word came from
        self.offsets: list[int] = []        # where each word starts in the text box
        self.end_offset = 0
        self.top_line = -1
        self.tick_job = None
        self.choices: list[dict] = []

        f = self.frame = tk.Frame(parent, bg=BG, padx=int(6 * s), pady=int(8 * s))
        f.columnconfigure(0, weight=1)
        head = tk.Frame(f, bg=BG)
        head.grid(row=0, column=0, sticky="ew")
        tk.Label(head, text="Type a passage from your texts against the clock.", bg=BG, fg=MUTED, font=F_UI).pack(
            side="left")
        self.keys_btn = FlatButton(head, "Keyboard cheatsheet", self.open_keyboards, kind="normal", font=F_SMALL,
                                   pady=4)

        # length, language, text
        bar = tk.Frame(f, bg=BG)
        bar.grid(row=1, column=0, sticky="ew", pady=(int(16 * s), 0))
        self.time_box = tk.Frame(bar, bg=BG)
        self.time_box.pack(side="left")
        tk.Label(self.time_box, text="TIME", bg=BG, fg=MUTED, font=F_SMALL_BOLD).pack(side="left", padx=(0, 6))
        self.time_chips = {k: self._chip(self.time_box, k + "s" if k.isdigit() else k,
                                         lambda k=k: self.set_length(k)) for k in LENGTHS}
        self.custom_box = tk.Frame(self.time_box, bg=BG)
        self.custom = ttk.Spinbox(self.custom_box, from_=5, to=3600, increment=5, width=5, font=F_UI,
                                  command=self._custom_changed)
        self.custom.set(self.app.store.setting("mnemotype_custom"))
        self.custom.pack(side="left", padx=(4, 3))
        tk.Label(self.custom_box, text="seconds", bg=BG, fg=MUTED, font=F_SMALL).pack(side="left")
        for ev in ("<Return>", "<FocusOut>"):
            self.custom.bind(ev, lambda e: self._custom_changed())
        self.lang_box = tk.Frame(bar, bg=BG)            # shown when you study both languages
        tk.Label(self.lang_box, text="LANGUAGE", bg=BG, fg=MUTED, font=F_SMALL_BOLD).pack(
            side="left", padx=(int(26 * s), 6))
        self.lang_chips: dict[str, tk.Label] = {}
        which = tk.Frame(bar, bg=BG)                    # in a narrow window the list of texts is what's narrower
        which.pack(side="right", padx=(int(8 * s), 0))
        which.columnconfigure(1, weight=1)
        self.pick = ttk.Combobox(which, state="readonly", width=36, font=F_UI)
        self.pick.set(PICK)
        self.pick.bind("<<ComboboxSelected>>", lambda e: self.pick_text())
        self.pick.grid(row=0, column=1, sticky="ew")
        FlatButton(which, "Random", self.new_random, kind="primary", font=F_SMALL, pady=4).grid(
            row=0, column=0, padx=(0, 8))

        info = tk.Frame(f, bg=BG)
        info.grid(row=2, column=0, sticky="ew", pady=(int(22 * s), 0))
        self.source_lbl = tk.Label(info, bg=BG, fg=TEXT_DIM, font=F_UI, anchor="w")
        self.source_lbl.pack(side="left")
        self.again_lbl = FitLabel(info, bg=BG, fg=MUTED, font=F_SMALL)
        self.again_lbl.pack(side="right")
        self.again_lbl.say("Tab starts again")

        hud = tk.Frame(f, bg=BG)
        hud.grid(row=3, column=0, sticky="ew", pady=(int(6 * s), int(4 * s)))
        self.time_lbl = tk.Label(hud, bg=BG, fg=GOLD, font=ui_semibold(24), width=5, anchor="w")
        self.time_lbl.pack(side="left")
        self.delta_lbl = tk.Label(hud, bg=BG, font=ui_semibold(12), width=6, anchor="w")
        self.delta_lbl.pack(side="left", anchor="s", pady=(0, 6))     # challenge: time won or lost
        self.delta_job = None
        self.combo_lbl = self._stat(hud, "combo")
        self.score_lbl = self._stat(hud, "score")

        t = self.text = tk.Text(f, height=3, width=40, wrap="word", bg=BG, fg=DIM, relief="flat", bd=0,
                                highlightthickness=0, font=(self.family, 21), padx=int(4 * s), pady=int(2 * s),
                                spacing1=int(4 * s), spacing3=int(12 * s), cursor="arrow", insertwidth=0,
                                exportselection=False, selectbackground=BG, selectforeground=DIM,
                                inactiveselectbackground=BG, takefocus=1)
        t.grid(row=4, column=0, sticky="ew")
        t.tag_configure("current", background=SURFACE)
        for kind, color in COLORS.items():
            t.tag_configure(kind, foreground=color)
        t.tag_configure("gold", foreground=GOLD)
        t.tag_configure("cursor", underline=True)
        try:
            t.tag_configure("cursor", underlinefg=GOLD)
        except tk.TclError:                 # Tk older than 8.6.6
            pass
        self.tags = ("current", "gold", "cursor") + tuple(COLORS)
        t.bind("<Key>", self._key)
        t.bind("<BackSpace>", lambda e: self._backspace(False))
        keys.bind(t, "test.word", lambda e: self._backspace(True))
        keys.bind(t, "test.again", lambda e: (self.restart(), "break")[1])
        for ev in ("<Button-1>", "<Double-Button-1>", "<Triple-Button-1>", "<B1-Motion>"):
            t.bind(ev, lambda e: (t.focus_set(), "break")[1])
        t.bind("<FocusIn>", lambda e: self._show_status())
        t.bind("<FocusOut>", lambda e: self._show_status())
        t.bind("<Configure>", lambda e: self._scroll(force=True))
        t.configure(state="disabled")

        self.legend = Flow(f, gap=int(12 * s))
        self.legend.grid(row=5, column=0, sticky="ew", pady=(int(10 * s), 0))
        self.rules = tk.Label(f, bg=BG, fg=TEXT_DIM, font=F_SMALL, anchor="w", justify="left")
        self.rules.grid(row=6, column=0, sticky="ew", pady=(int(6 * s), 0))
        self.rules.bind("<Configure>", lambda e: self.rules.config(wraplength=max(200, e.width - 4)))
        self.status = tk.Label(f, bg=BG, fg=MUTED, font=F_SMALL, anchor="w")
        self.status.grid(row=7, column=0, sticky="w", pady=(int(4 * s), 0))

        self.results = tk.Frame(f, bg=BG)
        self.results.grid(row=8, column=0, sticky="ew", pady=(int(18 * s), 0))
        self.results.grid_remove()

        self._mark(self.time_chips, self.app.store.setting("mnemotype_seconds"))
        self._show_custom()
        self.test_lang = ""
        self.languages_changed()

    # ------------------------------------------------------------ small parts
    def _chip(self, parent, text, command) -> tk.Label:
        c = Clickable(parent, text=text, bg=BG, fg=MUTED, font=F_SMALL_BOLD, cursor="hand2",
                     padx=int(10 * self.s), pady=int(3 * self.s))
        c.pack(side="left", padx=(0, 2))
        c.bind("<ButtonRelease-1>", lambda e: command())
        return c

    @staticmethod
    def _mark(chips: dict, key: str):
        for k, c in chips.items():
            c.config(bg=SURFACE_HI if k == key else BG, fg=TEXT if k == key else MUTED)

    def _stat(self, parent, caption) -> tk.Label:
        box = tk.Frame(parent, bg=BG)
        box.pack(side="left", padx=(int(26 * self.s), 0))
        value = tk.Label(box, bg=BG, fg=TEXT, font=ui_semibold(16))
        value.pack(side="left", anchor="s")
        tk.Label(box, text=caption, bg=BG, fg=MUTED, font=F_SMALL).pack(side="left", anchor="s",
                                                                       padx=(5, 0), pady=(0, 4))
        return value

    def _idx(self, offset: int) -> str:
        return f"1.0+{offset}c"

    # ------------------------------------------------------------ choices
    def lang(self) -> str:
        """The language to type: the one picked, if it's one you study, otherwise the first that is."""
        langs = self.app.store.languages()
        lang = self.app.store.setting("mnemotype_lang")
        return lang if lang in langs else langs[0]

    def challenge(self) -> bool:
        """Whether challenge mode is picked."""
        return self.app.store.setting("mnemotype_seconds") == "challenge"

    def seconds(self) -> int:
        """How long a test is, as picked. In challenge mode, the seconds it starts with."""
        if self.challenge():
            return int(mt.CHALLENGE_START)
        if self.app.store.setting("mnemotype_seconds") == "custom":
            return self._custom_seconds()
        return self.app.store.setting_int("mnemotype_seconds")

    def _custom_seconds(self) -> int:
        try:
            return max(5, min(3600, int(float(self.app.store.setting("mnemotype_custom")))))
        except ValueError:
            return 120

    def set_length(self, key: str):
        """Pick a length: seconds as text, "custom" or "challenge". The test starts over."""
        self.app.store.set_setting("mnemotype_seconds", key)
        self._mark(self.time_chips, key)
        self._show_custom()
        self._show_rules()
        self.restart()

    def _show_custom(self):
        if self.app.store.setting("mnemotype_seconds") == "custom":
            self.custom_box.pack(side="left", after=self.time_chips["custom"])
        else:
            self.custom_box.pack_forget()

    def _custom_changed(self):
        try:
            value = max(5, min(3600, int(float(self.custom.get()))))
        except ValueError:
            value = self._custom_seconds()
        self.custom.set(value)
        if value != self._custom_seconds():
            self.app.store.set_setting("mnemotype_custom", value)
            if self.app.store.setting("mnemotype_seconds") == "custom":
                self.restart()

    def set_lang(self, lang: str):
        """Pick the language to type."""
        if lang == self.lang():
            return
        self.app.store.set_setting("mnemotype_lang", lang)
        self.languages_changed()

    def languages_changed(self):
        """The languages you study changed (Settings), or the language here did."""
        langs = self.app.store.languages()
        for c in self.lang_chips.values():
            c.destroy()
        self.lang_chips = {k: self._chip(self.lang_box, LANG_NAMES[k], lambda k=k: self.set_lang(k))
                           for k in langs}
        self._mark(self.lang_chips, self.lang())
        if len(langs) > 1:
            self.lang_box.pack(side="left", after=self.time_box)
        else:
            self.lang_box.pack_forget()
        if KEYBOARDS[self.lang()]:
            self.keys_btn.pack(side="right", pady=(4, 0))
        else:
            self.keys_btn.pack_forget()
        self.legend.show()
        items = []
        for w in self.legend.winfo_children():
            w.destroy()
        for kind in (mt.OK, "gold") + LEGEND[self.lang()]:
            color = GOLD if kind == "gold" else COLORS[kind]
            name = "whole word right" if kind == "gold" else NAMES[kind]
            if kind == mt.CAPITAL and (like := UI[self.lang()].like_capitals):
                name = f"capital or {like}"
            one = tk.Frame(self.legend, bg=BG)
            tk.Label(one, text="■", bg=BG, fg=color, font=F_SMALL).pack(side="left")
            tk.Label(one, text=name, bg=BG, fg=MUTED, font=F_SMALL).pack(side="left", padx=(2, 0))
            items.append(one)
        self.legend.show(*items)
        self._show_rules()
        self._fill_choices()
        if self.test is None or self.test_lang != self.lang():
            self.new_random()

    def _show_rules(self):
        """Challenge mode's rules, under the colours, for the language you're typing."""
        if not self.challenge():
            self.rules.grid_remove()
            return
        costs: dict[float, list[str]] = {}
        for kind in LEGEND[self.lang()]:
            like = UI[self.lang()].like_capitals if kind == mt.CAPITAL else ""
            name = f"{NAMES[kind]} (or {like})" if like else NAMES[kind]
            costs.setdefault(mt.CHALLENGE_COST[kind], []).append(name)
        lost = "  ·  ".join(f"{' or '.join(names)} −{cost:g} s" for cost, names in
                            sorted(costs.items(), reverse=True))
        self.rules.config(text=f"Challenge: you start with {mt.CHALLENGE_START:g} seconds. Every key of a right "
                               f"letter (each diacritic is a key too) and every space adds "
                               f"{mt.CHALLENGE_GAIN:g} s, worth half as much every {mt.CHALLENGE_HALF_LIFE:g} "
                               f"seconds, so every run ends. Mistakes cost:  {lost}")
        self.rules.grid()

    def open_keyboards(self):
        """Open the keyboard cheatsheet: how to type the language's letters on each system's keyboards."""
        from scriptorium.ui.keyboard_sheet import KeyboardSheet
        KeyboardSheet.show(self.app, KEYBOARDS[self.lang()], self.mgr.top)

    def _works(self) -> list[dict]:
        return [w for w in self.app.library.works() if lang_of_urn(w["urn"]) == self.lang()]

    def _fill_choices(self):
        self.choices = self._works()
        self.pick.configure(values=[" — ".join(filter(None, work_names(w))) for w in self.choices])

    # ------------------------------------------------------------ starting a test
    def new_random(self):
        """Start a test somewhere in one of your texts, or on the built-in sample if there are none."""
        works = self._works()
        if not works:
            self.random_pick = True
            self.begin(None, [(0, "", mt.SAMPLES[self.lang()])], 0, 0)
            return
        work = random.choice(works)
        lines = self.app.library.lines(work["urn"])
        self.random_pick = True
        self.pick.set(PICK)
        self.begin(work, lines, mt.random_start(lines), 0)

    def pick_text(self):
        """Start a test on the text picked from the list, where you stopped in it last time."""
        i = self.pick.current()
        self.pick.selection_clear()
        if not 0 <= i < len(self.choices):
            return
        work = self.choices[i]
        lines = self.app.library.lines(work["urn"])
        place = self._places().get(work["urn"])          # where you stopped last time: [seq, word]
        line = next((k for k, row in enumerate(lines) if place and row[0] == place[0]), None)
        self.random_pick = False
        self.begin(work, lines, line or 0, place[1] if line is not None else 0)
        self.frame.after(50, self.text.focus_set)        # not the list: typing goes to the text

    def restart(self):
        """The same words again, from the top (Tab)."""
        if self.lines:
            self.begin(self.work, self.lines, *self.start_at)

    def next_passage(self):
        """Carry on from where the last test stopped."""
        test = self.test
        if test is None:
            return
        if self._at_end():
            if self.random_pick:            # the end of the text
                self.new_random()
            else:
                self.begin(self.work, self.lines, 0, 0)
            return
        self.begin(self.work, self.lines, *self.where[test.word])

    def _at_end(self) -> bool:
        """The test ran to the end of the text."""
        test = self.test
        return not test.more_coming and test.finished_words == len(test.words)

    def begin(self, work: dict | None, lines: list, line: int, word: int):
        """Get a test ready on these lines of a text, from this word of this line. The clock starts with the
        first key. With None for the work, it's the built-in sample."""
        self._stop_clock()
        if line >= len(lines):
            line, word = 0, 0
        self.work, self.lines, self.start_at = work, lines, (line, word)
        self.test_lang = self.lang()
        self.source = mt.Source(lines, line, word)
        words, self.where = self.source.take(120)
        if not words:                       # nothing typeable left: from the top
            self.source = mt.Source(lines, 0, 0)
            self.start_at = (0, 0)
            words, self.where = self.source.take(120)
        self.test = mt.Test(words or ["…"], self.seconds(), more_coming=not self.source.exhausted,
                            challenge=self.challenge())
        self.results.grid_remove()
        self._build()
        if work is None:
            self.source_lbl.config(text=f"No {LANG_NAMES[self.lang()]} texts in your library yet: a sample "
                                        "to start with. Import texts on the Library page.")
        else:
            author, title = work_names(work)
            cite = lines[line][1] if line < len(lines) else ""
            self.source_lbl.config(text=("Random: " if self.random_pick else "")
                                   + f"{author}, {title}" + (f"  {cite}" if cite else ""))
        self.again_lbl.fit()
        if self.mgr.showing("typing"):
            self.text.focus_set()

    # ------------------------------------------------------------ the text box
    def _build(self):
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        self.offsets, self.end_offset = [], 0
        self._append(0)
        t.configure(state="disabled")
        self.top_line = -1
        self._paint(0)
        self._scroll(force=True)
        self._hud()
        self._show_status()

    def _append(self, first: int):
        """Put words first… of the test into the text box."""
        t = self.text
        for target in self.test.targets[first:]:
            self.offsets.append(self.end_offset)
            word = "".join(target)
            t.insert("end", word + " ")
            self.end_offset += len(word) + 1

    def _paint(self, i: int):
        """Colour word i: gold when it's done and right, else each letter by what went wrong."""
        test, t = self.test, self.text
        start = self.offsets[i]
        lengths = [len(x) for x in test.targets[i]]
        end = start + sum(lengths)
        for tag in self.tags:
            t.tag_remove(tag, self._idx(start), self._idx(end + 1))
        if test.perfect(i):
            t.tag_add("gold", self._idx(start), self._idx(end))
            return
        done = test.typed[i] if i < len(test.typed) else []
        pos = start
        for j, n in enumerate(lengths):
            if j < len(done):
                t.tag_add(done[j].kind, self._idx(pos), self._idx(pos + n))
            pos += n
        if i == test.word and test.ended is None:
            t.tag_add("current", self._idx(start), self._idx(end))
            at = start + sum(lengths[:len(done)])
            t.tag_add("cursor", self._idx(at), self._idx(at + (lengths[len(done)] if len(done) < len(lengths) else 1)))

    def _scroll(self, force: bool = False):
        """Keep the word you're typing on the second line once the first is done."""
        if self.test is None or not self.offsets:
            return
        t = self.text
        t.update_idletasks()
        n = t.count("1.0", self._idx(self.offsets[self.test.word]), "displaylines")
        n = (n[0] if isinstance(n, tuple) else n) or 0
        top = max(0, n - 1)
        if top != self.top_line or force:
            t.yview_moveto(0)
            t.yview_scroll(top, "units")
            self.top_line = top

    def _hud(self):
        test = self.test
        left = test.time_left(time.monotonic())
        self.time_lbl.config(text=f"{left:.1f}" if test.challenge else str(math.ceil(left)))
        self.combo_lbl.config(text=f"{test.combo}x")
        self.score_lbl.config(text=f"{test.score:,}")

    def _show_status(self):
        test = self.test
        if test is None or test.ended is not None:
            text = ""
        elif self.text.focus_get() is not self.text:
            text = "Click the text to type."
        elif test.started is None:
            text = "The clock starts with your first letter."
        else:
            text = ""
        self.status.config(text=text)

    # ------------------------------------------------------------ typing
    def _key(self, e):
        ch = e.char
        if ch == "\t":                      # (nothing to type, if it isn't a shortcut)
            return "break"
        if not ch or any(ord(c) < 32 or ord(c) == 127 for c in ch):
            return None                     # shortcuts (Ctrl+F…) go on to the window
        test = self.test
        if test is None or test.ended is not None:
            return "break"
        before, started, bank = test.word, test.started is not None, test.bank
        if test.type(ch, time.monotonic()):
            if not started:
                self._start_clock()
            self._show_delta(test.bank - bank)
            self._changed(before)
        return "break"

    def _backspace(self, whole_word: bool):
        test = self.test
        if test is not None:
            bank = test.bank
            if test.backspace(whole_word):
                self._show_delta(test.bank - bank)
                self._changed(test.word)
        return "break"

    def _show_delta(self, change: float):
        """Challenge mode: flash the time just won (green) or lost (red) by the clock."""
        if abs(change) < 0.005:
            return
        self.delta_lbl.config(text=f"{change:+.2f}".replace("-", "−"),
                              fg=COLORS[mt.BREATHING] if change > 0 else COLORS[mt.WRONG])
        if self.delta_job is not None:
            self.frame.after_cancel(self.delta_job)
        self.delta_job = self.frame.after(700, lambda: self.delta_lbl.config(text=""))

    def _changed(self, before: int):
        test = self.test
        if test.more_coming and len(test.words) - test.word < AHEAD // 2:
            first = len(test.words)
            words, where = self.source.take(AHEAD)
            test.add_words(words, more_coming=not self.source.exhausted)
            self.where += where
            self.text.configure(state="normal")
            self._append(first)
            self.text.configure(state="disabled")
        for i in range(before, min(test.word, len(test.words) - 1) + 1):
            self._paint(i)
        self._hud()
        if test.ended is not None:
            self._finished()
        elif test.word != before:
            self._scroll()

    # ------------------------------------------------------------ the clock
    def _start_clock(self):
        self.app.typing = True              # no card pop-ups in the middle of a test
        self._show_status()
        self._tick()

    def _tick(self):
        self.tick_job = None
        test = self.test
        if test is None or test.ended is not None or test.started is None:
            return
        now = time.monotonic()
        if test.time_left(now) <= 0:
            test.finish(now)
            self._paint(test.word)
            self._hud()
            self._finished()
            return
        self._hud()
        self.tick_job = self.frame.after(50 if test.challenge else 100, self._tick)

    def _stop_clock(self):
        if self.tick_job is not None:
            self.frame.after_cancel(self.tick_job)
            self.tick_job = None
        self.app.typing = False

    # ------------------------------------------------------------ the end
    def _places(self) -> dict:
        try:
            return json.loads(self.app.store.setting("mnemotype_places"))
        except ValueError:
            return {}

    def _bests(self) -> dict:
        try:
            return json.loads(self.app.store.setting("mnemotype_best"))
        except ValueError:
            return {}

    def _finished(self):
        self._stop_clock()
        test = self.test
        self._paint(test.word)
        self._show_status()
        if self.work is not None and not self.random_pick:      # remember where you stopped
            line, word = (0, 0) if self._at_end() else self.where[test.word]
            places = self._places()
            places[self.work["urn"]] = [self.lines[line][0], word]
            self.app.store.set_setting("mnemotype_places", json.dumps(places))
        self._show_results(test.results())

    def _show_results(self, r: dict):
        box = self.results
        for w in box.winfo_children():
            w.destroy()
        top = tk.Frame(box, bg=BG)
        top.pack(anchor="w")
        if r["challenge"]:                  # how long you lasted, and your best in this language
            bests = self._bests()
            best = bests.get(self.test_lang, 0.0)
            if r["lasted"] > best:
                bests[self.test_lang] = round(r["lasted"], 1)
                self.app.store.set_setting("mnemotype_best", json.dumps(bests))
            tk.Label(top, text=f"{r['lasted']:.1f}", bg=BG, fg=GOLD, font=ui_semibold(30)).pack(side="left")
            tk.Label(top, text="new best!" if r["lasted"] > best and best else
                     "seconds" + (f" (best {best:.1f})" if best else ""), bg=BG, fg=MUTED, font=F_UI).pack(
                side="left", anchor="s", padx=(4, 24), pady=(0, 8))
        wpm_color = TEXT if r["challenge"] else GOLD
        tk.Label(top, text=f"{r['wpm']:.0f}", bg=BG, fg=wpm_color, font=ui_semibold(30)).pack(side="left")
        tk.Label(top, text="wpm", bg=BG, fg=MUTED, font=F_UI).pack(side="left", anchor="s", padx=(4, 24), pady=(0, 8))
        tk.Label(top, text=f"{r['accuracy']:.0f}%", bg=BG, fg=TEXT, font=ui_semibold(30)).pack(side="left")
        tk.Label(top, text="accuracy", bg=BG, fg=MUTED, font=F_UI).pack(side="left", anchor="s", padx=(4, 24),
                                                                       pady=(0, 8))
        tk.Label(top, text=f"score {r['score']:,}  ·  best combo {r['best_combo']}x  ·  "
                           f"{r['words']} word{'s' if r['words'] != 1 else ''} in gold  ·  raw {r['raw']:.0f} wpm",
                 bg=BG, fg=TEXT_DIM, font=F_UI).pack(side="left", anchor="s", pady=(0, 8))
        counts = tk.Frame(box, bg=BG)
        counts.pack(anchor="w", pady=(2, 0))
        for kind in COLORS:
            n = r["counts"].get(kind, 0)
            if n or kind == mt.OK:
                tk.Label(counts, text="■", bg=BG, fg=COLORS[kind], font=F_SMALL).pack(side="left")
                tk.Label(counts, text=f"{n} {NAMES[kind]}", bg=BG, fg=MUTED, font=F_SMALL).pack(
                    side="left", padx=(2, 12))
        btns = tk.Frame(box, bg=BG)
        btns.pack(anchor="w", pady=(int(12 * self.s), 0))
        FlatButton(btns, "Next passage", self.next_passage, kind="primary").pack(side="left")
        FlatButton(btns, "Start again", self.restart).pack(side="left", padx=(8, 0))
        FlatButton(btns, "Random", self.new_random, kind="ghost").pack(side="left", padx=(8, 0))
        box.grid()

    # ------------------------------------------------------------ the manager
    def refresh(self):
        """Shown, or the cards changed: keep the test, update the list of texts."""
        self._fill_choices()
        if self.test is None:
            self.new_random()
        focus = self.frame.focus_get()
        if focus is None or not str(focus).startswith(str(self.frame)):
            self.text.focus_set()
