"""Shared pieces of the Dictionaries and Grammars pages: a reading pane in
which every Greek word, every word of Latin text and every cross-reference is
a link, the cards of the bookshelf, back/forward history and the word pop-up."""
from __future__ import annotations

import re
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from scriptorium.core.look import pick
from scriptorium.lang.greek import beta_to_unicode, nfc
from scriptorium.lang.languages import bare, lang_of, match_key
from scriptorium.lang.latin import LATIN_WORD
from scriptorium.ui.platform import notches, shortcut_held
from scriptorium.ui.theme import (ACCENT, ACCENT_HI, BG, F_SMALL, GOLD, LINE, MUTED, ON_ACCENT, SELECT_BG, SURFACE,
                                  SURFACE_HI, TEXT, TEXT_DIM, Clickable, FlatButton, ui_font, ui_semibold)

HIT_BG = pick("#5A4A1C", "#FFE39A")         # search hits
FLASH_BG = SELECT_BG                        # the section a link jumped to

_L = "ΆΈ-ϻἀ-ῼ"
GREEK_WORD = re.compile(rf"[{_L}][{_L}̀-ͯ᾽-῾’'ʼ]*")
SUPERSCRIPT = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
# runs of Latin text (quotations in Lewis & Short, Latin in Allen & Greenough): their
# words are links too; elsewhere only Greek words are (English is in Latin letters)
LATIN_STYLES = {"la", "lab", "lh"}


def word_links(text: str, style: str):
    """The words of a run that are links: Greek words anywhere, Latin words in Latin runs."""
    if style in LATIN_STYLES:
        return list(LATIN_WORD.finditer(text))
    return list(GREEK_WORD.finditer(text))


def to_greek(text: str) -> str:
    """What someone typed into a Greek search box: Greek as it is, Beta Code
    (lu/w, qeo/s, *a)xilleu/s) converted."""
    text = nfc(text.strip())
    if re.search(r"[A-Za-z]", text) and not re.search(rf"[{_L}]", text):
        return beta_to_unicode(text)
    return text


def clean_word(word: str) -> str:
    """A Greek word as clicked, ready to look up."""
    return nfc(word.strip("’'ʼ-—.,;:·()[]"))


_BARE_CHAR: dict[str, str] = {}


def bare_positions(text: str) -> tuple[str, list[int]]:
    """text without accents or case, and where each of its letters came from,
    for highlighting search hits typed without accents."""
    chars, where = [], []
    for i, c in enumerate(text):
        b = _BARE_CHAR.get(c)
        if b is None:
            r = bare(c)
            b = _BARE_CHAR[c] = r[:1]
        if b:
            chars.append(b)
            where.append(i)
    return "".join(chars), where


class History:
    """Where you've been on a page, for its Back and Forward buttons. An item is a dict, whatever the page
    needs to get back there."""

    def __init__(self):
        self.items: list[dict] = []
        self.i = -1

    @property
    def current(self) -> dict | None:
        """The place you're at, or None if there's been none yet."""
        return self.items[self.i] if 0 <= self.i < len(self.items) else None

    def push(self, item: dict):
        """Go somewhere new. Whatever Forward would have led to is forgotten, and so is the oldest place once
        there are over 200."""
        del self.items[self.i + 1:]
        self.items.append(item)
        if len(self.items) > 200:
            del self.items[0]
        self.i = len(self.items) - 1

    def back(self) -> dict | None:
        """Go back one, and return that place, or None if this is the first."""
        if self.i > 0:
            self.i -= 1
            return self.items[self.i]
        return None

    def forward(self) -> dict | None:
        """Go forward one, and return that place, or None if this is the last."""
        if self.i < len(self.items) - 1:
            self.i += 1
            return self.items[self.i]
        return None


