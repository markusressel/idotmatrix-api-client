# Drawing pixels

There are two ways to put your own pixels on the display:

- Set single pixels (`client.graffiti`). This is fast for a few pixels.
- Send a whole picture made of a list of colors, one per pixel (`client.image.show_image_pixeldata`).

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

## Set pixels

!!! warning "Leave the DIY mode before you show something else"
    The example enters the drawing mode of the display, the "DIY mode". The display shows nothing else until it left
    that mode again (tried on a 64x64), so end with `DisableDIY`. Switching between the DIY mode and animations went
    wrong on a 64x64 even then, see [The DIY mode](#the-diy-mode).

```python
from idotmatrix.modules.image import ImageMode

await client.image.set_mode(ImageMode.EnableDIY)
await client.graffiti.set_pixel(color="red", xy=(10, 10))
await client.graffiti.set_pixels(color=(0, 128, 255), xys=[(x, 20) for x in range(5, 40)])
await asyncio.sleep(10)
await client.image.set_mode(ImageMode.DisableDIY)
```

The first line switches the display to the DIY mode (see [The DIY mode](#the-diy-mode)). Then `set_pixel` paints the
pixel at column 10, row 10 red, and `set_pixels` paints a blue line in row 20, from column 5 to 39. After 10 seconds
the last line leaves the DIY mode again.

- `xy` is a tuple of the column (`x`, counted from the left) and the row (`y`, counted from the top), both starting at
  0. On the 24x48, `x` goes up to 47 and `y` up to 23.
- `set_pixels` paints every coordinate of `xys` in the same color. A command holds at most 255 pixels, so a longer
  list is sent as several commands, one after another. For several colors, call it once per color.
- `color` takes any of the [color formats](colors-and-effects.md#color-formats).

A coordinate outside the screen raises a `ValueError` that names the size of the screen, and nothing is sent, not even
the pixels before it in the list. While the client does not know the screen size yet, it only refuses coordinates
above 255 or below 0. The pixels were not tried on the 24x48.

There is no command that clears the drawing: paint the pixels black, as the pixel editor of the terminal UI does.

Whether the display needs the DIY mode for these pixels is not known: the script
[example.py](https://github.com/markusressel/idotmatrix-api-client/blob/main/examples/example.py) sends pixels
without it. Enter it first, as above; the pixel editor of the terminal UI does the same.

## Send a whole picture of pixels

```python
width, height = client.screen_size.value
colors = []
for y in range(height):
    for x in range(width):
        colors.append((x * 255 // width, y * 255 // height, 128))

await client.image.show_image_pixeldata(colors)
```

`show_image_pixeldata` sends one color per pixel of the screen as a picture, here a gradient. The list goes row by
row: first the pixels of the top row from left to right, then the second row, and so on. It needs exactly
width × height colors (4096 on a 64x64, 1152 on the 24x48), otherwise it raises a `ValueError`. `client.screen_size`
is a `ScreenSize`, its value is the width and height.

This works like `show_image_file` for a file (see [Pictures and animations](pictures.md)): it needs no mode, and it
can be followed by pictures and animations at once. If the display is in the DIY mode, leave it first
(`set_mode(ImageMode.DisableDIY)`). With `png=True` (the default) the pixels are sent as a PNG
file, which is smaller; `png=False` sends them as they are.

## The DIY mode

The DIY mode is the drawing mode of the display, the one the official app uses for its drawing page. Three methods of
`client.image` belong to it:

```python
from idotmatrix.modules.image import ImageMode

await client.image.set_mode(ImageMode.EnableDIY)
await client.image.upload_image_file("drawing.png")
# or: await client.image.upload_image_pixeldata(colors)
await client.image.set_mode(ImageMode.DisableDIY)
```

- `set_mode(ImageMode.EnableDIY)` enters the DIY mode, `set_mode(ImageMode.DisableDIY)` leaves it. `set_mode()`
  without an argument enters it.
- `upload_image_file` converts a file to the size of the screen and sends its pixels in the DIY mode. It takes
  `resize_mode`, `palletize` and `background_color` like the [conversion](../configuration/conversion.md#resize_mode)
  of `show_image_file`.
- `upload_image_pixeldata` sends a list of colors like `show_image_pixeldata`, in the DIY mode.

The display only takes these uploads after `set_mode(ImageMode.EnableDIY)`, and has to leave the DIY mode before it
shows anything else (tried on a 64x64). The methods do not switch the mode themselves.

!!! warning "Not for pictures and slideshows"
    Use `show_image_file` and `show_image_pixeldata` for pictures. Switching between the DIY mode and animations went
    wrong on a 64x64: it needed `DisableDIY`, a black screen and `reset()` in between, an animation sent right after the
    reset was rejected, and once the display restarted.

When to use which:

- A picture, a photo, a slideshow, or pixels computed in one go: `show_image_file` or `show_image_pixeldata`.
- Pixels that change one by one while the drawing stays on the screen, like in a paint program: the DIY mode and
  `client.graffiti`.

`set_mode` also accepts `ImageMode.Unknown2` and `ImageMode.Unknown3` (2 and 3); what they do is not known.

## The pixel editor

The terminal UI has a pixel editor that draws on the display while you paint: it enters the DIY mode and sends the
changed pixels with `set_pixels`, and it can also send the drawing as a picture with `show_image_pixeldata`. See
[The terminal UI](terminal-ui.md).
