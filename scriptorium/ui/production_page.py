"""The Practice page's Production tab: sentences of your own, read and looked over.

Type Greek (or Beta Code) or Latin and press Check. OdyCy or LatinCy reads it in the
background (production/sentence_reader.py), and the page shows what the rules noticed
(production/checker.py), with the grammar's section on each, then a gloss: every word with the
form it was read as, what it goes with, and its entry in the dictionary.

Or do an exercise (exercise_card.py): the same box and the same check, and then a model answer. Those can be done without a
model too.

It's marked experimental, and it says so wherever it could be taken for a teacher's
verdict: a model can misread a sentence, the rules know only common mistakes, and
finding nothing doesn't mean a sentence is right.
"""
from __future__ import annotations

import queue
import re
import time
import tkinter as tk
from tkinter import messagebox

from scriptorium.core.look import pick
from scriptorium.grammar import links as grammar_links
from scriptorium.jobs.models import check_model, model_ok, nlp_python
from scriptorium.lang.greek import GREEK_LETTER, WORD_RE, beta_to_unicode, nfc
from scriptorium.lang.languages import LANGUAGES, LANG_NAMES, bare, match_key, word_re
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.production import (accents as production_accents, gloss as production_gloss, model,
                                    words as production_words)
from scriptorium.production.sentence_reader import SentenceReader
from scriptorium.texts import names
from scriptorium.texts.dictionaries import KINDS
from scriptorium.ui import keys
from scriptorium.ui.bookview import GREEK_WORD, LinkText, WordPopup, book_styles, chip, grammar_styles, set_chip
from scriptorium.ui.exercise_card import ExerciseCard, answer_tags
from scriptorium.ui.graph.send import add_send, send_button
from scriptorium.ui.language_ui import UI
from scriptorium.ui.model_readers import reader_for, readers_of
from scriptorium.ui.platform import bind_right_click
from scriptorium.ui.theme import (ACCENT, ACCENT_HI, BG, F_SMALL, F_UI, GOLD, MUTED, ON_ACCENT, SURFACE, SURFACE_HI,
                                  TEXT, TEXT_DIM, Chip, Clickable, FlatButton, greek_family, menu, ui_font,
                                  ui_semibold)

TITLE = "Production [EXPERIMENTAL]"
OWN, EXERCISES = "own", "exercises"
MODES = {OWN: "Sentences of your own", EXERCISES: "Exercises"}
GRAMMAR = {"grc": "Smyth", "la": "A&G"}
ABOUT = {OWN: "Write a sentence of your own and have its grammar looked over: what may be wrong with it and why, then each word's "
              "form and dictionary entry. It doesn't correct or translate anything for you.",
         EXERCISES: "There can be more right answers than the ones given here."}
LINES = {OWN: 3, EXERCISES: 2}          # how high the box is: with an exercise over it, there's less room for what's found
RED, AMBER = pick("#E5686C", "#C01F28"), pick("#EBA53F", "#8F5A00")
COLOR = {model.MISTAKE: RED, model.CHECK: AMBER}
LIMIT = 4000                # letters: a page or so at a time
NOTHING = "Nothing noticed"
NOT_A_YES = ("This doesn't mean it's correct, just that it's probably all right: none of the rules objected, and there "
             "are mistakes they can't see.")
NOT_A_NO = ("These are rules of thumb. They can be wrong about a sentence that's fine, and there may be mistakes they "
            "didn't see.")
READING_NOTE = ("How the program took each word, which can be wrong, above all where the sentence is. The meanings are "
                "each word's own in the dictionary, not a translation.")
# the dictionaries an entry can come from, the first to begin with
DICTS = {lang: (d.BIG, d.SMALL) for lang, d in KINDS.items()}
DICT_NAMES = {d: name for kind in KINDS.values() for d, name in kind.DICTS.items()}
EXCERPT = 560               # letters of an entry shown before "the whole entry"


def from_beta(text: str) -> str:
    """What was typed, in Greek letters: the words in Beta Code converted, Greek left alone."""
    text = nfc(text)
    if not re.search(r"[A-Za-z]", text):
        return text
    if not re.search(f"[{GREEK_LETTER}]", text):
        return beta_to_unicode(text)
    return re.sub(r"\*?[()/\\=+|]*[A-Za-z][A-Za-z()/\\=+|']*", lambda m: beta_to_unicode(m.group()), text)


def sentence_runs(text: str, lang: str) -> list[list[str]]:
    """What a rule says, as runs for a LinkText: the sentence's words («…») and any other
    Greek in the type of the language."""
    style = UI[lang].style
    out = []
    for k, part in enumerate(re.split(r"[«»]", text)):
        if k % 2:
            out.append([part, style + "b"])
            continue
        pos = 0
        for m in GREEK_WORD.finditer(part):
            out += [[part[pos:m.start()], ""], [m.group(), "g"]]
            pos = m.end()
        out.append([part[pos:], ""])
    return [r for r in out if r[0]]


def short_gloss(gloss: str, most: int = 30) -> str:
    """The first meaning or two of a dictionary's short definition, to go under a word."""
    gloss = re.sub(r"\s*\([^)]*\)", "", gloss.split(";")[0]).strip(" ,.:")
    if len(gloss) <= most:
        return gloss
    cut = gloss[:most + 1]
    return (cut.rpartition(",")[0] or cut.rpartition(" ")[0] or gloss[:most]).strip(" ,") + "…"


def without_gender(form: str) -> str:
    """nominative feminine or masculine singular → nominative singular"""
    return " ".join(re.sub(r"\b(masculine|feminine|neuter)\b( or )?", "", form).split())


