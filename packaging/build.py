"""Build the Windows installer, Scriptorium-Setup-<version>.exe:

    py packaging\\build.py

1. A build environment the first time: packaging\\.venv, Python 3.14 with PyInstaller.
2. PyInstaller makes packaging\\dist\\Scriptorium: Scriptorium.exe, with Python and Tk inside;
   CREDITS.md and Python's license (licenses\\Python.txt) go next to it.
3. That build tests itself (Scriptorium.exe --selftest) as a brand-new copy, on empty
   folders; if anything fails, it stops here. The report and a picture of each page are
   in packaging\\build\\selftest.
4. Inno Setup (ISCC.exe, from jrsoftware.org; installed for the current user is fine)
   makes packaging\\dist\\Scriptorium-Setup-<version>.exe.

The installer isn't code-signed: Windows SmartScreen asks "Windows protected your PC"
the first time (More info, then Run anyway) until it's signed.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

PYTHON = "3.14"                 # the Python the program is built with (and tested on)
PYINSTALLER = "pyinstaller==6.22.3"
PILLOW = "pillow==12.2.0"       # JPEG pages in the manuscript window (ui/manuscript_window.py)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from scriptorium.version import VERSION     # noqa: E402  (the one place it's written)
VENV = os.path.join(HERE, ".venv")
PY = os.path.join(VENV, "Scripts", "python.exe")
BUILD = os.path.join(HERE, "build")
DIST = os.path.join(HERE, "dist")
APP = os.path.join(DIST, "Scriptorium")
ISCC = [os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", f"Inno Setup {v}", "ISCC.exe") for v in (7, 6)] + \
       [os.path.join(os.environ.get(pf, ""), f"Inno Setup {v}", "ISCC.exe")
        for pf in ("ProgramFiles(x86)", "ProgramFiles") for v in (7, 6)]

VERSION_INFO = """VSVersionInfo(
  ffi=FixedFileInfo(filevers=({v}), prodvers=({v}), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1,
                    subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
          StringStruct('FileDescription', 'Scriptorium'), StringStruct('ProductName', 'Scriptorium'),
          StringStruct('FileVersion', '{s}'), StringStruct('ProductVersion', '{s}'),
          StringStruct('OriginalFilename', 'Scriptorium.exe'), StringStruct('InternalName', 'Scriptorium')])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])])
"""


def step(text):
    print(f"\n== {text}", flush=True)


def run(cmd, **kw):
    print("   " + " ".join(f'"{c}"' if " " in str(c) else str(c) for c in cmd), flush=True)
    subprocess.run(cmd, check=True, **kw)


def main():
    sys.stdout.reconfigure(errors="replace")        # Greek in a self-test's line mustn't stop the build
    if not os.path.exists(PY):
        step(f"Making the build environment (Python {PYTHON} with PyInstaller and Pillow)")
        run(["py", f"-{PYTHON}", "-m", "venv", VENV])
        run([PY, "-m", "pip", "install", "--disable-pip-version-check", PYINSTALLER, PILLOW])
    elif subprocess.run([PY, "-c", "import PIL"], capture_output=True).returncode:
        step("Adding Pillow to the build environment")
        run([PY, "-m", "pip", "install", "--disable-pip-version-check", PILLOW])

    step("Icon and version")
    os.makedirs(BUILD, exist_ok=True)
    run([PY, "-c", "import sys; from scriptorium.ui.platform import write_icon; write_icon(sys.argv[1])",
         os.path.join(BUILD, "icon.ico")], cwd=ROOT)
    nums = ", ".join((VERSION.split(".") + ["0"] * 4)[:4])
    with open(os.path.join(BUILD, "version.txt"), "w", encoding="utf-8") as f:
        f.write(VERSION_INFO.format(v=nums, s=VERSION))

    step("PyInstaller")
    run([PY, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN", "--distpath", DIST,
         "--workpath", os.path.join(BUILD, "pyinstaller"), os.path.join(HERE, "scriptorium.spec")])

    step("Credits and licenses")
    # Scriptorium's own license (GPL 3 or later), CREDITS.md (credits.py's list), and the
    # license of the Python inside, which also covers the libraries it carries (OpenSSL,
    # Tcl/Tk, libffi, bzip2, Zstandard, the C runtime)
    shutil.copy2(os.path.join(ROOT, "LICENSE"), os.path.join(APP, "LICENSE.txt"))
    run([PY, "-m", "scriptorium.credits"], cwd=ROOT)
    shutil.copy2(os.path.join(ROOT, "CREDITS.md"), os.path.join(APP, "CREDITS.md"))
    base = subprocess.run([PY, "-c", "import sys; print(sys.base_prefix)"], capture_output=True,
                          text=True, check=True).stdout.strip()
    os.makedirs(os.path.join(APP, "licenses"), exist_ok=True)
    shutil.copy2(os.path.join(base, "LICENSE.txt"), os.path.join(APP, "licenses", "Python.txt"))
    pil = subprocess.run([PY, "-c", "import importlib.metadata as m, os; d = m.distribution('pillow'); "
                          "print(next(str(d.locate_file(f)) for f in d.files if os.path.basename(str(f)) == 'LICENSE'))"],
                         capture_output=True, text=True, check=True).stdout.strip()
    shutil.copy2(pil, os.path.join(APP, "licenses", "Pillow.txt"))

    step("Self-test, as a brand-new copy")
    test = os.path.join(BUILD, "selftest")
    shutil.rmtree(test, ignore_errors=True)
    env = dict(os.environ)
    for var, sub in (("SCRIPTORIUM_DATA", "data"), ("APPDATA", "appdata"), ("LOCALAPPDATA", "localappdata")):
        env[var] = os.path.join(test, sub)
        os.makedirs(env[var])
    env.pop("SRS_OVERLAY_DATA", None)
    code = subprocess.run([os.path.join(APP, "Scriptorium.exe"), "--selftest", test], env=env).returncode
    report = json.load(open(os.path.join(test, "report.json"), encoding="utf-8"))
    for ok, what in report["checks"]:
        print(("   ok    " if ok else "   FAIL  ") + what.splitlines()[0])
    for what in report["failures"]:
        if what.startswith("crashed"):
            print("   " + what)
    if code != 0 or not report.get("ok"):
        sys.exit("The self-test failed: no installer made.")

    step("Inno Setup")
    iscc = next((p for p in ISCC if os.path.exists(p)), None)
    if not iscc:
        sys.exit("Inno Setup isn't installed (jrsoftware.org): the program is in " + APP)
    run([iscc, "/Qp", f"/DAppVersion={VERSION}", f"/DSourceDir={APP}", f"/DIconFile={os.path.join(BUILD, 'icon.ico')}",
         f"/O{DIST}", os.path.join(HERE, "scriptorium.iss")])
    setup = os.path.join(DIST, f"Scriptorium-Setup-{VERSION}.exe")
    print(f"\nDone: {setup} ({os.path.getsize(setup) / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
