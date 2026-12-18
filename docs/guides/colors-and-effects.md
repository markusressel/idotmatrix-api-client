# Colors and effects

The display can fill its screen with one color, and it has seven built-in effects: moving rainbows and random pixels.
Both are drawn by the display itself, so they are shown at once, without an upload.

The examples assume a connected client:

```python
import asyncio

from idotmatrix import IDotMatrixClient


async def main():
    client = IDotMatrixClient()
    await client.connect()
    # the examples of this page go here


asyncio.run(main())
```

## A full screen color

```python
await client.color.show_color("orange")
await client.color.show_color((0, 64, 255))
await client.color.show_color("#ff0080")
```

`client.color.show_color` lights every pixel of the screen in one color. The color can be given in any of the
[color formats](#color-formats). The 64x64 accepts the command; it was not tried on the 24x48.

To change the color smoothly, call `show_color` in a loop. Each call is a short command that the display confirms, so
the next one can follow at once. The script
[example_rainbow_light.py](https://github.com/markusressel/idotmatrix-api-client/blob/main/examples/example_rainbow_light.py)
does that with a rainbow.

## Effects

```python
from idotmatrix.modules.effect import EffectStyle

await client.effect.show(EffectStyle.VERTICAL_RAINBOW, ["red", "yellow", "green", "blue"])
```

`client.effect.show` starts one of the effects of the display:

- `style`: an `EffectStyle`, or its number from 0 to 6.
- `colors`: a list of 2 to 7 colors, each in any of the [color formats](#color-formats).

Another style number, or fewer than 2 or more than 7 colors, raises a `ValueError`.

| Number | `EffectStyle` | What it looks like |
|---|---|---|
| 0 | `GRADIENT_HORIZONTAL_RAINBOW` | smooth horizontal stripes that move down |
| 1 | `RANDOM_COLORED_PIXELS_ON_BLACK` | not looked at yet |
| 2 | `RANDOM_WHITE_PIXELS_ON_CHANGING_BACKGROUND` | not looked at yet |
| 3 | `VERTICAL_RAINBOW` | hard vertical stripes, 4 pixels wide, that move to the right |
| 4 | `DIAGONAL_RIGHT_RAINBOW` | hard stripes from the top left to the bottom right that move to the top right |
| 5 | `DIAGONAL_LEFT_RAINBOW_ON_BLACK` | stripes of one color each from the bottom left to the top right on black, each stripe and each gap 4 pixels wide, that move to the top left |
| 6 | `RANDOM_COLORED_PIXELS` | not looked at yet |

The descriptions were seen on a 64x64. For the styles 1, 2 and 6 only the name tells what they show. All seven
styles work on the 24x48 (tried by its owner).

The effect stays on the screen until something else is shown. The speed of the effects cannot be changed: the client
always sends the same speed value. How each style uses the colors that are given was not recorded.

## Color formats

Every method that takes a color accepts the same formats: the clock, the full screen color, the effects, the pixels of
[Drawing pixels](drawing.md), the colors of [Text](text.md), the text color
(`color`) of a [`TextOverlay`](pictures.md#put-a-label-on-top), and the background color of pictures, animations and
[alarms](alarms.md). The box behind the text of a `TextOverlay` (`background`) is the exception: it takes only a tuple
`(R, G, B, alpha)` with values from 0 to 255, or `None`.

```python
await client.color.show_color((255, 128, 0))         # a tuple of red, green and blue
await client.color.show_color(0xFF8000)              # a number
await client.color.show_color("#ff8000")             # a hex string
await client.color.show_color("#f80")                # a short hex string
await client.color.show_color("0xff8000")            # a hex string with 0x
await client.color.show_color("orange")              # a name
await client.color.show_color("rgb(255, 128, 0)")    # a CSS function
```

In detail:

- A tuple of three integers, red, green and blue, each from 0 to 255. A list (`[255, 128, 0]`) or floats are not
  accepted.
- An integer from 0 to 16777215 (`0xFFFFFF`), as in `0xRRGGBB`. `True` and `False` are not accepted.
- A string `#RRGGBB`, `#RGB` (each digit doubled, so `#f80` is `#ff8800`) or `0xRRGGBB` (also `0X`), in upper or
  lower case. `0x` takes no short form: `"0xf80"` raises a `ValueError`, because as a number it would be `0x000f80`.
- Any other string is read by Pillow (`PIL.ImageColor.getrgb`): one of the 148 color names of CSS (`"red"`,
  `"darkblue"`, upper or lower case), or a function like `"rgb(255, 128, 0)"`, `"rgb(100%, 50%, 0%)"`,
  `"hsl(120, 100%, 50%)"` or `"hsv(120, 100%, 100%)"`. `"rgba(255, 128, 0, 255)"` is accepted, the alpha is dropped.
  Spaces around the string are not allowed. Each number of `rgb()` and `rgba()` has to be from 0 to 255:
  `"rgb(300, 0, 0)"` raises a `ValueError`.

Anything else raises a `ValueError` before something is sent, `None` too. Only three arguments take `None`, as their
default:

- `color` of `client.clock.show`: white.
- `text_color` of `client.text.show_text`: white. With `TextColorMode.RGB` it is required.
- `text_bg_color` of `client.text.show_text`: no background, the text is on black.

The display has no transparency: every pixel has a color, black is off.

The parser is `idotmatrix.util.color_utils.parse_color_rgb`, see the
[API reference](../reference/api/util.md#idotmatrix.util.color_utils.parse_color_rgb).
