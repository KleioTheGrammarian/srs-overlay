"""Highlights and notes in the reader (texts/notes.py): what the text is painted with, what the right-click menu and the
shortcuts do about them, and the box under the text for writing one.

A word with a note on it is underlined too. Click it, and the note opens in the box, where it can be changed; it's saved
as you type."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox
from typing import TYPE_CHECKING

from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.texts import notes as its
from scriptorium.texts.notes import COLORS, Note
from scriptorium.texts.quotes import Excerpt, excerpt
from scriptorium.ui import keys
from scriptorium.ui.graph.send import add_send
from scriptorium.ui.note_parts import PAINT, STRONG, ColorDots, WritingBox, swatches
from scriptorium.ui.theme import F_SMALL, F_SMALL_BOLD, MUTED, SURFACE, TEXT, FitLabel, FlatButton, menu

if TYPE_CHECKING:
    from scriptorium.ui.reader import Reader


class NoteBox:
    """The box under the text (`frame`, which isn't in the window until open()), with one note in it."""

    def __init__(self, reader: Reader, notes: ReaderNotes, parent: tk.Misc, **where):
        self.reader, self.notes, self.where = reader, notes, where
        self.note: Note | None = None
        self._new = False                       # the highlight was only made to write on
        s = reader.s
        f = self.frame = tk.Frame(parent, bg=SURFACE, padx=int(16 * s), pady=int(8 * s))
        head = tk.Frame(f, bg=SURFACE)
        head.pack(fill="x")
        tk.Label(head, text="Note", bg=SURFACE, fg=MUTED, font=F_SMALL_BOLD).pack(side="left", padx=(0, int(8 * s)))
        FlatButton(head, "✕", self.close, kind="ghost", font=F_SMALL, padx=8, pady=2).pack(side="right")
        FlatButton(head, "Remove", self.remove, kind="ghost", font=F_SMALL, padx=8, pady=2).pack(side="right")
        self.dots = ColorDots(head, self.recolor)
        self.dots.pack(side="right", padx=int(10 * s))
        self.about = FitLabel(head, bg=SURFACE, fg=TEXT, font=(reader.family, 11), anchor="w")
        self.about.pack(side="left", fill="x", expand=True)
        self.writing = WritingBox(f, 3, self._keep)
        t = self.text = self.writing.text
        t.pack(fill="x", pady=(int(5 * s), 0))
        t.bind("<Escape>", lambda e: self.close())
        keys.bind(t, "every.done", lambda e: self.close())

    @property
    def is_open(self) -> bool:
        """Whether it's in the window."""
        return self.note is not None

    def open(self, note: Note, write: bool = False, new: bool = False):
        """Show a note in the box, ready to be written in if `write`. new: its highlight was made for it just now."""
        empty = None                            # the one before it, if nothing was written on it after all
        if self.note is None or self.note.id != note.id:
            self.save()
            empty = self.note if self._new and not self.writing.written else None
            self._new = new
            self.writing.put(note.text)
        self.note = note
        if empty is not None:
            self.notes.take_away(empty)
        self.dots.set(note.color)
        words = " ".join(note.quote.text.split())
        self.about.say(*(f"{words if n is None else words[:n].rstrip() + '…'}   {note.quote.cite}"
                         for n in (None, 120, 80, 50, 30, 15) if n is None or n < len(words)), "")
        self.frame.grid(**self.where)
        if write:
            self.text.focus_set()
            self.text.mark_set("insert", "end")

    def changed(self, note: Note):
        """The note in the box was changed somewhere else: show it as it is now."""
        self.note = None
        self.writing.put(note.text)
        self.open(note)

    def close(self):
        """Save what's typed and put the box away. A highlight that was only made to write on goes too if nothing was
        written."""
        note, new = self.note, self._new
        self.save()
        self.note, self._new = None, False
        self.frame.grid_remove()
        if str(self.text.tk.call("focus")) == str(self.text):
            self.reader.text.focus_set()
        if note is not None and new and not self.writing.written:
            self.notes.take_away(note)
        return "break"

    def forget(self):
        """Put the box away without saving: its note is gone."""
        self.writing.put("")
        self.note, self._new = None, False
        self.frame.grid_remove()

    def save(self):
        """Keep what's typed."""
        self.writing.save()

    def _keep(self, text: str):
        if self.note is not None:
            self.note = self.notes.all.change(self.note.id, text=text) or self.note
            self.notes.changed()

    def recolor(self, color: str):
        """Give the note's words another colour."""
        if self.note is not None:
            self.save()
            self._new = False                   # (you want the colour, whether or not you write)
            self.notes.recolor(self.note, color)

    def remove(self):
        """Take the highlight away, with the note, after asking if anything's written in it."""
        if self.note is not None:
            self.save()
            self.notes.remove(self.note)


class ReaderNotes:
    """One reader's highlights and notes: `mine` are those of its text."""

    def __init__(self, reader: Reader):
        self.reader, self.app = reader, reader.app
        self.all = reader.app.notes
        self.box: NoteBox | None = None
        self.reload()

    def make_box(self, parent, **where):
        """Make the box, which isn't shown until there's a note to show."""
        self.box = NoteBox(self.reader, self, parent, **where)
        top = self.reader.top
        for color in COLORS:
            keys.bind(top, f"reader.{color}", lambda e, c=color: self.highlight(c))
        keys.bind(top, "reader.note", lambda e: self.write())

    def reload(self):
        """Read the text's notes again. If they were placed in another copy of it than this, they're put in place."""
        r = self.reader
        self.mine = self.all.of(r.urn)
        if any(n.copy != (r.work.get("imported") or 0.0) for n in self.mine) and self.all.settle(r.lib):
            self.mine = self.all.of(r.urn)

    # ------------------------------------------------------------ painting
    def set_colors(self):
        """Give the text box a tag for each colour, and one for the line under a word with a note."""
        t = self.reader.text
        for color in COLORS:
            t.tag_configure(f"H{color}", background=PAINT[color])
            t.tag_configure(f"N{color}", underline=True)
            try:
                t.tag_configure(f"N{color}", underlinefg=STRONG[color])
            except tk.TclError:             # Tk older than 8.6.6
                pass

    def paint(self):
        """Paint the notes on the page that's showing."""
        r, t = self.reader, self.reader.text
        for color in COLORS:
            for tag in (f"H{color}", f"N{color}"):
                t.tag_remove(tag, "1.0", "end")
        shown = [n for n in its.topmost(self.mine) if not n.lost]
        for pos, i, letter, size in r.runs if shown else ():
            seq, of = r.passages[i][0], [None] * size           # which note each letter of it shows
            for note in reversed(shown):
                first, last = note.quote.start, note.quote.end
                a = max(0, first[1] - letter) if first[0] == seq else 0 if first[0] < seq else size
                b = min(size, last[1] - letter) if last[0] == seq else size if last[0] > seq else 0
                if a < b:
                    of[a:b] = [note] * (b - a)
            a = 0
            for b in range(1, size + 1):
                if b == size or of[b] is not of[a]:
                    if of[a] is not None:
                        where = f"1.0+{pos + a}c", f"1.0+{pos + b}c"
                        t.tag_add(f"H{of[a].color}", *where)
                        if of[a].text:
                            t.tag_add(f"N{of[a].color}", *where)
                    a = b

    def changed(self):
        """One was made, changed or removed: paint them again, here and on the Library page."""
        self.mine = self.all.of(self.reader.urn)
        self.paint()
        self.app.notes_changed(self.reader)

    def changed_elsewhere(self):
        """One was changed on the Library page."""
        self.mine = self.all.of(self.reader.urn)
        self.paint()
        if self.box.note is not None:
            note = next((n for n in self.mine if n.id == self.box.note.id), None)
            if note is None:
                self.box.forget()
            else:
                self.box.changed(note)

    def show(self, note: Note):
        """Turn to a note, and choose its first word. Your place in the text stays where it was, as with Reader.go_to."""
        r, (seq, start) = self.reader, note.quote.start
        if note.lost:
            r.go_to(min(seq, len(r.passages) - 1), 0)
            r.say(f"These words aren't in this copy of the text, so your note can't be shown: look near {note.quote.cite}.")
            return
        r.go_to(seq, next((s for s, e, *_ in r.passages[seq][4] if e > start), start))
        self.box.open(note)

    # ------------------------------------------------------------ which words
    def on(self, info: dict | None) -> Note | None:
        """The note on a word of the text, if there's one."""
        return its.at(self.mine, info["seq"], info["start"]) if info else None

    def _word(self, info: dict) -> Excerpt:
        """One word, as part of the text."""
        r, i = self.reader, info["pidx"]
        words = [(i, info["start"], info["end"], info["lemma"] or info["form"])]
        return excerpt(r.passages, r.sections, (i, info["start"]), (i, info["end"]), words)

    def _having(self, part: Excerpt) -> Note | None:
        """The note on just these words."""
        return next((n for n in self.mine if not n.lost and (n.quote.start, n.quote.end) == (part.start, part.end)), None)

    def _target(self) -> tuple[Excerpt | None, Note | None]:
        """What a shortcut is for: the selected words, or the word that's chosen or its highlight, with the note on it."""
        r = self.reader
        part = r.selection()
        if part is not None:
            return part, self._having(part)
        if r.sel is None:
            return None, None
        return self._word(r.sel), self.on(r.sel)

    # ------------------------------------------------------------ what's done with them
    def highlight(self, color: str, part: Excerpt | None = None, note: Note | None = None):
        """Highlight the selected words, or the chosen one; those that are highlighted already get the colour."""
        if part is None and note is None:
            part, note = self._target()
        if note is not None:
            self.recolor(note, color)
        elif part is not None:
            note = self._make(part, color)
            writes = keys.said("reader.note", "   ·   ", " writes a note on it")
            self.reader.say(f"Highlighted in {COLORS[note.color].lower()}{writes}"
                            "   ·   it's on the Library page too, under Highlights")
        else:
            self.reader.say("Drag over some of the text first, or click a word of it.")
        return "break"

    def write(self, part: Excerpt | None = None, note: Note | None = None):
        """Open the box to write a note on the selected words, or on the chosen one, or change the one it has."""
        if part is None and note is None:
            part, note = self._target()
        if note is None and part is None:
            self.reader.say("Drag over some of the text first, or click a word of it.")
            return "break"
        new = note is None
        self.box.open(note or self._make(part, self._last_color()), write=True, new=new)
        return "break"

    def _last_color(self) -> str:
        color = self.app.store.setting("note_color")
        return color if color in COLORS else its.FIRST

    def _make(self, part: Excerpt, color: str) -> Note:
        r = self.reader
        note = self.all.add({**r.work, "urn": r.urn}, r.passages, part, color)
        self.app.store.set_setting("note_color", color)
        r.text.tag_remove("sel", "1.0", "end")                  # (the colour can be seen)
        self.changed()
        return note

    def recolor(self, note: Note, color: str):
        """Give a note another colour."""
        new = self.all.change(note.id, color=color)
        self.app.store.set_setting("note_color", color)
        self.reader.text.tag_remove("sel", "1.0", "end")
        self.changed()
        if new is not None and self.box.note is not None and self.box.note.id == note.id:
            self.box.open(new)

    def remove(self, note: Note):
        """Take a highlight away. If there's something written on it, it asks first."""
        note = self.all.get(note.id) or note
        if note.text and not messagebox.askyesno("Remove note", "Remove this highlight and the note you wrote on it? It "
                                                 f"can't be brought back.\n\n{note.text[:200]}", parent=self.reader.top):
            return
        self.take_away(note)

    def take_away(self, note: Note):
        """The same, without asking."""
        if self.box.note is not None and self.box.note.id == note.id:
            self.box.forget()
        self.all.remove(note.id)
        self.changed()

    def follow(self, info: dict | None) -> bool:
        """Another word was chosen: show the note on it, if anything's written there, or put the box away. Whether the
        box has just come up."""
        note, was = self.on(info), self.box.is_open
        if note is not None and (note.text or was and self.box.note.id == note.id):
            self.box.open(note)
            return not was
        if was:
            self.box.close()
        return False

    def add_to_menu(self, m, part: Excerpt | None, info: dict | None):
        """What can be done with the selected words, or with the word that was clicked or the highlight it's in."""
        note = self._having(part) if part is not None else self.on(info)
        if part is None and note is None:
            if info is None:
                return
            part = self._word(info)
        sub = menu(m)
        for color, name in COLORS.items():
            sub.add_command(label=name, accelerator=keys.said(f"reader.{color}"),
                            image=swatches(self.app.root, self.reader.s)[color],
                            compound="left", command=lambda c=color: self.highlight(c, part, note))
        m.add_cascade(label="Highlight" if note is None else "Highlight in another colour", menu=sub)
        m.add_command(label="Change your note…" if note is not None and note.text else "Write a note…",
                      accelerator=keys.said("reader.note"), command=lambda: self.write(part, note))
        under = note or self.on(info)
        if under is not None:
            add_send(m, self.app, NODES["highlight"].of(under), self.reader.top)
            m.add_command(label="Remove highlight" if not under.text else "Remove highlight and note…",
                          command=lambda: self.remove(under))

    def about(self, info: dict) -> str:
        """The start of the note on a word, for the line at the bottom."""
        note = self.on(info)
        text = " ".join(note.text.split()) if note is not None else ""
        return f"your note: {text if len(text) <= 60 else text[:60].rstrip() + '…'}" if text else ""
