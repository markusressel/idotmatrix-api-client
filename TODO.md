# TODO

Baseline was 25 tests, 44% line coverage. Order: tests first (bug tests written red), then fixes (tests go green).

## 0. Upstream

- [x] Merged PR #12 (BLE MTU fragmentation, fixes #11) and PR #10 (compact fonts) upstream; this branch is rebased on top of them

## 1. Test coverage

- [x] Justfile + Makefile proxy (`just test`, `just coverage`, `just lint`)
- [x] `util/color_utils.py`: ints, hex, `0x`, named, tuples, list, invalid inputs
- [x] `util/image_utils.py`: `palettize`, `resize_image` FIT / FILL / STRETCH
- [x] `connection_manager.py`: connect, disconnect, send_bytes chunking, send_packets, listeners, auto-reconnect
- [x] `client.py`: module properties, connect / disconnect, delegating methods
- [x] `modules/common.py`: all commands
- [x] `modules/system.py`
- [x] `modules/music_sync.py`
- [x] validation (`ValueError`) branches: clock, eco, countdown, fullscreen_color, effect, chronograph, graffiti, text, image, gif
- [x] `util/file_watch.py`
- [x] `digital_picture_frame.py` (smoke tests; found and fixed the folder watching bugs)
- [x] CI: `pytest-cov`, coverage in the job summary, Python 3.14 in the matrix

## 2. Bugs (each has a red test first)

