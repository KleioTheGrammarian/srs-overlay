"""The Library page's Recommended tab: what you could read next, by the words you know (texts/recommend.py), and the
ready-made reading sets (texts/reading_sets.py).

A text you have opens in the reader, or gets a deck for its new words; one you don't have is downloaded, by the import
window. What there is to choose from is looked at in the background, as there are some two thousand texts."""
from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox
from typing import TYPE_CHECKING

from scriptorium.core.vocab import KNOWN_FROM
from scriptorium.lang import grade
from scriptorium.lang.languages import LANG_NAMES, lang_of, lang_of_urn
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.texts import reading_sets, recommend, sentences
from scriptorium.texts.finished import percent
from scriptorium.texts.library import work_names
from scriptorium.texts.reading_sets import MySets, ReadingSet
from scriptorium.texts.recommend import Lists, Text
from scriptorium.texts.translations import shared
from scriptorium.ui.graph.send import send_button
from scriptorium.ui.reading_set_dialog import ReadingSetDialog
from scriptorium.ui.scroller import Scroller, wrapped
from scriptorium.ui.theme import (BG, F_LABEL, F_SMALL, F_SMALL_BOLD, F_UI, GOOD, MUTED, SURFACE, TEXT, TEXT_DIM, Chip,
                                  FlatButton, Flow, ui_semibold)

if TYPE_CHECKING:
    from scriptorium.ui.library_page import LibraryPage

SECTIONS = (            # (which of recommend.Lists, what it's called, and what that means)
    ("now", "Read now", f"You know at least {recommend.GOAL}% of what's in these: nine words in ten."),
    ("few", "With a few more words", f"No more than {recommend.FEW} words to learn, and you'd know nine words in ten."),
    ("stretch", "A stretch", f"You know at least {recommend.STRETCH}%: slower going, with a word to look up in most lines."),
    ("nearest", "The nearest", "Not in reach yet, but these need the fewest words."),
)


def roughly(n: int) -> int:
    """A number that's an estimate, without more to it than there is."""
    step = 1 if n < 10 else 5 if n < 100 else 10 if n < 1000 else 100
    return round(n / step) * step


def how_much(t: Text) -> str:
    """How much of a text you know, and what some more words would do: "You know 88% of it. 40 more words make it 90%."."""
    said = f"You know {'' if t.mine else 'about '}{min(99, int(t.known.pct)) if t.known.pct < 100 else 100}% of it."
    if t.goal == 100 or not t.more:
        return said
    n = t.more if t.mine else roughly(t.more)
    return said + f" {'' if t.mine else 'About '}{n:,} more word{'s make' if n != 1 else ' makes'} it {t.goal}%."


def what_else(t: Text) -> str:
    """The rest there is to say of it: its level, its length, and what speaks for it."""
    level = f"Level {int(t.level)} · {grade.label(t.level)}" if t.level else ""
    words = f"{t.words:,} words" if t.mine else f"about {roughly(t.words):,} words"
    return " · ".join(filter(None, (
        level, words, "English translation" if t.translated else "", "by an author you've read" if t.liked else "",
        f"you've finished {percent(t.begun)} of it" if 0 < t.begun < 1 else "")))


