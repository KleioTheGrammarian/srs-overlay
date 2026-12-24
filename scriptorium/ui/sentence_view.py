"""How a sentence fits together: a window with the reader's sentence laid out clause by clause, each under what it belongs
to, with its verb marked. Click a word to see what it goes with. OdyCy or LatinCy reads the sentence in the background,
and texts/clauses.py checks what it says against the words' forms."""
from __future__ import annotations

import queue
import sqlite3
import time
import tkinter as tk
from tkinter import font as tkfont, ttk

from scriptorium.core.vocab import CLAUSE_VERB
from scriptorium.jobs.models import nlp_python
from scriptorium.lang.languages import LANG_NAMES, LANGUAGES
from scriptorium.lang.parses import describe_morph
from scriptorium.notebook.nodes.reading import sentence_of
from scriptorium.production.reading import as_read
from scriptorium.texts import clauses
from scriptorium.texts.library import work_names
from scriptorium.texts.search import Text
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.graph.send import send_button
from scriptorium.ui.model_readers import reader_for
from scriptorium.ui.platform import bind_shortcut
from scriptorium.ui.scroller import wrapped
from scriptorium.ui.theme import (ACCENT, ACCENT_HI, BG, F_SMALL, F_UI, MUTED, ON_ACCENT, SURFACE, SURFACE_HI, TEXT, TEXT_DIM,
                                  FlatButton, greek_family, ui_font, ui_semibold)

LONG = 90                                       # words: more than the model can be trusted with
CAVEAT = ("{model}'s reading, checked against the words' forms. About one sentence in eight still has something wrong in it, "
          "and more in verse.")


