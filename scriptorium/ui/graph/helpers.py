"""What the graph's nodes need that takes long or comes from outside (notebook/nodes/base.py: Helpers), done so that the window
never waits: a search or a count in a thread, what reads the app's own databases a little at a time, a sentence by the
language's model, and a manuscript's page or another edition from the web, but only once you've asked for it."""
from __future__ import annotations

import queue
import threading
import time
import traceback
from collections import deque
from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING

from scriptorium.importing import other_edition
from scriptorium.jobs.models import nlp_python
from scriptorium.lang.languages import LANG_NAMES, LANGUAGES, lang_of_urn
from scriptorium.manuscripts import iiif
from scriptorium.notebook.nodes.base import Failed, Helpers, NotYet
from scriptorium.production.reading import as_read
from scriptorium.scripting.host import WAITING
from scriptorium.texts.other_editions import Pasted
from scriptorium.texts.passages import is_verse
from scriptorium.ui.compare_window import beside, edition_name, editions_of
from scriptorium.ui.manuscript_window import FORMAT, MANIFEST_AGE, fetcher
from scriptorium.ui.model_readers import reader_for

if TYPE_CHECKING:
    from scriptorium.ui.graph.pane import GraphPane

KEPT = 120                                              # results that are kept
EVERY = 40                                              # thousandths of a second between two looks at what has come
WAIT = 4                                                # and while something here waits for what's outside
SLICE = .012                                            # seconds that something done here takes at a time
ROOM = (1500, 2000)                                     # pixels: a manuscript's page is fetched to fit in this
Stop = threading.Event


