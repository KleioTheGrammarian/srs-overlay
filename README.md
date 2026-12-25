# Scriptorium

Spaced-repetition flashcards that pop up in the corner of your screen over
whatever you're doing, rated on a 1–10 scale. It's also a reader for Ancient
Greek and Latin texts, with graded levels, dictionaries and grammars, that shows
which words your cards already cover.

- **Cards that come to you**: a small pop-up over whatever you're doing, which never takes
  your keyboard. Cards are scheduled with FSRS-6, the memory model Anki uses.
- **Greek Top 1000 and Latin Top 1000** decks come with it. Import your own lists or Anki
  decks, and export back to Anki.
- **A reader** for Greek and Latin texts from Perseus and First1KGreek, each graded by
  how many of its words your cards cover. Click any word for its dictionary entry.
  Verse is scanned. Save passages as quotes, sort them into categories and search them.
  Highlight and write notes, mark what you've finished, and print a page to work on by hand.
  Many texts open with an English translation beside them, and you can add texts of your own.
  See how a sentence fits together, compare two editions, and read a manuscript page yourself and check it.
- **From Greek to Latin and back**: two dictionaries that say how each pair of words is known, and how translators put a word in the
  Bible, with the verses.
- **Notes** of your own in folders, as Markdown files, with every Greek and Latin word in them to click, and links to each other,
  to passages (Il. 1.1) and to the grammars (Smyth 1882). Lay them out on a **graph** without edges, connect them, and
  write between them by hand. Passages, scanned lines, sentences taken apart, dictionary entries, cards, searches, manuscript
  pages, grammar and statistics go on it too, and a line can join one word to another. Some nodes work with
  what's connected to them: they count its cases, quiz you on it, or make cards or an outline of it. Begin from a template,
  show a graph to a class like slides, save it as a picture, and see on a map how your notes lead to each other.
- **Nodes of your own**, written in Lua on the **Scripting** tab: count, chart, mark or draw whatever you like about a passage, with a
  live preview, examples to begin from, and the documentation built in.
- **Search** all your texts for words near each other, by word, form or parse: *ut* with a subjunctive within ten words. See who
  uses a word, in which forms and with which others, and export a text with every word's headword and parse.
- **Dictionaries**: LSJ and Middle Liddell; Lewis & Short and Lewis's *Elementary Latin
  Dictionary*. **Grammars**: Smyth and Allen & Greenough.
- **Sentences**: real sentences from your own texts in which you know every word, or all but one, to read and translate,
  on the **Practice** page.
- **Forms**: name a form, give it, or fill in a whole table, with the words you know, on the **Practice** page.
- **Scansion** and **writing**: scan lines from your texts, and change, join or translate sentences, on the **Practice** page.
- **MnemoType**: a typing test on passages from your texts, on the **Practice** page.
- **Greek and Latin together**, if you study both: match pairs, put a verse into the other language, see forms side by side, read the
  Bible in both with the words that go together lit, open Virgil beside Homer, and see which Greek words are in a Latin text.

- **Two computers in step**, through a folder of yours such as one in OneDrive: cards, answers, notes, graphs and all. No account, no server.
- **Class packs**: decks, texts, notes, graphs and reading sets in one file for your students.

For Windows. (The code supports a Mac and Linux as well, but they haven't been tried on a real Mac or Linux
desktop yet: see [docs/mac.md](docs/mac.md) and [docs/linux.md](docs/linux.md).) Free software under the GNU GPL, version 3 or later (see [License](#license)).

## Install it

Download **`Scriptorium-Setup-<version>.exe`** from the [Releases page](../../releases)
and run it. It installs for you alone (in
`%LOCALAPPDATA%\Programs\Scriptorium`, with no administrator prompt), puts Scriptorium in
the Start menu, and has Python built in: nothing else to install. Everything else
(dictionaries, texts, grammars, the accurate Greek lemmatizer) the app sets up itself,
from its own windows. The installer isn't code-signed yet, so the first time Windows
says "Windows protected your PC": click **More info**, then **Run anyway**. Uninstall it
from Windows Settings → Apps; your cards and texts stay (see [Where data lives](docs/manual.md#where-data-lives)).

From the sources instead: download this repository (**Code → Download ZIP**, or clone it),
install Python 3.10 or later from python.org (the installer's usual settings) and
double-click `Scriptorium.pyw`. No pip installs. (Pillow, if you have it, shows the pictures of
manuscripts whose libraries send only JPEG.)

The first time, a welcome window offers to set everything up: tick Ancient Greek, Latin or both.

## Documentation

| | |
|---|---|
| [User manual](docs/manual.md) | Everything the app does, page by page |
| [Contributing](CONTRIBUTING.md) | Getting the code running, testing a change, the house style |
| [Architecture](docs/architecture.md) | What's in each folder, and what may depend on what |
| [Adding a language](docs/adding-a-language.md) | What a third language takes |
| [Data and tools](docs/data-and-tools.md) | Where dictionaries, texts and models come from, and the programs that fetch and build them |
| [How the Greek is pronounced](docs/pronunciation.md) | The sounds a voice will need, and which vowels are long (not in the app yet) |
| [Recording a voice](docs/voice.md) | Reading Greek aloud for a computer voice to learn from: the script, Ableton, checking it |
| [Building the installer](docs/packaging.md) | `Scriptorium-Setup-<version>.exe` |

## License

Copyright © 2026 the Scriptorium authors.

Scriptorium is free software: you can redistribute it and/or modify it under the terms of
the GNU General Public License as published by the Free Software Foundation, either
version 3 of the License, or (at your option) any later version. It is distributed in the
hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty
of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See [LICENSE](LICENSE) for the
full text.

The Greek Top 1000 and Latin Top 1000 decks (`resources/decks/`), and the meanings written for the
Greek deck (`maintenance/greek_top1000_meanings.tsv`), are under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) instead, as they're made
from Dickinson College Commentaries' CC BY-SA lists. So are the list of English translations
(`resources/translations/translations.json`), the lists of names (`resources/names/`), principal parts
(`resources/principal_parts/`) and printed editions (`resources/editions/`), the lists of the texts' words
(`resources/profiles/`), and the list of manuscripts
(`resources/manuscripts/manuscripts.json`); the manuscripts' pictures belong to the libraries that
hold them, under each library's own terms, and where most of its entries say a text is in a
manuscript comes from the libraries' own descriptions (the Vatican Library's and Heidelberg
University Library's), which each such entry quotes. The marks files in `resources/manuscripts/marks` keep
their makers' licences: the Homer Multitext's CC BY-NC 4.0 and the NT.VMR's CC BY.

The dictionaries, texts, grammars and tools Scriptorium downloads when you set it up aren't
part of it and keep their makers' licenses, some of them for non-commercial use only: see
[CREDITS.md](CREDITS.md).
