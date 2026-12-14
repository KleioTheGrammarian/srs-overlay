"""How a Greek text sounds, from a terminal, in the project's folder:

    python -m scriptorium.speech "ἄνδρες Ἀθηναῖοι"

It prints the text in phonetic letters, then the words with a vowel whose length is only a guess. It uses the
dictionaries in the data folder if they're there; without them more is guessed.
"""
from __future__ import annotations

import argparse
import os
import sys

from scriptorium import paths
from scriptorium.lang.greek import tokenize
from scriptorium.speech.lengths import DOUBTFUL, VowelLengths
from scriptorium.speech.sounds import ipa, pronounce
from scriptorium.texts.dictionaries import Dictionaries


def report(text: str, lengths: VowelLengths) -> str:
    """The text in phonetic letters, and under it the words with a doubtful length: "σίδηρος: ι short (stem)"."""
    found = lengths.of_text(text)
    doubtful = []
    for start, end, word in tokenize(text):
        unsure = [f"{text[at]} {'long' if l.long else 'short'} ({l.why})"
                  for at, l in found.items() if start <= at < end and l.why in DOUBTFUL]
        if unsure:
            doubtful.append(f"  {word}: {', '.join(unsure)}")
    return "\n".join([ipa(pronounce(text, found)), *(["", "Not sure of:"] if doubtful else []), *doubtful])


def main() -> None:
    """Read the text from the command line, or from a file piped in, and print how it sounds."""
    ap = argparse.ArgumentParser(prog="python -m scriptorium.speech", description=__doc__.split("\n\n")[0])
    ap.add_argument("text", nargs="*", help="Greek text; left out, it's read from what's piped in")
    args = ap.parse_args()
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")
    text = " ".join(args.text) or sys.stdin.read()
    print(report(text, VowelLengths(Dictionaries(os.path.join(paths.data_dir(), "lexicon.db")))))


if __name__ == "__main__":
    main()
