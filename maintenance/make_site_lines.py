"""Make website/assets/lines.json: the few lines of Homer, John and Vergil that can be clicked on the website's first page,
with what the app says of each word (its headword, parse, meaning and dictionary entry), how the verse scans, and when a new
card comes back after each rating.

    python -m maintenance.make_site_lines "<a data folder with library.db, lexicon.db, latin.db and morph.db>"

It only reads that folder. The Iliad, John and the Aeneid have to be in its library. How well each word is known is made up:
it's what somebody would see who has worked through the first few hundred words of the shipped decks, the commonest first.

The models that read the texts are sometimes wrong, and these are lines that many visitors know by heart. So what they got
wrong, and meanings that don't suit the line, are put right by hand, in RIGHT. Read what comes out after changing TEXTS.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import time

from scriptorium.core import scheduler
from scriptorium.core.store import Store, parse_card_text
from scriptorium.core.vocab import Vocab
from scriptorium.lang import meter
from scriptorium.lang.languages import lang_of_urn, match_key
from scriptorium.lang.parses import describe_morph
from scriptorium.paths import RESOURCES
from scriptorium.texts import names
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.library import Library
from scriptorium.texts.parsed import Parsed
from scriptorium.texts.scansion import text_metres

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "website", "assets", "lines.json")
TEXTS = (("iliad", "urn:cts:greekLit:tlg0012.tlg001", 5), ("john", "urn:cts:greekLit:tlg0031.tlg004", 3),
         ("aeneid", "urn:cts:latinLit:phi0690.phi003", 4))
KNOWN, GROWING, YOUNG, LEARNING = 100, 170, 260, 700     # how far into a deck this learner is, at each level
SPELLED = {"ΕΝ ΑΡΧΗ": "Ἐν ἀρχῇ"}                         # (the edition begins John in capitals)
# {(text, line, the form there): (headword, parse, meaning)}, "" for what's right as it is
RIGHT = {
    ("iliad", 1, "ἄειδε"): ("", "verb · present imperative active 2nd singular", ""),
    ("iliad", 1, "θεὰ"): ("", "noun · vocative feminine singular", ""),
    ("iliad", 1, "Πηληϊάδεω"): ("Πηληϊάδης", "proper name · genitive masculine singular", "son of Peleus: Achilles"),
    ("iliad", 2, "ἣ"): ("ὅς", "pronoun · nominative feminine singular", ""),
    ("iliad", 2, "μυρί’"): ("", "adjective · accusative neuter plural", ""),
    ("iliad", 2, "ἄλγε’"): ("", "noun · accusative neuter plural", ""),
    ("iliad", 3, "δ’"): ("", "conjunction", ""),
    ("iliad", 3, "ψυχὰς"): ("", "", "breath, life, soul"),
    ("iliad", 3, "προΐαψεν"): ("", "", "send forth, send untimely"),
    ("iliad", 4, "αὐτοὺς"): ("", "", "self; him, her, it, them"),
    ("iliad", 4, "ἑλώρια"): ("ἑλώριον", "noun · accusative neuter plural", "prey, spoil"),
    ("iliad", 4, "τεῦχε"): ("", "verb · imperfect indicative active 3rd singular", "make, build"),
    ("iliad", 5, "οἰωνοῖσί"): ("", "noun · dative masculine plural", "bird of prey; omen"),
    ("iliad", 5, "δ’"): ("", "conjunction", ""),
    ("iliad", 5, "ἐτελείετο"): ("", "verb · imperfect indicative passive 3rd singular", "fulfil, accomplish"),
    ("iliad", 5, "βουλή"): ("", "", "will, plan; council"),
    ("john", 1, "Ἐν"): ("", "preposition with the dative", "in, among"),
    ("john", 1, "ἀρχῇ"): ("", "noun · dative feminine singular", ""),
    ("john", 1, "πρὸς"): ("", "preposition with the accusative", "to, towards; with"),
    ("john", 2, "ἐν"): ("", "preposition with the dative", "in, among"),
    ("john", 2, "πρὸς"): ("", "preposition with the accusative", "to, towards; with"),
    ("john", 3, "δι’"): ("", "preposition with the genitive", "through, by"),
    ("john", 3, "αὐτοῦ"): ("", "", "self; him, her, it"),
    ("john", 3, "χωρὶς"): ("", "preposition with the genitive", "without, apart from"),
    ("john", 3, "οὐδὲ"): ("", "adverb", "not even; and not"),
    ("john", 3, "ἕν"): ("", "numeral · nominative neuter singular", ""),
    ("aeneid", 1, "que"): ("-que", "conjunction", "and"),
    ("aeneid", 1, "Troiae"): ("Trōia", "", "Troy, the city the Greeks destroyed"),
    ("aeneid", 1, "ab"): ("", "preposition with the ablative", "from, by"),
    ("aeneid", 2, "Italiam"): ("", "", "Italy"),
    ("aeneid", 2, "profugus"): ("", "", "fugitive, exiled"),
    ("aeneid", 2, "Lavinia"): ("Lāvīnius", "proper name · accusative neuter plural", "of Lavinium, the town Aeneas founded in Latium"),
    ("aeneid", 2, "que"): ("-que", "conjunction", "and"),
    ("aeneid", 2, "venit"): ("", "verb · perfect indicative active 3rd singular", ""),
    ("aeneid", 3, "multum"): ("multum", "adverb", "much, greatly"),
    ("aeneid", 3, "ille"): ("", "pronoun · nominative masculine singular", "that; he"),
    ("aeneid", 3, "iactatus"): ("", "", "throw, toss about"),
    ("aeneid", 3, "alto"): ("altum", "noun · ablative neuter singular", "the deep, the sea"),
    ("aeneid", 4, "vi"): ("", "", "force, violence; strength"),
    ("aeneid", 4, "superum"): ("superī", "noun · genitive masculine plural", "the gods above"),
    ("aeneid", 4, "memorem"): ("", "", "mindful, unforgetting"),
    ("aeneid", 4, "ob"): ("", "preposition with the accusative", "because of"),
}
ENTRY = 240                                              # letters of a dictionary's entry


def ranks(lang: str) -> dict[str, int]:
    """{a headword's key: its place among the commonest words}, by the shipped deck."""
    folder = os.path.join(RESOURCES, "decks", {"grc": "Greek Top 1000", "la": "Latin Top 1000"}[lang])
    out: dict[str, int] = {}
    for name in sorted(n for n in os.listdir(folder) if n.endswith(".tsv")):
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            for front, *_ in parse_card_text(f.read()):
                place = 1 + max(out.values(), default=0)
                for word in front.split(","):               # (ā, ab, abs)
                    out.setdefault(match_key(word.strip().split(" ")[0]), place)
    return out


def level(rank: int | None) -> int:
    """4 for a word that's known, down to 0 for one that has no card."""
    return next((n for n, most in ((4, KNOWN), (3, GROWING), (2, YOUNG), (1, LEARNING)) if rank and rank <= most), 0)


def feet(text: str, scansion: meter.Scansion | None) -> list[list]:
    """[[where a foot starts, where it ends, its marks]] of a line."""
    if scansion is None:
        return []
    out: list[list] = []
    for n, s in enumerate(scansion.syllables):
        if s.first_in_slot and (scansion.metre.feet or s.slot in scansion.metre.bars) or not out:
            out.append([s.onset, s.end, ""])
        out[-1][1] = s.end
        out[-1][2] += "×" if n == len(scansion.syllables) - 1 else meter.MARK[s.length]
    return out


def entry(lex: Lexicon, lang: str, lemma: str) -> str:
    """How the smaller dictionary's entry for just this headword begins."""
    its = next((e for e in lex.entries(lemma, lex.part(lang).SMALL) if e["head"].strip("-") == lemma.strip("-")), None)
    said = " ".join("".join(t for t, _ in lex.runs(its["id"])).split()).replace("!", "√") if its else ""
    return said if len(said) <= ENTRY else said[:said.rindex(" ", 0, ENTRY)].rstrip(" ,;:.—") + " …"


def main(data: str) -> None:
    """Read the lines and write them down."""
    lib, lex, store = Library(os.path.join(data, "library.db")), Lexicon(os.path.join(data, "lexicon.db")), Store(":memory:")
    vocab = Vocab(store, lib, lex)
    vocab.refresh()
    out, used = {"texts": []}, {k: v for k, v in RIGHT.items()}
    for name, urn, count in TEXTS:
        lang, passages, work = lang_of_urn(urn), lib.passages(urn), lib.work(urn)
        parsed = Parsed(lang, lib.lemmas(), lib.morphs(), lex.part(lang).morph, vocab.fixed)
        verse = any(p[2] == "l" for p in passages[:50])
        metres, rank = text_metres(passages, lang, verse, lib.lemmas(), (0, count), lib.morphs()), ranks(lang)
        its = {"id": name, "lang": lang, "title": work["title"], "title_own": work.get("title_grc") or "", "author": work["author"],
               "author_own": work.get("author_grc") or "", "lines": []}
        for i, (seq, cite, kind, text, toks) in enumerate(passages):
            if kind not in ("l", "p") or len(its["lines"]) == count:
                continue
            words, scansion = [], metres.scan(i, text)
            for was, now in SPELLED.items():
                text = text.replace(was, now)               # (as many letters as before)
            for start, end, lid, mid in toks:
                form = text[start:end]
                lemma, key, pos, feats, *_ = parsed.word(form, lid, mid, urn, seq, start)
                is_name = vocab.kind(lemma, pos) == "name"
                if is_name:
                    lemma = lex.name_of(lemma) or lemma
                line = int(cite.rsplit(".", 1)[-1])
                head, parse, gloss = used.pop((name, line, form), ("", "", ""))
                place = rank.get(key)
                if head:
                    lemma, is_name = head, parse.startswith("proper") if parse else is_name
                    place = rank.get(match_key(head.strip("-"))) or rank.get(match_key(head)) or place
                parse = parse or describe_morph(pos, feats, lang)
                gloss = gloss or (names.who(lemma, lex, form, urn, text[end:end + 40]) if is_name else lex.gloss(lemma))
                words.append({"at": [start, end], "lemma": lemma, "parse": parse, "gloss": re.sub(r"\s+(?=[,;])", "", gloss),
                              "level": None if is_name else level(place), "entry": entry(lex, lang, lemma)})
            its["lines"].append({"cite": str(line), "text": text, "words": words, "feet": feet(text, scansion)})
        out["texts"].append(its)
    if used:
        sys.exit(f"These aren't in the lines (any more): {sorted(used)}")
    new = scheduler.CardState()
    out["back"] = scheduler.preview(new, time.time(), 0.9, 15, None)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{OUT}: {os.path.getsize(OUT):,} bytes")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        main(sys.argv[1])
    except sqlite3.OperationalError as e:
        sys.exit(f"That folder can't be read: {e}")
