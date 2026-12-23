# Word families

What the side panel's **Family** tab shows: what a word comes from, what's made from it, and its English relatives
(`texts/families.py`, `ui/family_tab.py`).

## `greek.tsv` and `latin.tsv`

```
δικαιοσύνη	δίκαιος
ἐπιδείκνυμι	ἐπι- δείκνυμι
rēx	~regō
```

A line has a word, a tab, and the parts it comes from, with spaces between them. A part that ends in `-` is a prefix; one
after `~` is of the same root, but the word doesn't come from it. The commonest words come first, and those in fewer than two
of the catalog's texts are left out.

They're made by `python -m maintenance.make_families`, from:

- what Middle Liddell and Lewis's *Elementary Latin Dictionary* say of a word's origin, and how they divide compounds with a
  hyphen. Lewis's list of roots is from 1890, and is only used where it still holds (`maintenance/latin_roots.tsv`);
- the letters of compound verbs, and of nouns and adjectives with a common ending, where there's no doubt;
- `maintenance/family_fixes.tsv`, written by hand after reading the 2,500 commonest words' lines. **Correct a word there**, not
  here, as these files are made anew each time.

## `english_greek.tsv` and `english_latin.tsv`

```
πατήρ	patriarch, patriotic; akin: father
```

English words that come from a word of the Top 1000 decks, and after `akin:` those that go back to the same ancestor. They
were written for Scriptorium by hand, so they can have mistakes, and can be corrected right here. Several words with the same
relatives stand before the tab, with commas.

## Whose they are

The families are drawn from the dictionaries of the [Perseus Digital Library](https://github.com/PerseusDL/lexica), CC BY-SA
(Middle Liddell: Liddell and Scott, in Helma Dik's Unicode edition; Lewis: Charlton T. Lewis), so these lists are CC BY-SA 4.0
too.
