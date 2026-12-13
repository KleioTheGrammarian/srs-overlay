# PyInstaller spec for Scriptorium.exe; packaging/build.py runs it.
# One folder (dist/Scriptorium): Scriptorium.exe, and _internal with Python, Tcl/Tk and the
# app. The app's code is in it twice: compiled, for Scriptorium.exe, and as source, in
# _internal/src, for OdyCy's and LatinCy's own Python to run when reading texts. The sources
# have a folder of their own: next to the build's compiled modules (made for its Python),
# OdyCy's Python would load those and fail.
import os

ROOT = os.path.dirname(SPECPATH)
BUILD = os.path.join(SPECPATH, "build")


def files(folder, ext):
    """Every file under one of the project's folders with this ending, as [(its path, the folder it's in, from ROOT)]"""
    return [(os.path.join(base, n), os.path.relpath(base, ROOT))
            for base, _, names in os.walk(os.path.join(ROOT, folder)) for n in sorted(names) if n.endswith(ext)]


code = files("scriptorium", ".py")
sources = [(path, os.path.join("src", folder)) for path, folder in code]
sources.append((os.path.join(ROOT, "Scriptorium.pyw"), "src"))
# every module by name, as most windows and tools are only imported when they're needed
modules = [f"{folder}.{os.path.basename(path)[:-3]}".replace(os.sep, ".").removesuffix(".__init__") for path, folder in code]

a = Analysis(
    [os.path.join(ROOT, "Scriptorium.pyw")],
    pathex=[ROOT],
    # what ships with the app: the decks, the list of manuscripts and its marks files
    datas=sources + files("resources", ".tsv") + files("resources", ".json"),
    hiddenimports=modules + ["PIL.ImageTk"],
    excludes=["idlelib", "turtledemo", "turtle", "lib2to3", "test"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Scriptorium",
    console=False,
    icon=os.path.join(BUILD, "icon.ico"),
    version=os.path.join(BUILD, "version.txt"),
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Scriptorium", upx=False)
