# Terminal UI

Everything the terminal UI (`idotmatrix-tui`) reacts to and every file it uses. How to use it:
[The terminal UI](../guides/terminal-ui.md). What the options do: [Configuration](../configuration/terminal-ui.md).

## Keys

Keys are written with the names the footer of the terminal UI uses (`esc`, `space`, `f2`); only `enter` is written
out, the footer shows it as `⏎`. A key that types into a text
field (a letter, `space`) types there instead while the field has the focus. Keys marked "hidden" work but are not
listed in the footer; a word in quotes ("List", "Apply") is the label the footer shows next to the key. The dialogs
have no footer.

### Every page

| Key | What it does |
|---|---|
| `f1` | Files page (hidden; the top line names the pages) |
| `f2` | Controls page (hidden) |
| `f3` | Draw page (hidden) |
| `f8` | Cloud page (hidden) |
| `f5` | Brightness 5 % lower, down to 5 % (hidden) |
| `f6` | Brightness 5 % higher, up to 100 % (hidden) |
| `f7` | Screen off or on (hidden) |
| `d` | The list of displays |
| `r` | Connect to the display again (not on the Cloud page, the Scoreboard or the list of displays, which use `r` themselves) |
| `:`, `ctrl+p` | Command palette: the commands by name, the theme (hidden) |
| `q`, `ctrl+q` | Quit |
| `tab`, `shift+tab` | Focus the next or previous part of the page |

The page keys do nothing while a dialog or the list of displays is open.

### Files page

| Key | What it does |
|---|---|
| `↑`, `↓`, `pgup`, `pgdn`, `home`, `end` | Move the cursor (hidden) |
| `enter` | Show the file on the display, or open the folder (hidden) |
| `→` | Open the folder (hidden) |
| `←`, `backspace`, `alt+↑` | Go to the parent folder (hidden) |
| `space` | Mark or unmark the file, move to the next one |
| `shift+↑`, `shift+↓` | Mark the file and the one the cursor moves to (hidden) |
| `a` | Mark all files of the folder |
| `s` | Store the marked files, or all files of the folder, in the slots |
| `o` | Options of the conversion |
| `c` | Show the clock |
| `x` | Delete all slots, after a confirmation |
| `/`, `ctrl+f` | Filter the list by name |
| `g` | Go to a folder or file by its path |
| `esc` | Close the filter; else cancel the running upload; else unmark all files |

In the filter field: typing filters, `↑` `↓` `pgup` `pgdn` move the cursor of the list, `enter` goes back to the
list, `backspace` in the empty field and `esc` close the filter.

