# Slots

The display has 12 slots, numbered 0 to 11: places in its memory that each hold one picture or animation (the
official app calls them "device materials"). The display cycles through the filled slots on its own, in the order of
the slot numbers, and shows each item for its display time. Once the items are stored, no Bluetooth traffic is needed:
the show goes on without the computer, and there is no wait for an upload between two items.

This guide stores files in slots, changes them, and deletes them. The examples assume a connected `client` that knows
the size of the screen, as in [Pictures and animations](pictures.md).

## Store files

!!! warning "Overwrites and deletes slots"
    `store` overwrites the slots it fills, and by default it deletes the allowed slots that get no file, also items
    that the official app or another program stored there. Without `slots`, all 12 slots are allowed: on a new client,
    a `store` of 3 files without `slots` empties slots 3 to 11. Pass `slots` to keep the others, see
    [Use only some slots](#use-only-some-slots). Every `store` call on this page works this way. A typo in
    `background_color` or `max_size_kb` empties those slots too and then stops with a `ValueError`, see
    [When a call fails](#when-a-call-fails).

```python
slots = await client.materials.store(["cat.gif", "photo.jpg", "dog.gif"], display_time=30)
print(slots)  # e.g. [0, 1, 2]: the slot of each file
```

`store` converts each file, sends it into a slot, and returns the slot of each file, in the order of the files. Then
the display shows each item for 30 seconds, one after another, and starts again.

Showing something right away (a picture without `slot`, the clock, a color) replaces the cycle on the screen, see
[What the display shows](../how-it-works.md#what-the-display-shows). Whether the display goes back to the cycle by
itself after that has not been checked, and there is no known command that pauses the cycle while keeping the items:
to stop it for good, [delete the slots](#delete-slots).

- An animated GIF, PNG or WebP file is stored as an animation, every other file as a picture, converted like
  [Pictures and animations](pictures.md) describes. The options of the conversion are the same, e.g.
  [`max_size_kb`](../configuration/conversion.md#max_size_kb) or [`colors`](../configuration/conversion.md#colors),
  and apply to every file. With `colors="auto"`, pictures keep 256 colors.
- `display_time` is the time in seconds each item stays on screen, from 1 to 65535. It defaults to 5 and is the same for
  all files of one call.
- One file goes into one slot. More files than slots raise a `ValueError`, before anything is sent.
- [`overlay`](../configuration/conversion.md#overlay) labels the files: a `TextOverlay` for all of them, or a function
  that gets the path of a file and returns its `TextOverlay` (or `None`):

```python
from pathlib import Path

from idotmatrix.util.overlay import TextOverlay

await client.materials.store(
    ["cat.gif", "dog.gif"],
    overlay=lambda path: TextOverlay(Path(path).stem),
)
```

## Use only some slots

```python
await client.materials.store(["a.gif", "b.png", "c.gif"], slots=[1, 2, 3], display_time=30)
```

With `slots`, `store` only writes and deletes these slots, the others keep what they hold. `slots` must not be empty
and must not contain a slot twice.

`store` also takes `clear_unused`, which is `True` by default: it deletes the allowed slots that get no file. With
`clear_unused=False`, `store` deletes nothing: the slots of the list that get
no file keep what they hold, and keep cycling.

## What is sent again

`client.materials` remembers what it stored in which slot, as long as the client lives. When you call `store` again,
only what is new is sent:

- A file that is in one of the allowed slots already stays there and costs nothing, also when the order of the files
  changed. "Already" means the same content of the file and the same options, `display_time` and `overlay` included.
- The other files go into the remaining allowed slots, which are overwritten. An upload into a slot replaces what was
  in it.
- With `clear_unused` (the default), the allowed slots that get no file are deleted, so nothing old keeps cycling.

```python
await client.materials.store(["a.gif", "b.png", "c.gif"], slots=[1, 2, 3])
# later: b.png stays in slot 2, d.gif replaces a.gif in slot 1, slot 3 is deleted
await client.materials.store(["b.png", "d.gif"], slots=[1, 2, 3])
```

The display also skips an upload of an item it holds already (same data, same display time), even when it is stored
in another slot: it answers after the first chunk and the rest is skipped (see
[Conversion and upload](../how-it-works.md#conversion-and-upload)), and the new slot holds the item as well. Such an
upload is fast even for a large animation. That is why a new program, whose client remembers nothing yet, gets through a
`store` of the same files quickly.

## Keep the order

The display cycles in the order of the slots, not in the order of the files. By default, `store` leaves an item that is
stored already in its slot and puts the new files into the free slots, so the files of a second call can end up in
another order than the list. The returned list tells where each file went. With `keep_order=True`, the files go into the allowed slots in the order of the slot numbers, so the cycle shows
them in the order of the list:

```python
await client.materials.store(["first.gif", "second.png", "third.gif"], slots=[4, 5, 6], keep_order=True)
```

This can send files again that were stored already: writing a slot replaces the item in it, so moving an item means
sending it again (fast, see above).

## When something else changed the slots

`client.materials` only knows what it stored itself. When the official app, another program, or another call changed
the slots, pass `verify=True`: `store` then does not trust its memory of which file is in which slot, and sends every file
again, into the allowed slots in the order of the slot numbers. Items the display holds already are fast (see
[What is sent again](#what-is-sent-again)).

`verify=True` still trusts one part of the memory, which is a bug: a slot that `client.materials` emptied itself (with
`clear` or an earlier `store`) is still believed empty. If that slot gets no file, it is not deleted, even when
something else filled it since, and that item keeps cycling. Delete such slots with `client.materials.clear(...)`
first.

```python
await client.materials.store(["a.gif", "b.png"], slots=[1, 2], verify=True)
```

This is also needed after the calls below that write or delete slots without `client.materials`, because they do not
tell it.

## Store a single file

`show_image_file` and `upload_gif_file` store a file in a slot instead of showing it, when you pass `slot`:

```python
await client.image.show_image_file("photo.jpg", slot=3, display_time=30)
await client.gif.upload_gif_file("animation.gif", slot=4, display_time=10)
```

`show_image_data` and `upload_gif_data` take `slot` and `display_time` as well, see
[`slot`](../configuration/conversion.md#slot) and [`display_time`](../configuration/conversion.md#display_time). Such a
file replaces what is in the slot. `client.materials` does not learn about it, so pass `verify=True` to the next
`store` that uses this slot. If `client.materials` had emptied that slot before and the next `store` gives it no file,
`verify=True` is not enough (the bug above): the file stays and keeps cycling.

Storing the same item in two slots makes the display show it twice in the cycle. Whether the display switches to the
cycle at once after such an upload, or keeps showing what it showed, was not recorded.

## Follow the progress

The `progress` function of `store` gets four numbers: the number of the file, the number of files, and the chunks of
that file the display acknowledged so far and in total:

```python
def show_progress(file: int, files: int, done: int, total: int) -> None:
    print(f"file {file}/{files}: {done}/{total} chunks")


await client.materials.store(["a.gif", "b.gif"], slots=[0, 1], progress=show_progress)
```

It runs on the event loop and must not block. When it is called, how a file that is in its slot already is reported,
and what an error in it does, is described at [`progress`](../configuration/conversion.md#progress).

## Delete slots

!!! warning "Deletes stored items"
    The calls below delete the items in the slots of the display. They cannot be restored, only uploaded again.

```python
await client.materials.clear([1, 2, 3])  # slots 1, 2 and 3
await client.materials.clear()           # all 12 slots
```

`clear` deletes the given slots (all of them without an argument) and leaves the others alone. It also remembers
that these slots are empty now: the files that were in them no longer count as stored, so the next `store` sends
them again instead of skipping them.

`client.gif.clear_storage()` and `client.system.delete_device_data()` delete all 12 slots too, but do not tell
`client.materials`; use `clear` instead, see [Delete the slots](screen.md#delete-the-slots).

`store` with an empty list of files does nothing and deletes nothing.

## When a call fails

`store` checks `slots`, `display_time` and `colors` first and raises a `ValueError` before anything is sent. The rest
happens in this order: each file is read (a missing file raises here, before anything is sent), the unused slots are
deleted, then the files are sent one after another. An error of an upload stops `store` there: the files before it are
stored, the slot of the failed one is unknown to `client.materials` (the next `store` sends it again), the files after
it are not sent.

An invalid [`max_size_kb`](../configuration/conversion.md#max_size_kb) or
[`background_color`](../configuration/conversion.md#background_color) is not checked up front, which is a bug: the
`ValueError` comes when the first file that uses it is converted, after the unused slots were deleted. For
`max_size_kb` that is the first animation, so the files before it are sent already; with pictures only, an invalid
`max_size_kb` is ignored.

## Next steps

- What the display does with slots, in short: [Slots in How it works](../how-it-works.md#slots).
- Every option of `store`: [`MaterialsModule`](../reference/api/modules.md#idotmatrix.modules.materials.MaterialsModule).
