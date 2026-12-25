What you need of Lua to write a script. If you've programmed before, skim it: Lua counts from 1, "not equal" is `~=`, and there's only one kind of table for lists and everything else.

## Names, texts and numbers

```lua
local word = "μῆνις"          -- a text
local many = 7                -- a number
local both = word .. " " .. many
print(both)                   --: μῆνις 7
```

`local` makes a name. Use it each time you make a new one. What comes after `--` is a comment, which Lua leaves out.

`print` writes in the box under the preview. It's the easiest way to see what something is.

## Lists

```lua
local gods = { "Ζεύς", "Ἥρα", "Ἀθήνη" }
print(gods[1])                --: Ζεύς
print(#gods)                  --: 3
gods[#gods + 1] = "Ἄρης"      -- one more at the end
print(#gods)                  --: 4
```

A list begins at 1, not at 0.

## Things with names in them

The same curly brackets make something with parts, each with a name:

```lua
local w = { form = "μῆνιν", case = "accusative" }
print(w.case)                 --: accusative
print(w.tense)                --: nil
```

`nil` means that there's nothing there.

## If

```lua
local n = 5
if n > 3 and n ~= 4 then
  print("many")               --: many
elseif n == 0 then
  print("none")
else
  print("a few")
end
```

`==` asks if two things are the same, `~=` if they aren't. There's also `and`, `or` and `not`. Only `nil` and `false` count as no: `0` and `""` count as yes.

## Going through a list

```lua
for n, god in ipairs({ "Ζεύς", "Ἥρα" }) do
  print(n, god)               --: 1	Ζεύς
end                           --: 2	Ἥρα

for n = 1, 3 do print(n * n) end
```

`ipairs` goes through a list in order. `pairs` goes through things with names, in no order that you can count on.

## Functions

```lua
local function twice(x)
  return x .. x
end
print(twice("la"))            --: lala
```

You can also give a function to another one, without a name. Many of Scriptorium's want that:

```lua
local long = keep({ "ὁ", "μῆνις", "θεά" }, function(x) return text.length(x) > 3 end)
print(long[1])                --: μῆνις
```

## More

There's a book about it by the man who made it, *Programming in Lua*, and [the manual](https://www.lua.org/manual/5.4/). Scripts here use Lua 5.4. `string`, `table`, `math`, `utf8`, `coroutine` and the clock of `os` are there. What could reach your computer isn't: see **What a script can't do**.
