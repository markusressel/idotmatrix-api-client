from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock

from PIL import Image

from idotmatrix.client import IDotMatrixClient
from idotmatrix.modules.gif import GifModule
from idotmatrix.modules.image import ImageModule
from idotmatrix.modules.materials import MaterialsModule
from idotmatrix.screensize import ScreenSize
from idotmatrix.util.image_utils import ResizeMode
from tests import TestBase
from tests.media_fixtures import GIFS


class TestMaterialsModule(TestBase):

    def setUp(self):
        super().setUp()
        self.connection_manager = AsyncMock()
        self.gif = GifModule(connection_manager=self.connection_manager, screen_size=ScreenSize.SIZE_64x64)
        self.image = ImageModule(connection_manager=self.connection_manager, screen_size=ScreenSize.SIZE_64x64)
        self.under_test = MaterialsModule(connection_manager=self.connection_manager, gif=self.gif, image=self.image)

    def _headers(self):
        """The 16 byte headers of the uploads (first BLE packet of each chunk), one list per upload."""
        uploads = []
        for call in self.connection_manager.send_packets.await_args_list:
            uploads.append([bytes(chunk[0][:16]) for chunk in call.kwargs["packets"]])
        return uploads

    async def test_clear_all_slots(self):
        # WHEN
        await self.under_test.clear()

        # THEN the command of the official app: length, command, number of slots, slots
        self.connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(bytes.fromhex("11000201" "0c" "000102030405060708090a0b")), response=True)

    async def test_clear_some_slots(self):
        # WHEN
        await self.under_test.clear([3, 1])

        # THEN
        self.connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(bytes.fromhex("07000201" "02" "0103")), response=True)

    async def test_clear_rejects_invalid_slots(self):
        for slots in ([12], [-1], [1, 1], [], ["1"], [True]):
            with self.subTest(slots=slots):
                with self.assertRaises(ValueError):
                    await self.under_test.clear(slots)
        self.connection_manager.send_bytes.assert_not_awaited()

    async def test_store_reports_the_progress_of_each_file(self):
        # GIVEN uploads that report two chunks
        gif = self._test_data_folder / "demo.gif"
        image = self._test_data_folder / "demo_64.png"

        async def upload(**kwargs):
            kwargs["progress"](1, 2)
            kwargs["progress"](2, 2)

        self.gif.upload_gif_file = AsyncMock(side_effect=upload)
        self.image.show_image_file = AsyncMock(side_effect=upload)
        reported = []

        # WHEN the files are stored, and again
        await self.under_test.store([gif, image], progress=lambda *args: reported.append(args))
        await self.under_test.store([gif, image], progress=lambda *args: reported.append(args))

        # THEN the second time they are in their slots already
        self.assertEqual([(1, 2, 1, 2), (1, 2, 2, 2), (2, 2, 1, 2), (2, 2, 2, 2), (1, 2, 1, 1), (2, 2, 1, 1)], reported)

    async def test_store_puts_files_into_the_slots_in_order(self):
        # GIVEN
        gif = self._test_data_folder / "demo.gif"
        image = self._test_data_folder / "demo_64.png"

        # WHEN
        used = await self.under_test.store([gif, image], slots=[7, 4], display_time=30)

        # THEN each file goes into one slot, in the order of the slot numbers, and nothing is deleted
        self.assertEqual([4, 7], used)
        self.connection_manager.send_bytes.assert_not_awaited()
        gif_header, image_header = [headers[0] for headers in self._headers()]
        self.assertEqual((1, 4, 30), (gif_header[2], gif_header[15], int.from_bytes(gif_header[13:15], "little")))
        self.assertEqual((2, 7, 30), (image_header[2], image_header[15], int.from_bytes(image_header[13:15], "little")))

    async def test_store_defaults_to_all_slots_and_deletes_the_others(self):
        # WHEN
        used = await self.under_test.store([self._test_data_folder / "demo_64.png"] * 2)

        # THEN only as many slots as files are filled, from the first one, the rest of the allowed slots is emptied
        self.assertEqual([0, 1], used)
        self.connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(bytes.fromhex("0f000201" "0a" "02030405060708090a0b")), response=True)

    async def test_store_only_deletes_unused_slots_that_are_allowed(self):
        # WHEN
        await self.under_test.store([self._test_data_folder / "demo_64.png"], slots=[5, 6, 8])

        # THEN slot 5 gets the file, 6 and 8 are emptied, all others are left alone
        self.connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(bytes.fromhex("07000201" "02" "0608")), response=True)

    async def test_store_without_clearing_unused_slots(self):
        # WHEN
        await self.under_test.store([self._test_data_folder / "demo_64.png"], clear_unused=False)

        # THEN
        self.connection_manager.send_bytes.assert_not_awaited()

    async def test_store_rejects_more_files_than_slots(self):
        with self.assertRaisesRegex(ValueError, "3 files do not fit into 2 slots"):
            await self.under_test.store([self._test_data_folder / "demo_64.png"] * 3, slots=[0, 1])

        self.connection_manager.send_bytes.assert_not_awaited()
        self.connection_manager.send_packets.assert_not_awaited()

    async def test_store_rejects_an_invalid_display_time(self):
        for display_time in (0, 70000, "5"):
            with self.subTest(display_time=display_time):
                with self.assertRaises(ValueError):
                    await self.under_test.store([self._test_data_folder / "demo_64.png"], display_time=display_time)

    async def test_store_rejects_invalid_options_before_anything_is_sent(self):
        # GIVEN a GIF after a picture, so that the GIF options are only used for the second file
        files = [self._test_data_folder / "demo_64.png", self._test_data_folder / "demo.gif"]
        for kwargs in ({"background_color": "nocolor"}, {"max_size_kb": 0}, {"max_size_kb": "50"}):
            with self.subTest(kwargs=kwargs):
                # WHEN
                with self.assertRaises(ValueError):
                    await self.under_test.store(files, slots=[0, 1, 2], **kwargs)

                # THEN no slot was emptied and no file was sent
                self.connection_manager.send_bytes.assert_not_awaited()
                self.connection_manager.send_packets.assert_not_awaited()

    async def test_store_rejects_an_invalid_max_size_for_pictures_too(self):
        # WHEN
        with self.assertRaises(ValueError):
            await self.under_test.store([self._test_data_folder / "demo_64.png"], max_size_kb=-1)

        # THEN
        self.connection_manager.send_bytes.assert_not_awaited()
        self.connection_manager.send_packets.assert_not_awaited()

    async def test_store_nothing(self):
        self.assertEqual([], await self.under_test.store([]))
        self.connection_manager.send_bytes.assert_not_awaited()


