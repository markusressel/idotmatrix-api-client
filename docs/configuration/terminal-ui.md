# Terminal UI

The terminal UI (`idotmatrix-tui`) takes a few arguments on the command line and reads three environment variables.
What you choose while it runs (the display, the folder, the options of the files page, the values of the controls) it
remembers in its session file. The keys are listed in the [reference](../reference/terminal-ui.md#keys).

## Command line

```shell
idotmatrix-tui [-h] [--address ADDRESS] [--choose] [--debug] [folder]
```

For example, to open a folder and connect to one display without searching:

```shell
idotmatrix-tui ~/Pictures/pixel-art --address AA:BB:CC:DD:EE:FF
```

`folder`
:   The folder the files page opens. Default: the folder that was open when the terminal UI was closed last time, or
    the current directory if there is none or it is gone. A path that is not a folder ends the program with
    `<path> is not a folder` and exit code 1.

`--address ADDRESS`
:   The Bluetooth address of the display to connect to. Default: the display of the last run. Without `--address` and
    without a display of the last run, the list of displays opens and searches. If the connection fails, the list of
    displays opens as well. The address given here is remembered as the display to connect to in the next runs, even
    when the connection fails. Only once a connection works is the display added to the list of displays (`d`). A
    mistyped address therefore stays the default and can't be forgotten with `f`: pick the right display in the list
    of displays (`d`, or `--choose`), or start once with the right `--address`. With `--choose`, the list of displays
    opens anyway and the given address is only remembered.

`--choose`
:   Opens the list of displays at the start instead of connecting to the last display, to pick another one.

`--debug`
:   Writes everything to the log file, with the Bluetooth traffic of bleak. Without it, the log holds messages from
    level INFO up, and bleak's from WARNING up. Pillow's messages are logged from WARNING up either way. Where the log
    is: see [Files](../reference/terminal-ui.md#files).

`-h`, `--help`
:   Prints the help and ends.

Without the `tui` extra, the program prints `The terminal UI needs textual: pip install 'idotmatrix-api-client[tui]'`
(with the import error) and ends with exit code 1.

## Environment variables

```shell
IDOTMATRIX_TUI_PIXELS=off idotmatrix-tui
IDOTMATRIX_TUI_CELL_ASPECT=2.2 idotmatrix-tui
```

`IDOTMATRIX_TUI_PIXELS`
:   `off`, `0`, `no` or `false` (any case) draws the preview with half blocks even if the terminal can draw real
    pixels (Kitty graphics protocol or Sixel). Any other value, or none, lets the terminal UI ask the terminal at the
    start and use real pixels where it can. See [the preview](../guides/terminal-ui.md#the-preview).

`IDOTMATRIX_TUI_CELL_ASPECT`
:   The height of a character cell of your terminal divided by its width, a number from 1 to 4: a font whose cells
    are 10 pixels wide and 22 high gives 2.2. Only the half block preview of the files and cloud pages uses it, to
    draw square pixels; the Draw page doesn't. If it is set (and in range), it wins over what the terminal reports.
    Otherwise the terminal UI asks the terminal for its size in pixels, and takes 2 if the terminal doesn't say.
    From 3 up, the preview still uses half blocks (two pixels one above the other in a cell), but each pixel is two
    columns wide. Set it when the pixels of the preview don't look square.

`XDG_CONFIG_HOME`
:   The folder of the [session file](#session-file) and the other files of the terminal UI is
    `$XDG_CONFIG_HOME/idotmatrix-tui/` when the variable is set and not empty, otherwise `~/.config/idotmatrix-tui/`.

textual reads more variables of its own (colors, the driver), see its documentation.

## Session file

The terminal UI remembers what you chose in `~/.config/idotmatrix-tui/session.json` (see `XDG_CONFIG_HOME` above). It
saves the file when you change an option, a display, a value of the controls and so on, and once more when it quits.
It holds (the
JSON key in parentheses):

- the folder of the files page (`folder`), and for up to 200 folders the file that was selected in it (`selections`);
- the display to connect to (`address`), and every display it was connected to, with its name and when it was
  connected last (`devices`; the list of displays, `d`, shows them);
- the [options of the files page](#options-of-the-files-page) (`options`, the keys are in the table there);
- the slots and the seconds per file of the last "Store in slots" dialog (`slots`, `display_time`; default: all 12
  slots, 10 seconds);
- the brightness of the bar at the bottom (`brightness`, default 100);
- the values entered on the controls page, by feature (`controls`);
- the color of the pixel editor (`draw_color`, default `#ff0000`);
- the theme (`theme`, default `nord`), chosen with "Theme" in the command palette (`:`).

!!! warning "A broken session file is replaced: keep a copy before you edit it"
    If the file is not readable JSON or not a JSON object, or `options` or `slots` has a type the terminal UI can't
    read (`options` a text, `slots` a number, for example), the terminal UI ignores the whole file, starts with the
    defaults and writes a warning to the log. It writes the defaults over the file the next time it saves (at the
    latest when it quits), so the file you edited is gone.

You can edit it while the terminal UI is closed (it writes the file again when it quits). It looks like this
(shortened):

```json
{
  "folder": "/home/me/Pictures/pixel-art",
  "address": "AA:BB:CC:DD:EE:FF",
  "options": {"colors": "auto", "max_size_kb": null, "resize_mode": "fill", "label": "none", "label_text": "",
              "label_position": "bottom-left", "image_format": "png", "palette": "auto", "shared_palette": false,
              "max_color_error": 5.0, "background": "#000000"},
  "slots": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
  "display_time": 10,
  "brightness": 100,
  "devices": [{"address": "AA:BB:CC:DD:EE:FF", "name": "IDM-123456", "last_connected": 1765900000.0}],
  "theme": "nord",
  "selections": {"/home/me/Pictures/pixel-art": {"name": "cat.gif", "index": 3}},
  "controls": {"clock": {"style": 0, "show_date": true, "hour24": true, "color": "#ffffff"}},
  "draw_color": "#ff0000"
}
```

A value that doesn't fit (an unknown value of an option, a
brightness below 5 or above 100, a display time outside 1 to 65535, a background or a
color of the pixel editor that is not a color) falls back to its
default, the rest is kept. Unknown names of options are dropped. A slot outside 0 to 11 is left out of the list of
slots; when none is left, all 12 are used.

The drawing of the pixel editor and the downloads of the cloud gallery are files of their own, see
[Files](../reference/terminal-ui.md#files).

## Options of the files page

`o` on the files page opens the options of the conversion, that is how a file is converted before it is sent (see
[Conversion and upload](../how-it-works.md#conversion-and-upload)). They apply to the preview, to `enter`, to storing
in slots, and to the animations of the cloud gallery: a label, or a "Largest GIF in KB" that an animation exceeds,
makes it converted instead of sent as it is, and then all options apply (see
[The cloud gallery](../guides/cloud-gallery.md#in-the-terminal-ui)). OK saves them in the session
file, and the preview converts the file again.

| Option in the dialog | Values | Default | Argument of the library | Key in `session.json` and its values |
|---|---|---|---|---|
| Colors | `auto`, `256`, `128`, `64`, `32`, `16` | `auto` | [`colors`](conversion.md#colors) | `colors`: the same, as text (`"64"`) |
| Largest GIF in KB | a whole number from 1, or empty | empty (no limit) | [`max_size_kb`](conversion.md#max_size_kb) | `max_size_kb`: a number, or `null` |
| Scale | `fit`, `fill`, `stretch`, `crop` | `fill` | [`resize_mode`](conversion.md#resize_mode) | `resize_mode`: the same |
| Pictures are sent as | `png`, `raw` | `png` | [`png`](conversion.md#png) | `image_format`: the same |
| Reduce to a palette | `auto`, `on`, `off` | `auto` | [`palletize`](conversion.md#palletize) | `palette`: the same |
| One palette for all frames | on, off | off | [`shared_palette`](conversion.md#shared_palette) | `shared_palette`: `true`, `false` |
| Color error auto may accept | a number from 0 to 100 | `5` | [`max_color_error`](conversion.md#max_color_error) | `max_color_error`: the same |
| Background | `#rrggbb` or a color name | `#000000` | [`background_color`](conversion.md#background_color) | `background`: the same |
| Label | `none`, `file name`, `text`, with a text and a position | `none`, `bottom-left` | [`overlay`](conversion.md#overlay) | `label`: `none`, `name` (file name), `text`; `label_text`; `label_position` |

Colors
:   How many colors a file may keep. `auto` lets each animation keep as few as still look fine (see "Color error auto
    may accept"). For a picture, `auto` and `256` are the same: it keeps its colors unless "Reduce to a palette" is
    `on`; a number below 256 reduces it to that many colors.

Largest GIF in KB
:   The most a converted animation may have. Frames are dropped first (only every second, third, fourth, sixth or
    eighth frame is kept), then colors (down to 8), until it fits. If it never fits, the smallest try is sent. Only
    for animations.

!!! warning "Scale `crop` doesn't work"
    `crop` is in the list of Scale, but no conversion knows it: with it, the preview, every upload and every storing
    in slots fail with the message `'CROP'`. Choose one of the other three.

Scale
:   How a file that doesn't have the shape of the screen is fitted: `fit` shows all of it with bars (in the
    background color), `fill` fills the screen and cuts off what sticks out, `stretch` distorts it to the screen.
    The default of the terminal UI is `fill`; the methods of the library default to `fit`, so a script shows the same
    file with bars where the terminal UI cuts it off.

Pictures are sent as
:   `png` sends a picture as a PNG file, `raw` as raw RGB data. Only for pictures shown with `enter`: pictures in the
    slots are always sent as PNG, animations as GIF.

Reduce to a palette
:   Also decides how a file is scaled: with a palette pixel by pixel, which keeps the hard edges of pixel art,
    without one smoothly, which suits photos. `auto` does that for animations and leaves pictures as they are, like
    the library. `on` reduces pictures too and scales them pixel by pixel. `off` scales animations smoothly as well;
    they still get a palette (a GIF needs one), and the GIF of pixel art can get several times as large. When Colors
    is set to a number below 256, a picture is reduced to a palette whatever this option says, but still scaled
    smoothly unless this option is `on`.

One palette for all frames
:   Gives every frame of an animation the same colors. That avoids colors that flicker from frame to frame, but can
    show bands in gradients. Only for animations.

Color error auto may accept
:   How far the colors of `auto` may drift from the original, from 0 to 100. Lower keeps more colors and makes the
    animation bigger. Only with Colors `auto`.

Background
:   The color of transparent areas and of the bars of `fit`, as `#rrggbb` or a color name like `navy`.

Label
:   A text drawn on top of every file: `file name` writes the name of the file without its extension, `text` the text
    you enter (it can't be empty). Below the list of Label are a field for that text and a list of positions:
    `top-left`, `top-center`, `top-right`, `center`, `bottom-left`, `bottom-center` or `bottom-right`.

A wrong value (a size below 1 KB, a color error outside 0 to 100, a background that is not a color) is explained in
red in the dialog, and OK does nothing until it is fixed. `esc` or Cancel leaves the options as they were.
