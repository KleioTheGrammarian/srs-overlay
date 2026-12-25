-- Marks words that begin with the same sound as a word near them, in the same line
node {
  wants = "a passage in verse",
  settings = {
    near = setting.number("How many words apart, at most", 2, 1, 6),
    vowels = setting.yesno("Count vowels too"),
  },
}

local COLORS = { "red", "blue", "green", "orange", "purple", "yellow" }

local function sound(w)
  local letter = text.first(text.bare(w))
  if not settings.vowels and ("αεηιουωaeiouy"):find(letter, 1, true) then return nil end
  return letter
end

function show(input)
  local found, words = {}, input.words
  for n, w in ipairs(words) do
    local s = sound(w)
    for k = n + 1, math.min(#words, n + settings.near) do
      if s and words[k].line == w.line and sound(words[k]) == s then
        found[w], found[words[k]] = s, s
      end
    end
  end

  -- a colour for each sound, the commonest first
  local times = {}
  for _, s in pairs(found) do times[s] = (times[s] or 0) + 1 end
  local of, said = {}, {}
  for n, pair in ipairs(ranked(times)) do
    of[pair[1]] = COLORS[(n - 1) % #COLORS + 1]
    said[#said + 1] = bold(color(pair[1], of[pair[1]]))
    said[#said + 1] = " " .. pair[2] .. "   "
  end

  local out = { #said > 0 and said or muted("Nothing alliterates here.") }
  for _, p in ipairs(input.passages) do
    out[#out + 1] = passage(p, function(w) return found[w] and of[found[w]] end)
  end
  return out
end
