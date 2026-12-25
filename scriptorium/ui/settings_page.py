"""The Settings page."""
from __future__ import annotations

import json
import os
import time
import tkinter as tk
import zipfile
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from scriptorium.core import backups, look, pace
from scriptorium.core.first_weeks import FirstWeeks
from scriptorium.core.scheduler import format_gap
from scriptorium.core.vocab import (CASE_COLORS, LEVEL_HINTS, LEVEL_NAMES, POS_COLORS, case_colors, level_colors,
                                    my_case_colors, my_pos_colors, pos_colors)
from scriptorium.lang.languages import LANGUAGES, LANG_NAMES
from scriptorium.lang.parses import CASE_NAMES, WORD_CLASSES, word_classes
from scriptorium.startup import another_copy, set_start_at_sign_in, starts_at_sign_in
from scriptorium.ui import pack_windows
from scriptorium.ui.dialogs import CreditsWindow
from scriptorium.ui.graph_settings import GraphSettings
from scriptorium.ui.keys_page import KeysPage
from scriptorium.ui.language_ui import UI
from scriptorium.ui.own_schedule import OwnSchedule
from scriptorium.ui.platform import notches, system
from scriptorium.ui.restore_dialog import RestoreDialog
from scriptorium.ui.scroller import wrapped
from scriptorium.ui.theme import (BG, F_SMALL, F_SMALL_BOLD, F_TITLE, F_UI, LINE, MUTED, TEXT, TEXT_DIM, Chip,
                                  FlatButton, Flow, by_key, ui_semibold)
from scriptorium.ui.two_computers import TwoComputers
from scriptorium.version import VERSION

if TYPE_CHECKING:
    from scriptorium.ui.manager import Manager


SYSTEM_NAMES = {"Windows": "Windows", "Mac": "the Mac", "Linux": "the desktop"}


# the categories, in the order of the list at the left
CATEGORIES = {"general": "General", "appearance": "Appearance", "colours": "Colours", "popups": "Pop-ups",
              "reviews": "Reviews", "reading": "Reading", "graph": "Notes graph",
              "shortcuts": "Shortcuts", "data": "Your data",
              "computers": "Two computers", "packs": "Class packs", "about": "Updates and about"}
WIDE = 560                                      # how wide a text is at most, at 100%


