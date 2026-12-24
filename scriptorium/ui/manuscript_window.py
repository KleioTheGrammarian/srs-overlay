"""The manuscript window: a text's manuscript, page by page, beside the reader.

The pages come from the library that holds the manuscript: manuscripts/catalogue.py has the list
of manuscripts, iiif.py reads the library's manifest. Each picture is asked for already
cut out and sized to the window, so zooming in asks for a sharper cut-out of what's in
view. Downloads run in the background, one at a time, and only the next page is
fetched ahead. What's fetched is kept in the data folder (manuscript_cache, up to
CACHE_LIMIT) so pages already seen open offline. With Pillow (the installed program
has it) pictures come as JPEG; without it as PNG, which Tk shows by itself.

It follows the reader: turning a page there turns to where that page starts here, worked
out from marks (pages where a section starts: yours, kept in library.db, and the list's)
or else guessed from where the list says the text starts and ends (catalogue.Placement).

Part of a page can be cut out and kept, with Cut out (manuscript_cut.py). With Read it you type what you see on the page
and compare it with the printed text (reading_panel.py)."""
from __future__ import annotations

import base64
import bisect
import io
import os
import queue
import threading
import tkinter as tk
import webbrowser
from tkinter import ttk

from scriptorium.core.look import pick
from scriptorium.manuscripts import catalogue as manuscripts, iiif
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.texts.library import work_names
from scriptorium.texts.page_readings import PageReadings
from scriptorium.ui.dialogs import bring_forward, style_window
from scriptorium.ui.graph.send import send_button
from scriptorium.ui.manuscript_cut import CutTool
from scriptorium.ui.platform import bind_shortcut, notches
from scriptorium.ui.reading_panel import PageReading
from scriptorium.ui.theme import (ACCENT_HI, BG, F_LABEL, F_SMALL, F_UI, MUTED, SURFACE, TEXT, TEXT_DIM, FitLabel,
                                  FlatButton, room_taken)
from scriptorium.version import VERSION

try:
    from PIL import Image, ImageTk
except ImportError:             # run from the sources without Pillow: PNG instead
    Image = ImageTk = None

CACHE_DIR = "manuscript_cache"
CACHE_LIMIT = 300 * 2 ** 20
MANIFEST_AGE = 30 * 86400       # a kept manifest is fetched again after a month
USER_AGENT = f"Scriptorium/{VERSION}"
FORMAT = "jpg" if Image else "png"
ZOOM_STEP = 1.25
COVERS = {"full": "Full", "partial": "Partial", "fragments": "Fragments"}
PAPER = pick("#121317", "#E6E3DA")  # behind the pictures


def fetcher(app) -> iiif.Fetcher:
    """The app's downloader, keeping pictures in the data folder."""
    f = getattr(app, "manuscript_fetcher", None)
    if f is None:
        f = app.manuscript_fetcher = iiif.Fetcher(os.path.join(app.dir, CACHE_DIR), CACHE_LIMIT, USER_AGENT)
    return f


def decode(data: bytes):
    """A downloaded picture, ready to draw: with Pillow read here (in the background);
    without it, the PNG's bytes for Tk."""
    if Image is None:
        if not data.startswith(b"\x89PNG"):
            raise ValueError("the library sent a picture only Pillow can show")
        return data
    im = Image.open(io.BytesIO(data))
    im.load()
    return im if im.mode in ("RGB", "L") else im.convert("RGB")


class Job:
    """A download for the window: the picture of (part of) a page, or the manifest."""

    def __init__(self, kind: str, **kw):
        self.kind = kind
        self.__dict__.update(kw)

    def run(self, fetch: iiif.Fetcher):
        """Do the download, on the loader's thread. Gives a Manifest, or for a picture (the page's whole size,
        the picture); one that's only fetched ahead can come without the picture, as it's kept on disk. A cutout
        being saved gives its picture as it came (and it isn't kept)."""
        if self.kind == "cut":
            return fetch.download(iiif.image_url(self.page, self.region, self.width, self.fmt))
        if self.kind == "manifest":
            man = iiif.Manifest.from_bytes(fetch.get(self.url, MANIFEST_AGE), self.url)
            if self.entry.get("pages"):             # the book's own order (a marks file has it)
                man.arrange(self.entry["pages"])
            return man
        p = self.page
        if not p.service:                           # a plain picture: all of it, cut out here
            return self._plain(fetch, p)
        # the image server's own size (kept after the first time): a manifest can give the
        # size of a smaller copy (the Homer Multitext's do), and cut-outs are in the server's pixels
        try:
            size = iiif.info_size(fetch.get(p.service + "/info.json"))
        except iiif.FetchError as e:
            # the image server is in trouble (Heidelberg's answered 503 to everyone in December
            # 2026), but the page's plain picture may still come: then it's cut out here
            if (e.code or 0) < 500 or not p.image or Image is None:
                raise
            try:
                out = self._plain(fetch, p)
            except Exception:  # noqa: BLE001  (say what went wrong first)
                raise e from None
            p.service = None
            return out
        if self.region is None:                     # the whole page, by its real size
            self.width = iiif.fit_width(*size, *self.room)
        try:
            data = fetch.get(iiif.image_url(p, self.region, self.width, FORMAT))
        except iiif.FetchError as e:
            if FORMAT == "png" and e.code and 400 <= e.code < 500:   # it has the page, not as PNG
                raise ValueError("This library sends its pictures only as JPEG, "
                                 "which needs Pillow to be shown.") from None
            raise
        return size, (None if self.kind == "ahead" else decode(data))

    @staticmethod
    def _plain(fetch: iiif.Fetcher, p: iiif.Page):
        if Image is None:
            raise ValueError("This library's pictures need Pillow to be shown.")
        pic = decode(fetch.get(p.image))
        return pic.size, pic


