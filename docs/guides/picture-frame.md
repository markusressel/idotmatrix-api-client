# Digital picture frame

`DigitalPictureFrame` turns the display into a picture frame: it shows the pictures and animations of a list or of
folders one after another, notices new and deleted files in watched folders, and gets through a lost connection on its
own. This guide sets one up from start to end.

## A slideshow of a folder

```python
import asyncio
import signal

from idotmatrix import IDotMatrixClient, ScreenSize
from idotmatrix.apps.digital_picture_frame import DigitalPictureFrame
from idotmatrix.util.image_utils import ResizeMode


async def main():
    client = IDotMatrixClient(screen_size=ScreenSize.SIZE_64x64, install_signal_handlers=False)
    frame = DigitalPictureFrame(
        device_client=client,
        resize_mode=ResizeMode.FILL,
        interval_seconds=60,
        shuffle_images=True,
    )
    frame.watch_folders(["/home/me/pictures/frame"], recursive=True)

    # stop on Ctrl+C and on SIGTERM
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    await frame.start_slideshow()
    await stop.wait()
    await frame.stop_slideshow()


asyncio.run(main())
```

What the parts do:

- `DigitalPictureFrame(device_client=client, ...)` takes over the client: it turns on
  [`set_auto_reconnect`](../configuration/index.md#set_auto_reconnect) and a
  [heartbeat](../configuration/index.md#set_heartbeat) of 60 s, see [Reconnecting](#reconnecting).
- `watch_folders` adds the files that are in the folder now and watches it for changes, see
  [Folders](#folders).
- `start_slideshow()` starts the slideshow in a task of its own and returns that task right away. The script does not
  call `connect`: the first command of the slideshow connects the client.
- `stop_slideshow()` stops it and the watchers of the folders, shows the clock (without the date) and closes the
  connection.

The slideshow has no signal handling of its own: the program decides how it ends, and calls `stop_slideshow()`.
`install_signal_handlers=False` leaves Ctrl+C and SIGTERM to the handlers of the script, see
[`install_signal_handlers`](../configuration/index.md#install_signal_handlers). The script
[`examples/example_digital_picture_frame.py`](https://github.com/markusressel/idotmatrix-api-client/blob/main/examples/example_digital_picture_frame.py)
does the same with handlers of its own.

## What is shown

When the slideshow starts, it asks the display for the size of its screen if the client does not know it, and shows a
black screen. Then it shows one item after another:

- A picture is sent with [`show_image_file`](pictures.md#show-a-photo), an animation with
  [`upload_gif_file`](pictures.md#show-an-animation), with the `resize_mode` of the frame. An animation added as a
  `PictureFrameGif` also gets its `duration_per_frame_in_ms` (see [Which files](#which-files)); all other options of
  the conversion keep their defaults. After an animation the frame waits 3 s more, to give the display time.
- After each item it waits `interval_seconds` (30 by default; 0 or less raises a `ValueError`) before the next one. The wait starts when the upload is
  done, so an item stays on screen for the upload time of the next one plus the interval.
- After the last item it starts again with the first. With `shuffle_images=True`, the list is shuffled at the start of
  each round.
- With only one item, it is sent once, and again only when its file was changed since.
- With no items, the screen stays black until files arrive.

Every change is an upload, so the computer has to stay connected. To let the display cycle through up to 12 items on
its own, store them in [slots](slots.md) instead.

```python
frame.set_interval(120)  # from the next item on; 0 or less raises a ValueError
```

`start_slideshow(interval=...)` sets the interval as well; without it, the slideshow keeps the current interval.

## Which files

A list of files decides by the type of each entry:

```python
from idotmatrix.apps.digital_picture_frame import PictureFrameGif, PictureFrameImage

frame = DigitalPictureFrame(
    device_client=client,
    images=["cat.jpg", "dance.gif", PictureFrameImage("sprite.png"), PictureFrameGif("loop.gif")],
)
```

- `PictureFrameImage(path)` is shown as a picture, `PictureFrameGif(path)` as an animation.
- A path (a `str` or a `Path`) is shown as an animation if the file has more than one frame (an animated GIF, PNG or
  WebP file), and as a picture otherwise, as [`is_animated`](pictures.md#which-files-work) decides. The frame looks at
  the file each time it shows it. Any file that Pillow can read works. A file that cannot be read is taken as an
  animation if it ends in `.gif`, and as a picture otherwise.
- `PictureFrameGif` has an attribute `duration_per_frame_in_ms`, `None` by default (each frame keeps its duration). Set
  it to play an animation at another speed.

Folders take the files that end in `.png`, `.apng`, `.jpg`, `.jpeg`, `.gif`, `.webp` or `.avif`, in any case, and
add each as a path (a `Path`), so it is shown as a picture or an animation by its content, as above. Other files are left
out.

The frame keeps a copy of the list you pass in as `images`, in its attribute `images`: it adds and removes entries
there, and your list stays as it is.

## Folders

```python
frame.add_folder("/home/me/pictures/frame")                  # the files that are there now
frame.watch_folder("/home/me/pictures/new", recursive=True)  # only files that arrive from now on
frame.watch_folders(["/home/me/pictures/frame"])             # both, for each folder of the list
```

- `add_folder(folder, recursive=False)` adds the files that are in the folder now. A folder that does not exist raises
  a `ValueError`.
- `watch_folder(folder, recursive=False, observer_type=...)` watches the folder: a new file is added at the end of the
  list, a deleted one is removed, a renamed one is removed and added again under its new name. A file renamed to a name
  the frame does not take (e.g. `a.jpg.bak`) is removed, one renamed from such a name (e.g. `a.jpg.part`) is added. It
  does not add the files that are there already.
- `watch_folders(folders, recursive=False, observer_type=...)` does both for each folder. `folders` has to be a `list`,
  anything else raises a `ValueError`.
- `recursive=True` includes the subfolders.

A changed file needs nothing: each item is read from disk again whenever it is shown. The only item of a list is sent
again in the next round after its file was changed (see [What is shown](#what-is-shown)). A file that is gone by then is
removed from the list; a file that cannot be shown for another reason (e.g. one that is still being copied) is skipped,
logged, and tried again in the next round.

A folder is watched in one of two ways:

- inotify: Linux tells the frame about each change at once. It only exists on Linux, and it only sees the changes made
  on this machine: on a network share or a FUSE file system (e.g. sshfs or rclone), a file that another machine adds is
  not noticed.
- polling: the frame looks at the folder regularly and compares it with what it saw before. This works on every
  system and file system.

`observer_type` (a `FileObserverType` from `idotmatrix.apps.digital_picture_frame`) picks the way. Its default,
`FileObserverType.AUTO`, picks one for each folder:

- polling on macOS and Windows, which have no inotify.
- polling for a folder on a network or FUSE file system: nfs, cifs (SMB), 9p, virtiofs, ceph, glusterfs, afs and the
  like, and every `fuse.*` type. The frame finds the type in the mount table of Linux (`/proc/self/mountinfo`), after
  following symlinks. When it cannot find it, it takes inotify.
- polling when inotify fails to start, e.g. because the limit of inotify watches of the system is reached. This is
  logged as a warning.
- inotify everywhere else.

The log says at info level which way each folder got and why, e.g.
`Watching folder /mnt/nas/photos with polling: its file system is nfs4, where inotify misses changes made elsewhere`.

Choose a way yourself when the automatic choice is wrong for a folder:

- `observer_type=FileObserverType.POLLING` for a folder whose changes inotify misses although the frame does not know
  it, e.g. a file system that is shared in a way the frame does not recognize.
- `observer_type=FileObserverType.INOTIFY` for a network share that only this machine changes: inotify reports the
  changes at once and does not read the folder over the network again and again. It raises an `ImportError` on macOS
  and Windows, and an `OSError` when inotify fails to start.

The watchers run in threads of their own and hand each change to the event loop, so the list only changes between two
steps of the slideshow. `stop_slideshow()` stops the watchers; to watch the folders again, call `watch_folder` again.

## Change the list by hand

```python
frame.add_image("new.jpg")
frame.remove_image("new.jpg")
await frame.next()       # show the next item now
frame.shuffle_images()   # shuffle the list now
```

- `remove_image` compares the entry with what was added: an entry added as a `str` is found by the same `str`, one
  added from a folder (a `Path`) by the same `Path`.
- `next()` shows the next item right away. The running slideshow keeps its own timing, so the next automatic change
  can follow soon after.

## Reconnecting

The frame is made to run for days. When it is created, it turns on
[`set_auto_reconnect`](../configuration/index.md#set_auto_reconnect) and a
[heartbeat](../configuration/index.md#set_heartbeat) of 60 s on the client: a display that was switched off or went out
of range is noticed within about a minute, and the client tries to connect again: first after 5 s, then the wait doubles with
each failed try (10 s, 20 s, 40 s) up to 60 s, and stays at 60 s.

- While the connection is lost, the slideshow pauses. When it is back, the slideshow goes on with the next item, and
  sends it even if it is the one that was shown before.
- An error in an item (e.g. an upload the display did not acknowledge) is logged, and the slideshow goes on with the
  next item after the interval.
- An error while the slideshow starts (asking for the screen size, the black screen) is logged, and the slideshow
  starts over after 10 s: black screen, then the next item.
- An error in `next()` outside the upload of an item (e.g. the black screen while the connection is lost) is logged,
  and the slideshow tries the next item after the interval.

`pause_slideshow()` and `resume_slideshow()` pause and resume it by hand. `is_slideshow_running()` tells whether it runs
and is not paused.

## Next steps

- Every method: [`DigitalPictureFrame`](../reference/api/picture-frame.md#idotmatrix.apps.digital_picture_frame.DigitalPictureFrame).
- Store up to 12 items on the display instead: [Slots](slots.md).
- The options of the connection: [Configuration](../configuration/index.md).