class SettingsPage:
    """The Settings page: its categories at the left, and the one you chose beside them. Each setting is saved as soon as it's
    changed, so there's no Save button."""

    def __init__(self, mgr: Manager, parent):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        self.weeks = FirstWeeks(self.app.store)
        outer = self.frame = tk.Frame(parent, bg=BG, padx=int(22 * s), pady=int(16 * s))
        outer.columnconfigure(1, weight=1)
        outer.rowconfigure(1, weight=1)
        tk.Label(outer, text="Settings", bg=BG, fg=TEXT, font=F_TITLE).grid(row=0, column=0, columnspan=2, sticky="w",
                                                                           pady=(0, int(12 * s)))
        left = tk.Frame(outer, bg=BG)
        left.grid(row=1, column=0, sticky="n", padx=(0, int(20 * s)))
        self.chips = {}
        for key, name in CATEGORIES.items():
            c = self.chips[key] = Chip(left, name, lambda k=key: self.show_category(k), BG, anchor="w", font=F_UI,
                                       padx=int(10 * s), pady=int(5 * s))
            c.pack(fill="x", pady=(0, 1))
        self._build_scroller(outer)
        self.bodies: dict[str, tk.Frame] = {}
        for key in CATEGORIES:
            body = self.bodies[key] = tk.Frame(self.inside, bg=BG)
            body.columnconfigure(1, weight=1)
            tk.Label(body, text=CATEGORIES[key], bg=BG, fg=TEXT, font=ui_semibold(13)).grid(row=0, column=0, columnspan=2,
                                                                                            sticky="w", pady=(0, int(6 * s)))
            self.row = 1
            getattr(self, f"_{key}")(body)
        self.category = ""
        self.show_category("general")

    def _build_scroller(self, outer):
        """The part that scrolls, as a category can be taller than the window."""
        s = self.s
        wrap = tk.Frame(outer, bg=BG)
        wrap.grid(row=1, column=1, sticky="nsew")
        canvas = self.canvas = tk.Canvas(wrap, bg=BG, highlightthickness=0, bd=0, width=10)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        f = self.inside = tk.Frame(canvas, bg=BG)
        item = canvas.create_window(0, 0, window=f, anchor="nw")
        self._fitting = None

        def fit(_=None):
            canvas.configure(scrollregion=(0, 0, f.winfo_reqwidth(), f.winfo_reqheight()))
            if f.winfo_reqheight() > canvas.winfo_height() > 1:
                if not sb.winfo_ismapped():
                    sb.pack(side="right", fill="y", before=canvas)
            elif sb.winfo_ismapped():
                sb.pack_forget()
                canvas.yview_moveto(0)
            if self._fitting is None:
                self._fitting = canvas.after_idle(self._wrap_all)

        def wheel(e):
            if not isinstance(e.widget, tk.Misc) or not str(e.widget).startswith(str(canvas)):
                return                          # (somewhere else: another page or window)
            if sb.winfo_ismapped() and e.widget.winfo_class() not in ("TCombobox", "Spinbox", "TSpinbox"):
                canvas.yview_scroll(int(-notches(e)) * 3, "units")

        self._fit = fit
        f.bind("<Configure>", fit)
        canvas.bind("<Configure>", lambda e: (canvas.itemconfigure(item, width=e.width), fit()))
        canvas.bind_all("<MouseWheel>", wheel, add="+")

    def fit(self):
        """There's more in the part that scrolls, or less. (Tk only says so by itself of what's in view.)"""
        self.inside.update_idletasks()
        self._fit()

    def see(self, widget: tk.Widget):
        """Scroll down till all of a widget in the category is in view, if it isn't."""
        self.fit()
        room, whole = self.canvas.winfo_height(), max(1, self.inside.winfo_reqheight())
        end = widget.winfo_rooty() - self.inside.winfo_rooty() + widget.winfo_height() + int(8 * self.s)
        if end > self.canvas.canvasy(0) + room > 1:
            self.canvas.yview_moveto((end - room) / whole)

    def _wrap_all(self):
        """The texts go on to the next line where the window is narrow."""
        self._fitting = None
        if not self.canvas.winfo_exists():
            return
        wide = max(int(200 * self.s), min(int(WIDE * self.s), self.canvas.winfo_width() - int(8 * self.s)))

        def go(w):
            for c in w.winfo_children():
                if c.winfo_class() == "Label" and int(str(c.cget("wraplength"))) > int(400 * self.s) or \
                        getattr(c, "_wraps", False):
                    c._wraps = True
                    if int(str(c.cget("wraplength"))) != wide:
                        c.config(wraplength=wide)
                go(c)
        go(self.bodies[self.category])
        if self.category == "shortcuts":                # (the keys not too far from what they're for)
            self.shortcuts.grid_configure(padx=(0, max(0, self.canvas.winfo_width() - int((WIDE + 80) * self.s))))

    def show_category(self, key: str):
        """Show one of the categories."""
        if key == self.category:
            return
        if self.category:
            self.bodies[self.category].pack_forget()
        self.category = key
        for k, chip in self.chips.items():
            chip.set(k == key)
        if key == "shortcuts":
            self.shortcuts.build()
        self.bodies[key].pack(fill="x")
        self.canvas.yview_moveto(0)
        self._wrap_all()
        self.fit()

    def _general(self, body):
        """What you study, and how the app starts."""
        s = self.s
        store = self.app.store
        self._section(body, "Languages I study")
        langs = store.languages()
        self.lang_vars = {l: tk.BooleanVar(value=l in langs) for l in LANGUAGES}
        wrap = tk.Frame(body, bg=BG)
        wrap.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=4)
        for key, l in LANGUAGES.items():
            ttk.Checkbutton(wrap, text=l.full_name, variable=self.lang_vars[key],
                            command=lambda k=key: self._set_languages(k)).pack(side="left", padx=(0, 18))
        self.row += 1
        tk.Label(body, text="The Library, Dictionaries, Grammars and Practice show only these languages. "
                            "Your cards stay as they are.", bg=BG, fg=MUTED, font=F_SMALL, justify="left",
                 wraplength=int(560 * s)).grid(row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1

        self.first_weeks = tk.BooleanVar(value=self.weeks.shown(self.app.vocab))
        self._check(body, "Show First weeks, the steps for somebody new to a language", self.first_weeks,
                    self._toggle_first_weeks)
        self._section(body, system.NAME)
        self.startup = tk.BooleanVar(value=starts_at_sign_in())
        self._check(body, "Start Scriptorium when you sign in", self.startup, self._toggle_startup)
        self.other_copy = tk.Label(body, bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(560 * s))
        self.other_copy.grid(row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1
        self.show_startup()
        # where no tray shows the app's icon (a Linux desktop without one), there's no other way to quit
        self.no_tray = tk.Frame(body, bg=BG)
        tk.Label(self.no_tray, text="Nothing here shows Scriptorium's icon, so it keeps running when its window "
                                    "is closed: start it again to get the window back. To stop it:",
                 bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(560 * s)).pack(anchor="w")
        FlatButton(self.no_tray, "Quit Scriptorium", lambda: self.app.quit()).pack(anchor="w", pady=(6, 0))
        self.no_tray.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(4, 8))
        self.no_tray.grid_remove()
        self.row += 1

    def _appearance(self, body):
        """Dark or light, and how large."""
        s = self.s
        self._label(body, "Theme")
        self.themes = {look.DARK: "Dark", look.LIGHT: "Light", look.SYSTEM: f"The same as {SYSTEM_NAMES[system.NAME]}"}
        self.theme = self._choice(body, "theme", self.themes)
        self._label(body, "Size of everything")
        self.size = self._choice(body, "text_size", {str(p): f"{p}%" + (" (usual)" if p == 100 else "")
                                                     for p in self.app.sizes})
        again = self.again = tk.Frame(body, bg=BG)      # shown when what's chosen isn't what's on the screen
        again.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(int(4 * s), 0))
        FlatButton(again, "Restart now", self.restart, kind="primary").pack(side="left")
        tk.Label(again, text="This takes effect when Scriptorium starts again.", bg=BG, fg=TEXT_DIM, font=F_SMALL
                 ).pack(side="left", padx=(12, 0))
        self.row += 1
        tk.Label(body, text="The reader's own text size (A− and A+ at its top) is on top of this one. Colours you've "
                            "chosen yourself are kept for each theme.",
                 bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(560 * s)
                 ).grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.row += 1
        self.show_look()

    def _colours(self, body):
        """What words are coloured in the reader, in its three ways."""
        s = self.s
        self._section(body, "Reader colours")
        tk.Label(body, text="Words in the reader are coloured by how well you know them, and the Library's "
                            "bars use the same colours. Click a colour to change it.",
                 bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(560 * s)
                 ).grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self.row += 1
        self.swatches = []
        for lvl in range(5):
            _, _, sw, code = self._swatch(body, LEVEL_NAMES[lvl], LEVEL_HINTS[lvl], lambda l=lvl: self.pick_color(l))
            self.swatches.append((sw, code))
        self.sample = self._sample_box(body)    # how they look on the reader's page, one word for each level
        self._usual_colors(body, lambda: self.save_colors([""] * 5))

        self._section(body, "Case colours")
        tk.Label(body, text="The Colours button at the top of the reader goes from the colours above to these, one for "
                            "each case. Click a colour to change it.",
                 bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(560 * s)
                 ).grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self.row += 1
        self.case_swatches = {}
        for case in CASE_COLORS:
            having = [l.name for l in LANGUAGES.values() if case in l.text.CASES]
            hint = f"only in {' and '.join(having)}" if len(having) < len(LANGUAGES) else ""
            self.case_swatches[case] = self._swatch(body, CASE_NAMES[case].capitalize(), hint,
                                                    lambda c=case: self.pick_case_color(c))
        self.case_sample = self._sample_box(body)       # a sentence of each language you study
        self._usual_colors(body, lambda: self.save_case_colors({}))

        self._section(body, "Part-of-speech colours")
        tk.Label(body, text="After the cases, the Colours button goes to these, one for each part of speech (as each "
                            "word's parse has it), and then to none. Click a colour to change it.",
                 bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(560 * s)
                 ).grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self.row += 1
        self.pos_swatches = {}
        for c in POS_COLORS:
            having = [lang.name for code, lang in LANGUAGES.items() if c in word_classes(code)]
            hint = (f"only in {' and '.join(having)}" if len(having) < len(LANGUAGES)
                    else "with its participles and infinitives" if c == "VERB" else "")
            self.pos_swatches[c] = self._swatch(body, WORD_CLASSES[c].capitalize(), hint,
                                                lambda c=c: self.pick_pos_color(c))
        self.pos_sample = self._sample_box(body)        # a sentence of each language you study, in two lines
        self._usual_colors(body, lambda: self.save_pos_colors({}))
        self._sample_text()
        self.show_colors()

    def _popups(self, body):
        """When cards come up by themselves."""
        s = self.s
        store = self.app.store
        self._spin(body, "Pop up every", "popup_minutes", 1, 240, "minutes")
        self._spin(body, "Cards per pop-up", "batch_size", 1, 20)
        self.fullscreen = tk.BooleanVar(value=store.setting("skip_fullscreen") == "1")
        self._check(body, "Hold cards back while a fullscreen app is in front "
                          "(games, videos)", self.fullscreen,
                    lambda: store.set_setting("skip_fullscreen", int(self.fullscreen.get())))
        self._label(body, "Pop-ups come up on")
        self.popup_screen = self._choice(body, "popup_screen", {"main": "the main screen", "used": "the screen you're using"})
        self.practice = tk.BooleanVar(value=store.setting("practice_popups") == "1")
        self._check(body, "When nothing is due, keep popping up cards you've already studied, as practice",
                    self.practice, lambda: (store.set_setting("practice_popups", int(self.practice.get())),
                                            self.app.changed()))
        tk.Label(body, text="So you can review all day: once the day's reviews and new cards are done, each "
                            "pop-up brings studied cards, the ones you missed in practice first, then the "
                            "ones practised longest ago. Practice never changes when a card is due, and "
                            "isn't counted in your statistics. Review seen cards, under Review now, does the "
                            "same whenever you like (due cards first).",
                 bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(560 * s)
                 ).grid(row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1

    def _reviews(self, body):
        """How cards come back, typing answers, and new cards."""
        s = self.s
        store = self.app.store
        self._spin(body, "Aim to remember", "retention", 70, 97, "% of cards when they come up",
                   on_change=self._retention_changed)
        tk.Label(body, text="Each card comes back when your chance of remembering it has fallen to this. "
                            "Higher means shorter gaps and more reviews; lower means fewer reviews and "
                            "more forgetting. 90% is the usual choice. Changing it moves the cards "
                            "you've already studied to their new dates.",
                 bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(560 * s)
                 ).grid(row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1
        self.type_answers = tk.BooleanVar(value=store.setting("type_answers") == "1")
        self.type_accents = tk.BooleanVar(value=store.setting("type_accents") == "1")
        self._check(body, "Type my answers in Review now", self.type_answers,
                    lambda: (store.set_setting("type_answers", int(self.type_answers.get())), self._show_accents()))
        self.accents = self._check(body, "Accents and breathings count", self.type_accents,
                                   lambda: store.set_setting("type_accents", int(self.type_accents.get())))
        self.accents.grid(padx=(int(24 * s), 0))
        self._show_accents()
        tk.Label(body, text="What you type is checked against the card and the dictionaries, and a rating suggested; "
                            "you still choose. It's only in reviews you start yourself: pop-ups that come by "
                            "themselves never have it, so they can't catch what you're typing somewhere else.",
                 bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(560 * s)
                 ).grid(row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1
        self.own_schedule = OwnSchedule(body, self.app, s, self.show_pace)
        self.own_schedule.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(int(10 * s), 0))
        self.row += 1

        self._section(body, "New cards")
        # one limit, or one for each language you study: only the rows that hold are shown (show_pace)
        self.pace_rows = {"": self._spin(body, "New cards per day", "new_per_day", 0, 500, step=5,
                                        on_change=self.show_pace)}
        for lang, l in LANGUAGES.items():
            self.pace_rows[lang] = self._spin(
                body, f"New {l.name} cards per day", "", 0, 500, on_change=self.show_pace,
                read=lambda k=lang: store.new_limits().get(k, 0),
                write=lambda n, k=lang: store.set_new_limits(store.new_limits() | {k: n}))
        self.by_language = tk.BooleanVar(value=store.setting("new_by_language") == "1")
        self.by_language_box = self._check(body, "A limit for each language", self.by_language,
                                           self.toggle_by_language)
        self.pace_note = tk.Label(body, bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(560 * s))
        self.pace_note.grid(row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1
        self.show_pace()
        self._label(body, "Order")
        self.order = ttk.Combobox(body, state="readonly", width=26,
                                  values=["In the order they were added", "Shuffled"])
        self.order.set("Shuffled" if store.setting("new_order") == "random"
                       else "In the order they were added")
        self.order.bind("<<ComboboxSelected>>", lambda e: store.set_setting(
            "new_order", "random" if self.order.get() == "Shuffled" else "added"))
        self.order.grid(row=self.row, column=1, sticky="w", pady=4)
        self.row += 1

    def _reading(self, body):
        """What the reader says of a word, and what reads the texts."""
        s = self.s
        store = self.app.store
        self._section(body, "When you click a word")
        self.across = tk.BooleanVar(value=store.setting("across_line") == "1")
        self._check(body, "Show the Latin for a Greek word and the Greek for a Latin one (if you study both)",
                    self.across, lambda: store.set_setting("across_line", int(self.across.get())))
        self.in_notes = tk.BooleanVar(value=store.setting("notes_line") == "1")
        self._check(body, "Say which of your notes and graphs have the word you click", self.in_notes,
                    lambda: store.set_setting("notes_line", int(self.in_notes.get())))

        self.model_lbl, self.model_btns = {}, {}
        for lang, l in LANGUAGES.items():
            self._section(body, f"{l.name} lemmatizer")
            lbl = self.model_lbl[lang] = tk.Label(body, bg=BG, fg=TEXT, font=F_UI, justify="left", anchor="w",
                                                  wraplength=int(560 * s))
            lbl.grid(row=self.row, column=0, columnspan=2, sticky="w")
            self.row += 1
            btns = self.model_btns[lang] = tk.Frame(body, bg=BG)
            btns.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(8, 0))
            self.row += 1
            self.show_model(lang)

    def _graph(self, body):
        """Where the Notes graph's buttons are, and how something's added to it."""
        self.graph = GraphSettings(body, self.app.store, self.s, self._graph_chosen)
        self.graph.grid(row=self.row, column=0, columnspan=2, sticky="ew")
        self.row += 1

    def _graph_chosen(self):
        notes = self.mgr.pages.get("notes")
        if notes is not None:
            notes.graph.lay_out()

    def graph_changed(self):
        """Something about the graph's buttons was chosen from its own menu."""
        self.graph.show()

    def _shortcuts(self, body):
        """Every shortcut, to look up or to change."""
        self.shortcuts = KeysPage(body, self.app, self.s, self)
        self.shortcuts.grid(row=self.row, column=0, columnspan=2, sticky="ew")
        self.row += 1

    def _data(self, body):
        """Where your cards and notes are, copies of them, and taking them elsewhere."""
        s = self.s
        store = self.app.store
        tk.Label(body, text=self.app.dir, bg=BG, fg=TEXT_DIM, font=F_SMALL, justify="left", wraplength=int(560 * s)).grid(
            row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1
        btns = Flow(body)
        btns.grid(row=self.row, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        btns.show(FlatButton(btns, "Open data folder", lambda: system.open_path(self.app.dir)),
                  FlatButton(btns, "Back up now", self.backup),
                  FlatButton(btns, "Go back to a copy…", lambda: RestoreDialog(self.app, self.mgr.top)),
                  FlatButton(btns, "Export all cards…", lambda: self.mgr.export(None)),
                  FlatButton(btns, "Export for Anki…", lambda: self.mgr.export_anki(None)))
        self.data_status = tk.Label(body, bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(560 * s))
        self.data_status.grid(row=self.row + 1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        if getattr(self.app, "went_back", False):
            self.data_status.config(text="Your cards are as they were in the copy you chose. How they were before that is in a "
                                         "copy too.")
        self.row += 2
        self.auto_backup = tk.BooleanVar(value=store.setting("auto_backup") == "1")
        self._check(body, "Back up my cards and notes once a day", self.auto_backup, self._toggle_backup)
        self.backup_status = tk.Label(body, bg=BG, fg=MUTED, font=F_SMALL, justify="left",
                                      wraplength=int(560 * s))
        self.backup_status.grid(row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1
        self.show_backup()
        # manuscript pages kept for reading offline (manuscript_window.py)
        pics = tk.Frame(body, bg=BG)
        pics.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.ms_cache = tk.Label(pics, bg=BG, fg=TEXT_DIM, font=F_SMALL, justify="left", wraplength=int(560 * s))
        self.ms_cache.pack(anchor="w")
        FlatButton(pics, "Clear them", self.clear_manuscript_pages, font=F_SMALL, pady=3).pack(anchor="w", pady=(6, 0))
        self.row += 1
        self.show_manuscript_cache()

    def _computers(self, body):
        """Keeping in step with another computer."""
        self.in_step = TwoComputers(body, self.app, self.s, lambda urns: self.mgr.pages["library"].open_import(urns=urns))
        self.in_step.grid(row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1
        self.in_step.show()

    def _packs(self, body):
        """One file for a class."""
        s = self.s
        tk.Label(body, text="If you teach, you can put decks, texts, notes and reading sets in one file for your students. "
                            "Your answers and progress are never in it.", bg=BG, fg=MUTED, font=F_SMALL, justify="left",
                 wraplength=int(560 * s)).grid(row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1
        packs = tk.Frame(body, bg=BG)
        packs.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(8, 0))
        FlatButton(packs, "Make a class pack…", lambda: pack_windows.MakePack(self.app, self.mgr.top)).pack(side="left")
        FlatButton(packs, "Open one…", lambda: self.mgr.open_pack()).pack(side="left", padx=(8, 0))
        self.row += 1

    def _about(self, body):
        """Whether there's a newer version, and whose work this is built on."""
        s = self.s
        self._section(body, "Updates")
        self.updates = tk.BooleanVar(value=self.app.store.setting("check_updates") == "1")
        self._check(body, "Tell me when there's a new version", self.updates, self._toggle_updates)
        tk.Label(body, text="Once a day Scriptorium asks GitHub, where it's published, for its newest version. "
                            "Only the app's name and version are sent. A new version is never downloaded or "
                            "installed for you: you get a button to its page.", bg=BG, fg=MUTED, font=F_SMALL,
                 justify="left", wraplength=int(560 * s)).grid(row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1
        row = tk.Frame(body, bg=BG)
        row.grid(row=self.row, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        FlatButton(row, "Check now", lambda: self.app.check_for_update()).pack(side="left")
        self.update_page = FlatButton(row, "See what's new", lambda: self.app.open_update_page(), kind="primary")
        self.update_status = wrapped(row, fg=TEXT_DIM, font=F_SMALL)
        self.update_status.pack(side="left", fill="x", expand=True, padx=(10, 0))
        self.row += 1
        self.show_update()

        self._section(body, "About")
        tk.Label(body, text="Scriptorium is free software under the GNU GPL, version 3 or later, and comes "
                 "with no warranty. It's built on dictionaries, texts and tools their makers share freely; "
                 "some are for non-commercial use only.", bg=BG, fg=TEXT_DIM, font=F_SMALL,
                 wraplength=int(520 * self.s), justify="left").grid(
            row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1
        FlatButton(body, "Credits and licenses", lambda: CreditsWindow.show(self.app, self.mgr.top)).grid(
            row=self.row, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.row += 1

    def show_manuscript_cache(self):
        """Say how much room the manuscript pages kept on disk take."""
        from scriptorium.ui import manuscript_window as manuscript
        mb = manuscript.fetcher(self.app).size() / 2 ** 20
        self.ms_cache.config(text=f"Manuscript pages kept for reading offline: {mb:.1f} MB "
                                  f"(at most {manuscript.CACHE_LIMIT // 2 ** 20} MB; the oldest go first)")

    def clear_manuscript_pages(self):
        """Throw away the manuscript pages kept on disk. Your marks aren't among them."""
        from scriptorium.ui import manuscript_window as manuscript
        manuscript.fetcher(self.app).clear()
        self.show_manuscript_cache()

    def _section(self, parent, title):
        s = self.s
        tk.Label(parent, text=title.upper(), bg=BG, fg=MUTED, font=F_SMALL_BOLD).grid(
            row=self.row, column=0, columnspan=2, sticky="w", pady=(int(18 * s), int(6 * s)))
        self.row += 1

    def _label(self, parent, text) -> tk.Label:
        lbl = tk.Label(parent, text=text, bg=BG, fg=TEXT, font=F_UI)
        lbl.grid(row=self.row, column=0, sticky="w", padx=(0, int(24 * self.s)), pady=4)
        return lbl

    def _choice(self, parent, key: str, names: dict[str, str]) -> ttk.Combobox:
        """A list to choose the setting `key` from: {what's saved: what it's called}, in the row of the last label."""
        box = ttk.Combobox(parent, state="readonly", width=26, values=list(names.values()))
        box.set(names.get(self.app.store.setting(key), next(iter(names.values()))))

        def save(_):
            self.app.store.set_setting(key, next(k for k, name in names.items() if name == box.get()))
            self.show_look()

        box.bind("<<ComboboxSelected>>", save)
        box.grid(row=self.row, column=1, sticky="w", pady=4)
        self.row += 1
        return box

    def show_look(self):
        """Offer to start again if the theme or the size chosen isn't the one on the screen."""
        theme, size = self.app.store.setting("theme"), self.app.store.setting_int("text_size")
        light = system.prefers_light() if theme == look.SYSTEM else theme == look.LIGHT
        if light != look.is_light() or min(size, self.app.sizes[-1]) != self.app.size:
            self.again.grid()
        else:
            self.again.grid_remove()

    def restart(self):
        """Start the app again, asking first if that would stop something."""
        if (self.app.import_job is not None or self.app.setup is not None) and not messagebox.askyesno(
                "Restart Scriptorium", "Something is still being downloaded or read in the background, and restarting "
                "stops it. Restart anyway?", parent=self.mgr.top):
            return
        self.app.restart()

    def _swatch(self, parent, text: str, hint: str, pick) -> tuple[tk.Label, tk.Frame, tk.Label, tk.Label]:
        """A row with a colour to click: its name, then the rest of the row, with the colour and its code in it."""
        name = self._label(parent, text)
        wrap = tk.Frame(parent, bg=BG)
        wrap.grid(row=self.row, column=1, sticky="w", pady=3)
        sw = tk.Label(wrap, width=5, bg=BG, cursor="hand2", highlightthickness=1, highlightbackground=LINE)
        sw.pack(side="left", ipady=int(2 * self.s))
        code = tk.Label(wrap, bg=BG, fg=TEXT_DIM, font=F_SMALL, cursor="hand2", width=10, anchor="w")
        code.pack(side="left", padx=(8, 0))
        if hint:
            tk.Label(wrap, text=hint, bg=BG, fg=MUTED, font=F_SMALL).pack(side="left", padx=(4, 0))
        for w in (sw, code):
            w.bind("<ButtonRelease-1>", lambda e: pick())
        by_key(sw, pick, TEXT)
        self.row += 1
        return name, wrap, sw, code

    def _sample_box(self, parent) -> tk.Frame:
        box = tk.Frame(parent, bg=BG, highlightthickness=1, highlightbackground=LINE,
                       padx=int(14 * self.s), pady=int(8 * self.s))
        box.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(int(8 * self.s), 0))
        self.row += 1
        return box

    def _usual_colors(self, parent, command):
        FlatButton(parent, "Use the usual colours", command, kind="ghost", font=F_SMALL).grid(
            row=self.row, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.row += 1

    def _spin(self, parent, label, key, lo, hi, unit="", step=1, on_change=None, read=None,
              write=None) -> tuple[tk.Label, tk.Frame]:
        """A row with a number to change: its name, and the rest of the row. It's the setting `key`, or what `read`
        gives and `write` saves."""
        store = self.app.store
        read = read or (lambda: store.setting_int(key))
        write = write or (lambda v: store.set_setting(key, v))
        name = self._label(parent, label)
        wrap = tk.Frame(parent, bg=BG)
        wrap.grid(row=self.row, column=1, sticky="w", pady=4)
        var = tk.StringVar(value=str(read()))

        def save(_=None):
            try:
                v = max(lo, min(hi, int(float(var.get()))))
            except ValueError:
                v = read()
            var.set(str(v))
            if v == read():
                return
            write(v)
            if on_change:
                on_change()
            self.app.changed()

        sp = ttk.Spinbox(wrap, from_=lo, to=hi, increment=step, width=5, textvariable=var, command=save)
        sp.pack(side="left")
        sp.bind("<FocusOut>", save)
        sp.bind("<Return>", save)
        if unit:
            tk.Label(wrap, text=unit, bg=BG, fg=MUTED, font=F_UI).pack(side="left", padx=(8, 0))
        wrap.show = lambda: var.set(str(read()))        # after it's been changed somewhere else
        self.row += 1
        return name, wrap

    def _retention_changed(self):
        self.app.store.regap_all()
        self.own_schedule.show()
        self.show_pace()

    def _toggle_first_weeks(self):
        self.weeks.show(self.first_weeks.get())
        self.mgr.pages["practice"].tabs_changed()

    # ------------------------------------------------------------ new cards
    def show_pace(self):
        """Show the limit for all new cards or the one for each language, whichever holds, and say what the pace
        leads to (core/pace.py)."""
        store = self.app.store
        limits = store.new_limits()
        for key, widgets in self.pace_rows.items():
            for w in widgets:
                if key in (limits or {"": 0}):
                    w.grid()
                else:
                    w.grid_remove()
            widgets[1].show()
        if len(store.languages()) > 1:
            self.by_language_box.grid()
        else:
            self.by_language_box.grid_remove()
        self.pace_note.config(text=pace.describe(store.new_pace(), store.retention(),
                                                 store.setting_int("popup_minutes"), store.memory()))

    def toggle_by_language(self):
        """A limit for each language, or one for them all again. The limits are remembered."""
        store = self.app.store
        store.set_setting("new_by_language", int(self.by_language.get()))
        if limits := store.new_limits():
            store.set_new_limits(limits)
        self.show_pace()
        self.app.changed()

    # ------------------------------------------------------------ reader colours
    def _sample_text(self):
        """Lines in the reader's font, in the languages you study: one with its words coloured one level each, and
        one for each language with its words coloured by case, and one by part of speech. The cases and parts of
        speech none of them has aren't shown."""
        from scriptorium.ui.theme import greek_family
        font = (greek_family(self.app.root), max(11, self.app.store.setting_int("reader_font") - 2))

        def line(box, words) -> list[tk.Label]:
            row = Flow(box, gap=int(8 * self.s))
            labels = [tk.Label(row, text=w, bg=BG, fg=TEXT, font=font) for w in words]
            row.config(width=sum(w.winfo_reqwidth() + row.gap for w in labels))
            row.pack(fill="x")
            row.show(*labels)
            return labels

        for box in (self.sample, self.case_sample, self.pos_sample):
            for w in box.winfo_children():
                w.destroy()
        langs = self.app.store.languages()
        self.sample_words = line(self.sample, UI[langs[0]].sample.split())
        self.case_words = []                    # (the words, their case)
        for lang in langs:
            words = UI[lang].case_sample
            self.case_words += zip(line(self.case_sample, [w for w, _ in words]), [case for _, case in words])
        self.pos_words = []                     # (the words, their part of speech)
        for lang in langs:
            for words in UI[lang].pos_sample:
                self.pos_words += zip(line(self.pos_sample, [w for w, _ in words]), [c for _, c in words])
        for case, (name, rest, _, _) in self.case_swatches.items():
            for w in (name, rest):
                if any(case in LANGUAGES[lang].text.CASES for lang in langs):
                    w.grid()
                else:
                    w.grid_remove()
        for c, (name, rest, _, _) in self.pos_swatches.items():
            for w in (name, rest):
                if any(c in word_classes(lang) for lang in langs):
                    w.grid()
                else:
                    w.grid_remove()

    def _my_colors(self) -> list[str]:
        try:
            mine = json.loads(self.app.store.setting(look.setting("level_colors")) or "[]")
        except ValueError:
            mine = []
        mine = [c if isinstance(c, str) else "" for c in (mine if isinstance(mine, list) else [])]
        return (mine + [""] * 5)[:5]

    def show_colors(self):
        """Show the reader's colours as they are now, on the swatches and the sample."""
        colors = level_colors(self.app.store)
        for lvl, (sw, code) in enumerate(self.swatches):
            sw.config(bg=colors[lvl] or TEXT)
            code.config(text=colors[lvl].upper() if colors[lvl] else "plain text")
        for lvl, w in enumerate(self.sample_words):
            w.config(fg=colors[lvl] or TEXT)
        colors = case_colors(self.app.store)
        for case, (_, _, sw, code) in self.case_swatches.items():
            sw.config(bg=colors[case])
            code.config(text=colors[case].upper())
        for w, case in self.case_words:
            w.config(fg=colors.get(case, TEXT))
        colors = pos_colors(self.app.store)
        for c, (_, _, sw, code) in self.pos_swatches.items():
            sw.config(bg=colors[c])
            code.config(text=colors[c].upper())
        for w, c in self.pos_words:
            w.config(fg=colors.get(c, TEXT))

    def _ask_color(self, now: str, what: str) -> str:
        """Ask for a colour, starting from the one there is now: "#F08A4B", or "" if you change your mind."""
        from tkinter import colorchooser
        _, picked = colorchooser.askcolor(color=now, parent=self.mgr.top, title=f"Colour for {what}")
        return (picked or "").upper()

    def pick_color(self, lvl: int):
        """Ask for a colour for words at this level."""
        picked = self._ask_color(level_colors(self.app.store)[lvl] or TEXT, LEVEL_NAMES[lvl].lower())
        if picked:
            mine = self._my_colors()
            mine[lvl] = picked
            self.save_colors(mine)

    def pick_case_color(self, case: str):
        """Ask for a colour for words in this case."""
        picked = self._ask_color(case_colors(self.app.store)[case], f"the {CASE_NAMES[case]}")
        if picked:
            self.save_case_colors(my_case_colors(self.app.store) | {case: picked})

    def pick_pos_color(self, c: str):
        """Ask for a colour for words of this part of speech ('VERB')."""
        picked = self._ask_color(pos_colors(self.app.store)[c], f"{WORD_CLASSES[c]}s")
        if picked:
            self.save_pos_colors(my_pos_colors(self.app.store) | {c: picked})

    def save_colors(self, mine: list[str]):
        """Keep your colours ("" for the usual one) and show them everywhere at once."""
        self.app.store.set_setting(look.setting("level_colors"), json.dumps(mine) if any(mine) else "")
        self._colors_changed()
        lib = self.mgr.pages.get("library")
        if lib is not None:
            lib.colors_changed()

    def save_case_colors(self, mine: dict[str, str]):
        """Keep your colours for the cases ({"Gen": "#F08A4B"}, the others the usual ones) and show them at once."""
        self.app.store.set_setting(look.setting("case_colors"), json.dumps(mine) if mine else "")
        self._colors_changed()

    def save_pos_colors(self, mine: dict[str, str]):
        """Keep your colours for the parts of speech ({"VERB": "#E8627A"}, the others the usual ones) and show them
        at once."""
        self.app.store.set_setting(look.setting("pos_colors"), json.dumps(mine) if mine else "")
        self._colors_changed()

    def _colors_changed(self):
        self.show_colors()
        for r in list(self.app.readers.values()):
            if r.top.winfo_exists():
                r.colors_changed()

    # ------------------------------------------------------------ the models
    def show_model(self, lang: str):
        """What matches a language's words to their headwords, and a button to change it."""
        from scriptorium.jobs.setup import MODEL_STEPS, model_installed
        from scriptorium.ui.setup_window import SetupWindow
        from scriptorium.jobs.models import check_model, model_ok
        lbl, btns, name = self.model_lbl[lang], self.model_btns[lang], LANGUAGES[lang].model.name
        for w in btns.winfo_children():
            w.destroy()
        st = MODEL_STEPS[lang]
        setup = getattr(self.app, "setup", None)
        if setup is not None and setup.state.get(st) in ("waiting", "running"):
            text = f"Installing {name}…"
            FlatButton(btns, "Show progress", lambda: SetupWindow(self.app)).pack(side="left")
        elif model_installed(lang):
            ok = model_ok(self.app, lang)
            if ok is None:                  # not checked yet: find out, then show it again
                check_model(self.app, lang, lambda _: lbl.winfo_exists() and self.show_model(lang))
            if ok is False:
                text = f"{name} is installed but doesn't load, so {LANG_NAMES[lang]} texts are read with " \
                       f"{UI[lang].without_model}."
                FlatButton(btns, f"Repair {name}", lambda: SetupWindow(self.app, [st]),
                           kind="primary").pack(side="left", padx=(0, 8))
            else:
                text = UI[lang].model_installed
            FlatButton(btns, f"Remove {name}…", lambda: self.remove_model(lang)).pack(side="left")
        else:
            text = UI[lang].model_missing
            FlatButton(btns, f"Install {name}", lambda: SetupWindow(self.app, [st]),
                       kind="primary").pack(side="left")
        lbl.config(text=text)

    def remove_model(self, lang: str):
        """Uninstall a language's model, after asking."""
        from scriptorium.jobs.setup import MODEL_STEPS, STEPS, let_go, refresh_pages
        from scriptorium.jobs.tools import ToolJob
        top = self.mgr.top
        language, model = LANG_NAMES[lang], LANGUAGES[lang].model
        name = model.name
        if getattr(self.app, "import_job", None) or getattr(self.app, "setup", None):
            messagebox.showinfo(f"Remove {name}", "Wait for the import or setup that's running to finish first.",
                                parent=top)
            return
        if not messagebox.askyesno(
                f"Remove {name}", f"Remove {name} (about {model.size_mb} MB)? Texts it has read keep their headwords; "
                f"new {language} texts will be read with {UI[lang].without_model}, and Practice → Production can't "
                f"check {language} sentences without it. You can install it again from here.",
                parent=top):
            return
        self.model_lbl[lang].config(text=f"Removing {name}…")
        for w in self.model_btns[lang].winfo_children():
            w.destroy()
        let_go(self.app, lang)

        def done(code):
            self.app.model_ok.pop(lang, None)
            refresh_pages(self.app)
            if code != 0:
                self.model_lbl[lang].config(text=f"Some of {name} couldn't be removed (is a file of it open?).")

        ToolJob(self.app, STEPS[MODEL_STEPS[lang]]["tool"], ["--remove"], lambda line: None, done)

    def languages_changed(self):
        """The welcome window chose languages, or setup installed or removed something."""
        langs = self.app.store.languages()
        for key, var in self.lang_vars.items():
            var.set(key in langs)
        for lang in self.model_lbl:
            self.show_model(lang)
        self._sample_text()
        self.show_colors()

    def _check(self, parent, text, var, command) -> ttk.Checkbutton:
        box = ttk.Checkbutton(parent, text=text, variable=var, command=command)
        box.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=4)
        self.row += 1
        return box

    def _show_accents(self):
        """The accents' box can only be ticked while there's a box to type in."""
        self.accents.state(["!disabled" if self.type_answers.get() else "disabled"])

    def _set_languages(self, changed: str):
        on = [k for k in LANGUAGES if self.lang_vars[k].get()]
        if not on:                              # one at least: undo unticking the last
            self.lang_vars[changed].set(True)
            on = [changed]
        self.app.store.set_setting("languages", ",".join(on))
        self._sample_text()                     # the colours' sample lines and the cases, of what you study
        self.show_colors()
        self.show_pace()
        for key in ("library", "dicts", "grammars", "practice"):
            page = self.mgr.pages.get(key)
            if page is not None and hasattr(page, "languages_changed"):
                page.languages_changed()

    def _toggle_startup(self):
        try:
            set_start_at_sign_in(self.startup.get())
            self.app.store.set_setting("start_with_windows", "1" if self.startup.get() else "0")
        except OSError as e:
            messagebox.showerror("Scriptorium", f"Couldn't change the startup setting:\n{e}",
                                 parent=self.mgr.top)
            self.startup.set(starts_at_sign_in())
        self.show_startup()

    def show_startup(self):
        """Say so if it's another copy of the app that starts when you sign in."""
        other = another_copy()
        self.other_copy.config(text=f"Another copy of Scriptorium starts when you sign in: {other}. Tick this to "
                                    "start this one instead." if other else "")
        (self.other_copy.grid if other else self.other_copy.grid_remove)()

    def _toggle_updates(self):
        self.app.set_update_checks(self.updates.get())
        self.show_update()

    def show_update(self):
        """Say what the last check for a newer version came to (app.update_said), with a button to its page if
        there is one."""
        app, store = self.app, self.app.store
        newer = getattr(app, "newer", None)
        said = getattr(app, "update_said", "")
        try:
            checked = float(store.setting("update_checked") or 0)
        except ValueError:
            checked = 0.0
        ago = f" · checked {format_gap(time.time() - checked)} ago" if checked else ""
        if said == "checking":
            text = "Asking GitHub…"
        elif newer is not None:
            text = f"Scriptorium {newer.name} is out: you have {VERSION}."
        elif said == "failed":
            text = f"Couldn't reach GitHub just now. You have {VERSION}."
        elif said == "skipped":
            text = (f"You have {VERSION}. You chose to skip {store.setting('update_skipped')}: "
                    "you'll be told about the one after.")
        elif said == "newest":
            text = f"You have the newest version, {VERSION}{ago}."
        else:
            text = f"You have {VERSION}{ago}."
        self.update_status.config(text=text)
        if newer is not None:
            self.update_page.pack(side="left", padx=(8, 0), before=self.update_status)
        else:
            self.update_page.pack_forget()

    def _toggle_backup(self):
        self.app.store.set_setting("auto_backup", "1" if self.auto_backup.get() else "0")
        self.show_backup()

    def show_backup(self):
        """Say what the daily copies come to: how many are kept, and when the last was made."""
        made = backups.last(os.path.join(self.app.dir, "backups"))
        text = (f"On days they have changed. The newest {backups.KEEP} copies are kept in the backups folder, and the last of "
                f"each of the {backups.WEEKS} weeks and {backups.MONTHS} months before; copies you make yourself are never "
                "deleted.")
        if getattr(self.app, "backup_failed", False):
            text += " The last one couldn't be saved: there's more in error.log."
        elif made:
            text += f" Last copy: {format_gap(max(0, time.time() - made))} ago."
        self.backup_status.config(text=text)

    def backup(self):
        """Save a copy of your cards, and of your notes if there are any, in the backups folder of the app's data."""
        folder, notes = os.path.join(self.app.dir, "backups"), os.path.join(self.app.dir, "notes")
        path = self.app.store.backup(folder)
        said = f"Saved {os.path.basename(path)}"
        if backups.files_in(notes):
            zipped = os.path.join(folder, os.path.basename(path).replace("cards-", "notes-", 1).removesuffix(".db") + ".zip")
            try:
                backups.zip_notes(notes, zipped)
            except (OSError, ValueError, zipfile.BadZipFile) as e:
                self.data_status.config(text=f"{said}, but the notes couldn't be copied: {e}")
                return
            said += f" and {os.path.basename(zipped)}"
        self.data_status.config(text=f"{said} in the backups folder.")

    def show_shortcuts(self):
        """The shortcuts that work from any program are other ones now, or couldn't be had: say so."""
        self.shortcuts.show_everywhere()

    def refresh(self):
        """Called when the page is shown: which keys the shortcuts got, the manuscript pages' size, and what else
        may have changed since."""
        self.own_schedule.show()
        self.first_weeks.set(self.weeks.shown(self.app.vocab))
        if self.app.shell.has_icon:
            self.no_tray.grid_remove()
        else:
            self.no_tray.grid()
        self.show_shortcuts()
        self.show_manuscript_cache()
        self.show_backup()
        self.in_step.show()
        self.updates.set(self.app.store.setting("check_updates") == "1")    # (the welcome window may have changed it)
        self.show_update()