class SentenceView:
    """The window. There's one: show() puts another sentence in it."""
    _open: SentenceView | None = None

    @classmethod
    def show(cls, app, urn: str, pidx: int, start: int, near=None) -> SentenceView:
        """Lay out the sentence that has this place in it: a passage of the text by number, and a letter of it."""
        w = cls._open
        if w is None or not w.top.winfo_exists() or w.app is not app:
            w = cls._open = cls(app, near)
        w.put(urn, pidx, start)
        w.top.deiconify()
        bring_forward(w.top, w.top)
        return w

    def __init__(self, app, near=None):
        self.app, self.urn, self.lang = app, "", ""
        self.text: Text | None = None                   # the text it's in, and its sentences
        self.sentences: list[tuple[int, int, int]] = []
        self.at = 0
        self.layout: clauses.Layout | None = None
        self.tokens: list = []                          # what the model made of it
        self.links: dict[int, clauses.Link] = {}
        self.sel: int | None = None
        self.asked: int | None = None
        self.got: queue.Queue = queue.Queue()
        self._asked_at, self._job = 0.0, None
        s = self.s = app.scale
        self.family = greek_family(app.root)
        top = self.top = tk.Toplevel(app.root, bg=BG, padx=int(20 * s), pady=int(16 * s))
        top.title("How the sentence fits together")
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(2, weight=1)
        top.minsize(int(560 * s), int(440 * s))
        head = tk.Frame(top, bg=BG)
        head.grid(row=0, column=0, sticky="ew")
        tk.Label(head, text="How it fits together", bg=BG, fg=TEXT, font=ui_semibold(15)).pack(side="left")
        self.next_btn = FlatButton(head, "Next ▸", lambda: self.step(1), font=F_SMALL, pady=4)
        self.next_btn.pack(side="right")
        self.back_btn = FlatButton(head, "◂ Previous", lambda: self.step(-1), font=F_SMALL, pady=4)
        self.back_btn.pack(side="right", padx=(0, int(6 * s)))
        self.place = wrapped(top, "", fg=TEXT_DIM, font=F_UI)
        self.place.grid(row=1, column=0, sticky="ew", pady=(int(2 * s), int(10 * s)))
        box = tk.Frame(top, bg=SURFACE)
        box.grid(row=2, column=0, sticky="nsew")
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)
        t = self.t = tk.Text(box, bg=SURFACE, fg=TEXT, font=(self.family, 15), wrap="word", relief="flat", bd=0,
                             cursor="arrow",
                             padx=int(18 * s), pady=int(14 * s), highlightthickness=0, height=8, width=30, state="disabled",
                             exportselection=False, selectbackground=SURFACE, selectforeground=TEXT)
        t.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Scrollbar(box, orient="vertical", command=t.yview)
        bar.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=bar.set)
        self.word = wrapped(top, "", fg=TEXT, font=ui_font(11))
        self.word.grid(row=3, column=0, sticky="ew", pady=(int(12 * s), 0))
        self.goes = wrapped(top, "", fg=TEXT_DIM, font=F_UI)
        self.goes.grid(row=4, column=0, sticky="ew", pady=(int(2 * s), 0))
        foot = tk.Frame(top, bg=BG)
        foot.grid(row=5, column=0, sticky="ew", pady=(int(12 * s), 0))
        FlatButton(foot, "Close", self.close, font=F_SMALL, pady=4).pack(side="right", anchor="s")
        send_button(foot, app, self._to_send, font=F_SMALL, pady=4).pack(side="right", anchor="s")
        self.install_btn = FlatButton(foot, "Install", self.install, kind="primary", font=F_SMALL, pady=4)
        self.caveat = wrapped(foot, "", fg=MUTED, font=F_SMALL)
        self.caveat.pack(side="left", fill="x", expand=True, padx=(0, int(12 * s)))
        self._tags()
        t.bind("<Button-1>", self._click)
        t.bind("<Motion>", lambda e: t.config(cursor="hand2" if self._word_at(e) is not None else "arrow"))
        top.bind("<Escape>", lambda e: self.close())
        top.bind("<Left>", lambda e: self.step(-1))
        top.bind("<Right>", lambda e: self.step(1))
        bind_shortcut(top, "<Control-w>", lambda e: self.close())
        place_center(top, int(760 * s), int(600 * s), near)
        style_window(top)

    def _tags(self):
        t, s = self.t, self.s
        bold = tkfont.Font(root=t, font=(self.family, 15, "bold"))
        t.tag_configure("label", font=F_SMALL, foreground=MUTED, spacing1=int(10 * s))
        t.tag_configure("opens", foreground=ACCENT_HI)
        t.tag_configure("verb", font=bold, foreground=CLAUSE_VERB)
        t.tag_configure("main", font=bold, foreground=CLAUSE_VERB, underline=True)
        t.tag_configure("note", font=F_UI, foreground=TEXT_DIM)
        t.tag_configure("with", background=SURFACE_HI)
        t.tag_configure("chosen", background=ACCENT, foreground=ON_ACCENT)
        for d in range(8):
            t.tag_configure(f"in{d}", lmargin1=int(30 * d * s), lmargin2=int((30 * d + 16) * s))

    # ------------------------------------------------------------ which sentence
    def put(self, urn: str, pidx: int, start: int):
        """Go to the sentence at a place in a text."""
        if urn != self.urn or self.text is None:
            db = sqlite3.connect(self.app.library.path, timeout=15)
            try:
                db.execute("PRAGMA query_only = 1")
                self.text = Text(db, urn)
            finally:
                db.close()
            self.urn, self.lang = urn, self.text.lang
            self.sentences = list(self.text.sentences())
        which = self.text.sentence_of(pidx, start)
        self.at = self.sentences.index(which) if which in self.sentences else 0
        self.read()

    def step(self, d: int):
        """To the sentence before or after."""
        to = self.at + d
        if 0 <= to < len(self.sentences):
            self.at = to
            self.read()

    def read(self):
        """Have the sentence read, and show it plain meanwhile."""
        self.sentence = its = self.text.sentence(self.sentences[self.at])
        self.layout, self.links, self.sel, self.asked = None, {}, None, None
        work = self.app.library.work(self.urn) or {}
        cite = self.text.cite(its.words[0].pidx, its.words[0].start) if its.words else ""
        self.place.config(text=" · ".join(filter(None, (", ".join(x for x in work_names(work) if x) if work else "", cite))))
        self.back_btn.config(fg=TEXT if self.at > 0 else MUTED)
        self.next_btn.config(fg=TEXT if self.at + 1 < len(self.sentences) else MUTED)
        self.goes.config(text="")
        self.install_btn.pack_forget()
        model = LANGUAGES[self.lang].model.name
        self.caveat.config(text=CAVEAT.format(model=model))
        self._write([(its.text, ("in0",))])
        if not nlp_python(self.lang):
            self.word.config(text=f"This needs {model}, which reads {LANG_NAMES[self.lang]} in its sentences. You can still read on "
                                  "without it.")
            self.caveat.config(text="")
            self.install_btn.config(text=f"Install {model}")
            self.install_btn.pack(side="left")
        elif len(its.words) > LONG:
            self.word.config(text="This sentence is too long to be laid out well.")
        elif its.words:
            self.word.config(text="Reading it…")
            self.asked = reader_for(self.app, self.lang).read([as_read(its.text, self.lang)], self.got)
            self._asked_at = time.time()
            if self._job is None:
                self._poll()

    def install(self):
        """Open the window that installs the language's model."""
        from scriptorium.jobs.setup import MODEL_STEPS
        from scriptorium.ui.setup_window import SetupWindow
        SetupWindow(self.app, [MODEL_STEPS[self.lang]])

    def _to_send(self) -> dict | None:
        """What a graph's node is of that shows this sentence; it needn't be read again."""
        if self.text is None or not self.sentence.words:
            return None
        read = {"tokens": [list(t[:5]) for t in self.tokens]} if self.layout is not None else {}
        return {**sentence_of(self.text, self.sentence.words), **read}

    def _poll(self):
        self._job = None
        got = None
        try:
            while True:
                got = self.got.get_nowait()
        except queue.Empty:
            pass
        if got is not None and got.n == self.asked:
            self.asked = None
            if got.error:
                self.word.config(text=got.error)
            else:
                self._lay_out(got.texts[0])
        if self.asked is not None:
            if reader_for(self.app, self.lang).loading and time.time() - self._asked_at > 0.6:
                self.word.config(text=f"Starting {LANGUAGES[self.lang].model.name}: a few seconds, the first time…")
            self._job = self.top.after(50, self._poll)

    # ------------------------------------------------------------ the sentence, laid out
    def _lay_out(self, tokens: list):
        its, parsed, text = self.sentence, self.app.vocab.parsed(self.lang), self.text
        reads, cans, spans = [], [], []
        for w in its.words:
            p = text.passages[w.pidx]
            form = p[3][w.start:w.end]
            reads.append(parsed.word(form, w.lid, w.mid, self.urn, p[0], w.start))
            cans.append(parsed.morph.analyses(form) if parsed.morph is not None and parsed.morph.available else [])
            spans.append((w.at, w.at + w.end - w.start))
        self.layout = lay = clauses.lay_out(self.lang, clauses.gather(its.text, spans, reads, cans, tokens))
        self.links = clauses.links(self.lang, lay)
        out: list[tuple[str, tuple[str, ...]]] = [(its.text[:spans[0][0]], ("in0",))] if spans[0][0] else []
        before, begun = None, set()
        for i, w in enumerate(lay.words):
            k = lay.of[i]
            c, depth = lay.clauses[k], f"in{min(lay.depth(k), 7)}"
            if k != before:
                if before is not None:
                    out.append(("\n", ()))
                if k not in begun:
                    out.append((lay.label(k) + "\n", ("label", depth)))
                before = k
                begun.add(k)
            tags = [depth, f"w{i}"]
            if i == c.verb:
                tags.append("main" if c.opens is None and c.beside is None and not c.aside else "verb")
            elif i == c.opens:
                tags.append("opens")
            out += [(w.form, tuple(tags)), (w.after, (depth,))]
        self.tokens = tokens
        self._write(out)
        self.word.config(text=self.summary())

    def summary(self) -> str:
        """The main verb or verbs, in a line."""
        lay = self.layout
        verbs = [lay.words[c.verb].form for c in lay.clauses
                 if c.opens is None and c.beside is None and not c.aside and c.verb is not None]
        if not verbs:
            return "Its main verb is left out, or it's only part of a sentence. Click a word to see what it goes with."
        return ("The main verb is " if len(verbs) == 1 else "The main verbs are ") + \
            (" and ".join((", ".join(verbs[:-1]), verbs[-1])) if len(verbs) > 1 else verbs[0]) + \
            ". Click a word to see what it goes with."

    def _write(self, parts: list[tuple[str, tuple[str, ...]]]):
        t = self.t
        t.config(state="normal")
        t.delete("1.0", "end")
        for text, tags in parts:
            t.insert("end", text, tags)
        t.config(state="disabled")
        t.yview_moveto(0)

    # ------------------------------------------------------------ a word
    def _word_at(self, e) -> int | None:
        at = self.t.index(f"@{e.x},{e.y}")
        return next((int(tag[1:]) for tag in self.t.tag_names(at) if tag[0] == "w" and tag[1:].isdigit()), None)

    def _click(self, e):
        k = self._word_at(e)
        if k is not None:
            self.choose(k)
        return "break"

    def choose(self, i: int):
        """Say what a word is and what it goes with, and mark both."""
        self.sel, t, lay = i, self.t, self.layout
        for tag in ("chosen", "with"):
            t.tag_remove(tag, "1.0", "end")
        t.tag_add("chosen", *t.tag_ranges(f"w{i}"))
        its = ([self.links[i].to] if i in self.links else []) + [k for k, x in self.links.items() if x.to == i]
        for k in its:
            t.tag_add("with", *t.tag_ranges(f"w{k}"))
        w = lay.words[i]
        meaning = self.app.lexicon.short(w.lemma) if w.lemma else ""
        self.word.config(text=f"{w.form}: {describe_morph(w.pos, w.feats, self.lang)}" + (f" · {w.lemma}" if w.lemma else "") +
                         (f", “{meaning}”" if meaning else ""))
        self.goes.config(text=self.says(i))

    def says(self, i: int) -> str:
        """What a word goes with, and what goes with it, in words."""
        lay, w = self.layout, self.layout.words[i]
        c = lay.clauses[lay.of[i]]
        out = []
        if i == c.verb:
            out.append("The verb of the main clause." if c.opens is None and c.beside is None and not c.aside
                       else "The verb of its clause.")
        elif i == c.opens:
            out.append(f"It opens the clause whose verb is {lay.words[c.verb].form}.")
        if i in self.links:
            k = self.links[i]
            what = clauses.LINKS[k.what]
            verb = "is " if k.what in ("subject", "object") else "comes " if k.what == "after" else ""
            out.append(f"{'It' if out else w.form} {verb}"
                       f"{what} {lay.words[k.to].form}.")
        elif not out and w.head is not None and w.pos not in ("CCONJ", "SCONJ", "PART"):
            out.append(f"{LANGUAGES[self.lang].model.name} puts it with {lay.words[w.head].form}, but the forms don't bear that out "
                       "or say nothing about it.")
        mine = {}
        for k, x in self.links.items():
            if x.to == i:
                mine.setdefault(x.what, []).append(lay.words[k].form)
        names = {"subject": "Its subject: ", "object": "Its object: ", "agrees": "With it: ", "with": "Also with it: ",
                 "after": "It governs ", "of": "Belonging to it: "}
        out += [names[what] + ", ".join(forms) + "." for what, forms in mine.items()]
        return " ".join(out)

    def close(self):
        """Close the window. The model stays a while, for the next sentence."""
        if self._job:
            self.top.after_cancel(self._job)
        self._job = self.asked = None
        type(self)._open = None
        self.top.destroy()
