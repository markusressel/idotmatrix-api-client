# Pictures and animations

This guide shows a photo, a piece of pixel art and an animation on the display, from the file to the screen: how to
send them, which files work, how to know the size and the upload time before sending, how to put a label on top, and
how to follow and cancel an upload.

The examples assume a connected client, as in
[First steps with the library](../getting-started/first-steps.md):

```python
import asyncio

from idotmatrix import IDotMatrixClient, ScreenSize


async def main():
    client = IDotMatrixClient(screen_size=ScreenSize.SIZE_64x64)
    await client.connect()
    # the examples of this page go here


asyncio.run(main())
```

`client.image` and `client.gif` need to know the size of the screen. Pass `screen_size`, or connect first so that the
client asks the display (see [Screen size](../how-it-works.md#screen-size)). Without either, they raise a
`RuntimeError`.

## Show a photo

```python
await client.image.show_image_file("photo.jpg")
```

`show_image_file` reads the file, fits it into the screen and sends it as a picture. The display shows it as soon as
the upload is done. This is the conversion it does by default:

- The picture is scaled to fit the screen and keeps its proportions. The area it does not cover stays black. Change
  this with [`resize_mode`](../configuration/conversion.md#resize_mode) (`ResizeMode.FILL` fills the screen and crops
  the edges) and [`background_color`](../configuration/conversion.md#background_color).
- A photo is scaled smoothly (Lanczos) and keeps all its colors.
- It is sent as a PNG file, which is smaller than the raw pixels, see [`png`](../configuration/conversion.md#png).
- The rotation stored in the file (EXIF, e.g. of a phone camera) is applied first.

```python
from idotmatrix.util.image_utils import ResizeMode

await client.image.show_image_file("photo.jpg", resize_mode=ResizeMode.FILL)
```

A picture is small: the upload of a photo takes about a second. Pictures and animations can follow each other
in any order, nothing has to be switched in between.

## Show pixel art

Pixel art has hard edges and few colors. Smooth scaling blurs the edges, so turn on
[`palletize`](../configuration/conversion.md#palletize):

```python
await client.image.show_image_file("sprite.png", palletize=True)
```

With `palletize=True` the picture is scaled with the nearest pixel (each pixel of the file becomes a block of pixels on
the screen, or is left out) and reduced to a palette of at most 256 colors (fewer if you pass
[`colors`](../configuration/conversion.md#colors)). Pixel art that already has the size of the screen is not scaled.

## Show an animation

```python
await client.gif.upload_gif_file("animation.gif")
```

`upload_gif_file` reads every frame of the file, fits each one into the screen and sends the result as a GIF. The
display plays it in a loop as soon as the upload is done. By default:

- Each frame of a GIF file keeps the duration it has in the file; a frame without a duration, or with a very short
  one, gets 100 ms. [`duration_per_frame_in_ms`](../configuration/conversion.md#duration_per_frame_in_ms) has the
  details, and sets one duration for all frames instead.
- The frames are scaled with the nearest pixel and reduced to a palette of 256 colors.
- Transparent pixels get the [`background_color`](../configuration/conversion.md#background_color).

An animation is much larger than a picture, and the upload time grows with the size of the converted GIF, see
[Conversion and upload](../how-it-works.md#conversion-and-upload). To keep that short, give up quality until it fits a size with
[`max_size_kb`](../configuration/conversion.md#max_size_kb), or let the library pick as few colors as still look fine
with [`colors="auto"`](../configuration/conversion.md#colors):

```python
await client.gif.upload_gif_file("animation.gif", max_size_kb=60)
await client.gif.upload_gif_file("animation.gif", colors="auto")
```

Sending the same animation twice in a row is fast: the upload goes in chunks of 4096 bytes, and the display recognizes
the data after the first chunk and skips the rest, see [Conversion and upload](../how-it-works.md#conversion-and-upload).
The same holds for a picture.

## Which files work

Both methods open the file with [Pillow](https://pillow.readthedocs.io/), so every format that Pillow can read works:
JPEG, PNG, GIF, WebP, AVIF, BMP, TIFF and more. Neither method looks at the file to decide
how to send it:

- `show_image_file` takes the first frame of an animated file.
- `upload_gif_file` takes all frames, also of animated PNG and WebP files. A still picture becomes a GIF with one
  frame.

!!! note "Animated PNG and WebP files play at 100 ms per frame"
    Their durations are not taken over, which is a bug: every frame is shown for 100 ms. See
    [`duration_per_frame_in_ms`](../configuration/conversion.md#duration_per_frame_in_ms) for another speed.

To send each file the right way, ask `is_animated` first. It counts a GIF, PNG or WebP file with more than one frame as
an animation. Every other file counts as a picture, also an animated AVIF or a TIFF with several pages: their first
frame is shown. `is_animated` opens the file, which blocks (for a GIF it reads all frames), so call it in a thread:

```python
import asyncio

from idotmatrix.util.conversion import is_animated

if await asyncio.to_thread(is_animated, path):
    await client.gif.upload_gif_file(path)
else:
    await client.image.show_image_file(path)
```

[Slots](slots.md) decide the same way on their own. The [digital picture frame](picture-frame.md) decides by the
name of the file instead: only a file that ends in `.gif` is sent as an animation.

## Know the size and upload time first

`show_image_file` and `upload_gif_file` each have a twin that only converts: `convert_image_file` and
`convert_gif_file` take the same options of the conversion
and return what would be sent, a `ConvertedMedia`. Send it with `show_image_data` or `upload_gif_data`, without
converting it again:

```python
converted = await client.gif.convert_gif_file("animation.gif", max_size_kb=60)
print(f"{converted.size_bytes / 1024:.0f} KB, about {converted.upload_seconds:.0f} s")
await client.gif.upload_gif_data(converted.data)
```

```python
converted = await client.image.convert_image_file("photo.jpg")
await client.image.show_image_data(converted.data)
```

`ConvertedMedia` has these attributes:

- `data`: the bytes that are sent, a GIF for an animation, a PNG (or the raw pixels with `png=False`) for a picture.
- `animated`: whether it is an animation.
- `width` and `height`: the screen it was made for.
- `size_bytes` and `upload_seconds`: how large it is, and about how long the upload takes (see
  [Conversion and upload](../how-it-works.md#conversion-and-upload) for the estimate).
- `frames`, `durations` and `loop_seconds`: what the display will show, one RGB image per frame, the duration of each
  frame in milliseconds, and the length of one loop. The first of them that you read decodes the data, which blocks
  for a long animation, so read it in a thread: `frames = await asyncio.to_thread(lambda: converted.frames)`.

The conversion also works without a display, e.g. to check files before you connect:
[`convert_file`](../reference/api/util.md#idotmatrix.util.conversion.convert_file) in `idotmatrix.util.conversion`
converts a picture like `show_image_file` and an animation like `upload_gif_file`. It blocks while it works (a long
animation takes seconds), so call it in a thread from async code:

```python
import asyncio

from idotmatrix import ScreenSize
from idotmatrix.util.conversion import convert_file

converted = await asyncio.to_thread(convert_file, "animation.gif", ScreenSize.SIZE_64x64, max_size_kb=60)
```

`upload_gif_data` sends any GIF unchanged, also one that was not made by this library, as long as it fits the display:

- The GIF has the size of the screen.
- The color tables of all frames have the same size. A color table is the list of colors (the palette) that a frame
  uses, stored in the file.
- No frame reaches beyond the screen: a frame of a GIF can be smaller than the GIF and placed at an offset, and its
  offset plus its size must stay inside the screen.

Otherwise it
raises a `ValueError` that names the reason. `estimate_upload_seconds(len(data))` from `idotmatrix.util.conversion`
estimates the upload time of such a GIF. The animations of the [cloud gallery](cloud-gallery.md) are sent this way.

## Put a label on top

A `TextOverlay` draws a short text on top of a picture, or on top of every frame of an animation, before the colors
are reduced:

```python
from idotmatrix.util.overlay import TextOverlay

await client.image.show_image_file("photo.jpg", overlay=TextOverlay("Kitchen"))
await client.gif.upload_gif_file("animation.gif", overlay=TextOverlay("64c", position="top-right", color="yellow"))
```

The text is part of the picture: it does not move, and changing it means uploading again. By default it is white, in
the bottom left corner, in a pixel font of 8 pixels (about 10 characters fit on a 64 pixel wide screen), on a
half-transparent black box. A text that is wider than the screen is cut at the end. The options are on the
[`overlay`](../configuration/conversion.md#overlay) option; for a text that scrolls, see [Text](text.md).

## Follow the progress

The `progress` argument takes a function that is called with two numbers each time the display acknowledged a chunk
(4096 bytes of the converted file, see [Conversion and upload](../how-it-works.md#conversion-and-upload)): the chunks
acknowledged so far and the chunks in total.

```python
def show_progress(done: int, total: int) -> None:
    print(f"{done}/{total} chunks")


await client.gif.upload_gif_file("animation.gif", progress=show_progress)
```

`show_image_file`, `show_image_data` and `upload_gif_data` take the same argument. It runs on the event loop and must
not block; when it is called and what happens to an error in it is described at
[`progress`](../configuration/conversion.md#progress).

## Cancel an upload

An upload is a coroutine like any other: run it as a task and cancel the task.

```python
import asyncio

upload = asyncio.create_task(client.gif.upload_gif_file("long.gif"))
await asyncio.sleep(2)
upload.cancel()
try:
    await upload
except asyncio.CancelledError:
    print("cancelled")
```

What happens depends on when the cancel arrives:

- While the file is converted: the task ends right away, and nothing is sent. The conversion runs in a thread, which
  finishes its work in the background and is then thrown away.
- While the file is sent: the chunk that is being sent is sent to its end, and the library waits for the display to
  acknowledge it (at most 5 s). Then the task ends with `CancelledError`, and the rest is not sent.

Each chunk starts with a short header that holds its length, and the display reads a chunk by that length. If it got
only a part of a chunk, it would take the start of the
next upload for the rest, and that upload would fail. Finishing the chunk avoids that, so the next upload works right
away.

## When an upload fails

- `ValueError`: an option is not valid (e.g. `colors=1`, or a slot that does not exist). It is raised before anything is
  sent.
- `UploadError` (from `idotmatrix.connection_manager`): the display rejected a chunk, or did not acknowledge it within
  5 s. Try again: the next upload starts anew.
- Errors of Pillow (e.g. `FileNotFoundError`, or `PIL.UnidentifiedImageError` for a file that is no picture) come from
  the conversion, before anything is sent.

While an upload runs, other commands to the display wait until it is done.

## Next steps

- Store pictures and animations on the display, which then cycles through them on its own: [Slots](slots.md).
- A slideshow of a folder: [Digital picture frame](picture-frame.md).
- Every option of the conversion: [Conversion](../configuration/conversion.md).
- Every method: [`ImageModule`](../reference/api/modules.md#idotmatrix.modules.image.ImageModule) and
  [`GifModule`](../reference/api/modules.md#idotmatrix.modules.gif.GifModule).
