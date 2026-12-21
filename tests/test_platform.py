"""Windows and the Mac: ui/platform's two halves have the same names (INTERFACE) and the app uses no others;
only that folder, and the few modules listed here, reach the systems' own functions; and what can be checked of
the Mac's side away from a Mac is: the start at login, its folders, the language tools' downloads, the shared
helpers for the mouse and the keys, and the Mac half's own small parts. None of it touches the registry, a
launch agent or anything else outside a temporary folder.

Run with:  python -m unittest tests.test_platform -v
"""
import ast
import os
import plistlib
import re
import struct
import sys
import tarfile
import tempfile
import tkinter as tk
import unittest
import zipfile
import zlib
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium import paths, startup
from scriptorium.tools import install_odycy
from scriptorium.ui import overlay, platform
from scriptorium.ui.platform import mac

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGE = os.path.join(ROOT, "scriptorium")
HALVES = {name: os.path.join(PACKAGE, "ui", "platform", f"{name}.py") for name in ("windows", "mac")}
# the systems' own modules, and which of ours may import them
SYSTEM_MODULES = {"ctypes", "winreg", "msvcrt", "fcntl", "AppKit", "Foundation", "objc", "Quartz"}
MAY_USE_THE_SYSTEM = {"ui.platform.windows", "ui.platform.mac", "startup", "toolrun", "selftest"}
# where the code asks which system it's on
MAY_ASK = {"ui.platform", "paths", "startup", "toolrun", "selftest", "tools.install_odycy"}


