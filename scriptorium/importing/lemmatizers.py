"""What finds each word's headword: OdyCy and LatinCy, or the tables that do without them."""
from __future__ import annotations

import json
import os

from scriptorium.importing.download import fetch, log
from scriptorium.lang.greek import WORD_RE
from scriptorium.lang.languages import match_key
from scriptorium.lang.lemmafix import MORPHEUS_URL, Resolver, build_morph_db, morph_ready
from scriptorium.toolrun import tool_command

ODYCY_TABLE = ("https://huggingface.co/chcaa/grc_odycy_joint_sm/resolve/main/"
               "frequency_lemmatizer/table.json")


class OdyCy:
    """The Greek model, which reads each word in its sentence. Making one raises an error in a Python that
    doesn't have it."""
    name = "odycy"

    def __init__(self):
        import spacy  # noqa: F401  (raises ImportError when not installed)
        self.nlp = spacy.load("grc_odycy_joint_sm")

    def lemmatize(self, chunks: list[str]):
        """For each chunk of text, its words: [(start, end, word, headword, part of speech, features)]."""
        for doc in self.nlp.pipe(chunks, batch_size=32):
            yield [(t.idx, t.idx + len(t.text), t.text, t.lemma_ or t.text, t.pos_, str(t.morph))
                   for t in doc]


class Lookup:
    """Context-free fallback: most frequent headword for each spelling."""
    name = "lookup"

    def __init__(self, table_path: str):
        with open(table_path, encoding="utf-8") as f:
            raw = json.load(f)
        self.exact: dict[str, tuple] = {}
        self.keyed: dict[str, tuple] = {}
        for form, entries in raw.items():
            best = max(entries, key=lambda e: e["frequency"])
            feats = "|".join(f"{k}={v}" for k, v in sorted(best.items())
                             if k not in ("form", "lemma", "upos", "frequency") and v)
            rec = (best["lemma"], best["upos"], feats, sum(e["frequency"] for e in entries))
            self.exact[form] = rec
            k = match_key(form)
            if k not in self.keyed or self.keyed[k][3] < rec[3]:
                self.keyed[k] = rec

    def find(self, w: str):
        """(lemma, pos, feats, frequency) for a spelling, or None."""
        return self.exact.get(w) or self.exact.get(w.lower()) or self.keyed.get(match_key(w))

    def guess(self, w: str):
        """(headword, part of speech, features) for a spelling. One that isn't in the table is its own
        headword: a name if it has a capital, or else X, unknown."""
        rec = self.find(w)
        if rec:
            return rec[0], rec[1], rec[2]
        if w[:1].isupper():
            return w, "PROPN", ""
        return w, "X", ""

    def lemmatize(self, chunks: list[str]):
        """For each chunk of text, its words: [(start, end, word, headword, part of speech, features)]."""
        for text in chunks:
            row = []
            for m in WORD_RE.finditer(text):
                lemma, pos, feats = self.guess(m.group())
                row.append((m.start(), m.end(), m.group(), lemma, pos, feats))
            yield row


def latin_engine(data: str, latincy: str | None = None):
    """Whitaker's Words with the Latin dictionaries (latin.db); with LatinCy, when the
    Python it's installed in is given."""
    from scriptorium.lang.latin_morph import LatinLemmatizer
    path = os.path.join(data, "latin.db")
    if not os.path.exists(path):
        raise SystemExit("The Latin dictionaries aren't built yet: run build_latin first.")
    if latincy:
        from scriptorium.production.sentence_reader import WorkerError
        try:
            return LatinCy(path, latincy)
        except WorkerError as e:
            log(f"LatinCy doesn't start ({e}); using Whitaker's Words alone")
    return LatinLemmatizer(path)


class LatinCy:
    """LatinCy reads each word in its sentence, and Whitaker's tables say what the word can
    be (latin_morph.LatinInContext). It runs in a Python of its own, as it needs another
    spaCy than OdyCy: this asks it through a pipe."""
    name = "latincy"
    BATCH = 24                          # chunks (of about 900 letters) at a time

    def __init__(self, path: str, python: str):
        from scriptorium.lang.latin_morph import LatinInContext
        from scriptorium.production.sentence_reader import Worker, WorkerError
        self.start = lambda: Worker(tool_command("read_sentences.py", ["--lang", "la"], python))
        self.stopped = WorkerError
        self.worker = self.start()
        self.tables = LatinInContext(path)
        self.known = self.tables.known

    def lemmatize(self, chunks: list[str]):
        """For each chunk of text, its words: [(start, end, word, headword, part of speech, features)]. If the
        model stops halfway, it's started again once."""
        from scriptorium.production.reading import as_read
        for k in range(0, len(chunks), self.BATCH):
            part = chunks[k:k + self.BATCH]
            asked = [as_read(c, "la") for c in part]
            try:
                said = self.worker.read(asked)
            except self.stopped:                # once more from the start, then the text fails
                self.worker.close()
                self.worker = self.start()
                said = self.worker.read(asked)
            for text, read in zip(part, said):
                yield [t[:6] for t in self.tables.words(text, read)]

    def close(self):
        """Stop the program the model runs in."""
        self.worker.close()


