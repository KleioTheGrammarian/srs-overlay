"""The Library page's Highlights tab: every highlight and note you've made in the reader (texts/notes.py), by the text it's
in, with a search and filters, and the one chosen in full at the right, where it can be changed.

Notes stay in the order of their text, so this list isn't put in an order or in categories, as the others are."""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from scriptorium.lang.languages import LANG_NAMES, sort_key
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.texts.notes import COLORS, Note, narrow
from scriptorium.ui import keys
from scriptorium.ui.graph.send import add_send
from scriptorium.ui.library_shelf import panel_width
from scriptorium.ui.note_parts import PAINT, ColorDots, WritingBox, swatches
from scriptorium.ui.platform import bind_right_click
from scriptorium.ui.theme import (ACCENT_HI, BG, F_SMALL, F_SMALL_BOLD, F_UI, MUTED, SURFACE, TEXT, TEXT_DIM, WARN, Chip,
                                  FitLabel, FlatButton, Flow, entry, greek_family, menu, placeholder, typed, ui_semibold,
                                  wrap_inside)

if TYPE_CHECKING:
    from scriptorium.ui.library_page import LibraryPage

ANY_TEXT, ANY_COLOR = "Any text", "Any colour"
KINDS = {"All": None, "With a note": True, "Highlights only": False}
LINE_MAX = 200                  # letters of a note in its row


def made_on(note: Note) -> str:
    """The day a highlight was made: "13 Dec 2026"."""
    return f"{datetime.fromtimestamp(note.quote.created):%d %b %Y}".lstrip("0")


class NoteDetails:
    """The panel beside the list: the words that are highlighted, what you wrote, and what can be done with them."""

    def __init__(self, page: NotesTab, parent: tk.Frame):
        self.page, self.app = page, page.app
        self.note: Note | None = None
        s = self.s = page.s
        d = self.detail = tk.Frame(parent, bg=SURFACE, width=int(440 * s), padx=int(18 * s), pady=int(14 * s))
        d.grid(row=3, column=1, sticky="ns", padx=(int(14 * s), 0))
        d.grid_propagate(False)
        d.columnconfigure(0, weight=1)
        d.rowconfigure(3, weight=1)

        def label(row, **kw):
            lbl = tk.Label(d, bg=SURFACE, anchor="w", justify="left", wraplength=int(400 * s), **kw)
            lbl.grid(row=row, column=0, sticky="ew")
            return lbl

        self.title = label(0, fg=TEXT, font=ui_semibold(13))
        self.place = label(1, fg=ACCENT_HI, font=F_SMALL_BOLD)
        self.about = label(2, fg=TEXT_DIM, font=F_SMALL)
        family = greek_family(self.app.root)
        t = self.words = tk.Text(d, wrap="word", bg=SURFACE, fg=TEXT, relief="flat", bd=0, width=10, height=3,
                                 font=(family, 14), highlightthickness=0, spacing1=int(3 * s), spacing2=int(3 * s),
                                 cursor="arrow", insertwidth=0, state="disabled")
        t.grid(row=3, column=0, sticky="nsew", pady=(int(12 * s), int(8 * s)))
        for color in COLORS:
            t.tag_configure(color, background=PAINT[color])
        self.lost = label(4, fg=WARN, font=F_SMALL)
        head = self.head = tk.Frame(d, bg=SURFACE)
        head.grid(row=5, column=0, sticky="ew")
        tk.Label(head, text="Your note", bg=SURFACE, fg=MUTED, font=F_SMALL_BOLD).pack(side="left")
        self.dots = ColorDots(head, page.recolor)
        self.dots.pack(side="right")
        self.writing = WritingBox(d, 5, self._keep)
        self.writing.text.grid(row=6, column=0, sticky="ew", pady=(int(5 * s), 0))
        btns = self.buttons = Flow(d)
        btns.grid(row=7, column=0, sticky="ew", pady=(int(12 * s), 0))
        small = {"font": F_SMALL, "padx": int(10 * s), "pady": int(5 * s)}
        btns.show(FlatButton(btns, "Open in text", page.open_note, kind="primary", **small),
                  FlatButton(btns, "Copy", page.copy, **small),
                  FlatButton(btns, "Remove", page.remove, kind="ghost", **small))
        self._parts = (self.words, self.lost, self.head, self.writing.text, self.buttons)
        parent.bind("<Configure>", self._fit, add="+")
        self.show(None)

    def _fit(self, e):
        """Be narrower in a narrow window, to leave room for the list."""
        width = panel_width(e.width, self.s)
        if width != int(self.detail.cget("width")):
            self.detail.config(width=width)
            for lbl in (self.title, self.place, self.about, self.lost):
                lbl.config(wraplength=width - int(40 * self.s))

    def show(self, note: Note | None, urn: str = ""):
        """Show a note, or say how much there is in a text, or with neither, nothing."""
        if self.note is not None:
            self.writing.save()
        self.note = note
        for w in self._parts:
            w.grid() if note is not None else w.grid_remove()
        if note is None:
            its = [n for n in self.page.shown if n.urn == urn]
            self.title.config(text=its[0].quote.source if its else "")
            self.place.config(text=self.page.counted(its).upper() if its else "")
            self.about.config(text="Click the text to fold its notes, or to unfold them. Double-click a note to open the text "
                                   "there." if its else "")
            return
        self.title.config(text=note.quote.source)
        self.place.config(text=note.quote.cite)
        changed = f" · changed {datetime.fromtimestamp(note.changed):%d %b %Y}".replace(" 0", " ")
        self.about.config(text=f"Highlighted {made_on(note)}"
                          + (changed if note.changed - note.quote.created > 86400 else ""))
        t = self.words
        t.configure(state="normal")
        t.delete("1.0", "end")
        t.insert("1.0", note.quote.text, (note.color,))
        t.configure(state="disabled")
        self.dots.set(note.color)
        self.writing.put(note.text)
        if note.lost:
            self.lost.config(text="The copy of this text in your library doesn't have these words, so the note isn't shown "
                                  "there. It's kept, and looked for again whenever the text is read again.")
        else:
            self.lost.grid_remove()

    def _keep(self, text: str):
        if self.note is not None:
            self.note = self.page.keep(self.note, text) or self.note