class Background(Helpers):
    """The graph's. `come()` is called when something has been worked out."""

    def __init__(self, pane: GraphPane, come: Callable[[], None]):
        self.pane, self.app, self.come = pane, pane.app, come
        self._kept: dict[tuple, tuple[object, object]] = {}     # {what: (which version of it, what came of it)}
        self._asked: dict[tuple, tuple[object, Stop]] = {}
        self._jobs: deque = deque()                     # for the thread: (what, its version, what to do, when to stop)
        self._more = threading.Condition()
        self._thread: threading.Thread | None = None
        self._ended = False
        self._steps: dict[tuple, Iterator] = {}
        self._reading: dict[tuple, queue.Queue] = {}
        self._results: queue.Queue = queue.Queue()
        self._job, self._pause = None, 1
        self._allowed: set[tuple] = set()               # what you've asked to have from the web
        self._manifests: dict[str, object] = {}

    # ------------------------------------------------------------ asking
    def _get(self, key: tuple, version: object, start: Callable[[], None]) -> object:
        """What came of this. If it isn't there, or is of another version, it's started; meanwhile the old one will do."""
        got = self._kept.get(key)
        if got is None or got[0] != version:
            asked = self._asked.get(key)
            if asked is None or asked[0] != version:
                if asked is not None:
                    asked[1].set()
                self._asked[key] = version, Stop()
                start()
                self._watch()
            if got is None:
                raise NotYet
        if isinstance(got[1], Failed):
            raise got[1]
        return got[1]

    def later(self, key: tuple, version: object, begin: Callable[[], Callable[[Stop], object]]) -> object:
        """See Helpers."""
        return self._get(key, version, lambda: self._work(key, version, begin()))

    def _work(self, key: tuple, version: object, do: Callable[[Stop], object]):
        with self._more:
            self._jobs.append((key, version, do, self._asked[key][1]))
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, daemon=True, name="graph")
                self._thread.start()
            self._more.notify()

    def _run(self):
        while True:
            with self._more:
                while not self._jobs and not self._ended:
                    self._more.wait()
                if self._ended:
                    return
                key, version, do, stop = self._jobs.popleft()
            if stop.is_set():
                continue
            try:
                its = do(stop)
            except Exception as e:  # noqa: BLE001  (a library that's busy, no network: the node says so)
                if not isinstance(e, (iiif.FetchError, OSError)):
                    traceback.print_exc()
                its = Failed(str(e) or type(e).__name__)
            self._results.put((key, version, its, stop))

    def steps(self, key: tuple, version: object, begin: Callable[[], Iterator]) -> object:
        """See Helpers."""
        def start():
            self._steps[key] = begin()
        return self._get(key, version, start)

    def _go_on(self):
        """Do a little of what has to be done here."""
        until, waited = time.perf_counter() + SLICE, set()
        while len(waited) < len(self._steps) and time.perf_counter() < until:
            key, its = next(iter(self._steps.items()))
            try:
                if next(its) is WAITING:                # (the others have their turn)
                    waited.add(key)
                    self._steps[key] = self._steps.pop(key)
                continue
            except StopIteration as e:
                done = e.value
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                done = Failed(str(e) or type(e).__name__)
            del self._steps[key]
            self._results.put((key, self._asked[key][0], done, self._asked[key][1]))
        self._pause = WAIT if waited else 1

    def _watch(self):
        if self._job is None and not self._ended:
            self._job = self.pane.frame.after(EVERY if not self._steps else self._pause, self._poll)

    def _poll(self):
        self._job = None
        self._go_on()
        for key, got in list(self._reading.items()):
            try:
                its = got.get_nowait()
            except queue.Empty:
                continue
            del self._reading[key]
            self._results.put((key, "", its.error or its.texts[0], self._asked[key][1]))
        new = False
        while not self._results.empty():
            key, version, its, stop = self._results.get()
            if stop.is_set():
                continue
            self._asked.pop(key, None)
            self._kept.pop(key, None)
            self._kept[key] = version, its
            while len(self._kept) > KEPT:
                del self._kept[next(iter(self._kept))]
            new = True
        if new:
            self.come()
        if self._asked:
            self._watch()

    @property
    def busy(self) -> bool:
        """Whether anything is being worked out."""
        return bool(self._asked)

    def forget(self):
        """Another graph is open: what hasn't been begun for the last one needn't be."""
        with self._more:
            waiting = [key for key, *_ in self._jobs]
            self._jobs.clear()
        for key in [*waiting, *self._steps]:
            asked = self._asked.pop(key, None)
            if asked is not None:
                asked[1].set()
        self._steps.clear()

    def close(self):
        """The app is ending."""
        with self._more:
            self._ended = True
            self._more.notify()
        for _, stop in self._asked.values():
            stop.set()
        if self._job is not None:
            self.pane.frame.after_cancel(self._job)
            self._job = None

    # ------------------------------------------------------------ a sentence
    def tokens(self, lang: str, text: str) -> list | str:
        """See Helpers."""
        key = ("tokens", lang, text)
        if key not in self._kept and not nlp_python(lang):
            return (f"This needs {LANGUAGES[lang].model.name}, which reads {LANG_NAMES[lang]} in its sentences. Double-click here "
                    "to see how to get it.")

        def start():
            got = self._reading[key] = queue.Queue()
            reader_for(self.app, lang).read([as_read(text, lang)], got)
        return self._get(key, "", start)

    # ------------------------------------------------------------ from the web
    @staticmethod
    def _wanted(of: dict) -> tuple:
        return tuple(str(of.get(k)) for k in ("kind", "urn", "manifest", "canvas", "at", "other"))

    def allow(self, of: dict):
        """You've put this on the graph, or asked for it: it may be fetched."""
        self._allowed.add(self._wanted(of))
        for key in [k for k, (_, its) in self._kept.items() if isinstance(its, Failed)]:
            del self._kept[key]                         # (and what couldn't be had before is tried again)

    def editions(self, urn: str) -> list[tuple[str, str]]:
        """See Helpers."""
        return [(e.key, edition_name(e, self._folder)) for e in editions_of(self.app, urn)]

    @property
    def _folder(self) -> str:
        return other_edition.folder_of(self.app.dir)

    def collated(self, urn: str, key: str) -> object:
        """See Helpers."""
        folder, lib = self._folder, self.app.library
        e = next((x for x in editions_of(self.app, urn) if x.key == key), None)
        if e is None:
            return "That edition isn't there any more."
        if not isinstance(e, Pasted) and not other_edition.kept(e, folder) and \
                self._wanted({"kind": "editions", "urn": urn, "other": key}) not in self._allowed:
            return "The other edition isn't on this computer yet."

        def begin():
            rows = lib.passages(urn)
            mine, verse = [r[1:4] for r in rows], is_verse(rows)
            return lambda stop: beside(e, folder, mine, lang_of_urn(urn), verse)
        return self.later(("collated", urn, key), lib.stamp, begin)

    def manifest(self, entry: dict) -> object:
        """See Helpers."""
        url = entry["manifest"]
        if self._manifests.get(url) is None:
            data = fetcher(self.app).cached(url)
            self._manifests[url] = arranged(data, entry) if data else None
        return self._manifests[url]

    def page_picture(self, entry: dict, of: dict, which: Callable[[object], int | None]) -> object:
        """See Helpers."""
        its = self._wanted(of)
        if its not in self._allowed:
            return "The page isn't on this computer yet."
        fetch = fetcher(self.app)

        def do(stop):
            man = arranged(fetch.get(entry["manifest"], MANIFEST_AGE), entry)
            k = which(man)
            if k is None:
                return "Which page it's on can't be told."
            return man, k, iiif.page_picture(fetch, man.pages[k], ROOM, FORMAT)
        return self.later(("page", *its), "", lambda: do)

    def picture(self, name: str, data: bytes) -> str:
        """See Helpers."""
        return self.pane.sources.keep_picture(name, data)


def arranged(data: bytes, entry: dict):
    """A manuscript's list of pages, in the book's own order if the list of manuscripts has that."""
    man = iiif.Manifest.from_bytes(data, entry["manifest"])
    if entry.get("pages"):
        man.arrange(entry["pages"])
    return man
