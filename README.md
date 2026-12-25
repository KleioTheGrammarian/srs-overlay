# Language Scriptorium

**Read Ancient Greek and Latin, and remember the words.**

Language Scriptorium is a free program for your computer. Open a text, and every word is coloured by how well you know it. Click one you don't know, and you see its meaning, its form and its dictionary entry. Keep it, and it comes back as a flashcard until it sticks.

**[Download](../../releases/latest)** · [Website, with a page to try](https://languagescriptorium.org) · [First evening](docs/start.md) · [Manual](docs/manual.md)

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/reader-light.png">
  <img src="docs/images/reader-dark.png" alt="The opening of the Iliad in the program. Each word is coloured by how well it's known, the metre is marked above each line, and οὐλομένην has been clicked: its headword, form, meaning and dictionary entry are at the right.">
</picture>

## How it works

1. **Choose a text.** Homer, Plato, the Gospels, Caesar, Vergil: there are more than 2,000 works. Each says how hard it is, and how much of it you know already.
2. **Click what you don't know.** The word is explained beside the page, so you never have to leave it.
3. **Let the words come to you.** A few cards at a time pop up in the corner of your screen while you do other things. The better you remember a word, the longer it stays away.

<img src="docs/images/card.png" width="420" alt="A flashcard for λαμβάνω with its meaning, and the numbers 1 to 10 to say how easy it was">

## Is it for you?

- **You're just starting.** *First weeks* takes you from the alphabet to a page of the Gospel of John, or of Nepos in Latin. The 1,000 commonest words of each language are ready as cards. It goes well with a course or a textbook, and doesn't replace one.
- **You have a text to prepare.** Learn the words of the next chapter before you read it, drill the forms, scan the verse, and print a sheet to work on by hand.
- **You read already.** Search all your texts by word, form or parse (*ut* with a subjunctive, within ten words), compare two editions, read beside the manuscript, and keep notes that link to the passages and the grammars.
- **You teach.** Put decks, texts, notes and reading lists into one file for your students. Nobody needs an account.

## At a glance

| | |
|---|---|
| **Languages** | Ancient Greek and Latin today. It's built so that [others can be added](docs/adding-a-language.md) |
| **Texts** | 2,173 works from Perseus and First1KGreek (1,822 Greek, 351 Latin), and any you add |
| **Dictionaries** | LSJ and Middle Liddell; Lewis & Short and Lewis's *Elementary Latin Dictionary* |
| **Grammars** | Smyth; Allen & Greenough |
| **Finding a word's headword** | OdyCy for Greek and LatinCy for Latin, checked against Morpheus and Whitaker's Words |
| **Scheduling** | FSRS-6, which can be fitted to your own answers |
| **Your data** | Stays on your computer: cards in SQLite, notes in Markdown, export to Anki. It works offline once it's set up |
| **Make it your own** | Write nodes for your notes in Lua; run the import tools from a terminal |
| **Runs on** | Windows. The [Mac](docs/mac.md) and [Linux](docs/linux.md) versions are new and need testers |
| **License** | GNU GPL, version 3 or later |

<details>
<summary><b>Everything it does</b></summary>

**Reading**

- Texts from Perseus and First1KGreek, each graded by how many of its words your cards cover. Click any word for its dictionary entry. Verse is scanned.
- Save passages as quotes, sort them into categories and search them. Highlight and write notes, mark what you've finished, and print a page to work on by hand.
- Many texts open with an English translation beside them, and you can add texts of your own.
- See how a sentence fits together, compare two editions, and read a manuscript page yourself and check it.

**Remembering**

- A small pop-up over whatever you're doing, which never takes your keyboard. Cards are rated from 1 to 10 and scheduled with FSRS-6, the memory model Anki uses.
- **Greek Top 1000** and **Latin Top 1000** decks come with it. Import your own lists or Anki decks, and export back to Anki.

**Practising**

- **Sentences**: real sentences from your own texts in which you know every word, or all but one, to read and translate.
- **Forms**: name a form, give it, or fill in a whole table, with the words you know.
- **Scansion** and **writing**: scan lines from your texts, and change, join or translate sentences.
- **MnemoType**: a typing test on passages from your texts.
- **Greek and Latin together**, if you study both: match pairs, put a verse into the other language, see forms side by side, read the Bible in both with the words that go together lit, open Vergil beside Homer, and see which Greek words are in a Latin text.

**Looking things up**

- **Dictionaries**: LSJ and Middle Liddell; Lewis & Short and Lewis's *Elementary Latin Dictionary*. **Grammars**: Smyth and Allen & Greenough.
- **From Greek to Latin and back**: two dictionaries that say how each pair of words is known, and how translators put a word in the Bible, with the verses.
- **Search** all your texts for words near each other, by word, form or parse. See who uses a word, in which forms and with which others, and export a text with every word's headword and parse.

**Notes**

- Notes of your own in folders, as Markdown files, with every Greek and Latin word in them to click, and links to each other, to passages (Il. 1.1) and to the grammars (Smyth 1882).
- Lay them out on a **graph** without edges, connect them, and write between them by hand. Passages, scanned lines, sentences taken apart, dictionary entries, cards, searches, manuscript pages, grammar and statistics go on it too, and a line can join one word to another.
- Some nodes work with what's connected to them: they count its cases, quiz you on it, or make cards or an outline of it. Begin from a template, show a graph to a class like slides, save it as a picture, and see on a map how your notes lead to each other.
- **Nodes of your own**, written in Lua on the **Scripting** tab: count, chart, mark or draw whatever you like about a passage, with a live preview, examples to begin from, and the documentation built in.

**Sharing**

- **Two computers in step**, through a folder of yours such as one in OneDrive: cards, answers, notes, graphs and all. No account, no server.
- **Class packs**: decks, texts, notes, graphs and reading sets in one file for your students.

</details>

## Install it

**Windows.** Download `Scriptorium-Setup-<version>.exe` from the [latest release](../../releases/latest) and open it. (On your computer the program is called Scriptorium.) Windows will say *"Windows protected your PC"*, because the installer isn't signed yet: click **More info**, then **Run anyway**. It installs for you alone, with no administrator prompt.

The first time you start it, tick Ancient Greek, Latin or both. It downloads the dictionaries (about 300 MB for Greek, 100 MB for Latin), which takes some minutes. After that it works offline. To remove it, use Windows Settings → Apps; [your cards and texts stay](docs/manual.md#where-data-lives).

**Mac and Linux.** There are downloads for both, but so far only automatic tests have tried them. If you do, please [tell us how it went](../../issues).

<details>
<summary>Run it from the source code</summary>

Install Python 3.10 or later from python.org, download this repository (**Code → Download ZIP**, or clone it) and open `Scriptorium.pyw`. There's nothing else to install. (Pillow, if you have it, shows the pictures of manuscripts whose libraries send only JPEG.)

</details>

## Learn more

**Using it:** [First evening](docs/start.md) · [Manual](docs/manual.md) · [Ask a question](../../issues)

**Working on it:** [Contributing](CONTRIBUTING.md) · [Architecture](docs/architecture.md) · [Data and tools](docs/data-and-tools.md) · [Adding a language](docs/adding-a-language.md) · [Building the installers](docs/packaging.md) · [The website](docs/website.md) · [How the Greek is pronounced](docs/pronunciation.md) · [Recording a voice](docs/voice.md)

It's made by KleioTheGrammarian, and written with the help of Claude, an AI made by Anthropic. More than 2,400 automatic tests check every change.

## License

Free software under the [GNU General Public License](LICENSE), version 3 or later. It comes with no warranty. The decks and some of the lists that come with it are under Creative Commons licenses ([which license covers what](docs/licenses.md)), and the dictionaries, texts and tools it downloads keep their makers' own: [who made what](CREDITS.md).
