"""The questions of the Practice page's Forms tab, a class for each drill: what's asked, where it's answered, and what's right
once it has been (core/form_drill.py thinks them up and checks them). And the table of a word's forms that's shown beside
them.

A view is made with (the tab, the frame it goes in, the question). `ready()` says whether there's something to check;
`check()` marks what was answered, or with nothing answered shows what's right, and returns a Marked."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from typing import NamedTuple

from scriptorium.core.form_drill import (ALLOWED, GIVE, NAME, NEARLY, RIGHT, TABLE, TITLES, Question, Verdict, check, names_of,
                                         to_ask)
from scriptorium.forms.model import CASE, MOOD, Paradigm, Table, plain, say_all
from scriptorium.forms.words import here_only
from scriptorium.lang.languages import LANGUAGES
from scriptorium.texts import sentences
from scriptorium.ui.scroller import wrapped
from scriptorium.ui.theme import (ACCENT_HI, BG, F_SMALL, F_UI, GOLD, GOOD, MUTED, SURFACE, TEXT, TEXT_DIM, WARN, Chip, Flow,
                                  entry, ui_font, ui_semibold)

MOST_LINES = 5          # of the sentence a form is from


class Marked(NamedTuple):
    """What an answer came to: whether it was right, a line about it, and what's worth saying under that."""
    right: bool
    heading: str
    said: tuple[str, ...] = ()


def rows_of(p: Paradigm, table: Table) -> list[tuple[str, tuple[str | None, ...]]]:
    """A table's rows, without a vocative that's like the nominative."""
    first = next((cells for _, cells in table.rows if (cells[0] or " " * 9)[CASE] == "n"), ())
    return [(name, cells) for name, cells in table.rows if not first or (cells[0] or " " * 9)[CASE] != "v" or
            [p.form(t or "") for t in cells] != [p.form(t or "") for t in first]]


def in_a_table(forms: tuple[str, ...]) -> str:
    """A word's forms for one place in a table: "υἱοῖς, υἱέσι(ν)", with the ν that some can have at the end in brackets."""
    its = [f + "(ν)" if f + "ν" in forms else f for f in forms if not (f[-1:] == "ν" and f[:-1] in forms)]
    return ", ".join(dict.fromkeys(its)) or "—"


class FormTable(tk.Frame):
    """A table of a word's forms. What's in `lit` stands out. Its letters are smaller where a form wouldn't fit."""

    def __init__(self, parent, p: Paradigm, table: Table, family: str, lit=(), size: int = 12, bg: str = SURFACE):
        super().__init__(parent, bg=bg)
        self.size, self.cells = size, []
        self.fonts = {lit: tkfont.Font(root=parent, family=family, size=size, weight="bold" if lit else "normal")
                      for lit in (False, True)}
        for k, head in enumerate(table.head):
            tk.Label(self, text=head, bg=bg, fg=MUTED, font=F_SMALL, anchor="w").grid(
                row=0, column=k + 1, sticky="ew", padx=(10, 0))
            self.columnconfigure(k + 1, weight=1)
        for r, (name, cells) in enumerate(rows_of(p, table), 1):
            tk.Label(self, text=name, bg=bg, fg=MUTED, font=F_SMALL, anchor="w").grid(row=r, column=0, sticky="w")
            for k, tag in enumerate(cells):
                forms = p.forms.get(tag or "", ())
                lbl = tk.Label(self, text=in_a_table(forms), bg=bg, fg=GOLD if tag in lit else TEXT if forms else MUTED,
                               font=self.fonts[tag in lit], anchor="w", justify="left")
                lbl.grid(row=r, column=k + 1, sticky="ew", padx=(10, 0), pady=1)
                self.cells.append((lbl, k, tag in lit))
        self.bind("<Configure>", lambda e: self._fit(e.width))

    def _fit(self, width: int):
        """The largest letters in which every word fits in its column."""
        for size in range(self.size, 8, -1):
            for font in self.fonts.values():
                font.config(size=size)
            widest: dict[int, int] = {}
            for lbl, k, lit in self.cells:
                widest[k] = max(widest.get(k, 0), *(self.fonts[lit].measure(w + " ") for w in lbl.cget("text").split() or [""]))
            names = max((w.winfo_reqwidth() for w in self.grid_slaves(column=0)), default=0)
            if names + sum(w + 10 for w in widest.values()) <= width:
                break
        spare = max(0, width - names - sum(w + 10 for w in widest.values())) // max(1, len(widest))
        for lbl, k, _ in self.cells:
            lbl.config(wraplength=widest[k] + spare)


