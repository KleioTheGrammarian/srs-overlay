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
  Verse is scanned.
- **Dictionaries**: LSJ and Middle Liddell; Lewis & Short and Lewis's *Elementary Latin
  Dictionary*. **Grammars**: Smyth and Allen & Greenough.
- **MnemoType**: a typing test on passages from your texts.

Windows only. Free software under the GNU GPL, version 3 or later (see [License](#license)).

## Install it

Download **`Scriptorium-Setup-<version>.exe`** from the [Releases page](../../releases)
and run it. It installs for you alone (in
`%LOCALAPPDATA%\Programs\Scriptorium`, with no administrator prompt), puts Scriptorium in
the Start menu, and has Python built in: nothing else to install. Everything else
(dictionaries, texts, grammars, the accurate Greek lemmatizer) the app sets up itself,
from its own windows. The installer isn't code-signed yet, so the first time Windows
says "Windows protected your PC": click **More info**, then **Run anyway**. Uninstall it
from Windows Settings → Apps; your cards and texts stay (see "Where data lives").

From the sources instead: download this repository (**Code → Download ZIP**, or clone it),
install Python 3.10 or later from python.org (the installer's usual settings) and
double-click `Scriptorium.pyw`. No pip installs.

## Start it

Start **Scriptorium** from the Start menu (or double-click **`Scriptorium.pyw`**, or run
`pythonw app.py`, from the sources): its window opens, so you
can see it started, and it keeps running in the system tray when you close the window.
When it starts with Windows (Settings) it comes up quietly in the tray instead, with
`--tray` (`Scriptorium.exe --tray`, or `pythonw app.py --tray` from the sources). An
installed copy and one run from the sources keep separate data, and each leaves the
other's start-at-sign-in entry alone unless you tick it in that copy. `python app.py --now` shows the first
cards straight away. Only one copy runs at a time: starting it again (or double-clicking
it while it's in the tray) opens the window of the one already running.

**The first time**, a welcome window offers to set everything up: tick Ancient Greek,
Latin or both, and it downloads and builds their dictionaries (about 300 MB to download
for Greek, 100 MB for Latin; a few minutes each), installs OdyCy for Greek and LatinCy for
Latin (ticked to begin with; see "Lemmatizer" below) and imports ten well-known texts in
each. It runs in the background with a progress bar; close the window and carry on, and
the tray icon says when it's done. After that it all works offline. Nothing needs a
terminal: **Later** skips it, and **Download and set up** on the Dictionaries page (or
an empty Library's starter buttons) does it whenever you like. If the internet drops,
**Try again** picks up where it stopped (what was downloaded stays). The downloads are
deleted once the dictionaries are built, as only the built files are needed.

- **Click the tray icon** to manage cards. Right-click it to review, add a card, pause or quit.
- **Review shortcut**: `Ctrl+Alt+Space` if it's free, otherwise `Ctrl+Alt+R`,
  otherwise `Ctrl+Shift+Alt+Space`. The tray menu shows which one is active.
- **Add-card shortcut**: `Ctrl+Alt+N` (or `Ctrl+Shift+Alt+N`).

## How the pop-up behaves

- It never takes keyboard focus by itself, so it can't swallow what you're typing.
  Answer with the mouse, or click the card / press the review shortcut to use keys:
  `Space` shows the answer, `1`–`9` and `0` (= 10) rate it, `E` edits, `Esc` closes.
  When you're done, focus goes back to the app you were in.
- It waits for a short pause in your typing (at most 90 seconds) before appearing.
  It shows over games and fullscreen windows too, unless you turn on
  *Hold cards back while a fullscreen app is in front* in Settings. When cards are being
  held back, the manager's sidebar says why.
- It shows up to *Cards per pop-up* cards, then waits *Pop up every* minutes.
- When nothing is due (the day's reviews and new cards are done), it stops, unless you
  turn on *When nothing is due, keep popping up cards you've already studied, as practice*
  in Settings (off to start). Then each pop-up brings studied cards as practice (see below),
  so you can review all day.

## Review seen cards and practice

**Review seen cards**, under **Review now** in the manager's sidebar (also in the tray menu,
and when you right-click a deck), never shows a new card, however many new ones are left
for today. It shows the studied cards that are due first, as ordinary reviews. When fewer
than a batch are due it fills up with studied cards that aren't due yet, as **practice**;
with none due the button reads **Practise seen cards**. A practice card says *PRACTICE* at
the top, and your answer **doesn't change anything**: not when the card is due, not its
history, not your statistics. Practice only decides which cards come next: one you missed
in practice comes back first, then the ones practised longest ago (or never), the nearest to
due first. Like Review now, it uses the deck picked in the sidebar, and skips cards and decks
that are turned off.

## The 1–10 scale and how cards are scheduled

Cards are scheduled with **FSRS-6**, the memory model Anki uses, with its default
settings. Each card has a *stability*: how many days it takes for your chance of
remembering it to fall to 90%. It also has a *difficulty* from 1 to 10. Every answer
updates both, using how long it has really been since you last saw the card. A card comes
back when your chance of remembering it has fallen to the level you aim for (**Settings →
Aim to remember**, 90% unless you change it).

The ten numbers are read in four bands, the four grades FSRS uses:

| Rating | Band | What happens |
|---|---|---|
| 1–3 | Forgot | Back at the next pop-up. A review card you forgot loses most of its stability and gets harder. |
| 4–5 | Hard | Remembered, but the gap grows less than for Good, and the card gets a little harder. |
| 6–9 | Good | Remembered: the gap grows by however much a card this hard, last seen this long ago, should. |
| 10 | Easy | Instant: the gap grows almost twice as much as for Good, and the card gets easier. |

Numbers in the same band do the same thing, but the number you pressed is kept in the
card's history. Only 10 is Easy: because Easy nearly doubles a gap, counting 9 as Easy as
well sent cards out too far when 9 and 10 are what you press for most passes. The band matters most the first time you see a card: Easy starts it at
about 8 days, Good at 2, Hard at 1. After that, how long a card has lasted does most of
the work. Remembering a word after a long gap counts for more than after a short one.

- A card you fail and then pass on its retry the same day comes back the next day, not
  days later: a retry tests short-term memory.
- A card due "tomorrow" is due from 4 am, but never less than 8 hours after you answered
  it, so a card answered after midnight doesn't come straight back.
- Gaps of 3 days or more are spread by a day or so, so cards added together don't all
  come back on the same days.

Hover a number on the card to see exactly when it would come back. The rules are all in
`scheduler.py`, with tests in `test_scheduler.py` (`python -m unittest test_scheduler`).
When you first start this version, your cards are moved to FSRS by replaying every answer
you've given, after a backup of your card file (`backups\cards.db.before-fsrs.bak`).

## The manager window

Click the tray icon (or right-click → Manage cards) to open it.

- **Decks** (left): decks nest with `::` in their names, e.g. `Greek Top 1000::1–100`.
  Click a deck to show its cards and stats. Right-click a deck to review it now, add a card
  to it, rename, export (as a TSV file, or for Anki), reset its progress, or delete it.
- **Tick boxes turn cards on and off.** Untick a deck in the list to turn it off (with the
  decks under it); untick a card in the Cards list (or select cards and press `Space`, or
  use **Turn off** in the panel) to turn just that card off. A card that's off keeps its
  progress but never comes up in pop-ups or reviews and isn't counted as due, until you
  tick it again. A half-filled box means some of the decks under it are off. Useful for
  chapters you haven't reached yet. The **Turned off** filter lists every card that's off.
- **MnemoType**: a typing test on your library's texts (see *MnemoType* below).
- **Production [EXPERIMENTAL]**: write Greek or Latin of your own and have its grammar
  looked over (see *Production* below).
- **Cards**: search (Ctrl+F), filter (Due, New, Learning, Review, Struggling, Turned off),
  and click a column to sort. Select a card to edit it on the right and see its gap, its
  difficulty (1–10), your chance of remembering it right now, and every rating you've given
  it. Select several to move, reset, turn off or delete them together. Cards you keep
  forgetting (3+ lapses, or difficulty 9 or more) are *Struggling* and show in orange;
  cards that are off, in grey. **Find in texts** lists every sentence in your texts with
  the card's word in it; double-click one to read it in its place.
- **Dictionaries**: every dictionary the app has: LSJ and Middle Liddell for Greek, Lewis
  & Short and Lewis's *Elementary Latin Dictionary* for Latin. Open one to browse it from
  beginning to end, or search it: type Greek, or Beta Code if you have no Greek keyboard
  (`lu/w` for λύω, `qeo/s` for θεός); Latin with or without macrons, and v or u, i or j as
  you like. Enter also finds the headword of an inflected form (ἔλυσε → λύω, tulit →
  ferō). **English meaning** finds the Greek or Latin for an English word (horse → ἵππος,
  equus). Every Greek word in an entry, and every word of a Latin quotation, is a link to
  its own entry; ← and → (Alt+Left / Alt+Right) go back and forward, and the buttons at
  the top right show the same word in the other dictionary of that language.
- **Grammars**: Smyth's *A Greek Grammar for Colleges* and Allen & Greenough's *New Latin
  Grammar*. The first time, click **Download and set up** (Smyth about 11 MB, A&G 4 MB, a
  few seconds). Browse a grammar by its contents, or search: a section number (`1911`,
  `§ 216`, `124 D`) jumps straight there; words (`genitive absolute`, or a phrase in
  quotes, `"potential optative"`) list every section that has them, with the words
  highlighted. Every section reference (Cp. 1738) is a link; click a Greek or Latin word
  to see what it means and open it in either dictionary. *Hide contents* gives wide
  paradigm tables more room (Shift+wheel scrolls a table sideways). Sections also lead
  into your texts, and words in your texts lead to sections: see *Texts and grammars*.
- **Statistics**: what's due today, your streak, how often you remembered cards when
  they came up for review over the last 30 days (next to the level you aim for), a 14-day
  forecast, how you've been rating, and reviews per day. Hover a bar for its value.
- **Settings**: pop-up timing and practice pop-ups, the languages you study, how much you
  aim to remember, new cards per day and their order, the reader's colours, start with Windows, your data (open folder, back
  up, export all cards, export for Anki, manuscript pages kept for reading offline), and **Credits and licenses** (who made the
  dictionaries, texts and tools it uses, and their licenses). **Aim to remember** (70–97%, 90% by default)
  sets how likely you should be to remember a card when it comes back: higher means
  shorter gaps and more reviews. Changing it moves the cards you've already studied to
  their new dates. **Languages I study** (Ancient Greek, Latin, or both, the default):
  untick one and the Library, Dictionaries and Grammars pages show only the other's texts
  and books. Your cards are never touched.

## Importing cards

**+ Import** takes files or a whole folder. Each line can be:

- `front, back` or `front, back, deck` (CSV or tab-separated), or
- `front : back`, with `#` comment lines

Cards already in your collection are skipped, so importing twice is safe. Tick
*Also add reversed cards* to also get back → front cards (e.g. English → Greek).

### Anki decks

Anki import and export are extra options. The usual import and export above stay as they are.

- **+ Import → From Anki (.apkg, .txt)…** reads Anki deck packages (`.apkg`, also
  `.colpkg`, from any Anki version, including the decks shared on AnkiWeb) and Anki's
  *Notes in Plain Text* export (`.txt`). Each Anki card becomes a card here, front and
  back as Anki shows them, including reversed and cloze cards, in plain text. Pictures
  and sounds are left out.
- Imported decks keep their names and nesting, marked **`[anki-…]`** on the top-level
  name. For example, Anki's `Greek::Ch 1` comes in as `[anki-Greek]::Ch 1`, so you can
  tell them from your own decks. The window shows the decks and card counts before
  anything is added.
- **Export for Anki…** (right-click a deck, or *All cards*, or Settings) saves an `.apkg`,
  named `[anki-deck name].apkg`. Anki opens it, and AnkiDroid and AnkiMobile import it.
  The cards arrive as plain Front/Back cards in decks with the same names as here.
- **Only the words travel: progress doesn't.** Cards start as new in either direction.
  Cards suspended in Anki come in turned off. Exporting a deck again doesn't give Anki a
  second copy of the cards it already has (a card you've edited here arrives as a new one).

`ankifile.py` does the reading and writing. `unzstd.py` unpacks newer Anki packages on
Python versions before 3.14. Tests: `python -m unittest test_ankifile`.

### The decks it comes with

Every copy has two decks in its deck list from the start, **turned off**: tick one (or
just its first hundred) to start learning it. They are added once, on the first start
after they arrive (`shipped_decks.py`); delete one and it stays deleted.

- **Greek Top 1000**: words 1–524 are the Dickinson College Commentaries Greek Core
  Vocabulary (Christopher Francese, CC BY-SA), with its dictionary forms and meanings;
  525–1000 are the next commonest headwords in 54 Perseus texts (1.5 million words of
  history, philosophy, oratory, epic, drama and koine, each kind counting the same, and
  only words found in at least four kinds), their cards written for the deck
  (`tools/greek_top1000_meanings.tsv`).
- **Latin Top 1000**: the Dickinson College Commentaries Latin Core Vocabulary, all 997
  words (CC BY-SA).

Both decks are CC BY-SA 4.0, like the lists they come from (see [License](#license)).

Each is ten decks of a hundred, commonest first (`Greek Top 1000::1–100` …), with the
dictionary form on the front (`βουλή, βουλῆς, ἡ`, `ferō, ferre, tulī, lātum`) and the
meaning on the back. They are in `decks/`, one tab-separated file per hundred;
`tools/make_top1000_decks.py` writes them (see its notes for the Greek corpus).

`tools/convert_vocab_lists.py` turns textbook-style `word : meaning` lists into card files
the same way, one deck per list:

    python tools/convert_vocab_lists.py <folder of .txt lists> <output folder> "Deck name"

## Reading Greek and Latin texts

The manager's **Library** page lists your Greek and Latin texts with each one's **level**
and how much of its vocabulary your cards cover. Double-click a text (or **Read**) to open
it in the reader. Greek authors and titles are shown in Greek with the English in
brackets: Ξενοφῶν (Xenophon), Ἀνάβασις (Anabasis); Latin authors by their usual English
names (Vergil, Livy), with titles as Perseus gives them. Deck names stay English. When you have texts in both languages, **All / Greek / Latin** above the list
shows one language at a time. The page fills in as it counts, so it opens at once even
when the computer has just started.

- **Level** (1–10) is how hard a text is, the same for everyone, so the library works as
  a graded reader: sort by Level, and read your way up. Next to it, *Known* and *Running
  text* say how much of that text **you** already know.

  | Level | | For example |
  |---|---|---|
  | 1–2 | Beginner | the Gospels, the Septuagint |
  | 3–4 | Elementary | Plato's shorter dialogues, Lysias, Xenophon's Anabasis |
  | 5–6 | Intermediate | Demosthenes, Herodotus, Lucian, Polybius |
  | 7–8 | Advanced | tragedy, Aristophanes, Homer, Plutarch |
  | 9–10 | Very hard | Aeschylus, Pindar, Callimachus, Apollonius |

  It comes from the vocabulary (how many words outside the ~1,100 commonest headwords
  turn up per 100 words: Wilfred Major's core list), sentence length, verse, and how
  plain the style is (Koine narrative, with almost none of the classical particles, reads
  more easily than its vocabulary suggests). The weights were fitted to about 50 texts in
  the order they're usually read. It can't see syntax, so Thucydides comes out easier
  than he reads. Click a text to see why it has its level; `grade.py` has the details.

  Latin has a scale of its own, fitted to about 30 texts in the order a classics course
  reads them:

  | Level | | For example |
  |---|---|---|
  | 3–4 | Elementary | Nepos, Cicero's speeches (Archia, Catiline), Seneca's letters, Sallust |
  | 5–6 | Intermediate | Caesar's Gallic War, Pliny's letters, Ovid, Vergil's Eclogues |
  | 7–8 | Advanced | the Aeneid, Martial, Petronius, Catullus, Horace, Lucretius |
  | 9–10 | Very hard | Juvenal, Statius, Persius |

  Nothing in the classical canon is level 1–2 in Latin: that's textbook Latin.

  Latin vocabulary is measured against the Dickinson College core list (about 1,000
  words), and the level against the new words that are uncommon too (outside the words
  Whitaker's Words rates common), which separates easy texts from hard ones better.
  Texts that are hard for their syntax or allusions more than their words (Tacitus,
  Sallust, Propertius, Cicero's letters) come out easier than they read, and Phaedrus,
  with his animals, harder.

- **Known**: different words whose card you've passed (young, growing or known).
  **In cards**: any card at all, even one not studied yet. **Running text**: the same
  counted over every word as you'd read it, repeats included. Names are left out of all
  three, and so are words whose headword no dictionary has: those are counted apart
  (shown under the text's details) and underlined in the reader.
- **Categories**: sort your texts into your own categories (Greek, Latin, Plato, Year 2,
  Poetry…), and categories into categories, as deep as you like: Greek → Poetry → Homer.
  **New category…** makes one at the top level; right-click a category (or select it) →
  **New category inside…** makes one in it. Drag a text onto the middle of a category's
  row to put it there (last), or right-click a text → **Move to category**. Drag a category
  onto another to put it inside, or right-click it → **Move into**, which can also take it
  back to the top level; let go of one below the last row to put it last at the top level.
  A name has to be unique only among its neighbours, so Poetry can sit under both Greek
  and Latin. Click a category to fold it or open it again (it stays that way). Its row
  shows how many texts it holds, counting the categories inside it, and their levels;
  right-click it, or select it, to rename, move or delete it. Deleting a category keeps
  everything in it: its texts and categories move up into the category it was in (from
  the top level, texts leave categories and its categories go to the top level), and a
  category that meets one of the same name there is merged with it, and what was in it
  takes its place. Texts in no category are listed under *Not in a category*.
- **Your order**: put texts and categories in any order. Drag one above or below another
  (a line shows where it'll go), in the same category or another; texts and categories
  can mix, and *Not in a category* can go anywhere at the top level. **Alt+↑** and
  **Alt+↓**, or right-click → **Move up** / **Move down**, move the one picked a place.
  A new category goes after the other categories where you make it (above the texts
  there); a new import goes last in *Not in a category*. What you haven't placed yourself comes last: categories by name, then texts
  by author and title. Click a column's heading to
  sort by it (each category's texts, after its categories); **Back to your order** returns
  to yours. Dragging a text next to another while sorted keeps the order you see there as
  your order. Your order is kept in `library.db`, with Greek and Latin texts each keeping
  their place while only one language is shown.
- **Most common words not in your cards**, and **Pre-read deck…** to turn the top ones
  into cards before you start (they go to `Pre-read::<title>`; untick any you don't want).

### The reader

The header shows the text's level, and for verse its metre. Words are coloured by how
well you know them:

| Colour | Meaning |
|---|---|
| violet | not in your cards |
| orange | new, failed and not yet passed again, or keeps slipping (3+ lapses or difficulty 9+) |
| yellow | young: next review under a week away |
| green | growing: 1–3 weeks |
| plain | known: 3 weeks or more |

Those are the usual colours: **Settings → Reader colours** changes any of them (click a
colour to pick another; a sample line shows how they look on the page), and **Use the
usual colours** puts them back. The Library's bars use the same colours. **Colours: off**
in the reader's header shows every word plainly.

- **Hover** a word for its headword, parse and gloss (bottom bar).
- **Click** it for its dictionary entry on the right: Middle Liddell, or switch to LSJ;
  for Latin, Lewis, or switch to Lewis & Short. The box at the top looks up any word.
- **Grammar**, next to the dictionaries, shows what the grammar has on the word instead:
  see *Texts and grammars* below.
- **Right-click** it to open its entry in the big dictionary (LSJ, Lewis & Short),
  **add it to your cards**, edit its card, or count a form as a word of its own. A new
  card gets the dictionary form on the front (`ὁ ἀγρός`, `ἀγαθός, -ή, -όν`; `pars,
  partis, f.`, `ferō, ferre, tulī, lātum`) and on the back a short gloss, the form you met
  with its parse, and the sentence with its citation, all editable before saving.
- **Pre-read this page…** makes cards for the page's words that aren't in your cards yet.
- **Section numbers**: each paragraph starts with the section it starts in, and a section
  that starts inside it (Plato's 173b–d, in a speech that starts at 173a) is shown, small,
  before its first word. Texts imported before an update that kept these show only the
  first; the Library page offers to **Re-read** them.
- **Underlined grey** words have a headword no dictionary has, so they aren't counted
  (the legend shows how many are on the page). Right-click one and **Choose its
  headword…**; for any other word, **Wrong headword? Choose another…**. The dialog
  lists the headwords Morpheus (for Latin, Whitaker's Words) says the form can come
  from, or type to search the dictionaries; tick **It's a name** to leave it out of the counts. Use it **everywhere**
  the lemmatizer read this form as that headword, or **only for this word here**.
  **Back to the lemmatizer's** undoes it.
- `←`/`→` or PgUp/PgDn turn pages, `Ctrl +`/`Ctrl −` change the text size.
  The reader remembers your page in each text.
- **Manuscript** (only for texts that have one online) opens the text in a manuscript,
  beside the reader: see below.

### Texts and grammars

With a grammar set up (Grammars page), it's linked to your texts in both directions:
Smyth to the Greek ones, Allen & Greenough to the Latin.

**From a word to the grammar.** The bottom bar names a section when the word points to one
(*Smyth § 1814: the optative*). Click the word and then **Grammar**, beside the dictionaries,
for all of them, in this order:

1. sections that quote this very passage;
2. sections on the word itself (ἄν, ὥστε, *cum*, a verb that takes the genitive) or on the
   preposition it goes with;
3. sections on its form, such as the uses of the genitive. The grammar's uses are listed;
   the app doesn't claim to know which one this is. A dot marks those that something in the
   sentence points to (an ἄν beside an optative, say). Most Latin endings can be several
   cases, so these are headed *it could be*;
4. its place in the grammar's list of verbs.

Click one to read it there, or **Open on the Grammars page**. With no word chosen, the tab
lists what the grammar quotes from the page you're on.

**From the grammar to your texts.** On the Grammars page, a quotation's citation is a link
when you have the text, and opens it at the words quoted. Under a section, **In your
texts** looks for what the section is about (*optatives in a sentence with ἄν*) in every
text you have, and lists the passages the section quotes. Double-click a sentence to read
it in its place. Homer, Plato, Caesar and so on are cited often; a text neither grammar
cites still has the other links.

It goes by word forms, so it's a list of places to look at and not a list of certain
examples. `grammar_rules.py` has the table of which form or word belongs to which section,
and is easy to correct or add to.

### Manuscripts

For the texts in the manuscript list (the **Manuscript** column in Import texts), the
reader's **Manuscript** button opens a window beside it that shows the pages of a
manuscript a library has put online, straight from the library's own image server
([IIIF](https://iiif.io)), and turns with the reader. The box at the top picks between the
text's manuscripts (with their date and how much of the text they have), and under it are
the library's shelfmark and a note on what's where.

- ◀ ▶, `←`/`→` or PgUp/PgDn, or the page list turn pages; the label says whether a page
  is before the text, in it or after it. **Start of the text** (or `Home`) goes back to
  where it starts.
- The **mouse wheel** zooms around the pointer, as far as the library's own picture goes;
  **drag** to move about. Double-click zooms in, or back out to the whole page; **Fit**
  (or `0`) shows the whole page, `+`/`−` zoom from the middle. `Esc` closes it.
- Under the picture are the library's credit line, the licence its pictures are under
  (click it to read it) and **The library's page** for the manuscript on its website.

**Following the reader.** When you turn a page in the reader, the manuscript turns to the
page where yours starts, and the line under the page buttons says how sure that is:
**Exact** when it falls between marks on pages next to each other (see below), **About
here** when it's a guess. A guess goes in proportion between the marks and where the list
says the text starts and ends, so it can be a few pages out (manuscripts have pictures,
blank leaves and commentary). Turn away and it offers **Go to the reader's page**.

To make it exact, mark pages as you go: **This page starts at** offers the sections that
may start on the page you're looking at (type another if it isn't there), **Mark** (or
`Enter`) saves it and **Remove** takes your mark away. Your marks are kept in `library.db`
and come before the list's. If a new mark disagrees with an older one (a later section on
an earlier page), the older one isn't used, and says so when you look at its page. A
manuscript the list doesn't place, or one with only fragments of the text, follows the
reader once two of its pages are marked.

**Sharing your marks.** `python tools\find_manuscripts.py --my-marks` reads your marks
from `library.db` (without changing it) and prints, for each manuscript, the ones the
list doesn't have yet, written the list's way and ready to add to its `"marks"` in
`manuscripts\manuscripts.json`; then everyone's copy follows that far.

Two texts come placed already, page by page, by the projects that edited them: the
**Iliad** in the Venetus A (the Homer Multitext, which also gives the book's page order:
the window shows its photographs in that order, one a page) and **John** in Codex
Vaticanus (the New Testament Virtual Manuscript Room's index of the verses on each page).
There every page is **Exact** from the start. The window names where those placings come
from, under the library's credit.

The library sends each page already cut out and sized for the window, so a page is a few
hundred KB. When a library's image server is down but its plain pictures still come
(Heidelberg's, in December 2026), the window takes those and zooms them itself. When a
manifest gives the size of a smaller copy (the Homer Multitext's do), the window goes by
the size the image server gives. Pages come one at a time, in the background, and only
the next page is fetched ahead. They're kept for reading offline in `manuscript_cache\` in the data folder, at most
300 MB (the pages you haven't looked at longest go first); **Settings → Your data** shows
how much is kept and clears it. Without the network, pages you've seen still open and the
others say the library can't be reached, with **Try again**. Scriptorium tells libraries
only its name and version (`Scriptorium/1.2.0`).

Tests: `python -m unittest test_iiif test_manuscripts test_manuscript_window
test_match_manuscripts`. The window's test opens it against a pretend library on this
computer (127.0.0.1) that draws its pictures as they're asked for, so it never asks a real
library for anything; it needs Pillow. The last tests the tools that fill in the list
from libraries' contents lists, on made-up ones.

### Scansion

Verse is scanned: each line gets a strip above it with each foot as a band of its own,
and a gap before the next, so two dactyls or two spondees in a row are plainly two feet.
The band and its marks take the colour of the foot: violet for a dactyl (`– ⏑ ⏑`), teal for
a spondee (`– –`), grey for any other (an iamb in the senarius, the pentameter's half
feet). On the bands, `–` is a long syllable, `⏑` a short one and `×` the last, which can
be either; an orange `‖` marks the caesura. Point at a foot and the status line names it
("Foot 3: spondee"). Lines in a lyric metre, and the trimeter's metra, are shown as their
parts, all violet.
**Scansion: on/off** in the header turns it off. The metre is worked out from the text
itself, by trying a sample of its lines against each one, so nothing has to be set:

- **Dactylic hexameter**: Homer, Hesiod, Apollonius, Theocritus, the Homeric Hymns
- **Elegiac couplets** (hexameter + pentameter): Theognis, Solon, epigrams
- **Iambic trimeter**: the spoken parts of tragedy and comedy

Prose isn't touched. The sung parts of a play (choral odes, lyric dialogue) fit none of
these, so they're left unmarked, and so are the few lines that can't be scanned with
confidence. Long and short come from the rules (long by nature, by position, muta cum
liquida, epic correption, synizesis); hidden quantities (α ι υ) are read from the accent
where it tells, otherwise left to the metre. Lyric metres (Pindar, the choruses) aren't
scanned: they vary line by line and need an editor's colometry.

Latin verse is scanned the same way, and each poem's metre is found on its own, so a
book that changes metre from poem to poem (Catullus, Horace's Odes) is marked throughout;
the header names the metres on the page:

- **Dactylic hexameter**: Vergil, Ovid's Metamorphoses, Lucretius, Lucan, Statius,
  Juvenal, Horace's Satires and Epistles
- **Elegiac couplets**: Ovid's other poems, Tibullus, Propertius, Martial, Catullus 65–116
- **Iambic senarius**: Phaedrus, the dialogue of Plautus and Terence
- **Hendecasyllables** and **choliambics** (scazons): Catullus, Martial
- **Horace's lyric stanzas**: Sapphic, Alcaic, the Asclepiads, glyconics and
  pherecrateans, iambic dimeter

Latin vowels are long by nature in diphthongs and where the dictionary's headword marks a
macron (a hint the metre can overrule, since the form isn't the headword), long by
position (x and z count as two consonants), and short before another vowel; muta cum
liquida may go either way. Elision is marked over the vowel that is heard, and the few
words that don't elide (the interjections, *ō*) are left alone. Plautus's freer verse
and the comedies' sung parts fit less well (about half of the Aulularia's lines are
marked), and metres the app doesn't know, like the galliambics of Catullus 63, are left
unmarked.

### Words and forms

Every form of a word counts as that word (λέγει, ἔλεγε → λέγω), except forms that keep
too little of it to be recognised from it, which count on their own: ἐστί(ν), εἰσί(ν)
and ἦν by default, plus any card whose front is such a form (ἐστί, ἦλθον, ἔφη,
πάρεστι). Right-click a form in the reader to switch it either way.

Latin works the same way (amat, amāvit → amō; est → sum), and a card for a form like
*tulit* or *ēgit* counts that form on its own. The enclitics -que, -ne and -ve count as
words of their own (they're in the core list), so *senātus populusque* is *senātus*,
*populus* and *-que*; words that only look like they end in one (*itaque*, *quisque*,
*dēnique*) are left whole.

### Importing texts

**Import texts…** on the Library page shows the catalog of every Greek work in Perseus
**canonical-greekLit** (772 works, classical Greek) and **First1KGreek** (about 1,050 more,
mostly later Greek), and every Latin work in Perseus **canonical-latinLit** (351 works,
from Plautus to late antiquity: the classical authors, then Ammianus, Augustine, Jerome,
Boethius, Bede). Only the languages
you study are listed. Search, tick, and import; or **Import a local clone…** to import a
whole repository you've cloned with git. canonical-greekLit is the better place to start
for Greek: it's the classical canon with careful editions; First1KGreek adds
Hellenistic, Roman-era and Christian authors. **Greek starter set** and **Latin starter
set** tick ten well-known works of that language to begin with. Search works in English, Greek or Latin, Greek with or
without accents (ξενοφων finds Ξενοφῶν). A catalog from before Latin was added has no
Latin works: **Refresh catalog** fetches them. **Re-read with OdyCy** or **with LatinCy** (or **Re-read**, for texts imported
before section numbers inside paragraphs were kept) opens the same window with only the
texts to re-read listed and ticked; **Show the whole catalog** shows everything.
**Levels in the catalog**: pick a level in the drop-down to see only texts of about that
difficulty, or click **Level** to sort. Works in the catalog are graded from their first
few thousand words. **Grade the catalog…** does it for every work of the languages you
study: about 140 MB to download for Greek, a few minutes, and three more minutes for
Latin; it can be stopped and run again, and a refreshed catalog keeps its levels. A text
you import is graded again from all of it.

**Manuscripts in the catalog**: the **Manuscript** column says how much of a text you can
see in a medieval or ancient manuscript that a library has put online: **Full**,
**Partial** or **Fragments**, from the best of its manuscripts; **None** when someone has
looked and found none online; blank when nobody has looked yet. Click **Manuscript** to
bring the texts with one to the top. It comes from the list in `manuscripts/` (its
README has the format; `tools/find_manuscripts.py` helps fill it in and checks it), now
for 854 texts with 2,252 manuscripts: 18 of the 20 starter texts and the works of
Lucian chosen by hand, and the rest found by `tools/harvest_manuscripts.py` in the
contents lists of the Vatican Library's Greek and Latin manuscripts (with Heidelberg
University Library's for the Palatine ones), up to 8 manuscripts a text. How much of the
text a found manuscript has is the contents list's word for it, not yet checked. The
reader's **Manuscript** button shows them (see [Manuscripts](#manuscripts)).

The same works can be imported from the command line (the app runs these itself;
they're here for scripting):

    python tools/build_library.py --starter                 the 10 Greek starter texts
    python tools/build_library.py --starter-latin           the 10 Latin starter texts
    python tools/build_library.py --catalog                 refresh the catalog
    python tools/build_library.py --grade-catalog           give every work in the catalog a level
    python tools/build_library.py --grade-catalog --langs la      only the Latin works
    python tools/build_library.py --works urn:cts:greekLit:tlg0012.tlg002 urn:cts:latinLit:phi0690.phi003
    python tools/build_library.py --repo C:\path\to\canonical-greekLit --skip-existing

Latin texts need the Latin dictionaries first (set up from the welcome window or the
Dictionaries page): their lemmatizer is built from them. They're read with LatinCy too
when `tools\install_latincy.py` (or the app) has installed it.

### Lemmatizer (matching each word to its headword)

For Greek, out of the box a frequency lookup table is used: it works without context, so ambiguous
forms sometimes get the wrong headword. For accuracy install **OdyCy**, which reads each
word in its sentence (about 94% of headwords right): tick it in the welcome window, or
**Install OdyCy** in Settings (or in the Import texts window). It takes a couple of
minutes, about 130 MB to download and 320 MB on disk, and nothing else to install. Once
it's installed the Library page offers to re-read your texts with it, and new imports use
it automatically. Settings → **Remove OdyCy** takes it away again.

OdyCy runs on spaCy 3.7, which needs Python 3.12, so it gets a Python of its own:
`tools\install_odycy.py` (what the button runs; `--remove` undoes it) unpacks a private
Python 3.12 (a python-build-standalone build), then uses **uv** (Astral's package
installer) to make OdyCy's environment and install spaCy and the OdyCy model there, at
versions pinned to a set that works together. Python, uv and the model (from
huggingface.co/chcaa/grc_odycy_joint_sm, at a fixed commit) are checked against their
SHA-256; uv is deleted afterwards. Everything goes in `%LOCALAPPDATA%\Scriptorium`, and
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
- capitalised words the dictionaries know as names become names (Μέλητε → Μέλητος);
- headwords no dictionary has are checked against Morpheus and swapped for the one it
  gives, preferring the lemmatizer's choice when it is among them;
- spelling variants are matched to the dictionaries' (οὕτω(ς), accent-only differences).

On the ten starter texts this takes the words without a known headword from about 9%
to 0.3%. The rest are underlined in the reader, where you can choose the headword.

Greek author names come from Wikidata (by TLG author number, with Modern Greek names
put back into polytonic spelling from the dictionaries); Greek titles from each work's
own metadata in the Perseus and First1KGreek repositories.

**Latin** works with nothing installed. Its analyser is **William Whitaker's Words** (free for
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

For words read in their sentence, as OdyCy does for Greek, install **LatinCy** (Patrick
Burns's Latin model for spaCy; MIT): tick it in the welcome window, or **Install LatinCy**
in Settings, the Library or the Production page. It's about 155 MB to download and 310 MB
on disk, less if OdyCy is there already, as they share a Python. It's the sentence that
tells *cum* "with" from *cum* "when", and *rosa* from *rosā*, and the parse in the reader
becomes the one that fits there. Whitaker's Words still says what a form can be: LatinCy
picks among its answers, and is overruled when it says something no ending allows. It
chooses another headword than the tables alone for about one word in twenty. The Library
page offers to re-read your Latin texts once it's installed.

LatinCy needs a newer spaCy than OdyCy does, so it has an environment of its own:
`tools\install_latincy.py` (`--remove` undoes it) works as `install_odycy.py` does, with
every package pinned, and the model from huggingface.co/latincy/la_core_web_md, at a
fixed commit, checked against its SHA-256. When a text is imported, OdyCy's Python does
the work and asks LatinCy through a pipe (`tools\read_sentences.py`, which the Production
page uses as well).

### Dictionaries

The welcome window, or **Download and set up** on the Dictionaries page, downloads and
builds them (see "Start it"); from a terminal, `python tools/build_lexicon.py` and
`python tools/build_latin.py` do the same. The Greek ones (about 300 MB of sources, a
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

Every source, its makers and its license are listed in **CREDITS.md** and in the app under
Settings → About → Credits and licenses (both made from `credits.py`).

In the reader's dictionary panel too, a Greek word in an entry, and a word of a Latin
quotation, is a link to its own entry.

### Grammars

The Grammars page sets each grammar up itself; `python tools/build_grammar.py` does the
same from a terminal (`python tools/build_grammar.py ag` for one). The sources are Herbert
Weir Smyth, *A Greek Grammar for Colleges* (1920), in the Perseus Digital Library's XML
edition (Tufts University) as kept by the Alpheios project (CC BY-NC-SA 3.0 US, so not for
commercial use), and J. H. Allen and J. B. Greenough, *New Latin Grammar for Schools and
Colleges* (1903), from Perseus too (CC BY-SA 4.0). They are stored in `grammar.db`: one page per heading of each book, its
numbered sections (3,261 in Smyth, 639 in Allen & Greenough), and every cross-reference
resolved to the section it points at.

The links to your texts aren't stored: `citations.py` reads the grammars' citations and
finds the words quoted in your texts, `grammar_links.py` matches words to the sections in
`grammar_rules.py` (tests: `python -m unittest test_grammar_links`), and `grammar_tab.py`
is the reader's tab.

## MnemoType

The **MnemoType** tab, above Cards, is a typing test on passages from your library.

1. Pick a length: 15, 30 or 60 seconds, *custom* (5 seconds to an hour), or
   *challenge* (see below).
2. Pick a language, shown when you study both.
3. Click **Random** for a random passage, or choose one of your texts from the list.
   A text you choose carries on where your last test in it stopped.
4. Start typing. The clock starts with your first letter.

**Letter colours**

- A letter typed right turns white, and a word with every letter right turns gold.
- Otherwise each letter keeps the colour of what went wrong:
  - green: breathing
  - blue: accent
  - violet: iota subscript
  - teal: diaeresis
  - orange: long or short mark
  - pink: capital, or σ for ς
  - red: wrong letter

**Score and combo**

- Each letter scores 300 if it's right and 100 if only a diacritic is wrong.
- A wrong capital or sigma scores 50, and a wrong letter scores 0.
- Every letter that isn't a wrong letter adds one to the combo; a wrong letter ends it.

**Keys**

- Space moves on once the word is complete.
- Backspace takes letters back, and Ctrl+Backspace takes back the whole word.
- Tab starts the same passage again.
- Windows' Greek Polytonic keyboard works with all its dead keys: both acute keys (`;`
  for tonos, `Q` for oxia), breathings, circumflex, grave, iota subscript and long/short
  marks. The same goes for every other text box in the app. (Tk, which draws the
  windows, used to turn any letter outside monotonic Greek into "?"; `win32.py` now hands
  it typed letters as Unicode.)

**What counts as the same**

- Characters that look alike count as the same: `'` for the elision mark `’`, `-` for a
  dash, `·` in either form, and tonos for oxia.
- An accent typed as a separate key after its letter is joined to that letter.
- Editors' marks such as † and `[ ]` are left out of the text.

**Results** show words per minute (with spaces, as typing tests count them), accuracy,
score, best combo and the number of each kind of mistake. **Next passage** carries on
from where you stopped.

**Challenge** has no fixed length. You start with 10 seconds, and the clock shows tenths
of a second.

- Every key of a right letter adds 0.45 s, and so does every space. Each diacritic counts
  as a key, since dead keys type it, so ᾧ is worth four.
- What a key is worth halves every 75 seconds, so every run ends.
- Each kind of mistake costs a fixed amount:
  - wrong letter: 2 s
  - breathing or accent: 1 s
  - iota subscript: 0.75 s
  - diaeresis, long/short mark, or capital (or σ for ς): 0.5 s
- The time won or lost flashes beside the clock. Backspace takes back the time a letter
  won, but not the time a mistake cost.
- Results lead with how long you lasted and your best in that language.

The amounts were balanced by simulating typists on your Greek and Latin texts. An
accurate typist lasts about half a minute at 20 wpm, a minute at 30, two at 40 and three
and a half at 60. Getting 8% of letters wrong roughly halves that. The numbers are at
the top of `mnemotype.py`.

Card pop-ups wait while a test is running. `mnemotype.py` does the grading (tests:
`python -m unittest test_mnemotype`), and `mnemotype_page.py` is the tab.

## Production [EXPERIMENTAL]

Write a sentence of your own, press **Check** (or Ctrl+Enter), and the page says what may
be wrong with its grammar. Take what it says with a grain of salt. A program reads the
sentence and can misread it, most of all when the sentence has a mistake in it; its rules
know only common mistakes; and when it notices nothing, that **doesn't mean the sentence is
correct**. It doesn't rewrite or translate anything.

**Writing.** Type Greek, or Beta Code (`o( a)/nqrwpos tre/xei`), which is shown in Greek
as you type. Accents are optional: the ones you leave out are filled in, and a word that
could be accented another way (τις, τίς) gets a button under the box to choose. Latin needs
no long marks. **Save** keeps a sentence with your cards (and in their backups), and
**Saved sentences** lists them.

**What it noticed** comes in two groups: *Looks like a mistake*, for things the forms
themselves rule out (τοῖς μαθητάς; ἐν with an accusative), and *Check this*, for things
that are often wrong but may be meant. Each says why in a line, with a link to the section
of Smyth or Allen & Greenough, and to examples in your texts where the section has a
search for them. It looks at:

- agreement: article, adjective and noun; subject and verb; relative and antecedent;
- the case a preposition takes, or a verb that takes the genitive, dative or ablative;
- the object's case, a missing verb, two subjects for one verb;
- moods: the subjunctive after ἐάν, ὅταν, ἵνα and *rogo ut*, the infinitive after βούλομαι
  or *possum* and its subject in the accusative, οὐ and μή;
- "in" for "into" with a verb of going, and *in* with the name of a town;
- οὐ, οὐκ and οὐχ, ἐκ and ἐξ, *a* and *ab*, Greek accents, the place of an adjective or
  οὗτος beside the article; words no table knows.

The rules are for Attic prose and classical Latin prose. **Poetry and other dialects will
likely set off false alarms**, as Homer's grammar isn't Xenophon's. On sentences known to
be good (Smyth's and Allen & Greenough's own examples, pages of Xenophon, Lucian, Caesar,
Sallust, Nepos and Cicero) *Looks like a mistake* was wrong about once in 300 sentences.
*Check this* was wrong about 2 times in 100 for Greek prose and 1 to 9 for Latin, and more
often for the grammars' examples, many of which are only parts of sentences. It misses
mistakes too: of 40 planted in short made-up sentences the rules hadn't been tried on, it
noticed 29.

**The gloss.** Under that, every word has the form it was read as, what it goes with, and
its own meaning in the dictionary. Then, word by word: the form written out, what else the
same spelling can be, and the start of the entry in LSJ (or Middle Liddell) or Lewis &
Short (or Lewis), with the rest a click away. It's put together from the tables and the
books; nothing in it is a translation of the sentence.

It needs OdyCy for Greek and LatinCy for Latin (see *Lemmatizer*), which the page offers
to install. The first check takes a few seconds while the model starts; it's let go after
ten minutes without use. `composition.py` has the rules, each a short function;
`sentence_reader.py` talks to the model, and `production_page.py` is the tab. Tests:
`python -m unittest test_production` (the sentences in `test_production.json` are as the
models read them, so neither is needed).

## Where data lives

The installed program keeps everything in **`%APPDATA%\Scriptorium`**, which updating or
uninstalling it never touches. Run from the sources, everything is in the **`data`**
folder next to the program (Settings → *Open data folder* opens either):
`cards.db` (your cards, settings and headword choices), `library.db` (imported texts,
levels, and your own page marks in manuscripts), `lexicon.db` (Greek dictionaries), `latin.db` (Latin dictionaries, Whitaker's
Words and the core list), `grammar.db` (Smyth, Allen & Greenough), `morph.db` (Morpheus
forms), all SQLite, plus
`backups\`, `sources\` (downloaded files the tools build from) and `manuscript_cache\`
(manuscript pages kept for reading offline; Settings clears it). Errors are logged to
`error.log`. Keep the `data` folder when you update or move the program. Set
`SCRIPTORIUM_DATA` to use another folder. While Scriptorium runs, `library.db` has two
companions, `library.db-wal` and `library.db-shm`: the library is in WAL mode, so the
window reads it while an import saves texts. They go when it closes; to copy the folder
by hand, quit Scriptorium first.

It isn't kept in `%APPDATA%` because a program started from inside a Store-installed app
(an AI assistant's terminal, for instance) gets that app's private copy of AppData. The
same program started from the desktop would then find an empty one: no cards, no
dictionaries. The first time it starts without a `data` folder, the program copies in
what it finds in `%APPDATA%\SRS Overlay` (where it kept its files when it was called SRS
Overlay); if the program's folder can't be written to, it uses `%APPDATA%\Scriptorium`.
OdyCy goes in `%LOCALAPPDATA%\Scriptorium`: its Python in `python\`, its environment in
`nlp-venv\` (about 320 MB together). LatinCy shares the Python and has its environment in
`latin-venv\` (about 240 MB). One made by hand under the old name, in
`%LOCALAPPDATA%\SRS Overlay\nlp-venv`, still works. Uninstalling the program removes
OdyCy and LatinCy too (they can be installed again).

## Building the installer

    py packaging\build.py

makes `packaging\dist\Scriptorium-Setup-<version>.exe` (about 17 MB; the version is in
`version.py`, which the build stamps on the program and the manuscript window gives
libraries). It needs Python 3.14 (the program is built with it and carries
it) and **Inno Setup** 6 or 7 (jrsoftware.org; installed for the current user is fine).
The first run makes `packaging\.venv` with PyInstaller and Pillow (which the manuscript
window uses to show JPEG pictures and to zoom smoothly; without it, run from the sources,
the window asks libraries for PNG instead, which Tk shows itself; the Vatican's and the
Homer Multitext's send only JPEG, so theirs need Pillow). Then:

1. **PyInstaller** (`packaging\scriptorium.spec`) makes `packaging\dist\Scriptorium`:
   `Scriptorium.exe` and `_internal` with Python, Tcl/Tk and the app. The tools are in it
   compiled, run as `Scriptorium.exe --tool build_lexicon.py` (and so on) where the
   sources run `python tools\build_lexicon.py`; and as source, in `_internal\src`, which
   OdyCy's own Python runs when importing texts (LatinCy's runs only
   `read_sentences.py`). The shipped decks go in
   `_internal\decks`; Scriptorium's license (`LICENSE.txt`), `CREDITS.md` and Python's
   license (`licenses\Python.txt`, which covers the libraries Python carries too) and
   Pillow's (`licenses\Pillow.txt`) go next to `Scriptorium.exe`.
2. The build **tests itself** as a brand-new copy (`Scriptorium.exe --selftest <folder>`,
   on empty folders, without touching the registry): the welcome window, the shipped
   decks in the deck list, the manuscript list and its marks files, every page, the
   credits window, Pillow and the manuscript window (with no network), every tool's code,
   and tools run in the background the way the app runs them. Its
   report and a picture of each page go in `packaging\build\selftest`. If anything fails,
   no installer is made.
3. **Inno Setup** (`packaging\scriptorium.iss`) wraps the folder into the installer. Its
   first page is the license in brief (`packaging\installer-notice.txt`).

To get rid of the SmartScreen warning, sign `Scriptorium.exe` and the installer with a
code-signing certificate (Microsoft's Trusted Signing is the cheapest) before
publishing.

## License

Copyright © 2026 the Scriptorium authors.

Scriptorium is free software: you can redistribute it and/or modify it under the terms of
the GNU General Public License as published by the Free Software Foundation, either
version 3 of the License, or (at your option) any later version. It is distributed in the
hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty
of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See [LICENSE](LICENSE) for the
full text.

The Greek Top 1000 and Latin Top 1000 decks (`decks/`), and the meanings written for the
Greek deck (`tools/greek_top1000_meanings.tsv`), are under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) instead, as they're made
from Dickinson College Commentaries' CC BY-SA lists. So is the list of manuscripts
(`manuscripts/manuscripts.json`); the manuscripts' pictures belong to the libraries that
hold them, under each library's own terms, and where most of its entries say a text is in a
manuscript comes from the libraries' own descriptions (the Vatican Library's and Heidelberg
University Library's), which each such entry quotes. The marks files in `manuscripts/marks` keep
their makers' licences: the Homer Multitext's CC BY-NC 4.0 and the NT.VMR's CC BY.

The dictionaries, texts, grammars and tools Scriptorium downloads when you set it up aren't
part of it and keep their makers' licenses, some of them for non-commercial use only: see
[CREDITS.md](CREDITS.md).
