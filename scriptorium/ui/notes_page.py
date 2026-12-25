"""The Notes page of the main window. Your folders are at the left (notes_tree.py), with your notes and graphs in them. At the
right is what's open: on the Notes tab a note (note_pane.py), on the Graph tab a graph (graph/pane.py), and on the Link
map tab how they're all linked (link_map_pane.py). The Scripting tab has the page to itself (scripting_pane.py).

Notes are Markdown files and graphs .canvas files, in the notes folder (notebook/files.py). What's done to the files
themselves is here: making them, renaming, moving, the trash. What both tabs need to know about them is in notes_desk.py."""
from __future__ import annotations

import json
import os
import re
import tkinter as tk
from dataclasses import replace

from scriptorium.notebook import graph, templates, tutorial
from scriptorium.notebook.arrange import free_place
from scriptorium.notebook.files import (GRAPH, NOTE, Entry, NameProblem, Page, Saved, clean_name, ending, inside,
                                        ink_of, is_graph, join, parent, title)
from scriptorium.notebook.index import MOST_FOUND, Found, plain
from scriptorium.notebook.scripts import FOLDER as SCRIPTS
from scriptorium.ui import keys
from scriptorium.ui.graph.node_panel import NodePanel
from scriptorium.ui.graph.pane import GraphPane
from scriptorium.ui.icons import IconButton
from scriptorium.ui.link_map_pane import LinkMapPane
from scriptorium.ui.note_pane import NotePane
from scriptorium.ui.notes_desk import Desk
from scriptorium.ui.notes_trash import NotesTrash
from scriptorium.ui.notes_tree import FoundNotes, NoteTree
from scriptorium.ui.platform import system
from scriptorium.ui.scripting_pane import ScriptingPane
from scriptorium.ui.template_dialog import TemplateDialog
from scriptorium.ui.theme import (ACCENT_HI, BG, F_LABEL, F_SMALL, F_SMALL_BOLD, F_TITLE, MUTED, TEXT, WARN, Chip, FitLabel,
                                  FlatButton, entry, menu, retype, typed)

SEARCH_AFTER = 180                                      # thousandths of a second after the last key
SAID_FOR = 9000                                         # how long something said at the bottom stays
TABS = {"notes": "Notes", "graph": "Graph", "links": "Link map", "scripts": "Scripting"}


