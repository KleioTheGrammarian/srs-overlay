"""Telling you about a newer version: reading GitHub's answer, comparing versions, once a day, offline, Skip, and
where it's shown (the main window's sidebar, Settings, the tray menu, the welcome window). GitHub is never asked:
its answers are made up. Settings in a temporary folder; nothing real is read or written.

Run with:  python -m unittest tests.test_updates -v

Small windows open while it runs, nearly see-through."""
import json
import queue
import socket
import tempfile
import time
import tkinter as tk
import traceback
import types
import unittest
import urllib.error
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium import app as appmod
from scriptorium.core.store import Store
from scriptorium.jobs import updates
from scriptorium.jobs.updates import Release
from scriptorium.ui import manager, settings_page, setup_window
from scriptorium.version import VERSION
from tests import test_reader_colors

PAGE = "https://github.com/KleioTheGrammarian/language-scriptorium/releases/tag/v99.0.0"
FILES = ("Scriptorium-Setup-99.0.0.exe", "Scriptorium-99.0.0-mac-x86_64.dmg", "Scriptorium-99.0.0-linux-x86_64.tar.gz",
         "Scriptorium-99.0.0-linux-aarch64.tar.gz")
NEWER = Release((99, 0, 0), PAGE, FILES)


def answer(tag="v99.0.0", **more) -> dict:
    """What GitHub says of a release (the parts that matter), as it said of 1.3.1."""
    d = {"tag_name": tag, "name": f"Scriptorium-Win-{tag}", "draft": False, "prerelease": False,
         "html_url": f"https://github.com/KleioTheGrammarian/language-scriptorium/releases/tag/{tag}",
         "published_at": "2026-12-21T21:18:26Z", "assets": [{"name": f, "size": 1} for f in FILES]}
    d.update(more)
    return d


class Reply:
    """A made-up reply from urlopen."""

    def __init__(self, body: bytes):
        self.body = body

    def read(self, n=-1):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *e):
        return False


