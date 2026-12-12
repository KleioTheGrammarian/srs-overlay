"""The Library page of the manager: Greek and Latin texts and how much of each
one's vocabulary you know; plus the window for importing more texts."""
from __future__ import annotations

import os
import queue
from collections import Counter, defaultdict
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk

import grade
import manuscripts
from dialogs import ask_text, bring_forward, place_center, style_window
from greek import bare, lang_of_urn, sort_key
from library import both_names, group_of, work_names
from paths import latin_venv, nlp_venv
from theme import (ACCENT_HI, BG, F_LABEL, F_SMALL, F_SMALL_BOLD, F_TITLE, F_UI, LINE, MUTED,
                   SURFACE, SURFACE_HI, TEXT, TEXT_DIM, FlatButton, entry)
from vocab import KNOWN_FROM, LEVEL_HINTS, LEVEL_NAMES, level_colors, parse_unit

APP_DIR = os.path.dirname(os.path.abspath(__file__))
BAR_COLORS = ["#A792FF", "#EE7D45", "#E9B93A", "#8CC152", "#E6E7EC"]   # Known: plain text is light grey here
WARN = "#EE7D45"
SOURCES = {"greekLit": "Perseus", "first1k": "First1KGreek", "latinLit": "Perseus (Latin)"}
LANG_NAMES = {"grc": "Greek", "la": "Latin"}
STARTER_BLURB = {
    "grc": "ten well-known Greek works (Xenophon's Anabasis, three Plato dialogues, Lysias 1, John, "
           "the Iliad, Herodotus, Antigone, Medea)",
    "la": "ten well-known Latin works (Caesar's Gallic War, Cicero against Catiline, Catullus, the Aeneid, "
          "Ovid's Metamorphoses, Sallust's Catiline, Nepos' Hannibal, Pliny's letters, Horace's Odes, "
          "Phaedrus)",
}
ENGINE_NAMES = {"odycy": "with OdyCy", "lookup": "by lookup table", "whitaker": "with Whitaker's Words",
                "latincy": "with LatinCy"}
BEST_ENGINE = {"grc": "odycy", "la": "latincy"}         # the ones that read words in their sentence
WORDS_PER_BYTE = 1 / 16          # rough size of a TEI file per word, for catalog estimates


DROP_BG = "#4A3F86"               # a category a text is being dragged onto


def menu(parent) -> tk.Menu:
    return tk.Menu(parent, tearoff=0, bg=SURFACE, fg=TEXT, activebackground=ACCENT_HI,
                   activeforeground="#FFFFFF", font=F_UI, bd=0, relief="flat")


# the model that reads each language in its sentences: its name, where the app remembers
# whether it loads, and its package
MODELS = {"grc": ("OdyCy", "odycy_ok", "grc_odycy_joint_sm"), "la": ("LatinCy", "latincy_ok", "la_core_web_md")}


def nlp_python(lang: str = "grc") -> str | None:
    """The Python with OdyCy (or, for Latin, LatinCy) installed, if there is one."""
    p = os.path.join(latin_venv() if lang == "la" else nlp_venv(), "Scripts", "python.exe")
    return p if os.path.exists(p) else None


def plain_python() -> str:
    exe = sys.executable
    cand = os.path.join(os.path.dirname(exe), "python.exe")
    return cand if os.path.exists(cand) else exe