class LinkText:
    """A read-only Text for dictionary entries and grammar pages.

    Insert runs ([text, style], [text, 'r', target] or [text, 'x', target, style]); Greek
    words become links reported to on_word(word, event), and 'r' and 'x' runs to
    on_ref(target)."""

    NO_LINK = ("num", "r", "crumb")

    def __init__(self, parent, styles: dict[str, dict], s: float, bg=BG, on_word=None, on_ref=None,
                 padx=26, pady=18):
        self.s = s
        self.on_word, self.on_ref = on_word, on_ref
        wrap = self.frame = tk.Frame(parent, bg=bg)
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        base = styles.get("", {}).get("font", ui_font(11))
        t = self.t = tk.Text(wrap, wrap="word", bg=bg, fg=TEXT_DIM, relief="flat", bd=0,
                             padx=int(padx * s), pady=int(pady * s), highlightthickness=0, cursor="arrow",
                             insertwidth=0, selectbackground=ACCENT, selectforeground=ON_ACCENT,
                             spacing1=int(1 * s), spacing2=int(2 * s), spacing3=int(2 * s), font=base)
        t.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.xsb = ttk.Scrollbar(wrap, orient="horizontal", command=t.xview)   # only for wide tables
        t.configure(yscrollcommand=sb.set, xscrollcommand=self._xset)
        t.bind("<Shift-MouseWheel>", lambda e: (t.xview_scroll(-int(notches(e)) * 4, "units"), "break")[1])
        self.fonts: dict[str, tkfont.Font] = {}
        for name, cfg in styles.items():
            t.tag_configure("s_" + name, **cfg)
            if "font" in cfg:
                self.fonts[name] = tkfont.Font(root=t, font=cfg["font"])
        t.tag_configure("hit", background=HIT_BG)
        t.tag_configure("flash", background=FLASH_BG)
        t.tag_configure("hover", underline=True, foreground=ACCENT_HI)
        t.tag_raise("sel")
        self._tables = 0
        self._hover: tuple[str, str] | None = None
        self._press: tuple[int, int] | None = None
        t.bind("<Motion>", self._motion)
        t.bind("<Leave>", lambda e: self._unhover())
        t.bind("<ButtonPress-1>", self._down, add="+")
        t.bind("<ButtonRelease-1>", self._up)
        t.bind("<Key>", self._key)

    def _xset(self, a, b):
        if float(a) <= 0.0 and float(b) >= 1.0:
            self.xsb.grid_remove()
        else:
            self.xsb.grid(row=1, column=0, sticky="ew")
        self.xsb.set(a, b)

    # ---------------------------------------------------------------- writing
    def clear(self):
        """Empty it for a new entry or page, and leave it open for writing until done()."""
        t = self.t
        t.configure(state="normal")
        t.delete("1.0", "end")
        t.xview_moveto(0)
        for m in t.mark_names():
            if m.startswith("sec"):
                t.mark_unset(m)
        for tag in t.tag_names():
            if tag.startswith(("R", "tbl")) and tag not in ("RANGE",):
                t.tag_delete(tag)
        self._tables = 0
        self._hover = None

    def write(self, text: str, *tags):
        """Add plain text at the end, with these Tk tags."""
        self.t.insert("end", text, tags)

    def runs(self, runs, tags=()):
        """Add runs at the end, with their links. `tags` go on all of them."""
        t = self.t
        for run in runs:
            text, style = run[0], run[1]
            base = ("s_" + style,) + tuple(tags)
            if style == "r":
                t.insert("end", text, base + ("ref", f"R{run[2]}"))
                continue
            if style == "x":            # a citation of a text you have, in its own style
                t.insert("end", text, ("s_" + run[3],) + tuple(tags) + ("s_x", "ref", f"R{run[2]}"))
                continue
            if style in self.NO_LINK:
                t.insert("end", text, base)
                continue
            pos = 0
            for m in word_links(text, style):
                if m.start() > pos:
                    t.insert("end", text[pos:m.start()], base)
                t.insert("end", m.group(), base + ("gw",))
                pos = m.end()
            if pos < len(text):
                t.insert("end", text[pos:], base)

    def link(self, text: str, target, *tags):
        """A link of the page's own (previous / next page and the like)."""
        self.t.insert("end", text, ("s_r", "ref", f"R{target}") + tags)

    def table(self, rows, tags=(), indent=0):
        """Rows of cells lined up with tab stops measured from their contents."""
        if not rows:
            return
        s, t = self.s, self.t
        ncol = max(len(r) for r in rows)
        widths = [0] * ncol
        default = self.fonts.get("")
        for row in rows:
            for i, cell in enumerate(row):
                w = sum((self.fonts.get(r[1]) or default).measure(r[0]) for r in cell)
                widths[i] = max(widths[i], w)
        gap = int(20 * s)
        x = indent
        stops = []
        for w in widths[:-1]:
            x += w + gap
            stops.append(x)
        tag = f"tbl{self._tables}"
        self._tables += 1
        # rows never wrap: a table wider than the page scrolls sideways (Shift+wheel)
        t.tag_configure(tag, tabs=stops or "", lmargin1=indent, lmargin2=indent, wrap="none", spacing1=0,
                        spacing3=int(1 * s))
        t.insert("end", "\n", (tag,))
        for row in rows:
            for i, cell in enumerate(row):
                if i:
                    t.insert("end", "\t", (tag,) + tuple(tags))
                self.runs(cell, (tag,) + tuple(tags))
            t.insert("end", "\n", (tag,) + tuple(tags))
        t.insert("end", "\n", (tag,))

    def done(self):
        """Close it for writing again, once everything is in it."""
        self.t.configure(state="disabled")

    # ---------------------------------------------------------------- reading
    def mark(self, name: str):
        """Remember the end of what's written so far by a name, to scroll to or highlight from."""
        self.t.mark_set(name, "end-1c")
        self.t.mark_gravity(name, "left")

    def scroll_to(self, index: str, above: int = 0):
        """Put this place at the top, with `above` lines before it still showing."""
        t = self.t
        t.update_idletasks()
        t.yview(index)
        if above:
            t.yview_scroll(-above, "units")

    def flash(self, a: str, b: str, ms: int = 1600):
        """Light up a stretch of text for a moment, so the eye finds it."""
        self.t.tag_add("flash", a, b)
        # (the main window's timer: this one may be closed by then)
        self.t._root().after(ms, lambda: self.t.winfo_exists() and self.t.tag_remove("flash", "1.0", "end"))

    def highlight(self, terms: list[str]) -> str | None:
        """Mark every place the (accentless) terms occur; the first one's index."""
        t = self.t
        t.tag_remove("hit", "1.0", "end")
        if not terms:
            return None
        flat, where = bare_positions(t.get("1.0", "end-1c"))
        first = None
        for term in terms:
            for m in re.finditer(re.escape(term), flat):
                a, b = where[m.start()], where[m.end() - 1] + 1
                t.tag_add("hit", f"1.0+{a}c", f"1.0+{b}c")
                first = a if first is None else min(first, a)
        return None if first is None else f"1.0+{first}c"

    # ---------------------------------------------------------------- links
    def _range(self, idx: str, tag: str):
        rng = self.t.tag_prevrange(tag, idx + "+1c")
        if rng and self.t.compare(rng[0], "<=", idx) and self.t.compare(idx, "<", rng[1]):
            return rng
        return None

    def _at(self, e):
        idx = self.t.index(f"@{e.x},{e.y}")
        bbox = self.t.bbox(idx)
        if not bbox or not (bbox[0] <= e.x <= bbox[0] + bbox[2] + 2 and bbox[1] <= e.y <= bbox[1] + bbox[3]):
            return None, None, None
        tags = self.t.tag_names(idx)
        if "ref" in tags:
            return "ref", self._range(idx, "ref"), tags
        if "gw" in tags:
            return "gw", self._range(idx, "gw"), tags
        return None, None, None

    def _motion(self, e):
        kind, rng, _ = self._at(e)
        if not rng:
            self._unhover()
            return
        key = (str(rng[0]), str(rng[1]))
        if key != self._hover:
            self._unhover()
            self._hover = key
            if kind == "gw":
                self.t.tag_add("hover", *rng)
            self.t.config(cursor="hand2")

    def _unhover(self):
        if self._hover:
            self.t.tag_remove("hover", "1.0", "end")
            self._hover = None
            self.t.config(cursor="arrow")

    def _down(self, e):
        self._press = (e.x, e.y)
        self.t.focus_set()

    def _up(self, e):
        p, self._press = self._press, None
        if p is None or abs(e.x - p[0]) > 4 or abs(e.y - p[1]) > 4:
            return
        if self.t.tag_ranges("sel"):
            return
        kind, rng, tags = self._at(e)
        if not rng:
            return
        if kind == "ref" and self.on_ref:
            target = next((tg[1:] for tg in tags if tg.startswith("R") and tg != "R"), None)
            if target is not None:
                self.on_ref(target)
        elif kind == "gw" and self.on_word:
            self.on_word(clean_word(self.t.get(*rng)), e)

    def _key(self, e):
        t = self.t
        if shortcut_held(e) and e.keysym.lower() in ("c", "a"):
            if e.keysym.lower() == "a":
                t.tag_add("sel", "1.0", "end")
                return "break"
            return None
        moves = {"Up": (-3, "units"), "Down": (3, "units"), "Prior": (-1, "pages"), "Next": (1, "pages"),
                 "space": (1, "pages")}
        if e.keysym in moves:
            t.yview_scroll(*moves[e.keysym])
        elif e.keysym == "Home":
            t.yview_moveto(0)
        elif e.keysym == "End":
            t.yview_moveto(1)
        return "break"


