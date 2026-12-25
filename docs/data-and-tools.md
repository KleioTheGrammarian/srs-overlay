# Data and tools

Where the dictionaries, texts and models come from, how words are matched to their headwords, and
the programs in `scriptorium/tools` and `maintenance` that do it.

## The app's tools

The app runs its tools itself, in the background. From a terminal, in the project's folder, they
can be run by hand, for scripting:

    python -m scriptorium.tools.build_library --starter                 the 10 Greek starter texts
    python -m scriptorium.tools.build_library --starter la              the 10 Latin starter texts
    python -m scriptorium.tools.build_library --catalog                 refresh the catalog
    python -m scriptorium.tools.build_library --grade-catalog           give every work in the catalog a level (or a newer one)
    python -m scriptorium.tools.build_library --grade-catalog --langs la      only the Latin works
    python -m scriptorium.tools.build_library --works urn:cts:greekLit:tlg0012.tlg002 urn:cts:latinLit:phi0690.phi003
    python -m scriptorium.tools.fit_schedule                            a schedule fitted to your answers: prints it, changes nothing
    python -m scriptorium.tools.build_library --repo C:\path\to\canonical-greekLit --skip-existing

Latin texts need the Latin dictionaries first (set up from the welcome window or the
Dictionaries page): their lemmatizer is built from them. They're read with LatinCy too
when `install_latincy` (or the app) has installed it.

They write to the app's data folder (`data`, next to the program). To try something without touching
your own, point `SCRIPTORIUM_DATA` at another folder first.

## Greek headwords

OdyCy runs on spaCy 3.7, which needs Python 3.12, so it gets a Python of its own:
`python -m scriptorium.tools.install_odycy` (what the button runs; `--remove` undoes it) unpacks a private
Python 3.12 (a python-build-standalone build), then uses **uv** (Astral's package
installer) to make OdyCy's environment and install spaCy and the OdyCy model there, at
versions pinned to a set that works together. Python, uv and the model (from
huggingface.co/chcaa/grc_odycy_joint_sm, at a fixed commit) are checked against their
SHA-256; uv is deleted afterwards. Everything goes in `%LOCALAPPDATA%\Scriptorium` (on a Mac,
`~/Library/Caches/Scriptorium`, with the Mac's own uv and Python), and
nothing is added to PATH or the registry. It doesn't use `uv python install`, whose
folder links (NTFS junctions) Windows refuses to follow in a program started by an
installer ("untrusted mount point", os error 448).

Whatever the lemmatizer says then goes through a repair step, which uses **Morpheus**
(the Perseus morphological analyser; its table of 900,000 analysed forms comes from
github.com/gcelano/LemmatizedAncientGreekXML, CC BY-NC 4.0, and is downloaded once,
12 MB) and the dictionaries' headword lists:

- elided words are joined back to their apostrophe and given the full headword
  (ἀλλ’ → ἀλλά, ποτ’ → ποτέ, ἐφ’ → ἐπί), and so is prodelision (’κ → ἐκ);
- crasis is kept whole (κἀγώ → ἐγώ, κἄν → ἄν);
- of two headwords that differ only by a capital, a word written with one inside its sentence is the name: Μῆδοι are the
  Medes (Μῆδος), not counsels (μῆδος). `library.db` keeps the two under one headword and tells them apart by the part of
  speech, *proper name*;
- capitalised words the dictionaries know as names become names (Μέλητε → Μέλητος);
- headwords no dictionary has are checked against Morpheus and swapped for the one it
  gives, preferring the lemmatizer's choice when it is among them;
- spelling variants are matched to the dictionaries' (οὕτω(ς), accent-only differences).

On the ten starter texts this takes the words without a known headword from about 9%
to 0.3%. The rest are underlined in the reader, where you can choose the headword.

Greek author names come from Wikidata (by TLG author number, with Modern Greek names
put back into polytonic spelling from the dictionaries); Greek titles from each work's
own metadata in the Perseus and First1KGreek repositories.

## Latin headwords

Latin works with nothing installed. Its analyser is **William Whitaker's Words** (free for
any use, by its author's grant): about 39,000 dictionary entries with their stems, and 1,800 endings, so every
regular form of every word can be taken apart. By itself it reads each word without its
sentence, so where a form could come from two words it decides in this order:

- a few very common forms are fixed by hand (*est* is *sum*, not *edō*);
- then **LatinCy**'s table of 1.5 million forms and their headwords (Patrick Burns, from
  Wiktionary and the Latin treebanks), where that table is sure;