def check_model(app, lang: str, done):
    """Find out (once, in the background) whether a language's model can be loaded."""
    _, attr, package = MODELS[lang]
    if getattr(app, attr, None) is not None:
        done(getattr(app, attr))
        return
    py = nlp_python(lang)
    if not py:
        setattr(app, attr, False)
        done(False)
        return
    asking = app.__dict__.setdefault("_checking_models", {})
    if lang in asking:                      # another page has just asked
        asking[lang].append(done)
        return
    asking[lang] = [done]

    def finished(ok):
        for fn in asking.pop(lang, ()):
            fn(ok)

    def run():
        try:
            r = subprocess.run([py, "-c", f"import spacy, {package}"], capture_output=True,
                               timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            ok = r.returncode == 0
        except Exception:  # noqa: BLE001
            ok = False
        setattr(app, attr, ok)
        app.root.after(0, lambda: finished(ok))

    threading.Thread(target=run, daemon=True).start()


def check_models(app, done):
    """check_model for each language you study; done(whether they all load)."""
    langs = app.store.languages()
    left = list(langs)

    def one(lang):
        left.remove(lang)
        if not left:
            done(all(getattr(app, MODELS[x][1]) for x in langs))

    for lang in langs:
        check_model(app, lang, lambda _, lang=lang: one(lang))


def unit_label(cov, unit: str) -> tuple[str, str]:
    """(word as shown, headword) for a word in a text's coverage."""
    lemma, form, _ = cov.sample.get(unit, ("", "", ""))
    k, f = parse_unit(unit)
    if f:
        return f"{form}  ({lemma})", lemma
    return lemma or k, lemma or k


def tool_command(script: str, args: list[str], python: str | None = None) -> list[str]:
    """How the app runs one of its tools (tools/*.py) in the background: with Python, or
    the packaged Scriptorium.exe running it itself (--tool). Another Python (OdyCy's)
    runs the copy of the tool's source that the packaged program carries."""
    frozen = getattr(sys, "frozen", False)
    if python is None and frozen:
        return [sys.executable, "--tool", script, *args]
    src = os.path.join(APP_DIR, "src") if frozen else APP_DIR     # (packaged: the copy of the sources)
    return [python or plain_python(), "-u", os.path.join(src, "tools", script), *args]


class ToolJob:
    """Runs one of the tools in the background and streams its output to on_line;
    on_done gets its exit code. One runs at a time: it's app.import_job meanwhile."""

    def __init__(self, app, script: str, args: list[str], on_line, on_done, python: str | None = None):
        self.app, self.on_line, self.on_done = app, on_line, on_done
        # the tool writes where the app reads, however either was started
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1", SCRIPTORIUM_DATA=os.path.abspath(app.dir))
        self.q: queue.Queue = queue.Queue()
        self.proc = subprocess.Popen(
            tool_command(script, args, python), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, env=env, cwd=APP_DIR,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        threading.Thread(target=self._read, daemon=True).start()
        app.import_job = self
        self._poll()

    def _read(self):
        for raw in self.proc.stdout:
            self.q.put(raw.decode("utf-8", "replace").rstrip())
        self.proc.wait()
        self.q.put(None)

    def _poll(self):
        """Pass on what the tool printed; when it's finished, look at the library again
        and say so. Anything here going wrong is logged, and the rest still happens:
        otherwise the app would think the tool was still running."""
        finished = False
        try:
            while True:
                try:
                    line = self.q.get_nowait()
                except queue.Empty:
                    break
                if line is None:
                    finished = True
                    self.app.import_job = None
                    for step in (self.app.library.reload, self.app.changed,
                                 lambda: self.on_done(self.proc.returncode)):
                        self._guard(step)
                    break
                self._guard(lambda: self.on_line(line))
        finally:
            if not finished:
                self.app.root.after(150, self._poll)

    def _guard(self, fn):
        try:
            fn()
        except Exception:  # noqa: BLE001
            self.app._log_exception(*sys.exc_info())

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()


class ImportJob(ToolJob):
    """Runs tools/build_library.py (importing texts), with OdyCy when it's installed (the
    tool runs in its Python), and LatinCy (the tool asks it, in another)."""

    def __init__(self, app, args: list[str], on_line, on_done):
        odycy = bool(getattr(app, "odycy_ok", False))
        latincy = nlp_python("la") if getattr(app, "latincy_ok", None) is not False else None
        super().__init__(app, "build_library.py", ["--engine", "odycy" if odycy else "lookup",
                                                   *(["--latincy", latincy] if latincy else []), *args],
                         on_line, on_done, nlp_python() if odycy else None)


class LibraryPage:
    def __init__(self, mgr, parent):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        self.sort, self.sort_desc = "custom", False     # "custom": your order; else a column
        self.selected: str | None = None
        self.covs = {}
        self.grades: dict[str, dict | None] = {}
        self._todo: list[tuple[str, str]] = []  # ("count" | "grade", urn): work still to do, one per tick
        self._gen = 0
        self._drag: dict | None = None      # a text or category being dragged
        f = self.frame = tk.Frame(parent, bg=BG, padx=int(22 * s), pady=int(16 * s))
        f.columnconfigure(0, weight=1)
        f.rowconfigure(3, weight=1)

        head = tk.Frame(f, bg=BG)
        head.grid(row=0, column=0, columnspan=2, sticky="ew")
        tk.Label(head, text="Library", bg=BG, fg=TEXT, font=F_TITLE).pack(side="left")
        self.sub = tk.Label(head, bg=BG, fg=MUTED, font=F_UI)
        self.sub.pack(side="left", padx=(14, 0), pady=(6, 0))
        # Greek, Latin or both: shown when the library has texts in both languages
        self.lang_bar = tk.Frame(head, bg=BG)
        self.lang_chips = {}
        for key, name in (("all", "All"), ("grc", "Greek"), ("la", "Latin")):
            c = tk.Label(self.lang_bar, text=name, bg=BG, fg=MUTED, font=F_SMALL_BOLD, cursor="hand2",
                         padx=int(10 * s), pady=int(3 * s))
            c.pack(side="left", padx=(0, 2))
            c.bind("<ButtonRelease-1>", lambda e, k=key: self.show_lang(k))
            self.lang_chips[key] = c
        FlatButton(head, "Import texts…", self.open_import, kind="primary").pack(side="right")
        FlatButton(head, "New category…", lambda: self.new_category(), kind="ghost").pack(side="right", padx=(0, 8))
        # sorted by a column: this goes back to the order you've put things in
        self.order_btn = FlatButton(head, "Back to your order", self.your_order, kind="ghost")
        hint = self.hint = tk.Label(f, text=self._hint_text(self.app.store.languages()),
                                    bg=BG, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        hint.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 8))
        hint.bind("<Configure>", lambda e: hint.config(wraplength=max(200, e.width - 4)))
        self.banner = tk.Frame(f, bg=SURFACE, padx=int(14 * s), pady=int(8 * s))
        self.banner_lbl = tk.Label(self.banner, bg=SURFACE, fg=TEXT, font=F_UI, anchor="w", justify="left")
        self.banner_lbl.pack(side="left")
        self.banner_btn = FlatButton(self.banner, "", lambda: None, font=F_SMALL, pady=4)
        self.banner_btn.pack(side="right")

        # list of works
        wrap = tk.Frame(f, bg=BG)
        wrap.grid(row=3, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        cols = self._cols = [("author", "Author", 215, False), ("title", "Title", 280, True), ("level", "Level", 118, False),
                ("words", "Words", 70, False),
                ("known", "Known", 64, False), ("cards", "In cards", 70, False), ("running", "Running text", 96, False)]
        # categories nest: a category's fold arrow is indented this far for each category it's in
        self.indent = int(16 * s)
        ttk.Style().configure("Library.Treeview", indent=self.indent)
        t = self.tree = ttk.Treeview(wrap, columns=[c[0] for c in cols], show="headings", selectmode="browse",
                                     style="Library.Treeview")
        t.column("#0", width=int(30 * s), minwidth=int(30 * s), stretch=False)   # fold arrows of categories
        for key, title, width, stretch in cols:
            left = key in ("author", "title", "level")
            t.heading(key, text=title, anchor="w" if left else "e", command=lambda k=key: self.sort_by(k))
            t.column(key, width=int(width * s), stretch=stretch, anchor="w" if left else "e")
        t.tag_configure("cat", background=SURFACE_HI, foreground=TEXT, font=("Segoe UI Semibold", 10))
        t.tag_configure("drop", background=DROP_BG, foreground="#FFFFFF", font=("Segoe UI Semibold", 10))
        self._tree_col = False              # is the fold-arrow column showing (only with categories)
        self._arrows_w = 0                  # and how wide it is (wider for categories in categories)
        t.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        sb.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=sb.set)
        t.bind("<<TreeviewSelect>>", lambda e: self._selected())
        t.bind("<Double-1>", self._double)
        t.bind("<Return>", lambda e: self.read())
        t.bind("<ButtonPress-1>", self._press)
        t.bind("<B1-Motion>", self._motion)
        t.bind("<ButtonRelease-1>", self._release)
        t.bind("<Button-3>", self._menu)
        t.bind("<Alt-Up>", lambda e: self.nudge(-1))
        t.bind("<Alt-Down>", lambda e: self.nudge(1))
        t.bind("<<TreeviewOpen>>", lambda e: self._folded(False))
        t.bind("<<TreeviewClose>>", lambda e: self._folded(True))
        self.empty = tk.Frame(wrap, bg=SURFACE, padx=int(24 * s), pady=int(20 * s))
        tk.Label(self.empty, text="No texts yet.", bg=SURFACE, fg=TEXT, font=("Segoe UI Semibold", 12)
                 ).pack(anchor="w")
        self.empty_lbl = tk.Label(self.empty, bg=SURFACE, fg=TEXT_DIM, font=F_UI, justify="left",
                                  wraplength=int(460 * s))
        self.empty_lbl.pack(anchor="w", pady=(4, 12))
        self.empty_btns = tk.Frame(self.empty, bg=SURFACE)
        self.empty_btns.pack(anchor="w")

        # details
        d = self.detail = tk.Frame(f, bg=SURFACE, width=int(440 * s), padx=int(18 * s), pady=int(14 * s))
        d.grid(row=3, column=1, sticky="ns", padx=(int(14 * s), 0))
        d.grid_propagate(False)
        d.columnconfigure(0, weight=1)
        d.rowconfigure(6, weight=1)
        wl = int(400 * s)
        tf = tk.Frame(d, bg=SURFACE)
        tf.grid(row=0, column=0, sticky="ew")
        self.d_title = tk.Label(tf, bg=SURFACE, fg=TEXT, font=("Segoe UI Semibold", 13), anchor="w",
                                justify="left", wraplength=wl)
        self.d_title.pack(fill="x")
        self.d_level = tk.Label(tf, bg=SURFACE, fg=ACCENT_HI, font=F_SMALL_BOLD, anchor="w", justify="left",
                                wraplength=wl)
        self.d_level.pack(fill="x", pady=(2, 0))
        self.d_why = tk.Label(tf, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL, anchor="w", justify="left",
                              wraplength=wl)
        self.d_why.pack(fill="x", pady=(0, 4))
        self.d_meta = tk.Label(d, bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="w", justify="left", wraplength=wl)
        self.d_meta.grid(row=1, column=0, sticky="ew")
        self.bar = tk.Canvas(d, height=int(16 * s), bg=SURFACE, highlightthickness=0)
        self.bar.grid(row=2, column=0, sticky="ew", pady=(int(12 * s), int(6 * s)))
        self.bar.bind("<Configure>", lambda e: self._draw_bar())
        leg = tk.Frame(d, bg=SURFACE)
        leg.grid(row=3, column=0, sticky="ew")
        self.leg, self.leg_squares = [], []
        for lvl in (4, 3, 2, 1, 0):
            row = tk.Frame(leg, bg=SURFACE)
            row.pack(fill="x")
            sq = tk.Label(row, text="■", bg=SURFACE, fg=BAR_COLORS[lvl], font=F_UI)
            sq.pack(side="left")
            self.leg_squares.append(sq)
            name = tk.Label(row, text=LEVEL_NAMES[lvl], bg=SURFACE, fg=TEXT_DIM, font=F_SMALL)
            name.pack(side="left", padx=(4, 0))
            n = tk.Label(row, bg=SURFACE, fg=TEXT, font=F_SMALL)
            n.pack(side="right")
            if LEVEL_HINTS[lvl]:
                name.bind("<Enter>", lambda e, w=name, l=lvl: w.config(text=f"{LEVEL_NAMES[l]} · {LEVEL_HINTS[l]}"))
                name.bind("<Leave>", lambda e, w=name, l=lvl: w.config(text=LEVEL_NAMES[l]))
            self.leg.append((lvl, n))
        self.d_running = tk.Label(d, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL, anchor="w", justify="left",
                                  wraplength=wl)
        self.d_running.grid(row=4, column=0, sticky="ew", pady=(8, 0))
        unk_head = tk.Label(d, text="MOST COMMON WORDS NOT IN YOUR CARDS", bg=SURFACE, fg=MUTED,
                            font=F_SMALL_BOLD, anchor="w")
        unk_head.grid(row=5, column=0, sticky="ew", pady=(int(14 * s), 4))
        uw = tk.Frame(d, bg=SURFACE)
        uw.grid(row=6, column=0, sticky="nsew")
        uw.rowconfigure(0, weight=1)
        uw.columnconfigure(0, weight=1)
        u = self.unknown = ttk.Treeview(uw, columns=("word", "gloss", "n"), show="", selectmode="none")
        u.column("word", width=int(130 * s), anchor="w")
        u.column("gloss", width=int(200 * s), anchor="w")
        u.column("n", width=int(50 * s), anchor="e", stretch=False)
        u.grid(row=0, column=0, sticky="nsew")
        usb = ttk.Scrollbar(uw, orient="vertical", command=u.yview)
        usb.grid(row=0, column=1, sticky="ns")
        u.configure(yscrollcommand=usb.set)
        btns = tk.Frame(d, bg=SURFACE)
        btns.grid(row=7, column=0, sticky="ew", pady=(int(12 * s), 0))
        FlatButton(btns, "Read", self.read, kind="primary").pack(side="left")
        FlatButton(btns, "Pre-read deck…", self.preread).pack(side="left", padx=(8, 0))
        FlatButton(btns, "Remove", self.remove, kind="ghost", font=F_SMALL).pack(side="right")
        self._bar_levels = [0] * 5
        self.colors_changed()               # the bar's colours: yours or the usual ones
        # a category selected: its own buttons in place of the text's details
        self._text_parts = [self.bar, leg, self.d_running, unk_head, uw, btns]
        self.cat_btns = tk.Frame(d, bg=SURFACE)
        self.cat_btns.grid(row=7, column=0, sticky="ew", pady=(int(12 * s), 0))
        FlatButton(self.cat_btns, "Rename…", lambda: self.rename_category(self._cat_id(self.selected))
                   ).pack(side="left")
        FlatButton(self.cat_btns, "New category inside…",
                   lambda: self.new_category(parent=self._cat_id(self.selected))).pack(side="left", padx=(8, 0))
        FlatButton(self.cat_btns, "Delete category…", lambda: self.delete_category(self._cat_id(self.selected)),
                   kind="ghost", font=F_SMALL).pack(side="right")
        self.cat_btns.grid_remove()

    # ------------------------------------------------------------ data
    def _empty_text(self, langs: list[str]):
        """What an empty library offers: the starter texts of the languages you study."""
        blurbs = [STARTER_BLURB[l] for l in langs]
        self.empty_lbl.config(text=f"Start with {' or '.join(blurbs)}, or pick from the full catalog.")
        for w in self.empty_btns.winfo_children():
            w.destroy()
        for l in langs:
            label = "Import the starter texts" if len(langs) == 1 else f"Import the {LANG_NAMES[l]} starter texts"
            FlatButton(self.empty_btns, label, lambda l=l: self.starter(l),
                       kind="primary").pack(side="left", padx=(0, 8))

    def starter(self, lang: str):
        """The starter texts; if the language's dictionaries aren't set up, those first."""
        if self.app.lexicon.available_for(lang):
            self.open_import(starter=lang)
        else:
            from firstrun import SetupWindow
            SetupWindow(self.app, [("dicts", lang), ("texts", lang)])

    def languages_changed(self):
        """Settings changed the languages you study: list only their texts."""
        self.refresh()

    def show_lang(self, lang: str):
        self.app.store.set_setting("library_lang", lang)
        self.refresh()

    def _lang_bar(self, have: set[str], pick: str):
        if len(have) < 2:
            self.lang_bar.pack_forget()
            return
        for k, c in self.lang_chips.items():
            on = k == pick
            c.config(bg=SURFACE_HI if on else BG, fg=TEXT if on else MUTED)
        self.lang_bar.pack(side="left", padx=(16, 0), pady=(6, 0))

    @staticmethod
    def _hint_text(langs) -> str:
        ends = {"grc": "1 (the Gospel of John) to 10 (Pindar)", "la": "1 to 10 (Nepos about 3, Vergil 7, Persius 10)"}
        if len(langs) == 1:
            scale = ends[langs[0]]
        else:
            scale = "1 to 10 (Greek: the Gospel of John to Pindar; Latin: Nepos to Persius)"
        return (f"Level: how hard a text is, from {scale}, judged by its vocabulary, sentence length and "
                "style. Percentages count different words, leaving out names. Known: words whose card "
                "you've passed (young, growing or known). In cards: any card, even one not studied yet. "
                "Running text counts every word as you'd read it, repeats included. Put texts and "
                "categories in any order: drag one above or below another, or onto a category to put it "
                "in there (Alt+↑ and Alt+↓ move the one picked). Click a column's heading to sort by it; "
                "click a category to fold it.")

    def refresh(self):
        lib = self.app.library
        langs = self.app.store.languages()
        self.hint.config(text=self._hint_text(langs))
        # only the languages you study; of those, the one picked above the list
        works = [w for w in lib.works() if lang_of_urn(w["urn"]) in langs]
        have = {lang_of_urn(w["urn"]) for w in works}
        pick = self.app.store.setting("library_lang")
        pick = pick if pick in have and len(have) > 1 else "all"
        self._lang_bar(have, pick)
        if pick != "all":
            works = [w for w in works if lang_of_urn(w["urn"]) == pick]
        self._empty_text(langs)
        vocab = self.app.vocab
        vocab.refresh()
        self.works = {w["urn"]: w for w in works}
        # texts counted before are quick; the rest are counted one per tick, so the
        # window draws at once and stays responsive (a cold start after a reboot is slow)
        self.covs = {u: vocab.coverage(u) for u in self.works if vocab.counted(u)}
        first = lambda u: (u != self.selected, self.works[u]["n_tokens"] or 0)   # noqa: E731
        self._todo = [("count", u) for u in sorted((u for u in self.works if u not in self.covs), key=first)]
        # levels: works imported before there were levels get one now (once: it's kept)
        # each language's texts are measured against its own core vocabulary
        lex = self.app.lexicon
        self.cores = {l: lex.core(l) for l in ("grc", "la") if lex.available_for(l)}
        self.grades = {u: grade.load(w["grade_info"]) for u, w in self.works.items()}
        self._todo += [("grade", u) for u in sorted(
            (u for u in self.works if (self.grades[u] is None or grade.stale(self.grades[u]))
             and lang_of_urn(u) in self.cores), key=first)]
        self._gen += 1
        if works or pick != "all":
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.3, anchor="n")
        total_words = sum(w["n_tokens"] or 0 for w in works)
        eng = Counter(w["engine"] for w in works)
        eng_txt = ENGINE_NAMES
        if len(eng) == 1:
            how = f" · lemmatized {eng_txt.get(next(iter(eng)), next(iter(eng)))}"
        else:
            how = " · " + ", ".join(f"{n} lemmatized {eng_txt.get(e, e)}" for e, n in sorted(eng.items()))
        self.sub.config(text=f"{len(works)} texts · {total_words:,} words" + (how if works else ""))
        self._fill()
        self._banner()
        if self._todo:
            gen = self._gen
            self.app.root.after(20, lambda: self._count_next(gen))

    def _count_next(self, gen):
        if gen != self._gen or not self._todo or not self.frame.winfo_exists():
            return
        task, urn = self._todo.pop(0)
        if urn in self.works:
            try:
                if task == "count":
                    self.covs[urn] = self.app.vocab.coverage(urn)
                else:
                    lang = lang_of_urn(urn)
                    self.grades[urn] = self.app.library.compute_grade(urn, self.cores[lang], lang)
            except Exception:  # noqa: BLE001  (e.g. the database busy with an import: try next time)
                import traceback
                traceback.print_exc()
                if task == "grade":
                    self.grades[urn] = {}
            if self.tree.exists(urn):
                self.tree.item(urn, values=self._row(urn))
                parent = self.tree.parent(urn)
                while parent:                     # the categories it's in, all the way up
                    self.tree.set(parent, "title", self._summary_of(parent) if parent != "cat:0" else
                                  self._cat_summary(self.tree.get_children(parent)))
                    parent = self.tree.parent(parent)
            if urn == self.selected:
                self._show(urn)
        if self._todo:
            self.app.root.after(1, lambda: self._count_next(gen))
        elif self.sort not in ("author", "title", "custom"):
            self._fill()                  # every number is in: sort by them now

    def _banner(self):
        lib = self.app.library
        langs = self.app.store.languages()
        works = {w["urn"]: w for w in lib.works() if lang_of_urn(w["urn"]) in langs}
        best = lambda u: works[u]["engine"] == BEST_ENGINE[lang_of_urn(u)]       # noqa: E731
        loads = lambda u: getattr(self.app, MODELS[lang_of_urn(u)][1], False)     # noqa: E731
        # read before the sections inside a paragraph were kept (Plato's 173b–d)
        unsectioned = [u for u in lib.unsectioned() if u in works]

        def show(ok):
            if not self.frame.winfo_exists():
                return
            busy = getattr(self.app, "import_job", None)
            old = [u for u in works if loads(u) and not best(u)]        # read without the model there is now
            # reading again without the model what it read would make it worse
            again = [u for u in unsectioned if loads(u) or not best(u)]
            if old and not busy:
                names = " and ".join(MODELS[lang][0] for lang in langs if any(lang_of_urn(u) == lang for u in old))
                self.banner_lbl.config(text=f"{names} {'are' if ' and ' in names else 'is'} installed. Re-read "
                                            f"{len(old)} text{'s' if len(old) != 1 else ''} with "
                                            f"{'them' if ' and ' in names else 'it'} for more accurate "
                                            "word counts and parses.")
                self.banner_btn.config(text=f"Re-read with {names}")
                self.banner_btn._command = lambda: self.open_import(urns=old)
                self.banner.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, 10))
            elif again and not busy:
                n = len(again)
                self.banner_lbl.config(text=f"Re-read {n} text{'s' if n != 1 else ''} to see every section "
                                            "number inside a paragraph (173b, 173c…), not just the first.")
                self.banner_btn.config(text="Re-read")
                self.banner_btn._command = lambda: self.open_import(urns=again)
                self.banner.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, 10))
            else:
                self.banner.grid_remove()

        check_models(self.app, show)

    def _level(self, urn) -> str:
        g = self.grades.get(urn)
        if g is None:
            return "…" if lang_of_urn(urn) in self.cores else ""
        return grade.short(grade.level(g)) or "–"

    def _row(self, urn, indent: int | None = None):
        """A text's row. indent: as far as the name of the category it's in (so a text after
        a category inside the same one doesn't look as if it's in that category)."""
        w, c = self.works[urn], self.covs.get(urn)
        author, title = work_names(w)
        if indent is None:
            indent = max(0, self._depth(urn) - 1) if self.tree.exists(urn) else 0
        author = getattr(self, "_padstr", " ") * indent + author
        if c is None:
            return (author, title, self._level(urn), "…", "", "", "")
        return (author, title, self._level(urn), f"{c.unique:,}", f"{c.pct(KNOWN_FROM):.0f}%", f"{c.pct(1):.0f}%",
                f"{c.pct(1, tokens=True):.0f}%")

    def _key(self, urn):
        w, c = self.works[urn], self.covs.get(urn)
        author, title = (sort_key(x) for x in work_names(w))
        if self.sort == "level":
            return grade.level(self.grades.get(urn)) or 0, title
        if c is None and self.sort not in ("author", "title"):
            return -1 if self.sort != "known" else (-1, -1)
        return {"author": (author, title), "title": title,
                "words": c.unique, "known": (c.pct(KNOWN_FROM), c.pct(1)), "cards": c.pct(1),
                "running": c.pct(1, tokens=True)}[self.sort]

    def sort_by(self, key):
        if self.sort == key:
            self.sort_desc = not self.sort_desc
        else:
            self.sort, self.sort_desc = key, key not in ("author", "title")
        self._headings()
        self._fill()

    def your_order(self):
        self.sort, self.sort_desc = "custom", False
        self._headings()
        self._fill()

    def _headings(self):
        """An arrow on the column it's sorted by, and the way back to your order."""
        for key, title, *_ in self._cols:
            arrow = (" ▼" if self.sort_desc else " ▲") if key == self.sort else ""
            self.tree.heading(key, text=title + arrow)
        if self.sort == "custom":
            self.order_btn.pack_forget()
        elif not self.order_btn.winfo_ismapped():
            self.order_btn.pack(side="right", padx=(0, 8))

    def _text_key(self, w):
        """Texts you haven't placed yourself: by author, then title, as shown."""
        return tuple(sort_key(x) for x in work_names(w))

    def _arranged(self, lay, key) -> list[str]:
        """What's listed in one place of layout() and shown here: in your order, or sorted
        by a column (its categories first, in your order)."""
        items = [i for i in lay.get(key, []) if i.startswith("cat:") or i in self.works]
        if self.sort == "custom":
            return items
        texts = sorted((i for i in items if not i.startswith("cat:")), key=self._key, reverse=self.sort_desc)
        return [i for i in items if i.startswith("cat:")] + texts

    def _fill(self):
        t = self.tree
        t.delete(*t.get_children())
        lib = self.app.library
        lay = lib.layout(self._text_key)
        cats = lib.categories()
        depth = 0
        if cats:
            # categories in categories, and texts, each where you put it; a category
            # holding only texts filtered out (the other language) is left out
            tally: dict[str, tuple[int, int]] = {}

            def count(key):
                """(texts shown, texts filtered out) in a category, all the way down."""
                shown = other = 0
                for i in lay.get(key, []):
                    if i.startswith("cat:"):
                        a, b = count(i)
                        shown, other = shown + a, other + b
                    elif i in self.works:
                        shown += 1
                    else:
                        other += 1
                tally[key] = (shown, other)
                return shown, other

            for i in lay.get("", []):
                if i != "cat:0":
                    count(i)
            named = {f"cat:{c['id']}": c for c in cats}
            pad = self._padstr = self._pad()

            def add(parent_iid, key, d):
                nonlocal depth
                for i in self._arranged(lay, key):
                    if i == "cat:0":
                        texts = self._arranged(lay, "cat:0")
                        if texts:
                            t.insert("", "end", iid="cat:0", open=not lib.collapsed_none(), tags=("cat",),
                                     values=("Not in a category", self._cat_summary(texts), "", "", "", "", ""))
                            for urn in texts:
                                t.insert("cat:0", "end", iid=urn, values=self._row(urn, 0))
                    elif i.startswith("cat:"):
                        shown, other = tally.get(i, (0, 0))
                        if other and not shown:
                            continue
                        depth = max(depth, d)
                        c = named[i]
                        t.insert(parent_iid, "end", iid=i, open=not c["collapsed"], tags=("cat",),
                                 values=(pad * d + c["name"], "", "", "", "", "", ""))
                        add(i, i, d + 1)
                        t.set(i, "title", self._summary_of(i))
                    else:
                        t.insert(parent_iid, "end", iid=i, values=self._row(i, max(0, d - 1)))

            add("", "", 0)
        else:
            for urn in self._arranged(lay, "cat:0"):
                t.insert("", "end", iid=urn, values=self._row(urn, 0))
        self._arrow_column(bool(cats), depth)
        sel = self.selected
        if sel and t.exists(sel):
            t.selection_set(sel)
            t.focus(sel)
            if self._unfolded(sel):                   # see() would unfold a folded category
                t.see(sel)
        else:
            shown = [i for i in self._visible() if i in self.works] or list(t.get_children())
            if shown:
                t.selection_set(shown[0])
            else:
                self._show(None)

    def _pad(self) -> str:
        """Spaces that indent a category's name as far as its fold arrow is indented."""
        space = max(1, tkfont.Font(font=("Segoe UI Semibold", 10)).measure(" "))
        return " " * max(1, round(self.indent / space))

    def _arrow_column(self, on: bool, depth: int):
        """The fold-arrow column comes and goes with categories, and widens for categories
        inside categories; the title column makes room."""
        t = self.tree
        if on != self._tree_col:
            t.configure(show="tree headings" if on else "headings")
            self._tree_col = on
        want = int(30 * self.s) + self.indent * depth if on else 0
        if want != self._arrows_w:
            if on:
                t.column("#0", width=want, minwidth=want)
            title = int(t.column("title", "width")) - (want - self._arrows_w)
            t.column("title", width=max(int(120 * self.s), title))
            self._arrows_w = want

    @staticmethod
    def _cat_tree(cats) -> list[tuple[dict, int]]:
        """Categories in the order they're shown, each with its depth (0: top level)."""
        kids = defaultdict(list)
        for c in cats:
            kids[c["parent"]].append(c)
        out = []

        def walk(pid, d):
            for c in kids[pid]:
                out.append((c, d))
                walk(c["id"], d + 1)

        walk(0, 0)
        return out

    def _visible(self, parent=""):
        """Rows not hidden in a folded category, top to bottom."""
        t = self.tree
        for i in t.get_children(parent):
            yield i
            if t.item(i, "open"):
                yield from self._visible(i)

    def _below(self, iid):
        """Every row inside a category, folded or not."""
        for i in self.tree.get_children(iid):
            yield i
            yield from self._below(i)

    def _unfolded(self, iid) -> bool:
        """Is the row showing: every category it's in unfolded?"""
        t = self.tree
        p = t.parent(iid)
        while p:
            if not t.item(p, "open"):
                return False
            p = t.parent(p)
        return True

    def _summary_of(self, gid) -> str:
        """A category's row: its texts, all the way down, and their levels."""
        rows = list(self._below(gid))
        subs = sum(1 for i in self.tree.get_children(gid) if i.startswith("cat:"))
        return self._cat_summary([u for u in rows if u in self.works], subs)

    def _cat_summary(self, members, subs: int = 0) -> str:
        n = len(members)
        if not n:
            if subs:
                return f"{subs} categor{'y' if subs == 1 else 'ies'}, no texts yet"
            return "empty: drag texts here"
        lv = sorted(int(x) for x in (grade.level(self.grades.get(u)) for u in members) if x)
        levels = "" if not lv else (f" · level {lv[0]}" if lv[0] == lv[-1] else f" · levels {lv[0]}–{lv[-1]}")
        return f"{n} text{'s' if n != 1 else ''}{levels}"

    # ------------------------------------------------------------ categories
    @staticmethod
    def _cat_id(iid) -> int | None:
        return int(iid[4:]) if isinstance(iid, str) and iid.startswith("cat:") else None

    def _press(self, e):
        t = self.tree
        row = t.identify_row(e.y)
        self._drag = None
        if not row:
            return None
        if row.startswith("cat:") and "indicator" in t.identify_element(e.x, e.y):
            return None                     # the arrow folds it by itself
        # anything can be dragged: above or below another row to go there, or onto a
        # category to go in it; a category clicked without dragging folds or unfolds
        # when the button comes up
        self._drag = {"row": row, "x": e.x, "y": e.y, "on": False}
        return None

    def _fold(self, gid, close: bool):
        self.tree.item(gid, open=not close)
        self.app.library.set_collapsed(self._cat_id(gid), close)

    def _folded(self, close: bool):
        """A category folded with its arrow or the keyboard: remember it."""
        gid = self.tree.focus()
        if self._cat_id(gid) is not None:
            self.app.library.set_collapsed(self._cat_id(gid), close)

    def _double(self, e):
        row = self.tree.identify_row(e.y)
        if row and row.startswith("cat:"):
            self._fold(row, self.tree.item(row, "open"))    # each click folds or unfolds, fast or slow
            return "break"
        self.read()
        return "break"

    def _motion(self, e):
        d, t = self._drag, self.tree
        if not d:
            return None
        if not d["on"]:
            if abs(e.y - d["y"]) < 6 and abs(e.x - d["x"]) < 6:
                return None
            d["on"] = True
            t.configure(cursor="hand2")
        if e.y < 24:                        # near the edges: scroll
            t.yview_scroll(-1, "units")
        elif e.y > t.winfo_height() - 24:
            t.yview_scroll(1, "units")
        self._show_drop(self._drop_at(d["row"], e.y))
        return "break"

    def _release(self, e):
        d, self._drag = self._drag, None
        if not d:
            return None
        t = self.tree
        if not d["on"]:
            if d["row"].startswith("cat:") and t.exists(d["row"]):
                self._fold(d["row"], t.item(d["row"], "open"))
            return None
        t.configure(cursor="")
        z = self._drop_at(d["row"], e.y)
        self._show_drop(None)
        if z:
            self.place(d["row"], z["key"], z["anchor"], z["after"])
        return "break"

    def _container_of(self, iid) -> str:
        """Where a row is listed in Library.layout()."""
        p = self.tree.parent(iid)
        return p if p else ("" if self._tree_col else "cat:0")

    def _fits(self, item, key) -> bool:
        """Can a text or category be listed there? Texts go in categories (or in none),
        not among them at the top; Not in a category stays at the top."""
        if item == "cat:0":
            return key == ""
        if item.startswith("cat:"):
            return key == "" or (key != "cat:0" and self.app.library.can_move_category(
                self._cat_id(item), self._cat_id(key)))
        return key != "" or not self._tree_col

    def _depth(self, iid) -> int:
        n, p = 0, self.tree.parent(iid)
        while p:
            n, p = n + 1, self.tree.parent(p)
        return n

    def _drop_at(self, item, y) -> dict | None:
        """Where a dragged row would go, let go of at y: {"key": where it's listed (see
        Library.layout), "anchor": the row it goes before or after (None: last), "after",
        and "line": (y, depth) of the line that shows where, or "into": the category it
        goes in}. On a category's row: its top quarter is above it, its bottom quarter
        below it (or first inside it, if it's open), the middle inside it."""
        t = self.tree
        row = t.identify_row(y)
        if not row:                         # below the last row
            rows = list(self._visible())
            bb = t.bbox(rows[-1]) if rows else None
            if not bb:
                return None
            if item.startswith("cat:"):     # a category: last at the top level
                return {"key": "", "anchor": None, "after": True, "line": (bb[1] + bb[3], 0)}
            row, frac = rows[-1], 1.0
        else:
            bb = t.bbox(row)
            if not bb:
                return None
            frac = (y - bb[1]) / max(1, bb[3])
        if row == item:
            return None
        key, depth = self._container_of(row), self._depth(row)
        before = {"key": key, "anchor": row, "after": False, "line": (bb[1], depth)}
        after = {"key": key, "anchor": row, "after": True, "line": (bb[1] + bb[3], depth)}
        if row.startswith("cat:"):
            into = {"key": row, "anchor": None, "after": True, "into": row}
            kids = t.get_children(row)
            if t.item(row, "open") and kids:
                after = {"key": row, "anchor": kids[0], "after": False, "line": (bb[1] + bb[3], depth + 1)}
            if self._container_of(item) == row:
                into = None                 # it's in there already
            zone = ([before, into] if frac < 0.25 else [after, into] if frac > 0.75 else
                    [into, before if frac < 0.5 else after])
        else:
            zone = [before if frac < 0.5 else after]
        for z in zone:
            if z and z["anchor"] != item and self._fits(item, z["key"]):
                return z
        return None

    def _show_drop(self, z):
        """Light up the category a dragged row would go in, or draw a line where it'd go."""
        t = self.tree
        lit = getattr(self, "_lit", None)
        if lit and lit != (z or {}).get("into") and t.exists(lit):
            t.item(lit, tags=("cat",))
        self._lit = (z or {}).get("into")
        if self._lit:
            t.item(self._lit, tags=("drop",))
        line = getattr(self, "_line", None)
        if line is None:
            line = self._line = tk.Frame(t, bg=ACCENT_HI, height=max(2, int(2 * self.s)))
        if z and z.get("line"):
            y, depth = z["line"]
            x = int(4 * self.s) + depth * self.indent if self._tree_col else 0
            h = max(2, int(2 * self.s))
            line.place(x=x, y=max(0, min(y - h // 2, t.winfo_height() - h)), width=max(10, t.winfo_width() - x),
                       height=h)
            line.lift()
        else:
            line.place_forget()

    def _tree_iid(self, key) -> str | None:
        """The row that holds what's listed in `key` (see Library.layout)."""
        if key == "cat:0" and not self._tree_col:
            return ""
        return key if key == "" or self.tree.exists(key) else None

    def place(self, item, key, anchor=None, after=False):
        """Put a text or a category in `key` (see Library.layout), before or after `anchor`
        (None: last), and unfold where it went. Sorted by a column, placing it next to
        another keeps the order you see there, and the list goes back to your order."""
        lib, t = self.app.library, self.tree
        if not self._fits(item, key):
            return
        lay = lib.layout(self._text_key)
        if item.startswith("cat:") and item != "cat:0":
            cid, parent = self._cat_id(item), self._cat_id(key) if key else lib.NONE
            if parent != lib.category_parent(cid):
                name = self._cat_name(cid)
                same = lib.find_category(name, parent)
                if same is not None and same != cid:
                    where = f"in {self._cat_name(parent)}" if parent else "at the top level"
                    messagebox.showinfo("Move category", f"There's already a category called {name} {where}.",
                                        parent=self.mgr.top)
                    return
                lib.move_category(cid, parent)
        elif not item.startswith("cat:") and item not in lay.get(key, []):
            lib.set_category([item], self._cat_id(key))
        items = list(lay.get(key, []))
        if anchor is not None and self.sort != "custom":
            holder = self._tree_iid(key)
            shown = list(t.get_children(holder)) if holder is not None else []
            slots = [k for k, i in enumerate(items) if i in shown]
            for k, i in zip(slots, shown):
                items[k] = i
            self.sort = "custom"
            self._headings()
        if item in items:
            items.remove(item)
        if anchor is not None and anchor in items:
            items.insert(items.index(anchor) + (1 if after else 0), item)
        else:
            items.append(item)
        lib.arrange(items)
        if key == "cat:0":
            lib.set_collapsed(lib.NONE, False)
        elif key:
            self._unfold_to(self._cat_id(key))   # open it, so you can see it went there
        self.selected = item
        self._fill()

    def nudge(self, step: int, row=None):
        """Move a row (else the one picked) one place up (-1) or down (1), among what's with it."""
        t, sel = self.tree, row or self.selected
        if sel and t.exists(sel):
            sibs = list(t.get_children(t.parent(sel)))
            k = sibs.index(sel) + step
            if 0 <= k < len(sibs):
                self.place(sel, self._container_of(sel), sibs[k], after=step > 0)
        return "break"

    def _unfold_to(self, cid: int):
        """Unfold a category and every category it's in, so what goes in it can be seen."""
        lib = self.app.library
        parents = {c["id"]: c["parent"] for c in lib.categories()}
        seen = set()
        while cid and cid in parents and cid not in seen:
            seen.add(cid)
            lib.set_collapsed(cid, False)
            cid = parents[cid]

    def _cat_name(self, cid: int) -> str:
        return next((c["name"] for c in self.app.library.categories() if c["id"] == cid), "")

    def move_to(self, urns, cid: int):
        """Put texts last in a category (NONE: in none)."""
        for urn in urns:
            self.place(urn, f"cat:{cid}")

    def move_category(self, cid: int, parent: int):
        """Put a category last inside another (NONE: at the top level)."""
        if self.app.library.can_move_category(cid, parent):
            self.place(f"cat:{cid}", self.app.library.container(parent))

    def new_category(self, urns=None, parent: int = 0):
        lib = self.app.library
        if lib.db is None:
            messagebox.showinfo("New category", "Import some texts first.", parent=self.mgr.top)
            return
        prompt = ("Name for the category (for example: Plato, Year 2, Poetry):" if not parent else
                  f"Name for the new category inside {self._cat_name(parent)}:")
        name = ask_text(self.app, self.mgr.top, "New category", prompt)
        if not name:
            return
        cid = lib.find_category(name, parent)
        if cid is None:
            cid = lib.add_category(name, parent)
        self._unfold_to(parent)
        if urns:
            self.move_to(urns, cid)
        else:
            self.selected = f"cat:{cid}"
            self._fill()

    def rename_category(self, cid: int):
        lib = self.app.library
        old = self._cat_name(cid)
        name = ask_text(self.app, self.mgr.top, "Rename category", "New name:", old)
        if not name or name == old:
            return
        parent = lib.category_parent(cid)
        other = lib.find_category(name, parent)
        if other is not None and other != cid:
            where = f" in {self._cat_name(parent)}" if parent else ""
            messagebox.showinfo("Rename category", f"There's already a category called {name}{where}.",
                                parent=self.mgr.top)
            return
        lib.rename_category(cid, name)
        self._fill()

    def delete_category(self, cid: int):
        lib = self.app.library
        cats = lib.categories()
        name = self._cat_name(cid)
        parent = lib.category_parent(cid)
        n = sum(1 for c in lib.category_of().values() if c == cid)
        k = sum(1 for c in cats if c["parent"] == cid)
        texts = f"{n} text{'s' if n != 1 else ''}"
        subs = f"{k} categor{'y' if k == 1 else 'ies'}"
        if parent:
            what = " and ".join(x for x in (n and texts, k and subs) if x)
            then = f"Its {what} move{'s' if n + k == 1 else ''} up into {self._cat_name(parent)}."
        else:
            then = (f"Its {texts} stay in your library, just not in a category. " if n else "") + \
                   (f"The {subs} in it move{'s' if k == 1 else ''} to the top level." if k else "")
        if (n or k) and not messagebox.askyesno("Delete category", f"Delete the category {name}? {then.strip()}",
                                                parent=self.mgr.top):
            return
        lib.delete_category(cid)
        if self.selected == f"cat:{cid}":
            self.selected = f"cat:{parent}" if parent else None
        self._fill()

    def fold_all(self, close: bool):
        for gid in list(self._below("")):
            if self._cat_id(gid) is not None:
                self._fold(gid, close)

    def _menu(self, e):
        t, lib = self.tree, self.app.library
        row = t.identify_row(e.y)
        m = menu(self.frame)
        cats = lib.categories()
        tree = self._cat_tree(cats)
        indent = "      "
        if row and not row.startswith("cat:"):
            t.selection_set(row)
            m.add_command(label="Read", command=self.read)
            m.add_command(label="Pre-read deck…", command=self.preread)
            m.add_separator()
            cur = lib.category_of().get(row)
            sub = menu(m)
            for c, d in tree:
                sub.add_command(label=("✓  " if c["id"] == cur else "     ") + indent * d + c["name"],
                                command=lambda cid=c["id"]: self.move_to([row], cid))
            if tree:
                sub.add_separator()
            sub.add_command(label="New category…", command=lambda: self.new_category([row]))
            m.add_cascade(label="Move to category", menu=sub)
            if cur is not None and any(c["id"] == cur for c in cats):
                m.add_command(label="Take out of its category", command=lambda: self.move_to([row], lib.NONE))
            self._nudge_items(m, row)
            m.add_separator()
            m.add_command(label="Remove from library…", command=self.remove)
        else:
            cid = self._cat_id(row) if row else None
            if cid:
                t.selection_set(row)
                m.add_command(label="Rename…", command=lambda: self.rename_category(cid))
                m.add_command(label="New category inside…", command=lambda: self.new_category(parent=cid))
                cur = lib.category_parent(cid)
                inner = lib.inside(cid)
                sub = menu(m)
                sub.add_command(label=("✓  " if cur == lib.NONE else "     ") + "The top level",
                                command=lambda: self.move_category(cid, lib.NONE))
                sub.add_separator()
                for c, d in tree:
                    if c["id"] == cid or c["id"] in inner:
                        continue
                    sub.add_command(label=("✓  " if c["id"] == cur else "     ") + indent * d + c["name"],
                                    command=lambda p=c["id"]: self.move_category(cid, p))
                m.add_cascade(label="Move into", menu=sub)
                self._nudge_items(m, row)
                m.add_command(label="Delete category…", command=lambda: self.delete_category(cid))
                m.add_separator()
            elif row == "cat:0":
                t.selection_set(row)
                self._nudge_items(m, row)
                m.add_separator()
            m.add_command(label="New category…", command=lambda: self.new_category())
            if cats:
                m.add_command(label="Fold all", command=lambda: self.fold_all(True))
                m.add_command(label="Unfold all", command=lambda: self.fold_all(False))
        m.tk_popup(e.x_root, e.y_root)

    def _nudge_items(self, m, row):
        """Move up and Move down, for a row with something above or below it."""
        t = self.tree
        sibs = list(t.get_children(t.parent(row)))
        k = sibs.index(row)
        if k > 0:
            m.add_command(label="Move up", accelerator="Alt+↑", command=lambda: self.nudge(-1, row))
        if k < len(sibs) - 1:
            m.add_command(label="Move down", accelerator="Alt+↓", command=lambda: self.nudge(1, row))

    def _selected(self):
        sel = self.tree.selection()
        self._show(sel[0] if sel else None)

    def _show(self, urn):
        self.selected = urn
        u = self.unknown
        u.delete(*u.get_children())
        if self._cat_id(urn) is not None:
            self._show_category(urn)
            return
        if self.cat_btns.winfo_ismapped() or not self.bar.winfo_manager():
            self.cat_btns.grid_remove()
            for w in self._text_parts:
                w.grid()
        if not urn:
            self.d_title.config(text="")
            self.d_level.config(text="")
            self.d_why.config(text="")
            self.d_meta.config(text="")
            self.d_running.config(text="")
            self._bar_levels = [0] * 5
            self._draw_bar()
            for _, n in self.leg:
                n.config(text="")
            return
        w, c = self.works[urn], self.covs.get(urn)
        author, title = work_names(w)
        self.d_title.config(text=title)
        g = self.grades.get(urn)
        lvl = grade.level(g)
        if lvl:
            self.d_level.config(text=f"LEVEL {int(lvl)} OF 10 · {grade.label(lvl).upper()}")
            self.d_why.config(text=grade.explain(g))
        else:
            self.d_level.config(text="")
            self.d_why.config(text="Working out its level…" if g is None and lang_of_urn(urn) in self.cores else
                              ("Too short to give a level." if g is not None else ""))
        if c is None:
            self.d_meta.config(text=f"{author} · {w['n_tokens']:,} words")
            self.d_running.config(text="Counting this text's words…")
            self._bar_levels = [0] * 5
            self._draw_bar()
            for _, n in self.leg:
                n.config(text="")
            return
        src = SOURCES.get(w["source"], w["source"])
        when = time.strftime("%d %b %Y", time.localtime(w["imported"])) if w["imported"] else ""
        self.d_meta.config(text=f"{author} · {w['n_tokens']:,} words, {c.unique:,} different · {src}\n"
                                f"{w['edition'].split(':')[-1]} · {w['engine']} · imported {when}")
        self._bar_levels = list(c.unique_by_level)
        self._draw_bar()
        for lvl, n in self.leg:
            k = c.unique_by_level[lvl]
            n.config(text=f"{k:,}  ({100 * k / c.unique:.0f}%)" if c.unique else "0")
        unrec = ""
        if c.unrec:
            n_u, t_u = len(c.unrec), sum(c.unrec.values())
            one = n_u == 1
            unrec = (f"\n{n_u:,} word{'' if one else 's'} ({t_u:,} time{'' if t_u == 1 else 's'} in the text) "
                     f"{'has' if one else 'have'} a headword no dictionary has, so "
                     f"{'it isn' if one else 'they aren'}'t counted: underlined in the reader, where you "
                     "can choose the right headword.")
        self.d_running.config(
            text=f"Counting every word as you'd read it (repeats too): {c.pct(1, tokens=True):.0f}% of the "
                 f"text is words in your cards, {c.pct(KNOWN_FROM, tokens=True):.0f}% words you know." + unrec)
        lex = self.app.lexicon
        ready = lex.available_for(lang_of_urn(urn))
        for unit, n in self.app.vocab.unknown(c, limit=150):
            word, lemma = unit_label(c, unit)
            u.insert("", "end", values=(word, (lex.short(lemma) or lex.gloss(lemma)) if ready else "", n))

    def _show_category(self, gid):
        t = self.tree
        members = [u for u in self._below(gid) if u in self.works]
        summary = self._summary_of(gid) if gid != "cat:0" else self._cat_summary(members)
        self.d_title.config(text=t.set(gid, "author").strip())
        self.d_level.config(text=f"CATEGORY · {summary.upper()}")
        words = sum(self.works[u]["n_tokens"] or 0 for u in members)
        self.d_why.config(text=(f"{words:,} words in all." if members else "") +
                          (" Drag a text onto a category to put it there, or right-click a text. Drag a "
                           "category onto another to put it inside. Click a category to fold it; "
                           "right-click it to rename, move or delete it."))
        self.d_meta.config(text="")
        for w in self._text_parts:
            w.grid_remove()
        if self._cat_id(gid):                       # a category of yours (not "Not in a category")
            self.cat_btns.grid()
        else:
            self.cat_btns.grid_remove()

    def colors_changed(self):
        """Your reader colours (Settings) colour the bar and its legend too."""
        self.colors = [mine or usual for mine, usual in zip(level_colors(self.app.store), BAR_COLORS)]
        for sq, lvl in zip(self.leg_squares, (4, 3, 2, 1, 0)):
            sq.config(fg=self.colors[lvl])
        self._draw_bar()

    def _draw_bar(self):
        cv = self.bar
        cv.delete("all")
        w, h = cv.winfo_width(), cv.winfo_height()
        total = sum(self._bar_levels)
        if w < 4:
            return
        if not total:
            cv.create_rectangle(0, 0, w, h, fill=SURFACE_HI, width=0)
            return
        x = 0.0
        for lvl in (4, 3, 2, 1, 0):
            part = w * self._bar_levels[lvl] / total
            if part > 0:
                cv.create_rectangle(x, 0, x + part, h, fill=self.colors[lvl], width=0)
                x += part

    # ------------------------------------------------------------ actions
    def read(self):
        if self.selected in self.works:
            self.app.open_reader(self.selected)
        elif self._cat_id(self.selected) is not None and self.tree.exists(self.selected):
            self._fold(self.selected, self.tree.item(self.selected, "open"))

    def preread(self):
        if self.selected not in self.works:
            return
        from reader import PreReadDialog
        c = self.covs.get(self.selected) or self.app.vocab.coverage(self.selected)
        w = self.works[self.selected]
        rows = []
        for unit, n in self.app.vocab.unknown(c, limit=150):
            lemma, form, pos = c.sample[unit]
            front, back = self.app.vocab.card_text(unit, lemma, pos, form)
            rows.append({"unit": unit, "front": front, "back": back, "count": n})
        if not rows:
            messagebox.showinfo("Pre-read", "Every word in this text is already in your cards.",
                                parent=self.frame)
            return
        PreReadDialog(self.app, self.mgr.top, f"Most common new words in {work_names(w)[1]}", rows,
                      f"Pre-read::{w['title']}", on_done=self.refresh, preselect=40)

    def remove(self):
        if self.selected not in self.works:
            return
        w = self.works[self.selected]
        if not messagebox.askyesno("Remove text", f"Remove {work_names(w)[1]} from the library? Your cards "
                                   "stay as they are; you can import the text again later.",
                                   parent=self.frame):
            return
        r = self.app.readers.pop(self.selected, None)
        if r:
            r.top.destroy()
        self.app.library.delete_work(self.selected)
        self.selected = None
        self.refresh()

    def open_import(self, starter: bool | str = False, urns: list[str] | None = None):
        ImportDialog(self.app, self.mgr.top, on_done=self.refresh, starter=starter, urns=urns)


class ImportDialog:
    """Pick works from the catalog of canonical-greekLit, First1KGreek and
    canonical-latinLit (or a local clone of one) and import them. Only the
    languages you study are listed. starter: True, or "grc"/"la" for one
    language's starter set, ticked to begin with."""

    def __init__(self, app, parent, on_done=None, starter: bool | str = False, urns=None):
        self.app, self.on_done = app, on_done
        s = self.s = app.scale
        if getattr(app, "import_dialog", None) and app.import_dialog.top.winfo_exists():
            bring_forward(app.import_dialog.top)
            return
        app.import_dialog = self
        self.langs = langs = app.store.languages()
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Import texts")
        top.columnconfigure(0, weight=1)
        top.rowconfigure(4, weight=1)
        top.protocol("WM_DELETE_WINDOW", self.close)

        self.only_picked = bool(urns)          # re-reading: show just those texts
        heading = (f"Re-read {len(urns)} text{'s' if len(urns) != 1 else ''}" if urns else "Import texts")
        self.heading = tk.Label(top, text=heading, bg=BG, fg=TEXT, font=("Segoe UI Semibold", 14), anchor="w")
        self.heading.grid(row=0, column=0, sticky="ew")
        where = {"grc": "Greek from Perseus canonical-greekLit (classical) and First1KGreek (mostly later)",
                 "la": "Latin from Perseus canonical-latinLit (classical)"}
        tk.Label(top, text="; ".join(where[l] for l in langs) + ". Each text is downloaded from GitHub and "
                           "every word is matched to its dictionary headword. Levels run from 1 (easiest) to "
                           "10 (hardest): pick a level to browse texts of about the same difficulty. "
                           "Manuscript: how much of the text you can see in a manuscript online "
                           "(None: no manuscript online; blank: not looked into yet).",
                 bg=BG, fg=MUTED, font=F_UI, anchor="w",
                 justify="left", wraplength=int(860 * s)).grid(row=1, column=0, sticky="ew", pady=(2, 4))
        engine = tk.Frame(top, bg=BG)
        engine.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        engine.columnconfigure(0, weight=1)
        self.engine_lbl = tk.Label(engine, text="Lemmatizer: checking…", bg=BG, fg=TEXT_DIM, font=F_SMALL,
                                   anchor="w", justify="left", wraplength=int(720 * s))
        self.engine_lbl.grid(row=0, column=0, sticky="ew")
        self.model_btn = FlatButton(engine, "Install OdyCy", self._install_models, font=F_SMALL)

        bar = tk.Frame(top, bg=BG)
        bar.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        self.search = entry(bar, width=30)
        self.search.configure(font=("Segoe UI", 11))
        self.search.pack(side="left", ipady=4, ipadx=6)
        self.search.bind("<KeyRelease>", lambda e: self._fill())
        tk.Label(bar, text="author, title or URN · " + ", ".join(LANG_NAMES[l] for l in langs) + " or English",
                 bg=BG, fg=MUTED, font=F_SMALL).pack(side="left", padx=8)
        self.show_btn = FlatButton(bar, "", self.toggle_show, kind="ghost", font=F_SMALL, pady=3)
        self.band = ttk.Combobox(bar, state="readonly", width=18, font=F_UI,
                                 values=["Any level"] + [f"Level {r} · {n}" for r, n, _, _ in grade.BANDS])
        self.band.current(0)
        self.band.bind("<<ComboboxSelected>>", lambda e: self._fill())
        self.src = tk.StringVar(value="all")
        if langs == ["grc"]:
            choices = (("all", "Both"), ("greekLit", "Perseus"), ("first1k", "First1KGreek"))
        elif langs == ["la"]:
            choices = ()                        # one repository: nothing to choose
        else:
            choices = (("all", "All"), ("greekLit", "Perseus Greek"), ("first1k", "First1KGreek"),
                       ("latinLit", "Latin"))
        for key, name in reversed(choices):
            ttk.Radiobutton(bar, text=name, value=key, variable=self.src, command=self._fill,
                            style="TCheckbutton").pack(side="right", padx=(8, 0))
        self.band.pack(side="right", padx=(0, 6))

        wrap = tk.Frame(top, bg=BG)
        wrap.grid(row=4, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        cols = [("pick", "", 30), ("author", "Author", 220), ("title", "Title", 320), ("level", "Level", 118),
                ("ms", "Manuscript", 96), ("source", "Source", 100), ("size", "≈ Words", 80), ("have", "", 80)]
        self.sort, self.sort_desc = "author", False
        t = self.tree = ttk.Treeview(wrap, columns=[c[0] for c in cols], show="headings", selectmode="none")
        for key, title, width in cols:
            t.heading(key, text=title, anchor="w" if key not in ("size",) else "e")
            if key not in ("pick", "have"):
                t.heading(key, command=lambda k=key: self.sort_by(k))
            t.column(key, width=int(width * s), anchor="e" if key == "size" else "w",
                     stretch=key in ("title", "author"))
        t.tag_configure("have", foreground=MUTED)
        t.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        sb.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=sb.set)
        t.bind("<ButtonRelease-1>", self._toggle)
        self.no_catalog = tk.Frame(wrap, bg=SURFACE, padx=int(20 * s), pady=int(16 * s))
        tk.Label(self.no_catalog, text=f"The catalog of every {' and '.join(LANG_NAMES[l] for l in langs)} "
                                       "work hasn't been downloaded yet (about a minute).", bg=SURFACE,
                 fg=TEXT_DIM, font=F_UI,
                 wraplength=int(460 * s), justify="left").pack(anchor="w", pady=(0, 10))
        FlatButton(self.no_catalog, "Download the catalog", self.fetch_catalog, kind="primary").pack(anchor="w")

        self.log = tk.Text(top, height=5, bg=SURFACE, fg=TEXT_DIM, relief="flat", font=("Consolas", 9),
                           padx=8, pady=6, highlightthickness=0, wrap="none", state="disabled")
        self.log.grid(row=5, column=0, sticky="ew", pady=(10, 0))

        foot = tk.Frame(top, bg=BG)
        foot.grid(row=6, column=0, sticky="ew", pady=(12, 0))
        FlatButton(foot, "Refresh catalog", self.fetch_catalog, kind="ghost", font=F_SMALL).pack(side="left")
        for l in langs:
            FlatButton(foot, "Starter set" if len(langs) == 1 else f"{LANG_NAMES[l]} starter set",
                       lambda l=l: self.pick_starter(l), kind="ghost", font=F_SMALL).pack(side="left")
        FlatButton(foot, "Import a local clone…", self.import_repo, kind="ghost", font=F_SMALL).pack(side="left")
        self.grade_btn = FlatButton(foot, "Grade the catalog…", self.grade_catalog, kind="ghost", font=F_SMALL)
        self.grade_btn.pack(side="left")
        self.go = FlatButton(foot, "Import", self.start, kind="primary")
        self.go.pack(side="right")
        self.stop_btn = FlatButton(foot, "Stop", self.stop, kind="ghost")
        self.status = tk.Label(foot, bg=BG, fg=MUTED, font=F_SMALL)
        self.status.pack(side="right", padx=10)

        self.picked: set[str] = set(urns or [])
        self._load()
        if starter:
            for l in (langs if starter is True else [starter]):
                self.pick_starter(l, fill=False)
        self._fill()
        if self.n_catalog and "la" in langs and not any(lang_of_urn(c["urn"]) == "la" for c in self.catalog):
            self._say("The catalog was downloaded before Latin texts were listed: click Refresh catalog "
                      "to add them.")
        place_center(top, int(1140 * s), int(700 * s), parent)
        style_window(top)
        bring_forward(top, self.search)
        check_models(app, self._engine)
        if getattr(app, "import_job", None):
            self._running(True)

    def _engine(self, ok):
        if not self.top.winfo_exists():
            return
        lines, good = [], True
        both = len(self.langs) > 1
        self.lacking = []                   # the languages whose model could be installed
        if "grc" in self.langs:
            if self.app.odycy_ok:
                lines.append("Greek: OdyCy, which reads each word in its sentence (the most accurate).")
            else:
                lines.append("Greek: frequency lookup table (works without context, so some forms come out "
                             "wrong). OdyCy is more accurate: Install OdyCy sets it up.")
                good = False
                self.lacking.append("grc")
        if "la" in self.langs:
            if not self.app.lexicon.available_for("la"):
                lines.append("Latin: the Latin dictionaries aren't set up yet, so Latin texts can't be "
                             "imported. Set them up on the Dictionaries page first.")
                good = False
            elif self.app.latincy_ok:
                lines.append("Latin: LatinCy, which reads each word in its sentence, checked against Whitaker's "
                             "Words and Lewis & Short.")
            else:
                lines.append("Latin: Whitaker's Words, checked against Lewis and Lewis & Short. It takes each word on "
                             "its own; LatinCy reads it in its sentence.")
                self.lacking.append("la")
        if self.lacking:
            self.model_btn.config(text="Install " + " and ".join(MODELS[x][0] for x in self.lacking))
            self.model_btn.grid(row=0, column=1, sticky="e", padx=(12, 0))
        else:
            self.model_btn.grid_remove()
        prefix = "Lemmatizers: " if both else "Lemmatizer: "
        text = prefix + " ".join(lines) if both else prefix + lines[0].split(": ", 1)[1]
        self.engine_lbl.config(text=text, fg="#8CC152" if good else WARN)

    def _load(self):
        lib = self.app.library
        self.catalog = []
        works = {w["urn"]: w for w in lib.works()}
        self.n_catalog = 0
        self.have = set(works)
        if lib.db is not None:
            try:
                cols = ("urn", "author", "title", "source", "size", "author_grc", "title_grc", "grade_info")
                self.catalog = [c for c in (dict(zip(cols, r)) for r in lib.q(
                    f"SELECT {', '.join(cols)} FROM catalog")) if lang_of_urn(c["urn"]) in self.langs]
                self.n_catalog = len(self.catalog)
                names = dict(lib.q("SELECT id, grc FROM names"))
            except Exception:  # noqa: BLE001  (no catalog table yet)
                self.catalog, names = [], {}
            for c in self.catalog:
                c["author_grc"] = c["author_grc"] or names.get(group_of(c["urn"]), "")
        # texts being re-read are listed even without a catalog
        known = {c["urn"] for c in self.catalog}
        for urn in sorted(self.picked - known):
            w = works.get(urn)
            if w:
                self.catalog.append({"urn": urn, "author": w["author"], "title": w["title"],
                                     "source": w["source"], "size": 0, "author_grc": w["author_grc"],
                                     "title_grc": w["title_grc"], "grade_info": None})
        mss = manuscripts.shared()
        for c in self.catalog:
            c["ms"], c["ms_rank"] = mss.label(c["urn"]), mss.rank(c["urn"])
            # a text in the library has its own level (from all of it); the rest, from a sample
            w = works.get(c["urn"])
            m = grade.load(w["grade_info"]) if w and w["grade_info"] else grade.load(c["grade_info"])
            c["graded"], c["level"] = m is not None, grade.level(m)
            c["shown_author"], c["shown_title"] = work_names(c)
            c["search"] = " ".join([c["shown_author"], c["shown_title"], c["urn"]]).lower()
            c["search_bare"] = bare(c["search"])
        self.catalog.sort(key=lambda c: (sort_key(c["shown_author"]), sort_key(c["shown_title"])))

    def _fill(self):
        t = self.tree
        t.delete(*t.get_children())
        if not self.catalog:
            self.no_catalog.place(relx=0.5, rely=0.25, anchor="n")
        else:
            self.no_catalog.place_forget()
        if self.picked or self.only_picked:
            self.show_btn.config(text="Show the whole catalog" if self.only_picked else "Show only ticked texts")
            self.show_btn.pack(side="left", padx=(4, 0))
        else:
            self.show_btn.pack_forget()
        q = self.search.get().strip().lower()
        qb = bare(q)
        src = self.src.get()
        band = grade.BANDS[self.band.current() - 1] if self.band.current() > 0 else None
        shown = 0
        for c in self._sorted():
            if self.only_picked and c["urn"] not in self.picked:
                continue
            if src != "all" and c["source"] != src:
                continue
            if band and not (c["level"] and band[2] <= c["level"] < band[3]):
                continue
            if q and q not in c["search"] and qb not in c["search_bare"]:
                continue
            have = c["urn"] in self.have
            t.insert("", "end", iid=c["urn"], tags=("have",) if have else (), values=(
                "☑" if c["urn"] in self.picked else "☐", c["shown_author"], c["shown_title"],
                self._level(c), c["ms"], SOURCES.get(c["source"], c["source"]),
                f"{int((c['size'] or 0) * WORDS_PER_BYTE):,}" if c["size"] else "",
                "in library" if have else ""))
            shown += 1
        self._count(shown)

    @staticmethod
    def _level(c) -> str:
        return grade.short(c["level"]) or ("–" if c["graded"] else "")

    def _sorted(self) -> list[dict]:
        """The catalog in the order of the column clicked (ungraded works last by level)."""
        key = self.sort
        if key == "level":
            graded = sorted((c for c in self.catalog if c["level"]), key=lambda c: c["level"],
                            reverse=self.sort_desc)
            return graded + [c for c in self.catalog if not c["level"]]
        if key == "ms":
            listed = sorted((c for c in self.catalog if c["ms_rank"] >= 0),
                            key=lambda c: c["ms_rank"] if self.sort_desc else -c["ms_rank"])
            return listed + [c for c in self.catalog if c["ms_rank"] < 0]
        keys = {"author": lambda c: (sort_key(c["shown_author"]), sort_key(c["shown_title"])),
                "title": lambda c: sort_key(c["shown_title"]),
                "source": lambda c: (c["source"], sort_key(c["shown_author"])),
                "size": lambda c: c["size"] or 0}
        return sorted(self.catalog, key=keys[key], reverse=self.sort_desc)

    def sort_by(self, key):
        if self.sort == key:
            self.sort_desc = not self.sort_desc
        else:
            self.sort, self.sort_desc = key, key == "size"
        self._fill()

    def toggle_show(self):
        self.only_picked = not self.only_picked
        self._fill()

    def _count(self, shown=None):
        n = len(self.picked)
        self.go.config(text=f"Import {n} text{'s' if n != 1 else ''}" if n else "Import")
        if shown is not None and self.catalog:
            graded = sum(c["graded"] for c in self.catalog)
            note = "" if graded == len(self.catalog) else (
                " · none graded yet" if not graded else f" · {graded:,} with a level")
            self.status.config(text=(f"{shown:,} ticked text{'s' if shown != 1 else ''}" if self.only_picked
                                     else f"{shown:,} of {len(self.catalog):,} works shown") + note)

    def _update_levels(self):
        """Show levels that came in while grading, without redrawing the list."""
        lib = self.app.library
        if lib.db is None:
            return
        try:
            new = dict(lib.q("SELECT urn, grade_info FROM catalog WHERE grade_info IS NOT NULL"))
        except Exception:  # noqa: BLE001  (busy: next time)
            return
        for c in self.catalog:
            if not c["graded"] and new.get(c["urn"]):
                m = grade.load(new[c["urn"]])
                c["graded"], c["level"] = m is not None, grade.level(m)
                if self.tree.exists(c["urn"]):
                    self.tree.set(c["urn"], "level", self._level(c))
        self._count(len(self.tree.get_children()))

    def _install_models(self):
        from firstrun import MODEL_STEPS, SetupWindow
        SetupWindow(self.app, [MODEL_STEPS[lang] for lang in self.lacking])

    def _toggle(self, e):
        iid = self.tree.identify_row(e.y)
        if not iid:
            return
        (self.picked.discard if iid in self.picked else self.picked.add)(iid)
        vals = list(self.tree.item(iid, "values"))
        vals[0] = "☑" if iid in self.picked else "☐"
        self.tree.item(iid, values=vals)
        self._count()

    def pick_starter(self, lang: str = "grc", fill: bool = True):
        sys.path.insert(0, os.path.join(APP_DIR, "tools"))
        from build_library import LATIN_STARTER, STARTER
        self.picked |= set(LATIN_STARTER if lang == "la" else STARTER) - self.have
        if fill:
            self._fill()

    def _say(self, line: str):
        lg = self.log
        lg.configure(state="normal")
        lg.insert("end", line + "\n")
        lg.see("end")
        lg.configure(state="disabled")

    def _running(self, on: bool):
        if on:
            self.go.pack_forget()
            self.stop_btn.pack(side="right")
        else:
            self.stop_btn.pack_forget()
            self.go.pack(side="right")

    def _run(self, args):
        if getattr(self.app, "import_job", None):
            self._say("An import is already running.")
            return
        self._running(True)

        last = [time.time()]
        why = [""]                      # the tool's own words when it stops itself

        def line(l):
            if l.startswith("Stopped: "):
                why[0] = l
            if self.top.winfo_exists():
                self._say(l)
                if l.startswith("Graded ") and time.time() - last[0] > 4:
                    last[0] = time.time()
                    self._update_levels()

        def done(code):
            if self.top.winfo_exists():
                self._running(False)
                self._say("Finished." if code == 0 else why[0] or f"Stopped (exit code {code}).")
                self._load()
                self.picked -= self.have
                if self.only_picked and not self.picked:
                    self.only_picked = False
                    self.heading.config(text="Import texts")
                self._fill()
            if self.on_done:
                self.on_done()

        try:
            ImportJob(self.app, args, line, done)
        except OSError as e:
            self._running(False)
            self._say(f"Couldn't start the import: {e}")

    def start(self):
        if not self.picked:
            self.status.config(text="Tick some works first.")
            return
        fd, path = tempfile.mkstemp(prefix="scriptorium-works-", suffix=".txt")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("\n".join(sorted(self.picked)))
        self._say(f"Importing {len(self.picked)} text{'s' if len(self.picked) != 1 else ''}…")
        self._run(["--works-file", path])

    def fetch_catalog(self):
        self._say("Downloading the catalog…")
        self._run(["--catalog"])

    def grade_catalog(self):
        ready = [l for l in self.langs if self.app.lexicon.available_for(l)]
        if not ready:
            messagebox.showinfo("Grade the catalog", "Levels are measured against the core vocabulary in the "
                                "dictionaries, which aren't set up yet: set them up on the Dictionaries "
                                "page first.", parent=self.top)
            return
        if not self.n_catalog:
            self._say("Download the catalog first.")
            return
        left = sum(1 for c in self.catalog if not c["graded"] and lang_of_urn(c["urn"]) in ready)
        if not left:
            self._say("Every work in the catalog already has a level.")
            return
        if not messagebox.askyesno(
                "Grade the catalog",
                f"Give the {left:,} works without one a level? Each is judged from its first few thousand "
                f"words: about {max(1, left * 0.08):,.0f} MB to download, a few minutes. Levels appear as they come "
                "in; you can stop and carry on later.", parent=self.top):
            return
        self._say(f"Grading {left:,} works…")
        self._run(["--grade-catalog", "--langs", ",".join(ready)])

    def import_repo(self):
        d = filedialog.askdirectory(parent=self.top, title="Choose a clone of canonical-greekLit, First1KGreek "
                                                           "or canonical-latinLit")
        if not d:
            return
        if not os.path.isdir(os.path.join(d, "data")):
            messagebox.showwarning("Import", "That folder has no 'data' folder in it: choose the top folder "
                                   "of a canonical-greekLit, First1KGreek or canonical-latinLit clone.",
                                   parent=self.top)
            return
        if not messagebox.askyesno("Import", "Import every work in this folder? Works already in the "
                                   "library with the same lemmatizer are skipped. A whole repository can "
                                   "take an hour or more.", parent=self.top):
            return
        self._say(f"Importing everything in {d}…")
        self._run(["--repo", d, "--skip-existing"])

    def stop(self):
        job = getattr(self.app, "import_job", None)
        if job:
            job.stop()

    def close(self):
        self.app.import_dialog = None
        self.top.destroy()
