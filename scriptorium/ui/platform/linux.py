"""The Linux half of ui/platform: the tray icon, the global shortcuts, the pop-up over other programs, focus,
idle and fullscreen detection, and starting only one copy.

windows.py and mac.py have the same functions and classes (ui/platform/__init__.py lists them); the rest of the
app reaches them as `system`. Tk draws only through X11, so the app is an X11 program on every Linux desktop:
on an X11 session directly, and on a Wayland one (GNOME, KDE Plasma and the rest) through XWayland, which they
run for X11 programs. There's one build for both; what differs is found out here when the app starts (WAYLAND):

  - X11: everything as on Windows. The global shortcuts are grabbed from the X server (XGrabKey); the pop-up
    is a window no window manager handles, so it never takes the keyboard until asked; the window in front,
    whether it's full screen, and how long the keyboard and mouse have been idle come from the X server.
  - Wayland: a program can't grab keys for the whole desktop, see other programs' windows or put a window
    where it likes there, by design. So the shortcuts are the desktop's own: Settings shows the command to give
    one (`scriptorium --now`, which tells the running copy, through COMMANDS); the pop-up is an ordinary window
    without a title bar, kept above the others, which clicking gives the keyboard (CLICK_TAKES_KEYBOARD); and
    idle time comes from GNOME or KDE over D-Bus, where they say it.

The tray icon is a StatusNotifierItem on the session's D-Bus, which KDE, Xfce, Cinnamon, MATE, LXQt and
others show, and GNOME with its AppIndicator extension (Ubuntu's and others' have it on), on X11 and Wayland
alike. It needs jeepney (pure Python; the Linux build carries it). Where there's no tray, the app keeps running
when its window is closed, starting it again brings the window back, and Settings has Quit (Shell.has_icon).

It uses libX11 (and libXss and libXrandr, where they're installed) through ctypes, on displays of its own.
Nothing is loaded when this is imported, so it can be imported, documented and in part tested on Windows.
A window's handle here is the Tk window itself; foreground() gives one of the app's own windows, or another
program's X11 window id.

This half has been run under WSL's Wayland and X11 display only: docs/linux.md says what's been tried.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import os
import queue
import shlex
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
import tkinter as tk

from scriptorium.core.keys import taken_apart


def is_wayland(env) -> bool:
    """Whether the desktop is a Wayland one (the app then runs through XWayland)."""
    return env.get("XDG_SESSION_TYPE") == "wayland" or bool(env.get("WAYLAND_DISPLAY"))


WAYLAND = is_wayland(os.environ)
NAME = "Linux"                      # the system, as Settings names its section
TRAY = "the system tray"            # where the app's icon is
TRAY_QUIT = "Right-click the icon there to quit."
CLICK_TAKES_KEYBOARD = WAYLAND      # on Wayland the pop-up is an ordinary window (see make_overlay_window)
HOTKEY_REVIEW, HOTKEY_ADD = 1, 2

# X11's modifier bits and keys (keysyms)
SHIFT, CONTROL, ALT = 1 << 0, 1 << 2, 1 << 3
LOCKS = (0, 1 << 1, 1 << 4, 1 << 1 | 1 << 4)        # Caps Lock and Num Lock (Mod2), held or not
KEY_SPACE, KEY_R, KEY_N = 0x20, 0x72, 0x6E
# For each action, the first shortcut no other program has grabbed is used: the same as on Windows.
HOTKEYS = {
    HOTKEY_REVIEW: [(CONTROL | ALT, KEY_SPACE, "Ctrl+Alt+Space"),
                    (CONTROL | ALT, KEY_R, "Ctrl+Alt+R"),
                    (CONTROL | SHIFT | ALT, KEY_SPACE, "Ctrl+Shift+Alt+Space")],
    HOTKEY_ADD: [(CONTROL | ALT, KEY_N, "Ctrl+Alt+N"),
                 (CONTROL | SHIFT | ALT, KEY_N, "Ctrl+Shift+Alt+N")],
}
# what a second start of the app (show_running) may ask the running copy, and what the app is told
COMMANDS = {"show": ("tray_click",), "review": ("hotkey", HOTKEY_REVIEW, 0), "add": ("hotkey", HOTKEY_ADD, 0)}
FLAGS = {HOTKEY_REVIEW: "--now", HOTKEY_ADD: "--add"}  # the command line that asks it, for a desktop's shortcut
NOT_KNOWN = 24 * 3600 * 1000        # idle_ms() where nothing says: as if idle, so cards aren't held back

# X11's numbers
KEY_PRESS, CLIENT_MESSAGE = 2, 33
GRAB_ASYNC, PROP_REPLACE = 1, 0
SUBSTRUCTURE = 1 << 19 | 1 << 20    # SubstructureNotifyMask | SubstructureRedirectMask
XA_ATOM, XA_CARDINAL = 4, 6


class XKeyEvent(ctypes.Structure):
    """A key pressed (XKeyEvent)."""
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("window", ctypes.c_ulong), ("root", ctypes.c_ulong),
                ("subwindow", ctypes.c_ulong), ("time", ctypes.c_ulong), ("x", ctypes.c_int), ("y", ctypes.c_int),
                ("x_root", ctypes.c_int), ("y_root", ctypes.c_int), ("state", ctypes.c_uint),
                ("keycode", ctypes.c_uint), ("same_screen", ctypes.c_int)]


class XClientMessageEvent(ctypes.Structure):
    """A message to the window manager (XClientMessageEvent)."""
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("window", ctypes.c_ulong), ("message_type", ctypes.c_ulong),
                ("format", ctypes.c_int), ("data", ctypes.c_long * 5)]


class XEvent(ctypes.Union):
    """Any X11 event (XEvent): 24 longs, read as the kind it is."""
    _fields_ = [("type", ctypes.c_int), ("xkey", XKeyEvent), ("xclient", XClientMessageEvent),
                ("pad", ctypes.c_long * 24)]


class XErrorEvent(ctypes.Structure):
    """What the X server said went wrong (XErrorEvent)."""
    _fields_ = [("type", ctypes.c_int), ("display", ctypes.c_void_p), ("resourceid", ctypes.c_ulong),
                ("serial", ctypes.c_ulong), ("error_code", ctypes.c_ubyte), ("request_code", ctypes.c_ubyte),
                ("minor_code", ctypes.c_ubyte)]


class XScreenSaverInfo(ctypes.Structure):
    """libXss's answer: `idle` is in milliseconds."""
    _fields_ = [("window", ctypes.c_ulong), ("state", ctypes.c_int), ("kind", ctypes.c_int),
                ("til_or_since", ctypes.c_ulong), ("idle", ctypes.c_ulong), ("eventMask", ctypes.c_ulong)]