class NameView:
    """What is this form? A row of things to choose from for each thing that says it; a verb's mood comes first, as the
    others depend on it."""

    def __init__(self, page, parent: tk.Frame, q: Question):
        self.page, self.q, self.parent = page, q, parent
        s = self.s = page.s
        self.answer: dict[int, str] = {}
        self.marked = False
        self.quote, self.where = None, None             # the sentence it's from, and where it is there
        self.here: list[str] = []                       # how the text's own parse has it, when that says more
        page.line(parent, q.form, (page.family, 26))
        page.about(parent, q.paradigm.lemma, "from ")
        if q.found and q.listed:
            self._sentence(parent)
        self.rows = tk.Frame(parent, bg=BG)
        self.rows.pack(fill="x", pady=(int(12 * s), 0))
        self.rows.columnconfigure(1, weight=1)
        self.chips: dict[int, dict[str, Chip]] = {}
        self._show_rows()

    def _sentence(self, parent: tk.Frame):
        """The sentence it's from, with the form lit up."""
        quote = sentences.as_quote(self.q.found, self.page.app.library)
        if quote is None:
            return
        self.quote = quote
        self.where = place = sentences.form_in(self.q.found, quote, self.page.app.vocab, self.q.listed)
        its = here_only(self.q.can_be, place.feats if place else "")
        both = self.q.paradigm.either_voice
        if its and say_all(its, both) != say_all(self.q.can_be, both):
            self.here = say_all(its, both)
        gap = int(3 * self.s)
        font = tkfont.Font(root=self.page.app.root, font=(self.page.family, 14))
        room = tk.Frame(parent, bg=BG, height=font.metrics("linespace"))       # (a Text counts its height in lines without gaps)
        room.pack_propagate(False)
        t = tk.Text(room, wrap="word", bg=BG, fg=TEXT_DIM, relief="flat", bd=0, width=10, height=1, padx=0, pady=0, font=font,
                    spacing2=gap, spacing3=gap, cursor="arrow", highlightthickness=0, insertwidth=0)
        t.insert("1.0", quote.text if quote.verse else quote.text.replace("\n", " "))
        t.tag_configure("form", foreground=GOLD, underline=True)
        if place:
            t.tag_add("form", f"1.0+{place.start}c", f"1.0+{place.end}c")
        t.config(state="disabled")

        def fit(_=None):
            n = t.count("1.0", "end", "displaylines")
            lines = max(1, min(MOST_LINES, (n[0] if isinstance(n, tuple) else n) or 1))
            high = lines * (font.metrics("linespace") + gap)
            if high != int(room.cget("height")):
                room.config(height=high)
            if place:
                t.see(f"1.0+{place.start}c")
        t.bind("<Configure>", fit)
        t.pack(fill="both", expand=True)
        room.pack(fill="x", pady=(int(10 * self.s), 0))
        wrapped(parent, f"{quote.source} {quote.cite}".rstrip(), fg=ACCENT_HI, font=F_SMALL).pack(fill="x", pady=(2, 0))

    def _show_rows(self):
        for w in self.rows.winfo_children():
            w.destroy()
        self.chips, s = {}, self.s
        for r, row in enumerate(self.q.rows(self.answer.get(MOOD, ""))):
            tk.Label(self.rows, text=TITLES[row.slot], bg=BG, fg=MUTED, font=F_SMALL, anchor="w").grid(
                row=r, column=0, sticky="nw", padx=(0, int(12 * s)), pady=int(7 * s))
            flow = Flow(self.rows, gap=int(4 * s))
            flow.grid(row=r, column=1, sticky="ew", pady=int(2 * s))
            its = self.chips[row.slot] = {x: Chip(flow, name.capitalize(), lambda k=row.slot, x=x: self.choose(k, x), SURFACE,
                                                  font=F_UI, padx=int(10 * s), pady=int(4 * s)) for x, name in names_of(row)}
            for x, chip in its.items():
                chip.set(self.answer.get(row.slot) == x)
            flow.show(*its.values())

    def choose(self, slot: int, letter: str):
        """Choose one thing the form is."""
        if self.marked:
            return
        before = self.answer.get(MOOD)
        self.answer[slot] = letter
        if slot == MOOD and letter != before:           # what's to be chosen depends on it: keep what still can be
            rows = {r.slot: r.letters for r in self.q.rows(letter)}
            self.answer = {k: x for k, x in self.answer.items() if x in rows.get(k, "")}
            self._show_rows()
        for x, chip in self.chips[slot].items():
            chip.set(x == letter)
        self.page.answer_changed()

    def ready(self) -> bool:
        """Whether something has been chosen in every row."""
        return all(k in self.answer for k in self.chips) and (MOOD not in self.chips or len(self.chips) > 1)

    def focus(self):
        """Take the keyboard: only Return means anything here."""
        self.page.frame.focus_set()

    def check(self) -> Marked:
        """Mark what was chosen: the reading that's nearest to it is what's right."""
        q, answered = self.q, self.ready()
        right = answered and q.named(self.answer)
        its = q.nearest(self.answer)
        if MOOD in self.chips and self.answer.get(MOOD) != its[MOOD]:       # (its rows are those of what it is)
            chosen, self.answer = self.answer, {MOOD: its[MOOD]}
            self._show_rows()
            self.answer = chosen
        self.marked = True
        for slot, chips in self.chips.items():
            row = next(iter(chips.values())).master
            for x, chip in chips.items():
                chip.set(False)
                name = chip.cget("text")
                if x == its[slot]:
                    chip.config(text=f"✓ {name}", fg=GOOD, cursor="arrow")
                elif x == self.answer.get(slot):
                    chip.config(text=f"✗ {name}", fg=WARN, cursor="arrow")
                else:
                    chip.config(cursor="arrow")
                chip.on = True                          # (it doesn't light up under the mouse any more)
            row.show(*chips.values())                   # (the marked ones are wider now)
        said = q.said()
        more = [("It can be:" if len(said) > 1 else "It's the") + ("" if len(said) > 1 else f" {said[0]}.")]
        more += [f"•  {x}" for x in said] if len(said) > 1 else []
        if self.here and len(said) > 1:
            more.append(f"Here it's read as the {' or the '.join(self.here)}.")
        if right and not any(its in plain(t, q.paradigm.either_voice) for t in q.can_be):
            more.insert(0, "It can be read that way too.")
        return Marked(right, "That's right." if right else "Not quite." if answered else "Now you know.", tuple(more))

    def tables(self) -> tuple[Table | None, set[str]]:
        """The table with the form in it, and where it is there."""
        near = self.q.nearest(self.answer)
        its = sorted(self.q.can_be, key=lambda t: (near not in plain(t, self.q.paradigm.either_voice), t))
        return next((t for x in its for t in self.q.paradigm.tables() if x in t.tags()), None), set(its)


