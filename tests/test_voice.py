"""Making the script a voice is recorded from, and cutting the recordings up (maintenance/voice_script.py, voice_cut.py),
with a made-up library and made-up recordings in temporary folders.

Run with:  python -m unittest tests.test_voice -v
"""
import contextlib
import io
import json
import os
import struct
import tempfile
import unittest
from array import array
from dataclasses import asdict
from pathlib import Path
from unittest import mock

from maintenance import voice_cut, voice_script
from maintenance.voice_script import PER_BEAT, Line
from scriptorium.texts import schema
from scriptorium.texts.dictionaries import Dictionaries
from tests.test_speech import ipa_key

PLATO, HERODOTUS = "urn:cts:greekLit:tlg0059.tlg002.perseus-grc2", "urn:cts:greekLit:tlg0016.tlg001.perseus-grc2"
GOOD = "ἡ δὲ νίκη οὐ φαίνεται, ὦ φίλε."
QUESTION = "τί οὖν λέγεις περὶ τοῦ λόγου τούτου;"
LEFT_OUT = {
    "a vowel nobody knows": "ὁ δὲ κορυδὸς οὐ φαίνεται, ὦ φίλε.",
    "a length that only the parse gives": "ὁ δὲ φυγὰς οὐκ ἔχει τὸν λόγον.",
    "many names": "τὸν δὲ Σωκράτη καὶ Κρίτωνα οὐκ ἔχομεν.",
    "somebody quoted": "ἡ δὲ νίκη “οὐ φαίνεται,” ὦ φίλε.",
    "too short": "οὐκ ἔχομεν.",
    "too long": "τὸν λόγον ἔχομεν, " * 5 + "ὦ φίλε.",
    "a space before its stop": "ἡ δὲ νίκη οὐ φαίνεται ὦ φίλε ·",
    "said before": GOOD,
}

RATE = 22050
VOICE, ROOM = 8000, 12          # how far the made-up sound goes to each side, in 16 bits
LINES = [Line(n, 1, "", f"line {n}", [], ipa, beats) for n, (ipa, beats) in enumerate(
    [("a", 10), ("a | e", 24), ("a", 12), ("a", 25), ("a | e", 16), ("a", 28), ("a", 14)], 1)]


def sound(seconds: float, loud: int = VOICE) -> array:
    """A buzz so many seconds long."""
    return array("h", [loud, -loud]) * round(seconds * RATE / 2)


def said(line: Line) -> list[array]:
    """A line as a reader would say it, with a rest where the script has one, and a silence after it."""
    parts = line.ipa.count("|") + 1
    long = (line.beats - 2 * (parts - 1)) * PER_BEAT / parts
    out = [sound(long)]
    for _ in range(parts - 1):
        out += [sound(0.4, ROOM), sound(long)]
    return [*out, sound(1.6, ROOM)]