class XRRMonitorInfo(ctypes.Structure):
    """One screen, as libXrandr gives it."""
    _fields_ = [("name", ctypes.c_ulong), ("primary", ctypes.c_int), ("automatic", ctypes.c_int),
                ("noutput", ctypes.c_int), ("x", ctypes.c_int), ("y", ctypes.c_int), ("width", ctypes.c_int),
                ("height", ctypes.c_int), ("mwidth", ctypes.c_int), ("mheight", ctypes.c_int),
                ("outputs", ctypes.c_void_p)]


ERROR_HANDLER = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(XErrorEvent))

_x = _xss = _xrandr = None          # the libraries, once loaded (False: not there)
_dpy = None                         # this half's own display, for the thread that runs Tk
_atoms: dict[str, int] = {}
_root = None                        # the app's Tk, from prepare()
_icon = None                        # the windows' icon, kept for as long as it's shown
_lock = None                        # single_instance()'s lock file, held open
_lock_path = _socket_path = ""
_commands = None                    # the socket a second start writes to (single_instance)
_errors: dict[int, list[int]] = {}  # the X errors on the displays whose errors this half takes
_previous_handler = None            # the error handler before this half's (Tk's): every other display's go there
_handler = None
_idle_source: str | None = None     # where idle_ms() found the idle time last ("" once nothing gave it)
_bus = None                         # the Tk thread's own session D-Bus connection, for the idle time (False: none)
_overlays: set[str] = set()         # the windows make_overlay_window() made ordinary ones (on Wayland), by name


def load(name: str, soname: str):
    """A system library by its usual file name, or None."""
    for candidate in (soname, ctypes.util.find_library(name)):
        if candidate:
            try:
                return ctypes.CDLL(candidate)
            except OSError:
                pass
    return None


def x11():
    """libX11, with the types of what this half uses of it, or None."""
    global _x
    if _x is None:
        x = load("X11", "libX11.so.6")
        if x is not None:
            v, d, w, ul, i = ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_int
            for fn, res, args in (
                    ("XOpenDisplay", v, [ctypes.c_char_p]), ("XCloseDisplay", i, [d]),
                    ("XDefaultRootWindow", w, [d]), ("XInternAtom", ul, [d, ctypes.c_char_p, i]),
                    ("XGetWindowProperty", i, [d, w, ul, ctypes.c_long, ctypes.c_long, i, ul,
                                               ctypes.POINTER(ul), ctypes.POINTER(i), ctypes.POINTER(ul),
                                               ctypes.POINTER(ul), ctypes.POINTER(ctypes.c_void_p)]),
                    ("XChangeProperty", i, [d, w, ul, ul, i, i, v, i]), ("XFree", i, [v]),
                    ("XQueryTree", i, [d, w, ctypes.POINTER(w), ctypes.POINTER(w), ctypes.POINTER(v),
                                       ctypes.POINTER(ctypes.c_uint)]),
                    ("XSendEvent", i, [d, w, i, ctypes.c_long, ctypes.POINTER(XEvent)]),
                    ("XFlush", i, [d]), ("XSync", i, [d, i]), ("XPending", i, [d]),
                    ("XNextEvent", i, [d, ctypes.POINTER(XEvent)]), ("XConnectionNumber", i, [d]),
                    ("XKeysymToKeycode", ctypes.c_ubyte, [d, ul]),
                    ("XGrabKey", i, [d, i, ctypes.c_uint, w, i, i, i]), ("XUngrabKey", i, [d, i, ctypes.c_uint, w]),
                    ("XSetErrorHandler", ERROR_HANDLER, [ERROR_HANDLER]),
                    ("XResourceManagerString", ctypes.c_char_p, [d])):
                f = getattr(x, fn)
                f.restype, f.argtypes = res, args
        _x = x or False
    return _x or None


def display():
    """This half's own connection to the X server, for the thread that runs Tk (made the first time), or
    None. Its errors (a window that closed before it was asked about, say) are kept: take_errors()."""
    global _dpy
    if _dpy is None:
        x = x11()
        _dpy = (x.XOpenDisplay(None) if x is not None else None) or False
        if _dpy:
            take_errors(_dpy)
    return _dpy or None


def atom(name: str, dpy=None) -> int:
    """An X11 atom by its name."""
    dpy = dpy or display()
    key = f"{dpy}:{name}"
    if key not in _atoms:
        _atoms[key] = x11().XInternAtom(dpy, name.encode("ascii"), False)
    return _atoms[key]


def numbers(window: int, name: str, dpy=None) -> list[int]:
    """A window's property of 32-bit numbers (atoms, windows, cardinals), or [] when it hasn't one."""
    x, dpy = x11(), dpy or display()
    if x is None or not dpy or not window:
        return []
    kind, fmt, count, after, data = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong(), \
        ctypes.c_void_p()
    if x.XGetWindowProperty(dpy, window, atom(name, dpy), 0, 4096, False, 0, ctypes.byref(kind),
                            ctypes.byref(fmt), ctypes.byref(count), ctypes.byref(after), ctypes.byref(data)) != 0:
        return []
    try:
        if not data.value or fmt.value != 32:
            return []
        # (32-bit numbers come as C longs, sign-extended: 0xFFFFFFFF, "every desktop", would be -1)
        return [v & 0xFFFFFFFF for v in ctypes.cast(data, ctypes.POINTER(ctypes.c_ulong))[:count.value]]
    finally:
        if data.value:
            x.XFree(data)


def set_numbers(window: int, name: str, kind: str | int, values: list[int]) -> None:
    """Give a window a property of 32-bit numbers (of `kind`: an atom's name, or XA_ATOM, XA_CARDINAL)."""
    x, dpy = x11(), display()
    if x is None or not dpy or not window:
        return
    data = (ctypes.c_long * len(values))(*values)
    x.XChangeProperty(dpy, window, atom(name), atom(kind) if isinstance(kind, str) else kind, 32, PROP_REPLACE,
                      data, len(values))
    x.XFlush(dpy)


def root_window(dpy=None) -> int:
    """The screen's root window."""
    return x11().XDefaultRootWindow(dpy or display())


def active_window(dpy=None) -> int:
    """The window the window manager says is in front (_NET_ACTIVE_WINDOW), or 0. On Wayland only X11
    programs' windows count."""
    dpy = dpy or display()
    if not dpy:
        return 0
    found = numbers(root_window(dpy), "_NET_ACTIVE_WINDOW", dpy)
    return found[0] if found else 0


def wrapper(top) -> int:
    """The X11 window a window manager handles for a Tk window: Tk puts each in a window of its own (made here
    if it isn't yet), the toplevel's parent. 0 if there's none."""
    x, dpy = x11(), display()
    if x is None or not dpy:
        return 0
    try:
        top.wm_frame()                  # (makes Tk's wrapper, if it hasn't yet)
        inner = top.winfo_id()
    except tk.TclError:
        return 0
    root, parent, children, count = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p(), ctypes.c_uint()
    if not x.XQueryTree(dpy, inner, ctypes.byref(root), ctypes.byref(parent), ctypes.byref(children),
                        ctypes.byref(count)):
        return 0
    if children.value:
        x.XFree(children)
    return parent.value if parent.value != root.value else 0


