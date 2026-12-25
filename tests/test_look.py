"""How the app looks (core/look.py): the dark theme and the light one, and how big everything is.

In both themes, text can be read on what's behind it and the words' colours can be told apart; no window has a colour
that's only right in one; what's chosen in Settings is what the app starts with, and it offers to start again.

Run with:  python -m unittest tests.test_look -v
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import tkinter as tk
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium import app, start, startup
from scriptorium.core import look, vocab
from scriptorium.core.store import Store
from scriptorium.ui import settings_page
from scriptorium.ui.platform import system
from tests.computers import alone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI = os.path.join(ROOT, "scriptorium", "ui")

# every pair of colours that meet in a window, with the least contrast between them (WCAG's: 4.5 for text; 3 for large
# text, and for what's meant to be faint). Run in a Python of its own, as a theme is chosen before the windows load
PAIRS = r"""
import json, sys
from scriptorium.core import look
look.choose(sys.argv[1] == "light", 100)
from scriptorium.core import vocab
from scriptorium.ui import (bookview, charts, library_details, library_quotes, library_shelf, line_box, manuscript_window,
                            mnemotype_page, production_page, reader, reader_notes, scansion_strips, theme as t, translation_window)
pairs = []
def on(least, back, **texts):
    pairs.extend((name, color, back, least) for name, color in texts.items())
for back in (t.BG, t.SURFACE, t.SURFACE_HI, t.SIDEBAR):
    on(7, back, TEXT=t.TEXT, TEXT_DIM=t.TEXT_DIM)
    on(4, back, MUTED=t.MUTED, WARN=t.WARN)
    on(3.5, back, ACCENT_HI=t.ACCENT_HI)
    on(2.4, back, OFF_FG=t.OFF_FG)
for back in (t.BG, t.SURFACE):
    on(4.5, back, GOLD=t.GOLD, GOOD=t.GOOD, struggling=t.RATING_COLORS[4], RED=production_page.RED,
       AMBER=production_page.AMBER)
    on(4.3, back, **{f"level {i}": c for i, c in enumerate(vocab.LEVEL_COLORS) if c}, **vocab.CASE_COLORS,
       **vocab.POS_COLORS)
on(4, t.ACCENT, ON_ACCENT=t.ON_ACCENT)
on(3, t.ACCENT_HI, ON_ACCENT=t.ON_ACCENT)
on(7, t.HOVER, TEXT=t.TEXT)
for r, c in t.RATING_COLORS.items():
    on(4.5, c, **{f"on rating {r}": t.ON_COLOR})
    on(3.8, t.SURFACE, **{f"rating {r}": c})
for back in (t.SELECT_BG, bookview.HIT_BG, bookview.FLASH_BG, reader.DRAG_BG, line_box.GLOW, library_quotes.FOUND_BG,
             translation_window.LIT, manuscript_window.PAPER, charts.UNDER):
    on(6, back, TEXT=t.TEXT)
on(4, t.SELECT_BG, **{f"level {i}": c for i, c in enumerate(vocab.LEVEL_COLORS) if c})
on(6, library_shelf.DROP_BG, ON_ACCENT=t.ON_ACCENT)
for name, back in reader_notes.PAINT.items():               # highlighted words, in whatever colour they have
    on(6, back, TEXT=t.TEXT, TEXT_DIM=t.TEXT_DIM)
    on(3.5, back, **{f"level {i}": c for i, c in enumerate(vocab.LEVEL_COLORS) if c}, **vocab.CASE_COLORS,
       **vocab.POS_COLORS)
    on(3, back, **{f"the line under {name}": reader_notes.STRONG[name]})
    on(3, t.BG, **{f"the {name} dot": reader_notes.STRONG[name]})           # (a mark, not text)
    on(3, t.SURFACE, **{f"the {name} dot": reader_notes.STRONG[name]})
on(4.5, t.BG, **{f"typing {k}": c for k, c in mnemotype_page.COLORS.items() if k != "wrong"}, gold=mnemotype_page.GOLD)
on(3.5, t.BG, **{"typing wrong": mnemotype_page.COLORS[mnemotype_page.mt.WRONG]})
on(2.5, t.BG, untyped=mnemotype_page.DIM)
on(4.5, t.BG, other_foot=scansion_strips.OTHER_FOOT, **scansion_strips.FOOT_COLORS)
on(3, t.SURFACE, **{f"bar {i}": c for i, c in enumerate(library_details.BAR_COLORS)})
print(json.dumps({"pairs": pairs, "sets": {"levels": [*vocab.LEVEL_COLORS[:-1], t.TEXT],
                  "cases": [*vocab.CASE_COLORS.values(), t.TEXT], "parts of speech": list(vocab.POS_COLORS.values()),
                  "marks": list(mnemotype_page.COLORS.values()), "highlights": [t.BG, *reader_notes.PAINT.values()],
                  "dots": list(reader_notes.STRONG.values())}}))
