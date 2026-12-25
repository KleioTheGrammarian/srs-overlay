"""Colours, fonts and small shared widgets."""
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from scriptorium.core import look
from scriptorium.core.look import pick
from scriptorium.ui.platform import LINUX, MAC

# each colour in the dark theme, and in the light one (core/look.py). A window that needs one of its own takes it
# with pick() too, and tests/test_look.py checks that text can be read on what's behind it in both
BG = pick("#1C1D22", "#FAF9F6")
SIDEBAR = pick("#16171B", "#EDEAE2")
SURFACE = pick("#25262C", "#F0EEE8")
SURFACE_HI = pick("#30313A", "#E2DFD6")
HOVER = pick("#3B3C47", "#D6D2C6")          # a button on SURFACE_HI, with the mouse over it
LINE = pick("#383944", "#D3CFC4")
TEXT = pick("#ECEDF1", "#1F2024")
TEXT_DIM = pick("#C4C6CF", "#43454D")
MUTED = pick("#8E909C", "#62646E")
OFF_FG = pick("#6B6D78", "#8C8E97")         # rows of cards and decks that are turned off
WARN = pick("#EE7D45", "#B04A0C")           # something wrong, or not done
GOOD = pick("#8CC152", "#3C7612")           # something right, or done
GOLD = pick("#E9CF8C", "#7A5C00")           # translations
ACCENT = pick("#7C5CFF", "#6A48E8")
ACCENT_HI = pick("#9277FF", "#5A38D6")
SELECT_BG = pick("#3B3357", "#E4DDFF")      # behind the word chosen
ON_ACCENT = "#FFFFFF"                       # text on ACCENT
ON_COLOR = pick("#15161A", "#FFFFFF")       # text on a rating's colour

# 1 (red) ... 10 (green)
RATING_COLORS = {
    1: pick("#E5484D", "#C0262B"), 2: pick("#E9634A", "#BE3F1C"), 3: pick("#EE7D45", "#B04A0C"),
    4: pick("#F2A33C", "#985400"), 5: pick("#E9B93A", "#846000"), 6: pick("#CFC43E", "#6C6800"),
    7: pick("#A3C74A", "#4E6E00"), 8: pick("#74BF58", "#36741D"), 9: pick("#4CB567", "#1E783A"),
    10: pick("#30A46C", "#0D7350"),
}

# The app's font: Segoe UI on Windows, where its semibold is a family of its own; on a Mac Helvetica Neue, and
# on Linux Noto Sans (or what the desktop puts in its place, where it hasn't it), as bold (Tk knows only normal
# and bold). The sizes are points: a Mac's Tk is set to Windows' 96 pixels an inch (mac.prepare()), and Linux's
# to the desktop's (linux.prepare()), so they come out the same size.
UI_FAMILY = "Helvetica Neue" if MAC else "Noto Sans" if LINUX else "Segoe UI"
SEMIBOLD = (UI_FAMILY, "bold") if MAC or LINUX else ("Segoe UI Semibold",)
MONO_FAMILY = "Menlo" if MAC else "DejaVu Sans Mono" if LINUX else "Consolas"


def ui_font(size: int, *style: str) -> tuple:
    """The app's font at this size, in points, with any of Tk's styles ("italic", "underline")."""
    return (UI_FAMILY, size, *style)


def ui_semibold(size: int, *style: str) -> tuple:
    """The app's semibold font (bold on a Mac) at this size, in points, with any of Tk's styles."""
    return (SEMIBOLD[0], size, *SEMIBOLD[1:], *style)


F_UI = ui_font(10)
F_SMALL = ui_font(9)
F_SMALL_BOLD = ui_semibold(9)
F_LABEL = ui_semibold(10)
F_TITLE = ui_semibold(17)
F_CARD = ui_semibold(15)
F_BACK = ui_font(13)
F_CHIP = ui_semibold(11)


def hex_rgb(h: str) -> tuple[int, int, int]:
    """"#1C1D22" as (28, 29, 34)."""
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


RING = 2                        # how thick the line is round what has the keyboard, in pixels
PRESS_KEYS = ("<space>", "<Return>", "<KP_Enter>")


