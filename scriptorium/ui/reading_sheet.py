"""Reading sheet… in the reader: what goes on the sheet (texts/reading_sheet.py). It opens in the browser, to print."""
from __future__ import annotations

import os
import re
import tempfile
import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from scriptorium.core.vocab import KNOWN_FROM
from scriptorium.texts import quote_export
from scriptorium.texts.passages import cite_at
from scriptorium.texts.reading_sheet import SPACES, Row, Sheet, as_html
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.platform import CTRL, system
from scriptorium.ui.text_words import TextWords
from scriptorium.ui.theme import BG, F_LABEL, F_SMALL, MUTED, TEXT_DIM, FlatButton

if TYPE_CHECKING:
    from scriptorium.ui.reader import Reader

Span = tuple[int, int, int]                     # (a passage, the first letter of it, the one after the last)
WHICH = {"new": "Those that aren't in your cards", "unknown": "Those too, and those you're still learning",
         "all": "Every word"}


def page_spans(reader: Reader) -> list[Span]:
    """What's showing: the page, or the line or section of it that's shown alone."""
    if reader.alone:
        return list(reader.alone)
    return [(i, 0, len(reader.passages[i][3])) for i in range(*reader.pages[reader.page])]


def selected_spans(reader: Reader, part) -> list[Span]:
    """What's selected (an Excerpt)."""
    (i, a), (j, b) = part.start, part.end
    return [(k, a if k == i else 0, b if k == j else len(reader.passages[k][3])) for k in range(i, j + 1)]


class Words:
    """The words of part of a text, and which of them are to be listed."""

    def __init__(self, reader: Reader, spans: list[Span]):
        self.reader, self.spans = reader, spans
        self.infos: list[list[dict]] = []           # the words of each passage
        for i, a, b in spans:
            text, toks = reader.passages[i][3], reader.passages[i][4]
            self.infos.append([reader.token_info(i, s, e, lid, mid, text) for s, e, lid, mid in toks if a <= s and e <= b])

    @staticmethod
    def wanted(info: dict, which: str) -> bool:
        """Whether a word is to be listed (WHICH)."""
        if not info["unit"]:
            return False
        return which == "all" or info["level"] < (1 if which == "new" else KNOWN_FROM)

    def count(self, which: str) -> int:
        """How many different words would be listed."""
        return len({info["unit"] for infos in self.infos for info in infos if self.wanted(info, which)})

    def rows(self, which: str, with_names: bool) -> tuple[list[Row], list[tuple[str, str]]]:
        """The text for the sheet, and the list of its words."""
        r, rows = self.reader, []
        words: list[tuple[str, str]] = []
        number: dict[str, int] = {}                 # each word's number in it, by its unit; 0 for a name nothing's known of
        for (i, a, b), infos in zip(self.spans, self.infos):
            seq, cite, kind, text, _ = r.passages[i]
            marks = r.sections.get(seq, []) if kind == "p" else []
            row = Row(kind, cite.rsplit(".", 1)[-1] if kind == "l" else cite_at(cite, marks, a) if kind == "p" else "", [])
            rows.append(row)
            stops = [(at, cite_at(cite, marks, at)) for at, _ in marks if a < at < b]       # a section starts a new row
            at = a
            for info in infos:
                while stops and stops[0][0] <= info["start"]:
                    stop, place = stops.pop(0)
                    stop = max(at, stop)
                    row.parts.append((text[at:stop].rstrip(), 0))
                    row = Row("p", place, [])
                    rows.append(row)
                    at = stop
                key = info["unit"] if self.wanted(info, which) else ""
                if with_names and info["kind"] == "name":
                    key = f"name {info['key'] or info['form_key']}"
                if key and key not in number:
                    said = self._entry(info)
                    number[key] = len(words) + 1 if said else 0
                    words += [said] if said else []
                if key and number[key]:
                    row.parts.append((text[at:info["end"]], number[key]))
                    at = info["end"]
            row.parts.append((text[at:b], 0))
        return [row for row in rows if any(piece.strip() for piece, _ in row.parts)], words

    def _entry(self, info: dict) -> tuple[str, str] | None:
        """A word as it's listed, and what it means, or who somebody is."""
        r = self.reader
        if info["kind"] == "name":
            said = r.about_name(info)
            return (info["lemma"] or info["form"], said) if said else None
        return r.vocab.card_text(info["unit"], info["lemma"], info["pos"], info["form"], info["feats"])


