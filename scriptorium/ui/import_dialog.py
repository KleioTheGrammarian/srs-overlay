"""The window for importing more texts: the catalog, with what you've got already."""
from __future__ import annotations

import os
import tempfile
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from scriptorium.importing import vulgate
from scriptorium.importing.sources import SAMPLE_BYTES, SOURCE_LANG, SOURCE_NAMES, STARTERS
from scriptorium.jobs.models import check_models, model_ok
from scriptorium.jobs.tools import ImportJob
from scriptorium.lang import grade
from scriptorium.lang.languages import LANGUAGES, LANG_NAMES, bare, lang_of_urn, sort_key
from scriptorium.manuscripts import catalogue as manuscripts
from scriptorium.texts import own, profiles
from scriptorium.texts.library import group_of, work_names
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.language_ui import UI
from scriptorium.ui.own_text_dialog import OwnTextDialog
from scriptorium.ui.theme import (BG, F_SMALL, F_UI, GOOD, MONO_FAMILY, MUTED, SURFACE, TEXT, TEXT_DIM, WARN,
                                  FlatButton, entry, ui_font, ui_semibold)

WORDS_PER_BYTE = 1 / 16          # rough size of a TEI file per word, for catalog estimates

# the repositories, to choose among: what each is called on its own language's list, and on a list of several languages
CHOICES = {"greekLit": ("Perseus", "Perseus Greek"), "first1k": ("First1KGreek", "First1KGreek"),
           "latinLit": ("Perseus", "Latin")}
WITH = {vulgate.SOURCE: "latinLit"}         # and what's listed with one of them


