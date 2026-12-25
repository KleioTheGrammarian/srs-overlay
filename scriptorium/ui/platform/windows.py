"""The Windows half of ui/platform, by ctypes: the tray icon, the global shortcuts, a pop-up that doesn't take
the keyboard, focus, idle and fullscreen detection. No third-party packages needed.

mac.py has the same functions and classes (ui/platform/__init__.py lists them); the rest of the app reaches
them as `system`. A window here is its HWND, an int.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import queue
import threading

from scriptorium.core.keys import taken_apart

user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
try:
    dwmapi = ctypes.WinDLL("dwmapi")
except OSError:
    dwmapi = None

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

# messages / flags
WM_NULL, WM_DESTROY, WM_CLOSE, WM_HOTKEY = 0x0000, 0x0002, 0x0010, 0x0312
WM_LBUTTONUP, WM_RBUTTONUP, WM_CONTEXTMENU = 0x0202, 0x0205, 0x007B
WM_APP = 0x8000
WM_TRAY = WM_APP + 1
WM_SHOW = WM_APP + 2          # from a second copy: show the window
WM_HOTKEYS = WM_APP + 3       # from the app: other shortcuts were chosen
SHELL_CLASS = "ScriptoriumShell"
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000
GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_CAPTION = 0x00C00000
WS_EX_TOPMOST, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x8, 0x80, 0x08000000
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
HWND_TOPMOST = wt.HWND(-1)
SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE = 0x1, 0x2, 0x4, 0x10
SWP_FRAMECHANGED, SWP_SHOWWINDOW = 0x20, 0x40
GA_ROOT = 2
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 0x1, 0x2, 0x4, 0x10
MF_STRING, MF_SEPARATOR, MF_GRAYED = 0x0, 0x800, 0x1
TPM_RIGHTBUTTON, TPM_RETURNCMD = 0x2, 0x100
IMAGE_ICON, LR_LOADFROMFILE, LR_DEFAULTSIZE = 1, 0x10, 0x40
MONITOR_DEFAULTTOPRIMARY = 1
ERROR_ALREADY_EXISTS = 183

NAME = "Windows"                    # the system, as Settings names its section
TRAY = "the tray"                   # where the app's icon is
TRAY_QUIT = "Right-click the icon to quit."
CLICK_TAKES_KEYBOARD = False        # the pop-up can be clicked without it taking the keyboard


class GUID(ctypes.Structure):
    """Windows's GUID structure, as NOTIFYICONDATAW needs it."""
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD),
                ("Data4", wt.BYTE * 8)]


class NOTIFYICONDATAW(ctypes.Structure):
    """Windows's structure for a tray icon, its tooltip and its balloons."""
    _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT),
                ("uFlags", wt.UINT), ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON),
                ("szTip", wt.WCHAR * 128), ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD),
                ("szInfo", wt.WCHAR * 256), ("uVersion", wt.UINT),
                ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
                ("guidItem", GUID), ("hBalloonIcon", wt.HICON)]


class WNDCLASSW(ctypes.Structure):
    """Windows's structure for a kind of window."""
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]


class MONITORINFO(ctypes.Structure):
    """Windows's structure for a monitor: all of it, and the part the taskbar leaves free."""
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT),
                ("dwFlags", wt.DWORD)]


class LASTINPUTINFO(ctypes.Structure):
    """Windows's structure for when a key or the mouse was last used."""
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


def _sig(fn, res, *args):
    fn.restype, fn.argtypes = res, list(args)


