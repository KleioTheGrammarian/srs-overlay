"""The right side of the Notes tab: the note that's open, to read (note_view.py) or to write (note_editor.py). It's saved a
moment after you stop typing and whenever you go elsewhere."""
from __future__ import annotations

import os
import re
import time
import tkinter as tk
from typing import TYPE_CHECKING

from scriptorium.notebook.files import NOTE, NameProblem, Page, title
from scriptorium.notebook.index import plain
from scriptorium.notebook.markdown import Link, tick
from scriptorium.ui.name_box import NameBox
from scriptorium.ui.note_editor import NoteEditor
from scriptorium.ui.note_view import NoteView, Surroundings
from scriptorium.ui.note_words import NoteWords
from scriptorium.ui.platform import bind_right_click, bind_shortcut
from scriptorium.ui.theme import BG, F_SMALL_BOLD, F_UI, SURFACE, TEXT, TEXT_DIM, Chip, FlatButton, menu, ui_semibold

if TYPE_CHECKING:
    from scriptorium.ui.notes_page import NotesPage

SAVE_AFTER, TRY_AGAIN = 800, 5000                       # thousandths of a second: after the last key, and after it failed


class NotePane:
    """The open note. `path` is where it is ("" if none is), `page` the note as it was last read or saved, `mode` "read" or
    "edit"."""

    def __init__(self, notes: NotesPage, parent_frame):
        self.notes, self.desk, self.app, self.mgr = notes, notes.desk, notes.app, notes.mgr
        s = self.s = notes.s
        self.path, self.mode = "", "read"
        self.page: Page | None = None
        self.dirty = False
        self._save_job = None
        r = self.frame = tk.Frame(parent_frame, bg=BG)
        r.columnconfigure(0, weight=1)
        r.rowconfigure(2, weight=1)
        head = self.head = tk.Frame(r, bg=BG)
        self.name = NameBox(head, r, 16, notes.rename, self._to_text)
        self.where = self.name.where
        self.where.grid(row=0, column=0, sticky="ew")
        head.grid(row=1, column=0, sticky="ew", pady=(0, int(6 * s)))
        head.columnconfigure(0, weight=1)
        self.name.box.grid(row=0, column=0, sticky="ew")
        self.chips = {}
        for n, (key, text) in enumerate((("read", "Read"), ("edit", "Edit"))):
            c = self.chips[key] = Chip(head, text, lambda k=key: self.set_mode(k), BG, font=F_SMALL_BOLD, padx=int(12 * s),
                                       pady=int(4 * s))
            c.grid(row=0, column=n + 1, padx=(int(6 * s) if n == 0 else 0, 0))
        body = self.body = tk.Frame(r, bg=BG)
        body.grid(row=2, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        desk = self.desk
        about = Surroundings(desk.find, lambda link: desk.leads(link, self.path), desk.is_latin,
                             lambda target: desk.picture(target, self.path))
        self.view = NoteView(body, s, desk.family, BG, about, self.follow, self._word, lambda at: self.set_mode("edit", at))
        self.view.frame.grid(row=0, column=0, sticky="nsew")
        self.words = NoteWords(self, self.view, body, 1)
        self.view.t.bind("<Escape>", lambda e: self.words.close_word())
        bind_right_click(self.view.t, self._view_menu)
        self.editor = NoteEditor(body, s, desk.family, BG, self._edited, lambda begun: desk.names(begun, self.path),
                                 self._put_picture, notes.greek, notes.set_greek, lambda: self.set_mode("read"))
        self.editor.frame.grid(row=0, column=0, sticky="nsew")
        self.editor.frame.grid_remove()
        for w in (self.view.t, self.editor.t, self.name.box):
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
        FlatButton(btns, "New note", lambda: notes.new_note(), kind="primary").pack(side="left")
        FlatButton(btns, "From a template…", notes.from_template).pack(side="left", padx=int(8 * s))
        self.example_btn = FlatButton(btns, "Show me an example", notes.make_example, kind="ghost")
        self.example_btn.pack(side="left")

    # ------------------------------------------------------------ opening
    def refresh(self):
        """Called when the tab is shown: open the note that was open last, or see what has changed in it."""
        if self.path:
            self.show_empty()
            self.count()
            self.look(True)
            return
        last = self.app.store.setting("notes_last")
        if last and self.desk.book.exists(last) and not self.desk.book.is_folder(last):
            self.open(last)
        else:
            self.show()

    def open(self, path: str, mode: str = "", line: int = -1):
        """Open a note, to read unless `mode` says or it's empty. What was open has been saved."""
        if path != self.path or self.page is None:
            self.notes.say()                            # (what was said was about another)
            try:
                self.page = self.desk.book.read(path)
            except OSError as e:
                self.notes.say(f"“{title(path)}” couldn't be read: {e.strerror or e}", wrong=True)
                self.desk.look(now=True)
                return
            self.path = path
            self.words.close_word()
            self.app.store.set_setting("notes_last", path)
            mode = mode or ("read" if self.page.text.strip() or not self.page.sound else "edit")
        self.mode = mode or self.mode
        self.notes.tree.choose(path)
        self.show()
        if not self.page.sound:
            self.notes.say("This file isn't plain text (UTF-8), so it can only be read here.", stay=True)
        if line >= 0:
            self.view.frame.update_idletasks()
            self.view.go_to_line(line)

    def show(self, at: int | None = None, keep: bool = False):
        """Show the note that's open, or that there's none. `at` is where the cursor goes, and `keep` leaves it scrolled
        where it was."""
        there = bool(self.path)
        for w in (self.where, self.head, self.body):
            w.grid() if there else w.grid_remove()
        self.show_empty()
        if not there:
            self.count()
            return
        self.show_name()
        for key, chip in self.chips.items():
            chip.set(key == self.mode)
        if self.mode == "edit":
            self.words.close_word()
            self.view.frame.grid_remove()
            self.editor.frame.grid()
            self.editor.show_greek(self.notes.greek)
            self.editor.load(self.page.text, at)
        else:
            self.editor.frame.grid_remove()
            self.view.frame.grid()
            self.view.frame.update_idletasks()
            self.draw(keep)
        self.count()

    def draw(self, keep: bool = False):
        """Write out the formatted note."""
        self.words.close_word()
        self.view.show(self.page.text, self.desk.index.backlinks(self.path), keep)
        wanted = [plain(w) for w in re.findall(r'[^\s"#]+', self.notes.searched())]
        self.view.highlight([w for w in wanted if len(w) > 1])

    def show_name(self):
        """Show the note's name and its folder."""
        self.name.show(self.path)

    def show_empty(self):
        """What it says while no note is open."""
        if self.path:
            self.empty.grid_remove()
            return
        some = self.notes.has_notes()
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

    def count(self):
        """Say how many words the note has."""
        n = len(re.findall(r"\w[\w’'-]*", self.page.text)) if self.page is not None else 0
        self.notes.say_count(f"{n:,} word{'s' if n != 1 else ''}" if self.path else "")

    def set_mode(self, mode: str, at: int | None = None):
        """Read the note, or edit it, with the cursor at this place in it."""
        if not self.path or mode == self.mode:
            return
        if mode == "edit" and not self.page.sound:
            self.notes.say("This file isn't plain text (UTF-8), so it can only be read here.")
            return
        if self.mode == "edit":
            at = self.editor.cursor()
            if not self.save():
                return
        elif at is None:
            at = self.view.source_at("@0,0")
        self.mode = mode
        self.show(at if mode == "edit" else None)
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
            saved = self.desk.book.save(self.path, text, self.page)
        except (OSError, NameProblem) as e:
            self.notes.say(f"Not saved yet: {getattr(e, 'strerror', None) or e}. Trying again…",
                           ("Copy the note", lambda: self.desk.copy(text)), wrong=True, stay=True)
            self._save_job = self.frame.after(TRY_AGAIN, self.save)
            return False
        self.dirty, self.page = False, saved.page
        self.count()
        self.notes.saved(self.path, saved)
        return True

    def leave(self) -> bool:
        """You're going elsewhere: take the name if it was typed over, and save. Whether it's safe to go."""
        self.name.typed()
        return self.save()

    def close(self):
        """The app is ending. What can't be saved where it belongs is kept in the app's own folder."""
        if not self.leave() and self.dirty:
            keep_unsaved(self.app, "note", NOTE, self.editor.text)

    def look(self, changed: bool):
        """The folder has been looked through. Has another program changed or deleted the note that's open? What you're
        writing is kept in any case (save())."""
        if self.path and self.page is not None and not self.dirty and not self.editor.unsaid():
            stamp = self.desk.book.stamp(self.path)
            if stamp is None:
                self.notes.say(f"“{title(self.path)}” isn't in the folder any more.")
                self.shut()
                return
            if stamp != self.page.stamp:
                try:
                    page = self.desk.book.read(self.path)
                except OSError:
                    return
                new, self.page = page.text != self.page.text, page
                if new:
                    self.show(at=self.editor.cursor() if self.mode == "edit" else None, keep=True)
                    return
        if changed and self.mode == "read" and self.path:
            self.draw(keep=True)

    def shut(self):
        """Have no note open: the one that was is gone."""
        self.path, self.page, self.dirty = "", None, False
        self.show()

    def moved(self, old: str, new: str, changed: dict[str, Page]):
        """A note or a folder has another path, and these notes have other links: what's open may be one of them."""
        was, self.path = self.path, new + self.path[len(old):] if _in(self.path, old) else self.path
        if self.path != was:
            self.app.store.set_setting("notes_last", self.path)
        if self.path in changed:
            self.page = changed[self.path]
        if self.path in changed or self.path != was:
            self.show(self.editor.cursor() if self.mode == "edit" else None, keep=True)

    # ------------------------------------------------------------ links, ticks and words
    def follow(self, link: Link):
        """A link was clicked."""
        if self.desk.follow(link, self.path):
            return
        if link.kind == "note":
            self._follow_note(link)
        elif link.kind == "at":
            self.notes.open(link.target, "read", int(link.part))
        elif link.kind == "tag":
            self.notes.search_for(f"#{link.target}")
        elif link.kind == "foot":
            self.view.go_to_foot(link.target)
        elif link.kind == "tick":
            self._tick(int(link.target))

    def _follow_note(self, link: Link):
        path = self.desk.index.resolve(link.target, self.path) if link.target else self.path
        if path is None:
            if self.notes.make_missing(link.target, self.path):
                self._to_text()
            return
        if path != self.path:
            self.notes.open(path, "read")
        if link.part and self.path == path and not self.view.go_to_heading(link.part):
            self.notes.say(f"There's no heading “{link.part}” in it.")

    def _tick(self, line: int):
        """A tick box was clicked."""
        text = tick(self.page.text, line)
        if text == self.page.text or not self.page.sound:
            return
        try:
            saved = self.desk.book.save(self.path, text, self.page)
        except OSError as e:
            self.notes.say(f"It couldn't be saved: {e.strerror or e}", wrong=True)
            return
        self.page = saved.page
        self.notes.saved(self.path, saved)
        self.draw(keep=True)

    def _word(self, word: str, e):
        """A Greek or Latin word was clicked."""
        self.words.open_at(f"@{e.x},{e.y}", self.path)

    def _put_picture(self, choose: bool) -> bool:
        """Put a picture in the note where the cursor is. Whether there was one."""
        name = self.desk.new_picture(choose)
        if name:
            self.editor.t.insert("insert", f"![[{name}]]")
            self.editor.t.see("insert")
        return bool(name)

    def _view_menu(self, e):
        """A right-click on the formatted note: what can be done with the word there, and with the note."""
        t, m = self.view.t, menu(self.view.t)
        idx = self.view.index_under(e)
        chosen = t.get("sel.first", "sel.last") if t.tag_ranges("sel") else ""
        if chosen:
            m.add_command(label="Copy", command=lambda: self.desk.copy(chosen))
            m.add_separator()
        elif idx is not None and "ref" not in t.tag_names(idx) and self.view.word_at(idx, True):
            if self.words.add_to_menu(m, idx):
                m.add_separator()
        at = self.view.source_at(f"@{e.x},{e.y}")
        m.add_command(label="Edit here", command=lambda: self.set_mode("edit", at))
        m.add_command(label="Copy a link to this note",
                      command=lambda: self.desk.copy(f"[[{self.desk.index.link_to(self.path)}]]"))
        m.tk_popup(e.x_root, e.y_root)


def _in(path: str, folder: str) -> bool:
    return bool(path) and (path == folder or path.startswith(folder + "/"))


def keep_unsaved(app, what: str, ending: str, text: str):
    """The app is ending, and a note or a graph can't be saved where it belongs: keep it in the app's own folder."""
    name = f"Unsaved {what} {time.strftime('%Y-%m-%d %H.%M.%S')}{ending}"
    try:
        with open(os.path.join(app.dir, name), "w", encoding="utf-8") as f:
            f.write(text)
    except OSError as e:
        app.log_text(f"A {what} couldn't be saved: {e!r}")