def click(w: tk.Misc) -> None:
    """Click something, as the mouse does in the middle of it."""
    at = {"x": w.winfo_width() // 2, "y": w.winfo_height() // 2}
    for event in ("<ButtonPress-1>", "<ButtonRelease-1>"):
        if w.winfo_exists():
            w.event_generate(event, **at)


def by_key(w: tk.Misc, do=None, ring: str = ACCENT_HI) -> None:
    """Have something that's clicked work from the keyboard too: Tab comes to it, a line round it shows when it has the
    keyboard, and Space or Enter does what a click does (`do`, or the click itself). It's as big as it was: the line takes the
    room of the border and the padding. (What it is, Tk can't tell a screen reader.)"""
    for key in PRESS_KEYS:
        w.bind(key, lambda e: ((do() if do is not None else click(w)), "break")[1])
    had, thick = (int(float(str(w.cget(k)))) for k in ("bd", "highlightthickness"))
    if thick:                                       # (it has a line already, which only changes its colour)
        w.config(takefocus=1, highlightcolor=TEXT)
        return
    more = RING - had
    for side in ("width", "height") if isinstance(w, tk.Canvas) else ("padx", "pady"):
        less = 2 * more if isinstance(w, tk.Canvas) else more
        w.config(**{side: max(0, int(float(str(w.cget(side)))) - less)})
    w.config(takefocus=1, bd=0, highlightthickness=RING, highlightcolor=ring, highlightbackground=w.cget("bg"))


class Clickable(tk.Label):
    """A label that does something when it's clicked, or when it has the keyboard and Space or Enter is pressed (by_key).
    Tab passes over it while its cursor isn't a hand: then there's nothing to click."""

    def __init__(self, parent, do=None, ring: str = ACCENT_HI, **kw):
        kw.setdefault("cursor", "hand2")
        reached = kw.pop("takefocus", None)
        super().__init__(parent, **kw)
        by_key(self, do, ring)
        self.config(takefocus=reached if reached is not None else int(kw["cursor"] == "hand2"))

    def configure(self, cnf=None, **kw):
        """As a Label's. The line that shows it has the keyboard can't be seen while it hasn't."""
        if cnf is None or isinstance(cnf, dict):
            kw, cnf = {**(cnf or {}), **kw}, None
            back = kw.get("bg", kw.get("background"))
            if back is not None and int(str(self.cget("highlightthickness"))) == RING:
                kw.setdefault("highlightbackground", back)
            if "cursor" in kw:
                kw.setdefault("takefocus", int(kw["cursor"] == "hand2"))
        return super().configure(cnf, **kw)

    config = configure


class FlatButton(Clickable):
    """A flat, hoverable button drawn with a Label (native Tk buttons ignore
    most colours on Windows)."""
    KINDS = {
        "normal": (SURFACE_HI, TEXT, HOVER),
        "primary": (ACCENT, ON_ACCENT, ACCENT_HI),
        "ghost": (None, MUTED, SURFACE_HI),
    }

    def __init__(self, parent, text, command, kind="normal", font=F_UI, **kw):
        bg, fg, hover = self.KINDS[kind]
        bg = bg or parent.cget("bg")
        kw.setdefault("padx", 14)
        kw.setdefault("pady", 6)
        super().__init__(parent, lambda: self.command(), TEXT if kind == "primary" else ACCENT_HI, text=text, bg=bg, fg=fg,
                         font=font, **kw)
        self._bg, self._hover, self.command = bg, hover, command
        self.bind("<Enter>", lambda e: self.config(bg=self._hover))
        self.bind("<Leave>", lambda e: self.config(bg=self._bg))
        self.bind("<ButtonRelease-1>", self._click)

    def _click(self, e):
        if 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height():
            self.command()


def room_taken(w: tk.Widget) -> int:
    """How wide a widget in a packed row wants to be, with the space it has beside it."""
    # (while its window is being closed, Tk 9 says that it's packed, and nothing about how)
    gap = w.pack_info().get("padx", 0) if w.winfo_manager() == "pack" else 0
    return w.winfo_reqwidth() + (sum(gap) if isinstance(gap, tuple) else 2 * gap)


def edges(lbl: tk.Label) -> int:
    """How much wider a label is than its text."""
    return 2 * sum(int(str(lbl.cget(k))) for k in ("padx", "borderwidth", "highlightthickness"))


def shortened(lbl: tk.Label, text: str, room: int) -> str:
    """A text as it is, or as much of it as a label this many pixels wide has room for, with … after it."""
    font = tkfont.Font(root=lbl, font=lbl.cget("font"))
    room -= edges(lbl)
    if font.measure(text) <= room:
        return text
    while text and font.measure(text + "…") > room:
        text = text[:-1]
    return text.rstrip(" (,") + "…"


class FitLabel(tk.Label):
    """A label in a packed row with other things, which says less where there isn't room for all it has to say: the
    first of its texts that fits, or nothing. `needs` tells how wide another widget in the row is to be taken for."""

    def __init__(self, parent, needs=room_taken, gap: int = 12, **kw):
        super().__init__(parent, **kw)
        self.texts, self.needs, self.gap = ("",), needs, gap
        parent.bind("<Configure>", lambda e: self.fit(), add="+")

    def say(self, *texts: str):
        """Show the first of these there's room for."""
        self.texts = texts
        self.fit()

    def fit(self):
        """Choose again: something else in the row came, went or changed."""
        row, text = self.master, self.texts[0]
        if row.winfo_width() > 1:                           # (else it isn't showing yet)
            room = (row.winfo_width() - 2 * int(str(row.cget("padx"))) - self.gap - edges(self)
                    - sum(self.needs(w) for w in row.pack_slaves() if w is not self))
            font = tkfont.Font(root=self, font=self.cget("font"))
            text = next((t for t in self.texts if font.measure(t) <= room), "")
        if text != self.cget("text"):
            self.config(text=text)


def wrap_inside(label: tk.Label, box: tk.Widget, most: int, margin: int):
    """Wrap a label's text at `most` pixels, or sooner when the box it's shown over is narrower."""
    box.bind("<Configure>", lambda e: label.config(wraplength=max(120, min(most, e.width - margin))), add="+")


class Flow(tk.Frame):
    """A row of buttons that goes on to a second line, and a third, where there isn't room for them all."""

    def __init__(self, parent, gap: int = 8, **kw):
        super().__init__(parent, bg=parent.cget("bg"), height=1, **kw)
        self.gap, self.shown = gap, []
        self.bind("<Configure>", lambda e: self._lay_out())

    def show(self, *widgets: tk.Widget):
        """Show these, in this order, and nothing else. They're made with this as their parent."""
        for w in self.shown:
            if w not in widgets:
                w.place_forget()
        self.shown = list(widgets)
        self._lay_out()

    def _lay_out(self):
        room, x, y, row = self.winfo_width(), 0, 0, 0
        for w in self.shown:
            width, height = w.winfo_reqwidth(), w.winfo_reqheight()
            if x and x + width > room > 1:
                x, y, row = 0, y + row + self.gap // 2, 0
            w.place(x=x, y=y)
            x, row = x + width + self.gap, max(row, height)
        if int(self.cget("height")) != max(1, y + row):
            self.config(height=max(1, y + row))


def apply_ttk_style(root: tk.Tk, scale: float) -> None:
    """Give ttk's widgets (lists, drop-down boxes, scrollbars) the app's colours. Once, at the start."""
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure(".", background=BG, foreground=TEXT, font=F_UI, bordercolor=LINE,
                 lightcolor=SURFACE, darkcolor=SURFACE, troughcolor=BG,
                 focuscolor=ACCENT, selectbackground=ACCENT, selectforeground=ON_ACCENT,
                 fieldbackground=SURFACE, insertcolor=TEXT)
    st.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT,
                 rowheight=int(30 * scale), borderwidth=0, font=F_UI)
    st.map("Treeview", background=[("selected", ACCENT)], foreground=[("selected", ON_ACCENT)])
    st.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    st.configure("Treeview.Heading", background=BG, foreground=MUTED, relief="flat",
                 font=F_SMALL_BOLD, borderwidth=0, padding=(8, 6))
    st.map("Treeview.Heading", background=[("active", BG)], foreground=[("active", TEXT)])
    st.configure("TCombobox", fieldbackground=SURFACE, background=SURFACE_HI, foreground=TEXT,
                 arrowcolor=TEXT, padding=(8, 5), arrowsize=int(13 * scale))
    st.map("TCombobox", fieldbackground=[("readonly", SURFACE)],
           foreground=[("readonly", TEXT)], selectbackground=[("readonly", SURFACE)],
           selectforeground=[("readonly", TEXT)], bordercolor=[("focus", ACCENT)])
    st.configure("TSpinbox", fieldbackground=SURFACE, background=SURFACE_HI, foreground=TEXT,
                 arrowcolor=TEXT, padding=(6, 4), arrowsize=int(11 * scale))
    st.map("TSpinbox", bordercolor=[("focus", ACCENT)])
    # ttk's own tick boxes stay as small as they are on a small screen, whatever the size of the text beside them
    if "Tick.indicator" not in st.element_names():
        ticks = root._ticks = check_images(root, scale)             # (a picture nothing refers to is gone)
        st.element_create("Tick.indicator", "image", ticks["off"], ("selected", ticks["on"]),
                          width=ticks["on"].width() + int(8 * scale), sticky="w")
    st.layout("TCheckbutton", [("Checkbutton.padding", {"sticky": "nswe", "children": [
        ("Tick.indicator", {"side": "left", "sticky": ""}),
        ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
            ("Checkbutton.label", {"sticky": "nswe"})]})]})])
    st.configure("TCheckbutton", background=BG, foreground=TEXT)
    st.map("TCheckbutton", background=[("active", BG)], foreground=[("disabled", OFF_FG)])
    st.configure("Surface.TCheckbutton", background=SURFACE)            # one on a bar or a panel
    st.map("Surface.TCheckbutton", background=[("active", SURFACE)], foreground=[("disabled", OFF_FG)])
    st.configure("Vertical.TScrollbar", background=SURFACE_HI, troughcolor=SURFACE,
                 bordercolor=SURFACE, arrowcolor=MUTED, lightcolor=SURFACE_HI,
                 darkcolor=SURFACE_HI, gripcount=0)
    # with nothing to scroll ttk greys it, which here would be a white bar
    st.map("TScrollbar", background=[("disabled", SURFACE)], arrowcolor=[("disabled", SURFACE)],
           lightcolor=[("disabled", SURFACE)], darkcolor=[("disabled", SURFACE)])
    root.option_add("*TCombobox*Listbox.background", SURFACE)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", ON_ACCENT)
    root.option_add("*TCombobox*Listbox.font", F_UI)
    root.option_add("*TCombobox*Listbox.borderWidth", 0)