def grammar_styles(fam: str, s: float, less: int = 0) -> dict[str, dict]:
    """A grammar page's styles; less: that many points smaller, for a narrow panel."""
    return {
        "": {"font": ui_font(11 - less), "foreground": TEXT_DIM},
        "g": {"font": (fam, 13 - less), "foreground": TEXT},
        "gb": {"font": (fam, 13 - less, "bold"), "foreground": TEXT},
        "la": {"font": (fam, 12 - less, "italic"), "foreground": TEXT},
        "lab": {"font": (fam, 12 - less, "bold"), "foreground": TEXT},
        "b": {"font": ui_semibold(11 - less), "foreground": TEXT},
        "i": {"font": ui_font(11 - less, "italic"), "foreground": TEXT_DIM},
        "tr": {"font": ui_font(11 - less, "italic"), "foreground": GOLD},
        "c": {"font": ui_font(9), "foreground": MUTED},
        "num": {"font": ui_semibold(11 - less), "foreground": ACCENT_HI},
        "r": {"font": ui_font(11 - less), "foreground": ACCENT_HI, "underline": True},
        "x": {"foreground": ACCENT_HI, "underline": True},
        "crumb": {"font": ui_font(9), "foreground": MUTED, "spacing3": int(6 * s)},
        "h0": {"font": ui_semibold(19 - 4 * less), "foreground": TEXT, "spacing1": int(4 * s), "spacing3": int(10 * s)},
        "h1": {"font": ui_semibold(16 - 3 * less), "foreground": TEXT, "spacing1": int(4 * s), "spacing3": int(8 * s)},
        "h2": {"font": ui_semibold(14 - 2 * less), "foreground": TEXT, "spacing1": int(4 * s), "spacing3": int(8 * s)},
        "h3": {"font": ui_semibold(12 - less), "foreground": TEXT, "spacing1": int(4 * s), "spacing3": int(6 * s)},
    }


