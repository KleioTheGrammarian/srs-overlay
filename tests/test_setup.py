"""Setting up a language (jobs/setup.py): what it finds to do, and doing it step by step, with pretend tools.
Nothing is downloaded, and no window opens.

Run with:  python -m unittest tests.test_setup -v
"""
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium import toolrun
from scriptorium.jobs import models, setup, tools
from scriptorium.jobs.setup import Setup, needs_setup, wanted

DICTS, TEXTS, ODYCY = ("dicts", "grc"), ("texts", "grc"), ("odycy", "grc")


class App:
    """What setting up uses of the app."""

    def __init__(self, folder: str):
        self.dir, self.built, self.urns, self.settings, self.said = folder, set(), [], {}, []
        self.setup = self.import_job = self.manager = None
        self.model_ok: dict[str, bool] = {}
        self.later = []
        self.root = NS(after=lambda ms, fn: self.later.append(fn))
        self.store = NS(set_setting=self.settings.__setitem__)
        self.library = NS(works=lambda: [{"urn": u} for u in self.urns], reload=lambda: None)
        self.lexicon = NS(available_for=self.built.__contains__, reload=lambda lang: None)
        self.shell = NS(balloon=lambda title, text: self.said.append((title, text)))

    def changed(self):
        pass


class SetupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = App(tmp.name)
        self.jobs = []                                      # what was started: (tool or arguments, on_line, on_done)
        self.installed = set()

        def job(app, what, *args):
            on_line, on_done = args[-2:]
            self.jobs.append((what, on_line, on_done))
            return NS(stop=lambda: on_done(1))
        for p in (mock.patch.object(setup, "ToolJob", job), mock.patch.object(setup, "ImportJob", job),
                  mock.patch.object(setup, "model_installed", self.installed.__contains__)):
            p.start()
            self.addCleanup(p.stop)

    def test_what_there_is_to_do(self):
        self.assertEqual(needs_setup(self.app, "grc"), [DICTS, TEXTS])
        self.app.built.add("grc")
        self.app.urns.append("urn:cts:latinLit:phi0690.phi003")
        self.assertEqual(needs_setup(self.app, "grc"), [TEXTS])
        self.assertEqual(needs_setup(self.app, "la"), [("dicts", "la")])
        self.assertTrue(wanted(self.app, ODYCY))
        self.installed.add("grc")
        self.assertFalse(wanted(self.app, ODYCY))

    def test_one_step_after_another(self):
        downloads = os.path.join(self.app.dir, "sources", "lsj")
        os.makedirs(downloads)
        s = Setup(self.app, [DICTS, ODYCY, TEXTS])
        self.assertEqual(self.app.settings["setup_pending"], "dicts:grc,odycy:grc,texts:grc")
        self.assertIs(self.app.setup, s)

        tool, on_line, on_done = self.jobs.pop()
        self.assertEqual(tool, "build_lexicon.py")
        on_line("Downloading LSJ 1 of 27…")
        on_line("")
        first = s.fraction()
        self.assertTrue(0 < first < 0.1)
        on_line("Building LSJ…")
        self.assertGreater(s.fraction(), first)
        self.assertEqual(s.line, "Building LSJ…")
        self.app.built.add("grc")
        on_done(0)
        self.assertFalse(os.path.exists(downloads), "what it downloaded isn't needed any more")
        self.assertEqual((s.state[DICTS], self.app.settings["setup_pending"]), ("done", "odycy:grc,texts:grc"))

        tool, on_line, on_done = self.jobs.pop()
        self.assertEqual(tool, "install_odycy.py")
        on_line("Downloading the OdyCy model")
        self.assertAlmostEqual(s.progress[ODYCY], 0.35)
        self.installed.add("grc")
        on_done(0)
        self.assertEqual(self.app.model_ok, {"grc": True})

        args, on_line, on_done = self.jobs.pop()
        self.assertEqual(args, ["--starter"])
        on_line("[6/10] Fetching urn…")
        self.assertAlmostEqual(s.progress[TEXTS], 0.5)
        self.app.urns.append("urn:cts:greekLit:tlg0059.tlg002")
        on_done(0)
        self.assertTrue(s.ok and s.finished)
        self.assertEqual((s.fraction(), self.app.settings["setup_pending"], self.app.setup), (1.0, "", None))

    def test_without_the_dictionaries_the_texts_wait(self):
        s = Setup(self.app, [DICTS, TEXTS])
        _, on_line, on_done = self.jobs.pop()
        on_line("  urlopen error [Errno 11001] getaddrinfo failed")
        on_line("Traceback, and so on")
        on_done(1)
        self.assertEqual((s.state, self.jobs), ({DICTS: "failed", TEXTS: "stopped"}, []))
        self.assertIn("check the internet connection", s.error)

    def test_a_model_that_fails_stops_nothing(self):
        s = Setup(self.app, [ODYCY, TEXTS])
        _, on_line, on_done = self.jobs.pop()
        on_line("Error: no room on the disk")
        on_done(1)
        self.assertEqual(s.state, {ODYCY: "failed", TEXTS: "running"})
        self.assertIn("OdyCy couldn't be installed. Error: no room on the disk", s.error)
        self.assertEqual(self.app.model_ok, {})

    def test_stopping(self):
        s = Setup(self.app, [DICTS, TEXTS])
        s.stop()
        self.assertEqual(s.state, {DICTS: "stopped", TEXTS: "stopped"})
        self.assertTrue(s.finished and not s.ok)

    def test_more_to_do_and_waiting_for_an_import(self):
        s = Setup(self.app, [DICTS])
        s.add([DICTS, TEXTS])
        self.assertEqual(s.steps, [DICTS, TEXTS])
        self.app.built.add("grc")
        self.app.import_job = object()                      # you've started an import meanwhile
        self.jobs.pop()[2](0)
        self.assertEqual((s.state[TEXTS], len(self.jobs)), ("waiting", 0))
        self.app.import_job = None
        self.app.later.pop()()
        self.assertEqual(s.state[TEXTS], "running")


