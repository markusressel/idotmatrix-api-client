import io
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from PIL import Image, ImageChops

from idotmatrix.modules.gif import GifModule
from idotmatrix.screensize import ScreenSize
from idotmatrix.util import image_utils
from idotmatrix.util.image_utils import ResizeMode
from tests import TestBase


class TestGifModule(TestBase):

    async def test_upload_gif_file(self):
        # GIVEN
        connection_manager = AsyncMock()
        under_test = GifModule(
            connection_manager=connection_manager,
            screen_size=ScreenSize.SIZE_64x64,
        )

        # WHEN
        await under_test.upload_gif_file(file_path=self._test_data_folder / "demo.gif")

        # THEN
        connection_manager.send_packets.assert_awaited_once()
        kwargs = connection_manager.send_packets.await_args.kwargs
        self.assertTrue(kwargs["response"])
        self.assertTrue(kwargs["wait_for_ack"])

        # every protocol chunk is a list of BLE packets, with a 16 byte header in front of up to 4096 bytes of GIF
        chunks = [b"".join(ble_packets) for ble_packets in kwargs["packets"]]
        gif = b"".join(chunk[16:] for chunk in chunks)
        for index, chunk in enumerate(chunks):
            self.assertEqual(len(chunk), int.from_bytes(chunk[0:2], "little"))
            self.assertEqual(2 if index else 0, chunk[4])
            self.assertEqual(len(gif), int.from_bytes(chunk[5:9], "little"))
            self.assertEqual(zlib.crc32(gif), int.from_bytes(chunk[9:13], "little"))
            self.assertEqual(13, chunk[15])
            self.assertEqual(5, int.from_bytes(chunk[13:15], "little"))
            self.assertLessEqual(len(chunk) - 16, 4096)

        image = Image.open(io.BytesIO(gif))
        self.assertEqual((64, 64), image.size)
        self.assertEqual(Image.open(self._test_data_folder / "demo.gif").n_frames, image.n_frames)


def _color_table_sizes(data: bytes) -> tuple[int, list[int]]:
    """Returns the size of the global color table and the sizes of the local ones (0 = frame has none)."""
    position = 13
    global_size = 0
    if data[10] & 0x80:
        global_size = 2 << (data[10] & 7)
        position += 3 * global_size
    local_sizes = []
    while position < len(data) and data[position] != 0x3B:
        if data[position] == 0x21:  # extension block
            position += 2
            while data[position]:
                position += data[position] + 1
            position += 1
        elif data[position] == 0x2C:  # image
            flags = data[position + 9]
            position += 10
            size = 0
            if flags & 0x80:
                size = 2 << (flags & 7)
                position += 3 * size
            local_sizes.append(size)
            position += 1  # LZW minimum code size
            while data[position]:
                position += data[position] + 1
            position += 1
        else:
            raise AssertionError(f"unexpected block {data[position]:#x}")
    return global_size, local_sizes


def _table_size(data: bytes) -> int:
    """
    The size of the color table every frame of a GIF converted for the device uses (its local one, or the global one),
    after checking that it is the same for all frames.
    """
    global_size, local_sizes = _color_table_sizes(data)
    used = [size or global_size for size in local_sizes]
    assert used and len(set(used)) == 1 and used[0], f"global {global_size}, local color tables: {local_sizes}"
    return used[0]


class TestGifStorage(TestBase):

    async def test_clear_storage(self):
        connection_manager = AsyncMock()
        under_test = GifModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_64x64)

        await under_test.clear_storage()

        # the command the official app sends to delete all materials stored on the device
        connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray([17, 0, 2, 1, 12, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]),
            response=True,
        )