_sig(user32.DefWindowProcW, LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
_sig(user32.RegisterClassW, wt.ATOM, ctypes.POINTER(WNDCLASSW))
_sig(user32.CreateWindowExW, wt.HWND, wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
     ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU,
     wt.HINSTANCE, wt.LPVOID)
_sig(user32.DestroyWindow, wt.BOOL, wt.HWND)
_sig(user32.GetMessageW, wt.BOOL, ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT)
_sig(user32.TranslateMessage, wt.BOOL, ctypes.POINTER(wt.MSG))
_sig(user32.DispatchMessageW, LRESULT, ctypes.POINTER(wt.MSG))
_sig(user32.PostMessageW, wt.BOOL, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
_sig(user32.FindWindowW, wt.HWND, wt.LPCWSTR, wt.LPCWSTR)
_sig(user32.AllowSetForegroundWindow, wt.BOOL, wt.DWORD)
_sig(user32.GetWindowThreadProcessId, wt.DWORD, wt.HWND, ctypes.POINTER(wt.DWORD))
_sig(user32.PostQuitMessage, None, ctypes.c_int)
_sig(user32.RegisterHotKey, wt.BOOL, wt.HWND, ctypes.c_int, wt.UINT, wt.UINT)
_sig(user32.UnregisterHotKey, wt.BOOL, wt.HWND, ctypes.c_int)
_sig(user32.RegisterWindowMessageW, wt.UINT, wt.LPCWSTR)
_sig(user32.CreatePopupMenu, wt.HMENU)
_sig(user32.AppendMenuW, wt.BOOL, wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR)
_sig(user32.SetMenuDefaultItem, wt.BOOL, wt.HMENU, wt.UINT, wt.UINT)
_sig(user32.TrackPopupMenu, wt.BOOL, wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int,
     ctypes.c_int, wt.HWND, wt.LPVOID)
_sig(user32.DestroyMenu, wt.BOOL, wt.HMENU)
_sig(user32.GetCursorPos, wt.BOOL, ctypes.POINTER(wt.POINT))
_sig(user32.LoadImageW, wt.HANDLE, wt.HINSTANCE, wt.LPCWSTR, wt.UINT, ctypes.c_int,
     ctypes.c_int, wt.UINT)
_sig(user32.LoadIconW, wt.HICON, wt.HINSTANCE, wt.LPVOID)
_sig(user32.GetForegroundWindow, wt.HWND)
_sig(user32.SetForegroundWindow, wt.BOOL, wt.HWND)
_sig(user32.IsWindow, wt.BOOL, wt.HWND)
_sig(user32.GetAncestor, wt.HWND, wt.HWND, wt.UINT)
_sig(user32.GetWindowLongPtrW, ctypes.c_ssize_t, wt.HWND, ctypes.c_int)
_sig(user32.SetWindowLongPtrW, ctypes.c_ssize_t, wt.HWND, ctypes.c_int, ctypes.c_ssize_t)
_sig(user32.SetWindowPos, wt.BOOL, wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
     ctypes.c_int, ctypes.c_int, wt.UINT)
_sig(user32.ShowWindow, wt.BOOL, wt.HWND, ctypes.c_int)
_sig(user32.GetWindowRect, wt.BOOL, wt.HWND, ctypes.POINTER(wt.RECT))
_sig(user32.GetClassNameW, ctypes.c_int, wt.HWND, wt.LPWSTR, ctypes.c_int)
_sig(user32.MonitorFromWindow, wt.HMONITOR, wt.HWND, wt.DWORD)
_sig(user32.MonitorFromPoint, wt.HMONITOR, wt.POINT, wt.DWORD)
_sig(user32.GetMonitorInfoW, wt.BOOL, wt.HMONITOR, ctypes.POINTER(MONITORINFO))
_sig(user32.GetLastInputInfo, wt.BOOL, ctypes.POINTER(LASTINPUTINFO))
_sig(kernel32.GetTickCount, wt.DWORD)
_sig(kernel32.GetModuleHandleW, wt.HMODULE, wt.LPCWSTR)
_sig(kernel32.CreateMutexW, wt.HANDLE, wt.LPVOID, wt.BOOL, wt.LPCWSTR)
_sig(shell32.Shell_NotifyIconW, wt.BOOL, wt.DWORD, ctypes.POINTER(NOTIFYICONDATAW))

HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)
WH_GETMESSAGE, WM_CHAR, WM_UNICHAR = 3, 0x0102, 0x0109
_sig(user32.SetWindowsHookExW, wt.HHOOK, ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD)
_sig(user32.CallNextHookEx, LRESULT, wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM)
_sig(kernel32.GetCurrentThreadId, wt.DWORD)


# ---------------------------------------------------------------- helpers

def set_dpi_aware() -> None:
    """Tell Windows the app scales itself, so its text isn't blurred on a screen set larger than 100%. It has
    to come before the first window."""
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)  # system aware
    except (OSError, AttributeError):
        try:
            user32.SetProcessDPIAware()
        except AttributeError:
            pass