class NotesTab:
    """Everything on the tab: the search and filters, the list (`tree`) and the note chosen (`details`). `shown` has
    the notes that pass the filters. In the list a text is a row, by its URN, with its notes under it, by their ids."""

    def __init__(self, page: LibraryPage, parent: tk.Frame):
        self.library, self.mgr, self.app = page, page.mgr, page.app
        s = self.s = page.s
        self.shown: list[Note] = []
        self.lang, self.urn = "all", ""
        self._texts: list[str] = [""]                   # the urn of each choice of the Text filter
        self._folded: set[str] = set()                  # the texts whose notes are folded away
        self._search_job = None
        f = self.frame = tk.Frame(parent, bg=BG)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(3, weight=1)

        bar = tk.Frame(f, bg=BG)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.sub = FitLabel(bar, bg=BG, fg=MUTED, font=F_UI)
        self.sub.pack(side="left")
        self.lang_bar = tk.Frame(bar, bg=BG)            # shown when there are notes in both languages' texts
        self.lang_chips = {}
        for key, name in (("all", "All"), *LANG_NAMES.items()):
            c = Chip(self.lang_bar, name, lambda k=key: self.set_lang(k), BG, font=F_SMALL_BOLD, padx=int(10 * s),
                     pady=int(3 * s))
            c.pack(side="left", padx=(0, 2))
            self.lang_chips[key] = c
        hint = tk.Label(f, bg=BG, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        keys.follow(hint, lambda: hint.config(text=(
            "To highlight something or write a note on it, open a text, click a word or drag over a passage, and right-click "
            "it" + keys.said("reader.yellow", "; or press ", " to have it yellow")
            + keys.said("reader.note", ", or ", " to write")
            + ". Notes stay on their words when a text is read again.")))
        hint.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 8))
        hint.bind("<Configure>", lambda e: hint.config(wraplength=max(200, e.width - 4)))
        self._build_filters()
        wrap = tk.Frame(f, bg=BG)
        wrap.grid(row=3, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self._build_list(wrap)
        self.empty = tk.Frame(wrap, bg=SURFACE, padx=int(24 * s), pady=int(20 * s))
        self.empty_title = tk.Label(self.empty, bg=SURFACE, fg=TEXT, font=ui_semibold(12))
        self.empty_title.pack(anchor="w")
        self.empty_lbl = tk.Label(self.empty, bg=SURFACE, fg=TEXT_DIM, font=F_UI, justify="left", wraplength=int(420 * s))
        wrap_inside(self.empty_lbl, wrap, int(420 * s), int(70 * s))
        self.empty_lbl.pack(anchor="w", pady=(4, 0))
        self.details = NoteDetails(self, f)

    def _build_filters(self):
        s = self.s
        bar = tk.Frame(self.frame, bg=BG)
        bar.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, int(10 * s)))
        self.search = entry(bar, width=24)
        self.search.grid(row=0, column=0, sticky="ew", ipady=5, ipadx=6)
        keys.search_hint(self.search)
        self.search.bind("<KeyRelease>", self._search_changed)
        self.search.bind("<Escape>", lambda e: (self.search.delete(0, "end"), self.refresh()))

        def choice(column, width, values, chosen):
            box = ttk.Combobox(bar, state="readonly", width=width, font=F_SMALL, values=values)
            box.set(values[0])
            box.grid(row=0, column=column, sticky="ew", padx=(int(8 * s), 0))
            box.bind("<<ComboboxSelected>>", lambda e: (box.selection_clear(), chosen(box.current())))
            return box

        self.text_box = choice(1, 20, [ANY_TEXT], self._text_chosen)
        self.color_box = choice(2, 12, [ANY_COLOR, *COLORS.values()], lambda i: self.refresh())
        self.kind_box = choice(3, 14, list(KINDS), lambda i: self.refresh())
        self.clear_btn = FlatButton(bar, "Clear", self.clear_filters, kind="ghost", font=F_SMALL, pady=4)
        self.clear_btn.grid(row=0, column=4, padx=(int(6 * s), 0))
        self.clear_btn.grid_remove()
        for column, weight in ((0, 3), (1, 2), (2, 1), (3, 1)):
            bar.columnconfigure(column, weight=weight)

    def _build_list(self, wrap: tk.Frame):
        s = self.s
        t = self.tree = ttk.Treeview(wrap, show="tree headings", columns=("words", "note", "made"), selectmode="browse")
        for column, name, width, stretch in (("#0", "Place", 170, False), ("words", "Highlighted", 190, True),
                                             ("note", "Your note", 190, True), ("made", "Made", 90, False)):
            t.heading(column, text=name, anchor="w")
            t.column(column, width=int(width * s), minwidth=int(min(width, 110) * s), stretch=stretch, anchor="w")
        t.tag_configure("text", foreground=TEXT, font=F_SMALL_BOLD)
        t.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        bar.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=bar.set)
        t.bind("<<TreeviewSelect>>", self._selected)
        t.bind("<Double-Button-1>", self._double_click)
        t.bind("<Return>", lambda e: self.open_note())
        keys.bind(t, "list.delete", lambda e: self.remove())
        t.bind("<<TreeviewOpen>>", lambda e: self._folded.discard(t.focus()))
        t.bind("<<TreeviewClose>>", lambda e: self._folded.add(t.focus()))
        t.bind("<Configure>", lambda e: t.configure(
            displaycolumns=("words", "note", "made")[:3 if e.width > 600 * s else 2]))
        bind_right_click(t, self._right_click)
        self.swatches = swatches(self.app.root, s)

    # ------------------------------------------------------------ search and filters
    def focus_search(self):
        """Put the cursor in the search box (Ctrl+F)."""
        self.search.focus_set()

    def _search_changed(self, _=None):
        if self._search_job:
            self.frame.after_cancel(self._search_job)
        self._search_job = self.frame.after(150, self.refresh)

    def narrowed(self) -> bool:
        """Whether there's a search, or a filter that leaves anything out."""
        return bool(typed(self.search) or self.lang != "all" or self.urn or self.color_box.current() > 0
                    or self.kind_box.current() > 0)

    def set_lang(self, lang: str):
        """Show the notes in one language's texts, or "all"."""
        self.lang = lang
        self.refresh()

    def _text_chosen(self, i: int):
        self.urn = self._texts[i] if i > 0 else ""
        self.refresh()

    def clear_filters(self):
        """Empty the search box, and put every filter back to showing everything."""
        if typed(self.search):
            self.search.delete(0, "end")
            self.search.event_generate("<FocusOut>")        # the hint comes back
        self.lang, self.urn = "all", ""
        for box in (self.color_box, self.kind_box):
            box.current(0)
        self.tree.focus_set()
        self.refresh()

    # ------------------------------------------------------------ the list
    def mine(self) -> list[Note]:
        """Every note in the languages you study, the latest first."""
        langs = self.app.store.languages()
        return [n for n in self.app.notes.all() if n.quote.lang in langs]

    @staticmethod
    def counted(notes: list[Note]) -> str:
        """How many highlights there are, and on how many of them something's written: "5 highlights, 2 with a note"."""
        n, written = len(notes), sum(bool(x.text) for x in notes)
        return f"{n} highlight{'s' if n != 1 else ''}" + (f", {written} with a note" if written else "")

    def refresh(self):
        """Show the notes that the search and the filters leave."""
        self._search_job = None
        self.details.writing.save()
        notes = self.mine()
        have = {n.quote.lang for n in notes}
        if self.lang not in have or len(have) < 2:
            self.lang = "all"
        if len(have) > 1:
            self.lang_bar.pack(side="left", padx=(16, 0))
        else:
            self.lang_bar.pack_forget()
        for k, c in self.lang_chips.items():
            c.set(k == self.lang)
        texts = {n.urn: n.quote.source for n in notes if self.lang in ("all", n.quote.lang)}
        if self.urn not in texts:
            self.urn = ""
        self._texts = ["", *sorted(texts, key=lambda u: sort_key(texts[u]))]
        self.text_box.config(values=[ANY_TEXT, *(texts[u] for u in self._texts[1:])])
        self.text_box.set(texts.get(self.urn, ANY_TEXT))
        color = ["", *COLORS][max(0, self.color_box.current())]
        self.shown = narrow(notes, typed(self.search), self.lang, self.urn, color, KINDS[self.kind_box.get()])
        if self.narrowed():
            self.sub.say(f"{len(self.shown)} of {self.counted(notes)}", f"{len(self.shown)} of {len(notes)}")
            self.clear_btn.grid()
        else:
            self.sub.say(self.counted(notes) if notes else "No notes yet")
            self.clear_btn.grid_remove()
        if self.shown:
            self.empty.place_forget()
        else:
            self.empty_title.config(text="No notes match." if notes else "No notes yet.")
            self.empty_lbl.config(text="Clear takes away the search and the filters." if notes else
                                  "Open a text from the Texts tab, click a word or drag over a passage, right-click it, and "
                                  "choose Highlight or Write a note.")
            self.empty.place(relx=0.5, rely=0.3, anchor="n")
        self._fill()

    def _fill(self):
        """Fill the list again: the texts, the one with the latest note first, and under each its notes in its order."""
        t = self.tree
        chosen, top = t.selection(), t.yview()[0]
        t.delete(*t.get_children())
        for note in self.shown:
            if not t.exists(note.urn):
                t.insert("", "end", iid=note.urn, text=note.quote.source, tags=("text",), open=note.urn not in self._folded)
        for note in sorted(self.shown, key=lambda n: (n.quote.start, n.id)):
            t.insert(note.urn, "end", iid=str(note.id), image=self.swatches[note.color], **self._row(note))
        for urn in t.get_children():
            t.set(urn, "words", self.counted([n for n in self.shown if n.urn == urn]))
        if chosen and t.exists(chosen[0]):
            t.selection_set(chosen[0])
            t.yview_moveto(top)
        else:
            self.details.show(None)

    @staticmethod
    def _row(note: Note) -> dict:
        where = f" {note.quote.cite}" + ("  (not found)" if note.lost else "")
        return {"text": where, "values": (note.quote.line[:LINE_MAX], " ".join(note.text.split())[:LINE_MAX], made_on(note))}

    def narrow_to(self, color: str = "", urn: str = ""):
        """List only the highlights of this colour, or in this text, or both."""
        self.color_box.current(["", *COLORS].index(color) if color in COLORS else 0)
        self.urn = urn
        self.refresh()

    def show_note(self, its_id: int):
        """Choose a note, and have it in view."""
        if self.tree.exists(str(its_id)):
            self.tree.selection_set(str(its_id))
            self.tree.see(str(its_id))

    def chosen(self) -> Note | None:
        """The note that's chosen in the list, or None if it's a text or nothing."""
        its = self.tree.selection()
        return next((n for n in self.shown if its and str(n.id) == its[0]), None)

    def _selected(self, _=None):
        its = self.tree.selection()
        note = self.chosen()
        self.details.show(self.app.notes.get(note.id) if note else None, its[0] if its and not note else "")

    def _double_click(self, e):
        if self.tree.identify_row(e.y) and self.chosen() is not None:
            self.open_note()
            return "break"

    def _right_click(self, e):
        row = self.tree.identify_row(e.y)
        if not row:
            return
        self.tree.selection_set(row)
        self.tree.update_idletasks()
        note = self.chosen()
        m = menu(self.mgr.top)
        if note is None:
            m.add_command(label="Open text", command=lambda: self._open_text(row))
        else:
            m.add_command(label="Open in text", command=self.open_note)
            sub = menu(m)
            for color, name in COLORS.items():
                sub.add_command(label=name, image=self.swatches[color], compound="left",
                                command=lambda c=color: self.recolor(c))
            m.add_cascade(label="Colour", menu=sub)
            m.add_command(label="Copy", command=self.copy)
            add_send(m, self.app, [
                ("This highlight", NODES["highlight"].of(note)),
                (f"All your {COLORS[note.color].lower()} highlights", NODES["highlights"].of(note.color)),
                ("All your highlights in this text", NODES["highlights"].of(urn=note.urn))], self.tree)
            m.add_separator()
            m.add_command(label="Remove…" if note.text else "Remove", command=self.remove)
        m.tk_popup(e.x_root, e.y_root)

    # ------------------------------------------------------------ actions
    def _changed(self, note: Note | None):
        """A note was changed here: show it in its row, and in its text if that's open."""
        if note is not None and self.tree.exists(str(note.id)):
            self.shown = [note if n.id == note.id else n for n in self.shown]
            self.tree.item(str(note.id), image=self.swatches[note.color], **self._row(note))
        self.app.notes_changed(self.library)

    def keep(self, note: Note, text: str) -> Note | None:
        """Keep what's typed in a note."""
        new = self.app.notes.change(note.id, text=text)
        self._changed(new)
        return new

    def recolor(self, color: str):
        """Give the chosen note another colour."""
        note = self.chosen()
        if note is not None:
            self.details.writing.save()
            new = self.app.notes.change(note.id, color=color)
            self._changed(new)
            self.details.show(new)

    def _in_library(self, urn: str, source: str) -> bool:
        """Whether a text is in the library; if it isn't any more, offer to import it again."""
        if self.app.library.work(urn) is not None:
            return True
        if messagebox.askyesno("Open in text", f"{source} isn't in your library any more, so the note can't be shown in its "
                               "place. Import the text again?", parent=self.mgr.top):
            self.library.open_import(urns=[urn])
        return False

    def _open_text(self, urn: str):
        if self._in_library(urn, self.tree.item(urn, "text")):
            self.app.open_reader(urn)

    def open_note(self):
        """Open the chosen note's text in the reader, at the note."""
        note = self.chosen()
        if note is not None and self._in_library(note.urn, note.quote.source):
            self.details.writing.save()
            self.app.open_reader(note.urn).notes.show(self.app.notes.get(note.id) or note)

    def copy(self):
        """Copy the chosen note: the words, where they're from, and what you wrote."""
        note = self.chosen()
        if note is not None:
            self.mgr.top.clipboard_clear()
            self.mgr.top.clipboard_append(note.quote.cited() + (f"\n\n{note.text}" if note.text else ""))

    def remove(self):
        """Take the chosen highlight away. If there's something written on it, it asks first."""
        note = self.chosen()
        if note is None:
            return
        self.details.writing.save()
        note = self.app.notes.get(note.id) or note
        if note.text and not messagebox.askyesno("Remove note", "Remove this highlight and the note you wrote on it? It "
                                                 f"can't be brought back.\n\n{note.text[:200]}", parent=self.mgr.top):
            return
        self.app.notes.remove(note.id)
        self.app.notes_changed(self.library)
        self.library.notes_changed()
