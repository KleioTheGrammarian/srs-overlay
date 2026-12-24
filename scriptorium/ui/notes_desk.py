"""What the tabs of the Notes page share (ui/notes_page.py): the notes' files and their index, what a link leads to, which
words are Latin, and the pictures in a note.

The index is brought up to date in a thread whenever the page is shown or the window is come back to, so what another
program did to the files is seen."""
from __future__ import annotations

import os
import re
import threading
import time
import tkinter as tk
import webbrowser
from collections.abc import Callable
from tkinter import filedialog, messagebox

from scriptorium.notebook.files import NameProblem, Notebook, ending, is_graph, join, parent, title
from scriptorium.notebook.index import Index, plain
from scriptorium.notebook.markdown import Link
from scriptorium.notebook.references import References
from scriptorium.notebook.words import is_latin
from scriptorium.texts.citations import LANG, Cite
from scriptorium.ui.pictures import IMAGE_TYPES, MAX_NOTES_IMAGE, clipboard_image, image_file
from scriptorium.ui.platform import system
from scriptorium.ui.theme import greek_family

LOOK_AGAIN = 2.0                                        # seconds: the folder isn't looked through more often than this
PICTURE_FILES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff")
MOST_PICTURE = 30 * 1024 * 1024                         # bytes
PICTURES = "Pictures"                                   # the folder pictures put in notes go in