def ask_window_manager(window: int, message: str, data: list[int]) -> bool:
    """Ask the window manager for something about a window it handles: an EWMH message (`message`, with up to
    five numbers), sent to the screen's root window, where window managers listen."""
    x, dpy = x11(), display()
    if x is None or not dpy or not window:
        return False
    ev = XEvent()
    ev.xclient.type, ev.xclient.window = CLIENT_MESSAGE, window
    ev.xclient.message_type, ev.xclient.format = atom(message), 32
    for i, value in enumerate(data[:5]):
        ev.xclient.data[i] = value
    x.XSendEvent(dpy, root_window(), False, SUBSTRUCTURE, ctypes.byref(ev))
    x.XFlush(dpy)
    return True


def ask_to_activate(window: int) -> bool:
    """Ask the window manager to put a window in front and give it the keyboard (_NET_ACTIVE_WINDOW, as a
    pager would, which window managers do without asking whether it may steal the focus)."""
    return ask_window_manager(window, "_NET_ACTIVE_WINDOW", [2])      # (2: from a pager)


def take_errors(dpy) -> None:
    """Keep the X errors on one of this half's displays (in _errors[dpy]) instead of letting them through to
    Tk's handler, which would stop the app for an error on a display it doesn't know: a shortcut another
    program has already grabbed is one. Every other display's errors still go to Tk's. (If Tk sets its handler
    after this, it passes the displays it doesn't know to this one, so it's the same either way.)"""
    global _handler, _previous_handler
    if _handler is None:
        def on_error(d, event):
            if d in _errors:
                _errors[d].append(event.contents.error_code)
                del _errors[d][:-16]            # (only the last few matter)
                return 0
            return _previous_handler(d, event) if _previous_handler else 0

        _handler = ERROR_HANDLER(on_error)
        _previous_handler = x11().XSetErrorHandler(_handler)
    _errors[dpy] = []


# ---------------------------------------------------------------- the app's start

def xft_dpi(resources: str) -> float | None:
    """The dots per inch the desktop asks programs to draw at (Xft.dpi, from the X server's resources), or
    None."""
    for line in resources.splitlines():
        key, _, value = line.partition(":")
        if key.strip() == "Xft.dpi":
            try:
                return float(value.strip()) or None
            except ValueError:
                return None
    return None


def set_dpi_aware() -> None:
    """Nothing to do: prepare() sets the size Tk draws at."""


# Tk's own kinds of widget, whose wheel bindings wheel_from_buttons() looks at
TK_CLASSES = ("Text", "Listbox", "Canvas", "Scrollbar", "TScrollbar", "Treeview", "TCombobox", "TSpinbox", "Spinbox",
              "Scale", "TScale", "Entry", "TEntry", "TNotebook", "Menu", "Menubutton", "TMenubutton", "Button",
              "TButton", "Checkbutton", "TCheckbutton", "Radiobutton", "TRadiobutton", "Label", "TLabel", "Frame",
              "TFrame", "Labelframe", "TLabelframe", "Toplevel", "Panedwindow", "TPanedwindow", "Message",
              "TProgressbar")
BUTTONS = ("<Button-4>", "<Button-5>", "<Shift-Button-4>", "<Shift-Button-5>")


def wheel_from_buttons(root) -> list[str]:
    """Tk 8.6 on X11 gives the mouse wheel as buttons 4 and 5, where Windows and Tk 8.7 and later give
    <MouseWheel>, which is what the app listens for. With Tk 8.6 (as the Linux build carries: Ubuntu's), each
    turn of the wheel is made a <MouseWheel> (120 a notch, Shift held or not), so it does what it does on
    Windows: Tk's widgets scroll by their own <MouseWheel> bindings, which they have on X11 too, in place of
    their buttons' (taken away here, or they'd scroll twice), and the app's do the rest. A kind of widget with
    buttons' bindings and no <MouseWheel> ones keeps them, and isn't sent the wheel twice. Which kinds kept
    them."""
    kept = []
    for cls in TK_CLASSES:
        if not any(root.bind_class(cls, b) for b in BUTTONS):
            continue
        if root.bind_class(cls, "<MouseWheel>"):
            for b in BUTTONS:
                root.unbind_class(cls, b)
        else:
            kept.append(cls)

    def turn(e, delta):
        w = e.widget
        if isinstance(w, tk.Misc) and w.winfo_class() not in kept:
            w.event_generate("<MouseWheel>", delta=delta, x=e.x, y=e.y, rootx=e.x_root, rooty=e.y_root,
                             state=e.state)

    root.bind_all("<Button-4>", lambda e: turn(e, 120), add="+")
    root.bind_all("<Button-5>", lambda e: turn(e, -120), add="+")
    return kept


def prefers_light() -> bool:
    """Whether the desktop asks apps to be light: its color-scheme, which GNOME, Cinnamon, Xfce and Budgie keep in
    GSettings. Dark where that isn't there to ask."""
    try:
        said = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
                              capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    return said.returncode == 0 and "dark" not in said.stdout


def prepare(root, icon_path: str, light: bool = False) -> None:
    """Once the app's Tk is made: it draws at the size the desktop asks for (Xft.dpi; 96 dots an inch, as on
    Windows, where it doesn't say), its windows get the app's icon, and with Tk 8.6 the mouse wheel is passed on
    as Windows gives it (wheel_from_buttons())."""
    global _root, _icon
    _root = root
    x, dpy = x11(), display()
    text = x.XResourceManagerString(dpy) if x is not None and dpy else None
    dpi = xft_dpi(text.decode("utf-8", "replace") if text else "") or 96
    root.tk.call("tk", "scaling", dpi / 72)
    png = os.path.splitext(icon_path)[0] + ".png"
    try:
        if not os.path.exists(png):
            from scriptorium.ui.platform import write_icon_png
            write_icon_png(png, 64)
        _icon = tk.PhotoImage(file=png, master=root)
        root.iconphoto(True, _icon)
    except (OSError, tk.TclError):
        pass
    if tk.TkVersion < 8.7:
        wheel_from_buttons(root)


def runtime_path(name: str, ending: str, env=os.environ) -> str:
    """Where this user's copy keeps a small file while it runs: in XDG_RUNTIME_DIR (which only the user can
    read), else in the temporary folder, with the user's number in its name."""
    folder = env.get("XDG_RUNTIME_DIR")
    if folder and os.path.isdir(folder):
        return os.path.join(folder, f"{name}.{ending}")
    return os.path.join(tempfile.gettempdir(), f"{name}-{os.getuid()}.{ending}")


