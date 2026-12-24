"""Where a note is written: its Markdown, lightly coloured, with buttons and shortcuts for the marks, lists that go on by
themselves, names offered after [[, and Greek typed on an English keyboard."""
from __future__ import annotations

import re
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from scriptorium.lang.type_greek import typed
from scriptorium.notebook.editing import LISTED, begun, heading, next_line, set_in, wrapped
from scriptorium.notebook.markdown import CODE, FENCE, MARKED, STRUCK, parse
from scriptorium.notebook.words import by_script
from scriptorium.ui.bookview import HIT_BG
from scriptorium.ui.note_fonts import NoteFonts
from scriptorium.ui.platform import bind_shortcut, shortcut_held
from scriptorium.ui.theme import (ACCENT, ACCENT_HI, F_SMALL, F_UI, GOLD, LINE, MUTED, ON_ACCENT, SURFACE, SURFACE_HI, TEXT,
                                  TEXT_DIM, Chip, FlatButton, Flow, ui_font)

OFFERED = 8                                             # names offered after [[
COLOUR_ALL = 60_000                                     # letters of a note that's coloured whole at once
LINK_BEGUN = re.compile(r"\[\[([^\[\]|#\n]*)$")


def colours(line: str, in_code: bool = False) -> list[tuple[int, int, int, str, str]]:
    """How a line of Markdown is coloured: [(from, to, the level of its heading, its style, what it is)], where what it is
    is "mark" (a sign of Markdown's), "link", "tag" or "" (the words)."""
    if in_code:
        return [(0, len(line), 0, CODE, "")] if line else []
    out = []
    blocks = parse(line)
    level = next((b.level for b in blocks if b.kind == "head"), 0)
    for b in blocks:
        for r in [*b.runs, *(r for row in b.rows for cell in row for r in cell)]:
            if line[r.at:r.at + len(r.text)] == r.text:
                kind = "" if r.link is None else "tag" if r.link.kind == "tag" else "link"
                out.append((r.at, r.at + len(r.text), level, r.style, kind))
    out.sort()
    end, marks = 0, []
    for a, b, *_ in out:
        if a > end:
            marks.append((end, a, level, "", "mark"))
        end = max(end, b)
    if end < len(line):
        marks.append((end, len(line), level, "", "mark"))
    return sorted(out + marks)


