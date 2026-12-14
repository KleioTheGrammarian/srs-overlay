"""Cut the recordings of a voice's script into its lines, and check each one.

    python -m maintenance.voice_cut
    start voice/check.html

voice/recordings has a file for each part of the script that has been read: part1.wav, part2.wav and so on
(voice_script.py makes the script, docs/voice.md says how to record it). This writes

    voice/clips/001.wav …   every line by itself
    voice/metadata.csv      what's said in each, for training the voice
    voice/check.html        every line with its recording beside it, and what may be wrong with it

Nothing is understood here, only heard: a sound is matched to a line by how long the line should take and by the
silences round it. The script's short and long lines come by turns, so a line left out shows; a wrong word doesn't.
It can be run again as often as you like, after a new export or with more parts.
"""
from __future__ import annotations

import html
import json
import math
import re
import struct
import sys
import wave
from array import array
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median
from typing import NamedTuple

from maintenance.voice_script import OUT, PER_BEAT, STYLE, Line, marked

BLOCKS = 100            # a second, that loudness is measured in
FULL = 2 ** 31          # full scale: every recording is read as 32-bit samples
SILENT = -120.0         # dB, for nothing at all
BREAK = 0.25            # seconds of quiet that end a sound (a doubled consonant can have 0.2)
BLIP = 0.04             # shorter sounds than this are clicks
BREATH = 0.8            # seconds that a breath can be, and
UNDER = 15              # dB that it's under the voice at least
GASP = 0.14             # seconds of quiet that part it from the line at least
MOST = 12               # sounds that one line can be in
EDGE = 0.2              # seconds left before and after a line
LOWEST_RATE = 22050     # what a voice is trained at

# what's said of a line, by the limit it's over
LONG_PAUSE, STRAY_PAUSE = 1.0, 0.35     # seconds: of any pause, and of one where the script has none
OFF_LEVEL = 4                           # dB from the other lines
QUIET = -30                             # dB, for a line's loudest moment
NOBODY = -50                            # dB, for the voice in a whole recording: less is an empty room
OFF_SPEED = 1.3                         # times as fast or as slow as the other lines
NOISY = 35                              # dB between the voice and the room


class Sound(NamedTuple):
    """A stretch of sound between two silences."""
    start: float            # seconds
    end: float
    level: float            # dB


@dataclass
class Take:
    """The recording of one line."""
    line: Line
    sounds: list[Sound]
    room: tuple[float, float] = (0.0, math.inf)     # where the sound before it ends, and the next one starts
    speed: float = 1.0      # how long it takes, next to what it should at the speed of the rest
    level: float = SILENT   # dB
    peak: float = SILENT
    notes: list[str] = field(default_factory=list)

    @property
    def start(self) -> float:
        """When it starts in the recording, in seconds."""
        return self.sounds[0].start

    @property
    def end(self) -> float:
        """When it ends."""
        return self.sounds[-1].end


@dataclass
class Part:
    """The recording of one part of the script."""
    number: int
    rate: int
    samples: array
    takes: list[Take] = field(default_factory=list)
    missing: list[Line] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ reading