# Tk 8.6 reads each typed character through Windows' 8-bit text functions, in the
# code page of the keyboard's language. A character that page doesn't have
# reaches Tk as "?". Greek's page (1253) has only the monotonic letters, so with
# the Greek Polytonic keyboard ά typed with the tonos key worked, but ά with the
# oxia key, and every letter with a breathing, circumflex, grave or iota
# subscript, came out as "?". (So would ā from a Latin keyboard with macrons.)
# And if Tk misses a change of keyboard, it decodes with the wrong page and even
# plain Greek letters come out as "íèñù".
# The hook below sees each typed character before Tk does and hands every
# non-ASCII one to Tk as WM_UNICHAR, which Tk reads as Unicode, whatever the page.
@HOOKPROC
def _typed_char_hook(code, wparam, lparam):
    try:
        if code == 0:                                       # HC_ACTION
            msg = ctypes.cast(lparam, ctypes.POINTER(wt.MSG)).contents
            ch = msg.wParam
            if msg.message == WM_CHAR and 0x80 <= ch <= 0xFFFF and not 0xD800 <= ch < 0xE000:
                msg.message = WM_UNICHAR
    except Exception:       # never let a mistake here get in the way of typing
        pass
    return user32.CallNextHookEx(None, code, wparam, lparam)


_typing_hook = None


def read_every_typed_letter() -> None:
    """Call on the thread that runs Tk, once (see above)."""
    global _typing_hook
    if _typing_hook is None:
        _typing_hook = user32.SetWindowsHookExW(WH_GETMESSAGE, _typed_char_hook, None,
                                                kernel32.GetCurrentThreadId())


def prefers_light() -> bool:
    """Whether Windows shows apps light (Settings → Personalisation → Colours). Dark if it doesn't say."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 1
    except OSError:
        return False


def prepare(root, icon_path: str, light: bool = False) -> None:
    """Once the app's Tk is made: polytonic Greek letters reach it intact (see above), and its windows get the
    app's icon."""
    read_every_typed_letter()
    root.iconbitmap(default=icon_path)


def single_instance(name: str) -> bool:
    """True if no other copy is running. Keeps the mutex for the process' life."""
    global _mutex
    _mutex = kernel32.CreateMutexW(None, False, f"Local\\{name}.SingleInstance")
    if ctypes.get_last_error() != ERROR_ALREADY_EXISTS:
        return True
    kernel32.CloseHandle(_mutex)        # (keeping it would keep the other copy's place after it has gone)
    return False


def show_running(what: str = "show") -> bool:
    """Ask the copy that's already running to show its window (so starting the app
    again opens it rather than doing nothing). On Windows it's shown whatever `what` asks: its own
    shortcuts do the rest (on Linux's Wayland, a second start is the shortcuts: linux.py)."""
    hwnd = user32.FindWindowW(SHELL_CLASS, None)
    if not hwnd:
        return False
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    user32.AllowSetForegroundWindow(pid.value)      # let it come to the front
    return bool(user32.PostMessageW(hwnd, WM_SHOW, 0, 0))


def hotkey_fallback(hk_id: int) -> str:
    """What Settings says for a shortcut that couldn't be had: every choice was taken by another program."""
    return "none free"


def handle(tk_widget) -> int:
    """The handle of the whole window a Tk widget is in."""
    return user32.GetAncestor(tk_widget.winfo_id(), GA_ROOT)


def make_overlay_window(hwnd: int) -> None:
    """Never take focus when shown or clicked, no taskbar button, always on top."""
    ex = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE,
                             ex | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST)


def set_no_activate(hwnd: int, on: bool) -> None:
    """Make a window one that clicking doesn't give the keyboard to, or an ordinary one again."""
    ex = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    ex = ex | WS_EX_NOACTIVATE if on else ex & ~WS_EX_NOACTIVATE
    user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex)


def show_no_activate(hwnd: int) -> None:
    """Show a window in front of all others without giving it the keyboard."""
    user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)