class NoteEditor:
    """The editor, in `frame`. `on_change()` is called as you type; `names(what's typed)` gives [(a note's name, what to write
    for a link to it, its folder)]; `on_picture(choose)` puts in a picture, copied or, with choose, from a file; `on_done()`
    is called for Esc. The buttons (`bar`) are over the text, or if `bar_in` is given in that, for whoever gave it to place."""
    TAGS = ("mark", "link", "tag", "strike", "lit", "code")

    def __init__(self, parent, s: float, family: str, bg: str, on_change: Callable[[], None],
                 names: Callable[[str], list[tuple[str, str, str]]], on_picture: Callable[[bool], bool],
                 greek: bool, on_greek: Callable[[bool], None], on_done: Callable[[], None], bar_in: tk.Misc | None = None):
        self.s, self.on_change, self.names, self.on_picture, self.on_greek = s, on_change, names, on_picture, on_greek
        f = self.frame = tk.Frame(parent, bg=bg)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=1)
        self._buttons(bar_in or f, bg if bar_in is None else bar_in.cget("bg"), greek)
        if bar_in is None:
            self.bar.grid(row=0, column=0, sticky="ew", pady=(0, int(6 * s)))
        wrap = tk.Frame(f, bg=LINE, padx=1, pady=1)
        wrap.grid(row=1, column=0, sticky="nsew")
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)
        t = self.t = tk.Text(wrap, wrap="word", bg=bg, fg=TEXT, insertbackground=TEXT, relief="flat", bd=0, undo=True,
                             maxundo=2000, autoseparators=True, padx=int(12 * s), pady=int(10 * s), width=10, height=4,
                             font=ui_font(11), highlightthickness=0, selectbackground=ACCENT, selectforeground=ON_ACCENT,
                             inactiveselectbackground=SURFACE_HI, spacing1=int(2 * s), spacing2=int(3 * s),
                             spacing3=int(2 * s), insertwidth=max(2, int(2 * s)))
        t.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        sb.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=lambda a, b: (sb.set(a, b), self._colour_soon()))
        self.type = NoteFonts(t, family)
        for tag, kw in (("mark", {"foreground": MUTED}), ("link", {"foreground": ACCENT_HI}), ("tag", {"foreground": GOLD}),
                        ("strike", {"overstrike": True}), ("lit", {"background": HIT_BG}), ("code", {"background": SURFACE})):
            t.tag_configure(tag, **kw)
        t.tag_raise("sel")
        self.offer = NameOffer(self, wrap)
        self._coloured = {}                             # {line: what it said when it was coloured}
        self._job = None
        self._loading = False
        t.bind("<<Modified>>", self._modified)
        t.bind("<KeyPress>", self._key)
        t.bind("<KeyRelease>", lambda e: self.offer.look())
        t.bind("<ButtonRelease-1>", lambda e: self.offer.close(), add="+")
        t.bind("<FocusOut>", lambda e: t.after(150, self.offer.close_unless_used), add="+")
        t.bind("<<Paste>>", self._paste)
        t.bind("<Return>", self._return)
        t.bind("<Tab>", lambda e: self._tab(False))
        t.bind("<Shift-Tab>", lambda e: self._tab(True))
        t.bind("<Escape>", lambda e: (self.offer.is_open and self.offer.key("Escape") or on_done(), "break")[1])
        for keys, do in (("b", lambda: self.wrap("**")), ("i", lambda: self.wrap("*")), ("k", self.link),
                         ("h", lambda: self.wrap("==")), ("g", lambda: self.set_greek(not self.greek))):
            for seq in (f"<Control-{keys}>", f"<Control-{keys.upper()}>"):
                bind_shortcut(t, seq, lambda e, do=do: (do(), "break")[1])
        bind_shortcut(t, "<Control-y>", lambda e: (self._undo("edit_redo"), "break")[1])
        bind_shortcut(t, "<Control-Shift-Z>", lambda e: (self._undo("edit_redo"), "break")[1])
        bind_shortcut(t, "<Control-z>", lambda e: (self._undo("edit_undo"), "break")[1])
        bind_shortcut(t, "<Control-a>", lambda e: (t.tag_add("sel", "1.0", "end-1c"), "break")[1])

    def _buttons(self, f, bg: str, greek: bool):
        """The row of buttons over the text."""
        s = self.s
        bar = Flow(f, gap=int(2 * s))
        small = {"kind": "ghost", "font": F_SMALL, "padx": int(7 * s), "pady": int(3 * s)}

        def button(text, do):
            return FlatButton(bar, text, lambda: (do(), self.t.focus_set()), **small)
        its = [button("Heading", self.heading), button("Bold", lambda: self.wrap("**")),
               button("Italic", lambda: self.wrap("*")), button("Highlight", lambda: self.wrap("==")),
               button("List", lambda: self.lines("list")), button("Numbers", lambda: self.lines("numbers")),
               button("Tick boxes", lambda: self.lines("tasks")), button("Quote", lambda: self.lines("quote")),
               button("Link", self.link), button("Picture…", lambda: self.on_picture(True))]
        self.greek = greek
        self.greek_chip = Chip(bar, "Type Greek", lambda: (self.set_greek(not self.greek), self.t.focus_set()), bg,
                               font=F_SMALL, padx=int(8 * s), pady=int(3 * s))
        self.greek_chip.set(greek)
        bar.show(*its, self.greek_chip)
        self.bar = bar

    def resize(self, zoom: float):
        """Make the letters so many pixels high for each of the graph's units (notebook/layout.py), and the rest to match."""
        self.type.resize(zoom)
        self.t.config(font=self.type.font(), padx=round(12 * zoom), pady=round(9 * zoom), spacing1=round(2 * zoom),
                      spacing2=round(4 * zoom), spacing3=round(2 * zoom))

    # ------------------------------------------------------------ the text
    def load(self, text: str, at: int | None = None):
        """Show a note's text to be edited, with the cursor at this letter of it if one's given."""
        t = self.t
        self._loading = True
        self.offer.close()
        t.delete("1.0", "end")
        t.insert("1.0", text)
        t.edit_reset()
        t.edit_modified(False)
        self._loading = False
        self._coloured = {}
        self.colour(whole=len(text) <= COLOUR_ALL)
        t.mark_set("insert", "1.0")
        t.yview_moveto(0)
        if at is not None:
            t.mark_set("insert", f"1.0+{at}c")          # (letters, as Tk counts an emoji as two in line.letter)
            t.see("insert")

    @property
    def text(self) -> str:
        """What's written."""
        return self.t.get("1.0", "end-1c")

    def cursor(self) -> int:
        """The letter of the text the cursor is before."""
        return len(self.t.get("1.0", "insert"))

    def _modified(self, _=None):
        if self.t.edit_modified():
            self.t.edit_modified(False)
            if not self._loading:
                self._colour_soon()
                self.on_change()

    def unsaid(self) -> bool:
        """Whether something was typed that on_change() hasn't been called for yet: Tk tells of it a little later."""
        return bool(self.t.edit_modified())

    def _undo(self, which: str):
        try:
            getattr(self.t, which)()
            self.t.see("insert")
        except tk.TclError:                             # there's nothing to undo
            pass

    # ------------------------------------------------------------ colours
    def _colour_soon(self):
        if self._job is None:
            self._job = self.t.after_idle(self.colour)

    def colour(self, whole: bool = False):
        """Colour the lines that can be seen and have changed, or with `whole` every line."""
        self._job = None
        t = self.t
        last = int(t.index("end-1c").split(".")[0])
        a, b = (1, last) if whole else (int(t.index("@0,0").split(".")[0]),
                                        int(t.index(f"@0,{t.winfo_height()}").split(".")[0]))
        lines = t.get("1.0", f"{b}.end").split("\n")
        fence = None
        for n, line in enumerate(lines, 1):
            m = FENCE.match(line) if "`" in line or "~" in line else None
            in_code = fence is not None
            if m and fence is None:
                fence, in_code = m[2], True
            elif m and fence is not None and m[2][0] == fence[0] and len(m[2]) >= len(fence) and not m[3]:
                fence = None
            if n >= a and self._coloured.get(n) != (line, in_code):
                self._colour_line(n, line, in_code)
                self._coloured[n] = (line, in_code)

    def _colour_line(self, n: int, line: str, in_code: bool):
        t = self.t
        for tag in t.tag_names():
            if tag != "sel":
                t.tag_remove(tag, f"{n}.0", f"{n + 1}.0")
        for a, b, level, style, kind in colours(line, in_code):
            for part, greek in by_script(line[a:b]):
                ends = f"{n}.0+{a}c", f"{n}.0+{a + len(part)}c"
                if greek or level or style:
                    t.tag_add(self.type.tag(level, style, greek), *ends)
                for tag, on in ((kind, bool(kind)), ("strike", STRUCK in style), ("lit", MARKED in style),
                                ("code", CODE in style)):
                    if on:
                        t.tag_add(tag, *ends)
                a += len(part)

    # ------------------------------------------------------------ writing
    def replace(self, a: str, b: str, text: str):
        """Put a text in place of what's between two indices, as one step to undo."""
        t = self.t
        t.edit_separator()
        t.configure(autoseparators=False)
        t.delete(a, b)
        t.insert(a, text)
        t.configure(autoseparators=True)
        t.edit_separator()

    def wrap(self, mark: str):
        """Put a mark round what's selected, or the word the cursor is in, or take it off."""
        t = self.t
        if t.tag_ranges("sel"):
            a, b = t.index("sel.first"), t.index("sel.last")
        else:
            a, b = t.index("insert wordstart"), t.index("insert wordend")
            if not t.get(a, b).strip() or not any(c.isalnum() for c in t.get(a, b)):
                a = b = t.index("insert")
        line_a, line_b = t.index(f"{a} linestart"), t.index(f"{b} lineend")
        text = t.get(line_a, line_b)
        x, y, new, u, v = wrapped(text, len(t.get(line_a, a)), len(t.get(line_a, b)), mark)
        self.replace(f"{line_a}+{x}c", f"{line_a}+{y}c", new)
        t.tag_remove("sel", "1.0", "end")
        if u != v:
            t.tag_add("sel", f"{line_a}+{u}c", f"{line_a}+{v}c")
        t.mark_set("insert", f"{line_a}+{v}c")

    def _chosen_lines(self) -> tuple[int, int]:
        t = self.t
        if not t.tag_ranges("sel"):
            n = int(t.index("insert").split(".")[0])
            return n, n
        a, b = int(t.index("sel.first").split(".")[0]), t.index("sel.last").split(".")
        last = int(b[0])
        return a, last - 1 if b[1] == "0" and last > a else last

    def _change_lines(self, change: Callable[[list[str]], list[str]]):
        t = self.t
        a, b = self._chosen_lines()
        selected = bool(t.tag_ranges("sel"))
        line, letter = t.index("insert").split(".")
        old = t.get(f"{a}.0", f"{b}.end").split("\n")
        new = change(old)
        if new == old:
            return
        self.replace(f"{a}.0", f"{b}.end", "\n".join(new))
        if selected:
            t.tag_remove("sel", "1.0", "end")
            t.tag_add("sel", f"{a}.0", f"{b}.end")
        else:
            t.mark_set("insert", f"{line}.{max(0, int(letter) + len(new[0]) - len(old[0]))}")

    def lines(self, kind: str):
        """Make the lines chosen a list, numbers, tasks or a quote, or take that off."""
        self._change_lines(lambda lines: begun(lines, kind))

    def heading(self):
        """Make the line a heading, or the next size of one."""
        self._change_lines(lambda lines: [heading(lines[0]), *lines[1:]])

    def link(self):
        """Begin a link: with something selected, that's the name; otherwise the notes are offered."""
        t = self.t
        name = t.get("sel.first", "sel.last") if t.tag_ranges("sel") else ""
        if name and "\n" not in name:
            a = t.index("sel.first")
            self.replace("sel.first", "sel.last", f"[[{name}]]")
            t.mark_set("insert", f"{a}+{len(name) + 2}c")
        else:
            t.insert("insert", "[[")
        self.offer.look()

    def _return(self, e):
        if self.offer.is_open:
            self.offer.choose()
            return "break"
        t = self.t
        if t.tag_ranges("sel") or e.state & 0x1:                # (Shift+Enter: only a new line)
            return None
        line = t.get("insert linestart", "insert lineend")
        begin = next_line(line)
        letter = len(t.get("insert linestart", "insert"))
        m = LISTED.match(line)
        if begin == "" or m and letter < m.end():
            return None
        if begin is None:
            self.replace("insert linestart", "insert lineend", "")
        else:
            t.insert("insert", "\n" + begin)
        t.see("insert")
        return "break"

    def _tab(self, out: bool):
        if self.offer.is_open:
            self.offer.choose()
            return "break"
        a, b = self._chosen_lines()
        if out or a != b or LISTED.match(self.t.get("insert linestart", "insert lineend")):
            self._change_lines(lambda lines: [set_in(line, out) if line.strip() or out else line for line in lines])
        else:
            self.t.insert("insert", "    ")
        return "break"

    def _key(self, e):
        if self.offer.is_open and self.offer.key(e.keysym):
            return "break"
        if not self.greek or not e.char or shortcut_held(e) or not e.char.isprintable():
            return None
        t = self.t
        if t.tag_ranges("sel"):
            before, a = t.get("sel.first linestart", "sel.first"), "sel.first"
        else:
            before, a = t.get("insert linestart", "insert"), "insert"
        got = typed(before, e.char)
        if got is None:
            return None
        if t.tag_ranges("sel"):
            t.delete("sel.first", "sel.last")
            a = "insert"
        if got[0]:
            t.delete(f"{a}-{got[0]}c", a)
        t.insert("insert", got[1])
        t.see("insert")
        return "break"

    def set_greek(self, on: bool):
        """Turn typing Greek with English letters on or off."""
        self.show_greek(on)
        self.on_greek(on)

    def show_greek(self, on: bool):
        """It was turned on or off in another editor: be the same."""
        self.greek = on
        self.greek_chip.set(on)

    def _paste(self, _=None):
        try:
            self.t.clipboard_get()
        except tk.TclError:                             # not text: a picture, perhaps
            return "break" if self.on_picture(False) else None
        self.t.after_idle(lambda: self.t.see("insert"))
        return None


