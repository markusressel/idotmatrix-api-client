# Install

You need Python 3.12, 3.13 or 3.14, a computer with Bluetooth Low Energy, and a display that works with the official
iDotMatrix app.

## The library

```sh
pip install idotmatrix-api-client
```

This installs the library and what it needs:

- [bleak](https://github.com/hbldh/bleak) talks to the display over Bluetooth.
- [Pillow](https://python-pillow.github.io/) converts pictures and animations and draws text.
- [cryptography](https://cryptography.io/) encrypts the requests to the cloud gallery of the official app.
- [watchdog](https://github.com/gorakhargosh/watchdog) watches folders for the digital picture frame.

Check that it works:

```sh
python -c "from idotmatrix import IDotMatrixClient; print('ok')"
```

## The terminal UI

The terminal UI is an extra, so that the library alone does not pull in its dependencies:

```sh
pip install 'idotmatrix-api-client[tui]'
```

The `tui` extra adds [textual](https://textual.textualize.io/), which draws the terminal UI, and
[textual-image](https://github.com/lnqs/textual-image), which draws the preview with real pixels in terminals that
support the Kitty graphics protocol or Sixel. The command `idotmatrix-tui` is installed with the library, also
without the extra:

```sh
idotmatrix-tui --help
```

Without the extra, `--help` works, but starting the terminal UI only prints what to install and exits with status 1.

The library never imports textual, so a program that only uses the client works without the extra. To start with the
terminal UI, see [First steps with the terminal UI](terminal-ui.md).

## Bluetooth

The library uses bleak, which talks to the Bluetooth stack of the operating system:

- Linux: BlueZ, over D-Bus. The Bluetooth service (`bluetoothd`) has to run and the adapter has to be powered on.
- macOS: Core Bluetooth.
- Windows: the Bluetooth API of Windows (WinRT). The project has not been tried on Windows.

The display needs no pairing. It is found by its name, which starts with `IDM-`.

!!! note "The digital picture frame needs Linux"
    watchdog itself works on Linux, macOS and Windows. But `idotmatrix.apps.digital_picture_frame` imports the
    watcher of watchdog for Linux (inotify) when it is loaded, which raises an error on macOS and Windows, so the
    module cannot be imported there. This is a bug. The client and the terminal UI do not need the module.

To control the display through another Bluetooth stack, like the one of Home Assistant with its Bluetooth proxies, see
[Home Assistant and other Bluetooth stacks](../guides/bluetooth-stacks.md).

## From a checkout

To use the newest code, or to work on it, install from a clone of the repository:

```sh
git clone https://github.com/markusressel/idotmatrix-api-client.git
cd idotmatrix-api-client/
pip install -e '.[tui]'
```

`-e` installs it editable: changes to the code take effect without installing again. Leave out `[tui]` for the
library alone. To run the tests and work on the code, see [Development](../development/index.md).