def hide(hwnd: int) -> None:
    """Hide a window."""
    user32.ShowWindow(hwnd, SW_HIDE)


def foreground() -> int:
    """The handle of the window that has the keyboard, or 0."""
    return user32.GetForegroundWindow() or 0


def activate(hwnd: int) -> bool:
    """Give a window the keyboard, if it still exists. Whether Windows allowed it."""
    return bool(hwnd) and bool(user32.IsWindow(hwnd)) and bool(user32.SetForegroundWindow(hwnd))


def rounded_corners(hwnd: int, border_rgb: tuple[int, int, int] | None = None) -> None:
    """Windows 11 rounded corners (and optional border colour). No-op elsewhere."""
    if not dwmapi:
        return
    pref = ctypes.c_int(2)  # DWMWCP_ROUND
    dwmapi.DwmSetWindowAttribute(wt.HWND(hwnd), 33, ctypes.byref(pref), 4)
    if border_rgb:
        r, g, b = border_rgb
        color = wt.DWORD(r | (g << 8) | (b << 16))
        dwmapi.DwmSetWindowAttribute(wt.HWND(hwnd), 34, ctypes.byref(color), 4)


def title_bar(win, light: bool = False) -> None:
    """Give a Tk window a dark title bar, or a light one, on a Windows that can."""
    if not dwmapi:
        return
    hwnd = handle(win)
    dark = ctypes.c_int(not light)
    dwmapi.DwmSetWindowAttribute(wt.HWND(hwnd), 20, ctypes.byref(dark), 4)
    user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER
                        | SWP_NOACTIVATE | SWP_FRAMECHANGED)


def idle_ms() -> int:
    """How many milliseconds ago a key or the mouse was last used, in any program."""
    lii = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    user32.GetLastInputInfo(ctypes.byref(lii))
    return (kernel32.GetTickCount() - lii.dwTime) & 0xFFFFFFFF


def _class_name(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def is_fullscreen(hwnd: int) -> bool:
    """True for a real fullscreen window (games, F11 video): no title bar and
    covering the whole monitor. A maximized window with a title bar is not
    fullscreen, even when an auto-hiding taskbar lets it fill the screen."""
    if not hwnd or _class_name(hwnd) in ("Progman", "WorkerW", "Shell_TrayWnd"):
        return False
    if user32.GetWindowLongPtrW(hwnd, GWL_STYLE) & WS_CAPTION == WS_CAPTION:
        return False
    rect = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    mi = MONITORINFO(ctypes.sizeof(MONITORINFO))
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTOPRIMARY),
                           ctypes.byref(mi))
    m = mi.rcMonitor
    return rect.left <= m.left and rect.top <= m.top and rect.right >= m.right and rect.bottom >= m.bottom


def foreground_is_fullscreen() -> bool:
    """Whether the window with the keyboard fills its screen, as a game or a film does."""
    return is_fullscreen(user32.GetForegroundWindow())


