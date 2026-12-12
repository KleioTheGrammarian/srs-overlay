"""Every place a card's word occurs in your texts, and the sentence around each: what the
Cards page's "Find in texts" shows (places_window.py).

A word here is what the reader links to a card (vocab.py): a headword ("L:λογοσ") finds
every form of it, a form counted as a word of its own ("F:ειμι|εστι") just that form. Your
headword fixes in the reader count, and names are left out. The sentences are cut the way
the reader's "Copy sentence" cuts them (reader.sentence_around).

search() reads the library with a connection of its own, so it can run in the background;
nothing here touches Tk.
"""
from __future__ import annotations

import bisect
import json
import sqlite3
import threading
from dataclasses import dataclass, field

from greek import match_key
from library import NOT_WORDS
from reader import paginate, sentence_around, shorten
from vocab import norm_form, parse_unit

LIMIT = 2000            # sentences listed for all texts at once; one text lists all of its own
SKIP_POS = NOT_WORDS | {"PROPN", "X"}       # not counted as words in the reader either


@dataclass
class Place:
    """One sentence with the word in it."""
    urn: str
    pidx: int               # the passage (its index in Library.passages) the word is in
    start: int              # where the word starts in that passage (the first, if it's there twice)
    form: str               # the word as it's written there
    sentence: str           # the sentence, shortened like the reader's "Copy sentence"
    cite: str
    words: list = field(default_factory=list)       # [(start, end)] of the word in sentence

    def text(self, brackets: bool = True) -> str:
        return bracketed(self.sentence, self.words) if brackets else self.sentence


def bracketed(sentence: str, words) -> str:
    """The sentence with each (start, end) of words in [brackets]."""
    out = sentence
    for s, e in sorted(words, reverse=True):
        out = f"{out[:s]}[{out[s:e]}]{out[e:]}"
    return out


def search(path: str, unit: str, lemmas: dict, morphs: dict, fixes: dict | None = None,
           fixes_here: dict | None = None, urns: list[str] | None = None, limit: int | None = LIMIT,
           stop: threading.Event | None = None):
    """Look for a word in the library at path, text by text (by author and title). Yields
    ("place", Place) for each sentence, the first `limit` of them, ("work", urn, n) after
    each text with the word in it, n being how often it's there (counted in full, past the
    limit too), and last ("more",) if there were more sentences than the limit. urns: just
    these texts. lemmas and morphs are the library's
    (Library.lemmas(), Library.morphs()); fixes and fixes_here are Vocab's."""
    key, form = parse_unit(unit)
    if not key:
        return
    fixes, fixes_here = fixes or {}, fixes_here or {}
    # your fixes: a form's headword everywhere, (form key, the lemmatizer's key) -> (key, pos);
    # one word's, urn -> {(passage seq, letter): (key, pos)}
    moved = {(fk, ok): (match_key(lemma), pos) for (fk, ok), (lemma, pos) in fixes.items()}
    moved_from = {ok for _, ok in moved}
    here: dict[str, dict] = {}
    for (u, seq, at), (lemma, pos, *_) in fixes_here.items():
        here.setdefault(u, {})[(seq, at)] = (match_key(lemma), pos)
    # the lemmatizer's headwords whose words can turn out to be this one
    wanted = {lid for lid, (_, k, _) in lemmas.items()
              if k == key or k in moved_from}
    db = sqlite3.connect(path, timeout=15)
    try:
        db.execute("PRAGMA query_only = 1")
        have = set()
        ids = sorted(wanted)
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            have.update(u for (u,) in db.execute(
                f"SELECT DISTINCT urn FROM work_forms WHERE lemma_id IN ({','.join('?' * len(chunk))})", chunk))
        have.update(u for u, places in here.items() if any(k == key for k, _ in places.values()))
        if urns is not None:
            have &= set(urns)
        order = [u for (u,) in db.execute(
            "SELECT urn FROM works ORDER BY author COLLATE NOCASE, title COLLATE NOCASE, urn")]
        shown, more = 0, False
        for urn in order:
            if urn not in have:
                continue
            if stop is not None and stop.is_set():
                return
            passages = [(seq, cite or "", kind, text, toks) for seq, cite, kind, text, toks in db.execute(
                "SELECT seq, cite, kind, text, toks FROM passages WHERE urn=? ORDER BY seq", (urn,))]
            try:
                sections: dict[int, list] = {}
                for seq, at, n in db.execute("SELECT seq, at, n FROM sections WHERE urn=? ORDER BY seq, at",
                                             (urn,)):
                    sections.setdefault(seq, []).append((at, n))
            except sqlite3.OperationalError:            # a library from before sections were kept
                sections = {}
            pages = paginate(passages)
            page_starts = [a for a, _ in pages]
            fixed_here = here.get(urn, {})
            count = 0
            group = None            # [Place, its sentence's span] being filled

            def close():
                nonlocal shown, more
                if group is None:
                    return None
                if limit is not None and shown >= limit:
                    more = True
                    return None
                p = group[0]
                p.sentence, p.words = shorten(p.sentence, p.words)
                shown += 1
                return ("place", p)

            for pidx, (seq, cite, kind, text, toks) in enumerate(passages):
                if stop is not None and stop.is_set():
                    return
                if kind not in ("p", "l"):
                    continue
                for s0, e0, lid, mid in json.loads(toks):
                    f = fixed_here.get((seq, s0)) if fixed_here else None
                    if f is None:
                        if lid not in wanted:
                            continue
                        _, lk, lpos = lemmas[lid]
                        pos = (morphs.get(mid) or ("", ""))[0] or lpos
                        if lk in moved_from:
                            lk, pos = moved.get((match_key(text[s0:e0]), lk), (lk, pos))
                    else:
                        lk, pos = f
                    if lk != key or pos in SKIP_POS:
                        continue
                    word = text[s0:e0]
                    if form is not None and norm_form(word) != form:
                        continue
                    count += 1
                    if limit is not None and shown >= limit:
                        more = True             # past the limit: counted, not shown
                        continue
                    bounds = pages[bisect.bisect_right(page_starts, pidx) - 1]
                    sent, at, where, span = sentence_around(passages, pidx, s0, e0 - s0, bounds, sections)
                    if group is not None and group[1] == span:
                        group[0].words.append((at, at + e0 - s0))       # twice in one sentence
                        continue
                    ev = close()
                    if ev:
                        yield ev
                    group = [Place(urn, pidx, s0, word, sent, where, [(at, at + e0 - s0)]), span]
            ev = close()
            if ev:
                yield ev
            if count:
                yield ("work", urn, count)
        if more:
            yield ("more",)
    finally:
        db.close()
