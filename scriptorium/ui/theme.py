"""Colours, fonts and small shared widgets."""
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from scriptorium.ui.platform import LINUX, MAC

BG = "#1C1D22"
SURFACE = "#25262C"
SURFACE_HI = "#30313A"
LINE = "#383944"
TEXT = "#ECEDF1"
TEXT_DIM = "#C4C6CF"
MUTED = "#8E909C"
WARN = "#EE7D45"             # something wrong, or not done
ACCENT = "#7C5CFF"
ACCENT_HI = "#9277FF"
ON_COLOR = "#15161A"

# 1 (red) ... 10 (green)
RATING_COLORS = {
    1: "#E5484D", 2: "#E9634A", 3: "#EE7D45",
    4: "#F2A33C", 5: "#E9B93A", 6: "#CFC43E",
    7: "#A3C74A", 8: "#74BF58", 9: "#4CB567", 10: "#30A46C",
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


class FlatButton(tk.Label):
    """A flat, hoverable button drawn with a Label (native Tk buttons ignore
    most colours on Windows)."""
    KINDS = {
        "normal": (SURFACE_HI, TEXT, "#3B3C47"),
        "primary": (ACCENT, "#FFFFFF", ACCENT_HI),
        "ghost": (None, MUTED, SURFACE_HI),
    }

    def __init__(self, parent, text, command, kind="normal", font=F_UI, **kw):
        bg, fg, hover = self.KINDS[kind]
        bg = bg or parent.cget("bg")
        kw.setdefault("padx", 14)
        kw.setdefault("pady", 6)
        super().__init__(parent, text=text, bg=bg, fg=fg, font=font, cursor="hand2", **kw)
        self._bg, self._hover, self.command = bg, hover, command
        self.bind("<Enter>", lambda e: self.config(bg=self._hover))
        self.bind("<Leave>", lambda e: self.config(bg=self._bg))
        self.bind("<ButtonRelease-1>", self._click)

    def _click(self, e):
        if 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height():
            self.command()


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
                 focuscolor=ACCENT, selectbackground=ACCENT, selectforeground="#FFFFFF",
                 fieldbackground=SURFACE, insertcolor=TEXT)
    st.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT,
                 rowheight=int(30 * scale), borderwidth=0, font=F_UI)
    st.map("Treeview", background=[("selected", ACCENT)], foreground=[("selected", "#FFFFFF")])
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
    st.configure("TCheckbutton", background=BG, foreground=TEXT, indicatorbackground=SURFACE,
                 indicatorforeground="#FFFFFF", indicatormargin=(0, 0, 8, 0),
                 upperbordercolor=LINE, lowerbordercolor=LINE)
    st.map("TCheckbutton", background=[("active", BG)],
           indicatorbackground=[("selected", ACCENT), ("active", SURFACE_HI)])
    st.configure("Vertical.TScrollbar", background=SURFACE_HI, troughcolor=SURFACE,
                 bordercolor=SURFACE, arrowcolor=MUTED, lightcolor=SURFACE_HI,
                 darkcolor=SURFACE_HI, gripcount=0)
    # with nothing to scroll ttk greys it, which here would be a white bar
    st.map("TScrollbar", background=[("disabled", SURFACE)], arrowcolor=[("disabled", SURFACE)],
           lightcolor=[("disabled", SURFACE)], darkcolor=[("disabled", SURFACE)])
    root.option_add("*TCombobox*Listbox.background", SURFACE)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")
    root.option_add("*TCombobox*Listbox.font", F_UI)
    root.option_add("*TCombobox*Listbox.borderWidth", 0)


def text_box(parent, height: int) -> tk.Text:
    """A box for several lines of text, in the app's colours. Tab goes to the next field instead of putting a
    tab in."""
    t = tk.Text(parent, height=height, wrap="word", bg=SURFACE, fg=TEXT, insertbackground=TEXT,
                relief="flat", font=ui_font(11), padx=10, pady=8, undo=True,
                highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT,
                selectbackground=ACCENT, selectforeground="#FFFFFF")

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
    """Show a grey hint in a box while it's empty and isn't being typed in. typed() tells it from what's typed."""
    def show(_=None):
        if not box.get():
            box.insert(0, text)
            box.config(fg=MUTED)
            box._ph = True

    def hide(_=None):
        if getattr(box, "_ph", False):
            box.delete(0, "end")
            box.config(fg=TEXT)
            box._ph = False

    box.bind("<FocusIn>", hide, add="+")
    box.bind("<FocusOut>", show, add="+")
    show()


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
                                img.put("#FFFFFF", (px, py))
        elif kind == "mixed":
            th = max(2, n // 6)
            y0 = (n - th) // 2
            img.put("#FFFFFF", to=(round(n * 0.25), y0, round(n * 0.75), y0 + th))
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
                   activeforeground="#FFFFFF", font=F_UI, bd=0, relief="flat")


class Chip(tk.Label):
    """Toggle chip used for the card filters and the sidebar navigation."""

    def __init__(self, parent, text, command, bg_off, **kw):
        super().__init__(parent, text=text, bg=bg_off, fg=MUTED, cursor="hand2", **kw)
        self.bg_off, self.on, self.command = bg_off, False, command
        self.bind("<Enter>", lambda e: self.on or self.config(fg=TEXT))
        self.bind("<Leave>", lambda e: self.on or self.config(fg=MUTED))
        self.bind("<ButtonRelease-1>", lambda e: self.command())

    def set(self, on: bool):
        """Light the chip, or put it out."""
        self.on = on
        self.config(bg=SURFACE_HI if on else self.bg_off, fg=TEXT if on else MUTED)


OFF_FG = "#6B6D78"          # rows of cards and decks that are turned off


def mix(c1: str, c2: str, t: float) -> str:
    """Colour c1 with a share t of c2 mixed in."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(u + (v - u) * t):02X}" for u, v in zip(a, b))