class NotesPage:
    """The page. `tab` is the key of the tab that's showing; `note` and `graph` are what's at the right on each."""

    def __init__(self, mgr, parent_frame):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        self._search_job = self._said_job = None
        self._entries: list[Entry] | None = None
        store = self.app.store
        self.greek = store.setting("notes_greek") == "1"
        f = self.frame = tk.Frame(parent_frame, bg=BG, padx=int(22 * s), pady=int(16 * s))
        self.desk = Desk(mgr, f, self.say, self._looked)
        self.book = self.desk.book
        f.columnconfigure(1, weight=1)
        f.rowconfigure(1, weight=1)
        top = tk.Frame(f, bg=BG)
        top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, int(8 * s)))
        tk.Label(top, text="Notes", bg=BG, fg=TEXT, font=F_TITLE).pack(side="left", padx=(0, int(14 * s)))
        self.chips = {}
        for key, name in TABS.items():
            c = self.chips[key] = Chip(top, name, lambda k=key: self.show_tab(k), BG, font=F_LABEL, padx=int(10 * s),
                                       pady=int(5 * s))
            c.pack(side="left", padx=(0, int(4 * s)))
        # at the right end: what makes a new note, or what's done with the graph that's open. In between, the graph's name
        self.page_ends = tk.Frame(top, bg=BG)
        more = FlatButton(self.page_ends, "More…", lambda: self.open_menu(more), kind="ghost", padx=int(8 * s))
        more.pack(side="right")
        self.folder_btn = FlatButton(self.page_ends, "New folder", lambda: self.new_folder(), padx=int(10 * s))
        self.folder_btn.pack(side="right", padx=int(6 * s))
        self.new_btn = FlatButton(self.page_ends, "", lambda: self.new(), kind="primary", padx=int(10 * s))
        self.new_btn.pack(side="right")
        self.ends = tk.Frame(top, bg=BG)
        self.slot = tk.Frame(top, bg=BG, height=1)
        self._build_left(f)
        self._build_bottom(f)
        self.note, self.graph, self.links = NotePane(self, f), GraphPane(self, f), LinkMapPane(self, f)
        self.scripts = ScriptingPane(self, f)
        self._send_to: str | None = None                # the graph that something was sent to last, or was chosen for it
        self.tree.tree.bind("<KeyPress>", self.graph.mouse.pen_key, add="+")
        self.panes = {"notes": self.note, "graph": self.graph, "links": self.links, "scripts": self.scripts}
        self.tab = store.setting("notes_tab") if store.setting("notes_tab") in TABS else "notes"
        self._show_tab()
        mgr.top.bind("<FocusIn>", self._window_focus, add="+")

    # ------------------------------------------------------------ what it's made of
    def _build_left(self, f):
        s = self.s
        left = self.left = tk.Frame(f, bg=BG, width=int(230 * s))
        left.grid(row=1, column=0, sticky="ns", padx=(0, int(16 * s)))
        left.grid_propagate(False)
        left.columnconfigure(0, weight=1)
        left.rowconfigure(2, weight=1)
        # beside a graph there can be a panel of what can be put on it, with the folders in a tab of their own
        self.sides = tk.Frame(left, bg=BG)
        self.side_chips = {}
        for key, name in (("files", "Files"), ("nodes", "Nodes")):
            c = self.side_chips[key] = Chip(self.sides, name, lambda k=key: self.show_side(k), BG, font=F_LABEL,
                                            padx=int(10 * s),
                                            pady=int(4 * s))
            c.pack(side="left", padx=(0, int(4 * s)))
        self.panel: NodePanel | None = None
        self.search = entry(left)
        self.search.grid(row=1, column=0, sticky="ew", ipady=int(4 * s), ipadx=int(4 * s), pady=(0, int(8 * s)))
        self.plus = IconButton(left, "add", "A new graph, note or folder", self._open_new, s, size=16, pad=(7, 6))
        keys.search_hint(self.search)
        self.search.bind("<KeyRelease>", self._search_typed)
        self.search.bind("<Escape>", lambda e: self.clear_search())
        self.search.bind("<Return>", lambda e: self.found.open())
        self.search.bind("<Down>", lambda e: (self.found.step(1), "break")[1])
        self.search.bind("<Up>", lambda e: (self.found.step(-1), "break")[1])
        self.tree = NoteTree(left, s, self.clicked, self._row_menu, self.rename, self.move, self.delete, self._folded,
                             lambda path, x, y: self.graph.dropped(path, x, y) if self.tab == "graph" else False)
        self.tree.frame.grid(row=2, column=0, columnspan=2, sticky="nsew")
        self.found = FoundNotes(left, s, self.desk.family, self._open_found, lambda tag: self.search_for(f"#{tag}"))
        self.found.frame.grid(row=2, column=0, columnspan=2, sticky="nsew")
        self.found.frame.grid_remove()

    def _build_bottom(self, f):
        s = self.s
        bar = tk.Frame(f, bg=BG)
        bar.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(int(6 * s), 0))
        self.counted = tk.Label(bar, bg=BG, fg=MUTED, font=F_SMALL)
        self.counted.pack(side="right")
        self.actions = tk.Frame(bar, bg=BG)
        self.said = FitLabel(bar, bg=BG, fg=MUTED, font=F_SMALL, anchor="w")
        self.said.pack(side="left")

    # ------------------------------------------------------------ the tabs
    @property
    def pane(self) -> NotePane | GraphPane | LinkMapPane:
        """What's at the right now."""
        return self.panes[self.tab]

    def show_tab(self, key: str) -> bool:
        """Show a tab, and what was open there. It's remembered. Whether it could be: what's been written must be saved."""
        if key == self.tab:
            return True
        if not self.pane.leave():
            return False
        self.graph.set_full(False)
        self.tab = key
        self.app.store.set_setting("notes_tab", key)
        self._show_tab()
        if self._entries is not None:
            self.pane.refresh()
            self.tree.choose(self.pane.path)
        return True

    def _show_tab(self):
        for key, pane in self.panes.items():
            self.chips[key].set(key == self.tab)
            if key == self.tab:
                pane.frame.grid(row=1, column=1, sticky="nsew")
            else:
                pane.frame.grid_remove()
        self.new_btn.config(text={"graph": "New graph", "scripts": "New script"}.get(self.tab, "New note"))
        if self.tab == "scripts":
            self.folder_btn.pack_forget()
        else:
            self.folder_btn.pack(side="right", padx=int(6 * self.s), before=self.new_btn)
        self.show_list(self.tab != "scripts" and (self.tab != "graph" or self.app.store.setting("graph_list") == "1"))
        self.show_ends()
        self.lay_left()
        self.say()

    def show_ends(self):
        """What's in the page's top row, after the tabs: the open graph's name and what's done with it, or what makes something
        new."""
        s, graph = self.s, getattr(self, "graph", None)
        if graph is None:                               # (it's just being made)
            return
        there = self.tab == "graph" and bool(graph.path)
        for w in (self.page_ends, self.ends, self.slot, graph.back_btn, graph.where, graph.name.box):
            w.pack_forget()
        (self.ends if there else self.page_ends).pack(side="right")
        if not there:
            return
        self.slot.pack(side="left", fill="x", expand=True, padx=(int(12 * s), int(8 * s)))
        if graph.came_from:
            graph.back_btn.pack(side="left", padx=(0, int(8 * s)))
        if graph.where.cget("text"):
            graph.where.pack(side="left")
        graph.name.box.pack(side="left", fill="x", expand=True)

    def lay_left(self):
        """What's at the left: the folders; or beside a graph, if Settings has it so, the panel of nodes with a tab for
        them."""
        s, store = self.s, self.app.store
        beside = self.tab == "graph" and bool(self.graph.path)
        panel = beside and store.setting("graph_nodes") == "panel"
        side = store.setting("graph_side") if panel else "files"
        if beside:                                      # (there's no New graph over it then)
            self.plus.grid(row=1, column=1, sticky="n", padx=(int(6 * s), 0))
        else:
            self.plus.grid_remove()
        self.left.config(width=int((258 if panel else 230) * s))
        if panel:
            self.sides.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, int(8 * s)))
            for key, chip in self.side_chips.items():
                chip.set(key == side)
        else:
            self.sides.grid_remove()
        if side == "nodes":
            if self.panel is None:
                self.panel = NodePanel(self.left, self.graph)
            self.panel.grid(row=1, column=0, rowspan=2, columnspan=2, sticky="nsew")
            for w in (self.search, self.plus, self.tree.frame, self.found.frame):
                w.grid_remove()
            return
        if self.panel is not None:
            self.panel.grid_remove()
        self.search.grid()
        looking = bool(self.searched())
        self.found.frame.grid() if looking else self.found.frame.grid_remove()
        self.tree.frame.grid_remove() if looking else self.tree.frame.grid()

    def show_side(self, key: str):
        """Show the folders, or the panel of nodes, beside the graph. It's remembered."""
        self.app.store.set_setting("graph_side", key)
        self.lay_left()

    def _open_new(self):
        """The plus beside the search: what can be made."""
        m = menu(self.frame)
        for text, do in (("New graph", self.new_graph), ("New note", self.new_note), ("New folder", self.new_folder),
                         ("From a template…", self.from_template)):
            m.add_command(label=text, command=do)
        m.tk_popup(self.plus.winfo_rootx(), self.plus.winfo_rooty() + self.plus.winfo_height())
        self.say_count("")

    def show_list(self, on: bool):
        """Show the folders at the left, or give their room to what's open."""
        if on:
            self.left.grid()
        else:
            self.left.grid_remove()

    def set_greek(self, on: bool):
        """Typing Greek with English letters was turned on or off, in either tab."""
        self.greek = on
        self.app.store.set_setting("notes_greek", "1" if on else "0")

    # ------------------------------------------------------------ saying things
    def say(self, text: str = "", *actions: tuple, wrong: bool = False, stay: bool = False):
        """Say something at the bottom of the page, with things to click after it, each (what it says, what it does)."""
        if self._said_job is not None:
            self.frame.after_cancel(self._said_job)
            self._said_job = None
        self.said.config(fg=WARN if wrong else MUTED)
        self.actions.pack_forget()
        for w in self.actions.winfo_children():
            w.destroy()
        for name, do in actions:
            lbl = tk.Label(self.actions, text=name, bg=BG, fg=ACCENT_HI, font=F_SMALL_BOLD, cursor="hand2")
            lbl.pack(side="left", padx=(int(8 * self.s), 0))
            lbl.bind("<ButtonRelease-1>", lambda e, do=do: (self.say(), do()))
        if actions:
            self.actions.pack(side="left", after=self.said)
        self.said.say(text)
        if text and not stay:
            self._said_job = self.frame.after(SAID_FOR, self.say)

    def say_count(self, text: str):
        """Say how much there is in what's open, at the bottom right."""
        self.counted.config(text=text)

    # ------------------------------------------------------------ keeping up
    def refresh(self):
        """Called when the page is shown: look for what has changed, and open what was open last."""
        if self._entries is None:
            self.list()
            self._begin()
            self.pane.refresh()
            self.tree.choose(self.pane.path)
        self.note.words.cards_changed()
        self.graph.cards_changed()
        self.desk.look()

    def _begin(self):
        """The first time that the page is shown, put the tutorial there to begin with; but not among notes of your own, or
        once more after you've deleted it."""
        store = self.app.store
        if store.setting("notes_tutorial") == "1":
            return
        store.set_setting("notes_tutorial", "1")
        folder = "" if self.has_notes() or self.has_notes(graphs=True) else self._add_tutorial()
        if folder:
            store.set_setting("notes_last", join(folder, tutorial.FIRST))
            store.set_setting("graph_last", join(folder, tutorial.FIRST_GRAPH))
            self._open_up_to(join(folder, tutorial.FIRST))

    def _looked(self, changed: bool):
        """The folder has been looked through."""
        self.list()
        self.pane.look(changed)
        if changed and self.searched():
            self.do_search()

    def came(self, twice: list[tuple[str, str, str]]):
        """Notes came from another computer (ui/in_step.py). twice: what was changed there and here at once, (its path,
        where the other version is, which computer that's from)."""
        self.desk.pictures_changed()
        self.desk.look(now=True)
        if twice:
            path, other, whose = twice[-1]
            more = f", and so were {len(twice) - 1} more" if len(twice) > 1 else ""
            self.say(f"“{title(path)}” was changed on two computers at once{more}. {whose}'s version is beside it.",
                     ("Open it", lambda: self.open(other, "read")), stay=True)

    def _window_focus(self, e):
        if e.widget is self.mgr.top and self.mgr.page == "notes":
            self.desk.look()

    def list(self):
        """Show the folders, and the notes and graphs in them."""
        its = self.book.walk()                          # (the scripts have a tab of their own)
        there = any(not e.folder and inside(e.path, SCRIPTS) for e in its)
        self._entries = [e for e in its if there or e.path != SCRIPTS]
        try:
            opened = set(json.loads(self.app.store.setting("notes_open")))
        except ValueError:
            opened = set()
        if self.tree.shown:
            opened = set(self.tree.open_folders()) | (opened - self.tree.folders)
        self.tree.fill(self._entries, opened)
        self.tree.choose(self.pane.path)
        self.pane.show_empty()

    def has_notes(self, graphs: bool = False) -> bool:
        """Whether there are any notes, or graphs."""
        return any(not e.folder and e.graph == graphs for e in self._entries or ())

    def graphs(self) -> list[str]:
        """Every graph, by its path."""
        return [e.path for e in self._entries or () if e.graph]

    def _folded(self):
        """A folder was opened or shut: remember which are open."""
        self.app.store.set_setting("notes_open", json.dumps(sorted(self.tree.open_folders()), ensure_ascii=False))

    def leave(self) -> bool:
        """You're going elsewhere (another page, the window closed): save. Whether it's safe to."""
        return self.pane.leave()

    def close(self):
        """The app is ending."""
        for pane in self.panes.values():
            pane.close()
        self.desk.close()

    def languages_changed(self):
        """Dictionaries came or went."""
        self.desk.languages_changed()
        if self._entries is not None:
            self.pane.look(True)

    def saved(self, path: str, saved: Saved):
        """A note or a graph was saved: the index takes it in, and it's said if another program had changed it too."""
        self.desk.index.put(path, saved.page)
        if saved.other:
            self.desk.index.put(saved.other, self.book.read(saved.other))
            self.list()
            self.say(f"Another program changed this {'graph' if is_graph(path) else 'note'} too. Its version is beside yours.",
                     ("Open it", lambda: self.open(saved.other, "read")), stay=True)
        elif self.said.cget("text").startswith("Not saved"):
            self.say("Saved.")
        elif not any(e.path == path for e in self._entries or ()):
            self.list()                                 # (it had been deleted, and is made again)

    # ------------------------------------------------------------ opening
    def open(self, path: str, mode: str = "", line: int = -1):
        """Open a note or a graph on its tab. What was open is saved first."""
        tab = "graph" if is_graph(path) else "notes"
        if not (self.show_tab(tab) and self.pane.leave()):
            return
        if tab == "graph":
            self.graph.open(path)
        else:
            self.note.open(path, mode, line)

    def clicked(self, path: str):
        """A row of the tree was clicked: open it. But a note that's clicked beside a graph is shown there, or offered to
        it."""
        if self.tab == "links":
            self.links.go_to(path)
        elif self.tab == "graph" and not is_graph(path):
            self.graph.offered(path)
        else:
            self.open(path)

    # ------------------------------------------------------------ names, folders, the trash
    def _change_path(self, old: str, name: str, do) -> str | None:
        """Rename or move something, and have the links to it follow. Where it is then, or None if it couldn't be. `name` is
        what its file will be called."""
        names = [pane.name for pane in self.panes.values()]
        was = [n.quiet for n in names]
        for n in names:                                 # (what's asked for is under way)
            n.quiet = True
        try:
            if not all([pane.save() for pane in self.panes.values()]):
                return None
            self.desk.wait()
            index = self.desk.index
            led = index.leading_to(old, name)
            try:
                new = do()
            except NameProblem as e:
                self.say(str(e), wrong=True)
                return None
            except OSError as e:
                self.say(f"That couldn't be done: {e.strerror or e}", wrong=True)
                self.desk.look(now=True)
                return None
            if new == old:
                return new
            index.moved(old, new)
            failed, changed = 0, {}
            for path, text in index.relink(led, old, new).items():
                try:
                    saved = self.book.save(path, text, self.book.read(path))
                except (OSError, NameProblem):
                    failed += 1
                    continue
                index.put(path, saved.page)
                changed[path] = saved.page
            opened = [new + p[len(old):] if inside(p, old) else p for p in self.tree.open_folders()]
            self.app.store.set_setting("notes_open", json.dumps(sorted(opened), ensure_ascii=False))
            self.tree.shown = []                        # (so that it takes the folders that are open from there)
            for pane in self.panes.values():
                pane.moved(old, new, changed)
            self.list()
            if failed:
                self.say(f"{failed} note{'s' if failed != 1 else ''} with links to it couldn't be changed.", wrong=True)
            elif set(changed) - ({self.graph.path} if self.tab == "graph" else set()):      # (a graph that's open shows it)
                self.say(f"Links to it in {self._how_many(changed)} were changed too.")
            return new
        finally:
            for n, quiet in zip(names, was):
                n.quiet = quiet

    @staticmethod
    def _how_many(changed: dict[str, Page]) -> str:
        """"2 notes and 1 graph"."""
        graphs = sum(map(is_graph, changed))
        its = ((len(changed) - graphs, "note"), (graphs, "graph"))
        return " and ".join(f"{n} {what}{'s' if n != 1 else ''}" for n, what in its if n)

    def rename(self, path: str, name: str):
        """Give a note, a graph or a folder another name."""
        if name.strip() and name.strip() != (title(path) if not self.book.is_folder(path) else path.rpartition("/")[2]):
            end = "" if self.book.is_folder(path) else ending(path)
            self._change_path(path, name.strip() + end, lambda: self.book.rename(path, name))

    def move(self, path: str, folder: str):
        """Put something in another folder."""
        name = self.book.free(folder, path.rpartition("/")[2])
        new = self._change_path(path, name, lambda: self.book.move(path, folder))
        if new and folder:
            self.tree.tree.item(folder, open=True)
            self._folded()
            self.tree.choose(new)

    def _folder_now(self) -> str:
        """Where something new goes: the folder chosen, or the one that what's chosen is in."""
        chosen = self.tree.chosen or self.pane.path
        return chosen if chosen in self.tree.folders else parent(chosen)

    def new(self):
        """The first button: a new note or a new graph, as the tab has it."""
        if self.tab == "graph":
            self.new_graph()
        elif self.tab == "scripts":
            b = self.new_btn
            self.scripts.choose_new(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())
        else:
            self.new_note()

    def new_file(self, folder: str, name: str, text: str = "", kind: str = NOTE) -> str:
        """Make a note or a graph, without opening it. Its path, or "" if it couldn't be."""
        try:
            path = self.book.new_note(folder, name, text, kind)
            self.desk.index.put(path, self.book.read(path))
        except (OSError, NameProblem) as e:
            self.say(f"It couldn't be made: {getattr(e, 'strerror', None) or e}", wrong=True)
            return ""
        self.list()
        return path

    # ------------------------------------------------------------ Send to graph (graph/send.py)
    def graphs_by_use(self) -> list[str]:
        """Every graph, by its path: the one that's open first, then those looked at last."""
        there = [e.path for e in self.book.walk() if e.graph]
        used = list(reversed(self.graph.views()))
        first = [self._send_to if self._send_to is not None else self.graph.path or self.app.store.setting("graph_last"),
                 *used]
        return [p for p in dict.fromkeys(first) if p in there] + [p for p in there if p not in first]

    def send_to(self, path: str):
        """From now on, what's sent goes to this graph, or to a new one ("")."""
        if not path:
            path = self.new_file("", "Untitled graph", graph.Graph().dump(), GRAPH)
        self._send_to = path or None

    def send(self, of: dict, path: str = "") -> tuple[str, str]:
        """Put something of the app's on a graph, or with no path on a new one, without going there: (what to say of it, the
        graph's path, or "" if it couldn't be)."""
        if not path:
            path = self.new_file("", "Untitled graph", graph.Graph().dump(), GRAPH)
            if not path:
                return "The graph couldn't be made.", ""
        self._send_to = path
        said = f"It's on the graph “{title(path)}” now."
        if path == self.graph.path:
            if self.graph.sources.put(of) and self.graph.save():
                return said, path
            return "It couldn't be put on the graph.", ""
        try:
            page, its = self.book.read(path), self.book.read_ink(path)
            g = graph.read(page.text)
            n = self.graph.sources.made(of)
            view = self.graph.views().get(path)
            others = [x.box for x in g.nodes.values()]
            x, y = (view[0], view[1]) if view else ((max(b[2] for b in others) + 40 + n.w / 2,
                                                     min(b[1] for b in others) + n.h / 2)
                                                    if others else (0.0, 0.0))
            x, y = free_place((x - n.w / 2, y - n.h / 2, x + n.w / 2, y + n.h / 2), others, 24)
            text = graph.added(page.text, replace(n, x=float(round(x)), y=float(round(y))))
            saved, _ = self.book.save_graph(path, text, page, its.text if its is not None else "", its)
        except (OSError, NameProblem, graph.NotAGraph) as e:
            return f"It couldn't be put on “{title(path)}”: {getattr(e, 'strerror', None) or e}", ""
        self.saved(path, saved)
        return said, path

    def things_changed(self):
        """Something of the app's was changed in another window: a graph that shows it is drawn again."""
        if self.graph.path:
            self.graph.things_changed()

    def new_note(self, folder: str | None = None, name: str = "Untitled", text: str = "") -> str:
        """Make a note and open it, with its name ready to be typed. Its path."""
        return self._new(folder, name, text, NOTE)

    def new_graph(self, folder: str | None = None, name: str = "Untitled graph", text: str = "", ink: str = "",
                  blank: bool | None = None) -> str:
        """Make a graph and open it, with its name ready to be typed if it's a new one with nothing on it (`blank` says so
        if that can't be seen). Its path."""
        return self._new(folder, name, text or graph.Graph().dump(), GRAPH, not text if blank is None else blank, ink)

    def from_template(self, folder: str | None = None):
        """Begin a note or a graph from a template."""
        TemplateDialog(self, self._folder_now() if folder is None else folder)

    def keep_template(self, path: str):
        """Put a copy of a note or a graph among your own templates."""
        if not all([pane.save() for pane in self.panes.values()]):
            return
        try:
            to = templates.keep(self.book, path)
        except (OSError, NameProblem) as e:
            self.say(f"It couldn't be copied: {getattr(e, 'strerror', None) or e}", wrong=True)
            return
        self.desk.index.put(to, self.book.read(to))
        self.list()
        self.say(f"“{title(to)}” is a template now, in the folder {templates.FOLDER}.", ("Use it…", self.from_template))

    def _new(self, folder: str | None, name: str, text: str, kind: str, blank: bool = False, ink: str = "") -> str:
        if not self.pane.leave():
            return ""
        path = self.new_file(self._folder_now() if folder is None else folder, name, text, kind)
        if not path:
            return ""
        if ink:
            self.book.write(ink_of(path), ink.encode("utf-8"))
        if typed(self.search):
            self.clear_search()
        self._open_up_to(path)
        blank = blank or not text
        self.open(path, "edit" if blank else "read")
        if blank:
            self.pane.name.focus()
        return path

    def make_missing(self, target: str, at: str) -> str:
        """A link in the note `at` to a note that isn't there was clicked: make it. Its path."""
        *folders, name = [p for p in re.split(r"[/\\]", target) if p not in ("", ".")]
        if name.lower().endswith(NOTE):
            name = name[:-len(NOTE)]
        folder = parent(at) if not folders else ""
        try:
            for part in folders:
                folder = join(folder, clean_name(part))
            name = clean_name(name)
        except NameProblem as e:
            self.say(f"No note can be called that. {e}", wrong=True)
            return ""
        path = self.new_note(folder, name)
        if path:
            self.say(f"“{name}” is a new note.")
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
        self.show_list(True)
        self.list()
        self._open_up_to(path)
        self.tree.choose(path)
        self.tree.rename(path)

    def delete(self, path: str):
        """Put a note, a graph or a folder in the trash, with a way to take that back."""
        if not all([pane.save() for pane in self.panes.values()]):
            return
        folder = self.book.is_folder(path)
        its = [pane for pane in self.panes.values() if pane.path and inside(pane.path, path)]
        try:
            bin_id = self.book.delete(path)
        except OSError as e:
            self.say(f"It couldn't be deleted: {e.strerror or e}", wrong=True)
            return
        self.desk.index.gone(path)
        for pane in its:
            pane.shut()
        self.list()
        self.pane.look(True)
        name = path.rpartition("/")[2] if folder else title(path)
        self.say(f"“{name}” is in the trash.",
                 ("Undo", lambda: self._restore(bin_id, path if self.pane in its and not folder else "")))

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
        self.desk.scripts.look()
        for e in self.book.walk():
            if not e.folder and inside(e.path, path):
                try:
                    self.desk.index.put(e.path, self.book.read(e.path))
                except OSError:
                    continue
        self.list()
        self._open_up_to(path)
        self.pane.look(True)
        self.tree.choose(path)

    def open_trash(self):
        """Open the window with what's been deleted."""
        NotesTrash(self.app, self.mgr.top, self.book, self._put_back)

    def open_folder(self, folder: str = ""):
        """Show the notes' folder, or one in it, in the system's own file window."""
        where = self.book.full(folder)
        os.makedirs(where, exist_ok=True)
        system.open_path(where)

    def open_script(self, name: str):
        """Open a script where it's written, or with "" begin another."""
        if not self.show_tab("scripts"):
            return
        if name:
            self.scripts.open(name)
        elif self.desk.scripts.scripts:
            self.frame.update_idletasks()
            self.new()

    # ------------------------------------------------------------ the tutorial
    def _add_tutorial(self) -> str:
        """Put the tutorial (notebook/tutorial.py) among the notes. Its folder; "" if it couldn't be."""
        try:
            folder = tutorial.add(self.book)
        except (OSError, NameProblem) as e:
            self.say(f"The tutorial couldn't be put here: {getattr(e, 'strerror', None) or e}", wrong=True)
            return ""
        self.list()
        self.desk.look(now=True)
        return folder

    def open_tutorial(self):
        """Open the tutorial at its beginning, or on the Graph tab at its first graph. It's put among the notes if it isn't
        there."""
        if not self.pane.leave():
            return
        self.list()
        folder = tutorial.find(self._entries)
        if folder is None:
            folder = self._add_tutorial()
            if not folder:
                return
        first = join(folder, tutorial.FIRST_GRAPH if self.tab == "graph" else tutorial.FIRST)
        first = first if self.book.exists(first) else join(folder, tutorial.FIRST)
        if typed(self.search):
            self.clear_search()
        self._open_up_to(first)
        self.open(first, "read")

    # ------------------------------------------------------------ searching
    def focus_search(self):
        """Ctrl+F: the search, or on a graph what finds things on it."""
        if self.tab == "graph":
            self.graph.open_find()
            return
        self.search.focus_set()
        self.search.select_range(0, "end")

    def searched(self) -> str:
        """What's being looked for, if the search is showing what it found."""
        return typed(self.search) if self.found.frame.winfo_manager() else ""

    def _search_typed(self, e):
        if e.keysym in ("Up", "Down", "Return", "Escape"):
            return
        if self._search_job is not None:
            self.frame.after_cancel(self._search_job)
        self._search_job = self.frame.after(SEARCH_AFTER, self.do_search)

    def search_for(self, text: str):
        """Search for this, as if it had been typed."""
        self.show_list(True)
        retype(self.search, text)
        self.do_search()

    def do_search(self):
        """Show what the search finds, in the tree's place; or the tree, with nothing to look for."""
        if self._search_job is not None:
            self.frame.after_cancel(self._search_job)
            self._search_job = None
        text, index = typed(self.search), self.desk.index
        if not text:
            self.clear_search()
            return
        if text == "#" or re.fullmatch(r"#[\w/-]+", text) and not index.search(text):
            begun = plain(text[1:])
            its = [t for t in index.tags() if plain(t[0]).startswith(begun)]
            said = "Your tags" if its else "No note has a tag like that."
        else:
            its = index.search(text)
            many = "+" if len(its) >= MOST_FOUND else ""
            said = f"{len(its)}{many} found" if its else "Nothing found."
        self.tree.frame.grid_remove()
        self.found.frame.grid()
        self.found.show(its, said)

    def clear_search(self):
        """Forget the search, and show the tree again."""
        retype(self.search, "")
        self.found.frame.grid_remove()
        self.tree.frame.grid()
        self.note.view.highlight([])
        self.tree.choose(self.pane.path)

    def _open_found(self, found: Found):
        if is_graph(found.path):
            self.open(found.path)
            self.graph.find(self.searched())
        else:
            self.open(found.path, "read", found.number)

    # ------------------------------------------------------------ menus
    def open_menu(self, button):
        """The page's own menu."""
        m = menu(self.frame)
        if self.tab == "graph" and self.graph.path:
            g = self.graph
            m.add_command(label="Save the graph as a picture…", command=g.save_picture)
            m.add_command(label=f"{'✓' if g.sides_on else '    '} Lines keep the sides you pull them from",
                          accelerator=keys.said("graph.sides"), command=g.toggle_sides)
            m.add_separator()
            g.fill_layout(m, lambda: menu(self.frame))
            m.add_separator()
            m.add_command(label="New graph", command=self.new_graph)
        if self.tab == "scripts":
            m.add_command(label="Docs", accelerator=keys.said("script.docs"), command=self.scripts.open_docs)
            m.add_command(label="Trash…", command=self.open_trash)
            m.add_command(label="Open the scripts' folder", command=self.scripts.open_folder)
            m.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())
            return
        m.add_command(label="From a template…", command=self.from_template)
        m.add_command(label="Trash…", command=self.open_trash)
        m.add_command(label="Open the notes folder", command=self.open_folder)
        m.add_command(label="Add the tutorial" if tutorial.find(self._entries or []) is None else "Open the tutorial",
                      command=self.open_tutorial)
        m.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())

    def _row_menu(self, e, path: str):
        """The menu of a row of the tree, or of the space under them."""
        m = menu(self.frame)
        if path and path not in self.tree.folders:
            m.add_command(label="Open", command=lambda: self.open(path, "read"))
            if not is_graph(path):
                m.add_command(label="Edit", command=lambda: self.open(path, "edit"))
            if self.tab == "graph" and self.graph.path and path != self.graph.path:
                m.add_command(label="Put it on the graph",
                              command=lambda: self.graph.add_graph(path) if is_graph(path) else self.graph.add_note(path))
            m.add_command(label="Copy a link to it",
                          command=lambda: self.desk.copy(f"[[{self.desk.index.link_to(path)}]]"))
            m.add_separator()
        folder = path if path in self.tree.folders else parent(path)
        its = " in it" if path in self.tree.folders else ""
        m.add_command(label=f"New note{its}", command=lambda: self.new_note(folder))
        m.add_command(label=f"New graph{its}", command=lambda: self.new_graph(folder))
        m.add_command(label=f"New folder{its}", command=lambda: self.new_folder(folder))
        m.add_command(label="From a template…", command=lambda: self.from_template(folder))
        if path:
            m.add_separator()
            if path not in self.tree.folders:
                m.add_command(label="Keep a copy as a template", command=lambda: self.keep_template(path))
            m.add_command(label="Rename", command=lambda: self.tree.rename(path))
            m.add_command(label="Delete", command=lambda: self.delete(path))
        m.tk_popup(e.x_root, e.y_root)