class NameOffer:
    """The notes offered under the cursor while the name of one is being written after [[."""

    def __init__(self, editor: NoteEditor, parent):
        self.editor = editor
        self.box = tk.Listbox(parent, bg=SURFACE, fg=TEXT_DIM, selectbackground=ACCENT, selectforeground=ON_ACCENT, font=F_UI,
                              relief="flat", bd=0, highlightthickness=1, highlightbackground=LINE, highlightcolor=LINE,
                              activestyle="none", exportselection=False)
        self.its: list[tuple[str, str, str]] = []
        self.is_open = False
        self._shut_at = ""                              # where it was closed with Esc: not offered again there
        self.box.bind("<ButtonRelease-1>", lambda e: (self.choose(), editor.t.focus_set()))

    def begun(self) -> str | None:
        """What's been written of a link's name before the cursor, if one is."""
        m = LINK_BEGUN.search(self.editor.t.get("insert linestart", "insert"))
        return m[1] if m else None

    def look(self):
        """Offer the names that go with what's written, or none."""
        t, name = self.editor.t, self.begun()
        start = t.index(f"insert-{len(name)}c") if name is not None else ""
        if name is None or start == self._shut_at:
            self.close()
            self._shut_at = start if name is not None else ""
            return
        its = self.editor.names(name)[:OFFERED]
        if not its:
            self.close()
            return
        if its != self.its or not self.is_open:
            self.its = its
            self.box.delete(0, "end")
            for shown, _, folder in its:
                self.box.insert("end", f" {shown}" + (f"   {folder}" if folder else ""))
            self.box.selection_set(0)
        self.box.config(height=len(its), width=min(60, max(24, *(len(x[0]) + len(x[2]) + 5 for x in its))))
        spot = t.bbox("insert")
        if not spot:
            return
        self.is_open = True
        wide, high = self.box.winfo_reqwidth(), self.box.winfo_reqheight()
        x = min(spot[0], max(0, t.winfo_width() - wide - 4))
        y = spot[1] + spot[3] + 4
        if y + high > t.winfo_height():
            y = max(0, spot[1] - high - 4)
        self.box.place(x=x, y=y)
        self.box.lift()

    def key(self, keysym: str) -> bool:
        """Take the keys that go up and down in it, and Esc. Whether this was one."""
        if keysym == "Escape":
            name = self.begun()
            self._shut_at = self.editor.t.index(f"insert-{len(name or '')}c")
            self.close()
            return True
        if keysym in ("Up", "Down"):
            now = (self.box.curselection() or (0,))[0]
            new = (now + (1 if keysym == "Down" else -1)) % len(self.its)
            self.box.selection_clear(0, "end")
            self.box.selection_set(new)
            self.box.see(new)
            return True
        return False

    def choose(self):
        """Write the link to the one chosen."""
        t, name = self.editor.t, self.begun()
        chosen = (self.box.curselection() or (0,))[0]
        self.close()
        if name is None or chosen >= len(self.its):
            return
        shut = t.get("insert", "insert+2c") == "]]"
        a = t.index(f"insert-{len(name)}c")
        text = self.its[chosen][1]
        self.editor.replace(a, "insert", text + "" if shut else text + "]]")
        t.mark_set("insert", f"{a}+{len(text) + 2}c")

    def close(self):
        """Put it away."""
        if self.is_open:
            self.is_open = False
            self.box.place_forget()

    def close_unless_used(self):
        """The editor isn't being typed in any more: put it away, unless it's what was clicked."""
        try:
            if self.box.focus_get() is not self.box:
                self.close()
        except (KeyError, tk.TclError):                 # (the window is going, or a menu has the keyboard)
            pass
