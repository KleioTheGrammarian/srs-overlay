"""The Practice page's Sentences tab: whole sentences from your own texts in which you know every word, or all but one,
two or three (texts/sentences.py).

They come one at a time. Any word can be clicked, as in the reader. You can write a translation of your own and compare
it with the published one and with what the words mean (sentence_answers.py); the app doesn't mark it. Yours are kept
(texts/my_translations.py), and Your translations lists them.

Nothing here changes when your cards are due."""
from __future__ import annotations

import queue
import random
import threading
import time
import tkinter as tk
from datetime import datetime
from tkinter import font as tkfont
from tkinter import messagebox, ttk

from scriptorium.core.first_weeks import FirstWeeks
from scriptorium.core.vocab import KNOWN_FROM, level_colors
from scriptorium.lang.languages import LANG_NAMES
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.texts import sentences
from scriptorium.texts.library import work_names
from scriptorium.texts.my_translations import MyTranslation
from scriptorium.texts.quotes import Quote
from scriptorium.ui import keys
from scriptorium.ui.graph.send import send_button
from scriptorium.ui.library_shelf import panel_width
from scriptorium.ui.quote_words import ClickableQuote, QuoteWords
from scriptorium.ui.sentence_answers import SentenceAnswers
from scriptorium.ui.theme import (ACCENT_HI, BG, F_SMALL, F_SMALL_BOLD, F_UI, MUTED, SURFACE, TEXT, TEXT_DIM, Chip,
                                  FlatButton, Flow, greek_family, text_box)

TITLE = "Sentences"
HOW_MANY = ("None", "One", "Two", "Three")          # words that are new to you
KINDS = {"Prose and verse": "", "Prose": "prose", "Verse": "verse"}
ANYWHERE = "All your texts"
MOST_LINES = 7              # of a sentence shown at once: a longer one scrolls
A_LOOK = 4                  # seconds: a sentence passed over sooner than this hasn't been read
SHORT = 480                 # a lower page than this has no room under the sentence for what it can be compared with


