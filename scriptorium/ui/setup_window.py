"""Setting up from inside the app: no terminal needed.

A new copy has no dictionaries and no texts. The first time its window opens, the
welcome window offers to set up the languages you study: each one's dictionaries
(downloaded and built once, then everything works offline), then its ten starter
texts, and OdyCy or LatinCy, the accurate lemmatizers, with a Python of their own. It runs
the same tools as the terminal commands in docs/data-and-tools.md, one after another in the background,
and shows how far they've got; closing the window doesn't stop them. The Dictionaries
page's "Download and set up", and Settings' "Install OdyCy" and "Install LatinCy", open the same window.
"""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import ttk

from scriptorium.jobs.setup import MODEL_STEPS, STEPS, Setup, model_installed, needs_setup, refresh_pages, wanted
from scriptorium.lang.languages import LANGUAGES
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.language_ui import UI
from scriptorium.ui.platform import system
from scriptorium.ui.theme import (ACCENT, BG, F_LABEL, F_SMALL, F_UI, LINE, MUTED, TEXT, TEXT_DIM, WARN, FlatButton,
                                  ui_semibold)

OK = "#8CC152"


def maybe_welcome(app) -> None:
    """The first time the window opens on a copy with nothing set up, say hello;
    if the app was quit while setting up, carry on."""
    if getattr(app, "setup", None) is not None:
        return
    pending = [tuple(x.split(":")) for x in app.store.setting("setup_pending").split(",") if ":" in x]
    pending = [st for st in pending if st in STEPS and wanted(app, st)]
    if pending:
        SetupWindow(app, pending)
        return
    app.store.set_setting("setup_pending", "")
    if app.store.setting("setup_offered") == "1":
        return
    if any(app.lexicon.available_for(lang) for lang in app.store.languages()):
        app.store.set_setting("setup_offered", "1")     # set up already (by hand, or an older version)
        return                                          # (texts alone don't count: they need dictionaries)
    if not getattr(app, "welcomed", False):             # closed without choosing: again next time it starts
        app.welcomed = True
        SetupWindow(app, welcome=True)


