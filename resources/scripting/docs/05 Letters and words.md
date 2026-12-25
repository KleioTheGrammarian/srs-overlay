`text` works with letters in any language that Scriptorium has.

Use these and not Lua's own `string` functions for Greek. Lua counts *bytes*, and a Greek letter is two or three of them. So `#"μῆνιν"` is 11, and `string.sub` cuts letters in half. For Latin and English without long marks either will do.

Each also takes a word of a passage in place of a text: `text.bare(w)` is `text.bare(w.form)`.

### text.length(text)

How many letters it has.

```lua
text.length("μῆνιν")            --> 5
```

### text.letters(text)

A list of its letters, each with its accents.

```lua
text.letters("ἄειδε")[1]        --> ἄ
#text.letters("ἄειδε")          --> 5
```

### text.first(text, n)

### text.last(text, n)

The first letter or the last one, or `n` of them.

```lua
text.first("ἄειδε")             --> ἄ
text.first("ἄειδε", 2)          --> ἄε
text.last("λόγος", 2)           --> ος
```

### text.bare(text)

Without accents, breathings and long marks, in small letters. It's what to compare by. In Latin `v` becomes `u` and `j` becomes `i`, as texts differ in how they write them.

```lua
text.bare("Μῆνιν")              --> μηνιν
text.bare("Vīrum")              --> uirum
```

### text.same(a, b)

### text.has(text, part)

Whether two texts are the same, and whether one has the other in it, whatever their accents and capitals.

```lua
text.same("Μῆνιν", "μηνιν")     --> true
text.has("Ἀχιλλεύς", "ιλλ")     --> true
```

### text.lower(text)

### text.upper(text)

In small letters, or in capitals.

```lua
text.upper("ἀείδω")             --> ἈΕΊΔΩ
```

### text.words(text)

A list of the words in a text, without what's between them.

```lua
#text.words("arma virumque cano, Troiae")     --> 4
text.words("μῆνιν ἄειδε, θεά")[3]             --> θεά
```

### text.beta(text)

Beta Code as Greek.

```lua
text.beta("mh=nis")             --> μῆνις
```

### text.language(text)

`"grc"` if it's in Greek letters, `"la"` if it isn't.

```lua
text.language("μῆνις")          --> grc
```
