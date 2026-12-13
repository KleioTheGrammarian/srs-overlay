"""The Settings page."""
from __future__ import annotations

import json
import os
import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from scriptorium.core.vocab import LEVEL_HINTS, LEVEL_NAMES, level_colors
from scriptorium.lang.languages import LANGUAGES, LANG_NAMES
from scriptorium.startup import set_start_with_windows, starts_with_windows
from scriptorium.ui import win32 as w32
from scriptorium.ui.dialogs import CreditsWindow
from scriptorium.ui.language_ui import UI
from scriptorium.ui.theme import BG, F_SMALL, F_SMALL_BOLD, F_TITLE, F_UI, LINE, MUTED, TEXT, TEXT_DIM, FlatButton

if TYPE_CHECKING:
    from scriptorium.ui.manager import Manager


class SettingsPage:
    """The Settings page. Each setting is saved as soon as it's changed, so there's no Save button."""

    def __init__(self, mgr: Manager, parent):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        store = self.app.store
        # the page scrolls: it's taller than the window's usual height
        outer = self.frame = tk.Frame(parent, bg=BG)
        canvas = tk.Canvas(outer, bg=BG, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        f = tk.Frame(canvas, bg=BG, padx=int(22 * s), pady=int(16 * s))
        item = canvas.create_window(0, 0, window=f, anchor="nw")

        def fit(_=None):
            canvas.configure(scrollregion=(0, 0, f.winfo_reqwidth(), f.winfo_reqheight()))
            if f.winfo_reqheight() > canvas.winfo_height() > 1:
                if not sb.winfo_ismapped():
                    sb.pack(side="right", fill="y", before=canvas)
            elif sb.winfo_ismapped():
                sb.pack_forget()
                canvas.yview_moveto(0)

        def wheel(e):
            if not isinstance(e.widget, tk.Misc) or not str(e.widget).startswith(str(canvas)):
                return                          # (somewhere else: another page or window)
            if sb.winfo_ismapped() and e.widget.winfo_class() not in ("TCombobox", "Spinbox", "TSpinbox"):
                canvas.yview_scroll(int(-e.delta / 120) * 3, "units")

        f.bind("<Configure>", fit)
        canvas.bind("<Configure>", lambda e: (canvas.itemconfigure(item, width=e.width), fit()))
        canvas.bind_all("<MouseWheel>", wheel, add="+")
        tk.Label(f, text="Settings", bg=BG, fg=TEXT, font=F_TITLE).pack(anchor="w")
        body = tk.Frame(f, bg=BG)
        body.pack(fill="x", pady=(int(10 * s), 0))
        body.columnconfigure(1, weight=1)
        self.row = 0

        self._section(body, "Pop-ups")
        self._spin(body, "Pop up every", "popup_minutes", 1, 240, "minutes")
        self._spin(body, "Cards per pop-up", "batch_size", 1, 20)
        self.fullscreen = tk.BooleanVar(value=store.setting("skip_fullscreen") == "1")
        self._check(body, "Hold cards back while a fullscreen app is in front "
                          "(games, videos)", self.fullscreen,
                    lambda: store.set_setting("skip_fullscreen", int(self.fullscreen.get())))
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

        self._section(body, "Languages I study")
        langs = store.languages()
        self.lang_vars = {l: tk.BooleanVar(value=l in langs) for l in LANGUAGES}
        wrap = tk.Frame(body, bg=BG)
        wrap.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=4)
        for key, l in LANGUAGES.items():
            ttk.Checkbutton(wrap, text=l.full_name, variable=self.lang_vars[key],
                            command=lambda k=key: self._set_languages(k)).pack(side="left", padx=(0, 18))
        self.row += 1
        tk.Label(body, text="The Library, Dictionaries, Grammars and Production show only these languages. "
                            "Your cards stay as they are.", bg=BG, fg=MUTED, font=F_SMALL, justify="left"
                 ).grid(row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1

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

        self._section(body, "Reviews")
        self._spin(body, "Aim to remember", "retention", 70, 97, "% of cards when they come up",
                   on_change=self._retention_changed)
        tk.Label(body, text="Each card comes back when your chance of remembering it has fallen to this. "
                            "Higher means shorter gaps and more reviews; lower means fewer reviews and "
                            "more forgetting. 90% is the usual choice. Changing it moves the cards "
                            "you've already studied to their new dates.",
                 bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(560 * s)
                 ).grid(row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1

        self._section(body, "New cards")
        self._spin(body, "New cards per day", "new_per_day", 0, 500, step=5)
        self._label(body, "Order")
        self.order = ttk.Combobox(body, state="readonly", width=26,
                                  values=["In the order they were added", "Shuffled"])
        self.order.set("Shuffled" if store.setting("new_order") == "random"
                       else "In the order they were added")
        self.order.bind("<<ComboboxSelected>>", lambda e: store.set_setting(
            "new_order", "random" if self.order.get() == "Shuffled" else "added"))
        self.order.grid(row=self.row, column=1, sticky="w", pady=4)
        self.row += 1

        self._section(body, "Reader colours")
        tk.Label(body, text="Words in the reader are coloured by how well you know them, and the Library's "
                            "bars use the same colours. Click a colour to change it.",
                 bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(560 * s)
                 ).grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self.row += 1
        self.swatches = []
        for lvl in range(5):
            self._label(body, LEVEL_NAMES[lvl])
            wrap = tk.Frame(body, bg=BG)
            wrap.grid(row=self.row, column=1, sticky="w", pady=3)
            sw = tk.Label(wrap, width=5, bg=BG, cursor="hand2", highlightthickness=1, highlightbackground=LINE)
            sw.pack(side="left", ipady=int(2 * s))
            code = tk.Label(wrap, bg=BG, fg=TEXT_DIM, font=F_SMALL, cursor="hand2", width=10, anchor="w")
            code.pack(side="left", padx=(8, 0))
            if LEVEL_HINTS[lvl]:
                tk.Label(wrap, text=LEVEL_HINTS[lvl], bg=BG, fg=MUTED, font=F_SMALL).pack(side="left", padx=(4, 0))
            for w in (sw, code):
                w.bind("<ButtonRelease-1>", lambda e, l=lvl: self.pick_color(l))
            self.swatches.append((sw, code))
            self.row += 1
        # how they look on the reader's page, one word for each level
        self.sample = tk.Frame(body, bg=BG, highlightthickness=1, highlightbackground=LINE,
                               padx=int(14 * s), pady=int(8 * s))
        self.sample.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(int(8 * s), 0))
        self.row += 1
        self.sample_words = []
        self._sample_text()
        FlatButton(body, "Use the usual colours", lambda: self.save_colors([""] * 5), kind="ghost",
                   font=F_SMALL).grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.row += 1
        self.show_colors()

        self._section(body, "Shortcuts")
        self.keys = tk.Label(body, bg=BG, fg=TEXT, font=F_UI, justify="left", anchor="w")
        self.keys.grid(row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1

        self._section(body, "Windows")
        self.startup = tk.BooleanVar(value=starts_with_windows())
        self._check(body, "Start Scriptorium when you sign in", self.startup, self._toggle_startup)

        self._section(body, "Your data")
        tk.Label(body, text=self.app.dir, bg=BG, fg=TEXT_DIM, font=F_SMALL).grid(
            row=self.row, column=0, columnspan=2, sticky="w")
        self.row += 1
        btns = tk.Frame(body, bg=BG)
        btns.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(8, 0))
        FlatButton(btns, "Open data folder", lambda: os.startfile(self.app.dir)).pack(side="left")
        FlatButton(btns, "Back up now", self.backup).pack(side="left", padx=(8, 0))
        FlatButton(btns, "Export all cards…", lambda: self.mgr.export(None)).pack(side="left", padx=(8, 0))
        FlatButton(btns, "Export for Anki…", lambda: self.mgr.export_anki(None)).pack(side="left", padx=(8, 0))
        self.data_status = tk.Label(body, bg=BG, fg=MUTED, font=F_SMALL)
        self.data_status.grid(row=self.row + 1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.row += 2
        # manuscript pages kept for reading offline (manuscript_window.py)
        pics = tk.Frame(body, bg=BG)
        pics.grid(row=self.row, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.ms_cache = tk.Label(pics, bg=BG, fg=TEXT_DIM, font=F_SMALL)
        self.ms_cache.pack(side="left")
        FlatButton(pics, "Clear", self.clear_manuscript_pages, kind="ghost", font=F_SMALL, pady=3
                   ).pack(side="left", padx=(8, 0))
        self.row += 1
        self.show_manuscript_cache()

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

    def _label(self, parent, text):
        tk.Label(parent, text=text, bg=BG, fg=TEXT, font=F_UI).grid(
            row=self.row, column=0, sticky="w", padx=(0, int(24 * self.s)), pady=4)

    def _spin(self, parent, label, key, lo, hi, unit="", step=1, on_change=None):
        store = self.app.store
        self._label(parent, label)
        wrap = tk.Frame(parent, bg=BG)
        wrap.grid(row=self.row, column=1, sticky="w", pady=4)
        var = tk.StringVar(value=store.setting(key))

        def save(_=None):
            try:
                v = max(lo, min(hi, int(float(var.get()))))
            except ValueError:
                v = store.setting_int(key)
            var.set(str(v))
            if v == store.setting_int(key) and store.setting(key) == str(v):
                return
            store.set_setting(key, v)
            if on_change:
                on_change()
            self.app.changed()

        sp = ttk.Spinbox(wrap, from_=lo, to=hi, increment=step, width=5, textvariable=var, command=save)
        sp.pack(side="left")
        sp.bind("<FocusOut>", save)
        sp.bind("<Return>", save)
        if unit:
            tk.Label(wrap, text=unit, bg=BG, fg=MUTED, font=F_UI).pack(side="left", padx=(8, 0))
        self.row += 1

    def _retention_changed(self):
        self.app.store.regap_all()

    # ------------------------------------------------------------ OdyCy
    # ------------------------------------------------------------ reader colours
    def _sample_text(self):
        """A line in the reader's font, its words coloured one level each."""
        from scriptorium.ui.theme import greek_family
        for w in self.sample_words:
            w.destroy()
        langs = self.app.store.languages()
        words = UI[langs[0]].sample.split()
        font = (greek_family(self.app.root), max(11, self.app.store.setting_int("reader_font") - 2))
        self.sample_words = [tk.Label(self.sample, text=w, bg=BG, font=font) for w in words]
        for w in self.sample_words:
            w.pack(side="left", padx=(0, int(8 * self.s)))

    def _my_colors(self) -> list[str]:
        try:
            mine = json.loads(self.app.store.setting("level_colors") or "[]")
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

    def pick_color(self, lvl: int):
        """Ask for a colour for words at this level."""
        from tkinter import colorchooser
        now = level_colors(self.app.store)[lvl] or TEXT
        _, picked = colorchooser.askcolor(color=now, parent=self.mgr.top,
                                          title=f"Colour for {LEVEL_NAMES[lvl].lower()}")
        if picked:
            mine = self._my_colors()
            mine[lvl] = picked.upper()
            self.save_colors(mine)

    def save_colors(self, mine: list[str]):
        """Keep your colours ("" for the usual one) and show them everywhere at once."""
        self.app.store.set_setting("level_colors", json.dumps(mine) if any(mine) else "")
        self.show_colors()
        for r in list(self.app.readers.values()):
            if r.top.winfo_exists():
                r.colors_changed()
        lib = self.mgr.pages.get("library")
        if lib is not None:
            lib.colors_changed()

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
                f"new {language} texts will be read with {UI[lang].without_model}, and the Production page can't "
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

    def _check(self, parent, text, var, command):
        ttk.Checkbutton(parent, text=text, variable=var, command=command).grid(
            row=self.row, column=0, columnspan=2, sticky="w", pady=4)
        self.row += 1

    def _set_languages(self, changed: str):
        on = [k for k in LANGUAGES if self.lang_vars[k].get()]
        if not on:                              # one at least: undo unticking the last
            self.lang_vars[changed].set(True)
            on = [changed]
        self.app.store.set_setting("languages", ",".join(on))
        self._sample_text()                     # the colours' sample line, in a language you study
        self.show_colors()
        for key in ("library", "dicts", "grammars", "typing", "production"):
            page = self.mgr.pages.get(key)
            if page is not None and hasattr(page, "languages_changed"):
                page.languages_changed()

    def _toggle_startup(self):
        try:
            set_start_with_windows(self.startup.get())
            self.app.store.set_setting("start_with_windows", "1" if self.startup.get() else "0")
        except OSError as e:
            messagebox.showerror("Scriptorium", f"Couldn't change the startup setting:\n{e}",
                                 parent=self.mgr.top)
            self.startup.set(starts_with_windows())

    def backup(self):
        """Save a copy of your cards in the backups folder of the app's data."""
        path = self.app.store.backup(os.path.join(self.app.dir, "backups"))
        self.data_status.config(text=f"Saved {os.path.basename(path)} in the backups folder.")

    def refresh(self):
        """Called when the page is shown: which keys the shortcuts got, and the manuscript pages' size."""
        review = self.app.hotkey(w32.HOTKEY_REVIEW) or "none free"
        add = self.app.hotkey(w32.HOTKEY_ADD) or "none free"
        self.keys.config(text=f"Review now / answer with keys:   {review}\n"
                              f"Add a card from any app:   {add}\n"
                              "Inside the card:   Space shows the answer · 1–9, 0 = 10 · E edits · Esc closes")
        self.show_manuscript_cache()
