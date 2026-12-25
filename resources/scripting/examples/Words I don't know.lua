-- The words of a passage that aren't in your cards, with what they mean, ready to be made into cards
node {
  wants = "a passage",
  settings = {
    level = setting.choice("Which words", { "not in my cards", "not known well" }),
    most = setting.number("How many to show", 20, 1, 100),
  },
}

function show(input)
  local below = settings.level == "not in my cards" and 1 or 2
  local seen, new = {}, {}
  for _, w in ipairs(input.words) do
    if w.level < below and not w.name and not seen[w.lemma] then
      seen[w.lemma] = true
      new[#new + 1] = w
    end
  end

  give(new)   -- connect this node to Make flashcards, and it gets them
  if #new == 0 then return "You know them all." end

  local rows = { { "Word", "Meaning" } }
  for n, w in ipairs(new) do
    if n > settings.most then break end
    rows[#rows + 1] = { bold(w.lemma), app.meaning(w) or muted("no meaning found") }
  end
  title(#new .. " new words")
  return { grid(rows), #new > settings.most and muted("and " .. #new - settings.most .. " more") }
end
