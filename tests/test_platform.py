"""Windows, the Mac and Linux: ui/platform's three parts have the same names (INTERFACE) and the app uses no
others; only that folder, and the few modules listed here, reach the systems' own functions; and what can be
checked of the Mac's and Linux's sides away from them is: the start at login, their folders, the language
tools' downloads, the shared helpers for the mouse and the keys, and each part's own small pieces (on Linux,
with an X11 screen, some of its X11 too). None of it touches the registry, a launch agent, an autostart entry
or anything else outside a temporary folder.

Run with:  python -m unittest tests.test_platform -v
"""
import ast
import importlib.util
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
from scriptorium.ui.platform import linux, mac

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGE = os.path.join(ROOT, "scriptorium")
HALVES = {name: os.path.join(PACKAGE, "ui", "platform", f"{name}.py") for name in ("windows", "mac", "linux")}
# the systems' own modules, and which of ours may import them
SYSTEM_MODULES = {"ctypes", "winreg", "msvcrt", "fcntl", "AppKit", "Foundation", "objc", "Quartz"}
MAY_USE_THE_SYSTEM = {"ui.platform.windows", "ui.platform.mac", "ui.platform.linux", "startup", "toolrun", "selftest"}
X11 = sys.platform.startswith("linux") and bool(os.environ.get("DISPLAY"))      # an X11 screen to try things on
JEEPNEY = importlib.util.find_spec("jeepney") is not None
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
    """The three parts, read as code (none has to be importable here)."""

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
            w = self.halves["windows"][name]
            for other in ("mac", "linux"):
                o = self.halves[other][name]
                self.assertEqual(type(w), type(o), f"{name}, {other}")
                if isinstance(w, ast.FunctionDef):
                    self.assertEqual(args(w), args(o), f"{name}, {other}")

    def test_the_app_uses_no_more_of_a_shell_than_all_have(self):
        used = set()
        for path in our_modules().values():
            used |= set(re.findall(r"\bshell\.(\w+)", source(path)))
        windows = shell_names(self.halves["windows"]["Shell"]) | {"start", "join"}     # (a Thread's)
        self.assertEqual(sorted(used - windows), [])
        for other in ("mac", "linux"):
            self.assertEqual(sorted(used - shell_names(self.halves[other]["Shell"])), [], other)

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
                    if mod in ("scriptorium.ui.platform.windows", "scriptorium.ui.platform.mac",
                               "scriptorium.ui.platform.linux") and name != "ui.platform":
                        wrong.append(f"{name} imports {mod}: use ui.platform's `system`")
            text = source(path)
            if "os.startfile" in text and name != "ui.platform.windows":
                wrong.append(f"{name} uses os.startfile: use system.open_path")
            if re.search(r"sys\.platform|os\.name\b", text) and name not in MAY_ASK:
                wrong.append(f"{name} asks which system it's on")
        self.assertEqual(wrong, [])

    def test_the_build_leaves_the_others_out(self):
        spec = source(os.path.join(ROOT, "packaging", "scriptorium.spec"))
        self.assertIn('HALF = "mac" if MAC else "windows" if WINDOWS else "linux"', spec)
        self.assertIn('OTHERS = [n for n in ("windows", "mac", "linux") if n != HALF]', spec)
        self.assertIn('os.path.join("scriptorium", "ui", "platform", f"{n}.py")) for n in OTHERS', spec)   # sources
        self.assertIn('[f"scriptorium.ui.platform.{n}" for n in OTHERS]', spec)                           # compiled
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

    def test_githubs_linux_builds_with_the_same_python(self):
        sys.path.insert(0, os.path.join(ROOT, "packaging"))
        try:
            import build
        finally:
            sys.path.remove(os.path.join(ROOT, "packaging"))
        workflow = source(os.path.join(ROOT, ".github", "workflows", "linux.yml"))
        version = re.search(r'python-version: "(\d+\.\d+)\.\d+"', workflow)
        self.assertEqual(version and version.group(1), build.PYTHON)
        self.assertIn("python packaging/build_linux.py", workflow)
        self.assertIn("libtk8.6", workflow)                 # (Ubuntu's Tk: the build stops without Xft)
        self.assertIn('JEEPNEY = "jeepney==', source(os.path.join(ROOT, "packaging", "build_linux.py")))
        for f in ("install.sh", "uninstall.sh"):            # Linux's line ends, in the repository and the archive
            with open(os.path.join(ROOT, "packaging", "linux", f), "rb") as script:
                self.assertNotIn(b"\r", script.read(), f)
        self.assertIn("*.sh text eol=lf", source(os.path.join(ROOT, ".gitattributes")))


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

    @unittest.skipIf(platform.MAC, "Windows' keys (and Linux's)")
    def test_windows_shortcuts_are_as_they_were(self):
        root = tk.Tk()
        root.withdraw()
        try:
            f = tk.Frame(root)
            platform.bind_shortcut(f, "<Control-s>", lambda e: None)
            platform.bind_right_click(f, lambda e: None)
            keys = tk.Frame(root)                   # (Tk 9 has another name for Windows' menu key than 8.6)
            for key in platform.MENU_KEYS:
                keys.bind(key, lambda e: None)
            self.assertEqual(len(keys.bind()), 2)
            self.assertEqual(set(f.bind()), {"<Control-Key-s>", "<Button-3>", *keys.bind()})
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

    def test_linux_writes_an_autostart_entry(self):
        entry = os.path.join(self.dir.name, "autostart", startup.DESKTOP_FILE)
        with mock.patch.object(startup, "MAC", False), mock.patch.object(startup, "LINUX", True), \
                mock.patch.object(startup, "agent_path", lambda: entry):
            self.assertFalse(startup.starts_at_sign_in())
            startup.set_start_at_sign_in(True)
            with open(entry, encoding="utf-8", newline="") as f:
                text = f.read()
            self.assertIn(f'\nExec="{sys.executable}" --tray\n', text)        # (quoted: there's a space)
            self.assertTrue(text.startswith("[Desktop Entry]\nType=Application\n"))
            self.assertNotIn("\r", text)
            self.assertEqual(startup.startup_command(), startup.launch_command())
            self.assertIsNone(startup.startup_command(startup.OLD_RUN_NAME))
            with open(entry, "a", encoding="utf-8") as f:
                f.write("Hidden=true\n")                # turned off in the desktop's settings: still there
            self.assertTrue(startup.starts_at_sign_in())
            startup.keep_startup_entry(True)                # (and left as it is)
            with open(entry, encoding="utf-8") as f:
                self.assertIn("Hidden=true", f.read())
            startup.set_start_at_sign_in(False)
            self.assertFalse(os.path.exists(entry))
            startup.set_start_at_sign_in(False)

    def test_a_desktop_entrys_exec(self):
        # the Desktop Entry Specification's examples: quoted where needed, \ " ` $ escaped in quotes, % doubled,
        # and the file's own escape for a backslash on top
        self.assertEqual(startup.desktop_exec(["/usr/bin/scriptorium", "--tray"]), "/usr/bin/scriptorium --tray")
        self.assertEqual(startup.desktop_exec(["/a b/S"]), '"/a b/S"')
        self.assertEqual(startup.desktop_exec(["/a\\b"]), '"/a\\\\\\\\b"')
        self.assertEqual(startup.desktop_exec(['say "$x"', "100%"]), '"say \\\\\"\\\\$x\\\\\"" 100%%')
        for args in (["/opt/My Apps/S", "--tray"], ["/x/y\\z", "a%b", 'q"`$', "t\tu", ""],
                     ["/usr/bin/python3", "/home/me/Scriptorium.pyw", "--tray"]):
            self.assertEqual(startup.exec_args(startup.desktop_exec(args)), args)
        self.assertEqual(startup.entry_exec("[Desktop Entry]\nName=x\nExec = /a b\n[Desktop Action n]\nExec=c\n"),
                         "/a b")
        self.assertIsNone(startup.entry_exec("[Desktop Action n]\nExec=c\n"))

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

    def test_another_copys_entry_is_left_alone(self):
        """A copy run from a folder keeps its own data, so it leaves the installed copy's entry as it is, though its
        own settings say to start at sign-in; and the other way round. An entry whose program is gone is nobody's."""
        def put(*parts):
            path = os.path.join(self.dir.name, *parts)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8"):
                pass
            return path

        exe, newer = put("Installed Here", "Scriptorium.exe"), put("Installed There", "Scriptorium.exe")
        python = put("Python", "python.exe")
        one, two = (put(f"Copy {n}", "Scriptorium.pyw") for n in (1, 2))
        entries = {}

        def run_as(pyw=None, program=None):
            """This copy: run from a folder, or the packaged program."""
            return mock.patch.multiple(sys, frozen=pyw is None, executable=program or python), \
                mock.patch.object(paths, "APP_DIR", os.path.dirname(pyw or program))

        def start(wanted, pyw=None, program=None):
            a, b = run_as(pyw, program)
            with a, b:
                startup.keep_startup_entry(wanted)
                return startup.starts_at_sign_in(), startup.launch_command()

        def start_in_settings(on, pyw=None, program=None):
            a, b = run_as(pyw, program)
            with a, b:
                startup.set_start_at_sign_in(on)

        for system in ("windows", "mac", "linux"):
            entries.clear()
            with self.subTest(system), mock.patch.object(startup, "MAC", system == "mac"), \
                    mock.patch.object(startup, "LINUX", system == "linux"), \
                    mock.patch.object(startup, "startup_command", lambda name=startup.RUN_NAME: entries.get(name)), \
                    mock.patch.object(startup, "write_entry", lambda c: entries.update({startup.RUN_NAME: c})), \
                    mock.patch.object(startup, "delete_entry", lambda name=startup.RUN_NAME: entries.pop(name, None)):
                on, installed = start(True, program=exe)
                self.assertTrue(on)
                self.assertEqual(entries, {startup.RUN_NAME: installed})
                on, _ = start(True, pyw=one)                        # a copy in a folder, which wants it too
                self.assertFalse(on, "it isn't this copy that starts")
                self.assertEqual(entries, {startup.RUN_NAME: installed})
                start_in_settings(False, pyw=one)                   # unticked there: not its entry to take out
                self.assertEqual(entries, {startup.RUN_NAME: installed})
                start_in_settings(True, pyw=one)                    # ticked there: you asked for it
                _, mine = start(True, pyw=one)
                self.assertEqual(entries, {startup.RUN_NAME: mine})
                start(True, program=exe)                            # and now the installed one leaves it
                start(True, pyw=two)                                # as does a copy in another folder
                self.assertEqual(entries, {startup.RUN_NAME: mine})
                os.rename(one, one + ".gone")                       # the folder's gone or moved: the next takes it
                on, other = start(True, pyw=two)
                os.rename(one + ".gone", one)
                self.assertEqual((on, entries), (True, {startup.RUN_NAME: other}))
                entries[startup.RUN_NAME] = installed               # a newer version installed somewhere else has
                on, updated = start(False, program=newer)           # the same cards: it's brought up to date
                self.assertEqual((on, entries), (True, {startup.RUN_NAME: updated}))
                start_in_settings(False, program=newer)
                self.assertEqual(entries, {})

    @unittest.skipUnless(sys.platform == "win32", "the registry")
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

    def test_linuxs_folders(self):
        home = "/home/someone"
        self.assertEqual(paths.home_dirs(False, {}, home, True),
                         (os.path.join(home, ".local", "share"), os.path.join(home, ".cache")))
        self.assertEqual(paths.home_dirs(False, {"XDG_DATA_HOME": "/d", "XDG_CACHE_HOME": "/c"}, home, True),
                         ("/d", "/c"))
        self.assertEqual(paths.home_dirs(False, {"APPDATA": "/a", "LOCALAPPDATA": "/b", "XDG_DATA_HOME": "/d"},
                                         home, True), ("/a", "/b"))       # (the tests' and self-test's folders)

    def test_which_certificates(self):
        certifi = NS(where=lambda: "/certifi/cacert.pem")
        with mock.patch.dict(sys.modules, {"certifi": certifi}):
            self.assertIsNone(paths.certificates_file("win32", None))                   # Windows' own
            self.assertIsNone(paths.certificates_file("linux", "/usr/lib/ssl/cert.pem"))  # Python found a file
            fedora = "/etc/pki/tls/certs/ca-bundle.crt"
            self.assertEqual(paths.certificates_file("linux", None, lambda p: p == fedora), fedora)
            self.assertEqual(paths.certificates_file("linux", None, lambda p: p.startswith("/etc/")),
                             "/etc/ssl/certs/ca-certificates.crt")          # (Debian's and Ubuntu's first)
            self.assertEqual(paths.certificates_file("linux", None, lambda p: False), "/certifi/cacert.pem")
            self.assertEqual(paths.certificates_file("darwin", None, lambda p: True), "/certifi/cacert.pem")
        with mock.patch.dict(sys.modules, {"certifi": None}):                     # (none: Python's own, then)
            self.assertIsNone(paths.certificates_file("linux", None, lambda p: False))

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
        self.assertEqual(install_odycy.build_name("linux", "x86_64"), "linux-x86_64")
        self.assertEqual(install_odycy.build_name("linux", "aarch64"), "linux-aarch64")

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

    def test_linuxs_downloads(self):
        for build, name, uv_sha in (
                ("linux-x86_64", "x86_64-unknown-linux-gnu",
                 "f5721ccf97321af0b405ca7d615a830a332848e3dfb293bcd93e95c829ab37a9"),
                ("linux-aarch64", "aarch64-unknown-linux-gnu",
                 "0fde2c32458c8679c6abfd391a99a3c313527d777859ac2331aa9882bff0aa9e")):
            get = install_odycy.downloads(build)
            self.assertTrue(get["uv"].endswith(f"/0.13.13/uv-{name}.tar.gz"))
            self.assertEqual(get["uv_sha256"], uv_sha)
            self.assertIn(f"cpython-3.12.16%2B20261201-{name}-install_only_stripped.tar.gz", get["python"])
            self.assertEqual(get["uv_member"], f"uv-{name}/uv")
            self.assertRegex(get["python_sha256"], "^[0-9a-f]{64}$")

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


