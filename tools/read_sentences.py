"""Read sentences for the app's Production page: what each word is and what it goes with.

The app keeps this running while you write (sentence_reader.py), so the model is loaded
once. It runs in the lemmatizer's own Python: OdyCy's for Greek, LatinCy's for Latin.

    python tools/read_sentences.py --lang grc

It prints {"ready": model} when it's loaded, then answers one line at a time:

    {"id": 1, "texts": ["ὁ παῖς τρέχει."]}
    {"id": 1, "read": [[["ὁ", 0, "DET", "det", 1, "ὁ", "Case=Nom|..."], ...]]}

A token is its text, where it starts, its part of speech, what it is to its head, which
token that is (itself for the main word), its headword and its form. The models say how
they read a sentence, right or wrong; whether it's good Greek is for composition.py.
It stops when the app closes its input.
"""
from __future__ import annotations

import argparse
import json
import sys
import warnings

MODELS = {"grc": ("grc_odycy_joint_sm",), "la": ("la_core_web_md", "la_core_web_lg", "la_core_web_sm")}


def say(what: dict) -> None:
    sys.stdout.write(json.dumps(what) + "\n")         # (ASCII: nothing to go wrong in a pipe)
    sys.stdout.flush()


def load(lang: str):
    import spacy
    from spacy.util import is_package
    name = next((m for m in MODELS[lang] if is_package(m)), MODELS[lang][0])
    return name, spacy.load(name)


def tokens(doc) -> list[list]:
    return [[t.text, t.idx, t.pos_, t.dep_, t.head.i, t.lemma_, str(t.morph)] for t in doc]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--lang", choices=sorted(MODELS), required=True)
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
            say({"id": n, "read": [tokens(doc) for doc in nlp.pipe(ask["texts"])]})
        except Exception as e:  # noqa: BLE001
            say({"id": n, "error": f"{type(e).__name__}: {e}"})


if __name__ == "__main__":
    main()