def single_instance(name: str) -> bool:
    """True if no other copy is running: this one holds a lock on a file for as long as it runs (with its
    process id in it), and listens on a socket beside it for what a second start asks (show_running)."""
    import fcntl
    global _lock, _lock_path, _socket_path, _commands
    _lock_path, _socket_path = runtime_path(name, "lock"), runtime_path(name, "socket")
    f = open(_lock_path, "a+", encoding="utf-8")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return False
    f.seek(0)
    f.truncate()
    f.write(str(os.getpid()))
    f.flush()
    _lock = f
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        try:
            os.unlink(_socket_path)     # (left by a copy that didn't close it: the lock says it's gone)
        except FileNotFoundError:
            pass
        s.bind(_socket_path)
        os.chmod(_socket_path, 0o600)
        _commands = s
    except OSError:
        _commands = None
    return True


def show_running(what: str = "show") -> bool:
    """Ask the copy that's already running to show its window, or with "review" or "add" to do what its
    shortcuts do (COMMANDS): a word on its socket, or a signal (SIGUSR1) to show it."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.sendto(what.encode("ascii"), _socket_path)
        return True
    except OSError:
        pass
    try:
        with open(_lock_path, encoding="utf-8") as f:
            pid = int(f.read().strip())
        os.kill(pid, signal.SIGUSR1)
        return True
    except (OSError, ValueError):
        return False


def hotkey_fallback(hk_id: int) -> str:
    """What Settings says for a shortcut that couldn't be had: on Wayland, the command to give the desktop's
    own shortcut for it (on a line of its own)."""
    if not WAYLAND:
        return "none free"
    return f"set a shortcut in your desktop's keyboard settings that runs\n        {command(FLAGS[hk_id])}"


KEYSYMS = {"Backspace": 0xFF08, "Home": 0xFF50, "Left": 0xFF51, "Up": 0xFF52, "Right": 0xFF53, "Down": 0xFF54,
           "PageUp": 0xFF55, "PageDown": 0xFF56, "End": 0xFF57, "Insert": 0xFF63, "Delete": 0xFFFF, "Space": KEY_SPACE}


def hotkey_code(key: str) -> tuple[int, int] | None:
    """(the modifiers, the key's keysym) of a shortcut as core/keys.py writes it; None for one it can't be."""
    held, last = taken_apart(key)
    code = KEYSYMS.get(last) or (ord(last.lower()) if len(last) == 1 else 0xFFBD + int(last[1:]) if last[1:].isdigit() else 0)
    mods = sum(bit for name, bit in (("Ctrl", CONTROL), ("Alt", ALT), ("Shift", SHIFT)) if name in held)
    return (mods, code) if code and mods & (CONTROL | ALT) else None


def command(flag: str) -> str:
    """The command line that starts this copy of the app (or tells it, if it's running) with a flag: the
    `scriptorium` the installer puts on PATH, where it's this one."""
    from scriptorium import startup
    args = [a for a in startup.launch_args() if a != "--tray"]
    on_path = shutil.which("scriptorium")
    if on_path and os.path.realpath(on_path) == os.path.realpath(args[0]):
        args = ["scriptorium"]
    return shlex.join([*args, flag])


# ---------------------------------------------------------------- windows

def handle(tk_widget):
    """The whole window a Tk widget is in: the Tk window itself."""
    return tk_widget.winfo_toplevel()


OVERLAY_STATES = ("_NET_WM_STATE_ABOVE", "_NET_WM_STATE_STICKY", "_NET_WM_STATE_SKIP_TASKBAR",
                  "_NET_WM_STATE_SKIP_PAGER")


def make_overlay_window(hwnd) -> None:
    """The pop-up, made as a window no window manager handles (overrideredirect, as Overlay makes it), never
    takes the keyboard until it's asked to and stays above. On Wayland such a window can't be clicked into, so
    it's an ordinary one there: no title bar, above the others, on every desktop, not in the taskbar, and not
    given the keyboard when it's shown (show_no_activate() asks for that each time)."""
    if not WAYLAND:
        return
    hwnd.overrideredirect(False)
    try:
        hwnd.attributes("-type", "utility")
    except tk.TclError:
        pass
    _overlays.add(str(hwnd))
    w = wrapper(hwnd)
    if w:
        set_numbers(w, "_MOTIF_WM_HINTS", "_MOTIF_WM_HINTS", [2, 0, 0, 0, 0])      # (decorations: none)
        overlay_hints(w)


def overlay_hints(w: int) -> None:
    """What a window manager reads of the pop-up when it's shown: above the others, on every desktop, not in
    the taskbar, and not given the keyboard. (Window managers drop these when a window is hidden.)"""
    set_numbers(w, "_NET_WM_STATE", XA_ATOM, [atom(n) for n in OVERLAY_STATES])
    set_numbers(w, "_NET_WM_DESKTOP", XA_CARDINAL, [0xFFFFFFFF])
    set_numbers(w, "_NET_WM_USER_TIME", XA_CARDINAL, [0])


def ask_overlay_state(w: int) -> None:
    """The same, asked of the window manager for the pop-up once it's shown (as EWMH has it for a window that's
    showing), for window managers that didn't take it from overlay_hints()."""
    add, source = 1, 2
    for first, second in zip(OVERLAY_STATES[::2], OVERLAY_STATES[1::2]):
        ask_window_manager(w, "_NET_WM_STATE", [add, atom(first), atom(second), source])
    ask_window_manager(w, "_NET_WM_DESKTOP", [0xFFFFFFFF, source])


def set_no_activate(hwnd, on: bool) -> None:
    """Nothing to do: on X11 the pop-up only takes the keyboard when asked (activate()); on Wayland clicking
    gives it the keyboard (CLICK_TAKES_KEYBOARD says so)."""


def show_no_activate(hwnd) -> None:
    """Show a window in front of the others without giving it the keyboard. (The pop-up on Wayland: with what
    it asks of the window manager, again each time.)"""
    w = wrapper(hwnd) if str(hwnd) in _overlays else 0
    if w:
        overlay_hints(w)
    hwnd.deiconify()
    hwnd.lift()
    if w:
        hwnd.update_idletasks()
        ask_overlay_state(w)


def hide(hwnd) -> None:
    """Hide a window."""
    hwnd.withdraw()


def rounded_corners(hwnd, border_rgb: tuple[int, int, int] | None = None) -> None:
    """Nothing to do: X11's windows are square."""


def title_bar(win, light: bool = False) -> None:
    """Ask for a dark title bar, or a light one (_GTK_THEME_VARIANT, which GNOME's, Xfce's and others' window managers
    follow)."""
    x, dpy = x11(), display()
    w = wrapper(win) if x is not None and dpy else 0
    if w:
        x.XChangeProperty(dpy, w, atom("_GTK_THEME_VARIANT"), atom("UTF8_STRING"), 8, PROP_REPLACE,
                          b"light" if light else b"dark", 5 if light else 4)
        x.XFlush(dpy)


# ---------------------------------------------------------------- the keyboard, the screen and the user

def foreground():
    """What has the keyboard: one of the app's own windows (its handle), another program's X11 window, or 0
    (on Wayland, a program that isn't an X11 one)."""
    try:
        w = _root.focus_get() if _root is not None else None
    except (KeyError, tk.TclError):
        w = None
    if w is not None:
        return w.winfo_toplevel()
    return active_window()


def activate(hwnd) -> bool:
    """Give the keyboard to what foreground() gave: one of the app's windows or another program's. Whether it
    could be asked."""
    if not hwnd:
        return False
    if isinstance(hwnd, tk.Misc):
        try:
            if not hwnd.winfo_exists():
                return False
            if not hwnd.overrideredirect():         # one the window manager handles: ask it too
                ask_to_activate(wrapper(hwnd))
            hwnd.focus_force()
            return True
        except tk.TclError:
            return False
    return ask_to_activate(hwnd)


def xss_idle_ms() -> int | None:
    """The idle time the X server counts (libXss), or None: also where the server hasn't the extension, as
    XWayland may not. (On Wayland it counts only X11 programs' keys.)"""
    global _xss
    dpy = display()
    if _xss is None and dpy:
        lib = load("Xss", "libXss.so.1")
        if lib is not None:
            lib.XScreenSaverAllocInfo.restype = ctypes.POINTER(XScreenSaverInfo)
            lib.XScreenSaverQueryInfo.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(XScreenSaverInfo)]
            lib.XScreenSaverQueryExtension.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int),
                                                       ctypes.POINTER(ctypes.c_int)]
            events, errors = ctypes.c_int(), ctypes.c_int()
            if not lib.XScreenSaverQueryExtension(dpy, ctypes.byref(events), ctypes.byref(errors)):
                lib = None              # (asked anyway, Xlib would complain each time)
        _xss = lib or False
    if not _xss or not dpy:
        return None
    info = _xss.XScreenSaverAllocInfo()
    try:
        if not _xss.XScreenSaverQueryInfo(dpy, root_window(), info):
            return None
        return int(info.contents.idle)
    finally:
        x11().XFree(info)