class Desk:
    """The notes, for whatever shows them. `say` says something at the bottom of the page, and `looked(changed)` is called
    when the folder has been looked through."""

    def __init__(self, mgr, frame: tk.Misc, say: Callable, looked: Callable[[bool], None]):
        self.mgr, self.app, self.frame, self.say, self.looked = mgr, mgr.app, frame, say, looked
        self.book = Notebook(os.path.join(self.app.dir, "notes"))
        self.family = greek_family(self.app.root)
        self._index: Index | None = None
        self._refs: tuple = (None, None)
        self._works: set[str] = set()
        self.thread: threading.Thread | None = None     # the one that's looking through the folder, while it does
        self._looked, self._looked_before, self._changed = 0.0, False, False
        self._latin: dict[str, bool] = {}
        self._pictures: dict[str, str] | None = None

    # ------------------------------------------------------------ keeping up
    @property
    def index(self) -> Index:
        """What's in the notes. The file it's kept in is opened the first time it's wanted."""
        if self._index is None:
            self._index = Index(os.path.join(self.app.dir, "notes.db"), self.book)
        return self._index

    def look(self, now: bool = False):
        """Look through the folder for what's new, in a thread. Not again and again: once in a while is enough."""
        if self.thread is not None or not now and time.monotonic() - self._looked < LOOK_AGAIN:
            return
        self._looked = time.monotonic()
        index, first = self.index, not self._looked_before
        self._looked_before = True

        def go():
            try:
                if first:
                    self.book.tidy()
                self._changed = index.refresh(lambda: self._index is not index)
            except Exception as e:                      # (it's only the index; it's said in error.log)
                self._changed = False
                self.app.log_text(f"The notes couldn't be read in: {e!r}")
        self.thread = threading.Thread(target=go, daemon=True)
        self.thread.start()
        self.frame.after(30, self._looking)

    def _looking(self):
        if self.thread is None:
            return
        if self.thread.is_alive():
            self.frame.after(40, self._looking)
            return
        self.thread = None
        if self._index is None:                         # (the page has been closed meanwhile)
            return
        if self._changed:
            self._pictures = None
        self.looked(self._changed)

    def wait(self):
        """Let the thread finish: the links must be known before something is renamed."""
        if self.thread is not None:
            self.thread.join()

    def close(self):
        """The app is ending."""
        index, self._index = self._index, None
        if index is not None:
            index.close()

    def languages_changed(self):
        """Dictionaries came or went: what's Latin may be told differently."""
        self._latin.clear()

    def copy(self, text: str):
        """Put a text on the clipboard."""
        self.mgr.top.clipboard_clear()
        self.mgr.top.clipboard_append(text)

    # ------------------------------------------------------------ links
    def find(self, text: str) -> list[tuple[int, int, Link]]:
        """The places in texts and grammars that a text names."""
        stamp, refs = self._refs
        if refs is None or stamp != self.app.library.stamp:
            stamp, works = self.app.library.stamp, self.app.library.works()
            refs = References([(w["urn"], w["author"], w["title"]) for w in works])
            self._works = {w["urn"] for w in works}
            self._refs = stamp, refs
        return refs.find(text)

    def leads(self, link: Link, at: str) -> bool:
        """Whether a link in the note `at` leads somewhere."""
        if link.kind == "note":
            return not link.target or self.index.resolve(link.target, at) is not None
        if link.kind == "text":
            return link.target in self._works
        if link.kind == "image":
            return "://" in link.target or self.picture_path(link.target, at) is not None
        return True

    def follow(self, link: Link, at: str) -> bool:
        """A link in the note `at` was clicked: go where it leads, if that's outside the notes. Whether it is."""
        if link.kind == "web" or link.kind == "image" and "://" in link.target:
            if re.match(r"(https?|mailto):", link.target, re.IGNORECASE):       # (never anything else)
                webbrowser.open(link.target)
        elif link.kind == "image":
            path = self.picture_path(link.target, at)
            if path and path.lower().endswith(PICTURE_FILES):       # (only a picture: anything else might be a program)
                system.open_path(path)
            elif path:
                self.say(f"{link.target} isn't a picture.")
            else:
                self.say(f"There's no picture called {link.target} in the notes' folder.")
        elif link.kind == "section":
            self.mgr.open_grammar(LANG[link.target], link.part)
        elif link.kind == "text":
            if link.target in self._works:
                place = link.part.split("-")[0]
                self.app.open_reader(link.target).go_to_citation(Cite(link.target, place, 0, 0, 0))
            else:
                self.say("That text isn't in your library.",
                         ("Get it…", lambda: self.mgr.pages["library"].open_import(urns=[link.target])))
        else:
            return False
        return True

    def names(self, begun: str, at: str, most: int = 8) -> list[tuple[str, str, str]]:
        """The notes to offer for a link in the note `at`, by what's been typed of its name: (name, what to write, folder)."""
        return [(title(p), self.index.link_to(p, at), parent(p).replace("/", " › "))
                for p in self.notes_called(begun, most, but=at)]

    def notes_called(self, begun: str, most: int = 8, but: str = "") -> list[str]:
        """The notes with this in their names, the likeliest first."""
        wanted, its = plain(begun), []
        for path in self.index.paths():
            name = plain(title(path))
            at = name.find(wanted)
            if at >= 0 and path != but and not is_graph(path):
                its.append(((at > 0 and not name[at - 1].isspace(), at > 0, len(name), name), path))
        return [p for _, p in sorted(its)[:most]]

    # ------------------------------------------------------------ words
    def is_latin(self, text: str, alone: bool) -> bool:
        """Whether a line of a note is Latin."""
        return is_latin(text, self._knows, alone)

    def _knows(self, word: str) -> bool:
        got = self._latin.get(word)
        if got is None:
            try:
                got = bool(self.app.lexicon.of(word).morph.headwords(word))
            except (OSError, RuntimeError):
                got = False
            self._latin[word] = got
        return got

    # ------------------------------------------------------------ pictures
    def picture_path(self, target: str, at: str) -> str | None:
        """Where a picture in the note `at` is: beside the note, from the top, or anywhere by its name. Only in the notes'
        folder."""
        for place in (join(parent(at), target), target):
            try:
                full = self.book.full(place)
            except NameProblem:
                continue
            if os.path.isfile(full):
                return full
        if self._pictures is None:
            self._pictures = {}
            for folder, inner, names in os.walk(self.book.folder):
                inner[:] = [n for n in inner if not n.startswith(".")]
                for n in names:
                    if not ending(n):
                        self._pictures.setdefault(n.casefold(), os.path.join(folder, n))
        return self._pictures.get(target.replace("\\", "/").rpartition("/")[2].casefold())

    def picture(self, target: str, at: str) -> bytes | None:
        """A picture's file, or None if there isn't one here."""
        path = self.picture_path(target, at) if "://" not in target else None
        if path is None:
            return None
        try:
            if os.path.getsize(path) > MOST_PICTURE:
                return None
            with open(path, "rb") as f:
                return f.read()
        except OSError:
            return None

    def pictures_changed(self):
        """A picture was put among the notes: look for them again when one's wanted."""
        self._pictures = None

    def new_picture(self, choose: bool) -> str:
        """Put a picture among the notes, the one that's copied or one chosen from a file: its name, or "" if there's none."""
        name = f"Picture {time.strftime('%Y-%m-%d %H.%M.%S')}"
        try:
            if choose:
                path = filedialog.askopenfilename(parent=self.mgr.top, title="Put in a picture", filetypes=IMAGE_TYPES)
                if not path:
                    return ""
                data = image_file(path, MAX_NOTES_IMAGE)
                name = re.sub(r'[\\/:*?"<>|\[\]#^]', " ", os.path.splitext(os.path.basename(path))[0]).strip(" .")[:80] or name
            else:
                data = clipboard_image(MAX_NOTES_IMAGE)
                if data is None:
                    return ""
            path = self.book.add_file(PICTURES, name + (".png" if data.startswith(b"\x89PNG") else ".jpg"), data)
        except (ValueError, OSError) as e:
            messagebox.showerror("Picture", str(e), parent=self.mgr.top)
            return ""
        self._pictures = None
        return path.rpartition("/")[2]
