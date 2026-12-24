"""The Notes page of the main window: your folders and notes at the left (notes_tree.py), and the one that's open at the right,
to read (note_view.py) or to write (note_editor.py).

A note is a Markdown file in the notes folder (notebook/files.py), saved a moment after you stop typing and whenever you go
elsewhere. What's in them all is kept in an index (notebook/index.py), brought up to date in a thread whenever the page is
shown or the window is come back to, so what another program did to the files is seen."""
from __future__ import annotations

import json
import os
import re
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox

from scriptorium.notebook.files import NOTE, Entry, NameProblem, Notebook, clean_name, inside, join, parent, title
from scriptorium.notebook.index import MOST_FOUND, Found, Index, plain
from scriptorium.notebook.markdown import Link, tick
from scriptorium.notebook.references import References
from scriptorium.notebook.words import is_latin
from scriptorium.paths import RESOURCES
from scriptorium.texts.citations import LANG, Cite
from scriptorium.ui.note_editor import NoteEditor
from scriptorium.ui.note_view import NoteView, Surroundings
from scriptorium.ui.note_words import NoteWords
from scriptorium.ui.notes_trash import NotesTrash
from scriptorium.ui.notes_tree import FoundNotes, NoteTree
from scriptorium.ui.pictures import IMAGE_TYPES, clipboard_image, image_file
from scriptorium.ui.platform import CTRL, bind_right_click, bind_shortcut, system
from scriptorium.ui.theme import (ACCENT, ACCENT_HI, BG, F_SMALL, F_SMALL_BOLD, F_TITLE, F_UI, MUTED, ON_ACCENT, SURFACE, TEXT,
                                  TEXT_DIM, WARN, Chip, FitLabel, FlatButton, entry, greek_family, menu, placeholder, retype,
                                  typed, ui_semibold)

SAVE_AFTER, TRY_AGAIN = 800, 5000                       # thousandths of a second: after the last key, and after it failed
SEARCH_AFTER = 180
SAID_FOR = 9000                                         # how long something said at the bottom stays
LOOK_AGAIN = 2.0                                        # seconds: the folder isn't looked through more often than this
EXAMPLE = os.path.join(RESOURCES, "example_note.txt")
PICTURE_FILES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff")
PICTURES = "Pictures"                                   # the folder pictures put in notes go in


