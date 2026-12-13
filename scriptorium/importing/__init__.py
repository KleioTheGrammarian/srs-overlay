"""Importing a text: download it, read its TEI, find every word's headword, store it in library.db.

  sources.py      the three repositories: their texts on GitHub or in a local clone, and the catalog of them
  tei.py          a TEI file to passages with their cites
  names.py        authors and titles, in Greek too
  lemmatizers.py  OdyCy, LatinCy, and the tables that do without them
  importers.py    what each language does its own way with all this
  levels.py       how hard each text is (lang/grade.py measures it)
  writer.py       library.db, as the importer writes it
  download.py     fetching files, and saying what's going on (the app shows what's printed)

tools/build_library.py puts them together. The app runs it in the background, and for Greek under
OdyCy's own Python, so nothing here may need a window, or anything outside the standard library.
"""
