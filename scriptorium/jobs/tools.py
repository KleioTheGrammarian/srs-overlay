"""Running the tools (scriptorium/tools) in the background, and passing on what they print."""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading

from scriptorium import paths
from scriptorium.jobs.models import model_ok, nlp_python
from scriptorium.toolrun import tool_command


class ToolJob:
    """Runs one of the tools in the background and streams its output to on_line;
    on_done gets its exit code. One runs at a time: it's app.import_job meanwhile."""

    def __init__(self, app, script: str, args: list[str], on_line, on_done, python: str | None = None):
        self.app, self.on_line, self.on_done = app, on_line, on_done
        # the tool writes where the app reads, however either was started
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1", SCRIPTORIUM_DATA=os.path.abspath(app.dir))
        self.q: queue.Queue = queue.Queue()
        self.proc = subprocess.Popen(
            tool_command(script, args, python), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, env=env, cwd=paths.APP_DIR,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        threading.Thread(target=self._read, daemon=True).start()
        app.import_job = self
        self._poll()

    def _read(self):
        for raw in self.proc.stdout:
            self.q.put(raw.decode("utf-8", "replace").rstrip())
        self.proc.wait()
        self.q.put(None)

    def _poll(self):
        """Pass on what the tool printed; when it's finished, look at the library again
        and say so. Anything here going wrong is logged, and the rest still happens:
        otherwise the app would think the tool was still running."""
        finished = False
        try:
            while True:
                try:
                    line = self.q.get_nowait()
                except queue.Empty:
                    break
                if line is None:
                    finished = True
                    self.app.import_job = None
                    for step in (self.app.library.reload, self.app.changed,
                                 lambda: self.on_done(self.proc.returncode)):
                        self._guard(step)
                    break
                self._guard(lambda: self.on_line(line))
        finally:
            if not finished:
                self.app.root.after(150, self._poll)

    def _guard(self, fn):
        try:
            fn()
        except Exception:  # noqa: BLE001
            self.app._log_exception(*sys.exc_info())

    def stop(self):
        """End the tool, if it's still running. on_done is called as usual."""
        if self.proc.poll() is None:
            self.proc.terminate()


def _odycy(app) -> tuple[list[str], str | None]:
    """The tool runs in OdyCy's own Python, when OdyCy is known to work."""
    works = bool(model_ok(app, "grc"))
    return ["--engine", "odycy" if works else "lookup"], nlp_python("grc") if works else None


def _latincy(app) -> tuple[list[str], str | None]:
    """The tool is told where LatinCy's Python is, unless LatinCy is known not to work, and asks it."""
    python = nlp_python("la") if model_ok(app, "la") is not False else None
    return ["--latincy", python] if python else [], None


# How the import tool gets each language's model: (what to tell it, the Python it has to run in). Only one model can
# have the tool run in its Python
GIVE_MODEL = {"grc": _odycy, "la": _latincy}


class ImportJob(ToolJob):
    """Runs build_library.py (importing texts), with the models that are installed (GIVE_MODEL)."""

    def __init__(self, app, args: list[str], on_line, on_done):
        given = [give(app) for give in GIVE_MODEL.values()]
        super().__init__(app, "build_library.py", [*(a for its, _ in given for a in its), *args], on_line, on_done,
                         next((python for _, python in given if python), None))