def excerpt(runs: list, most: int = EXCERPT) -> tuple[list, bool]:
    """The beginning of a dictionary entry: (runs, whether that's all of it). When the
    principal parts go on a long while, they're cut short and it goes on from the first
    meaning."""
    if sum(len(r[0]) for r in runs) <= most * 1.25:
        return runs, True

    def take(rs, n):
        out, size = [], 0
        for r in rs:
            if size + len(r[0]) > n:
                cut = r[0][:n - size].rpartition(" ")[0] if r[1] != "h" else r[0]
                if cut:
                    out.append([cut, *r[1:]])
                break
            out.append(r)
            size += len(r[0])
        return out
    first, at = None, 0
    for k, r in enumerate(runs):
        if r[1] == "tr" and first is None:
            first = k
            break
        at += len(r[0])
    if first is None or at < most // 2:
        return take(runs, most) + [["…", ""]], False
    back = first                        # from the number of the sense, if it's just before
    while back > 0 and first - back < 4 and runs[back][1] != "n":
        back -= 1
    if runs[back][1] != "n":
        back = first
    return take(runs, most // 5) + [[" … ", ""]] + take(runs[back:], most - most // 5) + [["…", ""]], False


class ProductionPage:
    """The Production tab: the box you write in, and under it what the rules noticed and the gloss, or your
    saved sentences. Each language has a reader of its own, started when you first check something."""

    def __init__(self, mgr, parent):
        self.mgr, self.app = mgr, mgr.app
        self._said: dict[str, list[str]] = {}           # what the checker said of each text it has looked at
        s = self.s = mgr.s
        self.family = greek_family(self.app.root)
        self.lang = ""
        self.readers: dict[str, SentenceReader] = readers_of(self.app)
        self.asked: int | None = None               # what's being read (SentenceReader.ask's number)
        self.asked_at = 0.0
        self.result = None                          # the last sentence_reader.Result shown
        self.saved_id: int | None = None            # the saved sentence in the box, if it's one
        self.options: dict[str, list[str]] = {}     # the ways to accent each word that was filled in
        self.mode = self.app.store.setting("production_mode")       # one of MODES
        self.mode = self.mode if self.mode in MODES else OWN
        self.drafts: dict[tuple[str, str], str] = {}        # what's in the box in another language, or the other mode
        self.dict = {lang: d[0] for lang, d in DICTS.items()}
        self.whole: set[int] = set()                # entries shown in full
        self.listing = False                        # the saved sentences are being shown
        self.targets: dict[str, tuple] = {}         # what the links in the results do
        self.popup = None
        self._poll_job = self._beta_job = None
        self._built = ("", "")                      # what the setup card was built for, and in which mode

        book_styles(self.app.root, s)
        f = self.frame = tk.Frame(parent, bg=BG, padx=int(6 * s), pady=int(8 * s))
        f.columnconfigure(0, weight=1)
        f.rowconfigure(5, weight=1)
        modes = tk.Frame(f, bg=BG)
        modes.grid(row=0, column=0, sticky="w", pady=(0, int(6 * s)))
        self.mode_chips = {m: Chip(modes, name, lambda m=m: self.set_mode(m), BG, font=ui_semibold(9), padx=int(10 * s),
                                   pady=int(5 * s)) for m, name in MODES.items()}
        for c in self.mode_chips.values():
            c.pack(side="left", padx=(0, int(4 * s)))
        head = tk.Frame(f, bg=BG)
        head.grid(row=1, column=0, sticky="ew", pady=(0, int(12 * s)))
        head.columnconfigure(0, weight=1)
        self.lang_box = tk.Frame(head, bg=BG)       # shown when you study both languages
        self.lang_box.grid(row=0, column=1, sticky="ne", padx=(int(18 * s), 0))
        self.lang_chips: dict[str, tk.Label] = {}
        self.about = tk.Label(head, bg=BG, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        self.about.grid(row=0, column=0, sticky="ew", pady=(2, 0))

        self.exercise = ExerciseCard(f, self.app.store, s, self.family, self._another,
                                     lambda ref: self.mgr.open_grammar(self.lang, ref))
        self.exercise.grid(row=2, column=0, sticky="ew", pady=(0, int(10 * s)))
        send_button(self.exercise.card, self.app, lambda: NODES["exercise"].of(self.lang, self.exercise.now.id)
                    if self.exercise.now else None, font=F_SMALL, padx=0, pady=0).grid(row=4, column=0, sticky="w",
                                                                                       pady=(int(8 * s), 0))
        # the box, what Beta Code comes to, the buttons, the accents that were filled in
        self.work = tk.Frame(f, bg=BG)
        self.work.grid(row=3, column=0, sticky="ew")
        self.work.columnconfigure(0, weight=1)
        wrap = tk.Frame(self.work, bg=SURFACE_HI, padx=1, pady=1)
        wrap.grid(row=0, column=0, sticky="ew")
        wrap.columnconfigure(0, weight=1)
        b = self.box = tk.Text(wrap, height=LINES[self.mode], wrap="word", undo=True, bg=SURFACE, fg=TEXT,
                               insertbackground=TEXT,
                               relief="flat", bd=0, highlightthickness=0, padx=int(14 * s), pady=int(10 * s),
                               font=(self.family, 16), selectbackground=ACCENT, selectforeground=ON_ACCENT,
                               spacing2=int(3 * s))
        b.grid(row=0, column=0, sticky="ew")
        for level, color in COLOR.items():
            b.tag_configure(level, underline=True, underlinefg=color)
        keys.bind(b, "every.done", lambda e: (self.check(), "break")[1])
        keys.bind(b, "every.save", lambda e: (self.save(), "break")[1])
        b.bind("<<Modified>>", self._typed)
        bind_right_click(b, self._right_click)
        self.beta = tk.Label(self.work, bg=BG, fg=TEXT_DIM, font=(self.family, 14), anchor="w", justify="left")
        self.beta.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        bar = tk.Frame(self.work, bg=BG)
        bar.grid(row=2, column=0, sticky="ew", pady=(int(8 * s), 0))
        self.check_btn = FlatButton(bar, "Check", self.check, kind="primary")
        self.check_btn.pack(side="left")
        self.keys = tk.Label(bar, bg=BG, fg=MUTED, font=F_SMALL)
        keys.follow(self.keys, lambda: self.keys.config(text=keys.said("every.done")))
        self.keys.pack(side="left", padx=(8, 0))
        self.status = tk.Label(bar, bg=BG, fg=TEXT_DIM, font=F_SMALL, anchor="w")
        self.status.pack(side="left", padx=(int(18 * s), 0))
        self.saved_btn = FlatButton(bar, "Saved sentences", self.toggle_saved, kind="ghost", font=F_SMALL, pady=5)
        self.save_btn = FlatButton(bar, "Save", self.save, font=F_SMALL, pady=5)
        new = FlatButton(bar, "New", self.new, kind="ghost", font=F_SMALL, pady=5)
        self.next_btn = FlatButton(bar, "Next exercise", self.exercise.next, font=F_SMALL, pady=5)
        self.answer_btn = FlatButton(bar, "Show the answer", self.show_answer, kind="ghost", font=F_SMALL, pady=5)
        self.mode_buttons = {OWN: (self.saved_btn, self.save_btn, new), EXERCISES: (self.next_btn, self.answer_btn)}
        self.accents = tk.Frame(self.work, bg=BG)
        self.accents.grid(row=3, column=0, sticky="ew")

        self.setup = tk.Frame(f, bg=SURFACE)        # what the page still needs, if anything
        self.lt = LinkText(f, self._styles(), s, bg=BG, on_word=self._word, on_ref=self._ref, padx=2, pady=10)
        self.lt.frame.grid(row=5, column=0, sticky="nsew", pady=(int(10 * s), 0))
        self._tags()
        for lbl in (self.about, self.beta):
            lbl.bind("<Configure>", lambda e: e.widget.config(wraplength=max(200, e.width - 4)))
        self.accents.bind("<Configure>", lambda e: self._flow())
        for ev in ("<MouseWheel>", "<ButtonPress-1>"):
            self.lt.t.bind(ev, lambda e: self._close_popup(), add="+")
        self._show_mode()
        self._languages()

    # ------------------------------------------------------------ your own sentences, or exercises
    def set_mode(self, mode: str):
        """Write sentences of your own, or do exercises. It's remembered, and what's in the box is kept for when you come
        back."""
        if mode == self.mode:
            return
        self._leave()
        self.mode = mode
        self.app.store.set_setting("production_mode", mode)
        self._show_mode()
        self._come_to()
        self._needs()

    def _show_mode(self):
        for m, c in self.mode_chips.items():
            c.set(m == self.mode)
            for b in self.mode_buttons[m]:
                b.pack_forget()
        for b in self.mode_buttons[self.mode]:
            b.pack(side="right", padx=(0 if b is self.mode_buttons[self.mode][-1] else 6, 0))
        self.about.config(text=ABOUT[self.mode])
        self.box.config(height=LINES[self.mode])
        if self.mode == EXERCISES:
            self.exercise.grid()
            if self.lang:
                self.exercise.set_lang(self.lang)
        else:
            self.exercise.grid_remove()

    def _leave(self):
        """Keep what's in the box for when you come back to it."""
        if self.lang:
            self.drafts[self.lang, self.mode] = self.text()

    def _come_to(self):
        """Bring back what was in the box in this language and mode."""
        self.saved_id = self.result = self.asked = None
        self.listing, self.options = False, {}
        self._put(self.drafts.get((self.lang, self.mode), ""))
        self.status.config(text="")
        self._blank()

    def _another(self):
        """It's another exercise: empty the box."""
        self.drafts.pop((self.lang, EXERCISES), None)
        if self.mode == EXERCISES:
            self.new()

    def show_answer(self):
        """Show the exercise's answer, whatever is in the box."""
        if self.exercise.now is None:
            return
        self.asked = self.result = None
        self.status.config(text="")
        lt = self._start()
        self.exercise.write_answer(lt, "")
        lt.done()
        self.exercise.mark_done()

    # ------------------------------------------------------------ how it looks
    def _styles(self) -> dict[str, dict]:
        fam = self.family
        st = grammar_styles(fam, self.s)
        st.update({
            "h": {"font": (fam, 14, "bold"), "foreground": TEXT},           # (a dictionary's own)
            "f": {"font": (fam, 12), "foreground": MUTED},
            "tr": {"font": ui_semibold(11), "foreground": GOLD},
            "b": {"font": ui_font(9), "foreground": MUTED},
            "n": {"font": ui_semibold(11), "foreground": ACCENT_HI},
            "small": {"font": ui_font(9), "foreground": MUTED},
            "parse": {"font": ui_font(10), "foreground": TEXT_DIM},
            "head": {"font": (fam, 17, "bold"), "foreground": TEXT},
        })
        return st

    def _tags(self):
        t, s = self.lt.t, self.s
        t.tag_configure("sentence", font=(self.family, 15), foreground=TEXT, spacing1=int(16 * s), spacing3=int(4 * s))
        t.tag_configure("part", font=ui_semibold(12), foreground=TEXT, spacing1=int(14 * s),
                        spacing3=int(2 * s))
        t.tag_configure(model.MISTAKE, font=ui_semibold(11), foreground=RED, spacing1=int(8 * s),
                        spacing3=int(1 * s))
        t.tag_configure(model.CHECK, font=ui_semibold(11), foreground=AMBER, spacing1=int(8 * s),
                        spacing3=int(1 * s))
        t.tag_configure("fine", font=ui_semibold(11), foreground=TEXT_DIM, spacing1=int(8 * s),
                        spacing3=int(1 * s))
        t.tag_configure("item", lmargin1=int(14 * s), lmargin2=int(28 * s), spacing1=int(5 * s), spacing3=int(2 * s))
        t.tag_configure("note", font=ui_font(9), foreground=MUTED, spacing3=int(4 * s))
        t.tag_configure("gloss", spacing1=int(6 * s), spacing3=int(8 * s))
        t.tag_configure("word", spacing1=int(16 * s), spacing3=int(1 * s))
        t.tag_configure("form", lmargin1=int(14 * s), lmargin2=int(28 * s))
        t.tag_configure("entry", lmargin1=int(14 * s), lmargin2=int(14 * s), spacing1=int(3 * s), spacing3=int(3 * s))
        answer_tags(t, self.family, s)
        t.tag_raise("hover")
        t.tag_raise("flash")
        t.tag_raise("sel")

    # ------------------------------------------------------------ languages, and what's missing
    def _languages(self):
        langs = self.app.store.languages()
        for w in self.lang_box.winfo_children():
            w.destroy()
        self.lang_chips = {}
        if len(langs) > 1:
            for lang in langs:
                c = self.lang_chips[lang] = chip(self.lang_box, LANG_NAMES[lang], lambda x=lang: self.set_lang(x), s=self.s)
                c.pack(side="left", padx=(4, 0))
        want = self.lang or self.app.store.setting("production_lang")
        self.set_lang(want if want in langs else langs[0], keep=False)

    def set_lang(self, lang: str, keep: bool = True):
        """Switch to the other language. What's in the box is kept for when you come back. With keep=False,
        the choice isn't remembered."""
        for k, c in self.lang_chips.items():
            set_chip(c, k == lang)
        if lang != self.lang:
            self._leave()
            self.lang = lang
            self._come_to()
            if self.mode == EXERCISES:
                self.exercise.set_lang(lang)
        if keep:
            self.app.store.set_setting("production_lang", lang)
        self._needs()

    def languages_changed(self):
        """Settings changed the languages you study, or setup installed or removed something."""
        self._languages()

    def refresh(self):
        """Called when the page is shown: see whether the language is set up, and put the cursor in the box."""
        self._needs()
        self._saved_count()
        if self.mgr.showing("production") and not self.lt.t.focus_displayof():
            self.box.focus_set()

    def _needs(self):
        """Show the box, or what has to be set up first."""
        lang = self.lang
        name, ok = LANGUAGES[lang].model.name, model_ok(self.app, lang)
        setup = getattr(self.app, "setup", None)
        from scriptorium.jobs.setup import MODEL_STEPS
        if not self.app.lexicon.available_for(lang):
            need = "dicts"
        elif setup is not None and setup.state.get(MODEL_STEPS[lang]) in ("waiting", "running"):
            need = "installing"
        elif nlp_python(lang) is None:
            need = "model"
        elif ok is False:
            need = "repair"
        else:
            need = ""
            if ok is None:                  # find out in the background; it nearly always does
                check_model(self.app, lang, lambda _: self.frame.winfo_exists() and self._needs())
        key = f"{lang}:{need}"
        if (key, self.mode) == self._built:
            return
        self._built = key, self.mode
        for w in self.setup.winfo_children():
            w.destroy()
        if not need or self.mode == EXERCISES:          # (an exercise has its answer, model or none)
            self.work.grid()
            self.lt.frame.grid()
        else:
            self.work.grid_remove()
            self.lt.frame.grid_remove()
        if not need or self.mode == EXERCISES:
            self.setup.grid_remove()
            return
        self._setup_card(need, name)
        self.setup.grid(row=4, column=0, sticky="ew", pady=(int(6 * self.s), 0))

    def _setup_card(self, need: str, name: str):
        from scriptorium.jobs.setup import MODEL_STEPS, STEPS, needs_setup
        from scriptorium.ui.setup_window import SetupWindow
        s, step = self.s, MODEL_STEPS[self.lang]
        language = LANG_NAMES[self.lang]
        size = STEPS[step]["size"]
        why = {"dicts": f"This page needs the {language} dictionaries, which have the forms and meanings of words, and "
                        f"{name}, which reads each word in its sentence ({size}).",
               "model": f"This page needs {name}, which reads each word in its sentence: {size}, a couple of minutes, "
                        "with nothing else to install. Texts you import are read with it too.",
               "repair": f"{name} is installed but doesn't load.",
               "installing": f"Installing {name}…"}[need]
        card = tk.Frame(self.setup, bg=SURFACE, padx=int(20 * s), pady=int(16 * s))
        card.pack(fill="x")
        lbl = tk.Label(card, text=why, bg=SURFACE, fg=TEXT_DIM, font=F_UI, justify="left", anchor="w")
        lbl.pack(fill="x")
        lbl.bind("<Configure>", lambda e: lbl.config(wraplength=max(200, e.width - 4)))
        steps = [step] if need != "dicts" else [st for st in needs_setup(self.app, self.lang) if st[0] == "dicts"] + \
            ([step] if nlp_python(self.lang) is None else [])
        FlatButton(card, {"dicts": "Set up", "model": f"Install {name}", "repair": f"Repair {name}",
                          "installing": "Show progress"}[need],
                   lambda: SetupWindow(self.app, None if need == "installing" else steps),
                   kind="normal" if need == "installing" else "primary").pack(anchor="w", pady=(int(12 * s), 0))

    # ------------------------------------------------------------ the box
    def text(self) -> str:
        """What's in the box."""
        return self.box.get("1.0", "end-1c")

    def _put(self, text: str):
        """Put a text in the box; Ctrl+Z still brings back what was there."""
        if text != self.text():
            self.box.edit_separator()
            self.box.replace("1.0", "end-1c", text)
            self.box.edit_separator()
        self.box.edit_modified(False)
        self._preview()

    def _typed(self, _=None):
        if not self.box.edit_modified():
            return
        self.box.edit_modified(False)
        for level in COLOR:
            self.box.tag_remove(level, "1.0", "end")
        self.save_btn.config(text="Save")
        if self._beta_job:
            self.frame.after_cancel(self._beta_job)
        self._beta_job = self.frame.after(60, self._preview)

    def _preview(self):
        """Beta Code as the Greek it stands for, while it's typed."""
        self._beta_job = None
        text = self.text()
        show = from_beta(text) if LANGUAGES[self.lang].beta_code and re.search("[A-Za-z]", text) else ""
        self.beta.config(text=show)
        if show:
            self.beta.grid()
        else:
            self.beta.grid_remove()
        lines = self.box.count("1.0", "end", "displaylines")
        n = lines[0] if isinstance(lines, tuple) else lines or 1
        self.box.config(height=max(LINES[self.mode], min(7, n)))
        self._accent_chips()

    def _right_click(self, e):
        m = menu(self.box, ACCENT_HI)
        for name, ev in (("Cut", "<<Cut>>"), ("Copy", "<<Copy>>"), ("Paste", "<<Paste>>")):
            m.add_command(label=name, command=lambda ev=ev: self.box.event_generate(ev))
        m.tk_popup(e.x_root, e.y_root)

    def new(self):
        """Empty the box and the results, to write something else."""
        self.saved_id, self.options, self.result, self.listing, self.asked = None, {}, None, False, None
        self._put("")
        self._blank()
        self.status.config(text="")
        self.box.focus_set()

    # accents that were filled in -----------------------------------------
    def _accent_chips(self):
        """A chip for each word whose accents were filled in and could be others."""
        for w in self.accents.winfo_children():
            w.destroy()
        self.chips = []
        if not self.options:
            self.accents.config(height=1)
            return
        for m in WORD_RE.finditer(self.text()):
            opts = self.options.get(bare(m.group()))
            if not opts or len(opts) < 2 or bare(m.group()) == "ο" or not any(match_key(o) == match_key(m.group()) for o in opts):
                continue
            c = Clickable(self.accents, text=m.group() + " ▾", bg=SURFACE, fg=TEXT_DIM, font=(self.family, 12),
                         cursor="hand2", padx=int(8 * self.s), pady=int(1 * self.s))
            c.bind("<ButtonRelease-1>", lambda e, a=m.start(), w=m.group(), o=opts: self._pick(e, a, w, o))
            self.chips.append(c)
        if self.chips:
            lbl = tk.Label(self.accents, text="Accents filled in. Meant another word?", bg=BG, fg=MUTED, font=F_SMALL)
            self.chips.insert(0, lbl)
        self._flow()

    def _flow(self):
        """Lay the chips out in rows, as many to a row as fit."""
        chips = getattr(self, "chips", [])
        width, gap = self.accents.winfo_width(), int(5 * self.s)
        x = y = row = 0
        for c in chips:
            w, h = c.winfo_reqwidth(), c.winfo_reqheight()
            if x and x + w > width > 1:
                x, y = 0, y + row + gap
                row = 0
            c.place(x=x, y=y + int(8 * self.s))
            x, row = x + w + gap, max(row, h)
        height = y + row + int(8 * self.s) if chips else 1
        if int(self.accents.cget("height")) != height:
            self.accents.config(height=height)

    def _pick(self, e, at: int, word: str, options: list[str]):
        m = menu(self.accents, ACCENT_HI)
        for o in options:
            m.add_command(label=("✓  " if match_key(o) == match_key(word) else "    ") + o, font=(self.family, 13),
                          command=lambda o=o: self.choose(at, word, o))
        m.tk_popup(e.x_root, e.y_root)

    def choose(self, at: int, word: str, spelling: str):
        """Another way of accenting a word: put it in, and look again."""
        text = self.text()
        if text[at:at + len(word)] != word or spelling == word:
            return
        follows = WORD_RE.match(text, at + len(word) + 1) if text[at + len(word):at + len(word) + 1] == " " else None
        self._put(text[:at] + production_accents.place(production_accents.with_acute(spelling),
                                                       follows.group() if follows else "")
                  + text[at + len(word):])
        self.check()

    # ------------------------------------------------------------ reading
    def reader(self) -> SentenceReader:
        """The SentenceReader for this language, made the first time."""
        return reader_for(self.app, self.lang)

    def check(self):
        """Have what's in the box read and looked over, in the background. Beta Code is turned into Greek
        first."""
        ready = self._built[0] == f"{self.lang}:"
        if not ready and self.mode == OWN:
            return
        text = self.text()
        if LANGUAGES[self.lang].beta_code:
            text = from_beta(text)
        if not word_re(self.lang).search(text):
            self.status.config(text=f"Write something in {LANG_NAMES[self.lang]} first.", fg=TEXT_DIM)
            self.box.focus_set()
            return
        if len(text) > LIMIT:
            self.status.config(text="That's a lot at once: check a paragraph at a time.", fg=AMBER)
            return
        if text != self.text():
            self._put(text)
        if not ready:                               # an exercise can still be compared with its answer
            lt = self._start()
            self.exercise.write_answer(lt, text)
            lt.write("The grammar of your answer can be looked over too: ", "note")
            self._link(f"set up {LANGUAGES[self.lang].model.name}", ("set up",), "note")
            lt.write(".\n", "note")
            lt.done()
            self.exercise.mark_done()
            return
        self.asked = self.reader().ask(text)
        self.asked_at = time.time()
        self.status.config(text="Reading…", fg=TEXT_DIM)
        if self._poll_job is None:
            self._poll()

    def _poll(self):
        self._poll_job = None
        if self.asked is None or not self.frame.winfo_exists():
            return
        r = self.reader()
        got = None
        try:
            while True:
                got = r.got.get_nowait()
        except queue.Empty:
            pass
        if got is not None and got.n == self.asked:
            self.asked = None
            self._show(got)
            return
        if r.loading and time.time() - self.asked_at > 0.6:
            self.status.config(text=f"Starting {LANGUAGES[self.lang].model.name}: a few seconds, the first time…")
        self._poll_job = self.frame.after(60, self._poll)

    def _show(self, got):
        """A text has been read."""
        if got.error:
            self.status.config(text=got.error, fg=AMBER)
            return
        self.status.config(text="")
        if got.missing:
            self._blank(UI[self.lang].no_forms)
            return
        for c in got.choices:
            self.options[bare(c.form)] = c.options
        if self.text() == got.typed:                # (not if you've typed on meanwhile)
            self._put(got.text)
            for st in got.sentences:
                for f in reversed(st.findings):
                    for i in f.words:
                        w = st.words[i]
                        self.box.tag_add(f.level, f"1.0+{st.start + w.start}c", f"1.0+{st.start + w.end}c")
        self.result, self.listing = got, False
        self._said[got.text] = [f.text.replace("«", "").replace("»",
                                                                "") + (f" ({GRAMMAR[self.lang]} {f.ref})" if f.ref else "")
                                for st in got.sentences for f in st.findings]
        self.whole.clear()
        self._fill()
        if self.mode == EXERCISES:
            self.exercise.mark_done()

    # ------------------------------------------------------------ what's shown
    def _blank(self, text: str = ""):
        lt = self._start()
        if text:
            lt.write(text + "\n", "note")
        else:
            lt.write(UI[self.lang].write_hint + "\n", "note")
            if self.mode == OWN:
                lt.write(UI[self.lang].caveat + "\n", "note")
        lt.done()

    def _start(self) -> LinkText:
        self._close_popup()
        self.targets = {}
        for w in self.lt.t.winfo_children():        # the gloss's words
            w.destroy()
        self.lt.clear()
        return self.lt

    def _link(self, text: str, what: tuple, *tags):
        key = str(len(self.targets))
        self.targets[key] = what
        self.lt.link(text, key, *tags)

    def _fill(self, keep: bool = False):
        y = self.lt.t.yview()[0]
        lt, got = self._start(), self.result
        if got is None:
            self._blank()
            return
        if not got.sentences:
            lt.write("There's no sentence here to read.\n", "note")
            lt.done()
            return
        right = self.mode == EXERCISES and self.exercise.write_answer(lt, got.text)
        if right:                                   # (the rules can object to a good sentence)
            for st in got.sentences:
                st.findings.clear()
            for level in COLOR:
                self.box.tag_remove(level, "1.0", "end")
        else:
            lt.write(UI[self.lang].caveat + "\n", "note")
        for n, st in enumerate(got.sentences):
            if len(got.sentences) > 1:
                lt.write(st.text + "\n", "sentence")
            if not right:
                self._findings(st)
            self._gloss(n, st)
        self._entries(got.sentences)
        lt.done()
        self.lt.t.update_idletasks()
        self.lt.t.yview_moveto(y if keep else 0)

    def _findings(self, st):
        lt = self.lt
        if not st.findings:
            lt.write(NOTHING, "fine")
            lt.write("\n" + NOT_A_YES + "\n", "note")
            return
        for level, title in ((model.MISTAKE, "Looks like a mistake"), (model.CHECK, "Check this")):
            found = [f for f in st.findings if f.level == level]
            if not found:
                continue
            lt.write(title + "\n", level)
            for f in found:
                lt.runs(sentence_runs(f.text, self.lang), ("item",))
                self._section_links(f)
                lt.write("\n", "item")
        lt.write(NOT_A_NO + "\n", "note")

    def _section_links(self, f):
        """The grammar's section on a rule, and its examples in your texts."""
        if not f.ref:
            return
        bid = grammar_links.BOOK_FOR[self.lang]
        lt = self.lt
        lt.write("  ", "item")
        self._link(f"{'Smyth' if bid == 'smyth' else 'A&G'} § {f.ref}", ("section", bid, f.ref), "item")
        book = grammar_links.opened(self.app.dir, bid)
        ord_ = book.resolve(f.ref) if book else None
        found = book.searches(ord_) if ord_ is not None else []
        if found:
            lt.write("  ·  ", "item", "s_small")
            self._link("examples in your texts", ("search", found[0]), "item")

    # the gloss -----------------------------------------------------------
    def _gloss(self, n: int, st):
        lt, t = self.lt, self.lt.t
        lt.write("How it was read\n", "part")
        if n == 0:
            lt.write(READING_NOTE + "\n", "note")
        worst = {}
        for f in reversed(st.findings):             # (mistakes last, so they win)
            for i in f.words:
                worst[i] = COLOR[f.level]
        for w in st.words:
            t.window_create("end", window=self._gloss_word(st, w, worst.get(w.i)), align="top",
                            padx=0, pady=int(3 * self.s))
        lt.write("\n", "gloss")

    def _gloss_word(self, st, w, color: str | None) -> tk.Frame:
        """One word of the gloss: its form, its parse, what it does and what it means."""
        s, bg = self.s, SURFACE
        box = tk.Frame(self.lt.t, bg=BG, padx=int(3 * s))
        inner = tk.Frame(box, bg=bg, padx=int(9 * s), pady=int(6 * s))
        inner.pack(fill="both", expand=True)
        if color:
            tk.Frame(inner, bg=color, height=max(2, int(2 * s))).pack(side="bottom", fill="x", pady=(int(4 * s), 0))
        rest = st.gap[w.i].strip()
        wide = int(170 * s)
        rows = [(w.form + rest, (self.family, 15), TEXT), (production_gloss.parse_short(w, self.lang), F_SMALL, TEXT_DIM),
                (production_gloss.job(st, w).replace("«", "").replace("»", ""), ui_font(8), MUTED),
                (short_gloss(self.meaning(w)) or "–", ui_font(9), GOLD)]
        for text, font, fg in rows:
            tk.Label(inner, text=text, bg=bg, fg=fg, font=font, anchor="w", justify="left", pady=0,
                     wraplength=wide).pack(anchor="w")
        for x in (box, inner, *inner.winfo_children()):
            x.config(cursor="hand2")
            x.bind("<MouseWheel>", lambda e: self.lt.t.event_generate("<MouseWheel>", delta=e.delta))
            x.bind("<ButtonRelease-1>", lambda e, k=match_key(w.lemma): self._to_entry(k))
        return box

    def meaning(self, w) -> str:
        """A word's meaning for the gloss, or nothing if no dictionary has one."""
        if w.pos == "PROPN":
            return names.who(w.lemma, self.app.lexicon, w.form) or self.app.lexicon.gloss(w.lemma) or "(a name)"
        if bare(w.lemma) == "τισ" and w.key not in production_words.INTERROGATIVE:
            return "someone, something"             # the dictionary has τίς and τις together
        return self.app.lexicon.gloss(w.lemma) or ""

    def _to_entry(self, key: str):
        mark = "sec" + key
        if mark in self.lt.t.mark_names():
            self.lt.scroll_to(mark)
            self.lt.flash(mark, mark + " lineend")

    # word by word --------------------------------------------------------
    def _entries(self, sentences):
        """Each word that's in the text, once: the forms it has there, what else they could
        be, and its entry in the dictionary."""
        lt, lang = self.lt, self.lang
        lt.write("Word by word\n", "part")
        lt.write("The entries are ", "note")
        for k, d in enumerate(DICTS[lang]):
            if k:
                lt.write("  ·  ", "note")
            if d == self.dict[lang]:
                lt.write(f"{DICT_NAMES[d]}'s", "note", "s_parse")
            else:
                self._link(f"show {DICT_NAMES[d]}'s", ("dict", d), "note")
        lt.write("\n", "note")
        words: dict[str, list] = {}
        for st in sentences:
            for w in st.words:
                words.setdefault(match_key(w.lemma), []).append((st, w))
        for key, uses in words.items():
            lt.mark("sec" + key)
            head = uses[0][1].lemma
            lt.write(head, "s_head", "word")
            lt.write("\n", "word")
            seen = set()
            for st, w in uses:
                kind, form = production_gloss.parse_names(w, lang)
                job = production_gloss.job(st, w)
                if (w.key, form, job) in seen:
                    continue
                seen.add((w.key, form, job))
                lt.runs([[w.form, UI[lang].style + "b"],
                         ["  " + ", ".join(x for x in (kind, form) if x) + "; ", "parse"]], ("form",))
                lt.runs([[r[0], {"gb": "g", "lab": "la", "": "parse"}.get(r[1], r[1])]
                         for r in sentence_runs(job, lang)], ("form",))
                lt.write("\n", "form")
            self._could_be([w for _, w in uses])
            self._entry(head)

    def _could_be(self, uses: list):
        """Other forms the tables say a word could be."""
        lt, lang, seen = self.lt, self.lang, set()
        for w in uses:
            if w.key in seen:
                continue
            seen.add(w.key)
            told = production_gloss.parse_names(w, lang)[1]
            other = []
            for head, forms in production_gloss.can_be(w, lang):
                mine = match_key(head) == w.lkey
                if mine and {without_gender(f) for f in forms} <= {without_gender(told)}:
                    continue
                other.append(("" if mine else head, forms))
            if not other:
                continue
            lt.runs([["By its form, ", "small"], [w.form, UI[lang].style], [" can be ", "small"]], ("form",))
            for k, (head, forms) in enumerate(other[:4]):
                if k:
                    lt.write("; or ", "s_small", "form")
                text = ", ".join(forms[:4]) + (", and more" if len(forms) > 4 else "")
                lt.write(text or "a form that doesn't change", "s_small", "form")
                if head:
                    lt.runs([[" of " if text else ", ", "small"], [head, UI[lang].style]], ("form",))
            lt.write("\n", "form")
            if w.spellings:
                lt.runs([["Usually written ", "small"]] + [[x + " ", "g"] for x in w.spellings[:4]], ("form",))
                lt.write("\n", "form")

    def _entry(self, head: str):
        lt, d = self.lt, self.dict[self.lang]
        lex, other = self.app.lexicon, next(x for x in DICTS[self.lang] if x != self.dict[self.lang])
        found, used = self._find(head, d), d
        if not found:
            found, used = self._find(head, other), other
        if not found:
            lt.write(f"Neither {DICT_NAMES[d]} nor {DICT_NAMES[other]} has an entry for it.\n", "note", "entry")
            return
        if used != d:
            lt.write(f"Not in {DICT_NAMES[d]}; from {DICT_NAMES[used]}:\n", "note", "entry")
        for e in found[:3]:
            runs = lex.runs(e["id"])
            part, whole = (runs, True) if e["id"] in self.whole else excerpt(runs, EXCERPT // min(2, len(found)))
            lt.runs(part, ("entry",))
            lt.write("  ", "entry")
            if not whole:
                self._link("the whole entry", ("whole", e["id"]), "entry", "s_small")
                lt.write("  ·  ", "entry", "s_small")
            self._link(f"open in {DICT_NAMES[used]}", ("open", e["head"], used), "entry", "s_small")
            lt.write("\n", "entry")

    def _find(self, head: str, d: str) -> list[dict]:
        ents = self.app.lexicon.entries(head, d)
        return [e for e in ents if match_key(e["head"]) == match_key(head)] or ents[:1]

    # ------------------------------------------------------------ links
    def _ref(self, target: str):
        what = self.targets.get(target)
        if what is None:
            return
        kind = what[0]
        if kind == "section":
            book = grammar_links.opened(self.app.dir, what[1])
            ord_ = book.resolve(what[2]) if book else None
            self.mgr.show_page("grammars")
            page = self.mgr.pages["grammars"]
            if ord_ is None:                        # that grammar isn't set up: its card says how
                page.show_shelf()
            else:
                page.open_at(what[1], ord_)
        elif kind == "search":
            from scriptorium.ui.places_window import PlacesWindow, TopicWords
            PlacesWindow.show(self.app, TopicWords(self.app, what[1]), self.mgr.top)
        elif kind == "dict":
            self.dict[self.lang] = what[1]
            self._fill(keep=True)
        elif kind == "whole":
            self.whole.add(what[1])
            self._fill(keep=True)
        elif kind == "open":
            self._open_dictionary(what[1], what[2])
        elif kind == "set up":                      # (its card is with the sentences of your own)
            self.set_mode(OWN)
        elif kind == "saved":
            self.open_saved(what[1])
        elif kind == "send":
            row = next((r for r in self.app.store.compositions() if r["id"] == what[1]), None)
            if row is not None:
                m = menu(self.box, ACCENT_HI)
                add_send(m, self.app, NODES["written"].of(row, self._said.get(row["text"])), self.box)
                m.tk_popup(*self.box.winfo_pointerxy())
        elif kind == "delete":
            self.delete_saved(what[1])

    def _open_dictionary(self, word: str, dict_name: str | None):
        self.mgr.show_page("dicts")
        self.mgr.pages["dicts"].look_up(word, dict_name)

    def _word(self, word: str, e):
        self._close_popup()
        if word:
            self.popup = WordPopup(self.lt.frame, self.lt.t, self.app.lexicon, word, e.x, e.y, self.family, self.s,
                                   self._open_dictionary)

    def _close_popup(self):
        if self.popup is not None:
            self.popup.close()
            self.popup = None

    # ------------------------------------------------------------ saved sentences
    def save(self):
        """Save what's in the box, in place of the saved sentence it came from if it did."""
        text = self.text().strip()
        if LANGUAGES[self.lang].beta_code:
            text = from_beta(text)
        if not text:
            self.status.config(text="There's nothing to save yet.", fg=TEXT_DIM)
            return
        self.saved_id = self.app.store.save_composition(self.lang, text, self.saved_id)
        self.save_btn.config(text="Saved ✓")
        self._saved_count()
        if self.listing:
            self._list()

    def _saved_count(self):
        n = len(self.app.store.compositions())
        self.saved_btn.config(text=f"Saved sentences ({n})" if n else "Saved sentences")

    def toggle_saved(self):
        """Show the saved sentences in place of the results, or go back."""
        self.listing = not self.listing
        if self.listing:
            self._list()
        elif self.result is not None:
            self._fill()
        else:
            self._blank()

    def _list(self):
        lt, rows = self._start(), self.app.store.compositions()
        lt.write("Saved sentences\n", "part")
        lt.write("Kept with your cards, and backed up with them. Click one to open it.\n" if rows else
                 "None yet. Save keeps what's in the box, right or wrong, so you can come back to it.\n", "note")
        for r in rows:
            first = r["text"].replace("\n", " ")
            self._link(first if len(first) <= 110 else first[:110].rpartition(" ")[0] + "…", ("saved", r["id"]), "item",
                       "s_g")
            lt.write(f"   {LANG_NAMES.get(r['lang'], '')}, {time.strftime('%d %b %Y', time.localtime(r['changed']))}   ",
                     "item", "s_small")
            self._link("send to graph", ("send", r["id"]), "item", "s_small")
            lt.write("   ", "item", "s_small")
            self._link("delete", ("delete", r["id"]), "item", "s_small")
            lt.write("\n", "item")
        lt.done()

    def open_saved(self, comp_id: int):
        """Put a saved sentence in the box and check it."""
        row = next((r for r in self.app.store.compositions() if r["id"] == comp_id), None)
        if row is None:
            return
        if row["lang"] != self.lang:
            self.set_lang(row["lang"])
        self.options, self.listing = {}, False
        self._put(row["text"])
        self.saved_id = comp_id
        self.check()

    def take(self, lang: str, text: str):
        """Put a text from another page in the box, as a new one that isn't saved, and check it. Ctrl+Z brings back
        what was there."""
        if lang != self.lang:
            self.set_lang(lang)
        self.options, self.listing, self.saved_id, self.result, self.asked = {}, False, None, None, None
        self._put(text)
        self.save_btn.config(text="Save")
        self._blank()
        self.check()

    def delete_saved(self, comp_id: int):
        """Delete a saved sentence, after asking."""
        row = next((r for r in self.app.store.compositions() if r["id"] == comp_id), None)
        if row is None or not messagebox.askyesno("Delete a saved sentence", f"Delete “{row['text'][:200]}”?",
                                                  parent=self.mgr.top):
            return
        self.app.store.delete_composition(comp_id)
        if self.saved_id == comp_id:
            self.saved_id = None
            self.save_btn.config(text="Save")
        self._saved_count()
        self._list()

    # ------------------------------------------------------------ stopping
    def let_go(self, lang: str):
        """Stop a language's model and let go of its files: it's being removed or repaired."""
        r = self.readers.pop(lang, None)
        if r is not None:
            r.close(wait=5)
        if lang == self.lang:
            self.asked = None

    def close(self):
        """The app is quitting."""
        for job in (self._poll_job, self._beta_job):
            if job:
                self.frame.after_cancel(job)
        self._poll_job = self._beta_job = self.asked = None
        for r in self.readers.values():
            r.close()
