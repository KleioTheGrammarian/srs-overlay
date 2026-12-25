"""Where a script is written: its Lua in colour, with numbers beside the lines, blocks that are set in and closed by themselves,
and the functions there are offered as you type (scripting/reference.py), with what the one at the cursor does underneath."""
from __future__ import annotations

import re
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from scriptorium.core.look import pick
from scriptorium.lang.type_greek import typed
from scriptorium.scripting import lexer, reference
from scriptorium.ui import keys
from scriptorium.ui.graph.add_menus import Row, RowList
from scriptorium.ui.graph.colors import EDGE, PANEL
from scriptorium.ui.platform import shortcut_held
from scriptorium.ui.theme import (ACCENT, F_SMALL, LINE, MONO_FAMILY, MUTED, ON_ACCENT, SURFACE, SURFACE_HI, TEXT, TEXT_DIM, WARN,
                                  mix)

COLORS = {"comment": MUTED, "string": pick("#8FCB8B", "#2F7A36"), "number": pick("#E0A56B", "#A3560F"),
          "keyword": pick("#B79CF5", "#6D45CF"), "value": pick("#E0A56B", "#A3560F"), "ours": pick("#7DB7F0", "#1F6FC4")}
COLOUR_ALL = 200_000                                    # letters of a script that's still coloured
OFFERED = 9
# what can come after a word of a passage, a passage, what's connected, and what draws
PARTS = {"w": "form lemma pos case number gender person tense mood voice degree language level known name cite line",
         "p": "title source cite language verse text words lines", "input": "words passages notes items", "settings": "", "state": "",
         "d": "line path rect circle text width height"}
PARTS_SAY = {"form": "As it stands in the text", "lemma": "Its headword", "pos": "Its part of speech", "level": "How well you know it, 0 to 4",
             "known": "Whether you know it", "name": "Whether it's a name", "cite": "The line or section it's in", "words": "A list of words",
             "passages": "The passages", "notes": "Your notes and text boxes", "items": "Each connected thing by itself",
             "lines": "Its lines or paragraphs", "verse": "Whether it's verse", "title": "Who and what, and which lines"}


