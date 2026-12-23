# Who the people and places are

`greek.txt` and `latin.txt` say who or what a name in a text is, in one line: what the reader shows when you click a name.
They were written for Scriptorium by hand, so they can have mistakes. They're plain text: open one in Notepad, correct a
line or add one, save it, and start Scriptorium again.

```
Ἀγαμέμνων | Agamemnon, king of Mycenae, leader of the Greeks at Troy
```

A line has a name, a `|`, and who it is.

- **Several spellings** go before the `|`, with commas: `Αἰγεύς, Αἰγέας | Aegeus, king of Athens`. The accents needn't be
  right, and the other cases (Ἀγαμέμνονος) are found by themselves.
- **One text only.** Some names are someone else in each text. Put the text between two `|`:

  ```
  Κῦρος | tlg0016 | Cyrus the Great, who founded the Persian empire
  Κῦρος | tlg0032.tlg006 | Cyrus the Younger, who marched against his brother
  ```

  `tlg0016` is an author, Herodotus, and `tlg0032.tlg006` one work, Xenophon's *Anabasis*. Several can stand there, with
  spaces between them. The line for the work comes before one for its author, and that before a line for any text.

  Some authors: Homer `tlg0012`, Hesiod `tlg0020`, Aeschylus `tlg0085`, Sophocles `tlg0011`, Euripides `tlg0006`,
  Aristophanes `tlg0019`, Herodotus `tlg0016`, Thucydides `tlg0003`, Xenophon `tlg0032`, Plato `tlg0059`, Lysias
  `tlg0540`, Demosthenes `tlg0014`, Plutarch `tlg0007`, Lucian `tlg0062`, the New Testament `tlg0031`; Plautus
  `phi0119`, Terence `phi0134`, Caesar `phi0448`, Catullus `phi0472`, Cicero `phi0474`, Nepos `phi0588`, Sallust
  `phi0631`, Vergil `phi0690`, Horace `phi0893`, Livy `phi0914`, Ovid `phi0959`, Pliny the Younger `phi1318`, Suetonius
  `phi1348`, Tacitus `phi1351`. Any other's is on the [Perseus Catalog](https://catalog.perseus.org).
- **Notes** start with `#`.

A line should be 105 letters at most, and a name have one line only for the same texts. `python -m unittest
tests.test_names` checks both.

What isn't in the lists is looked for in the dictionaries.
