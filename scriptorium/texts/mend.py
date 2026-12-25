"""Headwords put right in Greek texts that are already imported, without reading them again: what the importer now
does for new ones. It goes by the words as they're printed, so it needs nothing but library.db.

- «τις» and «τίς» are told apart by their accents (lang/tis.py): the lemmatizer had put half of the one with the other;
- «ἑνός» and the other forms of «εἷς» go with it, not with «εἵς», which there isn't;
- a headword that's always written with a capital is a name, and gets one (Ἰάσων, not ἰάσων).

mend() is a step of texts/schema.py, run once on a library from before; capitals() is also run on each new text. So is
names(), a later step, which looks in the dictionaries too:

- a word written with a capital is a name, of two that differ only by that: Μῆδοι are the Medes, not counsels (μῆδος);
- ῥ’ is Homer's ἄρα: the lemmatizer had taken it for ῥαίνω, to sprinkle.
"""
from __future__ import annotations

import json
import sqlite3
from collections import Counter

from scriptorium.lang import tis
from scriptorium.lang.greek import APOSTROPHES, bare, match_key, nfc
from scriptorium.lang.lemmafix import CUT_SHORT, STARTS, Resolver

ONE = "εἷς"
NOT_ONE = "εἵς"                         # what the lemmatizer sometimes makes of ἑνός
ONES = {"ενοσ", "ενι", "ενα", "εν", "μια", "μιασ", "μιαν"}
REKEYED = "rekeyed"                     # in the meta table: [[headword before, headword now], …], for core/carry.py
READ = ("p", "l")                       # the passages whose words count: not speakers' names or headings


def _greek(db: sqlite3.Connection) -> list[str]:
    from scriptorium.lang.languages import lang_of_urn
    return [u for u, in db.execute("SELECT urn FROM works") if lang_of_urn(u) == "grc"]


def _words(db: sqlite3.Connection, urn: str) -> list[tuple]:
    """[(row id, seq, kind, text, words)] of a text's passages, in order."""
    return [(i, seq, kind, text, json.loads(toks)) for i, seq, kind, text, toks in db.execute(
        "SELECT id, seq, kind, text, toks FROM passages WHERE urn = ? ORDER BY seq", (urn,))]


def _headword_id(db: sqlite3.Connection, lemma: str, pos: str) -> int:
    row = db.execute("SELECT id FROM lemmas WHERE key = ?", (match_key(lemma),)).fetchone()
    return row[0] if row else db.execute("INSERT INTO lemmas (lemma, key, pos) VALUES (?, ?, ?)",
                                         (lemma, match_key(lemma), pos)).lastrowid


def _move(db: sqlite3.Connection, urn: str, changed: Counter) -> None:
    """Count forms as something else: {(form, headword before, part of speech before, headword now, part of speech
    now): how many}."""
    for (form, was, pos, now, its_pos), n in changed.items():
        db.execute("UPDATE work_forms SET count = count - ? WHERE urn = ? AND lemma_id = ? AND form_key = ? "
                   "AND pos = ?", (n, urn, was, form, pos))
        if not db.execute("UPDATE work_forms SET count = count + ? WHERE urn = ? AND lemma_id = ? AND form_key = ? "
                          "AND pos = ?", (n, urn, now, form, its_pos)).rowcount:
            db.execute("INSERT INTO work_forms VALUES (?, ?, ?, ?, ?)", (urn, now, form, its_pos, n))
    db.execute("DELETE FROM work_forms WHERE urn = ? AND count <= 0", (urn,))


def mend(db: sqlite3.Connection) -> None:
    """Put right the headwords of every Greek text in the library. Harmless when there's nothing to put right, so it
    can be run twice. The caller has a transaction open."""
    key_of = {i: k for i, k in db.execute("SELECT id, key FROM lemmas")}
    pos_of = {i: p for i, p in db.execute("SELECT id, pos FROM morphs")}
    ours = {match_key(tis.SOMEONE), match_key(tis.WHO)}
    ids: dict[str, int] = {}
    moved = False
    for urn in _greek(db):
        passages = _words(db, urn)
        changed: Counter = Counter()
        for n, (row, _, kind, text, words) in enumerate(passages):
            hits = []
            for w in words:
                form = bare(text[w[0]:w[1]])
                if form in tis.FORMS or form == "τιν":
                    hits.append(w)
                elif form in ONES and key_of.get(w[2]) == NOT_ONE:
                    hits.append(w)
            if not hits:
                continue
            # (with the passages on either side: a line of verse goes on from the last)
            before = passages[n - 1][3] + "\n" if n and passages[n - 1][2] in READ else ""
            after = "\n" + passages[n + 1][3] if n + 1 < len(passages) and passages[n + 1][2] in READ else ""
            whole, at = before + text + after, len(before)
            touched = False
            for w in hits:
                was = key_of.get(w[2])
                if was == NOT_ONE:
                    now = ONE
                else:
                    now = tis.settled(whole, at + w[0], at + w[1], was or "")
                if now is None or match_key(now) == was:
                    continue
                if now not in ids:
                    ids[now] = _headword_id(db, now, "NUM" if now == ONE else "PRON")
                    key_of[ids[now]] = match_key(now)
                pos = pos_of.get(w[3], "")
                changed[(match_key(text[w[0]:w[1]]), w[2], pos, ids[now], pos)] += 1
                w[2] = ids[now]
                touched = True
            if touched:
                db.execute("UPDATE passages SET toks = ? WHERE id = ?",
                           (json.dumps(words, separators=(",", ":")), row))
        if changed:
            _move(db, urn, changed)
            moved = True
    db.execute("UPDATE lookup SET lemma = ? WHERE lemma = ?", (tis.SOMEONE, nfc("τὶς")))
    if moved:
        one, two = sorted(ours)
        db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)",
                   (REKEYED, json.dumps([[one, two], [two, one], [NOT_ONE, match_key(ONE)]], ensure_ascii=False)))
    capitals(db)


