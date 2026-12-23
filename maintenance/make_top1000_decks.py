"""Write the decks Scriptorium ships with: resources/decks/Greek Top 1000 and resources/decks/Latin Top 1000.

    python -m maintenance.make_top1000_decks --corpus <library.db>

Each is a hundred words a deck, commonest first: the dictionary form on the
front, the meaning on the back. New copies of Scriptorium import them on first
start (see core/shipped_decks.py).

Latin: the Dickinson College Commentaries Latin Core Vocabulary, all 997 words
(CC BY-SA), straight from its page. latin.db keeps one row per spelling, so it
has lost one of each pair of homographs (līber free / liber book, os bone /
ōs mouth); this doesn't use it.

Greek: words 1-524 are the DCC Greek Core Vocabulary (Christopher Francese,
2014, CC BY-SA), with its dictionary forms and meanings. Words 525-1000 are the
next commonest headwords in CORPUS below, 54 works in six kinds of Greek, each
kind counting the same however long its works are, and only words found in at
least four of the six (so Homer's or the New Testament's own words don't get
in). Names are left out, and so are spellings of words the DCC list has (SKIP).
Their cards are in greek_top1000_meanings.tsv, written for this deck and checked
against LSJ and Middle Liddell (the dictionaries' own one-line glosses are too
rough for cards); a word missing from it gets one from the dictionaries, with
its endings and article, and is listed when this runs.

The corpus is a library.db with those works read by OdyCy. To make one (a few
hours; it doesn't touch your own library when SCRIPTORIUM_DATA points elsewhere):

    set SCRIPTORIUM_DATA=C:\\somewhere\\new\\data          (with lexicon.db and morph.db copied in)
    <OdyCy's python> -m scriptorium.tools.build_library --engine odycy --works-file urns.txt

where urns.txt is what `python -m maintenance.make_top1000_decks --urns` prints.
"""
from __future__ import annotations

import argparse
import html
import os
import re
import shutil
import sqlite3
import sys
import unicodedata
import urllib.request
from collections import defaultdict

from scriptorium import paths
from scriptorium.lang.greek import headword_from_card, nfc
from scriptorium.lang.languages import bare, match_key
from scriptorium.lang.latin import tidy_card

DCC_GREEK = "https://dcc.dickinson.edu/greek-core-list"
DCC_LATIN = "https://dcc.dickinson.edu/latin-core-list1"
PER_DECK = 100
SIZE = 1000
MIN_KINDS = 4                   # a word past the DCC list must be found in this many kinds of Greek

CORPUS = {
    "history": "tlg0016.tlg001 tlg0003.tlg001 tlg0032.tlg006 tlg0032.tlg001 tlg0032.tlg002 "
               "tlg0007.tlg047 tlg0007.tlg045 tlg0074.tlg001",
    "philosophy": "tlg0059.tlg030 tlg0059.tlg004 tlg0059.tlg023 tlg0059.tlg002 tlg0059.tlg011 "
                  "tlg0059.tlg022 tlg0059.tlg024 tlg0086.tlg010 tlg0086.tlg035 tlg0557.tlg002",
    "oratory": "tlg0014.tlg018 tlg0014.tlg019 tlg0014.tlg021 tlg0540.tlg001 tlg0540.tlg012 "
               "tlg0540.tlg013 tlg0540.tlg002 tlg0540.tlg024 tlg0010.tlg011 tlg0010.tlg019 "
               "tlg0026.tlg003 tlg0027.tlg001",
    "epic": "tlg0012.tlg001 tlg0012.tlg002 tlg0020.tlg001 tlg0020.tlg002",
    "drama": "tlg0085.tlg005 tlg0085.tlg003 tlg0011.tlg004 tlg0011.tlg002 tlg0011.tlg003 "
             "tlg0006.tlg003 tlg0006.tlg005 tlg0006.tlg016 tlg0019.tlg003 tlg0019.tlg009 tlg0019.tlg006",
    "koine": "tlg0031.tlg001 tlg0031.tlg003 tlg0031.tlg004 tlg0031.tlg005 tlg0031.tlg006 "
             "tlg0527.tlg001 tlg0062.tlg012 tlg0062.tlg066 tlg0062.tlg068",
}
GENRE = {f"urn:cts:greekLit:{w}": g for g, ws in CORPUS.items() for w in ws.split()}
NOT_WORDS = {"PUNCT", "SYM", "SPACE", "X", "PROPN", ""}

