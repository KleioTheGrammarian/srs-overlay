"""What the app needs from the system it runs on, for Windows, a Mac and Linux.

`system` is this computer's part: windows.py on Windows, mac.py on a Mac, linux.py on Linux (and the other
systems whose desktops are X11's). The three have the same names (INTERFACE lists them, and
tests/test_platform.py holds them to it), so the rest of the app calls `system.foreground()` and the like
without asking which it is. Only this folder knows about the system's own functions; the others are never
imported, and a build leaves them out.

Also here, the same on all three, with what differs between them inside: the mouse wheel, right-clicks, Ctrl
shortcuts (Cmd on a Mac), and drawing the app's icon.
"""
from __future__ import annotations

import struct
import sys
import tkinter as tk
import zlib
from tkinter import ttk

MAC = sys.platform == "darwin"
WINDOWS = sys.platform == "win32"
LINUX = not (MAC or WINDOWS)            # Linux, and the other systems with X11's desktops
RELEASE_FILE = ".dmg" if MAC else ".exe" if WINDOWS else ".tar.gz"     # this system's file in a release on GitHub

if MAC:
    from scriptorium.ui.platform import mac as system
elif WINDOWS:
    from scriptorium.ui.platform import windows as system
else:
    from scriptorium.ui.platform import linux as system

# what windows.py, mac.py and linux.py all have: what the rest of the app uses
INTERFACE = (
    # constants
    "NAME", "TRAY", "TRAY_QUIT", "CLICK_TAKES_KEYBOARD", "HOTKEY_REVIEW", "HOTKEY_ADD",
    # the app's start, and what Settings says of a shortcut it couldn't have
    "set_dpi_aware", "prefers_light", "prepare", "single_instance", "show_running", "hotkey_fallback", "hotkey_code",
    # windows: a window's handle, and the pop-up's
    "handle", "make_overlay_window", "set_no_activate", "show_no_activate", "hide", "rounded_corners",
    "title_bar",
    # the keyboard, the screen and the user
    "foreground", "activate", "idle_ms", "foreground_is_fullscreen", "work_area_of_main_monitor",
    "work_area_in_use",
    "font_folders", "open_path",
    # the tray icon (a Mac's menu-bar icon) and the global shortcuts
    "Shell",
)

CTRL = "Cmd" if MAC else "Ctrl"         # the shortcut key, as the app's text names it


# ---------------------------------------------------------------- the mouse

def wheel_notch(mac: bool, tk_version: float) -> int:
    """How much one notch of the mouse wheel is in a <MouseWheel> event's delta: 120, as on Windows (and on
    Linux: Tk 8.7 and later give it so, and linux.py makes Tk 8.6's buttons 4 and 5 so), but Tk 8.6 on a Mac
    gives 1 for each step."""
    return 1 if mac and tk_version < 8.7 else 120


WHEEL_NOTCH = wheel_notch(MAC, tk.TkVersion)


def notches(e) -> float:
    """How far a <MouseWheel> event turned the wheel, in notches: more than 0 is up (away from you)."""
    return e.delta / WHEEL_NOTCH


def right_clicks(mac: bool, tk_version: float) -> tuple[str, ...]:
    """The events that are a right-click: Button-3, which Tk 8.6 on a Mac calls Button-2; and on a Mac a
    Control-click as well."""
    if not mac:
        return ("<Button-3>",)
    return ("<Button-2>" if tk_version < 8.7 else "<Button-3>", "<Control-Button-1>")


RIGHT_CLICKS = right_clicks(MAC, tk.TkVersion)


# the keys that open what a right-click opens: Shift+F10, and the menu key, where keyboards have one
MENU_KEYS = () if MAC else ("<Shift-F10>", "<App>" if WINDOWS else "<Menu>")


def bind_right_click(widget: tk.Misc, fn) -> None:
    """Call fn(event) when the widget is right-clicked (or, on a Mac, Control-clicked), or when it has the keyboard and
    one of MENU_KEYS is pressed: the event's place is then the row that's chosen, or the cursor's."""
    def by_key(e):
        e.x, e.y = _chosen_place(widget)
        e.x_root, e.y_root = widget.winfo_rootx() + e.x, widget.winfo_rooty() + e.y
        fn(e)
        return "break"
    for sequence in RIGHT_CLICKS:
        widget.bind(sequence, fn)
    for sequence in MENU_KEYS:
        widget.bind(sequence, by_key)


