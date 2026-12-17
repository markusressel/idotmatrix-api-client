# idotmatrix-api-client

<img src="images/device.png" alt="An iDotMatrix pixel display showing a pixel art picture" width="220" align="right">

An async Python library and a terminal UI to control iDotMatrix pixel displays over Bluetooth, without the official
app. iDotMatrix displays are small LED panels of 16x16, 32x32 or 64x64 pixels, or 24x48 (48 pixels wide and 24
high), that work with the official iDotMatrix app on a phone. This project talks to them from a computer instead,
with the Bluetooth protocol of that app, which was reverse engineered.

It is for you if you know Python and asyncio and want to put your own pictures, animations, text or a clock on the
display from a script, or if you want to try your display from a terminal without writing code.

Looking for Home Assistant? The [ha-idotmatrix](https://github.com/markusressel/ha-idotmatrix) integration is built on
this library.

## Features

- Show photos, animations (GIFs) and pixel art, with a text on top, or store them in the slots of the display, so that
  it shows them in turn by itself
- Clock, countdown, chronograph, scoreboard, effects and a single color on the whole screen
- Scrolling text, drawn with the bundled pixel fonts
- Set single pixels
- Music sync with the microphone of the display
- Brightness, eco mode, screen on and off, rotation and time
- Alarms, which make the display beep (not tried by the project yet, see
  [Alarms](guides/alarms.md))
- A digital picture frame: a slideshow of files and folders (Linux only for now)
- The animations of the cloud gallery of the official app
- A terminal UI to try most of it (all but the alarms and the digital picture frame), with a preview and a pixel
  editor
- Works with the 16x16, 32x32, 64x64 and 24x48 displays, over [bleak](https://github.com/hbldh/bleak) or another
  Bluetooth stack, like the one of Home Assistant

<br clear="right"/>

## The library

```python
import asyncio

from idotmatrix import IDotMatrixClient, ScreenSize


async def main():
    client = IDotMatrixClient(screen_size=ScreenSize.SIZE_64x64)
    await client.connect()  # the nearest display it finds

    await client.set_brightness(50)
    await client.image.show_image_file("photo.jpg")

    await client.disconnect()


asyncio.run(main())
```

The client connects to the display, and each feature of the display is a module of it: `client.image` shows pictures,
`client.clock` the clock, `client.text` text. Start with [Install](getting-started/install.md) and
[First steps with the library](getting-started/first-steps.md).

## The terminal UI

```sh
pip install 'idotmatrix-api-client[tui]'
idotmatrix-tui ~/Pictures
```

It lists the pictures and animations of a folder, shows how each one looks on the display, sends it, and controls the
other features of the display.

![The terminal UI: the files of a folder, the preview as it looks on the display and the details](images/tui.png)

See [First steps with the terminal UI](getting-started/terminal-ui.md).

## Where to go next

- [How it works](how-it-works.md): what the display shows, how a file gets there, slots, the connection and the
  screen size.
- [Configuration](configuration/index.md): the options of the client and the connection, of the
  [conversion](configuration/conversion.md) of pictures and animations, and of the
  [terminal UI](configuration/terminal-ui.md).
- Guides for one goal each, e.g. [Pictures and animations](guides/pictures.md), [Slots](guides/slots.md) or
  [Home Assistant and other Bluetooth stacks](guides/bluetooth-stacks.md).
- [API reference](reference/api/index.md): every class and method.
- [Device protocol](DEVICE-PROTOCOL.md): what is known about the displays, for developers.
