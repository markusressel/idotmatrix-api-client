# AGENTS.md

Async Python library for controlling iDotMatrix BLE pixel displays (16x16, 32x32, 64x64, 24x48). Fork of
`derkalle4/python3-idotmatrix-library`, reverse engineered from the iDotMatrix Android app (`BleProtocolN.java`).
Not API-compatible with the original.

The Home Assistant integration built on this library lives in its own repository,
[ha-idotmatrix](https://github.com/markusressel/ha-idotmatrix). It depends on the public API of this library
(`IDotMatrixClient`, `BleakTransport`, `transport_factory`, `set_ble_device`, `install_signal_handlers`), so check that
it keeps working when you change those, and keep the library free of anything that blocks the event loop.

## Setup

- Python `>=3.12,<3.15`, packaging via Poetry (`poetry-core`).
- Install: `poetry install --with test` (venv at `.venv`).
- Runtime deps: `bleak` (BLE), `pillow`, `watchdog`, `cryptography`.

## Commands

```sh
just test                 # all tests (runs from tests/, like CI); extra args go to pytest
just test-core            # tests without the `tui` extra (textual), like the main CI job
just test clock_module_test.py::TestClockModule::test_show
just coverage             # line coverage with missing lines
just lint                 # same flake8 checks as CI
just build                # poetry build
just docs                 # build the documentation site into site/ (strict: a broken link fails)
just docs-serve           # preview the documentation on http://localhost:8002
```

`make <target>` proxies to `just <target>`. Without `just`/`uv`, use `poetry install --with test` and `cd tests && pytest`.

CI (`.github/workflows/pythonpackage.yml`) runs on Python 3.12, 3.13 and 3.14 without the `tui` extra, and once more on
3.13 with it. Keep code compatible with all of them. Tests that need textual skip without it (`HAS_TEXTUAL` in
`tests/tui_test.py`).

## Layout

```
idotmatrix/
  client.py              IDotMatrixClient: public entry point, exposes one property per module
  connection_manager.py  connection logic: send_bytes, acks, heartbeat, auto-reconnect, listeners
  protocol.py            Command table (opcode + subcommand) and build_command, which computes the length bytes
  transport.py           Transport protocol (write, notify, MTU) and BleakTransport, which wraps the bleak client
  screensize.py          ScreenSize enum, the value is (width, height): SIZE_24x48 is 48 wide
  const.py               BLE UUIDs and constants
  apps/                  things built on top of the client (digital_picture_frame.py: slideshow of a folder)
  tui/                   terminal UI (textual, optional `tui` extra, `idotmatrix-tui` command): app (files page),
                         pages, controls (forms and features), draw (canvas), dialogs, preview, session settings.
                         Nothing outside `tui/` may import it or textual (tests/dependencies_test.py checks that)
  modules/               one class per device feature (clock, text, gif, image, alarm, ...)
    __init__.py          IDotMatrixModule base class (_send_bytes, _connect)
  util/                  color_utils, image_utils, file_watch, upload_ack, device_material, conversion (what a file
                         becomes before it is sent, and the upload time estimate), cloud_gallery (the
                         vendor's animation list, blocking calls, rate-limited; used by the cloud page of the TUI)
tests/                   *_module_test.py, one per module; shared TestBase in tests/__init__.py
examples/                runnable usage examples (need a real device, run from the repo root)
docs/                    the documentation site (see "Documentation"), DEVICE-PROTOCOL.md among it
pages/404.html           forwards addresses of the site without a version (see "Documentation")
scripts/check-terms.py   checks the link targets of docs/javascripts/terms.js against the built site
zensical.toml            configuration and navigation of the documentation site
```

## Conventions

- Everything that talks to the device is `async`. Never block the event loop; use `asyncio.sleep`.
- Each feature module subclasses `IDotMatrixModule`, takes a `ConnectionManager`, and sends via
  `self._send_bytes(data=..., response=...)`. Do not call `bleak` directly from modules; the connection manager talks to a `Transport`.
- Commands are built with `protocol.build_command(protocol.SOME_COMMAND, *payload)`, which writes the length bytes. New
  commands get an entry in `protocol.py` (opcode and subcommand), upload headers are still assembled by hand. Document the source in the docstring
  (`Based on the BleProtocolN.java file ...`). Public methods do not return raw bytes (dropped by design).
- New module checklist: add `idotmatrix/modules/<name>.py`, register a property on `IDotMatrixClient`
  in `client.py`, add `tests/<name>_module_test.py`.
- Validate args and raise `ValueError` with a clear message (see `ClockModule.show`). Accept enums or ints,
  and colors via `color_utils.parse_color_rgb`.
- Module-level `logging = logging.getLogger(__name__)` pattern is used on module classes; match it.
- Docstrings: Google style (`Args:`), as in existing modules.
- 4-space indent, max line length 127 (flake8 config in CI).

## Documentation

The [`docs/`](docs/index.md) folder is the documentation site (Zensical, see `zensical.toml`), published to GitHub
Pages by `.github/workflows/docs.yml` with mike: `dev` for main, a version per release (tag `X.Y.Z`, also `latest`).
Its sections are folders, as in the navigation:

| Folder | Holds |
|---|---|
| `index.md`, `how-it-works.md` | What the library and the terminal UI are, one example, and the ideas behind them (commands over Bluetooth, what the display shows, conversion and upload, slots, the connection) |
| `getting-started/` | Install, first steps with the library, first steps with the terminal UI |
| `configuration/` | Every option of the client and the connection (`index.md`), of the conversion of pictures and animations, and of the terminal UI |
| `guides/` | One goal from start to end: pictures and animations, slots, text, clock and timers, screen settings, colors and effects, drawing pixels, music sync, alarms, the digital picture frame, other Bluetooth stacks (Home Assistant), the terminal UI, the cloud gallery |
| `reference/` | The API (`api/`, rendered from the docstrings by mkdocstrings), the keys, command line and files of the terminal UI, the bundled fonts |
| `development/` | How to build and test, pointing to this file |
| `DEVICE-PROTOCOL.md` | What is known about the devices, see "Device protocol notes" below. It stays at this path: the code points to it |

- A new page goes into the folder of its kind and into `nav` of `zensical.toml`.
- When a change affects what users see or do (a new or changed method, argument, default, key, option, file, or a
  fixed limitation), update the matching pages in the same pull request. The API reference follows the docstrings by
  itself, so keep them right: Google style, as the conventions above say.
- `just docs` builds the site and must pass: a broken link or anchor fails. `just docs-serve` previews it on
  http://localhost:8002. Links between pages are relative (`../configuration/conversion.md#colors`, anchors as the
  site makes them); links to files outside `docs/` are absolute GitHub URLs, images of `images/` too
  (`https://raw.githubusercontent.com/markusressel/idotmatrix-api-client/main/images/...`), so they are not stored
  twice.
