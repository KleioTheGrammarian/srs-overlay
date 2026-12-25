"""The reader: a Greek or Latin text with every word coloured by how well you know it, or by its case.

Hover a word for its parse; click it for its dictionary entry, or on the Grammar
tab what Smyth (Allen and Greenough for Latin) has on it (grammar_tab.py);
right-click to open LSJ (Lewis & Short for Latin), add it to your cards, count a
form (ἐστί, tulit) as a word of its own, or choose its headword when the
lemmatizer got it wrong. Words whose headword no dictionary has are underlined
and left out of the counts.

Drag over some of the text and right-click it to highlight it or write a note on it (reader_notes.py), or to save it as
a quote (texts/quotes.py), which goes on the Library page's Saved Quotes tab (library_quotes.py).

The time on each page goes in the reading log, and what's finished is marked at the end of it (reader_progress.py).
"""
from __future__ import annotations

import time
import tkinter as tk
import tkinter.font as tkfont
from collections import Counter
from tkinter import ttk

from scriptorium.core.look import pick
from scriptorium.core.vocab import (KNOWN_FROM, LEVEL_HINTS, LEVEL_NAMES, ToLearn, case_colors, level_colors,
                                    pos_colors)
from scriptorium.importing.other_edition import folder_of
from scriptorium.jobs.models import can_read_again, check_model
from scriptorium.lang import grade
from scriptorium.lang.languages import LANGUAGES, match_key
from scriptorium.lang.parses import CASE_NAMES, WORD_CLASSES, describe_morph, word_classes
from scriptorium.manuscripts import catalogue as manuscripts
from scriptorium.notebook.nodes import Things
from scriptorium.notebook.nodes.reading import sentences_at
from scriptorium.notebook.nodes.texts import between
from scriptorium.texts import old_copies, translations
from scriptorium.texts.moves import moves, page_now
from scriptorium.texts.passages import cite_at, is_verse, page_label, with_section
from scriptorium.texts.quotes import Excerpt, Quote, excerpt, locate, whole_words
from scriptorium.texts.scansion import text_metres
from scriptorium.ui import keys
from scriptorium.ui.compare_window import edition_name, editions_of
from scriptorium.ui.dialogs import ask_text, bring_forward, style_window, within_screen
from scriptorium.ui.import_dialog import ImportDialog
from scriptorium.ui.line_box import LineBox
from scriptorium.ui.find_bar import FOUND, FOUND_NOW, FindBar
from scriptorium.ui.graph.send import add_send
from scriptorium.ui.platform import bind_right_click
from scriptorium.ui.reader_dialogs import Offer, PreReadDialog
from scriptorium.ui.reader_notes import ReaderNotes
from scriptorium.ui.reader_progress import Progress
from scriptorium.ui.scansion_strips import ScansionStrips
from scriptorium.ui.text_words import TextWords, word_at
from scriptorium.ui.theme import (ACCENT_HI, BG, F_SMALL, F_UI, MUTED, SELECT_BG, SURFACE, SURFACE_HI, TEXT, TEXT_DIM,
                                  FitLabel, FlatButton, menu, room_taken, shortened, ui_font, ui_semibold)
from scriptorium.ui.word_panel import WordPanel

DRAG_BG = pick("#51459A", "#C3B4FF")    # what's selected by dragging
# what words are coloured by, as the reader_colors setting has it and as the Colours button says it, in the
# order the button goes through them
BY_LEVEL, BY_CASE, BY_POS, PLAIN = "1", "2", "3", "0"
COLOR_MODES = {BY_LEVEL: "level", BY_CASE: "case", BY_POS: "part of speech", PLAIN: "off"}
# the parts of speech, as the legend over the text names them when words are coloured by them
POS_SHORT = {"NOUN": "Noun", "PROPN": "Name", "PRON": "Pron.", "ADJ": "Adj.", "DET": "Art.", "NUM": "Num.",
             "VERB": "Verb", "ADV": "Adv.", "ADP": "Prep.", "CONJ": "Conj.", "PART": "Part.", "INTJ": "Interj."}
# what's said over a copy that an older version made, by what it got wrong (see Library.outdated)
OUTDATED = {old_copies.LETTERS: "kept only the first section letter of each paragraph (a, but not b, c…)",
            old_copies.SPEECHES: "can have left out some of its speeches",
            old_copies.PASSAGES: "left out some of it",
            old_copies.NUMBERS: "left out some of its line or section numbers",
            old_copies.TWICE: "has some words in it twice (an abbreviation, then what it stands for)"}


