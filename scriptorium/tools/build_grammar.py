"""Build grammar.db: the reference grammars on the Grammars page.

    python -m scriptorium.tools.build_grammar            download if needed, then build every grammar
    python -m scriptorium.tools.build_grammar ag         just one (smyth, ag)

The app's Grammars page does the same with its "Download and set up" button.
Sources (kept in the data folder's sources folder, see paths.py):

  smyth_eng_u.xml
         Herbert Weir Smyth, A Greek Grammar for Colleges (1920), the Perseus
         Digital Library's XML edition (Tufts University, CC BY-SA), as kept
         by the Alpheios project. About 11 MB.
  allen_greenough.xml
         J. H. Allen and J. B. Greenough, New Latin Grammar for Schools and
         Colleges (1903), from the Perseus Digital Library's canonical-pdlrefwk
         repository (CC BY-SA). About 4 MB.
"""
from __future__ import annotations

import sys

from scriptorium import paths
from scriptorium.grammar import books as grammar


def main():
    """Build the grammars named on the command line, or all of them."""
    books = sys.argv[1:] or list(grammar.SOURCES)
    for book in books:
        if book not in grammar.SOURCES:
            sys.exit(f"Unknown grammar {book!r}; known: {', '.join(grammar.SOURCES)}")
        grammar.install(book, paths.data_dir(), paths.sources_dir())


if __name__ == "__main__":
    main()