class LinuxHalfTest(unittest.TestCase):
    """linux.py's small parts, anywhere; the tray icon's D-Bus answers where jeepney is; starting once, the
    mouse wheel and X11 itself on Linux with an X11 screen (on GitHub, Xvfb's)."""

    def test_which_desktop(self):
        self.assertTrue(linux.is_wayland({"XDG_SESSION_TYPE": "wayland", "DISPLAY": ":0"}))
        self.assertTrue(linux.is_wayland({"WAYLAND_DISPLAY": "wayland-0"}))
        self.assertFalse(linux.is_wayland({"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"}))
        self.assertFalse(linux.is_wayland({}))

    def test_small_parts(self):
        self.assertEqual(linux.xft_dpi("Xft.antialias:\t1\nXft.dpi:\t144\n"), 144.0)
        self.assertIsNone(linux.xft_dpi("Xft.antialias:\t1\n"))
        self.assertIsNone(linux.xft_dpi("Xft.dpi: lots\n"))
        self.assertEqual(linux.gdbus_number("(uint64 5231,)\n"), 5231)
        self.assertEqual(linux.gdbus_number("(uint32 12,)"), 12)
        self.assertIsNone(linux.gdbus_number(""))
        self.assertEqual(linux.argb([[(1, 2, 3, 4), (5, 6, 7, 8)]]), bytes((4, 1, 2, 3, 8, 5, 6, 7)))
        self.assertEqual(set(linux.COMMANDS), {"show", "review", "add"})
        self.assertEqual(linux.COMMANDS["review"], ("hotkey", linux.HOTKEY_REVIEW, 0))

    def test_the_main_screens_free_part(self):
        screens = [(False, 0, 0, 1920, 1080), (True, 1920, 0, 4480, 1440)]
        self.assertEqual(linux.main_work_area(screens, [0, 32, 4480, 1408], (4480, 1440)), (1920, 32, 4480, 1440))
        self.assertEqual(linux.main_work_area(screens, [], (4480, 1440)), (1920, 0, 4480, 1440))
        self.assertEqual(linux.main_work_area([], [], (1920, 1080)), (0, 0, 1920, 1080))
        self.assertEqual(linux.main_work_area([(False, 0, 0, 800, 600)], [0, 0, 0, 0], (800, 600)), (0, 0, 800, 600))

    def test_shortcuts(self):
        keys = [(mods, key) for candidates in linux.HOTKEYS.values() for mods, key, _ in candidates]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertIn(0, linux.LOCKS)
        names = [name for candidates in linux.HOTKEYS.values() for _, _, name in candidates]
        windows_names = re.findall(r'"(Ctrl\+[^"]+)"', source(HALVES["windows"]))
        self.assertEqual(names, windows_names)          # the same shortcuts as on Windows, in the same order
        with mock.patch.object(linux, "WAYLAND", False):
            self.assertEqual(linux.hotkey_fallback(linux.HOTKEY_REVIEW), "none free")
        with mock.patch.object(linux, "WAYLAND", True), mock.patch.object(linux.shutil, "which", lambda n: None):
            self.assertTrue(linux.hotkey_fallback(linux.HOTKEY_REVIEW).endswith(" --now"))
            self.assertTrue(linux.hotkey_fallback(linux.HOTKEY_ADD).endswith(" --add"))
            self.assertNotIn("--tray", linux.hotkey_fallback(linux.HOTKEY_ADD))

    def test_the_tray_menu(self):
        items = [(1, "Review now (3 due)\tCtrl+Alt+Space"), None, (9, "Quit_it")]
        self.assertEqual(linux.menu_entries(items), [
            (1, {"label": ("s", "Review now (3 due)   (Ctrl+Alt+Space)"), "enabled": ("b", True),
                 "visible": ("b", True)}),
            (linux.SEPARATOR_IDS + 1, {"type": ("s", "separator")}),
            (9, {"label": ("s", "Quit__it"), "enabled": ("b", True), "visible": ("b", True)})])
        top = linux.menu_layout(items)
        self.assertEqual(top[0], 0)
        self.assertEqual([child[1][0] for child in top[2]], [1, linux.SEPARATOR_IDS + 1, 9])

    @unittest.skipUnless(JEEPNEY, "jeepney (the Linux build carries it)")
    def test_the_tray_answers(self):
        import queue

        from jeepney import DBusAddress, MessageType, new_method_call
        events = queue.Queue()
        shell = linux.Shell(events, "icon.ico", "Scriptorium · 3 due")
        shell.menu_items = [(1, "Review now\tCtrl+Alt+Space"), None, (9, "Quit")]
        icon = linux.StatusIcon(shell)
        sent = []
        icon.conn = NS(send=sent.append)
        item = DBusAddress(linux.ITEM_PATH, "org.example.Tray", linux.SNI)
        menu = DBusAddress(linux.MENU_PATH, "org.example.Tray", linux.DBUSMENU)
        props = DBusAddress(linux.ITEM_PATH, "org.example.Tray", linux.PROPERTIES)

        def ask(msg):
            icon.answer(msg)
            reply = sent.pop()
            self.assertEqual(reply.header.message_type, MessageType.method_return, reply.body)
            return reply.body

        ask(new_method_call(item, "Activate", "ii", (0, 0)))
        self.assertEqual(events.get_nowait(), ("tray_click",))
        revision, layout = ask(new_method_call(menu, "GetLayout", "iias", (0, -1, [])))
        self.assertEqual([child[1][0] for child in layout[2]], [1, linux.SEPARATOR_IDS + 1, 9])
        ask(new_method_call(menu, "Event", "isvu", (9, "clicked", ("i", 0), 0)))
        ask(new_method_call(menu, "Event", "isvu", (linux.SEPARATOR_IDS + 1, "clicked", ("i", 0), 0)))
        self.assertEqual(events.get_nowait(), ("menu", 9))
        self.assertTrue(events.empty())                 # (a separator isn't a command)
        everything = ask(new_method_call(props, "GetAll", "s", (linux.SNI,)))[0]
        self.assertEqual(everything["ToolTip"][1][2:], ("Scriptorium", "Scriptorium · 3 due"))
        self.assertEqual(everything["Menu"], ("o", linux.MENU_PATH))
        self.assertEqual([size for size, _, _ in everything["IconPixmap"][1]], [22, 32, 48])
        self.assertTrue(all(len(data) == 4 * size * size for size, _, data in everything["IconPixmap"][1]))
        icon.answer(new_method_call(item, "NoSuchThing"))
        self.assertEqual(sent.pop().header.message_type, MessageType.error)
        shell.tray = icon
        shell.menu_items = [(1, "Review now")]          # the tray is told the menu changed
        self.assertEqual(icon.outbox.get_nowait(), ("menu",))

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux's locks and sockets")
    def test_one_copy_at_a_time(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(linux, "runtime_path", lambda name, ending: os.path.join(d, f"{name}.{ending}")):
            saved = linux._lock, linux._commands, linux._lock_path, linux._socket_path
            first = ()
            try:
                self.assertTrue(linux.single_instance("ScriptoriumTest"))
                first = linux._lock, linux._commands
                self.assertFalse(linux.single_instance("ScriptoriumTest"))     # (a second copy's open)
                self.assertTrue(linux.show_running("review"))
                first[1].settimeout(2)
                self.assertEqual(first[1].recv(64), b"review")
                with open(os.path.join(d, "ScriptoriumTest.lock"), encoding="utf-8") as f:
                    self.assertEqual(f.read(), str(os.getpid()))
            finally:
                for thing in first:
                    thing.close()
                linux._lock, linux._commands, linux._lock_path, linux._socket_path = saved

    def test_the_wheel_from_tk_86s_buttons(self):
        root = tk.Tk()
        root.withdraw()
        try:
            kept = linux.wheel_from_buttons(root)
            self.assertEqual(kept, [])                  # every kind of widget with buttons' bindings has the wheel's
            if root.tk.call("tk", "windowingsystem") == "x11":
                self.assertEqual(root.bind_class("Text", "<Button-4>"), "")
                self.assertNotEqual(root.bind_class("Text", "<MouseWheel>"), "")
            top = tk.Toplevel(root)
            canvas = tk.Canvas(top, width=50, height=50)
            canvas.pack()
            got = []
            canvas.bind("<MouseWheel>", lambda e: got.append((e.delta, bool(e.state & 1))))
            top.update()
            canvas.event_generate("<Button-4>", x=5, y=5)
            canvas.event_generate("<Button-5>", x=5, y=5, state=1)
            self.assertEqual(got, [(120, False), (-120, True)])
        finally:
            root.destroy()

    @unittest.skipUnless(X11, "an X11 screen")
    def test_x11(self):
        root = tk.Tk()
        try:
            linux.prepare(root, os.path.join(tempfile.gettempdir(), "scriptorium-test-icon.ico"))
            top = tk.Toplevel(root)
            top.geometry("200x100+50+50")
            top.update()
            w = linux.wrapper(top)
            self.assertNotEqual(w, 0)
            linux.set_numbers(w, "_SCRIPTORIUM_TEST", linux.XA_CARDINAL, [7, 0xFFFFFFFF])
            self.assertEqual(linux.numbers(w, "_SCRIPTORIUM_TEST"), [7, 0xFFFFFFFF])
            self.assertEqual(linux.numbers(w, "_NO_SUCH_PROPERTY"), [])
            linux.title_bar(top)
            linux.title_bar(top, light=True)
            left, up, right, down = linux.work_area_of_main_monitor()
            self.assertTrue(right > left and down > up)
            self.assertGreaterEqual(linux.idle_ms(), 0)
            self.assertIsInstance(linux.foreground_is_fullscreen(), bool)
            linux.show_no_activate(top)
            linux.hide(top)
            self.assertEqual(top.state(), "withdrawn")
            pop = tk.Toplevel(root)                         # the pop-up, as Overlay makes it, on Wayland
            pop.overrideredirect(True)
            pop.geometry("200x100+-30000+-30000")
            with mock.patch.object(linux, "WAYLAND", True):
                linux.make_overlay_window(pop)
                self.assertFalse(pop.overrideredirect())
                self.assertIn(str(pop), linux._overlays)
                self.assertEqual(linux.numbers(linux.wrapper(pop), "_MOTIF_WM_HINTS"), [2, 0, 0, 0, 0])
                self.assertEqual(linux.numbers(linux.wrapper(pop), "_NET_WM_DESKTOP"), [0xFFFFFFFF])
                linux.hide(pop)
                pop.geometry("200x100+50+50")
                linux.show_no_activate(pop)
                root.update()
                self.assertEqual(pop.state(), "normal")
                linux.hide(pop)
        finally:
            linux._overlays.clear()
            root.destroy()

    @unittest.skipUnless(X11, "an X11 screen")
    def test_a_shortcut_another_program_has(self):
        # Two sets of shortcuts, as if two programs: the second gets each action's next choice, and the X
        # server's refusal of the first (BadAccess) doesn't stop the program, as Tk's own handler would.
        import queue
        root = tk.Tk()
        root.withdraw()
        first, second = linux.Keys(queue.Queue(), root), linux.Keys(queue.Queue(), root)
        try:
            got = first.register()
            if linux.HOTKEY_REVIEW not in got:
                self.skipTest("this desktop has the shortcuts already")
            self.assertEqual(got[linux.HOTKEY_REVIEW], "Ctrl+Alt+Space")
            taken = second.register()
            self.assertNotEqual(taken.get(linux.HOTKEY_REVIEW), "Ctrl+Alt+Space")
            root.update()
            first.stop()                                    # let go: another program may have it now
            self.assertIsNone(first.dpy)
        finally:
            first.stop()
            second.stop()
            root.destroy()


if __name__ == "__main__":
    unittest.main()