"""


def linear(color: str) -> list[float]:
    return [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4
            for c in (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))]


def contrast(a: str, b: str) -> float:
    """How well one can be read on the other, 1 to 21 (WCAG 2)."""
    x, y = sorted((sum(w * c for w, c in zip((.2126, .7152, .0722), linear(h))) for h in (a, b)), reverse=True)
    return (x + .05) / (y + .05)


# what somebody sees who has no red cones, or no green ones (Machado, Oliveira and Fernandes, 2009)
BLIND = {"no red": ((.152286, 1.052583, -.204868), (.114503, .786281, .099216), (-.003882, -.048116, 1.051998)),
         "no green": ((.367322, .860646, -.227968), (.280085, .672501, .047413), (-.011820, .042940, .968881))}


def apart(a: str, b: str, eyes: str = "") -> float:
    """How different two colours look (their distance in OKLab, times 100), to everybody or to somebody of BLIND."""
    def lab(h):
        r, g, b = linear(h)
        if eyes:
            r, g, b = (min(1, max(0, sum(w * c for w, c in zip(row, (r, g, b))))) for row in BLIND[eyes])
        l, m, s = (round(sum(w * c for w, c in zip(ws, (r, g, b))), 12) ** (1 / 3) for ws in (
            (.4122214708, .5363325363, .0514459929), (.2119034982, .6806995451, .1073969566),
            (.0883024619, .2817188376, .6299787005)))
        return (.2104542553 * l + .7936177850 * m - .0040720468 * s, 1.9779984951 * l - 2.4285922050 * m + .4505937099 * s,
                .0259040371 * l + .7827717662 * m - .8086757660 * s)
    return 100 * sum((x - y) ** 2 for x, y in zip(lab(a), lab(b))) ** .5


class ThemesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        runs = {theme: subprocess.Popen([sys.executable, "-B", "-c", PAIRS, theme], cwd=ROOT, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True) for theme in ("dark", "light")}
        cls.colors = {}
        for theme, run in runs.items():
            out, err = run.communicate(timeout=120)
            if run.returncode:
                raise AssertionError(err)
            cls.colors[theme] = json.loads(out)

    def test_text_can_be_read(self):
        for theme, got in self.colors.items():
            poor = [f"{name} {color} on {back}: {contrast(color, back):.1f}, not {least}"
                    for name, color, back, least in got["pairs"] if contrast(color, back) < least]
            self.assertEqual(poor, [], theme)

    def test_the_words_colours_can_be_told_apart(self):
        for theme, got in self.colors.items():
            for name, colors in got["sets"].items():
                near = [(a, b, round(apart(a, b), 1)) for i, a in enumerate(colors) for b in colors[:i]
                        if apart(a, b) < 6]
                self.assertEqual(near, [], f"{name}, {theme}")

    def test_the_levels_can_be_told_apart_without_red_and_green(self):
        for theme, got in self.colors.items():
            levels = got["sets"]["levels"]
            for eyes in BLIND:
                near = [(a, b, round(apart(a, b, eyes), 1)) for i, a in enumerate(levels) for b in levels[:i]
                        if apart(a, b, eyes) < 8]
                self.assertEqual(near, [], f"{eyes}, {theme}")

    def test_the_themes_are_what_they_say(self):
        back = {theme: next(b for n, _, b, _ in got["pairs"] if n == "TEXT") for theme, got in self.colors.items()}
        self.assertLess(sum(linear(back["dark"])), 0.1)
        self.assertGreater(sum(linear(back["light"])), 2.5)

    def test_every_colour_has_both(self):
        """A colour written in a window's module is right in one theme only, unless pick() has the other's too."""
        fine = {"manuscript_cut.py": {"#F2C14E", "#7FD18B", "#000000"},      # drawn on the manuscript's picture
                "library_shelf.py": {"#4A3F86"},                             # its text has a colour of its own on it
                "theme.py": {"#FFFFFF"}}                                     # ON_ACCENT, on ACCENT in both
        for folder, _, names in os.walk(UI):
            for n in names:
                if n.endswith(".py") and "platform" not in folder:
                    with open(os.path.join(folder, n), encoding="utf-8") as f:
                        code = re.sub(r'""".*?"""|#[^"\n]*$', "", f.read(), flags=re.S | re.M)
                    code = re.sub(r'pick\("#\w{6}", (?:"#\w{6}"|[A-Z_]+)\)', "", code)
                    alone = set(re.findall(r'"(#[0-9A-Fa-f]{6}|#[0-9A-Fa-f]{3}|white|black)"', code))
                    self.assertEqual(alone - fine.get(n, set()), set(), n)


class ChoiceTest(unittest.TestCase):
    """What's chosen, from Settings to the next start."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        # each test puts back what it chooses: the other tests' windows are dark, at the usual size
        patch = mock.patch.dict(look._chosen)
        patch.start()
        self.addCleanup(patch.stop)

    def store(self) -> Store:
        store = Store(os.path.join(self.dir.name, "cards.db"))
        self.addCleanup(store.db.close)
        return store

    def test_whats_saved(self):
        self.assertEqual(look.saved(self.dir.name), ("dark", 100))              # no file yet
        self.assertEqual(os.listdir(self.dir.name), [], "looking doesn't make one")
        store = self.store()
        self.assertEqual(look.saved(self.dir.name), ("dark", 100))
        for theme, size, got in (("light", "150", ("light", 150)), ("system", "110", ("system", 110)),
                                 ("purple", "7000", ("dark", 100)), ("", "big", ("dark", 100))):
            store.set_setting("theme", theme)
            store.set_setting("text_size", size)
            self.assertEqual(look.saved(self.dir.name), got)
        store.db.close()
        with open(os.path.join(self.dir.name, "cards.db"), "wb") as f:
            f.write(b"not a database at all" * 100)
        self.assertEqual(look.saved(self.dir.name), ("dark", 100))

    def test_the_app_starts_with_it(self):
        store, seen = self.store(), []
        with mock.patch.dict(os.environ, SCRIPTORIUM_DATA=self.dir.name), \
                mock.patch.object(app, "main", lambda: seen.append((look.is_light(), look.size()))):
            for theme, system_light in (("dark", True), ("light", False), ("system", True), ("system", False)):
                store.set_setting("theme", theme)
                store.set_setting("text_size", "125")
                with mock.patch.object(system, "prefers_light", lambda: system_light):
                    start.main()
        self.assertEqual(seen, [(False, 125), (True, 125), (True, 125), (False, 125)])
        self.assertIsInstance(system.prefers_light(), bool)                     # (and it can be asked here)

    def test_the_windows_load_after_the_choice(self):
        """Colours are taken as the windows' modules load, so nothing may load them before the theme is known."""
        self.store().set_setting("theme", "light")
        run = subprocess.run([sys.executable, "-B", "-c", "import sys\nfrom scriptorium import start\n"
                              "print('scriptorium.ui.theme' in sys.modules)\nfrom unittest import mock\n"
                              "def main():\n    from scriptorium.ui import theme\n    print(theme.BG)\n"
                              "import scriptorium.core.look as look\nchoose = look.choose\n"
                              "def then(*a):\n    choose(*a)\n    from scriptorium import app\n    app.main = main\n"
                              "look.choose = then\nstart.main()"], cwd=ROOT, capture_output=True, text=True, timeout=60,
                             env=os.environ | {"SCRIPTORIUM_DATA": self.dir.name})
        self.assertEqual(run.stdout.split(), ["False", "#FAF9F6"], run.stderr)

    def test_sizes_that_fit(self):
        self.assertEqual(look.sizes_that_fit(1.0, 1920, 1080), list(look.SIZES))
        self.assertEqual(look.sizes_that_fit(1.0, 1366, 768), [100, 110])
        self.assertEqual(look.sizes_that_fit(1.5, 2560, 1440), [100, 110, 125, 135, 150])
        self.assertEqual(look.sizes_that_fit(1.25, 1280, 720), [100])
        self.assertEqual(look.sizes_that_fit(1.0, 800, 600), [100], "the usual size is always there")

    def test_each_theme_keeps_its_own_colours(self):
        store = self.store()
        store.set_setting("level_colors", json.dumps(["#A1A1A1", "", "", "", ""]))
        store.set_setting("case_colors", json.dumps({"Gen": "#A2A2A2"}))
        store.set_setting("pos_colors", json.dumps({"VERB": "#A3A3A3"}))
        self.assertEqual((vocab.level_colors(store)[0], vocab.case_colors(store)["Gen"], vocab.pos_colors(store)["VERB"]),
                         ("#A1A1A1", "#A2A2A2", "#A3A3A3"))
        look.choose(True, 100)
        self.assertEqual((vocab.level_colors(store), vocab.my_case_colors(store), vocab.my_pos_colors(store)),
                         (vocab.LEVEL_COLORS, {}, {}))
        store.set_setting(look.setting("case_colors"), json.dumps({"Gen": "#222222"}))
        self.assertEqual(vocab.case_colors(store)["Gen"], "#222222")
        look.choose(False, 100)
        self.assertEqual(vocab.case_colors(store)["Gen"], "#A2A2A2")


