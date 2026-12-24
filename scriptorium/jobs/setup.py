"""Setting up a language: what there is to download and build, and doing it step by step in the background."""
from __future__ import annotations

import os
import re
import shutil
import time
import tkinter as tk

from scriptorium.jobs.models import nlp_python
from scriptorium.jobs.tools import ImportJob, ToolJob
from scriptorium.lang.languages import LANGUAGES, lang_of_urn

BUILDING = re.compile(r"(Reading|Building) |\s+[\w &'.-]+: [\d,]+")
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
    if not any(lang_of_urn(w["urn"]) == lang for w in app.library.works()):
        steps.append(("texts", lang))
    return steps


# installing the model that reads a language in its sentences
MODEL_STEPS = {l.code: (l.model.engine, l.code) for l in LANGUAGES.values()}


def model_installed(lang: str) -> bool:
    """Whether a language's model has been installed. It may still not load: see check_model in models.py."""
    return nlp_python(lang) is not None


def wanted(app, st: tuple[str, str]) -> bool:
    """Is this step still to do?"""
    if st in MODEL_STEPS.values():
        return not model_installed(st[1])
    return st in needs_setup(app, st[1])


def refresh_pages(app, keys=("library", "dicts", "grammars", "practice", "settings")) -> None:
    """The pages that show what's set up (and the languages you study) look again."""
    mgr = getattr(app, "manager", None)
    if mgr is None:
        return
    for key in keys:
        page = mgr.pages.get(key)
        if page is not None and hasattr(page, "languages_changed"):
            page.languages_changed()


def let_go(app, lang: str) -> None:
    """Stop a language's model, which the Production page or the sentence window may have started, so its files and the
    tables can be replaced or removed."""
    mgr = getattr(app, "manager", None)
    practice = mgr.pages.get("practice") if mgr is not None else None
    page = practice.built.get("production") if practice is not None else None
    if page is not None:
        page.let_go(lang)
    r = getattr(app, "sentence_readers", {}).pop(lang, None)
    if r is not None:
        r.close(wait=5)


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
        """Whether nothing is running any more, however it went."""
        return self.current is None

    @property
    def ok(self) -> bool:
        """Whether every step worked."""
        return all(v == "done" for v in self.state.values())

    def fraction(self) -> float:
        """How far along it all is, 0 to 1, each step counting the same."""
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
        """Have this called whenever something changes: a step starts or ends, or a tool prints a line."""
        self.listeners.append(fn)

    def _tell(self) -> None:
        for fn in list(self.listeners):
            try:
                fn()
            except tk.TclError:             # its window has gone
                self.listeners.remove(fn)

    def stop(self) -> None:
        """Stop the step that's running, and don't start those after it."""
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
            if ok:
                self.app.model_ok[st[1]] = True
            else:
                self.app.model_ok.pop(st[1], None)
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
                self.error = f"{LANGUAGES[st[1]].model.name} couldn't be installed. " + \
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
