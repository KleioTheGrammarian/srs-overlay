"""The Linux build's check that every library in the program comes with its license (packaging/build_linux.py). On GitHub the
build stops if one doesn't. dpkg, which says what package a file of Ubuntu's is from, is played by a table.

Run with:  python -m unittest tests.test_build_linux -v
"""
import os
import sys
import tempfile
import unittest
from importlib import metadata
from types import SimpleNamespace as NS
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "packaging"))
try:
    import build_linux
finally:
    sys.path.remove(os.path.join(ROOT, "packaging"))

LUA = "lua54.cpython-314-x86_64-linux-gnu.so"
PACKAGED = {LUA, "_imaging.cpython-314-x86_64-linux-gnu.so", "libjpeg-8296d2fa.so.62.4.0"}


class LicensesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app, self.python, self.out = (os.path.join(tmp.name, n) for n in ("app", "python", "licenses"))
        for where in ("libtk8.6.so", "libpython3.14.so.1.0", f"lupa/{LUA}", "PIL/_imaging.cpython-314-x86_64-linux-gnu.so",
                      "pillow.libs/libjpeg-8296d2fa.so.62.4.0", "lib-dynload/_ssl.cpython-314-x86_64-linux-gnu.so", "a.txt"):
            self.put(self.app, "_internal/" + where)
        for where in ("lib/libpython3.14.so.1.0", "lib/python3.14/lib-dynload/_ssl.cpython-314-x86_64-linux-gnu.so"):
            self.put(self.python, where)
        self.copyright = self.put(tmp.name, "doc/libtk8.6/copyright")
        self.owned = {"libtk8.6.so": "libtk8.6:amd64: /usr/lib/x86_64-linux-gnu/libtk8.6.so\n"}
        real_join = os.path.join

        def join(first, *more):                     # /usr/share/doc is the temporary folder's
            return real_join(tmp.name, "doc", *more) if first == "/usr/share/doc" else real_join(first, *more)
        for p in (mock.patch.object(build_linux.shutil, "which", lambda name: "/usr/bin/" + name),
                  mock.patch.object(build_linux.subprocess, "run", lambda cmd, **_: NS(stdout=self.owned.get(cmd[-1], ""))),
                  mock.patch.object(build_linux.os.path, "join", join)):
            p.start()
            self.addCleanup(p.stop)

    @staticmethod
    def put(folder: str, where: str) -> str:
        path = os.path.join(folder, *where.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(where)
        return path

    def missing(self, packaged: set[str]) -> list[str]:
        return build_linux.system_licenses(self.app, self.python, packaged, self.out)

    def test_all_of_them_have_theirs(self):
        """Python's own, those of the packages, and Ubuntu's, whose copyright file is copied."""
        self.assertEqual(self.missing(PACKAGED), [])
        self.assertEqual(os.listdir(self.out), ["libtk8.6.txt"])

    def test_one_that_nobody_vouches_for(self):
        """Whatever it's called: lua54….so stopped the build of 2.0.0, as only names like Pillow's were known."""
        self.put(self.app, "_internal/_strange.so")
        self.assertEqual(self.missing(PACKAGED), ["_strange.so"])
        self.assertEqual(self.missing(PACKAGED - {LUA}), ["_strange.so", LUA])


class PackagesTest(unittest.TestCase):
    def test_what_a_package_brought(self):
        """Asked of the Python that has them: here this one, and whichever package has libraries by Linux's name."""
        its = build_linux.packages_libraries([], sys.executable)
        self.assertEqual(its, set())
        with self.assertRaises(build_linux.subprocess.CalledProcessError):
            build_linux.packages_libraries(["there-is-no-such-package"], sys.executable)
        for d in metadata.distributions():
            files = {os.path.basename(str(f)) for f in d.files or ()}
            self.assertEqual(build_linux.packages_libraries([d.metadata["Name"]], sys.executable), {n for n in files if ".so" in n})
            break

    def test_every_package_with_a_license_is_asked(self):
        with open(os.path.join(ROOT, "packaging", "build_linux.py"), encoding="utf-8") as f:
            self.assertIn("packages_libraries(list(licensed))", f.read())


if __name__ == "__main__":
    unittest.main()
