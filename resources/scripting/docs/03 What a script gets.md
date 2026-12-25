`show(input)` gets what's connected to the node.

| | |
|---|---|
| `input.words` | Every word of everything that's connected, in order |
| `input.passages` | The passages |
| `input.notes` | Your notes and text boxes |
| `input.items` | Each connected thing by itself, in the order you'd read them |

If nothing is connected, they're empty lists.

## A word

```lua
function show(input)
  local w = input.words[1]
  return { w.form, w.lemma, w.pos, w.case, w.number }
end
```

| | |
|---|---|
| `w.form` | As it stands in the text: `"μῆνιν"` |
| `w.lemma` | Its headword: `"μῆνις"` |
| `w.pos` | Its part of speech: `"noun"` |
| `w.case` | `"nominative"`, `"genitive"`, `"dative"`, `"accusative"`, `"vocative"` |
| `w.number` | `"singular"`, `"dual"`, `"plural"` |
| `w.gender` | `"masculine"`, `"feminine"`, `"neuter"` |
| `w.tense` | `"present"`, `"imperfect"`, `"future"`, `"aorist"`, `"perfect"` |
| `w.mood` | `"indicative"`, `"subjunctive"`, `"optative"`, `"imperative"` |
| `w.voice` | `"active"`, `"middle"`, `"passive"` |
| `w.person` | `"1st"`, `"2nd"`, `"3rd"` |
| `w.degree` | `"comparative"`, `"superlative"` |
| `w.language` | `"grc"` for Greek, `"la"` for Latin |
| `w.level` | How well you know it, from `0` (not in your cards) to `4` |
| `w.known` | Whether you know it: level 2 or more |
| `w.name` | Whether it's a name |
| `w.cite` | The line or section it's in: `"1.1"` |

There are a few more than fit in there:

- **Parts of speech:** `"noun"`, `"verb"`, `"adjective"`, `"pronoun"`, `"article"`, `"numeral"`, `"adverb"`, `"preposition"`, `"conjunction"`, `"particle"`, `"interjection"` and `"proper name"`
- **Cases:** Latin also has `"ablative"` and `"locative"`
- **Tenses:** also `"pluperfect"` and `"future perfect"`
- **Moods:** also `"infinitive"`, `"participle"`, `"gerund"`, `"gerundive"` and `"supine"`

What a word hasn't got is `nil`: a verb has no case. A form that could be two things may have neither, as a middle or passive ending has no `voice`.

The headwords and forms are what the reader has, so a mistake there is here too.

## A passage

```lua
function show(input)
  local p = input.passages[1]
  return { heading(p.title), "It has " .. #p.lines .. " lines, and " .. #p.words .. " words." }
end
```

| | |
|---|---|
| `p.title` | `"Homer, Iliad 1.1–7"` |
| `p.source`, `p.cite` | The two parts of that: `"Homer, Iliad"` and `"1.1–7"` |
| `p.language` | `"grc"` or `"la"` |
| `p.verse` | Whether it's verse |
| `p.text` | All of it as one text |
| `p.words` | Its words |
| `p.lines` | Its lines, or paragraphs. Each has a `cite` and a `text` |

To go through the words of each line, look at a word's `line`, which is the number of its line in `p.lines`:

```lua
function show(input)
  local many = tally(input.words, "line")
  return "The first line has " .. many[1] .. " words."
end
```

## Notes, and everything else

A note in `input.notes` has a `title` and a `text`, without its Markdown.

`input.items` has everything one by one, so you can tell two passages apart. Each has a `title`, a `text` and a `kind` (`"passage"`, `"note"`, `"text"`, `"card"`, `"entry"`…), and `words`, `passages` and `notes` of its own. A frame has all that of what's in it, and `items`.

```lua
function show(input)
  local rows = { { "What", "Words" } }
  for _, it in ipairs(input.items) do
    rows[#rows + 1] = { it.title, #it.words }
  end
  return grid(rows)
end
```

## Saying what it needs

### node(about)

Says something about the node. With `wants`, it asks for that while nothing is connected, and `show` isn't called until something is. `width` is how wide it is when you put it on a graph (360 if you don't say), and `settings` are on their own page.

```lua
node { wants = "one or two passages", width = 420 }

function show(input)
  return "You connected " .. #input.items .. "."
end
```