class ScriptEditor:
    """The editor, in `frame`. `on_change()` is called as you type. `wrong` is the line that has a mistake in it, or 0."""

    def __init__(self, parent, s: float, bg: str, on_change: Callable[[], None], greek: bool = False,
                 on_greek: Callable[[bool], None] = lambda on: None):
        self.s, self.on_change, self.greek, self.on_greek = s, on_change, greek, on_greek
        self.functions = reference.functions()
        self.wrong = 0
        self._loading, self._job, self._was = False, None, ""
        f = self.frame = tk.Frame(parent, bg=bg)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=1)
        wrap = self.wrap = tk.Frame(f, bg=LINE, padx=1, pady=1)
        wrap.grid(row=0, column=0, sticky="nsew")
        wrap.columnconfigure(1, weight=1)
        wrap.rowconfigure(0, weight=1)
        self.font = (MONO_FAMILY, 11)
        self.numbers = tk.Canvas(wrap, bg=SURFACE, width=int(40 * s), highlightthickness=0, bd=0)
        self.numbers.grid(row=0, column=0, sticky="ns")
        t = self.t = tk.Text(wrap, wrap="none", bg=bg, fg=TEXT, insertbackground=TEXT, relief="flat", bd=0, undo=True, maxundo=2000,
                             autoseparators=True, padx=int(10 * s), pady=int(8 * s), width=10, height=4, font=self.font,
                             highlightthickness=0, selectbackground=ACCENT, selectforeground=ON_ACCENT,
                             inactiveselectbackground=SURFACE_HI, spacing1=int(1 * s), spacing3=int(2 * s),
                             insertwidth=max(2, int(2 * s)))
        t.grid(row=0, column=1, sticky="nsew")
        down = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        across = ttk.Scrollbar(wrap, orient="horizontal", command=t.xview)
        down.grid(row=0, column=2, sticky="ns")

        def seen(a, b):
            down.set(a, b)
            self._number()

        def seen_across(a, b):                          # (it's only there when a line is longer than the room for it)
            across.set(a, b)
            if float(a) <= 0 and float(b) >= 1:
                across.grid_remove()
            else:
                across.grid(row=1, column=0, columnspan=3, sticky="ew")
        t.configure(yscrollcommand=seen, xscrollcommand=seen_across)
        for kind, color in COLORS.items():
            t.tag_configure(kind, foreground=color)
        t.tag_configure("wrong", background=mix(bg, WARN, .22))
        t.tag_configure("pair", background=SURFACE_HI)
        t.tag_raise("sel")
        self.hint = tk.Label(f, bg=bg, fg=MUTED, font=F_SMALL, anchor="w", justify="left", height=2, wraplength=int(400 * s))
        self.hint.grid(row=1, column=0, sticky="ew", pady=(int(5 * s), 0))
        f.bind("<Configure>", lambda e: self.hint.config(wraplength=max(120, e.width - int(8 * s))))
        self.offer = Offer(self)
        t.bind("<<Modified>>", self._modified)
        t.bind("<KeyPress>", self._key)
        t.bind("<KeyRelease>", self._released)
        t.bind("<ButtonRelease-1>", lambda e: (self.offer.close(), self._say()), add="+")
        t.bind("<FocusOut>", lambda e: t.after(150, self.offer.close_unless_used), add="+")
        t.bind("<Configure>", lambda e: self._number(), add="+")
        t.bind("<Return>", self._return)
        t.bind("<Tab>", lambda e: self._tab(False))
        t.bind("<Shift-Tab>", lambda e: self._tab(True))
        t.bind("<BackSpace>", self._backspace)
        t.bind("<Escape>", lambda e: self.offer.key("Escape") and "break" or None)
        for action, do in (("script.comment", lambda: self._change_lines(lexer.commented)), ("script.offer", lambda: self.offer.look(True)),
                           ("note.greek", lambda: self.set_greek(not self.greek)), ("every.redo", lambda: self._undo("edit_redo")),
                           ("every.undo", lambda: self._undo("edit_undo")),
                           ("every.all", lambda: t.tag_add("sel", "1.0", "end-1c"))):
            keys.bind(t, action, lambda e, do=do: (do(), "break")[1])

    # ------------------------------------------------------------ the text
    @property
    def text(self) -> str:
        """What's written."""
        return self.t.get("1.0", "end-1c")

    def load(self, text: str, keep: bool = False):
        """Show a script. `keep` the cursor and what's in view where they were."""
        t = self.t
        at, top = t.index("insert"), t.yview()[0]
        self._loading = True
        self.offer.close()
        t.delete("1.0", "end")
        t.insert("1.0", text)
        t.edit_reset()
        t.edit_modified(False)
        self._loading = False
        self.wrong = 0
        self.colour()
        t.mark_set("insert", at if keep else "1.0")
        t.yview_moveto(top if keep else 0)
        self._say()

    def unsaid(self) -> bool:
        """Whether something was typed that on_change() hasn't been called for yet: Tk tells of it a little later."""
        return bool(self.t.edit_modified())

    def _modified(self, _=None):
        if self.t.edit_modified():
            self.t.edit_modified(False)
            if not self._loading:
                if self._job is None:
                    self._job = self.t.after_idle(self.colour)
                self.on_change()

    def _undo(self, which: str):
        try:
            getattr(self.t, which)()
            self.t.see("insert")
        except tk.TclError:                             # there's nothing to undo
            pass

    def colour(self):
        """Colour it."""
        self._job = None
        t, text = self.t, self.text
        for kind in COLORS:
            t.tag_remove(kind, "1.0", "end")
        if len(text) <= COLOUR_ALL:
            starts, at = [0], -1                        # (by line and letter: counting letters from the start is slow)
            while (at := text.find("\n", at + 1)) >= 0:
                starts.append(at + 1)
            line, places = 0, {}

            def place(i: int) -> str:
                nonlocal line
                while line + 1 < len(starts) and starts[line + 1] <= i:
                    line += 1
                before = text[starts[line]:i]           # (before Tk 9, what's outside the basic letters counts as two)
                return f"{line + 1}.{len(before) if tk.TkVersion >= 9 else len(before.encode('utf-16-le')) // 2}"
            for a, b, kind in lexer.tokens(text):
                if kind == "name":
                    name = text[a:b]
                    kind = "ours" if name in self.functions or name in ("show", "click", "input", "settings", "state") else ""
                if kind:
                    places.setdefault(kind, []).extend((place(a), place(b)))
            for kind, its in places.items():
                t.tag_add(kind, *its)
        self.show_wrong(self.wrong)
        self._number()

    def show_wrong(self, line: int):
        """Mark the line that has a mistake in it; 0 for none."""
        self.wrong = line
        self.t.tag_remove("wrong", "1.0", "end")
        if line:
            self.t.tag_add("wrong", f"{line}.0", f"{line + 1}.0")
            self.t.tag_lower("wrong")
        self._number()

    def go_to(self, line: int):
        """Put the cursor at the start of a line's words."""
        self.t.mark_set("insert", f"{line}.{len(lexer.indent(self.t.get(f'{line}.0', f'{line}.end')))}")
        self.t.see("insert")
        self.t.focus_set()
        self._say()

    def _number(self):
        """The numbers of the lines that can be seen."""
        c, t = self.numbers, self.t
        c.delete("all")
        last = int(t.index("end-1c").split(".")[0])
        wide = int((14 + 9 * max(2, len(str(last)))) * self.s)
        if int(c.cget("width")) != wide:
            c.config(width=wide)
        n = int(t.index("@0,0").split(".")[0])
        here = int(t.index("insert").split(".")[0])
        while n <= last:
            box = t.dlineinfo(f"{n}.0")
            if box is None:
                break
            color = WARN if n == self.wrong else TEXT_DIM if n == here else MUTED
            c.create_text(wide - int(8 * self.s), box[1] + box[4], text=str(n), anchor="se", font=(MONO_FAMILY, 9), fill=color)
            n += 1

    # ------------------------------------------------------------ hints
    def name_at(self) -> str:
        """The function that the cursor is at, or in the brackets of."""
        t = self.t
        line, col = t.get("insert linestart", "insert lineend"), len(t.get("insert linestart", "insert"))
        for a, b, kind in lexer.tokens(line):
            if kind == "name" and a <= col <= b and line[a:b] in self.functions:
                return line[a:b]
        deep, end = 0, col
        while end > 0:                                  # (back to the bracket that it's inside)
            end -= 1
            if line[end] in ")]}":
                deep += 1
            elif line[end] in "([{":
                deep -= 1
                if deep < 0:
                    m = re.search(r"([\w.]+)\s*$", line[:end])
                    if m is not None and m[1] in self.functions:
                        return m[1]
                    deep = 0
        return ""

    def _say(self):
        f = self.functions.get(self.name_at())
        says = f"{f.said}:  {f.about}" if f is not None else ""
        if self.hint.cget("text") != says:
            self.hint.config(text=says)
        self._number()

    # ------------------------------------------------------------ typing
    def replace(self, a: str, b: str, text: str):
        """Put a text in place of what's between two indices, as one step to undo."""
        t = self.t
        t.edit_separator()
        t.configure(autoseparators=False)
        t.delete(a, b)
        t.insert(a, text)
        t.configure(autoseparators=True)
        t.edit_separator()

    def set_greek(self, on: bool):
        """Have English letters typed as Greek, or not."""
        self.greek = on
        self.on_greek(on)

    def _key(self, e):
        if self.offer.is_open and self.offer.key(e.keysym):
            return "break"
        if not self.greek or not e.char or shortcut_held(e) or not e.char.isprintable():
            return None
        t = self.t
        if t.tag_ranges("sel"):
            t.delete("sel.first", "sel.last")
        line = t.get("insert linestart", "insert")
        inside = next((kind for a, b, kind in lexer.tokens(line) if b == len(line)), "")
        if inside not in ("string", "comment"):         # (the code itself is always in English letters)
            return None
        if e.char in "\"'":
            return None
        got = typed(line, e.char)
        if got is None:
            return None
        back, new = got
        if back:
            t.delete(f"insert-{back}c", "insert")
        t.insert("insert", new)
        t.see("insert")
        return "break"

    def _released(self, e):
        if e.keysym in ("Up", "Down", "Left", "Right", "Home", "End", "Prior", "Next"):
            if e.keysym in ("Left", "Right", "Home", "End") or not self.offer.is_open:
                self.offer.close()
            self._say()
            return
        if e.char and e.char.isprintable() and not shortcut_held(e):
            self._set_out()
            self.offer.look()
        elif e.keysym == "BackSpace" and self.offer.is_open:
            self.offer.look()
        self._say()

    def _set_out(self):
        """`end`, `else` and a closing bracket stand as far out as what began the block, once they're typed."""
        t = self.t
        line = t.get("insert linestart", "insert lineend")
        n = int(t.index("insert").split(".")[0])
        if line.strip() not in ("end", "else", "elseif", "until", "}", ")", "})", "end)") or n == 1:
            return
        above = next((x for x in reversed(t.get("1.0", f"{n}.0").rstrip("\n").split("\n")) if x.strip()), "")
        far = len(lexer.indent(above)) - (0 if lexer.next_indent(above) != lexer.indent(above) else len(lexer.STEP))
        now = len(lexer.indent(line))
        if now > max(0, far):
            t.delete(f"{n}.0", f"{n}.{now - max(0, far)}")

    def _return(self, e):
        if self.offer.is_open:
            self.offer.choose()
            return "break"
        t = self.t
        if t.tag_ranges("sel"):
            t.delete("sel.first", "sel.last")
        before, after = t.get("insert linestart", "insert"), t.get("insert", "insert lineend")
        far = lexer.next_indent(before)
        bare = lexer.bare(before)
        opens = re.search(r"\b(then|do|repeat)\s*$|\bfunction\b[^()]*\([^()]*\)\s*$", bare)
        t.edit_separator()
        if opens and not after.strip(" )}") and lexer.ends_needed(self.text) > 0:
            last = "until " if opens[1] == "repeat" else "end"
            rest = after.strip()
            missing = ")" * max(0, bare.count("(") - bare.count(")")) if not rest else ""
            t.delete("insert", "insert lineend")
            t.insert("insert", f"\n{far}\n{lexer.indent(before)}{last}{rest or missing}")
            t.mark_set("insert", "insert-1l lineend")
        else:
            t.insert("insert", "\n" + far)
        t.see("insert")
        self._say()
        return "break"

    def _backspace(self, e):
        t = self.t
        before = t.get("insert linestart", "insert")
        if t.tag_ranges("sel") or not before or before.strip() or len(before) < len(lexer.STEP):
            return None
        t.delete(f"insert-{len(before) % len(lexer.STEP) or len(lexer.STEP)}c", "insert")
        return "break"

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
        chosen = bool(t.tag_ranges("sel"))
        line, letter = t.index("insert").split(".")
        old = t.get(f"{a}.0", f"{b}.end").split("\n")
        new = change(old)
        if new == old:
            return
        self.replace(f"{a}.0", f"{b}.end", "\n".join(new))
        if chosen:
            t.tag_remove("sel", "1.0", "end")
            t.tag_add("sel", f"{a}.0", f"{b}.end")
        else:
            t.mark_set("insert", f"{line}.{max(0, int(letter) + len(new[0]) - len(old[0]))}")

    def _tab(self, out: bool):
        if self.offer.is_open:
            self.offer.choose()
            return "break"
        step = lexer.STEP
        if out or self.t.tag_ranges("sel"):
            self._change_lines(lambda lines: [(line[len(step):] if line.startswith(step) else line.lstrip(" ") if line[:1] == " " else line)
                                              if out else step + line if line.strip() else line for line in lines])
        else:
            self.t.insert("insert", step)
        return "break"

    def close(self):
        """It's not needed any more."""
        self.offer.close()