class TestGifEncoding(TestBase):
    """
    The device garbles or drops frames of GIFs whose color tables differ in size from frame to frame,
    which PIL produces whenever frames use a different number of colors.
    """

    def _create_gif(self, color_counts: list[int]) -> Path:
        frames = []
        for count in color_counts:
            frame = Image.new("RGB", (64, 64))
            for i in range(count):
                frame.paste((i * 7 % 256, i * 13 % 256, i * 29 % 256), (i % 64, 0, i % 64 + 1, 64))
            frames.append(frame.quantize(colors=256))
        path = Path(self._tmp.name) / "source.gif"
        frames[0].save(path, save_all=True, append_images=frames[1:], loop=0, duration=70)
        return path

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.under_test = GifModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_64x64)

    def _encode(self, color_counts: list[int], **kwargs) -> bytes:
        return self.under_test._load_gif_and_adapt_to_canvas(
            file_path=self._create_gif(color_counts),
            canvas_size=64,
            resize_mode=ResizeMode.FIT,
            **kwargs,
        )

    def test_all_color_tables_have_the_same_size(self):
        for palletize in (True, False):
            with self.subTest(palletize=palletize):
                data = self._encode([2, 20, 100, 3, 40], palletize=palletize)

                # as large as the frame with the most colors needs (64: one color per column), the global table
                # included
                self.assertEqual(64, _table_size(data))

    def test_the_color_tables_are_only_as_large_as_the_frames_need(self):
        for color_counts, expected in (([2, 3], 4), ([2, 13, 5], 16), ([2, 33, 5], 64)):
            with self.subTest(color_counts=color_counts):
                data = self._encode(color_counts)

                self.assertEqual(expected, _table_size(data))

    def test_fewer_colors_than_the_frames_have_limit_the_table(self):
        data = self._encode([2, 20, 100, 3, 40], colors=16)

        self.assertEqual(16, _table_size(data))

    def test_frame_count_and_duration_are_kept(self):
        data = self._encode([2, 20, 100, 3, 40])

        image = Image.open(io.BytesIO(data))

        self.assertEqual(5, image.n_frames)
        self.assertEqual(70, image.info["duration"])
        self.assertEqual(0, image.info["loop"])

    def test_frames_are_not_changed_by_padding_the_palette(self):
        data = self._encode([2, 20, 100], palletize=True)
        source = Image.open(self._create_gif([2, 20, 100]))

        image = Image.open(io.BytesIO(data))
        for index in range(3):
            source.seek(index)
            image.seek(index)
            self.assertEqual(source.convert("RGB").tobytes(), image.convert("RGB").tobytes())


class TestGifNotBlockingTheEventLoop(TestBase):

    async def test_gif_file_is_loaded_in_another_thread(self):
        import threading
        loop_thread = threading.get_ident()
        threads = []

        def load(self, **kwargs):
            threads.append(threading.get_ident())
            raise RuntimeError("stop here")

        under_test = GifModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_32x32)
        with patch.object(GifModule, "_load_gif_and_adapt_to_canvas", load):
            with self.assertRaises(RuntimeError):
                await under_test.upload_gif_file("whatever.gif")

        self.assertNotIn(loop_thread, threads)
        self.assertEqual(1, len(threads))


class TestGifOnA24x48Screen(TestBase):
    """A screen that is 48 pixels wide and 24 high. It draws a GIF from the top-left corner and cuts off the rest."""

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.under_test = GifModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_24x48)

    def _create_gif(self) -> Path:
        frames = [Image.new("RGB", (32, 32), color) for color in ((255, 0, 0), (0, 255, 0), (0, 0, 255))]
        path = Path(self._tmp.name) / "square.gif"
        frames[0].save(path, save_all=True, append_images=frames[1:], loop=0, duration=100)
        return path

    def test_frames_have_the_size_of_the_screen(self):
        for resize_mode in ResizeMode:
            with self.subTest(resize_mode=resize_mode.name):
                # WHEN
                data = self.under_test._load_gif_and_adapt_to_canvas(
                    file_path=self._create_gif(), canvas_size=ScreenSize.SIZE_24x48.value, resize_mode=resize_mode)

                # THEN every frame is 48 wide and 24 high
                image = Image.open(io.BytesIO(data))
                self.assertEqual((48, 24), image.size)
                self.assertEqual(3, image.n_frames)
                for index in range(image.n_frames):
                    image.seek(index)
                    self.assertEqual((48, 24), image.convert("RGB").size)

    def test_fit_centers_a_square_gif(self):
        # WHEN
        data = self.under_test._load_gif_and_adapt_to_canvas(
            file_path=self._create_gif(), canvas_size=(48, 24), resize_mode=ResizeMode.FIT)

        # THEN the 24x24 picture is in the middle, with black left and right of it
        image = Image.open(io.BytesIO(data))
        for index, color in enumerate(((255, 0, 0), (0, 255, 0), (0, 0, 255))):
            image.seek(index)
            frame = image.convert("RGB")
            self.assertEqual((0, 0, 0), frame.getpixel((11, 12)))
            self.assertEqual(color, frame.getpixel((12, 0)))
            self.assertEqual(color, frame.getpixel((35, 23)))
            self.assertEqual((0, 0, 0), frame.getpixel((36, 12)))

    async def test_upload_converts_to_the_size_of_the_screen(self):
        # GIVEN
        connection_manager = AsyncMock()
        under_test = GifModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_24x48)

        # WHEN
        with patch.object(GifModule, "_load_gif_and_adapt_to_canvas", return_value=b"GIF89a") as convert:
            await under_test.upload_gif_file(file_path="whatever.gif")

        # THEN
        self.assertEqual((48, 24), convert.call_args.kwargs["canvas_size"])
        connection_manager.send_packets.assert_awaited_once()


