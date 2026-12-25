"""The Mac half of ui/platform: the menu-bar icon (a Mac's tray), the global shortcuts, the pop-up over other
apps, focus, idle and fullscreen detection, and starting only one copy.

windows.py has the same functions and classes (ui/platform/__init__.py lists them); the rest of the app
reaches them as `system`. Written for macOS 11 or later, with Tk 8.6 or later, it uses:

  - PyObjC's AppKit, when it's there (the Mac build carries it), for the menu-bar icon, the pop-up's window,
    the app in front and the screen. Without it the app still runs, with no menu-bar icon: the Dock's icon
    opens the window;
  - Carbon's RegisterEventHotKey, through ctypes, for the global shortcuts, which needs no permission;
  - CoreGraphics, through ctypes, for how long the keyboard and mouse have been idle.

None of them is touched when this is imported, so it can be imported, documented and in part tested on
Windows. A window's handle here is its NSWindow (or the Tk window itself, without PyObjC), and foreground()
gives one of the app's own windows or another app's process id.

This half hasn't been run on a Mac yet: docs/mac.md says what to try first.
"""
from __future__ import annotations

import ctypes
import os
import queue
import signal
import subprocess
import tempfile
import threading
import tkinter as tk

from scriptorium.core.keys import taken_apart

NAME = "Mac"                        # the system, as Settings names its section
TRAY = "the menu bar"               # where the app's icon is
TRAY_QUIT = "Click its icon there to quit."
CLICK_TAKES_KEYBOARD = True         # clicking the pop-up makes the app the active one (see Overlay.close)
HOTKEY_REVIEW, HOTKEY_ADD = 1, 2

# Carbon's key codes and modifier bits
KEY_SPACE, KEY_R, KEY_N = 49, 15, 45
CMD, SHIFT, OPTION, CONTROL = 1 << 8, 1 << 9, 1 << 11, 1 << 12
# For each action, the first shortcut no other app has claimed is used. (Not Ctrl+Option+Space, as on
# Windows: macOS switches keyboards with it.)
HOTKEYS = {
    HOTKEY_REVIEW: [(CONTROL | OPTION, KEY_R, "Ctrl+Option+R"),
                    (CONTROL | SHIFT | OPTION, KEY_SPACE, "Ctrl+Shift+Option+Space"),
                    (CONTROL | SHIFT | OPTION, KEY_R, "Ctrl+Shift+Option+R")],
    HOTKEY_ADD: [(CONTROL | OPTION, KEY_N, "Ctrl+Option+N"),
                 (CONTROL | SHIFT | OPTION, KEY_N, "Ctrl+Shift+Option+N")],
}

# where each key is on the keyboard (Carbon goes by the place: these are a US keyboard's letters)
CODES = {**dict(zip("ASDFHGZXCV", range(10))), "B": 11, "Q": 12, "W": 13, "E": 14, "R": 15, "Y": 16, "T": 17, "1": 18, "2": 19,
         "3": 20, "4": 21, "6": 22, "5": 23, "=": 24, "+": 24, "9": 25, "7": 26, "-": 27, "8": 28, "0": 29, "]": 30, "O": 31,
         "U": 32, "[": 33, "I": 34, "P": 35, "L": 37, "J": 38, "'": 39, "K": 40, ";": 41, "\\": 42, ",": 43, "/": 44, "N": 45,
         "M": 46, ".": 47, "`": 50, "Space": 49, "Backspace": 51, "F1": 122, "F2": 120, "F3": 99, "F4": 118, "F5": 96,
         "F6": 97, "F7": 98, "F8": 100, "F9": 101, "F10": 109, "F11": 103, "F12": 111, "Home": 115, "PageUp": 116,
         "Delete": 117, "End": 119, "PageDown": 121, "Left": 123, "Right": 124, "Down": 125, "Up": 126}

