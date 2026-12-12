"""Setting up from inside the app: no terminal needed.

A new copy has no dictionaries and no texts. The first time its window opens, the
welcome window offers to set up the languages you study: each one's dictionaries
(downloaded and built once, then everything works offline), then its ten starter
texts, and OdyCy or LatinCy, the accurate lemmatizers, with a Python of their own. It runs
the same tools as the README's terminal commands, one after another in the background,
and shows how far they've got; closing the window doesn't stop them. The Dictionaries
page's "Download and set up", and Settings' "Install OdyCy" and "Install LatinCy", open the same window.
"""
from __future__ import annotations

import os
import re
import shutil
import time
import tkinter as tk
from tkinter import ttk

from dialogs import bring_forward, place_center, style_window
from library_page import MODELS, ImportJob, ToolJob, nlp_python
from theme import ACCENT, BG, F_LABEL, F_SMALL, F_UI, LINE, MUTED, TEXT, TEXT_DIM, FlatButton

LANG_NAMES = {"grc": "Ancient Greek", "la": "Latin"}
BUILDING = re.compile(r"(Reading|Building) |\s+[\w &'.-]+: [\d,]+")
WARN = "#EE7D45"
OK = "#8CC152"

# what each step is, what it runs, and roughly what it costs
STEPS = {
    ("dicts", "grc"): {
        "title": "Greek dictionaries",
        "what": "LSJ and Middle Liddell, with short definitions",
        "size": "about 300 MB to download, 80 MB once built",
        "tool": "build_lexicon.py", "files": 52,          # the files it downloads, for the progress bar
        "build_step": 0.06,                               # each line it prints while building
        "sources": ("lsj", "ml"),                         # what it downloaded, removed once it's built
    },
    ("dicts", "la"): {
        "title": "Latin dictionaries",
        "what": "Lewis & Short, Lewis's Elementary, Whitaker's Words",
        "size": "about 100 MB to download, 90 MB once built",
        "tool": "build_latin.py", "files": 6, "build_step": 0.03,
        "sources": ("latin",),
    },
    ("odycy", "grc"): {
        "title": "OdyCy, the accurate Greek lemmatizer",
        "what": "reads each word in its sentence, so far fewer words get the wrong headword",
        "size": "about 130 MB to download, 320 MB on disk",
        "tool": "install_odycy.py",
        # how far each of its lines means it's got; each package it installs adds a little
        "marks": [("Downloading uv", 0.03), ("Downloading Python", 0.12), ("Making", 0.3),
                  ("Downloading the OdyCy model", 0.35), ("Downloading spaCy", 0.45), ("Resolved", 0.5),
                  ("Prepared", 0.82), ("Installed", 0.86), ("Checking", 0.9)],
    },
    ("latincy", "la"): {
        "title": "LatinCy, which reads Latin in its sentences",
        "what": "reads each word in its sentence: amīcī the genitive, or amīcī the friends",
        "size": "about 155 MB to download, 310 MB on disk",
        "tool": "install_latincy.py",
        "marks": [("Downloading uv", 0.03), ("Downloading Python", 0.1), ("Making", 0.2),
                  ("Downloading the LatinCy model", 0.25), ("Downloading spaCy", 0.5), ("Resolved", 0.55),
                  ("Prepared", 0.82), ("Installed", 0.86), ("Checking", 0.9)],
    },
    ("texts", "grc"): {
        "title": "Ten Greek starter texts",
        "what": "Homer, Plato, Xenophon, Herodotus, Sophocles, John and more",
        "args": ["--starter"],
    },
    ("texts", "la"): {
        "title": "Ten Latin starter texts",
        "what": "Vergil, Caesar, Cicero, Ovid, Catullus, Horace and more",
        "args": ["--starter-latin"],
    },
}


