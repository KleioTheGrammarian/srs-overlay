"""Build the Windows installer, Scriptorium-Setup-<version>.exe:

    py packaging\\build.py

1. A build environment the first time: packaging\\.venv, Python 3.14 with PyInstaller.
2. PyInstaller makes packaging\\dist\\Scriptorium: Scriptorium.exe, with Python and Tk inside;
   CREDITS.md and Python's license (licenses\\Python.txt) go next to it.
3. Scriptorium.exe is signed, if a certificate is set up (below).
4. That build tests itself (Scriptorium.exe --selftest) as a brand-new copy, on empty
   folders; if anything fails, it stops here. The report and a picture of each page are
   in packaging\\build\\selftest.
5. Inno Setup (ISCC.exe, from jrsoftware.org; installed for the current user is fine)
   makes packaging\\dist\\Scriptorium-Setup-<version>.exe, signed like the program, as is
   the uninstaller in it.

Signing takes a certificate, named in one of these environment variables (docs/packaging.md
says how to get one). No password or key is given to this script, or kept by it.

    SCRIPTORIUM_SIGN_METADATA   the metadata.json of an Azure Artifact Signing account
    SCRIPTORIUM_SIGN_ID         the thumbprint of a certificate Windows has (a USB key's, say)

With neither, the installer is unsigned, and Windows asks "Windows protected your PC" the
first time (More info, then Run anyway).
"""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
import subprocess
import sys

PYTHON = "3.14"                 # the Python the program is built with (and tested on)
PYINSTALLER = "pyinstaller==6.22.3"
PILLOW = "pillow==12.2.0"       # JPEG pages in the manuscript window (ui/manuscript_window.py)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from scriptorium.tools.install_lua import LUPA     # noqa: E402  (Lua, for the scripts of the notes' graphs)
from scriptorium.version import VERSION     # noqa: E402  (the one place it's written)
VENV = os.path.join(HERE, ".venv")
PY = os.path.join(VENV, "Scripts", "python.exe")
BUILD = os.path.join(HERE, "build")
DIST = os.path.join(HERE, "dist")
APP = os.path.join(DIST, "Scriptorium")
ISCC = [os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", f"Inno Setup {v}", "ISCC.exe") for v in (7, 6)] + \
       [os.path.join(os.environ.get(pf, ""), f"Inno Setup {v}", "ISCC.exe")
        for pf in ("ProgramFiles(x86)", "ProgramFiles") for v in (7, 6)]
KITS = os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Windows Kits", "10", "bin")       # signtool.exe's
AZURE_TOOLS = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Microsoft*SigningClientTools")
AZURE_DLL = "Azure.CodeSigning.Dlib.dll"
# Who says when a file was signed, so that the signature holds after the certificate runs out
AZURE_TIME, OTHER_TIME = "http://timestamp.acs.microsoft.com", "http://timestamp.digicert.com"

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


def signtool() -> str:
    """The newest signtool.exe of the Windows SDKs here (or the one on the PATH)."""
    kits = glob.glob(os.path.join(glob.escape(KITS), "10.*", "x64", "signtool.exe"))
    number = lambda path: [int(n) for n in re.findall(r"\d+", path.split(os.sep)[-3])]        # noqa: E731
    return max(kits, key=number, default=None) or shutil.which("signtool") or sys.exit(
        "A certificate is set up, but signtool.exe isn't here: it's in the Windows SDK (docs/packaging.md).")


