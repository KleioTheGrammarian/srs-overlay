### chart(data, options)

A chart. The data is what `tally` gives, or a list of pairs `{ name, number }`, which stay in the order you put them in. A third thing in a pair is its colour.

The options are:

| | |
|---|---|
| `kind = "rows"` | A bar on each line. This is what you get if you don't say |
| `kind = "bars"` | Bars standing beside each other |
| `kind = "share"` | One bar, cut into parts |
| `most = 8` | Only the eight largest, for a `tally` |
| `percent = true` | Says how many percent each is, with `"rows"` |
| `color = "blue"` | The colour of all of them |

If the kind is all you want to say, `chart(data, "share")` will do.

```lua
function show(input)
  return {
    chart(tally(input.words, "pos"), { most = 5, percent = true }),
    chart({ { "Known", 12, "green" }, { "New", 30, "red" } }, "share"),
  }
end
```

### draw(width, height, how)

A drawing of your own. `how` is a function that gets something to draw with, usually called `d`. Places are counted from the top left corner, across and then down.

```lua
function show(input)
  return draw(300, 90, function(d)
    d.line(10, 70, 290, 70, { color = "gray" })
    for n, w in ipairs(input.passages[1].words) do
      if n <= 10 then
        local high = 6 * text.length(w)
        d.rect(10 + 28 * (n - 1), 70 - high, 20, high, { fill = "blue" })
        d.text(20 + 28 * (n - 1), 80, text.length(w), { side = "center", size = 9 })
      end
    end
  end)
end
```

If the node is narrower than the drawing, the drawing is made smaller. It isn't made larger. 340 fits a new node.

### d.line(x1, y1, x2, y2, options)

A line from one place to another. With `arrow = true` it has a tip, and with `dashed = true` it's dashed.

### d.path(points, options)

A line through any number of places: `{ x1, y1, x2, y2, x3, y3 }`. With `closed = true` it's a shape, which can have a `fill`.

### d.rect(x, y, width, height, options)

A box, from its top left corner.

### d.circle(x, y, radius, options)

A circle round a place.

### d.text(x, y, text, options)

Words, beginning at the place. `side = "center"` or `"right"` says that the place is their middle or their end. `size` is 10 if you don't say, and there's `bold = true`.

All of them take `color`. The lines take a `width`, and what has an inside takes a `fill`. If the colour is all you want to say, it can stand by itself: `d.line(0, 0, 50, 50, "red")`.

`d.width` and `d.height` are what you gave `draw`.
