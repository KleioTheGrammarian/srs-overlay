What `show` returns is what the node shows: a text, one of the things below, or a list of them, which come one under another.

```lua
function show(input)
  return {
    heading("Anger"),
    "The first word of the Iliad.",
    { "In Latin it's ", bold("ira"), "." },
  }
end
```

Each thing in the list is a paragraph of its own. To put a few pieces on **one line**, put them in curly brackets of their own, as the last one is.

`nil` and `false` are left out. So `settings.more and "…"` shows something only if a setting is on.

## Text

### heading(text, level)

A heading. The level is 1 (large), 2 or 3; it's 2 if you don't say.

### para(...)

A paragraph of all these pieces. The same as a list inside the list.

### bold(text)

### italic(text)

### strike(text)

Bold, slanting and struck out. They go inside each other: `bold(italic("ira"))`.

### muted(text)

Grey, for what matters less.

### color(text, name)

In a colour: `red`, `orange`, `yellow`, `green`, `blue`, `purple`, `gray` or `accent`, or one like `"#7755cc"`. The names look right in the dark theme and the light one.

### mark(text, name)

With a colour behind it, like a highlighter. Yellow if you don't say.

```lua
function show(input)
  return { { color("μῆνις", "red"), " and ", mark("ira", "green") } }
end
```

### link(text, where)

Something to click. `where` is a place in a text (`"Il. 1.1"`), a section of a grammar (`"Smyth 1882"`), a note (`"[[My note]]"`), or an address (`"https://…"`). Without it, the text says where.

### list(things, numbered)

A list with dots, or with `true` with numbers.

### quote(...)

A quotation, set in.

### rule()

A line across.

```lua
function show(input)
  return { list({ "one", bold("two") }, true), rule(), quote("μῆνιν ἄειδε θεά"), link("Il. 1.1") }
end
```

## Tables

### grid(rows, options)

A table. Each row is a list, and the first one is its heading. Columns of numbers stand at the right by themselves.

With `{ heading = false }` there's no heading, and `{ sides = { "left", "center" } }` says how the columns are set.

```lua
function show(input)
  local rows = { { "Word", "From", "Case" } }
  for _, w in ipairs(input.words) do
    if w.pos == "noun" then rows[#rows + 1] = { w, w.lemma, w.case } end
  end
  return grid(rows)
end
```

(It isn't called `table`, as Lua has something of that name already.)

## Words of a text

If you put a word itself somewhere, as `w` in that table, it can be clicked as in the reader.

### word(w, how)

A word in a colour, or coloured as the reader can: by `"level"`, `"case"` or `"pos"`, or `"reader"` for whatever you've chosen there.

### passage(p, how)

A passage, line by line. `how` is a function that gets each word and says how to show it: a colour, or something like `bold(w)`. A word it says nothing about is plain. Without `how`, the passage looks as in the reader.

```lua
function show(input)
  return passage(input.passages[1], function(w)
    if w.pos == "verb" then return bold(color(w, "purple")) end
    if w.name then return "orange" end
  end)
end
```

## The node itself

### title(text)

Puts something else at the top of the node than the script's name.

### give(words)

Hands words on: if you connect the node to **Make flashcards**, **Quiz** or another action, it gets these. They can be words of a passage, or headwords.

```lua
function show(input)
  local new = keep(input.words, function(w) return w.level == 0 and not w.name end)
  title(#new .. " new words")
  give(new)
  return list(map(new, "lemma"))
end
```
