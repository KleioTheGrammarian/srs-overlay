-- Shows the words of what's connected one at a time: think of the meaning, then click
node { wants = "a passage or some words" }

function click(which)
  if which == "open" then
    state.open = true
    return
  end
  state.at = (state.at or 1) + 1
  state.open = false
  if which == "knew" then state.knew = (state.knew or 0) + 1 end
end

function show(input)
  local words = keep(input.words, function(w) return not w.name end)
  if #words == 0 then return "There are no words to ask." end
  local at = state.at or 1
  if at > #words then
    return { heading("Done"), "You knew " .. (state.knew or 0) .. " of " .. #words .. "." }
  end

  local w = words[at]
  local out = { muted(at .. " of " .. #words), heading(w.form) }
  if state.open then
    out[#out + 1] = { bold(w.lemma), ":  ", app.meaning(w) or muted("no meaning found") }
    out[#out + 1] = { button("I knew it", "knew"), button("I didn't", "missed") }
  else
    out[#out + 1] = button("Show the meaning", "open")
  end
  return out
end