class Loader:
    """Downloads in the background, one at a time. Each slot holds one wish, and a new
    one replaces what's waiting there (the view changes faster than pictures come);
    "view" goes before "ahead" (the next page, fetched while you look at this one).
    Cutouts being saved (add) go before both, each in its turn."""

    SLOTS = ("view", "ahead")

    def __init__(self, fetch: iiif.Fetcher):
        self.fetch = fetch
        self.results: queue.Queue = queue.Queue()
        self._cv = threading.Condition()
        self._wants: dict[str, Job | None] = {s: None for s in self.SLOTS}
        self._cuts: list[Job] = []
        self._stopped = False
        threading.Thread(target=self._run, daemon=True, name="manuscript downloads").start()

    def want(self, slot: str, job: Job | None):
        """Put a job in a slot, "view" or "ahead", in place of any still waiting there. None empties it."""
        with self._cv:
            self._wants[slot] = job
            self._cv.notify()

    def add(self, job: Job):
        """Do this download before any in the slots, after those added before it."""
        with self._cv:
            self._cuts.append(job)
            self._cv.notify()

    def stop(self):
        """End the thread, once the download it's on is done."""
        with self._cv:
            self._stopped = True
            self._cv.notify()

    def _run(self):
        while True:
            with self._cv:
                while not self._stopped and not self._cuts and not any(self._wants.values()):
                    self._cv.wait()
                if self._stopped:
                    return
                if self._cuts:
                    job = self._cuts.pop(0)
                else:
                    slot = next(s for s in self.SLOTS if self._wants[s])
                    job, self._wants[slot] = self._wants[slot], None
            try:
                ok, value = True, job.run(self.fetch)
            except iiif.FetchError as e:
                ok, value = False, str(e)
            except Exception as e:  # noqa: BLE001  (a picture or manifest that can't be read)
                ok, value = False, str(e) or type(e).__name__
            self.results.put((job, ok, value))


