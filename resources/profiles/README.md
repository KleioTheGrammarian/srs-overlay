# The words of the catalog's texts

`greek.db` and `latin.db` say which words every text of the catalog has, and how often. With them the Library's
**Recommended** tab can tell about how much of a text you'd know before you download it (`texts/profiles.py`,
`texts/recommend.py`).

- They're SQLite files, and the app only reads them. `words` has every word once, by its headword as the app counts it
  (`core/vocab.py`), the commonest first. `texts` has a row for each text: its names, about how many words it has, how many
  were counted, what its level is worked out from, and two lists, packed: the words' numbers and how often each comes.
- A text's words were counted in at most 8,000 running words, taken from all over it. Of the texts whose files are larger
  than 120 KB, about half were counted in their first 120 KB only. Names aren't counted, nor words no dictionary has.
- Each word was matched to its headword as the app does it when a text is imported: with OdyCy and LatinCy.

Measured on 99 texts read whole (60 Greek, 39 Latin), for people who know from 150 to 3,500 words: the figure from these
lists was within 5 points of the real one 999 times in 1,000, and within 2 points 99 times in 100; for texts counted in
their first part only, 99 and 93 in 100.

They were made on 23 December 2026 by `maintenance/make_profiles.py`, which says how. The texts are those of the
[Perseus Digital Library](https://github.com/PerseusDL) and the
[First Thousand Years of Greek](https://github.com/OpenGreekAndLatin/First1KGreek), CC BY-SA; so are these lists.
