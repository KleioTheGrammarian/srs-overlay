"""The Practice page's Scansion tab: lines of verse from your own texts to scan yourself. You mark each syllable long or
short, or choose a line's feet. The lines are those the app is sure of (texts/scansion_drill.py), and afterwards it says why
each syllable is as long as it is (lang/scan_help.py). A line you got wrong comes back in the same round."""
from __future__ import annotations

import queue
import threading
import tkinter as tk

from scriptorium.core.form_drill import Round
from scriptorium.lang import scan_help
from scriptorium.lang.languages import LANG_NAMES
from scriptorium.lang.meter import MARK as SIGN
from scriptorium.texts import scansion_drill
from scriptorium.texts.library import work_names
from scriptorium.texts.scansion_drill import FEET, KINDS, MARK, WAYS, Line
from scriptorium.ui.language_ui import UI
from scriptorium.ui.library_shelf import panel_width
from scriptorium.ui.scansion_line import LineToScan
from scriptorium.ui.scroller import Scroller, wrapped
from scriptorium.ui.theme import (BG, F_LABEL, F_SMALL, F_SMALL_BOLD, F_UI, GOOD, MUTED, SURFACE, TEXT, TEXT_DIM, WARN, Chip,
                                  FlatButton, Flow, greek_family, ui_semibold)

TITLE = "Scansion"
ALL = "Every metre"
FOOT = {"LSS": "– ⏑ ⏑", "LL": "– –"}
HOW = {MARK: "Click a syllable to make it long (–), and again to make it short (⏑). Or use the keys: ↑ long, ↓ short, ← and → "
             "to move. × is a syllable that may be either: there's nothing to mark there.",
       FEET: "Say what each foot is, from the first on. Or use the keys: 3 for three syllables (– ⏑ ⏑), 2 for two (– –), and "
             "Backspace to take one back."}


