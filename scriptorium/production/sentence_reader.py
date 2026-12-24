"""Keeps OdyCy or LatinCy running, to read sentences one after another.

Loading a model takes several seconds and reading a sentence a few hundredths of one, so
tools/read_sentences.py is started once, in the lemmatizer's own Python, and asked
through its input. The app has a SentenceReader for each language (ui/model_readers.py), which
the Production page and the sentence window share: a thread of its own does the work, so
no window ever waits, and the model is let go after a while unused (it takes a few hundred MB of memory). The importer uses a Worker by itself.

Standard library only: the import tool runs this from any Python.
"""
from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
from dataclasses import dataclass, field

from scriptorium.lang.languages import LANGUAGES

IDLE = 600                  # seconds unused before the model is let go


class WorkerError(Exception):
    """The model couldn't be started, or stopped."""


class WorkerStuck(WorkerError):
    """The model was still reading when its time was up, so it was stopped."""


class Worker:
    """tools/read_sentences.py, running: command is how to start it."""

    def __init__(self, command: list[str]):
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        try:
            self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, env=env,
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            raise WorkerError(str(e)) from e
        self._n = 0
        try:
            first = self._answer()
        except WorkerError:
            self.close()
            raise
        if "ready" not in first:
            self.close()
            raise WorkerError(first.get("error", "it didn't start"))
        self.model = first["ready"]

    def _answer(self) -> dict:
        """The next line it says (anything a library prints in between is passed over)."""
        for raw in self.proc.stdout:
            try:
                got = json.loads(raw)
            except ValueError:
                continue
            if isinstance(got, dict):
                return got
        raise WorkerError("it stopped")

    def read(self, texts: list[str], limit: float | None = None) -> list[list]:
        """Each text's tokens: [[text, start, pos, dep, head, headword, form]]. limit: how many seconds it may
        take. spaCy's parser goes round in circles for ever on a few passages, and nothing but stopping its
        program ends that, so then it's stopped and WorkerStuck is raised."""
        if limit is None:
            return self._read(texts)
        late = threading.Event()

        def stop():
            late.set()
            self.proc.kill()
        timer = threading.Timer(limit, stop)
        timer.daemon = True
        timer.start()
        try:
            return self._read(texts, limit + 5)     # (it stops by itself too, if this program is ended first)
        except WorkerError as e:
            if late.is_set():
                raise WorkerStuck(f"no answer in {limit:g} seconds") from e
            raise
        finally:
            timer.cancel()

    def _read(self, texts: list[str], limit: float | None = None) -> list[list]:
        self._n += 1
        try:
            self.proc.stdin.write((json.dumps({"id": self._n, "texts": texts, "limit": limit}) + "\n").encode("ascii"))
            self.proc.stdin.flush()
        except (OSError, ValueError) as e:
            raise WorkerError("it stopped") from e
        while True:
            got = self._answer()
            if got.get("id") == self._n:
                break
        if "error" in got:
            raise WorkerError(got["error"])
        return got["read"]

    @property
    def running(self) -> bool:
        """Whether the model's program is still going."""
        return self.proc.poll() is None

    def close(self) -> None:
        """Closing its input ends it; if that doesn't, it's stopped."""
        for pipe in (self.proc.stdin, self.proc.stdout):
            try:
                pipe.close()
            except (OSError, ValueError):
                pass
        try:
            self.proc.wait(2)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(5)


@dataclass
class Reading:
    """What the model made of some texts, unchecked: read()'s answer."""
    n: int
    texts: list                                     # each one's tokens, as Worker.read has them
    error: str = ""


@dataclass
class Result:
    """What came of reading a text."""
    n: int                                          # the number ask() gave
    typed: str
    text: str = ""                                  # with its accents filled in
    choices: list = field(default_factory=list)     # model.Choice: the words filled in
    sentences: list = field(default_factory=list)   # model.Sentence, checked
    error: str = ""
    missing: bool = False                           # the tables of word forms aren't there yet


