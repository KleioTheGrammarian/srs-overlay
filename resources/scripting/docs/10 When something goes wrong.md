A mistake shows under the preview, with the number of its line. Click it to go there. On a graph, the node says the same.

## Finding out what's happening

### print(...)

Writes under the preview. You can print a word, a number, or a few things at once:

```lua
function show(input)
  for n, w in ipairs(input.words) do
    if n < 4 then print(n, w, w.lemma, w.case) end
  end
  return "Look below."
end
```

## What Lua says, and what it means

- **attempt to index a nil value (local 'w')**
  You asked for a part of something that isn't there: `w.form` fails if `w` is `nil`.
- **attempt to call a nil value (global 'headng')**
  There's no function of that name. If it's nearly one, the message says which.
- **attempt to concatenate a nil value (field 'case')**
  You put `nil` in a text with `..`. Write `(w.case or "")`.
- **attempt to perform arithmetic on a nil value**
  The same with a number. Write `(count[x] or 0) + 1`.
- **attempt to compare number with nil**
  The same with `<` or `>`.
- **'end' expected (to close 'function' at line 3) near <eof>**
  An `end` is missing. Each `function`, `if`, `for` and `while` needs one.
- **unexpected symbol near '='**
  Lua lost its way just before that. Look at the line above, too.
- **unfinished string**
  A `"` is missing.

## Things that catch people out

- Lists begin at **1**. `input.words[0]` is `nil`.
- `"0"` is a text and `0` is a number. `==` says that they aren't the same.
- A name without `local` is seen by the whole script. That's sometimes what you want, but often it isn't.
- Not every word has everything. Verbs have no case, and names may have no meaning.
- `#` counts lists. It doesn't count a table with names in it, such as what `tally` gives.

## If it takes too long

A script may work for a few seconds. After that it's stopped, and the node says so. Waiting for Scriptorium's answers doesn't count. A script can use about 90 MB of memory.

If yours is slow, look for something that you do again for each word, such as asking for the same meaning twice. Or it may be a pattern: one with several of `*` `+` `-` `?` in it can take minutes to be looked for in a long text, as every way of dividing the text among them is tried. Then look for one part of it at a time.