def font_folders() -> list[str]:
    """Where the files of the fonts are: everybody's, and your own."""
    its = [os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts")]
    if os.environ.get("LOCALAPPDATA"):
        its.append(os.path.join(os.environ["LOCALAPPDATA"], "Microsoft", "Windows", "Fonts"))
    return its


def open_path(target: str) -> None:
    """Open a folder in Explorer, or a file or a web address in the program Windows has for it."""
    os.startfile(target)


def work_area_of_main_monitor() -> tuple[int, int, int, int]:
    """(left, top, right, bottom) of the work area on the main (primary) monitor,
    the one Windows puts at (0, 0)."""
    return _work_area(user32.MonitorFromPoint(wt.POINT(0, 0), MONITOR_DEFAULTTOPRIMARY))


def work_area_in_use() -> tuple[int, int, int, int]:
    """The same of the monitor with the window that has the keyboard."""
    return _work_area(user32.MonitorFromWindow(user32.GetForegroundWindow(), MONITOR_DEFAULTTOPRIMARY))


def _work_area(monitor: int) -> tuple[int, int, int, int]:
    mi = MONITORINFO(ctypes.sizeof(MONITORINFO))
    user32.GetMonitorInfoW(monitor, ctypes.byref(mi))
    w = mi.rcWork
    return w.left, w.top, w.right, w.bottom


# ---------------------------------------------------------------- shell thread

HOTKEY_REVIEW, HOTKEY_ADD = 1, 2
# For each action, the first shortcut no other app has claimed is used.
HOTKEYS = {
    HOTKEY_REVIEW: [(MOD_CONTROL | MOD_ALT, 0x20, "Ctrl+Alt+Space"),
                    (MOD_CONTROL | MOD_ALT, ord("R"), "Ctrl+Alt+R"),
                    (MOD_CONTROL | MOD_SHIFT | MOD_ALT, 0x20, "Ctrl+Shift+Alt+Space")],
    HOTKEY_ADD: [(MOD_CONTROL | MOD_ALT, ord("N"), "Ctrl+Alt+N"),
                 (MOD_CONTROL | MOD_SHIFT | MOD_ALT, ord("N"), "Ctrl+Shift+Alt+N")],
}


VK = {"Space": 0x20, "PageUp": 0x21, "PageDown": 0x22, "End": 0x23, "Home": 0x24, "Left": 0x25, "Up": 0x26, "Right": 0x27,
      "Down": 0x28, "Insert": 0x2D, "Delete": 0x2E, "Backspace": 0x08, ";": 0xBA, "=": 0xBB, "+": 0xBB, ",": 0xBC, "-": 0xBD,
      ".": 0xBE, "/": 0xBF, "`": 0xC0, "[": 0xDB, "\\": 0xDC, "]": 0xDD, "'": 0xDE}


def hotkey_code(key: str) -> tuple[int, int] | None:
    """(the modifiers, the key's code) of a shortcut as core/keys.py writes it, for RegisterHotKey; None if it can't be one."""
    held, last = taken_apart(key)
    code = VK.get(last, 0)
    if not code and last.isalnum():                 # a letter or a number, or F1 to F24
        code = ord(last) if len(last) == 1 else 0x6F + int(last[1:]) if last[1:].isdigit() else 0
    mods = sum(bit for name, bit in (("Ctrl", MOD_CONTROL), ("Alt", MOD_ALT), ("Shift", MOD_SHIFT)) if name in held)
    return (mods, code) if code and mods & (MOD_CONTROL | MOD_ALT) else None


class Shell(threading.Thread):
    """Runs a hidden Win32 window that owns the tray icon and global hotkeys.

    Everything it sees is put on `events` for the Tk thread to handle:
      ("hotkey", id, foreground_hwnd)   ("tray_click",)   ("menu", id)   ("hotkeys",) once set_hotkeys() is done
    (mac.py's also sends ("quit",) and ("settings",), from the Mac's own menu.)
    `hotkey_names` maps each hotkey id to the shortcut that was registered
    (missing if every candidate was taken).
    `menu_items` is a list of (id, label) or None for a separator; the Tk
    thread may replace it at any time.
    """

    def __init__(self, events: queue.Queue, icon_path: str, tip: str, root=None):
        super().__init__(daemon=True, name="win32-shell")     # (root: mac.py's needs it; this runs apart)
        self.events, self.icon_path, self.tip = events, icon_path, tip
        self.menu_items: list = []
        self.default_item = 0
        self.hwnd = None
        self.hotkey_names: dict[int, str] = {}
        self.my_hotkeys: dict[int, str] = {}    # those you chose yourself (set_hotkeys)
        self.has_icon = True            # (the tray is always there)
        self._taskbar_created = None
        self.ready = threading.Event()

    def run(self):
        """The thread: make the window, the tray icon and the shortcuts, then pass on what happens until
        stop(). For each shortcut, the first choice that no other program has is taken."""
        hinst = kernel32.GetModuleHandleW(None)
        self._proc_ref = WNDPROC(self._proc)
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._proc_ref
        wc.hInstance = hinst
        wc.lpszClassName = SHELL_CLASS
        user32.RegisterClassW(ctypes.byref(wc))
        self.hwnd = user32.CreateWindowExW(0, wc.lpszClassName, "Scriptorium", 0,
                                           0, 0, 0, 0, None, None, hinst, None)
        self.hicon = (user32.LoadImageW(None, self.icon_path, IMAGE_ICON, 0, 0,
                                        LR_LOADFROMFILE | LR_DEFAULTSIZE)
                      or user32.LoadIconW(None, ctypes.c_void_p(32512)))
        self._taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")
        self._notify(NIM_ADD)
        self._take_hotkeys()
        self.ready.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _take_hotkeys(self):
        """Ask for the shortcuts, in place of the ones there are: yours, or the first of the usual ones that's free."""
        names = {}
        for hk_id in HOTKEYS:                       # (all of them first: one may have the other's now)
            user32.UnregisterHotKey(self.hwnd, hk_id)
        for hk_id, usual in HOTKEYS.items():
            mine = self.my_hotkeys.get(hk_id)
            code = hotkey_code(mine) if mine else None
            for mods, vk, name in usual if mine is None else [(*code, mine)] if code else []:
                if user32.RegisterHotKey(self.hwnd, hk_id, mods | MOD_NOREPEAT, vk):
                    names[hk_id] = name
                    break
        self.hotkey_names = names

    def _nid(self, flags: int) -> NOTIFYICONDATAW:
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd, nid.uID, nid.uFlags = self.hwnd, 1, flags
        nid.uCallbackMessage, nid.hIcon = WM_TRAY, self.hicon
        nid.szTip = self.tip[:127]
        return nid

    def _notify(self, op: int):
        shell32.Shell_NotifyIconW(op, ctypes.byref(self._nid(NIF_MESSAGE | NIF_ICON | NIF_TIP)))

    def _proc(self, hwnd, msg, wparam, lparam):
        if msg == WM_HOTKEY:
            self.events.put(("hotkey", int(wparam), foreground()))
            return 0
        if msg == WM_TRAY:
            event = lparam & 0xFFFF
            if event == WM_LBUTTONUP:
                self.events.put(("tray_click",))
            elif event in (WM_RBUTTONUP, WM_CONTEXTMENU):
                self._show_menu()
            return 0
        if msg == WM_SHOW:
            self.events.put(("tray_click",))
            return 0
        if msg == WM_HOTKEYS:               # (they can only be asked for in this thread)
            self._take_hotkeys()
            self.events.put(("hotkeys",))
            return 0
        if msg == self._taskbar_created:   # explorer restarted
            self._notify(NIM_ADD)
            return 0
        if msg == WM_CLOSE:
            self._notify(NIM_DELETE)
            for hk_id in HOTKEYS:
                user32.UnregisterHotKey(hwnd, hk_id)
            user32.DestroyWindow(hwnd)
            return 0
        if msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _show_menu(self):
        menu = user32.CreatePopupMenu()
        for item in list(self.menu_items):
            if item is None:
                user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            else:
                user32.AppendMenuW(menu, MF_STRING, item[0], item[1])
        if self.default_item:
            user32.SetMenuDefaultItem(menu, self.default_item, False)
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(self.hwnd)
        cmd = user32.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_RETURNCMD,
                                    pt.x, pt.y, 0, self.hwnd, None)
        user32.PostMessageW(self.hwnd, WM_NULL, 0, 0)
        user32.DestroyMenu(menu)
        if cmd:
            self.events.put(("menu", cmd))

    # safe to call from the Tk thread --------------------------------------
    def set_hotkeys(self, mine: dict[int, str]):
        """Have these shortcuts in place of the usual ones, by their ids, each as core/keys.py writes it, or "" for none.
        ("hotkeys",) comes once it's done, and hotkey_names has those that could be had."""
        self.my_hotkeys = dict(mine)
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_HOTKEYS, 0, 0)

    def set_tip(self, tip: str):
        """Change the tray icon's tooltip."""
        self.tip = tip
        if self.hwnd:
            shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self._nid(NIF_TIP)))

    def balloon(self, title: str, text: str):
        """Show a notification from the tray icon. There's room for 63 letters of title and 255 of text; the rest
        is cut off."""
        if not self.hwnd:
            return
        nid = self._nid(NIF_INFO)
        nid.szInfoTitle, nid.szInfo = title[:63], text[:255]
        shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))

    def stop(self):
        """Take the icon away and end the thread."""
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
