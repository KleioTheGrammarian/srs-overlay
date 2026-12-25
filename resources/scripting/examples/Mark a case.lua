-- Marks the words of a passage that are in one case, and lists them
node {
  wants = "a passage",
  settings = {
    case = setting.choice("Case",
      { "accusative", "nominative", "genitive", "dative", "ablative", "vocative" }),
    list = setting.yesno("List them underneath", true),
  },
}

local COLORS = {
  nominative = "blue", genitive = "green", dative = "orange", accusative = "red", ablative = "purple",
}

function show(input)
  local color = COLORS[settings.case] or "yellow"
  local found = keep(input.words, function(w) return w.case == settings.case end)
  local out = { heading(#found .. " in the " .. settings.case) }

  for _, p in ipairs(input.passages) do
    out[#out + 1] = passage(p, function(w)
      if w.case == settings.case then return color end
    end)
  end

  if settings.list and #found > 0 then
    local rows = { { "Word", "From", "Number", "Meaning" } }
    for n, w in ipairs(found) do
      if n <= 15 then rows[#rows + 1] = { w, w.lemma, w.number, app.meaning(w) } end
    end
    out[#out + 1] = grid(rows)
  end
  return out
end