class JobTest(unittest.TestCase):
    """How the tools are run."""

    def command(self, **ok) -> tuple[list[str], str | None]:
        """What an ImportJob runs, given which models load: (arguments, the Python it's in)"""
        app = NS(model_ok=ok)
        with mock.patch.object(tools.ToolJob, "__init__", autospec=True, return_value=None) as start, \
                mock.patch.object(tools, "nlp_python", lambda lang="grc": f"python for {lang}"):
            tools.ImportJob(app, ["--starter"], None, None)
        _, _, script, args, _, _, python = start.call_args.args
        self.assertEqual((script, args[-1]), ("build_library.py", "--starter"))
        return args[:-1], python

    def test_an_import_runs_where_its_models_are(self):
        self.assertEqual(self.command(grc=True, la=True),
                         (["--engine", "odycy", "--latincy", "python for la"], "python for grc"))
        self.assertEqual(self.command(grc=False, la=False), (["--engine", "lookup"], None))
        self.assertEqual(self.command(), (["--engine", "lookup", "--latincy", "python for la"], None))

    def test_the_command(self):
        cmd = toolrun.tool_command("build_library.py", ["--starter"])
        self.assertEqual(cmd[-3:], ["--tool", "build_library.py", "--starter"])
        self.assertTrue(os.path.isfile(cmd[2]), cmd[2])
        with mock.patch.object(toolrun.paths, "FROZEN", True):
            self.assertEqual(toolrun.tool_command("build_library.py", []), [sys.executable, "--tool", "build_library.py"])

    def test_a_model_is_only_looked_for_once(self):
        app, got = NS(model_ok={}, root=None), []
        with mock.patch.object(models, "nlp_python", lambda lang="grc": None):
            models.check_model(app, "la", got.append)
        with mock.patch.object(models, "nlp_python", side_effect=AssertionError):
            models.check_model(app, "la", got.append)
        self.assertEqual((got, app.model_ok), ([False, False], {"la": False}))


if __name__ == "__main__":
    unittest.main()
