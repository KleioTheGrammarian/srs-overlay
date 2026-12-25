"""What's downloaded, and from which version of its source (scriptorium/upstream.py, importing/download.py). Nothing here goes
on the internet.

Run with:  python -m unittest tests.test_downloads -v
"""
import hashlib
import io
import os
import re
import tempfile
import unittest
import urllib.error
from unittest import mock

from maintenance import newer_sources
from scriptorium import upstream
from scriptorium.grammar import books
from scriptorium.importing import download, lemmatizers, sources
from scriptorium.lang import lemmafix
from scriptorium.tools import build_latin, build_lexicon

COMMIT = re.compile(r"/[0-9a-f]{40}(/|$)")


class VersionsTest(unittest.TestCase):
    def test_a_dictionary_is_of_the_version_that_was_tried(self):
        """None comes from a branch, whose files can change from one day to the next."""
        every = [build_lexicon.LSJ_BASE, build_lexicon.ML_BASE, build_lexicon.SHORT_URL, lemmafix.MORPHEUS_URL,
                 lemmatizers.ODYCY_TABLE, *(b["url"] for b in books.SOURCES.values()), *build_latin.SOURCES.values()]
        moving = [u for u in every if not COMMIT.search(u)]
        self.assertEqual(moving, ["https://dcc.dickinson.edu/latin-core-list1"], "(a web page, which has no versions)")
        self.assertIn("/1.0.0/", build_latin.LOOKUPS_PYPI)

    def test_every_collection_of_texts_has_one_too(self):
        for base in sources.SOURCES.values():
            self.assertRegex(upstream.as_tried(base + "/tlg1/tlg1/x.xml") or "", COMMIT)
        self.assertIsNone(upstream.as_tried("https://example.org/master/x.xml"))

    def test_new_numbers(self):
        with open(upstream.__file__, encoding="utf-8") as f:
            source = f.read()
        was = upstream.COMMITS["PerseusDL/lexica"]
        self.assertEqual(newer_sources.put(source, {was: "a" * 40}).count("a" * 40), 1)
        for wrong in ({was: "../x"}, {"b" * 40: "a" * 40}):
            with self.assertRaises(ValueError):
                newer_sources.put(source, wrong)


class FetchTest(unittest.TestCase):
    """download.py, with a web of its own: {address: what's there, or the number of an error}."""

    def setUp(self):
        self.web, self.asked = {}, []
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "in", "file.xml")
        for p in (mock.patch.object(download.urllib.request, "urlopen", self.open), mock.patch.object(download, "log")):
            p.start()
            self.addCleanup(p.stop)

    def open(self, req, timeout=None):
        self.asked.append(req.full_url)
        its = self.web.get(req.full_url, 404)
        if isinstance(its, int):
            raise urllib.error.HTTPError(req.full_url, its, "", {}, io.BytesIO())
        return io.BytesIO(its)

    def test_a_text_that_was_renamed(self):
        """It's taken as it is now if it's there, and as it was if it has gone."""
        now = sources.SOURCES["greekLit"] + "/tlg0012/tlg001/tlg0012.tlg001.perseus-grc2.xml"
        before = upstream.as_tried(now)
        self.web = {now: b"new", before: b"old"}
        self.assertEqual((download.fetch(now), self.asked), (b"new", [now]))
        del self.web[now]
        self.assertEqual((download.fetch(now), download.fetch(now, 2)), (b"old", b"ol"))
        self.web[now] = 500
        with self.assertRaises(urllib.error.HTTPError):
            download.fetch(now)
        self.web = {}
        with self.assertRaises(urllib.error.HTTPError) as e:
            download.fetch(now)
        self.assertEqual((e.exception.code, self.asked[-2:]), (404, [now, before]), "asked for twice, and no more")

    def test_what_isnt_what_it_should_be_isnt_kept(self):
        self.web = {"https://x.test/a": b"right"}
        with self.assertRaises(ValueError):
            download.fetch_to("https://x.test/a", self.path, sha256=hashlib.sha256(b"wrong").hexdigest())
        self.assertFalse(os.path.exists(self.path) or os.path.exists(self.path + ".part"))
        download.fetch_to("https://x.test/a", self.path, sha256=hashlib.sha256(b"right").hexdigest())
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), b"right")


if __name__ == "__main__":
    unittest.main()