def sheet_of(app, parts: list, which: str) -> Sheet:
    """A sheet of some parts of texts (notebook/nodes/base.py: Part), with the words that are asked for (WHICH), and the rest
    as it was chosen last. A word that comes in several of them is listed once."""
    app.vocab.refresh()
    store, rows, words, sources = app.store, [], [], []
    texts: dict[str, TextWords] = {}
    numbers: dict[tuple[str, str], int] = {}
    for part in parts:
        its = texts.get(part.urn) or texts.setdefault(part.urn, TextWords(app, part.urn))
        place = {p[0]: k for k, p in enumerate(its.passages)}
        spans = []
        for k in range(part.first[0], part.last[0] + 1):
            i = place.get(part.passages[k][0])
            if i is not None:
                spans.append((i, part.first[1] if k == part.first[0] else 0,
                              part.last[1] if k == part.last[0] else len(its.passages[i][3])))
        mine, listed = Words(its, spans).rows(which, store.setting("sheet_names") == "1")
        number, new = {0: 0}, {}
        for n, word in enumerate(listed, 1):
            if word not in numbers:                     # (it wasn't in a part before this one)
                words.append(word)
                new.setdefault(word, len(words))
            number[n] = numbers.get(word) or len(words)
        numbers |= new
        if len(parts) > 1:
            rows.append(Row("h", "", [(f"{part.quote.source} {part.quote.cite}", 0)]))
        rows += [Row(r.kind, r.place, [(text, number[n]) for text, n in r.parts]) for r in mine]
        edition = its.work.get("edition") or ""
        if edition:
            sources.append(quote_export.described(quote_export.source(part.urn, its.work, edition)))
    first = parts[0].quote
    return Sheet(texts[parts[0].urn].lang, first.source if len(parts) == 1 else "Reading sheet",
                 first.cite if len(parts) == 1 else "",
                 rows, words, " ".join(dict.fromkeys(sources)), store.setting("sheet_space"),
                 store.setting("sheet_at_end") == "1")


def open_sheet(sheet: Sheet):
    """Open a sheet in the browser. OSError if its file can't be written."""
    name = re.sub(r"[^\w .,–-]", "", f"{sheet.title} {sheet.place}").strip() or "Reading sheet"
    folder = os.path.join(tempfile.gettempdir(), "Scriptorium sheets")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{name[:100]}.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(as_html(sheet))
    system.open_path(path)