class Offer:
    """What the word that's being typed could be, under it."""

    def __init__(self, editor: ScriptEditor):
        self.editor, self.t = editor, editor.t
        self.f: tk.Frame | None = None
        self.list: RowList | None = None
        self.begun = ""

    @property
    def is_open(self) -> bool:
        """Whether anything is being offered."""
        return self.f is not None

    def _its(self, begun: str) -> list[tuple[str, str, str]]:
        """[(a name, what it's given, what it does)] that go on from what's begun."""
        of, dot, part = begun.rpartition(".")
        out = []
        if dot and of in PARTS:
            out = [(f"{of}.{x}", "", PARTS_SAY.get(x, "")) for x in PARTS[of].split() if x.startswith(part) and f"d.{x}" != f"{of}.{x}"
                   or f"{of}.{x}" == begun]
        its = self.editor.functions.values()
        low = begun.casefold()
        for f in its:
            if f.name.startswith("d.") and not begun.startswith("d."):
                continue
            if f.name.casefold().startswith(low):
                out.append((f.name, f.given, f.about))
        if not dot:
            out += [(x, "", "") for x in ("function", "local", "return", "ipairs", "input", "settings", "state", "elseif") if x.startswith(low)]
        return sorted(dict.fromkeys(out), key=lambda x: (x[0].count("."), x[0]))[:60]

    def look(self, asked: bool = False):
        """Offer what goes on from what's typed. By itself after a few letters, or whenever it's `asked` for."""
        t = self.t
        line = t.get("insert linestart", "insert")
        last = next(((a, b, kind) for a, b, kind in reversed(lexer.tokens(line)) if b == len(line)), None)
        begun = line[last[0]:] if last is not None and last[2] in ("name", "keyword") else ""
        m = re.search(r"([A-Za-z_]\w*)\.$", line)       # (a dot with nothing after it yet)
        if not begun and m is not None and (last is None or last[2] not in ("string", "comment")):
            begun = m[0]
        inside = last is not None and last[2] in ("string", "comment") or not asked and begun in lexer.KEYWORDS
        if inside or not asked and (len(begun) < 2 or begun in self.editor.functions and "." not in begun and
                                    len(self._its(begun)) < 2):
            self.close()
            return
        its = [x for x in self._its(begun) if x[0] != begun or x[1]]
        if not its or len(its) == 1 and its[0][0] == begun:
            self.close()
            return
        self.begun = begun
        self._show(its)

    def _show(self, its: list[tuple[str, str, str]]):
        s, t = self.editor.s, self.t
        if self.f is None:
            self.f = tk.Frame(self.editor.wrap, bg=PANEL, highlightthickness=1, highlightbackground=EDGE)
            self.list = RowList(self.f, s, 430, OFFERED, 25)
            self.list.pack(pady=round(3 * s))
            self.list.config(takefocus=0)
        self.list.show([Row(f"{name}({given})" if given or name in self.editor.functions else name, about,
                            column=190, do=lambda name=name: self._put(name)) for name, given, about in its])
        box = t.bbox(f"insert-{len(self.begun)}c") or t.bbox("insert") or (0, 0, 0, 20)
        self.f.update_idletasks()
        x, y = t.winfo_x() + box[0], t.winfo_y() + box[1] + box[3] + round(3 * s)
        wide, high, room = self.f.winfo_reqwidth(), self.f.winfo_reqheight(), self.editor.wrap
        if y + high > room.winfo_height() and box[1] > high:
            y = t.winfo_y() + box[1] - high - round(3 * s)
        self.f.place(x=max(0, min(x, room.winfo_width() - wide)), y=y)
        self.f.lift()

    def key(self, keysym: str) -> bool:
        """A key was pressed while it's open: whether that was for it."""
        if self.f is None:
            return False
        if keysym in ("Up", "Down"):
            self.list.step(1 if keysym == "Down" else -1)
            return True
        if keysym == "Escape":
            self.close()
            return True
        return False

    def choose(self):
        """Put in the one that's lit."""
        self.list.go()

    def _put(self, name: str):
        t, f = self.t, self.editor.functions.get(name)
        t.delete(f"insert-{len(self.begun)}c", "insert")
        after = t.get("insert")
        t.insert("insert", name + ("()" if f is not None and after != "(" else ""))
        if f is not None and after != "(" and f.given:
            t.mark_set("insert", "insert-1c")
        self.close()
        t.focus_set()
        self.editor._say()

    def close_unless_used(self):
        """The keyboard has gone elsewhere: into the list, or away."""
        if self.f is not None and self.t.focus_displayof() not in (self.t, self.list):
            self.close()

    def close(self):
        """Take it away."""
        if self.f is not None:
            self.f.destroy()
            self.f = self.list = None