# Where a Wayland desktop says how long it's been idle, in milliseconds, on D-Bus: GNOME's, then KDE's
# (the name, the object, the interface, the method)
IDLE_SOURCES = {
    "gnome": ("org.gnome.Mutter.IdleMonitor", "/org/gnome/Mutter/IdleMonitor/Core", "org.gnome.Mutter.IdleMonitor",
              "GetIdletime"),
    "kde": ("org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver", "GetSessionIdleTime"),
}


def gdbus_number(output: str) -> int | None:
    """The number in gdbus's answer, such as "(uint64 5231,)"."""
    digits = "".join(c if c.isdigit() else " " for c in output.replace("uint64", "").replace("uint32", "")).split()
    return int(digits[0]) if digits else None


def ask_idle(source: str) -> int | None:
    """Ask one of IDLE_SOURCES: over the session's D-Bus with jeepney (on a connection of the Tk thread's own),
    or with gdbus where jeepney isn't there (running from the sources). None if it doesn't answer."""
    global _bus
    name, path, interface, method = IDLE_SOURCES[source]
    if _bus is None:
        try:
            from jeepney.io.blocking import open_dbus_connection
            _bus = open_dbus_connection(bus="SESSION")
        except Exception:  # noqa: BLE001  (no jeepney, no D-Bus)
            _bus = False
    if _bus:
        from jeepney import DBusAddress, MessageType, new_method_call
        try:
            reply = _bus.send_and_get_reply(new_method_call(DBusAddress(path, name, interface), method), timeout=0.5)
        except Exception:  # noqa: BLE001
            return None
        ok = reply.header.message_type == MessageType.method_return and reply.body
        return int(reply.body[0]) if ok else None
    if not shutil.which("gdbus"):
        return None
    try:
        done = subprocess.run(["gdbus", "call", "--session", "--dest", name, "--object-path", path, "--method",
                               f"{interface}.{method}"], capture_output=True, text=True, timeout=1)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return gdbus_number(done.stdout) if done.returncode == 0 else None


def wayland_idle_ms() -> int | None:
    """How long a Wayland desktop says it's been idle (GNOME's or KDE's), or None. The one that answers is
    remembered; if neither does, they're not asked again."""
    global _idle_source
    if _idle_source == "":
        return None
    for source in ([_idle_source] if _idle_source else list(IDLE_SOURCES)):
        ms = ask_idle(source)
        if ms is not None:
            _idle_source = source
            return ms
    if _idle_source is None:
        _idle_source = ""
    return None


def idle_ms() -> int:
    """How many milliseconds ago a key or the mouse was last used, in any program, where the system says
    (NOT_KNOWN where it doesn't)."""
    ms = wayland_idle_ms() if WAYLAND else None
    if ms is None:
        ms = xss_idle_ms()
    return NOT_KNOWN if ms is None else ms


def foreground_is_fullscreen() -> bool:
    """Whether the window in front is full screen. (On Wayland only an X11 program's can be seen.)"""
    window = active_window()
    return bool(window) and atom("_NET_WM_STATE_FULLSCREEN") in numbers(window, "_NET_WM_STATE")


def monitors() -> list[tuple[bool, int, int, int, int]]:
    """The screens as libXrandr gives them: (whether it's the main one, left, top, right, bottom)."""
    global _xrandr
    if _xrandr is None:
        lib = load("Xrandr", "libXrandr.so.2")
        if lib is not None:
            lib.XRRGetMonitors.restype = ctypes.POINTER(XRRMonitorInfo)
            lib.XRRGetMonitors.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
            lib.XRRFreeMonitors.argtypes = [ctypes.POINTER(XRRMonitorInfo)]
        _xrandr = lib or False
    dpy = display()
    if not _xrandr or not dpy:
        return []
    count = ctypes.c_int()
    found = _xrandr.XRRGetMonitors(dpy, root_window(), True, ctypes.byref(count))
    if not found:
        return []
    try:
        return [(bool(m.primary), m.x, m.y, m.x + m.width, m.y + m.height) for m in found[:count.value]]
    finally:
        _xrandr.XRRFreeMonitors(found)


def main_work_area(screens: list[tuple[bool, int, int, int, int]], workarea: list[int],
                   whole: tuple[int, int]) -> tuple[int, int, int, int]:
    """(left, top, right, bottom) of the main screen, less the panels where the window manager says
    (_NET_WORKAREA, which spans every screen), from what monitors() gave and the whole screen's size."""
    main = next((s[1:] for s in screens if s[0]), screens[0][1:] if screens else (0, 0, *whole))
    if len(workarea) >= 4:
        x, y, w, h = workarea[:4]
        free = (max(main[0], x), max(main[1], y), min(main[2], x + w), min(main[3], y + h))
        if free[0] < free[2] and free[1] < free[3]:
            return free
    return main


def work_area_of_main_monitor() -> tuple[int, int, int, int]:
    """(left, top, right, bottom) of the main screen, less the panels."""
    whole = (_root.winfo_screenwidth(), _root.winfo_screenheight()) if _root is not None else (1920, 1080)
    if display() is None:
        return 0, 0, *whole
    return main_work_area(monitors(), numbers(root_window(), "_NET_WORKAREA"), whole)