def text_box(parent, height: int) -> tk.Text:
    """A box for several lines of text, in the app's colours. Tab goes to the next field instead of putting a
    tab in."""
    t = tk.Text(parent, height=height, wrap="word", bg=SURFACE, fg=TEXT, insertbackground=TEXT,
                relief="flat", font=ui_font(11), padx=10, pady=8, undo=True,
                highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT,
                selectbackground=ACCENT, selectforeground=ON_ACCENT)

    def next_field(e):
        e.widget.tk_focusNext().focus_set()
        return "break"

    def prev_field(e):
        e.widget.tk_focusPrev().focus_set()
        return "break"

    t.bind("<Tab>", next_field)
    t.bind("<Shift-Tab>", prev_field)
    return t


def entry(parent, **kw) -> tk.Entry:
    """A box for one line of text, in the app's colours."""
    return tk.Entry(parent, bg=SURFACE, fg=TEXT, insertbackground=TEXT, relief="flat",
                    font=F_UI, highlightthickness=1, highlightbackground=LINE,
                    highlightcolor=ACCENT, selectbackground=ACCENT, **kw)


def placeholder(box: tk.Entry, text: str) -> None:
    """Show a grey hint in a box while it's empty and isn't being typed in. typed() tells it from what's typed. Ask again for
    another hint."""
    again, box._hint_says = hasattr(box, "_hint_says"), text
    if again:
        if getattr(box, "_ph", False):
            box.delete(0, "end")
            box._hint()
        return

    def show(_=None):
        if not box.get():
            box.insert(0, box._hint_says)
            box.config(fg=MUTED)
            box._ph = True

    def hide(_=None):
        if getattr(box, "_ph", False):
            box.delete(0, "end")
            box.config(fg=TEXT)
            box._ph = False

    box.bind("<FocusIn>", hide, add="+")
    box.bind("<FocusOut>", show, add="+")
    box._hint = show
    show()