def write_section(lt: LinkText, n: str, blocks: list, s: float) -> tuple[str, str, dict[int, str]]:
    """A section of a grammar: (where it starts, where it ends, {block: where that starts})."""
    t = lt.t
    if "sech" not in t.tag_names():
        t.tag_configure("para", spacing3=int(9 * s))
        t.tag_configure("dial", lmargin1=int(26 * s), lmargin2=int(26 * s))
        t.tag_configure("sech", spacing1=int(8 * s), spacing3=int(4 * s))
        t.tag_configure("foot", spacing1=int(18 * s))
    start, at = t.index("end-1c"), {}
    extra = ("dial",) if "D" in n.split(" ") else ()             # Smyth's dialect notes
    merged = []
    for i, (kind, data) in enumerate(blocks):       # tables one after another share their columns
        if kind == "t" and merged and merged[-1][1] == "t":
            merged[-1][2] = merged[-1][2] + [[]] + data
        else:
            merged.append([i, kind, data])
    for i, kind, data in merged:
        at[i] = t.index("end-1c")
        if kind == "t":
            lt.table(data, extra, indent=int(26 * s) if extra else int(10 * s))
        elif kind == "h":
            lt.runs(data, ("sech", "s_b") + extra)
            lt.write("\n", "sech", *extra)
        else:
            lt.runs(data, ("para",) + extra)
            lt.write("\n", "para", *extra)
    return start, t.index("end-1c"), at


