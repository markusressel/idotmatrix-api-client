# Conversion

Before a picture or an animation is sent, it is converted: scaled to the screen, its colors reduced, and written as
the PNG or GIF that is sent (see [Conversion and upload](../how-it-works.md#conversion-and-upload)). These options
change that conversion, and where and how the result is sent. The examples on this page assume a connected `client`
inside an `async def` function, see [First steps](../getting-started/first-steps.md):

```python
from idotmatrix.util.image_utils import ResizeMode
from idotmatrix.util.overlay import TextOverlay

await client.gif.upload_gif_file(
    "cat.gif",
    resize_mode=ResizeMode.FILL,       # fill the screen, cut off what does not fit
    colors="auto",                     # as few colors as still look fine
    max_size_kb=60,                    # give up frames, then colors, until it has 60 KB at most
    overlay=TextOverlay("Felix"),      # a text on top
    progress=lambda done, total: print(f"{done}/{total}"),
)
```

## Which methods take which option

The methods that convert files take the options of the conversion. The methods that send converted data
(`ImageModule.show_image_data`, `GifModule.upload_gif_data`) take only `slot`, `display_time` and `progress`.

| Method | Options |
|---|---|
| `client.image.show_image_file` | `resize_mode`, `background_color`, `palletize`, `colors`, `png`, `overlay`, `slot`, `display_time`, `progress` |
| `client.image.convert_image_file` | `resize_mode`, `background_color`, `palletize`, `colors`, `png`, `overlay` |
| `client.image.show_image_data` | `slot`, `display_time`, `progress` |
| `client.image.show_image_pixeldata` | `png` |
| `client.image.upload_image_file` | `resize_mode`, `background_color`, `palletize` (the DIY mode, see [Drawing](../guides/drawing.md)) |
| `client.gif.upload_gif_file` | `resize_mode`, `background_color`, `palletize`, `colors`, `max_size_kb`, `shared_palette`, `max_color_error`, `duration_per_frame_in_ms`, `overlay`, `slot`, `display_time`, `progress` |
| `client.gif.convert_gif_file` | `resize_mode`, `background_color`, `palletize`, `colors`, `max_size_kb`, `shared_palette`, `max_color_error`, `duration_per_frame_in_ms`, `overlay` |
| `client.gif.upload_gif_data` | `slot`, `display_time`, `progress` |
| `client.materials.store` | `resize_mode`, `background_color`, `palletize`, `colors`, `max_size_kb`, `shared_palette`, `max_color_error`, `overlay`, `display_time`, `progress` (and `slots` instead of `slot`) |
| `client.alarm.set_alarm` | `resize_mode`, `background_color`, `progress` |
| `idotmatrix.util.conversion.convert_file` | `resize_mode`, `background_color`, `palletize`, `colors`, `png`, `max_size_kb`, `shared_palette`, `max_color_error`, `duration_per_frame_in_ms`, `overlay` |
| `DigitalPictureFrame` | `resize_mode`, and `duration_per_frame_in_ms` for each animation (see below) |

`convert_file` converts like the methods of the modules, without a display: an animation like
`client.gif.convert_gif_file`, a picture like `client.image.convert_image_file`. It takes all options and uses those
that fit the file, the others are ignored. `store` converts an animation like `upload_gif_file` and a picture like
`show_image_file`. `set_alarm` converts its picture like `upload_gif_file` with the defaults, also when it is a still
picture.

A method that sends checks `slot` and `display_time` first, and the conversion checks `colors`, `max_size_kb`,
`duration_per_frame_in_ms` and `background_color`. An invalid value raises a `ValueError` before anything is sent.
`store` checks `slots`, `display_time`, `colors`, `max_size_kb` and `background_color` first, before it empties a
slot: see [When a call fails](../guides/slots.md#when-a-call-fails).

### resize_mode

How a file whose size differs from the screen is fitted to it, a `ResizeMode` from `idotmatrix.util.image_utils`:

- `ResizeMode.FIT`: scaled until it fits into the screen, with its shape kept. Where it does not cover the screen, the
  [`background_color`](#background_color) shows, as bars at the sides or at the top and bottom.
- `ResizeMode.FILL`: scaled until it covers the whole screen, with its shape kept. What sticks out is cut off, evenly
  on both sides.
- `ResizeMode.STRETCH`: scaled to exactly the size of the screen. A file of another shape is distorted.

Default: `ResizeMode.FIT` in every method.

```python
await client.image.show_image_file("panorama.jpg", resize_mode=ResizeMode.FILL)
```

Pictures are scaled with a smooth filter (Lanczos), which suits photos. With [`palletize`](#palletize), they are
scaled pixel by pixel (nearest neighbor), which keeps the hard edges of pixel art.
Animations are scaled pixel by pixel by default, and smoothly with `palletize=False`; their frames are only scaled if
their size differs from the screen.

`DigitalPictureFrame(client, resize_mode=...)` uses one mode for all its files.

### background_color

The color of the parts of the screen that the file does not cover (with [`ResizeMode.FIT`](#resize_mode)), and of
transparent pixels: the display has no transparency.

Default: `(0, 0, 0)`, black, in every method that takes it.

```python
await client.image.show_image_file("logo.png", background_color="white")
```

It takes a color in any of the [color formats](../guides/colors-and-effects.md#color-formats), like `"white"` or
`(255, 128, 0)`.

### palletize

Whether a file is scaled pixel by pixel instead of smoothly, and a picture is reduced to a palette of at most
[`colors`](#colors) colors, without dithering.

Default: `False` for `show_image_file` and `convert_image_file`, `True` for `upload_gif_file` and `convert_gif_file`.
`store` and `convert_file` take `None`, which means `True` for an animation and `False` for a picture.

```python
await client.image.show_image_file("sprite.png", palletize=True)
```

For a picture it changes three things:

- The picture is scaled pixel by pixel instead of smoothly (see [`resize_mode`](#resize_mode)), which keeps the hard
  edges of pixel art.
- Its colors are reduced to a palette. A photo with many colors gets rougher.
- With [`png`](#png) (the default) it is sent as a PNG with a palette, which is usually smaller: photos for the 64x64
  screen took 4.6 to 4.8 KB instead of 6.6 to 10 KB. A picture of smooth gradients can get larger. As raw pixels it
  has the same size either way.

Fewer than 256 [`colors`](#colors) reduce the colors of a picture to a palette and send it as a PNG with a palette
without `palletize` too. Only `palletize` scales it pixel by pixel, so a photo with `colors=64` stays smooth.

For an animation it only changes how the frames are scaled, if their size differs from the screen:

```python
await client.gif.upload_gif_file("cat-video.gif", palletize=False)
```

- With `palletize=True`, the default, the frames are scaled pixel by pixel, which keeps the hard edges and the
  colors of pixel art.
- With `palletize=False`, they are scaled smoothly (Lanczos), like a photo. That suits animations cut from videos or
  photos. Transparent edges are blended into the [`background_color`](#background_color).

The colors are reduced to [`colors`](#colors) colors either way, because every frame of a GIF has a palette of at
most 256 colors. Smooth scaling adds colors in between, so more pixels change from one frame to the next, and the
upload can get larger: pixel art scaled from 64x64 to the 16x16 screen took 4.1 KB instead of 0.8 KB, 200 frames of a
moving gradient took more than twice as much, an animation of noise about the same. An animation that already has the size of
the screen is not scaled, so `palletize` does not change it.

### colors

The number of colors of the palette, from 2 to 256, or `"auto"` for animations.

Default: `256` in every method that takes it.

```python
await client.gif.upload_gif_file("cat.gif", colors=32)
await client.gif.upload_gif_file("cat.gif", colors="auto")
```

Fewer colors make an animation smaller, so it uploads faster, at the price of rougher colors. A test animation of 30
frames of noise took 145 KB with 256 colors, 87 KB with 64 and 61 KB with 16 on the 64x64 screen. An animation that
uses few colors anyway, like pixel art, does not get smaller.

`"auto"` tries palettes of 256, 128, 64, 32 and 16 colors, each one for every frame and one shared by all frames, and
takes the smallest GIF whose colors stay within [`max_color_error`](#max_color_error) of the GIF with 256 colors. If
none does, it takes the one closest to that. [`shared_palette`](#shared_palette) is ignored then, `"auto"` chooses it.

For a picture, fewer than 256 colors reduce its colors like [`palletize`](#palletize) does, but it is still scaled
smoothly. Sent as a PNG, the picture gets smaller; sent as raw pixels ([`png=False`](#png)), it keeps its size. With
`"auto"`, a picture keeps 256 colors, in every method that takes `colors`.

### png

Whether a picture is sent as a PNG file (`True`) or as its raw pixels, 3 bytes for each (`False`). Animations are
always sent as GIFs.

Default: `True`.

```python
await client.image.show_image_file("photo.jpg", png=False)
```

The display decodes the PNG itself. A PNG is smaller than the raw pixels (12288 bytes on the 64x64 screen), so the
upload is a little shorter, and it avoids a stray dark red pixel that the 64x64 display draws in the top row after an
upload of raw pixels. PNG uploads were tried on the 64x64 and the 24x48 displays, not yet on the 16x16 and the 32x32.
The official app sends raw pixels: if a picture does not show on your display, try `png=False`.

`store` and the digital picture frame always send PNGs.

### max_size_kb

The most an animation may have after the conversion, in KB (1024 bytes), which is what the upload transfers.

Default: `None`, no limit.

```python
converted = await client.gif.convert_gif_file("long.gif", max_size_kb=60)
```

If the GIF is larger, quality is given up until it fits, in this order:

1. Frames: only every 2nd, 3rd, 4th, 6th or 8th frame is kept, as long as at least 2 frames are left. Each kept frame
   stays on screen as long as the frames it replaces, so the animation takes as long as before, with fewer steps.
2. Colors: 128, 64, 32, 16 and then 8 colors (only those fewer than [`colors`](#colors)). Each of them keeps as few
   frames as the last frame step of step 1 does: of 30 frames, every 8th, so 4 frames.

The first version that fits is used. If none fits, the smallest one is used, and a warning is logged. With
`colors="auto"`, the limit starts from the palette that `"auto"` chose. A test animation of 30 frames and 145 KB came
out with 4 frames and 19 KB for `max_size_kb=20`.

It has to be a whole number of 1 or more, else it raises a `ValueError`. Pictures ignore it: they are small anyway.

### shared_palette

Whether all frames of an animation get one palette together instead of one each.

Default: `False`.

```python
await client.gif.upload_gif_file("sunset.gif", colors=64, shared_palette=True)
```

With a palette for each frame, a color can change a little from frame to frame, which looks like flicker in calm
animations. A shared palette keeps it the same, but it has to serve all frames, so the colors are a little further
from the original. It can also make the GIF smaller. With `colors="auto"` it is ignored: `"auto"` tries both.

### max_color_error

With `colors="auto"`: how far the colors of the chosen GIF may be from those of the GIF with 256 colors.

Default: `5.0`.

```python
await client.gif.upload_gif_file("cat.gif", colors="auto", max_color_error=9)
```

The error is the mean color difference of the frames (CIE76 delta E: below 2 it is hardly visible, 5 is clearly
visible) plus 8 times the flicker, how much more the colors jump from frame to frame than in the original. It was
judged by eye on a 64x64 display: up to 5 looks good, up to 9 is still acceptable but duller, more looks broken, and
about 3 is nearly lossless. A higher value gives a smaller GIF. It changes nothing without `colors="auto"`.

### duration_per_frame_in_ms

How long each frame of an animation is shown, in milliseconds, the same for all frames.

Default: `None`, every frame keeps the duration it has in the file.

```python
await client.gif.upload_gif_file("cat.gif", duration_per_frame_in_ms=50)
```

A GIF stores the duration of a frame in steps of 10 ms. With `None`, each frame keeps the duration it has in the
file, also in an animated PNG or WebP file. A frame without a duration, or with one of 10 ms or less, is shown for
100 ms, like browsers do.

A value you give has to be a whole number from 20 to 655350, else it raises a `ValueError`. It is rounded down to
the steps of 10 ms: 25 becomes 20 ms. 20 ms is the shortest duration because a frame of 10 ms or less counts as
"without a duration" when the converted GIF is converted again (e.g. when you save it as a file and send that file
later), and browsers show it for 100 ms. For the same reason, a frame of an animated PNG or WebP file that is shorter
than 20 ms (e.g. 16 ms, 60 frames per second) gets 20 ms.

The digital picture frame takes it for each animation:

```python
from idotmatrix.apps.digital_picture_frame import DigitalPictureFrame, PictureFrameGif

cat = PictureFrameGif("cat.gif")
cat.duration_per_frame_in_ms = 50
frame = DigitalPictureFrame(client, images=[cat, "photo.jpg"])
```

The digital picture frame takes a list of files and can watch folders as well, see
[Digital picture frame](../guides/picture-frame.md).

### overlay

A text that is drawn on top of the picture, or on top of every frame of the animation, a `TextOverlay` from
`idotmatrix.util.overlay`.

Default: `None`, no text.

```python
from idotmatrix.util.overlay import TextOverlay

await client.image.show_image_file("photo.jpg", overlay=TextOverlay("Paris", position="top-left", color="yellow"))
```

The text is drawn after the file was scaled to the screen and before its colors are reduced, by default with Pixel
Operator 8 (`16-PixelOperator8.ttf`, one of the [bundled fonts](../reference/fonts.md)). It does not move or change: for
a text that changes, send the file again. A `TextOverlay` has these fields:

| Field | Default | Meaning |
|---|---|---|
| `text` | (required) | What to write. An empty text raises a `ValueError`. A text wider than the screen is cut off at the end. |
| `position` | `"bottom-left"` | `"top-left"`, `"top-center"`, `"top-right"`, `"center"`, `"bottom-left"`, `"bottom-center"` or `"bottom-right"` |
| `color` | `(255, 255, 255)` | The color of the text, in any form of [`background_color`](#background_color) |
| `background` | `(0, 0, 0, 160)` | A box behind the text, `(R, G, B, alpha)` with alpha from 0 (invisible) to 255, or `None` for no box |
| `font_size` | `8` | In pixels, at least 4. Pixel Operator 8 is drawn on a grid of 8 pixels, so it is sharp at 8, which fits about 10 characters on a 64 pixel wide screen |
| `font` | `None` | The path of a font file, Pixel Operator 8 if not given |
| `margin` | `1` | The distance to the edge of the screen, in pixels |

`store` also takes a function that gets the path of each file and returns its `TextOverlay` (or `None`), e.g. to
label each file with its name:

```python
from pathlib import Path

await client.materials.store(files, overlay=lambda path: TextOverlay(Path(path).stem))
```

### slot

The [slot](../how-it-works.md#slots) (0 to 11) to store the picture or animation in, instead of showing it right away.

Default: `None`, shown right away.

!!! warning "Storing replaces what is in the slot"
    An upload into a slot deletes the item that was stored there, also one that the official app stored.

```python
await client.gif.upload_gif_file("cat.gif", slot=0, display_time=30)
```

Another value raises a `ValueError`. `client.materials.store` takes a list `slots` instead, the slots its files may go
into. The `slot` of `client.alarm.set_alarm` is something else: the number of the alarm (0 to 9), see
[Alarms](../guides/alarms.md).

### display_time

How many seconds a stored item stays on screen, each time the display cycles through its
[slots](../how-it-works.md#slots).

Default: `5`.

```python
await client.image.show_image_file("photo.jpg", slot=1, display_time=60)
```

It has to be a whole number from 1 to 65535. `show_image_file`, `show_image_data`, `upload_gif_file` and
`upload_gif_data` use it only with a [`slot`](#slot) and ignore it otherwise; `store` uses it for every file.

### progress

A function that is called while the data is sent, to show how far the upload is.

Default: `None`.

```python
def progress(done: int, total: int) -> None:
    print(f"{done} of {total} chunks")


await client.gif.upload_gif_file("cat.gif", progress=progress)
```

It gets the number of chunks of 4096 bytes that the display has acknowledged and the number of chunks in total, after
each chunk. If the client cannot receive the acknowledgements of the display, it counts the chunks sent instead. The
upload is done when the two are equal; when the display already has the data and skips the rest, it is called once with
both equal. It is not called while the file is converted, which can take a few seconds for a long animation.

`store` calls it with four numbers: the number of the file (counting from 1), the number of files, and the chunks
of that file. A file that is in its slot already is reported once as `(n, files, 1, 1)`:

```python
def progress(file: int, files: int, done: int, total: int) -> None:
    print(f"file {file} of {files}: {done} of {total} chunks")
```

The function runs in the event loop, so it must be quick and must not block. An error in it is logged and the upload
goes on.