- otherwise the commonest headword Whitaker allows, preferring a noun or adjective in the
  accusative or ablative after a preposition.

Then, as for Greek, headwords are matched to the dictionaries' spellings (Lewis & Short's
j and v, macrons), and a capitalised word in mid-sentence that Whitaker knows only as a
rare word is taken as a name. On the ten Latin starter texts 0.1% of words are left
without a known headword. Latin author names are the usual English ones (Vergil, Livy);
titles come from the repository.

LatinCy needs a newer spaCy than OdyCy does, so it has an environment of its own:
`python -m scriptorium.tools.install_latincy` (`--remove` undoes it) works as `install_odycy` does, with
every package pinned, and the model from huggingface.co/latincy/la_core_web_md, at a
fixed commit, checked against its SHA-256. When a text is imported, OdyCy's Python does
the work and asks LatinCy through a pipe (`tools/read_sentences.py`, which the Production
page uses as well).

spaCy's parser never comes to an end with a few passages: with Lucretius 3.430–448 read in one
piece, though it reads each of the lines by itself. So the importer waits only so long for an answer
(`LatinCy.LIMIT` and `ALONE` in `importing/lemmatizers.py`), then stops the model's program, starts it
again and reads the passage in halves, until it goes through. A short line that still doesn't is
read with Whitaker's Words alone.

## Dictionaries

The welcome window, or **Download and set up** on the Dictionaries page, downloads and
builds them; from a terminal, `python -m scriptorium.tools.build_lexicon` and
`python -m scriptorium.tools.build_latin` do the same. They're downloaded in the version that this Scriptorium was
tried with, which `scriptorium/upstream.py` names by its commit: these repositories go on changing, and a new version
could be one that the builders can't read. `python -m maintenance.newer_sources` says which have changed since, and with
`--write` moves on to the newest; set everything up in a scratch data folder afterwards to see that it still works. Texts
are downloaded as they are now, for their corrections, unless one is no longer where it was: then it comes from the
version named there. (The Dickinson list and the Latin Bible come from web pages, which have no versions.)