def needs_setup(app, lang: str) -> list[tuple[str, str]]:
    """The steps a language still needs: its dictionaries if they aren't built, then
    its starter texts if the library has none of its texts."""
    steps = []
    if not app.lexicon.available_for(lang):
        steps.append(("dicts", lang))
    if not any(w["urn"].startswith("urn:cts:latinLit" if lang == "la" else "urn:cts:greekLit")
               for w in app.library.works()):
        steps.append(("texts", lang))
    return steps


# installing the model that reads a language in its sentences
MODEL_STEPS = {"grc": ("odycy", "grc"), "la": ("latincy", "la")}


def model_installed(lang: str) -> bool:
    return nlp_python(lang) is not None


def odycy_installed() -> bool:
    return model_installed("grc")


def wanted(app, st: tuple[str, str]) -> bool:
    """Is this step still to do?"""
    if st in MODEL_STEPS.values():
        return not model_installed(st[1])
    return st in needs_setup(app, st[1])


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


def refresh_pages(app, keys=("library", "dicts", "grammars", "typing", "production", "settings")) -> None:
    """The pages that show what's set up (and the languages you study) look again."""
    mgr = getattr(app, "manager", None)
    if mgr is None:
        return
    for key in keys:
        page = mgr.pages.get(key)
        if page is not None and hasattr(page, "languages_changed"):
            page.languages_changed()


def let_go(app, lang: str) -> None:
    """Stop the Production page's model, so its files and the tables can be replaced or removed."""
    mgr = getattr(app, "manager", None)
    page = mgr.pages.get("production") if mgr is not None else None
    if page is not None:
        page.let_go(lang)


def _showing(win) -> bool:
    try:
        return bool(win.winfo_exists() and win.winfo_viewable())
    except tk.TclError:
        return False


