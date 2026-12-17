# First steps with the library

This page goes from an installed library (see [Install](install.md)) to a picture on the display: connect, set the
brightness, show a text and a picture, and disconnect.

Switch the display on and keep it near the computer. If the official app on your phone is connected to it, close the
app first.

## The whole script

```python
import asyncio

from idotmatrix import IDotMatrixClient


async def main():
    client = IDotMatrixClient(install_signal_handlers=False)
    try:
        await client.connect()
        print(f"connected, the screen is {client.screen_size}")

        await client.set_brightness(50)
        await client.text.show_text("Hello World!")
        await asyncio.sleep(10)
        await client.image.show_image_file("photo.jpg")
    finally:
        await client.disconnect()


asyncio.run(main())
```

Save it as `hello.py`, put a picture named `photo.jpg` next to it, and run `python hello.py`. The display scrolls
"Hello World!" for 10 seconds, then shows the picture. The picture stays on the display after the script has ended. The
sections below explain each step.

## Connect

```python
client = IDotMatrixClient()
await client.connect()
```

Without an address, `connect` searches for displays for about 5 seconds and connects to the nearest one it finds
(the strongest signal): a display whose name starts with `IDM-`. That is the easiest start when you have one display. If none is found,
`connect` raises a `DeviceNotFoundError` (a `RuntimeError`).

With more than one display, or to skip the search, give the address of the display:

```python
client = IDotMatrixClient(mac_address="AA:BB:CC:DD:EE:FF")
```

To find the address, list the displays in range with their names, with bleak, which the library installs:

```python
import asyncio

from bleak import BleakScanner


async def main():
    for device in await BleakScanner.discover():  # searches for 5 seconds
        if device.name and device.name.startswith("IDM-"):
            print(device.address, device.name)  # e.g. AA:BB:CC:DD:EE:FF IDM-1A2B3C


asyncio.run(main())
```

The terminal UI shows the displays in range with their names and addresses, too: `idotmatrix-tui --choose` opens its
list of displays, see [First steps with the terminal UI](terminal-ui.md). On macOS, bleak reports an identifier of the
form `12345678-1234-...` instead of the address; use that.

Every option of the client, like reconnecting after the connection was lost, is on
[Configuration](../configuration/index.md).

## The screen size

The client has to know the size of the screen to convert pictures for it. The script above leaves it out, so `connect`
asks the display and keeps the answer in `client.screen_size`. You can give it instead:

```python
from idotmatrix import IDotMatrixClient, ScreenSize

client = IDotMatrixClient(screen_size=ScreenSize.SIZE_64x64)
```

The sizes are `SIZE_16x16`, `SIZE_32x32`, `SIZE_64x64` and `SIZE_24x48`. See
[Screen size](../how-it-works.md#screen-size) for what asking does and what needs the size.

## Brightness

```python
await client.set_brightness(50)
```

The brightness is a percentage from 5 to 100. Other values raise a `ValueError`. More settings, like turning the screen
off, are in [Screen settings](../guides/screen.md).

## Text

```python
await client.text.show_text("Hello World!")
```

The text scrolls through the screen in white, drawn with a font that comes with the library. The display keeps
scrolling it until it gets something else to show. Colors, speed, other fonts and other ways to move the text are in
[Text](../guides/text.md).

## A picture

```python
await client.image.show_image_file("photo.jpg")
```

The picture is scaled to fit the screen, with black bars where its shape differs from the screen, and sent to the
display, which shows it right away and replaces the text. Any file that Pillow can open works; of an animation,
`show_image_file` shows only the first frame. An animation (an animated GIF, PNG or WEBP file) goes through
`client.gif.upload_gif_file` instead:

```python
await client.gif.upload_gif_file("cat.gif")
```

How a file becomes what is sent, and how long the upload takes, is in
[Conversion and upload](../how-it-works.md#conversion-and-upload). The [Pictures and animations](../guides/pictures.md)
guide shows the options, like filling the screen instead of fitting the picture into it.

## Disconnect

```python
await client.disconnect()
```

`disconnect` closes the connection, so that other programs or the official app can connect to the display. What is
on the screen stays there. The script calls it in `finally`, so it also runs when a command fails.

## Ctrl+C

The script passes `install_signal_handlers=False`, so that ++ctrl+c++ stops it as usual in asyncio and the `finally`
block closes the connection. With the default, ++ctrl+c++ may only close the connection and not stop the program, see
[`install_signal_handlers`](../configuration/index.md#install_signal_handlers).

## Next steps

- [How it works](../how-it-works.md): what the display shows, slots, the connection.
- The guides, e.g. [Pictures and animations](../guides/pictures.md), [Slots](../guides/slots.md) or
  [Clock and timers](../guides/clock-and-timers.md).
- The [examples](https://github.com/markusressel/idotmatrix-api-client/tree/main/examples) of the repository, which
  need a real display.