class ScansionPage:
    """The tab. `round` is the round of lines being asked, `view` the line that's showing, and `marked` whether it was right,
    once it's been checked."""

    def __init__(self, mgr, parent):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        store = self.app.store
        self.lang = ""
        self.way = store.setting("scan_way") if store.setting("scan_way") in WAYS else MARK
        self.kinds = {k for k in store.setting("scan_kinds").split(",") if k in KINDS}
        self.round: Round | None = None
        self.view: LineToScan | None = None
        self.marked: bool | None = None
        self.family = greek_family(self.app.root)
        self._results: queue.Queue = queue.Queue()
        self._asked = 0                                 # which round's lines are wanted
        self._job = None

        f = self.frame = tk.Frame(parent, bg=BG, padx=int(6 * s), pady=int(8 * s), takefocus=0, highlightthickness=0)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(3, weight=1)
        f.bind("<Return>", lambda e: self.enter())
        small = {"font": F_SMALL, "padx": int(10 * s), "pady": int(5 * s)}
        bar = self.bar = Flow(f)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.lang_chips = {lang: Chip(bar, name, lambda lang=lang: self.choose_lang(lang), BG, **small)
                           for lang, name in LANG_NAMES.items()}
        self.gap = tk.Label(bar, text="·", bg=BG, fg=MUTED, font=F_SMALL, pady=int(5 * s))
        self.way_chips = {w: Chip(bar, name, lambda w=w: self.choose_way(w), BG, **{**small, "font": F_SMALL_BOLD})
                          for w, name in WAYS.items()}
        what = self.what = Flow(f, gap=int(2 * s))
        what.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(int(2 * s), int(10 * s)))
        self.kind_chips = {k: Chip(what, ALL, lambda k=k: self.toggle_kind(k), BG, font=F_SMALL, padx=int(8 * s),
                                   pady=int(4 * s)) for k in ("", *KINDS)}

        self.above = tk.Frame(f, bg=BG)                 # the line, over all of the rest, for it to be large
        self.above.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.above.columnconfigure(0, weight=1)
        left = tk.Frame(f, bg=BG)
        left.grid(row=3, column=0, sticky="nsew")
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
        self.open_btn = FlatButton(btns, "Open in text", self.open_in_text, kind="ghost", **wide)
        self.show_btn = FlatButton(btns, "Show me", self.check, kind="ghost", **wide)
        side = self.side = tk.Frame(f, bg=SURFACE, width=int(400 * s), padx=int(18 * s), pady=int(14 * s))
        side.grid(row=3, column=1, sticky="ns", padx=(int(16 * s), 0))
        side.grid_propagate(False)
        side.columnconfigure(0, weight=1)
        side.rowconfigure(0, weight=1)
        f.bind("<Configure>", lambda e: side.config(width=min(int(360 * s), panel_width(f.winfo_width(), s))))
        self.panel = Scroller(side, bg=SURFACE)
        self.panel.grid(row=0, column=0, sticky="nsew")

    # ------------------------------------------------------------ what to practise
    def refresh(self):
        """Called when the tab is shown."""
        langs = self.app.store.languages()
        lang = self.lang or self.app.store.setting("scan_lang")
        lang = lang if lang in langs else langs[0]
        self.lang_chips_shown = [self.lang_chips[x] for x in langs] if len(langs) > 1 else []
        if lang != self.lang or self.round is None:
            self.lang = lang
            self._show_choices()
            self.start()

    def _show_choices(self):
        langs = [*self.lang_chips_shown, self.gap] if self.lang_chips_shown else []
        self.bar.show(*langs, *self.way_chips.values())
        for lang, chip in self.lang_chips.items():
            chip.set(lang == self.lang)
        for w, chip in self.way_chips.items():
            chip.set(w == self.way)
        there = [k for k, names in KINDS.items() if self.lang in names and (self.way == MARK or k in scansion_drill.WITH_FEET)]
        for k, chip in self.kind_chips.items():
            chip.config(text=KINDS[k][self.lang] if k in there else ALL)
            chip.set(k in self.kinds if k else not self.kinds & set(there))
        self.what.show(self.kind_chips[""], *(self.kind_chips[k] for k in there))
        self.wanted = self.kinds & set(there)

    def _chosen(self, setting: str, value: str):
        self.app.store.set_setting(setting, value)
        self._show_choices()
        self.start()

    def choose_lang(self, lang: str):
        """Scan this language's verse. It's remembered."""
        if lang != self.lang:
            self.lang = lang
            self._chosen("scan_lang", lang)

    def choose_way(self, way: str):
        """Mark long and short, or choose the feet. It's remembered."""
        if way != self.way:
            self.way = way
            self._chosen("scan_way", way)

    def toggle_kind(self, kind: str):
        """Ask for lines in this metre too, or no longer; with "", for every metre."""
        self.kinds = (self.kinds ^ {kind}) if kind else set()
        self._chosen("scan_kinds", ",".join(k for k in KINDS if k in self.kinds))

    # ------------------------------------------------------------ a round
    def start(self):
        """Start a round of new lines. They're looked for in the background."""
        self._asked += 1
        self.view = self.marked = None
        self.round = Round(self.way, size=scansion_drill.SIZE)
        lib = self.app.library
        if lib.db is None:
            self.round.add(None)
            self._say(UI[self.lang].no_verse)
            return
        asked, lang, way, kinds = self._asked, self.lang, self.way, set(self.wanted)
        self._say("Looking for lines…")
        its = scansion_drill.lines(lib.path, lang, kinds, way, lib.lemmas(), lib.morphs(), stopped=lambda: asked != self._asked)
        threading.Thread(target=self._find, args=(asked, its), daemon=True, name="scansion drill").start()
        self._watch()

    def _find(self, asked: int, its):
        """In the background: the lines of a round."""
        try:
            for line in its:
                self._results.put((asked, line))
        finally:
            self._results.put((asked, None))

    def _watch(self):
        """Put the lines that have been found in the round, and ask the first when it's there."""
        if self._job is not None:
            self.app.root.after_cancel(self._job)
            self._job = None
        if not self.frame.winfo_exists() or self.round is None:
            return
        while not self._results.empty():
            asked, line = self._results.get()
            if asked == self._asked and not self.round.all_in:
                self.round.add(line)
        if self.view is None and self.marked is None and not self.round.waiting:
            self._show()
        if not self.round.all_in:
            self._job = self.app.root.after(60, self._watch)

    def _clear(self):
        for part in (self.above, self.scroller.body, self.panel.body):
            for w in part.winfo_children():
                w.destroy()
        self.above.config(height=1)                     # (a frame that's been emptied stays as high as it was)
        self.scroller.to_top()
        self.panel.to_top()

    def _say(self, text: str):
        """Show a line in place of a line of verse."""
        self._clear()
        self.line(self.scroller.body, text, F_UI, TEXT_DIM)
        self.buttons.show()

    def _show(self):
        """Ask the next line, or say how the round went."""
        self._clear()
        self.view = self.marked = None
        line = self.round.question
        if line is None:
            if self.round.waiting:
                self._say("Looking for lines…")
                self._watch()
            else:
                self._finish()
            return
        body, r, s = self.above, self.round, self.s
        about = f"{r.done} OF {r.size if not r.all_in else r.there} DONE" + (" · AGAIN" if line in r.missed else "")
        self.line(body, about, F_SMALL_BOLD, MUTED)
        self.line(body, line.scansion.metre.name, ui_semibold(13), gap=6)
        self.line(body, self.where(line), F_SMALL, TEXT_DIM)
        self.view = LineToScan(body, line, self.way, self.family, s, self.changed, self.explain, self.say)
        self.view.pack(fill="x", pady=(int(10 * s), int(10 * s)))
        self.view.bind("<Return>", lambda e: self.enter())
        body = self.scroller.body
        self.told = self.line(body, "", F_UI, TEXT_DIM)
        self.foot_chips = self._foot_chips(body, line) if self.way == FEET else []
        self.changed()
        self.line(self.panel.body, scan_help.shape(line.scansion.metre), F_UI, TEXT)
        self.line(self.panel.body, HOW[self.way], F_SMALL, TEXT_DIM, gap=10)
        self.line(self.panel.body, "HOW LONG A SYLLABLE IS", F_SMALL_BOLD, MUTED, gap=14)
        for rule in scan_help.SOUNDS[line.lang].rules:
            self.line(self.panel.body, rule, F_SMALL, TEXT_DIM, gap=4)
        if self.mgr.showing("scansion"):
            self.view.focus_set()

    def where(self, line: Line) -> str:
        """Which text a line is from, and where."""
        author, title = work_names(self.app.library.work(line.urn) or {})
        return " · ".join(x for x in (author, f"{title} {line.cite}".strip()) if x)

    def _foot_chips(self, body, line: Line) -> list[dict[str, Chip]]:
        """For each foot, the two things it can be."""
        s, out = self.s, []
        box = tk.Frame(body, bg=BG)
        box.pack(fill="x")
        for n, i in enumerate(line.feet):
            tk.Label(box, text=f"Foot {i + 1}", bg=BG, fg=TEXT_DIM, font=F_LABEL).grid(row=n, column=0, sticky="w")
            out.append({foot: Chip(box, name, lambda n=n, foot=foot: self.view.put_foot(foot, n), SURFACE, font=F_LABEL,
                                   padx=int(12 * s), pady=int(3 * s)) for foot, name in FOOT.items()})
            for c, chip in enumerate(out[-1].values(), 1):
                chip.grid(row=n, column=c, sticky="ew", padx=(int(10 * s) if c == 1 else int(4 * s), 0), pady=int(2 * s))
        return out

    def changed(self):
        """Something was marked: there may be something to check now."""
        view = self.view
        if view is None or self.marked is not None:
            return
        self.buttons.show(*([self.check_btn] if view.ready else []), self.show_btn)
        for n, chips in enumerate(self.foot_chips):
            for foot, chip in chips.items():
                chip.set(view.feet[n] == foot)
        over = view.left_over() if self.way == FEET and view.ready else 0
        self.say("" if not over else f"With these feet the line would have {abs(over)} {'more' if over < 0 else 'fewer'} "
                 f"syllable{'' if abs(over) == 1 else 's'} than it has.")

    def enter(self):
        """Return: check, or go on to the next one."""
        if self.marked is not None:
            self.next()
        elif self.view is not None and self.view.ready:
            self.check()

    def check(self):
        """Check the answer, and show how the line scans; without a whole answer, just that."""
        view = self.view
        if view is None or self.marked is not None:
            return
        line, wrong, tried = view.line, view.wrong, view.ready
        self.marked = not wrong
        self.round.answer(self.marked)
        for w in self.panel.body.winfo_children():
            w.destroy()
        view.show_right()
        self.panel.to_top()
        body, whole = self.panel.body, len(view.marks if self.way == MARK else view.feet)
        them = ("syllable" if self.way == MARK else "foot") if len(wrong) == 1 else ("syllables" if self.way == MARK else "feet")
        self.line(body, "That's right." if not wrong else f"{len(wrong)} {them} wrong." if tried else "How it scans:",
                  ui_semibold(13), GOOD if not wrong else WARN if tried else TEXT)
        if self.way == MARK:
            its = [k for k in wrong if view.marks[k]] if tried or any(view.marks) else []
        else:                                   # the first wrong foot puts the others out, so just that one
            first = line.feet[wrong[0]] if wrong and tried else -1
            its = [k for k, syl in enumerate(line.scansion.syllables) if syl.slot == first]
            if its:
                self.line(body, f"Foot {first + 1} is {FOOT[line.foot(first)]}:", F_UI, TEXT, gap=6)
        for k in its:
            self._reason(body, line, k)
        self.line(body, "Click any syllable to see why it's long or short." if len(its) < whole else "", F_SMALL, TEXT_DIM,
                  gap=14)
        if line.scansion.caesura is not None:
            before = line.text[:line.scansion.caesura].rstrip().split()[-1].strip(",.;:·!?“”‘")
            self.line(body, f"The orange lines are the caesura, a word end inside a foot, where the voice can rest: after "
                      f"{before}.", F_SMALL, TEXT_DIM, gap=6)
        self.say("")
        self.buttons.show(self.next_btn, self.open_btn)
        view.focus_set()

    def _reason(self, body, line: Line, k: int):
        """A syllable, how long it is, and why."""
        syl = line.scansion.syllables[k]
        sign = "×" if k in line.either else SIGN[syl.length]
        self.line(body, f"{line.text[syl.start:syl.end]}   {sign}", (self.family, 14), TEXT, gap=10)
        self.line(body, line.why(k), F_SMALL, TEXT_DIM, gap=1)

    def explain(self, k: int):
        """Say why a syllable is long or short, under the line."""
        line = self.view.line
        syl = line.scansion.syllables[k]
        self.told.config(text=f"{line.text[syl.start:syl.end]}  {'×' if k in line.either else SIGN[syl.length]}   {line.why(k)}",
                         fg=TEXT)

    def say(self, text: str):
        """Say something under the line: what a foot is, while it's pointed at."""
        self.told.config(text=text, fg=TEXT_DIM)

    def next(self):
        """Go on to the next line."""
        if self.marked is not None and self.round is not None:
            self.round.next()
            self._show()
            self._watch()

    def _finish(self):
        """The round is over."""
        r, body = self.round, self.scroller.body
        if not r.there:
            self._say(UI[self.lang].no_verse if not self.wanted else
                      "There are no lines in this metre among your texts that the app is sure of. Choose another, above.")
            return
        self.line(body, "Done", ui_semibold(17))
        self.line(body, f"You scanned {'all' if r.first == r.there else r.first} {'' if r.first == r.there else 'of the '}"
                  f"{r.there} lines right the first time.", F_UI, TEXT_DIM, gap=4)
        self.buttons.show(self.again_btn)
        self.frame.focus_set()

    # ------------------------------------------------------------ from the answer
    def open_in_text(self):
        """Open the reader at the line."""
        line = self.view.line
        reader = self.app.open_reader(line.urn)
        for k, passage in enumerate(reader.passages):
            if passage[0] == line.seq:
                reader.go_to(k, line.scansion.syllables[0].onset)
                break

    def line(self, parent: tk.Misc, text: str, font, fg: str = TEXT, gap: int = 0) -> tk.Label:
        """A line of text that wraps."""
        lbl = wrapped(parent, text, fg=fg, font=font)
        lbl.pack(fill="x", pady=(int(gap * self.s), 0))
        return lbl

    def languages_changed(self):
        """Settings changed the languages you study."""
        self.lang, self.round = "", None

    def close(self):
        """The app is ending: stop looking for lines."""
        self._asked += 1