class TestMaterialsPlanning(TestBase):
    """What is already in a slot stays there, only what is new is transferred."""

    def setUp(self):
        super().setUp()
        self.connection_manager = AsyncMock()
        self.gif = GifModule(connection_manager=self.connection_manager, screen_size=ScreenSize.SIZE_64x64)
        self.image = ImageModule(connection_manager=self.connection_manager, screen_size=ScreenSize.SIZE_64x64)
        self.under_test = MaterialsModule(connection_manager=self.connection_manager, gif=self.gif, image=self.image)
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def _picture(self, name: str, color: int) -> Path:
        path = Path(self.folder.name) / name
        Image.new("RGB", (64, 64), (color, 0, 0)).save(path)
        return path

    def _uploads(self) -> list[int]:
        """The slots that data was transferred to, in order."""
        return [call.kwargs["packets"][0][0][15] for call in self.connection_manager.send_packets.await_args_list]

    async def test_the_same_files_are_not_transferred_again(self):
        # GIVEN
        files = [self._picture(f"{n}.png", n) for n in range(3)]
        slots = await self.under_test.store(files)
        self.connection_manager.send_packets.reset_mock()

        # WHEN
        again = await self.under_test.store(files)

        # THEN
        self.assertEqual(slots, again)
        self.connection_manager.send_packets.assert_not_awaited()

    async def test_files_in_another_order_keep_their_slots(self):
        # GIVEN
        files = [self._picture(f"{n}.png", n) for n in range(3)]
        slots = await self.under_test.store(files)
        self.connection_manager.send_packets.reset_mock()

        # WHEN
        reordered = await self.under_test.store(files[::-1])

        # THEN nothing is transferred and every file stays in its slot (the device cycles in the order of the slots)
        self.assertEqual(slots[::-1], reordered)
        self.connection_manager.send_packets.assert_not_awaited()

    async def test_only_the_new_file_is_transferred_into_the_slot_that_is_no_longer_needed(self):
        # GIVEN
        files = [self._picture(f"{n}.png", n) for n in range(3)]
        await self.under_test.store(files, slots=[0, 1, 2])
        self.connection_manager.send_packets.reset_mock()

        # WHEN the first file is replaced by a new one
        new = self._picture("new.png", 99)
        slots = await self.under_test.store([new, files[1], files[2]], slots=[0, 1, 2])

        # THEN
        self.assertEqual([0, 1, 2], slots)
        self.assertEqual([0], self._uploads())

    async def test_a_file_that_is_added_in_front_does_not_move_the_others(self):
        # GIVEN
        files = [self._picture(f"{n}.png", n) for n in range(3)]
        await self.under_test.store(files, slots=[0, 1, 2, 3])
        self.connection_manager.send_packets.reset_mock()

        # WHEN
        slots = await self.under_test.store([self._picture("new.png", 99)] + files, slots=[0, 1, 2, 3])

        # THEN
        self.assertEqual([3, 0, 1, 2], slots)
        self.assertEqual([3], self._uploads())

    async def test_changed_content_options_or_display_time_are_transferred_again(self):
        # GIVEN
        file = self._picture("a.png", 1)
        await self.under_test.store([file], slots=[0], display_time=10)
        changes = ({"display_time": 20}, {"palletize": True}, {"background_color": (1, 2, 3)}, {"colors": 16},
                   {"max_size_kb": 50})
        for kwargs in changes:
            with self.subTest(kwargs=kwargs):
                self.connection_manager.send_packets.reset_mock()

                # WHEN
                await self.under_test.store([file], slots=[0], **{"display_time": 10, **kwargs})
                await self.under_test.store([file], slots=[0], display_time=10)

                # THEN
                self.assertEqual([0, 0], self._uploads())

        self.connection_manager.send_packets.reset_mock()
        file.write_bytes(self._picture("b.png", 2).read_bytes())
        await self.under_test.store([file], slots=[0], display_time=10)
        self.assertEqual([0], self._uploads())

    async def test_verify_sends_everything_again(self):
        # GIVEN
        files = [self._picture(f"{n}.png", n) for n in range(2)]
        await self.under_test.store(files)
        self.connection_manager.send_packets.reset_mock()

        # WHEN
        await self.under_test.store(files, verify=True)

        # THEN
        self.assertEqual(2, len(self._uploads()))

    async def test_verify_deletes_unused_slots_that_are_remembered_as_empty(self):
        # GIVEN slots 2 and 3 were emptied by this module, then something else (the app) may have filled them
        file = self._picture("a.png", 1)
        await self.under_test.clear([1, 2, 3])
        self.connection_manager.send_bytes.reset_mock()

        # WHEN
        await self.under_test.store([file], slots=[1, 2, 3], verify=True)

        # THEN they are deleted anyway
        self.connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(bytes.fromhex("07000201" "02" "0203")), response=True)

    async def test_an_error_in_progress_for_a_stored_file_is_logged(self):
        # GIVEN files that are in their slots already, and a progress function that fails
        files = [self._picture(f"{n}.png", n) for n in range(2)]
        await self.under_test.store(files)
        reported = []

        def progress(*args):
            reported.append(args)
            raise RuntimeError("broken")

        # WHEN
        with self.assertLogs("idotmatrix.modules.materials", level="ERROR"):
            slots = await self.under_test.store(files, progress=progress)

        # THEN store goes on and reports every file
        self.assertEqual([0, 1], slots)
        self.assertEqual([(1, 2, 1, 1), (2, 2, 1, 1)], reported)

    async def test_keep_order_puts_the_files_into_the_slots_in_order(self):
        # GIVEN
        files = [self._picture(f"{n}.png", n) for n in range(2)]
        await self.under_test.store(files)

        # WHEN
        slots = await self.under_test.store(files[::-1], keep_order=True)

        # THEN
        self.assertEqual([0, 1], slots)

    async def test_slots_that_are_known_to_be_empty_are_not_deleted_again(self):
        # GIVEN
        file = self._picture("a.png", 1)
        await self.under_test.store([file], slots=[0, 1, 2])
        self.assertEqual(1, self.connection_manager.send_bytes.await_count)  # the unused slots 1 and 2
        self.connection_manager.send_bytes.reset_mock()

        # WHEN
        await self.under_test.store([file], slots=[0, 1, 2])

        # THEN
        self.connection_manager.send_bytes.assert_not_awaited()

    async def test_a_slot_whose_upload_failed_is_not_trusted(self):
        # GIVEN
        file = self._picture("a.png", 1)
        self.connection_manager.send_packets.side_effect = [RuntimeError("lost"), None]
        with self.assertRaises(RuntimeError):
            await self.under_test.store([file], slots=[0])

        # WHEN
        await self.under_test.store([file], slots=[0])

        # THEN it was sent again
        self.assertEqual(2, self.connection_manager.send_packets.await_count)

    async def test_clear_forgets_the_slots(self):
        # GIVEN
        file = self._picture("a.png", 1)
        await self.under_test.store([file], slots=[0])
        await self.under_test.clear([0])
        self.connection_manager.send_packets.reset_mock()

        # WHEN
        await self.under_test.store([file], slots=[0])

        # THEN
        self.assertEqual([0], self._uploads())