def source(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def our_modules() -> dict[str, str]:
    """{"ui.platform.mac": its path}, for every module of the app, packages' own files included"""
    out = {}
    for folder, _, names in os.walk(PACKAGE):
        for n in names:
            if n.endswith(".py"):
                path = os.path.join(folder, n)
                name = os.path.relpath(path, PACKAGE)[:-3].replace(os.sep, ".")
                out[name.removesuffix(".__init__")] = path
    return out


def top_names(path: str) -> dict[str, ast.AST]:
    """What a module defines at its top: functions, classes and names given a value."""
    out = {}
    for n in ast.parse(source(path)).body:
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            out[n.name] = n
        elif isinstance(n, ast.Assign):
            for t in n.targets:
                for x in ast.walk(t):
                    if isinstance(x, ast.Name):
                        out[x.id] = n
    return out


def shell_names(cls: ast.ClassDef) -> set[str]:
    """A Shell's public methods and properties, and what its __init__ gives it."""
    out = {n.name for n in cls.body if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")}
    for f in cls.body:
        if isinstance(f, ast.FunctionDef) and f.name == "__init__":
            for x in ast.walk(f):
                if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id == "self":
                    out.add(x.attr.lstrip("_"))
    return out


class InterfaceTest(unittest.TestCase):
    """The two halves, read as code (neither has to be importable here)."""

    @classmethod
    def setUpClass(cls):
        cls.halves = {name: top_names(path) for name, path in HALVES.items()}

    def test_both_halves_have_every_name(self):
        for name, have in self.halves.items():
            self.assertEqual([n for n in platform.INTERFACE if n not in have], [], name)

    def test_their_functions_take_the_same(self):
        def args(f):
            a = f.args
            return [x.arg for x in a.posonlyargs + a.args], len(a.defaults), [x.arg for x in a.kwonlyargs]
        for name in platform.INTERFACE:
            w, m = self.halves["windows"][name], self.halves["mac"][name]
            self.assertEqual(type(w), type(m), name)
            if isinstance(w, ast.FunctionDef):
                self.assertEqual(args(w), args(m), name)

    def test_the_app_uses_no_more_of_a_shell_than_both_have(self):
        used = set()
        for path in our_modules().values():
            used |= set(re.findall(r"\bshell\.(\w+)", source(path)))
        windows = shell_names(self.halves["windows"]["Shell"]) | {"start", "join"}     # (a Thread's)
        mac_shell = shell_names(self.halves["mac"]["Shell"])
        self.assertEqual(sorted(used - windows), [])
        self.assertEqual(sorted(used - mac_shell), [])

    def test_the_app_uses_only_what_the_interface_lists(self):
        used = {}
        for name, path in our_modules().items():
            if not name.startswith("ui.platform"):
                for x in re.findall(r"\bsystem\.(\w+)", source(path)):
                    used.setdefault(x, name)
        self.assertEqual({x: m for x, m in used.items() if x not in platform.INTERFACE}, {})

    def test_only_the_platform_folder_and_a_few_others_reach_the_system(self):
        wrong = []
        for name, path in our_modules().items():
            tree = ast.parse(source(path))
            for n in ast.walk(tree):
                mods = ([a.name for a in n.names] if isinstance(n, ast.Import)
                        else [n.module] if isinstance(n, ast.ImportFrom) and n.module else [])
                for mod in mods:
                    if mod.split(".")[0] in SYSTEM_MODULES and name not in MAY_USE_THE_SYSTEM:
                        wrong.append(f"{name} imports {mod}")
                    if mod in ("scriptorium.ui.platform.windows", "scriptorium.ui.platform.mac") and \
                            name != "ui.platform":
                        wrong.append(f"{name} imports {mod}: use ui.platform's `system`")
            text = source(path)
            if "os.startfile" in text and name != "ui.platform.windows":
                wrong.append(f"{name} uses os.startfile: use system.open_path")
            if re.search(r"sys\.platform|os\.name\b", text) and name not in MAY_ASK:
                wrong.append(f"{name} asks which system it's on")
        self.assertEqual(wrong, [])

    def test_the_build_leaves_the_other_half_out(self):
        spec = source(os.path.join(ROOT, "packaging", "scriptorium.spec"))
        self.assertIn('"windows.py" if MAC else "mac.py"', spec)                 # its source
        self.assertIn('["scriptorium.ui.platform.windows"] if MAC else ["scriptorium.ui.platform.mac"', spec)
        self.assertIn(f'bundle_identifier="{startup.AGENT}"', spec)      # the launch agent's label is the app's

    def test_githubs_macs_build_with_the_same_python(self):
        sys.path.insert(0, os.path.join(ROOT, "packaging"))
        try:
            import build
        finally:
            sys.path.remove(os.path.join(ROOT, "packaging"))
        workflow = source(os.path.join(ROOT, ".github", "workflows", "mac.yml"))
        version = re.search(r'PYTHON_VERSION: "(\d+\.\d+)\.\d+"', workflow)
        self.assertEqual(version and version.group(1), build.PYTHON)
        self.assertRegex(workflow, r"PYTHON_SHA256: [0-9a-f]{64}\n")
        self.assertIn("packaging/build_mac.py", workflow)


class SharedHelpersTest(unittest.TestCase):
    """ui/platform/__init__.py: the same on both systems, with what differs inside."""

    def test_the_wheel(self):
        self.assertEqual(platform.wheel_notch(False, 8.6), 120)
        self.assertEqual(platform.wheel_notch(True, 8.6), 1)        # Tk 8.6 on a Mac: a step is 1
        self.assertEqual(platform.wheel_notch(True, 9.0), 120)
        if not platform.MAC:
            self.assertEqual(platform.notches(NS(delta=-240)), -2)

    def test_right_clicks(self):
        self.assertEqual(platform.right_clicks(False, 8.6), ("<Button-3>",))
        self.assertEqual(platform.right_clicks(True, 8.6), ("<Button-2>", "<Control-Button-1>"))
        self.assertEqual(platform.right_clicks(True, 9.0), ("<Button-3>", "<Control-Button-1>"))

    def test_a_macs_shortcuts(self):
        self.assertEqual(platform.mac_sequence("<Control-s>"), "<Command-s>")
        self.assertEqual(platform.mac_sequence("<Control-Key-s>"), "<Command-Key-s>")
        self.assertEqual(platform.mac_sequence("<Control-Return>"), "<Command-Return>")
        self.assertEqual(platform.mac_sequence("<Control-BackSpace>"), "<Option-BackSpace>")

    @unittest.skipIf(platform.MAC, "Windows' keys")
    def test_windows_shortcuts_are_as_they_were(self):
        root = tk.Tk()
        root.withdraw()
        try:
            f = tk.Frame(root)
            platform.bind_shortcut(f, "<Control-s>", lambda e: None)
            platform.bind_right_click(f, lambda e: None)
            self.assertEqual(set(f.bind()), {"<Control-Key-s>", "<Button-3>"})
            self.assertEqual(platform.CTRL, "Ctrl")
            self.assertTrue(platform.shortcut_held(NS(state=4)))
            self.assertFalse(platform.shortcut_held(NS(state=8)))       # (Windows' Mod1 is Num Lock)
        finally:
            root.destroy()

    def test_the_icon(self):
        with tempfile.TemporaryDirectory() as d:
            platform.write_icon(os.path.join(d, "icon.ico"))
            with open(os.path.join(d, "icon.ico"), "rb") as f:
                ico = f.read()
            self.assertEqual(struct.unpack("<HHH", ico[:6]), (0, 1, 1))
            self.assertEqual(ico[6:8], bytes((32, 32)))
            platform.write_icon_png(os.path.join(d, "icon.png"), 64)
            with open(os.path.join(d, "icon.png"), "rb") as f:
                png = f.read()
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        w, h = struct.unpack(">II", png[16:24])
        self.assertEqual((w, h), (64, 64))
        size = struct.unpack(">I", png[33:37])[0]
        raw = zlib.decompress(png[41:41 + size])
        row = 1 + 64 * 4

        def pixel(x, y):
            return tuple(raw[y * row + 1 + x * 4:y * row + 1 + x * 4 + 4])

        self.assertEqual(pixel(0, 0), (0, 0, 0, 0))                     # outside the rounded tile
        self.assertEqual(pixel(4, 32), (124, 92, 255, 255))            # the violet tile
        self.assertEqual(pixel(32, 32), (255, 255, 255, 255))          # the card, between its lines


class StartAtLoginTest(unittest.TestCase):
    """startup.py, both ways, in a temporary folder: the registry itself is never opened."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.agent = os.path.join(self.dir.name, "LaunchAgents", startup.AGENT + ".plist")
        app = "/Applications/Some Apps/Scriptorium.app/Contents/MacOS/Scriptorium"     # (a space in it)
        for p in (mock.patch.object(startup, "agent_path", lambda: self.agent),
                  mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", app)):
            p.start()
            self.addCleanup(p.stop)

    def test_a_mac_writes_a_launch_agent(self):
        with mock.patch.object(startup, "MAC", True):
            self.assertFalse(startup.starts_at_sign_in())
            startup.set_start_at_sign_in(True)
            with open(self.agent, "rb") as f:
                agent = plistlib.load(f)
            self.assertEqual(agent["ProgramArguments"], [sys.executable, "--tray"])
            self.assertEqual((agent["Label"], agent["RunAtLoad"]), (startup.AGENT, True))
            self.assertTrue(startup.starts_at_sign_in())
            self.assertEqual(startup.startup_command(), startup.launch_command())     # (the space survives)
            self.assertIsNone(startup.startup_command(startup.OLD_RUN_NAME))
            startup.set_start_at_sign_in(False)
            self.assertFalse(os.path.exists(self.agent))
            startup.set_start_at_sign_in(False)                                      # (not there: no matter)

    def test_a_mac_brings_an_old_agent_up_to_date(self):
        with mock.patch.object(startup, "MAC", True):
            startup.write_entry(f'"{sys.executable}"')               # an older one, without --tray
            startup.keep_startup_entry(False)
            self.assertEqual(startup.startup_command(), startup.launch_command())
            with open(self.agent, "rb") as f:
                before = f.read()
            startup.keep_startup_entry(False)                         # up to date: left as it is
            with open(self.agent, "rb") as f:
                self.assertEqual(f.read(), before)

    @unittest.skipIf(platform.MAC, "the registry")
    def test_windows_entry_is_as_it_was(self):
        winreg = startup.winreg
        key = mock.MagicMock()
        with mock.patch.object(winreg, "OpenKey", return_value=key) as opened, \
                mock.patch.object(winreg, "SetValueEx") as set_value, \
                mock.patch.object(sys, "executable", r"C:\Program Files\Scriptorium\Scriptorium.exe"):
            self.assertEqual(startup.launch_command(), r'"C:\Program Files\Scriptorium\Scriptorium.exe" --tray')
            startup.set_start_at_sign_in(True)
        self.assertEqual(opened.call_args.args[1], startup.RUN_KEY)
        self.assertEqual(set_value.call_args.args[1:], (startup.RUN_NAME, 0, winreg.REG_SZ,
                                                        r'"C:\Program Files\Scriptorium\Scriptorium.exe" --tray'))
        with mock.patch.object(sys, "frozen", False), mock.patch.object(os.path, "exists", return_value=True), \
                mock.patch.object(sys, "executable", r"C:\Python\python.exe"):
            self.assertEqual(startup.launch_command(),
                             rf'"C:\Python\pythonw.exe" "{os.path.join(paths.APP_DIR, "Scriptorium.pyw")}" --tray')


class FoldersTest(unittest.TestCase):
    def test_a_macs_folders(self):
        home = "/Users/someone"
        lib = os.path.join(home, "Library")
        self.assertEqual(paths.home_dirs(True, {}, home),
                         (os.path.join(lib, "Application Support"), os.path.join(lib, "Caches")))
        self.assertEqual(paths.home_dirs(True, {"APPDATA": "/a", "LOCALAPPDATA": "/b"}, home), ("/a", "/b"))
        self.assertEqual(paths.home_dirs(False, {"APPDATA": "A", "LOCALAPPDATA": "B"}, home), ("A", "B"))
        self.assertEqual(paths.home_dirs(False, {}, home), (home, home))

    def test_an_environments_python(self):
        with mock.patch.object(paths, "WINDOWS", True):
            self.assertEqual(paths.venv_python("v"), os.path.join("v", "Scripts", "python.exe"))
        with mock.patch.object(paths, "WINDOWS", False):
            self.assertEqual(paths.venv_python("v"), os.path.join("v", "bin", "python"))


class LanguageToolsTest(unittest.TestCase):
    """install_odycy.py's downloads for each system, and taking uv out of them."""

    def test_which_build(self):
        self.assertEqual(install_odycy.build_name("darwin", "arm64"), "mac-arm64")
        self.assertEqual(install_odycy.build_name("darwin", "x86_64"), "mac-x86_64")
        self.assertEqual(install_odycy.build_name("win32", "AMD64"), "windows")

    def test_windows_downloads_are_as_they_were(self):
        get = install_odycy.downloads("windows")
        self.assertEqual(get["uv"], "https://github.com/astral-sh/uv/releases/download/0.13.13/"
                                    "uv-x86_64-pc-windows-msvc.zip")
        self.assertEqual(get["uv_sha256"], "b656d0fee47bfac6d2656743c74131b248aaadcfa7359fa0b0c05b07d8ed576a")
        self.assertEqual(get["python"], "https://github.com/astral-sh/python-build-standalone/releases/download/"
                                        "20261201/cpython-3.12.16%2B20261201-x86_64-pc-windows-msvc-"
                                        "install_only_stripped.tar.gz")
        self.assertEqual(get["python_sha256"], "952f83b16f7e8023bac5e1c48dba9e4c1b9a14d63341eb5433c05869093acb97")
        self.assertEqual(get["uv_member"], "uv.exe")

    def test_a_macs_downloads(self):
        for build, name in (("mac-arm64", "aarch64-apple-darwin"), ("mac-x86_64", "x86_64-apple-darwin")):
            get = install_odycy.downloads(build)
            self.assertTrue(get["uv"].endswith(f"/uv-{name}.tar.gz"))
            self.assertIn(f"-{name}-install_only_stripped.tar.gz", get["python"])
            self.assertEqual(get["uv_member"], f"uv-{name}/uv")
            self.assertTrue(all(re.fullmatch("[0-9a-f]{64}", get[k]) for k in ("uv_sha256", "python_sha256")))

    def test_taking_uv_out(self):
        with tempfile.TemporaryDirectory() as d:
            z = os.path.join(d, "uv.zip")
            with zipfile.ZipFile(z, "w") as f:
                f.writestr("uv.exe", b"windows uv")
            os.makedirs(os.path.join(d, "a"))
            install_odycy.unpack_uv(z, "uv.exe", os.path.join(d, "a", "uv.exe"))
            with open(os.path.join(d, "a", "uv.exe"), "rb") as f:
                self.assertEqual(f.read(), b"windows uv")
            t = os.path.join(d, "uv.tar.gz")
            src = os.path.join(d, "uv")
            with open(src, "wb") as f:
                f.write(b"mac uv")
            with tarfile.open(t, "w:gz") as f:
                f.add(src, "uv-aarch64-apple-darwin/uv")
            os.makedirs(os.path.join(d, "b"))
            install_odycy.unpack_uv(t, "uv-aarch64-apple-darwin/uv", os.path.join(d, "b", "uv"))
            with open(os.path.join(d, "b", "uv"), "rb") as f:
                self.assertEqual(f.read(), b"mac uv")


class MacHalfTest(unittest.TestCase):
    """What can be run of mac.py anywhere: without PyObjC (as here), it works on Tk's own windows."""

    def test_small_parts(self):
        self.assertEqual(mac.fourcc("keyb"), 0x6B657962)
        self.assertEqual(mac.applescript('say "hi"\\\nnow'), '"say \\"hi\\"\\\\ now"')
        screen = NS(origin=NS(x=0, y=0), size=NS(width=1440, height=900))
        free = NS(origin=NS(x=0, y=70), size=NS(width=1440, height=805))      # less a 25 menu bar, a 70 Dock
        self.assertEqual(mac.top_left(screen, free), (0, 25, 1440, 830))

    def test_shortcuts(self):
        keys = [(mods, key) for candidates in mac.HOTKEYS.values() for mods, key, _ in candidates]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertNotIn((mac.CONTROL | mac.OPTION, mac.KEY_SPACE), keys)    # macOS's next keyboard

    @unittest.skipIf(platform.MAC, "a Mac has AppKit to try")
    def test_without_appkit(self):
        root = tk.Tk()
        root.withdraw()
        try:
            with mock.patch.object(mac, "_appkit", False):
                top = tk.Toplevel(root)
                label = tk.Label(top)
                self.assertIs(mac.handle(label), top)
                mac.show_no_activate(top)
                root.update()
                self.assertEqual(top.state(), "normal")
                mac.hide(top)
                self.assertEqual(top.state(), "withdrawn")
                self.assertFalse(mac.activate(0))
                self.assertFalse(mac.foreground_is_fullscreen())
                self.assertEqual(mac.work_area_of_main_monitor()[:2], (0, 25))
        finally:
            root.destroy()

    @unittest.skipIf(platform.MAC, "a Mac would make a real menu-bar icon and shortcuts")
    def test_the_shell_passes_macos_requests_on(self):
        import queue
        root = tk.Tk()
        root.withdraw()
        try:
            events = queue.Queue()
            with mock.patch.object(mac, "_appkit", False):
                shell = mac.Shell(events, "icon.ico", "Scriptorium", root)
                shell.start()                       # (no Carbon here: no shortcuts, and no icon)
                self.assertTrue(shell.ready.is_set())
                shell.menu_items = [(1, "Review now\tCtrl+Option+R"), None]
                shell.set_tip("Scriptorium · 3 due")
                for command in ("::tk::mac::ReopenApplication", "::tk::mac::Quit", "::tk::mac::ShowPreferences"):
                    root.tk.call(command)
                self.assertEqual([events.get_nowait() for _ in range(3)], [("tray_click",), ("quit",), ("settings",)])
                shell.stop()
                shell.join(1)
        finally:
            root.destroy()

    def test_the_app_handles_them(self):
        from scriptorium import app
        did = []
        fake = NS(quit=lambda: did.append("quit"), open_manager=lambda: did.append("manager"),
                  manager=NS(show_page=lambda key: did.append(key)))
        app.App._handle(fake, ("quit",))
        app.App._handle(fake, ("settings",))
        self.assertEqual(did, ["quit", "manager", "settings"])


class PopUpTest(unittest.TestCase):
    """Overlay.close: on a Mac a click on the pop-up gave it the keyboard, which goes back when it closes."""

    def close(self, clicks_take_it: bool, in_front, engaged=False):
        did = []
        fake_system = NS(CLICK_TAKES_KEYBOARD=clicks_take_it, foreground=lambda: in_front,
                         hide=lambda h: did.append("hide"), activate=lambda h: did.append(("activate", h)))
        ov = NS(visible=True, engaged=engaged, hwnd="pop-up", prev_fg=4242, card=None,
                disengage=lambda: did.append("disengage"), app=NS(overlay_closed=lambda: did.append("closed")))
        with mock.patch.object(overlay, "system", fake_system):
            overlay.Overlay.close(ov)
        return did

    def test_it(self):
        self.assertEqual(self.close(True, "pop-up"), ["hide", ("activate", 4242), "closed"])     # clicked
        self.assertEqual(self.close(True, 999), ["hide", "closed"])         # another app in front: left be
        self.assertEqual(self.close(False, "pop-up"), ["hide", "closed"])   # Windows: a click doesn't take it
        self.assertEqual(self.close(False, "pop-up", engaged=True),
                         ["hide", "disengage", ("activate", 4242), "closed"])


if __name__ == "__main__":
    unittest.main()
