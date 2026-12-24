"""The Library page's Cutouts tab: the parts of manuscript pages you've cut out in the manuscript window
(texts/cutouts.py), in the categories and the order you put them, with a search and filters, and the one chosen in
full at the right, where you can say what it reads, open it in its manuscript, and put it on cards.

The list is dragged, sorted and folded like the list of texts and of quotes: what they share is in library_shelf.py.
Each row has the cutout's picture, small."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from scriptorium.lang.languages import LANG_NAMES, sort_key
from scriptorium.manuscripts import iiif
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.texts.cutouts import Cutout, narrow
from scriptorium.texts.shelf import natural_key
from scriptorium.ui.card_pictures import CardChooser
from scriptorium.ui.graph.send import add_send
from scriptorium.ui.library_categories import CategoryButtons
from scriptorium.ui.library_quotes import WHENS, saved_on, since
from scriptorium.ui.library_shelf import ShelfList, panel_width
from scriptorium.ui.pictures import pictures_of
from scriptorium.ui.platform import CTRL
from scriptorium.ui.theme import (ACCENT_HI, BG, F_SMALL, F_SMALL_BOLD, F_UI, MUTED, SURFACE, TEXT, TEXT_DIM, Chip,
                                  FitLabel, FlatButton, Flow, entry, placeholder, typed, ui_semibold, wrap_inside)

if TYPE_CHECKING:
    from scriptorium.ui.library_page import LibraryPage

THUMB = (96, 30)                # a cutout's picture in its row, at most
PICTURE_HEIGHT = 300            # and in the panel
ANY_MS, ANY_TEXT = "Any manuscript", "Any text"
NOT_READ = "—"                  # in the list, for a cutout you haven't said what it reads


class CutoutList(ShelfList):
    """The cutouts: each one's picture, what it says, its manuscript and page, and when it was saved. (Its text is
    in the panel, and the Text filter.)"""
    COLUMNS = (("label", "What it says", 130, True, False), ("from", "From", 190, False, False),
               ("saved", "Saved", 84, False, False))
    NAME, SUMMARY, FROM_A = "label", "from", ("label", "from")
    ONE, MANY, EXAMPLES = "cutout", "cutouts", "Letters, Ligatures, Abbreviations"
    KEPT, EMPTY = "stay saved", "empty: drag cutouts here"

    def __init__(self, page: CutoutsTab, wrap: tk.Frame):
        super().__init__(page, wrap, page.app.cutouts)
        ttk.Style().configure("Cutouts.Treeview", indent=self.indent, rowheight=int((THUMB[1] + 8) * self.s))
        self.tree.configure(style="Cutouts.Treeview", show="tree headings")

    @property
    def items(self) -> dict:
        """The cutouts the search and the filters leave, by their names on the Shelf."""
        return self.page.shown

    @property
    def narrowed(self) -> bool:
        """Whether there's a search or a filter on."""
        return self.page.narrowed()

    def row(self, item: str, indent: int | None = None) -> tuple:
        """A cutout's row."""
        c = self.items[item]
        return self.spaces(item, indent) + (c.label or NOT_READ), c.source, saved_on(c)

    def sort_value(self, item: str):
        """What a cutout is sorted by, for the column in `sort`. Pages are in their manuscript's order."""
        c = self.items[item]
        return {"label": sort_key(c.label or "\uffff"), "from": (sort_key(c.ms), natural_key(c.page)),
                "saved": c.created}[self.sort]

    def _arrow_column(self, on: bool, depth: int):
        """The first column is always there, for the pictures, and wider with categories for their fold arrows."""
        super()._arrow_column(on, depth)
        self.tree.configure(show="tree headings")
        width = (self._arrows_w if on else 0) + int((THUMB[0] + 36) * self.s)     # (after the fold arrow's room)
        self.tree.column("#0", width=width, minwidth=width)

    def fill(self):
        """Fill the list again, each cutout with its picture."""
        super().fill()
        pics, room = pictures_of(self.app), (int(THUMB[0] * self.s), int(THUMB[1] * self.s))
        for item, c in self.items.items():
            if self.tree.exists(item):
                self.tree.item(item, image=pics.get(c.id, room, self.s) or "")

    def open(self):
        """Open the chosen cutout in its manuscript."""
        self.page.open_in_manuscript()

    def add_to_menu(self, m, item: str):
        """Open in manuscript, Compare with the text…, Make a card… and Add to a card…, at the top of a cutout's menu."""
        m.add_command(label="Open in manuscript", command=self.page.open_in_manuscript)
        m.add_command(label="Compare with the text…", command=self.page.compare)
        m.add_command(label="Make a card…", command=self.page.make_card)
        m.add_command(label="Add to a card…", command=self.page.add_to_card)
        add_send(m, self.page.app, lambda: NODES["cutout"].of(self.page.app.cutouts.get(item)), self.tree)

    def add_to_menu_end(self, m, item: str):
        """Remove cutout…, at the bottom of a cutout's menu."""
        m.add_command(label="Remove cutout…", command=self.page.remove)


