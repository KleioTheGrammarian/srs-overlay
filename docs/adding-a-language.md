# Adding a language

The app knows Ancient Greek and Latin. This is what a third one takes. Nobody has added one yet, so expect
to find something this page misses; please add it.

Each language has a short code, `grc` or `la`, used in the databases, in settings and in every table by
language.

## 1. What it is: `scriptorium/lang/`

Write a module for its alphabet, next to `greek.py` and `latin.py`, with the same names in it:

| Name | What it is |
|---|---|
| `LETTER` | a pattern that finds one of its letters |
| `WORD_RE` | a pattern for a whole word |
| `match_key(word)` | the key a word is matched by, the same however a source spells it |
| `bare(word)` | the word without its marks, for searching |
| `sort_key(text)` | its alphabetical order |
| `tokenize(text)` | a text's words, with where each starts and ends |
| `headword_from_card(front)` | the headword on the front of a card |
| `TENSES`, `POS_NAMES` | what a parse calls things |
| `CASES` | its cases, in order; a new one also needs a name in `lang/parses.py` and a colour in `core/vocab.py` |

Then add a `Language` to `lang/languages.py`. That's where its code, its names, its texts' namespace, its
grammar and its model are.

## 2. What the tests ask for

Run `python -m unittest tests.test_languages`. It fails for each table that doesn't have the new language
yet, and names the file:

| Where | What it needs |
|---|---|
| `importing/importers.py` | an `Importer`: how its texts are read, named and graded |
| `importing/sources.py` | where its texts come from, and ten to start with |
| `texts/dictionaries.py` | a `Dictionaries` class: its books, and the numbers its entries start at |
| `jobs/setup.py` | the steps that set it up |
| `grammar/books.py`, `grammar/links.py`, `grammar/rules.py` | its grammar, and which word leads to which section |
| `production/reading.py`, `production/checker.py` | where a sentence ends, and the rules that check one |
| `core/mnemotype.py`, `ui/mnemotype_page.py` | a sample to type, the mistakes it can have, and the keyboards its cheatsheet shows (none: no button) |
| `ui/language_ui.py` | all the windows say about it |
| `ui/dictionary_page.py`, `ui/import_dialog.py` | its dictionaries on the shelf, its repositories in the list |

It also needs a tool that builds its dictionaries, like `tools/build_lexicon.py`, listed in
`tools/__init__.py`. Say who made everything, and under which license, in `credits.py`.

## 3. What the tests can't tell you

Some code still asks "is it Latin?" and treats everything else as Greek, or the other way round. A third
language needs an answer of its own in each of these:

| Where | What it decides |
|---|---|
| `lang/grade.py` | what makes a text hard: the weights, and the words for each level |
| `lang/languages.py: lang_of` | a word in no other alphabet counts as Latin, English included |
| `lang/languages.py: lang_of_card` | which language's limit a new card counts against: likewise, Latin if in no other alphabet |
| `lang/languages.py: lang_of_urn` | a text with an unknown namespace counts as Greek |
| `texts/dictionaries.py: Lexicon` | which file a language's dictionaries are in |
| `texts/scansion.py` | whether the metre is found for a whole text or for each poem |
| `texts/citations.py` | how a grammar cites its authors, and what a word is when finding a quotation |
| `importing/names.py`, `importing/sources.py`, `importing/tei.py` | which title and which edition to take |
| `production/reading.py`, `production/gloss.py` | where the forms a word can have come from |
| `grammar/links.py` | which forms a section is about |
| `core/vocab.py` | the dictionary form that goes on a new card, and whether a capital makes a noun a name |
| `jobs/tools.py` | how the import tool is given each model |
| `ui/reader.py`, `ui/dictionary_page.py`, `ui/production_page.py` | Beta Code, accents, which parse is shown |

To find them all:

    git grep -nE "\"(la|grc)\"" -- scriptorium

## Right to left

Hebrew, Aramaic and Arabic are written from right to left, and nothing in the app has been tried with that.
The reader, the pop-up card, the typing test and the dictionary pages all place words themselves in one way
or another. Try Tk's text widget with a page of the language first, before any of the above: it's the
biggest unknown.
