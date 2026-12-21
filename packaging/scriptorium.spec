# PyInstaller spec for Scriptorium.exe, and on a Mac Scriptorium.app; packaging/build.py runs it on
# Windows, packaging/build_mac.py on a Mac.
# One folder (dist/Scriptorium): Scriptorium.exe, and _internal with Python, Tcl/Tk and the
# app; on a Mac that folder is put in Scriptorium.app. The app's code is in it twice: compiled, for
# the program, and as source, in src, for OdyCy's and LatinCy's own Python to run when reading
# texts. The sources have a folder of their own: next to the build's compiled modules (made for its
# Python), OdyCy's Python would load those and fail. The other system's half of ui/platform is left
# out: it's never imported.
import os
import re
import sys

MAC = sys.platform == "darwin"
ROOT = os.path.dirname(SPECPATH)
BUILD = os.path.join(SPECPATH, "build")
with open(os.path.join(ROOT, "scriptorium", "version.py"), encoding="utf-8") as f:
    VERSION = re.search(r'VERSION = "([^"]+)"', f.read()).group(1)


def files(folder, ext):
    """Every file under one of the project's folders with this ending, as [(its path, the folder it's in, from ROOT)]"""
    return [(os.path.join(base, n), os.path.relpath(base, ROOT))
            for base, _, names in os.walk(os.path.join(ROOT, folder)) for n in sorted(names) if n.endswith(ext)]


# the other system's half of ui/platform is left out, as source and compiled (ui/platform/__init__.py names both)
OTHER = os.path.join("scriptorium", "ui", "platform", "windows.py" if MAC else "mac.py")
code = [(path, folder) for path, folder in files("scriptorium", ".py") if not path.endswith(OTHER)]
sources = [(path, os.path.join("src", folder)) for path, folder in code]
sources.append((os.path.join(ROOT, "Scriptorium.pyw"), "src"))
# every module by name, as most windows and tools are only imported when they're needed
modules = [f"{folder}.{os.path.basename(path)[:-3]}".replace(os.sep, ".").removesuffix(".__init__") for path, folder in code]

a = Analysis(
    [os.path.join(ROOT, "Scriptorium.pyw")],
    pathex=[ROOT],
    # what ships with the app: the decks, the list of manuscripts and its marks files
    datas=sources + files("resources", ".tsv") + files("resources", ".json"),
    hiddenimports=modules + ["PIL.ImageTk"] + (["AppKit", "Foundation", "certifi"] if MAC else []),
    excludes=["idlelib", "turtledemo", "turtle", "lib2to3", "test"]
    + (["scriptorium.ui.platform.windows"] if MAC else ["scriptorium.ui.platform.mac", "AppKit", "Foundation", "objc"]),
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Scriptorium",
    console=False,
    icon=None if MAC else os.path.join(BUILD, "icon.ico"),
    version=None if MAC else os.path.join(BUILD, "version.txt"),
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
