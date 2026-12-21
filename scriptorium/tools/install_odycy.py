"""Install OdyCy, the accurate Greek lemmatizer, with no terminal and no Python 3.12 needed.

OdyCy runs on spaCy 3.7, which needs Python 3.12 or older, so it gets a Python of its
own. Everything goes in %LOCALAPPDATA%\\Scriptorium (on a Mac ~/Library/Caches/Scriptorium,
paths.local_dir()), and nothing is added to PATH or the registry:

    uv\\         uv (Astral's package installer), only while installing
    python\\     a private Python 3.12 (a python-build-standalone build, as uv uses)
    nlp-venv\\   OdyCy's environment: spaCy and the OdyCy model
    latin-venv\\ LatinCy's, if you have it (install_latincy.py): it uses the same Python

The app's Settings page (and the welcome window) run this; it prints one line per
step, so the app can show how far it's got. Running it again repairs or finishes an
install; --remove takes it all away.

    python -m scriptorium.tools.install_odycy
    python -m scriptorium.tools.install_odycy --remove

The versions are pinned to a set known to work, and the downloads that aren't from
PyPI (uv, Python and the model) are checked against their SHA-256. uv and Python come in
a build for each system (BUILDS): Windows, a Mac with Apple's chips or Intel's, and Linux on Intel's and AMD's
chips (x86_64) or ARM's (aarch64).

Python is unpacked here rather than installed with `uv python install`, which links a
3.12 folder to the 3.12.x one with an NTFS junction. Windows' RedirectionGuard refuses
to go through junctions that a user made, and a program has it on when it was started
by an installer (Inno Setup turns it on for itself, and what it starts inherits it), so
uv would fail with "untrusted mount point (os error 448)". Nothing here uses a junction,
and OdyCy's environment points at the real Python folder.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile

from scriptorium import paths

UV_VERSION = "0.13.13"
PYTHON = "3.12.16"
PYTHON_RELEASE = "20261201"
# For each system: its name in the downloads' names, how uv comes, and the SHA-256 of uv (its release's
# .sha256 files) and of Python (the release's SHA256SUMS)
BUILDS = {
    "windows": ("x86_64-pc-windows-msvc", "zip",
                "b656d0fee47bfac6d2656743c74131b248aaadcfa7359fa0b0c05b07d8ed576a",
                "952f83b16f7e8023bac5e1c48dba9e4c1b9a14d63341eb5433c05869093acb97"),
    "mac-arm64": ("aarch64-apple-darwin", "tar.gz",
                  "9e859ab62a9ad9a37ad8f33bb6982fd1529f1d6cd166355b77eb30fec703a5e5",
                  "36a3944fac60849b70a557f7b3ae6bbe71ffd8776a903b836e9517067de83f65"),
    "mac-x86_64": ("x86_64-apple-darwin", "tar.gz",
                   "3d03adbdd9f943190a6cc21042396d084f5389a2f2fdeea947616ed8f39d90f5",
                   "67787e702e1deee0e5b718668371b122ae3df669298890c47a5a1b03874b1607"),
    "linux-x86_64": ("x86_64-unknown-linux-gnu", "tar.gz",
                     "f5721ccf97321af0b405ca7d615a830a332848e3dfb293bcd93e95c829ab37a9",
                     "9c494efad4224aa6f6ed2e0083ff26abd2a743c6698451fd99758974b453a617"),
    "linux-aarch64": ("aarch64-unknown-linux-gnu", "tar.gz",
                      "0fde2c32458c8679c6abfd391a99a3c313527d777859ac2331aa9882bff0aa9e",
                      "75e8448caee1ad84d8ed3b923e7f48046da746b5f944acc9ff0834b5d27d4f67"),
}
WINDOWS = os.name == "nt"
UV = "uv.exe" if WINDOWS else "uv"
# The model's wheel at a fixed commit of huggingface.co/chcaa/grc_odycy_joint_sm. Its
# published name has "any" for a version, which pip and uv refuse: saved as 0.7.0.
MODEL_URL = ("https://huggingface.co/chcaa/grc_odycy_joint_sm/resolve/5737617d53b012a62f017a383b8469a6a5b9f5d9/"
             "grc_odycy_joint_sm-any-py3-none-any.whl")
MODEL_FILE = "grc_odycy_joint_sm-0.7.0-py3-none-any.whl"
MODEL_SHA256 = "177ab0cf8ffe8c5e1e4e8f6ff688cf89226a68628f5d9fecc32da4670ba71414"
# spaCy and everything it needs, at versions that work together on Python 3.12
PACKAGES = """
annotated-doc==0.0.7 annotated-types==0.8.0 blis==0.7.11 catalogue==2.0.10 certifi==2026.11.20
charset-normalizer==3.5.3 click==8.5.1 cloudpathlib==0.26.0 colorama==0.4.6 confection==0.1.5
cymem==2.0.16 idna==3.21 jinja2==3.1.6 langcodes==3.5.1 markdown-it-py==4.3.0 markupsafe==3.0.4
mdurl==0.1.2 murmurhash==1.0.16 numpy==1.26.4 packaging==26.4 preshed==3.0.16 pydantic==2.14.4
pydantic-core==2.50.5 pygments==2.21.0 requests==2.34.2 rich==15.0.0 shellingham==1.5.4
smart-open==7.7.1 spacy==3.7.5 spacy-legacy==3.0.12 spacy-loggers==1.0.5 srsly==2.5.6 thinc==8.2.5
tqdm==4.70.1 typer==0.29.3 typer-slim==0.24.0 typing-extensions==4.16.0 typing-inspection==0.4.5
urllib3==2.8.0 wasabi==1.1.3 weasel==0.4.3 wrapt==2.5.2
""".split()
# OdyCy reading a sentence (John 1:1), and what some of its words must come back as
TEST = "ἐν ἀρχῇ ἦν ὁ λόγος, καὶ ὁ λόγος ἦν πρὸς τὸν θεόν."
TEST_LEMMAS = {"ἀρχῇ": "ἀρχή", "ἦν": "εἰμί", "θεόν": "θεός"}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
NETWORK = re.compile(r"Failed to (fetch|download)|error sending request|dns error|tcp connect|timed out|"
                     r"connection|network", re.I)


def build_name(system: str = sys.platform, machine: str = platform.machine()) -> str:
    """Which of BUILDS a computer needs."""
    if system == "darwin":
        return "mac-arm64" if machine == "arm64" else "mac-x86_64"
    if "linux" in system:
        return "linux-aarch64" if machine in ("aarch64", "arm64") else "linux-x86_64"
    return "windows"


def downloads(build: str | None = None) -> dict[str, str]:
    """Where uv and Python come from for this computer (or one of BUILDS), and their checksums."""
    name, kind, uv_sha256, python_sha256 = BUILDS[build or build_name()]
    return {"uv": f"https://github.com/astral-sh/uv/releases/download/{UV_VERSION}/uv-{name}.{kind}",
            "uv_sha256": uv_sha256, "uv_member": "uv.exe" if kind == "zip" else f"uv-{name}/uv",
            "python": (f"https://github.com/astral-sh/python-build-standalone/releases/download/{PYTHON_RELEASE}/"
                       f"cpython-{PYTHON}%2B{PYTHON_RELEASE}-{name}-install_only_stripped.tar.gz"),
            "python_sha256": python_sha256}


def log(*a):
    """Print a line at once, as the app is waiting to read it."""
    print(*a, flush=True)


class Kit:
    """What one model needs. install() and remove() work from one of these: OdyCy's here,
    LatinCy's in install_latincy.py."""

    def __init__(self, name: str, reads: str, venv: str, model: str, url: str, file: str, digest: str, size: str,
                 packages: list[str], packages_size: str, test: str, lemmas: dict[str, str]):
        self.name, self.reads, self.venv = name, reads, venv        # reads: the language, for what it prints
        self.model, self.url, self.file, self.digest, self.size = model, url, file, digest, size
        self.packages, self.packages_size = packages, packages_size
        self.test, self.lemmas = test, lemmas                       # a sentence, and headwords it must find


