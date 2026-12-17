# Configuration

The client takes its options when it is created, and three methods (see [Methods](#methods)) change how the
connection behaves while it runs. `set_ble_device` and `detect_screen_size` are described with the arguments they
belong to.

```python
from idotmatrix import IDotMatrixClient, ScreenSize
from idotmatrix.connection_manager import ConnectionListener


async def on_connected():
    print("connected")


async def on_disconnected():
    print("connection lost")


client = IDotMatrixClient(
    screen_size=ScreenSize.SIZE_64x64,
    mac_address="AA:BB:CC:DD:EE:FF",
    install_signal_handlers=False,
)
client.set_auto_reconnect(True)  # reconnect when the connection is lost
client.set_heartbeat(60)         # check a display that was silent for 60 s
client.add_connection_listener(ConnectionListener(on_connected=on_connected, on_disconnected=on_disconnected))
await client.connect()
```

The examples on this page run inside an `async def` function, like the script of
[First steps](../getting-started/first-steps.md); the client is created there too. Every option is optional. Without
any, the client connects to the first display it finds and asks it for its screen size. The options of converting
pictures and animations are on [Conversion](conversion.md), those of the terminal UI on [Terminal UI](terminal-ui.md).

## Arguments of IDotMatrixClient

### screen_size

The size of the screen, a `ScreenSize`: `SIZE_16x16`, `SIZE_32x32`, `SIZE_64x64` or `SIZE_24x48` (48 pixels wide, 24
high).

Default: `None`, `connect` asks the display.

```python
client = IDotMatrixClient(screen_size=ScreenSize.SIZE_32x32)
```

When it is `None`, `connect` asks the display for it after connecting (`detect_screen_size`), which also sets the clock
of the display to the time of the computer. A display that does not answer, or reports a screen type the library does
not support, makes `connect` raise a `RuntimeError`, while the connection stays open. Only `connect` asks: a command
that connects by itself does not. You can call `await client.detect_screen_size()` yourself, or set
`client.screen_size` later.

The client does not check a size you give against the display. A wrong size makes pictures too small or cut off. What
needs the size is in [Screen size](../how-it-works.md#screen-size).

### mac_address

The Bluetooth address of the display, like `"AA:BB:CC:DD:EE:FF"`. On macOS, bleak uses an identifier of the form
`12345678-1234-...` instead.

Default: `None`, the client searches.

```python
client = IDotMatrixClient(mac_address="AA:BB:CC:DD:EE:FF")
```

Without an address, `connect` searches for about 5 seconds for displays whose advertised name starts with `IDM-` and
connects to the first one it finds (not the nearest one). It raises a `DeviceNotFoundError` (a `RuntimeError`, from
`idotmatrix.connection_manager`) if there is none. A command
that finds no connection searches the same way. How to find the address is in
[First steps](../getting-started/first-steps.md#connect).

!!! note
    Without an address, every call of `connect` currently searches again, also when the client is connected already.
    If the search finds the same display, nothing else happens. If it finds another display first, the client
    connects to that one, and the first connection stays open, unused. This is a bug. The client keeps the address
    that the search found for its commands and reconnects, but `client.mac_address` stays `None`. Give the address
    in a program that calls `connect` more than once.

### ble_device

The display as a `BLEDevice` of bleak, as a scanner found it, instead of an address. Home Assistant hands out
`BLEDevice`s like that, which know how to reach the display, e.g. through a Bluetooth proxy.

Default: `None`.

```python
from bleak import BleakScanner

device = await BleakScanner.find_device_by_name("IDM-1A2B3C")
client = IDotMatrixClient(ble_device=device)
```

It wins over `mac_address`: the client takes the address of the `BLEDevice`. `connect` then connects to that device
and never searches. When the scanner finds the display again, hand the newer `BLEDevice` to
`client.set_ble_device(device)`: a connection that is open is not interrupted, the new one is used for the next
connection. See [Home Assistant and other Bluetooth stacks](../guides/bluetooth-stacks.md).

### max_ble_packet_size

The largest number of bytes the client writes at once without response, which also limits the pieces of an upload.
Over Bluetooth, a write "with response" is confirmed by the display before the next one, a write "without response"
is not.

Default: `None`, the size is detected on every connect.

```python
client = IDotMatrixClient(max_ble_packet_size=100)
```

When the computer and the display connect, they agree on the largest packet they exchange, the MTU. By default the
client asks bleak how many bytes fit into one write without response on that connection. If bleak reports 20 bytes or
less (its value before the two agreed), the client takes the MTU minus 3 bytes (the header of the packet) if bleak
knows an MTU above 23, and else 514 bytes. `max_ble_packet_size` replaces this detected size. It has to be at least
1; 0 or a negative number raises a `ValueError` when the client is created.

Where the size is used:

- Commands written without response, e.g. a text: they are split into pieces of the detected size, or of
  `max_ble_packet_size`.
- Commands written with response, e.g. the brightness: they are split into pieces of 512 bytes, whatever the value.
- Uploads of pictures and animations: the library cuts each chunk of 4096 bytes into pieces of 509 bytes, like the
  official app, and writes each piece with response. A piece larger than the detected size or `max_ble_packet_size`
  is split further, so only a value below 509 changes uploads. If the client cannot subscribe to the notifications of
  the display (which carry the acknowledgements), the pieces are written without response, except the last one of
  each chunk.

Some Bluetooth stacks report a size that is too large and cut off longer writes without an error: then commands and
uploads arrive garbled. Set a smaller size for those, e.g. `100`. The value is not checked; `0` means "detect".

### transport_factory

A function that creates the transport, the object that talks to the display: connect, write, read and receive
notifications. By default the client uses `BleakTransport`, which talks to the display with bleak.

Default: `None`, `BleakTransport`.

```python
from idotmatrix.transport import BleakTransport


def transport_factory(address_or_device, on_disconnected):
    print(f"new transport for {address_or_device}")
    return BleakTransport(address_or_device, on_disconnected)


client = IDotMatrixClient(mac_address="AA:BB:CC:DD:EE:FF", transport_factory=transport_factory)
```

The function gets the address (or the `BLEDevice`, see [`ble_device`](#ble_device)) and `on_disconnected`, a function
without arguments that the transport has to call when the connection is lost. It returns an object with the methods
of [`Transport`](../reference/api/connection.md#idotmatrix.transport.Transport). The client creates a new transport
when the address or the device changes, and after the [heartbeat](#set_heartbeat) closed a dead connection.

The example only logs and keeps the default. To connect with `establish_connection` of bleak-retry-connector, as Home
Assistant integrations do, or to write a transport of your own (e.g. a fake display for tests), see
[Home Assistant and other Bluetooth stacks](../guides/bluetooth-stacks.md#connect-with-bleak-retry-connector).

### install_signal_handlers

Whether the client handles ++ctrl+c++ (`SIGINT`) and `SIGTERM` itself, by closing the connection.

Default: `True`.

```python
client = IDotMatrixClient(install_signal_handlers=False)
```

!!! warning "With the default, Ctrl+C may not stop your program"
    Where the handlers are added (see below), they replace the handlers of asyncio and of your application for these
    signals, and they do not stop the program: ++ctrl+c++ only closes the connection, or does nothing at all. This is
    a bug. In your own programs, pass `False` and close the connection in a `finally` block, as in
    [First steps](../getting-started/first-steps.md#ctrlc). Pass `False` also in applications that handle the
    signals themselves, like Home Assistant.

What the handlers do depends on where the client is created:

- Inside a running event loop (in `async def main()`): the handlers are added to that loop. ++ctrl+c++ and `SIGTERM`
  call `disconnect`, and the program goes on; the next command connects again.
- Before an event loop runs, with Python 3.12 or 3.13: the handlers are added to an event loop that asyncio creates
  for it (with a `DeprecationWarning`), not to the one `asyncio.run` starts later. ++ctrl+c++ and `SIGTERM` then do
  nothing at all.
- Before an event loop runs with Python 3.14, and always on Windows: no handlers are added, the signals work as
  usual.

Each client adds its handlers again, so with several clients only the last one closes its connection.

With `False`, ++ctrl+c++ cancels `main` as usual in asyncio. An upload that is running then finishes the chunk of 4096
bytes it is sending (see [Conversion and upload](../how-it-works.md#conversion-and-upload)), so that the display is
not left waiting for the rest of it, and the `finally` block closes the connection.

## Methods

### set_auto_reconnect

Whether the client connects again when the connection is lost.

Default: off.

```python
client.set_auto_reconnect(True)
```

When the connection is lost (the Bluetooth stack reports it, or the [heartbeat](#set_heartbeat) finds the display
silent), the client waits 5 seconds and connects again. If that fails, it waits 10, 20, 40 and then 60 seconds
between the attempts, and tries until it is connected or auto reconnect is turned off. Failed attempts are logged as
errors. The [connection listeners](#add_connection_listener) are told about the loss and about the new connection.

`disconnect` pauses it: a connection you closed yourself is not restored, and a running reconnect is cancelled. If
auto reconnect was turned on with `set_auto_reconnect(True)`, the next `connect`, or a command that connects, makes it
work again; otherwise it stays off.

The client reconnects to the same display. Without an address, the first connection searches, and the reconnect uses
the address that search found (see the note of [`mac_address`](#mac_address)).

### set_heartbeat

How long the display may be silent before the client checks whether it is still there, in seconds, or `None` to
turn the check off.

Default: `None`, off.

```python
client.set_heartbeat(60)
```

Some Bluetooth stacks notice late, or never, that a display was switched off or went out of range. The heartbeat
finds such a dead connection. While the client is connected and has received nothing from the display for the given
time, it reads the name of the display, which the Bluetooth chip of the display answers without disturbing what is on
the screen. If the read fails or gets no answer within 3 seconds, the client closes the connection, tells the
[connection listeners](#add_connection_listener), and reconnects if [auto reconnect](#set_auto_reconnect) is on.

Anything the display sends counts as a sign of life, like the acknowledgement of a command or of an upload, so a
display that answers commands regularly is not checked. A value of 0 or less raises a `ValueError`. You can call it
before or after `connect`; the check runs only while the client is connected.

The answer to the read counts as a sign of life too: a display that stays silent is read once per interval.

### add_connection_listener

Adds a `ConnectionListener` with two functions: one that is called when the client has connected, one when the
connection ended.

```python
from idotmatrix.connection_manager import ConnectionListener


async def on_connected():
    await client.clock.show()


async def on_disconnected():
    print("connection lost")


client.add_connection_listener(ConnectionListener(on_connected=on_connected, on_disconnected=on_disconnected))
```

Both functions take no arguments. Pass `None` for one you don't need:
`ConnectionListener(on_connected=on_connected, on_disconnected=None)`. An `async` function runs as a task of its own,
so the client does not wait for it, and an error in it does not reach your code. A plain function (without `async`)
is called right away and must return quickly; an error it raises is logged.

- `on_connected` is called after every new connection: the first `connect`, a command that connected by itself, and
  each reconnect. Not when `connect` finds the client connected already.
- `on_disconnected` is called when the connection is lost or the [heartbeat](#set_heartbeat) closed it. It can also
  be called after your own `disconnect`, when the Bluetooth stack reports the closed connection (BlueZ does).

You can add several listeners. There is no method to remove one.
