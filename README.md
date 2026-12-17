<h1 align="center">
  <img src="https://raw.githubusercontent.com/markusressel/idotmatrix-api-client/main/docs/images/logo.svg" width="144" height="144" alt="The logo of idotmatrix-api-client: an LED matrix of cyan, blue, green and white dots above the name iDotMatrix">
  <br>
  idotmatrix-api-client
</h1>
<h4 align="center">Control 16x16, 32x32, 64x64 and 24x48 iDotMatrix pixel displays over Bluetooth, from Python or a terminal.</h4>

<div align="center">

[![PyPI](https://img.shields.io/pypi/v/idotmatrix-api-client)](https://pypi.org/project/idotmatrix-api-client/)
[![Documentation](https://img.shields.io/badge/docs-markusressel.github.io-88c0d0)](https://markusressel.github.io/idotmatrix-api-client/)
[![Contributors](https://img.shields.io/github/contributors/markusressel/idotmatrix-api-client?color=dark-green)](https://github.com/markusressel/idotmatrix-api-client/graphs/contributors)
[![License](https://img.shields.io/github/license/markusressel/idotmatrix-api-client)](https://github.com/markusressel/idotmatrix-api-client/blob/main/LICENSE)

</div>

<img src="https://raw.githubusercontent.com/markusressel/idotmatrix-api-client/main/docs/images/device.png" alt="An iDotMatrix pixel display showing a pixel art picture" width="220" align="right">

An async Python library to control displays like the one on the right without the official
[iDotMatrix](https://play.google.com/store/apps/details?id=com.tech.idotmatrix) app, based on its reverse engineered
Bluetooth protocol, and a terminal UI built on it. Looking for Home Assistant? The
[ha-idotmatrix](https://github.com/markusressel/ha-idotmatrix) integration is built on this library.

**Documentation: [markusressel.github.io/idotmatrix-api-client](https://markusressel.github.io/idotmatrix-api-client/)**

## Features

* Show photos, animated GIFs and pixel art, with text on top, or store them in the slots of the display so that it
  cycles through them on its own
* Clock, countdown, chronograph, scoreboard, pixel drawing, effects and a full screen color
* Scrolling text with the bundled pixel fonts
* Music sync with the microphone of the display
* Brightness, eco mode, power and time
* Alarms, which make the display beep (untested)
* Digital picture frame for a folder of pictures (Linux for now)
* A terminal UI to try all of it, with a pixel editor and the animations of the vendor's cloud gallery
* Works with `bleak` or with the Bluetooth stack of Home Assistant

<br clear="right"/>

## Install

You need Python 3.12, 3.13 or 3.14 and a display that works with the iDotMatrix app.

```sh
pip install idotmatrix-api-client          # the library
pip install 'idotmatrix-api-client[tui]'   # the library and the terminal UI
```

## Quick start

The terminal UI: browse a folder, preview how pictures and animations look on the display, and send them.

```sh
idotmatrix-tui /path/to/pictures
```

![The terminal UI: the files of a folder, the preview as it looks on the display and the details](https://raw.githubusercontent.com/markusressel/idotmatrix-api-client/main/docs/images/tui.png)

The library:

```python
import asyncio

from idotmatrix import IDotMatrixClient, ScreenSize


async def main():
    client = IDotMatrixClient(screen_size=ScreenSize.SIZE_64x64)
    await client.connect()  # connects to the first iDotMatrix display it finds

    await client.set_brightness(50)
    await client.text.show_text("Hello World!")
    await asyncio.sleep(10)  # each command replaces what the display shows
    await client.image.show_image_file("photo.jpg")
    await client.disconnect()


asyncio.run(main())
```

More in the documentation:

* [First steps with the library](https://markusressel.github.io/idotmatrix-api-client/getting-started/first-steps/)
  and [with the terminal UI](https://markusressel.github.io/idotmatrix-api-client/getting-started/terminal-ui/)
* [Pictures and animations](https://markusressel.github.io/idotmatrix-api-client/guides/pictures/) and
  [slots](https://markusressel.github.io/idotmatrix-api-client/guides/slots/)
* [Home Assistant and other Bluetooth stacks](https://markusressel.github.io/idotmatrix-api-client/guides/bluetooth-stacks/)
* [API reference](https://markusressel.github.io/idotmatrix-api-client/reference/api/)
* [Device protocol notes](https://markusressel.github.io/idotmatrix-api-client/DEVICE-PROTOCOL/): what is known
  about the Bluetooth protocol of the displays

The [examples](https://github.com/markusressel/idotmatrix-api-client/tree/main/examples) show more.

## Related projects

* [derkalle4/python3-idotmatrix-library](https://github.com/derkalle4/python3-idotmatrix-library): the original
  project this is a fork of
* [8none1/idotmatrix](https://github.com/8none1/idotmatrix): further notes and tools for the displays
* [fbnlrz/homeyidotmatrix](https://github.com/fbnlrz/homeyidotmatrix): Homey integration with protocol notes
* [EarMaster/home-assistant-idotmatrix](https://github.com/EarMaster/home-assistant-idotmatrix): another Home
  Assistant integration for the displays
* [pixilart](https://www.pixilart.com/draw): draw pixel art, with presets for the size of your display (e.g. 64x64)

Some devices look similar and claim to be compatible, but don't work with the iDotMatrix app and this library. For
hardware of the "LOY SPACE" app, see [eskibars/popledder](https://github.com/eskibars/popledder/).

## Differences from the original project

This is a fork of [derkalle4/python3-idotmatrix-library](https://github.com/derkalle4/python3-idotmatrix-library),
which is no longer maintained. The API is not compatible with the original: the structure was reworked for usability
and maintainability, so code written for the original needs some adjustments. Returning the raw bytearray data of
commands was dropped to keep the library simple.

## Contributing

Contributions are welcome as pull requests from forks of this repository. Create GitHub issues for bugs and new
features and comment on the ones that you are interested in. To work on the library, see the
[development notes](https://markusressel.github.io/idotmatrix-api-client/development/).

## License

Distributed under the GNU General Public License, version 3 or later. See
[LICENSE](https://github.com/markusressel/idotmatrix-api-client/blob/main/LICENSE) for more information.

## Acknowledgements

Original project by [derkalle4](https://github.com/derkalle4) and [jmgraeffe](https://github.com/jmgraeffe).

* [Othneil Drew](https://github.com/othneildrew/Best-README-Template) - *README Template*
* [LordRippon](https://github.com/LordRippon) - *Reverse Engineering for the Displays*
* [8none1](https://github.com/8none1) - *Reverse Engineering for the Displays*
* [schorsch3000](https://github.com/schorsch3000) - *smaller fixes*
* [tekka007](https://github.com/tekka007) - *code refactoring and reverse engineering*
* [inselberg](https://github.com/inselberg) - *Reverse Engineering for the Displays*
