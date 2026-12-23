"""The translation window: a text's English translation, beside the reader.

The passage that goes with where you are in the reader is lit up: with the word you clicked, or else with the top of the
page. It turns with your pages. texts/translations.py lines the two up; where the translation is only divided by chapters,
or by some thirty lines of a poem, the whole passage is lit up, and the line under it says that yours is somewhere in it.

The first time, a translation is downloaded, in the background; it's kept in the data folder (translations)."""
from __future__ import annotations

import json
import os
import queue
import threading
import tkinter as tk
import urllib.error
import webbrowser
from tkinter import ttk

from scriptorium.importing import translation_tei
from scriptorium.texts import translations
from scriptorium.texts.library import work_names
from scriptorium.texts.passages import cite_range
from scriptorium.ui.dialogs import bring_forward, style_window
from scriptorium.ui.platform import bind_shortcut
from scriptorium.ui.theme import (ACCENT_HI, BG, F_LABEL, F_SMALL, F_UI, MUTED, SURFACE, TEXT, TEXT_DIM, FlatButton,
                                  greek_family, mix, ui_font, ui_semibold)

FOLDER = "translations"                 # in the data folder: what's been downloaded
LIT = mix(BG, ACCENT_HI, 0.22)          # behind the passage that goes with your place
LICENCE = "https://creativecommons.org/licenses/by-sa/4.0/"
SIZES = (9, 28)


def picked(store) -> dict[str, str]:
    """The translation you chose, of each text where you did: {urn: its file}"""
    try:
        its = json.loads(store.setting("translation_picked") or "{}")
    except ValueError:
        its = {}
    return its if isinstance(its, dict) else {}


def collection_of(entry: translations.Listed) -> str:
    """The collection a translation is from."""
    return "First1KGreek (Open Greek and Latin)" if entry.source == "first1k" else "the Perseus Digital Library"


def credit(entry: translations.Listed, about: dict) -> str:
    """Whose translation it is, where it's from and its licence. about: Translation.about."""
    book = ", ".join(filter(None, (about["publisher"], entry.year)))
    who = entry.translator
    if who.startswith("World English Bible"):
        whose = "The World English Bible"
    else:
        whose = f"Translated by {who or 'someone its file doesn’t name'}"
    return (f"{whose}{f' ({book})' if book else ''}. From {collection_of(entry)}, under the Creative Commons "
            "licence Attribution-ShareAlike 4.0." +
            " It’s made from the Hebrew, and the Septuagint often says something else."
            * who.endswith("from the Hebrew"))