class NotesPage:
    """The page. `path` is the note that's open ("" if none is), `page` the note as it was last read or saved, `mode` "read" or
    "edit"."""

    def __init__(self, mgr, parent_frame):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        self.book = Notebook(os.path.join(self.app.dir, "notes"))
        self._index: Index | None = None
        self._refs: tuple = (None, None)
        self.path, self.page, self.mode = "", None, "read"
        self.dirty = False
        self._save_job = self._search_job = self._said_job = None
        self._thread: threading.Thread | None = None
        self._looked, self._looked_before, self._changed = 0.0, False, False
        self._entries: list[Entry] | None = None
        self._latin: dict[str, bool] = {}
        self._pictures: dict[str, str] | None = None
        self._naming = False
        self.family = greek_family(self.app.root)

        f = self.frame = tk.Frame(parent_frame, bg=BG, padx=int(22 * s), pady=int(16 * s))
        f.columnconfigure(1, weight=1)
        f.rowconfigure(1, weight=1)
        top = tk.Frame(f, bg=BG)
        top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, int(8 * s)))
        tk.Label(top, text="Notes", bg=BG, fg=TEXT, font=F_TITLE).pack(side="left")
        more = FlatButton(top, "More…", lambda: self._more(more), kind="ghost", padx=int(8 * s))
        more.pack(side="right")
        FlatButton(top, "New folder", lambda: self.new_folder(), padx=int(10 * s)).pack(side="right", padx=int(6 * s))
        FlatButton(top, "New note", lambda: self.new_note(), kind="primary", padx=int(10 * s)).pack(side="right")
        self._build_left(f)
        self._build_right(f)
        self._build_bottom(f)
        mgr.top.bind("<FocusIn>", self._window_focus, add="+")

    # ------------------------------------------------------------ what it's made of
    def _build_left(self, f):
        s = self.s
        left = self.left = tk.Frame(f, bg=BG, width=int(230 * s))
        left.grid(row=1, column=0, sticky="ns", padx=(0, int(16 * s)))
        left.grid_propagate(False)
        left.columnconfigure(0, weight=1)
        left.rowconfigure(1, weight=1)
        self.search = entry(left)
        self.search.grid(row=0, column=0, sticky="ew", ipady=int(4 * s), ipadx=int(4 * s), pady=(0, int(8 * s)))
        placeholder(self.search, f"Search  ({CTRL}+F)")
        self.search.bind("<KeyRelease>", self._search_typed)
        self.search.bind("<Escape>", lambda e: self.clear_search())
        self.search.bind("<Return>", lambda e: self.found.open())
        self.search.bind("<Down>", lambda e: (self.found.step(1), "break")[1])
        self.search.bind("<Up>", lambda e: (self.found.step(-1), "break")[1])
        self.tree = NoteTree(left, s, self.open, self._row_menu, self.rename, self.move, self.delete, self._folded)
        self.tree.frame.grid(row=1, column=0, sticky="nsew")
        self.found = FoundNotes(left, s, self.family, self._open_found, lambda tag: self.search_for(f"#{tag}"))
        self.found.frame.grid(row=1, column=0, sticky="nsew")
        self.found.frame.grid_remove()

    def _build_right(self, f):
        s = self.s
        r = self.right = tk.Frame(f, bg=BG)
        r.grid(row=1, column=1, sticky="nsew")
        r.columnconfigure(0, weight=1)
        r.rowconfigure(2, weight=1)
        self.where = tk.Label(r, bg=BG, fg=MUTED, font=F_SMALL, anchor="w")
        self.where.grid(row=0, column=0, sticky="ew")
        head = self.head = tk.Frame(r, bg=BG)
        head.grid(row=1, column=0, sticky="ew", pady=(0, int(6 * s)))
        head.columnconfigure(0, weight=1)
        self.name = tk.Entry(head, bg=BG, fg=TEXT, insertbackground=TEXT, relief="flat", font=ui_semibold(16), bd=0,
                             highlightthickness=1, highlightbackground=BG, highlightcolor=ACCENT_HI, selectbackground=ACCENT,
                             selectforeground=ON_ACCENT, width=10)
        self.name.grid(row=0, column=0, sticky="ew")
        self.name.bind("<Return>", lambda e: (self._name_typed(), self._to_text(), "break")[2])
        self.name.bind("<FocusOut>", lambda e: self._name_typed())
        self.name.bind("<Escape>", lambda e: (self._show_name(), self._to_text(), "break")[2])
        self.name.bind("<Down>", lambda e: (self._to_text(), "break")[1])
        self.chips = {}
        for n, (key, text) in enumerate((("read", "Read"), ("edit", "Edit"))):
            c = self.chips[key] = Chip(head, text, lambda k=key: self.set_mode(k), BG, font=F_SMALL_BOLD, padx=int(12 * s),
                                       pady=int(4 * s))
            c.grid(row=0, column=n + 1, padx=(int(6 * s) if n == 0 else 0, 0))
        body = self.body = tk.Frame(r, bg=BG)
        body.grid(row=2, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        about = Surroundings(self._find, self._leads, self.is_latin, self._picture)
        self.view = NoteView(body, s, self.family, BG, about, self.follow, self._word, lambda at: self.set_mode("edit", at))
        self.view.frame.grid(row=0, column=0, sticky="nsew")
        self.words = NoteWords(self, self.view, body, 1)
        self.view.t.bind("<Escape>", lambda e: self.words.close_word())
        bind_right_click(self.view.t, self._view_menu)
        self.editor = NoteEditor(body, s, self.family, BG, self._edited, self._names, self._put_picture,
                                 self.app.store.setting("notes_greek") == "1",
                                 lambda on: self.app.store.set_setting("notes_greek", "1" if on else "0"),
                                 lambda: self.set_mode("read"))
        self.editor.frame.grid(row=0, column=0, sticky="nsew")
        self.editor.frame.grid_remove()
        for w in (self.view.t, self.editor.t, self.name):
            for seq, do in (("<Control-e>", lambda: self.set_mode("edit" if self.mode == "read" else "read")),
                            ("<Control-s>", self.save)):
                bind_shortcut(w, seq, lambda e, do=do: (do(), "break")[1])
                bind_shortcut(w, seq.upper().replace("CONTROL", "Control"), lambda e, do=do: (do(), "break")[1])
        empty = self.empty = tk.Frame(r, bg=SURFACE, padx=int(26 * s), pady=int(22 * s))
        self.empty_title = tk.Label(empty, bg=SURFACE, fg=TEXT, font=ui_semibold(13))
        self.empty_title.pack(anchor="w")
        self.empty_text = tk.Label(empty, bg=SURFACE, fg=TEXT_DIM, font=F_UI, justify="left", anchor="w")
        self.empty_text.pack(anchor="w", pady=(int(6 * s), int(14 * s)))
        r.bind("<Configure>", lambda e: self.empty_text.config(wraplength=max(140, min(int(460 * s), e.width - int(70 * s)))),
               add="+")
        btns = tk.Frame(empty, bg=SURFACE)
        btns.pack(anchor="w")
        FlatButton(btns, "New note", lambda: self.new_note(), kind="primary").pack(side="left")
        self.example_btn = FlatButton(btns, "Show me an example", self.make_example)
        self.example_btn.pack(side="left", padx=int(8 * s))

    def _build_bottom(self, f):
        s = self.s
        bar = tk.Frame(f, bg=BG)
        bar.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(int(6 * s), 0))
        self.count = tk.Label(bar, bg=BG, fg=MUTED, font=F_SMALL)
        self.count.pack(side="right")
        self.action = tk.Label(bar, bg=BG, fg=ACCENT_HI, font=F_SMALL_BOLD, cursor="hand2")
        self.said = FitLabel(bar, bg=BG, fg=MUTED, font=F_SMALL, anchor="w")
        self.said.pack(side="left")

    # ------------------------------------------------------------ saying things
    def say(self, text: str = "", action: tuple | None = None, wrong: bool = False, stay: bool = False):
        """Say something at the bottom of the page, with something to click after it: (what it says, what it does)."""
        if self._said_job is not None:
            self.frame.after_cancel(self._said_job)
            self._said_job = None
        self.said.config(fg=WARN if wrong else MUTED)
        self.action.pack_forget()
        if action is not None:
            self.action.config(text=action[0])
            self.action.pack(side="left", padx=(int(8 * self.s), 0), after=self.said)
            self.action.bind("<ButtonRelease-1>", lambda e: (self.say(), action[1]()))
        self.said.say(text)
        if text and not stay:
            self._said_job = self.frame.after(SAID_FOR, self.say)

    # ------------------------------------------------------------ keeping up
    @property
    def index(self) -> Index:
        """What's in the notes. The file it's kept in is opened the first time it's wanted."""
        if self._index is None:
            self._index = Index(os.path.join(self.app.dir, "notes.db"), self.book)
        return self._index

    def refresh(self):
        """Called when the page is shown: look for what has changed, and open the note that was open last."""
        first = self._entries is None
        if first:
            self._list()
            last = self.app.store.setting("notes_last")
            if last and self.book.exists(last) and not self.book.is_folder(last):
                self.open(last)
            else:
                self._show_note()
        self.words.cards_changed()
        self.look()

    def look(self, now: bool = False):
        """Look through the folder for what's new, in a thread. Not again and again: once in a while is enough."""
        if self._thread is not None or not now and time.monotonic() - self._looked < LOOK_AGAIN:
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
        self._thread = threading.Thread(target=go, daemon=True)
        self._thread.start()
        self.frame.after(30, self._looking)

    def _looking(self):
        if self._thread is None:
            return
        if self._thread.is_alive():
            self.frame.after(40, self._looking)
            return
        self._thread = None
        self._list()
        self._look_at_open()
        if self._changed:
            self._pictures = None
            if self.mode == "read" and self.path:
                self._draw(keep=True)
            if typed(self.search):
                self.do_search()

    def _wait_for_index(self):
        """Let the thread finish: the links must be known before something is renamed."""
        if self._thread is not None:
            self._thread.join()

    def _look_at_open(self):
        """Has another program changed or deleted the note that's open? What you're writing is kept in any case (save())."""
        if not self.path or self.page is None or self.dirty or self.editor.unsaid():
            return
        stamp = self.book.stamp(self.path)
        if stamp is None:
            self.say(f"“{title(self.path)}” isn't in the folder any more.")
            self.path, self.page = "", None
            self._show_note()
        elif stamp != self.page.stamp:
            try:
                page = self.book.read(self.path)
            except OSError:
                return
            changed, self.page = page.text != self.page.text, page
            if changed:
                self._show_note(at=self.editor.cursor() if self.mode == "edit" else None, keep=True)

    def _window_focus(self, e):
        if e.widget is self.mgr.top and self.mgr.page == "notes":
            self.look()

    def _list(self):
        """Show the folders and notes there are."""
        self._entries = self.book.walk()
        try:
            opened = set(json.loads(self.app.store.setting("notes_open")))
        except ValueError:
            opened = set()
        if self.tree.shown:
            opened = set(self.tree.open_folders()) | (opened - self.tree.folders)
        self.tree.fill(self._entries, opened)
        self.tree.choose(self.path)
        self._empty()

    def _folded(self):
        """A folder was opened or shut: remember which are open."""
        self.app.store.set_setting("notes_open", json.dumps(sorted(self.tree.open_folders()), ensure_ascii=False))

    # ------------------------------------------------------------ the open note
    def open(self, path: str, mode: str = "", line: int = -1):
        """Open a note, to read unless `mode` says or it's empty. What was open is saved first."""
        if not self.leave():
            return
        if path != self.path or self.page is None:
            self.say()                                  # (what was said was about another)
            try:
                self.page = self.book.read(path)
            except OSError as e:
                self.say(f"“{title(path)}” couldn't be read: {e.strerror or e}", wrong=True)
                self.look(now=True)
                return
            self.path = path
            self.words.close_word()
            self.app.store.set_setting("notes_last", path)
            mode = mode or ("read" if self.page.text.strip() or not self.page.sound else "edit")
        self.mode = mode or self.mode
        self.tree.choose(path)
        self._show_note()
        if not self.page.sound:
            self.say("This file isn't plain text (UTF-8), so it can only be read here.", stay=True)
        if line >= 0:
            self.view.frame.update_idletasks()
            self.view.go_to_line(line)

    def _show_note(self, at: int | None = None, keep: bool = False):
        """Show the note that's open, or that there's none."""
        there = bool(self.path)
        for w in (self.where, self.head, self.body):
            w.grid() if there else w.grid_remove()
        self._empty()
        if not there:
            self.count.config(text="")
            return
        self._show_name()
        for key, chip in self.chips.items():
            chip.set(key == self.mode)
        if self.mode == "edit":
            self.words.close_word()
            self.view.frame.grid_remove()
            self.editor.frame.grid()
            self.editor.load(self.page.text, at)
        else:
            self.editor.frame.grid_remove()
            self.view.frame.grid()
            self.view.frame.update_idletasks()
            self._draw(keep)
        self._count()

    def _draw(self, keep: bool = False):
        """Write out the formatted note."""
        self.words.close_word()
        self.view.show(self.page.text, self.index.backlinks(self.path), keep)
        wanted = [plain(w) for w in re.findall(r'[^\s"#]+', typed(self.search))] if self.found.frame.winfo_manager() else []
        self.view.highlight([w for w in wanted if len(w) > 1])

    def _empty(self):
        """What the page says while no note is open."""
        if self.path:
            self.empty.grid_remove()
            return
        some = any(not e.folder for e in self._entries or ())
        self.empty_title.config(text="No note is open" if some else "Your notes go here")
        self.empty_text.config(text="Choose one at the left, or start another." if some else
                               "Write about what you read. Put notes in folders, link them to each other with [[\u00a0]], and "
                               "name a passage or a section of a grammar, like Il. 1.1 or Smyth 1882, to make a link to it. "
                               "Click any Greek or Latin word in a note to look it up.\n\nEach note is an ordinary Markdown "
                               "file.")
        self.example_btn.pack_forget()
        if not some:
            self.example_btn.pack(side="left", padx=int(8 * self.s))
        self.empty.grid(row=0, column=0, rowspan=3, sticky="new")

    def _count(self):
        text = self.page.text if self.page is not None else ""
        n = len(re.findall(r"\w[\w’'-]*", text))
        self.count.config(text=f"{n:,} word{'s' if n != 1 else ''}")

    def set_mode(self, mode: str, at: int | None = None):
        """Read the note, or edit it, with the cursor at this place in it."""
        if not self.path or mode == self.mode:
            return
        if mode == "edit" and not self.page.sound:
            self.say("This file isn't plain text (UTF-8), so it can only be read here.")
            return
        if self.mode == "edit":
            at = self.editor.cursor()
            if not self.save():
                return
        elif at is None:
            at = self.view.source_at("@0,0")
        self.mode = mode
        self._show_note(at if mode == "edit" else None)
        if mode == "edit":
            self.editor.t.focus_set()
        else:
            self.view.t.see(self.view.index_of(at))
            self.view.t.focus_set()

    def _to_text(self):
        """Put the keyboard in the note's text."""
        (self.editor.t if self.mode == "edit" else self.view.t).focus_set()

    # ------------------------------------------------------------ saving
    def _edited(self):
        """Something was typed: it's saved once there's been a pause."""
        self.dirty = True
        if self._save_job is not None:
            self.frame.after_cancel(self._save_job)
        self._save_job = self.frame.after(SAVE_AFTER, self.save)

    def save(self) -> bool:
        """Save what's been written, if anything has. Whether it's safe: if not, it says why and tries again."""
        if self._save_job is not None:
            self.frame.after_cancel(self._save_job)
            self._save_job = None
        if self.editor.unsaid():
            self.dirty = True
        if not self.dirty or not self.path:
            return True
        text = self.editor.text
        try:
            saved = self.book.save(self.path, text, self.page)
        except (OSError, NameProblem) as e:
            self.say(f"Not saved yet: {getattr(e, 'strerror', None) or e}. Trying again…",
                     ("Copy the note", lambda: self._copy(text)), wrong=True, stay=True)
            self._save_job = self.frame.after(TRY_AGAIN, self.save)
            return False
        self.dirty, self.page = False, saved.page
        self.index.put(self.path, saved.page)
        self._count()
        if saved.other:
            self.index.put(saved.other, self.book.read(saved.other))
            self._list()
            self.say("Another program changed this note too. Its version is beside yours.",
                     ("Open it", lambda: self.open(saved.other, "read")), stay=True)
        elif self.said.cget("text").startswith("Not saved"):
            self.say("Saved.")
        elif not any(e.path == self.path for e in self._entries or ()):
            self._list()                                # (it had been deleted, and is made again)
        return True

    def leave(self) -> bool:
        """You're going elsewhere (another note, another page, the window closed): save. Whether it's safe to."""
        self._name_typed()
        return self.save()

    def close(self):
        """The app is ending. What can't be saved where it belongs is kept in the app's own folder."""
        if not self.leave() and self.dirty:
            name = f"Unsaved note {time.strftime('%Y-%m-%d %H.%M.%S')}{NOTE}"
            try:
                with open(os.path.join(self.app.dir, name), "w", encoding="utf-8") as f:
                    f.write(self.editor.text)
            except OSError as e:
                self.app.log_text(f"A note couldn't be saved: {e!r}")
        index, self._index = self._index, None
        if index is not None:
            index.close()

    def _copy(self, text: str):
        self.mgr.top.clipboard_clear()
        self.mgr.top.clipboard_append(text)

    # ------------------------------------------------------------ names, folders, the trash
    def _show_name(self):
        self._naming = False
        self.name.config(state="normal")
        self.name.delete(0, "end")
        self.name.insert(0, title(self.path))
        self.where.config(text=parent(self.path).replace("/", "  ›  "))
        self._naming = True

    def _name_typed(self):
        """The note's name was typed over: give it that."""
        if self._naming and self.path and self.name.get().strip() != title(self.path):
            self.rename(self.path, self.name.get())
            self._show_name()

    def _changed_path(self, old: str, name: str, do) -> str | None:
        """Rename or move something, and have the links to it follow. Where it is then, or None if it couldn't be. `name` is
        what it will be called."""
        self._naming, was = False, self._naming         # (what's asked for is under way)
        try:
            if not self.save():
                return None
            self._wait_for_index()
            led = self.index.leading_to(old, name)
            try:
                new = do()
            except NameProblem as e:
                self.say(str(e), wrong=True)
                return None
            except OSError as e:
                self.say(f"That couldn't be done: {e.strerror or e}", wrong=True)
                self.look(now=True)
                return None
            if new == old:
                return new
            self.index.moved(old, new)
            if inside(self.path, old) and self.path:
                self.path = new + self.path[len(old):]
                self.app.store.set_setting("notes_last", self.path)
            failed = 0
            changed = self.index.relink(led, old, new)
            for note, text in changed.items():
                try:
                    saved = self.book.save(note, text, self.book.read(note))
                except (OSError, NameProblem):
                    failed += 1
                    continue
                self.index.put(note, saved.page)
                if note == self.path:
                    self.page = saved.page
            opened = [new + p[len(old):] if inside(p, old) else p for p in self.tree.open_folders()]
            self.app.store.set_setting("notes_open", json.dumps(sorted(opened), ensure_ascii=False))
            self.tree.shown = []                        # (so that it takes the folders that are open from there)
            self._list()
            if self.path in changed or self.path == new:
                at = self.editor.cursor() if self.mode == "edit" else None
                self._show_note(at, keep=True)
            elif self.path:
                self._show_name()
            if failed:
                self.say(f"{failed} note{'s' if failed != 1 else ''} with links to it couldn't be changed.", wrong=True)
            elif changed:
                self.say(f"Links to it in {len(changed)} note{'s' if len(changed) != 1 else ''} were changed too.")
            return new
        finally:
            self._naming = was

    def rename(self, path: str, name: str):
        """Give a note or a folder another name."""
        if name.strip() and name.strip() != (title(path) if not self.book.is_folder(path) else path.rpartition("/")[2]):
            self._changed_path(path, name.strip(), lambda: self.book.rename(path, name))

    def move(self, path: str, folder: str):
        """Put a note or a folder in another folder."""
        name = title(self.book.free(folder, path.rpartition("/")[2]))
        new = self._changed_path(path, name, lambda: self.book.move(path, folder))
        if new and folder:
            self.tree.tree.item(folder, open=True)
            self._folded()
            self.tree.choose(new)

    def _folder_now(self) -> str:
        """Where something new goes: the folder chosen, or the one the chosen note is in."""
        chosen = self.tree.chosen or self.path
        return chosen if chosen in self.tree.folders else parent(chosen)

    def new_note(self, folder: str | None = None, name: str = "Untitled", text: str = "") -> str:
        """Make a note and open it, with its name ready to be typed. Its path."""
        if not self.leave():
            return ""
        folder = self._folder_now() if folder is None else folder
        try:
            path = self.book.new_note(folder, name, text)
            self.index.put(path, self.book.read(path))
        except (OSError, NameProblem) as e:
            self.say(f"The note couldn't be made: {getattr(e, 'strerror', None) or e}", wrong=True)
            return ""
        if typed(self.search):
            self.clear_search()
        self._list()
        self._open_up_to(path)
        self.open(path, "edit" if not text else "read")
        if not text:
            self.name.focus_set()
            self.name.select_range(0, "end")
        return path

    def _open_up_to(self, path: str):
        """Open the folders that something is in."""
        folder = parent(path)
        while folder:
            if self.tree.tree.exists(folder):
                self.tree.tree.item(folder, open=True)
            folder = parent(folder)
        self._folded()

    def new_folder(self, folder: str | None = None):
        """Make a folder, with its name ready to be typed."""
        folder = self._folder_now() if folder is None else folder
        try:
            path = self.book.new_folder(folder)
        except (OSError, NameProblem) as e:
            self.say(f"The folder couldn't be made: {getattr(e, 'strerror', None) or e}", wrong=True)
            return
        if typed(self.search):
            self.clear_search()
        self._list()
        self._open_up_to(path)
        self.tree.choose(path)
        self.tree.rename(path)

    def delete(self, path: str):
        """Put a note or a folder in the trash, with a way to take that back."""
        if not self.save():
            return
        folder = self.book.is_folder(path)
        its = inside(self.path, path) and bool(self.path)
        try:
            bin_id = self.book.delete(path)
        except OSError as e:
            self.say(f"It couldn't be deleted: {e.strerror or e}", wrong=True)
            return
        self.index.gone(path)
        if its:
            self.path, self.page, self.dirty = "", None, False
            self._show_note()
        self._list()
        if self.path and self.mode == "read":
            self._draw(keep=True)
        name = path.rpartition("/")[2] if folder else title(path)
        self.say(f"“{name}” is in the trash.", ("Undo", lambda: self._restore(bin_id, path if its and not folder else "")))

    def _restore(self, bin_id: str, open_it: str = ""):
        try:
            path = self.book.restore(bin_id)
        except (OSError, StopIteration) as e:
            self.say(f"It couldn't be put back: {e}", wrong=True)
            return
        self._put_back(path)
        if open_it:
            self.open(path)

    def _put_back(self, path: str):
        """Something came back from the trash."""
        for e in self.book.walk():
            if not e.folder and inside(e.path, path):
                try:
                    self.index.put(e.path, self.book.read(e.path))
                except OSError:
                    continue
        self._list()
        self._open_up_to(path)
        self.tree.choose(path)

    def open_trash(self):
        """Open the window with what's been deleted."""
        NotesTrash(self.app, self.mgr.top, self.book, self._put_back)

    def open_folder(self):
        """Show the notes' folder in the system's own file window."""
        os.makedirs(self.book.folder, exist_ok=True)
        system.open_path(self.book.folder)

    def make_example(self):
        """Make a note that shows what a note can have in it."""
        try:
            with open(EXAMPLE, encoding="utf-8") as f:
                text = f.read()
        except OSError as e:
            self.say(f"The example couldn't be read: {e.strerror or e}", wrong=True)
            return
        self.new_note("", "An example note", text)

    # ------------------------------------------------------------ searching
    def focus_search(self):
        """Ctrl+F."""
        self.search.focus_set()
        self.search.select_range(0, "end")

    def _search_typed(self, e):
        if e.keysym in ("Up", "Down", "Return", "Escape"):
            return
        if self._search_job is not None:
            self.frame.after_cancel(self._search_job)
        self._search_job = self.frame.after(SEARCH_AFTER, self.do_search)

    def search_for(self, text: str):
        """Search for this, as if it had been typed."""
        retype(self.search, text)
        self.do_search()

    def do_search(self):
        """Show what the search finds, in the tree's place; or the tree, with nothing to look for."""
        if self._search_job is not None:
            self.frame.after_cancel(self._search_job)
            self._search_job = None
        text = typed(self.search)
        if not text:
            self.clear_search()
            return
        if text == "#" or re.fullmatch(r"#[\w/-]+", text) and not self.index.search(text):
            begun = plain(text[1:])
            its = [t for t in self.index.tags() if plain(t[0]).startswith(begun)]
            said = "Your tags" if its else "No note has a tag like that."
        else:
            its = self.index.search(text)
            many = "+" if len(its) >= MOST_FOUND else ""
            said = f"{len(its)}{many} note{'s' if len(its) != 1 else ''}" if its else "Nothing found."
        self.tree.frame.grid_remove()
        self.found.frame.grid()
        self.found.show(its, said)

    def clear_search(self):
        """Forget the search, and show the tree again."""
        retype(self.search, "")
        self.found.frame.grid_remove()
        self.tree.frame.grid()
        self.view.highlight([])
        self.tree.choose(self.path)

    def _open_found(self, found: Found):
        self.open(found.path, "read", found.number)

    # ------------------------------------------------------------ links
    def _find(self, text: str):
        """The places in texts and grammars that a text names."""
        stamp, refs = self._refs
        if refs is None or stamp != self.app.library.stamp:
            stamp = self.app.library.stamp
            refs = References([(w["urn"], w["author"], w["title"]) for w in self.app.library.works()])
            self._works = {w["urn"] for w in self.app.library.works()}
            self._refs = stamp, refs
        return refs.find(text)

    def _leads(self, link: Link) -> bool:
        """Whether a link leads somewhere."""
        if link.kind == "note":
            return not link.target or self.index.resolve(link.target, self.path) is not None
        if link.kind == "text":
            return link.target in self._works
        if link.kind == "image":
            return "://" in link.target or self._picture_path(link.target) is not None
        return True

    def follow(self, link: Link):
        """A link was clicked."""
        if link.kind == "note":
            self._follow_note(link)
        elif link.kind == "at":
            self.open(link.target, "read", int(link.part))
        elif link.kind == "web" or link.kind == "image" and "://" in link.target:
            if re.match(r"(https?|mailto):", link.target, re.IGNORECASE):       # (never anything else)
                webbrowser.open(link.target)
        elif link.kind == "image":
            path = self._picture_path(link.target)
            if path and path.lower().endswith(PICTURE_FILES):       # (only a picture: anything else might be a program)
                system.open_path(path)
            elif path:
                self.say(f"{link.target} isn't a picture.")
            else:
                self.say(f"There's no picture called {link.target} in the notes' folder.")
        elif link.kind == "tag":
            self.search_for(f"#{link.target}")
        elif link.kind == "foot":
            self.view.go_to_foot(link.target)
        elif link.kind == "tick":
            self._tick(int(link.target))
        elif link.kind == "section":
            self.mgr.open_grammar(LANG[link.target], link.part)
        elif link.kind == "text":
            self._follow_text(link)

    def _follow_note(self, link: Link):
        path = self.index.resolve(link.target, self.path) if link.target else self.path
        if path is None:
            self._make_missing(link.target)
            return
        if path != self.path:
            self.open(path, "read")
        if link.part and not self.view.go_to_heading(link.part):
            self.say(f"There's no heading “{link.part}” in it.")

    def _make_missing(self, target: str):
        """A link to a note that isn't there was clicked: make it."""
        *folders, name = [p for p in re.split(r"[/\\]", target) if p not in ("", ".")]
        if name.lower().endswith(NOTE):
            name = name[:-len(NOTE)]
        folder = parent(self.path) if not folders else ""
        try:
            for part in folders:
                folder = join(folder, clean_name(part))
            name = clean_name(name)
        except NameProblem as e:
            self.say(f"No note can be called that. {e}", wrong=True)
            return
        if self.new_note(folder, name):
            self._to_text()
            self.say(f"“{name}” is a new note.")

    def _follow_text(self, link: Link):
        if link.target in self._works:
            place = link.part.split("-")[0]
            self.app.open_reader(link.target).go_to_citation(Cite(link.target, place, 0, 0, 0))
        else:
            self.say("That text isn't in your library.",
                     ("Get it…", lambda: self.mgr.pages["library"].open_import(urns=[link.target])))

    def _tick(self, line: int):
        """A tick box was clicked."""
        text = tick(self.page.text, line)
        if text == self.page.text or not self.page.sound:
            return
        try:
            saved = self.book.save(self.path, text, self.page)
        except OSError as e:
            self.say(f"It couldn't be saved: {e.strerror or e}", wrong=True)
            return
        self.page = saved.page
        self.index.put(self.path, saved.page)
        if saved.other:
            self._list()
        self._draw(keep=True)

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

    def _word(self, word: str, e):
        """A Greek or Latin word was clicked."""
        self.words.open_at(f"@{e.x},{e.y}", self.path)

    # ------------------------------------------------------------ pictures
    def _picture_path(self, target: str) -> str | None:
        """Where a picture of a note is: beside the note, from the top, or anywhere by its name. Only in the notes' folder."""
        for place in (join(parent(self.path), target), target):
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
                    if not n.lower().endswith(NOTE):
                        self._pictures.setdefault(n.casefold(), os.path.join(folder, n))
        return self._pictures.get(target.replace("\\", "/").rpartition("/")[2].casefold())

    def _picture(self, target: str) -> bytes | None:
        path = self._picture_path(target) if "://" not in target else None
        if path is None:
            return None
        try:
            if os.path.getsize(path) > 30 * 1024 * 1024:
                return None
            with open(path, "rb") as f:
                return f.read()
        except OSError:
            return None

    def _put_picture(self, choose: bool) -> bool:
        """Put a picture in the note where the cursor is: the one that's copied, or one chosen from a file. Whether there was
        one."""
        name = f"Picture {time.strftime('%Y-%m-%d %H.%M.%S')}"
        try:
            if choose:
                path = filedialog.askopenfilename(parent=self.mgr.top, title="Put in a picture", filetypes=IMAGE_TYPES)
                if not path:
                    return False
                data = image_file(path)
                name = re.sub(r'[\\/:*?"<>|\[\]#^]', " ", os.path.splitext(os.path.basename(path))[0]).strip(" .")[:80] or name
            else:
                data = clipboard_image()
                if data is None:
                    return False
            full = self.book.add_file(PICTURES, name + (".png" if data.startswith(b"\x89PNG") else ".jpg"), data)
        except (ValueError, OSError) as e:
            messagebox.showerror("Picture", str(e), parent=self.mgr.top)
            return False
        self._pictures = None
        t = self.editor.t
        t.insert("insert", f"![[{full.rpartition('/')[2]}]]")
        t.see("insert")
        return True

    # ------------------------------------------------------------ menus, and names for links
    def _names(self, begun: str) -> list[tuple[str, str, str]]:
        """The notes to offer for a link, by what's been typed of its name: (name, what to write, folder)."""
        wanted = plain(begun)
        its = []
        for path in self.index.paths():
            name = plain(title(path))
            at = name.find(wanted)
            if at >= 0 and path != self.path:
                its.append(((at > 0 and not name[at - 1].isspace(), at > 0, len(name), name), path))
        return [(title(p), self.index.link_to(p, self.path), parent(p).replace("/", " › ")) for _, p in sorted(its)[:8]]

    def _more(self, button):
        """The page's own menu."""
        m = menu(self.frame)
        m.add_command(label="Trash…", command=self.open_trash)
        m.add_command(label="Open the notes folder", command=self.open_folder)
        m.add_command(label="Make an example note", command=self.make_example)
        m.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())

    def _row_menu(self, e, path: str):
        """The menu of a row of the tree, or of the space under them."""
        m = menu(self.frame)
        if path and path not in self.tree.folders:
            m.add_command(label="Open", command=lambda: self.open(path, "read"))
            m.add_command(label="Edit", command=lambda: self.open(path, "edit"))
            m.add_command(label="Copy a link to it", command=lambda: self._copy(f"[[{self.index.link_to(path)}]]"))
            m.add_separator()
        folder = path if path in self.tree.folders else parent(path)
        m.add_command(label="New note here" if path in self.tree.folders else "New note",
                      command=lambda: self.new_note(folder))
        m.add_command(label="New folder in it" if path in self.tree.folders else "New folder",
                      command=lambda: self.new_folder(folder))
        if path:
            m.add_separator()
            m.add_command(label="Rename", command=lambda: self.tree.rename(path))
            m.add_command(label="Delete", command=lambda: self.delete(path))
        m.tk_popup(e.x_root, e.y_root)

    def _view_menu(self, e):
        """A right-click on the formatted note: what can be done with the word there, and with the note."""
        t, m = self.view.t, menu(self.view.t)
        idx = self.view.index_under(e)
        chosen = t.get("sel.first", "sel.last") if t.tag_ranges("sel") else ""
        if chosen:
            m.add_command(label="Copy", command=lambda: self._copy(chosen))
            m.add_separator()
        elif idx is not None and "ref" not in t.tag_names(idx) and self.view.word_at(idx, True):
            if self.words.add_to_menu(m, idx):
                m.add_separator()
        at = self.view.source_at(f"@{e.x},{e.y}")
        m.add_command(label="Edit here", command=lambda: self.set_mode("edit", at))
        m.add_command(label="Copy a link to this note", command=lambda: self._copy(f"[[{self.index.link_to(self.path)}]]"))
        m.tk_popup(e.x_root, e.y_root)

    def languages_changed(self):
        """Dictionaries came or went: what's Latin may be told differently."""
        self._latin.clear()
        if self.path and self.mode == "read":
            self._draw(keep=True)