class SentenceText(ClickableQuote):
    """The sentence, and beside it the panel of the word that's clicked."""
    WHAT = "the sentence"

    def __init__(self, page: SentencesPage, left: tk.Frame, side: tk.Frame):
        super().__init__(page)
        s = self.s = page.s
        self.place = tk.Label(left, bg=BG, fg=ACCENT_HI, font=F_SMALL_BOLD, anchor="w", justify="left")
        self.place.grid(row=0, column=0, sticky="ew")
        self.place.bind("<Configure>", lambda e: self.place.config(wraplength=max(120, e.width - 4)))
        self.fonts = [tkfont.Font(root=self.app.root, font=(greek_family(self.app.root), size)) for size in (18, 14)]
        t = self.text = tk.Text(left, wrap="word", bg=BG, fg=TEXT, relief="flat", bd=0, width=10, height=2, padx=0,
                                pady=int(4 * s), font=self.fonts[0], spacing1=int(2 * s),
                                spacing2=int(4 * s), spacing3=int(2 * s), cursor="arrow", highlightthickness=0,
                                insertwidth=0, state="disabled")
        t.grid(row=1, column=0, sticky="ew", pady=(int(4 * s), int(8 * s)))
        t.tag_configure("line", lmargin2=int(24 * s))
        t.tag_configure("new0", underline=True)
        t.tag_configure("new1", underline=True)
        self.bind_words()
        t.bind("<Configure>", lambda e: self.fit())
        self.side = side
        self.hint = tk.Label(side, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL, justify="left", anchor="nw")
        self.hint.grid(row=0, column=0, sticky="new")               # (or the word, or the answers: see lay_out)
        side.bind("<Configure>", lambda e: self.hint.config(wraplength=max(120, e.width - 2 * int(18 * s))))
        area = self.area = tk.Frame(side, bg=SURFACE)
        area.columnconfigure(0, weight=1)
        area.rowconfigure(1, weight=1)

    def show(self, quote: Quote | None):
        """Show a sentence, or with None, nothing."""
        t = self.text
        self.close_word()
        self.quote, self._hover = quote, None
        t.configure(state="normal")
        t.delete("1.0", "end")
        if quote is not None:           # (a sentence of prose that goes on in the next paragraph is still one sentence)
            t.insert("end", quote.text if quote.verse else quote.text.replace("\n", " "),
                     ("line",) if quote.verse else ())
        t.configure(state="disabled")
        self.place.config(text=f"{quote.source} {quote.cite}".rstrip() if quote else "")
        self.mark_new()
        self.fit()

    def read_words(self) -> QuoteWords:
        """What's known of the sentence's words. The panel for them stays away until one is clicked."""
        words = super().read_words()
        if self.word is not words:
            words.panel.side.grid_remove()
        return words

    def new_words(self) -> list[tuple[int, int, dict]]:
        """The sentence's words that are new to you, where they are in it: [(start, end, what's known of it)]."""
        return [(a, b, info) for a, b, info in self.read_words().spans if info["unit"] and info["level"] < KNOWN_FROM]

    def mark_new(self):
        """Underline the words that are new to you, in the reader's colours, and say what those mean."""
        t = self.text
        for tag in ("new0", "new1"):
            t.tag_remove(tag, "1.0", "end")
        if self.quote is None:
            self.hint.config(text="")
            return
        colors, new = level_colors(self.app.store), self.new_words()
        for level in (0, 1):
            t.tag_configure(f"new{level}", foreground=colors[level] or TEXT, underlinefg=colors[level] or TEXT)
        for a, b, info in new:
            t.tag_add(f"new{info['level']}", f"1.0+{a}c", f"1.0+{b}c")
        if new:
            levels = {info["level"] for _, _, info in new}
            many = len({info["unit"] for _, _, info in new}) > 1
            state = ("in your cards, but you're still learning " + ("them" if many else "it") if levels == {1} else
                     "not in your cards" if levels == {0} else "not in your cards, or you're still learning them")
            said = f"The underlined word{'s are' if many else ' is'} {state}."
        else:
            said = "You know every word."
        self.hint.config(text=f"{said}\n\nClick any word to see its dictionary entry, its parse and your card for it.")

    def fit(self):
        """Be as high as the sentence is, up to a point. One there's no room for is in smaller letters, and scrolls if
        that isn't enough: what's under it is never pushed out of the window."""
        t = self.text
        for font in self.fonts:
            t.config(font=font)
            n = t.count("1.0", "end", "displaylines")
            lines, most = (n[0] if isinstance(n, tuple) else n) or 1, self.page.most_lines(font)
            if lines <= most:
                break
        lines = max(1, min(most, lines))
        if lines != int(t.cget("height")):
            t.config(height=lines)

    def word_opened(self, words: QuoteWords, start: int, end: int):
        """A word has been chosen: show its panel in place of the hint."""
        self._mark("word", start, end)
        if self.word is not words:
            for other in self.words.values():
                if other is not words:
                    other.panel.side.grid_remove()
            self.word = words
            words.panel.side.grid()
            self.page.lay_out()
        self.text.see(f"1.0+{start}c")

    def close_word(self):
        """Put the word's panel away."""
        if self.word is None:
            return
        self.word.at = self.word.sel = None
        self.word.panel.side.grid_remove()
        self.word = None
        self._mark("word")
        self.page.lay_out()

    def cards_changed(self):
        """Your cards or the library may have changed: show the words as they are now."""
        if self.quote is not None:
            self.mark_new()
            self.mark_word()


