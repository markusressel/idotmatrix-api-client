# The cloud gallery

The official app has a gallery of animations that the vendor of the display keeps on a server: the cloud gallery.
There are lists for the screen sizes 16x16, 32x32 and 64x64, each in five categories (Daily, Holidays, Emoji,
Creative, Business). Each animation of these lists is a GIF made for that screen, so it can be sent as it is,
without a conversion, and is smaller that way than a converted file. The 24x48 has no lists of its own (see below).

The terminal UI shows the gallery on its cloud page (`f8`); from code, `idotmatrix.util.cloud_gallery` lists and
downloads the animations.

!!! note "The server is the vendor's"
    The gallery is the vendor's content on the vendor's server, made for trying things on your own display. Both the
    terminal UI and `cloud_gallery` keep at least one second between two requests and download an animation only once
    into a folder: the terminal UI keeps one folder per screen size and category, so an animation that is in two
    categories is downloaded twice. Please keep it that way in your own code. How the API works is described in the
    [device protocol notes](../DEVICE-PROTOCOL.md), section "Cloud gallery of the app".

## In the terminal UI

Press `f8`. The page has the categories on the left, the animations of the chosen category in the middle and a
preview on the right. The list is the one for the screen size of the connected display (64x64 until one is
connected). A 24x48 gets one generic list, the same in all five categories, and the page says
`No list for 48x24, this is the generic one.`; an animation of that list that doesn't fit the screen is converted
before it is sent.

!!! warning "`s` overwrites a file of the same name"
    Saving copies the animation over a file of the same name (`cloud-<id>.gif`) that is already in the folder of
    the files page, without asking.

- `↑` `↓` choose a category, `→` (or `enter`) goes to its animations, `←` back to the categories.
- A page of the list has 20 animations. `n` and `p` (or `pgdn` and `pgup`) turn the pages; the title of the list says
  which page of how many it is.
- When the cursor stays on an animation, the terminal UI downloads that one animation without a key, and the
  preview plays it the way it looks on the display. The list then shows its size and the upload time. Requests to
  the server are at least one second apart; while a download waits for its turn, the preview counts down, and moving
  on before that cancels the download.
- `enter` shows the highlighted animation on the display. It is sent as it is when it fits the display (see below),
  otherwise it is converted with the [options of the files
  page](../configuration/terminal-ui.md#options-of-the-files-page), like a file. A message says `Showing
  cloud-1234.gif as it is` in the first case.
- `s` saves the animation as `cloud-<id>.gif` into the folder of the files page (the name ends in the format the
  server gives; all animations of the gallery seen so far are GIFs, and the files page lists only `.png`, `.jpg`,
  `.jpeg` and `.gif`). The files page has no key to read the folder again: it lists the file once you go to another
  folder and back (`←`, then `enter` on the folder), or type and clear a filter.
- `r` loads the list again, for example after the server could not be reached.
- `esc` cancels a running upload, but with no upload running it unmarks the files you marked on the files page; see
  [Cloud page](../reference/terminal-ui.md#cloud-page).

An animation that fits the screen is sent as it is, whatever the options of the files page say, unless they ask
for a label, or "Largest GIF in KB" is set and the animation is larger; then it is converted with all the options.
Downloads are kept in a folder per screen size and category, for example `cloud/64x64/Daily/` in the folder of the
session file (see [Files](../reference/terminal-ui.md#files)); an animation in that folder is not downloaded again.
The lists are loaded again on every start.

## From code

`list_items` reads one page of a category, `download` saves an animation into a folder and returns its path:

```python
import asyncio
from pathlib import Path

from idotmatrix.util import cloud_gallery


async def main():
    # the first value of a category is the name the server knows: "日常" is Daily
    category, title = cloud_gallery.CATEGORIES[0]
    page = await asyncio.to_thread(cloud_gallery.list_items, category, 64, 64)
    print(f"{title}: page {page.page} of {page.total_pages}, {page.total_count} animations")

    item = page.items[0]
    path = await asyncio.to_thread(cloud_gallery.download, item, Path("gallery"))
    print(path)  # gallery/cloud-1234.gif


asyncio.run(main())
```

The functions block while they wait for the server, so async code calls them with `asyncio.to_thread`, as above.
`list_items(category, width, height, page=1, count=20)` takes:

- `category`: the first value of an entry of `CATEGORIES`: `日常` (Daily), `节日` (Holidays), `表情` (Emoji), `创意`
  (Creative) or `商业` (Business).
- `width` and `height`: the screen size. The sizes in `LIST_SIZES` (16x16, 32x32, 64x64, and 32x8 and 64x16, two sizes
  the server has lists for although no display of this library has them) have their own lists. Every other size, also
  the 24x48 (48 wide, 24 high), gets one generic list, the same for all five categories.
- `page`: from 1. `count`: the animations per page.

It returns a `CloudPage` with `items` (a list of `CloudItem`), `page`, `total_pages` and `total_count`. A `CloudItem`
has the `file_id`, the `url`, the `format` (usually `gif`), the `width` and `height`, the `category` and the date it was
`uploaded`; `file_name` is `cloud-<file_id>.<format>`.

`download(item, folder)` saves the file as `folder/<file_name>`, creating the folder, and returns the path. A file
that is already there is not downloaded again. `cached(item, folder)` returns that path without a request, or `None`
if the animation was not downloaded yet. The server doesn't serve the GIF itself but a text made from it (Base64,
reversed, padded); `download` stores the decoded GIF, and `cached` decodes a file that an older version stored that
way.

`list_items` raises `CloudError` when the server cannot be reached (it waits 30 seconds for it), answers with an
error, or sends an answer it cannot read. `download` raises `CloudError` when the server cannot be reached (30
seconds as well), or the file is empty, larger than 20 MB or not a picture, also after decoding.

**The rate limit.** All requests of a program (lists and downloads, from every thread) are at least one second apart
(`MIN_REQUEST_INTERVAL_SECONDS`): a call that comes too early waits for its turn. `seconds_until_next_request()` says
how long the next request would wait, for example to show a countdown. Two downloads of the same file at once wait for
each other, and the second gets the file of the first.

## Send an animation as it is

The official app sends the animations of the gallery unchanged, and so can you: `GifModule.upload_gif_data` sends the
bytes of a GIF without converting it. `conversion.can_send_as_is` checks first that the GIF has the size of the
screen and the layout the display needs (every frame has a color table of the same size and lies inside the
screen); if it doesn't, convert it like any other file:

```python
from idotmatrix.util.conversion import can_send_as_is

# client: a connected IDotMatrixClient, path: an animation from cloud_gallery.download
data = path.read_bytes()
if can_send_as_is(data, client.screen_size):
    await client.gif.upload_gif_data(data)
else:
    await client.gif.upload_gif_file(path)
```

`can_send_as_is(data, screen_size, max_size_kb=None)` also returns `False` for a GIF larger than `max_size_kb`, as
converting it can make it smaller. `upload_gif_data` raises `ValueError` for a GIF that doesn't fit the screen, and
stores it in a slot with `slot=` (see [Slots](slots.md)). How files are converted otherwise:
[Pictures and animations](pictures.md).
