"""error.log (core/log.py) doesn't grow for ever.

Run with:  python -m unittest tests.test_log -v
"""
import os
import re
import tempfile
import unittest
from unittest import mock

from scriptorium.core import log


class LogTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "error.log")

    def read(self) -> str:
        with open(self.path, encoding="utf-8") as f:
            return f.read()

    def test_with_the_time(self):
        log.add(self.path, "ῥ’ went wrong\n\n")
        self.assertRegex(self.read(), r"^\n\[\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\]\nῥ’ went wrong\n$")

    def test_the_older_half_goes(self):
        with mock.patch.object(log, "MOST", 20_000), mock.patch.object(log, "KEPT", 10_000):
            for n in range(1000):
                log.add(self.path, f"error {n}\nκαί [more] of it")
                self.assertLess(os.path.getsize(self.path), 20_100)
        its = self.read()
        numbers = [int(n) for n in re.findall(r"error (\d+)", its)]
        self.assertEqual(numbers, list(range(numbers[0], 1000)), "the newest, with none missing")
        self.assertRegex(its, r"^\n\[\d{4}-", "each of them whole")
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ["error.log"])


if __name__ == "__main__":
    unittest.main()