class ImportDialog:
    """Pick works from the catalog of canonical-greekLit, First1KGreek and
    canonical-latinLit (or a local clone of one) and import them. Only the
    languages you study are listed. starter: True, or "grc"/"la" for one
    language's starter set, ticked to begin with. urns: list just these, ticked;
    at_once: and import them without waiting to be told, unless something they'd
    be read better with isn't installed. The window closes itself then."""

    def __init__(self, app, parent, on_done=None, starter: bool | str = False, urns=None, at_once: bool = False):
        self.app, self.on_done = app, on_done
        s = self.s = app.scale
        self.at_once, self.closes = at_once, False
        if getattr(app, "import_dialog", None) and app.import_dialog.top.winfo_exists():
            bring_forward(app.import_dialog.top)
            if urns:
                app.import_dialog.pick(urns)
            return
        app.import_dialog = self
        self.langs = langs = app.store.languages()
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Import texts")
        top.columnconfigure(0, weight=1)
        top.rowconfigure(4, weight=1)
        top.protocol("WM_DELETE_WINDOW", self.close)

        self.only_picked = bool(urns)          # re-reading, or getting some that were picked elsewhere: just those
        have = {w["urn"] for w in app.library.works()}
        heading = (f"{'Re-read' if have.issuperset(urns) else 'Import'} {len(urns)} text{'s' if len(urns) != 1 else ''}"
                   if urns else "Import texts")
        self.heading = tk.Label(top, text=heading, bg=BG, fg=TEXT, font=ui_semibold(14), anchor="w")
        self.heading.grid(row=0, column=0, sticky="ew")
        self.own_btn = FlatButton(top, "Add your own text…", self.add_own, font=F_SMALL, pady=4)
        self.own_btn.grid(row=0, column=0, sticky="e")
        tk.Label(top, text="; ".join(UI[l].sources for l in langs) + ". Each text is downloaded and "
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
        self.search.configure(font=ui_font(11))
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
        sources = [s for s, lang in SOURCE_LANG.items() if lang in langs]
        if len(sources) == 1:
            choices = []                        # one repository: nothing to choose
        else:
            choices = [("all", "Both" if len(sources) == 2 else "All"),
                       *((s, CHOICES[s][len(langs) > 1]) for s in sources)]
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

        self.log = tk.Text(top, height=5, bg=SURFACE, fg=TEXT_DIM, relief="flat", font=(MONO_FAMILY, 9),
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
        listed = {lang_of_urn(c["urn"]) for c in self.catalog}
        if self.n_catalog and (new := [LANG_NAMES[l] for l in langs if l not in listed]):
            self._say(f"The catalog was downloaded before {' and '.join(new)} texts were listed: click Refresh catalog "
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
        lines, good, ready = [], True, set()
        both = len(self.langs) > 1
        self.lacking = []                   # the languages whose model could be installed
        for lang in self.langs:
            name, ui = LANG_NAMES[lang], UI[lang]
            if ui.needs_dictionaries and not self.app.lexicon.available_for(lang):
                lines.append(f"{name}: the {name} dictionaries aren't set up yet, so {name} texts can't be "
                             "imported. Set them up on the Dictionaries page first.")
                good = False
            elif model_ok(self.app, lang):
                ready.add(lang)
                lines.append(f"{name}: {ui.read_with_model}")
            else:
                lines.append(f"{name}: {ui.read_without_model}")
                good = good and not ui.plain_is_poor
                ready.update([] if ui.plain_is_poor else [lang])
                self.lacking.append(lang)
        if self.lacking:
            self.model_btn.config(text="Install " + " and ".join(LANGUAGES[x].model.name for x in self.lacking))
            self.model_btn.grid(row=0, column=1, sticky="e", padx=(12, 0))
        else:
            self.model_btn.grid_remove()
        prefix = "Lemmatizers: " if both else "Lemmatizer: "
        text = prefix + " ".join(lines) if both else prefix + lines[0].split(": ", 1)[1]
        self.engine_lbl.config(text=text, fg=GOOD if good else WARN)
        if self.at_once and ready.issuperset(map(lang_of_urn, self.picked)):
            self.closes = not getattr(self.app, "import_job", None)
            self.start()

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
                if self.catalog:                    # (one downloaded before 2.0.0 hasn't got the Latin Bible)
                    listed = {c["urn"] for c in self.catalog}
                    self.catalog += [{k: r[k] for k in cols} for r in vulgate.rows()
                                     if r["urn"] not in listed and lang_of_urn(r["urn"]) in self.langs]
                self.n_catalog = len(self.catalog)
                names = dict(lib.q("SELECT id, grc FROM names"))
            except Exception:  # noqa: BLE001  (no catalog table yet)
                self.catalog, names = [], {}
            for c in self.catalog:
                c["author_grc"] = c["author_grc"] or names.get(group_of(c["urn"]), "")
        # your own are listed too: one that isn't in the library (the import was stopped, or the library was made anew)
        # can be ticked like the rest
        for t in own.OwnTexts(self.app.store).all():
            if t.lang in self.langs:
                self.catalog.append({"urn": t.urn, "author": t.author, "title": t.title, "source": own.SOURCE,
                                     "size": 0, "author_grc": "", "title_grc": "", "grade_info": None})
        # texts being re-read, or picked elsewhere, are listed even without a catalog
        known = {c["urn"] for c in self.catalog}
        for urn in sorted(self.picked - known):
            w = works.get(urn) or profiles.names_of(urn)
            if w:
                self.catalog.append({"urn": urn, "author": w["author"], "title": w["title"],
                                     "source": w["source"], "size": 0, "author_grc": w["author_grc"],
                                     "title_grc": w["title_grc"], "grade_info": None})
        mss = manuscripts.shared()
        for c in self.catalog:
            c["ms"], c["ms_rank"] = mss.label(c["urn"]), mss.rank(c["urn"])
            # a text in the library has its own level (from all of it); the rest, from a sample
            w = works.get(c["urn"])
            sample = grade.load(c["grade_info"])
            m = grade.load(w["grade_info"]) if w and w["grade_info"] else sample
            c["graded"], c["level"] = m is not None, grade.level(m)
            c["old"] = sample is not None and grade.stale(sample)      # the catalog's is from an older version
            c["to_grade"] = sample is None or c["old"]
            if c["source"] == own.SOURCE:                       # (graded when it's imported)
                c["graded"], c["to_grade"] = True, False
            c["shown_author"], c["shown_title"] = work_names(c)
            c["search"] = " ".join([c["shown_author"], c["shown_title"], c["urn"]]).lower()
            c["search_bare"] = bare(c["search"])
        self.catalog.sort(key=lambda c: (sort_key(c["shown_author"]), sort_key(c["shown_title"])))

    def _fill(self):
        t = self.tree
        t.delete(*t.get_children())
        if not self.n_catalog and not (self.only_picked and self.catalog):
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
            if src != "all" and WITH.get(c["source"], c["source"]) != src:
                continue
            if band and not (c["level"] and band[2] <= c["level"] < band[3]):
                continue
            if q and q not in c["search"] and qb not in c["search_bare"]:
                continue
            have = c["urn"] in self.have
            t.insert("", "end", iid=c["urn"], tags=("have",) if have else (), values=(
                "☑" if c["urn"] in self.picked else "☐", c["shown_author"], c["shown_title"],
                self._level(c), c["ms"], SOURCE_NAMES.get(c["source"], c["source"]),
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
        """Sort by this column, or the other way round if it's sorted by it already. Sizes start with the
        largest."""
        if self.sort == key:
            self.sort_desc = not self.sort_desc
        else:
            self.sort, self.sort_desc = key, key == "size"
        self._fill()

    def toggle_show(self):
        """Show only the works that are ticked, or all of them again."""
        self.only_picked = not self.only_picked
        self._fill()

    def _count(self, shown=None):
        n = len(self.picked)
        self.go.config(text=f"Import {n} text{'s' if n != 1 else ''}" if n else "Import")
        if shown is not None and self.catalog:
            graded = sum(c["graded"] for c in self.catalog)
            old = sum(c["old"] for c in self.catalog)
            note = "" if graded == len(self.catalog) else (
                " · none graded yet" if not graded else f" · {graded:,} with a level")
            if old:
                note += f" · {old:,} level{'s' if old != 1 else ''} from an older version"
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
            m = grade.load(new.get(c["urn"])) if c["to_grade"] else None
            if m is None or grade.stale(m):
                continue
            c["to_grade"] = c["old"] = False
            if c["urn"] not in self.have or not c["graded"]:       # (one in the library has its own)
                c["graded"], c["level"] = True, grade.level(m)
                if self.tree.exists(c["urn"]):
                    self.tree.set(c["urn"], "level", self._level(c))
        self._count(len(self.tree.get_children()))

    def _install_models(self):
        from scriptorium.jobs.setup import MODEL_STEPS
        from scriptorium.ui.setup_window import SetupWindow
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
        """Tick a language's starter texts, but for those you have."""
        self.picked |= set(STARTERS[lang]) - self.have
        if fill:
            self._fill()

    def pick(self, urns):
        """Tick these too: they were asked for elsewhere while the window was open."""
        self.picked |= set(urns) - self.have
        self._load()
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

    def _run(self, args, files=()):
        """Run the import tool. files: what was written down for it, to be deleted when it's done."""
        def tidy():
            for path in files:
                if os.path.exists(path):
                    os.remove(path)

        if getattr(self.app, "import_job", None):
            self._say("An import is already running. When it's finished, click Import.")
            tidy()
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
            tidy()
            if self.top.winfo_exists():
                self._running(False)
                self._say("Finished." if code == 0 else why[0] or f"Stopped (exit code {code}).")
                self._load()
                self.picked -= self.have
                if self.closes and code == 0 and not self.picked:
                    self.close()
                else:
                    if self.only_picked and not self.picked:
                        self.only_picked = False
                        self.heading.config(text="Import texts")
                    self._fill()
                self.closes = False
            if self.on_done:
                self.on_done()

        try:
            ImportJob(self.app, args, line, done)
        except OSError as e:
            self._running(False)
            tidy()
            self._say(f"Couldn't start the import: {e}")

    def start(self):
        """Import the works that are ticked."""
        self.at_once = False
        if not self.picked:
            self.status.config(text="Tick some works first.")
            return

        def write(suffix: str, text: str) -> str:
            fd, path = tempfile.mkstemp(prefix="scriptorium-works-", suffix=suffix)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            files.append(path)
            return path

        files, args = [], []
        works = sorted(u for u in self.picked if not own.is_own(u))
        mine = [t for t in own.OwnTexts(self.app.store).all() if t.urn in self.picked]
        if works:
            args += ["--works-file", write(".txt", "\n".join(works))]
        if mine:
            args += ["--own", write(".json", own.dump(mine))]
        self._say(f"Importing {len(self.picked)} text{'s' if len(self.picked) != 1 else ''}…")
        self._run(args, files)

    def add_own(self):
        """Open the window for adding a text of your own."""
        OwnTextDialog(self.app, self.top, self.langs, self.import_own)

    def import_own(self, text: own.OwnText):
        """Import a text of your own, once it's been added or changed."""
        if not self.top.winfo_exists():
            return
        self.picked = {text.urn}
        self._load()
        self._fill()
        self.start()

    def fetch_catalog(self):
        """Download the list of works again."""
        self._say("Downloading the catalog…")
        self._run(["--catalog"])

    def grade_catalog(self):
        """Give a level to the works in the catalog that have none, or one from an older version, after
        saying how much there is to download. Only for languages whose dictionaries are built, as levels are
        measured against the core vocabulary."""
        ready = [l for l in self.langs if self.app.lexicon.available_for(l)]
        if not ready:
            messagebox.showinfo("Grade the catalog", "Levels are measured against the core vocabulary in the "
                                "dictionaries, which aren't set up yet: set them up on the Dictionaries "
                                "page first.", parent=self.top)
            return
        if not self.n_catalog:
            self._say("Download the catalog first.")
            return
        left = [c for c in self.catalog if c["to_grade"] and lang_of_urn(c["urn"]) in ready]
        if not left:
            self._say("Every work in the catalog already has a level.")
            return
        old = sum(c["old"] for c in left)
        none = len(left) - old
        works = lambda n: f"{n:,} work{'s' if n != 1 else ''}"       # noqa: E731
        ask = f"Give the {works(none)} without one a level?" if none else (
            f"The levels of {works(old)} were worked out by an older version of Scriptorium, and some are wrong. "
            "Work them out again?")
        if none and old:
            ask += f" The {old:,} worked out by an older version are done again too, as some of those are wrong."
        size = sum(min(c["size"] or SAMPLE_BYTES, SAMPLE_BYTES) for c in left) / 1e6
        if not messagebox.askyesno(
                "Grade the catalog",
                f"{ask} Each is judged from its first few thousand words: about {max(1, size):,.0f} MB to download, "
                f"{'a few minutes' if size < 60 else 'about a quarter of an hour'}. Levels appear as they come in; you "
                "can stop and carry on later.", parent=self.top):
            return
        self._say(f"Grading {works(len(left))}…")
        self._run(["--grade-catalog", "--langs", ",".join(ready)])

    def import_repo(self):
        """Import every work in a local clone of one of the repositories, after asking."""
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
        """Stop the import that's running. Texts already in stay."""
        job = getattr(self.app, "import_job", None)
        if job:
            job.stop()

    def close(self):
        """Close the window. An import carries on without it."""
        self.app.import_dialog = None
        self.top.destroy()