def _chosen_place(widget: tk.Misc) -> tuple[int, int]:
    """Where in a widget the keyboard is at: in a list, the middle of the row that's chosen."""
    box = None
    if isinstance(widget, ttk.Treeview):
        row = next(iter(widget.selection()), widget.focus())
        if row:
            widget.see(row)
            widget.update_idletasks()               # (on Linux it scrolls there only then)
            box = widget.bbox(row)
            box = box and (box[0] + min(box[2], 80) // 2, box[1], 0, box[3])
    elif isinstance(widget, tk.Text):
        box = widget.bbox("insert")
    if not box:
        return min(20, widget.winfo_width() // 2), min(20, widget.winfo_height() // 2)
    return box[0], box[1] + box[3] // 2


# ---------------------------------------------------------------- the keyboard

# Tk's state bits for the shortcut key: Control (4), and on a Mac also Command, which Tk gives as Mod1 (8)
SHORTCUT_STATE = 0x4 | 0x8 if MAC else 0x4
MAC_KEYS = {"<Control-BackSpace>": "<Option-BackSpace>"}    # a Mac's own key for it, where Cmd isn't


def mac_sequence(sequence: str) -> str:
    """A Ctrl shortcut's sequence as a Mac has it: Cmd for Ctrl (Option-Backspace for Ctrl-Backspace)."""
    return MAC_KEYS.get(sequence) or sequence.replace("Control-", "Command-")


def bind_shortcut(widget: tk.Misc, sequence: str, fn) -> None:
    """Bind a Ctrl shortcut, such as "<Control-s>"; on a Mac, Cmd does the same (and Ctrl still does)."""
    widget.bind(sequence, fn)
    if MAC:
        widget.bind(mac_sequence(sequence), fn)


def shortcut_held(e) -> bool:
    """Whether a key event came with Ctrl held (or, on a Mac, Cmd)."""
    return bool(e.state & SHORTCUT_STATE)


ALT_STATE = 0x20000 if WINDOWS else 0x10 if MAC else 0x8        # Tk's state bit for Alt (a Mac's Option)


def alt_held(e) -> bool:
    """Whether an event came with Alt held (or, on a Mac, Option)."""
    return bool(e.state & ALT_STATE)


# ---------------------------------------------------------------- the icon

def icon_pixels(size: int) -> list[list[tuple[int, int, int, int]]]:
    """The app's icon, a white card on a violet tile, this many pixels square: rows from the top, each pixel
    (red, green, blue, opacity). It's drawn on a 32-pixel grid, and smoothed."""
    k = 32 / size                       # grid units a pixel
    ss = max(1, min(4, 128 // size))    # samples a side, for each pixel

    def inside_round_rect(x, y, x0, y0, x1, y1, r):
        cx = min(max(x, x0 + r), x1 - r)
        cy = min(max(y, y0 + r), y1 - r)
        return (x - cx) ** 2 + (y - cy) ** 2 <= r * r

    tile, card, line = (124, 92, 255), (255, 255, 255), (124, 92, 255)
    rows = []
    for y in range(size):
        row = []
        for x in range(size):
            acc = [0.0, 0.0, 0.0, 0.0]
            for sy in range(ss):
                for sx in range(ss):
                    fx, fy = (x + (sx + 0.5) / ss) * k, (y + (sy + 0.5) / ss) * k
                    col = None
                    if inside_round_rect(fx, fy, 0, 0, 32, 32, 7):
                        col = tile
                        if inside_round_rect(fx, fy, 7, 8, 25, 24, 2.5):
                            col = card
                            if 10 <= fx <= 22 and (12 <= fy <= 14 or 17.5 <= fy <= 19.5 and fx <= 18):
                                col = line
                    if col:
                        acc[0] += col[0]
                        acc[1] += col[1]
                        acc[2] += col[2]
                        acc[3] += 255
            n = ss * ss
            a = acc[3] / n
            row.append((int(acc[0] / n * 255 / a), int(acc[1] / n * 255 / a), int(acc[2] / n * 255 / a), int(a))
                       if a else (0, 0, 0, 0))
        rows.append(row)
    return rows


def write_icon(path: str) -> None:
    """Write the app's icon (32×32) as an .ico file: the tray's and the windows' icon on Windows, the menu bar's
    on a Mac."""
    size = 32
    pixels = b"".join(bytes((b, g, r, a)) for row in reversed(icon_pixels(size))   # BMP rows are bottom-up
                      for r, g, b, a in row)
    mask = b"\0" * (4 * size)
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0,
                         len(pixels) + len(mask), 0, 0, 0, 0)
    image = header + pixels + mask
    icondir = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", size, size, 0, 0, 1, 32, len(image), 6 + 16)
    with open(path, "wb") as f:
        f.write(icondir + entry + image)


def write_icon_png(path: str, size: int) -> None:
    """Write the app's icon as a PNG this many pixels square (packaging/build_mac.py makes the Mac app's icon
    from one 1024 across)."""
    raw = b"".join(b"\0" + bytes(v for px in row for v in px) for row in icon_pixels(size))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