class YourTranslations:
    """The list of the sentences you've translated."""

    def __init__(self, page: SentencesPage, parent: tk.Frame):
        self.page, self.app = page, page.app
        s = self.s = page.s
        self.its: dict[str, MyTranslation] = {}
        f = self.frame = tk.Frame(parent, bg=BG)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=1)
        style = ttk.Style(self.app.root)
        style.configure("Mine.Treeview", rowheight=int(30 * s), font=(greek_family(self.app.root), 12))
        t = self.tree = ttk.Treeview(f, columns=("sentence", "mine", "from", "when"), show="headings", style="Mine.Treeview",
                                     selectmode="browse")
        for col, name, width, wide in (("sentence", "Sentence", 170, True), ("mine", "Your translation", 160, True),
                                       ("from", "From", 150, False), ("when", "Changed", 92, False)):
            t.heading(col, text=name, anchor="w")
            t.column(col, width=int(width * s), minwidth=int(80 * s), stretch=wide, anchor="w")
        t.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Scrollbar(f, orient="vertical", command=t.yview)
        bar.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=bar.set)
        t.bind("<Double-1>", lambda e: t.identify_row(e.y) and self.open())
        t.bind("<Return>", lambda e: self.open())
        keys.bind(t, "list.delete", lambda e: self.remove())
        btns = tk.Frame(f, bg=BG)
        btns.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(int(8 * s), 0))
        FlatButton(btns, "Open", self.open, kind="primary", font=F_SMALL, pady=5).pack(side="left")
        FlatButton(btns, "Remove", self.remove, kind="ghost", font=F_SMALL, pady=5).pack(side="left", padx=(6, 0))
        send_button(btns, self.app, lambda: NODES["translation"].of(m) if (m := self.chosen()) is not None else None,
                    font=F_SMALL,
                    pady=5).pack(side="left", padx=(6, 0))
        self.none = tk.Label(f, bg=BG, fg=TEXT_DIM, font=F_UI, justify="center",
                             text="What you write under a sentence is kept here.")

    def refresh(self):
        """Show them as they are now."""
        t = self.tree
        chosen = t.selection()
        t.delete(*t.get_children())
        self.its = {str(m.id): m for m in self.app.my_translations.all()}
        for item, m in self.its.items():
            when = f"{datetime.fromtimestamp(m.changed):%d %b %Y}".lstrip("0")
            t.insert("", "end", iid=item, values=(m.quote.line, " ".join(m.mine.split()),
                                                  f"{m.quote.source} {m.quote.cite}".rstrip(), when))
        if chosen and chosen[0] in self.its:
            t.selection_set(chosen[0])
        elif self.its:
            t.selection_set(next(iter(self.its)))
        if self.its:
            self.none.place_forget()
        else:
            self.none.place(relx=0.5, rely=0.4, anchor="center")

    def chosen(self) -> MyTranslation | None:
        """The one that's chosen in the list."""
        its = self.tree.selection()
        return self.its.get(its[0]) if its else None

    def open(self):
        """Show the one that's chosen as you left it."""
        m = self.chosen()
        if m is not None:
            self.page.show_mine(m)

    def remove(self):
        """Delete the one that's chosen, after asking."""
        m = self.chosen()
        if m is not None and messagebox.askyesno("Remove your translation",
                                                 f"Remove your translation of “{m.quote.line[:80]}”?",
                                                 parent=self.page.mgr.top):
            self.app.my_translations.remove(m.id)
            self.page.removed(m)
            self.refresh()


