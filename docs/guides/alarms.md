# Alarms

The display has alarms: at a set time it shows a picture and, if wanted, beeps. This is the only known way to make
the display beep, there is no command that just beeps.

!!! note "Untested by us"
    The alarms follow a report in issue
    [#51](https://github.com/markusressel/idotmatrix-api-client/issues/51): its author read them in the official app,
    compared the bytes with what the app sends, and made a 16x16 beep with them (summed up in the
    [protocol notes](../DEVICE-PROTOCOL.md#alarm-and-buzzer)). Nobody has tried `client.alarm` on a display of ours
    yet. What is known only from that report is marked "(issue #51)" below.

The examples assume a connected client. As for every connection, close the official app first: while it is connected
to the display, the library cannot connect (see [First steps](../getting-started/first-steps.md)).

```python
import asyncio

from idotmatrix import IDotMatrixClient


async def main():
    client = IDotMatrixClient()
    await client.connect()
    # the examples of this page go here


asyncio.run(main())
```

## Set an alarm

```python
await client.alarm.set_alarm(slot=0, hour=7, minute=30, file_path="alarm.gif", ring_duration=30)
```

This sets the time of the display to the current time, then sets alarm 0 to 7:30, once. When it goes off, the display
shows `alarm.gif` and beeps for 30 seconds.

`set_alarm` replaces what is on the screen: the display shows the picture of the alarm as a preview as soon as it has
received it, and again when the alarm goes off (issue #51).

The arguments:

- `slot`: which alarm to set, from 0 to 9. These are not the [slots](slots.md) for pictures: the alarms have their own
  ten places. Only alarm 0 is known to ring; alarm 9 was accepted by a 16x16, but never went off, and 1 to 8 were not
  tried (issue #51).
- `hour` (0 to 23) and `minute` (0 to 59): when the alarm goes off.
- `file_path`: the picture shown while the alarm rings, an animation or a still picture in any format Pillow reads.
  It is converted to an animation of the size of the screen, like in
  [Pictures and animations](pictures.md). `resize_mode` and `background_color` work as in the
  [conversion](../configuration/conversion.md#resize_mode), the other options of the conversion keep their defaults.
- `weekdays`: the days the alarm repeats on, see [Repeat on weekdays](#repeat-on-weekdays). Without them the alarm goes
  off once.
- `ring_duration`: how long the alarm rings, in seconds, from 1 to 65535. The default is 10. The official app offers
  10, 30, 60, 300 and 900. Only 10 s was seen in what the app sends, so whether values above 255 work is not known.
- `buzzer`: whether the display beeps. The default is `True`.
- `sync_time`: whether to set the time of the display first, see [The time of the display](#the-time-of-the-display).
  The default is `True`.
- `progress`: a function that is called with the number of chunks the display acknowledged and the number of chunks in total, see
  [the conversion options](../configuration/conversion.md#progress).

A value out of range raises a `ValueError` before anything is sent. `set_alarm` needs to know the screen size (see
[Screen size](../how-it-works.md#screen-size)), or it raises a `RuntimeError`. The picture is sent in chunks of 4096
bytes, like any upload (see [Conversion and upload](../how-it-works.md#conversion-and-upload)), and the display
confirms each one. If a confirmation does not come within 5 seconds, `set_alarm` raises an `UploadError` (from
`idotmatrix.connection_manager`). Only the confirmation that accepts a chunk is known, so a picture the display
rejects also ends in that error.

Only animations are sent as the picture of an alarm. The official app can also send raw pixels of a 16x16 or a text,
which the library does not support.

## Repeat on weekdays

```python
from idotmatrix.modules.alarm import Weekday

await client.alarm.set_alarm(
    slot=0, hour=7, minute=30, file_path="alarm.gif",
    weekdays=[Weekday.MONDAY, Weekday.WEDNESDAY, Weekday.FRIDAY],
)
```

`weekdays` takes `Weekday` members or their numbers, 0 for Monday to 6 for Sunday, as `datetime.weekday()` counts.
Another value raises a `ValueError`. Repeating alarms were not tried.

## The time of the display

An alarm goes off when the clock of the display reaches its time. The display loses its time when it loses power, so
it has to be set again after that (issue #51). A trick does not work either: setting the alarm first and then moving
the clock of the display to a made-up time just before it never made the alarm go off (issue #51). Set the real time,
then an alarm for a later minute.

`set_alarm` does this by default: it sets the time of the display to the local time of the computer
(`datetime.now()`) before it sends the alarm. With `sync_time=False` it does not, for example when the time was set
already with [`client.common.set_time`](clock-and-timers.md#set-the-time).

## Switch an alarm off

```python
await client.alarm.disable_alarm(
    slot=0, hour=7, minute=30,
    weekdays=[Weekday.MONDAY, Weekday.WEDNESDAY, Weekday.FRIDAY],
)
```

`disable_alarm` switches an alarm off. It sends the settings of the alarm with "off" and without a picture, as the
official app does according to issue #51. Whether the display needs all settings or only the slot is not known,
so pass the ones the alarm was set with. It takes the same `slot`, `hour`, `minute`, `weekdays`, `ring_duration` and
`buzzer` as `set_alarm`, with the same ranges. Nobody has tried it yet.

## After an alarm went off

For a while after an alarm went off, the display keeps showing its picture and ignores new animations: it confirms
them, but does not show them. On a 16x16 one sent about 1 minute later did not show, one about 3 minutes later did
(issue #51).

All methods are listed in the
[API reference](../reference/api/modules.md#idotmatrix.modules.alarm.AlarmModule).
