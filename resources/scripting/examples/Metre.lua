-- Draws how lines of verse scan: long syllables wide, short ones narrow, and where each foot begins
node {
  wants = "a passage in verse",
  width = 460,
  settings = { most = setting.number("How many lines", 7, 1, 30) },
}

local LONG, SHORT, HIGH = 28, 14, 16

function show(input)
  local p = input.passages[1]
  local lines = p and app.scan(p.source .. " " .. p.cite)
  if not lines then return "Connect some lines of verse." end

  local many = math.min(#lines, settings.most)
  local drawing = draw(430, many * (HIGH + 8) + 4, function(d)
    for n = 1, many do
      local x, y = 40, (n - 1) * (HIGH + 8) + 2
      d.text(30, y + HIGH / 2, lines[n].cite, { side = "right", size = 8, color = "gray" })
      if not lines[n].scans then
        d.text(x, y + HIGH / 2, "doesn't scan", { size = 8, color = "gray" })
      end
      for _, s in ipairs(lines[n].syllables) do
        local wide = s.long and LONG or SHORT
        if s.foot then d.line(x - 1, y - 2, x - 1, y + HIGH + 2, { color = "orange", width = 2 }) end
        d.rect(x, y, wide - 3, HIGH, { fill = s.long and "purple" or "blue" })
        x = x + wide
      end
    end
  end)
  return { drawing, muted((lines[1].metre or "") .. ". Purple is long, blue is short.") }
end