def wav(samples: bytes, code: int = 1, bits: int = 16, channels: int = 1, rate: int = RATE) -> bytes:
    """A WAV file as bytes, with another piece before its sound as Ableton's have."""
    kind = struct.pack("<HHIIHH", code, channels, rate, rate * channels * bits // 8, channels * bits // 8, bits)
    if code == 0xFFFE:
        kind += struct.pack("<HHIH", 22, bits, 4, 1) + bytes(14)
    pieces = b"".join(name + struct.pack("<I", len(x)) + x + bytes(len(x) % 2)
                      for name, x in ((b"JUNK", b"odd"), (b"fmt ", kind), (b"data", samples)))
    return b"RIFF" + struct.pack("<I", len(pieces) + 4) + b"WAVE" + pieces


class ScriptTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = tmp.name
        db = schema.connect(os.path.join(self.folder, "library.db"), 1)
        schema.prepare(db)
        db.execute("INSERT INTO lemmas VALUES (1, 'φυγή', 'φυγη', 'NOUN')")
        db.execute("INSERT INTO morphs VALUES (1, 'NOUN', 'Case=Acc|Gender=Fem|Number=Plur')")
        for urn, author in ((PLATO, "Plato"), (HERODOTUS, "Herodotus")):
            db.execute("INSERT INTO works (urn, author, title) VALUES (?, ?, 'A work')", (urn, author))
        exile = LEFT_OUT["a length that only the parse gives"]
        texts = [(PLATO, f"{GOOD} {QUESTION}"), *((PLATO, t) for t in LEFT_OUT.values()),
                 (HERODOTUS, "τὸν δὲ λόγον οὐκ ἔχομεν, ὦ φίλε.")]
        db.executemany("INSERT INTO passages (urn, seq, cite, kind, text, toks) VALUES (?, ?, '17a', 'p', ?, ?)",
                       [(urn, k, t, json.dumps([[5, 10, 1, 1]] if t == exile else []))
                        for k, (urn, t) in enumerate(texts)])
        db.commit()
        db.close()

    def found(self):
        return voice_script.candidates(os.path.join(self.folder, "library.db"),
                                       Dictionaries(os.path.join(self.folder, "lexicon.db")))

    def test_only_sentences_that_teach_nothing_wrong(self):
        lines = [l for l, _ in self.found()]
        self.assertEqual([l.text for l in lines], [GOOD, QUESTION])
        self.assertEqual([lines[0].text[k] for k in lines[0].long], ["ί"])
        self.assertEqual(lines[0].ipa, ipa_key("hɛː dè nǐː.kɛː uː pʰǎi̯.ne.tai̯ | ɔ̂ː pʰí.le"))
        self.assertEqual(lines[0].cite, "Plato, A work 17a")

    def test_every_sound_before_more_of_the_same(self):
        found = [(Line(0, 0, "", t, [], "", 10), has) for t, has in
                 [("ab", {"a", "b"}), ("ab again", {"a", "b"}), ("cd", {"c", "d"}), ("ef;", {"e", "f"})]]
        self.assertEqual({l.text for l in voice_script.choose(found, 3)}, {"ab", "cd", "ef;"})

    def test_short_and_long_by_turns(self):
        found = [(Line(0, 0, "", f"{beats}", [], "", beats), {str(beats)}) for beats in range(10, 40)]
        lines = voice_script.choose(found, 30)
        self.assertEqual([l.number for l in lines], list(range(1, 31)))
        self.assertEqual([l.part for l in lines], [1] * voice_script.PART + [2] * (30 - voice_script.PART))
        own = [l.beats for l in lines if l.part == 1]
        self.assertTrue(all((a < b) == (k % 2 == 0) for k, (a, b) in enumerate(zip(own, own[1:]))), own)

    def test_the_command(self):
        out = Path(self.folder, "voice")
        with mock.patch.object(voice_script, "OUT", out), mock.patch.dict(os.environ, SCRIPTORIUM_DATA=self.folder):
            for args, returns in (([], 0), ([], 1), (["--again"], 0)):      # the second must not lose the first
                with mock.patch("sys.argv", ["voice_script", *args]), contextlib.redirect_stdout(io.StringIO()) as said_:
                    self.assertEqual(voice_script.main(), returns, said_.getvalue())
        self.assertEqual({l["text"] for l in json.loads((out / "script.json").read_text(encoding="utf-8"))},
                         {GOOD, QUESTION})
        page = (out / "script.html").read_text(encoding="utf-8")
        self.assertIn("ἡ δὲ ν<b>ί</b>κη", page)
        self.assertNotRegex(page, r"\{(parts|count|minutes|name|style)\}")


class ReadTest(unittest.TestCase):
    def read(self, data: bytes) -> tuple[int, list[int]]:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "a.wav")
            path.write_bytes(data)
            rate, samples = voice_cut.read_wav(path)
        return rate, list(samples)

    def test_every_kind_of_file(self):
        half = 2 ** 30
        b24 = b"".join((x * 2 ** 22).to_bytes(3, "little", signed=True) for x in (0, 1, -1))
        for what, data in {
            "16 bits": wav(struct.pack("<3h", 0, 2 ** 14, -2 ** 14)),
            "24 bits": wav(b24, bits=24),
            "24 bits, the long way": wav(b24, 0xFFFE, 24),
            "32 bits": wav(struct.pack("<3i", 0, half, -half), bits=32),
            "floats": wav(struct.pack("<3f", 0, .5, -.5), 3, 32),
            "stereo": wav(struct.pack("<6h", *[x for x in (0, 2 ** 14, -2 ** 14) for _ in "lr"]), channels=2),
            "a microphone on the left": wav(struct.pack("<6h", 0, 0, 2 ** 14, 0, -2 ** 14, 0), channels=2),
        }.items():
            with self.subTest(what):
                self.assertEqual(self.read(data), (RATE, [0, half, -half]))
        self.assertEqual(self.read(wav(struct.pack("<2f", 1.5, -1.5), 3, 32))[1], [2 ** 31 - 1, -2 ** 31])

    def test_what_it_cant_read(self):
        for data in (b"OggS" + bytes(40), wav(b""), wav(bytes(8), 3, 64), wav(bytes(8), 2, 16)):
            with self.assertRaises(ValueError):
                self.read(data)


class CutTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        (self.out / "recordings").mkdir()
        (self.out / "script.json").write_text(json.dumps([asdict(l) for l in LINES]), encoding="utf-8")

    def cut(self, lines: dict[int, list[array]], name: str = "part1.wav") -> voice_cut.Part:
        """What's made of a recording of these lines: {number: its sounds}."""
        sounds = [sound(1, ROOM), *(s for own in lines.values() for s in own)]
        (self.out / "recordings" / name).write_bytes(wav(b"".join(s.tobytes() for s in sounds)))
        return voice_cut.cut(self.out)[0]

    def test_every_line_by_itself(self):
        part = self.cut({l.number: said(l) for l in LINES}, "Part 01.wav")
        self.assertEqual([t.line.number for t in part.takes], [1, 2, 3, 4, 5, 6, 7])
        self.assertEqual((part.missing, part.notes, [t.notes for t in part.takes]), ([], [], [[]] * 7))
        self.assertEqual((self.out / "metadata.csv").read_text(encoding="utf-8").split("\n")[:2],
                         ["001.wav|a", "002.wav|a | e"])
        rate, samples = voice_cut.read_wav(self.out / "clips" / "001.wav")
        self.assertEqual(rate, RATE)
        self.assertAlmostEqual(len(samples) / RATE, 10 * PER_BEAT + 2 * voice_cut.EDGE, delta=0.03)
        page = (self.out / "check.html").read_text(encoding="utf-8")
        self.assertEqual(page.count("<audio"), 7)
        self.assertIn("7 lines found, 0 with something to look at", page)

    def test_a_line_left_out(self):
        for gone in (1, 4, 5, 7):
            with self.subTest(gone):
                part = self.cut({l.number: said(l) for l in LINES if l.number != gone})
                self.assertEqual([l.number for l in part.missing], [gone])
                self.assertFalse((self.out / "clips" / f"00{gone}.wav").exists())
                self.assertIn("in the recording.</p>", (self.out / "check.html").read_text(encoding="utf-8"))

    def test_breaths_and_coughs_are_no_part_of_a_line(self):
        plain = self.cut({l.number: said(l) for l in LINES}).takes
        for what, before in {"a breath": [sound(.35, 400), sound(.2, ROOM)],
                             "a cough": [sound(.25), sound(.7, ROOM)]}.items():
            with self.subTest(what):
                part = self.cut({l.number: (before if l.number in (2, 5) else []) + said(l) for l in LINES})
                self.assertEqual((part.missing, part.notes, [t.notes for t in part.takes]), ([], [], [[]] * 7))
                for a, b in zip(plain, part.takes):
                    self.assertAlmostEqual(a.end - a.start, b.end - b.start, delta=0.03)
                # nor is the breath in the clip, though it's nearer than the silence that's left round a line
                self.assertGreaterEqual(part.takes[1].start - part.takes[1].room[0], 0.18)

    def test_a_take_too_many(self):
        for twice in (3, 5):            # (5 has a pause in it)
            with self.subTest(twice):
                part = self.cut({l.number: said(l) * (2 if l.number == twice else 1) for l in LINES})
                self.assertEqual((len(part.takes), part.missing, len(part.notes)), (7, [], 1))
                self.assertIn("isn't one of the lines: a take too many?", part.notes[0])

    def test_what_can_be_wrong_with_a_line(self):
        long = LINES[5].beats * PER_BEAT
        for note, sounds in {
            "It's clipped": [sound(long, 32767), sound(1.6, ROOM)],
            "dB quieter than the others": [sound(long, 3000), sound(1.6, ROOM)],
            "It's very quiet": [sound(long, 900), sound(1.6, ROOM)],
            "It has a pause where the script has none": [sound(long / 2), sound(.5, ROOM), sound(long / 2),
                                                         sound(1.6, ROOM)],
            "There's a pause of 1.2 seconds in it": [sound(long / 2), sound(1.2, ROOM), sound(long / 2),
                                                     sound(1.6, ROOM)],
            "Its start is cut off": [sound(.5, 0), *said(LINES[5])],
            "Its end is cut off": [sound(long), sound(.5, 0), sound(1.2, ROOM)],
            "It's slower than the others": [sound(long * 1.4), sound(1.6, ROOM)],
        }.items():
            with self.subTest(note):
                part = self.cut({l.number: sounds if l.number == 6 else said(l) for l in LINES})
                self.assertEqual([t.line.number for t in part.takes if t.notes], [6])
                self.assertIn(note, " ".join(part.takes[5].notes))
        self.assertNotIn("006.wav", (self.out / "metadata.csv").read_text(encoding="utf-8"))    # maybe another line

    def test_a_loud_room(self):
        hum = {l.number: [sound(len(s) / RATE, 700) if max(s) == ROOM else s for s in said(l)] for l in LINES}
        self.assertIn("The room is loud: only 21 dB", self.cut(hum).notes[0])

    def test_files_that_are_no_part(self):
        (self.out / "recordings" / "take two.wav").write_bytes(wav(sound(1).tobytes()))
        (self.out / "recordings" / "part1.wav").write_bytes(b"nothing")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(voice_cut.cut(self.out), [])
        self.assertIn("take two.wav isn't the name of a part", out.getvalue())
        self.assertIn("part1.wav can't be read: it isn't a WAV file", out.getvalue())

    def test_silence(self):
        for loud in (0, ROOM):
            part = self.cut({1: [sound(3, loud)]})
            self.assertEqual((part.takes, len(part.missing)), ([], 7))


if __name__ == "__main__":
    unittest.main()
