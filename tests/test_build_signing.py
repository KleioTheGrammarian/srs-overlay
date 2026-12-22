"""Signing the Windows installer (packaging/build.py): which command, and that a build with a certificate set up never
goes on without it. Nothing is signed here, and no certificate is needed."""
import importlib.util
import os
import pathlib
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_windows", ROOT / "packaging" / "build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
NAMES = ("SCRIPTORIUM_SIGN_METADATA", "SCRIPTORIUM_SIGN_ID", "SCRIPTORIUM_SIGN_DLIB")
THUMBPRINT = "0123456789abcdef0123456789ABCDEF01234567"


class SigningTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        for where in (mock.patch.object(build, "KITS", os.path.join(self.dir, "kits")),
                      mock.patch.object(build, "AZURE_TOOLS", os.path.join(self.dir, "Microsoft*SigningClientTools")),
                      mock.patch.dict(os.environ, {"PATH": self.dir})):
            where.start()
            self.addCleanup(where.stop)
        for name in NAMES:
            os.environ.pop(name, None)

    def file(self, *parts: str) -> str:
        path = os.path.join(self.dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w").close()
        return path

    def tool(self, version="10.0.26100.0") -> str:
        return self.file("kits", version, "x64", "signtool.exe")

    def test_unsigned_without_a_certificate(self):
        self.assertIsNone(build.signing())
        self.assertEqual(build.inno_signing(None), [])

    def test_a_certificate_windows_has(self):
        tool = self.tool()
        os.environ["SCRIPTORIUM_SIGN_ID"] = "\u200e" + " ".join(THUMBPRINT[i:i + 2] for i in range(0, 40, 2))
        self.assertEqual(build.signing(), [tool, "sign", "/fd", "SHA256", "/tr", build.OTHER_TIME, "/td", "SHA256",
                                           "/sha1", THUMBPRINT])

    def test_an_azure_account(self):
        tool, metadata = self.tool(), self.file("my metadata.json")
        dll = self.file("MicrosoftArtifactSigningClientTools", "bin", build.AZURE_DLL)
        os.environ["SCRIPTORIUM_SIGN_METADATA"] = metadata
        self.assertEqual(build.signing(), [tool, "sign", "/fd", "SHA256", "/tr", build.AZURE_TIME, "/td", "SHA256",
                                           "/dlib", dll, "/dmdf", metadata])
        os.environ["SCRIPTORIUM_SIGN_DLIB"] = other = self.file("elsewhere", build.AZURE_DLL)
        self.assertIn(other, build.signing())

    def test_what_is_missing_stops_the_build(self):
        os.environ["SCRIPTORIUM_SIGN_ID"] = THUMBPRINT
        with self.assertRaisesRegex(SystemExit, "Windows SDK"):
            build.signing()
        self.tool()
        os.environ["SCRIPTORIUM_SIGN_ID"] = "Scriptorium"
        with self.assertRaisesRegex(SystemExit, "thumbprint"):
            build.signing()
        os.environ["SCRIPTORIUM_SIGN_METADATA"] = os.path.join(self.dir, "none.json")
        with self.assertRaisesRegex(SystemExit, "isn't there"):
            build.signing()
        os.environ["SCRIPTORIUM_SIGN_METADATA"] = self.file("metadata.json")
        with self.assertRaisesRegex(SystemExit, "Client Tools"):
            build.signing()

    def test_the_newest_signtool(self):
        self.tool("10.0.9600.0")
        newest = self.tool("10.0.26100.0")
        self.tool("10.0.19041.0")
        self.file("kits", "10.0.30000.0", "arm64", "signtool.exe")
        self.assertEqual(build.signtool(), newest)

    def test_what_inno_setup_is_told(self):
        self.assertEqual(build.inno_signing(["C:\\a b\\signtool.exe", "sign", "/dmdf", "C:\\$x\\m.json"]),
                         ["/DSign", "/Ssign=$qC:\\a b\\signtool.exe$q sign /dmdf C:\\$$x\\m.json $f"])
        script = (ROOT / "packaging" / "scriptorium.iss").read_text(encoding="utf-8")
        self.assertRegex(script, r"#ifdef Sign\n(;.*\n)*SignTool=sign\n#endif")


if __name__ == "__main__":
    unittest.main()
