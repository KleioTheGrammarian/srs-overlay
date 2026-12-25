`app` knows what Scriptorium knows. You can ask it for a passage that isn't connected, a dictionary's entry or a word's forms. It only tells you things, and can't change any.

If there's no such thing, the answer is `nil`, or an empty list. Always think of that: somebody else may not have the text or the dictionary.

```lua
function show(input)
  local meaning = app.meaning("ira")
  return meaning or "The Latin dictionaries aren't here."
end
```

Where a word is asked for, a word of a passage will do too: `app.meaning(w)` looks up its headword.

### app.passage(place)

Some lines of one of your texts, as in `input.passages`: `"Il. 1.1-7"`, `"Cic. Cat. 1.1"`, `"Catull. 85"`.

```lua
function show(input)
  local p = app.passage("Aen. 1.1-4")
  if not p then return "The Aeneid isn't in the library." end
  return { bold(p.title), passage(p) }
end
```

### app.meaning(word)

What a word means, in a few words.

### app.entry(word, dictionary)

A dictionary's entry: its `word`, its `text`, its `meaning` in short, and which `dictionary` it's from. Without a dictionary it's the first that has it. The names are the ones on the Dictionaries page: `"LSJ"`, `"Middle Liddell"`, `"Lewis"`, `"Lewis & Short"`.

### app.forms(word)

A word's declension or conjugation. It has a `kind` (`"2nd declension"`), and `tables`, each with a `title` and `rows` for `grid`. `all` is a list of every form.

```lua
function show(input)
  local f = app.forms("λόγος")
  return f and { heading(f.word), muted(f.kind), grid(f.tables[1].rows) } or "No forms."
end
```

### app.parse(form)

What a form can come from: a list of words, each with its `lemma`, its `pos` and its `meaning`.

### app.level(word)

How well you know a word: its `level`, and whether it's `known`.

### app.search(words, most)

Places in your texts. One word is found in any of its forms. More than one are found where they're within ten words of each other. Each place has a `title`, a `cite`, and the sentence as `text`. You get as many as 40, or fewer if you say so. Words in Greek letters are looked for in Greek texts, others in Latin ones.

```lua
function show(input)
  local out = {}
  for _, place in ipairs(app.search("arma virum", 5)) do
    out[#out + 1] = place.title .. " " .. place.cite .. ": " .. place.text
  end
  return #out > 0 and list(out) or "Nowhere."
end
```

A search takes a second or two the first time. The node waits for it, and nothing else does.

### app.scan(place)

How lines of verse scan. It's a list of lines, each with its `cite`, its `text`, the `metre`, whether it `scans`, and its `syllables`. Each syllable has a `text`, and is `long` or `short` (the last one can be neither). `foot` is true if a foot begins with it, and `caesura` if the caesura comes before it.

### app.translation(place)

The published translation of a passage, if there is one on this computer.

### app.texts()

All your texts: each has a `title`, an `author`, a `name` with both, and its `language`.

### app.today()

The date, as `"2026-12-24"`.