- The README links to the site without a version (`https://markusressel.github.io/idotmatrix-api-client/guides/pictures/`).
  `pages/404.html` forwards such a link to the version the root shows (`latest`, or `dev` before the first release
  with docs), so a page must keep its path.
- `docs/javascripts/terms.js` links the first mention of a term on each page to the section that explains it, like
  Wikipedia. A new concept with a section of its own gets an entry; `just docs` checks the targets
  (`scripts/check-terms.py`). Write the term the same way everywhere, so it is found: "slot", "conversion",
  `show_image_file` in `code`.
- The colors of the site (`docs/stylesheets/extra.css`) are those of the default theme of the terminal UI (textual's
  "nord"). Don't put margin or padding on `.md-nav__link--active`: the theme draws its box with its own padding.
- The logo (`docs/images/logo.svg`, the logo and favicon of the site and the header of the README) is `images/logo.png`
  traced into vectors (circles, rects and pixel runs in the colors of the picture). Some of the loose LEDs around the
  frame twinkle, never the frame, its inside or the name (CSS animation, off with `prefers-reduced-motion`; at the
  start all are lit).
- Notes use the site's admonitions (`!!! note`, `!!! warning "Title"`), not GitHub's `> [!NOTE]`. The README is for
  GitHub and PyPI and keeps `> [!NOTE]`; its logo is an absolute URL, PyPI shows no relative images.
- Before a release, read the pages that the changes since the last release touch against the code, and fix any drift
  in a pull request before the tag: the tag publishes the documentation of this version, which stays as it is.

## Writing docs