def lex_ready(lex, word: str) -> bool:
    """Are the dictionaries of the word's language there?"""
    ready = getattr(lex, "available_for", None)
    return ready(lang_of(word)) if ready else lex.available


def word_choices(lex, word: str, limit: int = 4) -> list[tuple[str, str]]:
    """[(headword, gloss)] a Greek or Latin word as written can be looked up under."""
    if not word or not lex_ready(lex, word):
        return []
    out, seen = [], set()
    for e in lex.entries(word):
        k = match_key(e["head"])
        if k not in seen:
            seen.add(k)
            out.append((e["head"], lex.gloss(e["head"])))
        if len(out) >= limit:
            return out
    if out:
        return out
    for lemma, _pos, gloss in lex.candidates(word):
        k = match_key(lemma)
        if k not in seen:
            seen.add(k)
            out.append((lemma, gloss))
        if len(out) >= limit:
            break
    return out


class WordPopup:
    """A small card over a grammar page: what a clicked Greek or Latin word is, with
    buttons to open it in the dictionaries."""

    def __init__(self, master, anchor: tk.Text, lex, word: str, x: int, y: int, family: str, s: float,
                 open_dict):
        self.frame = f = tk.Frame(master, bg=LINE, padx=1, pady=1)
        bg = SURFACE
        inner = tk.Frame(f, bg=bg, padx=int(14 * s), pady=int(10 * s))
        inner.pack(fill="both", expand=True)
        top = tk.Frame(inner, bg=bg)
        top.pack(fill="x")
        tk.Label(top, text=word, bg=bg, fg=TEXT, font=(family, 16, "bold")).pack(side="left")
        x_btn = Clickable(top, text="✕", bg=bg, fg=MUTED, font=F_SMALL, cursor="hand2")
        x_btn.pack(side="right", anchor="n")
        x_btn.bind("<ButtonRelease-1>", lambda e: self.close())
        choices = word_choices(lex, word)
        wl = int(330 * s)
        if not lex_ready(lex, word):
            tk.Label(inner, text="The dictionaries aren't installed.", bg=bg, fg=MUTED,
                     font=F_SMALL).pack(anchor="w")
        elif not choices:
            tk.Label(inner, text="No dictionary entry found for this word.", bg=bg, fg=MUTED,
                     font=F_SMALL).pack(anchor="w", pady=(4, 0))
        for lemma, gloss in choices:
            row = tk.Frame(inner, bg=bg)
            row.pack(fill="x", pady=(6, 0))
            same = match_key(lemma) == match_key(word)
            lbl = Clickable(row, text=("" if same else "from ") + lemma, bg=bg, fg=ACCENT_HI,
                           font=(family, 13), cursor="hand2", anchor="w")
            lbl.pack(anchor="w")
            lbl.bind("<ButtonRelease-1>", lambda e, w=lemma: (self.close(), open_dict(w, None)))
            if gloss:
                tk.Label(row, text=gloss, bg=bg, fg=GOLD, font=ui_font(10), anchor="w",
                         justify="left", wraplength=wl).pack(anchor="w")
        if choices:
            btns = tk.Frame(inner, bg=bg)
            btns.pack(fill="x", pady=(10, 0))
            tk.Label(btns, text="Open in", bg=bg, fg=MUTED, font=F_SMALL).pack(side="left", padx=(0, 6))
            first = choices[0][0]
            dicts = lex.dicts(lang_of(first)) if hasattr(lex, "dicts") else lex.DICTS
            for key, name in dicts.items():
                FlatButton(btns, name, lambda k=key: (self.close(), open_dict(first, k)), font=F_SMALL,
                           padx=10, pady=3).pack(side="left", padx=(0, 6))
        # place it under the word, inside the page
        master.update_idletasks()
        f.place(in_=anchor, x=0, y=0)
        f.update_idletasks()
        w, h = f.winfo_reqwidth(), f.winfo_reqheight()
        aw, ah = anchor.winfo_width(), anchor.winfo_height()
        px = min(max(4, x - 20), max(4, aw - w - 8))
        py = y + int(22 * s)
        if py + h > ah - 4:
            py = max(4, y - h - int(8 * s))
        f.place(in_=anchor, x=px, y=py)
        f.lift()

    def close(self):
        """Take the card away. It can be called twice."""
        if self.frame is not None:
            self.frame.destroy()
            self.frame = None


