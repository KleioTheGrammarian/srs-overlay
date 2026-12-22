# The list of English translations

`translations.json` says which of the library's texts have an English translation in the collections the texts come from
(Perseus's canonical-greekLit and canonical-latinLit, and First1KGreek). The reader shows its **Translation** button for
those. Only the list comes with the program: a translation is downloaded when it's first opened, and kept in the data
folder (`translations`).

```json
{
"texts": {
"urn:cts:greekLit:tlg0012.tlg001": [["greekLit", "tlg0012.tlg001.perseus-eng3", "Augustus Taber Murray", "1924–1925"], ...]
}
}
```

Each text has its translations, the one that lines up most finely first, and each of those is:

1. the collection it's in (`SOURCES` in `scriptorium/importing/sources.py`);
2. the file, without `.xml`;
3. the translator, or `""` if the file doesn't name one;
4. the year of the edition, or `""`;
5. if not all its numbers are the original's, how many levels of them are (0: all). Pliny's *Natural History* has 1: its
   books are the original's, but its chapters are an older edition's;
6. what the original calls those of its parts that have another number there. `{"23.1-6": "22.1"}`: its 23.1 is the
   original's 22.1, its 23.2 is 22.2, and so on to 23.6. `null`: that number is of no use, and is left out.

The last two are only there when they're needed.

The list is made, and made again when the collections have changed, by

```
python -m maintenance.find_translations FOLDER --write --report report.tsv
```

which downloads every translation and its original to FOLDER (about 400 MB), lines the two up as the app does, and leaves
out those that don't match: their numbers are another edition's, or the file is damaged. It tells by the names in them.
The report says how each one did. Those whose numbers are known to be different are in
`maintenance/translation_numbers.py`, with what the original has for them.

For the books of the Old Testament the collections have the World English Bible, which translates the Hebrew. The
Septuagint can say something else, and numbers many of its chapters and verses otherwise.
