## Settings

A setting can be changed for each node, on its right-click menu. You say what there is in `node`, and find what was chosen in `settings`.

```lua
node {
  wants = "a passage",
  settings = {
    which = setting.choice("Mark the", { "nouns", "verbs", "names" }),
    most = setting.number("How many to list", 5, 1, 20),
    level = setting.yesno("Leave out what I know"),
    begins = setting.text("Beginning with"),
  },
}

function show(input)
  local out = {}
  for _, w in ipairs(input.words) do
    local right = w.name and settings.which == "names" or w.pos .. "s" == settings.which
    if right and #out < settings.most and not (settings.level and w.known) then
      out[#out + 1] = w
    end
  end
  return list(out)
end
```

### setting.choice(name, choices, usual)

One of a list. It's the first if you don't say which is `usual`.

### setting.yesno(name, usual)

On or off. It's off if you don't say.

### setting.number(name, usual, least, most)

A number, between two others if you give them.

### setting.text(name, usual)

Something to type.

## Buttons

### button(label, id)

A button. When it's clicked, your function `click` is called, and then `show` again. `click` gets the button's `id`, or its label if you gave it none.

What you want to remember goes in `state`, which begins empty. This turns over the words of a passage one at a time:

```lua
node { wants = "a passage" }

function click(which)
  if which == "next" then
    state.at = (state.at or 1) + 1
    state.open = false
  else
    state.open = true
  end
end

function show(input)
  local w = input.words[((state.at or 1) - 1) % #input.words + 1]
  return {
    heading(w.form),
    state.open and { bold(w.lemma), " ", w.pos } or button("Show it", "open"),
    button("Next", "next"),
  }
end
```

Buttons that follow each other in a list stand side by side.

`state` is only remembered while the graph is open. It's kept for each node by itself. What you put in it are texts, numbers, `true` and `false`, and lists of them.