class SentencesPage:
    """The tab. `found` has every sentence there is with three new words or fewer, as your cards were when they were
    last looked at, and `queue` those still to come that have what you've chosen; `past` those you've been shown."""

    def __init__(self, mgr, parent):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        store = self.app.store
        self.lang = ""
        self.found: list[sentences.Found] = []
        self.queue: list[sentences.Found] = []
        self.past: list[Quote] = []
        self.seen: set[int] = set()
        self.new = max(0, min(sentences.MOST_NEW, store.setting_int("sentences_new")))
        self.kind = store.setting("sentences_kind") if store.setting("sentences_kind") in KINDS.values() else ""
        self.origin = store.setting("sentences_from") or ""
        self.places: list[tuple[str, str]] = []             # what can be chosen from, [(its name, the setting)]
        self.listing = False                                # your translations are being shown
        self._looked: tuple = ()                            # what `found` was worked out from
        self._looking = 0                                   # which look is wanted: earlier ones' answers are dropped
        self._results: queue.Queue = queue.Queue()
        self._job = None
        self._kept = ""                                     # your translation, as it was last saved
        self._since = 0.0                                   # when the sentence was shown
        self.short = False                                  # the window has no room for much under the sentence

        f = self.frame = tk.Frame(parent, bg=BG, padx=int(6 * s), pady=int(8 * s))
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=1)
        self._build_bar(f)
        self.note = tk.Label(f, bg=BG, fg=TEXT_DIM, font=F_SMALL, anchor="w", justify="left")
        self.note.bind("<Configure>", lambda e: self.note.config(wraplength=max(200, e.width - 4)))
        self.note.grid(row=1, column=0, sticky="ew", pady=(0, int(8 * s)))
        body = self.body = tk.Frame(f, bg=BG)
        body.grid(row=2, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        left = self.left = tk.Frame(body, bg=BG)
        left.grid(row=0, column=0, sticky="nsew")
        left.columnconfigure(0, weight=1)
        left.rowconfigure(5, weight=1)
        side = self.side = tk.Frame(body, bg=SURFACE, width=int(400 * s), padx=int(18 * s), pady=int(14 * s))
        side.grid(row=0, column=1, sticky="ns", padx=(int(16 * s), 0))
        side.grid_propagate(False)
        side.columnconfigure(0, weight=1)
        side.rowconfigure(1, weight=1)
        body.bind("<Configure>", self._fit)
        self.sentence = SentenceText(self, left, side)
        self._build_yours(left)
        self.answers = SentenceAnswers(self.app, body)
        self.lay_out()
        self.mine = YourTranslations(self, f)

    # ------------------------------------------------------------ layout
    def _build_bar(self, f: tk.Frame):
        s, bar = self.s, Flow(f)
        self.bar = bar
        bar.grid(row=0, column=0, sticky="ew", pady=(0, int(8 * s)))
        small = {"font": F_SMALL, "padx": int(10 * s), "pady": int(5 * s)}
        self.lang_chips = {lang: Chip(bar, name, lambda lang=lang: self.choose_lang(lang), BG, **small)
                           for lang, name in LANG_NAMES.items()}
        self.new_lbl = tk.Label(bar, text="Words new to you:", bg=BG, fg=MUTED, font=F_SMALL, pady=int(5 * s))
        self.new_chips = [Chip(bar, name, lambda n=n: self.choose_new(n), BG, **small)
                          for n, name in enumerate(HOW_MANY)]

        def choice(width, chosen):
            box = ttk.Combobox(bar, state="readonly", width=width, font=F_SMALL)
            box.bind("<<ComboboxSelected>>", lambda e: (box.selection_clear(), chosen(box.current())))
            return box

        self.kind_box = choice(15, self.choose_kind)
        self.kind_box.config(values=list(KINDS))
        self.from_box = choice(28, self.choose_from)
        self.mine_btn = Chip(bar, "Your translations", self.toggle_mine, BG, **small)

    def _build_yours(self, left: tk.Frame):
        """The box for a translation of your own, and the buttons."""
        s = self.s
        self.yours_lbl = tk.Label(left, text="Your translation, if you'd like to try", bg=BG, fg=MUTED, font=F_SMALL,
                                  anchor="w")
        self.yours_lbl.grid(row=2, column=0, sticky="ew")
        b = self.box = text_box(left, 2)
        b.grid(row=3, column=0, sticky="ew", pady=(int(2 * s), 0))
        b.bind("<<Modified>>", self._typed)
        keys.bind(b, "every.done", lambda e: (self.compare(), "break")[1])
        btns = self.buttons = Flow(left)
        btns.grid(row=4, column=0, sticky="ew", pady=(int(8 * s), int(4 * s)))
        btns.bind("<Configure>", lambda e: self.sentence.fit(), add="+")        # (they can take two lines)
        small = {"font": F_SMALL, "padx": int(12 * s), "pady": int(5 * s)}
        self.compare_btn = FlatButton(btns, "Show the translation", self.compare, **small)
        self.next_btn = FlatButton(btns, "Next sentence", self.next, kind="primary", **small)
        self.back_btn = FlatButton(btns, "Back", self.back, kind="ghost", **small)
        self.open_btn = FlatButton(btns, "Open in text", self.open_in_text, kind="ghost", **small)
        self.kept_lbl = tk.Label(btns, bg=BG, fg=MUTED, font=F_SMALL, pady=int(5 * s))

    def _fit(self, e):
        self.side.config(width=panel_width(e.width, self.s))
        if (e.height < SHORT * self.s) != self.short:
            self.short = not self.short
            self.lay_out()
        self.sentence.fit()

    def most_lines(self, font: tkfont.Font) -> int:
        """How many lines of a sentence there's room for in this font, with your translation and the buttons under it."""
        height = self.body.winfo_height()
        if height <= 1 or not hasattr(self, "kept_lbl"):    # (it isn't showing yet)
            return MOST_LINES
        under = sum(w.winfo_reqheight() for w in (self.sentence.place, self.yours_lbl, self.box, self.buttons))
        room = height - under - int(36 * self.s)            # (the space between them)
        return max(2, min(MOST_LINES, room // (font.metrics("linespace") + int(4 * self.s))))

    def lay_out(self):
        """What's beside the sentence: the word that's open, or else what's said about the words. What it can be
        compared with is under it; in a short window there's no room there, and it's beside it, when no word is open."""
        if not hasattr(self, "answers"):                # (still being made)
            return
        word, answers = self.sentence.word is not None, self.answers.frame
        beside = self.short and self.answers.words is not None
        self.answers.color(SURFACE if beside else BG)
        for w in (self.sentence.hint, self.sentence.area, answers):
            w.grid_remove()
        if word:
            self.sentence.area.grid(row=1, column=0, sticky="nsew")
        elif not beside:
            self.sentence.hint.grid()
        if self.answers.words is None:
            return
        if not beside:
            answers.grid(in_=self.left, row=5, column=0, sticky="nsew")
        elif not word:
            answers.grid(in_=self.side, row=1, column=0, sticky="nsew")
        answers.lift()

    # ------------------------------------------------------------ what to show
    def refresh(self):
        """Called when the tab is shown, and when your cards or texts change."""
        self._languages()
        self._from()
        self.sentence.cards_changed()
        self.mine_btn.config(text=f"Your translations · {self.app.my_translations.count()}")
        self.bar.show(*self.bar.shown)
        if self.listing:
            self.mine.refresh()
        self.app.sentences.bring_up_to_date(self.app.library.stamp)
        self._watch()

    def _languages(self):
        """Offer the languages you study. The last one chosen is shown, or the first."""
        langs = self.app.store.languages()
        lang = self.lang or self.app.store.setting("sentences_lang")
        lang = lang if lang in langs else langs[0]
        shown = [self.lang_chips[l] for l in langs] if len(langs) > 1 else []
        self.bar.show(*shown, self.new_lbl, *self.new_chips, self.kind_box, self.from_box, self.mine_btn)
        self.kind_box.current(list(KINDS.values()).index(self.kind))
        if lang != self.lang:
            self._set_lang(lang)

    def _set_lang(self, lang: str):
        self.lang, self.found, self.queue, self.past = lang, [], [], []
        for code, chip in self.lang_chips.items():
            chip.set(code == lang)
        self._looked = ()
        self._show(None)

    def _from(self):
        """What the sentences can come from: any text, those of a category, or one."""
        lib = self.app.library
        works = [w for w in lib.works() if sentences.lang_of_urn(w["urn"]) == self.lang]
        inside = lib.category_of()
        self.places = [(ANYWHERE, "")]
        for cat, depth in lib.category_tree():
            ids = {cat["id"], *lib.inside(cat["id"])}
            if any(inside.get(w["urn"]) in ids for w in works):
                self.places.append(("   " * depth + f"In {cat['name']}", f"cat:{cat['id']}"))
        self.places += [(", ".join(filter(None, work_names(w))), w["urn"]) for w in works]
        settings = [setting for _, setting in self.places]
        if self.origin not in settings:
            self.origin = ""
        self.from_box.config(values=[name for name, _ in self.places])
        self.from_box.current(settings.index(self.origin))

    def choose_lang(self, lang: str):
        """Show sentences in this language."""
        if lang != self.lang:
            self.keep()
            self.app.store.set_setting("sentences_lang", lang)
            self._set_lang(lang)
            self.leave_mine()
            self.refresh()

    def choose_new(self, n: int):
        """Show sentences with this many words that are new to you."""
        self.new = n
        self._chosen("sentences_new", n)

    def choose_kind(self, i: int):
        """Show prose, verse, or both."""
        self.kind = list(KINDS.values())[i]
        self._chosen("sentences_kind", self.kind)

    def choose_from(self, i: int):
        """Show sentences from all your texts, a category of them, or one."""
        self.origin = self.places[i][1]
        self._chosen("sentences_from", self.origin)

    def _chosen(self, setting: str, value):
        self.app.store.set_setting(setting, str(value))
        self.leave_mine()
        self.keep()
        self._line_up()
        self._show_next()

    # ------------------------------------------------------------ finding them
    def _watch(self):
        """Look for sentences if there's something new to go by, and show what has been found. It comes back until
        there's nothing more to wait for."""
        if self._job is not None:
            self.app.root.after_cancel(self._job)
            self._job = None
        if not self.frame.winfo_exists():
            return
        while not self._results.empty():
            asked, looked, found = self._results.get()
            if asked == self._looking:
                self._looking, self._looked, self.found = 0, looked, found
                self._line_up()
                if self.sentence.quote is None and not self.listing:
                    self._show_next()
        its = self.app.sentences
        busy = its.busy                                 # (asked first: if it ends just now, there's one more look)
        now = (self.lang, self.app.store.version, self.app.library.stamp, its.version)
        if now != self._looked and not self._looking:
            self._looking = time.monotonic_ns()
            threading.Thread(target=self._look, args=(self._looking, now, sentences.snapshot(self.app.vocab)), daemon=True,
                             name="find sentences").start()
        self._say()
        if self._looking or busy:
            self._job = self.app.root.after(150, self._watch)

    def _look(self, asked: int, looked: tuple, vocab):
        """In the background: the sentences there are."""
        try:
            found = sentences.readable(self.app.sentences.path, vocab, looked[0])
        except Exception as e:  # noqa: BLE001  (the list can't be read: it's as good as empty)
            self.app.sentences.error, found = str(e), []
        self._results.put((asked, looked, found))

    def _fits(self, f: sentences.Found, urns: set[str] | None) -> bool:
        return (not self.kind or f.verse == (self.kind == "verse")) and (urns is None or f.urn in urns)

    def _line_up(self):
        """Put those that have what you've chosen in the queue, in no order, and count what there is."""
        urns = None
        if self.origin.startswith("cat:"):
            cid = int(self.origin[4:])
            ids = {cid, *self.app.library.inside(cid)}
            urns = {urn for urn, its in self.app.library.category_of().items() if its in ids}
        elif self.origin:
            urns = {self.origin}
        fit = [f for f in self.found if self._fits(f, urns)]
        self.counts = [sum(len(f.new) == n for f in fit) for n in range(len(HOW_MANY))]
        for n, chip in enumerate(self.new_chips):
            chip.config(text=f"{HOW_MANY[n]} · {self.counts[n]:,}")
            chip.set(n == self.new and not self.listing)
        self.bar.show(*self.bar.shown)
        its = self._to_do([f for f in fit if len(f.new) == self.new])
        fresh = [f for f in its if f.id not in self.seen]
        if not fresh:                                   # you've seen them all: again from the start
            self.seen -= {f.id for f in its}
            here = self.sentence.quote.id if self.sentence.quote else None
            fresh = [f for f in its if -f.id != here] or its
        random.shuffle(fresh)
        self.queue = fresh
        self._say()

    def _to_do(self, its: list[sentences.Found]) -> list[sentences.Found]:
        """Those you haven't translated."""
        done = self.app.my_translations.places()
        return [f for f in its if (f.urn, *f.start) not in done]

    counts = [0] * len(HOW_MANY)

    def _say(self):
        """The line over the sentence: what's going on, or that there aren't many."""
        its, text = self.app.sentences, ""
        if self.listing:
            text = "The sentences you've translated, the latest first. Double-click one to open it."
        elif not self.app.library.available:
            text = "The sentences come from your own texts. Import some on the Library page first."
        elif its.busy and its.total:
            text = (f"Going through your texts for sentences: {its.done + 1} of {its.total}. This is only done once for "
                    "each.")
        elif self._looking and not self.found:
            text = "Looking for sentences…"
        elif its.error:
            text = f"The list of sentences couldn't be made: {its.error}"
        elif not self._looking and self.counts[self.new] < sentences.FEW:
            n = self.counts[self.new]
            has = ("no words that are new to you" if self.new == 0 else "just one word that's new to you"
                   if self.new == 1 else f"{HOW_MANY[self.new].lower()} words that are new to you")
            text = (f"{'There are only ' + str(n) if n > 1 else 'There is only one' if n else 'There are no'} "
                    f"sentence{'s' * (n != 1)} here with {has}. You'll get more by allowing more new words, by adding easy "
                    f"prose on the Library page, and as you learn the commonest words of your texts (its Pre-read).")
        if text != self.note.cget("text"):
            self.note.config(text=text)
            self.note.grid() if text else self.note.grid_remove()

    # ------------------------------------------------------------ one after another
    def _show(self, quote: Quote | None):
        """Show a sentence, with what you've made of it if you have."""
        self.answers.clear()
        self._since = time.monotonic()
        self.sentence.show(quote)
        self.lay_out()
        mine = self.app.my_translations.of(quote.urn, quote.text, quote.cite) if quote else None
        self._kept = mine.mine if mine else ""
        self.box.delete("1.0", "end")
        self.box.insert("1.0", self._kept)
        self.box.edit_reset()
        when = f"Kept, {datetime.fromtimestamp(mine.changed):%d %b %Y}".replace(", 0", ", ") if mine else ""
        self.kept_lbl.config(text=when)
        self._buttons()

    def _buttons(self):
        there = self.sentence.quote is not None
        for w in (self.yours_lbl, self.box):
            w.grid() if there else w.grid_remove()
        its = [self.compare_btn, self.next_btn, *([self.back_btn] if self.past else []), self.open_btn, self.kept_lbl]
        self.compare_btn.config(text="Compare" if self.box.get("1.0", "end").strip() else "Show the translation")
        self.buttons.show(*(its if there else []))

    def _show_next(self):
        """Show the next in the queue that's still in its text, and still has no more new words than it says."""
        while self.queue:
            f = self.queue.pop()
            self.seen.add(f.id)
            quote = sentences.as_quote(f, self.app.library)
            if quote is None:
                continue
            self._show(quote)
            if len({info["unit"] for _, _, info in self.sentence.new_words()}) <= len(f.new):
                return
        self._show(None)

    def next(self):
        """Go on to another sentence."""
        self.keep()
        if self.sentence.quote is not None:
            self.past.append(self.sentence.quote)
            if time.monotonic() - self._since >= A_LOOK:
                FirstWeeks(self.app.store).count_sentence(self.lang)
        self.queue = self._to_do(self.queue)            # (they may have been lined up before you translated this one)
        if not self.queue:
            self._line_up()
        self._show_next()

    def back(self):
        """Go back to the sentence before."""
        if self.past:
            self.keep()
            self._show(self.past.pop())

    def open_in_text(self):
        """Open the reader at the sentence."""
        quote, words = self.sentence.quote, self.sentence.read_words()
        if words.urn and words.spans:
            info = words.spans[0][2]
            self.app.open_reader(quote.urn).go_to(info["pidx"], info["start"])
        else:
            self.kept_lbl.config(text="Its text isn't in your library any more")
            self._buttons()

    # ------------------------------------------------------------ your translation
    def _typed(self, _=None):
        if self.box.edit_modified():
            self.box.edit_modified(False)
            self._buttons()

    def keep(self):
        """Save what you've written, if it's changed."""
        quote, mine = self.sentence.quote, self.box.get("1.0", "end").strip()
        if quote is None or mine == self._kept:
            return
        self.app.my_translations.save(quote, mine)
        self._kept = mine
        self.kept_lbl.config(text="Kept" if mine else "")
        self.mine_btn.config(text=f"Your translations · {self.app.my_translations.count()}")
        self.bar.show(*self.bar.shown)
        self._buttons()

    def compare(self):
        """Show the published translation and what the words mean, and keep yours."""
        if self.sentence.quote is not None:
            self.keep()
            self.answers.show(self.sentence.read_words())
            if self.short:
                self.sentence.close_word()
            self.lay_out()

    def toggle_mine(self):
        """Show the list of your translations, or go back from it."""
        self.keep()
        self.listing = not self.listing
        self._swap()

    def leave_mine(self):
        """Go back from the list of your translations, if it's showing."""
        if self.listing:
            self.listing = False
            self._swap()

    def _swap(self):
        """Show the list of your translations in place of the sentence, or the sentence."""
        self.mine_btn.set(self.listing)
        for n, chip in enumerate(self.new_chips):
            chip.set(n == self.new and not self.listing)
        if self.listing:
            self.body.grid_remove()
            self.mine.frame.grid(row=2, column=0, sticky="nsew")
            self.mine.refresh()
        else:
            self.mine.frame.grid_remove()
            self.body.grid()
            if self.sentence.quote is None:
                self._show_next()
        self._say()

    def show_mine(self, m: MyTranslation):
        """Open a sentence you've translated."""
        if self.sentence.quote is not None:
            self.past.append(self.sentence.quote)
        self._show(m.quote)
        self.leave_mine()

    def removed(self, m: MyTranslation):
        """Your translation was removed from the list: it goes from the box too, if it's there."""
        q = self.sentence.quote
        if q is not None and (q.urn, q.text, q.cite) == (m.quote.urn, m.quote.text, m.quote.cite):
            self._kept = ""
            self._show(q)
        self.mine_btn.config(text=f"Your translations · {self.app.my_translations.count()}")
        self.bar.show(*self.bar.shown)

    # ------------------------------------------------------------
    def languages_changed(self):
        """Settings changed the languages you study."""
        self.lang = ""
        self.refresh()

    def close(self):
        """The app is ending: keep what you've written."""
        self.keep()