class Reader(TextWords):
    """One text's window. The text is in `text`, a page at a time; `spans` has every word on the page."""

    def __init__(self, app, urn: str):
        super().__init__(app, urn)
        s = self.s
        self.page = min(self.lib.position(urn), len(self.pages) - 1)
        self.saved_page = self.page         # your place, kept when the window closes (see go_to)
        self._set_out()
        self.scansion_on = self.app.store.setting("reader_scansion") == "1"
        self.font_size = self.app.store.setting_int("reader_font")
        self.case_colors = case_colors(self.app.store)          # yours, or the usual ones
        self.pos_colors = pos_colors(self.app.store)
        mode = self.app.store.setting("reader_colors")
        self.color_mode = mode if mode in COLOR_MODES else BY_LEVEL
        self.runs: list[tuple[int, int, int, int]] = []      # the text itself on the page (see render), and
        self.shown: dict[tuple[int, int], int] = {}     # where each passage and section on it starts (see where)
        self.alone: list[tuple[int, int, int]] | None = None    # what's shown, if it isn't the page (LineBox.alone)
        self.hover_k: int | None = None
        self.notes = ReaderNotes(self)
        self.progress = Progress(self)
        self._stamp = None
        self._said_until = 0.0              # how long what say() said stays at the bottom

        top = self.top = tk.Toplevel(app.root, bg=BG)
        top.title(", ".join(filter(None, (self.author_name, self.title_name))))
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(3, weight=1)
        top.minsize(*within_screen(top, int(900 * s), int(560 * s)))
        self._build_header()
        self._build_legend()
        self._build_old_bar()
        self._build_body()
        self.notes.make_box(top, row=4, column=0, sticky="ew", pady=(0, int(1 * s)))
        self.find_bar = FindBar(self, top, row=5, column=0, sticky="ew")
        self.status = tk.Label(top, bg=SURFACE, fg=TEXT_DIM, font=F_UI, anchor="w",
                               padx=int(16 * s), pady=int(6 * s))
        self.status.grid(row=6, column=0, sticky="ew")
        self._hinted = None                 # the hint, while that's what it says
        self.status.bind("<Configure>", lambda e: self.hint() if self.status.cget("text") == self._hinted else None)
        self.hint()
        keys.follow(self.status, lambda: self.hint() if self.status.cget("text") == self._hinted else None)

        for action, do in (("reader.back", lambda e: self._nav_key(e, -1)), ("reader.next", lambda e: self._nav_key(e, 1)),
                           ("every.larger", lambda e: self.zoom(1)), ("every.smaller", lambda e: self.zoom(-1)),
                           ("reader.goto", lambda e: self.line_box.box.focus_set()),
                           ("every.find", lambda e: (self.find_bar.open(), "break")[1]),
                           ("reader.sheet", lambda e: (self.reading_sheet(), "break")[1]),
                           ("every.close", lambda e: self.close())):
            keys.bind(top, action, do)
        top.bind("<Escape>", lambda e: self.clear_selection())

        w, h = within_screen(top, int(1320 * s), int(860 * s))
        top.geometry(f"{w}x{h}+{max(0, (top.winfo_screenwidth() - w) // 2)}"
                     f"+{max(0, (top.winfo_screenheight() - h) // 3)}")
        style_window(top)
        self.show_page(self.page)
        self._check_copy()
        self.progress.start()
        bring_forward(top)

    def _set_out(self):
        """What follows from the whole text: whether it's verse, its metres, and what each page covers."""
        self.verse = is_verse(self.passages)
        self.metres = text_metres(self.passages, self.lang, self.verse, self.lemmas, self.pages[self.page], self.morphs)
        self._places = None                          # where each passage and section starts
        self.labels = [page_label(self.passages, a, b, self.sections) for a, b in self.pages]

    def _read_again(self):
        """The text was imported again while it was open: show it as it is now, at the same place."""
        self.clear_selection()
        self.progress.leave()
        before, page, saved = self.passages, self.page, self.saved_page
        self.read()
        runs = moves(before, self.passages)
        self.page, self.saved_page = (page_now(before, self.passages, runs, n) for n in (page, saved))
        self._set_out()
        self.notes.reload()
        self.progress.new_text()
        self.name_pages()
        self.line_box.new_text()
        self.find_bar.new_text()
        self.panel.grammar.new_text()
        self.show_page(self.page)
        for name in ("translation_window", "compare_window"):
            if w := self._beside(name):
                w.new_text()

    def _check_copy(self):
        """Say over the text if an older version of the importer left something out of this copy of it, and offer to
        read it again."""
        def show(_=None):
            if not self.top.winfo_exists():
                return
            work = self.lib.work(self.urn)
            wrong = self.lib.outdated().get(self.urn)
            if work is None or not wrong:
                self.old_bar.grid_remove()
                return
            text = f"An older version of Scriptorium imported this copy, and it {OUTDATED[wrong]}."
            if can_read_again(self.app, work):
                self.old_btn.pack(side="right", padx=(int(14 * self.s), 0), before=self.old_lbl)
            else:
                self.old_btn.pack_forget()
                model = LANGUAGES[self.lang].model.name
                text += (f" {model} read it but doesn't load now: repair it in Settings, under Reading, then read "
                         "this text again.")
            self.old_lbl.config(text=text)
            self.old_bar.grid()

        if self.urn in self.lib.outdated():
            check_model(self.app, self.lang, show)          # (reading it again depends on that)
        else:
            show()

    # ------------------------------------------------------------ layout
    def _build_header(self):
        s = self.s
        bar = self.head = tk.Frame(self.top, bg=BG, padx=int(18 * s), pady=int(10 * s))
        bar.grid(row=0, column=0, sticky="ew")
        g = self.app.library.grade(self.urn)
        self.grade = grade.level(g)
        told = f"Level {int(self.grade)} of 10. " + grade.explain(g) if self.grade else ""
        self.title_lbl = tk.Label(bar, text=self.title_name, bg=BG, fg=TEXT, font=(self.family, 15, "bold"), anchor="w")
        self.author_lbl = tk.Label(bar, text=self.author_name, bg=BG, fg=MUTED, font=(self.family, 12))
        # beside the title, where it doesn't crowd the counts below
        self.level_lbl = tk.Label(bar, bg=BG, fg=TEXT_DIM, font=F_SMALL)
        self.level_lbl.bind("<Enter>", lambda e: self.status.config(text=told))
        for w in (self.title_lbl, self.author_lbl):         # (they may be cut short, or left out)
            w.bind("<Enter>", lambda e: self.status.config(text=", ".join(filter(None, (self.title_name, self.author_name)))
                                                                      + f". {told}"))
        right = tk.Frame(bar, bg=BG)
        right.pack(side="right", padx=(14, 0))      # when there isn't room for all, the title is what's cut short
        self.title_lbl.pack(side="left")
        bar.bind("<Configure>", lambda e: self._fit_header())
        self.preread_btn = FlatButton(right, "Pre-read this page…", self.preread_page, font=F_SMALL, pady=4)
        self.preread_btn.pack(side="right", padx=(10, 0))
        self.tr_btn = self.ms_btn = None
        its = translations.shared().of(self.urn)
        if its:                       # only for texts with an English translation
            tr_btn = self.tr_btn = FlatButton(right, "Translation", self.open_translation, kind="ghost", font=F_SMALL, pady=4)
            tr_btn.pack(side="right", padx=(10, 0))
            who = its[0].name() + (f" and {len(its) - 1} more" if len(its) > 1 else "")
            tr_btn.bind("<Enter>", lambda e: (tr_btn.config(bg=tr_btn._hover), self.status.config(
                text=f"See an English translation beside the reader; it goes with your pages, and to the word you click: "
                     f"{who}.")), add=False)
        mss = manuscripts.shared().of(self.urn)
        if mss:                       # only for texts with a manuscript online
            ms_btn = self.ms_btn = FlatButton(right, "Manuscript", self.open_manuscript, kind="ghost", font=F_SMALL, pady=4)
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
        self.size_btns = tk.Frame(right, bg=BG)
        for sign, step in (("A−", -1), ("A+", 1)):
            FlatButton(self.size_btns, sign, lambda step=step: self.zoom(step), kind="ghost", font=F_SMALL, padx=8,
                       pady=4).pack(side="left")
        nav = self.nav = tk.Frame(right, bg=BG)
        nav.pack(side="right", padx=(0, 18))
        self.line_box = LineBox(self, nav)
        self.line_box.box.pack(side="left", padx=(0, 8))
        self.line_box.tick.pack(side="left", padx=(0, 12))
        FlatButton(nav, "◀", lambda: self.turn(-1), padx=10, pady=3).pack(side="left")
        self.loc = ttk.Combobox(nav, values=self.progress.names(), state="readonly", width=15, font=F_UI)
        self.loc.pack(side="left", padx=6)
        self.loc.bind("<<ComboboxSelected>>", lambda e: self.show_page(self.loc.current()))
        FlatButton(nav, "▶", lambda: self.turn(1), padx=10, pady=3).pack(side="left")
        self.page_lbl = tk.Label(nav, bg=BG, fg=MUTED, font=F_SMALL, anchor="w")
        self._fit_header()

    def _name_buttons(self, less: int):
        """Name the header's buttons: in full (0), or with less, then even less of what they say."""
        pre = "Pre-read…" if less else f"Pre-read {self.PAGE}…"
        self.preread_btn.config(text=pre)
        self.color_btn.config(text="Colours" if less > 1 else f"Colours: {COLOR_MODES[self.color_mode]}")
        self.scan_btn.config(text="Scansion" if less > 1 else "Scansion: on" if self.scansion_on else "Scansion: off")
        for button, name, short in ((self.ms_btn, "Manuscript", "MS"), (self.tr_btn, "Translation", "Transl.")):
            if button is not None:
                button.config(text=short if less > 2 else name)
        self.loc.config(width=11 if less > 2 else 15)

    def _fit_header(self):
        """Leave out of the header what a narrow window hasn't room for: the level, the author, some of what its
        buttons say, then the number of pages and A− A+ (Ctrl + and − do the same), and last the end of the title."""
        self._name_buttons(0)
        self.title_lbl.config(text=self.title_name)
        if self.head.winfo_width() < 100:                   # it isn't showing yet
            return

        optional = (self.size_btns, self.page_lbl)
        always = [w for w in self.nav.master.pack_slaves() + self.nav.pack_slaves() if w not in (self.nav, *optional)]
        title, after = self.title_lbl.winfo_reqwidth(), self.title_lbl
        short, enough = (min(title, int(w * self.s)) for w in (120, 260))
        for less in range(4):
            self._name_buttons(less)
            room = self.head.winfo_width() - 2 * int(str(self.head.cget("padx"))) - sum(map(room_taken, always)) - 32
            if room >= (enough if less < 2 else short):
                break

        def fit(w, gap: int, least: int, **where) -> bool:
            nonlocal room
            fits = room - w.winfo_reqwidth() - gap >= least
            if fits:
                room -= w.winfo_reqwidth() + gap
                w.pack(padx=(gap, 0), **where)
            else:
                w.pack_forget()
            return fits

        fit(self.size_btns, 0, enough, side="right", before=self.nav)
        fit(self.page_lbl, 8, enough, side="left")
        if fit(self.author_lbl, 10, title, side="left", after=self.title_lbl, pady=(4, 0)):
            after = self.author_lbl
        for text in (f"Level {grade.short(self.grade)}", f"Level {int(self.grade)}") if self.grade else ():
            self.level_lbl.config(text=text)
            if fit(self.level_lbl, 14, title, side="left", after=after, pady=(5, 0)):
                break
        # (when only a letter or two of it would fit, the window's own title says it better)
        self.title_lbl.config(text=shortened(self.title_lbl, self.title_name, room) if room >= int(60 * self.s) else "")

    def _build_legend(self):
        s = self.s
        bar = tk.Frame(self.top, bg=BG, padx=int(18 * s))
        bar.grid(row=1, column=0, sticky="ew", pady=(0, int(6 * s)))
        # one of the three shows: the levels, the cases or the parts of speech (see _show_legend)
        self.level_frame, self.case_frame, self.pos_frame = (tk.Frame(bar, bg=BG) for _ in range(3))
        self.legend, self.legend_dots = [], []
        for lvl in range(5):
            dot, lbl = self._legend_entry(self.level_frame, self.level_colors[lvl] or TEXT,
                                          LEVEL_NAMES[lvl] + (f": {LEVEL_HINTS[lvl]}" if LEVEL_HINTS[lvl] else ""))
            self.legend_dots.append(dot)
            self.legend.append(lbl)
        self.case_legend = {case: self._legend_entry(
            self.case_frame, self.case_colors[case],
            f"{CASE_NAMES[case].capitalize()}, and how many of the words below are in it. Words that have no case, "
            "or whose case isn't certain, are plain.") for case in LANGUAGES[self.lang].text.CASES}
        # only those that are on the page show, in as many lines as they need (see _flow_pos_legend)
        self.pos_legend = {c: self._legend_entry(
            self.pos_frame, self.pos_colors[c],
            f"{WORD_CLASSES[c].capitalize()}s, and how many of the words below are {WORD_CLASSES[c]}s. It's the part "
            "of speech in each word's parse, so a word it misread has the wrong colour; words with none are plain.")
            for c in word_classes(self.lang)}
        for dot, _ in self.pos_legend.values():
            dot.master.pack_forget()
        self.pos_counts: Counter = Counter()
        self._pos_lines: list | None = None          # where each is now: [(part of speech, line, place in it)]
        self.unrec_lbl = tk.Label(bar, bg=BG, fg=TEXT_DIM, font=ui_font(9, "underline"))
        self.unrec_lbl.pack(side="left")
        self.unrec_lbl.bind("<Enter>", lambda e: self.status.config(
            text="Underlined: no dictionary has the headword the lemmatizer gave, so the word isn't "
                 "counted. Right-click it to choose the headword."))
        # (the parts of speech can go on to another line, so they're left half of this one)
        self.page_cov = FitLabel(bar, bg=BG, fg=MUTED, font=F_SMALL, needs=lambda w: min(
            sum(self._pos_widths().values()), bar.winfo_width() // 2) if w is self.pos_frame else room_taken(w))
        self.page_cov.pack(side="right")
        bar.bind("<Configure>", lambda e: self._flow_pos_legend(), add="+")
        self.metre_lbl = tk.Label(bar, bg=BG, fg=ACCENT_HI, font=F_SMALL)
        if self.metres:
            self.metre_lbl.config(text=self.metres.describe(self.pages[self.page]))
            self.metre_lbl.pack(side="right", padx=(0, int(18 * s)))
            self.metre_lbl.bind("<Enter>", lambda e: self.status.config(
                text="Scansion: each foot is a band of its own, violet for a dactyl (– ⏑ ⏑), teal for a "
                     "spondee (– –), grey for any other; – long, ⏑ short, × either; ‖ the caesura. Point "
                     "at a foot for its name. Lines that fit no metre are left unmarked."))
        self._show_legend()

    def _build_old_bar(self):
        s = self.s
        self.old_bar = tk.Frame(self.top, bg=SURFACE, padx=int(14 * s), pady=int(6 * s))
        self.old_bar.grid(row=2, column=0, sticky="ew", padx=int(18 * s), pady=(0, int(6 * s)))
        self.old_bar.grid_remove()                  # until _check_copy finds it's an old copy
        self.old_lbl = tk.Label(self.old_bar, bg=SURFACE, fg=TEXT, font=F_UI, anchor="w", justify="left")
        self.old_lbl.pack(side="left", fill="x", expand=True)
        self.old_lbl.bind("<Configure>", lambda e: self.old_lbl.config(wraplength=max(200, e.width - 4)))
        self.old_btn = FlatButton(self.old_bar, "Re-read", self.reread, font=F_SMALL, pady=4)

    def reread(self):
        """Open the window that imports texts with just this one ticked. Once it's imported, this one shows it."""
        ImportDialog(self.app, self.top, urns=[self.urn])

    def _legend_entry(self, parent, color: str, hint: str) -> tuple[tk.Label, tk.Label]:
        """A dot of a colour and room for what it's for, with a hint at the bottom of the window: (dot, text)"""
        f = tk.Frame(parent, bg=BG)
        f.pack(side="left", padx=(0, int(16 * self.s)))
        dot = tk.Label(f, text="●", bg=BG, fg=color, font=F_UI)
        dot.pack(side="left")
        lbl = tk.Label(f, bg=BG, fg=TEXT_DIM, font=F_SMALL)
        lbl.pack(side="left", padx=(3, 0))
        for w in (f, dot, lbl):
            w.bind("<Enter>", lambda e: self.status.config(text=hint))
        return dot, lbl

    def _build_body(self):
        s = self.s
        body = tk.Frame(self.top, bg=BG)
        body.grid(row=3, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        wrap = tk.Frame(body, bg=BG)
        wrap.grid(row=0, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        t = self.text = tk.Text(wrap, wrap="word", bg=BG, fg=TEXT, relief="flat", bd=0,
                                padx=int(46 * s), pady=int(20 * s), cursor="arrow",
                                highlightthickness=0, insertwidth=0, selectbackground=DRAG_BG,
                                inactiveselectbackground=DRAG_BG, selectforeground="", exportselection=False)
        t.grid(row=0, column=0, sticky="nsew")
        ysb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        ysb.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=ysb.set)
        t.bind("<Motion>", self._motion)
        t.bind("<Leave>", lambda e: self._set_hover(None))
        t.bind("<Button-1>", self._click)
        bind_right_click(t, self._right_click)
        t.bind("<<Copy>>", self._copy_selected)
        self.strips = ScansionStrips(self, t)
        self._resize_job = None
        t.bind("<Configure>", self._resized, add="+")
        self._configure_text()

        self.panel = WordPanel(self, body)

    def _configure_text(self):
        t, s, fam, size = self.text, self.s, self.family, self.font_size
        t.configure(font=(fam, size), spacing1=int(size * 0.25 * s), spacing2=int(size * 0.3 * s))
        gutter = int(44 * s)
        t.configure(tabs=(gutter, "right", gutter + int(16 * s), "left"))
        t.tag_configure("p", spacing3=int(size * 0.9 * s))
        t.tag_configure("l", lmargin2=gutter + int(16 * s), spacing3=0)
        t.tag_configure("lnum", font=ui_font(max(8, size - 7)), foreground=MUTED)
        t.tag_configure("cite", font=ui_font(max(8, size - 7)), foreground=MUTED, offset=int(size * 0.35 * s))
        t.tag_configure("sp", font=ui_semibold(max(9, size - 6)), foreground=ACCENT_HI,
                        spacing1=int(size * 0.8 * s))
        t.tag_configure("spin", font=ui_semibold(max(9, size - 6)), foreground=ACCENT_HI)
        t.tag_configure("head", font=(fam, size + 5, "bold"), spacing1=int(size * 0.6 * s),
                        spacing3=int(size * 0.9 * s))
        # every word has its level's tag and, if it's in a case, its case's; only one of the two kinds has
        # colours at a time ("": a tag with none of its own)
        for lvl in range(5):
            t.tag_configure(f"L{lvl}", foreground=self.level_colors[lvl] or "" if self.color_mode == BY_LEVEL else "")
        t.tag_configure("name", foreground=TEXT)
        t.tag_configure("unk", foreground=TEXT_DIM)
        t.tag_configure("unrec", foreground=TEXT_DIM, underline=True)
        try:
            t.tag_configure("unrec", underlinefg=MUTED)
        except tk.TclError:                 # Tk older than 8.6.6
            pass
        # after those three, so that its colour wins: names, and words no dictionary has, are in a case too
        for case in self.case_legend:
            t.tag_configure(f"C{case}", foreground=self.case_colors[case] if self.color_mode == BY_CASE else "")
        for c in self.pos_legend:
            t.tag_configure(f"W{c}", foreground=self.pos_colors[c] if self.color_mode == BY_POS else "")
        # scansion: a row of marks over each verse line, placed with tab stops at the
        # middle of each syllable's vowel, measured in the verse font
        self.strips.measure(tkfont.Font(root=t, family=fam, size=size), gutter + int(16 * s))
        t.tag_configure("lscan", spacing1=0)
        # the newline ending a strip's row is set tiny, so the row is as tall as the strip
        t.tag_configure("scanrow", font=ui_font(2), spacing1=int(size * 0.75 * s), spacing3=0)
        self.notes.set_colors()                             # your highlights: under everything that comes and goes
        t.tag_configure("page_end", lmargin1=self.progress.margin(), spacing1=int(size * 0.8 * s), spacing3=int(20 * s))
        t.tag_configure("glow", selectforeground="")        # the line gone to (line_box.py): under the next three
        t.tag_configure("found", background=FOUND)          # what Ctrl+F found (find_bar.py)
        t.tag_configure("found_now", background=FOUND_NOW, foreground=TEXT)
        t.tag_configure("hover", background=SURFACE_HI)
        t.tag_configure("selw", background=SELECT_BG)
        t.tag_raise("hover")
        t.tag_raise("selw")
        t.tag_raise("sel")

    # ------------------------------------------------------------ rendering
    def show_page(self, n: int, remember: bool = True, place: int | None = None):
        """Turn to page n; remember=False leaves your place in the text where it was. place is the line or section
        on it that's gone to, if it's one, by its number in the text's places (line_box.py)."""
        if not self.pages:
            return
        n = max(0, min(n, len(self.pages) - 1))
        changed, before = n != self.page, self.alone
        if changed:
            self.progress.leave(going_on=remember and n == self.page + 1)
        self.page = n
        if changed or before or place is not None:
            self.line_box.moved(place)
        self.loc.current(n)
        of = str(len(self.pages))
        self.page_lbl.config(text=f"{n + 1} / {of}", width=2 * len(of) + 2)     # as wide as it gets: nothing moves
        self.render()
        if self.metres and self.metres.by_page:
            self.metre_lbl.config(text=self.metres.describe(self.pages[self.page]))      # the poems on this page
        if changed:
            if remember:
                self.saved_page = n
                self.lib.set_position(self.urn, n)
            if ms := self._beside("manuscript_window"):
                ms.follow()                         # its manuscript turns too
        if changed and (two := self._beside("compare_window")):
            two.follow()
        if (changed or place is not None) and (tr := self._beside("translation_window")):
            tr.follow()
        if changed or self.alone != before:
            self.text.yview_moveto(0)
            if self.panel.side_tab == "grammar" and self.panel.grammar.info is None:
                self.panel.grammar.show(None)             # what's quoted from this page

    def name_pages(self):
        """Fill the list of pages again: what they are, and which are finished."""
        self.loc.config(values=self.progress.names())
        if self.pages:
            self.loc.current(self.page)

    def turn(self, d: int):
        """Turn a page, forward (1) or back (-1); or when only one line or section is showing, go to the next one."""
        if self.alone:
            self.line_box.step(d)
        else:
            self.show_page(self.page + d)

    def _name_what_shows(self):
        """Call what's showing a page, a section or a line, where there's something about it."""
        unit = "page" if not self.alone else "line" if self.passages[self.alone[-1][0]][2] == "l" else "section"
        if self.PAGE != f"this {unit}":
            self.PAGE = f"this {unit}"
            self._fit_header()
            self.hint()

    def shows(self, q) -> bool:
        """Whether a passage that the grammar quotes is on the page, or in the one line or section that's showing."""
        return any(q.covers(*part) for part in self.alone) if self.alone else super().shows(q)

    def render(self):
        """Draw the page, or the one line or section that's to be shown of it: the text, each word coloured by its
        level, citations, your highlights, and the scansion if it's on. The chosen word stays chosen."""
        self.vocab.refresh()
        self._fixes = self.vocab.fixed                  # (what the page is drawn with: _recolour)
        self.alone = self.line_box.alone()
        self._name_what_shows()
        self.panel.grammar.changed()
        self._stamp = (self.app.store.version, self.lib.stamp)
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        self.strips.clear()
        self.spans, self.runs, self.shown, self.hover_k = [], [], {}, None
        pos = 0
        scanning = self.scansion_on and bool(self.metres)
        room = self._line_room()

        def ins(s, tags=()):
            nonlocal pos
            if s:
                t.insert("end", s, tags)
                pos += len(s)

        def put(i, s, e, tags):
            """The text itself, from a passage: noted in `runs` as (where it is on the page, the passage, the
            letter it starts at, how many), so that what's selected can be found in the text again."""
            if e > s:
                self.runs.append((pos, i, s, e - s))
                ins(self.passages[i][3][s:e], tags)

        parts_shown = self.alone or [(i, 0, len(self.passages[i][3])) for i in range(*self.pages[self.page])]
        prev_parts = prev_cite = None
        inline_sp = None
        first_line = True
        # every fifth line has its number, but every verse does that has lines of its own (the Psalms)
        rows = [self.passages[i] for i, _, _ in parts_shown]
        shared = sum(p[2] == q[2] == "l" and p[1] == q[1] != "" for p, q in zip(rows, rows[1:]))
        verses = not self.verse or 5 * shared > len(rows)
        for i, first, end in parts_shown:
            seq, cite, kind, text, toks = self.passages[i]
            # the sections that start inside the paragraph, each shown before its first word
            marks = self.sections.get(seq, []) if kind == "p" else []
            if (first, end) != (0, len(text)):              # only one of them, with its number in place of the first's
                cite = cite_at(cite, marks, first)
                marks = [(at, n) for at, n in marks if first < at < end]
                first = next((e0 for s0, e0, *_ in toks if s0 < first < e0), first)     # (it can start inside a word)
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
                show = cite != prev_cite and (first_line or verses or n.isdigit() and int(n) % 5 == 0)
                row = self.strips.marks_row(i, text, room) if scanning else None
                if row:
                    at = t.index("end-1c")
                    t.window_create(at, window=self.strips.marks_canvas(row), align="bottom")
                    t.tag_add("scanrow", at)  # the row's spacing comes from its first place
                    pos += 1                  # an embedded window takes one place in the text
                    ins("\n", ("scanrow",))
                self.shown[i, first] = pos
                ins("\t" + (n if show else "") + "\t", (tag, "lnum") + (("lscan",) if row else ()))
                first_line = False
            else:
                tag = "p"
                self.shown[i, first] = pos
                parts = cite.split(".") if cite else None
                if parts and parts != prev_parts:
                    full = prev_parts is None or parts[:-1] != prev_parts[:-1]
                    ins((cite if full else parts[-1]) + "  ", (tag, "cite"))
                prev_parts = parts or prev_parts
                if inline_sp:
                    ins(inline_sp + "  ", (tag, "spin"))
                    inline_sp = None
            prev_cite = cite
            cur, mi = first, 0
            for s0, e0, lid, mid in toks:
                if s0 < cur:
                    continue
                if s0 >= end:
                    break
                while mi < len(marks) and marks[mi][0] <= s0:
                    at = max(marks[mi][0], cur)
                    put(i, cur, at, (tag,))
                    self.shown[i, marks[mi][0]] = pos
                    ins(marks[mi][1] + " ", (tag, "cite"))
                    cur, mi = at, mi + 1
                put(i, cur, s0, (tag,))
                info = self.token_info(i, s0, e0, lid, mid, text)
                start = pos
                put(i, s0, e0, (tag, info["tag"]) + ((f"C{info['case']}",) if info["case"] else ())
                    + ((f"W{info['wclass']}",) if info["wclass"] else ()))
                self.spans.append((start, pos, info))
                cur = e0
            for at, n in marks[mi:]:
                put(i, cur, max(at, cur), (tag,))
                self.shown[i, at] = pos
                ins(n + " ", (tag, "cite"))
                cur = max(at, cur)
            put(i, cur, end, (tag,))
            self.shown[i, end] = pos
            ins("\n", (tag,))
            if marks:                     # the next paragraph's cite shows only if it's another
                prev_parts = with_section(cite, marks[-1][1]).split(".")
        t.configure(state="disabled")
        self.progress.show_end()
        self._legend()
        self.notes.paint()
        self.find_bar.mark()
        if self.sel:
            k = self.find(self.sel["pidx"], self.sel["start"])
            if k is not None:
                self.sel = self.spans[k][2]
                self._mark("selw", k)
                self.panel.show_word(self.sel, keep_dict=True)
            else:
                self.sel = None
                self.panel.show_word(None)

    def redraw(self):
        """Draw the page again where you are: the text doesn't move, and what's selected stays selected. If you're dragging
        over the text just then, that goes on from where it began."""
        t = self.text
        y, ends = t.yview()[0], [self._offset(at) for at in t.tag_ranges("sel")]
        parts = [(self._letter_at(a), self._letter_at(b, before=True)) for a, b in zip(ends[::2], ends[1::2])]
        marks = {name: self._letter_at(self._offset(name)) for name in t.mark_names() if name != "current"}
        self.render()
        for first, last in parts:
            a, b = self._offset_of(first), self._offset_of(last, before=True)
            if a is not None and b is not None and a < b:
                t.tag_add("sel", f"1.0+{a}c", f"1.0+{b}c")
        for name, place in marks.items():                   # (Tk has one where a drag began)
            if (at := self._offset_of(place)) is not None:
                t.mark_set(name, f"1.0+{at}c")
        t.yview_moveto(y)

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
        cases = Counter(info["case"] for _, _, info in self.spans)      # every time, not different words
        for case, (_, lbl) in self.case_legend.items():
            lbl.config(text=f"{case}  {cases[case]}")
        self.pos_counts = Counter(info["wclass"] for _, _, info in self.spans)
        for c, (_, lbl) in self.pos_legend.items():
            lbl.config(text=f"{POS_SHORT[c]}  {self.pos_counts[c]}")
        total = len(seen)
        known = sum(counts[KNOWN_FROM:])
        incards = sum(counts[1:])
        self._page_words = (total, incards, known)
        self._say_page_words()

    def _say_page_words(self):
        """Say how many words are on the page, in the room the line over the text has beside what else is on it."""
        total, incards, known = self._page_words
        self.page_cov.say(*(f"{self.PAGE.capitalize()}: {total} different words · {incards} in your cards · "
                            f"{known} known", f"{total} words · {incards} in cards · {known} known") if total else ("",))
        self._flow_pos_legend()

    def _pos_widths(self) -> dict[str, int]:
        """How wide each part of speech that's on the page is, over the text."""
        return {c: dot.winfo_reqwidth() + lbl.winfo_reqwidth() + 3 + int(16 * self.s)
                for c, (dot, lbl) in self.pos_legend.items() if self.pos_counts[c]}

    def _flow_pos_legend(self):
        """Lay out the parts of speech that are on the page in the room the line over the text has beside what
        else is on it, going on to another line when there isn't room for the next."""
        if not self.pos_frame.winfo_manager():
            return
        s, bar = self.s, self.pos_frame.master
        others = [w for w in (self.unrec_lbl, self.page_cov, self.metre_lbl) if w.winfo_manager()]
        room = (bar.winfo_width() - 2 * int(18 * s) - sum(w.winfo_reqwidth() for w in others) - int(40 * s)
                if bar.winfo_width() > 100 else 10 ** 6)            # not showing yet: in one line, until it is
        lines, x, line, place = [], 0, 0, 0
        for c, need in self._pos_widths().items():
            if place and x + need > room:
                line, place, x = line + 1, 0, 0
            lines.append((c, line, place))
            x, place = x + need, place + 1
        if lines == self._pos_lines:
            return
        self._pos_lines = lines
        for dot, _ in self.pos_legend.values():
            dot.master.grid_forget()
        for c, line, place in lines:
            self.pos_legend[c][0].master.grid(row=line, column=place, sticky="w", padx=(0, int(16 * s)))

    def cards_changed(self):
        """Cards were added, edited or reviewed, or texts imported: if anything changed, recolour the words, and
        show the new copy if this text was imported again."""
        before = self._stamp
        if (self.app.store.version, self.lib.stamp) == before:
            return
        library_changed = before is None or self.lib.stamp != before[1]
        if not library_changed and self._recolour():
            return
        y = self.text.yview()[0]
        work = self.lib.work(self.urn) if library_changed else None
        if work is not None and work["imported"] != self.work.get("imported"):
            self._read_again()
        else:
            self.redraw()
        if library_changed:
            self._check_copy()
        self.text.yview_moveto(y)

    def _recolour(self) -> bool:
        """Give the words on the page that you now know better, or less well, their new colours, and leave the rest alone,
        what's selected too. False if that isn't enough: a headword was fixed, or a form counts as another word."""
        self.vocab.refresh()
        if self.vocab.fixed is not self._fixes or any(info["unit"] != self.vocab.unit_for(info["key"], info["form"])
                                                for _, _, info in self.spans if info["unit"]):
            return False
        self._stamp = (self.app.store.version, self.lib.stamp)
        for a, b, info in self.spans:
            if info["unit"] and (level := self.vocab.level(info["unit"])) != info["level"]:
                self.text.tag_remove(info["tag"], f"1.0+{a}c", f"1.0+{b}c")
                info["level"], info["tag"] = level, f"L{level}"
                self.text.tag_add(info["tag"], f"1.0+{a}c", f"1.0+{b}c")
        self._legend()
        if self.sel:
            self.panel.show_word(self.sel, keep_dict=True)          # (when its card is due has changed, perhaps)
        return True

    # ------------------------------------------------------------ mouse
    def _token_at(self, x, y) -> int | None:
        return word_at(self.text, x, y, self.spans)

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
        if time.time() < self._said_until:
            return
        if k is None:
            self.hint()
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
            bits.append(self.about_name(info) or "(name: not counted)")
        else:
            bits.append("(no dictionary has this headword: right-click to choose it)")
        if info["fixed"]:
            bits.append("headword chosen by you")
        if info["parse_fixed"]:
            bits.append("parse chosen by you")
        section = self.panel.grammar.pointer(info)
        if section:
            bits.append(section)
        if note := self.notes.about(info):
            bits.insert(1, note)
        self.status.config(text="   ·   ".join(bits))

    def hint(self):
        """Show at the bottom what the mouse and keys do."""
        self._said_until = 0.0
        big = self.lex.part(self.lang)
        does = f"go to the next {self.PAGE.split()[-1]}" if self.alone else "turn pages"
        turn, size = keys.pair("reader.back", "reader.next"), keys.pair("every.larger", "every.smaller")
        says = ["Click a word for its dictionary entry", f"right-click for {big.DICTS[big.BIG]}, cards and more",
                "drag over text and right-click it to highlight it, write a note or save a quote", turn and f"{turn} {does}",
                keys.said("every.find", after=" finds words"), size and f"{size} text size"]
        says = [x for x in says if x]
        room = self.status.winfo_width() - 2 * int(str(self.status.cget("padx")))
        font = tkfont.Font(root=self.status, font=self.status.cget("font"))
        while len(says) > 1 and 0 < room < font.measure(" · ".join(says)):
            says.pop()
        self._hinted = " · ".join(says)
        self.status.config(text=self._hinted)

    def say(self, text: str):
        """Show something at the bottom for a few seconds, whatever the mouse is over."""
        self.status.config(text=text)
        self._said_until = time.time() + 4
        self.app.root.after(4100, lambda: self.top.winfo_exists() and time.time() >= self._said_until
                            and self.hover_k is None and self.hint())

    def _motion(self, e):
        dragging = e.state & 0x100              # (selecting text: the words it passes over don't light up)
        self._set_hover(None if dragging else self._token_at(e.x, e.y))

    def _click(self, e):
        k = self._token_at(e.x, e.y)
        if k is None:
            return
        self.select(k)

    def select(self, k: int):
        """Choose a word, by its number in `spans`, and show it in the panel."""
        self.sel = self.spans[k][2]
        self._mark("selw", k)
        self.panel.show_word(self.sel)
        if self.notes.follow(self.sel):         # (the box under the text has opened: the word mustn't be behind it)
            self.text.update_idletasks()
            self.text.see(f"1.0+{self.spans[k][0]}c")
        if tr := self._beside("translation_window"):
            tr.follow()

    def go_to_citation(self, cite):
        """Turn to what a grammar quotes from this text, or to the place it names."""
        from scriptorium.grammar import links as grammar_links
        at = grammar_links.cited_at(self.panel.grammar.cited_text(), cite)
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
        k = self.find(pidx, start)
        if k is not None:
            self.select(k)
            self.bring_up(f"1.0+{self.spans[k][0]}c")
        self.top.deiconify()
        bring_forward(self.top)

    def bring_up(self, at: str):
        """Scroll the page to a place in the text box: a third of the way down, with the lines before it above."""
        t = self.text

        def pixels(a, b):
            r = t.count(a, b, "update", "ypixels")
            return (r[0] if isinstance(r, tuple) else r) or 0

        def place(_=None):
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

    def where(self, pidx: int, start: int, end: int) -> tuple[int, int] | None:
        """Where part of a passage is in the text box, with its number: (first, after the last); None if it isn't on
        this page. start and end are where the passage or a section of it starts, or the end of the passage."""
        a, b = self.shown.get((pidx, start)), self.shown.get((pidx, end))
        return None if a is None or b is None else (a, b)

    def clear_selection(self):
        """Choose no word, and select no text."""
        self.text.tag_remove("sel", "1.0", "end")
        self.sel = None
        self._mark("selw", None)
        self.panel.show_word(None)
        self.notes.follow(None)

    # ------------------------------------------------------------ quotes
    def _offset(self, index) -> int:
        """How far into the page a place in the text box is, as `spans` counts it."""
        r = self.text.count("1.0", index, "indices")
        return (r[0] if isinstance(r, tuple) else r) or 0

    def _letter_at(self, at: int, before: bool = False) -> tuple[int, int] | None:
        """Which letter of the text is this far into the page, as (its passage, where it is there). Where there's none, as at
        a line's number, it's the next one; or for where something ends, the end of what's `before`."""
        for pos, i, letter, n in reversed(self.runs) if before else self.runs:
            if before and pos < at:
                return i, letter + min(n, at - pos)
            if not before and at < pos + n:
                return i, letter + max(0, at - pos)
        return None

    def _offset_of(self, place: tuple[int, int] | None, before: bool = False) -> int | None:
        """How far into the page a letter is that _letter_at() gave, now that it's drawn again."""
        if place is None:
            return None
        for pos, i, letter, n in reversed(self.runs) if before else self.runs:
            if before and (i, letter) < place:
                return pos + (min(n, place[1] - letter) if i == place[0] else n)
            if not before and place < (i, letter + n):
                return pos + (max(0, place[1] - letter) if i == place[0] else 0)
        return None

    def _in_selection(self, e) -> bool:
        """Whether the pointer is on the selected text."""
        t = self.text
        at, where = t.index(f"@{e.x},{e.y}"), t.tag_ranges("sel")
        return bool(where) and t.compare(where[0], "<=", at) and t.compare(at, "<=", where[-1])

    def selection(self) -> Excerpt | None:
        """The text selected by dragging, cut out by whole words; None if there's none. Line numbers, citations
        and scansion aren't part of it."""
        where = self.text.tag_ranges("sel")
        if not where:
            return None
        a, b = self._letter_at(self._offset(where[0])), self._letter_at(self._offset(where[-1]), before=True)
        ends = whole_words(self.passages, a, b) if a and b and a < b else None
        if ends is None:
            return None
        first, last = ends
        words = [(w["pidx"], w["start"], w["end"], w["lemma"] or w["form"]) for _, _, w in self.spans
                 if (w["pidx"], w["start"]) >= first and (w["pidx"], w["end"]) <= last]
        return excerpt(self.passages, self.sections, first, last, words)

    def _copy_selected(self, _=None):
        """Ctrl+C: copy the selected text as it would be saved, without line numbers."""
        part = self.selection()
        if part is not None:
            self.copy(part.text)
        return "break"

    def save_quote(self, cid: int = 0):
        """Save the selected text as a quote, in a category or in none. The same words from the same place
        aren't saved twice."""
        part, quotes = self.selection(), self.app.quotes
        if part is None:
            return
        had = quotes.find(self.urn, part)
        quote = quotes.add({**self.work, "urn": self.urn}, part, cid)
        where = f"{quote.source} {part.cite}".strip()
        name = next((c["name"] for c in quotes.categories() if c["id"] == cid), "")
        if had is None:
            self.say(f"Saved: {where}   ·   " + (f"in {name}, " if name else "") +
                     "on the Library page, under Saved Quotes")
        else:
            self.say(f"You've saved that already: {where}" + (f"   ·   it's in {name} now" if name else ""))
        self.app.quotes_changed()

    def _save_quote_to_new(self):
        """Save the selected text in a category you give a name to."""
        quotes = self.app.quotes
        name = ask_text(self.app, self.top, "New category", "Name for the category of quotes:")
        if name:
            cid = quotes.find_category(name)
            self.save_quote(quotes.add_category(name) if cid is None else cid)

    def show_quote(self, quote: Quote):
        """Turn to a saved quote, and select it. Your place in the text stays where it was, as with go_to()."""
        at = locate(quote, self.passages)
        if at is None:                          # the text was read again, and it's different there now
            near = min(range(len(self.passages)), key=lambda i: abs(self.passages[i][0] - quote.start[0]), default=0)
            self.go_to(near, 0)
            self.say(f"The text has changed since you saved this quote, so it can't be found: look near {quote.cite}.")
            return
        (i, start), (j, end) = at
        self.go_to(i, next((s for s, e, *_ in self.passages[i][4] if e > start), start))        # at its first word
        t = self.text
        t.tag_remove("sel", "1.0", "end")
        for at, k, letter, n in self.runs:
            a = max(letter, start if k == i else 0)
            b = min(letter + n, end if k == j else letter + n)
            if i <= k <= j and a < b:
                t.tag_add("sel", f"1.0+{at + a - letter}c", f"1.0+{at + b - letter}c")

    def _to_send(self, part: Excerpt) -> list:
        """What there is to send to a graph of the selected text."""
        of = between(self.urn, part.start, part.end, part.opening)
        out = [("The passage", of)]
        if self.verse:
            out.append(("The lines, scanned", {**of, "kind": "scan"}))
        out.append(("The sentence, taken apart", lambda: next(iter(sentences_at(Things(self.app), self.urn, *part.start)),
                                                              None)))
        out += [(f"Beside {name}", {**of, "kind": "editions", "other": key}) for key, name in
                ((e.key, edition_name(e, folder_of(self.app.dir))) for e in editions_of(self.app, self.urn)[:4])]
        return out

    def _quote_menu(self, m, part: Excerpt):
        """What can be done with the selected text."""
        quotes = self.app.quotes
        m.add_command(label="Save quote", command=self.save_quote)
        sub = menu(m)
        tree = quotes.category_tree()
        for c, depth in tree:
            sub.add_command(label="      " * depth + c["name"], command=lambda cid=c["id"]: self.save_quote(cid))
        if tree:
            sub.add_separator()
        sub.add_command(label="New category…", command=self._save_quote_to_new)
        m.add_cascade(label="Save quote to", menu=sub)
        add_send(m, self.app, self._to_send(part), self.top)
        m.add_command(label="Copy selection", command=lambda: self.copy(part.text))

    # ------------------------------------------------------------ the right-click menu
    def _right_click(self, e):
        """The menu for the selected text, if it's clicked, and for the word under the pointer."""
        k = self._token_at(e.x, e.y)
        part = self.selection() if self._in_selection(e) else None
        if k is None and part is None:
            return
        m = menu(self.top)
        several = part if part is not None and len(part.text.split()) > 1 else None
        if several is not None:
            self._quote_menu(m, part)
            m.add_separator()
            self.notes.add_to_menu(m, part, self.spans[k][2] if k is not None else None)
            m.add_command(label="Reading sheet…", command=self.reading_sheet)
            if k is not None:
                m.add_separator()
            part = None
        elif part is None:
            self.text.tag_remove("sel", "1.0", "end")       # something else was clicked
        if k is not None:
            self.select(k)
            self.word_menu(m, self.sel)
            lemma = self.sel["lemma"]
            m.add_command(label="How this sentence fits together…", command=self.sentence_view)
            if lemma:
                m.add_command(label=f"Find every form of {lemma} in this text",
                              command=lambda: self.find_bar.open(lemma, every=True))
            if several is None:
                m.add_separator()
                self.notes.add_to_menu(m, part, self.sel)
        if part is not None:                # one word (double-clicked): its own menu comes first
            m.add_separator()
            self._quote_menu(m, part)
        m.add_separator()
        m.add_command(label="Compare with another edition…", command=self.compare_editions)
        m.tk_popup(e.x_root, e.y_root)

    # ------------------------------------------------------------ actions
    def page_words(self) -> list[dict]:
        """Words on this page (or in the one section that's showing) that aren't in your cards, in reading order."""
        seen, out = set(), []
        for _, _, info in self.spans:
            u = info["unit"]
            if u and u not in seen and info["level"] == 0:
                seen.add(u)
                out.append(info)
        return out

    def preread_page(self):
        """Offer cards for the words on this page, or in the one section that's showing, that you have none for."""
        times = Counter(info["unit"] for _, _, info in self.spans if info["unit"])
        infos = self.page_words()
        new = {info["unit"]: (info["lemma"], info["pos"], info["form"], info["feats"]) for info in infos}
        words = ToLearn(self.lang, self.vocab.offered([(u, times[u]) for u in new]), new,
                        sum(n for u, n in times.items() if u not in new), sum(times.values()))
        where = self.line_box.cite() if self.alone else self.labels[self.page]
        offer = Offer(f"Words on {self.title_name} {where}", self.PAGE, words, f"Pre-read::{self.work['title']}")
        return PreReadDialog(self.app, self.top, lambda _: offer, on_done=self.cards_changed, page=True)

    def _resized(self, e):
        """The window was made wider or narrower: lines of verse that go on to a second line have no strip of
        scansion, so draw the page again if that's now true of others."""
        def redraw():
            self._resize_job = None
            if not self.top.winfo_exists():
                return
            self.strips.trim(self._line_room())
            if self.strips.other_lines_fit(self._line_room()):
                self.redraw()

        if self._resize_job:
            self.text.after_cancel(self._resize_job)
        self._resize_job = self.text.after(150, redraw)

    def _line_room(self) -> int:
        """How wide a line of the text can be (before the window is showing: as wide as it likes)."""
        t = self.text
        return t.winfo_width() - 2 * int(str(t.cget("padx"))) if t.winfo_width() > 100 else 10 ** 6

    def zoom(self, d: int):
        """Make the text larger or smaller by this many points. It's remembered, for every text."""
        self.font_size = max(11, min(30, self.font_size + d))
        self.app.store.set_setting("reader_font", self.font_size)
        y = self.text.yview()[0]
        self._configure_text()
        if self.scansion_on and self.metres:
            self.redraw()              # the marks are placed by measuring the text
        self.text.yview_moveto(y)

    def toggle_scansion(self):
        """Show the scansion over verse, or hide it. It's remembered."""
        self.scansion_on = not self.scansion_on
        self.app.store.set_setting("reader_scansion", "1" if self.scansion_on else "0")
        self._fit_header()
        self.redraw()

    def toggle_colors(self):
        """Colour words by the next thing: how well you know them, their case, their part of speech, nothing. It's
        remembered."""
        modes = list(COLOR_MODES)
        self.color_mode = modes[(modes.index(self.color_mode) + 1) % len(modes)]
        self.app.store.set_setting("reader_colors", self.color_mode)
        self._fit_header()
        self._show_legend()
        self._configure_text()

    def _show_legend(self):
        """Over the text: the cases or the parts of speech when words are coloured by them, the levels otherwise."""
        show = {BY_CASE: self.case_frame, BY_POS: self.pos_frame}.get(self.color_mode, self.level_frame)
        for f in (self.level_frame, self.case_frame, self.pos_frame):
            if f is not show:
                f.pack_forget()
        show.pack(side="left", before=self.unrec_lbl)
        self.page_cov.fit()
        self._flow_pos_legend()

    def colors_changed(self):
        """Your colours were changed in Settings: use them."""
        self.level_colors, self.case_colors = level_colors(self.app.store), case_colors(self.app.store)
        self.pos_colors = pos_colors(self.app.store)
        for lvl, dot in enumerate(self.legend_dots):
            dot.config(fg=self.level_colors[lvl] or TEXT)
        for case, (dot, _) in self.case_legend.items():
            dot.config(fg=self.case_colors[case])
        for c, (dot, _) in self.pos_legend.items():
            dot.config(fg=self.pos_colors[c])
        self._configure_text()

    def _nav_key(self, e, d):
        if isinstance(e.widget, (tk.Entry, ttk.Combobox)) or e.widget is self.notes.box.text:
            return
        self.turn(d)
        return "break"

    @property
    def places(self):
        """(where each passage starts, the sections in order, where each starts, the text's
        length): see catalogue.text_places. Worked out the first time it's wanted."""
        if self._places is None:
            self._places = manuscripts.text_places(self.passages, self.sections)
        return self._places

    def place(self) -> int:
        """Where the page you're on starts, in letters into the text."""
        starts = self.places[0]
        a = self.pages[self.page][0] if self.pages else 0
        return starts[a] if a < len(starts) else self.places[3]

    def here(self) -> tuple[int, bool]:
        """Where you are, as a number in the text's places (line_box.numbering), and whether that's what you chose: a word,
        or a line gone to, and not just the top of the page."""
        numbering = self.line_box.numbering
        if self.sel and self.find(self.sel["pidx"], self.sel["start"]) is not None:
            return numbering.holding(self.sel["pidx"], self.sel["start"]), True
        return self.line_box.here(), self.line_box.last is not None

    def _beside(self, window: str):
        """The manuscript_window, translation_window or compare_window that's open for this text, if one is."""
        w = getattr(self.app, window, None)
        return w if w is not None and w.urn == self.urn and w.top.winfo_exists() else None

    def open_translation(self):
        """Open this text's English translation beside it."""
        from scriptorium.ui.translation_window import TranslationWindow
        TranslationWindow.show(self.app, self.urn, near=self.top)

    def open_manuscript(self):
        """Open this text's manuscript beside it."""
        from scriptorium.ui.manuscript_window import ManuscriptWindow
        ManuscriptWindow.show(self.app, self.urn, near=self.top)

    def compare_editions(self):
        """Show this text beside another edition of it."""
        from scriptorium.ui.compare_window import CompareWindow
        return CompareWindow.show(self.app, self.urn, near=self.top)

    def sentence_view(self):
        """Lay out the sentence of the chosen word."""
        from scriptorium.ui.sentence_view import SentenceView
        return SentenceView.show(self.app, self.urn, self.sel["pidx"], self.sel["start"], near=self.top)

    def reading_sheet(self):
        """Make a sheet of the page to print, or of the text that's selected."""
        from scriptorium.ui.reading_sheet import SheetDialog
        return SheetDialog(self)

    def close(self):
        """Close the window, remember the page, and close this text's manuscript, translation and other edition."""
        self.notes.box.close()
        self.progress.stop()
        self.lib.set_position(self.urn, self.saved_page)
        self.app.readers.pop(self.urn, None)
        for name in ("manuscript_window", "translation_window", "compare_window"):
            if w := self._beside(name):
                w.close()                   # they go with it
        self.top.destroy()
