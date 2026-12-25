"""The Practice page's Forms tab: three drills on the forms of words (core/form_drill.py): name this form, from your own texts;
give the form; and fill in the table. You choose what to practise. What you didn't know comes back in the same round, and
first in the next ones.

At the left is the question (form_questions.py); at the right, once it's answered, what's right, with the table the form is
in and where the grammar has a word like it.

Nothing here changes when your cards are due, but any form can be made a card of its own (form_card.py)."""
from __future__ import annotations

import queue
import threading
import tkinter as tk

from scriptorium.core.form_drill import (DRILLS, GIVE, NAME, TABLE, TOPICS, Maker, Misses, Question, Round, words_known)
from scriptorium.grammar.links import BOOK_SHORT
from scriptorium.lang.first_forms import GRAMMAR
from scriptorium.lang.languages import LANG_NAMES, LANGUAGES
from scriptorium.texts import sentences
from scriptorium.ui.form_card import FormCardDialog
from scriptorium.ui.form_questions import VIEWS, FormTable, Marked
from scriptorium.ui.language_ui import UI
from scriptorium.ui.library_shelf import panel_width
from scriptorium.ui.scroller import Scroller, wrapped
from scriptorium.ui.theme import (BG, F_LABEL, F_SMALL, F_SMALL_BOLD, F_UI, GOOD, MUTED, SURFACE, TEXT, TEXT_DIM, WARN,
                                  Chip, FlatButton, Flow, by_key, greek_family, ui_semibold)

TITLE = "Forms"
ALL = "Everything"


