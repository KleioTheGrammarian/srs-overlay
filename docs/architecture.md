# Architecture

Scriptorium is one program in Python and Tkinter, for Windows, and (not yet tried there) the Mac and Linux,
with nothing outside the standard library (Pillow is optional; on a Mac, PyObjC shows the menu-bar icon, and on
Linux jeepney the tray icon). It keeps its data in SQLite files. Slow work, such as building dictionaries or
importing texts, runs in a separate process, so the windows never wait for it.

## The folders

    Scriptorium.pyw        starts the app (scriptorium/start.py); with --tool, one of its tools
    scriptorium/           the program
    resources/             what ships with it: the decks, the lists of manuscripts and of translations
    tests/                 the tests; they need nothing installed
    maintenance/           what makes resources/, the code reference and a voice; the app never runs it
    packaging/             the Windows installer, the Mac app (docs/mac.md) and the Linux one (docs/linux.md)
    docs/                  these pages
    data/                  your own cards and texts, made on the first start; never in git

Inside `scriptorium/`:

| Folder | What's in it | May import |
|---|---|---|
| `lang/` | The languages: spelling, forms, metre, how hard a text is | nothing else |
| `core/` | Cards: the scheduler, the card file, the words your cards teach, Anki files, the typing test; the theme | `lang`, `texts`, `forms` |
| `texts/` | The library: its tables, dictionaries, passages, citations, finding words, lining up a translation | `lang`, `core` |
| `grammar/` | Smyth and Allen & Greenough, and their links with your texts | `lang`, `texts` |
| `forms/` | A word's forms: Greek and Latin paradigms, and what a form can be | `lang`, `texts` |
| `speech/` | How Greek sounded: spelling into sounds, and which vowels are long; and what the Letters tab says of each letter | `lang`, `texts` |
| `manuscripts/` | The list of manuscripts, and IIIF, which fetches their pictures | nothing else |
| `notebook/` | Your notes and graphs: files in folders, read, laid out, linked and searched | `lang`, `texts`, `forms`, `core`, `grammar` |
| `scripting/` | Running the scripts that people write nodes in: the sandbox, its process, the docs read | `lang` |
| `production/` | Reading and checking sentences you write yourself | `lang`, `grammar` |
| `importing/` | A text from download, or from what you pasted, to `library.db`; reading a translation's file | `lang`, `texts`, `production` |
| `tools/` | The programs run in the background: each has a `main()` | `lang`, `core`, `texts`, `grammar`, `importing`, `scripting` |
| `jobs/` | Starting those programs from the app, setting a language up, and asking GitHub for a newer version | `lang` |
| `ui/` | Every window and page | all of the above but `tools` |

At the top are `start.py` (chooses the theme, then starts the app), `app.py` (puts it all together),
`paths.py` (where files go), `upstream.py` (which version of the dictionaries is downloaded), `toolrun.py` (how a
tool is started), `startup.py` (starting when you sign in),
`credits.py`, `version.py` and `selftest.py`.

`core` and `texts` are side by side: cards know which dictionary word they teach, and searching texts
needs to know that too. No two modules import each other.

## Three rules

`tests/test_architecture.py` checks them, so breaking one fails the tests:

1. **Nothing outside `ui/` imports a window**, except `start.py`, `app.py` and `selftest.py`, which start the app.
   Everything else works without Tkinter, so it can be tested without a window, and the import tool can
   run in OdyCy's own Python. (`jobs/setup.py` imports Tkinter only to know when a window has gone.)
2. **A folder imports only those the table allows.** To allow one more, change the table in the test and
   here, and say why in the pull request.
3. **No circles.** If two modules need each other, what they share belongs in a third, lower down.

And `tests/test_platform.py` checks a fourth: **only `ui/platform/` talks to the system** (with
`startup.py`, `toolrun.py` and `selftest.py`), so the rest is the same on Windows, a Mac and Linux.

## Starting, and the main loop

`start.py` comes first. It reads the theme and the size from `cards.db` and tells `core/look.py`; only then does it
import the app. The windows' modules take their colours as they load, with `pick("#dark", "#light")`, which is why a
change needs a restart (`App.restart`). The size multiplies Tk's scaling and `app.scale`, so everything given in points
or as `n * s` grows with it.

