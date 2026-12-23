# Adding a language

The app knows Ancient Greek and Latin. This is what a third one takes. Nobody has added a real one yet, but the tests
add a made-up one, Runic, in `tests/third_language.py`: it's an example of every step below, each as small as it can
be. If you find something this page misses, please add it, there too.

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
| `name_forms(name)` | how a name can look in its other cases, for the list of names (none: `set()`) |
| `spelled_out(form, after)`, `numeral(form)` | the first name an abbreviation stands for, and the number a word is, as Latin's *M.* and *XV* (none: `""` and `None`) |
| `CASES` | its cases, in order; a new one also needs a name in `lang/parses.py` and a colour in `core/vocab.py` |

Then add a `Language` to `lang/languages.py`. That's where every plain fact about it is: its code, its names, its texts'
namespace, its grammar, its model, and the answers to four questions:

| Field | The question |
|---|---|
| `any_letters` | Does a word in no other language's letters count as this one's? Only Latin's does, as its letters are also English's. A second language in those letters needs another way to be told from Latin (`lang_of` and `lang_of_card`, in the same file) |
| `beta_code` | Can it be typed in Beta Code? (Greek) |
| `capital_is_name` | Is a headword with a capital a name, whatever the model says? (Greek; LatinCy gives other words one too) |
| `many_forms` | Does a word in a text have every form its tables say it can be, or just the one the model chose? (Latin: every form) |

## 2. What the tests ask for

Run `python -m unittest tests.test_languages`. It fails for each table that doesn't have the new language
yet, and names the file:

| Where | What it needs |
|---|---|
| `lang/grade.py` | what makes a text hard (`GRADING`): what to count, the level that comes to, and how to say it |
| `importing/importers.py`, `importing/names.py` | an `Importer`: how its texts are read, named and graded |
| `importing/sources.py` | where its texts come from, which edition to take, and ten to start with |
| `texts/dictionaries.py` | a `Dictionaries` class: its books, its file, and the numbers its entries start at |
| `texts/scansion.py` | how to find the metre of its verse (`TextMetres`, if it can't be) |
| `texts/sentences.py` | how its printed texts end a sentence (`RULES`) |
| `texts/citations.py` | how its grammar cites its authors, and which style its quotations are in |
| `core/vocab.py` | which word a card teaches, and the dictionary form that goes on a new card |
| `jobs/setup.py`, `jobs/tools.py` | the steps that set it up, and how the import tool is given its model |
| `grammar/books.py`, `grammar/links.py`, `grammar/rules.py` | its grammar, and which word or form leads to which section |
| `production/reading.py`, `production/checker.py`, `production/gloss.py` | where a sentence ends, what each word of it can be, the rules that check it (none: nothing is checked), and what its determiners are called |
| `core/mnemotype.py`, `ui/mnemotype_page.py` | a sample to type, the mistakes it can have, and the keyboards its cheatsheet shows (none: no button) |
| `ui/language_ui.py` | all the windows say about it |
| `ui/dictionary_page.py`, `ui/import_dialog.py` | its dictionaries on the shelf, its repositories in the list |

A table takes either a value or a class, with Greek's and Latin's next to it to go by.

It also needs a tool that builds its dictionaries, like `tools/build_lexicon.py`, listed in
`tools/__init__.py`. Say who made everything, and under which license, in `credits.py`.

Who the people and places in its texts are can be written in `resources/names/`, in a file with the language's name
(`greek.txt`). Without one, only the dictionaries are asked.

## 3. What the tests can't tell you

No code may ask "is it Latin?" and take everything else for Greek: `tests/test_languages.py` fails if any does, with a
short list of exceptions. These are the places where a third language may still find something decided for it:

| Where | What it decides |
|---|---|
| `lang/languages.py: UNSAID` | a text whose name has no namespace the app knows counts as Greek, as in the first versions |
| `lang/grade.py: core_keys` | the most common words, which a level goes by, are in a table of its dictionaries' file: `shortdefs`, or `core` |
| `production/rules/shared.py` | rules that Greek and Latin have in common, and ask which it is. A third language's rules are a file of their own |
| `ui/bookview.py` | how the styles in its grammar and dictionaries look (`g`, `la`…), and which of them are its words, to click on |
| `lang/parses.py` | what each part of a parse is called: a new tense, mood or case needs a name there |

`texts/mend.py` and `texts/old_copies.py` put right what older versions did to Greek texts, and need nothing.

Then look at every window with it. Runic opens them all in the tests, but nobody has looked at whether what
they say makes sense for a real language.

## Right to left

Hebrew, Aramaic and Arabic are written from right to left, and nothing in the app has been tried with that.
The reader, the pop-up card, the typing test and the dictionary pages all place words themselves in one way
or another. Try Tk's text widget with a page of the language first, before any of the above: it's the
biggest unknown.
