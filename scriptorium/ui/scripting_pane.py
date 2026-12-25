"""The Notes page's Scripting tab, where the graph's own nodes are written in Lua: your scripts at the left, the one that's open
in the middle (script_editor.py), and at the right what its node would show (script_preview.py). It's run a moment after you stop
typing, and saved a little later; whatever graph uses it shows it as it is then."""
from __future__ import annotations

import os
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from scriptorium.jobs.tools import ToolJob
from scriptorium.notebook.files import NameProblem, Page
from scriptorium.notebook.nodes import KINDS
from scriptorium.notebook.scripts import FOLDER, renamed_in
from scriptorium.scripting import reference
from scriptorium.ui import keys
from scriptorium.ui.graph.colors import CATEGORY_COLORS
from scriptorium.ui.icons import icon, shortened
from scriptorium.ui.lua import lua_folder, lua_of
from scriptorium.ui.name_box import NameBox
from scriptorium.ui.note_pane import SAVE_AFTER, TRY_AGAIN, keep_unsaved
from scriptorium.ui.platform import bind_right_click
from scriptorium.ui.script_docs import ScriptDocs
from scriptorium.ui.script_editor import ScriptEditor
from scriptorium.ui.script_preview import Preview
from scriptorium.ui.theme import (ACCENT_HI, BG, F_SMALL, F_UI, MUTED, SURFACE, TEXT, TEXT_DIM, Clickable, FlatButton,
                                  menu, ui_semibold)

if TYPE_CHECKING:
    from scriptorium.ui.notes_page import NotesPage

RUN_AFTER = 350                                         # thousandths of a second after the last key
EMPTY = """-- What it's for
node { wants = "a passage" }

function show(input)
  return "There are " .. #input.words .. " words here."
end
"""
MOST_READ = 400_000                                     # bytes: a longer file isn't a script


