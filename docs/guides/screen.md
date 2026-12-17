# Screen settings

This page covers the settings of the screen itself: brightness, on and off, rotation, eco mode, and what the display
tells about itself. It also covers the calls that reset the display or delete what it stores.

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

## Brightness

```python
await client.set_brightness(50)
```

`client.set_brightness` sets the brightness in percent, from 5 to 100. Other values raise a `ValueError` before
anything is sent. It is the same as `client.common.set_brightness(brightness_percent=50)`.

The display confirms each brightness command. Sent as raw bytes, past the check of the client, 0 and 200 were
rejected by a 64x64. The client waits for that answer and raises a `CommandRejectedError` (from
`idotmatrix.connection_manager`) if the display rejects a command.

## On and off

```python
await client.turn_off()
await asyncio.sleep(5)
await client.turn_on()
```

`client.turn_off()` switches the screen off, `client.turn_on()` switches it on again. The connection stays open while
the screen is off. `client.common.set_screen_state(is_on=False)` does the same with an argument.

## Rotate the screen

```python
await client.common.set_screen_flipped(flip=True)   # upside down
await client.common.set_screen_flipped(flip=False)  # normal again
```

`set_screen_flipped` rotates everything the display shows by 180 degrees, for a display that stands on its head. Its
argument `flip` defaults to `True`.

## Freeze the screen

```python
await client.common.freeze_screen()
```

`freeze_screen` has no argument. On a 64x64 the display answered the first call with the status 0 and the second
with 1, so each call probably switches between frozen and not frozen (a guess of the
[protocol notes](../DEVICE-PROTOCOL.md#for-other-commands-verified-on-the-64x64)). The client does not return that
answer, so there is no way to ask which state the display is in: count your calls. What a frozen screen does with an
animation or a running timer is not described yet.

## Eco mode

```python
await client.eco.set_mode(
    enabled=True,
    start_hour=22, start_minute=0,
    end_hour=6, end_minute=30,
    eco_brightness=10,
)
```

The eco mode lowers the brightness between two times of the day, for example at night. The command only carries the
times, so the display has to switch by its own clock: set the time after it was switched on (see
[Set the time](clock-and-timers.md#set-the-time)).

The arguments and their defaults:

- `enabled`: `True` (the default) switches the eco mode on, `False` off.
- `start_hour` and `start_minute`: when it begins, 22:00 by default. Hours go from 0 to 23, minutes from 0 to 59.
- `end_hour` and `end_minute`: when it ends, 6:00 by default.
- `eco_brightness`: the brightness during that time, 10 by default. The client accepts 0 to 255.

Other values raise a `ValueError`. The eco mode was not tried on a display for this documentation: whether
`eco_brightness` is a percentage like `set_brightness` (the range of the client allows more than 100), and whether 0
switches the eco mode off, as the description of `set_mode` in the code says, is not known.

## Device info

```python
from datetime import datetime

info = await client.common.get_device_info()                     # sets the current time
info = await client.common.get_device_info(time=datetime.now())  # or the time you give
if info is not None:
    print(info.firmware_version, info.screen_size, info.password_protected)
```

`get_device_info` asks the display about itself and returns a `DeviceInfo`, or `None` if the display did not answer
within a second:

- `firmware_version`: the version of the firmware as text, for example `"5.09"`.
- `screen_type`: the number the display uses for its screen, for example 4 for a 64x64.
- `screen_size`: the matching `ScreenSize`, or `None` for a screen type the library does not support.
- `password_protected`: whether the display is protected by a password (see [Password](#password)).
- `switch_status`: a number whose meaning is not known. It does not follow whether the screen is on.

The display only tells this as the answer to the command that sets its time, so `get_device_info` sets the time of the
display as well, to the current time or to the `datetime` given as `time`. `client.detect_screen_size()` uses it to find
out the screen size, see [Screen size](../how-it-works.md#screen-size).

## Reset the display

!!! warning "Resets the display to its defaults"
    `reset()` puts the display back to its defaults. Which settings that includes, and whether the items in the slots
    survive it, is not known yet. If they do not, `client.materials` still believes they are stored: pass
    `verify=True` to the next `store` after a reset.

```python
await client.reset()
```

`client.reset()` (the same as `client.common.reset()`) sends the reset command. On a 64x64 the display went back to its
defaults and played its start animation again. The description of `reset` in the code says that it can fix problems
that appear after a long time.

## Delete the slots

!!! warning "Deletes all slots"
    `delete_device_data()` and `clear_storage()` delete the pictures and animations in all 12 slots of the display.
    They cannot be restored, only uploaded again.

```python
await client.system.delete_device_data()
await client.gif.clear_storage()
```

Despite its name and its description in the code, `client.system.delete_device_data()` does not reset any setting: it
sends the command that deletes slots 0 to 11. `client.gif.clear_storage()` sends the same command, and so does
`client.materials.clear()` without arguments.

Prefer `client.materials.clear()`. The other two do not tell `client.materials`, which still believes the deleted
items are stored: a following `store` of the same files skips them and leaves those slots empty. After them, pass
`verify=True` to the next `store`. See [Slots](slots.md).

## Password

!!! warning "Can lock you out of the display"
    `set_password` is meant to protect the display with a password. The library has no command to unlock a protected
    display, and nobody has tried what the display does afterwards. Do not call it unless you are prepared to lose
    access to the display.

```python
await client.common.set_password(123456)
```

`set_password` takes the password as a number of 6 digits, from 0 to 999999. The client does not check the range. What
happens on the display afterwards was not tried:

- According to the official app, it asks for the password when the display reports `password_protected`, and sends
  the password to unlock it. The library does not do that.
- According to the description of `set_password` in the code, resetting the display removes the password. That was not tried either, and
  [`reset()`](#reset-the-display) may not be the reset it means.

## Commands that are not understood

Three methods send commands whose effect nobody knows yet. They exist because they were found in the official app or
in [python3-idotmatrix-library](https://github.com/derkalle4/python3-idotmatrix-library), the project this one was
forked from:

- `client.common.set_speed(speed)`: the display does not answer it, and the official app does not use it.
- `client.common.set_joint(mode)`: the display does not answer it either.
- `client.system.get_device_location()`: the official app encrypts this request in a way that is not known, so what
  the method sends cannot work.

They are listed in the [API reference](../reference/api/modules.md#idotmatrix.modules.common.CommonModule) with the
other methods of `CommonModule` and `SystemModule`.