ODYCY = Kit("OdyCy", "Greek", "nlp-venv", "grc_odycy_joint_sm", MODEL_URL, MODEL_FILE, MODEL_SHA256, "19 MB",
            PACKAGES, "70 MB", TEST, TEST_LEMMAS)


def where(kit: Kit = ODYCY) -> dict[str, str]:
    """Where things go: the folder for all of it, uv, the private Python, and this model's environment."""
    base = paths.local_dir()
    return {"base": base, "uv": os.path.join(base, "uv"), "python": os.path.join(base, "python"),
            "venv": os.path.join(base, kit.venv)}


def sha256(path: str) -> str:
    """A file's checksum, in hexadecimal."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download(url: str, path: str, digest: str, what: str) -> None:
    """Download a file, unless it's there and right already. One whose checksum is wrong is thrown away, and
    the tool stops."""
    if os.path.exists(path) and sha256(path) == digest:
        return
    log(f"Downloading {what}…")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "scriptorium/1.0"})
    with urllib.request.urlopen(req, timeout=300) as r, open(path + ".part", "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    if sha256(path + ".part") != digest:
        os.remove(path + ".part")
        raise SystemExit(f"The download of {what} isn't the file it should be (its checksum is wrong). "
                         "Try again later.")
    os.replace(path + ".part", path)


def uv_env(w: dict) -> dict:
    """uv keeps everything in our folders, ignores any uv set-up of the user's, and copies
    files (rather than linking them to its cache, which is deleted afterwards)."""
    return dict(os.environ, UV_CACHE_DIR=os.path.join(w["uv"], "cache"),
                UV_PYTHON_INSTALL_DIR=os.path.join(w["uv"], "python"), UV_PYTHON_BIN_DIR=os.path.join(w["uv"], "bin"),
                UV_NO_CONFIG="1", UV_LINK_MODE="copy", UV_NO_PROGRESS="1", NO_COLOR="1", UV_PYTHON_DOWNLOADS="never")


def run_uv(w: dict, args: list[str], what: str) -> None:
    """Run uv, passing on its lines (each package it installs is one: the app counts them)."""
    proc = subprocess.Popen([os.path.join(w["uv"], UV), *args], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=uv_env(w),
                            creationflags=NO_WINDOW)
    lines = []
    for raw in proc.stdout:
        line = raw.decode("utf-8", "replace").rstrip()
        if line.strip():
            lines.append(line)
            log("  " + line.strip())
    if proc.wait() != 0:
        bad = next((l for l in reversed(lines) if NETWORK.search(l)), None)
        if bad:
            raise SystemExit(f"Couldn't download {what}: {bad.strip()}")
        raise SystemExit(f"Couldn't install {what}: {lines[-1].strip() if lines else 'uv stopped'}")


def venv_python(w: dict) -> str:
    """The Python of a model's environment."""
    return paths.venv_python(w["venv"])


