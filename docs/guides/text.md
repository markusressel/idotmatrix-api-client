# Text

This guide shows a scrolling text on the display: how it moves, its colors, its speed, its font, and how it fits on a
small screen. The examples assume a connected `client` inside an `async def main()`, as in
[First steps with the library](../getting-started/first-steps.md).

## Show a text

```python
await client.text.show_text("Hello World!")
```

The text scrolls through the screen in white on black, in the bundled font Rain at size 16. It keeps scrolling
until the display is told to show something else.

The display has no fonts of its own. The library draws each character as a small black and white bitmap (on or off,
no shades) and sends the bitmaps; the display only moves them. That is why the font, its size and the size of the
screen decide how a text looks, see [Characters and cells](#characters-and-cells).

## What the text replaces

The text takes the place of what the display showed before: a picture, an animation, the clock or any other mode. It
is not stored: to change it, send a new one; to show something else, send that (e.g. `client.clock.show()`).

## Modes

`text_mode` decides how the text moves. Pass a `TextMode` or its number:

```python
from idotmatrix.modules.text import TextMode

await client.text.show_text("Hello", text_mode=TextMode.BLINKING)
```

| `TextMode` | Number |
|---|---|
| `REPLACE` | 0 |
| `MARQUEE` (the default) | 1 |
| `REVERSED_MARQUEE` | 2 |
| `VERTICAL_RISING_MARQUEE` | 3 |
| `VERTICAL_LOWERING_MARQUEE` | 4 |
| `BLINKING` | 5 |
| `FADING` | 6 |
| `TETRIS` | 7 |
| `FILLING` | 8 |

The library only sends the number; the display draws the effect itself. The names come from
[python3-idotmatrix-library](https://github.com/derkalle4/python3-idotmatrix-library), the project this one was forked
from, and were not checked on a display. A number outside 0 to 255 raises a `ValueError`, other numbers are sent as they are.

## Colors

The text is white by default. Its color is chosen by `text_color_mode`:

```python
from idotmatrix.modules.text import TextColorMode

await client.text.show_text("Hello", text_color_mode=TextColorMode.RGB, text_color="orange")
await client.text.show_text("Party", text_color_mode=TextColorMode.RAINBOW_1)
```

- `TextColorMode.WHITE` (0, the default): white.
- `TextColorMode.RGB` (1): the color of `text_color`. It is required in this mode, without it `show_text` raises a
  `ValueError`. In the other modes `text_color` is sent as well. The names of the modes
  suggest that the display ignores it there; nobody has tried that.
- `TextColorMode.RAINBOW_1` to `RAINBOW_4` (2 to 5): four color effects of the display.

`text_bg_color` gives the text a background color instead of black. The library sends it in every color mode; with the
rainbow modes this was not tried on a display:

```python
await client.text.show_text("Hello", text_color_mode=TextColorMode.RGB, text_color=(255, 255, 255),
                            text_bg_color="navy")
```

`text_color` and `text_bg_color` take any of the [color formats](colors-and-effects.md#color-formats).

## Speed

```python
await client.text.show_text("Slowly", speed=30)
```

`speed` is a percentage, like the speed slider of the official app, which goes from 5 to 100 (the app starts at 50).
The default is 95. A number outside 0 to 255 raises a `ValueError`. Every other number is sent as it is, also one
outside 5 to 100, which was never tried on a display. That a higher value scrolls faster is what the
percentage suggests, it was not measured.

## Font and size

```python
await client.text.show_text("Hello", font_path="/usr/share/fonts/TTF/DejaVuSans.ttf", font_size=12)
```

- `font_path` is the path of a TrueType or OpenType font file. Without it, the bundled font Rain is used.
- `font_size` is the size the font is drawn at, in pixels (Pillow's font size). It defaults to 16.

Every font is drawn without anti-aliasing, in black and white. Pixel fonts look best that way, because they are
designed on a grid of pixels. The library bundles a set of pixel fonts with the sizes they were tested at;
[Fonts](../reference/fonts.md) lists them and shows how to pass one as `font_path`.

## Characters and cells

Each character is sent as a bitmap of a fixed size, a cell: the compact cell (8 pixels wide, 16 high) when every
character of the text fits into it, the full cell (16 by 32) otherwise. `font_size` changes the size of a character
inside its cell, never the cell. How the cell is chosen and what happens to a character that does not fit is
described in [How text is drawn](../reference/fonts.md#how-text-is-drawn).

With the default font, size 16 needs the full cell, and size 8 fits the compact one:

```python
await client.text.show_text("Hello", font_size=8)  # compact cells: smaller, and more characters on the screen
```

[Fonts](../reference/fonts.md#bundled-fonts) lists which cell each bundled font gets at which size.

## Small screens

Screens with fewer than 32 rows, the 16x16 and the 24x48 (24 rows), cannot show the full cell: the 24x48 shows nothing
then, and the 16x16 crashes according to a report
([EarMaster/home-assistant-idotmatrix#4](https://github.com/EarMaster/home-assistant-idotmatrix/issues/4)). On these
screens the library always uses the compact cell, and makes the font smaller, one step at a time, until every
character of the text fits into 8 by 16 pixels. `client.text.compact_only` is `True` when the client knows that the
screen is one of these.

!!! warning "Let the client know the screen size first"
    With an unknown size the text is drawn as for a large screen, so the default font at size 16 gets the full cell:
    the 24x48 shows nothing, and a 16x16 may crash. Pass `screen_size` to `IDotMatrixClient`, or connect before the
    first text, so that the client asks the display (see [Screen size](../how-it-works.md#screen-size)).

## Long texts

A text of one command may hold at most 963 characters in full cells, or 3275 in compact cells. A longer text raises
a `ValueError` that says how many characters fit, and nothing is sent.

## Next steps

- The bundled fonts and their licenses: [Fonts](../reference/fonts.md).
- A fixed label on top of a picture instead of a scrolling text: [Put a label on top](pictures.md#put-a-label-on-top).
- Every argument: [`TextModule.show_text`](../reference/api/modules.md#idotmatrix.modules.text.TextModule.show_text).
