A script is a node that you write yourself. It gets what's connected to it on a graph, and says what the node shows. You write it in **Lua**, a small language made for this sort of thing.

This page makes one in five steps. You don't need to know Lua to follow it.

## 1. The smallest one

Press **New script**, choose **Empty**, and write this:

```lua
function show(input)
  return "χαῖρε"
end
```

The preview shows it at once. `show` is the one function that every script has: whatever it returns is what the node shows.

## 2. Use what's connected

`input` is what's connected to the node. In the preview it's the passage named over it, *Il. 1.1-7* to begin with. `input.words` has all its words.

```lua
function show(input)
  return "There are " .. #input.words .. " words here."
end
```

`#` says how many there are in a list, and `..` puts texts together.

## 3. Look at the words

Each word knows its form, its headword, its case and more. This counts the cases and shows a chart:

```lua
function show(input)
  local cases = tally(input.words, "case")
  return { heading("Cases"), chart(cases) }
end
```

The curly brackets make a list. Everything in the list comes under the last thing.

## 4. Mark them in the text

`passage` shows a passage again, and a function can say what colour each word gets:

```lua
function show(input)
  return passage(input.passages[1], function(w)
    if w.case == "accusative" then return "red" end
  end)
end
```

You can click the words, as you can in the reader.

## 5. Say what it's for, and use it

A comment at the top says what the script is for, and `node` says what it needs:

```lua
-- Marks the accusatives of a passage
node { wants = "a passage" }

function show(input)
  return passage(input.passages[1], function(w)
    if w.case == "accusative" then return "red" end
  end)
end
```

Now go to a graph. Your script is under **My nodes**, and `Ctrl+Space` finds it by its name. Put it down, and connect a passage to it.

## Where to go from here

- New to programming? Read **A little Lua**.
- **What a script gets** has everything you can know about a word, a passage or a note.
- **What it can show** has headings, tables, lists and colours.
- **Whole scripts** has some to begin from. So does **New script**.