class SentenceReader:
    """Reads and checks texts in one language, in the background. ask() a text, then look
    in got (a queue of Results) now and then."""

    def __init__(self, lang: str, data_dir: str, command):
        self.lang, self.data_dir, self.command = lang, data_dir, command       # command() -> [program, argument…]
        self.got: queue.Queue = queue.Queue()
        self._n = 0
        self._run: _Run | None = None
        self._lock = threading.Lock()

    @property
    def loading(self) -> bool:
        """Is the model being started?"""
        run = self._run
        return run is not None and run.loading

    def ask(self, text: str) -> int:
        """Ask for a text to be read, and return its number, which its Result will have. The model is started
        if it isn't running. Only the last text asked for is sure to be answered: one still waiting is
        dropped when another comes."""
        return self._put(text, self.got)

    def read(self, texts: list[str], got: queue.Queue) -> int:
        """Ask only what the model makes of some texts (as reading.as_read() has them), whatever is right or wrong with
        them: a Reading comes into `got`, a queue of your own. Of several asked with the same queue, the last is answered."""
        return self._put(texts, got)

    def _put(self, what, got: queue.Queue) -> int:
        with self._lock:
            self._n += 1
            if self._run is None:
                self._run = _Run(self)
            self._run.asked.put((self._n, what, got))
            return self._n

    def let_go(self, run: "_Run") -> bool:
        """It's been idle: it may end, unless something has just been asked."""
        with self._lock:
            if run is self._run and not run.asked.empty():
                return False
            if run is self._run:
                self._run = None
            return True

    def close(self, wait: float = 0.0) -> None:
        """Stop now. With wait: for up to that many seconds, until its files are let go
        (before the lemmatizer is removed or repaired)."""
        with self._lock:
            run, self._run = self._run, None
        if run is not None:
            run.close()
            if wait:
                run.thread.join(wait)


class _Run:
    """The thread that does a SentenceReader's work, from the first thing asked until it's
    been idle a while or is closed."""

    def __init__(self, owner: SentenceReader):
        self.owner, self.lang, self.got = owner, owner.lang, owner.got
        self.asked: queue.Queue = queue.Queue()
        self.closed = self.loading = False
        self.worker: Worker | None = None
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self.work, name=f"reading {owner.lang}", daemon=True)
        self.thread.start()

    def work(self) -> None:
        tables = None
        try:
            while not self.closed:
                try:
                    jobs = [self.asked.get(timeout=IDLE)]
                except queue.Empty:
                    if self.owner.let_go(self):
                        return
                    continue
                while not self.asked.empty():
                    jobs.append(self.asked.get())
                if None in jobs or self.closed:
                    return
                last = {id(job[2]): job for job in jobs}            # of each asker, only the last thing still matters
                for n, what, got in last.values():
                    if isinstance(what, list):
                        self.just_read(n, what, got)
                    else:
                        tables = self.check(tables, n, what)
        finally:
            if tables is not None:
                tables.close()
            self.stop()

    def just_read(self, n: int, texts: list[str], out: queue.Queue) -> None:
        """Answer SentenceReader.read()."""
        try:
            got = Reading(n, self.ask_model(texts))
        except WorkerError as e:
            self.stop()
            got = Reading(n, [], f"{LANGUAGES[self.lang].model.name} couldn't read it ({e}).")
        except Exception as e:  # noqa: BLE001  (the window shows it)
            got = Reading(n, [], f"Something went wrong: {type(e).__name__}: {e}")
        if not self.closed:
            out.put(got)

    def check(self, tables, n: int, text: str):
        """Answer SentenceReader.ask(). Returns the tables of forms, to be used again."""
        try:
            if tables is None or not tables.available:      # a first text imported since may have built them
                from scriptorium.production.reading import BUILDERS
                if tables is not None:
                    tables.close()
                tables = BUILDERS[self.lang](self.owner.data_dir)
            got = self.read(tables, n, text)
        except WorkerError as e:
            self.stop()
            got = Result(n, text, error=f"{LANGUAGES[self.lang].model.name} couldn't read it ({e}).")
        except Exception as e:  # noqa: BLE001  (the page shows it; the next try may work)
            got = Result(n, text, error=f"Something went wrong: {type(e).__name__}: {e}")
        if not self.closed:
            self.got.put(got)
        return tables

    def read(self, tables, n: int, text: str) -> Result:
        from scriptorium.production.checker import check
        from scriptorium.production.reading import as_read, sentences
        if not tables.available:
            return Result(n, text, text, missing=True)
        full, choices = tables.accents.fill(text) if tables.accents is not None else (text, [])
        out = Result(n, text, full, choices)
        parts = sentences(full, self.lang)
        if not parts:
            return out
        for (start, part), read in zip(parts, self.ask_model([as_read(s, self.lang) for _, s in parts])):
            s = tables.sentence(part, read, start)
            if s.words:
                check(s)
                out.sentences.append(s)
        return out

    def ask_model(self, texts: list[str]) -> list[list]:
        """Read by the model, started if it isn't running (or has stopped since)."""
        if self.worker is not None:
            try:
                return self.worker.read(texts)
            except WorkerError:
                if self.worker.running or self.closed:
                    raise
            self.stop()
        self.loading = True
        try:
            worker = Worker(self.owner.command())
        finally:
            self.loading = False
        with self.lock:
            self.worker = worker
        if self.closed:
            raise WorkerError("it was stopped")
        return worker.read(texts)

    def stop(self) -> None:
        with self.lock:
            worker, self.worker = self.worker, None
        if worker is not None:
            worker.close()

    def close(self) -> None:
        self.closed = True
        with self.lock:
            worker = self.worker
        if worker is not None and worker.running:
            worker.proc.kill()
        self.asked.put(None)