def _gif_bytes(frames: list, size: tuple[int, int] = (64, 64), **kwargs) -> bytes:
    out = io.BytesIO()
    frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:], loop=0, duration=100, **kwargs)
    return out.getvalue()


def _frame_rectangles(data: bytes) -> list[tuple[int, int, int, int]]:
    """(left, top, width, height) of every frame."""
    image = Image.open(io.BytesIO(data))
    rectangles = []
    for index in range(image.n_frames):
        image.seek(index)
        left, top, right, bottom = image.tile[0][1]
        rectangles.append((left, top, right - left, bottom - top))
    return rectangles


class TestGifDeltaFramesAndAsIs(TestBase):

    def _moving_dot(self) -> list:
        frames = []
        for i in range(4):
            frame = Image.new("RGB", (64, 64), (0, 0, 80))
            frame.paste((255, 255, 0), (i * 8, 10, i * 8 + 4, 14))
            frames.append(frame)
        return frames

    def test_frames_after_the_first_hold_only_what_changed(self):
        # GIVEN a dot that moves over a still background
        frames = self._moving_dot()

        # WHEN the GIF is written
        data = GifModule._save_gif(frames, [100] * 4, 256)

        # THEN the first frame is complete, the others only cover the dot's old and new place
        rectangles = _frame_rectangles(data)
        self.assertEqual((0, 0, 64, 64), rectangles[0])
        for left, top, width, height in rectangles[1:]:
            self.assertLessEqual(width * height, 12 * 4)
        # AND every frame looks like its source
        gif = Image.open(io.BytesIO(data))
        for index, frame in enumerate(frames):
            gif.seek(index)
            self.assertIsNone(ImageChops.difference(gif.convert("RGB"), frame).getbbox())

    def test_a_gif_made_for_the_screen_fits_as_it_is(self):
        data = GifModule._save_gif(self._moving_dot(), [100] * 4, 256)
        self.assertIsNone(image_utils.gif_unfit_reason(data, (64, 64)))

    def test_a_small_global_color_table_fits(self):
        # the gallery has GIFs with one global table of 4 to 16 entries, and they play completely (device test)
        small = [image_utils.pad_palette(frame, 4) for frame in image_utils.palettize_together(self._moving_dot(), 4)]
        data = image_utils.drop_repeated_color_tables(_gif_bytes(small, optimize=False, disposal=1))
        self.assertIsNone(image_utils.gif_unfit_reason(data, (64, 64)))

    def test_what_does_not_fit_the_device_is_named(self):
        cases = {
            "32x32 instead of 64x64": _gif_bytes([Image.new("RGB", (32, 32))] * 2),
            "not a GIF": b"\x89PNG....",
            "the file is cut off": GifModule._save_gif(self._moving_dot(), [100] * 4, 256)[:300],
        }
        for reason, data in cases.items():
            with self.subTest(reason=reason):
                self.assertEqual(reason, image_utils.gif_unfit_reason(data, (64, 64)))

    async def test_a_gif_is_sent_unchanged(self):
        # GIVEN a GIF made for the screen
        connection_manager = AsyncMock()
        under_test = GifModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_64x64)
        data = GifModule._save_gif(self._moving_dot(), [100] * 4, 256)

        # WHEN it is uploaded as it is
        await under_test.upload_gif_data(data)

        # THEN the chunks carry exactly its bytes
        chunks = [b"".join(ble_packets) for ble_packets in connection_manager.send_packets.await_args.kwargs["packets"]]
        self.assertEqual(data, b"".join(chunk[16:] for chunk in chunks))

    async def test_a_gif_that_does_not_fit_is_not_sent(self):
        connection_manager = AsyncMock()
        under_test = GifModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_64x64)

        with self.assertRaises(ValueError):
            await under_test.upload_gif_data(_gif_bytes([Image.new("RGB", (32, 32))] * 2))
        connection_manager.send_packets.assert_not_awaited()