class Setup:
    """Runs setup steps one after another in the background. While it runs it's
    app.setup; windows watch it with listen()."""

    def __init__(self, app, steps: list[tuple[str, str]]):
        self.app, self.steps = app, steps
        self.state = {st: "waiting" for st in steps}    # waiting, running, done, failed, stopped
        self.started: dict = {}
        self.took: dict = {}
        self.progress = {st: 0.0 for st in steps}
        self.line = ""                      # the latest line the running tool printed
        self.problem = ""                   # the latest line that reported something going wrong
        self.error = ""
        self.current: tuple[str, str] | None = None
        self.job = None
        self.stopping = False
        self.listeners: list = []
        self.windows: list = []             # the windows showing it: no balloon at the end while one is open
        app.setup = self
        self._remember()
        self._next()

    def _remember(self) -> None:
        """What's left, in case the app is quit before it's done: it carries on next time."""
        left = [st for st in self.steps if self.state[st] in ("waiting", "running")]
        self.app.store.set_setting("setup_pending", ",".join(f"{k}:{lang}" for k, lang in left))

    @property
    def finished(self) -> bool:
        return self.current is None

    @property
    def ok(self) -> bool:
        return all(v == "done" for v in self.state.values())

    def fraction(self) -> float:
        part = {"done": lambda st: 1.0, "running": lambda st: self.progress[st]}
        return sum(part.get(self.state[st], lambda st: 0.0)(st) for st in self.steps) / max(1, len(self.steps))

    def add(self, steps: list[tuple[str, str]]) -> None:
        """More to do once what's running is done."""
        for st in steps:
            if st not in self.state or self.state[st] in ("failed", "stopped"):
                if st not in self.state:
                    self.steps.append(st)
                self.state[st], self.progress[st] = "waiting", 0.0
        self._remember()
        self._tell()

    def listen(self, fn) -> None:
        self.listeners.append(fn)

    def _tell(self) -> None:
        for fn in list(self.listeners):
            try:
                fn()
            except tk.TclError:             # its window has gone
                self.listeners.remove(fn)

    def stop(self) -> None:
        self.stopping = True
        if self.job is not None:
            self.job.stop()

    def _next(self) -> None:
        todo = [st for st in self.steps if self.state[st] == "waiting"]
        if not todo or self.stopping:
            for st in todo:
                self.state[st] = "stopped"
            self.current = None
            self.app.setup = None
            self._finished()
            self._refresh_pages()
            self._tell()
            return
        st = self.current = todo[0]
        if getattr(self.app, "import_job", None) is not None:       # a text import is running: wait for it
            self.line = "Waiting for the import that's running to finish…"
            self._tell()
            self.app.root.after(2000, self._next)
            return
        let_go(self.app, st[1])             # what's about to be repaired or built mustn't be in use
        info = STEPS[st]
        self.state[st] = "running"
        self.started[st] = time.time()
        self.line, self.problem = "Starting…", ""
        self._refresh_pages()
        self._tell()
        try:
            if "tool" in info:
                self.job = ToolJob(self.app, info["tool"], [], self._on_line, self._on_done)
            else:
                self.job = ImportJob(self.app, info["args"], self._on_line, self._on_done)
        except OSError as e:
            self.error = f"Couldn't start: {e}"
            self.state[st] = "failed"
            self.stopping = True
            self._next()

    def _on_line(self, line: str) -> None:
        if not line.strip():
            return
        st = self.current
        self.line = line.strip()
        if re.search(r"failed: |Error\b|error\b", line):
            self.problem = self.line
        info = STEPS[st]
        if st[0] == "dicts":
            if line.startswith("Downloading"):
                self.progress[st] = min(0.7, self.progress[st] + 0.7 / info["files"])
            elif line.lower().startswith("done in"):
                self.progress[st] = 1.0
            elif BUILDING.match(line):      # "Building LSJ…", "  lsj: 116,502 entries" (not an error's lines)
                self.progress[st] = min(0.95, max(self.progress[st], 0.7) + info["build_step"])
        elif st in MODEL_STEPS.values():
            bare = line.strip()             # (uv's own lines come indented)
            for prefix, at in info["marks"]:
                if bare.startswith(prefix):
                    self.progress[st] = max(self.progress[st], at)
            if bare.startswith("Downloaded ") and self.progress[st] >= 0.5:      # one of the big packages
                self.progress[st] = min(0.8, self.progress[st] + 0.05)
            if line.lower().startswith("done in"):
                self.progress[st] = 1.0
        else:
            m = re.search(r"\[(\d+)/(\d+)\]", line)
            if m:
                self.progress[st] = (int(m.group(1)) - 1) / int(m.group(2))
        self._tell()

    def _on_done(self, code: int) -> None:
        st = self.current
        self.job = None
        self.took[st] = time.time() - self.started[st]
        if code == 0 and st[0] == "dicts":
            lang = st[1]
            self.app.lexicon.reload(lang)
            ok = self.app.lexicon.available_for(lang)
            if ok:                          # the downloads are only needed to build it again
                for sub in STEPS[st]["sources"]:
                    shutil.rmtree(os.path.join(self.app.dir, "sources", sub), ignore_errors=True)
        elif st in MODEL_STEPS.values():    # the tool checked it reads: texts from here on use it
            ok = code == 0 and model_installed(st[1])
            setattr(self.app, MODELS[st[1]][1], True if ok else None)
        else:                               # the tool carries on past a work it can't fetch: did any come?
            ok = code == 0 and st not in needs_setup(self.app, st[1])
        if ok:
            self.state[st] = "done"
            self._remember()
        elif self.stopping:
            self.state[st] = "stopped"
        else:
            self.state[st] = "failed"
            self.error = self._explain(self.problem or self.line)
            if st in MODEL_STEPS.values():  # nothing after needs it: texts are read without
                self.error = f"{MODELS[st[1]][0]} couldn't be installed. " + \
                    self.error.replace("Something went wrong: ", "")
            else:
                self.stopping = True        # what comes after may need it
        self._refresh_app()
        self._next()

    @staticmethod
    def _explain(line: str) -> str:
        if re.search(r"URLError|urlopen error|getaddrinfo|timed out|ConnectionReset|HTTP Error|RemoteDisconnected|"
                     r"Couldn't download", line):
            return "Couldn't download everything: check the internet connection and try again."
        return f"Something went wrong: {line}" if line else "Something went wrong."

    def _refresh_app(self) -> None:
        app = self.app
        app.library.reload()
        if hasattr(app, "vocab"):
            app.vocab.refresh(force=True)
        app.changed()
        self._refresh_pages()

    def _refresh_pages(self) -> None:
        refresh_pages(self.app)

    def _finished(self) -> None:
        app = self.app
        app.store.set_setting("setup_offered", "1")
        app.store.set_setting("setup_pending", "")     # done, or stopped or failed in front of you
        if not any(_showing(w) for w in self.windows):
            if self.ok:
                app.shell.balloon("Scriptorium is set up", "Your dictionaries and texts are ready.")
            elif not self.stopping or self.error:
                app.shell.balloon("Setup didn't finish", self.error or "Open the Dictionaries page to try again.")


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
        self._label("Welcome to Scriptorium", font=("Segoe UI Semibold", 16))
        self._label("Before you start reading, Scriptorium needs its dictionaries. They're downloaded and "
                    "built once, and after that everything works offline. Choose what to set up:",
                    fg=TEXT_DIM, pady=(int(8 * s), int(14 * s)))
        studied = self.app.store.languages()
        self.langs, self.models, self.model_boxes = {}, {}, {}
        for lang in ("grc", "la"):
            var = tk.BooleanVar(value=lang in studied)
            self.langs[lang] = var
            info = STEPS[("dicts", lang)]
            ttk.Checkbutton(self.body, text=LANG_NAMES[lang], variable=var,
                            command=lambda lang=lang: self._ticked(lang)).pack(anchor="w")
            self._label(f"{info['what']} · {info['size']}", fg=MUTED, font=F_SMALL,
                        pady=(0, int(8 * s)), padx=int(24 * s))
            have = model_installed(lang)
            model = self.models[lang] = tk.BooleanVar(value=var.get() and not have)
            box = self.model_boxes[lang] = ttk.Checkbutton(
                self.body, text={"grc": "With OdyCy, the accurate lemmatizer",
                                 "la": "With LatinCy, the same for Latin"}[lang], variable=model)
            box.pack(anchor="w", padx=(int(24 * s), 0))
            self._label({"grc": "Matches each word to its headword by reading its sentence: far fewer wrong "
                                "headwords. About 130 MB more to download.",
                         "la": "Tells rosa from rosā by the sentence. About 155 MB more to download."}[lang],
                        fg=MUTED, font=F_SMALL, pady=(0, int(8 * s)), padx=int(48 * s))
            if have or not var.get():
                box.state(["disabled"])
        self.texts = tk.BooleanVar(value=True)
        ttk.Checkbutton(self.body, text="Also import ten well-known texts in each", variable=self.texts).pack(
            anchor="w", pady=(int(4 * s), 0))
        self._label("Homer, Plato, Herodotus… and Vergil, Caesar, Ovid…: you can add hundreds more from the "
                    "Library later.", fg=MUTED, font=F_SMALL, pady=(0, int(14 * s)), padx=int(24 * s))
        self._label("It takes a few minutes. You can close this window and carry on: setting up goes on "
                    "in the background, and the tray icon tells you when it's done.",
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

    def _later(self):
        self.app.store.set_setting("setup_offered", "1")
        self.top.destroy()

    def _go(self):
        langs = [lang for lang, var in self.langs.items() if var.get()]
        if not langs:
            self.msg.config(text="Tick a language first.")
            return
        self.app.store.set_setting("languages", ",".join(langs))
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
        self.head = self._label("Setting up", font=("Segoe UI Semibold", 16), pady=(0, int(12 * s)))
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
            got = " and ".join(f"{LANG_NAMES[lang].replace('Ancient ', '')} texts are read with {MODELS[lang][0]}"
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
        if self.top.winfo_exists():
            self.top.destroy()