class SettingsTest(ChoiceTest):
    def setUp(self):
        super().setUp()
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.addCleanup(self.root.destroy)
        self.did = []

    def page(self, **more):
        the_app = NS(store=self.store(), keeper=alone(), root=self.root, dir=self.dir.name, scale=1.0, sizes=[100, 110, 125], size=100,
                     newer=None, update_said="", hotkey=lambda hk: "Ctrl+Alt+N", shell=NS(has_icon=True),
                     changed=lambda: None, model_ok={"grc": True, "la": True}, import_job=None, setup=None, bindings={},
                     hotkeys_failed=[], vocab=NS(words_known=lambda lang: 0),
                     restart=lambda: self.did.append("restart"))
        vars(the_app).update(more)
        for name, value in (("starts_at_sign_in", lambda: False), ("another_copy", lambda: self.another)):
            patch = mock.patch.object(settings_page, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        page = settings_page.SettingsPage(NS(app=the_app, s=1.0, top=self.root, pages={}), self.root)
        page.frame.pack(fill="both", expand=True)
        return page

    another = ""

    def choose(self, box, name):
        box.set(name)
        box.event_generate("<<ComboboxSelected>>")
        self.root.update()

    def test_choosing(self):
        page = self.page()
        store = page.app.store
        self.assertEqual((page.theme.get(), page.size.get()), ("Dark", "100% (usual)"))
        self.assertEqual(page.size.cget("values"), ("100% (usual)", "110%", "125%"), "only those the screen has room for")
        shown = lambda: bool(page.again.winfo_manager())                                                # noqa: E731
        self.assertFalse(shown())
        self.choose(page.theme, "Light")
        self.assertEqual((store.setting("theme"), shown()), ("light", True))
        self.choose(page.theme, "Dark")
        self.assertEqual((store.setting("theme"), shown()), ("dark", False))
        self.choose(page.size, "125%")
        self.assertEqual((store.setting("text_size"), shown()), ("125", True))
        self.assertEqual(look.saved(self.dir.name), ("dark", 125))
        self.choose(page.size, "100% (usual)")
        for light in (True, False):
            with mock.patch.object(system, "prefers_light", lambda: light):
                self.choose(page.theme, list(page.themes.values())[2])
                self.assertEqual((store.setting("theme"), shown()), ("system", light))

    def test_restarting(self):
        page = self.page()
        page.restart()
        self.assertEqual(self.did, ["restart"])
        page.app.import_job = object()                      # something would be stopped: it asks
        with mock.patch.object(settings_page.messagebox, "askyesno", side_effect=[False, True]) as asked:
            page.restart()
            self.assertEqual((self.did, asked.call_count), (["restart"], 1))
            page.restart()
        self.assertEqual(self.did, ["restart"] * 2)

    def test_it_says_when_another_copy_starts_at_sign_in(self):
        page = self.page()
        self.assertFalse(page.other_copy.winfo_manager())
        self.another = r"C:\Somewhere\Scriptorium.exe"
        page.show_startup()
        self.assertTrue(page.other_copy.winfo_manager())
        self.assertIn(self.another, page.other_copy.cget("text"))


class RestartTest(unittest.TestCase):
    """Starting again: the new copy waits for the old one to go."""

    def test_waiting_for_the_other_copy(self):
        tries = iter([False, False, True])
        with mock.patch.object(app.system, "single_instance", lambda name: next(tries)), \
                mock.patch.object(app.time, "sleep", lambda s: None):
            self.assertTrue(app.only_copy(wait=5))
        with mock.patch.object(app.system, "single_instance", lambda name: False):
            self.assertFalse(app.only_copy(wait=0))

    def test_the_new_copy(self):
        with mock.patch.object(app.subprocess, "Popen") as started, \
                mock.patch.object(app, "launch_args", lambda: ["S.exe", "--tray"]):
            app.start_again()
        self.assertEqual(started.call_args.args[0], ["S.exe", app.AGAIN], "with its window open")
        self.assertIn("--tray", startup.launch_args())

    @unittest.skipUnless(sys.platform == "win32", "Windows' mutex")
    def test_a_copy_that_finds_another_doesnt_keep_its_place(self):
        name = f"ScriptoriumTest{os.getpid()}"
        hold = subprocess.Popen([sys.executable, "-c", "import sys\nfrom scriptorium.ui.platform import system\n"
                                 f"print(system.single_instance({name!r}), flush=True)\nsys.stdin.read()"], cwd=ROOT,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(hold.stdout.readline().strip(), "True")
            with mock.patch.object(system, "_mutex", None, create=True):
                self.assertFalse(system.single_instance(name))
                hold.communicate("", timeout=20)
                self.assertTrue(system.single_instance(name))
        finally:
            hold.kill()
            hold.stdout.close()


if __name__ == "__main__":
    unittest.main()