class ReadTest(unittest.TestCase):
    """jobs/updates.py on its own: no network, no windows."""

    def test_versions(self):
        self.assertEqual(updates.version_of("v1.3.3"), (1, 3, 3))
        self.assertEqual(updates.version_of("1.3.3"), (1, 3, 3))
        self.assertEqual(updates.version_of("v1.4"), (1, 4, 0))
        self.assertEqual(updates.version_of(" v2.0.1 "), (2, 0, 1))
        for bad in ("", "latest", "v1.3.3-beta", "1", "v1.x.2", "Scriptorium-Win-v1.3.1"):
            self.assertIsNone(updates.version_of(bad), bad)
        self.assertGreater(updates.version_of("1.10.0"), updates.version_of("1.9.0"))    # numbers, not text

    def test_github_s_answer(self):
        r = updates.read(answer())
        self.assertEqual((r.version, r.page, r.files, r.name), ((99, 0, 0), PAGE, FILES, "99.0.0"))
        self.assertEqual(updates.read(answer(assets=None)).files, ())

    def test_what_isn_t_a_release_to_offer(self):
        for d in (answer(draft=True), answer(prerelease=True), answer(tag="nightly"),
                  answer(html_url="https://example.com/releases/tag/v99.0.0"),
                  answer(html_url="https://github.com/someone-else/language-scriptorium/releases/tag/v99.0.0"),
                  {"message": "API rate limit exceeded"}, [], None, "v99.0.0"):
            self.assertIsNone(updates.read(d), d)

    def test_the_file_for_this_computer(self):
        f = updates.file_for
        self.assertEqual(f(NEWER, ".exe", "AMD64"), FILES[0])
        self.assertEqual(f(NEWER, ".dmg", "arm64"), FILES[1])            # (an Intel build runs on any Mac)
        self.assertEqual(f(NEWER, ".tar.gz", "x86_64"), FILES[2])
        self.assertEqual(f(NEWER, ".tar.gz", "aarch64"), FILES[3])
        windows_only = Release((99, 0, 0), PAGE, (FILES[0],))              # the Mac and Linux builds still coming
        self.assertIsNone(f(windows_only, ".dmg", "arm64"))
        self.assertIsNone(f(windows_only, ".tar.gz", "x86_64"))
        self.assertIsNone(f(Release((99, 0, 0), PAGE, ()), ".exe", "AMD64"))

    def test_what_s_offered(self):
        offer = lambda release, current="1.3.2", skipped="", where=".exe": updates.to_offer(
            release, current, skipped, where, "AMD64")
        self.assertEqual(offer(NEWER), NEWER)
        self.assertEqual(offer(Release((1, 10, 0), PAGE, FILES), current="1.9.9").name, "1.10.0")
        self.assertIsNone(offer(Release((1, 3, 2), PAGE, FILES)))            # the same: a rebuild isn't newer
        self.assertIsNone(offer(Release((1, 3, 1), PAGE, FILES)))            # older
        self.assertIsNone(offer(NEWER, skipped="99.0.0"))
        self.assertEqual(offer(NEWER, skipped="98.0.0"), NEWER)              # a version after the skipped one
        self.assertIsNone(offer(Release((99, 0, 0), PAGE, (FILES[0],)), where=".dmg"))
        self.assertIsNone(offer(None))
        self.assertIsNone(offer(NEWER, current="dev"))

    def test_once_a_day(self):
        now, day = 1_780_000_000.0, updates.EVERY
        due = updates.due
        self.assertFalse(due(now, now - 10, 0, 0))                          # just started
        self.assertTrue(due(now, now - 120, 0, 0))                          # never asked
        self.assertFalse(due(now, now - 120, now - day + 3600, now - day + 3600))     # answered 23 hours ago
        self.assertTrue(due(now, now - 120, now - day - 1, now - day - 1))
        self.assertFalse(due(now, now - 7200, 0, now - 1800))                # didn't get through half an hour ago
        self.assertTrue(due(now, now - 7200, 0, now - 3700))                 # ...but an hour ago: try again

    def test_kept_as_text(self):
        self.assertEqual(Release.from_text(NEWER.to_text()), NEWER)
        for bad in ("", "{", "[]", "null", json.dumps({"version": "x", "page": PAGE}),
                    json.dumps({"version": "99.0.0", "page": "https://example.com/"})):
            self.assertIsNone(Release.from_text(bad), bad)


class AskTest(unittest.TestCase):
    """Asking GitHub, with urlopen made up: whatever goes wrong, no error."""

    def ask(self, reply=None, raises=None):
        asked = []

        def urlopen(req, timeout=None):
            asked.append((req.full_url, req.get_header("User-agent"), timeout))
            if raises:
                raise raises
            return reply

        with mock.patch.object(updates.urllib.request, "urlopen", urlopen):
            got = updates.ask("1.3.2", timeout=5)
        return got, asked

    def test_an_answer(self):
        got, asked = self.ask(Reply(json.dumps(answer()).encode()))
        self.assertEqual(got, (True, NEWER))
        self.assertEqual(asked, [(updates.LATEST, "Scriptorium/1.3.2", 5)])       # only the name and version
        self.assertEqual(self.ask(Reply(json.dumps(answer(prerelease=True)).encode()))[0], (True, None))

    def test_offline_refused_or_nonsense(self):
        for raises in (urllib.error.URLError("no network"), socket.timeout("timed out"), TimeoutError(),
                       ConnectionResetError(), OSError("no route"),
                       urllib.error.HTTPError(updates.LATEST, 403, "rate limit exceeded", {}, None),
                       urllib.error.HTTPError(updates.LATEST, 404, "no releases", {}, None)):
            self.assertEqual(self.ask(raises=raises)[0], (False, None), raises)
        for body in (b"", b"<html>", "ἄ".encode("utf-16"), b"\xff\xfe"):
            self.assertEqual(self.ask(Reply(body))[0], (False, None), body)

    def test_in_the_background(self):
        got = []
        with mock.patch.object(updates, "ask", lambda current: (True, NEWER)):
            updates.ask_in_background("1.3.2", lambda ok, release: got.append((ok, release))).join(5)
        self.assertEqual(got, [(True, NEWER)])