def signing() -> list[str] | None:
    """The command that signs a file, all but the file's name; None if no certificate is set up. If one is but
    something it takes is missing, the build stops: an unsigned installer mustn't pass for a signed one."""
    metadata = os.environ.get("SCRIPTORIUM_SIGN_METADATA", "").strip()
    ident = os.environ.get("SCRIPTORIUM_SIGN_ID", "").strip()
    if metadata:
        if not os.path.isfile(metadata):
            sys.exit(f"SCRIPTORIUM_SIGN_METADATA names a file that isn't there: {metadata}")
        dll = os.environ.get("SCRIPTORIUM_SIGN_DLIB") or next(
            iter(sorted(glob.glob(os.path.join(AZURE_TOOLS, "**", AZURE_DLL), recursive=True))), "")
        if not os.path.isfile(dll):
            sys.exit(f"{AZURE_DLL} isn't here: install Microsoft's Artifact Signing Client Tools, or say where it is in "
                     "SCRIPTORIUM_SIGN_DLIB (docs/packaging.md).")
        who, time = ["/dlib", dll, "/dmdf", metadata], AZURE_TIME
    elif ident:
        # (copied from Windows' certificate window, it has spaces and an unseen character in it)
        thumbprint = re.sub(r"[\s\u200e\u200f:]", "", ident)
        if not re.fullmatch("[0-9A-Fa-f]{40}", thumbprint):
            sys.exit("SCRIPTORIUM_SIGN_ID isn't a certificate's thumbprint (40 digits and letters A to F).")
        who, time = ["/sha1", thumbprint], OTHER_TIME
    else:
        return None
    return [signtool(), "sign", "/fd", "SHA256", "/tr", time, "/td", "SHA256", *who]


def check_signature(path: str) -> None:
    """Stop unless Windows accepts the file's signature and it says when it was signed."""
    run([signtool(), "verify", "/pa", "/tw", path])


def inno_signing(sign: list[str] | None) -> list[str]:
    """What tells Inno Setup to sign the installer and its uninstaller with this command ($q is its quotation mark,
    $f the file's name)."""
    if not sign:
        return []
    said = [c.replace("$", "$$") for c in sign]
    return ["/DSign", "/Ssign=" + " ".join(f"$q{c}$q" if " " in c else c for c in said) + " $f"]


def main():
    sys.stdout.reconfigure(errors="replace")        # Greek in a self-test's line mustn't stop the build
    sign = signing()            # (first: what's missing for it shouldn't come out at the end)
    if not os.path.exists(PY):
        step(f"Making the build environment (Python {PYTHON} with PyInstaller, Pillow and Lupa)")
        run(["py", f"-{PYTHON}", "-m", "venv", VENV])
        run([PY, "-m", "pip", "install", "--disable-pip-version-check", PYINSTALLER, PILLOW, LUPA])
    elif subprocess.run([PY, "-c", "import PIL, lupa.lua54"], capture_output=True).returncode:
        step("Adding Pillow and Lupa to the build environment")
        run([PY, "-m", "pip", "install", "--disable-pip-version-check", PILLOW, LUPA])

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
    for name in ("Pillow", "Lupa"):                     # (Lupa's has Lua's with it)
        its = subprocess.run([PY, "-c", f"import importlib.metadata as m, os; d = m.distribution('{name.lower()}'); "
                              "print(next(str(d.locate_file(f)) for f in d.files if os.path.basename(str(f)) in ('LICENSE', "
                              "'LICENSE.txt')))"], capture_output=True, text=True, check=True).stdout.strip()
        shutil.copy2(its, os.path.join(APP, "licenses", f"{name}.txt"))

    step("Signing")
    exe = os.path.join(APP, "Scriptorium.exe")
    if sign:
        run([*sign, exe])
        check_signature(exe)
    else:
        print("   No certificate is set up (docs/packaging.md): unsigned, so Windows asks before it runs the installer.")

    step("Self-test, as a brand-new copy")
    test = os.path.join(BUILD, "selftest")
    shutil.rmtree(test, ignore_errors=True)
    env = dict(os.environ)
    for var, sub in (("SCRIPTORIUM_DATA", "data"), ("APPDATA", "appdata"), ("LOCALAPPDATA", "localappdata")):
        env[var] = os.path.join(test, sub)
        os.makedirs(env[var])
    env.pop("SRS_OVERLAY_DATA", None)
    code = subprocess.run([exe, "--selftest", test], env=env).returncode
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
         f"/O{DIST}", *inno_signing(sign), os.path.join(HERE, "scriptorium.iss")])
    setup = os.path.join(DIST, f"Scriptorium-Setup-{VERSION}.exe")
    if sign:
        check_signature(setup)
    print(f"\nDone: {setup} ({os.path.getsize(setup) / 1e6:.0f} MB, {'signed' if sign else 'not signed'})")


if __name__ == "__main__":
    main()