class Typing:
    """What the two drills with something to type have in common."""

    def __init__(self, page, q: Question):
        self.page, self.q, self.marked = page, q, False

    def box(self, parent, width: int) -> tk.Entry:
        """A box to type a form in."""
        b = entry(parent, width=width)
        b.config(font=(self.page.family, 14), disabledbackground=SURFACE, disabledforeground=TEXT)
        b.bind("<KeyRelease>", lambda e: self.page.answer_changed(), add="+")
        return b

    def hint(self) -> str:
        """How to type here."""
        if LANGUAGES[self.q.paradigm.lang].beta_code:
            accents = "accents and breathings count" if self.page.accents() else "accents needn't be right"
            return f"Type Greek, or Beta Code (lu/w for λύω): {accents}."
        return "You needn't mark the long vowels."

    def try_it(self, tag: str, typed: str) -> Verdict:
        """Check one form."""
        return check(self.page.app.forms, self.q.paradigm, tag, typed, self.page.accents())


class GiveView(Typing):
    """Give this form of the word: a box to type it in."""

    def __init__(self, page, parent: tk.Frame, q: Question):
        super().__init__(page, q)
        s = page.s
        page.line(parent, q.paradigm.lemma, (page.family, 26))
        page.about(parent)
        page.line(parent, "Give the " + q.wanted() + ".", ui_font(13), gap=14)
        self.typed = self.box(parent, 26)
        self.typed.pack(anchor="w", ipady=int(4 * s), ipadx=int(6 * s), pady=(int(8 * s), 0))
        self.typed.bind("<Return>", lambda e: (page.enter(), "break")[1])
        page.line(parent, self.hint(), F_SMALL, MUTED, gap=6)

    def ready(self) -> bool:
        """Whether something has been typed."""
        return bool(self.typed.get().strip())

    def focus(self):
        """Go to the box."""
        self.typed.focus_set()

    def check(self) -> Marked:
        """Check what was typed."""
        v, q = self.try_it(self.q.tag, self.typed.get()), self.q
        self.marked = True
        self.typed.config(state="readonly", readonlybackground=SURFACE, fg=GOOD if v.how == RIGHT else WARN)
        both = q.paradigm.forms[q.tag]
        its = f"The {q.wanted()} is {both[0]}" + (f", or {' or '.join(both[1:])}." if len(both) > 1 else ".")
        heading = v.said or "Now you know."
        return Marked(v.how != "wrong", heading, (its,))

    def tables(self) -> tuple[Table | None, set[str]]:
        """The table with the form in it, and where it is there."""
        return next((t for t in self.q.paradigm.tables() if self.q.tag in t.tags()), None), {self.q.tag}