class SheetDialog:
    """What to put on it. What's chosen is remembered, but for which part of the text."""

    def __init__(self, reader: Reader):
        self.reader, self.app = reader, reader.app
        store, s, parent = self.app.store, self.app.scale, reader.top
        part = reader.selection()
        self.choices: dict[str, tuple[str, str, list[Span]]] = {}       # {key: (what it says, its place, its passages)}
        if part is not None:
            self.choices["selection"] = f"What's selected ({part.cite})", part.cite, selected_spans(reader, part)
        place = reader.line_box.cite() if reader.alone else reader.labels[reader.page]
        self.choices["page"] = f"{'What’s showing' if reader.alone else 'This page'} ({place})", place, page_spans(reader)
        self.words: dict[str, Words] = {}

        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(24 * s), pady=int(20 * s))
        top.title("Reading sheet")
        top.transient(parent)
        top.resizable(False, False)
        tk.Label(top, text="A page to print: the text with room to write between its lines, and below it the words you "
                 "choose, with their meanings.", bg=BG, fg=TEXT_DIM, font=F_SMALL, justify="left",
                 wraplength=int(380 * s)).pack(anchor="w", pady=(0, int(10 * s)))
        self.what = tk.StringVar(top, next(iter(self.choices)))
        self.which = tk.StringVar(top, store.setting("sheet_words"))
        self.names = tk.IntVar(top, int(store.setting("sheet_names") == "1"))
        self.space = tk.StringVar(top, store.setting("sheet_space"))
        self.at_end = tk.StringVar(top, store.setting("sheet_at_end"))
        if len(self.choices) > 1:
            self._heading("What", 0)
            for key, (said, _, _) in self.choices.items():
                self._radio(top, said, self.what, key, self._count)
        self._heading("Words to list")
        self.counts = {key: self._radio(top, said, self.which, key) for key, said in WHICH.items()}
        ttk.Checkbutton(top, text="Say who the people are, and what the places", variable=self.names,
                        style="TCheckbutton").pack(anchor="w", pady=(int(8 * s), 0))
        self._heading("Room between the lines")
        row = tk.Frame(top, bg=BG)
        row.pack(anchor="w")
        for key, (said, _) in SPACES.items():
            self._radio(row, said, self.space, key).pack_configure(side="left", padx=(0, int(16 * s)))
        self._heading("The list goes")
        for key, said in (("0", "Below each part of the text"), ("1", "All of it at the end")):
            self._radio(top, said, self.at_end, key)
        bar = tk.Frame(top, bg=BG)
        bar.pack(fill="x", pady=(int(18 * s), 0))
        FlatButton(bar, "Open in the browser", self.make, kind="primary").pack(side="right")
        FlatButton(bar, "Cancel", top.destroy, kind="ghost").pack(side="right", padx=(0, int(8 * s)))
        top.bind("<Return>", lambda e: self.make())
        top.bind("<Escape>", lambda e: top.destroy())
        self._count()
        top.update_idletasks()
        place_center(top, top.winfo_reqwidth(), top.winfo_reqheight(), parent)
        style_window(top)
        bring_forward(top)

    def _heading(self, text: str, above: int = 12):
        s = self.app.scale
        tk.Label(self.top, text=text, bg=BG, fg=MUTED, font=F_LABEL).pack(anchor="w", pady=(int(above * s), int(4 * s)))

    def _radio(self, parent, text: str, variable: tk.StringVar, value: str, command=None) -> ttk.Radiobutton:
        more = {"command": command} if command else {}
        b = ttk.Radiobutton(parent, text=text, variable=variable, value=value, style="TCheckbutton", **more)
        b.pack(anchor="w", pady=int(3 * self.app.scale))
        return b

    def _its_words(self) -> Words:
        key = self.what.get()
        if key not in self.words:
            self.reader.vocab.refresh()
            self.words[key] = Words(self.reader, self.choices[key][2])
        return self.words[key]

    def _count(self):
        """Say how many words each choice lists."""
        its = self._its_words()
        for key, button in self.counts.items():
            button.config(text=f"{WHICH[key]} ({its.count(key)})")

    def sheet(self) -> Sheet:
        """The sheet, as it's chosen."""
        r, w = self.reader, self.reader.work
        rows, words = self._its_words().rows(self.which.get(), bool(self.names.get()))
        author, title = w["author"] or w.get("author_grc") or "", w["title"] or w.get("title_grc") or ""
        edition = w.get("edition") or ""
        source = quote_export.described(quote_export.source(r.urn, w, edition)) if edition else ""
        return Sheet(r.lang, ", ".join(x for x in (author, title) if x), self.choices[self.what.get()][1], rows, words,
                     source, self.space.get(), self.at_end.get() == "1")

    def make(self):
        """Make it, and open it in the browser."""
        for key, var in (("sheet_words", self.which), ("sheet_names", self.names), ("sheet_space", self.space),
                         ("sheet_at_end", self.at_end)):
            self.app.store.set_setting(key, str(var.get()))
        try:
            open_sheet(self.sheet())
        except OSError as e:
            messagebox.showerror("Reading sheet", f"The sheet couldn't be opened.\n\n{e}", parent=self.top)
            return
        self.top.destroy()
        self.reader.say(f"The sheet is open in your browser   ·   Print there, or {CTRL}+P, prints it or saves it as a PDF")
