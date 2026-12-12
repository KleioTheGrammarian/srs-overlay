# PyInstaller spec for Scriptorium.exe; packaging/build.py runs it.
# One folder (dist/Scriptorium): Scriptorium.exe, and _internal with Python, Tcl/Tk and the
# app. The tools are in it twice: compiled, for `Scriptorium.exe --tool <name>.py`, and as
# source (with the app's sources, in _internal/src), for OdyCy's own Python to run when
# importing texts. The sources have a folder of their own: next to the build's compiled
# modules (made for its Python), OdyCy's Python would load those and fail.
import glob
import os

ROOT = os.path.dirname(SPECPATH)
BUILD = os.path.join(SPECPATH, "build")
TOOLS = ["build_lexicon", "build_latin", "build_library", "build_grammar", "install_odycy", "install_latincy"]

sources = [(p, "src") for p in glob.glob(os.path.join(ROOT, "*.py")) if not os.path.basename(p).startswith("test_")]
# (read_sentences.py only ever runs in OdyCy's or LatinCy's Python, so only its source is here)
sources += [(os.path.join(ROOT, "tools", t + ".py"), os.path.join("src", "tools")) for t in TOOLS + ["read_sentences"]]
# the decks every new copy adds to its deck list (shipped_decks.py)
decks = [(p, os.path.join("decks", os.path.basename(os.path.dirname(p))))
         for p in glob.glob(os.path.join(ROOT, "decks", "*", "*.tsv"))]
# the list of digitized manuscripts, for the Manuscript column (manuscripts.py)
manuscripts = [(os.path.join(ROOT, "manuscripts", "manuscripts.json"), "manuscripts"),
               # and the marks files: where the text is on each page, from projects that placed it
               (os.path.join(ROOT, "manuscripts", "marks", "*.json"), os.path.join("manuscripts", "marks"))]

a = Analysis(
    [os.path.join(ROOT, "Scriptorium.pyw")],
    pathex=[ROOT, os.path.join(ROOT, "tools")],
    datas=sources + decks + manuscripts,
    hiddenimports=TOOLS + ["toolrun", "selftest", "firstrun", "manuscript", "iiif", "places_window", "concordance",
                           "citations", "grammar_rules", "grammar_links", "grammar_tab", "production_page",
                           "composition", "sentence_reader", "PIL.ImageTk"],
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
