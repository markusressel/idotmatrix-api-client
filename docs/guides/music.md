# Music sync

The display has a microphone. In the music sync mode it listens itself and moves an animation to the sound and to
knocks on its case. No sound is sent from the computer.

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

## Start the music sync

```python
await client.music_sync.set_mic_type(type=1, sensitivity=50)
```

`set_mic_type` switches the display to the music sync mode with the microphone of the display, like the microphone
page of the official app.

- `type` chooses the scene, starting at 1. On a 64x64 the types 1 to 5 each showed a different scene: a figure, a
  heart, two frog-like faces, and more. The official app offers 4 of them (1 to 4), as pictures without names, so
  the scenes are numbers and have no names. How many scenes exist, and what a number above 5 does, is not known. The
  client accepts 1 to 255 and raises a `ValueError` for other numbers.
- `sensitivity` is how strongly the microphone reacts, from 0 to 100. The default is 50, like in the official app.
  Other values raise a `ValueError`.

To try all scenes one after another:

```python
for scene in range(1, 6):
    await client.music_sync.set_mic_type(type=scene)
    await asyncio.sleep(10)
```

## Leave the music sync

```python
from idotmatrix.modules.clock import ClockStyle

await client.clock.show(ClockStyle.RGBSwipeOutline)
```

There is no command that leaves the music sync: show something else, for example the clock, a picture or a color.

`client.music_sync.stop_rythm()` exists, but it does not leave the music sync (tried on a 64x64). It sends a loudness
of 0, see [Sound from the computer](#sound-from-the-computer). `stop_rythm` and `send_image_rythm` are spelled
`rythm` in the code, without the first h, and `send_rhythm` with it; these are their real names.

## Sound from the computer

The official app can also use the microphone of the phone: it records the sound and sends the loudness to the display
about every 60 ms. The library does not do this. What exists:

- `client.music_sync.send_image_rythm(value1)` sends one such loudness value, which the official app sends from 1 to
  7. The display has an animation built in for this, and the loudness picks its frame. Sent once, it shows that frame
  as a still picture: on a 64x64 1 showed a sitting figure, 2 a frog-like face. Values up to 10 were tried and show
  other frames. The animation only moves when the values are sent over and over. Whether the display has to be in
  another mode first was not recorded. The client accepts 0 to 255 and raises a `ValueError` for other values.
- The bar scenes of the official app, which send 28 frequency levels, are not supported.

!!! warning "`send_rhythm` sends raw bytes"
    `client.music_sync.send_rhythm(mode, byteArray)` does not build a command: it ignores `mode` and sends `byteArray`
    to the display exactly as given. What the display does with bytes that are not a command it knows is not known. Use it
    only with bytes you know. Every call issues a Python `UserWarning` that says so.

All methods are listed in the
[API reference](../reference/api/modules.md#idotmatrix.modules.music_sync.MusicSyncModule).
