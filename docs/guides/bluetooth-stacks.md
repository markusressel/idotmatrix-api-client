# Home Assistant and other Bluetooth stacks

By default the client finds and connects to the display with [bleak](https://bleak.readthedocs.io/) on its own. In an
application that owns the Bluetooth stack, like Home Assistant with its scanner and its Bluetooth proxies, the client
has to use what that application found and how it connects. This guide shows the ways to hand that over, from a
scanned device to a connection of your own.

The Home Assistant integration [ha-idotmatrix](https://github.com/markusressel/ha-idotmatrix) is built this way, its
`device.py` is a complete example.

## Use a scanned device

A scanner, like the one of Home Assistant, finds devices as a `BLEDevice` of bleak, which also knows how to reach the
display (e.g. over a Bluetooth proxy). Give it to the client instead of a MAC address:

```python
from idotmatrix import IDotMatrixClient, ScreenSize

# ble_device is the BLEDevice that your scanner found
client = IDotMatrixClient(screen_size=ScreenSize.SIZE_64x64, ble_device=ble_device)
await client.connect()
```

The client then connects to that device and never searches. See [`ble_device`](../configuration/index.md#ble_device).

Scanners find a device again and again, and each time with a newer `BLEDevice`. Hand the newer one over with
`set_ble_device`:

```python
client.set_ble_device(ble_device)
```

A connection that is established stays as it is, the newer `BLEDevice` is used for the next connection.

## Connect with bleak-retry-connector

Home Assistant integrations connect with `establish_connection` of
[bleak-retry-connector](https://github.com/Bluetooth-Devices/bleak-retry-connector), which retries, and picks the
adapter or proxy that reaches the display best. `BleakTransport`, the class that talks to the display over bleak, takes
such a function as `connector`, and `transport_factory` tells the client to use it:

```python
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from idotmatrix import IDotMatrixClient, ScreenSize
from idotmatrix.transport import BleakTransport


async def connector(address_or_device, disconnected_callback):
    # address_or_device is the BLEDevice given as ble_device or to set_ble_device
    return await establish_connection(
        BleakClientWithServiceCache, address_or_device, address_or_device.address, disconnected_callback)


def transport_factory(address_or_device, on_disconnected):
    return BleakTransport(address_or_device, on_disconnected, connector=connector)


client = IDotMatrixClient(
    screen_size=ScreenSize.SIZE_64x64,
    ble_device=ble_device,  # the BLEDevice that your scanner found
    transport_factory=transport_factory,
    install_signal_handlers=False,
)
```

There are two callbacks for a lost connection, one on each level:

- `transport_factory` gets two arguments: `address_or_device`, what to connect to (the MAC address as a `str`, or the
  `BLEDevice`), and `on_disconnected`, a function without arguments that the transport calls when the connection was
  lost. It returns a transport. See [`transport_factory`](../configuration/index.md#transport_factory).
- `connector` gets the same `address_or_device` and `disconnected_callback`, a function that takes the `BleakClient`.
  `BleakTransport` made it, and it calls `on_disconnected`. It is what `establish_connection` expects as its
  `disconnected_callback`, so pass it on unchanged. The connector returns a connected `BleakClient`.
- `establish_connection` needs a `BLEDevice`, so the example needs `ble_device`: with only a `mac_address`, the
  connector gets a `str`.
- After `set_ble_device`, the next connection creates a new transport for the newer `BLEDevice`, so the connector
  gets it. ha-idotmatrix goes one step further: its connector ignores `address_or_device` and asks the scanner of
  Home Assistant for the newest `BLEDevice` at that moment (`bluetooth.async_ble_device_from_address`).

The client calls the factory when it is created (with `mac_address` or `ble_device`), when it connects to a target the
current transport was not made for, and after the heartbeat closed a dead connection. The factory must return at once:
connect in the transport's `connect`, not in the factory.

## Leave the signals to the application

```python
client = IDotMatrixClient(ble_device=ble_device, install_signal_handlers=False)
```

By default the client handles SIGINT (Ctrl+C) and SIGTERM itself, which gets in the way of an application that
handles them, like Home Assistant. Turn that off; what the handlers do is described at
[`install_signal_handlers`](../configuration/index.md#install_signal_handlers).

## Write a transport

To connect without bleak, or to test against a display that only exists in memory, write a transport: a class with the
methods of [`Transport`](../reference/api/connection.md#idotmatrix.transport.Transport), returned by
`transport_factory`.

!!! warning "A transport without `read_device_name` loses its connection"
    With the [heartbeat](#the-heartbeat) on, a transport whose `read_device_name` is missing or always fails closes the
    connection at every check, and reconnects if auto-reconnect is on.

| Member | What it has to do |
|---|---|
| `is_connected` (property) | Tell whether the link is up. |
| `async connect()` | Open the link. |
| `async disconnect()` | Close the link. |
| `async write(data, response)` | Write `data` to the write characteristic `0000fa02-0000-1000-8000-00805f9b34fb`, with or without response. |
| `async read()` | Read the read characteristic `0000fa03-0000-1000-8000-00805f9b34fb`. |
| `async read_device_name()` | Read the standard Device Name characteristic `00002a00-0000-1000-8000-00805f9b34fb`, see [The heartbeat](#the-heartbeat). |
| `async start_notify(callback)` | Call `callback` with the bytes of every notification of `0000fa03-...`. |
| `async max_write_without_response_size()` | Return the most bytes a single write without response may hold on this connection. |

Besides, the transport has to call the `on_disconnected` function it got from the factory when the link is lost.

- `write` works on the Bluetooth level, below the chunks of an upload
  ([Conversion and upload](../how-it-works.md#conversion-and-upload)): a chunk of 4096 bytes is split into several
  writes, a short command is one write. How large a write gets, with and without response, is described at
  [`max_ble_packet_size`](../configuration/index.md#max_ble_packet_size); `max_write_without_response_size()` is the
  number the client starts from.
- When `start_notify` raises, the client works without notifications: it logs a warning, does not wait for the
  display to acknowledge commands and uploads, and sends uploads without any flow control, which the display may not
  keep up with.
- The option `max_ble_packet_size` of the client replaces what `max_write_without_response_size()` returns, for a
  stack that reports a wrong size.

`Transport` is a `typing.Protocol`: the class does not need to inherit from it, and nothing checks the methods in
advance. A missing method fails when it is first used. `FakeTransport` in
[`tests/fake_transport.py`](https://github.com/markusressel/idotmatrix-api-client/blob/main/tests/fake_transport.py)
is a complete example that simulates a display in memory.

## The heartbeat

A connection can die without the Bluetooth stack noticing, e.g. when the display is switched off. With
[`set_heartbeat`](../configuration/index.md#set_heartbeat), the client checks the display when it has been silent for
the given time: it calls `read_device_name()` of the transport and waits up to 3 s for the answer. The chip of the
display answers that read itself, so the screen and its mode are left alone.

If the read fails or takes longer, the client closes the connection, tells the
[connection listeners](../configuration/index.md#add_connection_listener), drops the transport, creates a new one with
the factory, and connects again if [`set_auto_reconnect`](../configuration/index.md#set_auto_reconnect) is on.

!!! warning "The heartbeat has a bug"
    The answer to the read does not count as a sign of life: once the display was silent for the given time, the
    client reads its name again and again without a pause, until the display sends something else (see
    [`set_heartbeat`](../configuration/index.md#set_heartbeat)). A display that shows a picture or the clock sends
    nothing by itself, so an idle connection with the heartbeat on ends up in this loop.

The heartbeat is off by default. ha-idotmatrix turns it on while it keeps the connection open, so it has the bug too.

## Next steps

- Every option of the client and the connection: [Configuration](../configuration/index.md).
- The connection manager, the transports and their errors:
  [Connection and transport](../reference/api/connection.md).
- How the connection works: [The connection](../how-it-works.md#the-connection).
