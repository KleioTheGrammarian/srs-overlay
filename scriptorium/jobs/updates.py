"""Is there a newer Scriptorium? Once a day, if you leave Settings → Updates ticked, the app asks GitHub, where
it's published, for its newest release. Nothing about you goes with the question but the program's name and
version. If the release is newer than this copy and has a file for this kind of computer, the main window says so,
with a button to the release's page. Offline, or with GitHub saying no, nothing is said: it asks again later.

Releases are found by their tag, "v" and the version (v1.3.3), as in scriptorium/version.py. Drafts and
pre-releases aren't offered. A second build with the same version isn't a newer one: only a higher number is.
"""
from __future__ import annotations

import json
import re
import threading
import urllib.request
from dataclasses import dataclass

# where it's published. If that ever changes, the copies that people have go on asking here: GitHub sends them on to the new
# address, but they don't take a release there for one of ours (read()), so they'd never hear of a new version again
REPO = "KleioTheGrammarian/language-scriptorium"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
PAGES = f"https://github.com/{REPO}/releases/"     # the only pages the button opens
EVERY = 24 * 3600               # how long after it last heard back from GitHub it asks again
RETRY = 3600                    # ...and after not getting through (offline, refused)
FIRST_AFTER = 60                # seconds after the app starts: not while it's starting
TIMEOUT = 10


@dataclass(frozen=True)
class Release:
    """What GitHub says of its newest release: its version, its page and the names of its files."""
    version: tuple[int, ...]
    page: str
    files: tuple[str, ...] = ()

    @property
    def name(self) -> str:
        """Its version as it's written: "1.3.3"."""
        return ".".join(map(str, self.version))

    def to_text(self) -> str:
        """It as text, to keep in the settings till the next check (from_text() reads it back)."""
        return json.dumps({"version": self.name, "page": self.page, "files": list(self.files)})

    @staticmethod
    def from_text(text: str) -> Release | None:
        """A release kept with to_text(), or None if there's none, or it can't be read."""
        try:
            d = json.loads(text)
            version = version_of(str(d["version"]))
            page = str(d["page"])
            files = tuple(str(f) for f in d.get("files", ()))
        except (ValueError, TypeError, KeyError, AttributeError):
            return None
        return Release(version, page, files) if version and ours(page) else None


def ours(page: str) -> bool:
    """Whether a page is one of our releases'. (GitHub takes capitals and small letters in a name for the same.)"""
    return page.lower().startswith(PAGES.lower())


def version_of(text: str) -> tuple[int, ...] | None:
    """(1, 3, 3) from "v1.3.3" or "1.3.3" (1.3 is (1, 3, 0)), or None if it isn't a version."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)(?:\.(\d+))?", text.strip())
    return (int(m[1]), int(m[2]), int(m[3] or 0)) if m else None


def read(answer) -> Release | None:
    """The release in GitHub's answer, or None if it isn't a published release of ours with a version for its
    tag."""
    if not isinstance(answer, dict) or answer.get("draft") or answer.get("prerelease"):
        return None
    version = version_of(str(answer.get("tag_name", "")))
    page = str(answer.get("html_url", ""))
    if version is None or not ours(page):
        return None
    files = tuple(str(a["name"]) for a in answer.get("assets") or () if isinstance(a, dict) and a.get("name"))
    return Release(version, page, files)


def file_for(release: Release, ending: str, machine: str) -> str | None:
    """The release's file for this kind of computer, or None if it hasn't one (yet: the Mac and Linux builds are
    added a while after a release is published). `ending` is what this system's file ends in (ui.platform's
    RELEASE_FILE: .exe, .dmg or .tar.gz), `machine` is platform.machine(). Linux has one for each kind of
    processor; any Mac runs the Intel build."""
    arm = machine.lower() in ("aarch64", "arm64")
    for f in release.files:
        low = f.lower()
        if low.endswith(ending) and (ending != ".tar.gz" or ("aarch64" in low) == arm):
            return f
    return None


def to_offer(release: Release | None, current: str, skipped: str, ending: str, machine: str) -> Release | None:
    """The release to tell you about: newer than this copy (`current`, its version), with a file for this
    computer (`ending` and `machine`, as file_for() has them), and not the version you chose to skip."""
    mine = version_of(current)
    if release is None or mine is None or release.version <= mine:
        return None
    if skipped and version_of(skipped) == release.version:
        return None
    return release if file_for(release, ending, machine) else None


def due(now: float, started: float, checked: float, tried: float) -> bool:
    """Whether it's time to ask: a little after starting, a day after GitHub last answered (`checked`), and an hour
    after a try that didn't get through (`tried`)."""
    return now - started >= FIRST_AFTER and now - checked >= EVERY and now - tried >= RETRY


def ask(current: str, timeout: float = TIMEOUT) -> tuple[bool, Release | None]:
    """Ask GitHub for its newest release: (whether it answered, the release). Never an error: offline, refused
    (GitHub allows 60 questions an hour from one address) or an answer it can't read are all (False, None)."""
    req = urllib.request.Request(LATEST, headers={"User-Agent": f"Scriptorium/{current}",
                                                  "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            answer = json.loads(r.read(2_000_000).decode("utf-8"))
    except Exception:  # noqa: BLE001  (whatever it is, it's said nowhere: the next try may get through)
        return False, None
    return True, read(answer)


def ask_in_background(current: str, done) -> threading.Thread:
    """Ask on a thread of its own, so nothing waits for the network; `done` is given what ask() gives, on that
    thread (the app passes it on to its own through its queue)."""
    t = threading.Thread(target=lambda: done(*ask(current)), name="update check", daemon=True)
    t.start()
    return t
