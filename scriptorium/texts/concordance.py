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

from scriptorium.core.vocab import norm_form, parse_unit
from scriptorium.lang.languages import match_key
from scriptorium.texts.library import NOT_WORDS
from scriptorium.texts.passages import paginate, sentence_around, shorten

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
        """The sentence, with the word in [brackets] or without them."""
        return bracketed(self.sentence, self.words) if brackets else self.sentence


def bracketed(sentence: str, words) -> str:
    """The sentence with each (start, end) of words in [brackets]."""
    out = sentence
    for s, e in sorted(words, reverse=True):
        out = f"{out[:s]}[{out[s:e]}]{out[e:]}"
    return out


class Gatherer:
    """Puts words found one after another together into sentences: a word that's in one
    sentence twice is one Place. Give it a text, add() the words found there in order, and
    end(); each may hand back a ("place", Place) that's finished."""

    def __init__(self, limit: int | None):
        self.limit, self.shown, self.more = limit, 0, False
        self.count = 0              # words found in this text, listed or not
        self._group = None          # [Place, its sentence's span] being filled

    def text(self, urn: str, passages: list, sections: dict):
        """Start on another text: its passages (Library.passages) and where its sections begin. Call end() for
        the one before first."""
        self.urn, self.passages, self.sections = urn, passages, sections
        self.pages = paginate(passages)
        self._starts = [a for a, _ in self.pages]
        self.count, self._group = 0, None

    @property
    def full(self) -> bool:
        """Whether as many sentences as the limit allows have been found. The rest are only counted."""
        return self.limit is not None and self.shown >= self.limit

    def add(self, pidx: int, s0: int, e0: int):
        """A word found, from s0 to e0 in passage pidx. Returns the sentence before it, as ("place", Place),
        when this word begins a new one, and None otherwise."""
        self.count += 1
        if self.full:
            self.more = True            # past the limit: counted, not shown
            return None
        bounds = self.pages[bisect.bisect_right(self._starts, pidx) - 1]
        sent, at, where, span = sentence_around(self.passages, pidx, s0, e0 - s0, bounds, self.sections)
        if self._group is not None and self._group[1] == span:
            self._group[0].words.append((at, at + e0 - s0))         # twice in one sentence
            return None
        done = self.end()
        self._group = [Place(self.urn, pidx, s0, self.passages[pidx][3][s0:e0], sent, where,
                             [(at, at + e0 - s0)]), span]
        return done

    def end(self):
        """Finish the sentence being gathered and return it as ("place", Place), or None if there is none or
        the limit is reached."""
        if self._group is None:
            return None
        if self.full:
            self.more = True
            return None
        p, self._group = self._group[0], None
        p.sentence, p.words = shorten(p.sentence, p.words)
        self.shown += 1
        return ("place", p)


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
        found = Gatherer(limit)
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
            found.text(urn, passages, sections)
            fixed_here = here.get(urn, {})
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
                    ev = found.add(pidx, s0, e0)
                    if ev:
                        yield ev
            ev = found.end()
            if ev:
                yield ev
            if found.count:
                yield ("work", urn, found.count)
        if found.more:
            yield ("more",)
    finally:
        db.close()