On the other pages, `esc` cancels the running upload and leaves the filter and the marks of the files page as they
are. On the Controls and Draw pages it does that only when it has nothing else to do there, see
[Controls page](#controls-page) and [Draw page](#draw-page).

### List of displays

| Key | What it does |
|---|---|
| `↑`, `↓` | Choose a display (hidden) |
| `enter` | Connect to it (hidden) |
| `r` | Search again |
| `a` | Type an address; `enter` connects to it |
| `f` | Forget the display |
| `esc` | Close the address field, or the list |

### Dialogs

| Key | What it does |
|---|---|
| `enter` | In a text field: OK. On a button: press it. In the slot list: see `space` |
| `esc` | Cancel |
| `tab`, `shift+tab` | Next or previous field |
| `space`, `enter` | In the slot list of "Store in slots": tick or untick a slot |

### Controls page

| Key | What it does |
|---|---|
| `↑`, `↓` | In the list: choose a feature. In a form: next or previous field or row of buttons (hidden) |
| `→` | In the list: go into the form (hidden) |
| `esc` | In a form: back to the list ("List"). In the list: cancel the running upload |
| `enter` | In the list: go into the form. In a form: run the first button ("Apply"); on a button: press it |
| `ctrl+j`, `ctrl+enter` | Run the first button (hidden) |
| `←`, `→` | On a button: the previous or next button of the row (hidden) |

The fields of a form:

| Field | Keys |
|---|---|
| Number | digits type it, `backspace` deletes a digit; 1 lower: `←`, `-`, `shift+↓`; 1 higher: `→`, `+`, `=`, `shift+↑`; 10 lower: `shift+←`, `pgdn`; 10 higher: `shift+→`, `pgup` |
| Choice | `←` `→` previous or next, `space` opens the list (`↑` `↓`, `enter`, `esc`) |
| On or off | `space`, `←` or `→` switch it |
| Color | typing, `ctrl+k` or `f4` opens the color wheel |
| List of colors | `←` `→` choose a color, `space` opens the color wheel for it, `+` or `=` adds one, `-` or `del` removes it |

The color wheel: `←` `→` turn the hue (with `shift` six times as far), `↑` `↓` change the saturation, `pgup` or `+`
lighter, `pgdn` or `-` darker, typing a code or a color name in its field and `enter` there takes it, `esc` cancels.

The Scoreboard:

| Key | What it does |
|---|---|
| `↑`, `+`, `=` | +1 |
| `↓`, `-` | -1 |
| `pgup`, `pgdn` | +10, -10 (hidden) |
| `←`, `→`, `tab`, `shift+tab` | The other side (hidden) |
| `0`, `del` | Reset this side |
| `r` | Reset both |

### Draw page

| Key | What it does |
|---|---|
| `↑`, `↓`, `←`, `→` | Move the cursor (hidden) |
| `shift+↑`, `shift+↓`, `shift+←`, `shift+→` | Move the cursor by 8 pixels (hidden) |
| `space` | Paint the pixel |
| `enter` | Pen down or up: while it is down, moving paints |
| `x`, `del` | Paint the pixel black ("Erase") |
| `f` | Fill the area of one color around the cursor |
| `l` | Line: the first press sets one end, the second draws to the cursor |
| `b` | Box: the first press sets one corner, the second draws the outline to the cursor |
| `esc` | Cancel a line or box; without one, cancel the running upload (hidden) |
| `p` | Pick the color under the cursor |
| `c` | Enter any color |
| `1` … `9`, `0` | Colors 1 to 10 of the palette (hidden) |
| `[`, `]` | Previous or next color of the palette (hidden) |
| `u`, `y` | Undo, redo (up to 100 steps) |
| `k` | Clear the canvas |
| `a` | Live on or off: send every change at once |
| `s` | Send the changes to the display |
| `v` | Show the drawing on the display as a picture |
| `o` | Open a picture |
| `w` | Save the drawing as PNG |

### Cloud page

| Key | What it does |
|---|---|
| `↑`, `↓` | Choose a category or an animation (hidden) |
| `←`, `→` | Go to the categories or to the animations (hidden) |
| `enter` | In the categories: go to the animations. In the animations: show it on the display (hidden) |
| `s` | Save the animation into the folder of the files page; asks before it replaces a file |
| `n`, `p` | Next or previous page of the list |
| `pgdn`, `pgup` | Next or previous page, in the list of animations (hidden) |
| `r` | Load the list again (hidden) |
| `esc` | Cancel the running upload ("Cancel") |


### Mouse

- A click on a page in the top line shows it.
- The brightness bar can be clicked and dragged; the power button switches the screen.
- Draw page: the left button paints, the right one paints black, the middle one picks the color; a click on a color of
  the palette uses it.
- Controls page: a click on a choice opens the list, on a toggle switches it, on the circle of a color opens the color
  wheel; the mouse wheel changes a number. On the Scoreboard a click selects a side, a click on `▼ -1` or `▲ +1`
  counts, the mouse wheel counts, the right button resets the side.

## Command line

```shell
idotmatrix-tui [-h] [--address ADDRESS] [--choose] [--debug] [folder]
```

| Argument | Default |
|---|---|
| [`folder`](../configuration/terminal-ui.md#command-line) | the folder of the last run, or the current directory |
| [`--address ADDRESS`](../configuration/terminal-ui.md#command-line) | the display of the last run, or the list of displays |
| [`--choose`](../configuration/terminal-ui.md#command-line) | off: connect to the last display |
| [`--debug`](../configuration/terminal-ui.md#command-line) | off: log from INFO, bleak from WARNING |
| `-h`, `--help` | |

Exit code 1: the `tui` extra is not installed, or `folder` is not a folder.

## Environment variables

| Variable | Values | Default |
|---|---|---|
| [`IDOTMATRIX_TUI_PIXELS`](../configuration/terminal-ui.md#environment-variables) | `off`, `0`, `no`, `false`: half blocks only | real pixels if the terminal supports them |
| [`IDOTMATRIX_TUI_CELL_ASPECT`](../configuration/terminal-ui.md#environment-variables) | 1 to 4: cell height / width | what the terminal reports, else 2 |
| [`XDG_CONFIG_HOME`](../configuration/terminal-ui.md#environment-variables) | a folder | `~/.config` |

## Files

All files are in `$XDG_CONFIG_HOME/idotmatrix-tui/` when that variable is set and not empty, otherwise in
`~/.config/idotmatrix-tui/`.

| File | What it is |
|---|---|
| `session.json` | What the terminal UI remembers between runs, see [Session file](../configuration/terminal-ui.md#session-file) |
| `session.json.broken` | A copy of a session file the terminal UI couldn't read, made before the defaults are saved over it |
| `canvas.png` | The drawing of the pixel editor, written when you leave the Draw page and when the terminal UI quits, read when the page opens the first time |
| `cloud/<width>x<height>/<category>/cloud-<id>.<format>` | Animations downloaded from the cloud gallery, by screen size (width x height: `48x24` for the 24x48) and category (`Daily`, `Holidays`, `Emoji`, `Creative`, `Business`; `All` for the 24x48, which has one generic list). A `.part` file next to one is a download that is being written |
| `tui.log`, `tui.log.1` | The log. At 1 MB it moves to `tui.log.1` (the one before is deleted) and a new one starts. Its path is printed (`log: ...`) before the screen of the terminal UI opens; you see it again after quitting |

The terminal UI also writes where you tell it to: `w` on the Draw page saves a PNG (default `drawing.png` in the
folder of the files page), `s` on the Cloud page copies an animation into the folder of the files page.