class TestSlotMemoryOfTheClient(TestBase):
    """The other modules of the client that write or delete slots tell `client.materials` about it."""

    def setUp(self):
        super().setUp()
        self.client = IDotMatrixClient(screen_size=ScreenSize.SIZE_64x64, install_signal_handlers=False)
        self.connection_manager = AsyncMock()
        self.client._connection_manager = self.connection_manager
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def _picture(self, name: str, color: int) -> Path:
        path = Path(self.folder.name) / name
        Image.new("RGB", (64, 64), (color, 0, 0)).save(path)
        return path

    def _uploads(self) -> list[int]:
        """The slots that data was transferred to, in order."""
        return [call.kwargs["packets"][0][0][15] for call in self.connection_manager.send_packets.await_args_list]

    async def test_files_are_sent_again_after_all_slots_were_deleted(self):
        files = [self._picture(f"{n}.png", n) for n in range(2)]
        for delete in (self.client.gif.clear_storage, self.client.system.delete_device_data):
            with self.subTest(delete=delete.__qualname__):
                # GIVEN
                await self.client.materials.store(files, slots=[0, 1])
                self.connection_manager.send_packets.reset_mock()
                self.connection_manager.send_bytes.reset_mock()

                # WHEN all slots are deleted without client.materials, and the same files are stored again
                await delete()
                await self.client.materials.store(files, slots=[0, 1])

                # THEN they are sent again, and the deleted slots are not deleted a second time
                self.assertEqual([0, 1], self._uploads())
                self.connection_manager.send_bytes.assert_awaited_once()

    async def test_a_slot_that_was_written_directly_is_not_trusted(self):
        file = self._picture("a.png", 1)
        other = self._picture("b.png", 2)
        gif = await self.client.gif.convert_gif_file(self._test_data_folder / "demo.gif")
        writes = {
            "show_image_file": lambda: self.client.image.show_image_file(other, slot=0),
            "show_image_data": lambda: self.client.image.show_image_data(other.read_bytes(), slot=0),
            "upload_gif_file": lambda: self.client.gif.upload_gif_file(self._test_data_folder / "demo.gif", slot=0),
            "upload_gif_data": lambda: self.client.gif.upload_gif_data(gif.data, slot=0),
        }
        for name, write in writes.items():
            with self.subTest(write=name):
                # GIVEN
                await self.client.materials.store([file], slots=[0])
                await write()
                self.connection_manager.send_packets.reset_mock()

                # WHEN
                await self.client.materials.store([file], slots=[0])

                # THEN the file is sent again into the slot that was overwritten
                self.assertEqual([0], self._uploads())

    async def test_a_slot_that_was_written_directly_is_deleted_if_it_gets_no_file(self):
        # GIVEN slot 1 is known to be empty, then something is stored in it directly
        file = self._picture("a.png", 1)
        await self.client.materials.store([file], slots=[0, 1])
        await self.client.image.show_image_file(self._picture("b.png", 2), slot=1)
        self.connection_manager.send_bytes.reset_mock()

        # WHEN
        await self.client.materials.store([file], slots=[0, 1])

        # THEN
        self.connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(bytes.fromhex("06000201" "01" "01")), response=True)


