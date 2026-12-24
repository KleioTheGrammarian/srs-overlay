# Writing exercises

`greek.tsv` and `latin.tsv` are the exercises of the Production tab (`production/exercises.py`), about 150 for each language.
They were written for Scriptorium, not taken from a textbook, so they're under the same licence as the program.

One exercise a line, with a tab between its parts:

| Part | What it is |
|---|---|
| `id` | `c` (change a sentence), `j` (join two) or `t` (translate one), and a number. Which ones you've done is kept by it, so give a new exercise a new number and leave the others as they are |
| `level` | 1, 2 or 3 |
| `section` | the section on it in Smyth (Greek) or Allen & Greenough (Latin) |
| `task` | what to do. Empty for a translation |
| `given` | the sentence to start from |
| `answers` | the model answer, then others that are as good, with ` | ` between them |
| `words` | the words to use, if they're to be shown |

Accents, long marks and punctuation don't count when an answer is compared with these, and an answer that isn't here is never
called wrong. If you know another good answer, add it.

Every answer has been read by the Production tab's own checker, with OdyCy or LatinCy.