# the DCC Greek page's slips and its one row written out as prose
GREEK_FRONTS = {
    "ἡμέτερος ἡμετέρα ἡμέτρον": "ἡμέτερος, ἡμετέρα, ἡμέτερον",
    "οἴομαι or οἶμαι, οἰήσομαι, impf. ᾤμην, aor. ᾠήθην": "οἴομαι (or οἶμαι), οἰήσομαι, impf. ᾤμην, aor. ᾠήθην",
    "ναός (νεώς) ναοῦ (νεώ), ὁ": "ναός, ναοῦ, ὁ (Attic νεώς, νεώ)",
    "ἵστημι στήσω will set, ἔστησα set, caused to stand, 2 aor. ἔστην stood, ἕστηκα stand, plup. "
    "εἱστήκη stood, ἐστάθην stood":
        "ἵστημι, στήσω, ἔστησα, 2 aor. ἔστην, ἕστηκα, plup. εἱστήκη, ἐστάθην",
}
GREEK_BACKS = {
    "ἵστημι": "make stand, set up (στήσω will set, ἔστησα set, caused to stand); "
              "stand (2 aor. ἔστην stood, ἕστηκα stand, plup. εἱστήκη stood, ἐστάθην stood)",
}
LATIN_BACKS = {"fore": "will be, to be going to be (future infinitive of sum, = futūrum esse)"}
CREDIT = {
    "Greek": ("# Greek Top 1000 for Scriptorium. Words 1-524: Christopher Francese, Greek Core Vocabulary, "
              "Dickinson College Commentaries (2014), " + DCC_GREEK + ", CC BY-SA. Words 525-1000: ranked by "
              "frequency in 54 Perseus texts (Perseus Digital Library, CC BY-SA), their cards written for "
              "Scriptorium. This deck: CC BY-SA 4.0."),
    "Latin": ("# Latin Top 1000 for Scriptorium. Latin Core Vocabulary, Dickinson College Commentaries, "
              + DCC_LATIN + ", CC BY-SA. This deck: CC BY-SA 4.0."),
}
MEANINGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "greek_top1000_meanings.tsv")
# past the DCC list: names, forms the lemmatizer gives as headwords, and other spellings
# of words the DCC list has (ζάω, νοῦς, δέδοικα, χράομαι, πράσσω, σῴζω, καταλείπω, ὅμοιος, φίλος)
SKIP = {match_key(w) for w in (
    "ἑλένη μῆδος ὅμηρος ᾅδης ἀφεστήξω τουτί οὑτοσί ζῶ νόος δείδω χράω πράττω σώζω "
    "καταλιμπάνω ὁμοῖος φίλτατος ἱερόν καλῶς ὁμοίως").split()}
GREEK = r"[\u0370-\u03ff\u1f00-\u1fff]"
GREEK_WORD = rf"{GREEK}[\u0370-\u03ff\u1f00-\u1fff\u0300-\u036f’']*"


# ---------------------------------------------------------------- sources

def source(name: str, url: str, also: str | None = None) -> str:
    folder = os.path.join(paths.data_dir(), "sources", "decks")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    if not os.path.exists(path):
        if also and os.path.exists(also):
            shutil.copy2(also, path)
        else:
            print(f"Downloading {url}")
            req = urllib.request.Request(url, headers={"User-Agent": "Scriptorium deck builder"})
            with urllib.request.urlopen(req, timeout=60) as r, open(path + ".part", "wb") as f:
                f.write(r.read())
            os.replace(path + ".part", path)
    return path


def dcc_rows(path: str) -> list[tuple[str, str, str, int]]:
    """(headword, definition, part of speech, rank) for each word of a DCC core list page."""
    with open(path, encoding="utf-8") as f:
        s = f.read()
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", s, re.S):
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
                 for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(cells) >= 5 and cells[4].isdigit() and cells[0]:
            out.append((nfc(cells[0]), nfc(cells[1]), cells[2], int(cells[4])))
    out.sort(key=lambda r: r[3])
    return out


def clean(text: str) -> str:
    """One line, no tabs, no straight double quotes (the card file is tab-separated)."""
    text = text.replace("ʼ", "’").replace("\"", "”")
    return " ".join(text.split())


# ---------------------------------------------------------------- Latin

def latin_cards() -> list[tuple[str, str]]:
    path = source("dcc_latin.html", DCC_LATIN, os.path.join(paths.data_dir(), "sources", "latin", "dcc_core.html"))
    cards = []
    for head, gloss, _, _ in dcc_rows(path):
        words = head.split()
        parts = []
        for w in words:                         # 'cōnsequor -sequī -secūtus sum'
            if w == "sum" and parts:
                parts[-1] += " sum"
            else:
                parts.append(w)
        front = clean(tidy_card(", ".join(parts)))
        back = clean(gloss or LATIN_BACKS.get(words[0], ""))
        if back:
            cards.append((front, back))
    return cards


# ---------------------------------------------------------------- Greek