def retype(box: tk.Entry, text: str) -> None:
    """Put this in a box with a grey hint, in place of what's typed there. With nothing, the hint is back."""
    box.delete(0, "end")
    box._ph = False
    box.config(fg=TEXT)
    box.insert(0, text)
    if box.focus_get() is not box:
        box._hint()


def typed(box: tk.Entry) -> str:
    """What's typed in a box. The grey hint in an empty one doesn't count."""
    return "" if getattr(box, "_ph", False) else box.get().strip()


def check_images(master, scale: float) -> dict[str, tk.PhotoImage]:
    """Tick boxes for tree rows: 'on' (filled, ticked), 'off' (empty box) and
    'mixed' (some of what's below is on). Unset pixels stay transparent, so they
    sit on any row colour, selected or not."""
    n = max(12, round(13 * scale))
    imgs = {}
    for kind in ("on", "off", "mixed"):
        img = tk.PhotoImage(master=master, width=n, height=n)
        fill = ACCENT if kind != "off" else None
        for y in range(n):
            for x in range(n):
                corner = (x in (0, n - 1)) and (y in (0, n - 1))
                if corner:
                    continue
                edge = x in (0, n - 1) or y in (0, n - 1)
                if fill:
                    img.put(fill, (x, y))
                elif edge:
                    img.put(MUTED, (x, y))
        if kind == "on":                       # a tick: down to the bottom-left, up to the right
            th = max(2, n // 7)
            pts = [(0.22, 0.52), (0.42, 0.72), (0.80, 0.28)]
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                steps = n * 2
                for i in range(steps + 1):
                    t = i / steps
                    cx, cy = (x0 + (x1 - x0) * t) * n, (y0 + (y1 - y0) * t) * n
                    for dx in range(th):
                        for dy in range(th):
                            px, py = int(cx + dx - th / 2), int(cy + dy - th / 2)
                            if 1 <= px < n - 1 and 1 <= py < n - 1:
                                img.put(ON_ACCENT, (px, py))
        elif kind == "mixed":
            th = max(2, n // 6)
            y0 = (n - th) // 2
            img.put(ON_ACCENT, to=(round(n * 0.25), y0, round(n * 0.75), y0 + th))
        imgs[kind] = img
    imgs["blank"] = tk.PhotoImage(master=master, width=n, height=n)   # keeps rows without a box aligned
    return imgs


GREEK_FONTS = ["Gentium Plus", "Gentium Book Plus", "Brill", "Palatino Linotype", "Palatino", "Cambria",
               "Times New Roman", "Noto Serif", "DejaVu Serif"]   # (Palatino: a Mac's; the last two Linux's)


def greek_family(root) -> str:
    """The first of GREEK_FONTS that this computer has, or the app's own font."""
    fams = set(tkfont.families(root))
    return next((f for f in GREEK_FONTS if f in fams), UI_FAMILY)


def menu(parent, active: str = ACCENT) -> tk.Menu:
    """An empty pop-up menu, in the app's colours."""
    return tk.Menu(parent, tearoff=0, bg=SURFACE, fg=TEXT, activebackground=active,
                   activeforeground=ON_ACCENT, font=F_UI, bd=0, relief="flat")


class Chip(Clickable):
    """Toggle chip used for the card filters and the sidebar navigation."""

    def __init__(self, parent, text, command, bg_off, **kw):
        super().__init__(parent, lambda: self.command(), text=text, bg=bg_off, fg=MUTED, **kw)
        self.bg_off, self.on, self.command = bg_off, False, command
        self.bind("<Enter>", lambda e: self.on or self.config(fg=TEXT))
        self.bind("<Leave>", lambda e: self.on or self.config(fg=MUTED))
        self.bind("<ButtonRelease-1>", lambda e: self.command())

    def set(self, on: bool):
        """Light the chip, or put it out."""
        self.on = on
        self.config(bg=SURFACE_HI if on else self.bg_off, fg=TEXT if on else MUTED)


def mix(c1: str, c2: str, t: float) -> str:
    """Colour c1 with a share t of c2 mixed in."""
    out = _mixed(c1, c2, t)
    if not look.is_light():                         # (what the light theme would have made of it)
        its = look.light_for(c1), look.light_for(c2)
        if its != (c1, c2):
            look.pair(out, _mixed(*its, t))
    return out


def _mixed(c1: str, c2: str, t: float) -> str:
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(u + (v - u) * t):02X}" for u, v in zip(a, b))
