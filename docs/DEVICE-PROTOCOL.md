# iDotMatrix device protocol

Everything we know about how the iDotMatrix BLE displays work. This document is the place for findings, so that they
are not lost in commit messages or chat logs. **Update it whenever you learn something new or find that something here
is wrong**, and say how sure you are (see the legend).

## Legend and sources

| Mark | Meaning |
|---|---|
| **verified** | Tried on a real device, with the result described |
| **app** | Read in the decompiled official Android app (`com.tech.idotmatrix`), not tried on a device |
| **claim** | Said by a third party (see "Third-party sources"), not checked by us |
| **guess** | Our interpretation of an observation |

Devices used so far: a 64x64 panel on Linux/BlueZ (verified), a 32x32 panel on macOS Catalina (issue #11, reported by
its owner), a 16x16 panel driven by an ESP32 (issue #51, alarm and buzzer, reported by its owner), a 24x48 panel (48
pixels wide, 24 high; device info, GIFs and the built-in modes, reported by its owner in #56 and in
EarMaster/home-assistant-idotmatrix#6).

## Bluetooth basics

- Devices advertise as `IDM-<6 hex characters>`, no pairing is needed. (**verified**)
- Service `000000fa-0000-1000-8000-00805f9b34fb` is used for everything we do:
  - `fa02` accepts commands, as write or write-without-response.
  - `fa03` only supports notifications. Reading it always fails with `READ_NOT_PERMITTED`; the library used to read it
    after every write for that reason, which only produced errors. (**verified**)
- Service `0000ae00-...` (`ae01` write-without-response, `ae02` notify) is the firmware update (OTA) channel of the
  Jieli Bluetooth chip, encrypted. (**claim**, plausible because the app references the Jieli OTA SDK)
- The size of a write-without-response depends on the negotiated MTU: 514 bytes on the 64x64 under BlueZ (20 before the
  MTU exchange completed), 101 on macOS Catalina (MTU 104). Writes above the limit are silently truncated by the OS.
  `ConnectionManager` detects the limit on every connect and splits the writes accordingly. (**verified**)
- The ATT MTU is not part of the protocol: the device reassembles the byte stream, so the size of the BLE writes can
  be chosen freely. (**verified**)

## Commands

A command is a byte string `[length, 0, command, subcommand, ...arguments]`. The implemented ones are in
`idotmatrix/modules/`, each module documents the source of its bytes. Writes are always sent to `fa02`.

Known quirks:

- `reset()` writes `04 00 03 80` (checked against the code and `test_reset`). The display goes back to its defaults and
  replays the boot animation. (**verified**) Until commit 604326f it also wrote `05 00 04 80 50`, which is the
  brightness command with 80 %. Besides the boot beep, the device only beeps when an alarm with the buzzer flag goes off, see
  [Alarm and buzzer](#alarm-and-buzzer). There is no command that just beeps. (**claim**, issue #51)
- Brightness below 5 % is not accepted. (**claim**)
- The device does not resize anything it is sent. Data for a larger screen is cropped to the top-left corner, so
  the host has to scale to the exact screen size. (**verified**) The 24x48 does the same with a GIF of another size: a
  32x32 GIF was drawn 1:1 from the top-left corner, its bottom 8 rows cut off (**verified** by its owner), so GIFs for it
  are converted to 48x24 frames. Raw RGB (static and DIY images) is read row by row with 48 pixels in a row, like on
  the square screens (**verified** by its owner with a 48x24 test picture). A 48x24 PNG fills the screen as well (**verified** by its owner). Once a static picture blanked the
  24x48 and made it restart, which did not happen again (**claim**).
- The 24x48 only runs in landscape: it comes with a stand for that, and the firmware draws 48 wide and 24 high. All
  built-in clock styles, the countdown and all seven effects work on it (**verified** by its owner). The chronograph,
  fullscreen color, alarm and drawing were not tried on it.
- Drawing, `<length(2)> 05 01 00 <r> <g> <b> <x> <y> ...`: one command holds at most 255 pixels
  (`MAX_PIXEL_LIST_LENGTH`, "trial and error" in the original library: **claim**). `GraffitiModule.set_pixels` splits a
  longer list into several commands of at most 255 pixels, sent one after another, as the pixel editor of the terminal
  UI did by itself before. A list of more than 255 pixels in one call of `set_pixels` was not tried on a display.
- Countdown, `07 00 08 80 <mode> <minutes> <seconds>`: the official app (`CountDownActivity.onViewClicked`) sends mode 1
  with the set minutes and seconds to start, mode 2 with the same minutes and seconds to pause, and mode 3 with them
  when its start button is pressed after a pause (resume). Its reset button sends mode 0 with 0, 0 and clears the set
  time. (**app**) `CountdownModule` does the same since it remembers the time of the last `start`; before, it sent
  0, 0 with pause and resume. Whether the display needs the time with pause and resume, or ignores it, was not tried
  on a display.

## Acknowledgements on `fa03`

### During uploads (**verified** on the 64x64)

Each 4096 byte chunk of an image or GIF upload is answered with a notification `05 00 <type> 00 <status>`:

| Type | Upload | `status` |
|---|---|---|
| `00` | DIY image | `02` = send the next chunk, `01` (or `00`) = finished |
| `01` | GIF | `01` = send the next chunk, `03` = finished, `00` = rejected (see below) |
| `02` | static image | like GIF (**app**) |

An alarm (command `00 80`) is answered with `05 00 00 80 03` for every part (**claim**, issue #51), so `03` means
"send the next part" there. Other statuses are not known: the library ignores them, so a rejected alarm ends in an
`UploadError` after the timeout of 5 s.

Rules:

- The next chunk must not be sent before the acknowledgement of the previous one. The official app does the same
  (it also paces the BLE writes 20 ms apart and gives up after 5 s without an answer, counted from the first write of
  the chunk; any notification stops that timer). If chunks are sent too early,
  the device answers `status 00`, drops data, and the animation stutters, loses frames or never changes. In the app,
  `02` for a GIF means "not enough space" (**app**). `00` is the "not ready" answer we saw in practice.
- The last chunk is answered with "finished". If the device already has the exact same data (probably compared by the
  CRC), it answers "finished" to the first chunk and skips the rest. Uploading the same GIF twice therefore takes well
  under a second. (**verified**)
- The app writes the 509 byte BLE packets of a chunk 20 ms apart, and with response (Android's default write type;
  nothing in the app sets write-without-response). We used to write all but the last packet of a chunk back-to-back
  without response. Pacing them 20 ms apart (0.2.2) did not help behind an ESPHome Bluetooth proxy: in a debug log the
  device acknowledged chunk 1 of a GIF only 3.4 s after the last write (normally milliseconds), never acknowledged
  chunk 2 and rebooted. The same file went through without problems from a PC with BlueZ (132 image and 40 GIF
  uploads). A proxy takes write-without-response packets without real flow control, so packets get lost and the
  firmware chokes on the gap (**guess**, based on one log). Uploads now write every packet with response like the app,
  which the device answers one by one, and do not need the pause anymore. Writes without response (only when
  `response=False` is asked for) are still paced.
- Implemented in `ConnectionManager.send_packets(wait_for_ack=True)` and `util/upload_ack.py`. A device that does
  not answer leads to an `UploadError` after 5 s.
- The device drops a chunk silently when the BLE packets of the chunk arrive too slowly: with a gap of more than about
  1 s between two packets it never acknowledges the chunk. Found in the debug log of Home Assistant (ha-idotmatrix
  behind ESPHome Bluetooth proxies, a 64x64, 2026-12-07 to 2026-12-10, 9,319 chunks of 3 to 15 chunk uploads, the
  time between two writes measured on the host): with a longest gap below 0.8 s no chunk was lost (5,633), with 0.8 to
  1.0 s 2 of 568, with 1.0 to 1.2 s 38 of 64, with 1.2 to 1.4 s 73 of 77, and above that all 34. Of 158 uploads that
  ran into the timeout, 156 never got an acknowledgement, not even late, so a longer timeout does not help. The
  next upload (a minute later) went through again. (**guess**: the threshold is from the host's timestamps, not
  measured on the device)
- Stopping an upload: there is no command for it. The app only stops sending (after an acknowledgement, after its
  timeout of 5 s, or when the connection drops), so it always stops between two chunks. (**app**) A stop between two
  chunks leaves nothing behind: the first chunk of the next upload (byte 4 of the header `00`) starts anew and is
  acknowledged normally. A stop in the middle of a chunk does not: the device waits for the rest of that chunk (it
  reads a chunk by the length in its header) and takes the next upload for it, which is never acknowledged and does
  not show. A try 15 s later worked again. Seen on 2026-12-10 on the 64x64: a 236 KB GIF stopped after 3 BLE packets
  of chunk 4, then a 1-chunk GIF was not acknowledged within 5 s and did not show; the device showed moving horizontal
  rainbow lines instead, and the next GIF 15 s later played. (**verified**) A cancelled upload therefore finishes the
  chunk it is sending and waits for its acknowledgement before it stops (`ConnectionManager._send_whole_packet`).
  With that, the same test went through: the cancel took 0.37 s, the next GIF was acknowledged at once. (**verified**)
  Whether the device gives up on the broken chunk after a fixed time, or whether the bytes of the failed upload
  completed it, is not known. (**guess**: either)
- How fast the packets go depends on the connection: written with response through an ESPHome proxy, a packet took
  0.10 s on some connections and 0.31 s (90th percentile 0.62 s, outliers above 1 s) on others, the same from the start
  of a connection to its end. All 165 upload timeouts in that log happened on slow connections. Which proxy the slow
  connections went through was not logged (Home Assistant picks one on every connect). (**verified** in that log)

### For other commands (**verified** on the 64x64)

Most commands are answered within a few milliseconds with `05 00 <command> <subcommand> <status>`, where the status
is `01` if the command was accepted and `00` if the device rejected its arguments. The device accepts a command whose
arguments are out of range silently, the acknowledgement is the only way to notice. A rejected brightness
command still turns the screen on if it was off (**verified** on a 64x64, see Heartbeat).

| Command | Sent | Acknowledgement |
|---|---|---|
| brightness 50 | `05 00 04 80 32` | `05 00 04 80 01` |
| brightness 200 or 0 (invalid) | `05 00 04 80 c8` | `05 00 04 80 00` |
| flip | `05 00 06 80 00` | `05 00 06 80 01` |
| clock | `08 00 06 01 ...` | `05 00 06 01 01` |
| clock with style 99 (invalid) | `08 00 06 01 63 ...` | `05 00 06 01 00` |
| fullscreen color | `07 00 02 02 ...` | `05 00 02 02 01` |
| effect | `... 03 02 ...` | `05 00 03 02 01` |
| countdown | `07 00 08 80 ...` | `05 00 08 80 01` |
| chronograph | `05 00 09 80 ...` | `05 00 09 80 01` |
| scoreboard | `08 00 0a 80 ...` (two counters, 2 bytes each, little endian) | `05 00 0a 80 01` |
| microphone mode | `06 00 0b 80 ...` | `05 00 0b 80 01` |
| screen on | `05 00 07 01 01` | `05 00 07 01 01` |
| freeze (it toggles) | `04 00 03 00` | `05 00 03 00 00`, then `05 00 03 00 01` for the second call (**guess**: the new state) |
| text | upload | `05 00 03 00 03` (the upload acknowledgement, type 3 finished) |
| set time | `0b 00 01 80 ...` | `09 00 01 80 05 09 01 04 00`, the device info, see below |
| countdown off after the countdown has ended | `07 00 08 80 00 ...` | `05 00 04 80 01` once, the acknowledgement of a brightness command (**guess**: the device restores the brightness when a countdown ends). Stopping a running countdown is acknowledged normally, `05 00 08 80 01` |

The scoreboard is drawn by the device. The 24x48 shows both counters up to 99, 345 came out as wrong numbers (**verified**
by its owner), so `ScoreboardModule` clamps to 99 there. The limit of 999 for the other sizes comes from the original
library and was not tried. (**claim**)

No acknowledgement came for `set_speed`, `set_joint`, an unknown command (`05 00 63 80 01`) and a command whose length
byte does not match (`09 00 04 80 32`). Knocking on the display or other events do not produce notifications either.

`send_bytes` waits for the acknowledgement of commands that are known to be acknowledged (the list is
`ACKNOWLEDGED_COMMANDS` in `util/command_ack.py`, matched by command and subcommand, other notifications are skipped) and
raises `CommandRejectedError` for status `00`. A missing acknowledgement is only logged. `wait_for_ack=True/False`
forces or disables it. The list holds the commands that were verified: brightness, flip, screen on and off, clock,
fullscreen color, effects, countdown, chronograph, scoreboard and the microphone mode. These take 25-45 ms on the 64x64
(the clock 125 ms), and the modules skip the 0.5 s pause they used to make after a command. `set_speed` and
`set_joint` are never acknowledged, freeze, text and `set_time` are answered differently, so they are not in the list.
Add a command to the list once its acknowledgement was verified on a device.

### Device info (reply to set time)

The device answers the set time command (`0b 00 01 80 ...`) with `09 00 01 80 <major> <minor> <?> <type> <password>`.
The official app reads it right after connecting (`MainActivity`, **app**), the library as `CommonModule.get_device_info`.
On the 64x64 it is `09 00 01 80 05 09 01 04 00`:

| Byte | Example | Meaning |
|---|---|---|
| 4, 5 | `05 09` | firmware version 5.09 (**app**, **verified** that it is the same for every call) |
| 6 | `01` | "switch status", the app treats 0 as off and anything else as on, and updates a switch with it. It does **not** follow the screen: it stayed `01` while the screen was off (**verified**). Meaning unknown |
| 7 | `04` | screen type: 1 = 16x16, 2 = 8x32, 3 = 32x32, 4 = 64x64 (**verified**), 6 = 24x48 (24 rows of 48 pixels, `09 00 01 80 07 01 01 06 00` with firmware 7.01, **verified** by its owner), 11 = 16x64 (**app**). The app uses it to choose the screen size, types containing an 8 in hex (splicing displays) open a dialog |
| 8 | `00` | password flag, 1 = the device is protected (**app**) |

The reply was identical with the screen on and off, and for repeated calls (**verified**).

A protected device is unlocked with `07 00 05 02 <p1> <p2> <p3>` (the password as three two-digit numbers), answered
with `05 00 05 02 01` if the password was right (**app**, not tried). The app does this when the password flag is set.

### Heartbeat

`ConnectionManager.set_heartbeat(seconds)` detects a link that died silently. After the device has been silent for the
given time the standard GATT Device Name characteristic is read (`00002a00-0000-1000-8000-00805f9b34fb`, service
`00001800`). The Bluetooth stack of the chip answers the read; the display firmware is not sent a command, so the
screen, clock, alarms and timers are left alone. Any value means the device is alive. Any notification also counts.
Without an answer within 3 s, or if the read fails, the link is closed and restored by the reconnect logic. Verified
on the 64x64 with the power cut: BlueZ reported the lost connection itself after about 5 s, so the heartbeat's own
detection was not needed there, and the reconnect worked once the device had power again. Where the Bluetooth stack
takes long to notice a vanished device the heartbeat is the faster way.

An earlier heartbeat sent `05 00 04 80 ff`, a brightness that is out of range. The device rejects it with
`05 00 04 80 00`. That was thought to change nothing, and a dimmed display did stay dimmed through values 200, 255, 0
and 101 (**verified**). On a 64x64 whose screen was off, the same command turned the panel back on, even though the
acknowledgement was still a rejection (**verified**, Home Assistant, a connection that was kept open, a ping about
every 60 to 80 s). A later idea was the set time command (`0b 00 01 80 ...`). That would write the local time of the
host every interval, which can disagree with the time zone Home Assistant uses, and may affect alarms (see Alarm and
buzzer). Neither is used as the ping now.

The read works with a native BlueZ adapter and through an ESPHome Bluetooth proxy (**verified** on two 64x64, one
with firmware 5.09): the GAP service (`0x1800`) is listed, and the read returns the advertised name (`IDM-xxxxxx`)
in about 0.07 to 0.2 s. A 64x64 whose screen was off was read every 10 s for 5 minutes with no other commands, and
every read answered (**verified**; that the panel stayed dark was not watched). If the read cannot be made, the
heartbeat treats the link as dead.

A third party reports the upload acknowledgements of a 32x32 as `01 00 03 00 01` and `01 00 03 00 03`, which
does not match the 64x64 or the app. (**claim**, probably a transcription error, to be checked on a 32x32)

## Image and GIF uploads

All uploads split the data into chunks of at most 4096 bytes, put a header in front of each and then split the result
into BLE writes. All numbers are little endian unless noted.

### Header of GIF (type 1) and static image (type 2) uploads, 16 bytes (**app**, GIF **verified**)

| Byte | Content |
|---|---|
| 0-1 | size of this chunk including the header |
| 2 | type: 1 = GIF, 2 = static image |
| 3 | 0 |
| 4 | 0 for the first chunk, 2 for the following |
| 5-8 | size of all data |
| 9-12 | CRC32 of all data |
| 13-14 | display time of the item in a cycle of stored items, little endian, see below |
| 15 | index |

The index selects where the item goes: 0 to 11 are slots the device keeps and cycles through (**app**, the app calls
them "device materials"), 13 shows the item right away, 12 is the one the app uses for text. The official app uses 13
for showing a photo or GIF, and so do we. The display time is the time the item stays on screen in a cycle of stored
items; the app takes it from a setting (default 5 s). We sent the value big endian until 0.2.3, which the device
read as 1280: items in slots 1 to 3 changed in under a second. With the bytes in the order of the app (little endian,
`1e 00` for 30 s) items in slots 4 to 6 stayed on screen for about 30 s while the old ones still flashed by.
(**verified** on a 64x64, by eye; the unit is probably seconds, 5, 10, 30, 60 and 300 are the app's options.)
Whether the value matters for index 13 (show now) is not known (**guess**: no).

### Header of DIY image uploads (type 0), 9 bytes (**verified**)

`[size(2), 0, 0, first/continue(1), total size(4)]` followed by raw RGB data, 3 bytes per pixel, row by row. Used by
the drawing mode of the app. The DIY mode has to be entered first (`05 00 04 01 01`) and left again
(`05 00 04 01 00`) before other content can be shown. (**verified**)

### Photos

The official app shows photos with a static image upload (type 2, index 13) containing raw RGB, no mode switch needed.
(**verified**: photos and GIFs can follow each other freely without delays) `ImageModule.show_image_file` does this.

### PNG payload

The data of a static image (type 2) and of a DIY image (type 0) can also be a PNG file instead of raw RGB, the device
decodes it. The header is the same, the length and CRC32 refer to the PNG bytes. (**verified** on a 64x64 for RGB and
palette PNGs; the original Python library and the Homey app do this for DIY images, the official app sends raw RGB.)
Not tested on 16x16 and 32x32 devices. `show_image_file(png=True)` does this, and it is the default since a raw upload
leaves a stray dark red pixel at the second LED of the first row on a 64x64 (**verified**: on black and gray images and
on photos, with any header time or index, with a single chunk or several; a PNG of the same picture, DIY mode and GIFs
do not do it; the app sends raw RGB with the same header, so it probably shows it too: **guess**). The pixel is drawn by
the device, the data has the right color there.

Measured on a 64x64 (raw RGB is 12288 bytes, 3 chunks): photos shrink to 6.6-10 KB as RGB PNG and 4.6-4.8 KB as palette
PNG, pixel-art to 4.7 KB / 1.8 KB. Upload time dropped from 0.8-1.1 s (raw) to 0.7-0.85 s (RGB PNG) and 0.5-0.6 s
(palette PNG), so the gain is small: the time is mostly one acknowledgement round trip per 4096 byte chunk, and PNG only
saves chunks when it crosses a chunk boundary. RGB PNGs are lossless, palette PNGs lose colors beyond 256. Nobody could
see a difference on the display. (**verified**)

Do not use the DIY mode for slideshows. Switching between DIY and GIFs needed `DisableDIY`, a black screen and `reset()`
in between, a GIF that started right after the reset was rejected (`status 00`), the device briefly showed its default
rainbow effect, and once it rebooted. (**verified**)

### GIFs

- All frames need color tables of the same size. PIL writes tables that are only as large as the number of colors a
  frame uses, so they differ in size from frame to frame. The device then garbles or drops frames: a GIF with a flat
  background showed frame 1 and 11 of 12, another one played 6 of its 12 frames, a third stuttered. With all tables
  padded to 256 entries all of them played completely and smoothly. (**verified**, `image_utils.pad_palette`)
- The common size can be smaller than 256, also for a **global** color table. An earlier test (2026-12-10, 64x64 over
  BlueZ, a counter of 12 frames of 500 ms where frame n uses n + 1 colors, written by PIL: frame 1 on a global table,
  the others on local tables) lost frame 1 with tables of 16 entries and played completely with 256, 64 and 32, which
  led to "no global table below 32 entries". That did **not** reproduce later the same day: the same layout with 16
  entries (two variants of the counter), one global table of 16 entries for all frames and one of 4 entries all
  played 1 to 12. (**verified**, by eye, compared with the same files in a browser) Half of the cloud gallery (1375
  of 2635 GIFs) has a global table of 4 to 16 entries, and the app sends them unchanged. The library writes the
  first frame's table as the global one and drops local tables that repeat it
  (`image_utils.drop_repeated_color_tables`); `image_utils.used_table_size` keeps the tables only as large as the
  frames need, so a GIF with few colors uploads fewer bytes.
- Frames have to be written without optimization, or PIL trims the tables again. Full frames with disposal method 2
  work. (**verified**) The library writes disposal method 1: PIL then writes only the rectangle that changed for every
  frame after the first, like the gallery's own GIFs (see below). That makes uploads 4 to 71 % smaller, 42 % over 19
  pixel art animations (3041 to 1774 KB), and pixel for pixel the same (an animation of 197 frames: 111 KB with full
  frames, 54 KB with changed rectangles). A pixel art animation written like that played like in a browser.
  (**verified**, 2026-12-10)
- GIFs of the cloud gallery (2635 animations for 16x16, 32x32, 64x64, 32x8 and 64x16, scanned 2026-12-10) all
  have the same layout, and the official app sends them unchanged (**app**: the downloaded file is decoded, then read
  as it is and passed to `GifAgreement.sendImageData` with index 13). `GifModule.upload_gif_data` sends a GIF like
  that, `image_utils.gif_unfit_reason` checks it first. The layout:
  - Header `GIF87a` (6 of 2635 `GIF89a`), although the files use graphic control extensions (a GIF89a feature).
    The device does not care.
  - Logical screen exactly the size of the display (f.e. 64x64), background color index 0, aspect ratio byte 0.
  - One **global** color table, no local tables. Sizes seen: 4 to 256 entries, 52 % of them below 32. The LZW minimum
    code size matches it (2 for 4 entries up to 8 for 256).
  - No application extension: no NETSCAPE loop block (41 of 2635 have one), no comments. The device loops anyway.
  - Every frame has a graphic control extension with disposal method 1 (all but 1 of 2635 files with a transparent index) (leave the frame in place), the transparent
    color index (a different one per file, an index the pictures do not use otherwise), and a delay in 1/100 s
    (seen: 0, 2 to 20).
  - The first frame covers the whole screen. The other frames are only the rectangle that changed, placed with the
    left/top of the image descriptor (14 of 197 frames were full size in one file, one file has only full frames).
    Inside the rectangle, unchanged pixels are mostly the transparent index, which compresses well.
  - Not interlaced, nothing after the trailer.
  To send a GIF as it is, give it this layout: the size of the display, one global table or local tables of the
  same size, frames inside the screen (what `image_utils.gif_unfit_reason` checks). All 2635 GIFs of the gallery
  (16x16, 32x32, 64x64, 32x8 and 64x16) pass that check. On a 64x64 (2026-12-10, BlueZ) gallery files sent as they are with
  `upload_gif_data` played like in a browser: #24105 (a global table of 4 entries, 10 frames, 2.6 KB, 0.7 s upload)
  and #23998 (197 frames of 20 and 50 ms, 42 KB, 4.4 to 4.7 s; converted with delta frames 53 KB, 5.4 s; with full
  frames it was 111 KB). (**verified**) Browsers play a GIF without a NETSCAPE block only once, so to compare one with
  the device, view a copy with that block added.
- The official app sends a GIF file unchanged: all frames, the delay of every frame, no limit on frames, duration or
  size that I could find in the decompiled code (`GifAgreement.sendImageData`, `MyMaterialActivity`). Only the
  app's own animation editor writes GIFs (`GIFUtils.makeGif2`), with one delay for all frames. (**app**)
- The device plays 128 frames (184 KB) and 336 frames (564 KB, an 11 s loop, uploaded in 66 s) at the original speed
  without errors, and it honors the delay of every frame: a test animation with delays alternating 100 and 400 ms
  stepped unevenly, one with 250 ms evenly. (**verified**) The library used to cut a GIF to 64 frames and 2 s per
  loop by dropping frames and keeping the delay, which played long animations up to 8 times too fast: that limit
  was only meant to shorten uploads and is gone, `max_size_kb` does that now.
- Large GIFs (60+ frames, 50-70 KB) work, a 70 KB upload takes about 5 s. (**verified**)
- Upload time on a local BlueZ adapter, 64x64, 3 to 125 KB: about 0.1 to 0.15 s per KB, so 120 KB takes 12 to 14 s and
  25 KB about 3 s. (**verified**)
- Measured again on 2026-12-10 (64x64, local BlueZ adapter): 2.6 KB 0.7 s, 42 KB 4.4 s, 53 KB 5.4 s, 132 KB 13 s, so
  about 0.3 s plus 0.098 s per KB. `conversion.estimate_upload_seconds` uses that, and the upload times the TUI
  showed for gallery animations and converted GIFs matched the real uploads. (**verified**) Other sizes and
  Bluetooth proxies were not measured.
- What to give up for `max_size_kb`, rated by eye on two 64x64 animations (120 KB, 63 and 51 frames): keeping every 2nd
  frame (half the size, same duration) looks as good as all frames, one of them looked less "nervous". Every 3rd frame
  looks like slow motion, every 4th to 6th very much so, but it is acceptable when size matters most. Fewer colors
  than `colors="auto"` chose (32 instead of 64 or 128) already looked clearly worse, so frames go first.
  (**verified**, by eye)

### Storage

- The device has 12 slots (0 to 11, the index byte of the upload header). Items uploaded into a slot stay on the device,
  also over a power cycle (**guess**, not tried), and the device cycles through the stored items by itself, in the order
  of the slots, each for the display time of its header. No Bluetooth traffic is needed for that. (**verified** on a
  64x64: GIFs and images in slots 1 to 6 cycled with 10 s and 30 s) The official app deletes the slots it is about to
  fill and then sends its items one after another (`DeviceMaterialChildFragment`). `MaterialsModule` does the same.
- Deleting slots: `<length> 00 02 01 <number of slots> <slot>...` (the length is 5 plus the number of slots, so
  `11 00 02 01 0c 00 01 02 03 04 05 06 07 08 09 0a 0b` for all of them), answered with `05 00 02 01 01`.
  (**verified**) Other slots are not touched.
- The device skips an upload of an item it already holds: same data and same display time (a different display time
  is transferred in full). The check is not per slot: the same item sent to another slot is answered "finished" at
  the first chunk too (0.8 s instead of 2 to 10 s), and the device then has it in that slot as well (the item showed
  up twice in the cycle). With `show now` (index 13) that is only the last item. (**verified**)
- An upload into an occupied slot replaces what was in it, no delete needed. (**verified**) So `MaterialsModule.store`
  does not delete the slots it fills (as the app does): unchanged items cost 0.8 s, and reordering is cheap.
- We never got a "no space" answer. The rejections we saw were all status `00` ("not ready"). The size of the storage
  is not known, the app does not ask for it. (**verified**)

## Alarm and buzzer

Source: issue #51 and the longer write-up of its author
([ozeraser/pixel-weather-esphome](https://github.com/ozeraser/pixel-weather-esphome),
`docs/IDOTMATRIX_ALARM_PROTOCOL.md`). They read the packet in `TimerAgreement.sendData` of the official app (2.1.7),
confirmed it byte for byte with an HCI snoop capture of the app, and made a 16x16 beep with it from an ESP32.
Everything here is **claim**, from those two sources, unless marked otherwise; nobody tried it on our devices.
Implemented in `AlarmModule`.

- The buzzer sounds when an alarm with the buzzer flag goes off. There is no command that just beeps.
- The device has no clock that survives a power cycle. Set the time first (`0b 00 01 80 ...`, see Device info), then
  the alarm for a later minute. Setting the clock to a made-up time just before the alarm minute, after the alarm was
  sent, never made it go off. `AlarmModule.set_alarm` sets the current time first by default.
- Setting an alarm is an upload: a picture behind a 24 byte header, split into parts of 4096 bytes, each part with
  the header in front. Each part is acknowledged with `05 00 00 80 03` (see Acknowledgements).

| Byte | Content |
|---|---|
| 0-1 | size of this part including the header |
| 2-3 | `00 80` |
| 4 | slot, the app offers 10 alarms (0 to 9) |
| 5 | flags: bit 0 = enabled, bits 1 to 7 = repeats on Monday to Sunday, `01` = once |
| 6 | hour |
| 7 | minute |
| 8-9 | how long it rings in seconds, the app offers 10, 30, 60, 300 and 900. Only 10 s was captured, and the ESP32 code of the write-up writes only byte 8 (at most 255) |
| 10 | type of the picture: `01` = GIF file, `02` = raw 16x16 RGB (768 bytes), `03` = text |
| 11 | buzzer: `01` = on, `00` = off |
| 12 | `00` for the first part, `02` for the following |
| 13-16 | size of the whole picture |
| 17-20 | CRC32 of the whole picture |
| 21-22 | `00 00` |
| 23 | id of the picture, the app sends slot + 20 |

The capture of the app (slot 0, once, 21:18, 10 s, GIF, buzzer on, a GIF of 4183 bytes):
`18 10 00 80 00 01 15 12 0a 00 01 01 00 57 10 00 00 41 8c ea 21 00 00 14 47 49 46 38 39 61 ...`

- Switching an alarm off: the app sends only the first 12 bytes (length `0c 00`, `00 80`, slot, the flags with bit 0
  cleared, hour, minute, duration, type, buzzer). (write-up, read in the app, not tried by anyone)
  `AlarmModule.disable_alarm`.
- On the 16x16 slot 0 rang. Slot 9 was acknowledged but never went off, slots 1 to 8 were not tried.
- The device shows the picture as a preview as soon as it arrives, and again when the alarm goes off.
- For a while after the alarm went off the device keeps showing its picture and ignores new GIF uploads (it
  acknowledges them, but does not show them): one about 1 minute later did not show, one about 3 minutes later did.
- Only the GIF type is implemented. The write-up describes the raw RGB type as 16x16 (768 bytes); what larger screens
  expect there, and how the text type is laid out, is not known.
- While the official app is connected, other clients cannot connect (connect status 133, from the write-up).

## Text

The device has no fonts: the host draws every character with PIL and sends bitmaps. (**verified**)

Packet: a 16 byte header (total length at 0-1, payload length at 5-8, CRC32 at 9-12), 14 bytes of metadata (number of
characters (2), `00`, `01`, mode, speed, color mode, RGB, background mode, background RGB), then one bitmap per character.

The speed is a percentage: the slider of the app goes from 5 to 100 (`activity_text.xml`: `android:min="5"`,
`android:max="100"`, shown as `n%`) and `TextAgreement` sends its value as it is. The device was not tried with other
values, and which direction is faster is not verified (the percentage suggests: higher is faster). (**app**)

Two cell sizes exist, chosen for the whole string:

| Cell | Separator | Bitmap | Per character |
|---|---|---|---|
| compact 8x16 | `02 ff ff ff` | 16 bytes | 20 bytes |
| full 16x32 | `05 ff ff ff` | 64 bytes | 68 bytes |

The 24x48 shows nothing with the 16x32 cell, which is higher than its 24 rows; the 8x16 cell scrolls fine (**verified** by
its owner). `TextModule` therefore uses 8x16 on every screen with less than 32 rows and makes the font smaller until each
character fits. That includes the 16x16: a font of size 16 or larger, which needs the 16x32 cell, makes it crash
(**claim**, EarMaster/home-assistant-idotmatrix#4).

The number of characters in the metadata must be the real number of characters. Counting separators found 0 in compact
mode because the bytes of a bitmap can contain anything, and the device then showed 4 characters of "Hello 123".
(**verified**)

## Music sync

Two different mechanisms exist in the official app.

1. **Microphone of the device** (**verified** on the 64x64): `06 00 0b 80 <mode> <sensitivity>` with the mode starting
   at 1 and the sensitivity from 0 to 100 (the app default is 50). The device then reacts to sound and knocks on its
   own, no audio is sent. Modes 1 to 5 each show a different scene (a figure, a heart, two frog-like faces, ...).
   The app (**app**, `MicrophoneActivity`) offers 4 scenes for the microphone of the device on every screen size
   (`rhyImgRes16x16_LedMic`, `rhyImgResMic8x32`) and sends their position in its list plus 1, so modes 1 to 4. It
   shows them as pictures without names, so the scenes have no official names; which picture belongs to which mode
   was not compared.
   `MusicSyncModule.set_mic_type` sends it. The library used to send it without the sensitivity and with a wrong length
   byte, which is why it never worked.
2. **Microphone of the phone** (**app**): the app records sound, and about every 60 ms it sends the device the
   loudness as `06 00 00 02 <level 1-7> <variant>` (the "image" scenes), or an array of 28 frequency levels for the
   bar scenes (`VisualizerUtil.getSendWave`). Sent once, `06 00 00 02 <level> 01` just shows a still frame of the animation
   (**verified**: 1 shows a sitting figure, 2 a frog-like face). `send_image_rythm` sends one such packet. The bar scenes are
   not implemented, and the library has no method that streams the sound of the computer.

Effect styles (looked at on a 64x64): `GRADIENT_HORIZONTAL_RAINBOW` (0) draws smooth horizontal stripes that move down,
`VERTICAL_RAINBOW` (3) hard vertical stripes (4 pixels wide) that move to the right, `DIAGONAL_RIGHT_RAINBOW` (4) hard stripes without
blending that run from the top left to the bottom right and move to the top right, and `DIAGONAL_LEFT_RAINBOW_ON_BLACK` (5) single colored stripes from the bottom left to the
top right on black that move to the top left, each stripe and each gap 4 pixels wide along a row. (**verified**) The names of the members are fine. The other styles were not looked at.

There is no command that leaves the music sync again: `06 00 00 02 00 00` (`stop_rythm`) had no effect. Showing
something else, f.e. the clock, does. (**verified**)

## Cloud gallery of the app (list request **verified** with a script on 2026-12-10)

The "Cloud" tabs of the app list animations and pictures from a server. This has nothing to do with the device; it is a plain HTTPS API:

- `POST https://manage.heaton.com.cn/api/rm/getMaterialUnderCategory?sign=<sign>&timestamp=<unix seconds>&random=<8 random letters or digits>`
- Parameters: `appid=140`, `sort=1`, `page` (from 1), `count` (the app asks for 10 animations or 20 pictures per page),
  `category_name`, `type` (`动画` animation, `图片` picture), `label`, `width`, `height`, `filter_tags`, `file_lang`
  (`none,en` or `none,cn`).
- `category_name` is one of `日常` (daily), `节日` (holidays), `表情` (emoji), `创意` (creative) or `商业` (business) plus
  `_IDM` for the sizes 16x16, 32x32 and 64x64, and for the animation sizes 32x8 and 64x16. Other sizes use the
  category `iDotMatrix`. `label` is `ALL,` plus the vendor id and pid of the connected device (`0005` + `01` or `0006`
  + `01` use only that, without `ALL,`), `filter_tags` is `IDM_` plus the same two numbers. Without a device the app
  sends `ALL,` and `IDM_`, which also works from a script.
- `sign` is the lowercase MD5 of the parameters plus `random`, `timestamp` and `app_key`, sorted by name and joined as
  `k=v&k=v`, URL encoded like Java's `URLEncoder` (but `&`, `=` and `?` stay). `app_key` is a fixed 32 character
  string of the app.
- The body (`text/plain`) is the same parameter string without the three extra ones, encrypted with AES
  with the 32 byte key (that is, AES-256) in CBC mode, PKCS7 padding, IV `0000000000000000`, and Base64 encoded. The
  key is the same string as `app_key`. The response is encrypted and encoded the same way; decrypted it is JSON
  `{"status": 0, "msg": ..., "data": {"totalCount", "totalPage", "pageNo", "pageSize", "records": [...]}}`.
- A record has `file_id`, `file_path` (a `https://images.heaton.com.cn/download/<id>` URL that needs no signature, but
  serves the GIF obfuscated, see below), `format`, `width`, `height`, `category_name`, `label`, `sort`, `uploadtime`. (**verified**:
  64x64, `日常_IDM`, 122 animations in 13 pages of 10.)

The download is not the picture: it is text of Base64 that is written backwards and URL encoded, with 32 characters
of padding in front and behind. To get the file, drop the first and last 32 characters, replace `+` by `-`, URL decode,
reverse the text and decode the Base64. (**verified** on a 64x64 animation: 6306 bytes of text became a 4456 byte GIF
with 5 frames.)

The files are the vendor's content: they are for trying things on your own device, and the app's key is not a secret
we may use to hammer the server. Scripts should pause between requests.

## Not understood yet

- `set_joint` (`05 00 0c 80 <mode>`): not used by the app. (`set_mic_type` is understood, see
  [Music sync](#music-sync).)
- The location request needs an AES step that the app does in a native library (`csh.tiro.cc.aes`), whose key and
  mode are not known (**app**). The plain request was taken over from the original library as `06 4c 4f 43 41 54 45`
  (`\x06LOCATE`) padded with zeros to 16 bytes (**claim**). The library has no method for it.
- The password flow: `set_password` exists (`08 00 04 02 01 <3 bytes>`). A protected device is unlocked with a verify
  command according to the app (see Device info), nobody tried it.
- Firmware update (OTA) over `ae00`: encrypted, not a goal for now.
- Alarm and buzzer: `AlarmModule` follows issue #51, untested by us. Open: slots 1 to 9, ring durations above 255 s,
  switching an alarm off, the raw RGB and text picture types, other screen sizes, the meaning of other ack statuses.
- Cloud API of the app: only the gallery list is described (see Cloud gallery), not the upload of own pictures, the firmware info or the `label` and `filter_tags` values of a real device.
- What byte 6 of the device info stands for, and whether any command produces other notifications.
- The 64x64 rebooted on its own on 2026-12-10, about 16 minutes after the last upload of the TUI, while it played that
  GIF (the TUI saw the disconnect at 23:25:20). Uploads cancelled in the middle of a chunk before that are a suspect,
  not confirmed: the TUI did not log its uploads then. It logs them now (start, end, cancel, failure) in `tui.log`.

## Third-party sources

- Issue #51 and [ozeraser/pixel-weather-esphome](https://github.com/ozeraser/pixel-weather-esphome)
  (`docs/IDOTMATRIX_ALARM_PROTOCOL.md`, `components/pixel_weather/pw_extra.h`): the alarm and buzzer packet, read in the
  app, confirmed with a capture and tried on a 16x16 from an ESP32 running ESPHome.

- [fbnlrz/homeyidotmatrix](https://github.com/fbnlrz/homeyidotmatrix) (`docs/idm.md`, `docs/AE-SERVICE.md`): notes
  from a Homey integration, tested on a 32x32 and written with the help of an AI, so treat them as claims. Source of
  the acknowledgements for other commands, the music sync bytes, the buzzer remark and the OTA findings.
- [derkalle4/python3-idotmatrix-library](https://github.com/derkalle4/python3-idotmatrix-library) and
  [8none1/idotmatrix](https://github.com/8none1/idotmatrix): the origin of this library and further notes.
- The decompiled Android app (`com.tech.idotmatrix`): `ImageAgreement`, `GifAgreement` and `Agreement` contain the
  upload protocol.