def read_wav(path: Path) -> tuple[int, array]:
    """A WAV file as (samples a second, its samples in 32 bits, in one channel). It can have 16, 24 or 32 bits, or
    32-bit floats, and any number of channels."""
    data = path.read_bytes()
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError("it isn't a WAV file")
    at, kind, sound = 12, None, b""
    while at + 8 <= len(data):
        name, size = data[at:at + 4], struct.unpack_from("<I", data, at + 4)[0]
        if name == b"fmt ":
            kind = struct.unpack_from("<HHIIHH", data, at + 8)
            if kind[0] == 0xFFFE:                                   # "extensible": the real kind is further on
                kind = (struct.unpack_from("<H", data, at + 32)[0], *kind[1:])
        elif name == b"data":
            sound = data[at + 8:at + 8 + size]
        at += 8 + size + size % 2
    if not kind or not sound:
        raise ValueError("there's no sound in it")
    code, channels, rate, _, _, bits = kind
    samples = _in_32_bits(sound[:len(sound) - len(sound) % (channels * bits // 8)], code, bits)
    return rate, _one_channel([samples[c::channels] for c in range(channels)])


def _in_32_bits(sound: bytes, code: int, bits: int) -> array:
    """Samples of one of the kinds that WAV files have, in 32 bits."""
    if code == 3 and bits == 32:
        return array("i", [max(-FULL, min(FULL - 1, int(x * FULL))) for x in array("f", sound)])
    if code != 1 or bits not in (16, 24, 32):
        raise ValueError(f"it's of a kind this can't read ({bits} bits): export it as 24-bit WAV")
    wide, own = bytearray(len(sound) // (bits // 8) * 4), bits // 8
    for k in range(own):
        wide[4 - own + k::4] = sound[k::own]
    return array("i", bytes(wide))


def _one_channel(channels: list[array]) -> array:
    """Stereo in one channel. One that's empty, as when a microphone is only on the left, doesn't count."""
    heard = [c for c in channels if max(c, default=0) or min(c, default=0)] or channels[:1]
    if all(c == heard[0] for c in heard[1:]):
        return heard[0]
    return array("i", [sum(x) // len(heard) for x in zip(*heard)])


def decibels(size: float) -> float:
    """A sample's size in dB, full scale being 0."""
    return 20 * math.log10(size / FULL) if size >= 1 else SILENT


def loudness(samples: array, rate: int) -> list[float]:
    """The loudest moment of each hundredth of a second, in dB."""
    step = rate // BLOCKS
    blocks = (samples[k:k + step] for k in range(0, len(samples), step))
    return [decibels(max(max(b), -min(b))) for b in blocks]


# ------------------------------------------------------------------ finding the lines
def quiet_below(levels: list[float]) -> float:
    """The level that divides the voice from the room; full scale if there's no voice."""
    heard = sorted(v for v in levels if v > SILENT) or [SILENT]
    room, voice = heard[len(heard) // 20], heard[len(heard) * 19 // 20]
    if voice < NOBODY:
        return 0.0
    return min(max(room + 10, voice - 38), voice - 12)


def sounds_in(levels: list[float], below: float, rest: float = BREAK) -> list[Sound]:
    """The stretches of sound between the silences of a recording. below: the level that silence is under. rest: how
    many seconds of it end a sound."""
    out: list[Sound] = []
    first = last = None
    for k, v in enumerate([*levels, *[SILENT] * (int(rest * BLOCKS) + 1)]):
        if v >= below:
            first, last = k if first is None else first, k
        elif first is not None and k - last > rest * BLOCKS:
            if last + 1 - first >= BLIP * BLOCKS:
                out.append(Sound(first / BLOCKS, (last + 1) / BLOCKS, level_of(levels[first:last + 1])))
            first = None
    return out


def without_breaths(levels: list[float], below: float) -> tuple[list[Sound], list[Sound]]:
    """The sounds of a recording with the breaths between them left out, and the breaths."""
    voice = level_of([v for v in levels if v >= below] or [SILENT])
    breaths = [s for s in sounds_in(levels, below, GASP) if s.level < voice - UNDER and s.end - s.start < BREATH]
    left = levels[:]
    for s in breaths:
        a, b = round(s.start * BLOCKS), round(s.end * BLOCKS)
        left[a:b] = [SILENT] * (b - a)
    return sounds_in(left, below), breaths


def level_of(levels: list[float]) -> float:
    """How loud a stretch is as a whole."""
    return decibels(math.sqrt(sum((10 ** (v / 20)) ** 2 for v in levels) / len(levels)) * FULL)


def spoken(line: Line) -> int:
    """How long a line takes to say without its pauses, in short syllables."""
    return line.beats - 2 * pauses_of(line)


def pauses_of(line: Line) -> int:
    """How many pauses the script has in a line."""
    return line.ipa.count("|")


def match(lines: list[Line], sounds: list[Sound], per_beat: float) -> list[tuple[int, int, int]]:
    """[(which line, its first sound, the one after its last)], the likeliest way for the sounds to be the lines in
    order. A line may be missing, and a sound may be none of them: a cough, or a take too many."""
    quiet = [b.start - a.end for a, b in zip(sounds, sounds[1:])] + [9.0]       # after each sound

    def stray(s: Sound) -> float:
        """What it costs to leave a sound out: little for a cough, much for what may be speech."""
        return 0.5 if s.end - s.start < 0.4 else 5.0

    # best[i][j]: (cost, how the last step was made) of the first i lines in the first j sounds
    best = [[(math.inf, None)] * (len(sounds) + 1) for _ in range(len(lines) + 1)]
    best[0][0] = (0.0, None)
    for i in range(len(lines) + 1):
        for j in range(len(sounds) + 1):
            cost = best[i][j][0]
            if cost == math.inf:
                continue
            if j < len(sounds):
                best[i][j + 1] = min(best[i][j + 1], (cost + stray(sounds[j]), (i, j, False)), key=lambda b: b[0])
            if i == len(lines):
                continue
            best[i + 1][j] = min(best[i + 1][j], (cost + 6.0, (i, j, False)), key=lambda b: b[0])
            said = long = 0.0
            for k in range(j, min(j + MOST, len(sounds))):
                said += sounds[k].end - sounds[k].start
                off = math.log(said / (spoken(lines[i]) * per_beat))
                more = k - j - pauses_of(lines[i])          # pauses than the script has: worse than fewer
                here = (cost + 40 * off * off + long + (0.8 * more if more > 0 else -0.3 * more) +
                        3 * max(0.0, 1.2 - quiet[k]))
                best[i + 1][k + 1] = min(best[i + 1][k + 1], (here, (i, j, True)), key=lambda b: b[0])
                long += 6 * max(0.0, quiet[k] - 0.6)
    out, i, j = [], len(lines), len(sounds)
    while best[i][j][1]:
        before_i, before_j, taken = best[i][j][1]
        if taken:
            out.append((before_i, before_j, j))
        i, j = before_i, before_j
    return out[::-1]


def find_lines(part: Part, lines: list[Line], sounds: list[Sound]):
    """Fill in a part's takes, and the lines that aren't there."""
    if not sounds:
        part.missing = lines
        return
    per_beat = sum(s.end - s.start for s in sounds) / sum(map(spoken, lines))
    per_beat = min(max(per_beat, PER_BEAT / 2), PER_BEAT * 2)
    for _ in range(3):              # each time with a better idea of how fast the reader goes
        found = match(lines, sounds, per_beat)
        if not found:
            break
        per_beat = median(sum(s.end - s.start for s in sounds[a:b]) / spoken(lines[i]) for i, a, b in found)
    part.takes = [Take(lines[i], sounds[a:b],
                       speed=sum(s.end - s.start for s in sounds[a:b]) / spoken(lines[i]) / per_beat)
                  for i, a, b in found]
    there = {i for i, _, _ in found}
    part.missing = [l for i, l in enumerate(lines) if i not in there]
    used = {k for _, a, b in found for k in range(a, b)}
    extra = [s for k, s in enumerate(sounds) if k not in used and s.end - s.start >= 0.4]
    part.notes += [f"There's something at {clock(s.start)} that isn't one of the lines: a take too many?"
                   for before, s in zip([None, *extra], extra) if not before or s.start - before.end > LONG_PAUSE]
    if extra and part.missing:
        part.notes.append("With a line missing and a sound too many, the lines between them may be one off: listen to "
                          "those first.")


# ------------------------------------------------------------------ checking
def clock(seconds: float) -> str:
    """A time as Ableton's ruler has it: 1:07.5."""
    return f"{int(seconds // 60)}:{seconds % 60:04.1f}"


def check(part: Part, levels: list[float], sounds: list[Sound]):
    """Measure a part's takes, and note what's wrong with each by itself. sounds: all there are in the recording, in
    order, with the breaths."""
    if part.rate < LOWEST_RATE:
        part.notes.append(f"It has {part.rate:,} samples a second: export it at 44,100 or 48,000.")
    for t in part.takes:
        t.room = (max((s.end for s in sounds if s.end <= t.start), default=0.0),
                  min((s.start for s in sounds if s.start >= t.end), default=math.inf))
        own = levels[int(t.start * BLOCKS):round(t.end * BLOCKS)]
        t.level, t.peak = level_of([v for s in t.sounds for v in
                                    levels[int(s.start * BLOCKS):round(s.end * BLOCKS)]]), max(own)
        pauses = [b.start - a.end for a, b in zip(t.sounds, t.sounds[1:])]
        if t.peak > -0.1:
            t.notes.append("It's clipped: turn the input down.")
        elif t.peak < QUIET:
            t.notes.append(f"It's very quiet: its loudest moment is {t.peak:.0f} dB.")
        if max(pauses, default=0) > LONG_PAUSE:
            t.notes.append(f"There's a pause of {max(pauses):.1f} seconds in it.")
        elif sum(p > STRAY_PAUSE for p in pauses) > pauses_of(t.line):
            t.notes.append("It has a pause where the script has none.")
        before, after = levels[int(t.start * BLOCKS) - 1:][:1], levels[round(t.end * BLOCKS):][:1]
        if (before == [SILENT] or t.start == 0) and own[0] > t.level - 15:
            t.notes.append("Its start is cut off.")
        if after in ([SILENT], []) and own[-1] > t.level - 15:
            t.notes.append("Its end is cut off.")
        if not 1 / OFF_SPEED < t.speed < OFF_SPEED:
            t.notes.append(f"It's {'slower' if t.speed > 1 else 'faster'} than the others: is it the right line?")
    # the room, well away from every sound
    room, at = [], 0.0
    for start, end, _ in [*sounds, Sound(len(levels) / BLOCKS, 0.0, SILENT)]:
        room += [v for v in levels[int((at + 0.4) * BLOCKS):max(int((start - 0.4) * BLOCKS), 0)] if v > SILENT]
        at = end
    if len(room) > BLOCKS and part.takes:
        apart = median(t.level for t in part.takes) - median(room)
        if apart < NOISY:
            part.notes.append(f"The room is loud: only {apart:.0f} dB under your voice, and it should be {NOISY} or "
                              "more. Try nearer the microphone, with the computer's fan further off.")


def compare(parts: list[Part]):
    """Note the lines that are louder or quieter than the rest, in all the parts together."""
    takes = [t for p in parts for t in p.takes]
    usual = median(t.level for t in takes) if takes else 0.0
    for t in takes:
        if abs(t.level - usual) > OFF_LEVEL:
            t.notes.append(f"It's {abs(t.level - usual):.0f} dB {'louder' if t.level > usual else 'quieter'} than the "
                           "others.")
    if len({p.rate for p in parts}) > 1:
        parts[-1].notes.append("Not every part has the same sample rate: export them all alike.")


# ------------------------------------------------------------------ writing
def write_clip(path: Path, part: Part, first: float, last: float):
    """Write a stretch of a part, in seconds, to a file of its own, in 16 bits."""
    samples = part.samples[int(first * part.rate):int(last * part.rate)]
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(part.rate)
        out.writeframes(array("h", [x >> 16 for x in samples]).tobytes())


def write_all(out: Path, parts: list[Part]) -> int:
    """Write the clips and metadata.csv, in place of the last. Returns how many lines are in it: one that may be the
    wrong line is left out."""
    clips = out / "clips"
    clips.mkdir(exist_ok=True)
    for old in clips.glob("[0-9][0-9][0-9]*.wav"):
        old.unlink()
    rows = []
    for p in parts:
        for t in p.takes:
            name = f"{t.line.number:03d}.wav"
            write_clip(clips / name, p, max(t.start - EDGE, t.room[0]), min(t.end + EDGE, t.room[1]))
            if 1 / OFF_SPEED < t.speed < OFF_SPEED:
                rows.append(f"{name}|{t.line.ipa}\n")
    (out / "metadata.csv").write_text("".join(rows), encoding="utf-8")
    return len(rows)


def page(parts: list[Part], lines: list[Line]) -> str:
    """The page to check the lines on."""
    out, takes = [], {t.line.number: t for p in parts for t in p.takes}
    recorded = {p.number: p for p in parts}
    for n in sorted({l.part for l in lines}):
        if n not in recorded:
            out.append(f"<section><h2>Part {n} <small>not recorded yet</small></h2></section>")
            continue
        rows = []
        for line in (l for l in lines if l.part == n):
            take = takes.get(line.number)
            notes = take.notes if take else ["It isn't in the recording."]
            sound = (f'<audio controls preload="none" src="clips/{line.number:03d}.wav"></audio> '
                     f'<span class="cite">{clock(take.start)}</span>' if take else "")
            rows.append(f'<li class="{"wrong" if notes else "right"}"><button disabled>{line.number}</button><div>'
                        f'<p lang="grc">{marked(line)}</p><p class="ipa">{html.escape(line.ipa)}</p>'
                        + "".join(f'<p class="note">{html.escape(x)}</p>' for x in notes) + f"<p>{sound}</p></div></li>")
        notes = "".join(f'<p class="note">{html.escape(x)}</p>' for x in recorded[n].notes)
        out.append(f"<section><h2>Part {n}</h2>{notes}<ol>" + "\n".join(rows) + "</ol></section>")
    wrong = sum(bool(t.notes) for t in takes.values()) + sum(len(p.missing) for p in parts)
    return PAGE.replace("{style}", STYLE).replace("{found}", str(len(takes))).replace("{wrong}", str(wrong)).replace(
        "{parts}", "\n".join(out))


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Scriptorium: your recording, line by line</title>
<style>{style}
audio { height: 2.2rem; vertical-align: middle; margin-top: .4rem; }
.note { color: var(--long); } li button { cursor: default; } li.wrong button { color: var(--long); }
body.few li.right { display: none; }
</style></head><body>
<h1>Your recording, line by line</h1>
<p>{found} lines found, {wrong} with something to look at. The times are where each starts in its part. Listen to them
all once: this can't hear a wrong word.</p>
<p><label><input type="checkbox" onchange="document.body.classList.toggle('few', this.checked)">
Only the lines with something to look at</label></p>
{parts}
</body></html>
"""


def cut(out: Path) -> list[Part]:
    """Cut and check every recording there is in a voice's folder, and write what comes of it there."""
    lines = [Line(**l) for l in json.loads((out / "script.json").read_text(encoding="utf-8"))]
    parts = []
    for path in sorted((out / "recordings").glob("*.wav")):
        m = re.fullmatch(r"part[ _-]*0*(\d+)", path.stem, re.IGNORECASE)
        own = [l for l in lines if m and l.part == int(m[1])]
        if not own:
            print(f"{path.name} isn't the name of a part, such as part1.wav: left out")
            continue
        try:
            rate, samples = read_wav(path)
        except ValueError as e:
            print(f"{path.name} can't be read: {e}")
            continue
        part, levels = Part(int(m[1]), rate, samples), loudness(samples, rate)
        sounds, breaths = without_breaths(levels, quiet_below(levels))
        find_lines(part, own, sounds)
        check(part, levels, sorted(sounds + breaths))
        parts.append(part)
    parts.sort(key=lambda p: p.number)
    if parts:
        compare(parts)
        write_all(out, parts)
        (out / "check.html").write_text(page(parts, lines), encoding="utf-8")
    return parts


def main() -> int:
    if not (OUT / "script.json").exists():
        print("There's no script yet: python -m maintenance.voice_script makes one.")
        return 1
    parts = cut(OUT)
    if not parts:
        print(f"There are no recordings in {OUT / 'recordings'}: part1.wav, part2.wav and so on.")
        return 1
    for p in parts:
        print(f"Part {p.number}: {len(p.takes)} of {len(p.takes) + len(p.missing)} lines, "
              f"{sum(t.end - t.start for t in p.takes) / 60:.1f} minutes")
        for note in p.notes:
            print("   ", note)
        for line in p.missing:
            print(f"    {line.number}: it isn't in the recording")
        for t in p.takes:
            for note in t.notes:
                print(f"    {t.line.number} at {clock(t.start)}: {note}")
    print(f"Listen to them in {OUT / 'check.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
