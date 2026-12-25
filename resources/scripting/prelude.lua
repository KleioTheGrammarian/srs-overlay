-- What a script finds when it starts: the functions of docs/scripting, and as much of Lua as can do no harm. It's run by
-- scriptorium/scripting/sandbox.py, afresh for each run of a script. `host` has what Python does for it.
local host, source, trace = ...     -- trace: only to find out which line is the last that's run

local error, ipairs, load, next, pairs, pcall, select, setmetatable, tostring, type, xpcall =
  error, ipairs, load, next, pairs, pcall, select, setmetatable, tostring, type, xpcall
local getmetatable, rawget, rawset, tonumber = getmetatable, rawget, rawset, tonumber
local math, string, table, utf8, coroutine, debug = math, string, table, utf8, coroutine, debug
local floor, huge = math.floor, math.huge
local concat, insert, sort, unpack = table.concat, table.insert, table.sort, table.unpack

local NAME = "script"                 -- what Lua calls the script in its messages
local STEP = 1000000                  -- instructions between two looks at the time
local MOST_DEEP, MOST_THINGS = 24, 60000

-- ---------------------------------------------------------------- time

local stuck = nil
local last = nil                      -- (the line that was run last, if that's looked for)
local function look(event, line)
  if event == "line" then
    if debug.getinfo(2, "S").short_src == NAME then last = line end
    return
  end
  if stuck or host.late() then
    -- a script that catches the error and goes on gets it again, after a few steps, never as many as the last time, so that
    -- it comes where it isn't caught too
    stuck = ((stuck or 0) * 7 + 3) % 37
    debug.sethook(look, "", stuck + 1)
    error("It takes too long. Is there a loop that never ends?", 0)
  end
end
local function watch(co)
  local which = trace and "l" or ""
  if co then debug.sethook(co, look, which, STEP) else debug.sethook(look, which, STEP) end
end

-- ---------------------------------------------------------------- saying what's wrong

local function wrong(message)          -- (which line of the script it was is found out when it's caught)
  error(message, 0)
end

local function whole(s)               -- a text without the halves of letters there may be in it
  if utf8.len(s) then return s end
  local out, at = {}, 1
  while at <= #s do
    local ok, bad = utf8.len(s, at)
    if ok then out[#out + 1] = s:sub(at) break end
    out[#out + 1] = s:sub(at, bad - 1) .. "\u{FFFD}"
    at = bad + 1
  end
  return concat(out)
end

local function kind_of(x)
  local mt = type(x) == "table" and getmetatable(x) or nil
  return mt and rawget(mt, "is") or nil
end

local function check_list(x, who)
  if type(x) ~= "table" then
    wrong(who .. " needs a list, and got " .. (x == nil and "nothing" or "a " .. type(x)))
  end
end

-- ---------------------------------------------------------------- pieces of text, and blocks

local Run, Block = { is = "run" }, { is = "block" }
Run.__index, Block.__index = Run, Block

local function run(t) return setmetatable(t, Run) end
local function block(t) return setmetatable(t, Block) end

local function words_of(x)            -- anything as text
  if type(x) == "string" then return x end
  if type(x) == "number" then
    if x == floor(x) and x > -1e15 and x < 1e15 then return string.format("%d", x) end
    return string.format("%.4g", x)
  end
  if type(x) == "table" and x.form and kind_of(x) == nil then return x.form end      -- (a word of a passage)
  return tostring(x)
end

local function runs_into(out, x)      -- the pieces of text in anything
  local is = kind_of(x)
  if x == nil then return
  elseif is == "run" then out[#out + 1] = x
  elseif is == "block" then
    if not x.runs then wrong("a " .. x.k .. " can't be put inside a line of text") end
    for _, r in ipairs(x.runs) do out[#out + 1] = r end
  elseif type(x) == "table" and x._at then out[#out + 1] = run { t = x.form, w = x._at }
  elseif x == false then return
  elseif type(x) == "table" and x.form == nil then
    for _, y in ipairs(x) do runs_into(out, y) end
  else out[#out + 1] = run { t = words_of(x) } end
end

local function pieces(...)
  local out = {}
  for n = 1, select("#", ...) do runs_into(out, (select(n, ...))) end
  return out
end

-- a function that gives text a look: bold("x"), or bold(color("x", "red"))
local function looks(change)
  return function(x, how)
    local its = pieces(x)
    local out = {}
    for n, r in ipairs(its) do
      local new = {}
      for k, v in pairs(r) do new[k] = v end
      change(new, how)
      out[n] = run(new)
    end
    if #out == 1 then return out[1] end
    return out
  end
end
local function style(letter)
  return looks(function(r) if not (r.s or ""):find(letter, 1, true) then r.s = (r.s or "") .. letter end end)
end

local COLORS = { red = 1, orange = 1, yellow = 1, green = 1, blue = 1, purple = 1, gray = 1, grey = 1, accent = 1 }
local function color_name(c, who)
  if c == nil then return nil end
  if type(c) == "string" and (COLORS[c] or c:match("^#%x%x%x%x%x%x$")) then return c end
  wrong(who .. " doesn't know the colour " .. (type(c) == "string" and '"' .. c .. '"' or tostring(c)) ..
    ": use red, orange, yellow, green, blue, purple, gray or accent, or one like \"#7755cc\"", 2)
end

local api = {}

api.bold, api.italic, api.strike = style("b"), style("i"), style("s")
api.muted = looks(function(r) r.c = "muted" end)
function api.color(x, name)
  name = color_name(name, "color")
  return looks(function(r) r.c = name end)(x)
end
function api.mark(x, name)
  name = color_name(name or "yellow", "mark")
  return looks(function(r) r.b = name end)(x)
end
function api.link(x, where)
  local to = where or words_of(x)
  if type(to) ~= "string" then wrong("link needs to know where it leads, such as \"Il. 1.1\"") end
  return looks(function(r) r.to = to end)(x)
end
function api.button(label, id)
  return run { t = words_of(label), ["do"] = words_of(id == nil and label or id) }
end

local WAYS = { level = 1, case = 1, pos = 1, plain = 1, reader = 1 }
function api.word(w, how)             -- a word of a passage, which can be clicked as in the reader
  if type(w) ~= "table" or not w.form then wrong("word needs one of the words of a passage") end
  local r = { t = w.form, w = w._at }
  if how ~= nil then
    if WAYS[how] then r.by = how else r.c = color_name(how, "word") end
  end
  return run(r)
end

function api.para(...) return block { k = "para", runs = pieces(...) } end
function api.heading(x, level) return block { k = "head", runs = pieces(x), level = level == 1 and 1 or level == 3 and 3 or 2 } end
function api.rule() return block { k = "rule" } end
function api.quote(...) return block { k = "para", quote = 1, runs = pieces(...) } end
function api.list(its, numbered)
  check_list(its, "list")
  local out = {}
  for n, x in ipairs(its) do out[n] = pieces(x) end
  return block { k = "list", items = out, numbered = numbered and true or nil }
end

function api.grid(rows, options)
  check_list(rows, "grid")
  options = options or {}
  local out, wide = {}, 0
  for n, row in ipairs(rows) do
    check_list(row, "a row of a grid")
    local cells = {}
    local many = 0
    for k in pairs(row) do if type(k) == "number" and k > many then many = k end end
    for k = 1, many do cells[k] = pieces(row[k]) end
    out[n], wide = cells, math.max(wide, many)
  end
  if #out == 0 then return api.para(api.muted("There's nothing in this table.")) end
  local sides = {}
  for k = 1, wide do
    local side = options.sides and options.sides[k]
    if not side then                  -- numbers stand at the right
      side = "right"
      for n = 2, #rows do if type(rows[n][k]) ~= "number" and rows[n][k] ~= nil then side = "left" end end
      if #rows < 2 then side = "left" end
    end
    if side ~= "left" and side ~= "right" and side ~= "center" then
      wrong("a column of a grid is left, right or center, not " .. tostring(side))
    end
    sides[k] = side
  end
  return block { k = "table", rows = out, sides = sides, plain = options.heading == false or nil }
end

-- ---------------------------------------------------------------- counting

function api.tally(its, what)
  local out = {}
  if its == nil then return out end
  check_list(its, "tally")
  for _, x in ipairs(its) do
    local key = x
    if type(what) == "function" then key = what(x)
    elseif what ~= nil then key = x[what] end
    if key ~= nil then out[key] = (out[key] or 0) + 1 end
  end
  return out
end

local function before(a, b)           -- names by the alphabet, numbers by their size
  if type(a) == "number" and type(b) == "number" then return a < b end
  return host.sort_key(words_of(a)) < host.sort_key(words_of(b))
end

function api.ranked(counts, most)
  check_list(counts, "ranked")
  local out = {}
  for key, n in pairs(counts) do
    if type(n) ~= "number" then wrong("ranked needs a table of numbers, as tally makes one") end
    out[#out + 1] = { key, n }
  end
  sort(out, function(a, b)
    if a[2] ~= b[2] then return a[2] > b[2] end
    return before(a[1], b[1])
  end)
  if most then for n = #out, most + 1, -1 do out[n] = nil end end
  return out
end

function api.map(its, change)
  check_list(its, "map")
  local out = {}
  for n, x in ipairs(its) do
    local y = change
    if type(change) == "function" then y = change(x, n) else y = x[change] end
    if y ~= nil then out[#out + 1] = y end
  end
  return out
end

function api.keep(its, wanted)
  check_list(its, "keep")
  local out = {}
  for n, x in ipairs(its) do
    local yes
    if type(wanted) == "function" then yes = wanted(x, n) else yes = x[wanted] end
    if yes then out[#out + 1] = x end
  end
  return out
end

function api.sorted(its, by)
  check_list(its, "sorted")
  local out, keys = {}, {}
  for n, x in ipairs(its) do
    local key = x
    if type(by) == "function" then key = by(x) elseif by ~= nil then key = x[by] end
    if type(key) ~= "number" then key = host.sort_key(key == nil and "" or words_of(key)) end
    out[n], keys[n] = n, key
  end
  sort(out, function(a, b)
    local x, y = keys[a], keys[b]
    if type(x) ~= type(y) then return type(x) == "number" end
    if x ~= y then return x < y end
    return a < b
  end)
  for n, k in ipairs(out) do out[n] = its[k] end
  return out
end

-- ---------------------------------------------------------------- charts and drawings

function api.chart(data, options)
  check_list(data, "chart")
  options = options or {}
  if type(options) == "string" then options = { kind = options } end
  local kind = options.kind or "rows"
  if kind ~= "rows" and kind ~= "bars" and kind ~= "share" then
    wrong("a chart is \"rows\", \"bars\" or \"share\", not " .. tostring(kind))
  end
  local whole = nil
  if #data == 0 and next(data) ~= nil then
    whole = 0
    for _, n in pairs(data) do whole = whole + (type(n) == "number" and n or 0) end
    data = api.ranked(data, options.most or 30)
  end
  local bars = {}
  for n, x in ipairs(data) do
    local label, value, color = x, nil, nil
    if type(x) == "table" then label, value, color = x[1], x[2], x[3] else label, value = n, x end
    if type(value) ~= "number" or value ~= value or value < 0 or value == huge then
      wrong("a chart needs a number of 0 or more for " .. words_of(label))
    end
    bars[n] = { words_of(label), value, color_name(color or options.color, "chart") or "" }
  end
  if #bars == 0 then return api.para(api.muted("There's nothing to show in a chart.")) end
  if options.percent and not whole then
    whole = 0
    for _, b in ipairs(bars) do whole = whole + b[2] end
  end
  return block { k = "chart", kind = kind, bars = bars, whole = options.percent and whole or nil }
end

function api.draw(wide, high, how)
  if type(wide) ~= "number" or type(high) ~= "number" or type(how) ~= "function" then
    wrong("draw needs how wide and how high it is, and a function that draws: draw(300, 100, function(d) ... end)")
  end
  local shapes = {}
  local function add(t) shapes[#shapes + 1] = t end
  local function numbers(who, ...)
    for n = 1, select("#", ...) do
      local v = select(n, ...)
      if type(v) ~= "number" or v ~= v or v == huge or v == -huge then wrong(who .. " needs numbers for its places") end
    end
  end
  local function look_of(o, who)
    o = o or {}
    if type(o) == "string" then o = { color = o } end
    return color_name(o.color, who), color_name(o.fill, who), tonumber(o.width), o
  end
  local d = { width = wide, height = high }
  function d.line(x1, y1, x2, y2, o)
    numbers("line", x1, y1, x2, y2)
    local c, _, w, more = look_of(o, "line")
    add { k = "line", p = { x1, y1, x2, y2 }, c = c, w = w, arrow = more.arrow and true or nil, dash = more.dashed and true or nil }
  end
  function d.path(points, o)
    check_list(points, "path")
    numbers("path", unpack(points))
    if #points < 4 or #points % 2 == 1 then wrong("path needs places as x, y, x, y, and at least two") end
    local c, f, w, more = look_of(o, "path")
    add { k = more.closed and "area" or "line", p = points, c = c, f = f, w = w, dash = more.dashed and true or nil,
      arrow = more.arrow and true or nil }
  end
  function d.rect(x, y, w, h, o)
    numbers("rect", x, y, w, h)
    local c, f, width = look_of(o, "rect")
    add { k = "box", p = { x, y, x + w, y + h }, c = c, f = f, w = width }
  end
  function d.circle(x, y, r, o)
    numbers("circle", x, y, r)
    local c, f, width = look_of(o, "circle")
    add { k = "oval", p = { x - r, y - r, x + r, y + r }, c = c, f = f, w = width }
  end
  function d.text(x, y, words, o)
    numbers("text", x, y)
    local c, _, _, more = look_of(o, "text")
    local side = more.side or "left"
    if side ~= "left" and side ~= "right" and side ~= "center" then wrong("text is left, right or center of its place") end
    add { k = "text", p = { x, y }, t = words_of(words), c = c, size = tonumber(more.size), side = side,
      s = more.bold and "b" or nil }
  end
  how(d)
  return block { k = "drawing", w = wide, h = high, shapes = shapes }
end

-- ---------------------------------------------------------------- passages, and what's given on

function api.passage(p, how)
  if type(p) ~= "table" or type(p.lines) ~= "table" then
    wrong("passage needs a passage, such as input.passages[1]")
  end
  local out = {}
  for n, line in ipairs(p.lines) do
    local runs = {}
    if line.number and not p.verse then runs[1] = run { t = line.number .. "  ", c = "muted" } end
    for _, x in ipairs(line.pieces) do
      if type(x) == "number" then
        local w = p.words[x]
        local r = nil
        if type(how) == "function" then r = how(w) elseif how ~= nil then r = how end
        if r == nil or r == false then runs_into(runs, api.word(w, how == nil and "reader" or "plain"))
        elseif kind_of(r) or type(r) == "table" then runs_into(runs, r)
        elseif WAYS[r] or COLORS[r] or type(r) == "string" and r:match("^#%x%x%x%x%x%x$") then runs_into(runs, api.word(w, r))
        else runs_into(runs, r) end
      else runs[#runs + 1] = run { t = x } end
    end
    out[n] = block { k = p.verse and "line" or "para", runs = runs, mark = p.verse and line.number or nil }
  end
  return out
end

local given, named = nil, nil
function api.give(words)
  check_list(words, "give")
  given = given or {}
  for _, w in ipairs(words) do
    given[#given + 1] = type(w) == "table" and (w.lemma or w.form) or words_of(w)
  end
end
function api.title(x) named = words_of(x) end

-- ---------------------------------------------------------------- what's said of the node itself

local about = {}
local made = 0
local function setting(kind, more)
  return function(label, ...)
    if type(label) ~= "string" or label == "" then wrong("a setting needs a name to show, such as \"How many\"") end
    made = made + 1
    local t = { kind = kind, label = label, order = made }
    more(t, ...)
    return t
  end
end
api.setting = {
  choice = setting("choice", function(t, choices, usual)
    check_list(choices, "setting.choice")
    if #choices == 0 then wrong("setting.choice needs a list of things to choose from") end
    t.choices = {}
    for n, c in ipairs(choices) do t.choices[n] = words_of(c) end
    t.usual = usual == nil and t.choices[1] or words_of(usual)
  end),
  yesno = setting("yesno", function(t, usual) t.usual = usual and true or false end),
  number = setting("number", function(t, usual, low, high)
    t.usual, t.low, t.high = tonumber(usual) or 0, tonumber(low), tonumber(high)
  end),
  text = setting("text", function(t, usual) t.usual = usual == nil and "" or words_of(usual) end),
}
function api.node(t)
  if type(t) ~= "table" then wrong("node needs a table: node { wants = \"a passage\" }") end
  for k, v in pairs(t) do about[k] = v end
end

-- ---------------------------------------------------------------- texts in any language, and the app

local function asking(name)
  return function(...)
    local args = {}
    for n = 1, select("#", ...) do
      local x = select(n, ...)
      if type(x) == "table" and name ~= "sort" then x = x.lemma or x.form or x.title or "" end
      if type(x) ~= "string" and type(x) ~= "number" and type(x) ~= "boolean" and x ~= nil then x = words_of(x) end
      args[n] = x == nil and false or x
    end
    local ok, got = host.ask(name, args)
    if not ok then wrong(got) end
    return got
  end
end
api.app = {}
for _, name in ipairs { "passage", "meaning", "entry", "forms", "parse", "level", "search", "texts", "translation", "scan", "today" } do
  api.app[name] = asking(name)
end

local function on_text(f, who)
  return function(x, ...)
    if type(x) == "table" and x.form then x = x.form end
    if type(x) == "number" then x = words_of(x) end
    if type(x) ~= "string" then
      wrong("text." .. who .. " needs some text, and got " .. (x == nil and "nothing" or "a " .. type(x)))
    end
    return f(x, ...)
  end
end
api.text = {}
for _, name in ipairs { "bare", "lower", "upper", "beta", "language" } do api.text[name] = on_text(host[name], name) end
for _, name in ipairs { "letters", "words" } do
  api.text[name] = on_text(function(x)
    local out = {}
    for n, y in ipairs(host[name](x)) do out[n] = y end
    return out
  end, name)
end
local letters = api.text.letters
api.text.length = on_text(function(x) return #letters(x) end, "length")
api.text.first = on_text(function(x, n) return concat(letters(x), "", 1, math.min(#letters(x), n or 1)) end, "first")
api.text.last = on_text(function(x, n)
  local its = letters(x)
  return concat(its, "", math.max(1, #its - (n or 1) + 1))
end, "last")
api.text.has = on_text(function(x, part) return (host.bare(x):find(host.bare(words_of(part)), 1, true)) ~= nil end, "has")
api.text.same = on_text(function(x, y) return host.bare(x) == host.bare(words_of(y)) end, "same")

-- ---------------------------------------------------------------- as much of Lua as can do no harm

local function copy(t, without)
  local out = {}
  for k, v in pairs(t) do if not (without and without[k]) then out[k] = v end end
  return out
end
local env = {
  _VERSION = _VERSION, assert = assert, error = error, ipairs = ipairs, next = next, pairs = pairs, pcall = pcall,
  select = select, tonumber = tonumber, tostring = tostring, type = type, xpcall = xpcall,
  rawequal = rawequal, rawget = rawget, rawset = rawset, rawlen = rawlen, unpack = unpack,
  math = copy(math), table = copy(table), utf8 = copy(utf8), string = copy(string, { dump = true }),
  coroutine = copy(coroutine), os = { time = os.time, date = os.date, clock = os.clock, difftime = os.difftime },
}
env.getmetatable = function(x)
  if type(x) == "string" then return nil end
  return getmetatable(x)
end
env.setmetatable = function(t, mt)
  if type(mt) == "table" and rawget(mt, "__gc") ~= nil then wrong("__gc can't be used in a script") end
  return setmetatable(t, mt)
end
env.coroutine.create = function(f)
  local co = coroutine.create(f)
  watch(co)
  return co
end
env.coroutine.wrap = function(f)
  local co = env.coroutine.create(f)
  return function(...)
    local got = table.pack(coroutine.resume(co, ...))
    if not got[1] then error(got[2], 0) end
    return unpack(got, 2, got.n)
  end
end
env.print = function(...)
  local out = {}
  for n = 1, select("#", ...) do
    local x = select(n, ...)
    out[n] = kind_of(x) == "run" and x.t or type(x) == "table" and x.form or tostring(x)
  end
  host.say(concat(out, "\t"))
end
for k, v in pairs(api) do env[k] = v end
env._G = env
for _, t in pairs { string, table, math, utf8, coroutine } do t.dump = nil end

-- ---------------------------------------------------------------- what it shows, as JSON

local ESCAPES = { ['"'] = '\\"', ["\\"] = "\\\\", ["\n"] = "\\n", ["\t"] = "\\t", ["\r"] = "\\r" }
local function quoted(s)
  s = whole(s)
  return '"' .. s:gsub('[\0-\31"\\\127]', function(c) return ESCAPES[c] or string.format("\\u%04x", c:byte()) end) .. '"'
end

local function json(x, out, deep, seen)
  seen.n = seen.n + 1
  if deep > MOST_DEEP or seen.n > MOST_THINGS then error("There's too much in what show() gives back.", 0) end
  local t = type(x)
  if t == "string" then out[#out + 1] = quoted(x)
  elseif t == "number" then
    out[#out + 1] = x ~= x and "0" or x == huge and "1e308" or x == -huge and "-1e308" or
      (x == floor(x) and x > -1e15 and x < 1e15) and string.format("%d", x) or string.format("%.10g", x)
  elseif t == "boolean" then out[#out + 1] = tostring(x)
  elseif t == "table" then
    local n = #x
    if n > 0 or next(x) == nil then
      out[#out + 1] = "["
      for k = 1, n do
        if k > 1 then out[#out + 1] = "," end
        json(x[k], out, deep + 1, seen)
      end
      out[#out + 1] = "]"
    else
      local first = true
      out[#out + 1] = "{"
      for k, v in pairs(x) do
        if type(k) == "string" and type(v) ~= "function" then
          if not first then out[#out + 1] = "," end
          first = false
          out[#out + 1] = quoted(k) .. ":"
          json(v, out, deep + 1, seen)
        end
      end
      out[#out + 1] = "}"
    end
  else out[#out + 1] = "null" end
end

local function is_text(x)             -- whether it can stand in a line of text
  local is = kind_of(x)
  return x ~= nil and x ~= false and (is == "run" and not x["do"] or is == nil and (type(x) ~= "table" or x.form ~= nil))
end

local function blocks_of(x)           -- what show() gave back, as blocks one under another
  local out, row = {}, nil
  local function add(y, inside)
    if y == nil or y == false then return end
    local is = kind_of(y)
    if is == "run" and y["do"] then   -- (buttons that follow each other stand side by side)
      if not row then
        row = block { k = "buttons", runs = {} }
        out[#out + 1] = row
      end
      row.runs[#row.runs + 1] = y
      return
    end
    row = nil
    if is == "block" then out[#out + 1] = y
    elseif is_text(y) then out[#out + 1] = block { k = "para", runs = pieces(y) }
    else                              -- a list: what's in one that's inside another is a line, if it's all text
      local many, line = 0, inside
      for k in pairs(y) do if type(k) == "number" and k > many then many = k end end
      for n = 1, many do line = line and (y[n] == nil or y[n] == false or is_text(y[n])) end
      if line and many > 0 then out[#out + 1] = block { k = "para", runs = pieces(unpack(y, 1, many)) }
      else for n = 1, many do add(y[n], true) end end
      row = nil
    end
  end
  add(x, false)
  return out
end

-- ---------------------------------------------------------------- running it

local function handler(e)
  if stuck then debug.sethook() end
  if type(e) ~= "string" then e = type(e) == "table" and "an error that's a table" or tostring(e) end
  e = whole(e):gsub('^%[string "[^"]*"%]:%d+: ', "")
  local line, said = e:match("^" .. NAME .. ":(%d+): (.*)$")
  if not line then
    said = e
    for level = 2, 40 do              -- where in the script it was, if Lua hasn't said so
      local i = debug.getinfo(level, "Sl")
      if not i then break end
      if i.short_src == NAME and i.currentline > 0 then line = i.currentline break end
    end
  end
  return { line = tonumber(line), message = said }
end

-- What's connected, as show() gets it: `items` has it one by one (a frame has `items` of its own), and the rest is all that's
-- in them together, in the order they're read in
local function gathered(items)
  if not items then return nil end
  local input = { items = items, passages = {}, notes = {}, words = {} }
  for _, it in ipairs(items) do
    if it.items then
      local its = gathered(it.items)
      it.passages, it.notes, it.words = its.passages, its.notes, its.words
    else
      it.passages, it.notes, it.words = it.passages or {}, it.notes or {}, it.words or {}
      for _, p in ipairs(it.passages) do
        for _, w in ipairs(p.words) do insert(it.words, w) end
      end
    end
    for _, k in ipairs { "passages", "notes", "words" } do
      for _, x in ipairs(it[k]) do insert(input[k], x) end
    end
  end
  return input
end

return function(items, settings, state, click)
  watch()
  local input = gathered(items)
  local function go()
    local chunk, problem = load(source, "=" .. NAME, "t", env)
    if not chunk then error(problem, 0) end
    chunk()
    last = nil                        -- (what's wrong here is at no line of it)
    -- its settings: what's usual, and what was chosen
    local its = {}
    for key, s in pairs(type(about.settings) == "table" and about.settings or {}) do
      if type(key) ~= "string" or type(s) ~= "table" or not s.kind then
        error("The settings in node { } are made with setting.choice, setting.yesno, setting.number or setting.text", 0)
      end
      local v = settings[key]
      if v == nil or type(v) ~= type(s.usual) then v = s.usual end
      if s.kind == "number" then v = math.max(s.low or -huge, math.min(s.high or huge, v)) end
      if s.kind == "choice" then
        local there = false
        for _, c in ipairs(s.choices) do there = there or c == v end
        if not there then v = s.usual end
      end
      its[key], s.key, s.now = v, key, v
    end
    env.settings, env.state = its, state
    if type(env.show) ~= "function" then
      error("There's no show() in it yet: function show(input) ... end says what the node shows.", 0)
    end
    if click ~= nil then
      if type(env.click) ~= "function" then error("There's no click() in it, which says what a button does.", 0) end
      env.click(click, input)
    end
    local shown = nil
    local needs = input and #items == 0 and type(about.wants) == "string"
    if input and not needs then
      shown = env.show(input)
      if shown == nil then shown = api.para(api.muted("show() gave nothing back to show.")) end
    end
    local list = {}
    for _, s in pairs(type(about.settings) == "table" and about.settings or {}) do list[#list + 1] = s end
    sort(list, function(a, b) return a.order < b.order end)
    local out = {}
    json({ blocks = shown and blocks_of(shown) or {}, given = given, title = named, settings = list,
      needs = needs or nil, wants = type(about.wants) == "string" and about.wants or nil, width = tonumber(about.width),
      state = next(env.state) ~= nil and env.state or nil }, out, 0, { n = 0 })
    return concat(out)
  end
  local ok, got = xpcall(go, handler)
  debug.sethook()
  if ok then return true, got end
  if type(got) ~= "table" then got = { message = (tostring(got):gsub("\nstack traceback.*", "")) } end
  return false, whole(got.message), got.line or last
end