def names(db: sqlite3.Connection, resolver: Resolver) -> None:
    """Put right, in every Greek text of the library, the names that were taken for an ordinary word, and ῥ’. Like mend(),
    it can be run twice, in a transaction of the caller's."""
    lemma_of = {i: l for i, l in db.execute("SELECT id, lemma FROM lemmas")}
    parses = {i: (p, f) for i, p, f in db.execute("SELECT id, pos, feats FROM morphs")}
    number = {its: i for i, its in parses.items()}

    def parse(pos: str, feats: str) -> int:
        if (pos, feats) not in number:
            number[(pos, feats)] = i = db.execute("INSERT INTO morphs (pos, feats) VALUES (?, ?)", (pos, feats)).lastrowid
            parses[i] = (pos, feats)
        return number[(pos, feats)]

    for urn in _greek(db):
        changed: Counter = Counter()
        last = ""
        for row, _, kind, text, words in _words(db, urn):
            if kind not in READ:
                continue
            touched = False
            for w in words:
                form = text[w[0]:w[1]]
                pos, feats = parses.get(w[3], ("", ""))
                now = w[2], pos, feats
                if form[-1:] in APOSTROPHES and bare(form) in CUT_SHORT:
                    now = _headword_id(db, *CUT_SHORT[bare(form)]), CUT_SHORT[bare(form)][1], ""
                elif form[:1].istitle() and pos != "PROPN" and resolver.name_for(
                        form, _small(lemma_of.get(w[2], "")), (last + text[:w[0]])[-4:]):
                    now = w[2], "PROPN", feats          # (the two are one headword to a library, told apart by this)
                if now != (w[2], pos, feats):
                    changed[(match_key(form), w[2], pos, *now[:2])] += 1
                    w[2], w[3], touched = now[0], parse(*now[1:]), True
            if touched:
                db.execute("UPDATE passages SET toks = ? WHERE id = ?", (json.dumps(words, separators=(",", ":")), row))
            last = text + "\n"                          # (a line of verse goes on from the last)
        _move(db, urn, changed)


def _small(lemma: str) -> str:
    return lemma[:1].lower() + lemma[1:]


def capitals(db: sqlite3.Connection, urn: str | None = None) -> None:
    """Give a capital to the headwords these texts always write with one, wherever they stand in the sentence: the text
    just saved, or every one. A headword other texts have too is left as it is when it's one text's word against
    theirs. And a word some text spelled like a name, that this one uses as an ordinary word, loses it."""
    heads = {i: l for i, l in db.execute("SELECT id, lemma FROM lemmas")}
    big: Counter = Counter()
    small: Counter = Counter()
    for u in [urn] if urn else _greek(db):
        for _, _, kind, text, words in _words(db, u):
            if kind not in READ:
                continue
            for start, _, lemma, _ in words:
                if not text[start:start + 1].istitle():         # (isupper() says no to ᾍ)
                    small[lemma] += 1
                elif not STARTS.search(text, max(0, start - 4), start):
                    big[lemma] += 1
    elsewhere = set()
    if urn:
        elsewhere = {i for i, in db.execute("SELECT DISTINCT lemma_id FROM work_forms WHERE urn != ?", (urn,))}
    for i in big.keys() | small.keys():
        lemma = heads.get(i, "")
        if lemma[:1].islower() and big[i] > 9 * small[i] and i not in elsewhere:
            lemma = lemma[0].title() + lemma[1:]        # (title, not upper: ᾅδης is ᾍδης, not ἍΙδης)
        elif urn and lemma[:1].istitle() and small[i] > 9 * big[i]:
            lemma = lemma[0].lower() + lemma[1:]
        else:
            continue
        db.execute("UPDATE lemmas SET lemma = ? WHERE id = ?", (nfc(lemma), i))
