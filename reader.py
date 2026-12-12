"""The reader: a Greek or Latin text with every word coloured by how well you know it.

Hover a word for its parse; click it for its dictionary entry, or on the Grammar
tab what Smyth (Allen and Greenough for Latin) has on it (grammar_tab.py);
right-click to open LSJ (Lewis & Short for Latin), add it to your cards, count a
form (ἐστί, tulit) as a word of its own, or choose its headword when the
lemmatizer got it wrong. Words whose headword no dictionary has are underlined
and left out of the counts.
"""
from __future__ import annotations

import bisect
import re
import time
import unicodedata
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import grade
import latin_meter
import manuscripts
import meter
from bookview import LATIN_STYLES, clean_word, word_choices, word_links
import scheduler
from dialogs import bring_forward, place_center, style_window
from greek import bare, describe_morph, lang_of, lang_of_urn, match_key, nfc
from lemmafix import MORPH_POS, possible_parse, shared_feats
from library import work_names
from theme import (ACCENT, ACCENT_HI, BG, F_LABEL, F_SMALL, F_SMALL_BOLD, F_UI, LINE, MUTED,
                   SURFACE, SURFACE_HI, TEXT, TEXT_DIM, FlatButton, entry, text_box)
from vocab import KNOWN_FROM, LEVEL_HINTS, LEVEL_NAMES, level_colors, norm_form, parse_unit, should_split

GREEK_FONTS = ["Gentium Plus", "Gentium Book Plus", "Brill", "Palatino Linotype", "Cambria",
               "Times New Roman"]
PAGE_CHARS = 3200          # prose per page
PAGE_LINES = 45            # verse lines per page
SENTENCE_END = re.compile(r"[.;·!?]")
SELECT_BG = "#3B3357"
WARN = "#EE7D45"
# scansion: each foot's band and marks take the colour of its kind of foot
FOOT_COLORS = {"dactyl": ACCENT_HI, "spondee": "#4FC1C9"}
OTHER_FOOT = "#B4B6C4"
FOOT_NAMES = {"LSS": "dactyl", "LL": "spondee", "SL": "iamb", "LS": "trochee", "SSS": "tribrach",
              "SSL": "anapaest", "SSSS": "proceleusmatic", "L": "half foot", "X": "half foot"}


def _mix(c1: str, c2: str, t: float) -> str:
    """Colour c1 with a share t of c2 mixed in."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(u + (v - u) * t):02X}" for u, v in zip(a, b))


def _round_rect(c: tk.Canvas, x1, y1, x2, y2, r, **kw):
    r = max(1, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
           x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


def greek_family(root) -> str:
    fams = set(tkfont.families(root))
    return next((f for f in GREEK_FONTS if f in fams), "Segoe UI")


def menu(parent) -> tk.Menu:
    return tk.Menu(parent, tearoff=0, bg=SURFACE, fg=TEXT, activebackground=ACCENT,
                   activeforeground="#FFFFFF", font=F_UI, bd=0, relief="flat")


# ---------------------------------------------------------------- pages

def is_verse(passages) -> bool:
    lines = sum(1 for p in passages if p[2] == "l")
    return lines > len(passages) / 2


def paginate(passages) -> list[tuple[int, int]]:
    """Split a work into pages [(first index, end index)]: a screenful or so,
    never crossing from one book into the next. Headings and speaker names
    stay with the text after them."""
    verse = is_verse(passages)
    limit = PAGE_LINES if verse else PAGE_CHARS
    pages, start, size, group = [], 0, 0, None
    for i, (_, cite, kind, text, _) in enumerate(passages):
        if kind in ("h", "sp"):
            if verse and kind == "sp":
                size += 1
            continue
        g = cite.split(".")[0] if "." in cite else None
        unit = 1 if verse else len(text)
        new_group = group is not None and g is not None and g != group
        if size and (new_group or size + unit > limit):
            lead = i
            while lead - 1 > start and passages[lead - 1][2] in ("h", "sp"):
                lead -= 1
            pages.append((start, lead))
            start, size = lead, 0
        size += unit
        group = g if g is not None else group
    if start < len(passages):
        pages.append((start, len(passages)))
    return pages or [(0, 0)]


def with_section(cite: str, n: str) -> str:
    """A paragraph's cite with a section that starts inside it in place of its own
    (173a, 173b -> 173b; 1.327a, 327c -> 1.327c)."""
    parts = cite.split(".") if cite else []
    return ".".join(parts[:-1] + [n])


def cite_at(cite: str, marks, offset: int) -> str:
    """The cite of a place in a paragraph: the last section starting before it, or its own."""
    for at, n in marks:
        if at > offset:
            break
        cite = with_section(cite, n)
    return cite


def sentence_around(passages, i: int, start: int, length: int, bounds: tuple[int, int],
                    sections: dict | None = None) -> tuple[str, int, str, tuple]:
    """The whole sentence a word is in: (sentence, where the word starts in it, its cite,
    where the sentence starts and ends in the text as ((passage, letter), (passage, letter))).
    The word is passages[i]'s letters start to start + length. In verse the sentence is
    looked for in the lines around the word's, those between bounds (the page's)."""
    seq, cite, kind, text, _ = passages[i]
    a, b = bounds
    if kind == "l":
        joined, off, starts = "", 0, []
        for j in range(max(a, i - 4), min(b, i + 5)):
            if passages[j][2] != "l":
                continue
            if j == i:
                off = len(joined) + start
            starts.append((len(joined), j))
            joined += passages[j][3] + " "
    else:
        joined, off, starts = text, start, [(0, i)]
        cite = cite_at(cite, (sections or {}).get(seq, ()), off)
    left = 0
    for m in SENTENCE_END.finditer(joined, 0, off):
        left = m.end()
    m = SENTENCE_END.search(joined, off + length)
    right = m.end() if m else len(joined)
    raw = joined[left:right]
    lead = len(raw) - len(raw.lstrip())
    sent = raw.strip()
    first = [s for s, _ in starts]

    def where(p):
        k = max(0, bisect.bisect_right(first, p) - 1)
        return starts[k][1], p - starts[k][0]

    return sent, off - left - lead, cite, (where(left + lead), where(left + lead + len(sent)))


SENTENCE_MAX = 260          # a longer sentence is cut to the part around its word


def shorten(sentence: str, words: list[tuple[int, int]]) -> tuple[str, list[tuple[int, int]]]:
    """A sentence over SENTENCE_MAX letters cut to 240 around its first word, with … where
    it's cut. words are (start, end) in it: they come back moved to where they are in
    what's kept, without any that were cut off."""
    if len(sentence) <= SENTENCE_MAX:
        return sentence, list(words)
    lo = max(0, (words[0][0] if words else 0) - 120)
    seg = sentence[lo:lo + 240]
    lead = len(seg) - len(seg.lstrip())
    seg = seg.strip()
    shift = lo + lead - (1 if lo else 0)
    kept = [(s - shift, e - shift) for s, e in words if s >= lo + lead and e <= lo + lead + len(seg)]
    return ("…" if lo else "") + seg + "…", kept


def page_label(passages, a: int, b: int, sections: dict | None = None) -> str:
    cites = []
    for p in passages[a:b]:
        if p[1] and p[2] in ("p", "l"):
            cites.append(p[1])
            cites += [with_section(p[1], n) for _, n in (sections or {}).get(p[0], ())]
    if not cites:
        return "—"
    first, last = cites[0], cites[-1]
    if first == last:
        return first
    fa, la = first.split("."), last.split(".")
    if len(fa) == len(la) >= 2 and fa[:-1] == la[:-1]:
        return f"{first}–{la[-1]}"
    return f"{first}–{last}"


# ---------------------------------------------------------------- reader window

