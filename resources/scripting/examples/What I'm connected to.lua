-- Shows what a script gets: a good thing to have beside you while you write one
node { wants = "anything" }

function show(input)
  local rows = { { "What", "Kind", "Words", "Passages", "Notes" } }
  for _, it in ipairs(input.items) do
    rows[#rows + 1] = { it.title, it.kind, #it.words, #it.passages, #it.notes }
  end

  local out = { grid(rows) }
  local w = input.words[1]
  if w then
    out[#out + 1] = heading("The first word", 3)
    local parts = { { "Part", "What it is" } }
    for _, part in ipairs {
      "form", "lemma", "pos", "case", "number", "gender", "person", "tense", "mood", "voice", "degree",
      "language", "level", "known", "name", "cite",
    } do
      parts[#parts + 1] = { "w." .. part, tostring(w[part]) }
    end
    out[#out + 1] = grid(parts)
  end
  return out
end
