# How it works

The display has no network connection. Everything it shows, also what it keeps in its [slots](#slots), came in as a
command over Bluetooth: "show the clock", "set the brightness to 50 %", or "here is a picture". The client
builds these commands and sends them, the display carries them out.

```python
await client.clock.show()           # one short command, the display draws the clock itself
await client.set_brightness(50)     # a setting, the clock stays on screen
await client.image.show_image_file("photo.jpg")  # an upload: the picture is converted and sent
```

The clock, the countdown, the effects and the music sync are built into the display: a command of a few bytes starts
them. Pictures, animations and text are drawn on the computer and sent as data. This page explains the ideas behind
that, each with a small example. The examples assume a connected `client`, see
[First steps](getting-started/first-steps.md).

## What the display shows

The display shows one thing at a time. Every command that shows something replaces what was on the screen before, and
the last one wins:

```python
await client.image.show_image_file("photo.jpg")  # the photo
await client.clock.show()                        # the clock replaces the photo
await client.gif.upload_gif_file("cat.gif")      # the animation replaces the clock
```

There is no list of things on screen to manage, and nothing to switch off before you show the next thing: pictures,
animations, the clock and the effects can follow each other in any order. To get the photo back, send it again.

Settings are different: the brightness, the screen on or off, the rotation and the time of the display change how
something is shown, not what, so they do not replace what is on the screen.

The exception is the [slots](#slots): the display can keep up to 12 pictures and animations and show them in turn by
itself.

## Conversion and upload

The display does not scale anything it gets. A picture for a larger screen is cut off, so every file has to be made to
fit the screen exactly first. That step is the conversion: the client scales the file to the
[screen size](#screen-size), reduces its colors (an animation always, to a palette of at most 256 colors; a picture
only if asked to), and turns it into the format that is sent:

- A picture (one frame, e.g. a JPEG or PNG) becomes a PNG of the size of the screen.
- An animation (several frames, a GIF, an animated PNG or WEBP) becomes a GIF of the size of the screen. The frames
  of a GIF keep their durations; those of an animated PNG or WEBP are shown for 100 ms each, see
  [`duration_per_frame_in_ms`](configuration/conversion.md#duration_per_frame_in_ms).

Sending the result is the upload. You can convert a file without a display, to see what would be sent:

```python
from idotmatrix import ScreenSize
from idotmatrix.util.conversion import convert_file

converted = convert_file("cat.gif", ScreenSize.SIZE_64x64)
print(converted.animated)        # True: it is sent as a GIF
print(converted.size_bytes)      # how many bytes the upload transfers
print(converted.upload_seconds)  # about how long that takes
```

`convert_file` blocks while it works. In async code, use `client.image.convert_image_file` or
`client.gif.convert_gif_file`, which convert the same way in a thread, and send the result with
`client.image.show_image_data(converted.data)` or `client.gif.upload_gif_data(converted.data)`.

The upload goes in chunks of 4096 bytes. The display acknowledges each chunk, and the next one is sent only after that.
If the display does not acknowledge a chunk within 5 seconds, or rejects it, the upload stops with an `UploadError`
(from `idotmatrix.connection_manager`). If the display already holds the same data, it says so after the first chunk,
and the rest is skipped: sending the same picture or animation twice in a row is fast, and so is storing an item that
is in another slot with the same display time already.

So the upload time grows with the size of the converted file, not with the size of the original. The estimate
(`upload_seconds`, or `estimate_upload_seconds(size_bytes)` from `idotmatrix.util.conversion`) is 0.3 seconds plus
0.098 seconds per KB: a photo for the 64x64 screen (a PNG of 7 to 10 KB) takes about 1 second, a pixel art
picture of less than 1 KB about 0.3 seconds, an animation of 100 KB about 10 seconds. These
numbers were measured on a 64x64 display with the Bluetooth adapter of a Linux PC. Over a Bluetooth proxy or a weak
connection an upload can take longer.

An animation can be made smaller with fewer colors or a size limit. Every option of the conversion is on
[Conversion](configuration/conversion.md), the [Pictures and animations](guides/pictures.md) guide shows them in use.

## Slots

A slot is a place in the memory of the display that holds one picture or animation. The display has 12 of them,
numbered 0 to 11 (the official app calls them "device materials", and the module of the client is
`client.materials`). It shows the items in its slots one after the
other, in the order of the slot numbers, each for its own display time, and then starts again. It does that by
itself: no Bluetooth traffic is needed, and your program does not have to keep running.

!!! warning "Storing deletes what was in the slot"
    An upload into a slot replaces what was stored there. `store` also empties the slots it may use but does not
    fill, and without `slots` it may use all 12: on a new client, the example below empties slots 3 to 11. Items
    that the official app or another program stored there are gone. See [Store files](guides/slots.md#store-files).

```python
# the three files go into slots 0, 1 and 2, each stays on screen for 10 seconds
await client.materials.store(["sunrise.jpg", "cat.gif", "logo.png"], display_time=10)
```

`client.materials.store` puts one file into each slot and empties the slots it does not need, so that the display
then cycles through exactly these files. The upload methods take a `slot` too, for a single file:

```python
await client.gif.upload_gif_file("cat.gif", slot=3, display_time=30)
```

Without a slot, a picture or animation is shown right away instead of being stored, see
[What the display shows](#what-the-display-shows). Whether an upload into a slot switches the screen to the cycle at
once, and whether the display goes back to the cycle after you showed something else right away, e.g. the clock, has
not been checked yet.

The [Slots](guides/slots.md) guide shows how to fill, reorder and empty the slots.

## The connection

The client talks to the display over Bluetooth Low Energy, with [bleak](https://github.com/hbldh/bleak), which works on
Linux, macOS and Windows. The display needs no pairing.

Each display advertises a name that starts with `IDM-`, like `IDM-1A2B3C`. Without an address the client looks for a
name like that and connects to the first display it finds. With an address it connects to that display:

```python
client = IDotMatrixClient(mac_address="AA:BB:CC:DD:EE:FF")
await client.connect()
```

You don't have to call `connect` before each command: a command that finds no connection connects first, by address
or by searching. `connect` is still the better start, because it also asks the display for its
[screen size](#screen-size) if you did not give one.

The connection is kept open until you call `disconnect` or the display goes away. By default the client does not
reconnect on its own and does not check whether a silent display is still there: turn that on with
[`set_auto_reconnect`](configuration/index.md#set_auto_reconnect) and
[`set_heartbeat`](configuration/index.md#set_heartbeat) for a program that runs for days. The heartbeat currently has
a bug: once the display was silent for a while, it asks the display again and again without a pause, see
[`set_heartbeat`](configuration/index.md#set_heartbeat). The [digital picture frame](guides/picture-frame.md) turns
both on. Everything about the connection is on
[Configuration](configuration/index.md).

## Screen size

The client has to know the size of the screen to convert pictures and animations for it. There are four sizes, given
as `ScreenSize` (the value is width and height in pixels):

| `ScreenSize` | Width x height |
|---|---|
| `SIZE_16x16` | 16 x 16 |
| `SIZE_32x32` | 32 x 32 |
| `SIZE_64x64` | 64 x 64 |
| `SIZE_24x48` | 48 pixels wide, 24 high |

Give it to the client, or leave it out and let `connect` ask the display:

```python
client = IDotMatrixClient(screen_size=ScreenSize.SIZE_32x32)  # given

client = IDotMatrixClient()  # asked from the display
await client.connect()
print(client.screen_size)  # ScreenSize.SIZE_64x64
```

The display only tells its size in its answer to the command that sets its clock, so asking also sets the clock of the
display to the time of your computer. A display that does not answer, or has a screen that the library does not
support, makes `connect` raise a `RuntimeError`.

What needs the size: pictures and animations (`client.image`, `client.gif`), the slots (`client.materials`) and the
alarms (`client.alarm`), whose picture is an animation. Using one of them before the size is known raises a
`RuntimeError`, so call `connect` first. Text (`client.text`) and the scoreboard (`client.scoreboard`) raise no error
without it, but they adapt only once the size is known. Until then text is drawn as for a large screen: the 16x16
and the 24x48 are too low for characters of 16 x 32 pixels (see
[How text is drawn](reference/fonts.md#how-text-is-drawn)), the 24x48 then shows nothing, and a 16x16 is reported to
crash (see [Text](guides/text.md)). Without the size, the scoreboard allows counts up to 999, but the 24x48 shows
only up to 99 correctly.
Everything else, like the clock or the brightness, does not depend on the size.