class TranslationWindow:
    """One for the app: opening another text's translation switches it to that text."""

    @classmethod
    def show(cls, app, urn: str, near: tk.Toplevel | None = None) -> TranslationWindow:
        """Show a text's translation: in the window that's open, or in a new one beside `near`."""
        w = getattr(app, "translation_window", None)
        if w is not None and w.top.winfo_exists():
            if w.urn != urn:
                w.open_text(urn)
            w.top.deiconify()
            bring_forward(w.top)
            return w
        app.translation_window = cls(app, urn, near)
        return app.translation_window

    def __init__(self, app, urn: str, near: tk.Toplevel | None = None):
        self.app, self.s = app, app.scale
        self.urn = ""
        self.entries: list[translations.Listed] = []
        self.entry: translations.Listed | None = None           # the one that's showing
        self.lined: translations.Lined | None = None            # once it's there
        self._shifts: dict[int, list[tuple[int, int]]] = {}     # how far the numbers put in have moved each block's letters
        self._results: queue.Queue = queue.Queue()
        self._asked = 0                         # which download is wanted: the answers to earlier ones are dropped
        self.size = max(SIZES[0], min(SIZES[1], app.store.setting_int("translation_font")))
        s = self.s
        top = self.top = tk.Toplevel(app.root, bg=BG)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(1, weight=1)
        top.minsize(int(380 * s), int(360 * s))
        self._build()
        self._place(near)
        style_window(top)
        self.open_text(urn)
        bring_forward(top)

    # ------------------------------------------------------------ layout
    def _build(self):
        s, top = self.s, self.top
        head = tk.Frame(top, bg=BG, padx=int(16 * s), pady=int(10 * s))
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(0, weight=1)
        self.title_lbl = tk.Label(head, bg=BG, fg=TEXT, font=F_LABEL, anchor="w", width=1)
        self.title_lbl.grid(row=0, column=0, sticky="ew")
        for col, (sign, step) in enumerate((("A−", -1), ("A+", 1)), 1):
            FlatButton(head, sign, lambda step=step: self.zoom(step), kind="ghost", font=F_SMALL, padx=8,
                       pady=3).grid(row=0, column=col)
        self.pick = ttk.Combobox(head, state="readonly", font=F_UI)
        self.pick.bind("<<ComboboxSelected>>", lambda e: self._pick())
        self.who = tk.Label(head, bg=BG, fg=TEXT_DIM, font=F_UI, anchor="w", width=1)

        wrap = tk.Frame(top, bg=BG)
        wrap.grid(row=1, column=0, sticky="nsew")
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)
        t = self.text = tk.Text(wrap, wrap="word", bg=BG, fg=TEXT, relief="flat", bd=0, padx=int(26 * s), pady=int(14 * s),
                                cursor="arrow", highlightthickness=0, insertwidth=0, state="disabled", height=5, width=20)
        t.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        bar.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=bar.set)
        self._configure_text()
        self.message = tk.Label(wrap, bg=BG, fg=TEXT_DIM, font=F_UI, justify="center")
        self.again_btn = FlatButton(wrap, "Try again", lambda: self.choose(self.entries.index(self.entry)))

        foot = tk.Frame(top, bg=SURFACE, padx=int(16 * s), pady=int(8 * s))
        foot.grid(row=2, column=0, sticky="ew")
        foot.columnconfigure(0, weight=1)
        # two lines, always: one that came and went would move the text
        self.place_lbl = tk.Label(foot, bg=SURFACE, fg=TEXT, font=F_SMALL, anchor="nw", justify="left", height=2)
        self.place_lbl.grid(row=0, column=0, sticky="ew")
        self.credit = tk.Label(foot, bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        self.credit.grid(row=1, column=0, sticky="ew", pady=(int(4 * s), 0))
        links = tk.Frame(foot, bg=SURFACE)
        links.grid(row=2, column=0, sticky="w")
        for name, url in (("Its licence", self._licence), ("Its file", self._page), ("The collection", self._collection)):
            link = tk.Label(links, text=name, bg=SURFACE, fg=ACCENT_HI, font=F_SMALL, cursor="hand2")
            link.pack(side="left", padx=(0, int(14 * s)))
            link.bind("<ButtonRelease-1>", lambda e, url=url: webbrowser.open(url()))
        foot.bind("<Configure>", lambda e: [w.config(wraplength=max(200, e.width - int(32 * s)))
                                            for w in (self.place_lbl, self.credit)])
        for key in ("<Control-equal>", "<Control-plus>"):
            bind_shortcut(top, key, lambda e: self.zoom(1))
        bind_shortcut(top, "<Control-minus>", lambda e: self.zoom(-1))
        bind_shortcut(top, "<Control-w>", lambda e: self.close())
        top.bind("<Escape>", lambda e: self.close())

    def _configure_text(self):
        t, s, size, family = self.text, self.s, self.size, greek_family(self.app.root)
        t.configure(font=(family, size), spacing1=int(size * 0.15 * s), spacing2=int(size * 0.2 * s))
        number = int(40 * s)
        t.configure(tabs=(number, "right", number + int(12 * s), "left"))
        t.tag_configure("p", spacing3=int(size * 0.7 * s))
        t.tag_configure("l", lmargin2=number + int(30 * s))
        t.tag_configure("sp", font=ui_semibold(max(9, size - 3)), foreground=ACCENT_HI, spacing1=int(size * 0.6 * s))
        t.tag_configure("h", font=(family, size + 2, "bold"), spacing1=int(size * 0.5 * s), spacing3=int(size * 0.5 * s))
        t.tag_configure("lit", background=LIT)
        t.tag_configure("cite", font=ui_font(max(8, size - 4)), foreground=MUTED)
        t.tag_raise("sel")

    def _place(self, near):
        """Where it was last time; the first time, beside the reader."""
        s, top = self.s, self.top
        sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
        saved = self.app.store.setting("translation_window") or ""
        try:
            size, x, y = saved.split("+")
            w, h = map(int, size.split("x"))
            if w >= 200 and h >= 200 and 0 <= int(x) < sw - 100 and 0 <= int(y) < sh - 100:
                top.geometry(saved)
                return
        except ValueError:
            pass
        w, h = int(600 * s), int(800 * s)
        x, y = sw - w - 24, max(0, (sh - h) // 3)
        if near is not None and near.winfo_exists() and near.winfo_viewable():
            left, wide = near.winfo_rootx(), near.winfo_width()
            h = min(near.winfo_height(), sh - 80)
            x = left + wide + 8 if left + wide + 8 + w <= sw else (left - w - 8 if left - w - 8 >= 0 else x)
            y = max(0, near.winfo_rooty() - 30)
        top.geometry(f"{w}x{min(h, sh - 80)}+{max(0, x)}+{y}")

    def zoom(self, d: int):
        """Make the letters larger (1) or smaller (-1). It's remembered."""
        self.size = max(SIZES[0], min(SIZES[1], self.size + d))
        self.app.store.set_setting("translation_font", str(self.size))
        self._configure_text()
        self.follow()

    # ------------------------------------------------------------ the text and its translations
    def open_text(self, urn: str):
        """Switch to another text: to the translation of it you last had open, or the first there is."""
        self.urn = urn
        author, title = work_names(self.app.library.work(urn) or {"author": "", "title": urn})
        self.top.title("Translation: " + ", ".join(filter(None, (author, title))))
        self.title_lbl.config(text=title)
        self.entries = translations.shared().of(urn)
        names = [e.name() for e in self.entries]
        self.pick.config(values=names)
        for w, shown in ((self.pick, len(names) > 1), (self.who, len(names) == 1)):
            if shown:
                w.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(int(6 * self.s), 0))
            else:
                w.grid_remove()
        last = picked(self.app.store).get(urn)
        self.choose(next((i for i, e in enumerate(self.entries) if e.file == last), 0))

    def _pick(self):
        """One was chosen from the list: show it, and next time too."""
        self.choose(self.pick.current())
        self.app.store.set_setting("translation_picked", json.dumps({**picked(self.app.store), self.urn: self.entry.file}))
        self.text.focus_set()

    def choose(self, i: int):
        """Show one of the text's translations, downloading it if it isn't here yet."""
        if not self.entries:
            self._say("There's no translation of this text.")
            return
        entry = self.entry = self.entries[i]
        self.lined = None
        self.pick.current(i)
        self.who.config(text=entry.name())
        self._clear()
        folder = os.path.join(self.app.dir, FOLDER)
        self._say("Opening…" if translation_tei.kept(entry, folder) else "Downloading the translation…")
        self._asked += 1
        reader = self._reader()
        numbering = reader.line_box.numbering if reader else None
        threading.Thread(target=self._get, args=(self._asked, entry, folder, numbering), daemon=True,
                         name="translation").start()
        self._poll(self._asked)

    def _get(self, asked: int, entry: translations.Listed, folder: str, numbering):
        """In the background: download it if need be, read it, and line it up."""
        try:
            translation = translation_tei.get(entry, folder)
            self._results.put((asked, translations.Lined(numbering, translation, entry.levels, entry.numbers)
                               if numbering else None, ""))
        except Exception as e:  # noqa: BLE001  (no network, or a file that can't be read: it's said in the window)
            why = e.reason if isinstance(e, urllib.error.URLError) and not isinstance(e, urllib.error.HTTPError) else e
            self._results.put((asked, None, f"Couldn't get the translation: {why}"))

    def _poll(self, asked: int):
        """Show what was asked for once it's there."""
        if not self.top.winfo_exists() or asked != self._asked:
            return
        while not self._results.empty():
            its, lined, error = self._results.get()
            if its != asked:
                continue
            if lined is None:
                self._say(error or "Open the text in the reader to see its translation.", again=bool(error))
            else:
                self.lined = lined
                self._fill()
                self.follow()
            return
        self.app.root.after(60, lambda: self._poll(asked))

    def new_text(self):
        """The text was imported again while it was open: line the translation up with it as it is now."""
        if self.entry is not None:
            self.choose(self.entries.index(self.entry))

    # ------------------------------------------------------------ showing it
    def _say(self, text: str, again: bool = False):
        """Say something in place of the translation, with or without a button to try again."""
        self.message.config(text=text, wraplength=int(340 * self.s))
        self.message.place(relx=0.5, rely=0.35, anchor="s")
        if again:
            self.again_btn.place(relx=0.5, rely=0.35, y=int(14 * self.s), anchor="n")
        else:
            self.again_btn.place_forget()

    def _clear(self):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
        self.place_lbl.config(text="")
        self.credit.config(text="")

    def _fill(self):
        """Put the whole translation in, with the original's numbers where its parts start."""
        self.message.place_forget()
        self.again_btn.place_forget()
        lined, t = self.lined, self.text
        cites = lined.numbering.cites
        starts: dict[int, list] = {}                # where in each block a part starts, and which
        for k, (b, at) in zip(lined.places, lined.starts):
            starts.setdefault(b, []).append((at, cites[k]))
        self._shifts = {}
        pieces: list = []
        for b, (kind, text) in enumerate(lined.translation.blocks):
            its, done, added = sorted(starts.get(b, ())), 0, 0
            if kind == "l":                         # a line of verse has its number, if it has one, in the margin
                number = its.pop(0)[1] if its and its[0][0] == 0 else ""
                pieces += [f"\t{number}\t", ("l", "cite")]
                added = len(number) + 2
            shifts = self._shifts[b] = [(0, added)]
            for at, cite in its if kind != "h" else ():
                pieces += [text[done:at], (kind,), f"{cite} ", (kind, "cite")]
                done, added = at, added + len(cite) + 1
                shifts.append((at, added))
            pieces += [text[done:] + "\n", (kind,)]
        t.configure(state="normal")
        t.delete("1.0", "end")
        for i in range(0, len(pieces), 4000):
            t.insert("end", *pieces[i:i + 4000])
        t.configure(state="disabled")
        self.credit.config(text=credit(self.entry, lined.translation.about))

    def _index(self, place: tuple[int, int], before_number: bool = False) -> str:
        """Where a letter of the translation is in the text box. before_number: at the number that stands before it."""
        b, at = place
        shifts = self._shifts[b]
        i = max(j for j, (x, _) in enumerate(shifts) if x <= at)
        if before_number and shifts[i][0] == at:
            return f"{b + 1}.{at + shifts[i - 1][1] if i else 0}"
        return f"{b + 1}.{at + shifts[i][1]}"

    def _reader(self):
        return self.app.readers.get(self.urn)

    def follow(self):
        """Light up what goes with where you are in the reader, and go there."""
        reader, lined, t = self._reader(), self.lined, self.text
        if reader is None or lined is None or not self.top.winfo_exists():
            return
        t.tag_remove("lit", "1.0", "end")
        cites = lined.numbering.cites
        if not lined.places:
            self.place_lbl.config(text="This translation has no numbers to find your place by." if len(cites) > 1 else "",
                                  fg=TEXT_DIM)
            return
        k, chosen = reader.here()
        yours = f"{cites[k]}" if chosen else f"The top of your page, {cites[k]},"
        m = lined.at(k)
        if m is None:
            self.place_lbl.config(text=f"This translation doesn't have {cites[k]}, or doesn't mark it.", fg=TEXT_DIM)
            return
        start, end = self._index(m.start, True), self._index(m.end, True)
        t.tag_add("lit", start, end)
        if m.exact:
            text = cites[k] if chosen else f"{cites[k]}, at the top of your page"
        else:
            text = (f"{yours} is {'where this passage starts' if k == m.first else 'somewhere in this passage'}. It "
                    f"translates {cite_range(cites[m.first], cites[m.last])}, and isn't divided more finely.")
        self.place_lbl.config(text=text, fg=TEXT)
        self._go(start, end, m.about)

    def _go(self, start: str, end: str, about: float):
        """Scroll to a passage: its start, unless it's too long to show all of; then to about where your place is in it."""
        t = self.text
        t.update_idletasks()
        room = t.winfo_height() - 2 * int(str(t.cget("pady")))

        def height(a, b) -> int:
            n = t.count(a, b, "update", "ypixels")
            return (n[0] if isinstance(n, tuple) else n) or 0

        letters = len(t.get(start, end))
        at = start
        if about > 0 and height(start, end) > 0.8 * room:
            at = f"{start} + {int(letters * about)} chars"
        t.yview(at)
        t.yview_scroll(-room // (3 if at != start else 6), "pixels")

    # ------------------------------------------------------------ where it's from
    def _licence(self) -> str:
        its = self.lined.translation.about["licence"] if self.lined else ""
        return its if its.startswith("https://creativecommons.org/") else LICENCE

    def _page(self) -> str:
        return translation_tei.page(self.entry)

    def _collection(self) -> str:
        return ("https://github.com/OpenGreekAndLatin/First1KGreek" if self.entry.source == "first1k"
                else "https://www.perseus.tufts.edu/")

    def close(self):
        """Close the window and remember where it was."""
        if self.top.winfo_exists():
            self._asked += 1
            self.app.store.set_setting("translation_window", self.top.geometry())
            self.top.destroy()
        if getattr(self.app, "translation_window", None) is self:
            self.app.translation_window = None