def ensure_table(sources_dir: str) -> str:
    """The path of OdyCy's frequency table, downloaded (27 MB) if it isn't in the sources folder yet."""
    path = os.path.join(sources_dir, "odycy_table.json")
    if not os.path.exists(path):
        log("Downloading the OdyCy frequency table (27 MB)…")
        os.makedirs(sources_dir, exist_ok=True)
        data = fetch(ODYCY_TABLE)
        with open(path, "wb") as f:
            f.write(data)
    return path


def ensure_morph(sources_dir: str, data: str) -> str:
    """morph.db: Morpheus's analyses of every form it knows, built once."""
    path = os.path.join(data, "morph.db")
    if morph_ready(path):
        return path
    zpath = os.path.join(sources_dir, "MorpheusUnicode.xml.zip")
    try:
        if not os.path.exists(zpath):
            log("Downloading the Morpheus word forms (12 MB, once)…")
            os.makedirs(sources_dir, exist_ok=True)
            blob = fetch(MORPHEUS_URL)
            with open(zpath + ".part", "wb") as f:
                f.write(blob)
            os.replace(zpath + ".part", zpath)
        log("Building the Morpheus table (about 20 seconds, once)…")
        build_morph_db(zpath, path, log)
    except Exception as e:  # noqa: BLE001
        log(f"Morpheus isn't available ({e}); headwords are checked against the dictionaries only")
        if os.path.exists(zpath) and not morph_ready(path):
            os.remove(zpath)             # a broken download: fetch it again next time
    return path


def pick_engine(want: str, sources_dir: str):
    """The Greek lemmatizer: OdyCy if this Python has it, otherwise the lookup table. Asked for "odycy" by
    name, it stops rather than use the table."""
    if want in ("auto", "odycy"):
        try:
            eng = OdyCy()
            log("Lemmatizer: OdyCy (reads words in context)")
            return eng
        except Exception as e:  # noqa: BLE001
            if want == "odycy":
                raise SystemExit(f"OdyCy isn't available in this Python: {e}")
            log(f"OdyCy not available ({type(e).__name__}); using the lookup table instead")
    log("Lemmatizer: lookup table (context-free)")
    return Lookup(ensure_table(sources_dir))


def chunk(passages, limit=900):
    """Group passages into chunks of about `limit` characters (so verse lines
    get some sentence context) and remember where each passage starts."""
    chunks, spans, buf, starts, size = [], [], [], [], 0
    for i, (_, kind, text) in enumerate(passages):
        if kind in ("sp", "h"):                 # speaker names and headings aren't read
            continue
        if buf and size + len(text) > limit:
            chunks.append("\n".join(buf))
            spans.append(starts)
            buf, starts, size = [], [], 0
        starts.append((i, size))
        buf.append(text)
        size += len(text) + 1
    if buf:
        chunks.append("\n".join(buf))
        spans.append(starts)
    return chunks, spans


def lemmatize_passages(engine, passages, resolver: Resolver | None = None):
    """The words of each passage, with their places counted from its start. Passages are read in chunks, so a
    line of verse has its neighbours round it, and the words are then dealt back out. With a resolver,
    headwords no dictionary has are repaired."""
    chunks, spans = chunk(passages)
    per_passage = [[] for _ in passages]
    for n, (toks, starts) in enumerate(zip(engine.lemmatize(chunks), spans)):
        if resolver is not None and resolver.available:
            toks = resolver.repair(toks, chunks[n])
        bounds = [(i, off, off + len(passages[i][2])) for i, off in starts]
        for start, end, form, lemma, pos, feats in toks:
            for i, lo, hi in bounds:
                if lo <= start < hi:
                    per_passage[i].append((start - lo, min(end, hi) - lo, form, lemma, pos, feats))
                    break
    return per_passage
