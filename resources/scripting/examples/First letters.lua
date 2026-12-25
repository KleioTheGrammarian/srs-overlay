-- Which letters the words of a passage begin with
node {
  wants = "a passage",
  settings = {
    most = setting.number("How many letters", 6, 1, 24),
    marks = setting.yesno("Mark the commonest in the passage", true),
  },
}

function show(input)
  local count = tally(input.words, function(w) return text.first(text.bare(w)) end)
  local best = ranked(count, 1)[1]
  if not best then return "There are no words in it." end

  local out = {
    heading("Mostly " .. best[1]),
    chart(count, { most = settings.most }),
  }
  if settings.marks and input.passages[1] then
    out[#out + 1] = passage(input.passages[1], function(w)
      if text.first(text.bare(w)) == best[1] then return "orange" end
    end)
  end
  return out
end