class TableView(Typing):
    """Fill in a table: a box for each form that's asked for. Return goes to the next box, and from the last, checks."""

    def __init__(self, page, parent: tk.Frame, q: Question):
        super().__init__(page, q)
        s, p = page.s, q.paradigm
        page.line(parent, p.lemma, (page.family, 22))
        page.about(parent)
        page.line(parent, q.table.title, ui_semibold(12), gap=12)
        grid = tk.Frame(parent, bg=BG)
        grid.pack(anchor="w", fill="x", pady=(int(4 * s), 0))
        asked = set(to_ask(p, q.table))
        self.cells: dict[str, tuple[tk.Frame, tk.Entry]] = {}
        for k, head in enumerate(q.table.head):
            tk.Label(grid, text=head, bg=BG, fg=MUTED, font=F_SMALL, anchor="w").grid(row=0, column=k + 1, sticky="w",
                                                                                     padx=(int(10 * s), 0))
            grid.columnconfigure(k + 1, weight=1, uniform="form")
        rows = [r for r in rows_of(p, q.table) if any(t in asked for t in r[1])]
        for r, (name, cells) in enumerate(rows, 1):
            tk.Label(grid, text=name, bg=BG, fg=MUTED, font=F_SMALL, anchor="w").grid(row=r, column=0, sticky="nw",
                                                                                     pady=int(8 * s))
            for k, tag in enumerate(cells):
                cell = tk.Frame(grid, bg=BG)
                cell.grid(row=r, column=k + 1, sticky="new", padx=(int(10 * s), 0), pady=int(3 * s))
                if tag in asked:
                    b = self.box(cell, 12)
                    b.pack(fill="x", ipady=int(2 * s), ipadx=int(4 * s))
                    b.bind("<Return>", self._return)
                    self.cells[tag] = cell, b
                else:                                   # what isn't sure is shown
                    tk.Label(cell, text=p.form(tag or "") or "—", bg=BG, fg=MUTED, font=(page.family, 14), anchor="w").pack(
                        fill="x", ipady=int(2 * s))
        page.line(parent, self.hint(), F_SMALL, MUTED, gap=6)

    def _return(self, e) -> str:
        boxes = [b for _, b in self.cells.values()]
        later = [b for b in boxes[boxes.index(e.widget) + 1:] if not b.get().strip()]
        if later and not self.marked:
            later[0].focus_set()
        else:
            self.page.enter()
        return "break"

    def ready(self) -> bool:
        """Whether anything has been typed."""
        return any(b.get().strip() for _, b in self.cells.values())

    def focus(self):
        """Go to the first box."""
        next(b for _, b in self.cells.values()).focus_set()

    def check(self) -> Marked:
        """Check every box. What's right is put under one that isn't, and what's usual under one that's only allowed."""
        verdicts = {}
        for tag, (cell, b) in self.cells.items():
            v = verdicts[tag] = self.try_it(tag, b.get())
            b.config(state="readonly", readonlybackground=SURFACE, fg=GOOD if v.how == RIGHT else WARN)
            if v.how != RIGHT or v.said == ALLOWED:
                form = self.q.paradigm.form(tag)
                tk.Label(cell, text=form, bg=BG, fg=GOOD, font=self._fitting(form, b.winfo_width()), anchor="w").pack(fill="x")
        self.marked = True
        n, wrong = len(verdicts), sum(v.how not in (RIGHT, NEARLY) for v in verdicts.values())
        near = sum(v.how == NEARLY for v in verdicts.values())
        heading = "That's all of it." if not wrong else f"{n - wrong} of {n} right."
        said = [f"{'One has' if near == 1 else f'{near} have'} an accent or a breathing wrong."] if near else []
        if not any(b.get().strip() for _, b in self.cells.values()):
            heading = "Now you know."
        return Marked(not wrong, heading, tuple(said))

    def _fitting(self, form: str, width: int) -> tuple:
        """The largest font in which a form isn't cut off by its column."""
        fonts = [(self.page.family, size, "bold") for size in (14, 13, 12, 11, 10)]
        return next((f for f in fonts if tkfont.Font(font=f).measure(form) < width - 4), fonts[-1])

    def tables(self) -> tuple[Table | None, set[str]]:
        """None: it's there already."""
        return None, set()


VIEWS = {NAME: NameView, GIVE: GiveView, TABLE: TableView}
