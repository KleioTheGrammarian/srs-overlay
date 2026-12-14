"""Make the script a voice is recorded from: Attic sentences out of your own library, chosen so that a few minutes of
reading have every sound of the language in them, next to as many others as can be.

    python -m maintenance.voice_script
    start voice/script.html

It writes voice/script.html, the page to read from, and voice/script.json, the same for voice_cut.py, which cuts the
recording into its sentences. Only sentences whose every vowel is known to be long or short are taken: a voice learns
from what's said next to what it's told was said, so a wrong length in the script would teach it wrong.

A new script has other sentences, with other numbers: don't make one while you're still recording the last. (It won't
write over one unless it's told to with --again.)
"""
from __future__ import annotations

import argparse
import html
import json
import math
import os
import re
import sqlite3
import sys
import zlib
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from scriptorium import paths
from scriptorium.speech.lengths import DOUBTFUL, FAMILY, VowelLengths
from scriptorium.speech.sounds import Word, ipa, pronounce
from scriptorium.texts.dictionaries import Dictionaries

OUT = Path(__file__).resolve().parent.parent / "voice"
# Attic prose: Plato, Xenophon, Lysias, Thucydides, Isocrates, Demosthenes, Aeschines
AUTHORS = ("tlg0059", "tlg0032", "tlg0540", "tlg0003", "tlg0010", "tlg0014", "tlg0026")
LINES, PART = 150, 25               # sentences in the script, and in each part of it
QUESTIONS = 6                       # one in so many is a question
SHORTEST, LONGEST = 9, 24           # syllables in a sentence
UNSURE = DOUBTFUL | {FAMILY}        # ways of knowing a length that aren't good enough here
PER_BEAT = 0.17                     # seconds a careful reader takes for a short syllable
SENTENCE = re.compile(r"[^.;·]+[.;·]")
PLAIN = re.compile(r"[Ͱ-Ͽἀ-῿̀-ͯ\s,’]+(?<!\s)[.;·]")     # no quotes, brackets or dashes
MISPRINTS = ("τὺ μὲν γὰρ ξένια",)    # sentences the texts have wrong


@dataclass
class Line:
    """One sentence of the script."""
    number: int
    part: int
    cite: str
    text: str
    long: list[int]         # where its long α, ι and υ are, those the spelling doesn't show
    ipa: str
    beats: int              # how long it takes to say: a short syllable is one, a long one two


def beats(words: list[Word]) -> int:
    """How long words take to say, in short syllables, with the pauses between them."""
    out = 0
    for k, w in enumerate(words):
        out += sum(2 if s.long or s.glide or s.coda else 1 for s in w.syllables)
        if k + 1 < len(words):
            out += {"": 0, ",": 2}.get(w.pause, 4)
    return out


def units(words: list[Word]) -> set[str]:
    """What a sentence has for a voice to learn: each sound with the one before it, and each vowel with its accent."""
    out, before = set(), "|"
    for w in words:
        for s in w.syllables:
            vowel = s.vowel + ("ː" if s.long else "") + s.glide
            out.add(f"{vowel} {s.tone}")
            for sound in (*s.onset, vowel, *s.coda):
                out.add(before + sound)
                before = sound
        for sound in w.rest:
            out.add(before + sound)
            before = sound
        if w.pause:
            out.add(before + w.pause)
            before = "|"
    return out


def candidates(library: str, dictionaries: Dictionaries) -> list[tuple[Line, set[str]]]:
    """Every sentence of the library's Attic prose that would do, not yet numbered, and what it has to teach."""
    db = sqlite3.connect(f"file:{library}?mode=ro", uri=True)
    lemmas = {i: (lemma, pos) for i, lemma, pos in db.execute("SELECT id, lemma, pos FROM lemmas")}
    morphs = {r[0]: r[2] for r in db.execute("SELECT * FROM morphs")}
    lengths, out, seen = VowelLengths(dictionaries), [], set()
    rows = db.execute("SELECT w.author, w.title, p.cite, p.text, p.toks FROM passages p JOIN works w ON w.urn = p.urn "
                      "WHERE p.kind = 'p' AND (" + " OR ".join(["p.urn LIKE ?"] * len(AUTHORS)) + ") ORDER BY p.id",
                      [f"%:{a}.%" for a in AUTHORS])
    for author, title, cite, text, toks in rows:
        parses = {start: (*lemmas[lemma], morphs.get(morph, "")) for start, _, lemma, morph in json.loads(toks)
                  if lemma in lemmas}
        found, unparsed = lengths.of_text(text, parses), lengths.of_text(text)
        for m in SENTENCE.finditer(text):
            start = m.start() + len(m[0]) - len(m[0].lstrip())
            said = text[start:m.end()]
            own = {at - start: length for at, length in found.items() if start <= at < m.end()}
            # the parse may be wrong (φυγάς, an exile, taken for flights), so each word has to be sure without it too
            sure = all(x.why not in UNSURE and unparsed[at + start].why not in UNSURE and
                       x.long == unparsed[at + start].long for at, x in own.items())
            names = sum(w[0].isupper() for w in said.split()[1:])
            if said in seen or names > 1 or not sure or not PLAIN.fullmatch(said) or said.startswith(MISPRINTS):
                continue
            words = pronounce(said, own)
            if SHORTEST <= sum(len(w.syllables) for w in words) <= LONGEST and words[0].syllables:
                seen.add(said)
                out.append((Line(0, 0, f"{author}, {title} {cite}", " ".join(said.split()) if "\n" in said else said,
                                 sorted(at for at, x in own.items() if x.long), ipa(words), beats(words)), units(words)))
    db.close()
    return out