class TestGifEveryScreenSize(TestBase):
    """Delta frames, the color tables and sending a GIF as it is do not depend on the size of the screen."""

    @staticmethod
    def _moving_dot(width: int, height: int) -> list:
        frames = []
        for i in range(4):
            frame = Image.new("RGB", (width, height), (0, 0, 80))
            frame.paste((255, 255, 0), (i * 3, 2, i * 3 + 2, 4))
            frames.append(frame)
        return frames

    def test_frames_after_the_first_are_only_the_changed_area_on_every_screen(self):
        for screen in ScreenSize:
            with self.subTest(screen=screen.name):
                width, height = screen.value
                frames = self._moving_dot(width, height)

                data = GifModule._save_gif(frames, [100] * 4, 256)

                rectangles = _frame_rectangles(data)
                self.assertEqual((0, 0, width, height), rectangles[0])
                self.assertTrue(all(w * h <= 5 * 2 for _, _, w, h in rectangles[1:]), rectangles)
                self.assertIsNone(image_utils.gif_unfit_reason(data, (width, height)))
                self.assertIsNotNone(image_utils.gif_unfit_reason(data, (width + 1, height)))

    async def test_a_gif_made_for_the_screen_is_sent_unchanged_on_every_screen(self):
        for screen in ScreenSize:
            with self.subTest(screen=screen.name):
                connection_manager = AsyncMock()
                under_test = GifModule(connection_manager=connection_manager, screen_size=screen)
                data = GifModule._save_gif(self._moving_dot(*screen.value), [100] * 4, 256)

                await under_test.upload_gif_data(data)

                packets = connection_manager.send_packets.await_args.kwargs["packets"]
                self.assertEqual(data, b"".join(b"".join(ble)[16:] for ble in packets))

    async def test_a_gif_of_another_screen_is_refused(self):
        under_test = GifModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_24x48)
        data = GifModule._save_gif(self._moving_dot(24, 48), [100] * 4, 256)  # 48 high instead of 48 wide

        with self.assertRaisesRegex(ValueError, "24x48 instead of 48x24"):
            await under_test.upload_gif_data(data)

    def test_a_file_is_converted_to_every_screen_with_delta_frames(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "dot.gif"
            frames = self._moving_dot(64, 64)
            frames[0].save(path, save_all=True, append_images=frames[1:], duration=100, loop=0)
            for screen in ScreenSize:
                with self.subTest(screen=screen.name):
                    module = GifModule(connection_manager=AsyncMock(), screen_size=screen)

                    data = module._load_gif_and_adapt_to_canvas(
                        file_path=path, canvas_size=screen.value, resize_mode=ResizeMode.FIT, palletize=True,
                        background_color=(0, 0, 0), duration_per_frame_in_ms=None, colors=256, max_size_kb=None,
                        overlay=None, shared_palette=False, max_color_error=5)

                    self.assertEqual(screen.value, Image.open(io.BytesIO(data)).size)
                    self.assertIsNone(image_utils.gif_unfit_reason(data, screen.value))