CARBON = "/System/Library/Frameworks/Carbon.framework/Carbon"
CORE_GRAPHICS = "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
HOT_KEY_PRESSED = 5                 # kEventHotKeyPressed
HOT_KEY_EXCLUSIVE = 1               # kEventHotKeyExclusive: fail if another app has the shortcut
COMBINED_SESSION_STATE = 0          # kCGEventSourceStateCombinedSessionState
ANY_INPUT_EVENT = 0xFFFFFFFF        # kCGAnyInputEventType
FULL_SCREEN, HIDE_MENU_BAR = 1 << 10, 1 << 3        # NSApplicationPresentationOptions
ACTIVATE_IGNORING_OTHER_APPS = 1 << 1               # NSApplicationActivateIgnoringOtherApps


def fourcc(code: str) -> int:
    """One of Carbon's four-letter codes, as the number it stands for."""
    return int.from_bytes(code.encode("ascii"), "big")


class EventHotKeyID(ctypes.Structure):
    """Carbon's name for a shortcut: four letters for the app, and a number."""
    _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]


class EventTypeSpec(ctypes.Structure):
    """Carbon's kind of event to listen for."""
    _fields_ = [("eventClass", ctypes.c_uint32), ("eventKind", ctypes.c_uint32)]


HANDLER = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)

_appkit = None
_root = None                        # the app's Tk, from prepare()
_icon = None                        # the Dock's picture, kept for as long as it's shown
_lock = None                        # single_instance()'s lock file, held open
_lock_path = ""
_idle = None                        # CoreGraphics' function, once loaded
_shell = None                       # the running Shell, for the menu's target
_Target = None


def appkit():
    """PyObjC's AppKit, or None when PyObjC isn't installed (see the top of this file)."""
    global _appkit
    if _appkit is None:
        try:
            import AppKit
        except ImportError:
            AppKit = False
        _appkit = AppKit
    return _appkit or None


def is_tk(hwnd) -> bool:
    """Whether a handle is a Tk window (as handle() gives without PyObjC) rather than an NSWindow."""
    return isinstance(hwnd, tk.Misc)


# ---------------------------------------------------------------- the app's start

def set_dpi_aware() -> None:
    """Nothing to do: a Mac draws Tk sharp on any screen."""