The Greek ones (about 300 MB of sources, a
minute or two to build) are **LSJ** and **Middle Liddell** from the Perseus Digital Library
(CC BY-SA 4.0; Middle Liddell in Helma Dik's Unicode edition for Logeion, which states no
license and asks that both Tufts and she be credited), and short definitions from the
Alpheios project (Wilfred Major's core list first; no license stated).

The Latin ones (about 100 MB of sources) go into `latin.db`:

- **Lewis & Short**, *A Latin Dictionary* (1879), and Charlton T. Lewis, *An Elementary
  Latin Dictionary* (1890), the Latin Middle Liddell: Perseus Digital Library, CC BY-SA 4.0;
- **Whitaker's Words** (stems, endings and short meanings): free for any use, by William
  Whitaker's own grant, from the mk270/whitakers-words repository;
- the **Dickinson College Commentaries Latin core vocabulary** (the ~1,000 commonest
  words, with short definitions; levels and the Latin Top 1000 deck come from it): CC BY-SA;
- **LatinCy**'s table of forms (`la_latincy_lookups`): Patrick J. Burns; its code is MIT,
  its data comes from Wiktionary (CC BY-SA) and the Universal Dependencies treebanks
  (CC BY-NC-SA), so not for commercial use.

Every source, its makers and its license are listed in [CREDITS.md](../CREDITS.md) and in the app under
Settings → Updates and about → Credits and licenses, both made from `scriptorium/credits.py`
(`python -m scriptorium.credits` rewrites CREDITS.md).

## Grammars

The Grammars page sets each grammar up itself; `python -m scriptorium.tools.build_grammar`
does the same from a terminal (with `ag` or `smyth` after it, for one). The sources are Herbert
Weir Smyth, *A Greek Grammar for Colleges* (1920), in the Perseus Digital Library's XML
edition (Tufts University) as kept by the Alpheios project (CC BY-NC-SA 3.0 US, so not for
commercial use), and J. H. Allen and J. B. Greenough, *New Latin Grammar for Schools and
Colleges* (1903), from Perseus too (CC BY-SA 4.0). They are stored in `grammar.db`: one page per heading of each book, its
numbered sections (3,261 in Smyth, 639 in Allen & Greenough), and every cross-reference
resolved to the section it points at.

The links to your texts aren't stored: `texts/citations.py` reads the grammars' citations and
finds the words quoted in your texts, and `grammar/links.py` matches words to the sections in
`grammar/rules.py`, the table of which form or word belongs to which section, which is easy to
correct or add to. The table's guesses about a word's use were checked against treebanks (texts parsed
by hand). A kind that was right less than 60% of the time has a `?` there, and isn't named under the
text. Nothing from the treebanks is in the app.

## What ships with the app

`resources/` holds what every copy comes with; `maintenance/` has the programs that made it, and
`build_docs.py`, which makes the [code reference](../CONTRIBUTING.md#finding-your-way). The app never runs
those.

- **The decks**, `resources/decks`: one tab-separated file per hundred words.
  `python -m maintenance.make_top1000_decks` writes them (its notes say how the Greek corpus was made;
  the Greek cards' meanings are in `maintenance/greek_top1000_meanings.tsv`), and `core/shipped_decks.py`
  adds them to each copy once.
- **The list of manuscripts**, `resources/manuscripts`: its [README](../resources/manuscripts/README.md)
  has the format. `python -m maintenance.find_manuscripts` helps fill it in by hand and checks it;
  `python -m maintenance.harvest_manuscripts` fills it from libraries' own contents lists.
- **The list of English translations**, `resources/translations`: its [README](../resources/translations/README.md)
  has the format. `python -m maintenance.find_translations` makes it, by lining up every translation in the
  collections with its original (`texts/translations.py`, as the app does) and judging by the names in both whether
  that came out right. `maintenance/translation_numbers.py` has those that number the text otherwise, above all the
  Old Testament. The translations themselves are Perseus's and First1KGreek's, and are downloaded when they're
  opened (`importing/translation_tei.py`).
- **Who people are**, `resources/names`: a list for each language, written by hand. Its
  [README](../resources/names/README.md) has the format.
- **Principal parts**, `resources/principal_parts`: the commonest Greek verbs', written by hand and checked against Smyth's
  list of verbs and Morpheus's forms. A compound's are made from its simple verb's (`texts/principal_parts.py`).
- **Word families**, `resources/families`: what a word comes from. `python -m maintenance.make_families` makes them from Middle
  Liddell's and Lewis's notes and the corrections in `maintenance/family_fixes.tsv`. The English relatives beside them are
  written by hand. Its [README](../resources/families/README.md) has the format.
- **The printed editions**, `resources/editions`: which book each text was made from, for exported quotes.
  `python -m maintenance.list_editions <folders of the collections' files>` reads them from the files' headers. With
  `--others <library.db>` it lists the texts that have a second edition in the collections, for comparing the two.
- **How long vowels are**, `resources/lengths`: for the α, ι and υ of sung verse. Its [README](../resources/lengths/README.md) has the
  format. `python -m maintenance.make_lengths` learns them from the spoken verse of the catalog's texts.
- **The writing exercises**, `resources/exercises`: written by hand. Its [README](../resources/exercises/README.md) has the format.
- **The words of the catalog's texts**, `resources/profiles`: which words each has and how often, to tell how much of it you'd know
  before you download it. Its [README](../resources/profiles/README.md) has the format and how good the estimates are.
  `python -m maintenance.make_profiles` makes them from the collections' files, with OdyCy and LatinCy.
- **From Greek to Latin and back**, `resources/greek_latin`: the two dictionaries, and the Greek and Latin Bible with the words that
  go together. `python -m maintenance.build_greek_latin` makes them: `bible` matches the verses, from libraries with both Bibles, and
  `write` puts that together with what the dictionaries say and with the lists written by hand. The README there says how right
  they are. Beside it are three lists that are read as they are: rules in both grammars, texts and their models, and lookalikes.
- **The reading sets**, `resources/reading_sets.json`: written by hand.
- `python -m maintenance.make_test_forms <folder with lexicon.db, morph.db and latin.db>` writes `tests/data/forms.json`: the
  part of those three that the words in the tests of forms need, as the tests can't use the databases themselves.
- `python -m maintenance.convert_vocab_lists <folder of .txt lists> <output folder> "Deck name"` turns
  textbook-style `word : meaning` lists into card files the same way, one deck per list.
- `python -m maintenance.voice_script` and `python -m maintenance.voice_cut` are for
  [recording a voice](voice.md), which isn't in the app yet.