def base_python(w: dict) -> str:
    """The Python of the private Python that the environments are made from."""
    return os.path.join(w["python"], "python.exe") if WINDOWS else os.path.join(w["python"], "bin", "python3")


def is_python(py: str, version: str) -> bool:
    """Does this Python run, and is it this version (3.12 or 3.12.16)?"""
    if not os.path.exists(py):
        return False
    try:
        r = subprocess.run([py, "-I", "-c", "import platform; print(platform.python_version())"],
                           capture_output=True, timeout=60, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return False
    got = r.stdout.decode("ascii", "replace").strip()
    return r.returncode == 0 and (got == version or got.startswith(version + "."))


def unpack_uv(archive: str, member: str, uv: str) -> None:
    """Take uv out of its download, to `uv`: uv.exe from Windows' .zip, or uv-<build>/uv from a Mac's .tar.gz
    (made runnable)."""
    if archive.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            z.extract(member, os.path.dirname(uv))
        return
    with tarfile.open(archive) as t, open(uv, "wb") as f:
        shutil.copyfileobj(t.extractfile(member), f)
    os.chmod(uv, os.stat(uv).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def unpack_python(w: dict) -> None:
    """Download Python and unpack it into python\\ (anything there before, such as uv's
    layout from an older version of this installer, is cleared out first)."""
    archive = os.path.join(w["uv"], "python.tar.gz")
    get = downloads()
    download(get["python"], archive, get["python_sha256"], f"Python {PYTHON} for it (22 MB)")
    log(f"Unpacking Python {PYTHON}…")
    tmp = w["python"] + ".part"
    for d in (tmp, w["python"]):
        if os.path.lexists(d):
            shutil.rmtree(d)
    with tarfile.open(archive) as t:
        if hasattr(tarfile, "data_filter"):
            t.extractall(tmp, filter="data")
        else:                                       # Pythons before the filters: check the names by hand
            root = os.path.realpath(tmp)
            for m in t.getmembers():            # (a Mac's has links, such as bin/python3 to python3.12)
                where_to = os.path.join(tmp, m.name)
                if m.issym():
                    where_to = os.path.join(os.path.dirname(where_to), m.linkname)
                if not os.path.realpath(where_to).startswith(root + os.sep) or m.islnk():
                    raise SystemExit(f"The Python download has an unexpected entry: {m.name}")
            t.extractall(tmp)
    os.replace(os.path.join(tmp, "python"), w["python"])
    shutil.rmtree(tmp)
    os.remove(archive)


def works(py: str, kit: Kit = ODYCY) -> tuple[bool, str]:
    """Does the model load and read a sentence in this Python?"""
    code = ("import sys, json, spacy\n"
            f"nlp = spacy.load({kit.model!r})\n"
            "sys.stdout.buffer.write(json.dumps([[t.text, t.lemma_] for t in nlp(sys.argv[1])], "
            "ensure_ascii=False).encode('utf-8'))\n")
    try:
        r = subprocess.run([py, "-I", "-c", code, kit.test], capture_output=True, timeout=300, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    if r.returncode != 0:
        err = r.stderr.decode("utf-8", "replace").strip().splitlines()
        return False, err[-1] if err else f"exit code {r.returncode}"
    import json
    got = dict(json.loads(r.stdout.decode("utf-8")))
    wrong = {k: got.get(k) for k, v in kit.lemmas.items() if got.get(k) != v}
    return (not wrong), (f"read {wrong}" if wrong else "")


def install(kit: Kit = ODYCY) -> None:
    """Install a model with everything it needs, then check that it reads a sentence. Parts that are there
    already aren't fetched again, so one that was cut short carries on."""
    t0 = time.time()
    w = where(kit)
    if os.path.exists(venv_python(w)) and works(venv_python(w), kit)[0]:
        log(f"Done in 0s: {kit.name} is already installed in {w['venv']}")
        return
    os.makedirs(w["base"], exist_ok=True)

    uv = os.path.join(w["uv"], UV)
    if not os.path.exists(uv):
        get = downloads()
        archive = os.path.join(w["uv"], os.path.basename(get["uv"]))
        download(get["uv"], archive, get["uv_sha256"], f"uv {UV_VERSION}, the installer (16 MB)")
        unpack_uv(archive, get["uv_member"], uv)
        os.remove(archive)

    if not is_python(base_python(w), PYTHON):
        unpack_python(w)
        if not is_python(base_python(w), PYTHON):
            raise SystemExit(f"Couldn't install Python {PYTHON}: it was unpacked but doesn't start.")

    log(f"Making {kit.name}'s own environment…")
    if not is_python(venv_python(w), "3.12"):
        run_uv(w, ["venv", "--clear", "--no-python-downloads", "--python", base_python(w), w["venv"]],
               f"{kit.name}'s environment")

    model = os.path.join(w["uv"], kit.file)
    download(kit.url, model, kit.digest, f"the {kit.name} model ({kit.size})")

    log(f"Downloading spaCy and what it needs ({len(kit.packages)} packages, about {kit.packages_size})…")
    run_uv(w, ["pip", "install", "--python", venv_python(w), "--only-binary", ":all:", *kit.packages, model],
           "spaCy")

    log(f"Checking that {kit.name} reads {kit.reads}…")
    ok, why = works(venv_python(w), kit)
    if not ok:
        raise SystemExit(f"{kit.name} was installed but doesn't work: {why}")
    shutil.rmtree(w["uv"], ignore_errors=True)      # only needed to install
    log(f"Done in {time.time() - t0:.0f}s: {kit.name} is installed in {w['venv']}")


def remove(kit: Kit = ODYCY) -> None:
    """Take away a model's environment (OdyCy's wherever it is, the old place too), and the
    Python and uv the installer brought, unless the other model still runs on that Python."""
    w = where(kit)
    mine = [w["venv"]] + ([paths.nlp_venv()] if kit is ODYCY else [])
    shared = [w["python"] + ".part", w["uv"]]
    others = [d for d in (os.path.join(w["base"], "nlp-venv"), paths.latin_venv()) if d != w["venv"]]
    if not any(os.path.isdir(d) for d in others):
        shared.append(w["python"])
    for d in dict.fromkeys(mine + shared):
        if os.path.isdir(d):
            log(f"Removing {d}…")
            shutil.rmtree(d)
    log(f"Done: {kit.name} is removed.")


def main(kit: Kit = ODYCY, doc: str = __doc__):
    """Install a model, or with --remove, take it out. install_latincy.py calls this with its own kit and
    description."""
    ap = argparse.ArgumentParser(description=doc.split("\n\n")[0])
    ap.add_argument("--remove", action="store_true", help=f"remove {kit.name}, and its Python if nothing else uses it")
    args = ap.parse_args()
    remove(kit) if args.remove else install(kit)


if __name__ == "__main__":
    main()
