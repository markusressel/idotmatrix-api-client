# First steps with the terminal UI

The terminal UI (`idotmatrix-tui`) is the quickest way to try your display: it lists the pictures and animations of a
folder, shows how each one will look on the display, and sends it with one key. It also has a page with a form for
most other features of the display (not the alarms), a pixel editor and the cloud gallery of the vendor.

![The terminal UI: the files of a folder, the preview as it looks on the display and the details](../images/tui.png)

## Install

The terminal UI needs the `tui` extra, which adds [textual](https://textual.textualize.io/) and textual-image:

```shell
pip install 'idotmatrix-api-client[tui]'
```

Without the extra, `idotmatrix-tui --help` works, but starting the terminal UI only prints what to install. The
library itself never needs the extra, see [Install](install.md).

## Start it

Give it a folder with pictures (PNG, JPEG) or animations (GIF). The terminal UI lists only files that end in `.png`,
`.jpg`, `.jpeg` or `.gif`; other files (WebP, for example) don't show up, although the library can convert them:

```shell
idotmatrix-tui ~/Pictures/pixel-art
```

On the first start it knows no display yet, so it opens the list of displays and searches for them. Every display
that is switched on and not connected to another device (the official app on your phone, for example) shows up with
its signal strength. Highlight yours and press `enter`. The terminal UI connects, and from then on it connects to this
display by itself on every start. If the list stays empty, check Bluetooth (see [Bluetooth](install.md#bluetooth))
and close the official app.

The line at the top shows the connection: `● connected 64x64`, the name of the display (when it is known) and its
address. The size is the screen size the display reported (how it is written: see
[The screen](../guides/terminal-ui.md#the-screen)); the preview uses it.

## Show a file

The terminal UI has four pages; the line at the top names them with their keys (`F1 Files`, `F2 Controls`, `F3 Draw`,
`F8 Cloud`). It starts on the files page, which lists the folders and files of the folder. Move with `↑` and `↓`. A
quarter second after the cursor stops on a file, the preview on the right shows it the way the display will show it:
scaled to the screen, with the colors it will have. The details below the preview say how many KB are sent and about
how long the upload takes.

Press `enter` to show the file on the display. A progress bar near the bottom shows how far the upload is, and `esc`
cancels it. `enter` on a folder opens it, `←` goes back up.

## Store files in the slots

The display can keep up to 12 pictures and animations in its own memory, the slots, and cycle through them without a
connection (see [Slots](../how-it-works.md#slots)). To fill them:

1. Press `space` on each file you want, at most 12. A `✓` marks it, and the cursor moves to the next file. Without
   marked files, `s` takes every file of the folder, and a folder with more than 12 files can't be stored that way.

    !!! warning "Storing empties the other slots"
        The dialog of the next step ticks all 12 slots the first time, and every ticked slot that gets no file is
        emptied, also what the official app stored there. Untick the slots you want to keep; how, see
        [The slots](../guides/terminal-ui.md#files) in the guide.

2. Press `s`, choose the slots and the seconds each file stays on the screen in the dialog, and confirm it.

When the upload is done, the display cycles through the files on its own, also after the terminal UI is closed.

`q` quits. The drawing of the Draw page is kept for the next run, see [Draw](../guides/terminal-ui.md#draw).

## Next

- [The terminal UI](../guides/terminal-ui.md): every page, from the controls to the pixel editor.
- [Configuration of the terminal UI](../configuration/terminal-ui.md): the command line, the options of the files
  page (`o`) and what is remembered between runs.
- [Keys](../reference/terminal-ui.md#keys): every key of every page.