class SetupWindow:
    """Welcome (choose what to set up) or straight to the progress of steps."""

    def __init__(self, app, steps: list[tuple[str, str]] | None = None, welcome: bool = False):
        self.app = app
        s = self.s = app.scale
        parent = app.manager.top if getattr(app, "manager", None) is not None else app.root
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(26 * s), pady=int(22 * s))
        top.title("Welcome to Scriptorium" if welcome else "Setting up")
        top.transient(parent)
        top.resizable(False, False)
        self.wrap = int(500 * s)
        self.body = tk.Frame(top, bg=BG)
        self.body.pack(fill="both", expand=True)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.bind("<Escape>", lambda e: self.close())
        running = getattr(app, "setup", None)
        if running is not None:             # already going: show how far it's got (and add to it)
            running.add(steps or [])
            self._watch(running)
        elif welcome:
            self._welcome()
        else:
            self._watch(Setup(app, steps or []))
        style_window(top)
        top.update_idletasks()
        place_center(top, int(560 * s), top.winfo_reqheight() + int(40 * s),
                     parent if parent.winfo_viewable() else None)
        bring_forward(top)

    def _clear(self):
        for w in self.body.winfo_children():
            w.destroy()

    def _label(self, text, fg=TEXT, font=F_UI, pady=(0, 0), padx=0, **kw):
        lbl = tk.Label(self.body, text=text, bg=BG, fg=fg, font=font, wraplength=self.wrap - 2 * padx,
                       justify="left", anchor="w", padx=padx, **kw)
        lbl.pack(fill="x", pady=pady)
        return lbl

    # ------------------------------------------------------------ welcome
    def _welcome(self):
        s = self.s
        self._label("Welcome to Scriptorium", font=ui_semibold(16))
        self._label("Before you start reading, Scriptorium needs its dictionaries. They're downloaded and "
                    "built once, and after that everything works offline. Choose what to set up:",
                    fg=TEXT_DIM, pady=(int(8 * s), int(14 * s)))
        studied = self.app.store.languages()
        self.langs, self.models, self.model_boxes = {}, {}, {}
        for lang, l in LANGUAGES.items():
            var = tk.BooleanVar(value=lang in studied)
            self.langs[lang] = var
            info = STEPS[("dicts", lang)]
            ttk.Checkbutton(self.body, text=l.full_name, variable=var,
                            command=lambda lang=lang: self._ticked(lang)).pack(anchor="w")
            self._label(f"{info['what']} · {info['size']}", fg=MUTED, font=F_SMALL,
                        pady=(0, int(8 * s)), padx=int(24 * s))
            have = model_installed(lang)
            model = self.models[lang] = tk.BooleanVar(value=var.get() and not have)
            box = self.model_boxes[lang] = ttk.Checkbutton(
                self.body, text=UI[lang].model_choice, variable=model)
            box.pack(anchor="w", padx=(int(24 * s), 0))
            self._label(UI[lang].model_about, fg=MUTED, font=F_SMALL, pady=(0, int(8 * s)), padx=int(48 * s))
            if have or not var.get():
                box.state(["disabled"])
        self.texts = tk.BooleanVar(value=True)
        ttk.Checkbutton(self.body, text="Also import ten well-known texts in each", variable=self.texts).pack(
            anchor="w", pady=(int(4 * s), 0))
        self._label("Homer, Plato, Herodotus… and Vergil, Caesar, Ovid…: you can add hundreds more from the "
                    "Library later.", fg=MUTED, font=F_SMALL, pady=(0, int(14 * s)), padx=int(24 * s))
        # a newer version (jobs/updates.py): on unless you untick it, here or in Settings
        self.updates = tk.BooleanVar(value=self.app.store.setting("check_updates") == "1")
        ttk.Checkbutton(self.body, text="Tell me when there's a new version", variable=self.updates).pack(
            anchor="w")
        self._label("Once a day Scriptorium asks GitHub, where it's published, for its newest version. Only the "
                    "app's name and version are sent. Offline, it just asks again later. You can change this in "
                    "Settings.", fg=MUTED, font=F_SMALL, pady=(0, int(14 * s)), padx=int(24 * s))
        self._label("It takes a few minutes. You can close this window and carry on: setting up goes on "
                    f"in the background, and the app's icon in {system.TRAY} tells you when it's done.",
                    fg=MUTED, font=F_SMALL, pady=(0, int(16 * s)))
        self.msg = self._label("", fg=WARN, font=F_SMALL)
        bar = tk.Frame(self.body, bg=BG)
        bar.pack(anchor="e", pady=(int(6 * s), 0))
        FlatButton(bar, "Later", self._later, kind="ghost").pack(side="left", padx=(0, 8))
        FlatButton(bar, "Set up", self._go, kind="primary").pack(side="left")
        self.top.bind("<Return>", lambda e: self._go())

    def _ticked(self, lang: str):
        if not model_installed(lang):
            self.model_boxes[lang].state(["!disabled"] if self.langs[lang].get() else ["disabled"])
            self.models[lang].set(self.langs[lang].get())

    def _keep_update_choice(self):
        self.app.store.set_setting("check_updates", "1" if self.updates.get() else "0")

    def _later(self):
        self._keep_update_choice()
        self.app.store.set_setting("setup_offered", "1")
        self.top.destroy()

    def _go(self):
        langs = [lang for lang, var in self.langs.items() if var.get()]
        if not langs:
            self.msg.config(text="Tick a language first.")
            return
        self.app.store.set_setting("languages", ",".join(langs))
        self._keep_update_choice()
        self.app.store.set_setting("setup_offered", "1")
        refresh_pages(self.app)             # the pages show the languages you study
        steps = []
        for lang in langs:
            model = MODEL_STEPS[lang]
            install = self.models[lang].get() and not model_installed(lang)
            for st in needs_setup(self.app, lang):
                if st[0] == "texts" and install:
                    steps.append(model)                 # first, so the texts are read with it
                if st[0] == "dicts" or self.texts.get():
                    steps.append(st)
            if install and model not in steps:
                steps.append(model)
        if not steps:
            self.top.destroy()
            return
        self.top.title("Setting up")
        self.top.unbind("<Return>")
        self._watch(Setup(self.app, steps))

    # ------------------------------------------------------------ progress
    def _watch(self, setup: Setup):
        self.setup = setup
        setup.windows.append(self.top)
        setup.listen(self._update)
        self._build()
        self._tick()

    def _build(self):
        s, setup = self.s, self.setup
        self._clear()
        self.head = self._label("Setting up", font=ui_semibold(16), pady=(0, int(12 * s)))
        self.rows = {}
        for st in setup.steps:
            row = tk.Frame(self.body, bg=BG)
            row.pack(fill="x", pady=int(3 * s))
            mark = tk.Label(row, bg=BG, font=F_LABEL, width=2, anchor="w")
            mark.pack(side="left")
            tk.Label(row, text=STEPS[st]["title"], bg=BG, fg=TEXT, font=F_LABEL, anchor="w").pack(side="left")
            note = tk.Label(row, bg=BG, fg=MUTED, font=F_SMALL, anchor="e")
            note.pack(side="right")
            self.rows[st] = (mark, note)
        track = tk.Frame(self.body, bg=LINE, height=max(4, int(6 * s)))
        track.pack(fill="x", pady=(int(14 * s), int(6 * s)))
        self.fill = tk.Frame(track, bg=ACCENT)
        self.fill.place(x=0, y=0, relheight=1, relwidth=0)
        self.line = self._label("", fg=MUTED, font=F_SMALL)
        self.msg = self._label("", fg=WARN, font=F_SMALL, pady=(int(8 * s), 0))
        self.bar = tk.Frame(self.body, bg=BG)
        self.bar.pack(anchor="e", pady=(int(14 * s), 0))
        self._update()
        self.top.update_idletasks()
        self.top.minsize(int(560 * s), 0)
        self.top.geometry("")

    def _buttons(self, buttons):
        for w in self.bar.winfo_children():
            w.destroy()
        for i, (text, cmd, kind) in enumerate(buttons):
            FlatButton(self.bar, text, cmd, kind=kind).pack(side="left", padx=(0 if i == 0 else 8, 0))

    def _update(self):
        if not self.top.winfo_exists():
            return
        sp = self.setup
        if list(self.rows) != sp.steps:
            self._build()
            return
        for st, (mark, note) in self.rows.items():
            state = sp.state[st]
            sym, color = {"waiting": ("○", MUTED), "running": ("●", ACCENT), "done": ("✓", OK),
                          "failed": ("✕", WARN), "stopped": ("–", MUTED)}[state]
            mark.config(text=sym, fg=color)
            if state == "done":
                took = sp.took.get(st, 0)
                note.config(text=f"done · {int(took // 60)}:{int(took % 60):02d}")
            elif state == "running":
                took = time.time() - sp.started.get(st, time.time())
                note.config(text=f"{int(sp.progress[st] * 100)}%  ·  {int(took // 60)}:{int(took % 60):02d}")
            elif state == "waiting":
                note.config(text=STEPS[st].get("size", "").split(",")[0])
            else:
                note.config(text=state)
        self.fill.place_configure(relwidth=max(0.0, min(1.0, sp.fraction())))
        if not sp.finished:
            self.line.config(text=sp.line[:160])
            self._buttons([("Stop", self._stop, "ghost"), ("Close", self.close, "primary")])
            return
        self.head.config(text="All set" if sp.ok else "Setup stopped" if not sp.error else "Setup didn't finish")
        self.line.config(text="")
        if sp.ok and sp.steps and all(st in MODEL_STEPS.values() for st in sp.steps):
            got = " and ".join(f"{LANGUAGES[lang].name} texts are read with {LANGUAGES[lang].model.name}"
                               for _, lang in sp.steps)
            self.msg.config(text=f"New {got}, and the Production page can look over sentences of your own. The Library "
                                 "offers to re-read the texts you have.", fg=TEXT_DIM)
            target = "library"
        elif sp.ok:
            what = "Your texts are on the Library page" if any(st[0] == "texts" for st in sp.steps) \
                else "The dictionaries are on the Dictionaries page"
            self.msg.config(text=f"{what}. Click a word in any text to see what it means.", fg=TEXT_DIM)
            target = "library" if any(st[0] == "texts" for st in sp.steps) else "dicts"
        if sp.ok:
            self._buttons([("Done", self.close, "ghost"), (f"Open the {target.replace('dicts', 'dictionaries').title()}",
                                                            lambda: self._open(target), "primary")])
        else:
            if sp.error:
                self.msg.config(text=sp.error, fg=WARN)
            else:
                self.msg.config(text="Carry on whenever you like: what's finished stays finished.", fg=TEXT_DIM)
            self._buttons([("Close", self.close, "ghost"),
                           ("Try again" if sp.error else "Carry on", self._again, "primary")])
        self.top.update_idletasks()
        self.top.geometry("")               # fit the new text

    def _tick(self):
        """Keep the running step's time moving."""
        if not self.top.winfo_exists() or self.setup.finished:
            return
        self._update()
        self.top.after(1000, self._tick)

    def _stop(self):
        self.setup.stop()
        self.line.config(text="Stopping…")

    def _again(self):
        steps = [st for st in self.setup.steps if self.setup.state[st] != "done"]
        if getattr(self.app, "setup", None) is None and steps:
            self.setup.listeners.clear()
            self._watch(Setup(self.app, steps))
            self._tick()

    def _open(self, page: str):
        self.close()
        mgr = getattr(self.app, "manager", None)
        if mgr is not None:
            mgr.show()
            mgr.show_page(page)

    def close(self):
        """Close the window. What's being set up carries on."""
        if self.top.winfo_exists():
            self.top.destroy()
