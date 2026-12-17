from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock

from idotmatrix.modules.gif import GifModule
from idotmatrix.modules.image import ImageModule
from idotmatrix.screensize import ScreenSize
from idotmatrix.util.conversion import (
    ConvertedMedia, can_send_as_is, convert_file, estimate_upload_seconds, UPLOAD_SECONDS_FIXED,
)
from tests import TestBase
from tests.media_fixtures import GIFS


def _sent(connection_manager: AsyncMock) -> bytes:
    """The file a mocked upload transferred, without the headers of the chunks."""
    packets = connection_manager.send_packets.await_args.kwargs.get("packets")
    if packets is None:
        packets = connection_manager.send_packets.await_args.args[0]
    return b"".join(b"".join(ble)[16:] for ble in packets)


class TestEstimateUploadSeconds(TestBase):

    def test_the_time_grows_with_the_size(self):
        # the measurements on a 64x64: 42 KB took 4.4 s, 132 KB 13 s
        self.assertAlmostEqual(UPLOAD_SECONDS_FIXED, estimate_upload_seconds(0))
        self.assertAlmostEqual(4.4, estimate_upload_seconds(42 * 1024), delta=0.2)
        self.assertAlmostEqual(13, estimate_upload_seconds(132 * 1024), delta=0.5)

    def test_a_size_that_is_not_one_is_refused(self):
        for size in (-1, 1.5, "10", True, None):
            with self.subTest(size=size):
                with self.assertRaises(ValueError):
                    estimate_upload_seconds(size)


class TestConvertFile(TestBase):

    def test_an_animation_becomes_a_gif_that_can_be_sent_as_it_is_on_every_screen(self):
        for screen in ScreenSize:
            with self.subTest(screen=screen.name):
                # WHEN
                converted = convert_file(self._test_data_folder / "demo.gif", screen)

                # THEN
                self.assertTrue(converted.animated)
                self.assertTrue(converted.data.startswith(b"GIF8"))
                self.assertEqual(screen.value, (converted.width, converted.height))
                self.assertEqual({screen.value}, {frame.size for frame in converted.frames})
                self.assertEqual(len(converted.frames), len(converted.durations))
                self.assertTrue(can_send_as_is(converted.data, screen))
                self.assertAlmostEqual(estimate_upload_seconds(len(converted.data)), converted.upload_seconds)

    def test_every_kind_of_animation_can_be_sent_as_it_is_after_the_conversion(self):
        with TemporaryDirectory() as tmp:
            for name, create in GIFS.items():
                path = create(Path(tmp) / f"{name}.gif")
                for colors in (256, "auto"):
                    with self.subTest(gif=name, colors=colors):
                        converted = convert_file(path, ScreenSize.SIZE_32x32, colors=colors, max_size_kb=40)
                        if converted.animated:
                            self.assertTrue(can_send_as_is(converted.data, ScreenSize.SIZE_32x32))

    def test_a_picture_becomes_a_png_or_raw_pixels(self):
        # WHEN
        png = convert_file(self._test_data_folder / "demo_64.png", ScreenSize.SIZE_32x32)
        raw = convert_file(self._test_data_folder / "demo_64.png", ScreenSize.SIZE_32x32, png=False)

        # THEN
        self.assertFalse(png.animated)
        self.assertTrue(png.is_png)
        self.assertEqual(32 * 32 * 3, len(raw.data))
        self.assertFalse(raw.is_png)
        self.assertEqual(png.frames[0].tobytes(), raw.frames[0].tobytes())
        self.assertLess(png.upload_seconds, raw.upload_seconds)

    def test_invalid_arguments_are_refused(self):
        with self.assertRaises(ValueError):
            convert_file(self._test_data_folder / "demo.gif", ScreenSize.SIZE_32x32, colors=1)
        with self.assertRaises(ValueError):
            convert_file(self._test_data_folder / "demo.gif", ScreenSize.SIZE_32x32, max_size_kb=0)
        with self.assertRaises(ValueError):
            convert_file(self._test_data_folder / "demo_64.png", ScreenSize.SIZE_32x32, colors=300)
        for file in ("demo.gif", "demo_64.png"):
            with self.subTest(file=file), self.assertRaises(ValueError):
                convert_file(self._test_data_folder / file, ScreenSize.SIZE_32x32, background_color=None)


class TestCanSendAsIs(TestBase):

    def test_a_gif_of_another_size_or_over_the_limit_is_not_sent_as_it_is(self):
        data = convert_file(self._test_data_folder / "demo.gif", ScreenSize.SIZE_32x32).data

        self.assertTrue(can_send_as_is(data, (32, 32)))
        self.assertTrue(can_send_as_is(data, 32))
        self.assertFalse(can_send_as_is(data, ScreenSize.SIZE_64x64))
        self.assertFalse(can_send_as_is(data, ScreenSize.SIZE_32x32, max_size_kb=len(data) // 1024 - 1))
        self.assertFalse(can_send_as_is(b"not a gif", ScreenSize.SIZE_32x32))


class TestConvertThenSend(TestBase):
    """Converting first and sending the result is the same upload as the method that does both."""

    async def test_a_gif(self):
        # GIVEN
        direct, split = AsyncMock(), AsyncMock()
        path = self._test_data_folder / "demo.gif"

        # WHEN
        await GifModule(connection_manager=direct, screen_size=ScreenSize.SIZE_64x64).upload_gif_file(path)
        module = GifModule(connection_manager=split, screen_size=ScreenSize.SIZE_64x64)
        converted = await module.convert_gif_file(path)
        await module.upload_gif_data(converted.data)

        # THEN
        self.assertIsInstance(converted, ConvertedMedia)
        self.assertEqual(_sent(direct), _sent(split))
        self.assertEqual(converted.data, _sent(split))
        self.assertEqual(convert_file(path, ScreenSize.SIZE_64x64).data, converted.data)

    async def test_a_picture(self):
        for png in (True, False):
            with self.subTest(png=png):
                # GIVEN
                direct, split = AsyncMock(), AsyncMock()
                path = self._test_data_folder / "demo_64.png"

                # WHEN
                await ImageModule(connection_manager=direct, screen_size=ScreenSize.SIZE_32x32).show_image_file(
                    path, png=png, slot=3)
                module = ImageModule(connection_manager=split, screen_size=ScreenSize.SIZE_32x32)
                converted = await module.convert_image_file(path, png=png)
                await module.show_image_data(converted.data, slot=3)

                # THEN
                self.assertEqual(_sent(direct), _sent(split))
                self.assertEqual(converted.data, _sent(split))
                self.assertEqual(convert_file(path, ScreenSize.SIZE_32x32, png=png).data, converted.data)

    async def test_image_data_that_does_not_fit_the_screen_is_refused(self):
        module = ImageModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_32x32)
        png_64 = convert_file(self._test_data_folder / "demo_64.png", ScreenSize.SIZE_64x64).data

        with self.assertRaisesRegex(ValueError, "64x64, the screen 32x32"):
            await module.show_image_data(png_64)
        with self.assertRaisesRegex(ValueError, "3072 bytes"):
            await module.show_image_data(b"\x00" * 100)
