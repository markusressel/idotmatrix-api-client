# Clock and timers

The display has a clock, a countdown, a chronograph (a stopwatch) and a scoreboard built in. The client only tells the
display which of them to show and with which settings; the display draws the digits and counts by itself, so nothing
has to be sent while a timer runs.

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

## Show the clock

```python
from idotmatrix.modules.clock import ClockStyle

await client.clock.show(style=ClockStyle.Checkers, show_date=False, hour24=True, color="orange")
```

`client.clock.show` switches the display to its clock. The arguments:

- `style`: one of the eight styles of `ClockStyle`, or its number from 0 to 7. The default is
  `ClockStyle.RGBSwipeOutline` (0). Any other number raises a `ValueError`.
- `show_date`: whether the date is shown as well. The default is `True`.
- `hour24`: `True` (the default) for 24 hours, `False` for 12 hours.
- `color`: the color of the clock, in any of the formats of
  [Colors and effects](colors-and-effects.md#color-formats). The default is white.

| Number | `ClockStyle` |
|---|---|
| 0 | `RGBSwipeOutline` |
| 1 | `ChristmasTree` |
| 2 | `Checkers` |
| 3 | `Color` |
| 4 | `Hourglass` |
| 5 | `AlarmClock` |
| 6 | `Outlines` |
| 7 | `RGBCorners` |

The names come from
[python3-idotmatrix-library](https://github.com/derkalle4/python3-idotmatrix-library), the project this one was
forked from; this documentation does not describe how each style looks, so try them.
All eight styles work on the 24x48 (tried by its owner). The display draws the clock itself: the client sends the same
command for every screen size.

The clock shows the time the display has. According to a report in issue
[#51](https://github.com/markusressel/idotmatrix-api-client/issues/51) (see [Alarms](alarms.md)) it loses that time
when it loses power, so set the time after it was switched on, see [Set the time](#set-the-time).

### The time indicator

```python
await client.clock.set_time_indicator(enabled=True)
```

`set_time_indicator` sends a command that exists in the code of the official app, but is not used there. A comment
in the code of this library says that it did not seem to change anything on a display; nobody has checked that again.

## Set the time

```python
from datetime import datetime

await client.common.set_time(datetime.now())
```

`client.common.set_time` sets the date and time of the display to the second. It takes the date and time fields of the
`datetime` as they are, so give it the time the display should show: `datetime.now()` is the local time of the computer.
The display only knows the year without the century.

The client sets the time on other occasions too, because the display tells about itself only in its answer to this
command:

- `client.connect()` sets it to the current time when the client was created without a `screen_size`: it asks the
  display for its size (see [Screen size](../how-it-works.md#screen-size)).
- `client.detect_screen_size()` and `client.common.get_device_info()` set it to the current time, see
  [Screen settings](screen.md#device-info).
- `client.alarm.set_alarm()` sets it first, unless `sync_time=False` is given, see [Alarms](alarms.md).

## Countdown

```python
await client.countdown.start(minutes=5, seconds=30)
await asyncio.sleep(10)
await client.countdown.pause()
await asyncio.sleep(5)
await client.countdown.resume()
await asyncio.sleep(10)
await client.countdown.stop()
```

`start` shows the countdown and starts it. `minutes` and `seconds` each go from 0 to 59, `seconds` defaults to 0, so
the longest countdown is 59:59. Other values raise a `ValueError`.

The other methods take no arguments:

- `pause()` pauses the countdown.
- `resume()` continues a paused countdown. `restart()` does the same: despite its name, the official app sends this
  command when its start button is pressed after a pause.
- `stop()` switches the countdown off. What the display shows after that was not recorded.

The client remembers the time of the last `start` (5:30 in the example) and sends it with `pause()` and `resume()`,
as the official app does. `stop()` makes it forget the time. Without a `start` before, `pause()` and `resume()` send
0 minutes and 0 seconds.

The countdown works on the 24x48 (tried by its owner), and the 64x64 accepts its commands.

## Chronograph

```python
await client.chronograph.start_from_zero()
await asyncio.sleep(10)
await client.chronograph.pause()
await asyncio.sleep(5)
await client.chronograph.resume()
await asyncio.sleep(5)
await client.chronograph.reset()
```

The chronograph counts up from zero:

- `start_from_zero()` shows the chronograph and starts it from zero, also when it was running.
- `pause()` pauses it.
- `resume()` lets it run on after a pause.
- `reset()` sets it back to zero and shows it. Whether it then stands at zero or runs on was not recorded.

The 64x64 accepts these commands. The chronograph was not tried on the 24x48.

## Scoreboard

```python
await client.scoreboard.show(count1=3, count2=1)
print(client.scoreboard.max_count)
```

`client.scoreboard.show` shows two counters side by side, like the score of a game. The display draws the numbers. The
client does not count: send both numbers again whenever one changes.

Each counter goes from 0 to `client.scoreboard.max_count`. Values outside of that are clamped, so a negative number
shows 0. No error is raised.

| Screen size | `max_count` |
|---|---|
| 24x48 | 99 |
| 16x16, 32x32, 64x64 | 999 |
| not known yet | 999 |

The 24x48 shows wrong numbers above 99 (345 was tried by its owner), which is why the client clamps to 99 there. The
limit of 999 for the other sizes comes from the project this one was forked from and was not tried on a display. As long as the
client does not know the screen size, the limit is 999; it changes as soon as the size is known, see
[Screen size](../how-it-works.md#screen-size).

## Leave a timer

The clock, the countdown, the chronograph and the scoreboard stay on the screen until something else is shown (see
[What the display shows](../how-it-works.md#what-the-display-shows)). Show a picture, a color or another of these modes
to leave them. Every method of this page is also listed in the
[API reference](../reference/api/modules.md#idotmatrix.modules.clock.ClockModule).
