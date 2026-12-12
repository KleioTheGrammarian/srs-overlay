"""Colours, fonts and small shared widgets."""
import tkinter as tk
from tkinter import ttk

BG = "#1C1D22"
SURFACE = "#25262C"
SURFACE_HI = "#30313A"
LINE = "#383944"
TEXT = "#ECEDF1"
TEXT_DIM = "#C4C6CF"
MUTED = "#8E909C"
ACCENT = "#7C5CFF"
ACCENT_HI = "#9277FF"
ON_COLOR = "#15161A"

# 1 (red) ... 10 (green)
RATING_COLORS = {
    1: "#E5484D", 2: "#E9634A", 3: "#EE7D45",
    4: "#F2A33C", 5: "#E9B93A", 6: "#CFC43E",
    7: "#A3C74A", 8: "#74BF58", 9: "#4CB567", 10: "#30A46C",
}

F_UI = ("Segoe UI", 10)
F_SMALL = ("Segoe UI", 9)
F_SMALL_BOLD = ("Segoe UI Semibold", 9)
F_LABEL = ("Segoe UI Semibold", 10)
F_TITLE = ("Segoe UI Semibold", 17)
F_CARD = ("Segoe UI Semibold", 15)
F_BACK = ("Segoe UI", 13)
F_CHIP = ("Segoe UI Semibold", 11)


def hex_rgb(h: str) -> tuple[int, int, int]:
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
        self._bg, self._hover, self._command = bg, hover, command
        self.bind("<Enter>", lambda e: self.config(bg=self._hover))
        self.bind("<Leave>", lambda e: self.config(bg=self._bg))
        self.bind("<ButtonRelease-1>", self._click)

    def _click(self, e):
        if 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height():
            self._command()


def apply_ttk_style(root: tk.Tk, scale: float) -> None:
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
    t = tk.Text(parent, height=height, wrap="word", bg=SURFACE, fg=TEXT, insertbackground=TEXT,
                relief="flat", font=("Segoe UI", 11), padx=10, pady=8, undo=True,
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
    return tk.Entry(parent, bg=SURFACE, fg=TEXT, insertbackground=TEXT, relief="flat",
                    font=F_UI, highlightthickness=1, highlightbackground=LINE,
                    highlightcolor=ACCENT, selectbackground=ACCENT, **kw)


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
