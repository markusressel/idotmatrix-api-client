# Connection and transport

The client creates a connection manager, which sends the commands, waits for the acknowledgements of the display,
and reconnects. Most programs only need the methods of the [client](client.md) that wrap it. The transport is the link
to one display: replace it to connect through another Bluetooth stack, see
[Home Assistant and other Bluetooth stacks](../../guides/bluetooth-stacks.md).

::: idotmatrix.connection_manager.ConnectionListener

::: idotmatrix.connection_manager.ConnectionManager

::: idotmatrix.connection_manager.UploadError

::: idotmatrix.connection_manager.CommandRejectedError

::: idotmatrix.connection_manager.DeviceNotFoundError

::: idotmatrix.transport.Transport

::: idotmatrix.transport.BleakTransport