class ScriptingPane:
    """The tab. `script` is the name of the one that's open, "" if none is; `path` is its file among the notes."""

    def __init__(self, notes: NotesPage, parent_frame):
        self.notes, self.desk, self.app, self.mgr = notes, notes.desk, notes.app, notes.mgr
        s, self.shelf = notes.s, notes.desk.scripts
        self.s = s
        self.script, self.page, self.dirty = "", None, False
        self._save_job = self._run_job = None
        self.installing = False
        r = self.frame = tk.Frame(parent_frame, bg=BG)
        r.columnconfigure(1, weight=1)
        r.rowconfigure(1, weight=1)
        self._build_list(r)
        head = self.head = tk.Frame(r, bg=BG)
        head.grid(row=0, column=1, sticky="ew", pady=(0, int(6 * s)))
        head.columnconfigure(0, weight=1)
        self.name = NameBox(head, head, 14, lambda path, name: self.rename(name), lambda: self.editor.t.focus_set())
        self.name.box.grid(row=0, column=0, sticky="ew")
        small = {"padx": int(10 * s), "pady": int(4 * s)}
        self.put_btn = FlatButton(head, "Put it on a graph", self.put_on_graph, **small)
        self.put_btn.grid(row=0, column=1, padx=(int(6 * s), 0))
        more = FlatButton(head, "⋯", lambda: self.menu(more.winfo_rootx(), more.winfo_rooty() + more.winfo_height()), kind="ghost",
                          **small)
        more.grid(row=0, column=2)
        self.parts = tk.PanedWindow(r, orient="horizontal", bg=BG, bd=0, sashwidth=int(10 * s), sashrelief="flat", showhandle=False)
        self.parts.grid(row=1, column=1, sticky="nsew")
        self.editor = ScriptEditor(self.parts, s, BG, self._edited, notes.greek, notes.set_greek)
        self.preview = Preview(self, self.parts)
        self.parts.add(self.editor.frame, minsize=int(220 * s), stretch="always")
        self.parts.add(self.preview.frame, minsize=int(190 * s), stretch="always")
        self.parts.bind("<Configure>", self._share)
        self._shared = 0
        for w in (self.editor.t, self.name.box, self.tree):
            keys.bind(w, "every.save", lambda e: (self.save(), "break")[1])
            keys.bind(w, "script.docs", lambda e: (self.open_docs(), "break")[1])
        self._build_empty(r)
        self.shelf.watch(self._listed)

    # ------------------------------------------------------------ what it's made of
    def _build_list(self, r):
        s = self.s
        left = self.left = tk.Frame(r, bg=BG)
        left.grid(row=0, column=0, rowspan=2, sticky="ns", padx=(0, int(14 * s)))
        left.rowconfigure(0, weight=1)
        t = self.tree = ttk.Treeview(left, style="Notes.Treeview", show="tree", selectmode="browse")     # (notes_tree.py)
        t.column("#0", width=int(178 * s))
        t.grid(row=0, column=0, sticky="ns")
        t.tag_configure("off", foreground=MUTED)
        t.bind("<<TreeviewSelect>>", lambda e: self._chosen())
        t.bind("<F2>", lambda e: self.name.focus())
        keys.bind(t, "list.delete", lambda e: (self.delete(), "break")[1])
        keys.bind(t, "list.rename", lambda e: (self.name.focus(), "break")[1])
        bind_right_click(t, self._right_click)
        self.docs_btn = FlatButton(left, "Docs", self.open_docs, padx=int(10 * s), pady=int(6 * s))
        self.docs_btn.grid(row=1, column=0, sticky="ew", pady=(int(8 * s), 0))

    def _build_empty(self, r):
        """What's there while there's no script: what they are, and the ones to begin from."""
        s = self.s
        f = self.empty = tk.Frame(r, bg=SURFACE, padx=int(26 * s), pady=int(20 * s))
        tk.Label(f, text="Write your own nodes", bg=SURFACE, fg=TEXT, font=ui_semibold(13)).pack(anchor="w")
        about = tk.Label(f, bg=SURFACE, fg=TEXT_DIM, font=F_UI, justify="left", anchor="w", text=(
            "A script says in a few lines of Lua what a node on a graph shows: a count, a chart, a passage with some of its words "
            "marked, or something nobody has thought of yet. Begin with one of these and change it, or with nothing."))
        about.pack(anchor="w", pady=(int(5 * s), int(12 * s)))
        for name, says, text in reference.examples():
            row = tk.Frame(f, bg=SURFACE)
            row.pack(anchor="w", fill="x")
            its = Clickable(row, text=name, bg=SURFACE, fg=ACCENT_HI, font=F_UI, cursor="hand2", pady=int(2 * s))
            its.pack(side="left")
            its.bind("<ButtonRelease-1>", lambda e, name=name, text=text: self.new(name, text))
            tk.Label(row, text=f"   {says}", bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="w").pack(side="left", fill="x")
        row = tk.Frame(f, bg=SURFACE)
        row.pack(anchor="w", pady=(int(14 * s), 0))
        FlatButton(row, "Begin with nothing", lambda: self.new("My node", EMPTY), kind="primary").pack(side="left")
        FlatButton(row, "Docs", self.open_docs).pack(side="left", padx=int(8 * s))
        FlatButton(row, "From a file…", self.from_file, kind="ghost").pack(side="left")
        r.bind("<Configure>", lambda e: (about.config(wraplength=max(140, min(int(620 * s), e.width - int(70 * s)))),
                                         self._widen(int((178 if e.width > 800 * s else 124) * s))), add="+")

    def _share(self, e):
        """The editor has a little more than half of the room, until the line between them is moved."""
        if abs(e.width - self._shared) > 4 and e.width > 60:
            part = self.parts.sash_coord(0)[0] / self._shared if self._shared > 60 else .56
            self._shared = e.width
            self.parts.after_idle(lambda: self.parts.winfo_exists() and self.parts.sash_place(0, int(e.width * min(.8, max(.2, part))), 0))

    # ------------------------------------------------------------ the page asks for these
    @property
    def path(self) -> str:
        """The file of the script that's open, among the notes."""
        its = self.shelf.get(self.script) if self.script else None
        return its.path if its is not None else ""

    def refresh(self):
        """Called when the tab is shown."""
        self.shelf.look()
        self._listed()
        if not self.script:
            last = self.shelf.get(self.app.store.setting("script_last")) or next(iter(self.shelf.scripts), None)
            if last is not None:
                self.open(last.name)
        self.show_empty()
        self.notes.say_count("")

    def show_empty(self):
        """What it says while there's no script."""
        there = bool(self.shelf.scripts)
        for w in (self.left, self.head, self.parts):
            w.grid() if there else w.grid_remove()
        if there:
            self.empty.grid_remove()
        else:
            self.empty.grid(row=0, column=0, columnspan=2, rowspan=2, sticky="new")

    def leave(self) -> bool:
        """You're going elsewhere: take the name if it was typed over, and save."""
        self.name.typed()
        self.editor.offer.close()
        return self.save()

    def look(self, changed: bool):
        """The folder has been looked through: has another program changed the script that's open, or deleted it?"""
        self.shelf.look()
        if not self.script or self.dirty or self.editor.unsaid():
            return
        its = self.shelf.get(self.script)
        if its is None:
            self.notes.say(f"“{self.script}” isn't in the folder any more.")
            self.shut()
        elif self.page is not None and its.stamp != self.page.stamp:
            try:
                page = self.shelf.page(self.script)
            except OSError:
                return
            new, self.page = page.text != self.page.text, page
            if new:
                self.editor.load(page.text, keep=True)
                self.preview.changed()

    def moved(self, old: str, new: str, changed: dict[str, Page]):
        """A note or a folder has another path: the scripts may have gone with it."""
        self.look(True)

    def shut(self):
        """The script that was open is gone."""
        self.script, self.page, self.dirty = "", None, False
        self.shelf.look()
        self.refresh()

    def close(self):
        """The app is ending."""
        if not self.leave() and self.dirty:
            keep_unsaved(self.app, "script", ".lua", self.editor.text)
        self.preview.close()

    # ------------------------------------------------------------ the list
    def _widen(self, wide: int):
        if self.tree.column("#0", "width") != wide:
            self.tree.column("#0", width=wide)
            self._names()

    def _names(self):
        """Every script's name, as much of it as there's room for."""
        t, font = self.tree, tkfont.Font(font=F_UI)
        room = t.column("#0", "width") - int(48 * self.s)               # (the icon, and what's at both sides of it)
        for name in t.get_children():
            t.item(name, text=f" {shortened(font, name, room)}")

    def _listed(self):
        """There are others, or one has another name."""
        t = self.tree
        its = [(s.name, s.off) for s in self.shelf.scripts]
        if [(i, "off" in t.item(i, "tags")) for i in t.get_children()] != its:
            t.delete(*t.get_children())
            pic = icon(t, "mine", int(15 * self.s), CATEGORY_COLORS["mine"])
            grey = icon(t, "mine", int(15 * self.s), MUTED)
            for name, off in its:
                t.insert("", "end", name, image=(grey if off else pic) or "", tags=("off",) * off)
            self._names()
        if self.script and t.exists(self.script) and t.selection() != (self.script,):
            t.selection_set(self.script)
            t.see(self.script)
        if self.notes.tab == "scripts":
            self.show_empty()

    def _chosen(self):
        its = self.tree.selection()
        if its and its[0] != self.script:
            self.open(its[0])

    def _right_click(self, e):
        name = self.tree.identify_row(e.y)
        if name:
            self.tree.selection_set(name)
            self.open(name)
            self.menu(e.x_root, e.y_root)

    # ------------------------------------------------------------ opening and making
    def open(self, name: str):
        """Open a script. What was open is saved first."""
        its = self.shelf.get(name)
        if its is None or its.name == self.script or not self.leave():
            return
        try:
            self.page = self.shelf.page(its.name)
        except OSError as e:
            self.notes.say(f"“{name}” couldn't be read: {e.strerror or e}", wrong=True)
            return
        self.script = its.name
        self.app.store.set_setting("script_last", its.name)
        self.show_empty()
        self.name.show(its.name)
        self.editor.load(self.page.text)
        self.editor.t.config(state="normal")
        self._listed()
        self.preview.show(its.name)

    def new(self, name: str, text: str) -> str:
        """Make a script and open it, its name ready to be typed over: what it's called."""
        if not self.leave():
            return ""
        try:
            name = self.shelf.new(name, text)
        except (OSError, NameProblem) as e:
            self.notes.say(f"It couldn't be made: {getattr(e, 'strerror', None) or e}", wrong=True)
            return ""
        self.open(name)
        self.name.focus()
        return name

    def fill_new(self, m):
        """Put in a menu what a new script can begin with."""
        m.add_command(label="Empty", command=lambda: self.new("My node", EMPTY))
        m.add_separator()
        for name, _, text in reference.examples():
            m.add_command(label=name, command=lambda name=name, text=text: self.new(name, text))
        m.add_separator()
        m.add_command(label="From a file…", command=self.from_file)

    def choose_new(self, x: int, y: int):
        """Ask what a new script is to begin with."""
        m = menu(self.frame)
        self.fill_new(m)
        m.tk_popup(x, y)

    def from_file(self):
        """Take in a script that's somewhere else on this computer."""
        path = filedialog.askopenfilename(parent=self.mgr.top, title="A script", filetypes=[("Lua", "*.lua"), ("Any file", "*.*")])
        if not path:
            return
        try:
            with open(path, "rb") as f:
                text = f.read(MOST_READ + 1)
            if len(text) > MOST_READ:
                raise ValueError
            text = text.decode("utf-8-sig").replace("\r\n", "\n")
        except OSError as e:
            self.notes.say(f"It couldn't be read: {e.strerror or e}", wrong=True)
            return
        except ValueError:
            self.notes.say("That isn't a script.", wrong=True)
            return
        self.new(os.path.splitext(os.path.basename(path))[0], text)

    def rename(self, new: str):
        """Call the script that's open something else, on every graph that uses it too."""
        old = self.script
        if not self.save():
            return
        try:
            name = self.shelf.rename(old, new)
        except (OSError, NameProblem) as e:
            self.notes.say(f"It can't be called that: {getattr(e, 'strerror', None) or e}", wrong=True)
            return
        self.script = name
        self.app.store.set_setting("script_last", name)
        self.notes.graph.save()
        many = 0
        for e in self.desk.book.walk():
            if e.graph:
                try:
                    page = self.desk.book.read(e.path)
                    text = renamed_in(page.text, old, name)
                    if text != page.text and page.sound:
                        self.desk.index.put(e.path, self.desk.book.save(e.path, text, page).page)
                        many += 1
                except (OSError, NameProblem):
                    continue
        self.notes.graph.look(True)
        self._listed()
        self.preview.show(name)
        if many:
            self.notes.say(f"{many} graph{'s use' if many > 1 else ' uses'} it, and {'know' if many > 1 else 'knows'} its new name.")

    def delete(self):
        """Put the script that's open in the trash."""
        name = self.script
        if not name or not self.save():
            return
        try:
            gone = self.shelf.delete(name)
        except OSError as e:
            self.notes.say(f"It couldn't be deleted: {e.strerror or e}", wrong=True)
            return
        self.shut()

        def back():
            self.desk.book.restore(gone)
            self.shelf.look()
            self.open(name)
        self.notes.say(f"“{name}” is in the trash. Its nodes go on showing what they did.", ("Undo", back))

    def menu(self, x: int, y: int):
        """What can be done with the script that's open."""
        m, its = menu(self.frame), self.shelf.get(self.script)
        if its is None:
            return
        if its.off:
            m.add_command(label="Let it run", command=self.allow)
            m.add_separator()
        m.add_command(label="Rename", command=self.name.focus)
        m.add_command(label="Duplicate", command=lambda: self.new(self.script, self.editor.text))
        m.add_command(label="Copy it all", command=lambda: (self.desk.copy(self.editor.text), self.notes.say("Copied.")))
        m.add_command(label="Delete", command=self.delete)
        m.add_separator()
        on = self.editor.greek
        m.add_command(label=f"{'✓' if on else '    '} Type Greek in texts and comments", accelerator=keys.said("note.greek"),
                      command=lambda: self.editor.set_greek(not on))
        m.add_command(label="Open the folder", command=self.open_folder)
        m.tk_popup(x, y)

    def allow(self):
        """The script came from somebody else, and may run now."""
        self.shelf.allow(self.script)
        self.page = self.shelf.page(self.script)
        self._listed()
        self.preview.changed()

    def open_folder(self):
        """Show the scripts' folder."""
        self.notes.open_folder(FOLDER)

    def open_docs(self):
        """Open the documentation: at the function that the cursor is at, if it's at one."""
        ScriptDocs.show(self.desk, self.mgr.top, self.editor.name_at() if self.script else "")

    def put_on_graph(self):
        """Put a node of it on the graph that's open, or on a new one."""
        name, notes = self.script, self.notes
        if not name or not self.save():
            return
        notes.show_tab("graph")
        if not notes.graph.path and not notes.new_graph("", name):
            return
        of = KINDS["script"].of(script=name)
        if notes.graph.board.chosen:
            notes.graph.sources.use("script", of)
        else:
            notes.graph.sources.put(of)
            notes.say("Now pull a line to it from what it's to use.")

    # ------------------------------------------------------------ running and saving
    def _edited(self):
        """Something was typed: it's run after a short pause, and saved after a longer one."""
        self.dirty = True
        for job in (self._save_job, self._run_job):
            if job is not None:
                self.frame.after_cancel(job)
        self._run_job = self.frame.after(RUN_AFTER, self._run)
        self._save_job = self.frame.after(SAVE_AFTER, self.save)

    def _run(self):
        self._run_job = None
        self.shelf.trying[self.script] = self.editor.text
        self.preview.changed()

    def save(self) -> bool:
        """Save what's been written, if anything has. Whether it's safe."""
        if self._save_job is not None:
            self.frame.after_cancel(self._save_job)
            self._save_job = None
        if self.editor.unsaid():
            self.dirty = True
        if not self.dirty or not self.script:
            return True
        text = self.editor.text
        try:
            saved = self.shelf.save(self.script, text, self.page)
        except (OSError, NameProblem) as e:
            self.notes.say(f"Not saved yet: {getattr(e, 'strerror', None) or e}. Trying again…",
                           ("Copy the script", lambda: self.desk.copy(text)), wrong=True, stay=True)
            self._save_job = self.frame.after(TRY_AGAIN, self.save)
            return False
        self.dirty, self.page = False, saved.page
        self.shelf.trying.pop(self.script, None)
        if saved.other:
            self.notes.say("Somebody else changed it meanwhile. Theirs is beside it in the folder.")
            self.shelf.look()
        if self._run_job is not None:                   # (what's been typed hasn't been run yet)
            self.frame.after_cancel(self._run_job)
            self._run_job = None
            self.preview.changed()
        return True

    # ------------------------------------------------------------ getting Lua, from the sources
    def get_lua(self):
        """Download Lupa, if you say so. (The installed app has it.)"""
        if self.installing or getattr(sys, "frozen", False):
            return
        if self.app.import_job is not None:
            self.notes.say("Something else is being downloaded or read just now. Try again when that's done.")
            return
        if not messagebox.askyesno("Get Lua", "Scripts are run by Lupa, which has Lua in it. Download it now from pypi.org? "
                                   "It's about 4 MB, and is put in a folder of its own.", parent=self.mgr.top):
            return
        self.installing, last = True, [""]
        self.notes.say("Getting Lua…", stay=True)

        def done(code: int):
            self.installing = False
            lua = lua_of(self.app)
            lua.stop()
            lua.missing = False
            if code:
                self.notes.say(f"Lua couldn't be put here: {last[0] or 'the download failed'}", wrong=True, stay=True)
            else:
                self.notes.say("Lua is here. Your scripts can run.")
            self.preview.changed()
            self.notes.graph.things_changed()
        ToolJob(self.app, "install_lua.py", [lua_folder()], lambda line: last.__setitem__(0, line or last[0]), done)