MISPRINTS = {"πεμπτός, -ή, -όν": "πέμπτος, -η, -ον", "ἔνατος, -α, -ον": "ἔνατος, -η, -ον"}


def greek_front(head: str) -> str:
    """'χαλεπός –ή –όν' → 'χαλεπός, -ή, -όν';  'βουλή βουλῆς, ἡ' → 'βουλή, βουλῆς, ἡ'."""
    head = GREEK_FRONTS.get(head, head)
    head = re.sub(r"\s*[–—]\s*(?=" + GREEK + ")", ", -", head)        # endings
    head = re.sub(rf"({GREEK_WORD}) (?={GREEK})", r"\1, ", head)        # words side by side
    return MISPRINTS.get(clean(head), clean(head))


def greek_back(head: str, gloss: str) -> str:
    gloss = re.sub(r"\s*→\s*", "; see ", gloss)
    return clean(GREEK_BACKS.get(head.split(",")[0].split()[0], gloss))


def short_gloss(gloss: str, limit: int = 55) -> str:
    """The first few senses of a dictionary gloss: 'to send, despatch, to send forth or
    away, dismiss' → 'to send, despatch, to send forth or away'."""
    gloss = re.sub(r"\s+", " ", gloss).strip(" ,;:.")
    out = ""
    for part in [p.strip() for p in re.split(r"[,;]\s+", gloss) if p.strip()]:
        if out and len(out) + len(part) > limit:
            break
        out = f"{out}, {part}" if out else part
    return out


def corpus_counts(db_path: str):
    """(lemma key → kind → count, kind → words, lemma key → headword, lemma key → part of
    speech → count) from a library.db. Names (PROPN) are counted only in the last."""
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    have = {r[0] for r in db.execute("SELECT urn FROM works")}
    missing = [u for u in GENRE if u not in have]
    if missing:
        sys.exit(f"The corpus lacks {len(missing)} of its works ({', '.join(missing[:3])}…): "
                 "see --urns and this file's notes.")
    counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    totals: dict[str, int] = defaultdict(int)
    heads: dict[str, str] = {}
    pos_of: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for urn, lemma, key, pos, n in db.execute(
            "SELECT f.urn, l.lemma, l.key, f.pos, f.count FROM work_forms f JOIN lemmas l ON l.id = f.lemma_id"):
        kind = GENRE.get(urn)
        if kind is None or not re.search(GREEK, lemma):
            continue
        pos_of[key][pos] += n
        if pos in NOT_WORDS:
            continue
        counts[key][kind] += n
        totals[kind] += n
        heads.setdefault(key, lemma)
    return counts, totals, heads, pos_of


def read_meanings() -> dict[str, tuple[str, str]]:
    """Greek words 525-1000: lemma key → (front, meaning), written for this deck
    (greek_top1000_meanings.tsv: headword, front or empty, meaning)."""
    out = {}
    if os.path.exists(MEANINGS):
        with open(MEANINGS, encoding="utf-8") as f:
            for line in f:
                if line.strip() and not line.startswith("#"):
                    head, front, meaning = (line.rstrip("\n").split("\t") + ["", ""])[:3]
                    out[match_key(nfc(head))] = (nfc(front), nfc(meaning))
    return out


def greek_cards(corpus: str) -> tuple[list[tuple[str, str]], int]:
    from scriptorium.texts.dictionaries import Lexicon
    lex = Lexicon(os.path.join(paths.data_dir(), "lexicon.db")).grc
    if not lex.available:
        sys.exit("Build the Greek dictionaries first: python -m scriptorium.tools.build_lexicon")
    rows = dcc_rows(source("dcc_greek.html", DCC_GREEK))
    cards, taken, missing = [], set(), []
    for head, gloss, _, _ in rows:
        cards.append((greek_front(head), greek_back(head, gloss)))
        enclitic = "enclitic" in head + gloss
        for w in re.findall(GREEK_WORD, head):          # ἐγώ's row has ἡμεῖς too, νοῦς's νόος
            taken.add(match_key(w))
            if enclitic and not re.search("[\u0301\u0300\u0342]", unicodedata.normalize("NFD", w)):
                taken.add("bare:" + bare(w))            # ποτε (enclitic) is ποτέ too
    n_dcc = len(cards)

    counts, totals, heads, pos_of = corpus_counts(corpus)
    meanings = read_meanings()
    score = {}
    for key, by_kind in counts.items():
        if sum(1 for k in CORPUS if by_kind.get(k, 0) >= 2) >= MIN_KINDS:
            score[key] = sum(by_kind.get(k, 0) / totals[k] for k in CORPUS) / len(CORPUS)
    for key in sorted(score, key=score.get, reverse=True):
        if len(cards) >= SIZE:
            break
        lemma = heads[key]
        if key in taken or "bare:" + bare(lemma) in taken or lemma[:1].isupper() or key in SKIP:
            continue
        pos = pos_of[key]
        if pos.get("PROPN", 0) > 0.2 * sum(pos.values()):
            continue                                    # mostly a name (λακεδαιμόνιος)
        entries = [e for e in lex.entries(lemma) if match_key(e["head"]) == key]
        mine = meanings.get(key)
        if mine:
            front, gloss = mine
        elif not entries or all(e["head"][:1].isupper() for e in entries):
            continue                                    # not in the dictionaries, or a name (ἕκτωρ)
        else:                                           # (not written yet: the dictionary's own)
            gloss = next((short_gloss(e["gloss"]) for d in ("ml", "lsj") for e in entries
                          if e["dict"] == d and e["gloss"] and not e["gloss"].startswith("see ")), "")
            front = ""
            missing.append(lemma)
        if not gloss:
            continue
        if not front:
            word = max(pos, key=lambda p: pos[p] if p not in NOT_WORDS else -1)
            front = dictionary_front(lex, entries, word) if entries else lemma
        taken.add(key)
        cards.append((clean(front), clean(gloss)))
    if missing:
        print(f"  {len(missing)} words have no meaning in {os.path.basename(MEANINGS)} yet, so they have "
              f"the dictionary's: {', '.join(missing[:40])}")
    return cards, n_dcc