class RecommendedTab:
    """The tab. `lists` is what's recommended now, and `texts` everything it was chosen from."""

    def __init__(self, page: LibraryPage, parent: tk.Frame):
        self.page, self.mgr, self.app = page, page.mgr, page.app
        s = self.s = page.s
        self.lang = ""
        self.texts: list[Text] = []
        self.lists = Lists([], [], [], [])
        self.mine = recommend.Mine(self.app.library.path)
        self._looked: tuple = ()                            # what `texts` was worked out from
        self._looking = 0                                   # which look is wanted: earlier ones' answers are dropped
        self._results: queue.Queue = queue.Queue()
        self._job = None
        self._to_sort: list[ReadingSet] = []                # sets that have been added, and have no category yet
        self._drawn = None                                  # what's on the screen, so that it isn't drawn again for nothing

        f = self.frame = tk.Frame(parent, bg=BG)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=1)
        bar = self.bar = Flow(f)
        bar.grid(row=0, column=0, sticky="ew")
        small = {"font": F_SMALL, "padx": int(10 * s), "pady": int(5 * s)}
        self.lang_chips = {lang: Chip(bar, name, lambda lang=lang: self.choose_lang(lang), BG, **small)
                           for lang, name in LANG_NAMES.items()}
        self.have_chip = Chip(bar, "Only texts I have", self.toggle_have, BG, **small)
        self.back_btn = FlatButton(bar, "", self.bring_back, kind="ghost", **small)
        self.send_btn = send_button(bar, self.app, lambda: NODES["next"].of(self.lang), **small)
        self.note = wrapped(f, fg=TEXT_DIM, font=F_UI)
        self.note.grid(row=1, column=0, sticky="ew", pady=(int(4 * s), int(6 * s)))
        self.scroller = Scroller(f)
        self.scroller.grid(row=2, column=0, sticky="nsew")

    # ------------------------------------------------------------ what's shown
    @property
    def only_mine(self) -> bool:
        """Whether only texts in the library are wanted."""
        return self.app.store.setting("recommend_have") == "1"

    def hidden(self) -> list[str]:
        """The texts you don't want suggested."""
        return self.app.store.setting("recommend_hidden").split()

    def refresh(self):
        """Called when the tab is shown, and when your cards or texts change."""
        langs = self.app.store.languages()
        lang = self.lang or self.app.store.setting("recommend_lang")
        lang = lang if lang in langs else langs[0]
        if lang != self.lang:
            self.lang, self.texts, self._looked, self._drawn = lang, [], (), None
            self.lists = Lists([], [], [], [])
            self.scroller.to_top()
        for code, chip in self.lang_chips.items():
            chip.set(code == lang)
        self.have_chip.set(self.only_mine)
        n = len([u for u in self.hidden() if lang_of_urn(u) == lang])
        self.back_btn.config(text=f"Bring back {'the one' if n == 1 else f'the {n}'} you've hidden")
        self.bar.show(*([self.lang_chips[x] for x in langs] if len(langs) > 1 else []), self.have_chip,
                      *([self.back_btn] if n else []), self.send_btn)
        while self._to_sort and self.app.library.db is not None:       # (there's no library before the first import)
            reading_sets.put_in_category(self.app.library, self._to_sort.pop())
        self._watch()

    def choose_lang(self, lang: str):
        """Recommend texts in this language. It's remembered."""
        self.app.store.set_setting("recommend_lang", lang)
        self.lang = ""
        self.refresh()

    def toggle_have(self):
        """Recommend only what's in the library, or the whole catalog too. It's remembered."""
        self.app.store.set_setting("recommend_have", int(not self.only_mine))
        self.refresh()

    def hide(self, t: Text):
        """Don't suggest this text any more."""
        self.app.store.set_setting("recommend_hidden", " ".join(dict.fromkeys([*self.hidden(), t.urn])))
        self.refresh()

    def bring_back(self):
        """Suggest the ones you've hidden again."""
        self.app.store.set_setting("recommend_hidden", " ".join(u for u in self.hidden() if lang_of_urn(u) != self.lang))
        self.refresh()

    # ------------------------------------------------------------ finding them
    def _state(self) -> tuple:
        """What it all depends on: when this changes, it's looked at again."""
        db = self.app.store.db
        marks = db.execute("SELECT COUNT(*), COALESCE(MAX(id), 0) FROM finished WHERE lost = 0").fetchone()
        return self.lang, self.app.store.version, self.app.library.stamp, *marks, self.app.store.setting(MySets.KEY)

    def _watch(self):
        """Look at the texts if there's something new to go by, and show what came of it. It comes back until there's
        nothing more to wait for."""
        if self._job is not None:
            self.app.root.after_cancel(self._job)
            self._job = None
        if not self.frame.winfo_exists():
            return
        while not self._results.empty():
            asked, looked, texts = self._results.get()
            if asked == self._looking:
                self._looking, self._looked, self.texts = 0, looked, texts
        now = self._state()
        if now != self._looked and not self._looking:
            self._looking = time.monotonic_ns()
            lib, done = self.app.library, self.app.finished
            works = lib.works()
            sizes = {w["urn"]: len(lib.sizes(w["urn"])) for w in works if w["urn"] in done.texts()}
            finished = {u: done.spans(u, sizes.get(u, 1)) for u in done.texts()}
            args = (self._looking, now, sentences.snapshot(self.app.vocab), works, finished,
                    done.texts() | self.app.reading.texts(), {u for x in self.sets_in(now[0]) for u in x.urns()})
            threading.Thread(target=self._look, args=args, daemon=True, name="recommend texts").start()
        self._show()
        if self._looking:
            self._job = self.app.root.after(100, self._watch)

    def _look(self, asked: int, looked: tuple, vocab, works, finished, read, sets):
        """In the background: what there is to choose from."""
        try:
            texts = recommend.look(looked[0], vocab, self.mine, works, finished, read, shared().texts(), sets)
        except Exception:  # noqa: BLE001  (the library is busy with an import: the next time will do)
            import traceback
            traceback.print_exc()
            texts = []
        self._results.put((asked, looked, texts))

    def words_known(self) -> int:
        """How many words of the language you know."""
        return sum(level >= KNOWN_FROM and lang_of(u[2:]) == self.lang for u, level in self.app.vocab.levels.items())

    def _show(self):
        """Draw what's recommended, if it's changed."""
        texts = [t for t in self.texts if t.mine or not self.only_mine]
        waiting, name = bool(self._looking and not self.texts), LANG_NAMES[self.lang]
        n = self.words_known()
        self.lists = recommend.choose(texts if n >= recommend.START else [], self.hidden())
        if waiting:
            note = "Looking at the texts…"
        elif not self.texts:
            note = ("There's nothing to choose from yet: import some texts, or download the catalog." if not self.only_mine
                    else "There's no such text in your library yet.")
        elif n < recommend.START:
            note = (f"Texts are recommended here once you know {recommend.START} {name} words. You know {n} so far. The commonest words help "
                    f"most, so start with the {name} Top 1000 deck, on the Cards page.")
        else:
            note = (f"By the {n:,} {name} words you know. Names don't count. For texts you don't have yet it's an estimate, "
                    "usually within two or three points.")
        self.note.config(text=note)
        sets = [] if waiting else self.sets_in(self.lang)
        have = {w["urn"] for w in self.app.library.works()}
        by_urn = {(t.urn, t.part): t for t in self.texts}
        drawn = (self.lang, waiting, self.lists, [(x, tuple(u in have for u in x.urns())) for x in sets])
        if drawn == self._drawn:
            return
        self._drawn = drawn
        body = self.scroller.body
        for w in body.winfo_children():
            w.destroy()
        body.columnconfigure(0, weight=1)
        self.rows, self.set_rows = {}, {}
        if waiting:
            return
        for key, title, about in SECTIONS:
            its = getattr(self.lists, key)
            if its:
                self._heading(body, title, about)
                for t in its:
                    self.rows[t.urn] = self._row(body, t)
        if not waiting:
            head = self._heading(body, "Reading sets", "A few texts on a theme. Adding a set downloads what you don't have, "
                                                       "and puts it in a category of its own.")
            FlatButton(head, "Make a set of your own…", self.make_set, kind="ghost", font=F_SMALL, pady=int(3 * self.s)
                       ).pack(side="right")
            for x in sets:
                self.set_rows[x.id] = self._set_row(body, x, have, by_urn)

    # ------------------------------------------------------------ drawing it
    def _heading(self, body: tk.Frame, title: str, about: str) -> tk.Frame:
        s = self.s
        head = tk.Frame(body, bg=BG)
        head.pack(fill="x", pady=(int(12 * s), 0), padx=(0, int(8 * s)))
        tk.Label(head, text=title, bg=BG, fg=TEXT, font=ui_semibold(13), anchor="w").pack(side="left")
        wrapped(body, about, fg=MUTED, font=F_SMALL).pack(fill="x", pady=(0, int(6 * s)))
        return head

    def _box(self, body: tk.Frame) -> tuple[tk.Frame, tk.Frame]:
        """A row's own frame, and the part of it that's written in; the buttons go in the frame's second column."""
        s = self.s
        box = tk.Frame(body, bg=SURFACE, padx=int(14 * s), pady=int(9 * s))
        box.pack(fill="x", pady=(0, int(6 * s)), padx=(0, int(8 * s)))
        box.columnconfigure(0, weight=1)
        left = tk.Frame(box, bg=SURFACE)
        left.grid(row=0, column=0, sticky="nsew")
        return box, left

    def _buttons(self, box: tk.Frame, *its: tuple) -> list[FlatButton]:
        s = self.s
        right = tk.Frame(box, bg=SURFACE)
        right.grid(row=0, column=1, sticky="ne", padx=(int(12 * s), 0))
        out = []
        for text, command, kind in its:
            out.append(FlatButton(right, text, command, kind=kind, font=F_SMALL, padx=int(10 * s), pady=int(4 * s)))
            out[-1].pack(side="left", padx=(int(6 * s), 0))
        return out

    def _row(self, body: tk.Frame, t: Text) -> tk.Frame:
        """A text, with why it's suggested and what can be done with it."""
        box, left = self._box(body)
        wrapped(left, ", ".join(filter(None, (t.author, f"{t.title} {t.part}".strip()))), fg=TEXT, font=F_LABEL).pack(fill="x")
        wrapped(left, how_much(t), fg=TEXT_DIM, font=F_UI).pack(fill="x", pady=(2, 0))
        wrapped(left, what_else(t), fg=MUTED, font=F_SMALL).pack(fill="x", pady=(2, 0))
        hide = ("Hide", lambda: self.hide(t), "ghost")
        if t.mine:
            learn = [("Pre-read deck…", lambda: self.page.preread(t.urn, t.part), "normal")] if t.more else []
            box.buttons = self._buttons(box, *learn, ("Read", lambda: self.read(t.urn, t.part), "normal"), hide)
        else:
            box.buttons = self._buttons(box, ("Download", lambda: self.download([t.urn]), "normal"), hide)
        return box

    def _set_row(self, body: tk.Frame, x: ReadingSet, have: set[str], known: dict[tuple[str, str], Text]) -> tk.Frame:
        """A reading set, with its texts under it."""
        s = self.s
        box, left = self._box(body)
        mine = x.id.startswith("my-")
        box.columnconfigure(1, minsize=int(140 * s))        # as wide as the widest button, so that the numbers line up
        missing = [u for u in x.urns() if u not in have]
        wrapped(left, x.name, fg=TEXT, font=F_LABEL).pack(fill="x")
        if x.about:
            wrapped(left, x.about, fg=TEXT_DIM, font=F_UI).pack(fill="x", pady=(2, int(4 * s)))
        for t in x.texts:
            row = tk.Frame(left, bg=SURFACE)
            row.pack(fill="x")
            its = known.get((t.urn, t.part)) or known.get((t.urn, ""))
            mark = tk.Label(row, text="✓" if t.urn in have else "·", bg=SURFACE, fg=GOOD if t.urn in have else MUTED,
                            font=F_SMALL_BOLD, width=2)
            mark.pack(side="left", anchor="n")
            if its is not None:
                tk.Label(row, text=f"{int(its.known.pct)}%", bg=SURFACE, fg=MUTED, font=F_SMALL).pack(side="right", anchor="n")
            why = wrapped(row, ": ".join(filter(None, (self._name(t), t.why))) if mine else t.why, fg=TEXT_DIM, font=F_SMALL)
            why.pack(side="left", fill="x", expand=True)
            if t.urn in have:
                why.config(cursor="hand2")
                why.bind("<Enter>", lambda e, w=why: w.config(fg=TEXT))
                why.bind("<Leave>", lambda e, w=why: w.config(fg=TEXT_DIM))
                why.bind("<ButtonRelease-1>", lambda e, t=t: self.read(t.urn, t.part))
        if missing:
            n = len(missing)
            text = "Add this set" if n == len(x.urns()) else f"Add the other {n}" if n > 1 else "Add the other one"
            box.buttons = self._buttons(box, (text, lambda: self.add_set(x), "normal"))
        else:
            said = tk.Label(box, text="In your library", bg=SURFACE, fg=GOOD, font=F_SMALL)
            said.grid(row=0, column=1, sticky="ne", padx=(int(12 * s), 0))
            box.buttons = []
        if mine:                                            # (one you made, or from a class pack)
            bar = tk.Frame(left, bg=SURFACE)
            bar.pack(anchor="w", pady=(int(4 * s), 0))
            for text, command in (("Change…", lambda: self.make_set(x)), ("Remove", lambda: self.remove_set(x))):
                FlatButton(bar, text, command, kind="ghost", font=F_SMALL, padx=int(6 * s), pady=2).pack(side="left")
        return box

    def _name(self, t: reading_sets.SetText) -> str:
        """What a text is called, with the part of it that's meant."""
        its = next((x for x in self.texts if x.urn == t.urn), None)
        work = self.app.library.work(t.urn)
        name = (", ".join(filter(None, (its.author, its.title))) if its else ", ".join(filter(None, work_names(work))) if work
                else t.urn)
        return f"{name} {t.part}".strip()

    # ------------------------------------------------------------ doing it
    def sets_in(self, lang: str) -> list[ReadingSet]:
        """The reading sets in a language: yours first, then the ready-made ones."""
        return MySets(self.app.store).sets_in(lang) + reading_sets.sets_in(lang)

    def make_set(self, its: ReadingSet | None = None):
        """Make a reading set, or change one of yours."""
        ReadingSetDialog(self.app, self.page.mgr.top, self.lang, self.refresh, its)

    def remove_set(self, x: ReadingSet):
        """Take one of your reading sets away, after asking."""
        if messagebox.askyesno("Reading set", f"Remove the reading set “{x.name}”? Its texts stay in your library.",
                               parent=self.page.mgr.top):
            MySets(self.app.store).remove(x.id)
            self.refresh()

    def read(self, urn: str, part: str = ""):
        """Open a text in the reader, at a part of it if there's one."""
        reader = self.app.open_reader(urn)
        span = self.app.library.part_spans(urn).get(part) if part else None
        if span:
            reader.go_to(span[0], 0)

    def download(self, urns: list[str]):
        """Get texts for the library, in the import window: at once if nothing is missing to read them well, or else it
        waits for you there."""
        self.page.open_import(urns=urns, at_once=True)

    def add_set(self, x: ReadingSet):
        """Put a reading set in the library: a category for it, and the texts that aren't there yet."""
        missing = [u for u in x.urns() if u not in {w["urn"] for w in self.app.library.works()}]
        self._to_sort.append(x)
        if missing:
            self.download(missing)
        self.refresh()
