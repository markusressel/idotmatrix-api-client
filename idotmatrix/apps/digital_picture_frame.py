import asyncio
import logging
import os
import re
from asyncio import sleep, Task
from enum import Enum
from os import PathLike
from pathlib import Path
from random import shuffle
from typing import List

from watchdog.observers.api import BaseObserver
from watchdog.observers.polling import PollingObserver

from idotmatrix.client import IDotMatrixClient
from idotmatrix.connection_manager import ConnectionListener
from idotmatrix.util import conversion
from idotmatrix.util import file_watch
from idotmatrix.util.file_watch import ImageFileEventHandler
from idotmatrix.util.image_utils import ResizeMode

FilesystemObserver = BaseObserver

# the files a folder adds; whether one is shown as a picture or an animation is decided by its content (is_animated)
IMAGE_FILE_EXTENSIONS = {".png", ".apng", ".jpg", ".jpeg", ".webp", ".avif"}
ANIMATION_FILE_EXTENSIONS = {".gif"}
SUPPORTED_FILE_EXTENSIONS = IMAGE_FILE_EXTENSIONS.union(ANIMATION_FILE_EXTENSIONS)


class PictureFrameGif:
    def __init__(self, file_path: PathLike | str):
        self.file_path = file_path
        self.duration_per_frame_in_ms = None

    def __eq__(self, other):
        if isinstance(other, PictureFrameGif):
            return self.file_path == other.file_path
        if isinstance(other, (PathLike, str)):
            return self.file_path == other
        return False

    def __str__(self):
        return f"PictureFrameGif(file_path={self.file_path}, duration_per_frame_in_ms={self.duration_per_frame_in_ms})"


class PictureFrameImage:
    def __init__(self, file_path: PathLike | str):
        self.file_path = file_path

    def __eq__(self, other):
        if isinstance(other, PictureFrameImage):
            return self.file_path == other.file_path
        if isinstance(other, (PathLike, str)):
            return self.file_path == other
        return False

    def __str__(self):
        return f"PictureFrameImage(file_path={self.file_path})"


DEFAULT_INTERVAL_SECONDS = 30
HEARTBEAT_INTERVAL_SECONDS = 60


class FileObserverType(Enum):
    """
    How the picture frame watches a folder for changes.

    - AUTO: inotify where it works, polling where it does not (see `DigitalPictureFrame.watch_folder`).
    - INOTIFY: inotify, which reports changes at once. Linux only, and it misses changes that other machines make on
      network and FUSE file systems.
    - POLLING: looks at the folder regularly. Works on every system and file system.
    """
    AUTO = "auto"
    INOTIFY = "inotify"
    POLLING = "polling"