def work_area_in_use() -> tuple[int, int, int, int]:
    """The same of the screen that the mouse is on. (Wayland doesn't say which window has the keyboard.)"""
    if display() is None or _root is None:
        return work_area_of_main_monitor()
    x, y = _root.winfo_pointerxy()
    screens = [(left <= x < right and top <= y < bottom, left, top, right, bottom)
               for _, left, top, right, bottom in monitors()]
    if not any(s[0] for s in screens):
        return work_area_of_main_monitor()
    return main_work_area(screens, numbers(root_window(), "_NET_WORKAREA"),
                          (_root.winfo_screenwidth(), _root.winfo_screenheight()))


def font_folders() -> list[str]:
    """Where the files of the fonts are: everybody's, and your own."""
    return ["/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.local/share/fonts"), os.path.expanduser("~/.fonts")]


def open_path(target: str) -> None:
    """Open a folder in the file manager, or a file or a web address in the program the desktop has for it."""
    subprocess.Popen(["xdg-open", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


# ---------------------------------------------------------------- the global shortcuts (X11)

class Keys:
    """The global shortcuts on an X11 session: grabbed from the X server on a display of their own (an error
    there, such as a shortcut another program has, is kept: take_errors()). They're read on Tk's own thread,
    when the X server has sent something (a Tk file handler): Xlib isn't safe to use from two threads unless
    it's been told so before Tk opened its display, as libX11 1.8 and later do by themselves and older ones
    don't. Each key press is put on the app's events as ("hotkey", id, the window in front)."""

    def __init__(self, events: queue.Queue, root):
        self.events, self.root = events, root
        self.dpy = None
        self.fd = None
        self.grabbed: dict[tuple[int, int], int] = {}      # (keycode, modifiers) -> hotkey id
        self.names: dict[int, str] = {}

    def register(self, chosen: dict[int, str] | None = None) -> dict[int, str]:
        """Grab each action's first free shortcut, or the one that was `chosen` for it ("" for none); {hotkey id: its name}."""
        x = x11()
        self.dpy = x.XOpenDisplay(None) if x is not None else None
        if not self.dpy:
            return {}
        take_errors(self.dpy)
        root = x.XDefaultRootWindow(self.dpy)
        for hk_id, usual in HOTKEYS.items():
            mine = (chosen or {}).get(hk_id)
            its = hotkey_code(mine) if mine else None
            for mods, keysym, name in usual if mine is None else [(*its, mine)] if its else []:
                code = x.XKeysymToKeycode(self.dpy, keysym)
                if not code:
                    continue
                _errors[self.dpy].clear()
                for lock in LOCKS:
                    x.XGrabKey(self.dpy, code, mods | lock, root, False, GRAB_ASYNC, GRAB_ASYNC)
                x.XSync(self.dpy, False)
                if _errors[self.dpy]:                       # another program has it
                    for lock in LOCKS:
                        x.XUngrabKey(self.dpy, code, mods | lock, root)
                    x.XSync(self.dpy, False)
                    continue
                self.grabbed[(code, mods)] = hk_id
                self.names[hk_id] = name
                break
        self.fd = x.XConnectionNumber(self.dpy)
        self.root.tk.createfilehandler(self.fd, tk.READABLE, lambda *a: self.read())
        self.read()
        return self.names

    def read(self):
        """Pass on the key presses the X server has sent: all of them, as Xlib may have read some already."""
        x = x11()
        ev = XEvent()
        while self.dpy and x.XPending(self.dpy):
            x.XNextEvent(self.dpy, ctypes.byref(ev))
            if ev.type == KEY_PRESS:
                key = (ev.xkey.keycode, ev.xkey.state & (CONTROL | SHIFT | ALT))
                if key in self.grabbed:
                    self.events.put(("hotkey", self.grabbed[key], active_window(self.dpy)))

    def stop(self):
        """Let go of the shortcuts and close the display."""
        if not self.dpy:
            return
        x = x11()
        try:
            self.root.tk.deletefilehandler(self.fd)
        except tk.TclError:
            pass
        root = x.XDefaultRootWindow(self.dpy)
        for code, mods in self.grabbed:
            for lock in LOCKS:
                x.XUngrabKey(self.dpy, code, mods | lock, root)
        x.XSync(self.dpy, False)
        _errors.pop(self.dpy, None)
        x.XCloseDisplay(self.dpy)
        self.dpy = None
        self.grabbed, self.names = {}, {}


# ---------------------------------------------------------------- the tray icon (D-Bus)

ITEM_PATH, MENU_PATH = "/StatusNotifierItem", "/MenuBar"
SNI = "org.kde.StatusNotifierItem"
WATCHER = "org.kde.StatusNotifierWatcher"
DBUSMENU = "com.canonical.dbusmenu"
PROPERTIES = "org.freedesktop.DBus.Properties"
SEPARATOR_IDS = 1000                # a separator's id in the menu: this, plus its place


def argb(rows) -> bytes:
    """An icon's pixels (rows of (red, green, blue, opacity)) as a StatusNotifierItem wants them: ARGB, a byte
    each, from the top left."""
    return bytes(v for row in rows for r, g, b, a in row for v in (a, r, g, b))


def menu_entries(items: list) -> list[tuple[int, dict]]:
    """A Shell's menu_items as dbusmenu's items: (id, properties), separators included."""
    out = []
    for place, item in enumerate(items):
        if item is None:
            out.append((SEPARATOR_IDS + place, {"type": ("s", "separator")}))
            continue
        cmd, label = item
        title, _, keys = label.partition("\t")
        text = f"{title}   ({keys})" if keys else title
        out.append((cmd, {"label": ("s", text.replace("_", "__")), "enabled": ("b", True),
                          "visible": ("b", True)}))
    return out


def menu_layout(items: list) -> tuple:
    """The menu as dbusmenu's GetLayout gives it: the top item, with every entry under it."""
    return (0, {"children-display": ("s", "submenu")},
            [("(ia{sv}av)", (i, props, [])) for i, props in menu_entries(items)])


INTROSPECTION = """<!DOCTYPE node PUBLIC "-//freedesktop//DTD D-BUS Object Introspection 1.0//EN"
"http://www.freedesktop.org/standards/dbus/1.0/introspect.dtd">
<node>
 <interface name="org.kde.StatusNotifierItem">
  <method name="Activate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
  <method name="SecondaryActivate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
  <method name="ContextMenu"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
  <method name="Scroll"><arg type="i" direction="in"/><arg type="s" direction="in"/></method>
  <signal name="NewToolTip"/>
  <property name="Category" type="s" access="read"/><property name="Id" type="s" access="read"/>
  <property name="Title" type="s" access="read"/><property name="Status" type="s" access="read"/>
  <property name="WindowId" type="i" access="read"/><property name="IconName" type="s" access="read"/>
  <property name="IconPixmap" type="a(iiay)" access="read"/>
  <property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
  <property name="ItemIsMenu" type="b" access="read"/><property name="Menu" type="o" access="read"/>
 </interface>
 <interface name="com.canonical.dbusmenu">
  <method name="GetLayout"><arg type="i" direction="in"/><arg type="i" direction="in"/>
   <arg type="as" direction="in"/><arg type="u" direction="out"/><arg type="(ia{sv}av)" direction="out"/></method>
  <method name="GetGroupProperties"><arg type="ai" direction="in"/><arg type="as" direction="in"/>
   <arg type="a(ia{sv})" direction="out"/></method>
  <method name="Event"><arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="in"/>
   <arg type="u" direction="in"/></method>
  <method name="AboutToShow"><arg type="i" direction="in"/><arg type="b" direction="out"/></method>
  <signal name="LayoutUpdated"><arg type="u"/><arg type="i"/></signal>
  <property name="Version" type="u" access="read"/><property name="Status" type="s" access="read"/>
 </interface>
</node>"""


class StatusIcon:
    """The tray icon: a StatusNotifierItem, with its menu by dbusmenu, on the session's D-Bus (with jeepney).
    The connection is used only on its own thread; the Shell passes changes to it through `outbox`. It's
    registered with the desktop's tray (the StatusNotifierWatcher) whenever one is there, at the start or
    later (a tray that starts after the app, or starts again)."""

    def __init__(self, shell):
        self.shell = shell
        self.outbox: queue.Queue = queue.Queue()
        self.revision = 1
        self.shown = threading.Event()  # a tray is there to show it
        self.stopping = threading.Event()
        self.name = f"org.kde.StatusNotifierItem-{os.getpid()}-1"
        self.conn = None
        self.thread = None
        from scriptorium.ui.platform import icon_pixels
        self.pixmaps = [(s, s, argb(icon_pixels(s))) for s in (22, 32, 48)]

    def start(self) -> bool:
        """Connect, take the item's name, and start answering. False where there's no jeepney or no session
        D-Bus."""
        try:
            from jeepney import MatchRule
            from jeepney.bus_messages import message_bus
            from jeepney.io.blocking import open_dbus_connection
            conn = open_dbus_connection(bus="SESSION")
        except Exception:  # noqa: BLE001  (no jeepney, no D-Bus: no tray icon)
            return False
        try:
            conn.send_and_get_reply(message_bus.RequestName(self.name, 4), timeout=2)     # (4: don't queue)
            rule = MatchRule(type="signal", sender="org.freedesktop.DBus", interface="org.freedesktop.DBus",
                             member="NameOwnerChanged", path="/org/freedesktop/DBus")
            rule.add_arg_condition(0, WATCHER)
            conn.send_and_get_reply(message_bus.AddMatch(rule), timeout=2)
            there = conn.send_and_get_reply(message_bus.NameHasOwner(WATCHER), timeout=2).body[0]
        except Exception:  # noqa: BLE001
            conn.close()
            return False
        self.conn = conn
        if there:
            self.register()
        self.thread = threading.Thread(target=self.run, name="Scriptorium tray", daemon=True)
        self.thread.start()
        return True

    def register(self):
        """Tell the desktop's tray the item is here."""
        from jeepney import DBusAddress, new_method_call
        watcher = DBusAddress("/StatusNotifierWatcher", WATCHER, WATCHER)
        self.conn.send(new_method_call(watcher, "RegisterStatusNotifierItem", "s", (self.name,)))
        self.shown.set()

    def run(self):
        """Answer the tray, and send what the Shell puts on the outbox, until stop()."""
        from jeepney import HeaderFields, MessageType
        while not self.stopping.is_set():
            try:
                msg = self.conn.receive(timeout=0.2)
            except TimeoutError:
                msg = None
            except Exception:  # noqa: BLE001  (the bus went away)
                break
            if msg is not None:
                kind = msg.header.message_type
                if kind == MessageType.method_call:
                    self.answer(msg)
                elif kind == MessageType.signal and msg.header.fields.get(HeaderFields.member) == \
                        "NameOwnerChanged" and msg.body[0] == WATCHER:
                    if msg.body[2]:
                        self.register()             # a tray came (again)
                    else:
                        self.shown.clear()
            self.send_outbox()
        try:
            self.conn.close()
        except Exception:  # noqa: BLE001
            pass

    def send_outbox(self):
        """Send what the Shell asked for: the menu's or the tooltip's change, a notification."""
        from jeepney import DBusAddress, new_method_call, new_signal
        while True:
            try:
                what = self.outbox.get_nowait()
            except queue.Empty:
                return
            if what[0] == "menu":
                self.revision += 1
                self.conn.send(new_signal(DBusAddress(MENU_PATH, interface=DBUSMENU), "LayoutUpdated", "ui",
                                          (self.revision, 0)))
            elif what[0] == "tip":
                self.conn.send(new_signal(DBusAddress(ITEM_PATH, interface=SNI), "NewToolTip"))
            elif what[0] == "notify":
                notifications = DBusAddress("/org/freedesktop/Notifications", "org.freedesktop.Notifications",
                                            "org.freedesktop.Notifications")
                self.conn.send(new_method_call(notifications, "Notify", "susssasa{sv}i",
                                               ("Scriptorium", 0, "", what[1], what[2], [], {}, -1)))

    def properties(self, path: str) -> dict:
        """The item's or the menu's properties, as D-Bus variants."""
        if path == MENU_PATH:
            return {"Version": ("u", 3), "TextDirection": ("s", "ltr"), "Status": ("s", "normal"),
                    "IconThemePath": ("as", [])}
        return {"Category": ("s", "ApplicationStatus"), "Id": ("s", "scriptorium"), "Title": ("s", "Scriptorium"),
                "Status": ("s", "Active"), "WindowId": ("i", 0), "IconName": ("s", ""),
                "IconPixmap": ("a(iiay)", self.pixmaps), "OverlayIconName": ("s", ""),
                "OverlayIconPixmap": ("a(iiay)", []), "AttentionIconName": ("s", ""),
                "AttentionIconPixmap": ("a(iiay)", []), "AttentionMovieName": ("s", ""),
                "ToolTip": ("(sa(iiay)ss)", ("", [], "Scriptorium", self.shell.tip)), "ItemIsMenu": ("b", False),
                "Menu": ("o", MENU_PATH), "IconThemePath": ("s", "")}

    def answer(self, msg):
        """Answer a call from the tray (or anyone) to the item or its menu."""
        from jeepney import HeaderFields, new_error, new_method_return
        fields, body = msg.header.fields, msg.body
        path, interface, member = (fields.get(HeaderFields.path), fields.get(HeaderFields.interface),
                                   fields.get(HeaderFields.member))
        put = self.shell.events.put
        reply = None
        if path not in (ITEM_PATH, MENU_PATH):
            reply = new_error(msg, "org.freedesktop.DBus.Error.UnknownObject")
        elif interface == PROPERTIES and member in ("Get", "GetAll"):
            props = self.properties(path)
            if member == "GetAll":
                reply = new_method_return(msg, "a{sv}", (props,))
            elif body[1] in props:
                reply = new_method_return(msg, "v", (props[body[1]],))
            else:
                reply = new_error(msg, "org.freedesktop.DBus.Error.UnknownProperty")
        elif member == "Introspect":
            reply = new_method_return(msg, "s", (INTROSPECTION,))
        elif member == "Ping":
            reply = new_method_return(msg)
        elif path == ITEM_PATH:
            if member in ("Activate", "SecondaryActivate"):
                put(("tray_click",))
            if member in ("Activate", "SecondaryActivate", "ContextMenu", "Scroll", "ProvideXdgActivationToken"):
                reply = new_method_return(msg)
        else:
            items = menu_entries(list(self.shell.menu_items))
            commands = {i for i, props in items if "type" not in props}
            if member == "GetLayout":
                reply = new_method_return(msg, "u(ia{sv}av)", (self.revision, menu_layout(self.shell.menu_items)))
            elif member == "GetGroupProperties":
                wanted = set(body[0])
                reply = new_method_return(msg, "a(ia{sv})", ([(i, p) for i, p in items if not wanted or i in wanted],))
            elif member == "GetProperty":
                props = dict(items).get(body[0], {})
                reply = (new_method_return(msg, "v", (props[body[1]],)) if body[1] in props
                         else new_error(msg, "org.freedesktop.DBus.Error.InvalidArgs"))
            elif member in ("Event", "EventGroup"):
                for item_id, event, *_ in ([body] if member == "Event" else body[0]):
                    if event == "clicked" and item_id in commands:
                        put(("menu", item_id))
                reply = new_method_return(msg) if member == "Event" else new_method_return(msg, "ai", ([],))
            elif member == "AboutToShow":
                reply = new_method_return(msg, "b", (False,))
            elif member == "AboutToShowGroup":
                reply = new_method_return(msg, "aiai", ([], []))
        if reply is None:
            reply = new_error(msg, "org.freedesktop.DBus.Error.UnknownMethod")
        try:
            self.conn.send(reply)
        except Exception:  # noqa: BLE001
            pass

    def stop(self):
        """Take the icon away (closing the connection does) and end the thread."""
        self.stopping.set()


# ---------------------------------------------------------------- the shell

class Shell:
    """The tray icon, the global shortcuts and a second start's requests, as windows.py's Shell. What happens is
    put on `events` for the app's Tk loop (the app's `root` is needed for the shortcuts):
      ("hotkey", id, foreground)   ("tray_click",)   ("menu", id)   ("hotkeys",) once set_hotkeys() is done
    `hotkey_names` maps each hotkey id to the shortcut that was registered (missing if every candidate was
    taken, and always on Wayland: hotkey_fallback() says what then). `menu_items` is a list of (id, label) or
    None for a separator; it may be replaced at any time. `has_icon`: whether a tray shows the icon.

    The shortcuts (X11 sessions) are read on Tk's thread (Keys); the tray icon (with jeepney and a session
    D-Bus) and the socket a second start writes to (single_instance()) each have a thread of their own."""

    def __init__(self, events: queue.Queue, icon_path: str, tip: str, root=None):
        self.events, self.icon_path, self.tip, self.root = events, icon_path, tip, root
        self._menu_items: list = []
        self.default_item = 0
        self.hotkey_names: dict[int, str] = {}
        self.ready = threading.Event()
        self.keys = None                # Keys, on X11
        self.tray = None                # StatusIcon, where there's a D-Bus
        self.stopping = threading.Event()
        self.threads: list[threading.Thread] = []

    @property
    def menu_items(self) -> list:
        """The icon's menu: (id, label) or None for a line between items."""
        return self._menu_items

    @menu_items.setter
    def menu_items(self, items: list) -> None:
        """New items: the tray is told the menu changed."""
        self._menu_items = list(items)
        if self.tray is not None:
            self.tray.outbox.put(("menu",))

    @property
    def has_icon(self) -> bool:
        """Whether a tray shows the app's icon (where it doesn't, closing the window can't leave it there)."""
        return self.tray is not None and self.tray.shown.is_set()

    def start(self) -> None:
        """Grab the shortcuts (on X11), put up the tray icon, and listen for a second start."""
        try:
            signal.signal(signal.SIGUSR1, lambda *a: self.events.put(("tray_click",)))     # show_running()
        except (ValueError, OSError, AttributeError):
            pass
        if _commands is not None:
            t = threading.Thread(target=self._listen, name="Scriptorium commands", daemon=True)
            t.start()
            self.threads.append(t)
        if not WAYLAND and self.root is not None:
            self.keys = Keys(self.events, self.root)
            try:
                self.hotkey_names = self.keys.register()
            except (OSError, AttributeError, tk.TclError):      # no X server we can reach: no shortcuts
                self.keys = None
        tray = StatusIcon(self)
        if tray.start():
            self.tray = tray
        self.ready.set()

    def _listen(self):
        _commands.settimeout(0.25)
        while not self.stopping.is_set():
            try:
                word = _commands.recv(64).decode("ascii", "replace").strip()
            except (TimeoutError, socket.timeout):
                continue
            except OSError:
                return
            if word in COMMANDS:
                self.events.put(COMMANDS[word])

    def join(self, timeout: float | None = None) -> None:
        """Wait for the threads to end, after stop()."""
        for t in self.threads + ([self.tray.thread] if self.tray is not None and self.tray.thread else []):
            t.join(timeout)

    # on the thread that runs Tk --------------------------------------------
    def set_hotkeys(self, mine: dict[int, str]):
        """Have these shortcuts in place of the usual ones, by their ids, each as core/keys.py writes it, or "" for none.
        ("hotkeys",) comes once it's done, and hotkey_names has those that could be had. (On Wayland the desktop has
        them: nothing changes.)"""
        if self.keys is not None:
            self.keys.stop()
            try:
                self.hotkey_names = self.keys.register(mine)
            except (OSError, AttributeError, tk.TclError):
                self.hotkey_names = {}
        self.events.put(("hotkeys",))

    def set_tip(self, tip: str):
        """Change the tray icon's tooltip."""
        self.tip = tip
        if self.tray is not None:
            self.tray.outbox.put(("tip",))

    def balloon(self, title: str, text: str):
        """Show a notification: through the tray's D-Bus, or notify-send."""
        if self.tray is not None:
            self.tray.outbox.put(("notify", title, text))
            return
        if shutil.which("notify-send"):
            try:
                subprocess.Popen(["notify-send", "-a", "Scriptorium", title, text], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
            except OSError:
                pass

    def stop(self):
        """Take the icon away, let go of the shortcuts, and stop listening (and asking the desktop for the idle
        time)."""
        global _bus
        self.stopping.set()
        for part in (self.keys, self.tray):
            if part is not None:
                part.stop()
        if _bus:
            _bus.close()
            _bus = None
        if _commands is not None:
            try:
                os.unlink(_socket_path)
            except OSError:
                pass
