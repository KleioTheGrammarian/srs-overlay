Most scripts go through the words, choose some and count something. These do that in a line.

In all of them you can name a part of a word, like `"case"`, or give a function that says what you want to know of it.

### tally(list, what)

Counts. It gives a table that says how many times each comes. What's `nil` isn't counted.

```lua
local cases = tally(input.words, "case")
cases.accusative                                   --> 9
local ends = tally(input.words, function(w) return text.last(text.bare(w)) end)
```

### ranked(counts, most)

The same as a list of pairs, the most first, and at most so many. Each is `{ name, number }`.

```lua
local top = ranked(tally(input.words, "case"), 2)
top[1][1]                                          --> accusative
top[1][2]                                          --> 9
```

### keep(list, wanted)

Only those that are wanted.

```lua
local verbs = keep(input.words, function(w) return w.pos == "verb" end)
#verbs                                             --> 7
#keep(input.words, "name")                         --> 7
```

### map(list, change)

A list of something about each. What's `nil` is left out.

```lua
map(input.words, "form")[1]                        --> μῆνιν
map({ 1, 2, 3 }, function(n) return n * n end)[3]  --> 9
```

### sorted(list, by)

In order: by the alphabet, whatever the accents, or numbers by their size. The list itself stays as it was.

```lua
sorted({ "θεά", "ἄειδε", "μῆνις" })[1]             --> ἄειδε
sorted(input.words, "form")[1].form                --> ἄειδε
```

## Each word once

A table remembers what has been seen:

```lua
function show(input)
  local seen, once = {}, {}
  for _, w in ipairs(input.words) do
    if not seen[w.lemma] then
      seen[w.lemma] = true
      once[#once + 1] = w
    end
  end
  return #once .. " different words"
end
```
