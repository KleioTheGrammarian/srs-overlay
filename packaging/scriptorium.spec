# PyInstaller spec for Scriptorium.exe, on a Mac Scriptorium.app, and on Linux the Scriptorium program;
# packaging/build.py runs it on Windows, packaging/build_mac.py on a Mac, packaging/build_linux.py on Linux.
# One folder (dist/Scriptorium): Scriptorium.exe (on Linux, Scriptorium), and _internal with Python, Tcl/Tk
# and the app; on a Mac that folder is put in Scriptorium.app. The app's code is in it twice: compiled, for
# the program, and as source, in src, for OdyCy's and LatinCy's own Python to run when reading
# texts. The sources have a folder of their own: next to the build's compiled modules (made for its
# Python), OdyCy's Python would load those and fail. The other systems' parts of ui/platform are left
# out: they're never imported.
import os
import re
import sys

MAC = sys.platform == "darwin"
WINDOWS = sys.platform == "win32"
LINUX = not (MAC or WINDOWS)
HALF = "mac" if MAC else "windows" if WINDOWS else "linux"     # this system's part of ui/platform
ROOT = os.path.dirname(SPECPATH)
BUILD = os.path.join(SPECPATH, "build")
with open(os.path.join(ROOT, "scriptorium", "version.py"), encoding="utf-8") as f:
    VERSION = re.search(r'VERSION = "([^"]+)"', f.read()).group(1)


def files(folder, ext):
    """Every file under one of the project's folders with this ending, as [(its path, the folder it's in, from ROOT)]"""
    return [(os.path.join(base, n), os.path.relpath(base, ROOT))
            for base, _, names in os.walk(os.path.join(ROOT, folder)) for n in sorted(names) if n.endswith(ext)]


# the other systems' parts of ui/platform are left out, as source and compiled (ui/platform/__init__.py names
# them all)
OTHERS = [n for n in ("windows", "mac", "linux") if n != HALF]
code = [(path, folder) for path, folder in files("scriptorium", ".py")
        if not any(path.endswith(os.path.join("scriptorium", "ui", "platform", f"{n}.py")) for n in OTHERS)]
sources = [(path, os.path.join("src", folder)) for path, folder in code]
sources.append((os.path.join(ROOT, "Scriptorium.pyw"), "src"))
# every module by name, as most windows and tools are only imported when they're needed
modules = [f"{folder}.{os.path.basename(path)[:-3]}".replace(os.sep, ".").removesuffix(".__init__") for path, folder in code]

a = Analysis(
    [os.path.join(ROOT, "Scriptorium.pyw")],
    pathex=[ROOT],
    # what ships with the app: the decks, the lists of manuscripts, their marks and translations, who people are, the
    # words of the catalog's texts, the tutorial of the Notes page, and what the scripts of its
    # graphs find and their docs
    datas=sources + files("resources", ".tsv") + files("resources", ".json") + files("resources", ".txt")
    + files("resources", ".db") + [f for ext in (".md", ".canvas", ".ink") for f in files("resources/tutorial", ext)]
    + [f for ext in (".md", ".lua") for f in files("resources/scripting", ext)],
    # (a Mac's menu-bar icon needs PyObjC; Linux's tray icon jeepney; both carry certifi's certificates. On
    # Linux, Pillow finds Tk for its pictures with _tkinter_finder.)
    hiddenimports=modules + ["PIL.ImageTk", "lupa.lua54"] + (["AppKit", "Foundation", "certifi"] if MAC else [])
    + (["certifi", "jeepney", "jeepney.bus_messages", "jeepney.io.blocking", "PIL._tkinter_finder"] if LINUX else []),
    excludes=["idlelib", "turtledemo", "turtle", "lib2to3", "test", "lupa.tests"]
    + [f"lupa.{n}" for n in ("lua51", "lua52", "lua53", "lua55", "luajit20", "luajit21")]     # (scripting/sandbox.py: only one)
    + [f"scriptorium.ui.platform.{n}" for n in OTHERS]
    + ([] if MAC else ["AppKit", "Foundation", "objc"])
    + (["readline"] if LINUX else ["jeepney"]),     # (the app has no console: Linux's Python would bring GNU's)
)
if LINUX:
    # The system's own X11, font and compression libraries and C++ runtime, which every Linux desktop has, are
    # used rather than the build machine's copies: a newer system's fontconfig, say, has settings an older one
    # can't read, and its libraries may need a newer libstdc++. Tk, Xft and Xss, which a desktop may not have,
    # are carried (Pillow's own libraries, in its folder, too).
    SYSTEM_LIBS = re.compile(r"lib(X11|X11-xcb|xcb[-\w]*|Xext|Xrender|Xau|Xdmcp|fontconfig|freetype|expat|z|bz2|png16"
                             r"|brotli\w*|bsd|md|stdc\+\+|gcc_s)\.so")
    a.binaries = [b for b in a.binaries if not (b[1].startswith(("/usr/lib", "/lib"))
                                                and SYSTEM_LIBS.match(os.path.basename(b[1])))]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Scriptorium",
    console=False,
    icon=os.path.join(BUILD, "icon.ico") if WINDOWS else None,
    version=os.path.join(BUILD, "version.txt") if WINDOWS else None,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Scriptorium", upx=False)
if MAC:
    app = BUNDLE(
        coll,
        name="Scriptorium.app",
        icon=os.path.join(BUILD, "icon.png"),           # PyInstaller makes the .icns from it, with Pillow
        bundle_identifier="org.scriptorium.Scriptorium",    # (startup.AGENT, the launch agent's label)
        version=VERSION,
        info_plist={
            "CFBundleDisplayName": "Scriptorium",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "LSMinimumSystemVersion": "11.0",
            "LSApplicationCategoryType": "public.app-category.education",
            "NSHighResolutionCapable": True,
            "NSHumanReadableCopyright": "Free software: GNU GPL 3 or later",
        },
    )