class CutoutDetails:
    """The panel beside the list: the cutout chosen, large, with what it says (which can be changed here), where
    it's from, the library's credit, and what can be done with it; or what's in a category."""

    def __init__(self, page: CutoutsTab, parent: tk.Frame):
        self.page, self.app = page, page.app
        self.cutout: Cutout | None = None
        s = self.s = page.s
        d = self.detail = tk.Frame(parent, bg=SURFACE, width=int(440 * s), padx=int(18 * s), pady=int(14 * s))
        d.grid(row=3, column=1, sticky="ns", padx=(int(14 * s), 0))
        d.grid_propagate(False)
        d.columnconfigure(0, weight=1)
        d.rowconfigure(0, weight=1)
        # what can be done with it stays at the bottom, whatever the rest leaves room for
        bottom, d = d, tk.Frame(d, bg=SURFACE)
        d.grid(row=0, column=0, sticky="nsew")
        d.columnconfigure(0, weight=1)

        def label(row, **kw):
            lbl = tk.Label(d, bg=SURFACE, anchor="w", justify="left", wraplength=int(400 * s), **kw)
            lbl.grid(row=row, column=0, sticky="ew")
            return lbl

        self.title = label(0, fg=TEXT, font=ui_semibold(13))
        self.place = label(1, fg=ACCENT_HI, font=F_SMALL_BOLD)
        self.about = label(2, fg=TEXT_DIM, font=F_SMALL)
        self.pic = tk.Label(d, bg=SURFACE, anchor="w", cursor="hand2")
        self.pic.grid(row=3, column=0, sticky="w", pady=(int(12 * s), int(10 * s)))
        self.pic.bind("<Double-Button-1>", lambda e: page.open_in_manuscript())
        say = self.say_row = tk.Frame(d, bg=SURFACE)
        say.grid(row=4, column=0, sticky="ew")
        say.columnconfigure(1, weight=1)
        tk.Label(say, text="It says", bg=SURFACE, fg=MUTED, font=F_SMALL).grid(row=0, column=0, padx=(0, 8))
        self.say = entry(say)
        self.say.grid(row=0, column=1, sticky="ew", ipady=4, ipadx=4)
        placeholder(self.say, "What it reads, as you read it")
        self.say.bind("<Return>", lambda e: self.save_label())
        self.say.bind("<FocusOut>", lambda e: self.save_label(), add="+")
        self.credit = label(5, fg=MUTED, font=F_SMALL)
        self.credit.grid_configure(pady=(int(10 * s), 0))
        self.licence = label(6, fg=MUTED, font=F_SMALL)
        self.licence.bind("<ButtonRelease-1>", lambda e: self._open_licence())
        btns = self.buttons = Flow(bottom)
        small = {"font": F_SMALL, "padx": int(10 * s), "pady": int(5 * s)}
        btns.show(FlatButton(btns, "Open in manuscript", page.open_in_manuscript, kind="primary", **small),
                  FlatButton(btns, "Compare with the text…", page.compare, **small),
                  FlatButton(btns, "Make a card…", page.make_card, **small),
                  FlatButton(btns, "Add to a card…", page.add_to_card, **small),
                  FlatButton(btns, "Remove", page.remove, kind="ghost", **small))
        self.cat_btns = CategoryButtons(bottom, page)
        self._parts = (self.pic, self.say_row, self.credit, self.licence)
        parent.bind("<Configure>", self._fit, add="+")

    def _fit(self, e):
        """Be narrower in a narrow window, to leave room for the list."""
        width = panel_width(e.width, self.s)
        if width != int(self.detail.cget("width")):
            self.detail.config(width=width)
            for lbl in (self.title, self.place, self.about, self.credit, self.licence):
                lbl.config(wraplength=width - int(40 * self.s))
            if self.cutout is not None:
                self._picture()

    def _lay_out(self, *shown):
        """Show these of the parts that come and go."""
        for w in (self.buttons, self.cat_btns):
            w.grid_remove()
            if w in shown:
                w.grid(row=1, column=0, sticky="ew", pady=(int(12 * self.s), 0))
        for w in self._parts:
            w.grid() if self.cutout is not None else w.grid_remove()

    def _picture(self):
        width = int(self.detail.cget("width")) - 2 * int(self.detail.cget("padx"))
        photo = pictures_of(self.app).get(self.cutout.id, (max(80, width), int(PICTURE_HEIGHT * self.s)),
                                          2 * self.s)
        self.pic.config(image=photo or "", text="" if photo else "(This picture can't be shown here.)", fg=MUTED,
                        font=F_UI)
        self.pic.image = photo

    def show(self, item: str | None):
        """Show a cutout, or a category, or with None, nothing."""
        self.save_label()
        self.page.selected = item
        rows = self.page.list
        c = self.cutout = self.page.shown.get(item)
        if c is not None:
            self.title.config(text=c.label or "What does it say?", fg=TEXT if c.label else MUTED)
            self.place.config(text=c.source)
            cid = self.app.cutouts.category_of().get(item)
            n = len(self.app.store.cards_showing(c.id))
            bits = [c.text_name + (f": the page starts at {c.place}" if c.place else ""), f"Saved {saved_on(c)}"]
            if cid:
                bits.append(f"in {rows.cat_name(cid)}")
            if n:
                bits.append(f"on {n} card{'s' if n != 1 else ''}")
            self.about.config(text=" · ".join(bits))
            self._picture()
            self.say.delete(0, "end")
            if c.label:
                self.say.insert(0, c.label)
                self.say._ph = False
                self.say.config(fg=TEXT)
            else:
                self.say.event_generate("<FocusOut>")           # the grey hint
            self.credit.config(text=c.credit or "The library doesn't say how its pictures should be credited.")
            link = c.rights.startswith(("http://", "https://"))
            self.licence.config(text=f"Licence: {iiif.licence_name(c.rights)}" if c.rights else "No licence given",
                                fg=ACCENT_HI if link else MUTED, cursor="hand2" if link else "")
            self._lay_out(self.buttons)
        elif rows.cat_id(item) is not None:
            summary = rows.summary_of(item) if rows.cat_id(item) else rows.cat_summary(rows.tree.get_children(item))
            self.title.config(text=rows.tree.set(item, rows.NAME).strip(), fg=TEXT)
            self.place.config(text=f"CATEGORY · {summary.upper()}")
            self.about.config(text="Drag a cutout onto a category to put it there, or right-click a cutout. Drag a "
                                   "category onto another to put it inside. Click a category to fold it; "
                                   "right-click it to rename, move or delete it.")
            self._lay_out(*(self.cat_btns,) if rows.cat_id(item) else ())
        else:
            for lbl in (self.title, self.place, self.about):
                lbl.config(text="")
            self._lay_out()

    def save_label(self):
        """Keep what's typed as what the cutout shown says, if it's changed."""
        c = self.cutout
        if c is None or not self.say.winfo_exists():
            return
        said = typed(self.say)
        if said != c.label:
            self.app.cutouts.set_label(c.id, said)
            self.page.label_changed(c.item)

    def _open_licence(self):
        import webbrowser
        if self.cutout is not None and self.cutout.rights.startswith(("http://", "https://")):
            webbrowser.open(self.cutout.rights)