class TestUploadWithSlot(TestBase):

    async def test_gif_goes_into_the_slot_with_the_display_time(self):
        # GIVEN
        connection_manager = AsyncMock()
        under_test = GifModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_64x64)

        # WHEN
        await under_test.upload_gif_file(self._test_data_folder / "demo.gif", slot=3, display_time=300)

        # THEN
        header = bytes(connection_manager.send_packets.await_args.kwargs["packets"][0][0][:16])
        self.assertEqual(3, header[15])
        self.assertEqual(300, int.from_bytes(header[13:15], "little"))

    async def test_image_goes_into_the_slot_with_the_display_time(self):
        # GIVEN
        connection_manager = AsyncMock()
        under_test = ImageModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_64x64)

        # WHEN
        await under_test.show_image_file(self._test_data_folder / "demo_64.png", slot=11, display_time=10)

        # THEN
        header = bytes(connection_manager.send_packets.await_args.kwargs["packets"][0][0][:16])
        self.assertEqual(11, header[15])
        self.assertEqual(10, int.from_bytes(header[13:15], "little"))

    async def test_without_a_slot_it_is_shown_right_away(self):
        # GIVEN
        connection_manager = AsyncMock()
        gif = GifModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_64x64)
        image = ImageModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_64x64)

        # WHEN
        await gif.upload_gif_file(self._test_data_folder / "demo.gif")
        await image.show_image_file(self._test_data_folder / "demo_64.png")

        # THEN the index is 13 (show now), the time is still the 5 s of the app
        for call in connection_manager.send_packets.await_args_list:
            header = bytes(call.kwargs["packets"][0][0][:16])
            self.assertEqual(13, header[15])
            self.assertEqual(5, int.from_bytes(header[13:15], "little"))

    async def test_invalid_slot_or_time(self):
        connection_manager = AsyncMock()
        gif = GifModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_64x64)
        image = ImageModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_64x64)

        for upload in (gif.upload_gif_file, image.show_image_file):
            for kwargs in ({"slot": 12}, {"slot": -1}, {"slot": 1, "display_time": 0}):
                with self.subTest(upload=upload.__name__, kwargs=kwargs):
                    with self.assertRaises(ValueError):
                        await upload(self._test_data_folder / "demo.gif", **kwargs)
        connection_manager.send_packets.assert_not_awaited()


class TestStoreScalesAnimations(TestBase):

    async def test_palletize_picks_how_the_frames_of_an_animation_are_scaled(self):
        with TemporaryDirectory() as tmp:
            file = GIFS["pixel_art"](Path(tmp) / "pixel_art.gif")
            for palletize, nearest in ((None, True), (True, True), (False, False)):
                with self.subTest(palletize=palletize):
                    # GIVEN
                    connection_manager = AsyncMock()
                    gif = GifModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_16x16)
                    image = ImageModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_16x16)
                    under_test = MaterialsModule(connection_manager=connection_manager, gif=gif, image=image)

                    # WHEN
                    await under_test.store([file], slots=[0], palletize=palletize, clear_unused=False)

                    # THEN None means pixel by pixel for an animation, like True
                    expected = gif._load_gif_and_adapt_to_canvas(
                        file_path=file, canvas_size=16, resize_mode=ResizeMode.FIT, palletize=nearest)
                    packets = connection_manager.send_packets.await_args.kwargs["packets"]
                    self.assertEqual(expected, b"".join(b"".join(ble)[16:] for ble in packets))
