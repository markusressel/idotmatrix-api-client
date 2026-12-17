# The terminal UI

The terminal UI (`idotmatrix-tui`) controls the display from a terminal: it sends the pictures and animations of a
folder, stores them in the slots, and has a form for every other feature of the display, a pixel editor and the cloud
gallery. This page goes through it from the start to the last page. The first minutes are in
[First steps](../getting-started/terminal-ui.md), every key is in the [reference](../reference/terminal-ui.md#keys).

## The screen

![The terminal UI: the files of a folder, the preview as it looks on the display and the details](../images/tui.png)

Every page has the same frame:

- The **top line** names the pages with their keys (`F1 Files`, `F2 Controls`, `F3 Draw`, `F8 Cloud`; a click works
  too), then the connection (`● connected 64x64`, the name of the display when it is known, and its address) and the
  latest message. The terminal UI writes a size as width x height, so the 24x48 (48 pixels wide, 24 high) shows
  `48x24` here and on the cloud page. Messages go away after a few seconds or with the
  next key.
- The **activity line** near the bottom says what the display is doing, with a progress bar during an upload.
- The **brightness bar** sets the brightness from 5 to 100 % (drag it, or `f5` dimmer and `f6` brighter in steps
  of 5) and has a power button (`f7`) that turns the screen off and on.
- The **footer** lists the keys of the page.

`:` opens the command palette. It has most commands of the files page and of the display by name ("Go to", "Store in
slots", "Show the clock", "Brighter", ...), "Store folder and subfolders", which has no key, and "Unmark all". It also
has the commands of textual, like "Theme" to change the colors. `q` quits.

!!! note "The brightness bar shows what was set last"
    The display doesn't tell its brightness. The bar starts with the value you set in the last run, and the power
    button starts at "on". Nothing is sent until you change them.

## The display

The terminal UI connects to the display of the last run. When there is none, or it cannot connect, the list of
displays opens (`d` opens it at any time):

- It searches while it is open, in rounds of about 4 seconds, and lists every display it knows or finds: `● connected`,
  `● online` with the signal strength (it was seen in the last 12 seconds) or `○ offline`. A display that is
  connected to another device (the official app) does not advertise, so it doesn't show up.
- `enter` connects to the highlighted display, `a` takes an address you type, `f` forgets a display, `r` starts
  the search again, `esc` closes the list.

Once connected, the terminal UI reconnects by itself when the display drops the connection (out of reach, switched
off and on): the top line says `connecting` until it is back. `r` connects again by hand. Only one command runs on
the display at a time. While an upload or another command runs (`enter`, `s`, `x`, `c`, a button of the controls
page, `v` of the pixel editor), the next of those is refused with a message. The brightness, the power, the live
changes of the controls page and the pixels of the pixel editor wait until it is done and are sent then.

## Files

The files page (`f1`) lists the folders (first) and the pictures and animations of a folder: PNG, JPEG and GIF files, in
natural order (`a2` before `a10`), without hidden files. The columns are the mark, the name, the size of the file
and the upload time, which appears once the file was converted for the preview.

**Moving around.** `↑` `↓`, `pgup` `pgdn`, `home` `end` move the cursor. `enter` or `→` opens a folder, `←`,
`backspace` or `alt+↑` go to the parent folder. `g` asks for a path to go to: paste a folder, or a file to open its
folder with the file selected (quotes, `file://` and `~` are fine, a relative path starts at the current folder).
The terminal UI remembers which file was selected in each folder.

**The filter.** `/` (or `ctrl+f`) opens a field above the list; what you type keeps only the names that contain it,
in any case. `↑` `↓` still move through the list while you type, `enter` goes back to the list with the filter on,
`esc` clears and closes it.

**The preview.** A quarter second after the cursor stops on a file, it is converted with the
[options](../configuration/terminal-ui.md#options-of-the-files-page) and the screen size of the display, and the
preview shows the result; an animation plays with the durations of its frames. The details below say how many frames
and how long a loop an animation has, how many KB are sent, about how long that takes (see [Conversion and
upload](../how-it-works.md#conversion-and-upload)), and which options apply. Until a display is connected, the preview
assumes 64x64.

**Showing a file.** `enter` on a file sends it to the display: an animation as a GIF, a picture as a picture. `c`
switches the display to its clock. `esc` cancels a running upload.

**Marking.** `space` marks the file under the cursor (`✓`) and moves the cursor to the next one; `space` on a
marked file unmarks it (go back up to it first).
`shift+↑` and `shift+↓` mark the files the cursor passes. `a` marks every file of the folder (also those the filter
hides). Marks stay when you change folders, so you can collect files from several folders. `esc` unmarks all, when no
filter is open and no upload runs; on the Cloud page too (see [Cloud page](../reference/terminal-ui.md#cloud-page)).

!!! warning "Storing empties the other slots, `x` empties all"
    The dialog of `s` ticks all 12 slots the first time (later the slots you chose last). Every ticked slot is
    overwritten, and the ticked slots that get no file are emptied: store 3 files with all 12 ticked, and the other 9
    slots are emptied, also what the official app stored there. Untick the slots you want to keep (the keys are
    below). `x` deletes every slot of the display, after a confirmation.

**The slots.** `s` stores the marked files in the slots, or every file of the folder if none is marked; "Store folder
and subfolders" in the command palette takes the files below the folder as well. The dialog asks for the slots the
display may use and the seconds each file stays on the screen (1 to 65535). It opens with the cursor in the list of
slots: `↑` `↓` move, `space` (or `enter`) ticks or unticks a slot; `enter` there doesn't confirm. `tab` goes on to
the seconds, where `enter` is OK (or `tab` on to the buttons Cancel and OK). There have to be at least as many ticked
slots as files; otherwise the dialog says so in red and stores nothing. When the upload is done, the display cycles
through the files. See [Slots](slots.md) for how slots work.

Storing sends only what changed: a file that the terminal UI stored in one of the ticked slots since it connected,
with the same options and seconds, stays in its slot and is not sent again; the other files go into the other ticked
slots. The display cycles in the order of the slot numbers, so the order can then differ from the order of your
files. The terminal UI remembers what `s` and `x` put into the slots, but
not what something else did to them: the official app, or "Delete data" on the Device form (it sends the same command
as `x`, but through another part of the library, which doesn't update what the terminal UI remembers). After the
slots were changed that way, press `r` to connect again before you store: connecting again forgets what was
remembered, and every file is sent.

**Options.** `o` opens the options of the conversion: colors, the largest GIF, the scale, PNG or raw data, the
palette, the color error, the background and a label. They are explained in
[Configuration](../configuration/terminal-ui.md#options-of-the-files-page).

## Controls

The controls page (`f2`) has one form for each feature of the display: Clock, Text, Color, Effects, Countdown,
Stopwatch, Scoreboard, Eco mode, Music and Device. `↑` `↓` choose a feature on the left, `→` or `enter` go into its
form, `esc` back to the list. Stopwatch is what the library calls the chronograph; the rotation of the screen is on
the Device form.

In a form, `↑` `↓` go from field to field and to the rows of buttons, `←` `→` change the value of a field or go from
button to button. `enter` runs the first button of the form, also from a text field: the button reads "▶ Show the
clock", "▶ Show the text" and so on, the footer calls `enter` "Apply"; on a button it presses that button. A field
explains a wrong value in red under it, and nothing is sent until all are right.

- A number: type the digits, or `←` `→` (`-` `+`) for steps of 1 and `shift+←` `shift+→` (`pgdn` `pgup`) for
  steps of 10. The allowed range is shown next to it.
- A choice: `←` `→` go through the list, `space` opens all of it.
- On or off: `space`, `←` or `→` switch it.
- A color: type `#rrggbb` or an HTML color name (`tomato`, `navy`), or pick it on a color wheel: `ctrl+k` or `f4`
  opens it (its keys are in the [reference](../reference/terminal-ui.md#controls-page)).
- A list of colors (Effects): `←` `→` pick one, `space` opens the color wheel for it, `+` adds one and `-` removes
  one (2 to 7 colors).

Clock, Color, Effects and the Scoreboard are live: every valid change is sent to the display a moment later (a quarter
second, the Scoreboard a bit sooner), without `enter`. Text and Effects show a preview in the form, drawn by the
terminal UI. For Effects it is an approximation, 64x32 pixels: the top half of what a 64x64 shows. The Scoreboard is
two counters from 0 to 999 (99 on the 24x48): `↑` `↓` count, `←` `→` pick the side, `pgup` `pgdn` count by 10, `0`
resets a side and `r` both.

What you enter is saved when you send it (`enter`, a button or a live change, also when no display is connected),
and the forms show it again on the next start. The guides of the library
explain the features themselves: [Clock and timers](clock-and-timers.md), [Text](text.md),
[Colors and effects](colors-and-effects.md), [Screen settings](screen.md) (eco mode, rotation, reset) and
[Music sync](music.md).

!!! warning "Device: Reset and Delete data"
    The Device form has two buttons that ask before they run. "Reset" sends the reset command: the display goes back
    to its defaults and plays its boot animation. "Delete data" deletes all 12 slots, the same command as `x` on the
    files page; its question also speaks of resetting the display to its defaults, but it sends nothing else.

## Draw

The pixel editor (`f3`) draws on a canvas of the size of the display, pixel by pixel. When the terminal is large
enough, a pixel is two columns wide and one row high, which is square when a cell is twice as high as wide (the Draw
page doesn't use `IDOTMATRIX_TUI_CELL_ASPECT`); otherwise two pixels share a character cell.

**Drawing.** The arrows move the cursor (`shift` with an arrow moves by 8). `space` paints the pixel under the
cursor, `x` (or `del`) paints it black. `enter` puts the pen down: then every move paints, until the next `enter`.
`f` fills the area of one color around the cursor. `l` starts a line and `b` a box at the cursor (the pixel turns
yellow); move to the other end and press the same key again, `esc` cancels. `k` clears the canvas. `u` undoes and
`y` redoes, up to 100 steps.

**Colors.** `1` to `9` and `0` pick the first ten colors of the palette on the right, `[` and `]` go through all 17.
`p` picks the color under the cursor, `c` asks for any color (`#rrggbb` or a name). A click on a color of the palette
uses it.

**The mouse.** The left button paints, the right one paints black, the middle one picks the color. When two pixels
share a cell and the terminal doesn't report the position of the pointer in pixels, a click paints both pixels of
the cell; the keys are exact.

**On the display.** The editor uses the DIY mode of the display, which takes single pixels:

- Opening the page sends nothing. Live is on when the page opens the first time in a run (it keeps its state when
  you switch pages): every change of the canvas is sent at once. `a` switches it off and on. When it is off, `s`
  sends what changed since the last time.
- The first send after the page was opened (and after anything else was shown on the display) switches the display
  to the DIY mode and sends the whole canvas. With Live on, that is the first pixel you paint: the display then shows
  the drawing instead of what it showed, also instead of the cycle of the slots. The slots keep what they hold;
  whether the cycle comes back by itself has not been checked.
- `v` sends the drawing as a picture instead. That leaves the DIY mode; the next change sends everything again.

See [Drawing pixels](drawing.md) for the DIY mode in the library.

!!! warning "`q` on the Draw page loses the drawing, so does a display of another size"
    The drawing is saved only when you switch to another page. `q` on the Draw page quits without saving it: the
    next run shows the drawing from the last time you left the page.

    The canvas gets its size when the page opens the first time in a run: the size of the connected display, or
    64x64 while none is connected yet. When the size the terminal UI knows changes after that (a display of another
    size connects, also the first connection after you opened the page without one), the page starts a blank canvas
    the next time you come back to it, and leaving the page then saves the blank canvas over the drawing. So open the
    Draw page after the display is connected. Save a drawing you want to keep with `w` first; `w` overwrites a file
    of the same name without asking.

**Files.** The terminal UI keeps the drawing between runs (in `canvas.png`, see
[Files](../reference/terminal-ui.md#files)) when you leave the page. A saved drawing of another size is scaled to the
display when the page opens the first time in a run. `o` asks for the path of a picture (like `g` on the files page, a
relative path starts at the folder of the files page) and opens it: it is scaled to the canvas without smoothing, so
pixel art stays sharp. `w` asks for a file name and saves the drawing there. The field starts with the full path of
`drawing.png` in the folder of the files page; a name without an extension gets `.png`. A relative path you type
starts at the folder the terminal UI was started in, not at the folder of the files page as with `o`.

## Cloud

The cloud page (`f8`) lists the animations the vendor offers for the size of the display, shows them in a preview, sends
them and saves them into the folder of the files page. It has a guide of its own: [The cloud gallery](cloud-gallery.md).

## The preview

The files page and the cloud page show a file the way the display will show it, in one of two ways:

- **Real pixels** in terminals that support the Kitty graphics protocol or Sixel (kitty, WezTerm or foot, for
  example). The picture is enlarged by a whole number, so the pixels are square and sharp. The terminal UI asks the
  terminal when it starts.
- **Half blocks** everywhere else: each character cell shows two pixels, one above the other. The pixels are only
  square if a cell is twice as high as wide; when they look stretched, set `IDOTMATRIX_TUI_CELL_ASPECT`.

When the preview has less room than the display has pixels, it is drawn smaller and a warning below it says so:
`⚠ too small: drawn at 32x32 of 64x64 pixels, enlarge the terminal for an exact picture`. Make the terminal larger,
or use a smaller font.

`IDOTMATRIX_TUI_PIXELS=off` always uses half blocks, for a terminal that claims to support pixels but draws them
wrong. Both variables are explained in
[Configuration](../configuration/terminal-ui.md#environment-variables).

## When something goes wrong

Errors appear in red in the top line. The details are in the log file `tui.log` next to the session file; the
terminal UI prints its path (`log: ...`) before its screen opens, and you see that line again in the terminal after
quitting. Start it with `--debug` to log the Bluetooth traffic as well, see
[Command line](../configuration/terminal-ui.md#command-line).