class CutoutsTab:
    """Everything on the tab: the search and filters, the list (`list`, a CutoutList) and the cutout chosen
    (`details`, a CutoutDetails). `shown` has the cutouts that pass the filters, by their names on the Shelf."""

    def __init__(self, page: LibraryPage, parent: tk.Frame):
        self.library, self.mgr, self.app = page, page.mgr, page.app
        s = self.s = page.s
        self.selected: str | None = None
        self.shown: dict[str, Cutout] = {}
        self.lang, self.ms, self.urn = "all", "", ""
        self._texts: list[str] = [""]                   # the urn of each choice of the Text filter
        self._search_job = None
        f = self.frame = tk.Frame(parent, bg=BG)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(3, weight=1)

        bar = tk.Frame(f, bg=BG)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.sub = FitLabel(bar, bg=BG, fg=MUTED, font=F_UI)
        self.sub.pack(side="left")
        self.lang_bar = tk.Frame(bar, bg=BG)            # shown when there are cutouts from both languages' texts
        self.lang_chips = {}
        for key, name in (("all", "All"), *LANG_NAMES.items()):
            c = Chip(self.lang_bar, name, lambda k=key: self.set_lang(k), BG, font=F_SMALL_BOLD, padx=int(10 * s),
                     pady=int(3 * s))
            c.pack(side="left", padx=(0, 2))
            self.lang_chips[key] = c
        FlatButton(bar, "New category…", lambda: self.list.categories.new_category(), kind="ghost").pack(side="right")
        self.order_btn = FlatButton(bar, "Back to your order", lambda: self.list.your_order(), kind="ghost")
        hint = tk.Label(f, bg=BG, fg=MUTED, font=F_SMALL, anchor="w", justify="left", text=(
            "To cut out part of a manuscript page, open a text, click Manuscript at the top of the reader, then Cut "
            "out, and drag over what you want to keep. Put cutouts and categories in any order by dragging, as with "
            "quotes. Double-click a cutout to see it on its page; at the right, say what it reads and put it on "
            "cards."))
        hint.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 8))
        hint.bind("<Configure>", lambda e: hint.config(wraplength=max(200, e.width - 4)))
        self._build_filters()

        wrap = tk.Frame(f, bg=BG)
        wrap.grid(row=3, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.list = CutoutList(self, wrap)
        self.empty = tk.Frame(wrap, bg=SURFACE, padx=int(24 * s), pady=int(20 * s))
        self.empty_title = tk.Label(self.empty, bg=SURFACE, fg=TEXT, font=ui_semibold(12))
        self.empty_title.pack(anchor="w")
        self.empty_lbl = tk.Label(self.empty, bg=SURFACE, fg=TEXT_DIM, font=F_UI, justify="left",
                                  wraplength=int(420 * s))
        wrap_inside(self.empty_lbl, wrap, int(420 * s), int(70 * s))
        self.empty_lbl.pack(anchor="w", pady=(4, 0))
        self.details = CutoutDetails(self, f)

    def _build_filters(self):
        s = self.s
        bar = self.filters = tk.Frame(self.frame, bg=BG)
        bar.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, int(10 * s)))
        self.search = entry(bar, width=24)
        self.search.grid(row=0, column=0, sticky="ew", ipady=5, ipadx=6)
        placeholder(self.search, f"Search  ({CTRL}+F)")
        self.search.bind("<KeyRelease>", self._search_changed)
        self.search.bind("<Escape>", lambda e: (self.search.delete(0, "end"), self.refresh()))

        def choice(column, width, values, chosen):
            box = ttk.Combobox(bar, state="readonly", width=width, font=F_SMALL, values=values)
            box.set(values[0])
            box.grid(row=0, column=column, sticky="ew", padx=(int(8 * s), 0))
            box.bind("<<ComboboxSelected>>", lambda e: (box.selection_clear(), chosen(box.current())))
            return box

        self.ms_box = choice(1, 20, [ANY_MS], self._ms_chosen)
        self.text_box = choice(2, 17, [ANY_TEXT], self._text_chosen)
        self.when_box = choice(3, 14, list(WHENS), lambda i: self.refresh())
        self.clear_btn = FlatButton(bar, "Clear", self.clear_filters, kind="ghost", font=F_SMALL, pady=4)
        self.clear_btn.grid(row=0, column=4, padx=(int(6 * s), 0))
        self.clear_btn.grid_remove()
        for column, weight in ((0, 3), (1, 2), (2, 2), (3, 1)):
            bar.columnconfigure(column, weight=weight)

    # ------------------------------------------------------------ search and filters
    def search_text(self) -> str:
        """What's typed in the search box."""
        return typed(self.search)

    def focus_search(self):
        """Put the cursor in the search box (Ctrl+F)."""
        self.search.focus_set()

    def _search_changed(self, _=None):
        if self._search_job:
            self.frame.after_cancel(self._search_job)
        self._search_job = self.frame.after(150, self.refresh)

    def narrowed(self) -> bool:
        """Whether there's a search, or a filter that leaves anything out."""
        return bool(self.search_text() or self.lang != "all" or self.ms or self.urn or self.when_box.current() > 0)

    def set_lang(self, lang: str):
        """Show the cutouts from one language's texts, or "all"."""
        self.lang = lang
        self.refresh()

    def _ms_chosen(self, i: int):
        self.ms = self.ms_box.cget("values")[i] if i > 0 else ""
        self.refresh()

    def _text_chosen(self, i: int):
        self.urn = self._texts[i] if i > 0 else ""
        self.refresh()

    def clear_filters(self):
        """Empty the search box, and put every filter back to showing everything."""
        if self.search_text():
            self.search.delete(0, "end")
            self.search.event_generate("<FocusOut>")        # the hint comes back
        self.lang, self.ms, self.urn = "all", "", ""
        self.when_box.current(0)
        self.list.tree.focus_set()
        self.refresh()

    def _choices(self, cutouts: list[Cutout]):
        """The manuscripts and texts there are to choose from: those of the language picked, and the texts of the
        manuscript picked."""
        cutouts = [c for c in cutouts if self.lang in ("all", c.lang)]
        mss = sorted({c.ms for c in cutouts}, key=sort_key)
        if self.ms not in mss:
            self.ms = ""
        texts = {c.urn: c.text_name for c in cutouts if self.ms in ("", c.ms)}
        if self.urn not in texts:
            self.urn = ""
        self._texts = ["", *sorted(texts, key=lambda u: sort_key(texts[u]))]
        self.ms_box.config(values=[ANY_MS, *mss])
        self.ms_box.set(self.ms or ANY_MS)
        self.text_box.config(values=[ANY_TEXT, *(texts[u] for u in self._texts[1:])])
        self.text_box.set(texts.get(self.urn, ANY_TEXT))

    def mine(self) -> list[Cutout]:
        """Every cutout from the texts of the languages you study."""
        langs = self.app.store.languages()
        return [c for c in self.app.cutouts.all() if c.lang in langs]

    def refresh(self):
        """Show the cutouts that the search and the filters leave."""
        self._search_job = None
        cutouts = self.mine()
        have = {c.lang for c in cutouts}
        if self.lang not in have or len(have) < 2:
            self.lang = "all"
        if len(have) > 1:
            self.lang_bar.pack(side="left", padx=(16, 0))
        else:
            self.lang_bar.pack_forget()
        for k, c in self.lang_chips.items():
            c.set(k == self.lang)
        self._choices(cutouts)
        left = narrow(cutouts, self.search_text(), self.lang, self.ms, self.urn, since(WHENS[self.when_box.get()]))
        self.shown = {c.item: c for c in left}
        n, mss = len(cutouts), len({c.ms for c in cutouts})
        if self.narrowed():
            self.sub.say(f"{len(left)} of {n} cutout{'s' if n != 1 else ''}", f"{len(left)} of {n}")
            self.clear_btn.grid()
        else:
            said = f"{n} cutout{'s' if n != 1 else ''}" if n else "No cutouts yet"
            self.sub.say(*(f"{said} from {mss} manuscript{'s' if mss != 1 else ''}",) if n else (), said)
            self.clear_btn.grid_remove()
        if left or not n and self.app.cutouts.categories():     # (an empty category can be filled later)
            self.empty.place_forget()
        else:
            self.empty_title.config(text="No cutouts match." if n else "No cutouts yet.")
            self.empty_lbl.config(text="Clear takes away the search and the filters." if n else
                                  "Open a text from the Texts tab, click Manuscript at the top of the reader, then "
                                  "Cut out, and drag over the part of the page you want to keep.")
            self.empty.place(relx=0.5, rely=0.3, anchor="n")
        self.list.fill()

    def label_changed(self, item: str):
        """What a cutout says was changed in the panel: its row and the panel show it."""
        self.refresh()

    # ------------------------------------------------------------ actions
    def chosen(self) -> Cutout | None:
        """The cutout that's chosen in the list, or None if it's a category or nothing."""
        return self.shown.get(self.selected)

    def open_in_manuscript(self):
        """Show the chosen cutout on its page, in the manuscript window. A category is folded or unfolded
        instead."""
        cut = self.chosen()
        if cut is None:
            if self.list.cat_id(self.selected) is not None and self.list.tree.exists(self.selected):
                self.list.fold(self.selected, self.list.tree.item(self.selected, "open"))
            return
        from scriptorium.ui.manuscript_window import ManuscriptWindow
        ManuscriptWindow.show_cutout(self.app, cut, near=self.mgr.top)

    def compare(self):
        """Open the chosen cutout with room to type what it says, and compare that with the printed text."""
        cut = self.chosen()
        if cut is not None:
            from scriptorium.ui.reading_panel import CutoutReading
            self.details.save_label()
            CutoutReading.show(self.app, self.app.cutouts.by_id(cut.id), self.library.cutouts_changed, near=self.mgr.top)

    def make_card(self):
        """Make a card of the chosen cutout: its picture on the front, what it says on the back."""
        cut = self.chosen()
        if cut is not None:
            self.details.save_label()
            cut = self.app.cutouts.by_id(cut.id)
            self.app.open_card_dialog(pictures={"front": cut.id}, back=cut.label, from_cutout=True)

    def add_to_card(self):
        """Put the chosen cutout on a side of a card you have."""
        cut = self.chosen()
        if cut is not None:
            CardChooser(self.app, self.mgr.top, cut.id, lambda card_id: self.refresh())

    def remove(self):
        """Delete the chosen cutout, after asking. Cards that show it lose the picture; one with nothing else on
        that side would be left blank there, so it goes too (that's said first)."""
        cut = self.chosen()
        if cut is None:
            return
        store = self.app.store
        cards = store.cards_showing(cut.id)
        blank = []
        for card_id in cards:
            card, pics, imgs = store.get(card_id), store.card_pictures(card_id), store.card_images(card_id)
            if card is not None and any(pics.get(side) == cut.id and not getattr(card, side).strip()
                                        and side not in imgs for side in ("front", "back")):
                blank.append(card_id)
        what = f"Remove this cutout of {cut.source}? It can't be brought back, except by cutting it out again."
        if blank:
            others = len(cards) - len(blank)
            what += (f"\n\nIt's on {len(cards)} card{'s' if len(cards) != 1 else ''}. {len(blank)} of them "
                     f"{'has' if len(blank) == 1 else 'have'} nothing but this picture on a side, so "
                     f"{'it' if len(blank) == 1 else 'they'} will be deleted too, with "
                     f"{'its' if len(blank) == 1 else 'their'} review history"
                     + (f"; the other {others} keep{'s' if others == 1 else ''} the rest." if others else "."))
        elif cards:
            what += (f"\n\nIt's on {len(cards)} card{'s' if len(cards) != 1 else ''}, which keep"
                     f"{'s' if len(cards) == 1 else ''} {'its' if len(cards) == 1 else 'their'} text and images.")
        if not messagebox.askyesno("Remove cutout", what, icon="warning" if blank else "question",
                                   parent=self.mgr.top):
            return
        self.app.cutouts.remove(cut.item)
        pictures_of(self.app).forget(cut.id)
        if blank:
            store.delete(blank)
        self.selected = None
        self.details.cutout = None
        self.app.changed()
        self.library.cutouts_changed()
