"""Build the Linux app, Scriptorium-<version>-linux-<x86_64 or aarch64>.tar.gz. Run it on Linux:

    python3.14 packaging/build_linux.py

1. A build environment the first time: packaging/.venv-linux, from a Python 3.14 whose Tkinter draws with the
   desktop's fonts (Xft), with PyInstaller, Pillow, certifi and jeepney (the tray icon's D-Bus). GitHub's
   Python (actions/setup-python, which .github/workflows/linux.yml uses) with Ubuntu's Tk 8.6 is one. Not
   python-build-standalone's (uv's): its Tk has only X11's own bitmap fonts, which have no Greek.
2. PyInstaller makes packaging/dist/Scriptorium: the Scriptorium program, and _internal with Python, Tk and
   the app (the same spec as Windows', scriptorium.spec); LICENSE, CREDITS.md and the licenses go next to it.
   The licenses of the system libraries it carries are Ubuntu's copyright files (with dpkg, as on GitHub).
3. The app tests itself (--selftest) as a brand-new copy, on empty folders, on the screen there is, or under
   Xvfb (xvfb-run) where there's none; if anything fails, it stops here. The report is in
   packaging/build/selftest.
4. packaging/dist/Scriptorium-<version>-linux-<arch>.tar.gz: the program folder (app), install.sh,
   uninstall.sh, the icon and a README (packaging/linux has them).

One build is for every desktop, X11 or Wayland: Tk draws only through X11, and Wayland desktops run X11 programs
through XWayland (docs/linux.md says what differs). It's built for the machine it's built on, x86_64 or
aarch64, and runs on Linux systems whose C library (glibc) is as new as the build machine's or newer: GitHub
builds it on Ubuntu 22.04 (glibc 2.35).
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
from build import LUPA, PILLOW, PYINSTALLER, PYTHON, run, step     # noqa: E402  (the same versions as Windows')
from build_mac import CERTIFI, license_file     # noqa: E402  (and as the Mac's)
from scriptorium.ui.platform import write_icon_png     # noqa: E402
from scriptorium.version import VERSION     # noqa: E402

JEEPNEY = "jeepney==0.9.0"                  # D-Bus, for the tray icon (ui/platform/linux.py); MIT
VENV = os.path.join(HERE, ".venv-linux")
PY = os.path.join(VENV, "bin", "python")
BUILD = os.path.join(HERE, "build")
DIST = os.path.join(HERE, "dist")
APP = os.path.join(DIST, "Scriptorium")
FILES = os.path.join(HERE, "linux")         # install.sh, uninstall.sh, README.txt
TK_CHECK = ("import tkinter\nr = tkinter.Tk()\ntry:\n    fonts = r.tk.call('::tk::pkgconfig', 'get', 'fontsystem')\n"
            "except tkinter.TclError:\n    fonts = 'xft' if set(r.tk.call('font', 'families')) - {'fixed'} else 'x11'\n"
            "print(r.tk.call('info', 'patchlevel'), fonts)\nr.destroy()")


def on_screen(cmd: list[str]) -> list[str]:
    """A command that opens windows: as it is where there's a screen, else under Xvfb (xvfb-run, from the
    xvfb package), a screen of its own in memory."""
    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        return cmd
    if not shutil.which("xvfb-run"):
        sys.exit("There's no screen here (DISPLAY) for the app's windows, and no xvfb-run to make one: install "
                 "the xvfb package (sudo apt install xvfb xauth), or build on a desktop.")
    return ["xvfb-run", "-a", "-s", "-screen 0 1920x1080x24", *cmd]


def packages_libraries(packages: list[str], py: str = PY) -> set[str]:
    """The names of the libraries that these packages of the build environment brought, with any they carry themselves
    (Pillow's libjpeg): the packages' own licenses cover them."""
    code = ("import importlib.metadata as m, os, sys; "
            "print(*(os.path.basename(str(f)) for p in sys.argv[1:] for f in m.distribution(p).files or ()), sep='\\n')")
    found = subprocess.run([py, "-c", code, *packages], capture_output=True, text=True, check=True).stdout
    return {n for n in found.splitlines() if ".so" in n}


def system_licenses(app: str, python_prefix: str, packaged: set[str], out: str) -> list[str]:
    """Copy the license (Debian's and Ubuntu's copyright file) of each system library the program carries, as
    out/<package>.txt; Python's own and the Python packages' (`packaged`: packages_libraries) are elsewhere. The
    libraries whose package couldn't be found."""
    carried = sorted({n for _, _, names in os.walk(app) for n in names if ".so" in n})
    own = {n for _, _, names in os.walk(python_prefix) for n in names}
    missing = []
    os.makedirs(out, exist_ok=True)
    for name in carried:
        if name in own or name in packaged:         # (licenses/Python.txt, Pillow.txt and so on)
            continue
        found = subprocess.run(["dpkg", "-S", name], capture_output=True, text=True) if shutil.which("dpkg") else None
        packages = sorted({line.split(":")[0] for line in (found.stdout if found else "").splitlines()
                           if os.path.basename(line.split(": ", 1)[-1].strip()) == name})
        copyright_file = next((os.path.join("/usr/share/doc", p, "copyright") for p in packages
                               if os.path.exists(os.path.join("/usr/share/doc", p, "copyright"))), None)
        if copyright_file is None:
            missing.append(name)
            continue
        shutil.copy2(copyright_file, os.path.join(out, f"{packages[0]}.txt"))
    return missing


def main():
    """Make the .tar.gz, as the top of this file says."""
    if not sys.platform.startswith("linux"):
        sys.exit("This builds the Linux app, on Linux. On Windows, packaging/build.py makes the installer.")
    arch = platform.machine()
    if not os.path.exists(PY):
        step(f"Making the build environment (Python {PYTHON} with PyInstaller, Pillow, Lupa, certifi and jeepney)")
        this = f"{sys.version_info[0]}.{sys.version_info[1]}"
        python = (sys.executable if this == PYTHON else shutil.which(f"python{PYTHON}")) or \
            sys.exit(f"Python {PYTHON} isn't installed.")
        run([python, "-m", "venv", VENV])
        run([PY, "-m", "pip", "install", "--disable-pip-version-check", PYINSTALLER, PILLOW, LUPA, CERTIFI, JEEPNEY])
    found = subprocess.run(on_screen([PY, "-c", TK_CHECK]), capture_output=True, text=True).stdout.split()
    if len(found) != 2:
        sys.exit("The build environment's Python has no Tkinter (or it couldn't open a window).")
    print(f"   Tk {found[0]}, fonts: {found[1]}")
    if found[1] != "xft":
        sys.exit("The build environment's Tk draws only with X11's own fonts, which have no Greek: make it with a "
                 "Python whose Tk uses Xft (GitHub's, or a Linux's own Python with its Tk package).")
    # the licenses the app carries, looked for now so that a missing one stops the build before PyInstaller
    licensed = {"Pillow": license_file("pillow", PY), "Lupa": license_file("lupa", PY),
                "certifi": license_file("certifi", PY),
                "jeepney": license_file("jeepney", PY)}

    step("Icon")
    os.makedirs(BUILD, exist_ok=True)
    icon = os.path.join(BUILD, "scriptorium.png")
    write_icon_png(icon, 256)                       # (for the list of apps: install.sh puts it in place)

    step("PyInstaller")
    run([PY, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN", "--distpath", DIST,
         "--workpath", os.path.join(BUILD, "pyinstaller-linux"), os.path.join(HERE, "scriptorium.spec")])

    step("Credits and licenses")
    shutil.copy2(os.path.join(ROOT, "LICENSE"), os.path.join(APP, "LICENSE.txt"))
    run([PY, "-m", "scriptorium.credits"], cwd=ROOT)
    shutil.copy2(os.path.join(ROOT, "CREDITS.md"), os.path.join(APP, "CREDITS.md"))
    licenses = os.path.join(APP, "licenses")
    os.makedirs(licenses, exist_ok=True)
    base = subprocess.run([PY, "-c", "import sys; print(sys.base_prefix)"], capture_output=True, text=True,
                          check=True).stdout.strip()
    where = (os.path.join(base, "lib", f"python{PYTHON}", "LICENSE.txt"), os.path.join(base, "LICENSE.txt"))
    python_license = next((p for p in where if os.path.exists(p)), None) or sys.exit("Python's license is missing.")
    shutil.copy2(python_license, os.path.join(licenses, "Python.txt"))
    for name, path in licensed.items():
        shutil.copy2(path, os.path.join(licenses, f"{name}.txt"))
    missing = system_licenses(APP, base, packages_libraries(list(licensed)), os.path.join(licenses, "ubuntu"))
    if missing:
        print(f"   No license found for {', '.join(missing)}: not from a package dpkg knows.")
        if os.environ.get("GITHUB_ACTIONS"):
            sys.exit("On GitHub, every library it carries has to come with its license: the build stops.")

    step("Self-test, as a brand-new copy")
    test = os.path.join(BUILD, "selftest")
    shutil.rmtree(test, ignore_errors=True)
    env = dict(os.environ)
    for var, sub in (("SCRIPTORIUM_DATA", "data"), ("APPDATA", "appdata"), ("LOCALAPPDATA", "localappdata")):
        env[var] = os.path.join(test, sub)
        os.makedirs(env[var])
    env.pop("SRS_OVERLAY_DATA", None)
    code = subprocess.run(on_screen([os.path.join(APP, "Scriptorium"), "--selftest", test]), env=env).returncode
    if not os.path.exists(os.path.join(test, "report.json")):
        sys.exit(f"The app stopped before it could test itself (exit code {code}): no .tar.gz made.")
    with open(os.path.join(test, "report.json"), encoding="utf-8") as f:
        report = json.load(f)
    for ok, what in report["checks"]:
        print(("   ok    " if ok else "   FAIL  ") + what.splitlines()[0])
    for what in report["failures"]:
        if what.startswith("crashed"):
            print("   " + what)
    if code != 0 or not report.get("ok"):
        sys.exit("The self-test failed: no .tar.gz made.")

    step("Archive")
    name = f"Scriptorium-{VERSION}-linux-{arch}"
    stage = os.path.join(BUILD, "tar", name)
    shutil.rmtree(os.path.dirname(stage), ignore_errors=True)
    shutil.copytree(APP, os.path.join(stage, "app"), symlinks=True)
    for f in ("install.sh", "uninstall.sh", "README.txt"):
        with open(os.path.join(FILES, f), encoding="utf-8") as src:      # (with Linux's line ends, however
            text = src.read().replace("\r\n", "\n")                     # the checkout has them)
        with open(os.path.join(stage, f), "w", encoding="utf-8", newline="\n") as dst:
            dst.write(text.replace("@VERSION@", VERSION))
        os.chmod(os.path.join(stage, f), 0o755 if f.endswith(".sh") else 0o644)
    shutil.copy2(icon, os.path.join(stage, "scriptorium.png"))
    archive = os.path.join(DIST, f"{name}.tar.gz")
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(stage, arcname=name)
    shutil.rmtree(os.path.dirname(stage))
    print(f"\nDone: {archive} ({os.path.getsize(archive) / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