def choose(found: list[tuple[Line, set[str]]], how_many: int = LINES) -> list[Line]:
    """The sentences that teach the most for their length, best first, each judged by what those before it lack; so the
    first parts are the most worth recording. In a part, short and long ones come by turns: when a line is left out of
    a recording, the rest no longer fit, and voice_cut.py sees which it was."""
    common = Counter(u for _, has in found for u in has)
    had: Counter = Counter()
    left, taken = list(found), []

    def worth(candidate: tuple[Line, set[str]]) -> float:
        line, has = candidate
        # (fsum, as a set comes in another order each time, and the script shouldn't)
        return math.fsum(min(1.0, common[u] / 10) / (1 + had[u]) ** 1.5 for u in has) / (line.beats + 6) ** 0.8

    while left and len(taken) < how_many:
        questions = [c for c in left if c[0].text.endswith(";")] if len(taken) % QUESTIONS == QUESTIONS - 1 else []
        best = max(questions or left, key=worth)
        left.remove(best)
        taken.append(best[0])
        had.update(best[1])
    out = []
    for first in range(0, len(taken), PART):
        own = sorted(taken[first:first + PART], key=lambda l: l.beats)
        half = (len(own) + 1) // 2
        for line in sorted(own, key=lambda l: (own.index(l) % half, l.beats)):
            line.number, line.part = len(out) + 1, first // PART + 1
            out.append(line)
    return out


def minutes(lines: list[Line]) -> float:
    """About how many minutes of speech the lines are, without the silences between them."""
    return sum(l.beats for l in lines) * PER_BEAT / 60


def marked(line: Line) -> str:
    """A line's Greek as HTML, its long α, ι and υ underlined."""
    return "".join(f"<b>{html.escape(c)}</b>" if k in line.long else html.escape(c) for k, c in enumerate(line.text))


def page(lines: list[Line]) -> str:
    """The page to read from."""
    parts, text = [], PAGE
    for n in sorted({l.part for l in lines}):
        own = [l for l in lines if l.part == n]
        rows = "\n".join(f'<li id="l{l.number}" value="{l.number}"><button aria-pressed="false" title="Mark as recorded">'
                         f'{l.number}</button><div><p lang="grc">{marked(l)}</p><p class="ipa">{html.escape(l.ipa)}</p>'
                         f'<p class="cite">{html.escape(l.cite)}</p></div></li>' for l in own)
        parts.append(f'<section><h2>Part {n} <small>lines {own[0].number} to {own[-1].number}, about '
                     f'{minutes(own):.1f} minutes of speech. Export as part{n}.wav</small></h2><ol>{rows}</ol></section>')
    own_name = f"{zlib.crc32(''.join(l.text for l in lines).encode()):08x}"     # another script has its own ticks
    for name, value in (("parts", "\n".join(parts)), ("count", len(lines)), ("minutes", f"{minutes(lines):.0f}"),
                        ("name", own_name), ("style", STYLE)):
        text = text.replace("{" + name + "}", str(value))
    return text


# shared with the page voice_cut.py makes
STYLE = """
:root { color-scheme: light dark; --ink: #1d1b18; --soft: #6d665c; --paper: #faf7f1; --line: #e2dbcd; --long: #a3341f; }
@media (prefers-color-scheme: dark) {
  :root { --ink: #ece6da; --soft: #a39a8b; --paper: #1b1a18; --line: #35322d; --long: #f08a6c; } }
body { margin: 0 auto; max-width: 54rem; padding: 2rem 1.25rem 6rem; background: var(--paper); color: var(--ink);
  font: 1rem/1.55 "Segoe UI", system-ui, sans-serif; }
h1 { font-size: 1.6rem; margin: 0 0 .25rem; }
h2 { font-size: 1.15rem; position: sticky; top: 0; margin: 2.5rem 0 0; padding: .6rem 0; background: var(--paper);
  border-bottom: 1px solid var(--line); }
small, .cite { color: var(--soft); font-size: .85rem; font-weight: 400; }
small { margin-left: .5rem; }
details { margin: 1rem 0; } summary { cursor: pointer; font-weight: 600; }
details li { margin: .35rem 0; }
ol { list-style: none; margin: 0; padding: 0; }
ol li { display: flex; gap: 1rem; padding: 1.1rem 0; border-bottom: 1px solid var(--line); }
ol p { margin: 0; }
li button { flex: 0 0 3rem; height: 2rem; border: 1px solid var(--line); border-radius: .4rem; background: none;
  color: var(--soft); font: inherit; font-variant-numeric: tabular-nums; cursor: pointer; }
ol [lang] { font: 1.7rem/1.6 "Gentium Plus", Cambria, "Palatino Linotype", serif; }
b { font-weight: inherit; color: var(--long); text-decoration: underline; text-decoration-thickness: 2px;
  text-underline-offset: .28em; }
.ipa { color: var(--soft); font: 1.05rem/1.6 "Gentium Plus", "Segoe UI", sans-serif; }
li.done { opacity: .4; } li.done button { color: var(--ink); }
@media print { details { display: none; } h2 { position: static; } li { break-inside: avoid; } }
"""

PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Scriptorium: the script to record</title>
<style>{style}</style></head><body>
<h1>The script to record</h1>
<p>{count} sentences, about {minutes} minutes of speech. A red, underlined <b>α</b>, <b>ι</b> or <b>υ</b> is long. One
without is short, unless it has a circumflex or an iota under it. Click a number when you have its take.</p>
<details open><summary>Recording</summary>
<ul>
<li>Read as you'd want the app to read to you, at one speed and one distance from the microphone. Even is better than
perfect: the voice copies whatever changes from line to line.</li>
<li>If a line goes wrong, say the whole line again and keep the better take. If you have to join two takes, join them in a
pause, never inside a word or between two that run together (‿).</li>
<li>Keep the lines in order, with at least 2 seconds of silence between them. Keep pauses inside a line under 1 second,
and make one only at a comma.</li>
<li>Peaks between −12 and −6 dB. No EQ, compression, gate, reverb or tuning, and Warp off.</li>
<li>Export each part as its own file: WAV, 24-bit, mono, Normalize off. Save them in voice/recordings as part1.wav,
part2.wav and so on. docs/voice.md has the rest.</li>
</ul></details>
<details><summary>Pronunciation</summary>
<ul>
<li>An acute is high on a short vowel and rises through a long one or a diphthong. A circumflex goes up and comes down
again within its vowel. A grave is an acute held down. None of them is louder.</li>
<li>φ θ χ are p t k with a puff of breath. π τ κ have none.</li>
<li>ζ is zd. σ is z before β γ δ μ.</li>
<li>η and ω are long and open. ει and ου are single long vowels, eː and uː. υ is the French u.</li>
<li>αι οι αυ ευ are two sounds in one syllable, and the iota of ᾳ ῃ ῳ is sounded.</li>
<li>γ is ng before γ κ χ ξ and μ, but g before ν.</li>
<li>Double consonants are held twice as long: ἄλλο is ál.lo.</li>
</ul></details>
{parts}
<script>
const key = "scriptorium-voice-{name}";
let done = new Set();
try { done = new Set(JSON.parse(localStorage.getItem(key) || "[]")); } catch (e) {}
for (const li of document.querySelectorAll("li[id]")) {
  const b = li.querySelector("button");
  const show = () => { li.classList.toggle("done", done.has(li.id)); b.setAttribute("aria-pressed", done.has(li.id)); };
  b.onclick = () => {
    done.has(li.id) ? done.delete(li.id) : done.add(li.id);
    try { localStorage.setItem(key, JSON.stringify([...done])); } catch (e) {}
    show();
  };
  show();
}
</script></body></html>
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--lines", type=int, default=LINES, help=f"how many sentences ({LINES})")
    ap.add_argument("--again", action="store_true", help="write over the script that's there")
    args = ap.parse_args()
    if (OUT / "script.json").exists() and not args.again:
        print(f"There's a script already: {OUT / 'script.html'}\n--again makes another in its place.")
        return 1
    data = paths.data_dir()
    if not os.path.exists(os.path.join(data, "library.db")):
        print(f"There are no texts in {data}")
        return 1
    found = candidates(os.path.join(data, "library.db"), Dictionaries(os.path.join(data, "lexicon.db")))
    lines = choose(found, args.lines)
    if not lines:
        print("The library has no Attic prose: import some Plato, Xenophon or Lysias first.")
        return 1
    OUT.mkdir(exist_ok=True)
    (OUT / "recordings").mkdir(exist_ok=True)
    (OUT / "script.json").write_text(json.dumps([asdict(l) for l in lines], ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    (OUT / "script.html").write_text(page(lines), encoding="utf-8")
    print(f"{len(lines)} sentences out of {len(found):,}, about {minutes(lines):.0f} minutes of speech: "
          f"{OUT / 'script.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
