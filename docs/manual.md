# User manual

Everything Scriptorium does, page by page. To install it, see the [README](../README.md#install-it).

This manual describes Windows. The code also supports a Mac (not yet tried there): in the menu bar
instead of the tray, Ctrl+Option+R and Ctrl+Option+N for the shortcuts, Cmd where Windows has Ctrl. See
[Scriptorium on a Mac](mac.md).

- [Start it](#start-it)
- [How the pop-up behaves](#how-the-pop-up-behaves)
  - [Typing your answers](#typing-your-answers)
  - [Fill-the-gap cards](#fill-the-gap-cards)
  - [Cards of a form](#cards-of-a-form)
  - [Cards that won't stick](#cards-that-wont-stick)
- [Undo an answer](#undo-an-answer)
- [How many new cards a day](#how-many-new-cards-a-day)
- [Review seen cards and practice](#review-seen-cards-and-practice)
- [Catching up after a break](#catching-up-after-a-break)
- [The 1–10 scale and how cards are scheduled](#the-110-scale-and-how-cards-are-scheduled)
- [The manager window](#the-manager-window)
  - [Pictures on cards](#pictures-on-cards)
  - [Light or dark, and larger text](#light-or-dark-and-larger-text)
  - [Keyboard shortcuts](#keyboard-shortcuts)
- [Importing cards](#importing-cards)
  - [Anki decks](#anki-decks)
  - [The decks it comes with](#the-decks-it-comes-with)
- [Reading Greek and Latin texts](#reading-greek-and-latin-texts)
  - [The reader](#the-reader)
  - [People and places](#people-and-places)
  - [Grammar terms](#grammar-terms)
  - [Forms of other dialects](#forms-of-other-dialects)
  - [Word families](#word-families)
  - [Finding words in the text](#finding-words-in-the-text)
  - [Searching all your texts](#searching-all-your-texts)
  - [Word profiles](#word-profiles)
  - [Rare words of a text](#rare-words-of-a-text)
  - [Saved quotes](#saved-quotes)
  - [Highlights and notes](#highlights-and-notes)
  - [What you've finished](#what-youve-finished)
  - [Reading sheets to print](#reading-sheets-to-print)
  - [How a sentence fits together](#how-a-sentence-fits-together)
  - [Two editions side by side](#two-editions-side-by-side)
  - [Texts and grammars](#texts-and-grammars)
  - [Translations](#translations)
  - [Manuscripts](#manuscripts)
  - [Reading a manuscript yourself](#reading-a-manuscript-yourself)
  - [Cutouts: manuscript writing on your cards](#cutouts-manuscript-writing-on-your-cards)
  - [Scansion](#scansion)
  - [Words and forms](#words-and-forms)
  - [Importing texts](#importing-texts)
  - [Your own texts](#your-own-texts)
  - [Exporting a text with its parses](#exporting-a-text-with-its-parses)
  - [Lemmatizers](#lemmatizers-matching-each-word-to-its-headword)
- [Notes](#notes)
  - [The Notes graph](#the-notes-graph)
  - [Scriptorium's own things on a graph](#scriptoriums-own-things-on-a-graph)
  - [Nodes that use what's connected to them](#nodes-that-use-whats-connected-to-them)
  - [Nodes you write yourself](#nodes-you-write-yourself)
  - [Lines, and what they mean](#lines-and-what-they-mean)
  - [Writing and drawing by hand](#writing-and-drawing-by-hand)
  - [Moving about on a graph](#moving-about-on-a-graph)
  - [Where the graph's buttons are](#where-the-graphs-buttons-are)
  - [Writing a note](#writing-a-note)
  - [Links and tags](#links-and-tags)
  - [Folders, searching and the trash](#folders-searching-and-the-trash)
  - [Templates](#templates)
  - [Which notes have a word](#which-notes-have-a-word)
  - [Presenting a graph](#presenting-a-graph)
  - [Saving a graph as a picture](#saving-a-graph-as-a-picture)
  - [The link map](#the-link-map)
  - [Notes and other programs](#notes-and-other-programs)
- [What to read next](#what-to-read-next)
- [The first weeks](#the-first-weeks)
- [Letters](#letters)
- [Sentences](#sentences)
- [Forms](#forms)
- [Scansion practice](#scansion-practice)
- [Greek and Latin together](#greek-and-latin-together)
- [MnemoType](#mnemotype)
- [Production [EXPERIMENTAL]](#production-experimental)
  - [Writing exercises](#writing-exercises)
- [Your reading log, and your week](#your-reading-log-and-your-week)
- [Two computers in step](#two-computers-in-step)
- [Class packs](#class-packs)
- [Where data lives](#where-data-lives)
  - [Backups](#backups)

## Start it

Start **Scriptorium** from the Start menu (or double-click **`Scriptorium.pyw`**, or run
`pythonw Scriptorium.pyw`, from the sources): its window opens, so you
can see it started, and it keeps running in the system tray when you close the window.
When it starts with Windows (Settings) it comes up quietly in the tray instead, with
`--tray` (`Scriptorium.exe --tray`, or `pythonw Scriptorium.pyw --tray` from the sources). An
installed copy and one run from the sources keep separate data, and each leaves the
other's start-at-sign-in entry alone unless you tick it in that copy (its Settings say which
one starts now). `python Scriptorium.pyw --now` shows the first
cards straight away. Only one copy runs at a time: starting it again (or double-clicking
it while it's in the tray) opens the window of the one already running.

**The first time**, a welcome window offers to set everything up: tick Ancient Greek,
Latin or both, and it downloads and builds their dictionaries (about 300 MB to download
for Greek, 100 MB for Latin; a few minutes each), installs OdyCy for Greek and LatinCy for
Latin (ticked to begin with; see "Lemmatizers" below) and imports ten well-known texts in
each. It runs in the background with a progress bar; close the window and carry on, and
the tray icon says when it's done. After that it all works offline. Nothing needs a
terminal: **Later** skips it, and **Download and set up** on the Dictionaries page (or
an empty Library's starter buttons) does it whenever you like. If the internet drops,
**Try again** picks up where it stopped (what was downloaded stays). The downloads are
deleted once the dictionaries are built, as only the built files are needed. The same
window has **Tell me when there's a new version**, ticked to begin with: untick it and
Scriptorium never asks GitHub (see "New versions" below).

- **Click the tray icon** to manage cards. Right-click it to review, add a card, pause or quit.
- **Review shortcut**: `Ctrl+Alt+Space` if it's free, otherwise `Ctrl+Alt+R`,
  otherwise `Ctrl+Shift+Alt+Space`. The tray menu shows which one is active.
- **Add-card shortcut**: `Ctrl+Alt+N` (or `Ctrl+Shift+Alt+N`).

You can choose other keys for both, and for every other shortcut: see [Keyboard shortcuts](#keyboard-shortcuts). The keys
named in this manual are the ones they have to begin with.

## How the pop-up behaves

- It never takes keyboard focus by itself, so it can't swallow what you're typing.
  Answer with the mouse, or click the card / press the review shortcut to use keys:
  `Space` shows the answer, `1`–`9` and `0` (= 10) rate it, `E` edits, `Ctrl+Z` undoes the
  last answer, `Esc` closes. When you're done, focus goes back to the app you were in.
- It waits for a short pause in your typing (at most 90 seconds) before appearing.
  It shows over games and fullscreen windows too, unless you turn on
  *Hold cards back while a fullscreen app is in front* in Settings. When cards are being
  held back, the manager's sidebar says why.
- It shows up to *Cards per pop-up* cards, then waits *Pop up every* minutes.
- It comes up at the bottom right of the main screen. With **Settings → Reviews → Pop-ups come up on**, it can be the screen
  you're using instead. (On a second screen that's set to another scale, Windows stretches Scriptorium's windows to fit, so
  they look a little soft there.)
- A card with more on it than the screen has room for scrolls, with the wheel, the arrow keys or Page Up and Page Down. The
  ratings stay in sight.
- When nothing is due (the day's reviews and new cards are done), it stops, unless you
  turn on *When nothing is due, keep popping up cards you've already studied, as practice*
  in Settings (off to start). Then each pop-up brings studied cards as practice (see below),
  so you can review all day.

### Typing your answers

Turn on **Settings → Reviews → Type my answers in Review now** (it's off to start), and a review you start
yourself, with **Review now** or its shortcut, has a box to type the answer in. `Enter` checks it: the pop-up says how
close it is and fills in the rating it suggests. `Enter` again takes that rating, or press or click another: it's always
yours to choose.

- When the answer is English, any one of the card's meanings will do, and so will one that the dictionary gives. A
  small slip in spelling is noticed as one. If yours isn't on the card but means the same, choose a higher number.
- When it's Greek or Latin, type Greek or Beta Code (`lo/gos`), or Latin without its long marks. **Accents and breathings
  count**, under the setting, decides whether leaving them out matters. In a sentence with a gap, the form that belongs
  there is wanted; the right word in another form is suggested as *Hard*.
- Pop-ups that come by themselves never have the box, so they can't catch what you're typing somewhere else. Nor has
  **Review seen cards**.

### Fill-the-gap cards

Any card that teaches one word can ask for it in a real sentence from your own texts, with the word missing. Try to tell
from the sentence which word belongs there. If you're stuck, or several would fit, **Show the meaning** says what it means;
`M` does the same once the pop-up has the keyboard, or `Ctrl+M` while you're typing the answer.

Choose the card on the Cards page and tick **Ask for it in a sentence, with the word missing**; for several cards at
once, select them and press **Yes**. It stays the same card with the same schedule, and it's another sentence each time.
Sentences whose other words you know come first. While none of your texts has a whole sentence with the word, the card
shows as it's written.

### Cards of a form

Any form of a word can have a card of its own: ἔλυσε, *3rd singular, aorist indicative active, of λύω*. Right-click the word
in the reader and choose **Make a card of the form…**, or use **Make a card of it…** after a question on the
[Forms](#forms) tab. You can change both sides before you save. Tick **Also make one that asks for the form** to get a second card,
the other way round. They go into the deck *Forms* unless you choose another.

- The pop-up asks *What form is this?* or *What's the form?*
- A form card has its own schedule, and doesn't count as knowing the word.
- If you type your answers, abbreviations will do (`gen pl`, `aor. ind. act. 3rd sg.`), and if a form can be more than one
  thing, any of them is right.

### Cards that won't stick

When you've forgotten a card three times or more, **Not sticking?** is on the pop-up once the answer shows, and on the Cards
page beside *Deck*. It goes away once the card's gap is back to three weeks. It opens a window with:

- the word in a real sentence, **Another** if you want more, and a button to be asked for it that way from now on;
- the words on your other cards that look like it or mean nearly the same, the ones you've studied first;
- room for a hint of your own. The pop-up then has a **Hint** button, and shows it with the answer;
- **Set it aside**, which turns the card off and keeps its progress. Turn it on again here or on the Cards page.

## Undo an answer

Pressed the wrong number? **Undo**, at the top of the pop-up, or `Ctrl+Z` once it has the
keyboard, takes your last answer back: the card returns with its answer and the ratings
showing, so you can give the right one, and the card you were on comes after it. Point at
**Undo** to see which answer it would take back. After the last card the pop-up is gone, so
**Undo last answer** is also in the tray menu and at the top of the Cards page.

The card, its history, the statistics and the day's count of new cards are then just as if
you had never answered. Undo again for the answer before that one: the last 50 can be undone,
back to when Scriptorium was started. Practice answers can be undone too. An answer can't be
taken back once its card has changed in some other way: been reset, marked as forgotten or
deleted, or given a new date by **Aim to remember**.

## How many new cards a day

**Settings → Reviews → New cards per day** is 10 to begin with. If you used Scriptorium when it began
with 20, yours stays as it was. New cards are quick to add, but each comes back several
times in its first weeks, so the work goes on growing long after the first day. Under the
number, Settings says roughly what it comes to: how many days 1,000 new words take, and how
many answers a day to expect at the busiest. With the usual settings that's about 65 answers a day
at 5 new cards, 110 at 10 and 150 at 20. It's an estimate, for someone who misses nearly half
of all new words the first time and then remembers as well as the scheduler expects.

**A limit for each language** gives Greek and Latin a number each instead. Without it, new
cards come in the order they were added, so when the Greek deck came first, no Latin word
comes up until the Greek ones are done (**Order → Shuffled** mixes them, but in no fixed
proportion). It's offered when you study both. To begin with your number is shared out
evenly, and your two limits are remembered if you turn it off. A card counts as Greek if its
front is in Greek, or if its front is in English and its back starts in Greek. Any other card
counts as Latin here, even one that's only in English, like the welcome cards. (For the words you know, a card in English
doesn't count as Latin because its word happens to be Latin too, as *radius* is: the card has to look like Latin, with its
long marks or its forms, or give a meaning that a dictionary has, or be in a deck where most cards are about Latin.)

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

## Catching up after a break

When a lot of cards are waiting (60 or more, and at least two days' worth), the sidebar says so under **Review seen
cards**: *418 waiting · Spread them out…*. Click it to choose how many to do a day; each choice says about how
many days it takes, and until when. Then only that many come up each day, those that have waited longest first,
until you've caught up. **Statistics** has the same button beside *Due in the next 14 days*.

- New cards wait until you've caught up, unless you tick **Bring up new cards too**. Practice pop-ups wait as well.
- When the day's share is done, Scriptorium tells you. To do some more, click the button in the sidebar
  and then **… more today**.
- Cards you miss come back the same day, on top of the day's share.
- **Stop and bring them all up** ends it. It ends by itself when you've caught up. **Not now** hides the offer for a week.

It only limits how many come up in a day. No card's date or history changes, so the cards that wait are simply
late, as they were before.

## The 1–10 scale and how cards are scheduled

Cards are scheduled with **FSRS-6**, the memory model Anki uses, with its default
settings, until you have it [fitted to you](#a-schedule-fitted-to-you). Each card has a *stability*: how many days it takes for your chance of
remembering it to fall to 90%. It also has a *difficulty* from 1 to 10. Every answer
updates both, using how long it has really been since you last saw the card. A card comes
back when your chance of remembering it has fallen to the level you aim for (**Settings → Reviews →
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

Hover a number on the card to see exactly when it would come back.

**Mark as forgotten.** Found out you've forgotten a word between its reviews, say while
reading? Click **Mark as forgotten**: on the Cards page (the panel on the right), in the
Edit card window, or in the reader's side panel under a word whose card you've studied.
It does what answering the card Forgot would: the card comes back with the pop-ups once
the pop-up interval has passed (15 minutes unless you change it), to be learned again,
with a lapse counted, and once you pass it, its gap starts again short instead of from
the long gap it had. A new card has no such button, as it comes up anyway. It's kept in
the card's history as *Marked as forgotten*, and left out of the statistics, which count
what you answered. Straight after, the button is **Undo**, which puts the card back as it
was, until another card or word is shown. A card that's turned off is marked all the
same, but it won't come up until you turn it on again.
When you first start this version, your cards are moved to FSRS by replaying every answer
you've given, after a backup of your card file (`backups\cards.db.before-fsrs.bak`).

### A schedule fitted to you

The standard schedule goes by how long most people remember a card. You may forget sooner than they do, or need
fewer reviews. After 1,000 answers to cards you'd seen on an earlier day, Scriptorium can work it out from your own:
**Settings → Reviews → Fit the schedule to my answers**. Until then, the line there says how many you have. It takes a few
seconds, in the background, and changes nothing by itself.

It keeps your latest answers aside, works out a schedule from the ones before them, and looks which of the two, yours or
the standard one, was better at guessing which of those cards you'd remember. Yours is offered only if it was clearly
better. If it wasn't, the line says so, and nothing changes: that's the usual outcome for someone who remembers
about as well as most people do, and it can come out differently when you have a good many more answers. A difference can take a few thousand to show,
above all if you remember better than most.

If it was better, you're told what would change: how many days a card that's always Good would wait each time, and how many
of your cards would be due now. More of them due now isn't a fault of the schedule: those are the words it thinks you're
about to forget, or already have. Then:

- **Use it** moves every card you've studied to its new date, by going through all your answers again. Your cards are
  copied first (`cards-before-fitting-….db` in the `backups` folder, which is never deleted). Your answers, decks and
  statistics stay as they are.
- **Not now** leaves things alone.
- **Back to standard**, there whenever you're using a schedule of your own, moves every card back to the dates the standard
  one gives.
- **Fit it again** does the same with the answers you've given since. Once every few months is plenty.

**Aim to remember** still says how likely you want to be to remember a card when it comes back, whichever schedule you use.

## The manager window

Click the tray icon (or right-click → Manage cards) to open it.

- **Decks** (left): decks nest with `::` in their names, e.g. `Greek Top 1000::1–100`.
  Click a deck to show its cards and stats. Right-click a deck to review it now, add a card
  to it, rename, export (as a TSV file, or for Anki), reset its progress, or delete it. Give it the name of another deck and
  the two become one, after a question; if one of them was on, their cards go on coming up.
- **Tick boxes turn cards on and off.** Untick a deck in the list to turn it off (with the
  decks under it); untick a card in the Cards list (or select cards and press `Space`, or
  use **Turn off** in the panel) to turn just that card off. A card that's off keeps its
  progress but never comes up in pop-ups or reviews and isn't counted as due, until you
  tick it again. A half-filled box means some of the decks under it are off. Useful for
  chapters you haven't reached yet. The **Turned off** filter lists every card that's off.
- **The keyboard** reaches everything. **Tab** goes from one button, box or list to the next (**Shift+Tab** back), and a line
  round a button shows that it's the one: **Space** or **Enter** presses it. **Shift+F10**, or the menu key, opens what a
  right-click opens, on the row that's chosen. **Ctrl+F** goes to the search box of the page you're on. A screen reader can't
  tell the buttons from other text: the toolkit Scriptorium's windows are made with doesn't let it.
- **Practice**: has a tab for each kind of practice. **First weeks** takes you from the first letter to a page of a real text
  (see [The first weeks](#the-first-weeks)), and **Letters** says how each letter is pronounced (see [Letters](#letters)). **Sentences** gives you real sentences you can read already
  (see *Sentences* below), **Forms** drills the forms of words (see [Forms](#forms)), **Greek and Latin** is for those who study both
  (see [Greek and Latin together](#greek-and-latin-together)), **MnemoType** is a typing test on your library's texts (see *MnemoType* below), and with **Production [EXPERIMENTAL]** you write
  Greek or Latin of your own and have its grammar looked over (see *Production* below).
- **Cards**: search (Ctrl+F; accents, long marks and capitals make no difference), filter (Due, New, Learning, Review, Struggling, Turned off),
  and click a column to sort. Select a card to edit it on the right and see its gap, its
  difficulty (1–10), your chance of remembering it right now, and every rating you've given
  it. What you've changed stays there, unsaved, while you review or look at another page. Choose another card and it's
  saved, and a line at the bottom says so, with **Undo**; **Put back** undoes your changes before that. **Mark as forgotten** sends a card you've studied back to the pop-ups (see *Mark as
  forgotten* above). Select several to move, reset, turn off or delete them together. Cards you keep
  forgetting (three times or more) are *Struggling* and show in orange, until their gap is back to three weeks;
  cards that are off, in grey. **Find in texts** lists every sentence in your texts with
  the card's word in it; double-click one to read it in its place, and **Word profile** there says how the word is used (see
  [Word profiles](#word-profiles)). **Add principal parts** appears
  on a card with a Greek verb that has no principal parts yet: λαμβάνω becomes *λαμβάνω, λήψομαι, ἔλαβον, εἴληφα,
  εἴλημμαι, ἐλήφθην*. Select several cards (`Ctrl+A` for all that are listed) to do them together. Straight after,
  the button is **Undo**. Only the front changes, not when the card is due. New cards you make from a text have them
  already. There are parts for the 420 commonest verbs and for their compounds. **Add card** tells you when you have a card
  for the word already: save it again to add it all the same.
- **Notes**: notes of your own in folders, with links to each other, to your texts and to the grammars, and graphs to lay
  them out on and connect them: see [Notes](#notes).
- **Dictionaries**: every dictionary the app has: LSJ and Middle Liddell for Greek, Lewis
  & Short and Lewis's *Elementary Latin Dictionary* for Latin. Open one to browse it from
  beginning to end, or search it: type Greek, or Beta Code if you have no Greek keyboard
  (`lu/w` for λύω, `qeo/s` for θεός); Latin with or without macrons, and v or u, i or j as
  you like. Enter also finds the headword of an inflected form (ἔλυσε → λύω, tulit →
  ferō). **English meaning** finds the Greek or Latin for an English word (horse → ἵππος,
  equus). Every Greek word in an entry, and every word of a Latin quotation, is a link to
  its own entry; ← and → (Alt+Left / Alt+Right) go back and forward, and the buttons at
  the top right show the same word in the other dictionary of that language. If you study both languages there are two more:
  see [From Greek to Latin and back](#from-greek-to-latin-and-back).
- **Grammars**: Smyth's *A Greek Grammar for Colleges* and Allen & Greenough's *New Latin
  Grammar*. The first time, click **Download and set up** (Smyth about 11 MB, A&G 4 MB, a
  few seconds). Browse a grammar by its contents, or search: a section number (`1911`,
  `§ 216`, `124 D`) jumps straight there; words (`genitive absolute`, or a phrase in
  quotes, `"potential optative"`) list every section that has them, with the words
  highlighted. Every section reference (Cp. 1738) is a link; click a Greek or Latin word
  to see what it means and open it in either dictionary. **Grammar terms…** explains the terms themselves in
  plain English (see [Grammar terms](#grammar-terms)). *Hide contents* gives wide
  paradigm tables more room (Shift+wheel scrolls a table sideways). Sections also lead
  into your texts, and words in your texts lead to sections: see *Texts and grammars*.
- **Statistics** has three tabs. **Cards**: what's due today, your streak, how often you remembered cards when
  they came up for review over the last 30 days (next to the level you aim for), a 14-day
  forecast, how you've been rating, and reviews per day, or with **A year** per week. Hover a bar for its value. They're for
  the deck chosen at the left, or for all your cards. The answers you gave to cards you've deleted still count in those for
  all of them. **Save as CSV…** writes every answer in a table, for a spreadsheet or a program of your own. **Reading** and **Your week** are
  about what you read and how your week went: see [Your reading log, and your week](#your-reading-log-and-your-week).
- **Settings** has its categories at the left. What you change is kept at once:
  - **General**: the languages you study (Ancient Greek, Latin, or both, the default), First weeks, and starting with
    Windows. Untick a language and the Library, Dictionaries, Grammars and Practice pages show only the other's texts and
    books. Your cards are never touched.
  - **Appearance**: a light or a dark window, and the size of everything (see [Light or dark, and larger
    text](#light-or-dark-and-larger-text)).
  - **Colours**: the reader's colours, by level, by case and by part of speech.
  - **Pop-ups**: how often they come and with how many cards, and practice pop-ups.
  - **Reviews**: typing your answers, the schedule, and new cards per day, for all or for each language, and their order
    (see [How many new cards a day](#how-many-new-cards-a-day)). **Aim to remember** (70–97%, 90% by default) sets how
    likely you should be to remember a card when it comes back: higher means shorter gaps and more reviews. Changing it
    moves the cards you've already studied to their new dates.
  - **Reading**: what the reader says of a word you click, and [the lemmatizers](#lemmatizers-matching-each-word-to-its-headword).
  - **Notes graph**: see [Where the graph's buttons are](#where-the-graphs-buttons-are).
  - **Shortcuts**: see [Keyboard shortcuts](#keyboard-shortcuts).
  - **Your data**: open the folder, back up, go back to a copy, **Back up my cards and notes once a day** (see [Backups](#backups)), export all
    cards, export for Anki, and the manuscript pages kept for reading offline.
  - **Two computers** (see [Two computers in step](#two-computers-in-step)) and **Class packs** (see [Class
    packs](#class-packs)).
  - **Updates and about**: whether to be told of a new version, **Check now**, and **Credits and licenses** (who made the
    dictionaries, texts and tools it uses, and their licenses).

A small window leaves out what there's no room for: columns of a list, or part of what a line says. Make it wider
to see the rest.

### Light or dark, and larger text

In **Settings → Appearance**:

- **Theme**: *Dark*, *Light* or *The same as Windows*. The colours of words in your texts have a set for each, so that
  they can be read on either. Colours you pick yourself are kept for the theme you picked them in.
- **Size of everything**: from 100% to 175%, for every window, on top of what the system does. It lists only the sizes
  your screen has room for. The reader's own text size (**A−** and **A+**) is on top of this one.

Both take effect when Scriptorium starts, so **Restart now** shows beside them once you've changed one. If something is
being downloaded or imported, it asks first.

### Keyboard shortcuts

**Settings → Shortcuts** lists them all, in groups: the two that work from any program, the card that pops up, every window,
lists, dictionaries and grammars, the reader, manuscripts, writing a note, the Notes graph, presenting a graph, and
practice. The box above them finds one by its name, or by its key (`ctrl+g`).

- **To change a key**, click it, and press the one you want. `Esc` leaves it as it was. It works at once, in windows that are
  open too, and what's said about keys elsewhere in the app follows.
- **To add another**, click **+**. An action can have four. **Take it away** removes the one you clicked, and an action with
  none is only in the menus and buttons.
- **If something else has the key**, you're told what, and **Use it here instead** takes it from there. The same key can do
  different things in places that don't meet: `Ctrl+G` goes to a line in the reader, and types Greek in a note.
- **reset**, beside an action you've changed, gives it back its usual keys. **Use the usual keys for all** does that for
  every one.

Some keys can't be used, and you're told why: a letter by itself where you may be writing, and a shortcut for any program
that has neither `Ctrl` nor `Alt`. If another program has the one you chose for that, it says so: choose another.

A few are always the same: `Enter`, `Esc` and `Tab`, the arrow keys in a list or a text, copying and pasting in a box, and
what you do with the mouse while a key is held. Your shortcuts stay on this computer when you keep [two in
step](#two-computers-in-step).

### Pictures on cards

Each side of a card can have two pictures, apart from its text: a **cutout** from a manuscript
(see *Cutouts* below), to learn to read a hand, and an **image** of your own, to remember a word
by (a horse for ἵππος).

- Where a card is written (**Add card**, **Edit**, the Cards page), each side has **Add a
  cutout…** (once you have cutouts) and **Add an image…** by its name. **Add an image…** offers
  **Choose a picture file…** (PNG, JPEG, GIF, BMP, WebP or TIFF) and **Paste the image you've
  copied**. Quicker still: copy an image (in a browser, right-click it and **Copy image**; or
  copy a picture file in Explorer), click in the side's text box and press `Ctrl+V`. When what's
  copied is text, `Ctrl+V` pastes the text as always.
- A side with a picture has **Change…** and **Take it off** beside it. A side needs some text, or
  a picture of either kind. In the Cards list, `[cutout]` and `[image]` mark the sides with them.
- In the pop-up and in practice, a side shows its cutout (with where it's from), then its image,
  then its text. A card with a side that's only pictures teaches what's pictured, not a word, so
  it doesn't count towards the words you know.
- Images are kept in `cards.db` with the card (so **Back up now** covers them), at most 1600
  pixels a side: a large photo is made smaller, and one taken on its side is turned the right
  way. Deleting a card deletes its images. **Export for Anki** takes them with the cards; the
  plain TSV export can't, and says how many cards had pictures.

## Importing cards

**+ Import** takes files or a whole folder. Each line can be:

- `front, back` or `front, back, deck` (CSV or tab-separated; a file that Scriptorium exported also says which are cards
  of a form), or
- `front : back`, with `#` comment lines

The window shows how many cards there are and what the first ones look like before anything is added. A file can be in
UTF-8, in UTF-16 (Excel's *Unicode Text*), or in Windows's old Western or Greek encoding. One that Scriptorium exported comes
back just as it was, with sides of several lines.

Cards already in your collection are skipped, so importing twice is safe. Tick
*Also add reversed cards* to also get back → front cards (e.g. English → Greek).
**+ Import → A class pack…** opens a file a teacher made for you: see [Class packs](#class-packs).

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
  The cards arrive as plain Front/Back cards in decks with the same names as here. Pictures
  on cards (see *Pictures on cards*) go with them, a cutout with its library's credit under it.
  The plain **Export** (a TSV file) can't hold pictures, and says how many cards had them.
- **Only the words travel: progress doesn't.** Cards start as new in either direction.
  Cards suspended in Anki come in turned off. Exporting a deck again doesn't give Anki a
  second copy of the cards it already has (a card you've edited here arrives as a new one).

### The decks it comes with

Every copy has two decks in its deck list from the start, **turned off**: tick one (or
just its first hundred) to start learning it. They are added once, on the first start
after they arrive; delete one and it stays deleted.

- **Greek Top 1000**: words 1–524 are the Dickinson College Commentaries Greek Core
  Vocabulary (Christopher Francese, CC BY-SA), with its dictionary forms and meanings;
  525–1000 are the next commonest headwords in 54 Perseus texts (1.5 million words of
  history, philosophy, oratory, epic, drama and koine, each kind counting the same, and
  only words found in at least four kinds), their cards written for the deck.
- **Latin Top 1000**: the Dickinson College Commentaries Latin Core Vocabulary, all 997
  words (CC BY-SA).

Both decks are CC BY-SA 4.0, like the lists they come from (see [License](../README.md#license)).

Each is ten decks of a hundred, commonest first (`Greek Top 1000::1–100` …), with the
dictionary form on the front (`βουλή, βουλῆς, ἡ`, `ferō, ferre, tulī, lātum`) and the
meaning on the back.

## Reading Greek and Latin texts

The manager's **Library** page has six tabs: **Texts**, **Recommended** (see [What to read next](#what-to-read-next)),
**Saved Quotes** (see *Saved quotes* below), **Highlights** (see *Highlights and notes*), **Cutouts** (see *Cutouts*)
and **Search** (see [Searching all your texts](#searching-all-your-texts)). Texts lists your Greek and Latin texts with
each one's **level** and how much of its vocabulary your cards cover. Double-click a text (or **Read**) to open it in
the reader. Greek authors and titles are shown in Greek with the English in brackets: Ξενοφῶν (Xenophon), Ἀνάβασις
(Anabasis); Latin authors by their usual English names (Vergil, Livy), with titles as Perseus gives them. Deck names
stay English. When you have texts in both languages, **All / Greek / Latin** above the list shows one language at a
time. The page fills in as it counts, so it opens at once even when the computer has just started.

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
  than he reads. Click a text to see why it has its level. When a new version of Scriptorium works levels out
  better, your texts' own are done again the first time the page shows them.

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
  **In cards**: any card at all, even one not studied yet, unless it's turned off or its deck is: the words of a deck
  you haven't started are words to learn. **Running text**: the same
  counted over every word as you'd read it, repeats included. Names are left out of all
  three (in Greek, that's any noun the text always writes with a capital: Ἕκτωρ is Hector, not
  ἕκτωρ, "holding fast"), and so are words whose headword no dictionary has: those are counted apart
  (shown under the text's details) and underlined in the reader. In a narrow window there isn't room for every
  column, so *Running text*, *In cards* and *Words* are left out, in that order (in the narrowest, *Known* and *Level*
  too), to leave room for the titles; a wider window brings them back, and the column the list is sorted by always stays.
- **Search** (Ctrl+F), above the list: type part of an author's or a title's name, in English, Greek or Latin, and only those
  texts are listed. Esc brings the others back.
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
- **Most common words not in your cards**, and **Pre-read deck…** to turn them into cards
  before you start. It lists every word of the text you have no card for, the most common
  first, with the first 40 ticked; click a row to tick or untick it. The line under the list
  follows the ticks: *In your cards: 77% of the text → 82% with these 40*, and how many days
  that takes at your number of new cards a day. **Tick enough for** 90%, 95% or 98% ticks as
  many as it takes, and says how many that is and how long they take. **Part** offers one
  book at a time, for a text that's divided into books, chapters or poems: its words, its
  percentages and a deck of its own (`Pre-read::Iliad::1`; the whole text goes to
  `Pre-read::Iliad`). The percentages count every word as you'd read it, repeats too, but not
  names. If other new cards are waiting, it says how many. They were added earlier, so unless
  new cards are shuffled they come first; to start with the new deck instead, pick it in the
  sidebar and press **Review now**.

### The reader

The header shows the text's level, and for verse its metre. Words are coloured by how
well you know them:

| Colour | Meaning |
|---|---|
| violet | not in your cards |
| orange | new, or failed and not yet passed again |
| yellow | young: next review under a week away |
| teal | growing: 1–3 weeks |
| plain | known: 3 weeks or more |

Those are the usual colours: **Settings → Colours** changes any of them (click a
colour to pick another; a sample line shows how they look on the page), and **Use the
usual colours** puts them back. In the light theme they're darker, and known words are
black. The Library's bars use the same colours.

The **Colours** button in the reader's header changes what the colours mean. Each click
goes on to the next, and the reader remembers it:

- **Colours: level**: how well you know each word, as above.
- **Colours: case**: the case each word is in, names included. The line under the header
  shows which colour is which case, with how many words on the page are in it. Words with
  no case (verbs, adverbs, prepositions) are plain, and so are words whose case isn't
  certain. The case is the one in the word's parse, so where the lemmatizer misread a
  word, its colour is wrong too. **Settings → Colours** changes these colours, with a
  sentence in each language you study to show them on.
- **Colours: part of speech**: whether each word is a noun, a name, a pronoun, an adjective,
  an article, a numeral, a verb, an adverb, a preposition, a conjunction, a particle or an
  interjection, as the bottom bar calls it. The line under the header shows the ones on the
  page, with how many words are in each (point at one for its full name). Participles and
  infinitives are verbs, *est* and εἰμί included; "and" and "because" are both conjunctions;
  Latin has no article, so *hic* and *omnis* are adjectives. Like the cases, it comes from the
  word's parse. **Settings → Colours** has these as well.
- **Colours: off**: every word is plain.

- **Hover** a word for its headword, parse and gloss (bottom bar).
- **Click** it for its dictionary entry on the right: Middle Liddell, or switch to LSJ;
  for Latin, Lewis, or switch to Lewis & Short. The box at the top looks up any word. A name also says
  [who or what it is](#people-and-places), and a term in the parse says [what it means](#grammar-terms).
  A Greek word in an entry, and a word of a Latin quotation, is a link to its own entry.
- **Grammar**, next to the dictionaries, shows what the grammar has on the word instead:
  see *Texts and grammars* below.
- **Family**, next to that, shows the word's relatives: see [Word families](#word-families).
- **Mark as forgotten**, under a word whose card you've studied, sends that card back to the
  pop-ups (with every card of the word, if it has more than one): see *Mark as forgotten*
  above. Straight after, it's **Undo**.
- **Right-click** it to open its entry in the big dictionary (LSJ, Lewis & Short),
  **add it to your cards**, edit its card, or count a form as a word of its own. A new
  card gets the dictionary form on the front (`ὁ ἀγρός`, `ἀγαθός, -ή, -όν`; `pars,
  partis, f.`, `ferō, ferre, tulī, lātum`) and on the back a short gloss, the form you met
  with its parse, and the sentence with its citation, all editable before saving.
- **Pre-read this page…** makes cards for the page's words that aren't in your cards yet, and
  says how much of the page is in your cards before and after. For a word whose card is in a deck that's turned off, that
  card is used: it moves to the deck you choose, and is turned on.
- **Section numbers**: each paragraph starts with the section it starts in, and a section
  that starts inside it (Plato's 173b–d, in a speech that starts at 173a) is shown, small,
  before its first word.
- **Re-read**: a text that an older version imported can have something missing. Version
  1.0.0 kept only the first section letter of a paragraph (424a, but not 424b–e). Versions up
  to 1.2.2 left out the speeches next to a choral song in Greek plays (about a third of the
  *Medea*), and the numbers of some lines and sections (Sallust's 1.5, Horace's *Satires*). Versions up to 1.4.0
  had some Latin words twice, where the text's file has both an abbreviation and what it stands for: *L. Lucio Sulla*
  in Cicero's speeches against Catiline, *GaiumC.* in Nepos, *exercituru's exerciturus es* in Plautus.
  Updating the app doesn't change texts you already have: open one and click **Re-read**
  over the text, or use **Re-read** on the Library page for all of them at once. Your cards,
  headword fixes, saved quotes and place in the text stay, and move along with the words
  they belong to.
- **Underlined grey** words have a headword no dictionary has, so they aren't counted
  (the legend shows how many are on the page). Right-click one and **Choose its
  headword…**; for any other word, **Wrong headword? Choose another…**. The dialog
  lists the headwords Morpheus (for Latin, Whitaker's Words) says the form can come
  from, or type to search the dictionaries; tick **It's a name** to leave it out of the counts. Use it **everywhere**
  the lemmatizer read this form as that headword, or **only for this word here**.
  **Back to the lemmatizer's** undoes it.
- **Wrong parse?**, in the panel or by right-clicking, puts a word's form right when it has been read as the wrong case, say.
  The window lists what the tables of forms say this form of the headword can be; if the right one isn't there,
  **Another parse…** lets you say it. Use it **only for this word here** (what it offers first) or **everywhere** the form was read
  as that. The panel then says *(your choice)*, and the colours, searches, the grammar's links, word profiles and exports
  use it. **Back to what it was** undoes it. If the headword is wrong too, choose that first: the parse is worked out again
  from it.
- **Drag** over some of the text to select it, then right-click it to **save it as a quote**
  (see *Saved quotes* below) or copy it. `Ctrl+C` copies it too, without the line numbers.
- **Go to line…**, the box to the left of the page list, goes straight to a line of a poem or
  a section of a prose work, which lights up for a moment. Type its number and press
  Enter, or choose it from the list of them all, which opens at where you are. `Ctrl+G`
  puts the cursor in the box. The number doesn't have to be typed in full: `343a` finds
  Plato's 343a in whichever book it is, `103` is line 103 of the book you're in, `2.3` the
  start of chapter 3 of book 2, and `343` the start of page 343. If the text doesn't mark that
  number, it goes to the nearest one before it and says so at the bottom.
- `Ctrl+F` finds a word in the whole text: see [Finding words in the text](#finding-words-in-the-text).
- **Only this**, beside that box, shows only the line or section you go to and hides the rest of
  its page. The arrows (◀ ▶ and `←`/`→`) then go from one line or section to the next, and the
  word counts, the Grammar tab and **Pre-read** are about what's showing. Untick it, or
  choose a page from the page list, to see the whole page again. The tick is remembered.
- `←`/`→` or PgUp/PgDn turn pages, `Ctrl +`/`Ctrl −` change the text size.
  The reader remembers your page in each text. In a narrow window the header leaves out the
  level, the author, the number of pages and the A− A+ buttons, then shortens what its other buttons say
  (**Transl.**, **MS**).
- **Translation** (only for texts that have one) opens an English translation beside the reader, and
  **Manuscript** (only for texts that have one online) opens the text in a manuscript: see below.

### People and places

Click a name, and the panel says who or what it is before the dictionary entry: *Agamemnon, king of Mycenae, leader of
the Greeks at Troy*. The bottom bar says it too when you point at the name.

- It knows which text you're in where that matters: Ἀλέξανδρος is Paris in the *Iliad* and Alexander the Great in
  Arrian, and Κῦρος is one man in Herodotus and another in the *Anabasis*.
- Where a name could be one of several people and the text doesn't settle it, the line gives the likeliest ones.
- Latin first names that are shortened (*L.*, *M.*, *Cn.*) are written out: Lucius, Marcus, Gnaeus.

The names are in two lists written for Scriptorium, and they cover about nine in ten of the names you meet in the starter
texts. A name that isn't in them shows only its dictionary entry, as before. If you find a mistake, you can put it right
yourself: the lists are plain text files (see [their README](../resources/names/README.md)).

### Grammar terms

Point at a term in a word's parse, such as *aorist*, *ablative* or *deponent*, for a short explanation in plain English with
an example. Click it, or **Grammar terms…** at the top of the Grammars page, for all of them in one window, by
subject. They're explanations to get you started; Smyth and Allen & Greenough have the rest.

### Forms of other dialects

Click a word that Herodotus or Homer has in the form of his own dialect, and a line under it says what it is in Attic, the
Greek that grammars teach first: πόλιος, *Ionic. In Attic: πόλεως*, and what the difference is (-ιος for -εως). **Smyth 268 D** opens
that section of the grammar.

It says nothing when a form is Attic already, or when it isn't sure. So a form without the line may still be a rare one of
another dialect.

### Word families

The **Family** tab, next to **Grammar** in a word's panel, shows what the word comes from, what's made from it, and others that go
back to the same word: δικαιοσύνη comes from δίκαιος, which is from δίκη, and so do ἄδικος and δικαστής. The dot before each has the
colour of how well you know it. Click one for its entry.

**English relatives** are there for most of the thousand commonest words of each language: *biology* for λόγος, *culture* for
*colō*. *Akin to* means that the English word doesn't come from it but from the same ancestor, as *foot* does with πούς.

What comes from what is taken from the notes in Middle Liddell and Lewis, about 18,000 Greek words and 9,000 Latin ones. The dictionaries
are old, and now and then a newer one would say otherwise. The lists are plain text files that you can correct (see
[their README](../resources/families/README.md)).

### From Greek to Latin and back

If you study both languages, the side panel says the Latin for a Greek word under its meaning (*Latin: verbum, sermō,
ratiō, ōrātiō* for λόγος), and the Greek for a Latin one. Click the line, or the **Latin** or **Greek** button beside
the dictionaries, for the whole entry. **Settings → Reading** has a box to turn the line off.

They come from two dictionaries of Scriptorium's own, **Greek → Latin** and **Latin → Greek**, at the bottom of the
**Dictionaries** page. Type a word of either language and press Enter: it opens in the one that goes the other way.
Click any word in an entry to go across to it. Each line says how the pair is known:

| It says | It means |
|---|---|
| the usual word | Chosen by hand, for the commonest words of both languages |
| Middle Liddell, LSJ, Lewis, Lewis & Short | That dictionary gives it. The gold words are the meaning it gives it for |
| Latin took it from Greek | φιλοσοφία, *philosophia* |
| of one origin | πατήρ, *pater*. Those that no longer mean the same, such as ἄνεμος and *animus*, are listed apart |
| in the Bible 236 of 386 times | How often translators put the one for the other |
| Of like meaning | **A guess**, from the words' English. It's always at the bottom, and it's often wrong |

**How translators put it…**, at the end of an entry, opens a window with every Latin word that stands for the Greek one
in the Bible, how often, and the verses in both languages with the two words lit. It comes with the program, so it needs
no internet. **Greek text** and **Latin text** open the verse in the reader, or offer to import the book if you don't
have it. The New Testament and the Psalms were put into Latin from the Greek, so they show what translators made of a
word. In the rest of the Old Testament both were put from the Hebrew, so there the two words only stand for the same
thing. **Side by side** opens the whole chapter in both languages.

**Their forms side by side…**, beside that, opens the tables of the word and of its usual translation: see
[Greek and Latin together](#greek-and-latin-together).

Two things to know. The Latin of the Bible is late Latin: *dīlēctiō*, for ἀγάπη, is a word Cicero never used. And a
program matched the words, so one that's listed once or twice can be a slip.

### Finding words in the text

`Ctrl+F` in the reader opens a bar under the text. Type a word, part of one, or several words together. Every place on
the page is marked, and **Next** (`Enter`) and **Previous** (`Shift+Enter`) go through the whole text, turning the pages. The
bar says how many there are and which one you're at.

- Accents, breathings, capitals and macrons don't matter, nor do u and v or i and j in Latin.
- **Every form of the word** finds λόγου and λόγοις when you type λόγος. It works with one word at a time.
- Right-click a word and choose **Find every form of … in this text** to look for it straight away.
- `Escape` closes the bar.

To look in all your texts at once, see the next section.

### Searching all your texts

The Library's **Search** tab finds up to three words near each other in your texts: *ut* with a subjunctive within ten words,
or a noun and a participle side by side, both in the ablative. For each word:

- **Every form** finds the word in all its forms. Type the headword or any form of it. Without accents, λογος or *logos* will do;
  with them, they count (εἶμι isn't εἰμί).
- **As it's typed** finds just that form. A `*` stands for any letters: `*έβαλε` finds ἐξέβαλε and προσέβαλε, `*issim*` most Latin
  superlatives. Without accents, `*ας` finds -ας, -άς and -ᾶς.
- **Any parse** narrows it: an aorist participle, say. Choose as much or as little as you like. With the box left empty, any word with
  that parse will do.

Then choose how near they have to be: **Next to each other**, **Within** so many words (up to 50) from the first of them to the last, or **In one
sentence**. They're always in the same sentence. **In this order** wants them in the order you gave. **In** narrows it to an
author, a category or one text.

What's found opens in the window that **Find in texts** uses, with the words in [brackets]: double-click a sentence to read it in
its place. The number of places is how often the first word is there with the others. All your texts at once list the first 2,000
sentences; choose a text at the top to see all of its own.

**Save this search…** keeps one by a name, under *Your searches*, and there are some to try. Most searches take under a
second. One that has to look at a great many words, such as every noun in the genitive, takes a few seconds the first time.

It finds what the reader shows, so a word read wrongly is found wrongly, or missed. Correct it in the reader, and searches follow.

### Word profiles

A word's profile says how it's used. Right-click a word in the reader and choose **How … is used: its profile**, or click
**Word profile** in a dictionary, or in the window **Find in texts** opens. It has three lists:

- **Who uses it**: your texts that have it, those that use it most for their length first. Above the lists it says how many of the
  catalogue's texts have it, counted in a sample of each, and where it's commonest.
- **Its forms**: every form it has in your texts and how often, with how they share out: λαμβάνω is an aorist three
  times in four.
- **Words with it**: the words within four words of it, in the same sentence, clearly more often than chance would have them there:
  *gerō* and *īnferō* with *bellum*. *By chance* says how often they would be there anyway.

Double-click a line to see the places.

### Rare words of a text

In the Library, choose a text and click **More ▾ → Rare words…**. **Only in this text** lists the words that none of your
other texts in that language has, and **Rare anywhere** the ones that no more than one in a hundred of the catalogue's
other texts has, counted in a sample of each. Names are left out. A rare word can also be a common one read as the wrong
headword, so look at the place: double-click it.

### Saved quotes

Keep the passages you want to find again.

- **Save one**: in the reader, drag over the passage, right-click it and choose **Save
  quote**. **Save quote to** puts it straight into one of your categories, or a new one. The
  bar at the bottom says what was saved and where it's from ("Iliad 1.1–5"). Half-selected
  words are saved whole; line numbers, section numbers, scansion and headings are left out;
  verse keeps its lines; and when the speaker changes in a play or a dialogue, the names are
  kept. A quote can't run over the end of the page you're on. Saving the same passage again
  doesn't make a second copy.
- **Library → Saved Quotes** lists them, the latest first, each with the text it's from, its
  place and the day you saved it. Select one to see all of it on the right, with **Open in
  text** (or double-click it), which turns to its page in the reader and selects it there,
  **Production**, **Copy** and **Remove**. Right-click it for **Copy with its source**, which
  adds the author, title and place.
- **Click a word** of the quote on the right, and it opens under the quote as it does in the
  reader's side panel: its headword, parse and meaning, how well you know it, **Add to cards**
  or **Edit card**, **Mark as forgotten**, and its **dictionary** entries and the **Grammar** tab. Right-click it for
  the same menu as in the reader. A headword you correct here is corrected in the text too. **✕**
  (or Escape) gives the quote the whole panel again. In a low window the quote's title, and
  then its buttons, make way while a word is open.
- **Production** puts the quote on the Practice page's Production tab and has it read there: each word's form
  and what it does in its sentence, then its entry. Lines of verse are run together and
  speakers' names left out, so that the sentences are whole. `Ctrl+Z` in the box brings back
  what was there before. The page's rules are for classical prose, so expect false alarms on
  poetry.
- **Categories and your order** work as they do for texts: drag quotes and categories above,
  below or into one another, **Alt+↑** and **Alt+↓**, right-click menus, fold, and click a
  column's heading to sort. The quotes' categories are their own, apart from the texts'.
- **Search** (Ctrl+F) looks through the quotes' words, whatever the accents and capitals,
  and their dictionary forms too: `λογος` finds λόγου and λόγοις. It also looks at author and
  title, in English and in Greek, and at the place (`1.1`). With several words, a quote has to
  have all of them. What was found is lit up in the quote on the right.
- **Filters**: the language (with quotes in both), author, text, verse or prose, and when you
  saved it. They work together and with the search; categories with nothing to show are
  hidden meanwhile. **Clear** takes them all off.

**Export…**, at the top right, saves quotes in a file for a paper. Choose which: all that are listed (so what your search and
filters leave), the category you've selected, or the one quote. Then choose the kind of file:

- **For Word** (.html): each quote set in, with its author, title and place. Open the file in Word, or in a
  browser to copy from it.
- **Plain text** (.txt).
- **BibTeX** (.bib), for LaTeX or Zotero: an entry for each text, with your quotes from it as its notes.

They come in your order, under your categories. At the end is a list of the printed editions the texts were made from, with
editor, publisher and year: *Plato, Apology. In Platonis Opera, vol. 1, edited by John Burnet. Oxford: Clarendon Press, 1905.*
Scriptorium knows them for 832 texts so far; for the others it names only the digital text. They come from the texts' own
files, which have some mistakes in them, so check a reference before you hand it in.

Quotes are kept in `cards.db` with your cards, so **Back up now** covers them. Each keeps its
own copy of the words: it stays if you remove its text from the library, and **Open in text**
then offers to import the text again. Its words can still be clicked, but without the text only
what's certain from the form itself is said of them, and their headwords can't be changed.

### Highlights and notes

Mark up a text as you would a book.

- **Highlight**: in the reader, drag over some words, or click one, and press `Ctrl+1` to `Ctrl+4` for yellow, green, blue or
  pink. Or right-click and choose **Highlight**. The same key on a highlight changes its colour. A highlight can't run
  over the end of the page you're on.
- **Write a note**: press `Ctrl+N` instead, or right-click → **Write a note**. A box opens under the text. What you write
  is kept as you go; `Escape` or **✕** closes the box. A highlight with a note has a line under it. Point at it to read
  the note in the bottom bar, or click it to open the box again.
- **Take one away** with **Remove** in the box, or from the right-click menu.
- **Library → Highlights** lists them all, text by text, in the order they come. Select one to read it on the right, change its
  colour or what you wrote, or open the text there. Search (`Ctrl+F`) looks through the words you marked, their
  dictionary forms and your notes; you can narrow the list to one text, one colour, or only those with something written.

**When a text is read again** (a newer version of Scriptorium sometimes offers to, to put right how it was imported), your
highlights stay on their words, even if lines were added or numbered differently. If the new copy doesn't have those words at all,
the note isn't thrown away: it's in the Highlights tab, marked *not found*, and is looked for again the next time.

Highlights and their notes are kept in `cards.db` with your cards, so your backups have them. For longer notes, in folders
of their own, there's the [Notes](#notes) page.

### What you've finished

At the end of each page the reader has a row of buttons. **Mark this page finished** marks the page, and on the last page
of a book or of the whole text there's one for all of it. Finished pages have a ✓ in the page list. **Undo** takes a mark back.

While the reading log is on, a page is also marked by itself when you turn on to the next one after spending long enough on
it to have read it: see [Your reading log](#your-reading-log-and-your-week).

The Library shows how far you are: the **Finished** column (if the window is wide enough) and a line in the panel on the right.
**Finished…** there marks a whole text, or some of its books, at once: useful for what you read before. It adds nothing to
your reading log.

### Reading sheets to print

A page of your text on paper, with room to write between the lines and the words you don't know below. Press `Ctrl+P` in the
reader, use **Reading sheet…** at the end of the page, or drag over a passage, right-click it and choose **Reading sheet…**
to print only that.

You choose which words are listed (those that aren't in your cards, those you're still learning as well, or every word),
whether to say who the people are, how much room there is between the lines, and whether the list goes below each part of
the text or all at the end. The number after a word is its number in the list. The list has the headwords that the reader
gives the words, so if one is wrong, put it right in the reader first (**Wrong headword?** in the panel on the right).

The sheet opens in your browser. **Print** there prints it, or saves it as a PDF. Nothing is sent anywhere: it's a file on
your computer, in the folder for temporary files, so save a PDF if you want to keep one.

### How a sentence fits together

Right-click a word in the reader and choose **How this sentence fits together…**. A window opens with the word's sentence laid
out clause by clause. Each clause stands under what it belongs to. Over it is what it is (*main clause*, or the word that opens
it and what that means), and its verb is in orange.

- **Click a word** to see what it goes with: *the object of ἔπεμψε*, *goes with ἄνδρες*. The words it belongs with light up.
- **Previous** and **Next** go to the sentence before or after.

OdyCy (for Greek) or LatinCy (for Latin) reads the sentence; the window offers to install them. The first sentence takes a few
seconds, as the model has to start, and the next ones about a second. Scriptorium then checks what the model says against the
words' forms, and says so where the two don't agree.

**How far to trust it.** It's a program's reading, not an editor's. Compared with sentences that scholars had analysed by hand,
about 7 in 8 came out right as a whole, and more than 9 in 10 of the clauses. Verse does worse, and so do very long sentences.

### Two editions side by side

Editors don't always print the same words. Right-click in the reader and choose **Compare with another edition…** (or
**More ▾** in the Library) to see your text beside another edition of it, with the differences marked.

- **Which edition.** The collections have a second edition for 116 works, among them the plays of Aeschylus, Livy,
  Sallust, Petronius, and many of Lucian's and of Hippocrates's. Choose one at the top, and it's downloaded once. For
  any other text, press **Paste another…** and paste one you have, or open a text file. It can be only a part. It's
  matched by its words, so it doesn't need line numbers.
- **What's marked.** Words that differ are in gold. A gold block stands where one of the two has nothing. **Accents and
  spelling too** also underlines words that differ in only that: an accent, δ’ for δὲ, *petierunt que* for
  *petieruntque*, or an editor's way of spelling Latin (*quom* for *cum*, *adpeto* for *appeto*, *volgus* for *vulgus*).
- **Next difference** goes from one to the next. **Every difference** lists them all; click one to go to it.
- The window turns its pages with the reader. Double-click a line to go to it there.

If you paste something else altogether, it says that it doesn't look like another edition of the text.

### Texts and grammars

With a grammar set up (Grammars page), it's linked to your texts in both directions:
Smyth to the Greek ones, Allen & Greenough to the Latin.

**From a word to the grammar.** The bottom bar names a section when the word points to one
(*Smyth § 1814: the optative*). One with a question mark is what the sentence suggests, and it can
be wrong: checked against texts parsed by hand, about 4 in 5 are right. Kinds that were right less
than 60% of the time aren't named there, only in the Grammar tab. Click the word and then **Grammar**, beside the dictionaries,
for all of them, in this order:

1. sections that quote this very passage;
2. sections on the word itself (ἄν, ὥστε, *cum*, a verb that takes the genitive) or on the
   preposition it goes with;
3. sections on its form, such as the uses of the genitive. The grammar's uses are listed;
   the app doesn't claim to know which one this is. A dot marks those that something in the
   sentence points to (an ἄν beside an optative, say). Most Latin endings can be several
   cases. In a text read with LatinCy, the case it saw in the sentence comes first, and the
   others are headed *it could be*; without LatinCy they all are;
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
examples.

### Translations

821 of the 2,173 texts in the catalog have an English translation in the same collections the texts come from, among
them 18 of the 20 starter texts (all but Nepos and Pliny's *Letters*). For those, the reader's **Translation** button
opens it in a window beside the reader. The first time, it's downloaded (usually well under 200 KB; the largest, 9 MB); after that it's in the
data folder and opens without the network.

- It **goes with the reader**: turn a page and it scrolls to where that page starts, click a word and it lights up the
  passage with that word in it. So does going to a line.
- The line under the text says what's lit up. Many translations aren't divided as finely as the original (Caesar's only
  by chapters, the plays every few lines, Ovid's into long stretches), and then it says so: *11.650 is somewhere in this
  passage. It translates 11.592–748, and isn't divided more finely.* The window scrolls to about where it should be.
  When the translation leaves the place out, or doesn't mark it, it says that too.
- The small numbers are the original's, where the two line up.
- The box at the top chooses between a text's translations, if it has more than one, and Scriptorium remembers which you
  chose. `A−` `A+` (or `Ctrl +`/`Ctrl −`) change the size of the text; `Esc` closes the window.
- Under it are the translator, the publisher and the year, the collection it's from and its licence.

Three quarters are from between 1850 and 1930, and the rest are nearly all later: good for checking what a sentence
means, not always for how it's built. A translation can also be of another edition of the text, so a line can be missing, or be somewhere else.
The Old Testament's is the World English Bible, which is made from the Hebrew: the Septuagint often says something else,
and where it numbers the chapters otherwise (the Psalms, Jeremiah, Proverbs) Scriptorium goes by its numbers.

The list was made by lining up every translation in the collections with its original, and leaving out those that
didn't match: see [its README](../resources/translations/README.md).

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

**Sharing your marks.** `python -m maintenance.find_manuscripts --my-marks` reads your marks
from `library.db` (without changing it) and prints, for each manuscript, the ones the
list doesn't have yet, written the list's way and ready to add to its `"marks"` in
`resources\manuscripts\manuscripts.json`; then everyone's copy follows that far.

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
only its name and version (`Scriptorium/2.0.0`).

### Reading a manuscript yourself

Press **Read it** in the manuscript window, and a box opens under the page. Type what you see, then press **Compare** (or
Ctrl+Enter). Scriptorium finds the place in the printed text and shows how the two differ.

- **Only the letters count.** You can leave out accents, capitals and spaces. ϲ is the same as σ, *u* as *v*, and *ę* as
  *ae*. A line can begin or end in the middle of a word.
- **Words written short** are understood when they're common: θ̅ϲ̅ is θεός, and *cā* can be *cam* or *can*. With a line
  over a letter (a macron or a tilde will do), any word that has only some of its letters counts as written short.
- **What differs** is listed under the printed text. *A slip, or another word here* means the letters don't fit. *Can be
  the scribe's spelling* means the two sounded alike, as ει and ι did, or αι and ε: look at the page again to see which
  it is.
- What you type is kept for each page, with your cards, so you can go on later.

It takes at least 8 letters to find the place. Notes in the margin can't be found, as they aren't in the printed text.

A **cutout** can be read in the same way: choose it under **Library → Cutouts** and press **Compare with the text…**. What you
type there is also what the cutout says.

The printed text isn't an answer key. A manuscript can have a word that the editor didn't print, and then you've read it right
even though it differs.

### Cutouts: manuscript writing on your cards

Cut a word or a line out of a manuscript page, keep it, and put it on a card, to learn to read
the hand it's written in (Byzantine minuscule, say) alongside the words themselves.

- **Cut one out**: in the manuscript window, press **Cut out** (by the zoom buttons) and drag
  over the part of the page you want. Or, without it, hold **Shift** and drag. A bar under the
  box asks what it says (you can leave that empty, and say it later), with **Save**, **Save and
  make a card…** and **Cancel**. `Enter` saves; `Esc` takes the box away, then turns Cut out off.
  Zoom in first to cut out a small part exactly.
- The picture is asked of the library at its own sharpness (at most 2400 pixels a side), not
  taken from the screen. A page shown from its plain picture (when the library's image server is
  down) is cut out of that. The same part of the same page is kept once.
- **Library → Cutouts** lists them, the latest first, each with its picture, what it says, its
  manuscript and page, and when you saved it. Select one to see it larger on the right, with
  its text and the place the page starts at, the library's credit and licence, and **It says**,
  to write or correct what it reads (`Enter`, or click away). **Open in manuscript** (or
  double-click it) turns to its page, zooms to it and outlines it.
- **Make a card…** opens a new card with the picture on its front and what it says on its back,
  in the deck **Manuscripts** (or the last you chose). Tick **Also make one the other way round**
  for a second card: the words first, then the picture. If you hadn't yet said what the cutout
  reads, the first line of the card's back is kept as what it says.
- **Add to a card…** puts the picture on a card you have: search your cards, choose the front or
  the back, and **Put it on the card**. It takes the place of a cutout already on that side; an
  image of your own there stays.
- Where a card is written, each side has **Add a cutout…**, next to **Add an image…** for an
  image of your own (see *Pictures on cards*).
- In the pop-up and in practice, the cutout is shown above the side's image and text, with where
  it's from and the library's credit.
- **Remove** asks first. Cards with the cutout on them keep their text and images; a card with
  nothing else on that side would have nothing left to show, so it's deleted too, and the
  question says how many.
- Categories, your order, the search (Ctrl+F: what it says, the manuscript, the page, the text)
  and the filters (language, manuscript, text, when) work as they do for quotes.

Cutouts are kept in `cards.db` with your cards, so **Back up now** covers them. Each keeps its
library's credit line and licence, shown wherever it is. Most libraries let you use their
pictures for study; before you share cards with their pictures (an Anki deck, say), check what
the licence allows: many say *non-commercial*.

### Scansion

Verse is scanned: each line gets a strip above it with each foot as a band of its own,
and a gap before the next, so two dactyls or two spondees in a row are plainly two feet.
The band and its marks take the colour of the foot: violet for a dactyl (`– ⏑ ⏑`), teal for
a spondee (`– –`), grey for any other (an iamb in the senarius, the pentameter's half
feet). On the bands, `–` is a long syllable, `⏑` a short one and `×` the last, which can
be either; an orange `‖` marks the caesura, which never comes before a word that leans on the one before it (δέ, τε,
γε, μιν), as there's no pause there. Point at a foot and the status line names it
("Foot 3: spondee"). Lines in a lyric metre, and the trimeter's metra, are shown as their
parts, all violet.
**Scansion: on/off** in the header turns it off. The metre is worked out from the text
itself, by trying a sample of its lines against each one, so nothing has to be set:

- **Dactylic hexameter**: Homer, Hesiod, Apollonius, Theocritus, the Homeric Hymns
- **Elegiac couplets** (hexameter + pentameter): Theognis, Solon, epigrams
- **Iambic trimeter**: the spoken parts of tragedy and comedy

Prose isn't touched, and the few lines that can't be scanned with confidence are left unmarked, as is a spoken line that
two speakers share. Long and short come from the rules (long by nature, by position, muta cum liquida, epic correption,
synizesis); hidden quantities (α ι υ) are read from the accent where it tells, otherwise left to the metre.

**Sung verse** (choral odes, lyric dialogue, Pindar) is marked too, long and short, with `×` for a syllable that can't
be told. The lengths of α, ι and υ come from the word's ending, its dialect, and a list learned from about 50,000 lines
of other verse. Where a line clearly is one of the well-known metres (anapaests, glyconics, dochmiacs and so on), point
at it to see its name. Most sung lines stay without a name, as their metre varies and takes an editor to judge.
In a play, any line that doesn't fit the spoken metre is taken for a sung one.

In a Greek ode, the two halves of a pair have the same rhythm, so they can be checked against each other. In *Medea* and
*Antigone*, 97 in 100 of the syllables marked agree.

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

A card also counts for the other names its word goes by: one for *ā, ab, abs* for the *ab* of the texts, one for *neque*
for *nec*, one for πράσσω for πράττω, and one for ἐγώ that has ἡμεῖς on it for ἡμεῖς.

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

**Import texts…** on the Library page shows the catalog of every Greek work in Perseus **canonical-greekLit** (772
works, classical Greek) and **First1KGreek** (about 1,050 more, mostly later Greek), and every Latin work in Perseus
**canonical-latinLit** (351 works, from Plautus to late antiquity: the classical authors, then Ammianus, Augustine,
Jerome, Boethius, Bede). The Latin Bible is there too: the 73 books of the Clementine Vulgate, from eBible.org, whose
author is given as *Vulgate*. The first one you import downloads all of them (5 MB, once). The Gospel and the first
letter of John are among the easiest Latin there is. Only the languages you study are listed. Search, tick, and import;
or **Import a local clone…** to import a whole repository you've cloned with git. canonical-greekLit is the better place
to start for Greek: it's the classical canon with careful editions; First1KGreek adds Hellenistic, Roman-era and
Christian authors. **Greek starter set** and **Latin starter set** tick ten well-known works of that language to begin
with. Search works in English, Greek or Latin, Greek with or without accents (ξενοφων finds Ξενοφῶν). A catalog from
before Latin was added has no Latin works: **Refresh catalog** fetches them. **Re-read with OdyCy** or **with LatinCy**
(or **Re-read**, for texts that an older version left something out of) opens the same window with only the texts to
re-read listed and ticked; **Show the whole catalog** shows everything. **Levels in the catalog**: pick a level in the
drop-down to see only texts of about that difficulty, or click **Level** to sort. Works in the catalog are graded from
their first few thousand words. **Grade the catalog…** does it for every work of the languages you study: about 140 MB
to download for Greek, some ten minutes, and three more minutes for Latin; it can be stopped and run again, and a
refreshed catalog keeps its levels. It also does again the levels that an older version worked out, as some of those are
wrong (Lucan was a 3 and is a 6): the bottom of the window says how many there are. A text you import is graded again
from all of it.

**Manuscripts in the catalog**: the **Manuscript** column says how much of a text you can
see in a medieval or ancient manuscript that a library has put online: **Full**,
**Partial** or **Fragments**, from the best of its manuscripts; **None** when someone has
looked and found none online; blank when nobody has looked yet. Click **Manuscript** to
bring the texts with one to the top. It comes from [a list that ships with
the app](../resources/manuscripts/README.md), now for 854 texts with 2,252 manuscripts: 18 of the 20 starter texts and the works of
Lucian chosen by hand, and the rest found in the
contents lists of the Vatican Library's Greek and Latin manuscripts (with Heidelberg
University Library's for the Palatine ones), up to 8 manuscripts a text. How much of the
text a found manuscript has is the contents list's word for it, not yet checked. The
reader's **Manuscript** button shows them (see [Manuscripts](#manuscripts)).

### Your own texts

**Add your own text…**, in the Import texts window, puts in a text that isn't in the catalog: a passage from your
textbook, an inscription, something you wrote. Paste it, or **Open a file…** (`.txt`). Give it a title and, if you like,
an author; Scriptorium guesses the language and whether it's prose or verse, and you can say otherwise. **Add to the
library** imports it as any other text, so its words get their headwords, its level and cards work, and so do the
grammar and, for verse, the scansion.

**Numbers.** Greek and Latin texts have no digits of their own, so a number in the text is taken for a chapter, a
section or a line: `[1] 1 Gallia est… 2 Hi omnes…`, `1.1`, `17a`, or a number at the end of every fifth line. If there
are none, the paragraphs (or, in verse, the lines) are numbered from 1. In prose, an empty line starts a new
paragraph. A line that starts with `#` is a heading, and so is one in capitals or one like *Liber II* or *Book 2*. Where
the numbers start again at 1, a new book starts. The line under the box says what will come of it before you add it: *12 sections,
640 words, numbered 1.1–1.12 as in the text.*

In the Library, **More ▾ → Change its text…** opens the text again to correct it, and imports it anew. **Remove from library…**, there too, takes it out for good,
as it can't be downloaded again. What you pasted is kept with your cards in `cards.db`, so it's in your
[backups](#backups).

### Exporting a text with its parses

In the Library, choose a text and click **More ▾ → Export with parses…** to save it, or one of its books, with the headword and parse
of every word:

- **Spreadsheet** (.xlsx): a line for each word, with its place, headword, meaning and parse, and a column each for case,
  number, gender, person, tense, mood, voice and degree, so you can sort and filter by them. The second sheet says what
  the text is and what read it.
- **Plain table** (.csv): the same, for R, Python and the like.
- **CoNLL-U** (.conllu): the format of [Universal Dependencies](https://universaldependencies.org/format.html), for tools that
  study texts. It has the punctuation too, and each word's place as `Ref=`. What goes with what in a sentence isn't in it, so those
  columns are empty.

Your corrections are in it, and the tables have a column that says which words they are. Headings and speakers' names are left out. The
parses are a program's, so check what you rely on. The texts have licenses of their own: see **Credits and licenses**, in Settings → Updates and about, before
you share a file.

### Lemmatizers (matching each word to its headword)

For Greek, out of the box a frequency lookup table is used: it works without context, so ambiguous
forms sometimes get the wrong headword. For accuracy install **OdyCy**, which reads each
word in its sentence (about 94% of headwords right): tick it in the welcome window, or
**Install OdyCy** in Settings → Reading (or in the Import texts window). It takes a couple of
minutes, about 130 MB to download and 320 MB on disk, and nothing else to install. Once
it's installed the Library page offers to re-read your texts with it, and new imports use
it automatically. **Remove OdyCy**, in the same place, takes it away again.

**Latin** works with nothing installed: William Whitaker's Words takes every form apart by its
stem and ending, and a table of forms and the words around it help choose between the headwords
it allows.

For words read in their sentence, as OdyCy does for Greek, install **LatinCy** (Patrick
Burns's Latin model for spaCy; MIT): tick it in the welcome window, or **Install LatinCy**
in Settings → Reading, the Library or Practice → Production. It's about 155 MB to download and 310 MB
on disk, less if OdyCy is there already, as they share a Python. It's the sentence that
tells *cum* "with" from *cum* "when", and *rosa* from *rosā*, and the parse in the reader
becomes the one that fits there. Whitaker's Words still says what a form can be: LatinCy
picks among its answers, and is overruled when it says something no ending allows. It
chooses another headword than the tables alone for about one word in twenty. The Library
page offers to re-read your Latin texts once it's installed. A few passages make LatinCy go round in circles (one
in the third book of Lucretius does): after a while the import stops it, reads that passage in smaller pieces and
goes on, and says so in its window.

How both work, and where everything comes from: [Data and tools](data-and-tools.md).

## Notes

The **Notes** page has four tabs. On **Notes** you write and read them, one at a time, and that comes first here. On
**Graph** you lay them out beside each other and connect them: see [The Notes graph](#the-notes-graph). **Link map**
draws itself, from the links between them: see [The link map](#the-link-map). The folders at the left are the same for all
three, and a click in them opens a note on **Notes** and a graph on **Graph**, whichever tab you're on. On **Scripting** you can write nodes of your own for the graph: see [Nodes you write yourself](#nodes-you-write-yourself).

Notes are for what you want to write down about what you read: a page on a book, a word you're following
through several authors, questions for class. (What you mark in a text as you read is a
[highlight](#highlights-and-notes), and is on the Library page.) Your folders and notes are at the left, and the note
that's open at the right. **New note** makes one in the folder you're in, with its name ready to be typed. **More… → From a
template…** makes one with something in it already: see [Templates](#templates).

**The tutorial** is there the first time you open the page: a folder called *Tutorial*, open at *0 Start here*. It shows what
notes and graphs can do by example, with things to try on each, and a small finished project about the beginnings of the
*Iliad* and the *Aeneid*. They're ordinary notes and graphs, so you can change them as you like. When you don't need them any
more, right-click the folder and choose **Delete**: it doesn't come back by itself. **More… → Add the tutorial** brings a
fresh one. If you had notes already when you got this version, it isn't put among them, but you can add it there too.

**Read** shows the note as it reads, and **Edit** as it's written; `Ctrl+E` goes from one to the other, and so do a
double-click beside a word and `Escape`. There's nothing to save: a note is saved a moment after you stop typing, and
whenever you go elsewhere.

**Click a Greek or Latin word** and what's known of it opens under the note, as in the reader: its parse, your card for
it, its dictionary entry, the grammar and its family. Greek words are told by their letters. Latin ones can be clicked
in lines that are Latin, and in *italics*. Anywhere else, right-click a word to look it up as Latin. A word on its own
can be a form of several others. The likeliest is shown; the right-click menu has the rest, under **It's a form of
another word**.

### Writing a note

Notes are written in Markdown, which is plain text with a few signs in it. The buttons put them in for you:

| You write | It shows |
|---|---|
| `# Name`, `## Name`, `### Name` | a heading, in three sizes |
| `**bold**`, `*italic*`, `==lit up==`, `~~struck out~~` | **bold**, *italic*, highlighted, struck out |
| `- one` or `1. one` | a list; `Enter` goes on with it, and `Tab` and `Shift+Tab` move a line in and out |
| `- [ ] do this` | a tick box, which you can click when you're reading |
| `> μῆνιν ἄειδε θεὰ` | a quotation |
| `[^1]` in the text, and `[^1]: what it says` on a line of its own | a footnote |
| `![[pot.png]]` | a picture |

A new line stays a new line, and spaces at the start of one set it in, so verse can be written as it's printed. A table
is written with `|` between its columns and a line of dashes under its first row. The example has one.

- **Type Greek** (`Ctrl+G`) turns what you type into Greek letters: `mh=nin` gives μῆνιν and `a)/eide` ἄειδε. The marks
  come after their letter, as in Beta Code, and only count where a word can have them, so you can still type brackets.
- **Picture…** puts in a picture from a file. A picture you've copied can be pasted with `Ctrl+V`. They're kept in a
  folder called *Pictures* among your notes. A picture on the web only shows as a link: nothing is fetched.
- `Ctrl+B`, `Ctrl+I` and `Ctrl+H` make what's selected bold, italic or lit up, and take that off again. `Ctrl+Z` and
  `Ctrl+Y` undo and redo.

### Links and tags

- **To another note**: type `[[`, and the notes are offered as you go on. `[[Iliad 1|the first book]]` shows other words,
  and `[[Iliad 1#Proem]]` goes to a heading. A link to a note that isn't there yet is grey: click it, and it's made.
- **To a text**: write a place as you would anywhere, `Il. 1.1`, `Verg. Aen. 4.1–5`, `Pl. Ap. 17a` or `Antigone 571`,
  and it's a link that opens the reader there. It's grey if the text isn't in your library, and clicking it offers to
  get it. A name that could be two works, like `Cat. 5` or `Phil. 1`, needs its author (`Cic. Cat. 1.5`).
- **To a grammar**: `Smyth 1882` and `A&G 419` open the grammar at that section.
- **Tags**: a word after `#`, like `#homer` or `#epic/openings`. Click one to find every note that has it. Type `#` in
  the search box to see them all.

At the end of a note is a list of the notes that link to it. When you rename a note or move it to another folder, the
links to it are changed to match.

### Folders, searching and the trash

Drag a note or a folder onto a folder to put it there, or below them all to take it out. Right-click for the rest:
rename (`F2`), delete (`Delete`), a new note or folder inside, or a link to copy. Folders can go inside each other as
deep as you like.

**Search** (`Ctrl+F`) finds the notes that have all your words, in their text or their name, whatever the accents and
capitals: `μηνιν` finds μῆνιν. Put words in quotation marks to find them side by side. Words and tags can be mixed:
`#homer anger`.

What you delete goes to the trash, and **Undo** at the bottom of the page brings it straight back. **More… → Trash…**
has everything deleted before. It's kept until you choose **Empty the trash…** there.

### Templates

**From a template…** is under **More…**, in a folder's menu, and on a graph with nothing on it. Say what it's for, a
passage like `Il. 1.1-7`, a word or a subject, and it's made:

| A graph for | has |
|---|---|
| **Passage study** | the passage, its scansion, the words you don't know (ready to become cards), and room for what you see in it |
| **Word study** | the word's entry, forms and relatives, words of like meaning, who uses it in your texts, and room for where you met it |
| **Two passages compared** | both beside each other, and what they share |
| **Essay plan** | the question, what you'll say, three points with what shows them, and an [outline](#nodes-that-use-whats-connected-to-them) that writes itself from those |

And as notes: **Passage notes** (with the lines themselves in it), **Word notes**, **Reading journal** and **Lesson notes**.
What's made is an ordinary graph or note, so change anything you like.

**Your own templates**: right-click a note or graph in the list and choose **Keep a copy as a template**. The copy goes in a
folder called *Templates*, and from then on it's in that window too. Change it like any other note. Where it says
`{{date}}` or `{{name}}`, what's made from it has the day's date or its own name.

### Which notes have a word

When you click a word in the reader, the panel says which of your notes and graphs have it: *In your notes: Anger, Glory and 2
more*. Click it to open one, at that place. Any form of the word counts, with or without the right accents. As *me* and *in* are
English too, a Latin word only counts in *italics*, in a list or a table, in a link, or in a line that's Latin. **Settings →
Reading → Say which of your notes and graphs have the word you click** turns it off.

### The Notes graph

A graph is a surface without edges to lay things out on: two passages and what they share, a word through four authors,
the plan of an essay. You can have as many as you like. They're in the folders among your notes, in another colour.
**New graph** makes one. If you've never used one, begin with *4 A first graph* in [the tutorial](#notes).

**To add something**, press `Ctrl+Space`, or the **+** button. A search opens where the pointer is, and it takes:

- **the name of a thing**: *passage*, *flashcard*, *heading*. Part of it will do, and so will other words for it.
- **the thing itself**: a Greek or Latin word, some lines (`Il. 1.1-7`), or the name of one of your notes. It's offered in each
  way it can be shown.

The arrow keys go through the list and `Enter` puts it on the graph. If a thing needs to know which word or which lines, the same
box asks. `Shift+Enter` puts one there and stays open for the next.

Everything is also in the **eight menus over the graph**, by category: **Basics**, **Texts**, **Words**, **Grammar**,
**Manuscripts**, **Study**, **Actions** and **My nodes** (those [you write yourself](#nodes-you-write-yourself)). `A` opens the
same categories where the pointer is, and so does the right mouse button. All of this can be somewhere else: see [Where the graph's buttons are](#where-the-graphs-buttons-are).

**Basics** has the graph's own things:

- **Note**: one of your own, whole: a new one, or one you have. It's the same note as on the Notes tab, so what you change in one
  place is changed in the other. You can also drag one over from the list, or a whole folder. Right-click one in the list to
  put it on the graph, or to go to it if it's there already.
- **Text box** (or a double-click where there's nothing): a few words that are only on this graph. They can have everything a note
  can. If it grows, right-click → **Make it a note of its own**.
- **Heading**: large words, which you can still read from far away.
- **Frame**: a box with a title, to put things in. Moving it moves what's inside. With something chosen first, the frame goes
  around that.
- **Question**: what's under the line across, `---`, is hidden until you click it. Any text can be made one, from its own menu.
- **Sketchpad**: paper to write on by hand. See [Writing and drawing by hand](#writing-and-drawing-by-hand).
- **Image**: from a file, or one you've copied, with `Ctrl+V`. A copy of it goes in the folder *Pictures* among your notes. Its
  corners make it larger or smaller, and a double-click opens it. (Dragging a picture in from a folder's window doesn't work. Copy
  the file there instead, and paste it here.)
- **Link** (or paste an address): a name and an address. Click the address to open it in your browser, and double-click the name to
  change it.
- **Graph**: a small picture of another graph, which changes when it does. Double-click it to go into it, and the arrow before the
  graph's name brings you back.

**Click** something to choose it. **Click it again**, or double-click it, to write in it: you see its Markdown, and when you
click elsewhere (or press `Escape`) you see it formatted. In what you're not writing in, links, tick boxes and Greek and
Latin words work as in the Notes tab.

**Drag** something to move it. It lines up with what's near; hold `Alt` for it not to. Pull a side or a corner to make it
larger or smaller. With `Shift`, a corner makes the writing in it larger or smaller too. If there's more in it than it
has room for, **▾ more** at the bottom makes it high enough. Drag across an empty place to choose everything there, or
click with `Shift` to choose several.

**A small bar** shows over what's chosen, with what's done with it most: its colour, **Connect** to pull a line from it,
**Related** to bring in more like it, **Use in** for the nodes that do something with it, copying it and taking it off. Its three
dots open the whole menu, which the right mouse button has too: **Line up**, **Put a frame around them** and the rest.

`Ctrl+Z` undoes anything you did on the graph, back to when you opened it, and `Ctrl+Y` does it again. `Ctrl+C`, `Ctrl+X`
and `Ctrl+V` work between graphs too, and any text you've copied elsewhere can be pasted as a quick text. `Delete` takes
what's chosen off the graph; a note that you take off is still in its folder, and a picture's file in *Pictures*.

### Scriptorium's own things on a graph

These are in the other categories. The colour of a node's title says which one it's from: blue for texts, green for words, and
so on.

| Kind | What it shows |
|---|---|
| Passage | Any lines of a text (*Il. 1.1-7*), or a whole poem or chapter (*Catullus 85*), with your word colours, highlights and notes, and the English below or beside it |
| Quote, Highlight | The words and where they're from, with your note on a highlight |
| Word in context | The word, what it is there, and its line |
| Cutout | The picture and where it's from. A copy of it goes in *Pictures* among your notes |
| Text | How much of it you've finished, and how much of it you know |
| Dictionary entry | All of it, or one sense |
| Word | The word, what it means and how well you know it |
| Card | Its front. Click it to turn it over |
| Word list | A deck, or words you type with commas between them |
| Forms table | A declension, or the tenses you choose, with your form lit up |
| Name | Who or what a name is |
| Grammar rule, Grammar term | From Smyth, Allen & Greenough and the list of terms |
| My sentence, My translation | What you've written, and what the checker said of it |
| Statistics | Words learned, reading, reviews, cards due, your cards by level, or how much of a text you know |
| Sentence diagram | Each clause under what it belongs to, with its verb marked. It needs OdyCy or LatinCy the first time |
| Scansion | The longs, shorts, feet and caesura over lines of verse |
| Parallel passages | With the words they share in the same colour in both |
| Edition differences | Only where they differ, for the lines you name |
| Search results | A search of your texts, done again when they change |
| Highlight list | Or all of them in one text |
| Rare words | Of a text, or of one book of it |
| Principal parts, Word family, Usage | As in the dictionary, the word's panel and its profile |
| Lookalikes | Two cards that look alike, with the letters that differ marked |
| Synonyms | ἔρως, φιλία, ἀγάπη, one under another |
| Examples | Places in your own texts that show a rule of the grammar |
| Letter | How it's written and was said |
| Greek ↔ Latin | A word of each, how they're known to go together, and how the sounds changed if one was borrowed |
| Greek vs Latin | A rule in both grammars, such as the genitive absolute beside the ablative absolute |
| Transcription, Manuscript page | What you typed for a page beside the printed text, and the page itself |
| Week summary, Reading goal, Read next | A reading goal is something to have read by a day: type *Iliad 1 by 1 March* |
| Exercise | Double-click it to write your answer; what's different from the one given is marked |

**Send to graph** puts things there from where you are: right-click a word or a selection in the reader, a quote, a
highlight, a cutout, a text, a card or a deck. Dictionaries, Grammars, Statistics, Letters, Recommended, the grammar
terms, exercises and your translations have a button for it, and so have the windows for a sentence, a search, rare
words, a word's profile, two editions and manuscripts. Each saved sentence in Production has one too. It goes to the
graph you used last, or another that you choose in the menu.

Some of these take a moment, and say so while they work. **Synonyms** goes by what the dictionaries'
English has in common, so it's a start and no more: right-click it to leave out what doesn't belong, or to put in
others.

A manuscript's page, or an edition you don't have yet, is fetched from the web when you put it on a graph. Nothing is fetched
by opening a graph, so one that somebody gives you asks first, with **Get it**.

**Right-click** one for what can be changed about it: more lines of a passage, its English, which sense of an entry,
which tables of a verb. On a word in a list there's a line to leave that word out. The first line of the menu goes to
where it is in Scriptorium, and so does a double-click (except on a card). A passage that you pull higher shows as many
more lines as there's room for. **Make it a text of its own** turns what it shows into a quick text you can write in.

**Related**, on the bar over it (**Bring in what's related** in its menu), puts what goes with it beside it, with a line to each. A word brings its entry, its
card, its forms, its relatives as branches, or every place in your texts. If you study both languages, it brings the Latin
for a Greek word too, and a section of a grammar brings the same rule in the other. A passage brings its scansion, a diagram of
its sentence, the words you have no card for, or the lines after it. A note brings the notes it links to, those that link
to it, and the passages it names. What's on the graph already only gets a line.

Click a word of a passage for its panel, as in the reader. What these show is as it is now: a card's level is today's.
Each also keeps a copy. So if you delete a quote or remove a text, its box still shows what it did, with a dashed edge,
and says that it's not in Scriptorium, or not in your library. If its text or its dictionary is only missing, double-click the
box, and you can get it.

### Nodes that use what's connected to them

These are the **Actions**. Choose some things first and then one of these, from the menu, the search, or **Use in** on the bar over
them. Or put one on the graph and pull lines between it and other things. They keep up: connect another passage, or change a text,
and they change too.

| Kind | Connect | What you get |
|---|---|---|
| Get words | Passages, notes, lists | Every word with how often it comes, or only verbs, or only those you don't know |
| Count forms | Passages | A chart of the cases, tenses, moods or parts of speech. With two or more, a table of them side by side |
| Compare words | Two or more passages | The words they share, and those that only one has |
| Make flashcards | Passages, notes, lists | The words that aren't in your cards, ready to be made into cards |
| Review cards | Cards, words, passages | A review of only those cards. Practising one that isn't due doesn't change when it comes up |
| Quiz | Words, cards, passages, questions with answers | It asks what each means, one after another. It doesn't count for your cards |
| Outline | Notes, texts, quotes, frames | All of it as one document, to save for Word or as Markdown, or to make a note of |
| Bibliography | Quotes, passages, sections of a grammar | A list of works cited, with the editions |
| Print sheet | Passages | A page to print, with room between the lines and the words' meanings |

- **A frame** that's connected counts with all that's in it. In an outline it's a chapter, with its title.
- **An outline goes in the order things lie** on the graph, from the top left. Double-click it to give it a title.
- **They can use each other**: connect a passage to **Get words**, have that show only verbs, and connect it to a **Quiz**.
- **Everything on this graph**, in their menu, uses it all without any lines.
- The words are counted as the reader counts them, with your corrections, and names aren't among them.

### Nodes you write yourself

If there's no node for what you want to see, you can write one, in a few lines of **Lua**. That's done on the **Scripting** tab.

Your scripts are listed at the left. In the middle is the one that's open, and at the right is the node as it would be on a graph.
It changes as you type. The box over it says what's connected there while you try it out: some lines of a text (`Il. 1.1-7`), a word, or
words of your own, with `;` between them if there are a few. Under it is what the script prints, and what's wrong with it. Click the
number of the line to go there.

**New script** begins one, empty or from an example: a chart of first letters, the words of a passage in one case, alliteration, the
metre drawn, the words you don't know. Changing one of those is the easiest way to learn it. **Docs**, or `F1`, opens the
documentation in a window of its own. It begins with a first script in five steps, has everything a script can do with an example
of each, and can be searched. **Copy all of it as text** is for giving it to an assistant that's to write a script for you.

As you type, Scriptorium's functions are offered: `Tab` or `Enter` puts one in, `Ctrl+Space` asks for them. What the one at the
cursor does is said under the script. `Ctrl+/` makes lines comments, and `Ctrl+G` types Greek inside texts and comments.

**On a graph** your scripts are under **My nodes**, and `Ctrl+Space` finds them by their names. **Put it on a graph** does it
from the Scripting tab. Connect to one what it needs. If it has settings, they're on its right-click menu.

A script can only show something in its node. It can't reach your files, your cards or the internet, and one that never ends is
stopped. Scripts are files in the folder *Scripts* among your notes, so they're in the backup and on your other computer too. If a
graph that you put in a [class pack](#class-packs) uses some, they go along with it. **One that comes from somebody else doesn't run
until you say so**, on its node or on the Scripting tab.

If you run Scriptorium from its sources, it asks to download Lua the first time (about 4 MB). The installed app has it.

### Lines, and what they mean

Point at something, and a dot shows at each of its sides. **Pull a line** from one to something else to connect them. Let go
where there's nothing, and you choose what to put there. To move an end of a line, click the line and pull the dot at that
end.

**To choose which sides a line goes from and to**, press `S`, or turn on **Lines keep the sides you pull them from** in the menu
with the three dots. A line then stays on the side
you pull it from and the side you let go on: the right of one box to the right of another, going round them. The dots on
the box show which side that is. Hold `Shift` as you let go to do it for one line. The line's menu can change either
side later, keep the sides it's on now, or let it go between the nearest again, which is how lines are made otherwise.

**A line can start at a single word**, and end at one: μῆνιν in one passage and *iram* in another. Hold `Ctrl` and drag
from the word, or right-click it and choose **Pull a line from** it. If the word goes from what's in the box, the line
goes to the box. **Connect the boxes, not the words**, in the line's menu, does the same.

Double-click a line to write on it. Right-click it for its colour, its arrows, and its **Kind**: *alludes to*, *contrasts
with*, and others. A kind is what the line says, with a colour and a way it's drawn, so that the same thing looks the same
everywhere. **Kinds of line…** is where you make your own.

### Writing and drawing by hand

`B` turns the pen on, and `B` again turns it off. `E` does the same for the eraser. (So do their buttons, and `Escape` puts down
whichever is on.) What there is to choose about them is beside the button while they're on, and is remembered:

- **The pen** has seven colours, and is **Fine**, **Medium** or **Thick**. That's how wide the line is on the screen
  when you write it, so zoom in to write small. **Round** is an ordinary pen. **Broad edge** is a calligraphy nib held
  at 45°: a line up to the right is thin, and one down to the right is as thick as can be.
- **The eraser** takes **Whole lines** that it touches, or **Only what it's on**. One sweep is one step for `Ctrl+Z`.

Anywhere on the graph can be written on, notes and pictures too. With the pen put down you can click a line you've written
to choose it, and move it, copy it, delete it, or give it another colour. To take several, drag a box round them. A frame
takes along what's written in it, but a note doesn't take what's written across it.

**A pad** does: whatever you write on it is part of it, and goes with it when you move it. Double-click a pad to turn the
pen on. Pull its sides to have more paper, or a corner with `Shift` to make the writing larger as well. Right-click it for
its **Paper**: plain, ruled, or **For practising letters**, which has a stronger line for letters to stand on, with others for
how high small and tall ones go and how low the tails do. **Rub it all out** is there too.

The wheel, the right button and the space bar move you about while the pen is on, as they always do. A drawing tablet
works as a mouse does: how hard you press isn't seen, so the line is a little thinner where your hand is quick instead.

### Moving about on a graph

- **The wheel** zooms, where the pointer is. You can zoom in and out about a million times, and what you put down while
  zoomed far in is small to match, so there's always room for a note inside a note.
- **Drag with the right button**, or the middle one, to move about. Or hold the space bar and drag, or turn on **Pan**,
  the four arrows, for a touchpad. With `Shift` the wheel goes left and right, and with `Alt` up and down.
- **At the bottom left** is how far it's zoomed. Click the number to go back to 100%, and the frame beside it (or press `Home`) to
  see everything.
- **Map** shows or hides the little map in the corner. Click or drag in it to go there.
- **Find** (`Ctrl+F`) looks through everything on the graph, the notes on it too. `Enter` goes to the next.
- **Files**, the folder, hides the list at the left, and **Full window** (`F11`), at the top right, everything else as well.

### Where the graph's buttons are

They begin with the tools down the left side and the categories along the top. **Settings → Notes graph** has other ways, each with
a small drawing, and they work at once. They're also in the menu with the three dots at the graph's top right.

- **Where the tools are**: down the side; along the bottom, as a dock with their names; or along the top, in one bar.
- **Where the nodes are listed**: in menus along the top; in a panel beside the graph, to click or drag over, with your files in a
  tab next to it; or nowhere, for the most room, with only the **+** button.
- **What the Add button opens**, and `Ctrl+Space`: the search, a menu of the categories, everything at once, or a wheel round the
  pointer. `A` always opens the menu of categories.
- The bar over what's selected, and the colours of the titles, can be turned off.

In a narrow window the buttons leave out their names. Point at one to see it, with its key.

### Presenting a graph

**Present** shows the graph on the whole screen, one frame after another, like slides. `→`, `Space` or a click goes on,
`←` or the right button goes back, `Home` shows all of it, and `Esc` ends it. You can still drag it and zoom.

The frames come as they'd be read, from left to right and from top to bottom. To choose the order yourself, connect them: a
line from one frame to another says which is next. A frame inside another comes after it. On a graph without frames, everything
on it is shown in turn. A question's answer stays hidden till you go on, and is hidden again on the graph afterwards.

### Saving a graph as a picture

Right-click where there's nothing and choose **Save as a picture…**, or right-click a frame, or what you've chosen, for only
that. **PNG** can be opened by every program. **SVG** stays sharp however large it's printed, and its letters stay letters:
they look right where the same fonts are installed, so for another computer PNG is safer. If you use the dark theme, **On
white, for printing** gives it the light theme's colours.

### The link map

The third tab is a map of all your notes and graphs, drawn from the `[[links]]` between them. Each is a dot, larger
the more links it has, and what's linked is near each other. It's made again when you change a note.

- **Click** a dot to light up what it's linked to, and double-click it to open it. Drag one to move it. The wheel and the right
  button work as on a graph.
- **Right-click** a note or graph in the list and choose **Show it on the link map** to find its dot.
- **Tags** adds your tags as dots of their own, so that notes with the same one come together.
- **Notes without links** shows or hides the ones that nothing leads to. They're in rows underneath.
- **Only what's round it** leaves the chosen one, what it's linked to, and what those are linked to.
- **Put these on a graph** makes a Notes graph of what you see, to move about and write on.

With thousands of notes the first drawing takes a while (about 15 seconds for 5,000). You can go on in the meantime.

### Notes and other programs

Each note is an ordinary Markdown file (`.md`) in the `notes` folder of your data (**More… → Open the notes folder**), so
other programs can open them, and you can put files there yourself. What another program does to them is seen when you
come back to the window. If it changed the note you were writing in, neither version is lost: yours is saved, and the
other is kept beside it with *(changed elsewhere …)* after its name.

Graphs are `.canvas` files in the same folder, in the [open format](https://jsoncanvas.org) that Obsidian uses for its
canvases, so they should open there too, though that hasn't been tried. How a line is drawn and things put down while
zoomed far in are kept in a field that other programs don't know. Scriptorium's own things are texts to another program:
it shows the copy, and Scriptorium still knows what they are, unless the program takes that field away. What you write
by hand is in a file beside the graph, *Map.ink* for *Map.canvas*. Other programs can't show it, and can't lose it
either. If you move a graph by hand in a folder's window, move both.

Your notes and graphs are in the [daily backup](#backups). They can be kept in step between [two
computers](#two-computers-in-step), and put in a [class pack](#class-packs).

## What to read next

**Library → Recommended** suggests texts by the words you know now, one language at a time. You know a word when its card is past
the first steps, as in the reader's colours.

- **Read now**: you know at least 90% of the words in these, nine in ten.
- **With a few more words**: you'd get to 90% by learning no more than 60 words.
- **A stretch**: you know at least 80%.
- **The nearest**: if there's hardly anything in those three, the texts that need the fewest words.

Each text says why it's there: *You know about 88% of it. About 40 more words make it 90%.* Of a long work it names the one book you're most
ready for. What you've finished isn't suggested. Authors you've read come sooner, and so do well-known authors, texts with an English
translation, and easier ones. There are at most two texts by the same author in a list.

- **Read** opens a text you have, and **Pre-read deck…** makes cards for its new words, of just that book if it names one.
- **Download** gets a text you don't have yet, in the import window.
- **Hide** takes a text off the lists. **Bring back** at the top undoes that for all of them.
- **Only texts I have** leaves out what you'd have to download.

For texts you have, the numbers are exact. For the others they're estimates, from lists of words that come with the app. Checked on 99 texts, for
people who know from 150 to 3,500 words, they were within 5 points of the real number nearly every time (999 in 1,000), and
mostly within 2. How many *more words* you'd need is less sure: for most texts it's within a fifth or so, but for a long one it can be
half as many again. Names don't count as words. It can't see how hard the grammar is, so look at the level too.

Below 100 words it doesn't recommend texts yet: the commonest words will help you more than any one text would.

**Reading sets**, below the lists, are short lists on a theme, such as the trial of Socrates or Caesar in Gaul: 21 in all. **Add this set** downloads
the texts you don't have, and puts the set in a category of its own in your Library. The percentage is how much of each you know now.

**Make a set of your own…** lists texts from your Library, or single books of them, in the order you choose, with a line
on why each is there. Yours come before the ready-made ones, with **Change…** and **Remove**, and can go in a [class
pack](#class-packs).

## The first weeks

**Practice → First weeks** is for somebody new to a language: five steps, one after another. It opens at the one you're at.

1. **The letters**: a quiz on the [Letters](#letters) tab finishes it (the alphabet's in Greek, the consonants' in Latin).
2. **The first 50 words**: turns on the deck of the commonest words. Fifty of them are about half of the words in any Greek text, and
   about a third in Latin.
3. **The first forms**: the article and the commonest endings, with a link to the grammar for each table.
4. **10 real sentences**: on the [Sentences](#sentences) tab.
5. **A page of a real text**: the Gospel of John for Greek, and Nepos' *Hannibal* for Latin, unless you choose something else.

Tick a step you can do already, and it goes on to the next. **Hide this tab** takes it away when you don't need it. You get it back in **Settings →
General**. If you know 300 words or more of each language you study, it isn't shown unless you tick it there.

## Letters

**Practice → Letters** has the letters of Greek and Latin, the pairs of vowels, and the breathings, accents and other marks. Click
one for how it's said, an example, and how many people say it today if that's different. The pronunciation is that of Athens about 400 BC, and of
Rome in Cicero's day, as far as it can be worked out. If your class says some letters another way, keep to that.

**Quiz me** asks about one group of letters until you've known each of them. One you get wrong comes back a little later.

There's no sound yet: the pronunciation is written out.

## Sentences

The **Sentences** tab of the **Practice** page finds whole sentences in your own texts in which you know every word, or
all but one, two or three. You know a word when its card is past the first steps, as in the reader's colours; names don't count
as words.

- **Words new to you** chooses how many, and says how many sentences there are of each kind. Beside it you can keep to
  prose or verse, and to one category or text.
- Words that are new to you are underlined. Click any word for its dictionary entry, its parse and its card, as in the
  reader.
- **Your translation** is there if you'd like to try. **Compare** then shows the published translation of that place and
  what each word means. The app doesn't correct yours, as there's more than one good way to put it. The published ones
  are only divided by chapter, section or some thirty lines, so you're shown all of that, with the part that's your
  sentence marked. The app works out which part that is from the words, the names and how long each sentence is. It's nearly
  always right in prose. Verse that's translated freely can be a phrase or so out, and when the app can't tell, it says
  about where to look. The translation is downloaded the first time.
- What you write is kept, with your cards and in their backups. **Your translations** lists them all: double-click one
  to go back to it. Empty the box to remove one.
- **Next sentence** goes on, and **Back** goes back. **Open in text** opens the reader there.

The first time, your texts are gone through in the background, which takes a few seconds for some thirty of them. If
there are few sentences to choose from, the tab says so, and what would help: allow more new words, add easy prose, or
learn more of the commonest words. In Latin especially, with only a hundred words or so there won't be many yet. Nothing here
changes when your cards are due.

A sentence can be wrong now and then: when a word has been matched to the wrong headword, it may not be one you know. Of
100 sentences checked in each language, 99 were right in Greek and 98 in Latin.

## Forms

The **Forms** tab of the **Practice** page has three drills, for Greek and Latin:

- **Name the form**: you see a form, in a sentence of your own texts if there is one, and choose what it is: case, number, gender;
  for a verb its mood first, then the rest. Many forms can be several things, and any of them is right.
- **Give the form**: "Give the genitive plural." Type it. Beta Code will do for Greek (`lo/gwn`), and Latin needs no long marks.
- **Fill in the table**: a whole table to fill in. Return goes to the next box.

After each answer you see the whole table with the form in it, and where the grammar has a word like it. **Make a card of
it…** gives the form [a card of its own](#cards-of-a-form).

- Choose what to practise in the second row: nouns, adjectives, pronouns, the present, the other tenses, the moods, infinitives and
  participles. With nothing chosen, you get everything.
- The words are those you know, by your cards. If you know few, the commonest ones come too.
- What you get wrong comes back later in the round, and first in later rounds, until you know it the first time.
- **Accents count** decides whether leaving out accents and breathings matters. It's the same setting as for typed answers.

Nothing here changes when your cards are due.

**How sure it is.** A right answer should never be called wrong. So every form that the word's table, Morpheus or Whitaker's
Words has is accepted: βασιλῆς as well as βασιλεῖς, *ēst* as well as *edit*, *amāsse* as well as *amāvisse*. If a form counts but
isn't the usual one, it says so. Greek forms are only asked for when Morpheus has the same one that Smyth's endings give. Words for which the two
don't agree well enough, such as μυριάς, never come up. If you find a mistake anyway, please say so.

## Scansion practice

The **Scansion** tab of the **Practice** page gives you lines of verse from your own texts to scan. Choose a language
and a metre, and how you want to do it:

- **Mark long and short**: click a syllable to make it long (`–`), and again to make it short (`⏑`). Or use the arrow
  keys: ↑ long, ↓ short, ← and → to move.
- **Choose the feet**, for hexameters and pentameters: say what each foot is, with the buttons or with 3 (`– ⏑ ⏑`) and 2
  (`– –`).

**Check** marks what's right, and **Show me** gives the answer. Click a syllable to see why it's long or short: *a
diphthong*, *two consonants after it*. A line you got wrong comes back in the same round.

Only lines that the app is sure of are asked. Lines that could be scanned in two ways, and the odes of Greek plays,
never come up.

## Greek and Latin together

If you study both languages, the **Practice** page has a **Greek and Latin** tab, with six parts.

- **Match pairs**: Greek words at the left, Latin ones at the right. Click one, and then the one it goes with. The pairs are of
  the commonest words of both languages, or only of the words in your cards. At the end you can make cards of the ones you had
  wrong, with Greek on the front or with Latin. They go in the deck *Greek and Latin*.
- **Translate a verse**: a verse of the New Testament or the Psalms, to put into the other language. **Compare** (or `Ctrl+Enter`)
  shows the Bible's under yours. Green words are as they stand there, gold ones are the same word in another form, and purple
  ones are another word for it: *sermo* where the Vulgate has *Verbum*. Only words are compared, not their order, so yours can
  be as good and still look different. Greek can be typed in Beta Code.
- **Words you half know**: Latin words you have no card for that are kin to a Greek word you know, or were borrowed from one, and
  the other way round. The commonest come first. **Make cards of them…** lets you choose which.
- **Forms side by side**: the tables of a Greek and a Latin word beside each other, such as λόγος and *dominus*, or λύω and
  *amō*. Endings that are one and the same light up, and a line says why. Type both words, or one of them and it finds the
  other.
- **Texts side by side**: 49 places where a Latin text has a Greek one behind it, such as the start of the *Aeneid* and of the
  *Odyssey*. **Open both** puts the two readers next to each other, each at its place. If one isn't in your library, the button
  offers to import it.
- **Lookalikes**: words that look related and aren't, such as θεός and *deus*, with what each does go with.

**The Bible in both languages** opens from **Texts side by side**, from *How translators put it*, and from **More ▾** on a book of
the Bible in the Library. It shows a chapter with the two languages next to each other. Point at a word, and the one that stands
for it lights up. Click a word to see what's known of the two.

A program matched those words. Read through by eye, about 98 in 100 were right in the New Testament and the Psalms, and about 92
in 100 in the rest of the Old Testament. Where it isn't sure, it lights up nothing.

**A text's words.** In the Library, choose a text and click **More ▾**. **Greek words in it…**, for a Latin text, lists the words
that Latin took from Greek and those of one origin, and **How the sounds changed** shows what became of the Greek sounds: φ is
*ph*, -ος is *-us*. For a Greek text it's **Words Latin has too…**. **Its models and echoes…** is there if the text is among the
49. Lewis and Short say which words were borrowed. They wrote in 1879, and a few of those are doubted now.

**The same rule in the other language.** Under a section of Smyth or of Allen & Greenough, a line says where the other grammar has
the same rule, and how the two compare: the genitive absolute and the ablative absolute, for example. Click it to go there, and
use ← to come back. There are 183 of these, matched by hand.

## MnemoType

The **MnemoType** tab of the **Practice** page is a typing test on passages from your library.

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
  marks. The same goes for every other text box in the app.

**Keyboard cheatsheet**

When you type Greek, the **Keyboard cheatsheet** button, top right, opens a window that shows how to type
polytonic Greek. Pick a keyboard from its list:

- Windows' own Greek Polytonic
- GreekKeys, the Society for Classical Studies' keyboard for Windows
- a Mac's own Greek Polytonic
- Linux's Greek (polytonic)

It opens on your system's own keyboard, and remembers the one you pick.

- **The keyboard drawing:** what each key types; small, at the top, is the same key with Shift.
  A coloured key is a mark: press it, then the letter. Its colour is that mark's colour in the
  test, so a missed breathing (green) is the green keys.
- **with AltGr** (**with Option** on a Mac) shows those keys' other level.
- **The table:** every accent, breathing, iota subscript, diaeresis and long or short mark,
  with the keys that type it, and the raised dot, question mark and apostrophe.
- **Underneath:** how to add the keyboard to your system.

The window stays above MnemoType while you type; Esc closes it.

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
and a half at 60. Getting 8% of letters wrong roughly halves that.

Card pop-ups wait while a test is running.

## Production [EXPERIMENTAL]

It's the last tab of the **Practice** page, for **sentences of your own** and for **exercises** (see below). Write a
sentence of your own, press **Check** (or Ctrl+Enter), and the page says what may be wrong with its grammar. Take what
it says with a grain of salt. A program reads the sentence and can misread it, most of all when the sentence has a
mistake in it; its rules know only common mistakes; and when it notices nothing, that **doesn't mean the sentence is
correct**. It doesn't rewrite or translate anything.

**Writing.** Type Greek, or Beta Code (`o( a)/nqrwpos tre/xei`), which is shown in Greek
as you type. Accents are optional: the ones you leave out are filled in, and a word that
could be accented another way (τις, τίς) gets a button under the box to choose. Latin needs
no long marks. **Save** keeps a sentence with your cards (and in their backups), and
**Saved sentences** lists them. A passage you've saved from a text can be read here too: choose
it under **Library → Saved Quotes** and press **Production**.

**What it noticed** comes in two groups: *Looks like a mistake*, for things the forms
themselves rule out (τοῖς μαθητάς; ἐν with an accusative), and *Check this*, for things
that are often wrong but may be meant. Each says why in a line, with a link to the section
of Smyth or Allen & Greenough, and to examples in your texts where the section has a
search for them. It looks at:

- agreement: article, adjective and noun; subject and verb; relative and antecedent; the two
  halves of a genitive or ablative absolute (*urbe captam, hostes fugerunt*);
- the case a preposition takes, or a verb that takes the genitive, dative or ablative;
- the object's case, a missing verb, two subjects for one verb, two accusatives with *dare*;
- moods: the subjunctive after ἐάν, ὅταν, ἵνα and *rogo ut*, in an indirect question (*nescio
  quid dicas*) and after an *ut* that means "so that"; the infinitive after βούλομαι,
  *possum* or *noli*, and its subject in the accusative; οὐ and μή, also in forbidding (μὴ
  γράφε, not οὐ γράφε);
- "in" for "into" with a verb of going, and *in* with the name of a town;
- οὐ, οὐκ and οὐχ, ἐκ and ἐξ, *a* and *ab*, Greek accents, the place of an adjective or
  οὗτος beside the article; words no table knows.

The rules are for Attic prose and classical Latin prose. **Poetry and other dialects will
likely set off false alarms**, as Homer's grammar isn't Xenophon's. On 1,766 sentences of
ancient prose, half Greek and half Latin, *Looks like a mistake* came up about once in 120,
sometimes because of a slip in the text's own file. *Check this* came up in about 4 in 100 of
the Latin ones and 12 in 100 of the Greek, mostly for words the tables of forms lack: Aesop
and Longus have many, Plato and Xenophon few. It misses mistakes too, above all wrong words,
tenses and voices, which it doesn't look for. Of 50 mistakes of the kinds above, planted in
short made-up sentences the rules hadn't been tried on, it noticed 48.

**The gloss.** Under that, every word has the form it was read as, what it goes with, and
its own meaning in the dictionary. Then, word by word: the form written out, what else the
same spelling can be, and the start of the entry in LSJ (or Middle Liddell) or Lewis &
Short (or Lewis), with the rest a click away. It's put together from the tables and the
books; nothing in it is a translation of the sentence.

It needs OdyCy for Greek and LatinCy for Latin (see *Lemmatizers*), which the page offers
to install. The first check takes a few seconds while the model starts; it's let go after
ten minutes without use.

### Writing exercises

Press **Exercises** at the top of the page for something to write: 154 exercises in Greek and 152 in Latin.

- **Change** a sentence, as the task says: put it in the past, or make it passive.
- **Join** two sentences into one, for example with a participle or a relative clause.
- **Translate** a short sentence into Greek or Latin.

Choose the kinds you want, and how hard they should be: **Simple**, **Fuller** or **Harder**. Press **Check** and you
see a model answer with your words compared to it, or **Show the answer** if you're stuck. If OdyCy or LatinCy is
installed, the page looks over the grammar of your answer too. Each exercise links to the section of Smyth or Allen &
Greenough that it's about. Those you've done don't come again until you've been through all that you chose.

**There can be more than one right answer.** Word order is free, and another word can be just as good. So the page never
says your answer is wrong; it shows where it differs. The exercises and their answers were written by hand, and may have
mistakes. They're in plain files that you can correct: `resources\exercises\greek.tsv` and `latin.tsv`.

## New versions

Once a day Scriptorium asks GitHub, where it's published, whether there's a newer version than yours. When
there is, and it has a file for your kind of computer, the bottom of the main window's sidebar says
*Scriptorium 2.1.0 is out*, with **See what's new**, which opens that version's page on GitHub in your browser
(what's new in it, and its installer for Windows, Mac and Linux), and **Skip this version**, after which only
the one after it is offered. The tray icon says so once, and its menu gets *Get Scriptorium 2.1.0…*. Nothing
is downloaded or installed for you: install it from that page as you did the first time, and your cards and
texts stay as they are (see "Where data lives").

It asks a minute or so after Scriptorium starts, if a day has gone by since it last heard back, and then once a
day while it runs. It sends only the program's name and version, as it does to libraries, nothing about you or
your cards; GitHub sees your internet address, as any website does. Without the network nothing is said: it
tries again an hour later. **Settings → Updates and about** turns it off (*Tell me when there's a new version*), asks
straight away (**Check now**), and says what the last check found; the welcome window has the same tick box,
and until you've answered that window it doesn't ask. A version counts as newer by its number: two builds of
the same version are the same to it.

## Your reading log, and your week

**Statistics → Reading** shows how much you read: words and time today, how many days in a row, and two charts of the last 30
days. Below them is every page you were on.

- **Time** counts while the reader (or its translation or manuscript window) is the window you're using. It stops when you haven't
  touched the mouse or keyboard for five minutes.
- **Words** count when you turn on to the next page after spending long enough on this one to have read it, which is taken to
  be a minute for every 250 words. Leafing through doesn't count. **Mark this page finished**, or marking all of a book or text
  at its end, counts the page you're on too, if you've been on it that long; if not, the bottom of the window says so. **Undo**
  takes both back.
- **Marking isn't reading**: what you only mark as finished shows under *Your week*, but adds no time or words here.
- **To correct it**, choose a line. Change its minutes or its words and press **Save**, or take the line out with **Take it out**.
  A page whose words don't count, because you weren't on it long enough or didn't go on, says *not counted*.
- Untick **Keep this log** to stop it. What's in it stays until you take it out.

**Statistics → Your week** looks back at the last seven days: words learned, cards that slipped, and words and time read,
each next to the week before. ◀ goes further back.

- **Words you learned**: a word counts the first time you pass its card.
- **What slipped**: cards you knew and then didn't. Select one and choose **Help with it…** (or double-click it) for a real sentence with the
  word, the words you may be mixing it up with, and room for a hint of your own.
- **What you read**: each text, with what you finished and how many notes you made.

It all stays on your computer, in `cards.db`.

## Two computers in step

If you use Scriptorium on two computers, **Settings → Two computers** keeps them in step. It's off until you turn it on.
They meet in a folder that both can see: one that OneDrive or Dropbox keeps the same on both, one on your network, or
one on a USB stick. Nothing goes anywhere else.

**To turn it on**, choose the folder on the first computer (**Choose the folder…**, then **Start**). When the folder has
arrived on the other computer, choose the same one there. Before anything is done you see what's on each and what they'd
come to together. If some cards say something else on the two, you choose which counts. **Put them together** copies
your cards into the `backups` folder first.

**What's kept in step**: cards with their pictures, every answer you've given, your [notes](#notes) and graphs with their
folders, pictures and handwriting, highlights and what you wrote on them, saved quotes,
cutouts, what you've finished, the reading log, your translations, what you wrote in Production, what you've read in
manuscripts, your own texts and editions you pasted, reading sets of your own, saved searches, your Library's
categories, headwords and parses you've put right, where you are in each text, and the settings that are about how you
learn (the languages, how much you aim to remember, new cards a day, the reader's colours).

**What isn't**: texts from the collections, dictionaries and grammars, which each computer downloads for itself; files over
100 MB among your notes; and settings that are about the computer, such as light or dark, the size of the text and when pop-ups come. If the other
computer has texts that this one hasn't, Settings says so, with **Get them…**.

**How it goes together**

- Answers from both count. If you answered cards on both, when each comes back is worked out from all your answers.
- What you change, add or delete on one is changed, added or deleted on the other. If you changed the same thing on both
  before they'd met, the later change counts. When that was something you wrote (a card, a hint, a note, a translation),
  the other version is kept: **Look…** in Settings shows it, to copy what you want from it.
- If you changed the same note or graph on both, both stay among your notes. The later one keeps the name, and the
  other is beside it with the computer's name and the day after its own, as *Anger (Laptop, 2026-12-24)*. What's deleted on one
  goes to the trash on the other, and a note that you changed there in the meantime stays.
- It looks in the folder shortly after Scriptorium starts and every 30 seconds after that, and writes there at most
  every five minutes and as you quit. It waits while a card is up or something's being imported. **Do it now** does it
  at once, or as soon as the card is answered.
- If the folder isn't there (the stick is out, say), go on as usual. It's all put together when the folder is back, even
  a month later.
- Before it deletes many cards at once, it copies your cards into `backups`.

Give OneDrive a moment to finish before you shut a computer down: what hasn't been sent can't arrive on the other one.
If only part has arrived, Scriptorium waits for the rest. The clocks of both computers should be about right, as the
later change is the one that counts. Use the same version of Scriptorium on both: what a newer one wrote is left alone
until you update the other.

**After putting a backup back** (see [Backups](#backups)), Settings asks which you want: **Bring it up to date**, so
that what you did since comes back from the folder, or **Go back everywhere**, on the other computer too.

**Stop** turns it off for this computer. Nothing is deleted anywhere. The folder (*Scriptorium in step*) isn't a backup:
its files only make sense to Scriptorium.

## Class packs

If you teach, you can give your students one file with your decks, texts, notes, graphs and reading sets: a class pack.

**To make one**, choose **Settings → Class packs → Make a class pack…**. Give it a name, say who made it and what it's
for, and tick what goes in. Ticking a deck or a heading ticks everything in it. The line at the bottom says what it
comes to. **Save the pack…** writes a file ending in `.scriptorium`, to send by email or put wherever your students get
their files. What you ticked is remembered for the next time.

- **Decks** go with their pictures and their gaps. Your answers, when your cards come back, your own hints and which
  cards you've turned off don't.
- **Texts** from the collections go in as a list: each student's Scriptorium downloads them. Texts of your own go in
  whole, so make sure that you may pass them on.
- **Notes and graphs** go in as you wrote them, with their pictures and handwriting. If a graph has notes on it that you
  haven't ticked, the line at the bottom says so. Scripts that its nodes are [written in](#nodes-you-write-yourself) go along, and
  don't run at your students' until they say so. How well you know a card, your statistics and your answers are taken out of
  the copies on a graph.
- **Highlights and their notes** go in text by text, with the texts they're about.
- **Reading sets** are the ones you made (see [What to read next](#what-to-read-next)). Their texts go with them too.

What you've read, your statistics and your settings are never in a pack.

**To open one**, choose **+ Import → A class pack…** above the decks, or **Settings → Class packs → Open one…**. You see
what's in it, and how much of it you have already, before anything is added. **Add it** only adds: cards come in as new,
cards you have already are left as they are, and nothing of yours is changed or deleted. If the pack names texts that
you don't have, **Import them…** gets them, and the notes in them find their places as they arrive. Notes and graphs go in
a folder with the pack's name, where you can change them as you like. Opening the same
pack twice adds nothing twice, so a teacher can send a longer one later in the term.

## Where data lives

The installed program keeps everything in **`%APPDATA%\Scriptorium`**, which updating or uninstalling it never touches.
Run from the sources, everything is in the **`data`** folder next to the program (Settings → *Open data folder* opens
either): `cards.db` (your cards, settings, headword choices, saved quotes, notes, reading log, your translations, the
texts you added yourself, the editions you pasted and what you've read in manuscripts), `library.db` (imported texts,
levels, and your own page marks in manuscripts), `lexicon.db` (Greek dictionaries), `latin.db` (Latin dictionaries,
Whitaker's Words and the core list), `grammar.db` (Smyth, Allen & Greenough), `morph.db` (Morpheus forms), all SQLite,
plus `notes\` (the [notes](#notes) you write, as Markdown files, and your graphs; `notes.db` is what searches them, and is made again if
you delete it), `backups\`, `sources\` (downloaded files the tools build from), `translations\` (the English
translations you've opened; delete any you like, and it's downloaded again when you want it) and `manuscript_cache\`
(manuscript pages kept for reading offline; Settings clears it). `editions\` has the other editions you've compared a
text with. `sentences.db` is the list of sentences that the Sentences tab and fill-the-gap cards choose from; if you
delete it, it's made again. Errors are logged to `error.log`, which keeps the newest of them, up to a megabyte. Keep the `data` folder when you update or move the
program. Set `SCRIPTORIUM_DATA` to use another folder. While Scriptorium runs, `library.db` has two companions,
`library.db-wal` and `library.db-shm`: the library is in WAL mode, so the window reads it while an import saves texts.
They go when it closes; to copy the folder by hand, quit Scriptorium first.

### Backups

On every day that your cards have changed, Scriptorium copies `cards.db` into the `backups` folder, in the background, a
minute or so after it starts (or after midnight, if it's running then). The copy is called
`cards-auto-20261221-093000.db`, after the day and the time. The newest 10 are kept, and further back the last of each of
5 weeks and of 12 months, so that you can undo what you only notice much later. Your [notes](#notes) are copied
the same way, when they have changed, into one file, `notes-auto-20261221-093000.zip`. (If the copies come to over a
gigabyte, because of large pictures, fewer are kept.) **Settings → Your data → Back
up my cards and notes once a day** turns it off; under it is when the last copy was made. **Back up now** makes one
whenever you like, and those are never deleted, nor is the one made before a [schedule fitted to
you](#a-schedule-fitted-to-you) is first used. They're on the same disk as your cards, so copy one somewhere else now
and then.

To go back to a copy, choose **Settings → Your data → Go back to a copy…**. It lists the copies there are, with how many cards
and answers each has. **Go back to it…** asks first, copies how things are now, and starts Scriptorium again with the copy.
If you change your mind, go back to the copy it has just made. If this computer is kept [in step with
another](#two-computers-in-step), Settings then asks which of the two should count.

If Scriptorium doesn't start any more, do it by hand: rename `cards.db` in the data folder to something else, copy the backup
you want out of `backups` into the data folder, and name the copy `cards.db`.

To go back to a copy of your notes, open the `.zip` and copy what you want from it into the `notes` folder.

The texts from the catalog aren't in these copies, as they can be downloaded again. The ones you added yourself are: if
`library.db` is ever lost, they're still listed in **Import texts…**, to tick and import again. When a new version has to change something in
`library.db`, it copies the whole file to `backups` first, once: the first one to do so was the version that put right
the headwords of texts already in the library (τις and τίς, εἷς, and names without their capital), and its copy is
`library.db.before-headwords.bak`. A later one put right names that had been read as an ordinary word (Μῆδοι, the Medes, as
μῆδος, a counsel), and Homer's ῥ’; its copy is `library.db.before-names.bak`. You can delete both when you're happy with how your
texts look. `cards.db` is copied
the same way, once, before a version adds something to every card: `cards.db.before-card-ids.bak` is from the version that
gave each card a number of its own that stays the same on every computer.

### If you run it from the sources

The data is next to the program then, and not in `%APPDATA%`, because a program started from inside a Store-installed app
(an AI assistant's terminal, for instance) gets that app's private copy of AppData. The
same program started from the desktop would then find an empty one: no cards, no
dictionaries. The first time it starts without a `data` folder, the program copies in
what it finds in `%APPDATA%\SRS Overlay` (where it kept its files when it was called SRS
Overlay); if the program's folder can't be written to, it uses `%APPDATA%\Scriptorium`.

### OdyCy and LatinCy

OdyCy goes in `%LOCALAPPDATA%\Scriptorium`: its Python in `python\`, its environment in
`nlp-venv\` (about 320 MB together). LatinCy shares the Python and has its environment in
`latin-venv\` (about 240 MB). One made by hand under the old name, in
`%LOCALAPPDATA%\SRS Overlay\nlp-venv`, still works. Uninstalling the program removes
OdyCy and LatinCy too (they can be installed again).