class AppTest(unittest.TestCase):
    """The app's part: when it asks, what it does with the answer. The App's own methods, on a stand-in for it."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(f"{tmp.name}/cards.db")
        self.addCleanup(self.store.db.close)
        self.store.set_setting("setup_offered", "1")
        self.balloons, self.asks, self.opened = [], [], []
        a = self.app = NS(store=self.store, sizes=[100], size=100, events=queue.Queue(),
                          started=time.time() - 120, newer=None,
                          update_said="", _update_tried=0.0, _update_asking=False, manager=None,
                          shell=NS(has_icon=True, balloon=lambda t, m: self.balloons.append(t), menu_items=[],
                                   set_tip=lambda tip: None),
                          library=NS(stamp=1), _library_seen=1, is_paused=lambda: False, hotkey=lambda k: "", last_answer=lambda: None,
                          readers={})
        for name in ("changed", "check_for_update", "_maybe_check_update", "_update_heard", "skip_update",
                     "open_update_page", "_remembered_update", "_handle", "set_update_checks"):
            setattr(a, name, types.MethodType(getattr(appmod.App, name), a))
        for p in (mock.patch.object(updates, "ask_in_background", lambda current, done: self.asks.append(done)),
                  mock.patch.object(appmod, "RELEASE_FILE", ".exe"),
                  mock.patch("webbrowser.open", self.opened.append)):
            p.start()
            self.addCleanup(p.stop)

    def menu(self) -> list[str]:
        return [item[1] for item in self.app.shell.menu_items if item]

    def test_not_before_the_welcome_window_is_answered(self):
        self.store.set_setting("setup_offered", "")         # (you can untick it there)
        self.app._maybe_check_update()
        self.assertEqual(self.asks, [])

    def test_not_when_unticked(self):
        self.store.set_setting("check_updates", "0")
        self.app._maybe_check_update()
        self.assertEqual(self.asks, [])

    def test_on_unless_unticked(self):
        self.assertEqual(Store(":memory:").setting("check_updates"), "1")

    def test_once_a_day_and_not_twice_at_once(self):
        self.app.started = time.time() - 5                  # just started: not yet
        self.app._maybe_check_update()
        self.assertEqual(self.asks, [])
        self.app.started = time.time() - 120
        self.app._maybe_check_update()
        self.app._maybe_check_update()                       # still asking
        self.app.check_for_update()                          # Check now, while it's asking
        self.assertEqual((len(self.asks), self.app.update_said), (1, "checking"))
        self.asks[0](True, None)                             # GitHub answers, on the thread that asked...
        self.app._handle(self.app.events.get_nowait())       # ...and the app hears it through its queue
        self.assertEqual(self.app.update_said, "newest")
        self.assertAlmostEqual(float(self.store.setting("update_checked")), time.time(), delta=5)
        self.app._update_tried = 0
        self.app._maybe_check_update()                       # answered just now: not till tomorrow
        self.assertEqual(len(self.asks), 1)

    def test_a_newer_version(self):
        self.app._update_heard(True, NEWER)
        self.assertEqual((self.app.newer, self.app.update_said), (NEWER, "found"))
        self.assertEqual(self.balloons, ["Scriptorium 99.0.0 is out"])
        self.assertIn("Get Scriptorium 99.0.0…", self.menu())
        self.app._handle(("menu", appmod.MENU_UPDATE))
        self.assertEqual(self.opened, [PAGE])
        self.app._update_heard(True, NEWER)                  # the next day: still there, but told once
        self.assertEqual(len(self.balloons), 1)

    def test_kept_till_it_s_installed(self):
        self.app._update_heard(True, NEWER)
        self.assertEqual(self.app._remembered_update(), NEWER)        # after a restart, without asking
        with mock.patch.object(appmod, "VERSION", "99.0.0"):          # the new version installed
            self.assertIsNone(self.app._remembered_update())

    def test_offline(self):
        self.app._update_heard(True, NEWER)
        checked = self.store.setting("update_checked")
        self.app._update_heard(False, None)
        self.assertEqual((self.app.update_said, self.app.newer), ("failed", NEWER))    # the offer stays
        self.assertEqual((self.store.setting("update_checked"), len(self.balloons)), (checked, 1))

    def test_the_newest_already(self):
        self.app._update_heard(True, Release(updates.version_of(VERSION), PAGE, FILES))
        self.assertEqual((self.app.newer, self.app.update_said, self.balloons), (None, "newest", []))
        self.assertNotIn("Get Scriptorium", " ".join(self.menu()))

    def test_skip_this_version(self):
        self.app._update_heard(True, NEWER)
        self.app.skip_update()
        self.assertEqual((self.app.newer, self.app.update_said, self.store.setting("update_skipped")),
                         (None, "skipped", "99.0.0"))
        self.assertIsNone(self.app._remembered_update())
        self.app._update_heard(True, NEWER)                  # asked again: still skipped
        self.assertEqual((self.app.newer, self.app.update_said), (None, "skipped"))
        after = Release((99, 0, 1), PAGE.replace("99.0.0", "99.0.1"), tuple(f.replace("99.0.0", "99.0.1")
                                                                            for f in FILES))
        self.app._update_heard(True, after)                  # the one after is offered
        self.assertEqual((self.app.newer, self.balloons[-1]), (after, "Scriptorium 99.0.1 is out"))

    def test_only_scriptorium_s_release_pages_open(self):
        self.app.open_update_page()                          # nothing on offer
        self.app.newer = Release((99, 0, 0), "https://example.com/download", FILES)
        self.app.open_update_page()
        self.assertEqual(self.opened, [])

    def test_unticked_in_settings(self):
        self.app._update_heard(True, NEWER)
        self.app.set_update_checks(False)                    # the offer goes with it
        self.assertEqual((self.app.newer, self.store.setting("check_updates")), (None, "0"))
        self.assertIsNone(self.app._remembered_update())
        self.assertNotIn("Get Scriptorium", " ".join(self.menu()))
        self.app.check_for_update()                          # Check now still asks: you asked
        self.assertEqual(len(self.asks), 1)
        self.app.set_update_checks(True)
        self.assertEqual(self.store.setting("check_updates"), "1")

    def test_no_tray_icon(self):
        self.app.shell.has_icon = False
        self.app._update_heard(True, NEWER)
        self.assertEqual((self.balloons, self.store.setting("update_told")), ([], ""))


class WindowTest(unittest.TestCase):
    """Where it's shown: the sidebar, Settings, the welcome window."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("1000x900")
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append("".join(traceback.format_exception(*e)))
        self.app = test_reader_colors.App(self.root, tmp.name)
        self.app.newer, self.app.update_said, self.app.manager = None, "", None
        self.app.hotkey, self.app.shell = (lambda which: "Ctrl+Alt+R"), NS(has_icon=True)     # (Settings' refresh)
        self.calls = []
        self.app.check_for_update = lambda: self.calls.append("check")
        self.app.set_update_checks = lambda on: self.store.set_setting("check_updates", "1" if on else "0")
        self.app.open_update_page = lambda: self.calls.append("open")
        self.store = self.app.store

    def tearDown(self):
        self.root.update()
        self.app.close()
        self.root.destroy()
        self.assertEqual(self.errors, [], "an error in a window")

    def settings(self) -> settings_page.SettingsPage:
        mgr = NS(app=self.app, s=1.0, top=self.root, pages={})
        page = mgr.pages["settings"] = settings_page.SettingsPage(mgr, self.root)
        page.frame.pack(fill="both", expand=True)
        page.show_category("about")
        self.root.update()
        return page

    def test_the_sidebar(self):
        box = tk.Frame(self.root)
        fake = NS(app=self.app, update_box=box, update_lbl=tk.Label(box))
        box.grid(row=0, column=0)
        manager.Manager.refresh_update(fake)
        self.assertEqual(box.grid_info(), {})                # nothing to say: not there
        self.app.newer = NEWER
        manager.Manager.refresh_update(fake)
        self.assertNotEqual(box.grid_info(), {})
        self.assertEqual(fake.update_lbl.cget("text"), "Scriptorium 99.0.0 is out")

    def test_settings(self):
        page = self.settings()
        self.assertTrue(page.updates.get())
        self.assertEqual(page.update_status.cget("text"), f"You have {VERSION}.")
        self.assertFalse(page.update_page.winfo_ismapped())
        page.updates.set(False)
        page._toggle_updates()
        self.assertEqual(self.store.setting("check_updates"), "0")
        said = {}
        for state, newer in (("checking", None), ("found", NEWER), ("newest", None), ("failed", None),
                             ("skipped", None)):
            self.app.update_said, self.app.newer = state, newer
            self.store.set_setting("update_skipped", "98.0.0" if state == "skipped" else "")
            page.refresh()
            self.root.update()
            said[state] = (page.update_status.cget("text"), page.update_page.winfo_ismapped())
        self.assertEqual(said["checking"], ("Asking GitHub…", False))
        self.assertEqual(said["found"], (f"Scriptorium 99.0.0 is out: you have {VERSION}.", True))
        self.assertTrue(said["newest"][0].startswith(f"You have the newest version, {VERSION}"))
        self.assertIn("Couldn't reach GitHub", said["failed"][0])
        self.assertIn("skip 98.0.0", said["skipped"][0])
        self.assertFalse(page.updates.get())                  # (refresh() reads the setting again)

    def test_settings_check_now(self):
        page = self.settings()
        self.store.set_setting("update_checked", time.time() - 600)
        page.refresh()
        self.assertEqual(page.update_status.cget("text"), f"You have {VERSION} · checked 10 min ago.")
        button = next(w for w in page.update_status.master.winfo_children() if w.cget("text") == "Check now")
        button.command()
        self.app.newer, self.app.update_said = NEWER, "found"
        page.refresh()
        self.root.update()
        page.update_page.command()
        self.assertEqual(self.calls, ["check", "open"])

    def test_the_welcome_window(self):
        for p in (mock.patch.object(setup_window, "style_window", lambda top: top.attributes("-alpha", 0.02)),
                  mock.patch.object(setup_window, "bring_forward", lambda *a, **k: None),
                  mock.patch.object(setup_window, "model_installed", lambda lang: False),
                  mock.patch.object(setup_window, "needs_setup", lambda app, lang: []),      # nothing to set up...
                  mock.patch.object(setup_window, "Setup", lambda *a, **k: self.fail("set up"))):   # ...or started
            p.start()
            self.addCleanup(p.stop)
        w = setup_window.SetupWindow(self.app, welcome=True)
        self.root.update()
        self.assertTrue(w.updates.get())                      # ticked unless you untick it
        w.updates.set(False)
        w._later()
        self.assertEqual((self.store.setting("check_updates"), self.store.setting("setup_offered")), ("0", "1"))
        self.store.set_setting("setup_offered", "")
        w = setup_window.SetupWindow(self.app, welcome=True)
        self.assertFalse(w.updates.get())                     # as you left it
        w.updates.set(True)
        for var in w.models.values():
            var.set(False)
        w._go()                                               # Set up, with nothing to do: the window closes
        self.assertEqual(self.store.setting("check_updates"), "1")
        self.assertFalse(w.top.winfo_exists())


if __name__ == "__main__":
    unittest.main()
