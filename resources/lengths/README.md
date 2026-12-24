# Lengths of vowels

`greek.tsv` says how long an α, ι or υ is in Greek words where neither the spelling nor the accent does, so that the lines
of an ode can be marked long and short (`lang/lyric.py`).

```
λυμαντήριος	λυ>	λυμαντηρι>
κλύω	εκλυ>ε	εκλυ> κεκλυ> κλυ> κλυθι κλυουσα
```

A line has a headword (as `match_key` writes it), and then, after a tab each, the vowels that are long and those that are
short. A vowel is given by the letters of the word up to it, without their accents, and `>`; with one more letter after that, it's
only so before that letter. A whole word without `>` is about its last vowel.

It's made by `python -m maintenance.make_lengths`, from the hexameters and trimeters of the catalog's texts (Perseus Digital
Library and First1KGreek, CC BY-SA 4.0) that scan: about 50,000 lines. In a line that scans, a vowel is as long as its place asks.
In the odes of *Medea* and *Antigone*, whose halves answer each other, 97 of 100 syllables marked with its help agree.