def prefers_light() -> bool:
    """Whether the Mac is in its light appearance: macOS keeps the other's name (Dark), and nothing for the
    light one."""
    try:
        said = subprocess.run(["/usr/bin/defaults", "read", "-g", "AppleInterfaceStyle"], capture_output=True,
                              text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    return said.stdout.strip() != "Dark"


def prepare(root, icon_path: str, light: bool = False) -> None:
    """Once the app's Tk is made: Tk counts 96 pixels an inch, as on Windows (a Mac's Tk counts 72, which would
    make every font and gap a quarter smaller than the app was laid out for); the app's windows are dark, or
    light, title bars too; and, with Pillow, the Dock shows the app's icon when it's run from the sources."""
    global _root, _icon
    _root = root
    root.tk.call("tk", "scaling", 96 / 72)
    ak = appkit()
    if ak is not None:
        ak.NSApplication.sharedApplication().setAppearance_(
            ak.NSAppearance.appearanceNamed_(ak.NSAppearanceNameAqua if light else ak.NSAppearanceNameDarkAqua))
    try:
        from PIL import Image, ImageTk
        _icon = ImageTk.PhotoImage(Image.open(icon_path), master=root)
        root.iconphoto(True, _icon)
    except (ImportError, OSError, tk.TclError):
        pass


def single_instance(name: str) -> bool:
    """True if no other copy is running: this one holds a lock on a file in the user's temporary folder for as
    long as it runs, and writes its process id in it."""
    import fcntl
    global _lock, _lock_path
    _lock_path = os.path.join(tempfile.gettempdir(), f"{name}.lock")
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
    return True


def show_running(what: str = "show") -> bool:
    """Ask the copy that's already running to show its window: a signal (SIGUSR1) to the process its lock file
    names. (Opening the app again from the Finder or the Dock needs no help: macOS tells the running copy.) It's
    shown whatever `what` asks: a Mac's own shortcuts do the rest."""
    try:
        with open(_lock_path, encoding="utf-8") as f:
            pid = int(f.read().strip())
        os.kill(pid, signal.SIGUSR1)
        return True
    except (OSError, ValueError):
        return False


def hotkey_fallback(hk_id: int) -> str:
    """What Settings says for a shortcut that couldn't be had: every choice was taken by another app."""
    return "none free"


def hotkey_code(key: str) -> tuple[int, int] | None:
    """(the modifiers, the key's code) of a shortcut as core/keys.py writes it, for Carbon; None for one it can't be. Its Ctrl
    is Ctrl here, and not Cmd, which is for the menus of the app in front."""
    held, last = taken_apart(key)
    mods = sum(bit for name, bit in (("Ctrl", CONTROL), ("Alt", OPTION), ("Shift", SHIFT)) if name in held)
    return (mods, CODES[last]) if last in CODES and mods & (CONTROL | OPTION) else None


# ---------------------------------------------------------------- windows

def handle(tk_widget):
    """The NSWindow of the whole window a Tk widget is in (the Tk window itself, without PyObjC). Tk doesn't
    say which NSWindow is a window's, so it's found by its title, set for a moment to one of its own."""
    top = tk_widget.winfo_toplevel()
    ak = appkit()
    if ak is None:
        return top
    top.update_idletasks()
    title = top.title()
    mark = f"scriptorium-window-{id(top)}"
    top.title(mark)
    top.update_idletasks()
    found = next((w for w in ak.NSApplication.sharedApplication().windows() if str(w.title()) == mark), None)
    top.title(title)
    return top if found is None else found


def make_overlay_window(hwnd) -> None:
    """Keep the pop-up showing when another app is active, on every desktop (Space), and beside a full-screen
    app. (Tk's -topmost already keeps it above other apps' windows.)"""
    ak = appkit()
    if ak is None or is_tk(hwnd):
        return
    hwnd.setHidesOnDeactivate_(False)
    hwnd.setCollectionBehavior_(ak.NSWindowCollectionBehaviorCanJoinAllSpaces
                             | ak.NSWindowCollectionBehaviorFullScreenAuxiliary)


def set_no_activate(hwnd, on: bool) -> None:
    """Nothing to do: on a Mac only a panel, which Tk's windows aren't, can be clicked without the app becoming
    the active one (CLICK_TAKES_KEYBOARD says so)."""


def show_no_activate(hwnd) -> None:
    """Show a window in front of all others without making the app the active one."""
    if is_tk(hwnd):
        hwnd.deiconify()
        hwnd.lift()
    else:
        hwnd.orderFrontRegardless()


def hide(hwnd) -> None:
    """Hide a window."""
    if is_tk(hwnd):
        hwnd.withdraw()
    else:
        hwnd.orderOut_(None)


def rounded_corners(hwnd, border_rgb: tuple[int, int, int] | None = None) -> None:
    """Nothing to do: a Mac's borderless windows are square."""


def title_bar(win, light: bool = False) -> None:
    """Nothing to do: prepare() made the whole app dark, or light."""


# ---------------------------------------------------------------- the keyboard, the screen and the user

def foreground():
    """What has the keyboard: one of the app's own windows (its handle), another app's process id, or 0."""
    ak = appkit()
    if ak is None:
        try:
            w = _root.focus_get() if _root is not None else None
        except (KeyError, tk.TclError):
            w = None
        return w.winfo_toplevel() if w is not None else 0
    front = ak.NSWorkspace.sharedWorkspace().frontmostApplication()
    if front is None:
        return 0
    pid = int(front.processIdentifier())
    if pid != os.getpid():
        return pid
    key = ak.NSApplication.sharedApplication().keyWindow()
    return key if key is not None else 0


def activate(hwnd) -> bool:
    """Give the keyboard to what foreground() gave: another app (by its process id) or one of the app's
    windows. Whether it could."""
    if not hwnd:
        return False
    if is_tk(hwnd):
        hwnd.focus_force()
        return True
    ak = appkit()
    if ak is None:
        return False
    if isinstance(hwnd, int):
        if hwnd == os.getpid():
            return False
        app = ak.NSRunningApplication.runningApplicationWithProcessIdentifier_(hwnd)
        return app is not None and bool(app.activateWithOptions_(ACTIVATE_IGNORING_OTHER_APPS))
    ak.NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
    hwnd.makeKeyAndOrderFront_(None)
    return True


def idle_ms() -> int:
    """How many milliseconds ago a key or the mouse was last used, in any program."""
    global _idle
    if _idle is None:
        _idle = ctypes.CDLL(CORE_GRAPHICS).CGEventSourceSecondsSinceLastEventType
        _idle.restype, _idle.argtypes = ctypes.c_double, [ctypes.c_int32, ctypes.c_uint32]
    return int(_idle(COMBINED_SESSION_STATE, ANY_INPUT_EVENT) * 1000)


def foreground_is_fullscreen() -> bool:
    """Whether the app in front is full screen (or has hidden the menu bar, as a game does)."""
    ak = appkit()
    if ak is None:
        return False
    options = ak.NSApplication.sharedApplication().currentSystemPresentationOptions()
    return bool(options & (FULL_SCREEN | HIDE_MENU_BAR))


def top_left(frame, visible) -> tuple[int, int, int, int]:
    """(left, top, right, bottom) of the part of a screen that's free (`visible`: below the menu bar, beside
    the Dock), from AppKit's frames, which count up from the bottom of the main screen (`frame`), to Tk's way, down from
    its top."""
    top = frame.origin.y + frame.size.height - (visible.origin.y + visible.size.height)
    return (int(visible.origin.x), int(top), int(visible.origin.x + visible.size.width),
            int(top + visible.size.height))


def work_area_of_main_monitor() -> tuple[int, int, int, int]:
    """(left, top, right, bottom) of the main screen (the one with the menu bar), less the menu bar and the
    Dock."""
    ak = appkit()
    screens = ak.NSScreen.screens() if ak is not None else None
    if not screens:
        w, h = (_root.winfo_screenwidth(), _root.winfo_screenheight()) if _root is not None else (1440, 900)
        return 0, 25, w, h              # a guess: the menu bar's height, and no Dock
    return top_left(screens[0].frame(), screens[0].visibleFrame())


def work_area_in_use() -> tuple[int, int, int, int]:
    """The same of the screen with the window that has the keyboard, which AppKit calls the main one."""
    ak = appkit()
    screens, its = (ak.NSScreen.screens(), ak.NSScreen.mainScreen()) if ak is not None else (None, None)
    return top_left(screens[0].frame(), its.visibleFrame()) if screens and its is not None else work_area_of_main_monitor()


def font_folders() -> list[str]:
    """Where the files of the fonts are: everybody's, and your own."""
    return ["/System/Library/Fonts", "/Library/Fonts", os.path.expanduser("~/Library/Fonts")]


def open_path(target: str) -> None:
    """Open a folder in the Finder, or a file or a web address in the app the Mac has for it."""
    subprocess.Popen(["open", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def applescript(text: str) -> str:
    """Text as an AppleScript string, on one line."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


# ---------------------------------------------------------------- the menu-bar icon and the shortcuts

def menu_target():
    """The Objective-C class whose chosen: passes a menu item's tag on to the Shell (made the first time: it
    needs PyObjC)."""
    global _Target
    if _Target is None:
        from Foundation import NSObject

        class ScriptoriumMenuTarget(NSObject):
            """What the menu-bar icon's items call."""

            def chosen_(self, item):
                """An item was chosen: its tag is its id."""
                if _shell is not None:
                    _shell.events.put(("menu", int(item.tag())))

        _Target = ScriptoriumMenuTarget
    return _Target


class Shell:
    """The menu-bar icon and the global shortcuts, as windows.py's Shell. What happens is put on `events` for
    the app's Tk loop:
      ("hotkey", id, foreground)   ("tray_click",)   ("menu", id)   ("quit",)   ("settings",)   ("hotkeys",)
    `hotkey_names` maps each hotkey id to the shortcut that was registered (missing if every candidate was
    taken). `menu_items` is a list of (id, label) or None for a separator; it may be replaced at any time.

    On a Mac all of it is made on the thread that runs Tk (AppKit's main thread), and its events come in
    through Tk's own loop, so it has no thread of its own: start() makes it, and join() has nothing to wait
    for. The Dock's icon, the app menu's Quit and Settings… (Cmd+Q, Cmd+,) and a second start come here too.
    """

    def __init__(self, events: queue.Queue, icon_path: str, tip: str, root=None):
        self.events, self.icon_path, self.tip, self.root = events, icon_path, tip, root
        self._menu_items: list = []
        self.default_item = 0
        self.hotkey_names: dict[int, str] = {}
        self.my_hotkeys: dict[int, str] = {}    # those you chose yourself (set_hotkeys)
        self.ready = threading.Event()
        self.item = None                # the NSStatusItem
        self.target = None              # what its menu calls
        self.carbon = None
        self.handler = None             # the shortcuts' callback, kept for as long as they're registered
        self.hotkeys: list = []         # Carbon's EventHotKeyRefs

    @property
    def menu_items(self) -> list:
        """The icon's menu: (id, label) or None for a line between items."""
        return self._menu_items

    @menu_items.setter
    def menu_items(self, items: list) -> None:
        """New items: the menu is made again with them."""
        self._menu_items = list(items)
        if self.item is not None:
            self.item.setMenu_(self._menu())

    @property
    def has_icon(self) -> bool:
        """Whether the menu bar shows the app's icon (without PyObjC it doesn't: the Dock's icon is there)."""
        return self.item is not None

    def start(self) -> None:
        """Make the menu-bar icon and the shortcuts, and listen for what macOS tells the app."""
        global _shell
        _shell = self
        if self.root is not None:
            put = self.events.put
            self.root.createcommand("::tk::mac::ReopenApplication", lambda *a: put(("tray_click",)))
            self.root.createcommand("::tk::mac::Quit", lambda *a: put(("quit",)))
            self.root.createcommand("::tk::mac::ShowPreferences", lambda *a: put(("settings",)))
        try:
            signal.signal(signal.SIGUSR1, lambda *a: self.events.put(("tray_click",)))     # show_running()
        except (ValueError, OSError, AttributeError):
            pass
        try:
            self._register_hotkeys()
        except (OSError, AttributeError):       # no Carbon: no global shortcuts
            pass
        if appkit() is not None:
            self._make_icon()
        self.ready.set()

    def join(self, timeout: float | None = None) -> None:
        """Nothing to wait for: there's no thread (windows.py's Shell is one)."""

    def _register_hotkeys(self):
        c = self.carbon = ctypes.CDLL(CARBON)
        c.GetApplicationEventTarget.restype, c.GetApplicationEventTarget.argtypes = ctypes.c_void_p, []
        c.InstallEventHandler.restype = ctypes.c_int32
        c.InstallEventHandler.argtypes = [ctypes.c_void_p, HANDLER, ctypes.c_ulong, ctypes.POINTER(EventTypeSpec),
                                          ctypes.c_void_p, ctypes.c_void_p]
        c.RegisterEventHotKey.restype = ctypes.c_int32
        c.RegisterEventHotKey.argtypes = [ctypes.c_uint32, ctypes.c_uint32, EventHotKeyID, ctypes.c_void_p,
                                          ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
        c.UnregisterEventHotKey.restype, c.UnregisterEventHotKey.argtypes = ctypes.c_int32, [ctypes.c_void_p]
        c.GetEventParameter.restype = ctypes.c_int32
        c.GetEventParameter.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                        ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p]
        target = c.GetApplicationEventTarget()

        def pressed(_call, event, _data):
            hk = EventHotKeyID()
            if c.GetEventParameter(event, fourcc("----"), fourcc("hkid"), None, ctypes.sizeof(hk), None,
                                   ctypes.byref(hk)) == 0:
                self.events.put(("hotkey", int(hk.id), foreground()))
            return 0

        self.handler = HANDLER(pressed)
        spec = EventTypeSpec(fourcc("keyb"), HOT_KEY_PRESSED)
        c.InstallEventHandler(target, self.handler, 1, ctypes.byref(spec), None, None)
        self._take_hotkeys()

    def _take_hotkeys(self):
        """Ask for the shortcuts, in place of the ones there are: yours, or the first of the usual ones that's free."""
        c, target = self.carbon, self.carbon.GetApplicationEventTarget()
        for ref in self.hotkeys:
            c.UnregisterEventHotKey(ref)
        self.hotkeys, self.hotkey_names = [], {}
        for hk_id, usual in HOTKEYS.items():
            mine = self.my_hotkeys.get(hk_id)
            code = hotkey_code(mine) if mine else None
            for mods, key, name in usual if mine is None else [(*code, mine)] if code else []:
                ref = ctypes.c_void_p()
                if c.RegisterEventHotKey(key, mods, EventHotKeyID(fourcc("Scri"), hk_id), target,
                                         HOT_KEY_EXCLUSIVE, ctypes.byref(ref)) == 0:
                    self.hotkeys.append(ref)
                    self.hotkey_names[hk_id] = name
                    break

    def _make_icon(self):
        ak = appkit()
        self.target = menu_target().alloc().init()
        self.item = ak.NSStatusBar.systemStatusBar().statusItemWithLength_(ak.NSVariableStatusItemLength)
        button = self.item.button()
        image = ak.NSImage.alloc().initWithContentsOfFile_(self.icon_path)
        if image is not None:
            image.setSize_((18, 18))
            button.setImage_(image)
        else:
            button.setTitle_("Scriptorium")
        button.setToolTip_(self.tip)
        self.item.setMenu_(self._menu())

    def _menu(self):
        ak = appkit()
        menu = ak.NSMenu.alloc().init()
        menu.setAutoenablesItems_(False)
        for item in self._menu_items:
            if item is None:
                menu.addItem_(ak.NSMenuItem.separatorItem())
                continue
            cmd, label = item
            title, _, keys = label.partition("\t")
            entry = ak.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                f"{title}   ({keys})" if keys else title, "chosen:", "")
            entry.setTarget_(self.target)
            entry.setTag_(cmd)
            menu.addItem_(entry)
        return menu

    # on the thread that runs Tk --------------------------------------------
    def set_hotkeys(self, mine: dict[int, str]):
        """Have these shortcuts in place of the usual ones, by their ids, each as core/keys.py writes it, or "" for none.
        ("hotkeys",) comes once it's done, and hotkey_names has those that could be had."""
        self.my_hotkeys = dict(mine)
        if self.handler is not None:
            self._take_hotkeys()
        self.events.put(("hotkeys",))

    def set_tip(self, tip: str):
        """Change the menu-bar icon's tooltip."""
        self.tip = tip
        if self.item is not None:
            self.item.button().setToolTip_(tip)

    def balloon(self, title: str, text: str):
        """Show a notification. (It comes by AppleScript, which macOS lets any program use, so it's shown as
        Script Editor's.)"""
        script = f"display notification {applescript(text)} with title {applescript(title)}"
        try:
            subprocess.Popen(["osascript", "-e", script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass

    def stop(self):
        """Take the icon out of the menu bar and let go of the shortcuts."""
        global _shell
        if self.item is not None:
            appkit().NSStatusBar.systemStatusBar().removeStatusItem_(self.item)
            self.item = None
        for ref in self.hotkeys:
            self.carbon.UnregisterEventHotKey(ref)
        self.hotkeys = []
        _shell = None
