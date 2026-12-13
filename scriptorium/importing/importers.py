"""What importing a text takes in each language: its dictionaries, its lemmatizer, its names and its level.

One class a language, in IMPORTERS. tools/build_library.py makes them and works through the texts;
it never asks which language a text is in. A new language starts here: a class with the same
methods (Importer says what each is for).
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from functools import cached_property

from scriptorium import paths
from scriptorium.importing.download import log
from scriptorium.importing.lemmatizers import (Lookup, ensure_morph, ensure_table, latin_engine, lemmatize_passages,
                                               pick_engine)
from scriptorium.importing.levels import grade_keys, grade_keys_latin
from scriptorium.importing.names import KNOWN_TITLES, LATIN_AUTHORS, ensure_names, tei_greek_title, tei_title
from scriptorium.importing.writer import LibraryWriter
from scriptorium.lang import grade
from scriptorium.lang.lemmafix import Resolver
from scriptorium.texts.library import group_of


def core_words(path: str) -> set[str]:
    """The core vocabulary in a dictionary file, which levels are measured against: none if it isn't built."""
    if not os.path.exists(path):
        return set()
    with closing(sqlite3.connect(path)) as db:
        return grade.core_keys(db)


class Importer:
    """lib: the library texts are written to. args: the tool's (build_library.py)."""
    lang: str
    core: set[str]              # the core vocabulary: texts get no level without it
    ready = True                # are the dictionaries there to say which headwords they don't have?

    def __init__(self, lib: LibraryWriter, data: str, args):
        self.lib, self.data, self.args = lib, data, args

    @property
    def engine(self):
        """The lemmatizer, loaded the first time it's needed: lemmatize(chunks), and its name."""
        raise NotImplementedError

    def lemmatize(self, passages) -> list[list[tuple]]:
        """[(start, end, word, headword, part of speech, features)] for each passage."""
        raise NotImplementedError

    def known(self, lemma: str) -> bool:
        """Is this headword in a dictionary?"""
        raise NotImplementedError

    def name(self, meta: dict, urn: str, xml: bytes) -> None:
        """Fill in the author and title in the text's own language, as far as the sources say."""
        raise NotImplementedError

    def read_already(self, engine: str) -> bool:
        """Was a text this engine read read as well as it would be now? (--skip-existing)"""
        raise NotImplementedError

    def grade_keys(self, text: str) -> list[str]:
        """The headwords that count towards a level, without the slow lemmatizer: for the catalog's samples."""
        raise NotImplementedError

    def close(self) -> None:
        """Let go of whatever is running for this language. Most have nothing."""
        pass


class GreekImporter(Importer):
    """OdyCy or the lookup table, repaired with Morpheus and the dictionaries (lexicon.db, morph.db)."""
    lang = "grc"

    def __init__(self, lib: LibraryWriter, data: str, args):
        super().__init__(lib, data, args)
        self.sources = paths.sources_dir()
        self.table = ensure_table(self.sources)
        lib.store_lookup(self.table)
        dictionaries = os.path.join(data, "lexicon.db")
        self.resolver = Resolver(dictionaries, ensure_morph(self.sources, data), lib.lookup_table())
        self.ready = self.resolver.available
        if not self.ready:
            log("The dictionaries aren't built yet (build_lexicon), so headwords aren't checked.")
        ensure_names(lib, self.resolver.words, self.resolver.morph, force=args.catalog)
        self.authors = lib.names()
        self.core = core_words(dictionaries)

    @cached_property
    def engine(self):
        """OdyCy or the lookup table, as --engine says, noted in library.db so the app knows which."""
        engine = pick_engine(self.args.engine, self.sources)
        self.lib.db.execute("INSERT OR REPLACE INTO meta VALUES ('engine', ?)", (engine.name,))
        self.lib.db.commit()
        return engine

    def lemmatize(self, passages):
        """The engine's answer, with headwords that no dictionary has repaired."""
        return lemmatize_passages(self.engine, passages, self.resolver)

    def known(self, lemma):
        """Whether Middle Liddell, LSJ or the short definitions have this headword."""
        return self.resolver.words.known(lemma)

    def name(self, meta, urn, xml):
        """Fill in the author's and the title's Greek names. A title written here by hand (KNOWN_TITLES) goes
        before the source's own."""
        meta["author_grc"] = self.authors.get(group_of(urn), "")
        meta["title_grc"] = KNOWN_TITLES.get(urn) or meta.get("title_grc") or tei_greek_title(xml)

    def read_already(self, engine):
        """With --engine odycy, only a text OdyCy read counts; otherwise any does."""
        return self.args.engine != "odycy" or engine == "odycy"

    @cached_property
    def _lookup(self) -> Lookup:
        return Lookup(self.table)

    def grade_keys(self, text):
        """The headwords that count towards a level, from the lookup table."""
        return grade_keys(text, self._lookup, self.resolver.morph, self.core)


class LatinImporter(Importer):
    """Whitaker's Words with the Latin dictionaries (latin.db), and LatinCy if it's installed."""
    lang = "la"

    def __init__(self, lib: LibraryWriter, data: str, args):
        super().__init__(lib, data, args)
        self.core = core_words(os.path.join(data, "latin.db"))
        made = os.path.join(paths.latin_venv(), "Scripts", "python.exe")
        self.latincy = args.latincy or (made if args.engine != "lookup" and os.path.exists(made) else None)
        self._engine = None

    @property
    def engine(self):
        """LatinCy if it's installed, otherwise Whitaker's Words alone."""
        if self._engine is None:
            self._engine = latin_engine(self.data, self.latincy)
            log("Lemmatizer for Latin: LatinCy (reads words in context), checked with Whitaker's Words"
                if self._engine.name == "latincy" else
                "Lemmatizer for Latin: Whitaker's Words with the Latin dictionaries")
        return self._engine

    def lemmatize(self, passages):
        """The engine's answer as it is: both engines have checked it with Whitaker's tables already."""
        return lemmatize_passages(self.engine, passages)

    def known(self, lemma):
        """Whether the Latin dictionaries have this headword."""
        return self.engine.known(lemma)

    def name(self, meta, urn, xml):
        """Fill in the Latin title and the author's Latin name."""
        meta["title"] = meta.get("title") or tei_title(xml)
        meta["title_grc"] = meta.get("title_grc") or meta["title"]
        meta["author_grc"] = meta.get("author_grc") or LATIN_AUTHORS.get(group_of(urn), ("", ""))[1]

    def read_already(self, engine):
        """With --latincy, only a text LatinCy read counts; otherwise any does."""
        return not self.args.latincy or engine == "latincy"

    @cached_property
    def _whitaker(self):
        return latin_engine(self.data)

    def grade_keys(self, text):
        """The headwords that count towards a level, from Whitaker's Words."""
        return grade_keys_latin(text, self._whitaker, self.core)

    def close(self):
        """Stop LatinCy, which runs in a program of its own."""
        if hasattr(self._engine, "close"):
            self._engine.close()


IMPORTERS = {i.lang: i for i in (GreekImporter, LatinImporter)}