class DigitalPictureFrame:
    """
    A class to manage a digital picture frame that can display images and GIFs in a slideshow format.
    """
    logging = logging.getLogger(__name__)

    def __init__(
        self,
        device_client: IDotMatrixClient,
        images: List[PictureFrameImage | PictureFrameGif | PathLike | str] = None,
        resize_mode: ResizeMode = ResizeMode.FIT,
        interval_seconds: int = DEFAULT_INTERVAL_SECONDS,
        shuffle_images: bool = False,
    ):
        """
        Initializes the DigitalPictureFrame with a device client and optional images.
        Args:
            device_client (IDotMatrixClient): The client to communicate with the digital picture frame device.
            images (List[PictureFrameImage | PictureFrameGif | PathLike | str]): A list of images or GIFs to display.
                The frame keeps a copy of it, in `images`.
            resize_mode (ResizeMode): The mode to use for resizing images (ResizeMode.FIT, ResizeMode.FILL, ResizeMode.STRETCH).
            interval_seconds (int): The time in seconds between image changes in the slideshow. Defaults to 30 seconds.
            shuffle_images (bool): Whether to shuffle the images in the slideshow. Defaults to False.
        Raises:
            ValueError: If interval_seconds is 0 or less.
        """
        self.device_client: IDotMatrixClient = device_client
        self.device_client.set_auto_reconnect(True)
        self.device_client.set_heartbeat(HEARTBEAT_INTERVAL_SECONDS)
        self._setup_connection_listener()

        self.resize_mode: ResizeMode = resize_mode

        # a copy: the frame adds and removes entries, the list of the caller stays as it is
        self.images: List[PictureFrameImage | PictureFrameGif | PathLike | str] = list(images) if images else []
        self.interval_seconds: int = DEFAULT_INTERVAL_SECONDS
        self.set_interval(interval_seconds)
        self._shuffle_images = shuffle_images

        self._filesystem_observers: List[FilesystemObserver] = []

        self._current_slideshow_index: int = -1  # Start with -1 to ensure the first call to next() works correctly
        self._last_set_image: PictureFrameImage | PictureFrameGif | PathLike | str | None = ""
        # the time the file of the last item shown was changed, when it was sent
        self._last_set_modified: int | None = None

        self._slideshow_task: Task | None = None

        self._is_paused: bool = False

        # the event loop that the frame runs in, the watchers of folders hand their changes to it
        self._event_loop: asyncio.AbstractEventLoop | None = None

    def _setup_connection_listener(self):
        """
        Due to the device not beeing the most stable, and the connection also being lost sometimes,
        we need to ensure that the device is always in a valid state when the connection is re-established.
        """

        async def on_device_connected():
            self.logging.debug("Device connected, resetting state and resuming slideshow.")
            await self.resume_slideshow()

        async def on_device_disconnected():
            self.logging.debug("Device disconnected, resetting state and pausing slideshow.")
            self._last_set_image = None
            await self.pause_slideshow()

        connection_listener = ConnectionListener(
            on_connected=on_device_connected,
            on_disconnected=on_device_disconnected,
        )

        self.device_client.add_connection_listener(connection_listener)

    def set_interval(self, interval: int):
        """
        Sets the interval between two images/GIFs for the slideshow.

        Args:
            interval (int): The time in seconds between two items.
        Raises:
            ValueError: If interval is 0 or less.
        """
        if interval <= 0:
            raise ValueError("Interval must be greater than 0 seconds.")
        self.logging.info(f"Setting slideshow interval to {interval} seconds")
        self.interval_seconds = interval

    def watch_folders(
        self,
        folders: List[PathLike | str],
        recursive: bool = False,
        observer_type: FileObserverType = FileObserverType.AUTO
    ):
        """
        Adds the given folders to the watchlist and displays any image or GIF in them in the slideshow.

        Args:
            folders (List[PathLike | str]): The folders to watch.
            recursive (bool): Whether to watch subdirectories recursively. Defaults to False.
            observer_type (FileObserverType): How to watch each folder, see `watch_folder`. Defaults to
                FileObserverType.AUTO, which picks inotify or polling for each folder.
        Raises:
            ImportError: If observer_type is FileObserverType.INOTIFY on a system without inotify (macOS, Windows).
        """
        if not isinstance(folders, list):
            raise ValueError("Folders must be a list of PathLike or str.")

        for folder in folders:
            self.add_folder(folder, recursive)
            self.watch_folder(folder, recursive, observer_type)

    def watch_folder(
        self,
        folder: PathLike | str,
        recursive: bool = False,
        observer_type: FileObserverType = FileObserverType.AUTO
    ):
        """
        Adds the given folder to the watchlist and displays any image or GIF in them in the slideshow.

        Args:
            folder (PathLike | str): The folder to watch.
            recursive (bool): Whether to watch subdirectories recursively. Defaults to False.
            observer_type (FileObserverType): How to watch the folder. Defaults to FileObserverType.AUTO, which
                uses inotify, and polling instead where inotify cannot work: on systems without inotify (macOS,
                Windows), for a folder on a network or FUSE file system (e.g. nfs, cifs, sshfs), where inotify misses
                changes made elsewhere, and when inotify fails to start (e.g. its watch limit is reached). The log
                says which one the folder got and why. FileObserverType.INOTIFY and FileObserverType.POLLING use that
                one without asking.
        Raises:
            ImportError: If observer_type is FileObserverType.INOTIFY on a system without inotify (macOS, Windows).
            OSError: If the folder cannot be watched, e.g. it does not exist.
        """
        if not isinstance(folder, (PathLike, str)):
            raise ValueError("Folder must be of type PathLike or str.")

        self._add_folder_watch(
            folder=Path(folder),
            recursive=recursive,
            observer_type=observer_type,
        )

        self.logging.info(f"Watching folder: {folder}")

    def add_folder(
        self,
        folder: PathLike | str,
        recursive: bool = False
    ):
        """
        Adds all images and GIFs in the given folder to the slideshow.
        Args:
            folder (PathLike | str): The folder to add images from.
            recursive (bool): Whether to add images from subdirectories recursively. Defaults to False.
        """
        if not isinstance(folder, (PathLike, str)):
            raise ValueError("Folder must be of type PathLike or str.")

        folder_path = Path(folder)
        if not folder_path.is_dir():
            raise ValueError(f"The provided path '{folder}' is not a directory.")

        self.logging.info(f"Adding images from folder: {folder_path} (recursive={recursive})")
        files = folder_path.rglob("*") if recursive else folder_path.glob("*")
        for file in files:
            if file.is_file():
                self._add_image_file(file)

    def _add_image_file(self, file: Path):
        """
        Adds a file with a supported extension to the slideshow as a path. Other files are ignored.

        Like any path, it is shown as an animation or a picture depending on its content when it is shown: a file
        that is still being copied into a watched folder cannot be read yet.
        """
        if file.suffix.lower() in SUPPORTED_FILE_EXTENSIONS:
            self.add_image(file)

    def add_image(self, image: PictureFrameImage | PictureFrameGif | PathLike | str):
        """
        Adds an image or GIF to the slideshow.

        Args:
            image (PictureFrameImage | PictureFrameGif | PathLike | str): The image or GIF to add.
        """
        if not isinstance(image, (PictureFrameImage, PictureFrameGif, PathLike, str)):
            raise ValueError("Image must be of type PictureFrameImage, PictureFrameGif, PathLike, or str.")

        self.images.append(image)
        self.logging.info(f"Added image: {image}")

    def remove_image(self, image: PictureFrameImage | PictureFrameGif | PathLike | str):
        """
        Removes an image or GIF from the slideshow.

        Args:
            image (PictureFrameImage | PictureFrameGif | PathLike | str): The image or GIF to remove.
        """
        if image in self.images:
            index = self.images.index(image)
            self.images.pop(index)
            if index <= self._current_slideshow_index:
                # keep pointing at the same image, so that the next one is not skipped
                self._current_slideshow_index -= 1
            self.logging.info(f"Removed image: {image}")
        else:
            self.logging.warning(f"Image not found in slideshow: {image}")

    def shuffle_images(self):
        """
        Shuffles the images in the slideshow.
        """
        if not self.images:
            return

        self.logging.info("Shuffling images in slideshow")
        shuffle(self.images)

        if self._last_set_image is not None:
            current_image = self._get_current_image()
            if current_image == self._last_set_image:
                # if, after shuffling, the current image is still the same as the last set image,
                # simply advance the slideshow index by one, to get a different image.
                # if the list of images is empty, this will simply do nothing.
                # if there is only one image, this will also do nothing,
                self._advance_slideshow_index()

    async def start_slideshow(self, interval: int = None) -> Task:
        """
        Starts a slideshow of images on the digital picture frame.

        It does not handle signals: the application decides how it shuts down, and calls `stop_slideshow()` then
        (see examples/example_digital_picture_frame.py).

        Args:
            interval (int): Time in seconds between image changes, see `set_interval`. None (the default) keeps the
                current interval: `interval_seconds` of the constructor (30 by default) or the last `set_interval`.
        """
        if interval is not None:
            self.set_interval(interval)
        image_count = len(self.images)
        self.logging.info(
            f"Starting slideshow containing {image_count} items with interval: {self.interval_seconds} seconds")

        self._remember_event_loop()
        self._slideshow_task = self._start_slideshow_task()
        await asyncio.sleep(0)
        return self._slideshow_task

    async def pause_slideshow(self):
        """
        Pauses the slideshow.
        """
        if self.is_slideshow_running():
            self.logging.info("Pausing slideshow")
        self._is_paused = True

    async def resume_slideshow(self):
        """
        Resumes the slideshow if it was paused.
        """
        if not self.is_slideshow_running():
            self.logging.info("Resuming slideshow")
            self._is_paused = False

    async def stop_slideshow(self):
        """
        Stops the slideshow and the watchers of folders, shows the clock and disconnects.

        Folders that were watched are no longer watched afterwards; call `watch_folder` again to watch them.
        """
        if self._slideshow_task:
            self.logging.info("Stopping slideshow")
            self._slideshow_task.cancel()
            self._slideshow_task = None

        await self._stop_file_observers()

        # we don't have a way to know what the device was showing before the slideshow started,
        # so we simply show the clock
        await self.device_client.clock.show(show_date=False)
        await self.device_client.disconnect()

    def is_slideshow_running(self) -> bool:
        """
        Checks if the slideshow is currently running.

        Returns:
            bool: True if the slideshow is running, False otherwise.
        """
        return self._slideshow_task is not None and not self._slideshow_task.done() and not self._is_paused

    def _start_slideshow_task(self) -> Task:
        """
        Starts the slideshow task that uploads images to the device at specified intervals.
        """
        return asyncio.create_task(self._slideshow_task_main_loop())

    async def _slideshow_task_main_loop(self):
        """
        Internal method to handle the slideshow loop.
        """
        while True:
            try:
                if not self.device_client.screen_size_known:
                    # connecting does not detect it when the client is connected on the first command
                    await self.device_client.detect_screen_size()

                # initialize by connecting to the device and showing a black screen
                await self._show_black_screen()

                # start the slideshow loop
                await self._slideshow_task_inner_loop()
            except asyncio.CancelledError:
                self.logging.info("Slideshow loop cancelled.")
                break
            except Exception as ex:
                self.logging.error(f"Unexpected error in slideshow loop: {ex}")
                # wait a bit before retrying to avoid rapid reconnection attempts
                await sleep(10)

    async def _slideshow_task_inner_loop(self):
        while True:
            try:
                if self._is_paused:
                    await sleep(1)
                    continue
                await self.next()
            except Exception as ex:
                # wait the interval anyway, or a lasting error (f.e. while disconnected) is retried in a busy loop
                self.logging.error(f"Error switching to next image in slideshow: {ex}")
            await sleep(self.interval_seconds)

    async def next(self):
        """
        Switches to the next image in the slideshow.

        This can be used to manually advance to the next image in the slideshow, but keep in mind
        that if a slideshow has been started, it will also automatically advance to the next image
        independently.
        """
        if not self.images:
            if self._last_set_image is not None:
                self.logging.warning("No images in slideshow to display.")
                await self._show_black_screen()
            return
        self._advance_slideshow_index()
        if self._shuffle_images and self._current_slideshow_index == 0:
            self.shuffle_images()
        next_image = self.images[self._current_slideshow_index]
        modified = self._modified(next_image)
        # the same item again (only one in the list) is sent again when its file was changed since
        if next_image != self._last_set_image or modified != self._last_set_modified:
            try:
                image_path = await self._switch_to(next_image)
                self._last_set_modified = modified
            except Exception as ex:
                self.logging.error(f"Failed to switch to image: {next_image} ({ex}). Skipping this image.")
                if isinstance(ex, FileNotFoundError):
                    # the file is gone, so there is no point in trying it again on every round
                    self.remove_image(next_image)
                return
            if len(self.images) > 1:
                self.logging.info(f"Displaying image '{image_path}'.")
            else:
                self.logging.info(f"Displaying image '{image_path}' (only image in slideshow).")
        else:
            if len(self.images) > 1:
                self.logging.info(f"Skipping image '{next_image}' as it is already being displayed currently.")

    async def _switch_to(self, image: PictureFrameImage | PictureFrameGif | PathLike | str) -> str:
        if isinstance(image, PictureFrameImage):
            image_path = image.file_path
            await self._set_image(image_path)
        elif isinstance(image, PictureFrameGif):
            image_path = image.file_path
            await self._set_gif(
                file_path=image_path,
                duration_per_frame_in_ms=image.duration_per_frame_in_ms
            )
        elif isinstance(image, (PathLike, str)):
            # If it's a string or PathLike, treat it as a file path
            if isinstance(image, PathLike):
                image_path = image.__fspath__()
            else:
                image_path = image
            if await self._is_animated(image_path):
                await self._set_gif(image_path)
            else:
                await self._set_image(image_path)
        else:
            raise ValueError(
                f"Unsupported image type: {type(image)}. Must be PictureFrameImage, PictureFrameGif, or a file path."
            )

        self._last_set_image = image
        return image_path

    async def _set_image(
        self,
        file_path: PathLike | str
    ):
        self.logging.debug(f"Setting image file: {file_path}")
        await self.device_client.image.show_image_file(
            file_path=file_path,
            resize_mode=self.resize_mode,
        )

    async def _set_gif(
        self,
        file_path: PathLike | str,
        duration_per_frame_in_ms: int = None
    ):
        self.logging.debug(f"Setting GIF file: {file_path} ({duration_per_frame_in_ms} ms per frame)")
        await self.device_client.gif.upload_gif_file(
            file_path=file_path,
            resize_mode=self.resize_mode,
            duration_per_frame_in_ms=duration_per_frame_in_ms,
        )
        # give the device some time to process the GIF
        await sleep(3)

    def _add_folder_watch(
        self,
        folder: Path,
        recursive: bool = False,
        observer_type: FileObserverType = FileObserverType.AUTO,
    ):
        """
        Adds a folder to the watchlist and sets up file observers to monitor changes in the folder.
        Args:
            folder (Path): The folder to watch.
            recursive (bool): Whether to watch subdirectories recursively. Defaults to False.
            observer_type (FileObserverType): The type of file observer to use. Defaults to FileObserverType.AUTO.
        """
        self.file_regex = re.compile(rf"^.*({'|'.join(SUPPORTED_FILE_EXTENSIONS)})$", re.IGNORECASE)

        observers = self._setup_file_observers(
            observer_type=observer_type,
            source_directories=[Path(folder)],
            recursive=recursive,
            file_filter=self.file_regex,
        )
        self._filesystem_observers.extend(observers)

        self.logging.info(f"Added folder to watchlist: {folder}")

    def _remember_event_loop(self):
        try:
            self._event_loop = asyncio.get_running_loop()
        except RuntimeError:
            pass

    async def _stop_file_observers(self):
        observers, self._filesystem_observers = self._filesystem_observers, []
        for observer in observers:
            observer.stop()
        for observer in observers:
            # join blocks until the thread has ended, so it waits in a thread of its own
            await asyncio.to_thread(observer.join, 5)

    def _setup_file_observers(
        self,
        observer_type: FileObserverType,
        source_directories: List[Path],
        recursive: bool = False,
        file_filter: re.Pattern | None = None,
    ) -> List[FilesystemObserver]:
        observers = []

        self._remember_event_loop()

        def in_event_loop(callback):
            """
            The watchers call back in a thread of their own, while the slideshow task uses the list in the event loop:
            the change is handed to the event loop, so that it never happens in the middle of a step of the slideshow.
            """

            def call(*args):
                loop = self._event_loop
                if loop is None or loop.is_closed():
                    # no event loop has run the frame yet: nothing else uses the list
                    callback(*args)
                else:
                    loop.call_soon_threadsafe(callback, *args)

            return call

        if not isinstance(observer_type, FileObserverType):
            raise ValueError(f"Unexpected file observer type {observer_type}")

        for directory in source_directories:
            def on_file_moved(old, new):
                if old in self.images:
                    self.remove_image(old)
                # a name the frame does not take (f.e. "a.jpg.bak") is not added
                self._add_image_file(new)

            event_handler = ImageFileEventHandler(
                file_filter=file_filter,
                on_created=in_event_loop(self._add_image_file),
                on_deleted=in_event_loop(self.remove_image),
                on_moved=in_event_loop(on_file_moved),
            )

            observers.append(self._start_observer(observer_type, directory, event_handler, recursive))

        return observers

    def _start_observer(
        self,
        observer_type: FileObserverType,
        directory: Path,
        event_handler: ImageFileEventHandler,
        recursive: bool,
    ) -> FilesystemObserver:
        def start(observer: FilesystemObserver) -> FilesystemObserver:
            observer.schedule(event_handler, str(directory), recursive=recursive)
            observer.start()
            return observer

        if observer_type == FileObserverType.POLLING:
            return start(PollingObserver())
        if observer_type == FileObserverType.INOTIFY:
            # imported here: inotify only exists on Linux, the import fails on macOS and Windows
            from watchdog.observers.inotify import InotifyObserver
            return start(InotifyObserver())

        inotify_observer, reason = self._choose_observer(directory)
        if inotify_observer is None:
            self.logging.info(f"Watching folder {directory} with polling: {reason}")
            return start(PollingObserver())
        try:
            observer = start(inotify_observer())
        except (FileNotFoundError, NotADirectoryError, PermissionError):
            # polling cannot watch such a folder either
            raise
        except OSError as ex:
            self.logging.warning(f"Watching folder {directory} with polling: inotify failed to start ({ex})")
            return start(PollingObserver())
        self.logging.info(f"Watching folder {directory} with inotify: {reason}")
        return observer

    @staticmethod
    def _choose_observer(directory: Path) -> tuple[type[FilesystemObserver] | None, str]:
        """
        The inotify observer class for a folder, or None where polling has to be used instead, and why.
        """
        try:
            # imported here: inotify only exists on Linux, the import fails on macOS and Windows
            from watchdog.observers.inotify import InotifyObserver
        except ImportError:
            return None, "inotify does not exist on this system"
        fs_type = file_watch.file_system_type(directory)
        if fs_type is None:
            return InotifyObserver, "the file system type is unknown"
        if file_watch.inotify_misses_changes(fs_type):
            return None, f"its file system is {fs_type}, where inotify misses changes made elsewhere"
        return InotifyObserver, f"its file system is {fs_type}"

    @staticmethod
    async def _is_animated(file_path: str) -> bool:
        """Whether a file has several frames (see `conversion.is_animated`); by its extension if it cannot be read."""
        try:
            # opening the file blocks (for a GIF it reads all frames)
            return await asyncio.to_thread(conversion.is_animated, file_path)
        except FileNotFoundError:
            raise
        except Exception:
            return file_path.lower().endswith(".gif")

    @staticmethod
    def _modified(image: PictureFrameImage | PictureFrameGif | PathLike | str) -> int | None:
        """The time the file of an item was last changed, None if it cannot be read."""
        path = image.file_path if isinstance(image, (PictureFrameImage, PictureFrameGif)) else image
        try:
            return os.stat(path).st_mtime_ns
        except (OSError, TypeError, ValueError):
            return None

    def _advance_slideshow_index(self):
        self._current_slideshow_index = (self._current_slideshow_index + 1) % len(self.images)

    async def _show_black_screen(self):
        self._last_set_image = None
        await self.device_client.color.show_color(color="black")

    def _get_current_image(self) -> PictureFrameImage | PictureFrameGif | PathLike | str | None:
        return self.images[self._current_slideshow_index % len(self.images)] if self.images else None
