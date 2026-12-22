"""Giving texts their level: imported ones from all their words, the catalog's from the start of each file."""
from __future__ import annotations

import time

from scriptorium.importing.download import fetch, log
from scriptorium.importing.lemmatizers import Lookup
from scriptorium.importing.sources import SAMPLE_BYTES, SOURCES, SOURCE_LANG
from scriptorium.importing.tei import parse_tei
from scriptorium.importing.writer import LibraryWriter
from scriptorium.lang import grade
from scriptorium.lang.greek import WORD_RE
from scriptorium.lang.languages import lang_of_urn, match_key, word_re
from scriptorium.lang.lemmafix import Morph

MORE_BYTES = 480_000            # how much is read of a text with fewer words than this in its first SAMPLE_BYTES: notes
ENOUGH_WORDS = 2500             # and variant readings can take up most of a file (Gellius, Lucan, the Frogs). With more
#                                 words than this, reading on hardly changes a level, except for the worse: Pliny's
#                                 Natural History starts with a table of contents as long as a book
NOT_COUNTED = {"PROPN", "PUNCT", "SYM", "SPACE", ""}


def grade_keys(text: str, lookup: Lookup, morph: Morph | None, core: set[str]) -> list[str]:
    """Headword keys of the words that count towards a text's level, from the
    lookup table (Morpheus for spellings it doesn't know); names left out."""
    keys = []
    for m in WORD_RE.finditer(text):
        w = m.group()
        rec = lookup.find(w)
        if rec:
            if rec[1] not in NOT_COUNTED and not rec[0][:1].isupper():
                keys.append(match_key(rec[0]))
            continue
        heads = [h for h, _ in morph.headwords(w)] if morph is not None and morph.available else []
        common = [match_key(h) for h in heads if not h[:1].isupper()]
        if common:
            keys.append(next((k for k in common if k in core), common[0]))
        elif not heads and not w[:1].isupper():
            keys.append(match_key(w))           # unknown everywhere: a rare word
    return keys


def grade_keys_latin(text: str, lem, core: set[str]) -> list[str]:
    """grade_keys for Latin, with the Latin lemmatizer."""
    keys = []
    for row in next(iter(lem.lemmatize([text])), []):
        _, _, form, lemma, pos, _ = row
        if pos not in NOT_COUNTED and lemma and not lemma[:1].isupper():
            keys.append(match_key(lemma))
    return keys


def grade_work(passages, toks, core: set[str], lang: str = "grc") -> dict | None:
    """Level numbers for a work just lemmatized (the same way the app grades
    works imported before levels existed)."""
    words = word_re(lang)

    def items():
        for (_, kind, text), pt in zip(passages, toks):
            yield kind, text, [match_key(lemma) for _, _, form, lemma, pos, _ in pt
                               if words.fullmatch(form) and pos not in NOT_COUNTED
                               and lemma and not lemma[:1].isupper()]
    return grade.measure(items(), core, lang) or {}


def grade_catalog(lib: "LibraryWriter", importers: dict, redo=False):
    """Give every work in the catalog a level, from the start of its text: those that have none, then those that
    have one from an older version (redo: all of them).
    importers: the languages to grade (importers.py); one whose dictionaries aren't built is left out."""
    from concurrent.futures import ThreadPoolExecutor
    importers = {lang: i for lang, i in importers.items() if i.core}
    if not importers:
        log("The dictionaries aren't built yet (build_lexicon, build_latin). Levels are measured against "
            "their core vocabulary, so nothing can be graded.")
        return
    rows = lib.db.execute("SELECT urn, source, edition, size, grade_info FROM catalog "
                          "ORDER BY grade_info IS NOT NULL").fetchall()
    if not rows:
        log("There's no catalog yet: download it first (--catalog).")
        return
    size = {u: min(n or SAMPLE_BYTES, SAMPLE_BYTES) for u, _, _, n, _ in rows}
    todo = [(u, src, ed) for u, src, ed, _, g in rows
            if (redo or not g or grade.stale(grade.load(g))) and SOURCE_LANG.get(src) in importers]
    if not todo:
        log(f"All {len(rows):,} works in the catalog have a level.")
        return
    log(f"Grading {len(todo):,} works from the first {SAMPLE_BYTES // 1000} KB of each "
        f"(about {sum(size[u] for u, _, _ in todo) / 1e6:,.0f} MB to download)…")

    def get(job, first=SAMPLE_BYTES):
        """The start of a work's file: (the job, its first bytes, what went wrong)."""
        urn, source, edition = job
        group, work = urn.split(":")[-1].split(".")[:2]
        try:
            return job, fetch(f"{SOURCES[source]}/{group}/{work}/{edition}.xml", first), None
        except Exception as e:  # noqa: BLE001
            return job, None, e

    def measured(urn, xml):
        """The numbers for its level, {} if it's too short for one."""
        importer = importers[lang_of_urn(urn)]
        passages = parse_tei(xml, partial=True, lang=importer.lang)
        return grade.measure(((kind, text, importer.grade_keys(text)) for _, kind, text in passages),
                             importer.core, importer.lang) or {}

    done = failed = 0
    t0 = time.time()
    with ThreadPoolExecutor(8) as ex:
        for i in range(0, len(todo), 48):         # a batch at a time: downloads wait for grading
            levels = []                           # written when the batch is in, so the app isn't kept waiting
            for job, xml, err in ex.map(get, todo[i:i + 48]):
                urn, m = job[0], None
                if xml is not None:
                    try:
                        m = measured(urn, xml)
                        if m.get("words", 0) < ENOUGH_WORDS and len(xml) >= SAMPLE_BYTES:
                            more = get(job, MORE_BYTES)[1]
                            m = measured(urn, more) if more else m
                    except Exception as e:  # noqa: BLE001
                        err = e
                if m is None:
                    failed += 1
                    log(f"  {urn}: couldn't be graded ({err})")
                    continue
                levels.append((grade.dump(m), urn))
                done += 1
            with lib.db:
                lib.db.executemany("UPDATE catalog SET grade_info=? WHERE urn=?", levels)
            log(f"Graded {done:,} of {len(todo):,} ({time.time() - t0:.0f}s)…")
    log(f"Levels done: {done:,} works graded" + (f", {failed:,} failed (run it again to retry)" if failed else "")
        + ".")