class VirtualList:
    """A list for very long lists (LSJ's 116,000 headwords): the Listbox holds
    only the rows in view, and the scrollbar stands for the whole list.
    on_select(i) runs when the person picks a row, on_enter() on Return."""

    def __init__(self, parent, font, s: float, on_select=None, on_enter=None):
        self.box = box = tk.Frame(parent, bg=SURFACE)
        box.rowconfigure(0, weight=1)
        box.columnconfigure(0, weight=1)
        self.lb = lb = tk.Listbox(box, bg=SURFACE, fg=TEXT, font=font, selectbackground=ACCENT,
                                  selectforeground=ON_ACCENT, activestyle="none", highlightthickness=0, bd=0,
                                  relief="flat", exportselection=False)
        lb.grid(row=0, column=0, sticky="nsew", padx=(int(6 * s), 0))
        self.sb = ttk.Scrollbar(box, orient="vertical", command=self._scrollbar)
        self.sb.grid(row=0, column=1, sticky="ns")
        self.items: list[str] = []
        self.off, self.rows, self.sel = 0, 20, None
        self.on_select, self.on_enter = on_select, on_enter
        self._step = tkfont.Font(root=lb, font=font).metrics("linespace") + 1
        lb.bind("<Configure>", self._resize)
        lb.bind("<MouseWheel>", self._wheel)
        lb.bind("<<ListboxSelect>>", self._clicked)
        for key, step in (("<Up>", -1), ("<Down>", 1), ("<Prior>", "-page"), ("<Next>", "page"),
                          ("<Home>", "home"), ("<End>", "end")):
            lb.bind(key, lambda e, st=step: self.move(st))
        lb.bind("<Return>", lambda e: (self.on_enter() if self.on_enter else None, "break")[1])

    def size(self) -> int:
        """How many rows there are, seen or not."""
        return len(self.items)

    def set_items(self, items: list[str]):
        """Show another list, from the top, with nothing chosen."""
        self.items = items
        self.sel = None
        self._show(0)

    def focus_set(self):
        """Give it the keyboard."""
        self.lb.focus_set()

    def _show(self, off: int):
        n, lb = len(self.items), self.lb
        self.off = off = max(0, min(off, max(0, n - self.rows)))
        lb.delete(0, "end")
        if n:
            lb.insert("end", *self.items[off:off + self.rows + 1])
        if self.sel is not None and off <= self.sel <= off + self.rows:
            lb.selection_set(self.sel - off)
            lb.activate(self.sel - off)
        lb.yview(0)
        self.sb.set(off / n if n else 0, min(1.0, (off + self.rows) / n) if n else 1)

    def _resize(self, e):
        if self.lb.size() >= 2:
            b0, b1 = self.lb.bbox(0), self.lb.bbox(1)
            if b0 and b1:
                self._step = max(8, b1[1] - b0[1])
        rows = max(1, e.height // self._step)
        if rows != self.rows:
            self.rows = rows
            self._show(self.off)

    def _scrollbar(self, *args):
        if args[0] == "moveto":
            self._show(int(float(args[1]) * len(self.items)))
        elif args[0] == "scroll":
            self._show(self.off + int(args[1]) * (self.rows if args[2] == "pages" else 1))

    def _wheel(self, e):
        self._show(self.off - int(notches(e)) * 3)
        return "break"

    def _clicked(self, e):
        cs = self.lb.curselection()
        if cs:
            self.sel = self.off + cs[0]
            if self.on_select:
                self.on_select(self.sel)

    def select(self, i: int, jump: bool = True):
        """Select row i without telling on_select; jump puts it near the top."""
        n = len(self.items)
        if not n:
            return
        self.sel = i = max(0, min(n - 1, i))
        if jump and not (self.off <= i < self.off + self.rows):
            self._show(i - 4)
        elif i < self.off:
            self._show(i)
        elif i >= self.off + self.rows:
            self._show(i - self.rows + 1)
        else:
            self.lb.selection_clear(0, "end")
            self.lb.selection_set(i - self.off)
            self.lb.activate(i - self.off)

    def move(self, step):
        """Choose another row and report it: so many rows on, or "page", "-page", "home" or "end". For the
        arrow keys and their like, so it returns "break" to keep Tk from acting on them too."""
        n = len(self.items)
        if not n:
            return "break"
        cur = self.sel if self.sel is not None else self.off - 1
        i = {"page": cur + self.rows, "-page": cur - self.rows, "home": 0, "end": n - 1}.get(step) \
            if isinstance(step, str) else cur + step
        self.select(i, jump=False)
        if self.on_select:
            self.on_select(self.sel)
        return "break"


def shelf_card(parent, s: float, title: str, byline: str, about: str, details: str, buttons, status=""):
    """One book on a bookshelf page. buttons: [(text, command, kind)]."""
    card = tk.Frame(parent, bg=SURFACE, padx=int(20 * s), pady=int(16 * s))
    card.columnconfigure(0, weight=1)
    tk.Label(card, text=title, bg=SURFACE, fg=TEXT, font=ui_semibold(14), anchor="w"
             ).grid(row=0, column=0, sticky="w")
    tk.Label(card, text=byline, bg=SURFACE, fg=MUTED, font=ui_font(10), anchor="w"
             ).grid(row=1, column=0, sticky="w")
    ab = tk.Label(card, text=about, bg=SURFACE, fg=TEXT_DIM, font=ui_font(10), anchor="w",
                  justify="left")
    ab.grid(row=2, column=0, sticky="ew", pady=(int(8 * s), 0))
    ab.bind("<Configure>", lambda e: ab.config(wraplength=max(200, e.width - 4)))
    det = tk.Label(card, text=details, bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
    det.grid(row=3, column=0, sticky="ew", pady=(int(6 * s), 0))
    det.bind("<Configure>", lambda e: det.config(wraplength=max(200, e.width - 4)))
    side = tk.Frame(card, bg=SURFACE)
    side.grid(row=0, column=1, rowspan=4, sticky="ne", padx=(int(16 * s), 0))
    for text, cmd, kind in buttons:
        FlatButton(side, text, cmd, kind=kind).pack(fill="x", pady=(0, int(6 * s)))
    if status:
        tk.Label(side, text=status, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL, justify="right",
                 wraplength=int(220 * s)).pack(anchor="e")
    return card


def book_styles(root, s: float):
    """Set up the look of the contents lists and sideways scrollbars that these pages share."""
    st = ttk.Style(root)
    st.configure("Horizontal.TScrollbar", background=SURFACE_HI, troughcolor=SURFACE, bordercolor=SURFACE,
                 arrowcolor=MUTED, lightcolor=SURFACE_HI, darkcolor=SURFACE_HI, gripcount=0)
    st.configure("Book.Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT_DIM,
                 rowheight=int(26 * s), font=ui_font(10), indent=int(14 * s), borderwidth=0)
    st.map("Book.Treeview", background=[("selected", SURFACE_HI)], foreground=[("selected", TEXT)])
    st.layout("Book.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])


def chip(parent, text: str, command, bg=SURFACE, font=ui_semibold(9), s: float = 1.0) -> tk.Label:
    """A small button that can be lit, such as the one for each dictionary. set_chip() lights it."""
    c = Clickable(parent, text=text, bg=bg, fg=MUTED, font=font, cursor="hand2", padx=int(10 * s), pady=int(4 * s))
    c._bg = bg
    c.bind("<ButtonRelease-1>", lambda e: command())
    return c


def set_chip(c: tk.Label, on: bool):
    """Light a chip, or put it out."""
    c.config(bg=SURFACE_HI if on else c._bg, fg=TEXT if on else MUTED)
