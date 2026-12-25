"""Build the Mac app, Scriptorium-<version>-mac-<arm64 or x86_64>.dmg. Run it on a Mac:

    python3.14 packaging/build_mac.py

1. A build environment the first time: packaging/.venv-mac, Python 3.14 (python.org's installer, whose
   Python carries its own Tcl/Tk) with PyInstaller, Pillow, PyObjC and certifi (the certificates websites
   are checked against, which python.org's Python doesn't take from the Mac: Scriptorium.pyw uses them).
2. PyInstaller makes packaging/dist/Scriptorium.app, with Python and Tk inside (the same spec as Windows',
   scriptorium.spec); LICENSE, CREDITS.md and the licenses go in its Contents/Resources.
3. The app tests itself (--selftest) as a brand-new copy, on empty folders; if anything fails, it stops
   here. The report is in packaging/build/selftest (no pictures: they're taken only on Windows).
4. It's signed: with the Developer ID Application certificate named in SCRIPTORIUM_SIGN_ID, if that's set,
   with the hardened runtime that notarizing needs (packaging/mac-entitlements.plist); otherwise ad hoc,
   which a Mac only opens once you allow it (System Settings > Privacy & Security > Open Anyway).
5. hdiutil makes packaging/dist/Scriptorium-<version>-mac-<arch>.dmg: the app, and a link to
   Applications to drag it to.
6. With SCRIPTORIUM_SIGN_ID and SCRIPTORIUM_NOTARY_PROFILE (a profile saved with `xcrun notarytool
   store-credentials`; in SCRIPTORIUM_NOTARY_KEYCHAIN, if it isn't the usual keychain), the .dmg is signed,
   sent to Apple to be notarized, and the ticket stapled to it.

The app is built for the Mac it's built on: one with Apple's chips makes the arm64 app, an Intel one the
x86_64. GitHub's Macs run this too (.github/workflows/mac.yml). docs/mac.md has more.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
from build import LUPA, PILLOW, PYINSTALLER, PYTHON, run, step     # noqa: E402  (the same versions as Windows')
from scriptorium.ui.platform import write_icon_png     # noqa: E402
from scriptorium.version import VERSION     # noqa: E402

PYOBJC = "pyobjc-framework-Cocoa==13.1"     # AppKit and Foundation, for ui/platform/mac.py
CERTIFI = "certifi==2026.11.20"             # websites' certificates (MPL-2.0)
VENV = os.path.join(HERE, ".venv-mac")
PY = os.path.join(VENV, "bin", "python")
BUILD = os.path.join(HERE, "build")
DIST = os.path.join(HERE, "dist")
APP = os.path.join(DIST, "Scriptorium.app")
RESOURCES = os.path.join(APP, "Contents", "Resources")
ENTITLEMENTS = os.path.join(HERE, "mac-entitlements.plist")


def license_file(dist: str, py: str = PY) -> str:
    """The license file an installed package (in the build environment, or py's) came with; the build stops if
    it came with none. (build_linux.py uses it too.)"""
    code = ("import importlib.metadata as m, os, sys; d = m.distribution(sys.argv[1]); "
            "print(next((str(d.locate_file(f)) for f in d.files or () "
            "if os.path.basename(str(f)).lower().startswith(('license', 'copying'))), ''))")
    found = subprocess.run([py, "-c", code, dist], capture_output=True, text=True, check=True).stdout.strip()
    return found or sys.exit(f"{dist} came without a license file, and the app has to carry its license.")


def make_dmg(folder: str, dmg: str, attempts: int = 4) -> None:
    """A compressed disk image of a folder. hdiutil now and then finds the disk busy (on GitHub's Macs
    especially), so it's tried again."""
    cmd = ["hdiutil", "create", "-volname", f"Scriptorium {VERSION}", "-srcfolder", folder, "-ov", "-format", "UDZO",
           dmg]
    for attempt in range(1, attempts + 1):
        try:
            run(cmd)
            return
        except subprocess.CalledProcessError:
            if attempt == attempts:
                raise
            print(f"   hdiutil failed; trying again ({attempt + 1} of {attempts})", flush=True)
            time.sleep(10 * attempt)


def main():
    """Make the .dmg, as the top of this file says."""
    if sys.platform != "darwin":
        sys.exit("This builds the Mac app, on a Mac. On Windows, packaging/build.py makes the installer.")
    arch = platform.machine()
    if not os.path.exists(PY):
        step(f"Making the build environment (Python {PYTHON} with PyInstaller, Pillow, Lupa, PyObjC and certifi)")
        this = f"{sys.version_info[0]}.{sys.version_info[1]}"
        python = (sys.executable if this == PYTHON else shutil.which(f"python{PYTHON}")) or \
            sys.exit(f"Python {PYTHON} isn't installed (python.org).")
        run([python, "-m", "venv", VENV])
        run([PY, "-m", "pip", "install", "--disable-pip-version-check", PYINSTALLER, PILLOW, LUPA, PYOBJC, CERTIFI])
    tk = subprocess.run([PY, "-c", "import tkinter; print(tkinter.Tcl().call('info', 'patchlevel'))"],
                        capture_output=True, text=True).stdout.strip()
    if not tk:
        sys.exit("The build environment's Python has no Tkinter: make it with python.org's Python.")
    print(f"   Tk {tk}")
    # The licenses the app carries, looked for now so that a missing one stops the build before PyInstaller's
    # minutes. PyObjC's is in pyobjc-framework-Cocoa: pyobjc-core's wheel has none.
    licensed = {"Pillow": license_file("pillow"), "Lupa": license_file("lupa"),
                "PyObjC": license_file("pyobjc-framework-Cocoa"),
                "certifi": license_file("certifi")}

    step("Icon")
    os.makedirs(BUILD, exist_ok=True)
    write_icon_png(os.path.join(BUILD, "icon.png"), 1024)        # the app's (PyInstaller makes the .icns)

    step("PyInstaller")
    run([PY, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN", "--distpath", DIST,
         "--workpath", os.path.join(BUILD, "pyinstaller-mac"), os.path.join(HERE, "scriptorium.spec")])

    step("Credits and licenses")
    shutil.copy2(os.path.join(ROOT, "LICENSE"), os.path.join(RESOURCES, "LICENSE.txt"))
    run([PY, "-m", "scriptorium.credits"], cwd=ROOT)
    shutil.copy2(os.path.join(ROOT, "CREDITS.md"), os.path.join(RESOURCES, "CREDITS.md"))
    licenses = os.path.join(RESOURCES, "licenses")
    os.makedirs(licenses, exist_ok=True)
    base = subprocess.run([PY, "-c", "import sys; print(sys.base_prefix)"], capture_output=True, text=True,
                          check=True).stdout.strip()
    where = (os.path.join(base, "LICENSE.txt"), os.path.join(base, "lib", f"python{PYTHON}", "LICENSE.txt"))
    python_license = next(p for p in where if os.path.exists(p))        # (python.org's is in lib)
    shutil.copy2(python_license, os.path.join(licenses, "Python.txt"))
    for name, path in licensed.items():
        shutil.copy2(path, os.path.join(licenses, f"{name}.txt"))

    step("Self-test, as a brand-new copy")
    test = os.path.join(BUILD, "selftest")
    shutil.rmtree(test, ignore_errors=True)
    env = dict(os.environ)
    for var, sub in (("SCRIPTORIUM_DATA", "data"), ("APPDATA", "appdata"), ("LOCALAPPDATA", "localappdata")):
        env[var] = os.path.join(test, sub)
        os.makedirs(env[var])
    env.pop("SRS_OVERLAY_DATA", None)
    code = subprocess.run([os.path.join(APP, "Contents", "MacOS", "Scriptorium"), "--selftest", test],
                          env=env).returncode
    if not os.path.exists(os.path.join(test, "report.json")):
        sys.exit(f"The app stopped before it could test itself (exit code {code}): no .dmg made.")
    with open(os.path.join(test, "report.json"), encoding="utf-8") as f:
        report = json.load(f)
    for ok, what in report["checks"]:
        print(("   ok    " if ok else "   FAIL  ") + what.splitlines()[0])
    for what in report["failures"]:
        if what.startswith("crashed"):
            print("   " + what)
    if code != 0 or not report.get("ok"):
        sys.exit("The self-test failed: no .dmg made.")

    step("Signing")
    ident = os.environ.get("SCRIPTORIUM_SIGN_ID")
    if ident:
        run(["codesign", "--force", "--deep", "--options", "runtime", "--timestamp", "--entitlements",
             ENTITLEMENTS, "--sign", ident, APP])
    else:
        print("   No SCRIPTORIUM_SIGN_ID: signed ad hoc, so a Mac asks before it opens the app.")
        run(["codesign", "--force", "--deep", "--sign", "-", APP])
    run(["codesign", "--verify", "--deep", "--strict", APP])

    step("Disk image")
    stage = os.path.join(BUILD, "dmg")
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    shutil.copytree(APP, os.path.join(stage, "Scriptorium.app"), symlinks=True)
    os.symlink("/Applications", os.path.join(stage, "Applications"))
    dmg = os.path.join(DIST, f"Scriptorium-{VERSION}-mac-{arch}.dmg")
    make_dmg(stage, dmg)
    shutil.rmtree(stage)

    profile = os.environ.get("SCRIPTORIUM_NOTARY_PROFILE")
    if ident and profile:
        step("Notarizing (Apple checks it; this takes a few minutes)")
        run(["codesign", "--force", "--timestamp", "--sign", ident, dmg])
        keychain = os.environ.get("SCRIPTORIUM_NOTARY_KEYCHAIN")
        run(["xcrun", "notarytool", "submit", dmg, "--keychain-profile", profile, "--wait"]
            + (["--keychain", keychain] if keychain else []))
        run(["xcrun", "stapler", "staple", dmg])
    print(f"\nDone: {dmg} ({os.path.getsize(dmg) / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