class ManuscriptWindow:
    """One for the app: opening another text's manuscript switches it to that text."""

    @classmethod
    def show(cls, app, urn: str, near: tk.Toplevel | None = None) -> "ManuscriptWindow":
        """Show a text's manuscript: in the window that's open, or in a new one beside `near`."""
        w = getattr(app, "manuscript_window", None)
        if w is not None and w.top.winfo_exists():
            if w.urn != urn:
                w.open_text(urn)
            w.top.deiconify()
            bring_forward(w.top)
            return w
        app.manuscript_window = cls(app, urn, near)
        return app.manuscript_window

    @classmethod
    def show_cutout(cls, app, cutout, near: tk.Toplevel | None = None) -> "ManuscriptWindow":
        """Show a cutout of yours where it was cut out: its manuscript, at its page, zoomed to it and outlined."""
        w = cls.show(app, cutout.urn, near)
        w.go_to_cutout(cutout)
        return w

    def __init__(self, app, urn: str, near: tk.Toplevel | None = None):
        self.app, self.s = app, app.scale
        self.loader = Loader(fetcher(app))
        self.urn = ""
        self.entries: list[dict] = []
        self.ms_i = 0
        self.manifest: iiif.Manifest | None = None
        self.placement: manuscripts.Placement | None = None    # where the text is in it
        self._wanted = ""                       # the id of a page to go to once the list of pages is there
        self.page_i = -1
        self.zoom, self.cx, self.cy = 1.0, 0.5, 0.5
        self.view_job: Job | None = None
        self.shown: tuple | None = None         # (page, region, width) of the sharp picture drawn
        self.photo = self.under_photo = None    # the pictures drawn (Tk forgets them otherwise)
        self.fit_pic = None                     # (page, Pillow picture of the whole page), for zooming
        self.plain_pic = None                   # (page, Pillow picture): a page without an image server
        self._drag = None
        self._after_view = self._after_msg = None
        self._msg_box: tk.Frame | None = None
        self.room = (0, 0)                      # the canvas's size: the room a page has

        s = self.s
        top = self.top = tk.Toplevel(app.root, bg=BG)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(2, weight=2, minsize=int(120 * s))
        top.minsize(int(450 * s), int(480 * s))
        self._build()
        self._place(near)
        style_window(top)
        self.open_text(urn)
        self._poll()
        bring_forward(top)

    # ------------------------------------------------------------ layout
    def _build(self):
        s, top = self.s, self.top
        head = tk.Frame(top, bg=BG, padx=int(16 * s), pady=int(10 * s))
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(1, weight=1)
        self.title_lbl = tk.Label(head, bg=BG, fg=TEXT, font=F_LABEL, anchor="w")
        self.title_lbl.grid(row=0, column=0, sticky="w", padx=(0, 12))
        self.ms_box = ttk.Combobox(head, state="readonly", font=F_UI)
        self.ms_box.grid(row=0, column=1, sticky="ew")
        self.ms_box.bind("<<ComboboxSelected>>", lambda e: (self.choose(self.ms_box.current()),
                                                            self.canvas.focus_set()))
        self.info = tk.Label(head, bg=BG, fg=TEXT_DIM, font=F_SMALL, anchor="w", justify="left")
        self.info.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.note = tk.Label(head, bg=BG, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        self.note.grid(row=2, column=0, columnspan=2, sticky="ew")
        head.bind("<Configure>", lambda e: [w.config(wraplength=max(200, e.width - int(32 * s)))
                                            for w in (self.info, self.note)])

        self.canvas = tk.Canvas(top, bg=PAPER, highlightthickness=0, cursor="fleur")
        self.canvas.grid(row=2, column=0, sticky="nsew")
        c = self.canvas
        c.bind("<Configure>", self._resized)
        c.bind("<ButtonPress-1>", self._press)
        c.bind("<B1-Motion>", self._motion)
        c.bind("<ButtonRelease-1>", self._release)
        c.bind("<Double-Button-1>", self._double)
        c.bind("<MouseWheel>", lambda e: self.zoom_by(ZOOM_STEP ** notches(e), (e.x, e.y)))

        nav = self.nav = tk.Frame(top, bg=BG, padx=int(16 * s), pady=int(8 * s))
        nav.grid(row=4, column=0, sticky="ew")
        FlatButton(nav, "◀", lambda: self.go(self.page_i - 1), padx=10, pady=3).pack(side="left")
        self.page_box = ttk.Combobox(nav, state="readonly", width=16, font=F_UI)
        self.page_box.pack(side="left", padx=6)
        self.page_box.bind("<<ComboboxSelected>>", lambda e: (self.go(self.page_box.current()),
                                                              self.canvas.focus_set()))
        FlatButton(nav, "▶", lambda: self.go(self.page_i + 1), padx=10, pady=3).pack(side="left")
        self.page_lbl = FitLabel(nav, bg=BG, fg=MUTED, font=F_SMALL)
        self.page_lbl.pack(side="left", padx=(8, 0))
        FlatButton(nav, "Fit", self.fit, kind="ghost", font=F_SMALL, padx=8, pady=3).pack(side="right")
        FlatButton(nav, "+", lambda: self.zoom_by(ZOOM_STEP ** 2), kind="ghost", font=F_SMALL, padx=8,
                   pady=3).pack(side="right")
        FlatButton(nav, "−", lambda: self.zoom_by(ZOOM_STEP ** -2), kind="ghost", font=F_SMALL, padx=8,
                   pady=3).pack(side="right")
        self.zoom_lbl = tk.Label(nav, bg=BG, fg=MUTED, font=F_SMALL, width=5, anchor="e")
        self.zoom_lbl.pack(side="right", padx=(0, 4))
        self.start_btn = FlatButton(nav, "Start of the text", self.go_start, kind="ghost", font=F_SMALL, pady=3)
        self.cut = CutTool(self, nav)
        self.cut.button.pack(side="right", padx=(0, int(10 * s)))
        self.reading = PageReading(self, nav, row=3)
        self.reading.button.pack(side="right")
        nav.bind("<Configure>", lambda e: self._fit_nav())

        # where the reader is, and this page's mark: a line each, always there (a line that
        # came and went would resize the picture, and fetch it again)
        bar = self.place_bar = tk.Frame(top, bg=BG, padx=int(16 * s))
        bar.grid(row=5, column=0, sticky="ew", pady=(0, int(8 * s)))
        bar.columnconfigure(0, weight=1)
        self.place_lbl = tk.Label(bar, bg=BG, fg=TEXT_DIM, font=F_SMALL, anchor="w", width=1)
        self.place_lbl.grid(row=0, column=0, sticky="ew")
        self.place_lbl.bind("<ButtonRelease-1>", lambda e: self._place_clicked())
        self._place_link = False
        marks = self.marks_row = tk.Frame(bar, bg=BG)
        marks.grid(row=1, column=0, sticky="ew", pady=(int(4 * s), 0))
        marks.columnconfigure(4, weight=1)
        self.mark_lbl = tk.Label(marks, bg=BG, fg=MUTED, font=F_SMALL, text="This page starts at")
        self.mark_lbl.grid(row=0, column=0)
        self.mark_box = ttk.Combobox(marks, width=10, font=F_UI)
        self.mark_box.grid(row=0, column=1, padx=6)
        self.mark_box.bind("<Return>", lambda e: self.save_mark())
        self.mark_box.bind("<<ComboboxSelected>>", lambda e: self.canvas.focus_set())
        self.mark_btn = FlatButton(marks, "Mark", self.save_mark, kind="ghost", font=F_SMALL, padx=8, pady=3)
        self.mark_btn.grid(row=0, column=2)
        self.unmark_btn = FlatButton(marks, "Remove", self.remove_mark, kind="ghost", font=F_SMALL, padx=8, pady=3)
        self.unmark_btn.grid(row=0, column=3)
        self.mark_msg = tk.Label(marks, bg=BG, fg=TEXT_DIM, font=F_SMALL, anchor="w", width=1)
        self.mark_msg.grid(row=0, column=4, sticky="ew", padx=(8, 0))
        marks.rowconfigure(0, minsize=max(x.winfo_reqheight() for x in (   # the same height when they're hidden
            self.mark_lbl, self.mark_box, self.mark_btn, self.unmark_btn)))

        foot = tk.Frame(top, bg=SURFACE, padx=int(16 * s), pady=int(8 * s))
        foot.grid(row=6, column=0, sticky="ew")
        foot.columnconfigure(0, weight=1)
        self.credit = tk.Label(foot, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL, anchor="w", justify="left")
        self.credit.grid(row=0, column=0, sticky="ew")
        links = tk.Frame(foot, bg=SURFACE)
        links.grid(row=1, column=0, sticky="w")
        self.licence = tk.Label(links, bg=SURFACE, fg=MUTED, font=F_SMALL)
        self.licence.pack(side="left")
        self.home = tk.Label(links, bg=SURFACE, fg=ACCENT_HI, font=F_SMALL, cursor="hand2",
                             text="The library's page")
        self.home.bind("<ButtonRelease-1>", lambda e: self._open_link(self.manifest and self.manifest.homepage))
        self.send_btn = send_button(links, self.app, self._to_send, font=F_SMALL, padx=int(8 * s), pady=0)
        self.marks_credit = tk.Label(foot, bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        self.marks_credit.bind("<ButtonRelease-1>", lambda e: self._open_link(
            (self.entries[self.ms_i].get("marks_source") or {}).get("url") if self.entries else ""))
        foot.bind("<Configure>", lambda e: [w.config(wraplength=max(200, e.width - int(32 * s)))
                                            for w in (self.credit, self.marks_credit)])

        for key in ("<Left>", "<Prior>"):
            top.bind(key, lambda e: self._key(lambda: self.go(self.page_i - 1)))
        for key in ("<Right>", "<Next>"):
            top.bind(key, lambda e: self._key(lambda: self.go(self.page_i + 1)))
        for key in ("<plus>", "<equal>", "<KP_Add>"):
            top.bind(key, lambda e: self._key(lambda: self.zoom_by(ZOOM_STEP ** 2)))
        for key in ("<minus>", "<KP_Subtract>"):
            top.bind(key, lambda e: self._key(lambda: self.zoom_by(ZOOM_STEP ** -2)))
        top.bind("<Key-0>", lambda e: self._key(self.fit))
        top.bind("<Home>", lambda e: self._key(self.go_start))
        bind_shortcut(top, "<Control-w>", lambda e: self.close())
        top.bind("<Escape>", lambda e: self.cut.escape() or self.reading.escape() or self.close())

    def _key(self, fn):
        try:
            typing = isinstance(self.top.focus_get(), (tk.Entry, tk.Text, ttk.Combobox))
        except (KeyError, tk.TclError):         # focus in a drop-down's list
            typing = True
        if typing:
            return None
        fn()
        return "break"

    def _place(self, near):
        """Where it was last time; the first time, beside the reader."""
        s, top = self.s, self.top
        sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
        saved = self.app.store.setting("manuscript_window") or ""
        try:
            size, x, y = saved.split("+")
            w, h = map(int, size.split("x"))
            if w >= 200 and h >= 200 and 0 <= int(x) < sw - 100 and 0 <= int(y) < sh - 100:
                top.geometry(saved)
                return
        except ValueError:
            pass
        w, h = int(720 * s), int(860 * s)
        if near is not None and near.winfo_exists() and near.winfo_viewable():
            rx, ry, rw = near.winfo_rootx(), near.winfo_rooty(), near.winfo_width()
            h = min(near.winfo_height(), sh - 80)
            x = rx + rw + 8 if rx + rw + 8 + w <= sw else (rx - w - 8 if rx - w - 8 >= 0 else sw - w - 24)
            y = max(0, ry - 30)
        else:
            x, y = sw - w - 24, max(0, (sh - h) // 3)
        top.geometry(f"{w}x{min(h, sh - 80)}+{max(0, x)}+{y}")

    # ------------------------------------------------------------ the text and its manuscripts
    def open_text(self, urn: str):
        """Switch to another text, starting with the first of its manuscripts in the list."""
        self.urn = urn
        work = self.app.library.work(urn) or {"author": "", "title": urn}
        author, title = work_names(work)
        self.top.title(f"Manuscript: {author}, {title}" if author else f"Manuscript: {title}")
        self.title_lbl.config(text=title)
        self.entries = manuscripts.shared().of(urn)
        self.ms_box.config(values=[self._entry_name(m) for m in self.entries])
        if not self.entries:
            self.ms_box.set("")
            self.info.config(text="")
            self.note.config(text="")
            self.marks_credit.grid_remove()
            self._reset()
            self._clear("No manuscript of this text is listed.")
            return
        self.choose(0)

    @staticmethod
    def _entry_name(m: dict) -> str:
        name = m["name"] + (f" ({m['siglum']})" if m.get("siglum") else "")
        return " · ".join(x for x in (name, m.get("date", ""), COVERS[m["covers"]]) if x)

    def choose(self, i: int):
        """Switch to another of this text's manuscripts, by its place in the list, and fetch the library's
        list of its pages."""
        self.ms_i = i
        m = self.entries[i]
        self.ms_box.current(i)
        self.info.config(text=m["shelfmark"])
        self.note.config(text=m.get("note", ""))
        src = m.get("marks_source")
        if src and src.get("source"):
            link = src.get("url", "").startswith(("http://", "https://"))
            self.marks_credit.config(text=f"Where the text is on each page: {src['source']}"
                                          + (f" ({src['licence']})" if src.get("licence") else ""),
                                     fg=ACCENT_HI if link else MUTED, cursor="hand2" if link else "")
            self.marks_credit.grid(row=2, column=0, sticky="ew", pady=(int(4 * self.s), 0))
        else:
            self.marks_credit.grid_remove()
        self._reset()
        self._clear()
        self._loading("Loading the library's list of pages…")
        self.view_job = Job("manifest", url=m["manifest"], entry=m)
        self.loader.want("view", self.view_job)

    def _reset(self):
        """No manuscript's pages showing (yet)."""
        self.manifest = None
        self.placement = None
        self.page_i = -1
        self._show_place()
        self.page_box.config(values=[])
        self.page_box.set("")
        self.page_lbl.say("")
        self.start_btn.pack_forget()
        self.credit.config(text="")
        self.licence.config(text="")
        self.home.pack_forget()
        self.send_btn.pack_forget()
        self.cut.page_changed()
        self.reading.page_changed()
        self.view_job = None
        self.loader.want("view", None)
        self.loader.want("ahead", None)

    def _got_manifest(self, job: Job, ok: bool, value):
        if not ok:
            self._error(value, lambda: self.choose(self.ms_i))
            return
        man = self.manifest = value
        if not man.pages:
            self._error("The library's list has no pages in it.", None)
            return
        self.page_box.config(values=[p.label for p in man.pages],
                             height=min(20, len(man.pages)))
        self.credit.config(text=man.credit or "The library doesn't say how these pictures should be credited.")
        name = iiif.licence_name(man.rights)
        self.licence.config(text=(f"Licence: {name}" if man.rights else "No licence given"))
        if man.rights.startswith(("http://", "https://")):
            self.licence.config(fg=ACCENT_HI, cursor="hand2")
            self.licence.bind("<ButtonRelease-1>", lambda e: self._open_link(man.rights))
        else:
            self.licence.config(fg=MUTED, cursor="")
            self.licence.unbind("<ButtonRelease-1>")
        if man.homepage.startswith(("http://", "https://")):
            self.home.pack(side="left", padx=(14, 0))
        self.send_btn.pack(side="left", padx=(14, 0))
        if self._start() is not None:
            self.start_btn.pack(side="left", padx=(14, 0))
        self._fit_nav()
        self._place_text()
        target = self._target()
        if not self._go_wanted() and not self.cut.go_saved():
            self.go(target[0] if target else (self._start() or 0))

    def _start(self) -> int | None:
        """The page the text starts on, if the list says."""
        rng = self.entries[self.ms_i].get("range") if self.entries else None
        if self.manifest is None or not rng:
            return None
        return self.manifest.find(rng[0])[0]

    def go_start(self):
        """Go to the page the text starts on, if that's known."""
        i = self._start()
        if i is not None:
            self.go(i)

    # ------------------------------------------------------------ following the reader
    def _reader(self):
        r = self.app.readers.get(self.urn)
        return r if r is not None and r.top.winfo_exists() else None

    def _place_text(self):
        """Work out (again) where the text is in this manuscript."""
        r = self._reader()
        self.placement = None
        if r is not None and self.manifest is not None and self.entries:
            m = self.entries[self.ms_i]
            _, _, at, total = r.places
            own = self.app.library.manuscript_marks(self.urn, m["manifest"])
            self.placement = manuscripts.Placement(m, self.manifest, at, total, own)

    def _target(self) -> tuple[int, bool] | None:
        """The page the reader's page starts on here, and whether that's known (not a guess)."""
        r = self._reader()
        if r is None or self.placement is None:
            return None
        return self.placement.page_of(r.place())

    def follow(self):
        """The reader turned a page: turn to where it starts here."""
        if not self.top.winfo_exists() or self.manifest is None:
            return
        target = self._target()
        if target is not None:
            self.go(target[0])
        self._show_place()

    def _show_place(self, said: str = ""):
        """Under the page: where the reader is; this page's mark; and what just happened."""
        p, r, pl = self.page, self._reader(), self.placement
        self._place_link = False
        self.mark_msg.config(text=said)
        if p is None or r is None or pl is None:       # nothing to mark (or the reader's closed)
            self.place_lbl.config(text="", cursor="")
            self.mark_box.config(values=[])
            self.mark_box.set("")
            for w in (self.mark_lbl, self.mark_box, self.mark_btn, self.unmark_btn):
                w.grid_remove()
            return
        for w in (self.mark_lbl, self.mark_box, self.mark_btn):
            w.grid()
        target = self._target()
        where = f"the reader's page ({r.labels[r.page]})"
        fg = TEXT_DIM
        if target is None:
            text = ("Mark where another page starts, and this follows the reader." if pl.marks
                    else "Mark where two pages start, and this follows the reader.")
            fg = MUTED
        elif target[0] == self.page_i:
            text = (f"Exact: {where} starts on this page." if target[1]
                    else f"About here: {where} starts on this page or near it.")
        else:
            label = self.manifest.pages[target[0]].label or f"page {target[0] + 1}"
            text = f"Go to {where}: {'' if target[1] else 'about '}{label}"
            self._place_link, fg = True, ACCENT_HI
        self.place_lbl.config(text=text, fg=fg, cursor="hand2" if self._place_link else "")
        mark = pl.marks.get(self.page_i)
        if mark and self.page_i in pl.ignored and not said:
            self.mark_msg.config(text="It disagrees with your newer marks, so it isn't used.")
        self.mark_lbl.config(text={"yours": "Your mark: this page starts at",
                                   "list": "The list's mark: this page starts at",
                                   "project": "The project's mark: this page starts at"}.get(
                                       mark[1] if mark else "", "This page starts at"))
        values, best = self._sections_here()
        self.mark_box.config(values=values, height=min(20, max(1, len(values))))
        self.mark_box.set(mark[0] if mark else best)
        if mark and mark[1] == "yours":
            self.unmark_btn.grid()
        else:
            self.unmark_btn.grid_remove()

    def _sections_here(self) -> tuple[list[str], str]:
        """The sections that may start on this page (a page's worth either side of where
        it's thought to start), and the likeliest."""
        r, pl = self._reader(), self.placement
        starts, order, at, total = r.places
        if not order:
            return [], ""
        start = pl.start_of(self.page_i)
        per = pl.per_page()
        if start is None or not per:                 # nothing to go by: around the reader's page
            a, b = r.pages[r.page]
            start = starts[a] if a < len(starts) else 0
            per = max(1, (starts[b] if b < len(starts) else total) - start)
        pos = [at[x] for x in order]
        i = bisect.bisect_right(pos, start) - 1     # the section running where the page starts
        lo = min(bisect.bisect_left(pos, start - per * 1.5), max(0, i - 3))
        hi = max(bisect.bisect_right(pos, start + per * 1.5), min(len(order), i + 4))
        lo, hi = max(lo, i - 40), min(hi, i + 41)
        values = order[max(0, lo):hi]
        best = min(values, key=lambda x: abs(at[x] - start)) if values else ""
        return values, best

    def starts_at(self) -> str:
        """The section this page is thought to start at, or "" if there's nothing to go by."""
        if self.page is None or self._reader() is None or self.placement is None:
            return ""
        return self._sections_here()[1]

    def _place_clicked(self):
        target = self._target()
        if self._place_link and target is not None:
            self.go(target[0])

    def save_mark(self):
        """This page starts at the section in the box."""
        p, r = self.page, self._reader()
        if p is None or r is None or not self.entries:
            return
        _, order, at, _ = r.places
        sec = self.mark_box.get().strip()
        if sec not in at:
            same = [x for x in order if x.lower() == sec.lower()]
            if len(same) != 1:
                self._show_place(f'No section "{sec}" in this text.' if sec else "Choose a section first.")
                return
            sec = same[0]
        self.app.library.set_manuscript_mark(self.urn, self.entries[self.ms_i]["manifest"], p.id, sec)
        self._place_text()
        self._show_place(f"Saved: {p.label or 'this page'} starts at {sec}.")
        self.canvas.focus_set()

    def remove_mark(self):
        """Remove your mark from this page. Marks that came with the list of manuscripts stay."""
        p = self.page
        if p is None or not self.entries:
            return
        self.app.library.delete_manuscript_mark(self.urn, self.entries[self.ms_i]["manifest"], p.id)
        self._place_text()
        self._show_place("Mark removed.")

    # ------------------------------------------------------------ pages
    @property
    def page(self) -> iiif.Page | None:
        """The page you're on, or None until the list of pages has come."""
        if self.manifest is None or not 0 <= self.page_i < len(self.manifest.pages):
            return None
        return self.manifest.pages[self.page_i]

    def go(self, i: int):
        """Go to a page, counted from 0, and show all of it."""
        if self.manifest is None:
            return
        i = max(0, min(i, len(self.manifest.pages) - 1))
        if i == self.page_i and self.shown:
            return
        self.page_i = i
        self.zoom, self.cx, self.cy = 1.0, 0.5, 0.5
        self.fit_pic = None
        self.shown = None
        self.page_box.current(i)
        n = len(self.manifest.pages)
        where = ""
        rng = self.entries[self.ms_i].get("range")
        if rng:
            a, b = (self.manifest.find(x)[0] for x in rng)
            if a is not None and b is not None:
                where = " · before the text" if i < a else (" · after the text" if i > b else " · the text")
        self.page_lbl.say(f"page {i + 1} of {n}{where}", f"page {i + 1} of {n}", f"{i + 1} / {n}")
        self._clear()
        self.cut.page_changed()
        self._request()
        self._show_place()
        self.reading.page_changed()

    def go_to_cutout(self, cutout):
        """Turn to a cutout of yours in this text's manuscripts, zoom to it and outline it."""
        i = next((k for k, m in enumerate(self.entries) if m["manifest"] == cutout.manifest), None)
        if i is None:
            self.cut.show_toast(f"{cutout.ms} isn't in the list of this text's manuscripts any more.")
            return
        loading = self.view_job is not None and self.view_job.kind == "manifest" and self.ms_i == i
        if i != self.ms_i or (self.manifest is None and not loading):
            self.choose(i)
        self.cut.saved_at, self.cut.zoom_pending = (cutout.canvas, cutout.region), True
        if self.manifest is not None:
            self.cut.go_saved()

    def _to_send(self) -> list | None:
        """What there is to send to a graph: the page that's showing, and what you've read on it."""
        if self.manifest is None or not 0 <= self.page_i < len(self.manifest.pages):
            return None
        address, canvas = self.entries[self.ms_i]["manifest"], self.manifest.pages[self.page_i].id
        out = [("This page", NODES["page"].of(self.urn, address, canvas))]
        if PageReadings(self.app.store).get((self.urn, address, canvas)):
            out.append(("What you’ve read on it", NODES["read"].of((self.urn, address, canvas))))
        return out

    def go_to_page(self, manifest: str, canvas: str = ""):
        """Turn to a page of one of this text's manuscripts, by the ids of both, once its list of pages is there."""
        i = next((k for k, m in enumerate(self.entries) if m["manifest"] == manifest), None)
        if i is None:
            return
        self._wanted = canvas
        loading = self.view_job is not None and self.view_job.kind == "manifest" and self.ms_i == i
        if i != self.ms_i or (self.manifest is None and not loading):
            self.choose(i)
        elif self.manifest is not None:
            self._go_wanted()

    def _go_wanted(self) -> bool:
        """Turn to the page that was asked for. Whether there was one, and it's there."""
        k, self._wanted = self.manifest.index_of(self._wanted) if self._wanted else None, ""
        if k is not None:
            self.go(k)
        return k is not None

    def zoom_to(self, region: tuple[int, int, int, int]):
        """Show this part of the page (x, y, w, h in its picture's pixels) as large as it fits with room round it."""
        p = self.page
        if p is None or not p.width or min(self.room) < 20:
            return
        w, h = self.room
        whole = min(w / p.width, h / p.height)
        want = min(w * 0.6 / max(1, region[2]), h * 0.6 / max(1, region[3]))
        self.zoom = min(max(want / whole, 1.0), self._max_zoom())
        self.cx = (region[0] + region[2] / 2) / p.width
        self.cy = (region[1] + region[3] / 2) / p.height
        self._view_changed(now=True)

    def fit(self):
        """Show the whole page again."""
        if self.zoom != 1.0:
            self.zoom, self.cx, self.cy = 1.0, 0.5, 0.5
            self._view_changed()

    # ------------------------------------------------------------ the view
    def page_scale(self) -> float:
        """Screen pixels for each of the picture's pixels."""
        p = self.page
        w, h = self.room
        return min(w / p.width, h / p.height) * self.zoom

    def _max_zoom(self) -> float:
        p = self.page
        w, h = self.room
        return max(1.0, 1 / min(w / p.width, h / p.height))       # up to the picture's own pixels

    def page_origin(self) -> tuple[float, float]:
        """Where the canvas's top left corner is on the picture, in its pixels."""
        p, s = self.page, self.page_scale()
        w, h = self.room
        return self.cx * p.width - w / s / 2, self.cy * p.height - h / s / 2

    def _clamp(self):
        p, s = self.page, self.page_scale()
        w, h = self.room
        vw, vh = w / s / p.width, h / s / p.height                 # the view, as parts of the page
        self.cx = 0.5 if vw >= 1 else min(max(self.cx, vw / 2), 1 - vw / 2)
        self.cy = 0.5 if vh >= 1 else min(max(self.cy, vh / 2), 1 - vh / 2)

    def _region(self) -> tuple[int, int, int, int] | None:
        """The part of the picture in view (x, y, w, h), or None for all of it."""
        p, s = self.page, self.page_scale()
        w, h = self.room
        x0, y0 = self.page_origin()
        x1, y1 = max(0.0, x0), max(0.0, y0)
        x2, y2 = min(p.width, x0 + w / s), min(p.height, y0 + h / s)
        region = round(x1), round(y1), max(1, round(x2 - x1)), max(1, round(y2 - y1))
        return None if region == (0, 0, p.width, p.height) else region     # (x0 can be a hair over 0 when it's 0)

    def _request(self):
        """Ask for the picture of what's in view."""
        p = self.page
        if p is None or min(self.room) < 20:
            return
        if not p.service and not p.image:
            self._error("The library's list has no picture for this page.", None)
            return
        if not p.service:
            if self.plain_pic and self.plain_pic[0] is p:
                self._draw_plain()
                return
            job = Job("view", page=p, region=None, width=None, room=self.room)
        elif not (p.width and p.height):
            job = Job("view", page=p, region=None, width=None, room=self.room)
        else:
            region = self._region()
            rw = region[2] if region else p.width
            width = max(1, min(rw, round(rw * self.page_scale())))
            if self.shown == (p, region, width):
                return
            job = Job("view", page=p, region=region, width=width, room=self.room)
        self.view_job = job
        self.loader.want("view", job)
        self._loading("Loading the page…", delay=300)

    def _got_view(self, job: Job, ok: bool, value):
        if not ok:
            self._error(value, self._request)
            return
        p = job.page
        size, pic = value
        assumed = (p.width, p.height)
        p.width, p.height = size
        if not p.service:
            self.plain_pic = (p, pic)
            self._draw_plain()
            self.cut.page_shown()
            self._ahead()
            return
        if job.region is not None and assumed != tuple(size):
            self._request()                         # cut out by a size the manifest had wrong
            return
        if job.region is None:                      # the whole page (its size may have been unknown)
            self._clamp()
            if self._region() is not None or iiif.fit_width(*size, *self.room) != job.width:
                self._request()                     # the window changed meanwhile: ask again
                return
        self._draw(pic, job.region)
        self.shown = (p, job.region, job.width)
        if job.region is None and Image is not None:
            self.fit_pic = (p, pic)
        if job.region is None:
            self.cut.page_shown()
        self._ahead()

    def _draw(self, pic, region):
        """Draw a picture of the region (None: the whole page) where it belongs in the view."""
        p, s = self.page, self.page_scale()
        x0, y0 = self.page_origin()
        rx, ry, rw, rh = region or (0, 0, p.width, p.height)
        size = (max(1, round(rw * s)), max(1, round(rh * s)))
        try:
            if Image is not None:
                if abs(pic.size[0] - size[0]) > 1 or abs(pic.size[1] - size[1]) > 1:
                    pic = pic.resize(size, Image.Resampling.LANCZOS)
                photo = ImageTk.PhotoImage(pic, master=self.top)
            else:
                photo = tk.PhotoImage(master=self.top, data=base64.b64encode(pic).decode("ascii"))
        except (tk.TclError, OSError, ValueError) as e:
            self._error(f"The picture can't be shown ({e}).", self._request)
            return
        self.canvas.delete("pic", "under")
        self._hide_msg()
        self.canvas.create_image((rx - x0) * s, (ry - y0) * s, image=photo, anchor="nw", tags=("pic",))
        self.photo, self.under_photo = photo, None
        self._loaded()
        self.cut.redraw()

    def _draw_plain(self):
        """A page without an image server: cut out and sized here from the whole picture."""
        p, pic = self.plain_pic
        region = self._region()
        part = pic if region is None else pic.crop((region[0], region[1], region[0] + region[2],
                                                    region[1] + region[3]))
        self._draw(part, region)
        self.shown = (p, region, None)

    def _under(self):
        """While a sharper picture comes: the whole page's picture, enlarged, under the view."""
        p = self.page
        if Image is None or not self.fit_pic or self.fit_pic[0] is not p:
            return
        pic = self.fit_pic[1]
        s = self.page_scale()
        x0, y0 = self.page_origin()
        region = self._region() or (0, 0, p.width, p.height)
        kx, ky = pic.size[0] / p.width, pic.size[1] / p.height     # (its height was rounded)
        box = (min(region[0] * kx, pic.size[0] - 1), min(region[1] * ky, pic.size[1] - 1),
               min((region[0] + region[2]) * kx, pic.size[0]), min((region[1] + region[3]) * ky, pic.size[1]))
        size = (max(1, round(region[2] * s)), max(1, round(region[3] * s)))
        part = pic.resize(size, Image.Resampling.BILINEAR, box=box)
        self.under_photo = ImageTk.PhotoImage(part, master=self.top)
        self.canvas.delete("under")
        self.canvas.create_image((region[0] - x0) * s, (region[1] - y0) * s, image=self.under_photo,
                                 anchor="nw", tags=("under",))
        self.canvas.tag_lower("under")

    def _ahead(self):
        """Fetch the next page while this one is looked at."""
        if self.manifest is None or self.page_i + 1 >= len(self.manifest.pages):
            return
        nxt = self.manifest.pages[self.page_i + 1]
        if nxt.service:
            self.loader.want("ahead", Job("ahead", page=nxt, region=None, width=None, room=self.room))

    def _view_changed(self, now: bool = False):
        """The zoom or the place in view changed: the old picture moves or goes, the page
        enlarged stands in, and a sharp picture is asked for once it stops changing."""
        if self.page is None or not self.page.width:
            return
        self._clamp()
        if self.plain_pic and self.plain_pic[0] is self.page:
            self._draw_plain()
            self._show_zoom()
            return
        self.canvas.delete("pic")
        self.photo = None
        self.shown = None
        self._under()
        self.cut.redraw()
        self._show_zoom()
        if self._after_view:
            self.top.after_cancel(self._after_view)
        self._after_view = self.top.after(0 if now else 200, self._request)

    def _fit_nav(self):
        """In a narrow window the row under the picture says less: which page it is, then what its buttons do."""
        nav = self.nav
        for less in range(4):
            self.start_btn.config(text="Start" if less else "Start of the text")
            self.page_box.config(width=(16, 10, 7, 5)[less])
            self.cut.button.config(text="Cut out" if less < 3 else "Cut")
            self.reading.button.config(text="Read it" if less < 3 else "Read")
            self.zoom_lbl.config(width=0 if less > 1 else 5)
            if (sum(room_taken(w) for w in nav.pack_slaves() if w is not self.page_lbl)
                    <= nav.winfo_width() - 2 * int(str(nav.cget("padx")))):
                break
        self.page_lbl.fit()

    def _show_zoom(self):
        self.zoom_lbl.config(text="" if self.zoom == 1.0 else f"{self.zoom * 100:.0f}%")

    def zoom_by(self, factor: float, at: tuple[int, int] | None = None):
        """Zoom in or out by this factor. The point `at` (where the mouse is, or else the middle) stays where
        it was."""
        p = self.page
        if p is None or not p.width or min(self.room) < 20:
            return
        z = min(max(self.zoom * factor, 1.0), self._max_zoom())
        if abs(z - self.zoom) < 1e-6:
            return
        w, h = self.room
        mx, my = at or (w / 2, h / 2)
        s0 = self.page_scale()
        x0, y0 = self.page_origin()
        px, py = x0 + mx / s0, y0 + my / s0             # the point under the mouse stays there
        self.zoom = z
        s = self.page_scale()
        self.cx = (px - mx / s + w / s / 2) / p.width
        self.cy = (py - my / s + h / s / 2) / p.height
        self._view_changed()

    # ------------------------------------------------------------ the mouse
    def _press(self, e):
        self.canvas.focus_set()                 # the arrow keys turn pages after a click
        self._drag = None if self.cut.press(e) else (e.x, e.y)

    def _motion(self, e):
        if self.cut.motion(e):
            return
        if not self._drag or self.page is None or not self.page.width or self.zoom == 1.0:
            return
        dx, dy = e.x - self._drag[0], e.y - self._drag[1]
        self._drag = (e.x, e.y)
        p, s = self.page, self.page_scale()
        cx, cy = self.cx, self.cy
        self.cx -= dx / s / p.width
        self.cy -= dy / s / p.height
        self._clamp()
        for tag in ("pic", "under"):
            self.canvas.move(tag, round((cx - self.cx) * s * p.width), round((cy - self.cy) * s * p.height))
        self.cut.redraw()

    def _release(self, e):
        if self.cut.release(e):
            return
        if self._drag and self.zoom != 1.0:
            self._drag = None
            self._view_changed(now=True)
        self._drag = None

    def _double(self, e):
        if self.cut.press(e):                   # cutting out: the second click starts a box, as the first did
            self._drag = None
            return
        if self.zoom > 1.0:
            self.fit()
        else:
            self.zoom_by(2.5, (e.x, e.y))

    def _resized(self, e):
        room = (e.width, e.height)
        if room == self.room:
            return
        first = min(self.room) < 20
        self.room = room
        if self.page is None:
            self._center_msg()
        elif first or not self.page.width:
            self._request()
        else:
            self._view_changed()

    # ------------------------------------------------------------ messages
    def _clear(self, text: str = ""):
        self._hide_msg()
        self.canvas.delete("all")
        self.photo = self.under_photo = None
        if text:
            self._message(text)

    def _hide_msg(self):
        self.canvas.delete("msg")
        if self._msg_box is not None:
            self._msg_box.destroy()
            self._msg_box = None

    def _message(self, text: str, retry=None):
        self._hide_msg()
        box = self._msg_box = tk.Frame(self.canvas, bg=PAPER)
        tk.Label(box, text=text, bg=PAPER, fg=TEXT_DIM, font=F_UI, justify="center",
                 wraplength=max(240, self.room[0] - int(60 * self.s))).pack()
        if retry is not None:
            FlatButton(box, "Try again", retry, kind="ghost", font=F_SMALL).pack(pady=(10, 0))
        self.canvas.create_window(0, 0, window=box, tags=("msg",))
        self._center_msg()

    def _center_msg(self):
        w, h = self.room
        self.canvas.coords("msg", w / 2, h / 2)

    def _loading(self, text: str, delay: int = 0):
        """Say it's loading, unless it comes within `delay` ms."""
        self._loaded()
        if delay:
            self._after_msg = self.top.after(delay, lambda: self._message(text))
        else:
            self._message(text)

    def _loaded(self):
        if self._after_msg:
            self.top.after_cancel(self._after_msg)
            self._after_msg = None
        self._hide_msg()

    def _error(self, text: str, retry):
        self._loaded()
        if text.startswith("Can't reach"):
            text += ".\nPages you've seen before open without the network."
        self._message(text, retry)

    def _open_link(self, url):
        if url and url.startswith(("http://", "https://")):
            webbrowser.open(url)

    # ------------------------------------------------------------ downloads coming in
    def _poll(self):
        if not self.top.winfo_exists():
            return
        try:
            while True:
                job, ok, value = self.loader.results.get_nowait()
                if job.kind == "cut":
                    self.cut.saved(job, ok, value)
                    continue
                if job is not self.view_job:
                    continue                    # fetched ahead, or no longer wanted (it's kept)
                self.view_job = None
                if job.kind == "manifest":
                    self._got_manifest(job, ok, value)
                elif job.page is self.page:
                    self._got_view(job, ok, value)
        except queue.Empty:
            pass
        self._poll_job = self.top.after(50, self._poll)

    def close(self):
        """Close the window, stop its downloads, and remember where it was."""
        self.loader.stop()
        self.cut.close()
        self.reading.close()
        for job in (getattr(self, "_poll_job", None), getattr(self, "_after_view", None),
                    getattr(self, "_after_msg", None)):      # (see dialogs.bring_forward)
            if job:
                self.top.after_cancel(job)
        try:
            self.app.store.set_setting("manuscript_window", self.top.geometry())
        except Exception:  # noqa: BLE001  (closing anyway)
            pass
        if getattr(self.app, "manuscript_window", None) is self:
            self.app.manuscript_window = None
        self.top.destroy()
