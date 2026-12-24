# From Greek to Latin and back

`across.db` is the two dictionaries on the **Dictionaries** page, Greek → Latin and Latin → Greek, and the Greek and the Latin
Bible, verse by verse, for **How translators put it** (`texts/across.py`, `ui/translators_window.py`). It's an SQLite file, and the
app only reads it.

- `words` has 17,720 Greek words and 15,895 Latin ones.
- `pairs` has a Greek and a Latin word together, and in `how` the way each is known. More than one can be true of a pair:

| Known because | Pairs | Where it's from |
|---|---|---|
| it's the usual word | 2,469 | Written for Scriptorium, for the commonest words of both languages |
| a dictionary states it | 2,860 | "Lat. *ira*" in Middle Liddell and LSJ; "= περιφέρεια" in Lewis & Short |
| one language took it from the other | 7,669 | Lewis, Lewis & Short, LSJ |
| translators used it | 5,512 | Counted in the Bible |
| the two have one origin | 430 | Written for Scriptorium: the old dictionaries' etymologies are often out of date |
| the two mean something alike | 18,387 | **A guess**, from the words' English meanings. The app always calls it that |

- `books` has the verses: Westcott and Hort's New Testament and Swete's Septuagint, and the Clementine Vulgate. The New Testament and
  the Psalms were put into Latin from the Greek. In the rest of the Old Testament both were put from the Hebrew, so those are
  counted apart. Ecclesiastes, Daniel and the books outside the Hebrew Bible aren't in it.

The words of the verses were matched by a program: the usual way of matching a text with its translation (IBM's Model 1), from
the Greek side and from the Latin side, and only where both agree. **The Bible in both languages** lights up those matches. A pair counts as sure if it turns up often enough for both
words, or if the two words' English meanings agree as well.

**How right it is.** Of 200 pairs taken at random from the sure ones and judged one by one, 197 were right. About half of those were words
Latin took from Greek, which are easy; of 130 of the others, 120 were right. What was wrong there was put right, with its causes,
and of 70 new ones after that, 67 were right. The guesses are another matter: of 640 common words, the right one came first about
a third of the time.

**How well the verses are matched.** Read through by eye, about 98 in 100 of some 330 matches were right in the New Testament and
the Psalms, and about 92 in 100 of some 130 in the rest of the Old Testament. The same program was also tried on another kind of
text, 100 passages of the Greek historians with a Latin translation that experts matched word by word (Ugarit, CC BY-SA, not in
the app): 86 in 100 of its matches agreed with theirs, and it found 42 in 100 of their pairs. So it leaves out much more than it
gets wrong.

## Three lists written by hand

These are plain text, a line for each and tabs between the columns. Change them in any editor that keeps the tabs; the app reads
them when it starts.

| List | A line has | Lines |
|---|---|---|
| `grammar.tsv` | a rule, its sections in Smyth, its sections in Allen and Greenough, how the two compare | 183 |
| `models.tsv` | a Latin text and a place in it, the Greek one and the place there, what it is, a note | 49 |
| `lookalikes.tsv` | a Greek word, a Latin one, and why they aren't related | 28 |

## Corrections

To correct a pair, change the lists in `maintenance/` (`greek_latin_common.tsv`, `latin_greek_common.tsv`, `greek_latin_kin.tsv`,
`greek_latin_wrong.tsv`) and run `python -m maintenance.build_greek_latin write`, which says what else it needs.

Made on 24 December 2026. CC BY-SA 4.0, as it's made from works under that license: see `CREDITS.md`.
