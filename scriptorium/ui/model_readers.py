"""The app's SentenceReaders: one for each language's model (OdyCy, LatinCy), shared by the windows that have sentences read."""
from __future__ import annotations

from scriptorium.jobs.models import nlp_python
from scriptorium.production.sentence_reader import SentenceReader
from scriptorium.toolrun import tool_command


def readers_of(app) -> dict[str, SentenceReader]:
    """The ones there are, by language."""
    return app.__dict__.setdefault("sentence_readers", {})


def reader_for(app, lang: str) -> SentenceReader:
    """A language's, made the first time. Its model starts when it's first asked something."""
    its = readers_of(app)
    if lang not in its:
        its[lang] = SentenceReader(lang, app.dir, lambda: tool_command("read_sentences.py", ["--lang", lang],
                                                                       nlp_python(lang) or "python-isnt-there"))
    return its[lang]
