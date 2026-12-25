-- A place in one of your texts for each day. It needs nothing connected
node { settings = { word = setting.text("About", "ἀρετή") } }

function show()
  local places = app.search(settings.word)
  if #places == 0 then return "None of your texts has " .. settings.word .. "." end

  -- a number from the date: the same all day, and another tomorrow
  local day = 0
  for digit in app.today():gmatch("%d") do day = day * 7 + tonumber(digit) end
  local place = places[day % #places + 1]

  return {
    quote(place.text),
    link(place.title .. " " .. place.cite),
    muted("One of " .. #places .. " places with " .. settings.word),
  }
end