class Reader:
    def __init__(self, app, urn: str):
        self.app, self.urn = app, urn
        self.lib, self.lex, self.vocab = app.library, app.lexicon, app.vocab
        s = self.s = app.scale
        self.work = self.lib.work(urn) or {"author": "", "title": urn}
        self.author_name, self.title_name = work_names(self.work)
        self.passages = self.lib.passages(urn)
        self.pages = paginate(self.passages)
        self.verse = is_verse(self.passages)
        self.lang = lang_of_urn(urn)              # "grc" or "la"
        self.lemmas, self.morphs = self.lib.lemmas(), self.lib.morphs()
        self.page = min(self.lib.position(urn), len(self.pages) - 1)
        self.saved_page = self.page         # your place, kept when the window closes (see go_to)
        # the metre(s) the text is in, if it's verse that scans: worked out from a sample.
        # Latin is worked out poem by poem (Catullus and Horace change metre from one
        # poem to the next): self.metres is then just the first metres found
        self._groups: dict[str, list[int]] = {}     # Latin: poem (or book) -> its lines
        self._group_of: dict[int, tuple[str, int]] = {}     # line -> (poem, place in it)
        self._group_metres: dict[str, list[str]] = {}
        if self.verse and self.lang == "la":
            for i, p in enumerate(self.passages):
                if p[2] == "l":
                    g = p[1].rsplit(".", 1)[0] if "." in p[1] else ""
                    self._group_of[i] = (g, len(self._groups.setdefault(g, [])))
                    self._groups[g].append(i)
            here = [self._group_of[i][0] for i in range(*self.pages[self.page]) if i in self._group_of]
            self.metres = next((m for m in (self._metres_of(g) for g in
                                            list(dict.fromkeys(here + list(self._groups)[:3]))) if m), [])
        elif self.verse:
            self.metres = meter.detect([p[3] for p in self.passages if p[2] == "l"])
        else:
            self.metres = []
        self.scansion_on = self.app.store.setting("reader_scansion") == "1"
        self._scans: dict[int, meter.Scansion | None] = {}
        self._scan_canvases: list[tk.Canvas] = []
        self.sections = self.lib.sections(urn)       # sections starting inside paragraphs
        self._places = None                          # where each passage and section starts
        self.labels = [page_label(self.passages, a, b, self.sections) for a, b in self.pages]
        self.font_size = self.app.store.setting_int("reader_font")
        self.colors_on = self.app.store.setting("reader_colors") == "1"
        self.level_colors = level_colors(self.app.store)     # yours, or the usual ones
        self.family = greek_family(app.root)
        self.spans: list[tuple[int, int, dict]] = []
        self.starts: list[int] = []
        self.hover_k: int | None = None
        self.sel: dict | None = None
        self.dict_name = self.lex.part(self.lang).SMALL
        self.dict_word = ""
        self.side_tab = "dict"              # what's open in the side panel: "dict" or "grammar"
        self._stamp = None

        top = self.top = tk.Toplevel(app.root, bg=BG)
        top.title(f"{self.author_name}, {self.title_name}")
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(2, weight=1)
        top.minsize(int(900 * s), int(560 * s))
        self._build_header()
        self._build_legend()
        self._build_body()
        self.status = tk.Label(top, bg=SURFACE, fg=TEXT_DIM, font=F_UI, anchor="w",
                               padx=int(16 * s), pady=int(6 * s))
        self.status.grid(row=3, column=0, sticky="ew")
        self._hint()

        for key in ("<Left>", "<Prior>"):
            top.bind(key, lambda e: self._nav_key(e, -1))
        for key in ("<Right>", "<Next>"):
            top.bind(key, lambda e: self._nav_key(e, 1))
        top.bind("<Control-equal>", lambda e: self.zoom(1))
        top.bind("<Control-plus>", lambda e: self.zoom(1))
        top.bind("<Control-minus>", lambda e: self.zoom(-1))
        top.bind("<Control-w>", lambda e: self.close())
        top.bind("<Escape>", lambda e: self.clear_selection())

        w, h = int(1320 * s), int(860 * s)
        top.geometry(f"{w}x{h}+{max(0, (top.winfo_screenwidth() - w) // 2)}"
                     f"+{max(0, (top.winfo_screenheight() - h) // 3)}")
        style_window(top)
        self.show_page(self.page)
        bring_forward(top)

    # ------------------------------------------------------------ layout
    def _build_header(self):
        s = self.s
        bar = tk.Frame(self.top, bg=BG, padx=int(18 * s), pady=int(10 * s))
        bar.grid(row=0, column=0, sticky="ew")
        tk.Label(bar, text=self.title_name, bg=BG, fg=TEXT, font=(self.family, 15, "bold")
                 ).pack(side="left")
        tk.Label(bar, text=self.author_name, bg=BG, fg=MUTED, font=(self.family, 12)).pack(
            side="left", padx=(10, 0), pady=(4, 0))
        g = self.app.library.grade(self.urn)
        lvl = grade.level(g)
        if lvl:                       # beside the title, where it doesn't crowd the counts below
            lv = tk.Label(bar, bg=BG, fg=TEXT_DIM, font=F_SMALL, text=f"Level {grade.short(lvl)}")
            lv.pack(side="left", padx=(14, 0), pady=(5, 0))
            lv.bind("<Enter>", lambda e: self.status.config(text=f"Level {int(lvl)} of 10. " + grade.explain(g)))
        right = tk.Frame(bar, bg=BG)
        right.pack(side="right")
        FlatButton(right, "Pre-read this page…", self.preread_page, font=F_SMALL, pady=4
                   ).pack(side="right", padx=(10, 0))
        mss = manuscripts.shared().of(self.urn)
        if mss:                       # only for texts with a manuscript online
            ms_btn = FlatButton(right, "Manuscript", self.open_manuscript, kind="ghost", font=F_SMALL, pady=4)
            ms_btn.pack(side="right", padx=(10, 0))
            names = ", ".join(m["name"] for m in mss[:3]) + (" and more" if len(mss) > 3 else "")
            ms_btn.bind("<Enter>", lambda e: (ms_btn.config(bg=ms_btn._hover), self.status.config(
                text=f"See this text in a manuscript, beside the reader; it turns with your pages: {names}.")),
                add=False)
        self.color_btn = FlatButton(right, "", self.toggle_colors, kind="ghost", font=F_SMALL, pady=4)
        self.color_btn.pack(side="right", padx=(10, 0))
        self.scan_btn = FlatButton(right, "", self.toggle_scansion, kind="ghost", font=F_SMALL, pady=4)
        if self.metres:
            self.scan_btn.pack(side="right", padx=(10, 0))
        FlatButton(right, "A+", lambda: self.zoom(1), kind="ghost", font=F_SMALL, padx=8, pady=4
                   ).pack(side="right")
        FlatButton(right, "A−", lambda: self.zoom(-1), kind="ghost", font=F_SMALL, padx=8, pady=4
                   ).pack(side="right")
        nav = tk.Frame(right, bg=BG)
        nav.pack(side="right", padx=(0, 18))
        FlatButton(nav, "◀", lambda: self.show_page(self.page - 1), padx=10, pady=3).pack(side="left")
        self.loc = ttk.Combobox(nav, values=self.labels, state="readonly", width=16, font=F_UI)
        self.loc.pack(side="left", padx=6)
        self.loc.bind("<<ComboboxSelected>>", lambda e: self.show_page(self.loc.current()))
        FlatButton(nav, "▶", lambda: self.show_page(self.page + 1), padx=10, pady=3).pack(side="left")
        self.page_lbl = tk.Label(nav, bg=BG, fg=MUTED, font=F_SMALL)
        self.page_lbl.pack(side="left", padx=(8, 0))
        self._color_btn_text()
        self._scan_btn_text()

    def _build_legend(self):
        s = self.s
        bar = tk.Frame(self.top, bg=BG, padx=int(18 * s))
        bar.grid(row=1, column=0, sticky="ew", pady=(0, int(6 * s)))
        self.legend, self.legend_dots = [], []
        for lvl in range(5):
            f = tk.Frame(bar, bg=BG)
            f.pack(side="left", padx=(0, int(16 * s)))
            dot = tk.Label(f, text="●", bg=BG, fg=self.level_colors[lvl] or TEXT, font=F_UI)
            dot.pack(side="left")
            self.legend_dots.append(dot)
            lbl = tk.Label(f, bg=BG, fg=TEXT_DIM, font=F_SMALL)
            lbl.pack(side="left", padx=(3, 0))
            for w in (f, dot, lbl):
                w.bind("<Enter>", lambda e, l=lvl: self.status.config(
                    text=f"{LEVEL_NAMES[l]}" + (f": {LEVEL_HINTS[l]}" if LEVEL_HINTS[l] else "")))
            self.legend.append(lbl)
        self.unrec_lbl = tk.Label(bar, bg=BG, fg=TEXT_DIM, font=("Segoe UI", 9, "underline"))
        self.unrec_lbl.pack(side="left")
        self.unrec_lbl.bind("<Enter>", lambda e: self.status.config(
            text="Underlined: no dictionary has the headword the lemmatizer gave, so the word isn't "
                 "counted. Right-click it to choose the headword."))
        self.page_cov = tk.Label(bar, bg=BG, fg=MUTED, font=F_SMALL)
        self.page_cov.pack(side="right")
        self.metre_lbl = tk.Label(bar, bg=BG, fg=ACCENT_HI, font=F_SMALL)
        if self.metres:
            self.metre_lbl.config(text=self._describe_metres())
            self.metre_lbl.pack(side="right", padx=(0, int(18 * s)))
            self.metre_lbl.bind("<Enter>", lambda e: self.status.config(
                text="Scansion: each foot is a band of its own, violet for a dactyl (– ⏑ ⏑), teal for a "
                     "spondee (– –), grey for any other; – long, ⏑ short, × either; ‖ the caesura. Point "
                     "at a foot for its name. Lines that fit no metre are left unmarked."))

    def _build_body(self):
        s = self.s
        body = tk.Frame(self.top, bg=BG)
        body.grid(row=2, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        wrap = tk.Frame(body, bg=BG)
        wrap.grid(row=0, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        t = self.text = tk.Text(wrap, wrap="word", bg=BG, fg=TEXT, relief="flat", bd=0,
                                padx=int(46 * s), pady=int(20 * s), cursor="arrow",
                                highlightthickness=0, insertwidth=0, selectbackground=SURFACE_HI,
                                selectforeground=TEXT, exportselection=False)
        t.grid(row=0, column=0, sticky="nsew")
        ysb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        ysb.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=ysb.set)
        t.bind("<Motion>", self._motion)
        t.bind("<Leave>", lambda e: self._set_hover(None))
        t.bind("<Button-1>", self._click)
        t.bind("<Button-3>", self._right_click)
        self._configure_text()

        side = self.side = tk.Frame(body, bg=SURFACE, width=int(420 * s))
        side.grid(row=0, column=1, sticky="ns")
        side.grid_propagate(False)
        side.columnconfigure(0, weight=1)
        side.rowconfigure(4, weight=1)
        pad = int(18 * s)

        look = tk.Frame(side, bg=SURFACE, padx=pad, pady=int(14 * s))
        look.grid(row=0, column=0, sticky="ew")
        self.search = entry(look)
        self.search.configure(font=(self.family, 12))
        self.search.pack(fill="x", ipady=4, ipadx=6)
        self._placeholder(self.search, "Look up a word…")
        self.search.bind("<Return>", lambda e: self.lookup(self.search.get().strip()))

        head = self.word_box = tk.Frame(side, bg=SURFACE, padx=pad)
        head.grid(row=1, column=0, sticky="ew")
        wl = int(380 * s)
        self.w_form = tk.Label(head, bg=SURFACE, fg=TEXT, font=(self.family, 20, "bold"), anchor="w")
        self.w_form.pack(fill="x")
        self.w_lemma = tk.Label(head, bg=SURFACE, fg=TEXT_DIM, font=(self.family, 13), anchor="w",
                                justify="left", wraplength=wl)
        self.w_lemma.pack(fill="x")
        self.w_parse = tk.Label(head, bg=SURFACE, fg=MUTED, font=F_UI, anchor="w", justify="left",
                                wraplength=wl)
        self.w_parse.pack(fill="x", pady=(2, 0))
        self.w_gloss = tk.Label(head, bg=SURFACE, fg=TEXT, font=("Segoe UI", 11), anchor="w",
                                justify="left", wraplength=wl)
        self.w_gloss.pack(fill="x", pady=(6, 0))
        st = tk.Frame(head, bg=SURFACE)
        st.pack(fill="x", pady=(8, 0))
        self.w_dot = tk.Label(st, text="●", bg=SURFACE, font=F_UI)
        self.w_dot.pack(side="left")
        self.w_status = tk.Label(st, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL, anchor="w", justify="left",
                                 wraplength=int(360 * s))
        self.w_status.pack(side="left", padx=(4, 0), fill="x")
        btns = tk.Frame(head, bg=SURFACE)
        btns.pack(fill="x", pady=(10, 0))
        self.card_btn = FlatButton(btns, "Add to cards", self.add_selected, kind="primary", font=F_SMALL,
                                   pady=5)
        self.card_btn.pack(side="left")
        self.split_btn = FlatButton(btns, "", self.toggle_split, kind="ghost", font=F_SMALL, pady=5)
        self.split_btn.pack(side="left", padx=(8, 0))
        fixes = tk.Frame(head, bg=SURFACE)
        fixes.pack(fill="x", pady=(4, 0))
        self.fix_btn = FlatButton(fixes, "Wrong headword?", self.fix_headword, kind="ghost", font=F_SMALL,
                                  pady=4, padx=8)
        self.fix_btn.pack(side="left")

        tabs = tk.Frame(side, bg=SURFACE, padx=pad)
        tabs.grid(row=2, column=0, sticky="ew", pady=(int(16 * s), 0))
        self.dict_chips = {}
        for key, name in self.lex.DICTS.items():
            c = tk.Label(tabs, text=name, bg=SURFACE, fg=MUTED, font=F_SMALL_BOLD, cursor="hand2",
                         padx=int(10 * s), pady=int(4 * s))
            c.pack(side="left", padx=(0, 4))
            c.bind("<ButtonRelease-1>", lambda e, k=key: self.show_dict(self.dict_word, k))
            self.dict_chips[key] = c
        self.grammar_chip = tk.Label(tabs, text="Grammar", bg=SURFACE, fg=MUTED, font=F_SMALL_BOLD, cursor="hand2",
                                     padx=int(10 * s), pady=int(4 * s))
        self.grammar_chip.bind("<ButtonRelease-1>", lambda e: self.show_grammar())
        tk.Frame(side, bg=LINE, height=1).grid(row=3, column=0, sticky="ew", padx=pad, pady=(4, 0))

        from grammar_tab import GrammarTab          # it needs this module first
        self.grammar = GrammarTab(self, side)
        self.grammar.frame.grid(row=4, column=0, sticky="nsew", pady=(0, int(10 * s)))
        dwrap = self.dict_wrap = tk.Frame(side, bg=SURFACE, padx=int(8 * s))
        dwrap.grid(row=4, column=0, sticky="nsew", pady=(0, int(10 * s)))
        dwrap.rowconfigure(0, weight=1)
        dwrap.columnconfigure(0, weight=1)
        d = self.dict_text = tk.Text(dwrap, wrap="word", bg=SURFACE, fg=TEXT_DIM, relief="flat", bd=0,
                                     padx=int(10 * s), pady=int(10 * s), highlightthickness=0,
                                     font=("Segoe UI", 10), cursor="arrow", insertwidth=0,
                                     selectbackground=ACCENT, spacing1=1, spacing3=3)
        d.grid(row=0, column=0, sticky="nsew")
        dsb = ttk.Scrollbar(dwrap, orient="vertical", command=d.yview)
        dsb.grid(row=0, column=1, sticky="ns")
        d.configure(yscrollcommand=dsb.set)
        fam = self.family
        d.tag_configure("d_h", font=(fam, 15, "bold"), foreground=TEXT)
        d.tag_configure("d_g", font=(fam, 12), foreground=TEXT)
        d.tag_configure("d_f", font=(fam, 12), foreground=MUTED)
        d.tag_configure("d_la", font=(fam, 12, "italic"), foreground=TEXT)      # Latin in an entry
        d.tag_configure("d_lab", font=(fam, 12, "bold"), foreground=TEXT)
        d.tag_configure("d_tr", font=("Segoe UI Semibold", 10), foreground="#F1CF7A")
        d.tag_configure("d_b", font=("Segoe UI", 8), foreground=MUTED)
        d.tag_configure("d_n", font=("Segoe UI Semibold", 10), foreground=ACCENT_HI)
        d.tag_configure("d_", font=("Segoe UI", 10), foreground=TEXT_DIM)
        d.tag_configure("d_title", font=F_SMALL_BOLD, foreground=MUTED, spacing1=8)
        d.tag_configure("d_link", font=(fam, 13), foreground=ACCENT_HI, underline=True)
        d.tag_bind("d_link", "<Enter>", lambda e: d.config(cursor="hand2"))
        d.tag_bind("d_link", "<Leave>", lambda e: d.config(cursor="arrow"))
        d.tag_bind("d_link", "<Button-1>", self._dict_link)
        d.tag_bind("d_gw", "<Enter>", lambda e: d.config(cursor="hand2"))     # Greek or Latin words in an entry
        d.tag_bind("d_gw", "<Leave>", lambda e: d.config(cursor="arrow"))
        d.tag_bind("d_gw", "<ButtonRelease-1>", self._dict_word)
        d.bind("<Key>", lambda e: None if (e.state & 4 and e.keysym.lower() in ("c", "a")) else "break")
        self._show_word(None)
        self._dict_chips()

    def _placeholder(self, e: tk.Entry, text: str):
        def show(_=None):
            if not e.get():
                e.insert(0, text)
                e.config(fg=MUTED)

        def hide(_=None):
            if e.cget("fg") == MUTED:
                e.delete(0, "end")
                e.config(fg=TEXT)

        e.bind("<FocusIn>", hide, add="+")
        e.bind("<FocusOut>", show, add="+")
        show()

    def _configure_text(self):
        t, s, fam, size = self.text, self.s, self.family, self.font_size
        t.configure(font=(fam, size), spacing1=int(size * 0.25 * s), spacing2=int(size * 0.3 * s))
        gutter = int(44 * s)
        t.configure(tabs=(gutter, "right", gutter + int(16 * s), "left"))
        t.tag_configure("p", spacing3=int(size * 0.9 * s))
        t.tag_configure("l", lmargin2=gutter + int(16 * s), spacing3=0)
        t.tag_configure("lnum", font=("Segoe UI", max(8, size - 7)), foreground=MUTED)
        t.tag_configure("cite", font=("Segoe UI", max(8, size - 7)), foreground=MUTED, offset=int(size * 0.35 * s))
        t.tag_configure("sp", font=("Segoe UI Semibold", max(9, size - 6)), foreground=ACCENT_HI,
                        spacing1=int(size * 0.8 * s))
        t.tag_configure("spin", font=("Segoe UI Semibold", max(9, size - 6)), foreground=ACCENT_HI)
        t.tag_configure("head", font=(fam, size + 5, "bold"), spacing1=int(size * 0.6 * s),
                        spacing3=int(size * 0.9 * s))
        for lvl in range(5):
            color = self.level_colors[lvl] if self.colors_on and self.level_colors[lvl] else TEXT
            t.tag_configure(f"L{lvl}", foreground=color)
        t.tag_configure("name", foreground=TEXT)
        t.tag_configure("unk", foreground=TEXT_DIM)
        t.tag_configure("unrec", foreground=TEXT_DIM, underline=True)
        try:
            t.tag_configure("unrec", underlinefg=MUTED)
        except tk.TclError:                 # Tk older than 8.6.6
            pass
        # scansion: a row of marks over each verse line, placed with tab stops at the
        # middle of each syllable's vowel, measured in the verse font
        self._vfont = tkfont.Font(root=t, family=fam, size=size)
        self._verse_x0 = gutter + int(16 * s)
        t.tag_configure("lscan", spacing1=0)
        # the newline ending a strip's row is set tiny, so the row is as tall as the strip
        t.tag_configure("scanrow", font=("Segoe UI", 2), spacing1=int(size * 0.75 * s), spacing3=0)
        t.tag_configure("hover", background=SURFACE_HI)
        t.tag_configure("selw", background=SELECT_BG)
        t.tag_raise("hover")
        t.tag_raise("selw")

    # ------------------------------------------------------------ rendering
    def show_page(self, n: int, remember: bool = True):
        """Turn to page n; remember=False leaves your place in the text where it was."""
        if not self.pages:
            return
        n = max(0, min(n, len(self.pages) - 1))
        changed = n != self.page
        self.page = n
        self.loc.current(n)
        self.page_lbl.config(text=f"{n + 1} / {len(self.pages)}")
        self.render()
        if self.metres and self.lang == "la":
            self.metre_lbl.config(text=self._describe_metres())      # the poems on this page
        if changed:
            self.text.yview_moveto(0)
            if remember:
                self.saved_page = n
                self.lib.set_position(self.urn, n)
            ms = getattr(self.app, "manuscript_window", None)
            if ms is not None and ms.urn == self.urn:
                ms.follow()                         # its manuscript turns too
            if self.side_tab == "grammar" and self.grammar.info is None:
                self.grammar.show(None)             # what's quoted from this page

    def render(self):
        self.vocab.refresh()
        self.grammar.changed()
        self._stamp = (self.app.store.version, self.lib.stamp)
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        for c in self._scan_canvases:
            c.destroy()
        self._scan_canvases = []
        self.spans, self.hover_k = [], None
        pos = 0
        scanning = self.scansion_on and bool(self.metres)
        room = t.winfo_width() - 2 * int(t.cget("padx")) if t.winfo_width() > 100 else 10 ** 6

        def ins(s, tags=()):
            nonlocal pos
            if s:
                t.insert("end", s, tags)
                pos += len(s)

        a, b = self.pages[self.page]
        prev_parts = None
        inline_sp = None
        first_line = True
        for i in range(a, b):
            seq, cite, kind, text, toks = self.passages[i]
            if kind == "h":
                ins(text + "\n", ("head",))
                continue
            if kind == "sp":
                if self.verse:
                    ins(text + "\n", ("sp",))
                else:
                    inline_sp = text
                continue
            if kind == "l":
                tag = "l"
                n = cite.rsplit(".", 1)[-1]
                show = first_line or (n.isdigit() and int(n) % 5 == 0)
                row = self._marks_row(i, text, room) if scanning else None
                if row:
                    at = t.index("end-1c")
                    t.window_create(at, window=self._marks_canvas(row), align="bottom")
                    t.tag_add("scanrow", at)  # the row's spacing comes from its first place
                    pos += 1                  # an embedded window takes one place in the text
                    ins("\n", ("scanrow",))
                ins("\t" + (n if show else "") + "\t", (tag, "lnum") + (("lscan",) if row else ()))
                first_line = False
            else:
                tag = "p"
                parts = cite.split(".") if cite else None
                if parts and parts != prev_parts:
                    full = prev_parts is None or parts[:-1] != prev_parts[:-1]
                    ins((cite if full else parts[-1]) + "  ", (tag, "cite"))
                prev_parts = parts or prev_parts
                if inline_sp:
                    ins(inline_sp + "  ", (tag, "spin"))
                    inline_sp = None
            # the sections that start inside the paragraph, each shown before its first word
            marks = self.sections.get(seq, []) if kind == "p" else []
            cur, mi = 0, 0
            for s0, e0, lid, mid in toks:
                if s0 < cur:
                    continue
                while mi < len(marks) and marks[mi][0] <= s0:
                    at = max(marks[mi][0], cur)
                    ins(text[cur:at], (tag,))
                    ins(marks[mi][1] + " ", (tag, "cite"))
                    cur, mi = at, mi + 1
                ins(text[cur:s0], (tag,))
                info = self._token_info(i, s0, e0, lid, mid, text)
                start = pos
                ins(text[s0:e0], (tag, info["tag"]))
                self.spans.append((start, pos, info))
                cur = e0
            for at, n in marks[mi:]:
                at = max(at, cur)
                ins(text[cur:at], (tag,))
                ins(n + " ", (tag, "cite"))
                cur = at
            ins(text[cur:] + "\n", (tag,))
            if marks:                     # the next paragraph's cite shows only if it's another
                prev_parts = with_section(cite, marks[-1][1]).split(".")
        t.configure(state="disabled")
        self.starts = [sp[0] for sp in self.spans]
        self._legend()
        if self.sel:
            k = self._find(self.sel["pidx"], self.sel["start"])
            if k is not None:
                self.sel = self.spans[k][2]
                self._mark("selw", k)
                self._show_word(self.sel, keep_dict=True)
            else:
                self.sel = None
                self._show_word(None)

    def _scan(self, pidx: int, text: str):
        if pidx not in self._scans:
            if self.lang == "la":
                g, index = self._group_of.get(pidx, ("", 0))
                self._scans[pidx] = latin_meter.scan_line(self._marked(pidx), self._metres_of(g), index)
            else:
                self._scans[pidx] = meter.scan_line(text, self.metres)
        return self._scans[pidx]

    def _marked(self, pidx: int) -> str:
        """A Latin line with the long vowels its words' headwords show (for scansion)."""
        _, _, _, text, toks = self.passages[pidx]
        return latin_meter.mark_line(text, [(s0, e0, self.lemmas.get(lid, ("",))[0])
                                            for s0, e0, lid, _ in toks])

    def _metres_of(self, group: str) -> list[str]:
        """A Latin poem's metres (or a book's), worked out the first time they're needed."""
        if group not in self._group_metres:
            self._group_metres[group] = latin_meter.detect([self._marked(i) for i in self._groups.get(group, [])])
        return self._group_metres[group]

    def _describe_metres(self) -> str:
        """The metre of the text (Latin: of the poems on this page)."""
        if self.lang != "la":
            return meter.describe(self.metres)
        a, b = self.pages[self.page]
        names = []
        for g in dict.fromkeys(self._group_of[i][0] for i in range(a, b) if i in self._group_of):
            d = latin_meter.describe(self._metres_of(g))
            if d and d not in names:
                names.append(d)
        return " · ".join(names[:3])

    def _marks_row(self, pidx: int, text: str, room: int):
        """What goes over a verse line, x from the left of the text area: its feet (or a
        lyric line's parts) as bands {x1, x2, name, signs, final}; each syllable's mark
        (x, '–', '⏑' or '×', its foot); and the caesura's x. None when the line doesn't
        scan or wouldn't fit on one screen line."""
        sc = self._scan(pidx, text)
        if sc is None:
            return None
        f, x0 = self._vfont, self._verse_x0
        if x0 + f.measure(text) > room:
            return None
        widths: dict[int, int] = {}

        def x(i: int) -> int:
            if i not in widths:
                widths[i] = f.measure(text[:i])
            return widths[i]

        def boundary(i: int) -> int:
            """Where a foot beginning at offset i starts: mid-gap, when it starts a word."""
            if text[i].isspace():
                return x0 + (x(i) + x(i + 1)) // 2
            if i > 0 and text[i - 1].isspace():
                return x0 + (x(i - 1) + x(i)) // 2
            return x0 + x(i)

        metre, sylls = sc.metre, sc.syllables
        last = len(sylls) - 1
        groups: list[list[int]] = []
        for k, syl in enumerate(sylls):
            if not groups or (syl.first_in_slot and (metre.feet or syl.slot in metre.bars)):
                groups.append([])
            groups[-1].append(k)
        feet, marks = [], []
        for n, g in enumerate(groups):
            first = sylls[g[0]]
            x1 = boundary(first.onset) if n else x0 + x(first.onset)
            if n + 1 < len(groups):
                x2 = boundary(sylls[groups[n + 1][0]].onset)
            else:                               # to the end of the last word
                e = sylls[g[-1]].end
                while e < len(text) and (text[e].isalnum() or unicodedata.combining(text[e])):
                    e += 1
                x2 = x0 + x(e)
            signs = ["X" if k == last or sylls[k].anceps else sylls[k].length for k in g]
            pat = "".join(signs)
            name = FOOT_NAMES.get(pat.replace("X", "L") if len(pat) > 1 else pat, "foot") if metre.feet else ""
            for k, sign in zip(g, signs):
                syl = sylls[k]
                marks.append((x0 + (x(syl.start) + x(syl.end)) // 2, "×" if sign == "X" else meter.MARK[sign], n))
            feet.append({"x1": x1, "x2": x2, "name": name, "final": g[-1] == last,
                         "signs": " ".join("×" if sign == "X" else meter.MARK[sign] for sign in signs)})
        cx = None if sc.caesura is None else x0 + (x(sc.caesura) + x(sc.caesura + 1)) // 2
        return {"feet": feet, "marks": marks, "caesura": cx, "by_foot": metre.feet}

    def _marks_canvas(self, row) -> tk.Canvas:
        """A strip as wide as the line: each foot a rounded band of its own, with a gap
        before the next, tinted by the kind of foot (dactyl violet, spondee teal, any
        other grey; a lyric line's parts all violet); on the bands a bar for a long
        syllable, a cup for a short one, × for one that may be either; and an orange
        double line at the caesura. Pointing at a foot names it in the status line."""
        s, size, t = self.s, self.font_size, self.text
        h = max(12, int(size * 0.8 * s))
        feet, marks = row["feet"], row["marks"]
        width = (feet[-1]["x2"] if feet else 0) + int(size * s)
        c = tk.Canvas(t, width=width, height=h, bg=BG, highlightthickness=0, bd=0, cursor="arrow")
        gap = max(3, round(3.5 * s))            # each side of a boundary
        half = max(4, int(size * 0.3 * s))
        lw = max(2, round(1.8 * s))
        mid = h // 2 + max(1, round(s))
        colors, inside = [], []
        whole = 0
        for n, ft in enumerate(feet):
            color = FOOT_COLORS.get(ft["name"], OTHER_FOOT) if row["by_foot"] else ACCENT_HI
            colors.append(color)
            x1 = ft["x1"] + (gap if n else 0)
            x2 = ft["x2"] - (gap if n + 1 < len(feet) else 0)
            inside.append((x1 + 2, x2 - 2))
            _round_rect(c, x1, 1, x2, h - 1, max(3, round(5 * s)), fill=_mix(BG, color, 0.17 if n % 2 else 0.24),
                        outline="", tags=(f"f{n}",))
            if row["by_foot"]:
                if ft["name"] == "half foot":
                    tip = f"Half foot:  {ft['signs']}"
                else:
                    whole += 1
                    tip = f"Foot {whole}: {ft['name']}   {ft['signs']}"
                if ft["final"] and ft["signs"].endswith("×"):
                    tip += "   (the line's last syllable may be long or short)"
            else:
                tip = f"Part {n + 1} of the line:   {ft['signs']}"
            c.tag_bind(f"f{n}", "<Enter>", lambda e, tip=tip: self.status.config(text=tip))
            c.tag_bind(f"f{n}", "<Leave>", lambda e: self._hint())
        for j, (mx, m, n) in enumerate(marks):
            near = min((abs(mx - marks[i][0]) for i in (j - 1, j + 1)
                        if 0 <= i < len(marks) and marks[i][2] == n), default=4 * half)
            hw = max(3, min(half, near // 2 - 1))       # crowded marks shrink rather than touch
            lo, hi = inside[n]                          # and stay inside their own foot's band
            hw = max(3, min(hw, (hi - lo) // 2))
            mx = min(max(mx, lo + hw), hi - hw)
            color, tag = colors[n], (f"f{n}",)
            if m == "–":
                c.create_line(mx - hw, mid, mx + hw, mid, fill=color, width=lw + 0.6, tags=tag)
            elif m == "⏑":
                r = hw * 0.8
                c.create_arc(mx - r, mid - 1.6 * r, mx + r, mid + 0.4 * r, start=180, extent=180,
                             style="arc", outline=color, width=lw, tags=tag)
            else:
                r = hw * 0.6
                c.create_line(mx - r, mid - r, mx + r, mid + r, fill=color, width=lw, tags=tag)
                c.create_line(mx - r, mid + r, mx + r, mid - r, fill=color, width=lw, tags=tag)
        if row["caesura"] is not None:
            cx = row["caesura"]
            c.create_line(cx - 2, 0, cx - 2, h, fill=WARN, width=max(1, round(s)))
            c.create_line(cx + 1, 0, cx + 1, h, fill=WARN, width=max(1, round(s)))
        # the strip mustn't stop the text scrolling under the mouse
        c.bind("<MouseWheel>", lambda e: (t.yview_scroll(int(-e.delta / 120) * 4, "units"), "break")[1])
        self._scan_canvases.append(c)
        return c

    def _token_info(self, pidx, s0, e0, lid, mid, text) -> dict:
        lemma, lk, lpos = self.lemmas.get(lid, ("", "", ""))
        mpos, feats = self.morphs.get(mid, ("", ""))
        pos = mpos or lpos
        form = text[s0:e0]
        fk = match_key(form)
        seq = self.passages[pidx][0]
        info = {"form": form, "form_key": fk, "seq": seq, "orig_lemma": lemma, "orig_key": lk,
                "orig_pos": pos, "pidx": pidx, "start": s0, "end": e0, "unit": None, "level": None}
        lemma, lk, new_pos, fixed = self.vocab.resolve(lemma, lk, pos, fk, self.urn, seq, s0)
        if fixed:
            tags = [t for l, t in self.lex.morph.analyses(form, loose=True) if match_key(l) == lk]
            feats = shared_feats(tags) if tags else (feats if new_pos == pos else "")
        elif self.lang == "grc":            # the lemmatizer's parse, unless the form can't be that
            new_pos, feats = possible_parse(self.lex.part("grc").morph, form, lk, pos, feats)
        pos = new_pos
        kind = self.vocab.kind(lemma, pos)
        info.update(lemma=lemma, key=lk, pos=pos, feats=feats, fixed=fixed, kind=kind)
        if kind == "word" and lk:
            u = self.vocab.unit_for(lk, form)
            info["unit"], info["level"] = u, self.vocab.level(u)
            info["tag"] = f"L{info['level']}"
        else:
            info["tag"] = {"name": "name", "unrec": "unrec"}.get(kind, "unk")
        return info

    def _legend(self):
        seen: dict[str, int] = {}
        for _, _, info in self.spans:
            if info["unit"]:
                seen[info["unit"]] = info["level"]
        counts = [0] * 5
        for lvl in seen.values():
            counts[lvl] += 1
        for lvl, lbl in enumerate(self.legend):
            lbl.config(text=f"{LEVEL_NAMES[lvl]}  {counts[lvl]}")
        unrec = {info["key"] or info["form_key"] for _, _, info in self.spans if info["kind"] == "unrec"}
        self.unrec_lbl.config(text=f"Not in the dictionaries  {len(unrec)}" if unrec else "")
        total = len(seen)
        known = sum(counts[KNOWN_FROM:])
        incards = sum(counts[1:])
        self.page_cov.config(text=f"This page: {total} different words · {incards} in your cards · "
                                  f"{known} known" if total else "")

    def _find(self, pidx, start) -> int | None:
        for k, (_, _, info) in enumerate(self.spans):
            if info["pidx"] == pidx and info["start"] == start:
                return k
        return None

    def cards_changed(self):
        """Cards were added, edited or reviewed: recolour if anything changed."""
        if (self.app.store.version, self.lib.stamp) != self._stamp:
            y = self.text.yview()[0]
            self.render()
            self.text.yview_moveto(y)

    # ------------------------------------------------------------ mouse
    def _token_at(self, x, y) -> int | None:
        t = self.text
        idx = t.index(f"@{x},{y}")
        bb = t.bbox(idx)
        if not bb or not (bb[0] - 1 <= x <= bb[0] + bb[2] + 1 and bb[1] <= y <= bb[1] + bb[3]):
            return None
        r = t.count("1.0", idx, "indices")      # counts the scansion strips, as "+Nc" does
        off = (r[0] if isinstance(r, tuple) else r) or 0
        k = bisect.bisect_right(self.starts, off) - 1
        if k >= 0 and self.spans[k][0] <= off < self.spans[k][1]:
            return k
        return None

    def _mark(self, tag, k):
        t = self.text
        t.tag_remove(tag, "1.0", "end")
        if k is not None:
            a, b, _ = self.spans[k]
            t.tag_add(tag, f"1.0+{a}c", f"1.0+{b}c")

    def _set_hover(self, k):
        if k == self.hover_k:
            return
        self.hover_k = k
        self._mark("hover", k)
        if k is None:
            self._hint()
            return
        info = self.spans[k][2]
        bits = [info["form"]]
        if info["lemma"] and match_key(info["lemma"]) != match_key(info["form"]):
            bits.append(f"→ {info['lemma']}")
        parse = describe_morph(info["pos"], info["feats"], self.lang) if info["pos"] else ""
        if parse:
            bits.append(parse)
        if info["unit"]:
            g = self.lex.short(info["lemma"]) or ""
            if g:
                bits.append(f"“{g}”")
            bits.append(LEVEL_NAMES[info["level"]])
        elif info["kind"] == "name":
            bits.append("(name: not counted)")
        else:
            bits.append("(no dictionary has this headword: right-click to choose it)")
        if info["fixed"]:
            bits.append("headword chosen by you")
        section = self.grammar.pointer(info)
        if section:
            bits.append(section)
        self.status.config(text="   ·   ".join(bits))

    def _hint(self):
        big = self.lex.part(self.lang)
        self.status.config(text=f"Click a word for its dictionary entry · right-click for {big.DICTS[big.BIG]}, "
                                "cards and more · ←/→ turn pages · Ctrl +/− text size")

    def _motion(self, e):
        self._set_hover(self._token_at(e.x, e.y))

    def _click(self, e):
        k = self._token_at(e.x, e.y)
        if k is None:
            return
        self.select(k)

    def select(self, k: int):
        self.sel = self.spans[k][2]
        self._mark("selw", k)
        self._show_word(self.sel)

    def go_to_citation(self, cite):
        """Turn to what a grammar quotes from this text, or to the place it names."""
        import grammar_links
        at = grammar_links.cited_at(self.grammar.cited_text(), cite)
        if at is None:
            self.top.deiconify()
            bring_forward(self.top)
            return
        pidx, start = at[:2]
        toks = self.passages[pidx][4]
        # the word it starts in, or the one after it (a mark between them, an unread word)
        start = next((s0 for s0, e0, lid, _ in toks if e0 > start and lid is not None), start)
        self.go_to(pidx, start)

    def go_to(self, pidx: int, start: int):
        """Turn to a word and select it, as if you'd clicked it (a sentence from a search).
        Your place in the text stays where it was unless you turn a page from there."""
        n = next((k for k, (a, b) in enumerate(self.pages) if a <= pidx < b), None)
        if n is None:
            return
        self.show_page(n, remember=False)
        k = self._find(pidx, start)
        if k is not None:
            self.select(k)
            t, at = self.text, f"1.0+{self.spans[k][0]}c"

            def pixels(a, b):
                r = t.count(a, b, "update", "ypixels")
                return (r[0] if isinstance(r, tuple) else r) or 0

            def place(_=None):
                # a third of the way down, with the lines before it (where its sentence starts) above
                if t.winfo_exists():
                    y, total = pixels("1.0", at), pixels("1.0", "end")
                    if total:
                        t.yview_moveto(max(0.0, (y - t.winfo_height() / 3) / total))
                    t.see(at)

            t.update_idletasks()
            if t.winfo_ismapped():
                place()
            else:                       # a window just opened: once it has its size
                def once(e):
                    t.unbind("<Configure>", bid)
                    place()
                bid = t.bind("<Configure>", once, add="+")
        self.top.deiconify()
        bring_forward(self.top)

    def clear_selection(self):
        self.sel = None
        self._mark("selw", None)
        self._show_word(None)

    def _right_click(self, e):
        k = self._token_at(e.x, e.y)
        if k is None:
            return
        self.select(k)
        info = self.sel
        m = menu(self.top)
        lemma = info["lemma"] or info["form"]
        part = self.lex.part(lang_of(lemma))
        m.add_command(label=f"Look up {lemma}", command=lambda: self.show_dict(lemma, part.SMALL))
        m.add_command(label=f"Open the {part.DICTS[part.BIG]} entry for {lemma}",
                      command=lambda: self.show_dict(lemma, part.BIG))
        m.add_command(label=f"What {self.grammar.name} has on it", command=self.show_grammar)
        if info["unit"]:
            m.add_separator()
            ids = self.vocab.cards.get(info["unit"], [])
            if ids:
                m.add_command(label="Edit its card…", command=lambda: self.edit_card(ids[0]))
                m.add_command(label="Add another card for it…", command=self.add_selected)
            else:
                m.add_command(label=f"Add {self._card_word(info)} to cards…", command=self.add_selected)
            split = self._split_label(info)
            if split:
                m.add_command(label=split, command=self.toggle_split)
        if info["kind"] in ("word", "name", "unrec"):
            m.add_separator()
            m.add_command(label="Choose its headword…" if info["kind"] == "unrec"
                          else "Wrong headword? Choose another…", command=self.fix_headword)
            if info["fixed"]:
                m.add_command(label=f"Back to the lemmatizer's {info['orig_lemma'] or info['form']}",
                              command=self.unfix_headword)
        m.add_separator()
        m.add_command(label="Copy word", command=lambda: self._copy(info["form"]))
        m.add_command(label="Copy sentence", command=lambda: self._copy(self.context(info)[0]))
        m.tk_popup(e.x_root, e.y_root)

    def _copy(self, text):
        self.top.clipboard_clear()
        self.top.clipboard_append(text)

    # ------------------------------------------------------------ side panel
    def _card_word(self, info) -> str:
        k, f = parse_unit(info["unit"]) if info["unit"] else ("", None)
        return info["form"] if f else (info["lemma"] or info["form"])

    def _split_label(self, info) -> str:
        if not info["unit"] or not info["lemma"]:
            return ""
        if norm_form(info["form"]) == norm_form(info["lemma"]):
            return ""
        if self.vocab.is_split(info["key"], info["form"]):
            return f"Count {info['form']} as part of {info['lemma']}"
        return f"Count {info['form']} as a word of its own"

    def _show_word(self, info, keep_dict: bool = False):
        if info is None:
            self.w_form.config(text="")
            self.w_lemma.config(text="Click a word in the text.")
            big = self.lex.part(self.lang)
            self.w_parse.config(text=f"Right-click it to open {big.DICTS[big.BIG]}, add it to your cards, or "
                                     f"count a form like {'tulit' if self.lang == 'la' else 'ἐστί'} as a word "
                                     "of its own.")
            self.w_gloss.config(text="")
            self.w_dot.config(fg=SURFACE)
            self.w_status.config(text="")
            self.card_btn.pack_forget()
            self.split_btn.pack_forget()
            self.fix_btn.pack_forget()
            self._show_side("", keep_dict)
            return
        lemma = info["lemma"] or info["form"]
        self.w_form.config(text=info["form"])
        same = match_key(lemma) == match_key(info["form"])
        mine = "   (your choice)" if info["fixed"] else ""
        self.w_lemma.config(text=("" if same else f"from  {lemma}") + (mine if not same else mine.strip()))
        self.w_parse.config(text=describe_morph(info["pos"], info["feats"], self.lang) if info["pos"] else "")
        self.w_gloss.config(text=self.lex.gloss(lemma) if info["pos"] != "X" else "")
        self.card_btn.pack_forget()
        self.split_btn.pack_forget()
        self.fix_btn.pack_forget()
        if info["kind"] in ("word", "name", "unrec"):
            self.fix_btn.config(text={"unrec": "Choose its headword…", "name": "Not a name? Choose its headword…"}
                                .get(info["kind"], "Wrong headword? Choose another…"))
            self.fix_btn.pack(side="left")
        if info["unit"]:
            lvl = info["level"]
            self.w_dot.config(fg=self.level_colors[lvl] or TEXT)
            ids = self.vocab.cards.get(info["unit"], [])
            self.w_status.config(text=self._card_status(lvl, ids, info))
            self.card_btn.config(text="Edit card" if ids else "Add to cards")
            self.card_btn._command = (lambda: self.edit_card(ids[0])) if ids else self.add_selected
            self.card_btn.pack(side="left")
            split = self._split_label(info)
            irregular = self.vocab.is_split(info["key"], info["form"]) or should_split(
                norm_form(info["form"]), bare(info["lemma"]))
            if split and irregular:          # every form is offered on right-click
                self.split_btn.config(text=split)
                self.split_btn.pack(side="left", padx=(8, 0))
        else:
            self.w_dot.config(fg=SURFACE)
            self.w_status.config(text="A name: left out of the word counts." if info["kind"] == "name"
                                 else f"No dictionary has the headword “{lemma}”, so this word is left out "
                                      "of the counts. Choose the right one:")
        self._show_side(lemma, keep_dict)

    def _show_side(self, word: str, keep: bool):
        """The open tab of the side panel, for the word chosen."""
        if self.side_tab == "grammar":
            self.dict_word = word
            self.grammar.show(self.sel, keep)
        elif not keep:
            self.show_dict(word, self.dict_name)

    def show_grammar(self):
        """The Grammar tab, at the chosen word's sections (or the page's quotations)."""
        self.side_tab = "grammar"
        self._dict_chips()
        self.grammar.frame.tkraise()
        self.grammar.show(self.sel)

    def _card_status(self, lvl: int, ids: list[int], info) -> str:
        k, f = parse_unit(info["unit"])
        what = f"{info['form']} (counted on its own)" if f else (info["lemma"] or info["form"])
        if not ids:
            return f"{what}: not in your cards yet."
        card = self.app.store.get(ids[0])
        if card is None:
            return LEVEL_NAMES[lvl]
        deck = card.deck.replace("::", " › ")
        if card.sched.state == "new":
            when = "not studied yet"
        else:
            gap = card.sched.due - time.time()
            when = "due now" if gap <= 0 else f"next review in {scheduler.format_gap(gap)}"
        more = f" (+{len(ids) - 1} more)" if len(ids) > 1 else ""
        return f"{LEVEL_NAMES[lvl]} · {deck}{more} · {when}"

    def _dict_chips(self):
        """Light the open dictionary's chip; show only the chips of its language."""
        lang = self.lex.for_dict(self.dict_name).LANG
        for c in self.dict_chips.values():
            c.pack_forget()
        self.grammar_chip.pack_forget()
        for k, c in list(self.dict_chips.items()) + [("grammar", self.grammar_chip)]:
            if k != "grammar" and self.lex.for_dict(k).LANG != lang:
                continue
            on = k == "grammar" if self.side_tab == "grammar" else k == self.dict_name
            c.config(bg=SURFACE_HI if on else SURFACE, fg=TEXT if on else MUTED)
            c.pack(side="left", padx=(0, 4))

    def show_dict(self, word: str, dict_name: str):
        # a Greek word in a Latin text (or the other way round) opens its own language's dictionary
        lang = lang_of(word) if word else self.lex.for_dict(dict_name).LANG
        part = self.lex.part(lang)
        if dict_name not in part.DICTS:
            dict_name = part.SMALL
        self.dict_name, self.dict_word = dict_name, word
        if self.side_tab != "dict":
            self.side_tab = "dict"
            self.dict_wrap.tkraise()
        self._dict_chips()
        d = self.dict_text
        d.configure(state="normal")
        d.delete("1.0", "end")
        if not word:
            d.insert("end", "Dictionary entries show here.", ("d_",))
            return
        if not self.lex.available_for(lang):
            which = "Latin" if lang == "la" else "Greek"
            d.insert("end", f"The {which} dictionaries aren't set up yet: set them up on the Dictionaries "
                            "page (Download and set up).", ("d_",))
            return
        entries = self.lex.entries(word, dict_name)
        if not entries:
            other = part.BIG if dict_name == part.SMALL else part.SMALL
            name = self.lex.DICTS[dict_name]
            if self.lex.entries(word, other):
                d.insert("end", f"No {name} entry for {word}. ", ("d_",))
                d.insert("end", f"Showing {self.lex.DICTS[other]}.\n\n", ("d_title",))
                entries = self.lex.entries(word, other)
            else:
                d.insert("end", f"No entry for {word}.", ("d_",))
                near = self.lex.search(word[:max(2, len(word) - 2)], 12, lang)
                if near:
                    d.insert("end", "\n\nClose headwords:\n", ("d_title",))
                    for h in near:
                        d.insert("end", h, ("d_link",))
                        d.insert("end", "   ")
                return
        for n, e in enumerate(entries[:8]):
            if n:
                d.insert("end", "\n\n")
            for text, style in self.lex.runs(e["id"]):
                if style not in ("g", "f", "h") and style not in LATIN_STYLES:
                    d.insert("end", text, (f"d_{style}",))
                    continue
                pos = 0
                for m in word_links(text, style):          # each Greek or Latin word links to its own entry
                    d.insert("end", text[pos:m.start()], (f"d_{style}",))
                    d.insert("end", m.group(), (f"d_{style}", "d_gw"))
                    pos = m.end()
                d.insert("end", text[pos:], (f"d_{style}",))
        d.yview_moveto(0)

    def _dict_link(self, e):
        idx = self.dict_text.index(f"@{e.x},{e.y}")
        rng = self.dict_text.tag_prevrange("d_link", idx + "+1c")
        if rng:
            self.lookup(self.dict_text.get(*rng))

    def _dict_word(self, e):
        d = self.dict_text
        if d.tag_ranges("sel"):
            return
        idx = d.index(f"@{e.x},{e.y}")
        rng = d.tag_prevrange("d_gw", idx + "+1c")
        if rng and d.compare(rng[0], "<=", idx):
            word = clean_word(d.get(*rng))
            choices = word_choices(self.lex, word, 1)
            self.lookup(choices[0][0] if choices else word)

    def lookup(self, word: str):
        word = nfc(word)
        if not word or word == "Look up a word…":
            return
        self.clear_selection()
        self.w_form.config(text=word)
        self.w_lemma.config(text="")
        self.w_parse.config(text="")
        self.w_gloss.config(text=self.lex.gloss(word))
        self.show_dict(word, self.dict_name)

    # ------------------------------------------------------------ actions
    def add_selected(self):
        if self.sel and self.sel["unit"]:
            AddWordDialog(self, self.sel)

    def edit_card(self, card_id: int):
        card = self.app.store.get(card_id)
        if card:
            self.app.open_card_dialog(card=card, on_saved=self.cards_changed)

    def fix_headword(self):
        if self.sel and self.sel["kind"] in ("word", "name", "unrec"):
            FixHeadwordDialog(self, self.sel)

    def unfix_headword(self):
        info = self.sel
        if not info or not info["fixed"]:
            return
        if info["fixed"] == "here":
            self.app.store.set_lemma_fix(info["form_key"], info["orig_key"], None, urn=self.urn,
                                         seq=info["seq"], start=info["start"])
        else:
            self.app.store.set_lemma_fix(info["form_key"], info["orig_key"], None)
        self.app.changed()
        self.cards_changed()

    def toggle_split(self):
        info = self.sel
        if not info or not info["unit"]:
            return
        on = not self.vocab.is_split(info["key"], info["form"])
        self.vocab.set_split(info["key"], info["form"], on)
        self.app.changed()
        self.cards_changed()

    def context(self, info) -> tuple[str, str]:
        """(the sentence a word is in, its citation): the same sentence a search for the
        word shows (concordance.py)"""
        n = len(info["form"])
        sent, at, cite, _ = sentence_around(self.passages, info["pidx"], info["start"], n,
                                            self.pages[self.page], self.sections)
        sent, _ = shorten(sent, [(at, at + n)])
        label = f"{self.author_name}, {self.title_name} {cite}".strip()
        return sent, label

    def page_words(self) -> list[dict]:
        """Words on this page that aren't in your cards, in reading order."""
        seen, out = set(), []
        for _, _, info in self.spans:
            u = info["unit"]
            if u and u not in seen and info["level"] == 0:
                seen.add(u)
                out.append(info)
        return out

    def preread_page(self):
        infos = self.page_words()
        rows = []
        for info in infos:
            front, back = self.vocab.card_text(info["unit"], info["lemma"], info["pos"], info["form"],
                                               info["feats"])
            rows.append({"unit": info["unit"], "front": front, "back": back, "count": None})
        title = self.work["title"]
        PreReadDialog(self.app, self.top, f"Words on {self.title_name} {self.labels[self.page]}", rows,
                      f"Pre-read::{title}", on_done=self.cards_changed)

    def zoom(self, d: int):
        self.font_size = max(11, min(30, self.font_size + d))
        self.app.store.set_setting("reader_font", self.font_size)
        y = self.text.yview()[0]
        self._configure_text()
        if self.scansion_on and self.metres:
            self.render()              # the marks are placed by measuring the text
        self.text.yview_moveto(y)

    def toggle_scansion(self):
        self.scansion_on = not self.scansion_on
        self.app.store.set_setting("reader_scansion", "1" if self.scansion_on else "0")
        self._scan_btn_text()
        y = self.text.yview()[0]
        self.render()
        self.text.yview_moveto(y)

    def _scan_btn_text(self):
        self.scan_btn.config(text="Scansion: on" if self.scansion_on else "Scansion: off")

    def toggle_colors(self):
        self.colors_on = not self.colors_on
        self.app.store.set_setting("reader_colors", "1" if self.colors_on else "0")
        self._color_btn_text()
        self._configure_text()

    def colors_changed(self):
        """Your colours were changed in Settings: use them."""
        self.level_colors = level_colors(self.app.store)
        for lvl, dot in enumerate(self.legend_dots):
            dot.config(fg=self.level_colors[lvl] or TEXT)
        self._configure_text()

    def _color_btn_text(self):
        self.color_btn.config(text="Colours: on" if self.colors_on else "Colours: off")

    def _nav_key(self, e, d):
        if isinstance(e.widget, (tk.Entry, ttk.Combobox)):
            return
        self.show_page(self.page + d)
        return "break"

    @property
    def places(self):
        """(where each passage starts, the sections in order, where each starts, the text's
        length): see manuscripts.text_places. Worked out the first time it's wanted."""
        if self._places is None:
            self._places = manuscripts.text_places(self.passages, self.sections)
        return self._places

    def place(self) -> int:
        """Where the page you're on starts, in letters into the text."""
        starts = self.places[0]
        a = self.pages[self.page][0] if self.pages else 0
        return starts[a] if a < len(starts) else self.places[3]

    def open_manuscript(self):
        from manuscript import ManuscriptWindow
        ManuscriptWindow.show(self.app, self.urn, near=self.top)

    def close(self):
        self.lib.set_position(self.urn, self.saved_page)
        self.app.readers.pop(self.urn, None)
        ms = getattr(self.app, "manuscript_window", None)
        if ms is not None and ms.urn == self.urn and ms.top.winfo_exists():
            ms.close()                  # its manuscript goes with it
        self.top.destroy()


# ---------------------------------------------------------------- dialogs

class AddWordDialog:
    """Add a word from the reader to the cards. The back starts with a short
    gloss, then the form you met with its parse, then the sentence."""

    def __init__(self, reader: Reader, info: dict):
        self.reader, self.info = reader, info
        app = self.app = reader.app
        s = app.scale
        vocab = reader.vocab
        front, gloss = vocab.card_text(info["unit"], info["lemma"], info["pos"], info["form"], info["feats"])
        sent, cite = reader.context(info)
        lines = [gloss or "(no short definition: see the dictionary)"]
        extra = []
        parse = describe_morph(info["pos"], info["feats"], reader.lang) if info["feats"] else ""
        if match_key(info["form"]) != match_key(info["lemma"] or "") and parse:
            extra.append(f"{info['form']}: {parse.split(' · ', 1)[-1]}")
        if sent:
            extra.append(f"“{sent}” ({cite})")
        back = "\n".join(lines + ([""] + extra if extra else []))

        top = self.top = tk.Toplevel(reader.top, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Add to cards")
        top.transient(reader.top)
        top.columnconfigure(0, weight=1)
        tk.Label(top, text="Deck", bg=BG, fg=MUTED, font=F_LABEL).grid(row=0, column=0, sticky="w")
        default = app.store.setting("reading_deck") or f"Reading::{reader.work['title']}"
        decks = app.store.decks()
        self.deck = ttk.Combobox(top, values=([default] if default not in decks else []) + decks,
                                 font=("Segoe UI", 11))
        self.deck.set(default)
        self.deck.grid(row=1, column=0, sticky="ew", pady=(4, 14))
        tk.Label(top, text="Front", bg=BG, fg=MUTED, font=F_LABEL).grid(row=2, column=0, sticky="w")
        self.front = text_box(top, 2)
        self.front.configure(font=(reader.family, 14))
        self.front.grid(row=3, column=0, sticky="ew", pady=(4, 14))
        self.front.insert("1.0", front)
        tk.Label(top, text="Back", bg=BG, fg=MUTED, font=F_LABEL).grid(row=4, column=0, sticky="w")
        self.back = text_box(top, 8)
        self.back.configure(font=(reader.family, 12))
        self.back.grid(row=5, column=0, sticky="nsew", pady=(4, 6))
        self.back.insert("1.0", back)
        top.rowconfigure(5, weight=1)
        self.status = tk.Label(top, text="Edit anything before saving · Ctrl+Enter saves", bg=BG, fg=MUTED,
                               font=F_SMALL)
        self.status.grid(row=6, column=0, sticky="w", pady=(0, 10))
        bar = tk.Frame(top, bg=BG)
        bar.grid(row=7, column=0, sticky="e")
        FlatButton(bar, "Cancel", top.destroy, kind="ghost").pack(side="left", padx=(0, 8))
        FlatButton(bar, "Add card", self.save, kind="primary").pack(side="left")
        top.bind("<Control-Return>", lambda e: (self.save(), "break")[1])
        top.bind("<Escape>", lambda e: top.destroy())
        place_center(top, int(560 * s), int(520 * s), reader.top)
        style_window(top)
        bring_forward(top, self.back)

    def save(self):
        front = self.front.get("1.0", "end").strip()
        back = self.back.get("1.0", "end").strip()
        deck = self.deck.get().strip() or "Default"
        if not front or not back:
            self.status.config(text="Both sides need some text.", fg=WARN)
            return
        self.app.store.add(front, back, deck, word=self.info["unit"])
        self.app.store.set_setting("reading_deck", deck)
        self.top.destroy()
        self.app.changed()
        self.reader.cards_changed()


class FixHeadwordDialog:
    """Choose the headword of a word the lemmatizer got wrong (or couldn't
    place): from what Morpheus (Whitaker's Words for Latin) says the form can be,
    or from the dictionary.
    The choice applies wherever the lemmatizer read this form the same way,
    or to just this one word."""

    def __init__(self, reader: Reader, info: dict):
        self.reader, self.info = reader, info
        app = self.app = reader.app
        lex = self.lex = reader.lex
        s = app.scale
        fam = reader.family
        form, orig = info["form"], info["orig_lemma"] or info["form"]
        self.cands = lex.candidates(form)               # [(lemma, pos, gloss)]
        self.rows: list[tuple[str, str, str]] = []
        self.choice: tuple[str, str] | None = None

        top = self.top = tk.Toplevel(reader.top, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Choose the headword")
        top.transient(reader.top)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(4, weight=1)
        tk.Label(top, text=form, bg=BG, fg=TEXT, font=(fam, 20, "bold"), anchor="w").grid(
            row=0, column=0, sticky="ew")
        if info["orig_pos"] == "X" or not lex.known(orig):
            said = f"The lemmatizer read it as {orig}, which no dictionary has."
        else:
            said = f"The lemmatizer read it as {orig}."
        if info["fixed"]:
            said += f" You chose {info['lemma']}" + (" for this word." if info["fixed"] == "here" else ".")
        tk.Label(top, text=said, bg=BG, fg=TEXT_DIM, font=F_UI, anchor="w", justify="left",
                 wraplength=int(520 * s)).grid(row=1, column=0, sticky="ew", pady=(2, 12))

        bar = tk.Frame(top, bg=BG)
        bar.grid(row=2, column=0, sticky="ew")
        self.search = entry(bar)
        self.search.configure(font=(fam, 12))
        self.search.pack(side="left", fill="x", expand=True, ipady=4, ipadx=6)
        self.search.bind("<KeyRelease>", lambda e: self._fill())
        self.hint = tk.Label(top, bg=BG, fg=MUTED, font=F_SMALL, anchor="w")
        self.hint.grid(row=3, column=0, sticky="ew", pady=(6, 4))

        wrap = tk.Frame(top, bg=BG)
        wrap.grid(row=4, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        lb = self.list = tk.Listbox(wrap, bg=SURFACE, fg=TEXT, selectbackground=ACCENT,
                                    selectforeground="#FFFFFF", font=(fam, 12), relief="flat", bd=0,
                                    highlightthickness=0, activestyle="none", height=9)
        lb.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=lb.yview)
        sb.grid(row=0, column=1, sticky="ns")
        lb.configure(yscrollcommand=sb.set)
        lb.bind("<<ListboxSelect>>", lambda e: self._pick())
        lb.bind("<Double-Button-1>", lambda e: self.save())

        self.is_name = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="It's a name: leave it out of the word counts", variable=self.is_name,
                        command=self._name_toggled, style="TCheckbutton").grid(row=5, column=0, sticky="w",
                                                                              pady=(10, 0))

        tk.Label(top, text="Use it", bg=BG, fg=MUTED, font=F_LABEL).grid(row=6, column=0, sticky="w",
                                                                       pady=(12, 2))
        n = self._occurrences()
        self.scope = tk.StringVar(value="here" if info["fixed"] == "here" else "everywhere")
        ttk.Radiobutton(top, text=f"Everywhere the lemmatizer read {form} as {orig}"
                                  + (f" ({n:,} times in your texts)" if n > 1 else ""),
                        value="everywhere", variable=self.scope, style="TCheckbutton").grid(
            row=7, column=0, sticky="w")
        ttk.Radiobutton(top, text="Only for this word here", value="here", variable=self.scope,
                        style="TCheckbutton").grid(row=8, column=0, sticky="w")

        self.status = tk.Label(top, bg=BG, fg=MUTED, font=F_SMALL, anchor="w")
        self.status.grid(row=9, column=0, sticky="ew", pady=(10, 6))
        foot = tk.Frame(top, bg=BG)
        foot.grid(row=10, column=0, sticky="ew")
        if info["fixed"]:
            FlatButton(foot, "Back to the lemmatizer's", self.reset, kind="ghost").pack(side="left")
        FlatButton(foot, "Save", self.save, kind="primary").pack(side="right")
        FlatButton(foot, "Cancel", top.destroy, kind="ghost").pack(side="right", padx=(0, 8))
        top.bind("<Return>", lambda e: self.save())
        top.bind("<Escape>", lambda e: top.destroy())
        self._fill()
        place_center(top, int(580 * s), int(620 * s), reader.top)
        style_window(top)
        bring_forward(top, self.search)

    def _occurrences(self) -> int:
        lib, info = self.reader.lib, self.info
        lid = lib.lemma_keys().get(info["orig_key"]) or next(
            (i for i, (_, k, _) in lib.lemmas().items() if k == info["orig_key"]), None)
        if lid is None or lib.db is None:
            return 0
        row = lib.q("SELECT SUM(count) FROM work_forms WHERE form_key=? AND lemma_id=?",
                    (info["form_key"], lid)).fetchone()
        return row[0] or 0

    def _fill(self):
        q = nfc(self.search.get().strip())
        lb = self.list
        lb.delete(0, "end")
        if q:
            heads = self.lex.search(q, 60, lang_of(q))
            self.rows = [(h, "", self.lex.gloss(h)) for h in heads]
            self.hint.config(text=f"Dictionary headwords starting with {q}" if heads else
                             f"No headword starts with {q}.")
        else:
            self.rows = list(self.cands)
            who = "Whitaker's Words" if lang_of(self.info["form"]) == "la" else "Morpheus"
            self.hint.config(text=f"{who} says it can come from:" if self.rows else
                             f"{who} doesn't know this form. Type the headword above to find it.")
        for lemma, pos, gloss in self.rows:
            label = POS_WORDS.get(pos, "")
            lb.insert("end", f"{lemma}" + (f"   {label}" if label else "") + (f"   {gloss[:70]}" if gloss else ""))
        if self.info["lemma"] and not q:
            for i, (lemma, _, _) in enumerate(self.rows):
                if match_key(lemma) == self.info["key"]:
                    lb.selection_set(i)
                    lb.see(i)
                    self._pick()
                    break

    def _pick(self):
        sel = self.list.curselection()
        if not sel or sel[0] >= len(self.rows):
            return
        lemma, pos, _ = self.rows[sel[0]]
        self.choice = (lemma, pos or self._pos_of(lemma))
        self.is_name.set(False)
        self.status.config(text=f"Chosen: {lemma}", fg=TEXT_DIM)

    def _pos_of(self, lemma: str) -> str:
        """A part of speech for a headword picked from the dictionary."""
        k = match_key(lemma)
        for word in (self.info["form"], lemma):
            tags = [t for l, t in self.lex.morph.analyses(word, loose=True) if match_key(l) == k]
            if tags:
                return MORPH_POS.get(tags[0][:1], "NOUN")
        pos = self.info["orig_pos"]
        return pos if pos not in ("X", "PROPN", "") else "NOUN"

    def _name_toggled(self):
        if self.is_name.get():
            self.list.selection_clear(0, "end")
            self.status.config(text="It will count as a name.", fg=TEXT_DIM)

    def _where(self) -> dict:
        info = self.info
        if self.scope.get() == "here":
            return {"urn": self.reader.urn, "seq": info["seq"], "start": info["start"]}
        return {}

    def _clear_current(self):
        info, store = self.info, self.app.store
        if info["fixed"] == "here":
            store.set_lemma_fix(info["form_key"], info["orig_key"], None, urn=self.reader.urn,
                                seq=info["seq"], start=info["start"])
        elif info["fixed"]:
            store.set_lemma_fix(info["form_key"], info["orig_key"], None)

    def save(self):
        info = self.info
        if self.is_name.get():
            lemma = info["orig_lemma"] or info["form"]
            choice = (lemma[:1].upper() + lemma[1:], "PROPN")
        elif self.choice:
            choice = self.choice
        else:
            self.status.config(text="Pick a headword from the list first (or tick “It's a name”).", fg=WARN)
            return
        self._clear_current()
        self.app.store.set_lemma_fix(info["form_key"], info["orig_key"], nfc(choice[0]), choice[1],
                                     **self._where())
        self._done()

    def reset(self):
        self._clear_current()
        self._done()

    def _done(self):
        self.top.destroy()
        self.app.changed()
        self.reader.cards_changed()
        k = self.reader._find(self.info["pidx"], self.info["start"])
        if k is not None:
            self.reader.select(k)


POS_WORDS = {"NOUN": "noun", "VERB": "verb", "ADJ": "adjective", "ADV": "adverb", "PRON": "pronoun",
             "DET": "article", "ADP": "preposition", "CCONJ": "conjunction", "SCONJ": "conjunction",
             "PART": "particle", "NUM": "numeral", "INTJ": "interjection"}


class PreReadDialog:
    """Make cards for a list of words before reading. Every row starts ticked;
    click a row to untick it."""

    def __init__(self, app, parent, title: str, rows: list[dict], deck: str, on_done=None,
                 preselect: int | None = None):
        self.app, self.rows, self.on_done = app, rows, on_done
        s = app.scale
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Pre-read")
        top.transient(parent)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(3, weight=1)
        tk.Label(top, text=title, bg=BG, fg=TEXT, font=("Segoe UI Semibold", 13), anchor="w"
                 ).grid(row=0, column=0, sticky="ew")
        tk.Label(top, text="Words you don't have cards for yet, most useful first. Click a row to tick or "
                           "untick it, then add the ticked ones as new cards.", bg=BG, fg=MUTED, font=F_UI, anchor="w",
                 justify="left", wraplength=int(600 * s)).grid(row=1, column=0, sticky="ew", pady=(2, 10))
        deckrow = tk.Frame(top, bg=BG)
        deckrow.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        tk.Label(deckrow, text="Deck", bg=BG, fg=MUTED, font=F_LABEL).pack(side="left")
        decks = app.store.decks()
        self.deck = ttk.Combobox(deckrow, values=([deck] if deck not in decks else []) + decks,
                                 font=("Segoe UI", 11), width=40)
        self.deck.set(deck)
        self.deck.pack(side="left", padx=(10, 0), fill="x", expand=True)

        wrap = tk.Frame(top, bg=BG)
        wrap.grid(row=3, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        cols = ("front", "back", "count")
        t = self.tree = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="none")
        t.heading("front", text="Front", anchor="w")
        t.heading("back", text="Back", anchor="w")
        t.heading("count", text="Times", anchor="e")
        t.column("front", width=int(200 * s), anchor="w")
        t.column("back", width=int(330 * s), anchor="w")
        t.column("count", width=int(60 * s), anchor="e", stretch=False)
        t.tag_configure("off", foreground="#5E606B")
        t.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        sb.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=sb.set)
        self.on = set()
        for i, r in enumerate(rows):
            t.insert("", "end", iid=str(i))
            self._set(i, preselect is None or i < preselect)
        t.bind("<ButtonRelease-1>", self._toggle)

        bar = tk.Frame(top, bg=BG)
        bar.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        FlatButton(bar, "All", lambda: self._all(True), kind="ghost", font=F_SMALL).pack(side="left")
        FlatButton(bar, "None", lambda: self._all(False), kind="ghost", font=F_SMALL).pack(side="left")
        self.add_btn = FlatButton(bar, "", self.save, kind="primary")
        self.add_btn.pack(side="right")
        FlatButton(bar, "Cancel", top.destroy, kind="ghost").pack(side="right", padx=(0, 8))
        self._count()
        top.bind("<Escape>", lambda e: top.destroy())
        place_center(top, int(680 * s), int(620 * s), parent)
        style_window(top)
        bring_forward(top)

    def _set(self, i, on):
        r = self.rows[i]
        (self.on.add if on else self.on.discard)(i)
        self.tree.item(str(i), values=(("☑ " if on else "☐ ") + r["front"], r["back"] or "—",
                                       "" if r["count"] is None else r["count"]),
                       tags=() if on else ("off",))

    def _toggle(self, e):
        iid = self.tree.identify_row(e.y)
        if iid:
            i = int(iid)
            self._set(i, i not in self.on)
            self._count()

    def _all(self, on):
        for i in range(len(self.rows)):
            self._set(i, on)
        self._count()

    def _count(self):
        n = len(self.on)
        self.add_btn.config(text=f"Add {n} card{'s' if n != 1 else ''}")

    def save(self):
        deck = self.deck.get().strip() or "Default"
        now = time.time()
        added = 0
        for i in sorted(self.on):
            r = self.rows[i]
            back = r["back"] or "(see the dictionary)"
            self.app.store.add(r["front"], back, deck, now=now + added * 1e-3, commit=False,
                               word=r["unit"])
            added += 1
        self.app.store._commit()
        self.top.destroy()
        self.app.changed()
        if self.on_done:
            self.on_done()