class FormsPage:
    """The tab. `round` is the round of questions being asked, `view` the question that's showing, and `marked` what its
    answer came to, once it has one."""

    def __init__(self, mgr, parent):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        store = self.app.store
        self.lang = ""
        self.drill = store.setting("forms_drill") if store.setting("forms_drill") in DRILLS else NAME
        self.topics = {t for t in store.setting("forms_topics").split(",") if t in TOPICS}
        self.misses = Misses(store)
        self.round: Round | None = None
        self.view = None
        self.marked: Marked | None = None
        self.family = greek_family(self.app.root)
        self._results: queue.Queue = queue.Queue()
        self._asked = 0                                 # which round's questions are wanted
        self._job = None

        f = self.frame = tk.Frame(parent, bg=BG, padx=int(6 * s), pady=int(8 * s), takefocus=0, highlightthickness=0)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=1)
        f.bind("<Return>", lambda e: self.enter())
        small = {"font": F_SMALL, "padx": int(10 * s), "pady": int(5 * s)}
        bar = self.bar = Flow(f)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.lang_chips = {lang: Chip(bar, name, lambda lang=lang: self.choose_lang(lang), BG, **small)
                           for lang, name in LANG_NAMES.items()}
        self.gap = tk.Label(bar, text="·", bg=BG, fg=MUTED, font=F_SMALL, pady=int(5 * s))
        self.drill_chips = {d: Chip(bar, name, lambda d=d: self.choose_drill(d), BG, **{**small, "font": F_SMALL_BOLD})
                            for d, name in DRILLS.items()}
        self.accents_chip = Chip(bar, "Accents count", self.toggle_accents, BG, **small)
        what = self.what = Flow(f, gap=int(2 * s))
        what.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(int(2 * s), int(10 * s)))
        self.topic_chips = {t: Chip(what, "", lambda t=t: self.toggle_topic(t), BG, font=F_SMALL, padx=int(8 * s),
                                    pady=int(4 * s)) for t in ("", *TOPICS)}

        left = self.left = tk.Frame(f, bg=BG)
        left.grid(row=2, column=0, sticky="nsew")
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1)
        self.scroller = Scroller(left)
        self.scroller.grid(row=0, column=0, sticky="nsew")
        btns = self.buttons = Flow(left)
        btns.grid(row=1, column=0, sticky="ew", pady=(int(10 * s), 0))
        wide = {"font": F_SMALL, "padx": int(14 * s), "pady": int(5 * s)}
        self.check_btn = FlatButton(btns, "Check", self.check, kind="primary", **wide)
        self.next_btn = FlatButton(btns, "Next", self.next, kind="primary", **wide)
        self.again_btn = FlatButton(btns, "Another round", self.start, kind="primary", **wide)
        self.show_btn = FlatButton(btns, "Show me", self.give_up, kind="ghost", **wide)
        side = self.side = tk.Frame(f, bg=SURFACE, width=int(400 * s), padx=int(18 * s), pady=int(14 * s))
        side.grid(row=2, column=1, sticky="ns", padx=(int(16 * s), 0))
        side.grid_propagate(False)
        side.columnconfigure(0, weight=1)
        side.rowconfigure(0, weight=1)
        f.bind("<Configure>", lambda e: self._share_width())
        self.panel = Scroller(side, bg=SURFACE)
        self.panel.grid(row=0, column=0, sticky="nsew")

    def _share_width(self):
        """Give the panel beside the question its width. A table to fill in needs more room than what's said about it."""
        whole = self.frame.winfo_width()
        width = panel_width(whole, self.s)
        if self.drill == TABLE:
            width = min(width, max(int(180 * self.s), whole - int(450 * self.s)))
        self.side.config(width=width)

    # ------------------------------------------------------------ what to practise
    def refresh(self):
        """Called when the tab is shown."""
        langs = self.app.store.languages()
        lang = self.lang or self.app.store.setting("forms_lang")
        lang = lang if lang in langs else langs[0]
        self.lang_chips_shown = [self.lang_chips[x] for x in langs] if len(langs) > 1 else []
        self.app.sentences.bring_up_to_date(self.app.library.stamp)
        if lang != self.lang or self.round is None:
            self.lang = lang
            self._show_choices()
            self.start()

    def _show_choices(self):
        marks = [self.accents_chip] if LANGUAGES[self.lang].beta_code and self.drill != NAME else []
        langs = [*self.lang_chips_shown, self.gap] if self.lang_chips_shown else []
        self.bar.show(*langs, *self.drill_chips.values(), *marks)
        for lang, chip in self.lang_chips.items():
            chip.set(lang == self.lang)
        for d, chip in self.drill_chips.items():
            chip.set(d == self.drill)
        self.accents_chip.set(self.accents())
        for t, chip in self.topic_chips.items():
            chip.config(text=TOPICS[t][self.lang] if t else ALL)
            chip.set(t in self.topics if t else not self.topics)
        self.what.show(*self.topic_chips.values())

    def _chosen(self, setting: str, value: str):
        self.app.store.set_setting(setting, value)
        self._show_choices()
        self.start()

    def choose_lang(self, lang: str):
        """Practise this language's forms. It's remembered."""
        if lang != self.lang:
            self.lang = lang
            self._chosen("forms_lang", lang)

    def choose_drill(self, drill: str):
        """Do this drill. It's remembered."""
        if drill != self.drill:
            self.drill = drill
            self._share_width()
            self._chosen("forms_drill", drill)

    def toggle_topic(self, topic: str):
        """Practise these forms too, or no longer; with "", everything."""
        self.topics = (self.topics ^ {topic}) if topic else set()
        if len(self.topics) == len(TOPICS):
            self.topics = set()
        self._chosen("forms_topics", ",".join(t for t in TOPICS if t in self.topics))

    def accents(self) -> bool:
        """Whether accents and breathings count (the same setting as for typed answers)."""
        return self.app.store.setting("type_accents") == "1"

    def toggle_accents(self):
        """Let accents and breathings count, or not."""
        self.app.store.set_setting("type_accents", "0" if self.accents() else "1")
        self._show_choices()

    # ------------------------------------------------------------ a round
    def start(self):
        """Start a round of new questions. They're thought up in the background."""
        self._asked += 1
        self.view = self.marked = None
        self.round = Round(self.drill, self.misses)
        if not self.app.forms.available(self.lang):
            self.round = None
            self._say(UI[self.lang].no_forms)
            return
        vocab = sentences.snapshot(self.app.vocab)
        asked = self._asked
        known = words_known(self.app.store, vocab, self.lang)
        maker = Maker(self.app.forms, vocab, self.lang, frozenset(self.topics), known, self.misses.of(self.lang, self.drill),
                      self.app.sentences.path, stopped=lambda: asked != self._asked)
        self.few = len(known)
        self._say("Looking for forms…")
        threading.Thread(target=self._make, args=(asked, maker, self.drill), daemon=True, name="form drill").start()
        self._watch()

    def _make(self, asked: int, maker: Maker, drill: str):
        """In the background: the questions of a round."""
        try:
            for q in maker.questions(drill):
                self._results.put((asked, q))
        finally:
            self._results.put((asked, None))

    def _watch(self):
        """Put the questions that have been thought up in the round, and ask the first when it's there."""
        if self._job is not None:
            self.app.root.after_cancel(self._job)
            self._job = None
        if not self.frame.winfo_exists() or self.round is None:
            return
        while not self._results.empty():
            asked, q = self._results.get()
            if asked == self._asked and not self.round.all_in:
                self.round.add(q)
        if self.view is None and self.marked is None and not self.round.waiting:
            self._show()
        if not self.round.all_in:
            self._job = self.app.root.after(60, self._watch)

    def _clear(self):
        for body in (self.scroller.body, self.panel.body):
            for w in body.winfo_children():
                w.destroy()
        self.scroller.to_top()
        self.panel.to_top()

    def _say(self, text: str):
        """Show a line in place of a question."""
        self._clear()
        self.line(self.scroller.body, text, F_UI, TEXT_DIM)
        self.buttons.show()

    def _show(self):
        """Ask the next question, or say how the round went."""
        self._clear()
        self.view = self.marked = None
        q = self.round.question
        if q is None:
            if self.round.waiting:
                self._say("Looking for forms…")
                self._watch()
            else:
                self._finish()
            return
        body, r = self.scroller.body, self.round
        about = f"{r.done} OF {r.size if not r.all_in else r.there} DONE"
        if q in r.missed:
            about += " · AGAIN"
        elif q.before:
            about += " · YOU MISSED THIS BEFORE"
        self.line(body, about, F_SMALL_BOLD, MUTED)
        self.view = VIEWS[self.drill](self, body, q)
        self.answer_changed()
        self._beside(q)
        if self.mgr.showing("forms"):
            self.view.focus()

    def _beside(self, q: Question):
        """What's at the right before there's an answer: how it works."""
        said = {NAME: "Choose what the form is. Many forms can be more than one thing: any of them is right.",
                GIVE: "Type the form. If there are several, any of them is right.",
                TABLE: "Fill in what you know. Return goes to the next box."}[self.drill]
        self.line(self.panel.body, said, F_SMALL, TEXT_DIM)
        words = ("The words are those you know, by your cards." if self.few >= 60 else
                 "The words are those you know, by your cards, and the commonest ones." if self.few else
                 "The words are the commonest ones. As your cards teach you others, they come up here too.")
        self.line(self.panel.body, words, F_SMALL, TEXT_DIM, gap=8)

    def answer_changed(self):
        """Something was chosen or typed: there may be something to check now."""
        if self.view is not None and self.marked is None:
            self.buttons.show(*([self.check_btn] if self.view.ready() else []), self.show_btn)

    def enter(self):
        """Return: check, or go on to the next one."""
        if self.marked is not None:
            self.next()
        elif self.view is not None and self.view.ready():
            self.check()

    def check(self):
        """Check the answer, and show what's right."""
        if self.view is None or self.marked is not None:
            return
        self.marked = m = self.view.check()
        self.round.answer(m.right)
        q, body = self.view.q, self.panel.body
        for w in body.winfo_children():
            w.destroy()
        self.line(body, m.heading, ui_semibold(13), GOOD if m.right else WARN)
        for text in m.said:
            self.line(body, text, F_UI, TEXT, gap=3)
        table, lit = self.view.tables()
        if table is not None:
            self.line(body, table.title, F_SMALL_BOLD, MUTED, gap=14)
            FormTable(body, q.paradigm, table, self.family, lit).pack(fill="x", pady=(int(4 * self.s), 0))
        p = q.paradigm
        kind = {"n": "noun", "a": "adjective"}.get(p.pos, "")
        what = f"{kind}, {p.kind}" if kind and p.kind and kind not in p.kind else p.kind or kind
        self.line(body, f"{p.lemma}: {what}", F_SMALL, TEXT_DIM, gap=14)
        if p.section:
            link = self.line(body, f"A word like it: {BOOK_SHORT[GRAMMAR[self.lang]]} {p.section}",
                             (*F_SMALL[:2], "underline"), TEXT_DIM, gap=2)
            link.config(cursor="hand2")
            link.bind("<ButtonRelease-1>", lambda e: self.mgr.open_grammar(self.lang, p.section))
            by_key(link)
        if self.drill != TABLE:
            row = Flow(body, gap=int(6 * self.s))
            row.pack(fill="x", pady=(int(14 * self.s), 0))
            small = {"font": F_SMALL, "padx": int(10 * self.s), "pady": int(4 * self.s)}
            row.show(FlatButton(row, "Make a card of it…", self.make_card, **small),
                     *([FlatButton(row, "Open in text", self.open_in_text, kind="ghost", **small)]
                       if self.drill == NAME and self.view.where else []))
        self.buttons.show(self.next_btn)
        self.panel.to_top()
        if self.drill == NAME:
            self.view.focus()

    def give_up(self):
        """Show what's right, without an answer. It comes back, as if the answer had been wrong."""
        self.check()

    def next(self):
        """Go on to the next question."""
        if self.marked is not None and self.round is not None:
            self.round.next()
            self._show()
            self._watch()

    def _finish(self):
        """The round is over."""
        r, body = self.round, self.scroller.body
        if not r.there:
            self._say("There are no such forms among these words. Choose more to practise, above.")
            return
        self.line(body, "Done", ui_semibold(17))
        them = "tables" if self.drill == TABLE else "forms"
        self.line(body, f"You knew {'all' if r.first == r.there else r.first} {'' if r.first == r.there else 'of the '}{r.there} "
                  f"{them} the first time.", F_UI, TEXT_DIM, gap=4)
        if r.missed:
            self.line(body, "THESE WILL COME UP AGAIN", F_SMALL_BOLD, MUTED, gap=16)
            for q in r.missed:
                self.line(body, q.in_short(), (self.family, 13), gap=4)
        self.buttons.show(self.again_btn)
        self.frame.focus_set()

    # ------------------------------------------------------------ from the answer
    def make_card(self):
        """Make a card of the form that was asked."""
        view, q = self.view, self.view.q
        p, quote = q.paradigm, view.quote if self.drill == NAME else None
        said = (view.here or q.said()) if self.drill == NAME else [q.wanted()]
        FormCardDialog(self.app, self.mgr.top, self.lang, q.form or p.form(q.tag), p.lemma, said,
                       quote.line if quote else "", f"{quote.source} {quote.cite}".rstrip() if quote else "")

    def open_in_text(self):
        """Open the reader at the form."""
        where = self.view.where
        reader = self.app.open_reader(self.view.quote.urn)
        for k, passage in enumerate(reader.passages):
            if passage[0] == where.seq:
                reader.go_to(k, where.at)
                break

    # ------------------------------------------------------------ pieces the views use
    def line(self, parent: tk.Misc, text: str, font, fg: str = TEXT, gap: int = 0) -> tk.Label:
        """A line of text that wraps."""
        lbl = wrapped(parent, text, fg=fg, font=font)
        lbl.pack(fill="x", pady=(int(gap * self.s), 0))
        return lbl

    def about(self, parent: tk.Misc, lemma: str = "", before: str = ""):
        """What a word means, under it; with a headword, that too: "from λύω: loosen"."""
        gloss = self.app.lexicon.gloss(lemma or self.round.question.paradigm.lemma)
        self.line(parent, f"{before}{lemma}: {gloss}" if lemma and gloss else f"{before}{lemma}" if lemma else gloss, F_LABEL,
                  TEXT_DIM)

    def languages_changed(self):
        """Settings changed the languages you study, or a table of forms was built."""
        self.lang, self.round = "", None

    def close(self):
        """The app is ending: stop thinking up questions."""
        self._asked += 1