- [x] `connect()` without address deadlocks on `connection_manager_lock`
- [x] `util/file_watch.py`: missing `dulwich` dependency, wrong `Pattern` type, filter uses `dest_path`
- [x] (fixed by PR #10) `ConnectionManager()` raises outside a running event loop; signal handler overrides user's SIGINT, breaks on Windows
- [x] `parse_color_rgb`: `#fff` / `0xfff` shorthand and length check, reject `bool`, bare `except`, rounding of named colours
- [x] `or` used instead of `|` in type hints (`clock.py`, `gif.py`)
- [x] `idotmatrix/__init__.py` does not export `IDotMatrixClient` / `ScreenSize` (README example fails)
- [x] `connect()` notifies listeners when already connected
- [x] `send_bytes` chunk log off by one; `discover_devices` uses root logger

## 3. Cleanup

- [x] Module-level lock -> per-instance lock
- [x] Drop `asyncio` dep (the PyPI package is a Python 3.3 backport that can shadow the stdlib module)
- [x] Drop `matplotlib` (named colours via `PIL.ImageColor`)
- [x] Remove commented-out block in `send_packets`
- [x] Remove duplicate address assignment in `IDotMatrixClient.__init__`
- [x] `DigitalPictureFrame.start_slideshow` no longer installs signal handlers that stop the event loop (and replaced
  the handlers of the client and the application); the application stops the slideshow on shutdown
- [x] Stop touching `client._backend.address`
- [x] Reconnect loop backoff
- [x] Cache module instances in `IDotMatrixClient`

## 4. Larger ideas (not started)

- [x] `Transport` protocol + fake device for tests (`idotmatrix/transport.py`, `tests/fake_transport.py`)
- [x] Home Assistant support, first step: `BleakTransport` / `ConnectionManager.set_device` / `IDotMatrixClient(ble_device=...)` take a `BLEDevice`, `transport_factory` allows a custom `Transport`. Not tried inside Home Assistant yet: check the address-less discovery and our auto-reconnect and heartbeat against HA's own reconnect handling (a real integration probably wants to turn them off), and whether it needs `bleak-retry-connector`
- [x] Opcode table / protocol layer (`idotmatrix/protocol.py`: `Command`, `build_command`, used by the modules, the ack table and the heartbeat). Not covered: the text and upload headers, which are assembled by hand
- [x] Moved `digital_picture_frame.py` to `idotmatrix/apps/` (import path changed to `idotmatrix.apps.digital_picture_frame`, no re-export of the old one)
- [x] GIF upload reliability: ack flow control and uniform color table sizes (see commits)
- [ ] Confirm on a device that a gap of more than about 1 s between the BLE packets of a chunk makes it drop the chunk
  (found in timestamps of the host, docs/DEVICE-PROTOCOL.md): delay one write of a chunk on purpose. If so, restart
  an upload whose chunk is not acknowledged soon after its last write, instead of failing after 5 s

- [ ] Support the 8x32 and 16x64 displays (screen types 2 and 11 of the device info, `util/device_info.py`): a
  `ScreenSize` for each (32 wide and 8 high, 64 wide and 16 high), screen size detection, and every module that
  depends on the size (text, clock, scoreboard, images, GIFs, the TUI canvas). The cloud gallery has animation lists
  for both (32x8 and 64x16); GIFs (delta frames, color tables, `upload_gif_data`) already work with any size in the
  tests. Needs an owner of such a display to try it
- [ ] Cloud gallery for the 24x48: the server returns no animations for 48x24 or 24x48 (2026-12-10, category
  `iDotMatrix`, what the app asks for sizes without their own list). Find out whether the app shows anything there, f.e.
  other categories or the pictures (`type` `图片`)

## 5. Verify on a device (former README roadmap items without confirmation)

- [x] MusicSync with the device microphone works (`set_mic_type`, fixed). Not done: streaming sound from the computer to the device (`06 00 00 02 <level> 01` for the image scenes, 28 frequency levels for the bar scenes, see docs/DEVICE-PROTOCOL.md), and finding out how many scenes exist
- [ ] Bluetooth password protection: `CommonModule.set_password` exists, but nobody confirmed the whole flow (setting a password, then connecting and authenticating against a protected device)
- [ ] Alarm & Buzzer: `AlarmModule` built from issue #51 (third party, tested on a 16x16 only). To try on a device: that an alarm in slot 0 goes off and beeps, the slots 1 to 9, ring durations above 255 s (two bytes, only 10 s was captured), `disable_alarm`, repeating on weekdays, the raw RGB (`02`) and text (`03`) picture types, the acknowledgement statuses besides `03`
- [ ] Cloud-API to download / upload images: not started
- [ ] Cloud-firmware update: unknown whether possible
- [ ] Understand the other notifications of the device (only the upload acknowledgements on `fa03` are known, see `util/upload_ack.py`)
- [x] Deleting slots (`MaterialsModule.clear`, the command behind `GifModule.clear_storage`) works on a 64x64
- [ ] Do stored slots survive a power cycle? How many items fit (is there a size limit besides the 12 slots)?
- [ ] Uploads on 16x16 and 32x32 devices (tests only use mocks for those sizes)
- [ ] 24x48 (screen type 6): GIFs of 48x24 fill the screen (a 32x32 GIF was drawn 1:1 at the top-left), raw RGB is
  read row by row with 48 pixels in a row, a 48x24 PNG fills the screen, text only shows in the 8x16 cell and the
  scoreboard only up to 99, the clock styles, countdown and effects work (all verified by its owner). Still to check: the
  chronograph, fullscreen color, the alarm and the drawing (graffiti coordinates)
- [ ] Scoreboard: the limit of 999 comes from the original library. Try 345 on the 64x64, 32x32 and 16x16; the 24x48
  shows wrong numbers above 99, so `ScoreboardModule` clamps to 99 there
- [ ] Text with the 16x32 cell on a 16x16: reported to crash it (EarMaster/home-assistant-idotmatrix#4), so `TextModule`
  uses 8x16 on every screen with less than 32 rows. Confirm on a 16x16 that 8x16 text works and 16x32 crashes
- [x] PNG payload: works on a 64x64 (static and DIY), saves 0.2-0.4 s per upload, the default of `show_image_file` since raw uploads leave a stray dark red pixel at the second LED of the first row. Still to check: 16x16 and 32x32 devices (assumed to behave the same), whether the official app shows the pixel as well
- [x] Acknowledgements of normal commands: `send_bytes` waits for them by default for the commands in `util/command_ack.py`
- [x] Heartbeat that detects a silently dead link (`set_heartbeat`, enabled by `DigitalPictureFrame`). Its own dead-link detection is only tested with mocks, BlueZ noticed the power loss first; try it on another platform or with a device that is out of range instead of switched off
- [ ] Keep the screen off when the connection is lost. On 2026-11-15 the 64x64 in the living room (haad: guests' night)
  was switched off (`common.turn_off()`, acknowledged 00:52:27), and came back on by itself with the last picture, no
  reboot (no beep, the old picture was still there). Two candidates: the heartbeat (`HEARTBEAT_COMMAND`, a brightness
  of 255 that the device rejects) went out at 00:53:27, 61 s after the last activity, and the link was lost at 00:53:53
  (reported by the BLE stack, not closed by us). No other device was connected. To try in daylight: (1) screen off, keep
  the connection, wait 2+ minutes without commands: does it come on with the heartbeat? (2) screen off, then close the
  connection on purpose (`disconnect()`, or switch off the Bluetooth proxy): does it come on? If the heartbeat wakes it,
  pick a heartbeat command that does not. If the lost link wakes it, look for a setting or command that keeps it off
  (e.g. what the app sends, the "switch status" byte of the device info, freeze screen, brightness 0). Reconnecting and
  switching it off again (tried in ha-idotmatrix, not merged) is only a workaround: the reconnect plays the bright
  connection animation
- [ ] Add more commands to `util/command_ack.py` once their acknowledgements are verified (eco, graffiti, ...; text, time, speed, joint, freeze behave differently)
- [x] The reply to the set time command is the device info (firmware, screen type, password flag), see `CommonModule.get_device_info` and docs/DEVICE-PROTOCOL.md. Unknown: what byte 6 ("switch status") stands for, it does not follow the screen
- [x] Detect the screen size with `get_device_info` (`DeviceInfo.screen_size`): `IDotMatrixClient(screen_size=None)` asks the device in `connect`. Only tried through the 64x64 reply; the 16x16 and 32x32 types are from the app
- [ ] Add `verify_password` (`07 00 05 02 <p1> <p2> <p3>`, answered by `05 00 05 02 01`) and use the password flag, needs a device with a password to try (setting one can lock the device until it is reset)
- [ ] Make the ack parser accept a different first byte (the app does not check it), after a 32x32 owner confirmed what their device sends.
- [ ] Check behind an ESPHome Bluetooth proxy whether writing every upload packet with response (like the app) ends the upload timeouts and the reboots on the first upload after a reconnect (0.2.2, pacing only, did not). Measure the upload time with BlueZ too
- [ ] Look at the effect styles 1, 2 and 6 on a device, and the stripe width of the diagonal right rainbow (0, 3, 4 and 5 are known); the TUI preview of those is a guess, and the width of the diagonal stripes is too (the vertical ones are 4 pixels wide)
- [ ] Countdown: `pause` and `resume` send the time of the last `start` now, like the app (mode 2 and 3 with the set minutes and seconds). Try on a display that pause and resume still work, and whether the time matters (before, 0, 0 was sent)
- [ ] Drawing: `set_pixels` splits more than 255 pixels into several commands. Try a list of more than 255 pixels on a display, and whether one command takes more than 255 pixels
- [ ] The mirroring modes of the drawing (`GraffitiModule`, byte after the command: 1 to 4 in the app, 0 = no mirroring): find out what each one does and support them
- [ ] Ask the display for its location, like the app: the app encrypts the request with AES in a native library (`csh.tiro.cc.aes`), the key and mode are not known, so the library has no method for it
- [x] Send a GIF of the cloud gallery itself with `upload_gif_data`: #24105 and #23998 played on the 64x64 like in a
  browser (2026-12-10)
- [ ] Gallery GIFs (as they are, and converted with delta frames) on a 16x16 and a 32x32
- [ ] Measure the upload time on other screen sizes and behind an ESPHome Bluetooth proxy, `conversion.estimate_upload_seconds` only knows the 64x64 over BlueZ (0.3 s + 0.098 s/KB)
- [ ] Find out why the 64x64 rebooted by itself while it played a GIF (2026-12-10, 16 minutes after the last upload). Suspect: uploads cancelled in the middle of a chunk, before `_send_whole_packet`. Check `tui.log` (uploads are logged now) when it happens again