def dictionary_front(lex, entries: list[dict], pos: str) -> str:
    """'λέων, -οντος, ὁ', 'πυκνός, -ή, -όν', or the headword (verbs and the rest)."""
    head = next((e["head"] for e in entries if e["dict"] == "ml"), entries[0]["head"])
    for e in sorted(entries, key=lambda e: e["dict"] != "ml"):   # Middle Liddell's 'οντος, ὁ', else LSJ's 'οντος|ὁ'
        parts = [x.strip() for x in (e["forms"] or "").replace("|", ",").split(",") if x.strip()]
        arts = [x for x in parts if x in ("ὁ", "ἡ", "τό", "ὁ/ἡ", "ἡ/ὁ")]
        ends = [x for x in parts if x not in arts and re.fullmatch(rf"{GREEK_WORD}", x) and len(x) <= 6]
        if pos == "NOUN" and arts:
            return f"{head}, -{ends[0]}, {arts[0]}" if ends else f"{head}, {arts[0]}"
        if pos == "ADJ" and ends and not arts:
            return f"{head}, " + ", ".join(f"-{x}" for x in ends[:2])
    return head


# ---------------------------------------------------------------- writing

def write(lang: str, cards: list[tuple[str, str]]) -> str:
    name = f"{lang} Top 1000"
    out_dir = os.path.join(paths.RESOURCES, "decks", name)
    os.makedirs(out_dir, exist_ok=True)
    for old in os.listdir(out_dir):
        if old.endswith(".tsv"):
            os.remove(os.path.join(out_dir, old))
    for n in range(0, len(cards), PER_DECK):
        part = cards[n:n + PER_DECK]
        deck = f"{name}::{n + 1}–{n + len(part)}"
        with open(os.path.join(out_dir, f"{lang.lower()}_{n + 1:04d}-{n + len(part):04d}.tsv"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write(CREDIT[lang] + "\nfront\tback\tdeck\n")
            for front, back in part:
                f.write(f"{front}\t{back}\t{deck}\n")
    return out_dir


def check_greek(cards: list[tuple[str, str]]):
    """Every Greek front should name a headword the dictionaries have."""
    from scriptorium.texts.dictionaries import Lexicon
    lex = Lexicon(os.path.join(paths.data_dir(), "lexicon.db"))
    bad = []
    for front, _ in cards:
        head, _ = headword_from_card(front)
        if head is None or not lex.known(head):
            bad.append(front)
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--corpus", help="a library.db with the CORPUS works read by OdyCy (for Greek 525-1000)")
    ap.add_argument("--urns", action="store_true", help="print the corpus's works, one URN a line")
    ap.add_argument("--only", choices=["greek", "latin"])
    a = ap.parse_args()
    if a.urns:
        print("\n".join(GENRE))
        return
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if a.only != "greek":
        cards = latin_cards()
        print(f"Latin: {len(cards)} words → {write('Latin', cards)}")
    if a.only != "latin":
        if not a.corpus:
            sys.exit("Greek needs --corpus (see this file's notes).")
        cards, n_dcc = greek_cards(a.corpus)
        print(f"Greek: {len(cards)} words ({n_dcc} from DCC) → {write('Greek', cards)}")
        bad = check_greek(cards)
        if bad:
            print(f"  {len(bad)} fronts without a known headword: " + "; ".join(bad[:20]))


if __name__ == "__main__":
    main()