`app.App` makes the one hidden Tk window and everything that lasts as long as the program: `store` (the
cards), `library` (the texts), `lexicon` (the dictionaries), `vocab` (which words your cards cover),
`overlay` (the pop-up), `shell` (the tray icon and the shortcuts) and `manager` (the main window, made when
it's first opened). Pages and windows get the app and read these from it. After any change to cards or
texts, call `app.changed()`, which redraws what's showing.

`ui/manager.py` is the main window. Each page is a class in a file of its own with a `frame`, and a
`refresh()` that's called when it's shown. The bigger pages are in several files:

- **Practice**: `practice_page.py`, with a tab for each kind of practice: `first_weeks.py`, `sentences_page.py`,
  `letters_page.py`, `forms_page.py`, `scansion_page.py`, `mnemotype_page.py` and `production_page.py`. A tab is a class like a page, listed in `TABS`, and made when it's first shown.
- **Scansion practice**: `scansion_page.py`, with the line to mark in `scansion_line.py`. `texts/scansion_drill.py` picks lines that scan in only
  one way, and `lang/scan_help.py` says why a syllable is long or short.
- **Writing exercises**: `exercise_card.py`, over the box of the Production tab. `production/exercises.py` reads them and compares
  an answer with the model one.
- **How a sentence fits together**: `sentence_view.py`. The model's reading comes from `production/sentence_reader.py`; `texts/clauses.py`
  makes clauses of it and checks each link against the words' forms.
- **Two editions**: `compare_window.py`. `texts/collate.py` matches the words of both; `texts/other_editions.py` knows which there
  are, and `importing/other_edition.py` downloads one.
- **Reading a manuscript**: `reading_panel.py`, in the manuscript window and for a cutout. `texts/transcribe.py` finds what was typed in the
  printed text, letter by letter, with what `lang/scribes.py` knows of how scribes wrote.
- **First weeks** and **Letters**: which step you're at is worked out by `core/first_weeks.py`, and the tables of the first
  forms are in `lang/first_forms.py`. The letters, and how each is said, are in `speech/letters.py`.
- **Forms**: `forms_page.py`, with a class for each kind of question in `form_questions.py`. `core/form_drill.py` makes the
  questions, marks the answers and keeps what you missed. A form's card is made in `form_card.py`, wherever you ask for one.
- **Recommended**: `library_recommended.py`. `texts/recommend.py` weighs the texts, in a thread: yours by their own words, and
  the catalog's by the lists in `resources/profiles` (`texts/profiles.py`). `texts/reading_sets.py` has the ready-made sets
  and yours, which `reading_set_dialog.py` makes.
- **Class packs**: `pack_windows.py` makes and opens them, with `tick_tree.py` for the list. What goes in the file, and
  what of it is added, is in `core/pack.py`. It takes a file for what a stranger may have made: everything is checked
  before it's used.
- **Two computers**: `two_computers.py` is the part of Settings and its windows, and `in_step.py` does a round when it's a good
  moment. See [Two computers in step](#two-computers-in-step) below.
- **Sentences**: `sentences_page.py`, with `sentence_answers.py` (what yours is compared with). `texts/sentences.py` cuts
  the texts into sentences, keeps them in `sentences.db` with a thread of its own, and finds those you can read;
  `texts/my_translations.py` keeps yours. `texts/in_translation.py` finds the sentence in the published translation's
  passage: it weighs every way of sharing the English out among the original's sentences, by their lengths and by what the
  dictionaries say their words mean, and gives an answer only if it's likely enough. The words are a `ClickableQuote` (`quote_words.py`), as a saved quote's are.
- **The pop-up**: `overlay.py`. A card with `gap` set is shown as a sentence from `texts/gaps.py`. What you type is checked
  by `core/typed.py`; only `App.review_now` that you started yourself turns that on. `stuck_card.py` is the window for a
  card that won't stick, and `core/mixups.py` finds the words it's mixed up with.
- **Highlights and notes**: `reader_notes.py` (in the reader, with the box a note is written in), `library_notes.py`
  (the Library's tab) and `note_parts.py` (the colours, and what both use). `texts/notes.py` keeps them.
- **Notes** (the page, not to be confused with those on a text): `notes_page.py` has the three tabs, the folders beside them
  (`notes_tree.py`) and what's done to the files: making, renaming, moving, the trash (`notes_trash.py`). At the right
  is a pane: `note_pane.py` on the Notes tab, `graph/pane.py` and `link_map_pane.py` on the others. What they need is in `notes_desk.py`: the
  index and the thread that keeps it up, where links lead, what's Latin. A note is shown by `note_view.py`, with its
  words in `note_words.py` (a `ClickableQuote`), and written in `note_editor.py`, in the type of `note_fonts.py`. Below
  them is `notebook/`, which has no windows. `files.py` is the only thing that writes a note: under another name first,
  then put in place, and never over a version it hasn't read. `markdown.py` reads a note into blocks of styled text that
  know where in the file they came from, `references.py` finds places like Il. 1.1 in it, `editing.py` is what the
  editor's buttons do, and `index.py` keeps `notes.db`, which can always be made again from the files. **To rename or
  move a note**, ask `Index.leading_to()` first, tell `moved()` after, and save what `relink()` gives, as
  `NotesPage._change_path` does: that's what makes the links follow.
- **The tutorial**: `resources/tutorial/`, ordinary notes and graphs, made in the app itself. `notebook/tutorial.py` copies them
  among the notes, which `ui/notes_page.py` asks for the first time the page is shown if there are none.
- **Nodes written in Lua**: `ui/scripting_pane.py` is the tab (`script_editor.py`, `script_preview.py`, `script_docs.py`), and
  `notebook/scripts.py: Shelf` has the files. On a graph they're one kind of node, `notebook/nodes/scripted.py: Scripted`: it makes
  plain values of what's connected (`Given`), and blocks of what comes back (`_Reader`, which trusts none of it). Between them
  `scripting/host.py: Lua` runs one script after another in a process of its own, `tools/run_scripts.py`, which can be ended; it's
  an iterator that gives `WAITING`, for `Helpers.steps`. In that process `scripting/sandbox.py` runs
  `resources/scripting/prelude.lua`, where every function that a script finds is defined, and which decides what of Lua is left
  in. **A new function** goes in the prelude and on a page of `resources/scripting/docs`: the editor's hints and the docs' window
  read it there, and the tests compare the two and run every example. One that asks the app something goes in
  `notebook/nodes/answers.py` as well. **What's there already has to go on working**, as people's scripts use it.
- **The notes graph**: `ui/graph/`. A graph is a `notebook/graph.py: Graph` of `Node`s and `Edge`s, which never change: every
  change goes through `GraphPane.change()`, which puts others in their place, so it can be undone, is drawn and is saved.
  `board.py` is the canvas. It draws only what the `Camera` sees; moving about scrolls the canvas and draws what comes into
  view, and zooming draws everything again. `painter.py` draws a node or a line, and how much of it goes by its size on the
  screen. `notebook/layout.py` sets a note's text in its width, once, in units, and `contents.py` keeps that. `mouse.py` is the
  mouse and the keys, `writer.py` the editor over a node, and the sums are in `notebook/arrange.py`. A tag of `drawn` is on all
  that's drawn, `node`, `edge` and `frame` say what an item is of, and `Board.tag(id)` which one's.
- **The app's own things on the graph**: `notebook/nodes/`. A `Node` of kind `APP` says in `of` what it's of (a kind,
  and what tells which one), and has a copy in `text`. Each kind is a `Source` (`nodes/base.py`), listed in
  `nodes/__init__.py: KINDS`: `shown()` makes a title and `Block`s of the app as it is now, or None if it's gone;
  `offers()` is what there is to choose from, and `options()` what can be changed. `Things` is what they ask for the
  app's cards, texts and dictionaries. **To add a kind**, write a `Source`, put it in its group's list, and give it a
  line in `ui/graph/sources.py: WAYS` if there's somewhere to go to. Nothing in `of` is trusted, as a graph can be a
  stranger's: what isn't right raises, and the copy is shown. What takes long goes through `Helpers` (`nodes/base.py`):
  `later()` runs a function in a thread, `steps()` goes through an iterator a little at a time in the window's own, for
  what reads the app's databases. Until there's an answer they raise `NotYet`, and the node shows its copy, or says that
  it's working. `ui/graph/helpers.py` is the graph's, and also has what comes from the web, which is only fetched once
  you've asked for it (`allow()`). A node that finds out something worth keeping (a sentence's parse, a page's picture)
  says so in `Shown.keep`. `ui/graph/send.py` puts **Send to
  graph** in the other windows' menus. **Working nodes** (`nodes/working.py`) use what's connected to them. What that
  is, `connected()` makes of the graph whenever it's asked, and puts in `of` as `with`; it's never in the file. Each
  `Source` says what it has for them in `gives()`: parts of texts, headwords, cards, quotes. What's to be clicked in one
  is a link of the kind `do`, and `do()` says what comes of it: another state, or something for `ui/graph/doing.py`.
  `Sources.follow()` finds those that show something else after a change. `nodes/growing.py` has what Grow brings. A
  run's `at` is a letter of the node's `quote`, so a word that's clicked has the parse it has in its text.
- **Handwriting and pictures on the graph**: a `notebook/ink.py: Stroke` is a row of points with how wide the line is at each,
  and is made from the mouse's by `written()`. They're in `Graph.strokes`, change by `GraphPane.change()` like everything else,
  and are saved in a file of their own (`Notebook.save_graph`). `ui/graph/pen.py` is the pen and the eraser. `ui/graph/ink.py`
  draws what's on the surface on see-through tiles above everything else, and what's on a pad in the pad's picture. It does so
  a few at a time, and after a change only what's different. (Tk is very slow with pictures that have wholly see-through
  parts, so theirs are always 1/255 there.) `ui/graph/pictures.py` reads pictures and makes them as large as they're shown.
- **Adding something, and the graph's buttons**: `ui/graph/listed.py` has all that can be added, in categories: the graph's own
  things, and the kinds of `notebook/nodes` (`CATEGORIES`; a new kind has to be in one). `adding.py: Adder` puts them there, and
  `add_menus.py` and `node_panel.py` are the ways to choose. `toolbar.py: Toolbar` makes the buttons again by the settings
  `graph_tools`, `graph_nodes` and `graph_add` (`choices.py`; chosen in `ui/graph_settings.py`). `chosen_bar.py` is the bar over
  what's chosen, and opens parts of `menus.py`. The icons are drawn by `ui/icons.py`, from lines, with Pillow; without it a button
  says its name.
- **A graph as a picture**: `ui/graph/sheet.py: Sheet` is a `Board` on a canvas that's never seen. It's drawn as any board is,
  and what's on it is read off as `notebook/drawing.py: Shape`s, which `png()` or `svg()` writes. So whatever `painter.py` draws
  is in a saved picture too. For a dark window's graph on white, `core/look.py: light_for()` knows each colour's
  counterpart, since `pick()` and `theme.mix()` note both as they're asked: **get colours from those**, or a picture on white
  won't have the light one. `picture_dialog.py` is the window.
- **Presenting**: `ui/graph/present.py`, a window with a `Board` of its own on the same graph. `notebook/present.py: stops()` says
  what's shown after what.
- **A graph on a graph** is a `FILE` node (`Node.nested`), drawn by `ui/graph/miniature.py`: coloured boxes with their first words.
- **Templates**: `notebook/templates.py` makes a note's text or a `Plan` (what's in which frame, and the lines), and
  `ui/graph/planned.py: lay()` puts a plan on a graph, once it's known how large things are. `template_dialog.py` asks.
- **The link map**: `notebook/link_map.py` works out the places (what's linked pulls, everything pushes; it's done in a thread),
  from `Index.links_between()` and `tagged()`. `link_map_pane.py` draws it.
- **Which notes have a word**: `notebook/in_notes.py`, with `Index.with_any()`, and `ui/in_notes_line.py` under a word's meaning.
- **What you've read**: `reader_progress.py` counts the time on a page and has the buttons at its end; `core/reading.py` is the
  log, and `texts/finished.py` what's marked as finished, with `finished_dialog.py` to mark whole books.
- **Statistics**: `stats_page.py` (the page, and your cards), `stats_reading.py` and `stats_week.py`, made of the pieces in
  `stats_parts.py` and `charts.py`. A week is added up by `core/look_back.py`.
- **Reading sheets**: `reading_sheet.py` (which words, and the window); `texts/reading_sheet.py` makes the page.
- **What a word of a text is**: `texts/parsed.py`, with your corrections of headwords and parses. The reader, searches, the grammar's
  links, word profiles and exports all ask it, so they never differ.
- **Search**: `library_search.py` (the tab), with `parse_picker.py` (the buttons for a parse) and `places_window.py` (what's
  found). `texts/search.py` looks, in a thread, with a connection of its own; what can be asked of a parse is in `lang/parses.py`.
- **From one language to the other**: `texts/across.py` reads `resources/greek_latin/across.db`, which
  `maintenance/build_greek_latin.py` makes. `AcrossDictionary` is a dictionary like the rest, so the Dictionaries page,
  the side panel and a graph's entries need to know little of it, but it isn't among `Lexicon.parts`: it's in
  `Lexicon.across`, by the language of its headwords, and only `Lexicon.names` lists every dictionary there is. What
  differs between going from Greek and going from Latin is in `SIDES`. Every pair says how it's known, and a guess is
  never shown with the rest (`sort_out()`). In the windows: `across_line.py`, `translators_window.py`. The Latin Bible
  as texts to import is `importing/vulgate.py`: a source of its own, not a repository.
- **Greek and Latin together**: `both_page.py` is the Practice page's tab, a class for each of its parts, and `both_bibles.py`
  the Bible in both languages. What they show is worked out without a window: `texts/greek_and_latin.py` (loans and their
  sounds, the words you half know, and the three lists written by hand: rules, models, lookalikes), `texts/pair_drill.py`
  (matching pairs, comparing a verse) and `forms/beside.py` (which tables of two words go together, and which endings are
  the same). `borrowed_words.py` is a text's window, `models_open.py` opens two readers side by side, and
  `notebook/nodes/both.py` has the two nodes. Everything here asks `across_line.to_other()` whether somebody studies both.
- **About words**: `word_profile.py` and `rare_words.py`, windows with a list from `table.py`; `texts/word_profile.py` and
  `texts/rare.py` do the counting.
- **Exports**: `text_export_dialog.py`, and `texts/export.py`, with a function for each kind of file.
- **Library**: `library_page.py`, with a tab each for texts, what's recommended, saved quotes, notes, cutouts and searching. The texts
  are in `library_list.py` (the list) and `library_details.py` (the panel on the right), the quotes in
  `library_quotes.py` (the list, the filters and the panel) and `quote_words.py` (the word of a quote that's
  clicked), the cutouts in `library_cutouts.py`. Those three lists are a `ShelfList` (`library_shelf.py`):
  categories, your order, sorting and folding, with `library_drag.py` (dragging) and `library_categories.py`
  (the menus). Each of those shows a `Shelf` (`texts/shelf.py`), which keeps the categories and the order in a
  database: `texts/library.py` is one, `texts/quotes.py` and `texts/cutouts.py` others.
- **Translations**: `translation_window.py` (the window, and the thread that downloads and lines up).
  `importing/translation_tei.py` reads the file into blocks of text and marks (where the original's 1.5 starts), and
  `texts/translations.py` finds for any place in the original where it is in those. The reader tells this window and
  the manuscripts' where it is (`follow()`).
- **Your own texts**: `own_text_dialog.py`, from Import texts. `importing/plain.py` finds the numbers in a pasted text,
  for the window and for the importer; `texts/own.py` keeps it in `cards.db`.
- **Manuscripts**: `manuscript_window.py` (the window, and the thread that fetches pictures), with
  `manuscript_cut.py` (Cut out: the box, its bar, saving, and outlining a cutout opened from the Library).
- **Pictures on cards**: a card's side can show a cutout (`card_pictures` in `cards.db`) and an image of
  your own (`card_images`), both from `core/store.py`. `ui/card_pictures.py` has the pieces every window
  uses: `PictureSlot` (a cutout) and `ImageSlot` (an image) where a card is written, `SideView` where it's
  answered, and the windows that choose a cutout or a card. `ui/pictures.py` makes an image ready to keep
  (from a file or what's copied) and makes and keeps the pictures at the sizes shown (with Pillow, or PNG
  without it).
- **Reader**: `reader.py`, with `word_panel.py` (the side panel), `grammar_tab.py`, `line_box.py` (the box
  that goes to a line, and the tick that shows only that; `texts/numbering.py` lists a text's numbers and finds the one that's typed),
  `find_bar.py` (Ctrl+F; the finding is in `texts/find_in_text.py`), `scansion_strips.py` and `reader_dialogs.py`. What's known of a word, and what can be done with one, is in
  `text_words.py`: the reader is a `TextWords`, and so are the words of a saved quote, which is how both have
  the same panel, menu and dialogs.

`ui/platform/` has everything that talks to the system directly: `windows.py` for Windows, `mac.py` for a
Mac, `linux.py` for Linux, with the same names (`INTERFACE` in its `__init__.py`). The rest of the app reaches the one for this
computer as `system` (`system.foreground()`, `system.Shell`), and uses `bind_right_click` and `notches` from there for the
mouse; docs/mac.md and docs/linux.md have the differences. One thing in
`windows.py` is easy to miss: Tk turns typed letters outside monotonic Greek into "?", so
`read_every_typed_letter()` hands it them as Unicode.

**Keyboard shortcuts** are all in one list, `core/keys.py`: groups of actions, each with its usual keys and the places it's
listened to (`at`), by which two that would clash are found. The user's own keys are in the setting `keys`, only where they
differ. A window doesn't bind a key itself: it says `keys.bind(top, "reader.sheet", do)` (`ui/keys.py`), which binds the
action's keys, on a Greek keyboard too, and binds others when they're changed. A text that names a key asks `keys.said()` for
it, inside `keys.follow()` if it stays on the screen. The two that work from any program are asked for by the `Shell`
(`set_hotkeys`), which says `("hotkeys",)` when the system has answered. `Enter`, `Esc`, `Tab` and the arrows in a list are
bound as usual. Settings → Shortcuts (`ui/keys_page.py`) shows the list, so a new action is there by itself.

## Work in the background

- **A tool** is a process of its own. `jobs/tools.py: ToolJob` starts it, reads what it prints and passes
  each line on; the windows make a progress bar from that. One runs at a time (`app.import_job`). So what
  a tool prints is read by the app: `jobs/setup.py` looks for some of those lines, and
  `tests/test_setup.py` checks a few of them.
- **The same tool, three ways**: from the sources by your own Python; in the packaged program by
  `Scriptorium.exe --tool`; and, for importing Greek, by OdyCy's Python 3.12 from a copy of the sources.
  That's why `importing/`, and all it imports, must run on Python 3.12 as well.
- **A thread** does small things, such as fetching a manuscript's page, copying the cards once a day
  (`core/backups.py`) or asking GitHub for a newer version (`jobs/updates.py`). Only the main thread may touch Tk: a
  thread leaves its result in a queue (those two put it in `app.events`), or calls `app.root.after(0, ...)`.
- **A database that several threads ask** on one connection is wrapped in `lang/shared.py: Shared`, so that they take
  turns. Without it one thread is given the other's rows, and no error says so. The other way is a connection for each.

## The databases

All are in the data folder (`paths.data_dir()`).

| File | What's in it | Written by |
|---|---|---|
| `cards.db` | cards, their history, settings, your choices of headwords and parses, saved searches, saved sentences, your translations, quotes, notes, what you've finished, the reading log, cutouts, and the pictures and images on cards | the app (`core/store.py`) |
| `library.db` | imported texts, the catalog, categories, levels, page marks | the app and the import tool (`texts/schema.py`) |
| `lexicon.db` | LSJ, Middle Liddell | `tools/build_lexicon.py` |
| `latin.db` | Lewis & Short, Lewis, Whitaker's Words, the core list | `tools/build_latin.py` |
| `grammar.db` | Smyth, Allen & Greenough | `tools/build_grammar.py` |
| `morph.db` | Morpheus's Greek forms | the import tool |
| `sentences.db` | every whole sentence in the library, with its words; made again when it's gone or `FORMAT` changes | `texts/sentences.py` |

**Cards.** Each has a `kind` (`KINDS` in `core/store.py`): only a `word` card counts as a word you know. Its `uid` is the
same on every computer, unlike its `id`. Columns are only ever added to `cards.db`, so an older version can still open it.

The first two hold what can't be made again, so be careful with them. The rest can be deleted and built
again at any time.

### Two computers in step

`core/sync.py` keeps `cards.db`, and what's yours in `library.db`, the same on several computers through a folder they
can all see. Each writes only in its own folder there, so nothing can be saved over by two at once.

- `core/sync_state.py` has the rules, without files or windows. Everything of yours is a record whose fields each have a
  stamp: when it was last changed, and where. Joining two computers' records takes the later of each field; what's
  deleted leaves a stamp behind. Answers are never changed, so all of them are kept, and a card's schedule is worked out
  again from them where both computers gave some. Joining gives the same in any order, and twice is the same as once.
- `core/sync_tables.py` turns the tables into records and back. Nothing stamps a change as it's made: what's in the file
  is compared with what there was the last time (`sync_state` in `cards.db`). So the rest of the app needs to know
  nothing of it, and changes an older version made are found too.
- `notebook/in_step.py` does the notes, which are files and not in a table. A computer keeps a list of its files in the
  shared folder, with a stamp for each computer that changed one, and the files themselves by the sum of what's in them, so a
  file is only sent once. If one version has seen the other it takes its place; if neither has, both are kept, under two
  names. Every step first checks that the file on the disk is still as it was read, and everything is sent before anything is
  changed. `tests/test_notes_in_step.py` has made-up computers do the same as those below.
- `ui/in_step.py` does the rounds: reading and joining in a thread, on copies in memory, and changing the real files in the
  main thread, only if nothing in them has changed meanwhile.

**A new table in `cards.db`, or a new setting**, goes in `sync_tables.py` if it's to be shared; a setting that isn't
goes in the list in `tests/test_sync.py`, which fails until it's in one of them. `tests/test_sync_days.py` has two and
three made-up computers do things at random for days on end, and checks that they end up the same with nothing lost.

**Changing `library.db`.** Its tables are defined once, in `texts/schema.py`, and the file carries a number
(`PRAGMA user_version`). To change one: change `TABLES` for new files, add one to `VERSION`, and add a
function to `UPGRADES` that brings a file of the number before up to it. `tests/test_schema.py` checks that
an upgraded file ends up the same as a new one.

**Changing how texts are read.** When `importing/tei.py` gets something right that it got wrong before, put
its `PARSER` up by one: every text in `library.db` has the number it was read with. `texts/old_copies.py` says
which copies made with a lower one should be read again, and why; the reader and the Library page then offer
it. The new copy can have passages that the old one lacked, so what's kept by its place in a text has to move:
`texts/moves.py` works out where everything went, when the text is saved (`importing/writer.py`), and
`core/carry.py` moves what's in `cards.db` once the app sees the new copy. Notes are found again by their own words
(`texts/anchors.py`), as those can have changed place within a passage too; `moves.py` only says which of several to take.

**Changing how headwords are found.** A text keeps the headwords it was imported with. When a mistake can be put right
from the words as they're printed, `texts/mend.py` does it for the texts already there, as a step of `UPGRADES` (which
copies the file first), and `core/carry.py` moves the headwords you chose yourself along with them.

**Changing how levels are measured.** Every level says which version of `lang/grade.py` gave it. Put its `VERSION` up by
one when texts would get another: the Library page then measures the imported ones again, and **Grade the catalog…** the
rest.

`library.db` is in WAL mode, so the window can read while the import tool writes.

## Where to look for...

| To change... | Look in |
|---|---|
| a keyboard shortcut, or a new one | `core/keys.py`, then `keys.bind` where it works |
| a setting's place on the Settings page | `ui/settings_page.py: CATEGORIES`, and a method for each |
| when a card comes back | `core/scheduler.py` |
| the website, languagescriptorium.org | `website`, and `maintenance/build_site.py`, which makes it: [The website](website.md) |
| Mark as forgotten | `core/store.py: Store.forget`, and its button, `ui/forget_button.py` |
| catching up after a break | `core/catch_up.py` (the plan), `Store.held_back` and those by it, and `ui/catch_up_dialog.py` |
| undoing an answer | `core/store.py: Store.undo_answer`, `app.py: App.undo_answer`, `ui/overlay.py: Overlay.take_back` |
| how many new cards a day, or in each language | `core/store.py: Store.new_limits` and `_new_room`; what a pace leads to, `core/pace.py` |
| the words offered before reading a text | `core/vocab.py: Vocab.to_learn`, and the window, `ui/reader_dialogs.py: PreReadDialog` |
| the daily copy of your cards and notes | `core/backups.py`, and when it's made, `app.py: App._maybe_back_up`; going back to one, `ui/restore_dialog.py` and `App.go_back` |
| how a file of cards is read | `core/store.py: parse_card_text`; its encoding, `core/textfile.py` |
| what stays in the statistics of deleted cards | `core/store.py: Store._keep_days`, and `Store.days` |
| what Markdown a note can have | `notebook/markdown.py`; how it looks, `ui/note_view.py` and `ui/note_editor.py: colours` |
| what's on a graph and how its file is written | `notebook/graph.py`, by jsoncanvas.org; what's ours is in the field `scriptorium` |
| what a graph can show of the app's | a `Source` in `notebook/nodes/` |
| what Grow brings for a kind of node | `notebook/nodes/growing.py` |
| what a working node has the window do | `ui/graph/doing.py` |
| the templates | `notebook/templates.py: TEMPLATES`: each is a function that gives a `Plan` or a note's text |
| in which order a graph is presented | `notebook/present.py: stops` |
| how the link map is laid out | the numbers at the top of `notebook/link_map.py`; its colours, `ui/link_map_pane.py` |
| what counts as a word being in a note | `notebook/in_notes.py` |
| which words count as having a like meaning | `texts/meanings.py` |
| which Latin goes with a Greek word, and the other way round | the lists in `maintenance/` (`greek_latin_common.tsv` and its neighbours), then `python -m maintenance.build_greek_latin write` |
| which rules, texts or lookalikes of Greek and Latin go together | `resources/greek_latin`: `grammar.tsv`, `models.tsv`, `lookalikes.tsv` |
| which endings of Greek and Latin light up as the same | `forms/beside.py: FIRST_SECOND` and `THIRD` |
| how a line goes round what it connects | `notebook/arrange.py: routed()` |
| how wide the pen's lines are, and how far the eraser reaches | `ui/graph/pen.py: SIZES` and `RUB`; how a line is smoothed, `notebook/ink.py` |
| the papers a handwriting pad can have | `notebook/graph.py: PAPERS`, `ui/graph/ink.py: ruling` and `ui/graph/menus.py: PAPER_NAMES` |
| how near something must be for its words to be drawn | `ui/graph/painter.py: EVERY_WORD` and `EVERY_LINE` |
| which abbreviations in a note are links | the tables at the top of `notebook/references.py` |
| typing Greek with English letters | `lang/type_greek.py` |
| telling you of a new version | `jobs/updates.py`, and when it asks, `app.py: App._maybe_check_update` |
| what counts as knowing a word | `core/vocab.py`: `card_level`, and `about_latin` for cards in English |
| which other headwords a card counts for (nec for neque) | `resources/other_headwords.tsv`, read by `texts/other_headwords.py` |
| how a Greek or Latin word is matched to its headword | `lang/lemmafix.py`, `lang/latin_morph.py` |
| who a name is | the lists in `resources/names/`; which man it is in which text, `texts/names.py` |
| a word's forms | `forms/latin.py` and `forms/latin_irregular.py`; Greek: nouns `forms/greek_nouns.py`, verbs `forms/greek_verbs.py` and `greek_mi.py`, those of no pattern `greek_irregular.py`, accents `greek_accents.py`; its tests, `tests/test_forms.py`, get their words from `maintenance/make_test_forms.py` |
| what the Forms tab asks, and what it takes for right | `core/form_drill.py`; the tab, `ui/forms_page.py` and `ui/form_questions.py` |
| what a form of another dialect is in Attic | `lang/dialect.py`, and `forms/words.py: Forms.dialect` |
| what a word comes from | `maintenance/family_fixes.tsv`, then `python -m maintenance.make_families`; its English relatives, `resources/families/english_*.tsv` |
| the principal parts of a Greek verb | `resources/principal_parts/greek.txt`; a compound's, `texts/principal_parts.py` |
| what a grammar term means | `lang/terms.py`, and the window, `ui/terms_window.py` |
| where a sentence ends, or which ones are offered | `texts/sentences.py`: `RULES` and `cut()`, and `readable()` |
| what rating a typed answer suggests | `core/typed.py` |
| when a page counts as read | `core/reading.py: enough` and `Clock`; what's reading, `ui/reader_progress.py: Progress.tell`; the buttons, `Progress.finish` |
| where a note lands when its text is read again | `texts/anchors.py: find`, and its tests, `tests/test_notes.py` |
| what a search finds | `texts/search.py`, and its tests, `tests/test_search.py`, which count the same again in a plainer way |
| what can be asked of a parse, and what it's called | `lang/parses.py: can_ask`, from each language's `ASKS` and `TENSES` |
| which words count as going with a word | `texts/word_profile.py`: `NEAR`, `LEAST` and `SURE` |
| what an exported text looks like | `texts/export.py` |
| what a printed reading sheet looks like | `texts/reading_sheet.py: STYLE` |
| saved quotes in a file | `texts/quote_export.py`: a function for each format; the editions, `texts/editions.py` |
| τις (someone) or τίς (who?) | `lang/tis.py` |
| a level that's wrong | `lang/grade.py`; the catalog's, `importing/levels.py` |
| how a line scans | `lang/meter.py`, `lang/latin_meter.py`; a sung one, `lang/lyric.py` |
| which metres of sung verse have a name | `lang/lyric.py: METRES` |
| what a sentence's clauses are called, and which links are believed | `texts/clauses.py`; the words that open one, `lang/openers.py` |
| the writing exercises | `resources/exercises/`: plain files, with a README |
| what counts as a difference between two editions | `texts/collate.py`, and `lang/same_word.py` |
| which spellings of a Latin word are the same (quom, cum) | `lang/latin_spelling.py`, and `test_the_same_word` in `tests/test_compare.py` |
| what scribes wrote short, and which spellings they mixed up | `lang/scribes.py` |
| how a Greek letter is pronounced | `speech/sounds.py`; what the Letters tab says of it, `speech/letters.py` |
| which texts are recommended, and in what order | `texts/recommend.py`: `choose` and `_merit` |
| the reading sets | `resources/reading_sets.json`; your own, `texts/reading_sets.py: MySets` |
| what goes in a class pack | `core/pack.py: gather`, and what's taken from one, `read` and `bring_in`; the notes and graphs in it, `notebook/packing.py` |
| what's kept in step on two computers | `core/sync_tables.py`; which of two changes counts, `core/sync_state.py: join`; notes and graphs, `notebook/in_step.py` |
| when they're put together | `ui/in_step.py`; what's said about it, `ui/two_computers.py` |
| the steps of the first weeks | `core/first_weeks.py`, and the tab, `ui/first_weeks.py` |
| whether an α, ι or υ is long | `speech/known_lengths.py`, the words and endings by heart |
| which grammar section a word leads to | the tables in `grammar/rules.py` |
| which passages a grammar cites | `texts/citations.py` |
| a rule of the Production page | `production/rules/`: each is a short function |
| cutting out part of a manuscript page | `ui/manuscript_cut.py`; keeping cutouts, `texts/cutouts.py` |
| how a picture shows on a card, or goes to Anki | `ui/card_pictures.py`, `core/ankifile.py` |
| which columns a narrow Library list shows | `ui/library_shelf.py: ShelfList.fit` |
| how a text's file is read | `importing/tei.py` |
| which texts are offered to be read again | `texts/old_copies.py` |
| what the windows say about a language | `ui/language_ui.py` |
| colours and fonts | `ui/theme.py`; the words' colours, `core/vocab.py`. Both themes are checked by `tests/test_look.py` |
| the theme, or the size of everything | `core/look.py`, `start.py` |
| a page that scrolls | `ui/scroller.py: Scroller`, and lines of text that wrap in it, `wrapped` |
| what a row says when there isn't room for it | `ui/theme.py: FitLabel`; small windows are checked by `tests/test_small_windows.py` |
| a new kind of practice | `ui/practice_page.py: TABS` |
| anything that's different on Windows, a Mac and Linux | `ui/platform/`, and docs/mac.md and docs/linux.md |
