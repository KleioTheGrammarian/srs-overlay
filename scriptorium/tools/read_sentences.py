"""Read sentences for the app's Production page: what each word is and what it goes with.

The app keeps this running while you write (sentence_reader.py), so the model is loaded
once. It runs in the lemmatizer's own Python: OdyCy's for Greek, LatinCy's for Latin.

    python -m scriptorium.tools.read_sentences --lang grc

It prints {"ready": model} when it's loaded, then answers one line at a time:

    {"id": 1, "texts": ["ὁ παῖς τρέχει."], "limit": null}
    {"id": 1, "read": [[["ὁ", 0, "DET", "det", 1, "ὁ", "Case=Nom|..."], ...]]}

A token is its text, where it starts, its part of speech, what it is to its head, which
token that is (itself for the main word), its headword and its form. The models say how
they read a sentence, right or wrong; whether it's good Greek is for production/checker.py.
It stops when the app closes its input. With a limit it also stops if reading takes that
many seconds: the app stops it then too, but the app may have been closed meanwhile.
"""
from __future__ import annotations

import argparse
import faulthandler
import json
import sys
import warnings

from scriptorium.lang.languages import LANGUAGES


def say(what: dict) -> None:
    """Send the app one line of JSON."""
    sys.stdout.write(json.dumps(what) + "\n")         # (ASCII: nothing to go wrong in a pipe)
    sys.stdout.flush()


def load(lang: str):
    """The first of a language's models that's installed, as (name, spaCy pipeline)."""
    import spacy
    from spacy.util import is_package
    names = LANGUAGES[lang].model.packages
    name = next((m for m in names if is_package(m)), names[0])
    return name, spacy.load(name)


def places(text: str, read: str) -> list[int] | None:
    """Where each letter of what the model read is in the text it was given, or None if they're the same length. LatinCy
    reads æ and œ as two letters, so what comes after one is a place further on for it."""
    if len(text) == len(read):
        return None
    out = [i for i, c in enumerate(text) for _ in range(2 if c in "æœÆŒ" else 1)]
    return [*out, len(text)] if len(out) == len(read) else None


def tokens(doc, text: str) -> list[list]:
    """What the app needs to know of each word: [word, start, part of speech, relation, number of the word it
    goes with, headword, features]. The word and its start are the text's."""
    at = places(text, doc.text)
    return [[text[at[t.idx]:at[t.idx + len(t.text)]] if at else t.text, at[t.idx] if at else t.idx, t.pos_, t.dep_, t.head.i,
             t.lemma_, str(t.morph)] for t in doc]


def main() -> None:
    """Load the model, say so, then answer what's asked, a line at a time, until there's nothing more to read.
    A text that can't be read gets an error as its answer, and the rest go on."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--lang", choices=sorted(LANGUAGES), required=True)
    args = ap.parse_args()
    warnings.filterwarnings("ignore")
    try:
        name, nlp = load(args.lang)
    except Exception as e:  # noqa: BLE001  (the app shows it)
        say({"error": f"{type(e).__name__}: {e}"})
        raise SystemExit(1) from None
    say({"ready": name})
    for line in sys.stdin:
        if not line.strip():
            continue
        n = None
        try:
            ask = json.loads(line)
            n = ask.get("id")
            if ask.get("limit") and sys.stderr is not None:
                # (a timer in C, as the parser may be stuck in code that lets no other Python thread run)
                faulthandler.dump_traceback_later(ask["limit"], exit=True, file=sys.stderr)
            say({"id": n, "read": [tokens(doc, text) for doc, text in zip(nlp.pipe(ask["texts"]), ask["texts"])]})
        except Exception as e:  # noqa: BLE001
            say({"id": n, "error": f"{type(e).__name__}: {e}"})
        finally:
            faulthandler.cancel_dump_traceback_later()


if __name__ == "__main__":
    main()
