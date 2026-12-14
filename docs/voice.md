# Recording a voice

How to record yourself reading Attic, so that a computer voice can be made from it. The plan has five steps, and the
first two can be done so far:

1. The rules for [how the Greek is pronounced](pronunciation.md).
2. A trial: about 13 minutes of speech, enough for a rough voice, to hear whether it's worth going on.
3. The full recording, an hour or more.
4. Training the voice.
5. Putting it in the app, as an extra download.

Everything goes in `voice/`, which is never in git: the recordings are yours.

## The script

    python -m maintenance.voice_script
    start voice/script.html

This makes a page of 150 sentences out of the Plato, Xenophon and Lysias in your own library, in six parts. They're
chosen so that the commonest pairs of sounds all come in the first three parts and more than once by the end. Only
sentences whose every vowel is certainly long or short are taken, and a red, underlined α, ι or υ is long. Click a
line's number when you have its take.

Keep the same script until you've finished recording it. `--again` makes a new one in its place, with other numbers.

## Recording it

Any program will do. In Ableton Live:

**The room and the microphone**
- Record straight from the audio interface, not through a voice changer or a virtual mixer.
- Keep one place, one distance from the microphone and one input level for the whole script. If you record on several
  days, listen to the last day's lines first.
- 48,000 Hz and 24 bits (Settings → Audio, and Record/Warp/Launch). Peaks between −12 and −6 dB.

**Reading**
- Read as you'd want the app to read to you. The voice copies whatever changes from line to line, so even matters more
  than perfect.
- Leave at least 2 seconds of silence between lines. Inside a line, rest only at a comma, for less than a second.
- Keep the lines in order.

**Takes**
- A comp is fine: record each line two or three times with take lanes on, and keep the best whole line.
- If you have to join two takes, do it in a pause. Inside a word, or between two words that run together, the voice
  learns the join as if it were a sound.
- Give every edit a short fade, and don't cut right up to the first sound.

**Leave the sound alone**
- No EQ, compression, gate, noise reduction, reverb, pitch correction or Warp. A voice learns all of them, and they
  can't be taken out again. Cleaning up is easy to do later, to every line alike.

**Exporting**
- Each part as a file of its own: select its stretch of the timeline, then File → Export Audio/Video, with the voice's
  track as *Rendered Track*, *Normalize* off, *Convert to Mono* on, WAV, 24 bits, the rate you recorded at.
- Save them as `part1.wav`, `part2.wav` and so on in `voice/recordings`.

## Checking it

    python -m maintenance.voice_cut
    start voice/check.html

This cuts each part into its lines, and can be run after every part. The page has each line with its recording beside
it, and says what may be wrong: a line that isn't there, a take too many, a pause where there shouldn't be one, a
cut-off start, clipping, a line much louder, quieter, faster or slower than the others, a noisy room. Record those
again, export the part again and run it again.

It matches sounds to lines by how long they take, so it can't hear a wrong word or accent. Listen to every line once.
When one line is missing and another is there twice, it may mix up the ones between, and says so.

What the training needs is then in `voice/clips` (a file for each line) and `voice/metadata.csv` (what's said in it).
A line that may be the wrong one is left out of that list until it's put right.
