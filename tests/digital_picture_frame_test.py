import asyncio
import errno
import importlib
import os
import sys
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, MagicMock, patch

from PIL import Image
from watchdog.events import FileCreatedEvent, FileDeletedEvent, FileMovedEvent
from watchdog.observers.inotify import InotifyObserver
from watchdog.observers.polling import PollingObserver

import idotmatrix.apps
from idotmatrix.apps.digital_picture_frame import DigitalPictureFrame, FileObserverType, PictureFrameGif, PictureFrameImage
from tests import TestBase


def _client() -> MagicMock:
    client = MagicMock()
    for path in (
        "image.show_image_file", "gif.upload_gif_file",
        "color.show_color", "clock.show", "reset", "disconnect",
    ):
        obj = client
        *parents, name = path.split(".")
        for parent in parents:
            obj = getattr(obj, parent)
        setattr(obj, name, AsyncMock())
    return client


async def _eventually(condition, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        await asyncio.sleep(0.05)
    return condition()


class DigitalPictureFrameTestBase(TestBase):

    def setUp(self):
        self.client = _client()
        self.frame = DigitalPictureFrame(device_client=self.client)
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        real_sleep = asyncio.sleep

        async def short_sleep(_seconds):
            # must still yield to the event loop, or the slideshow loop would starve everything else
            await real_sleep(0.01)

        sleep_patcher = patch("idotmatrix.apps.digital_picture_frame.sleep", new=short_sleep)
        sleep_patcher.start()
        self.addCleanup(sleep_patcher.stop)
        self.addCleanup(self._stop_observers)

    def _stop_observers(self):
        for observer in self.frame._filesystem_observers:
            observer.stop()
            observer.join(timeout=2)

    def _touch(self, relative: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
        return path

    def _paths(self) -> set[Path]:
        return {Path(getattr(image, "file_path", image)) for image in self.frame.images}


class TestImageList(DigitalPictureFrameTestBase):

    def test_registers_a_connection_listener(self):
        self.client.add_connection_listener.assert_called_once()
        self.client.set_auto_reconnect.assert_called_once_with(True)
        # unattended, so a connection that died silently has to be noticed
        self.client.set_heartbeat.assert_called_once_with(60)

    def test_add_and_remove_image(self):
        self.frame.add_image("a.png")
        self.frame.add_image(PictureFrameImage(Path("b.png")))

        self.frame.remove_image(Path("b.png"))
        self.frame.remove_image("not-in-list.png")

        self.assertEqual(["a.png"], self.frame.images)

    def test_add_image_rejects_wrong_type(self):
        with self.assertRaises(ValueError):
            self.frame.add_image(42)

    def test_add_folder_adds_supported_files_only(self):
        self._touch("a.png")
        self._touch("b.JPG")
        self._touch("c.gif")
        self._touch("notes.txt")

        self.frame.add_folder(self.root)

        self.assertEqual({self.root / "a.png", self.root / "b.JPG", self.root / "c.gif"}, self._paths())
        # added as paths: whether a file is an animation is decided by its content when it is shown
        self.assertTrue(all(isinstance(image, Path) for image in self.frame.images))

    def test_add_folder_takes_webp_and_avif(self):
        # GIVEN a folder with a WebP and an AVIF file
        self._touch("a.webp")
        self._touch("b.AVIF")

        # WHEN the folder is added
        self.frame.add_folder(self.root)

        # THEN both are in the slideshow
        self.assertEqual({self.root / "a.webp", self.root / "b.AVIF"}, self._paths())

    def test_add_folder_is_not_recursive_by_default(self):
        self._touch("a.png")
        self._touch("sub/b.png")

        self.frame.add_folder(self.root)

        self.assertEqual({self.root / "a.png"}, self._paths())

    def test_add_folder_recursive(self):
        self._touch("a.png")
        self._touch("sub/deeper/b.png")

        self.frame.add_folder(self.root, recursive=True)

        self.assertEqual({self.root / "a.png", self.root / "sub/deeper/b.png"}, self._paths())

    def test_add_folder_rejects_non_directories(self):
        with self.assertRaises(ValueError):
            self.frame.add_folder(self.root / "missing")

    def test_the_list_of_the_caller_is_not_changed(self):
        # GIVEN a list of files the caller keeps
        files = ["a.png"]
        frame = DigitalPictureFrame(device_client=_client(), images=files)

        # WHEN the frame adds and removes entries
        frame.add_image("b.png")
        frame.remove_image("a.png")

        # THEN the list of the caller stays as it was
        self.assertEqual(["a.png"], files)
        self.assertEqual(["b.png"], frame.images)

    def test_constructor_rejects_a_non_positive_interval(self):
        # GIVEN / WHEN a frame is created with an interval of 0 or less
        # THEN it raises, like set_interval
        for interval in (0, -5):
            with self.subTest(interval=interval), self.assertRaises(ValueError):
                DigitalPictureFrame(device_client=_client(), interval_seconds=interval)

    async def test_start_slideshow_without_interval_keeps_the_interval(self):
        # GIVEN a frame with an interval of 45 s
        frame = DigitalPictureFrame(device_client=_client(), interval_seconds=45)
        frame._start_slideshow_task = MagicMock()

        # WHEN the slideshow starts without an interval
        await frame.start_slideshow()

        # THEN the interval of the constructor stays
        self.assertEqual(45, frame.interval_seconds)

    def test_set_interval(self):
        self.frame.set_interval(7)
        self.assertEqual(7, self.frame.interval_seconds)

    def test_set_interval_rejects_non_positive(self):
        with self.assertRaises(ValueError):
            self.frame.set_interval(0)


class TestFolderWatch(DigitalPictureFrameTestBase):

    async def test_new_file_is_added(self):
        self.frame.watch_folders([self.root])

        path = self._touch("new.png")

        self.assertTrue(await _eventually(lambda: path in self._paths()))

    async def test_new_file_is_added_exactly_once(self):
        self.frame.watch_folders([self.root], recursive=True)

        self._touch("new.png")
        await _eventually(lambda: len(self.frame.images) > 0)
        await asyncio.sleep(0.5)

        self.assertEqual(1, len(self.frame.images))

    async def test_unsupported_files_are_ignored(self):
        self.frame.watch_folders([self.root])

        self._touch("notes.txt")
        path = self._touch("new.png")

        self.assertTrue(await _eventually(lambda: path in self._paths()))
        self.assertEqual({path}, self._paths())

    async def test_deleted_file_is_removed(self):
        existing = self._touch("old.png")
        self.frame.watch_folders([self.root])
        self.assertEqual({existing}, self._paths())

        existing.unlink()

        self.assertTrue(await _eventually(lambda: not self._paths()))

    async def test_moved_file_is_replaced(self):
        existing = self._touch("old.png")
        self.frame.watch_folders([self.root])

        target = self.root / "renamed.png"
        existing.rename(target)

        self.assertTrue(await _eventually(lambda: self._paths() == {target}))

    async def test_file_renamed_to_an_unsupported_name_is_removed(self):
        # GIVEN a watched folder with a picture in the slideshow
        existing = self._touch("a.png")
        self.frame.watch_folders([self.root])
        self.assertEqual({existing}, self._paths())

        # WHEN the picture is renamed to a name the frame does not take
        existing.rename(self.root / "a.png.bak")

        # THEN it is removed from the slideshow
        self.assertTrue(await _eventually(lambda: not self._paths()))

    async def test_file_renamed_from_an_unsupported_name_is_added(self):
        # GIVEN a watched folder with a file the frame does not take
        partial = self._touch("a.png.part")
        self.frame.watch_folders([self.root])

        # WHEN the file is renamed to a picture
        partial.rename(self.root / "a.png")

        # THEN it is added to the slideshow
        self.assertTrue(await _eventually(lambda: self._paths() == {self.root / "a.png"}))

    async def test_files_in_subfolders_are_ignored_when_not_recursive(self):
        self.frame.watch_folders([self.root], recursive=False)

        self._touch("sub/hidden.png")
        visible = self._touch("visible.png")

        self.assertTrue(await _eventually(lambda: visible in self._paths()))
        await asyncio.sleep(0.3)
        self.assertEqual({visible}, self._paths())

    async def test_files_in_subfolders_are_added_when_recursive(self):
        (self.root / "sub").mkdir()
        self.frame.watch_folders([self.root], recursive=True)

        nested = self._touch("sub/nested.png")

        self.assertTrue(await _eventually(lambda: nested in self._paths()))

    async def test_files_in_folders_created_later_are_added_when_recursive(self):
        self.frame.watch_folders([self.root], recursive=True)

        nested = self._touch("later/nested.png")

        self.assertTrue(await _eventually(lambda: nested in self._paths()))

    def _watch_and_get_handler(self):
        """Watches the folder and returns the event handler that the watcher thread calls."""
        from idotmatrix.util.file_watch import ImageFileEventHandler
        handlers = []

        def record(*args, **kwargs):
            handler = ImageFileEventHandler(*args, **kwargs)
            handlers.append(handler)
            return handler

        with patch("idotmatrix.apps.digital_picture_frame.ImageFileEventHandler", side_effect=record):
            self.frame.watch_folder(self.root, observer_type=FileObserverType.POLLING)
        return handlers[0]

    @staticmethod
    def _in_watcher_thread(handler, event):
        thread = threading.Thread(target=handler.on_any_event, args=(event,))
        thread.start()
        thread.join()

    async def test_changes_from_the_watcher_thread_go_through_the_event_loop(self):
        # GIVEN a watched folder with one picture in the slideshow
        existing = self._touch("old.png")
        self.frame.add_folder(self.root)
        handler = self._watch_and_get_handler()

        # WHEN the watcher thread reports a new, a deleted and a renamed file
        self._in_watcher_thread(handler, FileCreatedEvent(str(self.root / "new.png")))
        self._in_watcher_thread(handler, FileDeletedEvent(str(existing)))
        self._in_watcher_thread(handler, FileMovedEvent(str(self.root / "new.png"), str(self.root / "b.png")))

        # THEN the thread did not touch the list, which the slideshow task uses
        self.assertEqual({existing}, self._paths())
        # AND the changes are made in the event loop
        await asyncio.sleep(0)
        self.assertEqual({self.root / "b.png"}, self._paths())

    async def test_stop_slideshow_stops_the_watchers(self):
        # GIVEN a watched folder
        self.frame.watch_folder(self.root)
        observers = list(self.frame._filesystem_observers)

        # WHEN the slideshow is stopped
        await self.frame.stop_slideshow()

        # THEN the watchers are stopped
        self.assertEqual([False], [observer.is_alive() for observer in observers])


class TestSlideshow(DigitalPictureFrameTestBase):

    async def test_next_shows_a_png(self):
        self.frame.add_image(PictureFrameImage(Path("a.png")))

        await self.frame.next()

        self.client.image.show_image_file.assert_awaited_once()
        self.assertEqual(Path("a.png"), self.client.image.show_image_file.await_args.kwargs["file_path"])

    async def test_next_shows_a_gif(self):
        self.frame.add_image(PictureFrameGif(Path("a.gif")))

        await self.frame.next()

        self.client.gif.upload_gif_file.assert_awaited_once()
        self.assertEqual(Path("a.gif"), self.client.gif.upload_gif_file.await_args.kwargs["file_path"])

    def _save_animation(self, name: str) -> Path:
        path = self.root / name
        frames = [Image.new("RGB", (8, 8), (index * 80, 0, 0)) for index in range(3)]
        frames[0].save(path, save_all=True, append_images=frames[1:], duration=200, loop=0)
        return path

    def _save_picture(self, name: str) -> Path:
        path = self.root / name
        Image.new("RGB", (8, 8), (0, 0, 255)).save(path)
        return path

    async def test_animated_png_and_webp_of_a_folder_are_sent_as_animations(self):
        # GIVEN a folder with an animated PNG and an animated WebP file
        apng = self._save_animation("a.png")
        webp = self._save_animation("b.webp")
        self.frame.add_folder(self.root)

        # WHEN both are shown
        await self.frame.next()
        await self.frame.next()

        # THEN both are sent as animations
        sent = {Path(call.kwargs["file_path"]) for call in self.client.gif.upload_gif_file.await_args_list}
        self.assertEqual({apng, webp}, sent)
        self.client.image.show_image_file.assert_not_awaited()

    async def test_still_gif_of_a_folder_is_sent_as_a_picture(self):
        # GIVEN a folder with a GIF of one frame
        gif = self._save_picture("still.gif")
        self.frame.add_folder(self.root)

        # WHEN it is shown
        await self.frame.next()

        # THEN it is sent as a picture, like is_animated decides elsewhere in the library
        self.assertEqual(gif, Path(self.client.image.show_image_file.await_args.kwargs["file_path"]))
        self.client.gif.upload_gif_file.assert_not_awaited()

    async def test_animated_png_given_as_a_path_is_sent_as_an_animation(self):
        # GIVEN an animated PNG given as a str path
        apng = self._save_animation("a.png")
        self.frame.add_image(str(apng))

        # WHEN it is shown
        await self.frame.next()

        # THEN it is sent as an animation
        self.assertEqual(str(apng), self.client.gif.upload_gif_file.await_args.kwargs["file_path"])

    async def test_next_cycles_through_the_images(self):
        self.frame.add_image(PictureFrameImage(Path("a.png")))
        self.frame.add_image(PictureFrameImage(Path("b.png")))

        for _ in range(3):
            await self.frame.next()

        shown = [call.kwargs["file_path"] for call in self.client.image.show_image_file.await_args_list]
        self.assertEqual([Path("a.png"), Path("b.png"), Path("a.png")], shown)

    async def test_next_does_not_upload_the_same_image_again(self):
        self.frame.add_image(PictureFrameImage(Path("a.png")))

        await self.frame.next()
        await self.frame.next()

        self.client.image.show_image_file.assert_awaited_once()

    async def test_next_shows_the_only_image_again_when_its_file_changed(self):
        # GIVEN a slideshow with one picture, which is shown
        path = self._touch("a.png")
        self.frame.add_image(PictureFrameImage(path))
        await self.frame.next()

        # WHEN the file is changed on disk and the next round comes
        stat = path.stat()
        os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
        await self.frame.next()

        # THEN it is sent again
        self.assertEqual(2, self.client.image.show_image_file.await_count)

    async def test_next_does_not_send_the_only_image_again_when_its_file_is_unchanged(self):
        # GIVEN a slideshow with one picture on disk, which is shown
        self.frame.add_image(PictureFrameImage(self._touch("a.png")))
        await self.frame.next()

        # WHEN the next round comes
        await self.frame.next()

        # THEN it is not sent again
        self.client.image.show_image_file.assert_awaited_once()

    async def test_next_without_images_shows_a_black_screen_once(self):
        self.frame._last_set_image = PictureFrameImage(Path("a.png"))

        await self.frame.next()
        await self.frame.next()

        self.client.color.show_color.assert_awaited_once_with(color="black")

    async def test_next_survives_an_upload_error(self):
        self.client.image.show_image_file.side_effect = [RuntimeError("boom"), None]
        self.frame.add_image(PictureFrameImage(Path("broken.png")))
        self.frame.add_image(PictureFrameImage(Path("ok.png")))

        await self.frame.next()
        await self.frame.next()

        self.assertEqual(2, self.client.image.show_image_file.await_count)

    def _shown(self):
        return [call.kwargs["file_path"].name for call in self.client.image.show_image_file.await_args_list]

    def _add_pngs(self, *names):
        for name in names:
            self.frame.add_image(PictureFrameImage(Path(name)))

    async def test_removing_an_image_before_the_current_one_does_not_skip_an_image(self):
        self._add_pngs("a.png", "b.png", "c.png", "d.png")
        await self.frame.next()
        await self.frame.next()  # showing b.png

        self.frame.remove_image(Path("a.png"))
        await self.frame.next()

        self.assertEqual(["a.png", "b.png", "c.png"], self._shown())

    async def test_removing_the_current_image_does_not_skip_an_image(self):
        self._add_pngs("a.png", "b.png", "c.png", "d.png")
        await self.frame.next()
        await self.frame.next()  # showing b.png

        self.frame.remove_image(Path("b.png"))
        await self.frame.next()

        self.assertEqual(["a.png", "b.png", "c.png"], self._shown())

    async def test_removing_an_image_after_the_current_one_changes_nothing(self):
        self._add_pngs("a.png", "b.png", "c.png", "d.png")
        await self.frame.next()

        self.frame.remove_image(Path("d.png"))
        await self.frame.next()
        await self.frame.next()
        await self.frame.next()

        self.assertEqual(["a.png", "b.png", "c.png", "a.png"], self._shown())

    async def test_removing_the_first_image_while_it_is_showing(self):
        self._add_pngs("a.png", "b.png")
        await self.frame.next()

        self.frame.remove_image(Path("a.png"))
        await self.frame.next()

        self.assertEqual(["a.png", "b.png"], self._shown())

    async def test_removing_all_images_and_adding_one_again(self):
        self._add_pngs("a.png")
        await self.frame.next()
        self.frame.remove_image(Path("a.png"))
        await self.frame.next()

        self._add_pngs("b.png")
        await self.frame.next()

        self.assertEqual(["a.png", "b.png"], self._shown())

    async def test_missing_file_does_not_make_the_slideshow_skip_the_next_image(self):
        self.client.image.show_image_file.side_effect = [FileNotFoundError("gone"), None]
        self._add_pngs("gone.png", "b.png", "c.png")

        await self.frame.next()
        await self.frame.next()

        self.assertEqual(["gone.png", "b.png"], self._shown())

    async def test_missing_file_is_removed_from_the_slideshow(self):
        self.client.image.show_image_file.side_effect = FileNotFoundError("gone")
        self.frame.add_image(PictureFrameImage(self.root / "gone.png"))

        await self.frame.next()

        self.assertEqual([], self.frame.images)

    async def test_switching_between_png_and_gif_needs_no_mode_switch_or_reset(self):
        self.frame.add_image(PictureFrameImage(Path("a.png")))
        self.frame.add_image(PictureFrameGif(Path("b.gif")))

        for _ in range(4):
            await self.frame.next()

        self.assertEqual(2, self.client.image.show_image_file.await_count)
        self.assertEqual(2, self.client.gif.upload_gif_file.await_count)
        self.client.image.set_mode.assert_not_called()
        self.client.reset.assert_not_awaited()

    async def test_error_in_next_waits_the_interval_before_the_next_try(self):
        # GIVEN a frame whose next() fails twice outside the upload (f.e. the black screen while disconnected)
        self.frame.set_interval(30)
        self.frame.next = AsyncMock(side_effect=[RuntimeError("boom"), RuntimeError("boom"), asyncio.CancelledError()])
        waits = []

        async def record_sleep(seconds):
            waits.append(seconds)

        # WHEN the slideshow loop runs until the third call stops it
        with patch("idotmatrix.apps.digital_picture_frame.sleep", new=record_sleep):
            with self.assertRaises(asyncio.CancelledError):
                await self.frame._slideshow_task_inner_loop()

        # THEN it waited the interval after each error, instead of trying again at once
        self.assertEqual([30, 30], waits)

    async def test_start_pause_resume_and_stop(self):
        self.frame.add_image(PictureFrameImage(Path("a.png")))

        task = await self.frame.start_slideshow(interval=1)
        self.assertTrue(self.frame.is_slideshow_running())

        await self.frame.pause_slideshow()
        self.assertFalse(self.frame.is_slideshow_running())

        await self.frame.resume_slideshow()
        self.assertTrue(self.frame.is_slideshow_running())

        await self.frame.stop_slideshow()
        await asyncio.sleep(0)
        self.assertTrue(task.cancelled() or task.done())
        self.assertFalse(self.frame.is_slideshow_running())
        self.client.clock.show.assert_awaited_once()
        self.client.disconnect.assert_awaited_once()

    async def test_slideshow_detects_the_screen_size_if_it_is_unknown(self):
        self.client.screen_size_known = False
        self.client.detect_screen_size = AsyncMock()
        self.frame.add_image(PictureFrameImage(Path("a.png")))

        await self.frame.start_slideshow(interval=1)

        self.assertTrue(await _eventually(lambda: self.client.detect_screen_size.await_count > 0))
        await self.frame.stop_slideshow()

    async def test_slideshow_does_not_detect_a_known_screen_size(self):
        self.client.screen_size_known = True
        self.client.detect_screen_size = AsyncMock()
        self.frame.add_image(PictureFrameImage(Path("a.png")))

        await self.frame.start_slideshow(interval=1)
        await asyncio.sleep(0.1)
        await self.frame.stop_slideshow()

        self.client.detect_screen_size.assert_not_awaited()

    async def test_slideshow_shows_images(self):
        self.frame.add_image(PictureFrameImage(Path("a.png")))

        await self.frame.start_slideshow(interval=1)
        await _eventually(lambda: self.client.image.show_image_file.await_count >= 1)
        await self.frame.stop_slideshow()

        self.client.image.show_image_file.assert_awaited()

    async def test_disconnect_pauses_and_connect_resumes(self):
        listener = self.client.add_connection_listener.call_args.args[0]
        await self.frame.start_slideshow(interval=1)
        self.addCleanup(self.frame._slideshow_task.cancel)

        await listener.on_disconnected()
        self.assertFalse(self.frame.is_slideshow_running())
        self.assertIsNone(self.frame._last_set_image)

        await listener.on_connected()
        self.assertTrue(self.frame.is_slideshow_running())


class TestObserverChoice(DigitalPictureFrameTestBase):
    """The default watcher (FileObserverType.AUTO) is chosen per folder."""

    def _mountinfo(self, fs_type: str) -> str:
        return (
            "22 1 259:2 / / rw,relatime shared:1 - ext4 /dev/nvme0n1p2 rw\n"
            f"40 22 0:35 / {self.root.resolve()} rw,relatime shared:20 - {fs_type} server:/share rw\n"
        )

    def _watch(self, mountinfo: str | None, observer_type: FileObserverType | None = None):
        kwargs = {} if observer_type is None else {"observer_type": observer_type}
        with patch("idotmatrix.util.file_watch._read_mountinfo", return_value=mountinfo):
            with self.assertLogs("idotmatrix.apps.digital_picture_frame", level="INFO") as logs:
                self.frame.watch_folder(self.root, **kwargs)
        self.assertEqual(1, len(self.frame._filesystem_observers))
        return self.frame._filesystem_observers[0], "\n".join(logs.output)

    def test_default_is_auto(self):
        import inspect
        for method in (DigitalPictureFrame.watch_folder, DigitalPictureFrame.watch_folders):
            self.assertEqual(FileObserverType.AUTO, inspect.signature(method).parameters["observer_type"].default)

    def test_local_folder_gets_inotify(self):
        # GIVEN a folder on a local file system
        # WHEN it is watched with the default watcher
        observer, log = self._watch(self._mountinfo("ext4"))

        # THEN it gets inotify, and the log says so
        self.assertIsInstance(observer, InotifyObserver)
        self.assertIn("inotify", log)

    def test_network_folders_get_polling(self):
        for fs_type in ("nfs4", "cifs", "fuse.sshfs", "9p"):
            with self.subTest(fs_type):
                self._stop_observers()
                self.frame._filesystem_observers.clear()
                # GIVEN a folder on a network or FUSE file system
                # WHEN it is watched with the default watcher
                observer, log = self._watch(self._mountinfo(fs_type))

                # THEN it gets polling, and the log says why
                self.assertIsInstance(observer, PollingObserver)
                self.assertIn(fs_type, log)

    def test_unknown_file_system_gets_inotify(self):
        # GIVEN a system where the file system of the folder cannot be found out
        # WHEN it is watched with the default watcher
        observer, _ = self._watch(None)

        # THEN it gets inotify
        self.assertIsInstance(observer, InotifyObserver)

    def test_explicit_inotify_stays_inotify_on_a_network_folder(self):
        observer, _ = self._watch(self._mountinfo("nfs"), FileObserverType.INOTIFY)
        self.assertIsInstance(observer, InotifyObserver)

    def test_explicit_polling_stays_polling_on_a_local_folder(self):
        observer, _ = self._watch(self._mountinfo("ext4"), FileObserverType.POLLING)
        self.assertIsInstance(observer, PollingObserver)

    def test_inotify_that_fails_to_start_falls_back_to_polling(self):
        # GIVEN a system where the inotify watch limit is reached
        error = OSError(errno.ENOSPC, "inotify watch limit reached")
        with patch.object(InotifyObserver, "start", side_effect=error):
            # WHEN a local folder is watched with the default watcher
            observer, log = self._watch(self._mountinfo("ext4"))

        # THEN it gets polling, with a warning
        self.assertIsInstance(observer, PollingObserver)
        self.assertTrue(observer.is_alive())
        self.assertRegex(log, r"WARNING:.*inotify watch limit reached")

    def test_explicit_inotify_that_fails_to_start_raises(self):
        error = OSError(errno.EMFILE, "inotify instance limit reached")
        with patch.object(InotifyObserver, "start", side_effect=error):
            with self.assertRaises(OSError):
                self.frame.watch_folder(self.root, observer_type=FileObserverType.INOTIFY)

    def test_missing_folder_raises_with_the_default_watcher(self):
        # GIVEN a folder that does not exist
        # WHEN it is watched with the default watcher
        # THEN it raises, instead of falling back to polling, which cannot watch it either
        with self.assertRaises(FileNotFoundError):
            self.frame.watch_folder(self.root / "missing")


class TestWithoutInotify(TestBase):
    """macOS and Windows have no inotify: importing watchdog's inotify observer fails there."""

    def _import_without_inotify(self):
        name = "idotmatrix.apps.digital_picture_frame"
        original = sys.modules[name]
        self.addCleanup(setattr, idotmatrix.apps, "digital_picture_frame", original)
        # None in sys.modules makes the import raise ImportError, as the missing inotify does on those systems
        modules = patch.dict(sys.modules, {"watchdog.observers.inotify": None})
        modules.start()
        self.addCleanup(modules.stop)
        sys.modules.pop(name)
        return importlib.import_module(name)

    def test_module_can_be_imported(self):
        # GIVEN a system without inotify
        # WHEN the picture frame is imported
        module = self._import_without_inotify()

        # THEN it is there
        self.assertTrue(hasattr(module, "DigitalPictureFrame"))

    async def test_polling_watcher_works(self):
        # GIVEN a system without inotify and a picture frame on it
        module = self._import_without_inotify()
        frame = module.DigitalPictureFrame(device_client=_client())
        with TemporaryDirectory() as folder:
            # WHEN a folder is watched with the polling watcher
            frame.watch_folder(folder, observer_type=module.FileObserverType.POLLING)

            # THEN it watches the folder
            self.assertEqual(1, len(frame._filesystem_observers))
            for observer in frame._filesystem_observers:
                observer.stop()
                observer.join(timeout=2)

    async def test_inotify_watcher_raises(self):
        # GIVEN a system without inotify and a picture frame on it
        module = self._import_without_inotify()
        frame = module.DigitalPictureFrame(device_client=_client())
        with TemporaryDirectory() as folder:
            # WHEN a folder is watched with inotify
            # THEN the missing inotify raises
            with self.assertRaises(ImportError):
                frame.watch_folder(folder, observer_type=module.FileObserverType.INOTIFY)

    async def test_default_watcher_polls(self):
        # GIVEN a system without inotify and a picture frame on it
        module = self._import_without_inotify()
        frame = module.DigitalPictureFrame(device_client=_client())
        with TemporaryDirectory() as folder:
            # WHEN a folder is watched with the default watcher
            with self.assertLogs("idotmatrix.apps.digital_picture_frame", level="INFO") as logs:
                frame.watch_folder(folder)

            # THEN it gets polling, and the log says why
            self.assertEqual([PollingObserver], [type(observer) for observer in frame._filesystem_observers])
            self.assertIn("inotify", "\n".join(logs.output))
            for observer in frame._filesystem_observers:
                observer.stop()
                observer.join(timeout=2)