The user pages (all but `development/` and `DEVICE-PROTOCOL.md`) are for someone who knows Python and asyncio, or who
is at home in a terminal, and has an iDotMatrix display, but meets this project for the first time. On a page:

- Full sentences with their verbs. A list of several things is a bulleted list.
- Explain a term with things the reader knows, the first time it appears, then an example. Never explain a term with
  two other new terms.
- Show before you tell: a concept gets a short example (code, a command), and the text says which part of it is which.
- One word for one thing: the "display" (the device on the desk; "device" only in names of the code), a "picture"
  (a still image), an "animation" (a GIF), "upload" (sending a picture or animation to the display), "conversion"
  (what a file becomes before it is sent), a "slot" (a place in the memory of the display, "device materials" in the
  official app), the "client" (`IDotMatrixClient`), a "module" (a feature of the client, like `client.clock`), the
  "terminal UI" (`idotmatrix-tui`), the "official app", the "cloud gallery", the "pixel editor". Keys are written as
  the footer of the terminal UI shows them (`space`, `enter`, `esc`, `f2`).
- Each detail has one home, by section, and the others link to it:
    - Home, How it works and Getting started: what it is, why, and one example. No edge cases.
    - Configuration: every option, what it does, its default, an example.
    - Guides: one goal from start to end; options only as far as the goal needs them.
    - Reference: everything else: every method (rendered from the docstrings), key, command line option and file.
    - Development: how to work on the code; the rest is in this file.
- Every statement is true for the code: check it there, not in this file, the README or the docstrings alone. Don't
  describe what the library might do. When the code does something odd, describe what it does, and report it as a
  bug instead of documenting the intended behavior.
- A warning goes above a command or call that can do harm, never below it. Say plainly when something deletes data
  on the display (slots, settings) or changes it for everyone who uses the display.

## Device protocol notes

What we know about the devices is collected in [`docs/DEVICE-PROTOCOL.md`](docs/DEVICE-PROTOCOL.md). Read it before
changing anything that talks to the device. **Keep it up to date**: whenever you learn something about how the devices
behave (from the decompiled app, a device test or a third party), add it there, mark how sure it is (verified / app /
claim / guess), and correct entries that turn out to be wrong. Do this in the same change as the code, and put
anything unverified into `TODO.md` as well.

The most important rules:

- Image and GIF uploads must wait for the acknowledgement of each chunk (`send_packets(wait_for_ack=True)`).
- Show photos with `ImageModule.show_image_file`. Do not reintroduce DIY mode switching in slideshows.
- All frames of a GIF need color tables of the same size (`image_utils.pad_palette`). Frames after the first hold only
  the area that changed (disposal 1). GIFs of the cloud gallery are sent as they are (`GifModule.upload_gif_data`).

## Testing

- Test classes extend `tests.TestBase`; `asyncio_mode = auto`, so write plain `async def test_*`.
- Mock the transport: `connection_manager = AsyncMock()`, then assert
  `connection_manager.send_bytes.assert_awaited_once_with(data=bytearray(b'...'), response=False)`.
- Assert exact byte payloads. A changed byte means a changed wire protocol; do not "fix" expected bytes
  without confirming against the protocol source or a real device.
- Use GIVEN / WHEN / THEN comments, as existing tests do.
- `tests/media_fixtures.py` generates pictures and animations for the conversion tests (noise, flat colors, 200+ frames,
  tiny and extreme sizes, transparency, odd durations): add a case there when a real-world file breaks something.
  `IDM_TEST_MEDIA=<folder> just test real_media_sweep_test.py` converts a local folder of real files, it is skipped otherwise.
- Tests must not need hardware or Bluetooth. To test the connection logic, use `tests.fake_device.FakeDeviceTestBase`
  (a `ConnectionManager` on a `tests.fake_transport.FakeTransport`) instead of patching `bleak`.

## Boundaries

- Ask before changing existing payload bytes, BLE UUIDs, or public method signatures: users depend on them.
- Do not add dependencies without need; update `pyproject.toml` and `poetry.lock` together (`poetry lock`).
- Do not commit `.venv/` or `.idea/`.
- `idotmatrix/fonts/` and `images/` are bundled assets; keep license files with them.
- Examples (`examples/`) hit real hardware. Do not run them in automated checks.
