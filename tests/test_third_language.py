"""That a third language would be treated as neither Greek nor Latin: tests/third_language.py makes one up and adds it to
every table, which can't be undone, so it's run in a Python of its own.

Run with:  python -m unittest tests.test_third_language -v

Small windows open while it runs, nearly see-through."""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ThirdLanguageTest(unittest.TestCase):
    def test_a_made_up_language(self):
        with tempfile.TemporaryDirectory() as empty:            # nothing of yours can be read or written
            env = {**os.environ, "SCRIPTORIUM_DATA": empty, "APPDATA": empty, "LOCALAPPDATA": empty,
                   "PYTHONIOENCODING": "utf-8"}
            r = subprocess.run([sys.executable, "-W", "ignore::ResourceWarning", "-m", "unittest", "tests.third_language"],
                               cwd=ROOT, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stderr, r"Ran [1-9]\d+ tests")


if __name__ == "__main__":
    unittest.main()
