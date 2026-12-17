# API

The pages of this section are made from the docstrings of the code, so they show the version of the library this
documentation belongs to. Everything starts at the client: it connects to the display, and each feature of the display
is a module of it, an attribute like `client.clock` or `client.gif`.

```python
from idotmatrix import IDotMatrixClient, ScreenSize

client = IDotMatrixClient(screen_size=ScreenSize.SIZE_64x64)
await client.connect()
await client.clock.show()
```

- [Client](client.md): `IDotMatrixClient` and `ScreenSize`, the two names `idotmatrix` exports.
- [Modules](modules.md): the features of the display, one class per module of the client, with their enums.
- [Conversion and utilities](util.md): what a file becomes before it is sent, without a display, the text overlay,
  colors and the cloud gallery.
- [Connection and transport](connection.md): the connection manager, its listeners and errors, and the transport that
  talks to the display, for other Bluetooth stacks.
- [Digital picture frame](picture-frame.md): a slideshow of files and folders, built on the client.

Every method that talks to the display is a coroutine, so it needs `await`, inside an `async def` function (see
[First steps](../../getting-started/first-steps.md)). Colors are accepted in several forms, see
[`parse_color_rgb`](util.md#idotmatrix.util.color_utils.parse_color_rgb).
