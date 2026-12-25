-- Draws how many words two passages share, as two circles that lie over each other
node { wants = "two passages", width = 380 }

local function lemmas(item)
  local out = {}
  for _, w in ipairs(item.words) do out[w.lemma] = true end
  return out
end

function show(input)
  local a, b = input.items[1], input.items[2]
  if not b then return "Connect one more passage." end

  local left, right, both = 0, 0, {}
  local A, B = lemmas(a), lemmas(b)
  for word in pairs(A) do
    if B[word] then both[#both + 1] = word else left = left + 1 end
  end
  for word in pairs(B) do
    if not A[word] then right = right + 1 end
  end

  return {
    draw(340, 150, function(d)
      d.circle(120, 80, 65, { color = "blue", width = 2 })
      d.circle(220, 80, 65, { color = "orange", width = 2 })
      d.text(95, 80, left, { side = "center", size = 14, bold = true, color = "blue" })
      d.text(170, 80, #both, { side = "center", size = 16, bold = true })
      d.text(245, 80, right, { side = "center", size = 14, bold = true, color = "orange" })
    end),
    { color(a.title, "blue"), "  and  ", color(b.title, "orange") },
    #both > 0 and { muted("Both have "), table.concat(sorted(both), ", ") } or "They share no words.",
  }
end
