import io
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock

from PIL import Image

from idotmatrix.modules.gif import GifModule
from idotmatrix.modules.image import ImageModule
from idotmatrix.screensize import ScreenSize
from idotmatrix.util.conversion import convert_file
from idotmatrix.util.image_utils import ResizeMode, palette_table_size, palettize, validate_colors
from tests import TestBase
from tests.gif_module_test import _table_size
from tests.media_fixtures import GIFS, IMAGES

# every screen and every resize mode is covered, but not every combination of them, which would take long
CASES = (
    (ScreenSize.SIZE_16x16, ResizeMode.FIT),
    (ScreenSize.SIZE_16x16, ResizeMode.FILL),
    (ScreenSize.SIZE_32x32, ResizeMode.STRETCH),
    (ScreenSize.SIZE_64x64, ResizeMode.FIT),
    (ScreenSize.SIZE_64x64, ResizeMode.FILL),
    (ScreenSize.SIZE_24x48, ResizeMode.FIT),
    (ScreenSize.SIZE_24x48, ResizeMode.FILL),
)


class TestConversionOfVariedMedia(TestBase):
    """The conversion has to produce something the device can show, whatever it is given."""

    @classmethod
    def setUpClass(cls):
        # generating the files is a good part of the time these tests take
        cls._tmp = TemporaryDirectory()
        cls.gifs = {name: create(Path(cls._tmp.name) / f"{name}.gif") for name, create in GIFS.items()}
        cls.images = {
            name: create(Path(cls._tmp.name) / f"{name}{'.jpg' if name.endswith('jpg') else '.png'}")
            for name, create in IMAGES.items()
        }

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _gif(self, name: str) -> Path:
        return self.gifs[name]

    def _image(self, name: str) -> Path:
        return self.images[name]

    def test_every_gif_becomes_a_valid_animation_of_the_screen_size(self):
        for name in GIFS:
            file = self._gif(name)
            for screen, resize_mode in CASES:
                with self.subTest(gif=name, screen=screen.name, resize_mode=resize_mode.name):
                    module = GifModule(connection_manager=AsyncMock(), screen_size=screen)

                    data = module._load_gif_and_adapt_to_canvas(
                        file_path=file, canvas_size=screen.value, resize_mode=resize_mode)

                    result = Image.open(io.BytesIO(data))
                    self.assertEqual("GIF", result.format)
                    self.assertEqual(screen.value, result.size)
                    self.assertGreaterEqual(result.n_frames, 1)
                    # the device garbles frames if the color tables differ
                    self.assertLessEqual(_table_size(data), 256)

    def test_the_frames_of_every_gif_have_a_usable_duration(self):
        for name in GIFS:
            with self.subTest(gif=name):
                module = GifModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_64x64)

                data = module._load_gif_and_adapt_to_canvas(
                    file_path=self._gif(name), canvas_size=64, resize_mode=ResizeMode.FIT)

                result = Image.open(io.BytesIO(data))
                for frame in range(result.n_frames):
                    result.seek(frame)
                    self.assertGreaterEqual(result.info["duration"], 10)

    def test_all_frames_and_their_own_delays_are_kept(self):
        # GIVEN an animation of 200 frames with alternating delays
        path = Path(self._tmp.name) / "delays.gif"
        frames = [Image.new("RGB", (64, 64), (i, 255 - i, 0)).quantize(256) for i in range(200)]
        delays = [100, 400] * 100
        frames[0].save(path, save_all=True, append_images=frames[1:], duration=delays, loop=0)
        module = GifModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_64x64)

        # WHEN
        data = module._load_gif_and_adapt_to_canvas(file_path=path, canvas_size=64, resize_mode=ResizeMode.FIT)

        # THEN
        result = Image.open(io.BytesIO(data))
        self.assertEqual(200, result.n_frames)
        got = []
        for frame in range(result.n_frames):
            result.seek(frame)
            got.append(result.info["duration"])
        self.assertEqual(delays, got)

    def test_animated_png_and_webp_keep_their_frame_durations(self):
        # Pillow reads the durations of an APNG as decimals and those of a WebP only when the frame is loaded
        frames = [Image.new("RGB", (64, 64), (i * 80, 0, 255 - i * 80)) for i in range(3)]
        module = GifModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_64x64)
        for extension in ("png", "webp", "gif"):
            with self.subTest(format=extension):
                # GIVEN an animation with frames of 200, 300 and 400 ms
                path = Path(self._tmp.name) / f"durations.{extension}"
                frames[0].save(path, save_all=True, append_images=frames[1:], duration=[200, 300, 400], loop=0)

                # WHEN
                data = module._load_gif_and_adapt_to_canvas(file_path=path, canvas_size=64, resize_mode=ResizeMode.FIT)

                # THEN every frame keeps its duration
                result = Image.open(io.BytesIO(data))
                got = []
                for frame in range(result.n_frames):
                    result.seek(frame)
                    got.append(result.info["duration"])
                self.assertEqual([200, 300, 400], got)

    def test_a_given_duration_is_used_for_all_frames(self):
        module = GifModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_64x64)

        data = module._load_gif_and_adapt_to_canvas(
            file_path=self._gif(next(iter(GIFS))), canvas_size=64, resize_mode=ResizeMode.FIT,
            duration_per_frame_in_ms=250)

        result = Image.open(io.BytesIO(data))
        for frame in range(result.n_frames):
            result.seek(frame)
            self.assertEqual(250, result.info["duration"])

    def test_frame_durations(self):
        self.assertEqual([100, 100, 20, 130], GifModule._frame_durations([None, 0, 12, 130], None))
        self.assertEqual([70, 70], GifModule._frame_durations([None, 130], 70))

    def test_short_frames_get_the_shortest_duration_a_gif_plays(self):
        # GIVEN an animated PNG of 60 frames per second (16 ms per frame)
        path = Path(self._tmp.name) / "fast.png"
        frames = [Image.new("RGB", (64, 64), (i * 80, 0, 0)) for i in range(3)]
        frames[0].save(path, save_all=True, append_images=frames[1:], duration=16, loop=0)
        module = GifModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_64x64)

        # WHEN
        data = module._load_gif_and_adapt_to_canvas(file_path=path, canvas_size=64, resize_mode=ResizeMode.FIT)

        # THEN the GIF has 20 ms: 10 ms would be read as "no duration" (100 ms) when it is converted again
        result = Image.open(io.BytesIO(data))
        self.assertEqual(20, result.info["duration"])
        self.assertEqual([20, 20, 20], GifModule._frame_durations([result.info["duration"]] * 3, None))

    async def test_invalid_durations_are_refused(self):
        connection_manager = AsyncMock()
        gif = GifModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_64x64)
        path = self._gif(next(iter(GIFS)))
        for value in (0, -5, 5, 10, 19, 655360, 25.5, "100", True):
            with self.subTest(value=value):
                # WHEN / THEN
                with self.assertRaises(ValueError):
                    await gif.upload_gif_file(path, duration_per_frame_in_ms=value)
                with self.assertRaises(ValueError):
                    convert_file(path, ScreenSize.SIZE_64x64, duration_per_frame_in_ms=value)
        connection_manager.send_packets.assert_not_awaited()

    async def test_valid_durations_are_kept(self):
        gif = GifModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_64x64)
        for value in (20, 655350):
            with self.subTest(value=value):
                converted = await gif.convert_gif_file(self._gif(next(iter(GIFS))), duration_per_frame_in_ms=value)

                self.assertEqual(value, Image.open(io.BytesIO(converted.data)).info["duration"])

    def test_thinning_out_keeps_the_duration_of_the_loop(self):
        frames = list(range(7))
        durations = [10, 20, 30, 40, 50, 60, 70]

        kept, kept_durations = GifModule._thin_out(frames, durations, 3)

        self.assertEqual([0, 3, 6], kept)
        self.assertEqual([60, 150, 70], kept_durations)
        self.assertEqual(sum(durations), sum(kept_durations))

    def test_palletize_is_the_default_of_an_animation(self):
        for name in GIFS:
            with self.subTest(gif=name):
                module = GifModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_16x16)

                # WHEN
                default, palletized = [
                    module._load_gif_and_adapt_to_canvas(
                        file_path=self._gif(name), canvas_size=16, resize_mode=ResizeMode.FIT, **kwargs)
                    for kwargs in ({}, {"palletize": True})
                ]

                # THEN
                self.assertEqual(default, palletized)

    def test_a_gif_without_palette_reduction_is_valid_too(self):
        for name in GIFS:
            with self.subTest(gif=name):
                module = GifModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_64x64)

                data = module._load_gif_and_adapt_to_canvas(
                    file_path=self._gif(name), canvas_size=64, resize_mode=ResizeMode.FIT, palletize=False)

                self.assertEqual((64, 64), Image.open(io.BytesIO(data)).size)

    def test_every_image_becomes_raw_pixels_of_the_screen_size(self):
        for name in IMAGES:
            file = self._image(name)
            for screen, resize_mode in CASES:
                for palletize in (False, True):
                    with self.subTest(image=name, screen=screen.name, resize_mode=resize_mode.name,
                                      palletize=palletize):
                        pixels = ImageModule._load_image_and_adapt_to_canvas(
                            file_path=file,
                            canvas_size=screen.value,
                            resize_mode=resize_mode,
                            palletize=palletize,
                            background_color=(0, 0, 0),
                        )

                        self.assertEqual(screen.width * screen.height * 3, len(pixels))

    def test_transparent_pixels_get_the_background_color(self):
        pixels = ImageModule._load_image_and_adapt_to_canvas(
            file_path=self._image("transparent"),
            canvas_size=32,
            resize_mode=ResizeMode.FIT,
            palletize=False,
            background_color=(255, 0, 0),
        )

        self.assertEqual((255, 0, 0), tuple(pixels[0:3]))

    def test_pictures_with_a_palette_are_scaled_smoothly_without_palletize(self):
        # Pillow scales a picture of mode "P" or "1" pixel by pixel, whatever filter is asked for
        for path in (self._image("palette"), self._image("transparent_palette"), self._image("bilevel"),
                     self._gif("single_frame")):
            for screen in (ScreenSize.SIZE_16x16, ScreenSize.SIZE_24x48):
                with self.subTest(picture=path.name, screen=screen.name):
                    # GIVEN the same picture as RGBA, which Pillow scales smoothly
                    rgba = Path(self._tmp.name) / f"rgba_{path.stem}_{path.suffix[1:]}.png"
                    with Image.open(path) as source:
                        source.convert("RGBA").save(rgba)
                    expected = convert_file(rgba, screen, png=False, background_color=(40, 40, 40)).data

                    # WHEN the picture is converted without palletize
                    converted = convert_file(path, screen, png=False, background_color=(40, 40, 40)).data

                    # THEN it is scaled smoothly as well
                    self.assertEqual(expected, converted)

    def test_a_palette_picture_gets_colors_in_between_without_palletize(self):
        # GIVEN a picture of four colors, scaled from 64 to 16 pixels
        file = self._image("palette")

        # WHEN
        smooth = convert_file(file, ScreenSize.SIZE_16x16, png=False).data
        pixel_by_pixel = convert_file(file, ScreenSize.SIZE_16x16, png=False, palletize=True).data

        # THEN the smooth one mixes the colors, palletize keeps the four of the picture
        self.assertGreater(len(Image.frombytes("RGB", (16, 16), smooth).getcolors(maxcolors=4096)), 4)
        self.assertLessEqual(len(Image.frombytes("RGB", (16, 16), pixel_by_pixel).getcolors(maxcolors=4096)), 4)


def _frames(data: bytes) -> list[Image.Image]:
    """The frames of a GIF as the display shows them, in RGB."""
    image = Image.open(io.BytesIO(data))
    frames = []
    for index in range(image.n_frames):
        image.seek(index)
        frames.append(image.convert("RGB"))
    return frames


def _colors(data: bytes) -> set[tuple[int, int, int]]:
    """All colors of all frames of a GIF."""
    return {color for frame in _frames(data) for _, color in frame.getcolors(maxcolors=65536)}


def _mean_difference(a: Image.Image, b: Image.Image) -> float:
    return sum(abs(x - y) for x, y in zip(a.tobytes(), b.tobytes())) / len(a.tobytes())


class TestPalletizeOfAnimations(TestBase):
    """palletize picks how the frames of an animation are scaled: pixel by pixel (True) or smoothly (False)."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = TemporaryDirectory()
        cls.pixel_art = GIFS["pixel_art"](Path(cls._tmp.name) / "pixel_art.gif")
        cls.gradient = GIFS["long_frames"](Path(cls._tmp.name) / "gradient.gif")
        cls.transparent = GIFS["transparent"](Path(cls._tmp.name) / "transparent.gif")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    @staticmethod
    def _encode(file: Path, screen: ScreenSize = ScreenSize.SIZE_16x16, **kwargs) -> bytes:
        module = GifModule(connection_manager=AsyncMock(), screen_size=screen)
        return module._load_gif_and_adapt_to_canvas(
            file_path=file, canvas_size=screen.value, resize_mode=ResizeMode.FIT, **kwargs)

    def test_with_palletize_the_frames_keep_the_colors_of_the_file(self):
        # GIVEN pixel art of red, green and blue blocks of 8 pixels, scaled from 64x64 to 16x16
        source = {(255, 0, 0), (0, 255, 0), (0, 0, 255)}

        # WHEN
        data = self._encode(self.pixel_art, palletize=True)

        # THEN every pixel has one of the colors of the file
        self.assertEqual(source, _colors(data))

    def test_without_palletize_the_frames_are_scaled_smoothly(self):
        # GIVEN pixel art of three colors, which smooth scaling blends at the edges of the blocks
        source = {(255, 0, 0), (0, 255, 0), (0, 0, 255)}
        for kwargs in ({}, {"colors": 16}, {"colors": "auto"}, {"max_size_kb": 1}, {"shared_palette": True}):
            with self.subTest(**kwargs):
                # WHEN
                data = self._encode(self.pixel_art, palletize=False, **kwargs)

                # THEN there are colors in between
                self.assertTrue(_colors(data) - source)

    def test_without_palletize_the_frames_match_a_lanczos_scaled_file(self):
        # GIVEN the frames of a gradient, scaled smoothly and pixel by pixel
        source = Image.open(self.gradient)
        smooth, nearest = [], []
        for index in range(source.n_frames):
            source.seek(index)
            frame = source.convert("RGB")
            smooth.append(frame.resize((16, 16), Image.Resampling.LANCZOS))
            nearest.append(frame.resize((16, 16), Image.Resampling.NEAREST))

        # WHEN
        frames = _frames(self._encode(self.gradient, palletize=False))

        # THEN they are the smoothly scaled ones, up to the rounding of the palette
        self.assertEqual(len(smooth), len(frames))
        for index, frame in enumerate(frames):
            self.assertLess(_mean_difference(frame, smooth[index]), 1.0)
            self.assertGreater(_mean_difference(frame, nearest[index]), 2.0)

    def test_smooth_scaling_leaves_no_dark_edges_at_transparent_pixels(self):
        # GIVEN a red square on transparent pixels, which are black (0, 0, 0, 0) in the file, on a white background
        # WHEN it is scaled smoothly to 16x16
        data = self._encode(self.transparent, palletize=False, background_color=(255, 255, 255))

        # THEN the edges are blended from red to white, never towards black: red stays full and green equals blue
        colors = _colors(data)
        self.assertTrue(colors - {(255, 0, 0), (255, 255, 255)}, "the edges are not blended")
        for red, green, blue in colors:
            self.assertGreaterEqual(red, 250, (red, green, blue))
            self.assertLessEqual(abs(green - blue), 4, (red, green, blue))

    def test_convert_file_and_store_scale_an_animation_pixel_by_pixel_by_default(self):
        # WHEN
        default = convert_file(self.pixel_art, ScreenSize.SIZE_16x16).data
        palletized = convert_file(self.pixel_art, ScreenSize.SIZE_16x16, palletize=True).data
        smooth = convert_file(self.pixel_art, ScreenSize.SIZE_16x16, palletize=False).data

        # THEN
        self.assertEqual(self._encode(self.pixel_art, palletize=True), default)
        self.assertEqual(default, palletized)
        self.assertEqual(self._encode(self.pixel_art, palletize=False), smooth)
        self.assertTrue(default != smooth, "palletize=False is scaled like palletize=True")

    async def test_upload_gif_file_passes_palletize_on(self):
        for palletize in (True, False):
            with self.subTest(palletize=palletize):
                # GIVEN
                connection_manager = AsyncMock()
                module = GifModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_16x16)

                # WHEN
                converted = await module.convert_gif_file(self.pixel_art, palletize=palletize)
                await module.upload_gif_file(self.pixel_art, palletize=palletize)

                # THEN
                expected = self._encode(self.pixel_art, palletize=palletize)
                self.assertEqual(expected, converted.data)
                packets = connection_manager.send_packets.await_args.kwargs["packets"]
                self.assertEqual(expected, b"".join(b"".join(ble)[16:] for ble in packets))


class TestColors(TestBase):

    @classmethod
    def setUpClass(cls):
        cls._tmp = TemporaryDirectory()
        cls.noisy = GIFS["noisy"](Path(cls._tmp.name) / "noisy.gif")
        cls.gradient = GIFS["many_frames"](Path(cls._tmp.name) / "many.gif")
        cls.picture = IMAGES["huge_jpg"](Path(cls._tmp.name) / "huge.jpg")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _encode(self, file: Path, **kwargs) -> bytes:
        module = GifModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_64x64)
        return module._load_gif_and_adapt_to_canvas(
            file_path=file, canvas_size=64, resize_mode=ResizeMode.FILL, **kwargs)

    def test_fewer_colors_make_the_gif_smaller_and_the_color_tables_smaller(self):
        sizes = {}
        for colors in (256, 64, 16, 2):
            with self.subTest(colors=colors):
                data = self._encode(self.noisy, colors=colors)

                self.assertEqual(palette_table_size(colors), _table_size(data))
                sizes[colors] = len(data)

        self.assertGreater(sizes[256], sizes[64])
        self.assertGreater(sizes[64], sizes[16])
        self.assertGreater(sizes[16], sizes[2])

    def test_fewer_colors_apply_even_without_palletize(self):
        # a palette that is cut to fewer entries than the frame uses would garble the colors
        data = self._encode(self.gradient, palletize=False, colors=16)

        for frame in range(0, Image.open(io.BytesIO(data)).n_frames, 20):
            image = Image.open(io.BytesIO(data))
            image.seek(frame)
            self.assertLessEqual(len(image.convert("RGB").getcolors(maxcolors=4096)), 16)

    def test_table_sizes_are_powers_of_two(self):
        self.assertEqual(
            {2: 4, 3: 4, 4: 4, 5: 8, 16: 16, 17: 32, 255: 256, 256: 256},
            {colors: palette_table_size(colors) for colors in (2, 3, 4, 5, 16, 17, 255, 256)},
        )

    def test_invalid_colors(self):
        for colors in (0, 1, 257, -1, 16.5, "16", True, None):
            with self.subTest(colors=colors):
                with self.assertRaises(ValueError):
                    validate_colors(colors)

    async def test_uploads_reject_invalid_colors(self):
        connection_manager = AsyncMock()
        gif = GifModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_64x64)
        image = ImageModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_64x64)

        with self.assertRaises(ValueError):
            await gif.upload_gif_file(self.noisy, colors=1)
        with self.assertRaises(ValueError):
            await image.show_image_file(self.picture, colors=300)

        connection_manager.send_packets.assert_not_awaited()

    async def test_fewer_colors_keep_the_smooth_scaling_of_a_picture(self):
        # GIVEN a photo scaled smoothly with all colors, then reduced to 64 colors
        image = ImageModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_64x64)
        smooth = await image.convert_image_file(self.picture, png=False)
        expected = palettize(Image.frombytes("RGB", (64, 64), smooth.data), colors=64).convert("RGB").tobytes()

        # WHEN it is converted with 64 colors, without palletize
        converted = await image.convert_image_file(self.picture, png=False, colors=64)
        from_convert_file = convert_file(self.picture, ScreenSize.SIZE_64x64, png=False, colors=64)

        # THEN it is scaled smoothly as well, not pixel by pixel
        self.assertEqual(expected, converted.data)
        self.assertEqual(expected, from_convert_file.data)

    async def test_auto_colors_keep_all_colors_of_a_picture(self):
        # GIVEN
        connection_manager = AsyncMock()
        image = ImageModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_64x64)

        # WHEN
        auto = await image.convert_image_file(self.picture, colors="auto")
        await image.show_image_file(self.picture, colors="auto")

        # THEN like convert_file and store: a picture keeps 256 colors
        self.assertEqual((await image.convert_image_file(self.picture)).data, auto.data)
        self.assertEqual(convert_file(self.picture, ScreenSize.SIZE_64x64, colors="auto").data, auto.data)
        connection_manager.send_packets.assert_awaited()

    def test_fewer_colors_reduce_the_colors_of_an_image(self):
        for colors in (2, 8, 64):
            with self.subTest(colors=colors):
                pixels = ImageModule._load_image_and_adapt_to_canvas(
                    file_path=self.picture, canvas_size=64, resize_mode=ResizeMode.FIT, palletize=True,
                    background_color=(0, 0, 0), colors=colors)

                image = Image.frombytes("RGB", (64, 64), bytes(pixels))
                self.assertLessEqual(len(image.getcolors(maxcolors=4096)), colors)


class TestMaxSize(TestBase):

    @classmethod
    def setUpClass(cls):
        cls._tmp = TemporaryDirectory()
        cls.noisy = GIFS["noisy"](Path(cls._tmp.name) / "noisy.gif")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _encode(self, **kwargs) -> bytes:
        module = GifModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_64x64)
        return module._load_gif_and_adapt_to_canvas(
            file_path=self.noisy, canvas_size=64, resize_mode=ResizeMode.FILL, **kwargs)

    def _info(self, data: bytes) -> tuple[int, int]:
        """The number of frames and the duration of the animation in ms."""
        image = Image.open(io.BytesIO(data))
        total = 0
        for frame in range(image.n_frames):
            image.seek(frame)
            total += image.info["duration"]
        return image.n_frames, total

    def test_a_gif_that_fits_is_left_alone(self):
        data = self._encode()

        self.assertEqual(data, self._encode(max_size_kb=len(data) // 1024 + 1))

    def test_frames_are_given_up_before_colors(self):
        # GIVEN
        data = self._encode()
        frames, duration = self._info(data)

        # WHEN the limit is a bit below the size with all frames
        reduced = self._encode(max_size_kb=int(len(data) * 0.8) // 1024)

        # THEN it fits, with fewer frames and the same duration, but the same colors
        self.assertLessEqual(len(reduced), int(len(data) * 0.8))
        reduced_frames, reduced_duration = self._info(reduced)
        self.assertLess(reduced_frames, frames)
        self.assertGreaterEqual(reduced_frames, 2)
        self.assertEqual(duration, reduced_duration)
        self.assertEqual(_table_size(data), _table_size(reduced))

    def test_the_smallest_version_is_used_when_nothing_fits(self):
        with self.assertLogs("idotmatrix.modules.gif", level="WARNING") as logs:
            data = self._encode(max_size_kb=1)

        self.assertIn("does not fit 1 KB", logs.output[0])
        self.assertEqual(8, _table_size(data))
        self.assertLess(self._info(data)[0], self._info(self._encode())[0])

    def test_reductions_start_with_what_was_asked_for_and_never_exceed_it(self):
        self.assertEqual([(256, 1), (128, 1), (64, 1), (32, 1), (16, 1), (8, 1)], GifModule._size_reductions(256, 1))
        self.assertEqual([(100, 1), (100, 2), (100, 3), (64, 3), (32, 3), (16, 3), (8, 3)],
                         GifModule._size_reductions(100, 7))
        self.assertEqual([(16, 1), (16, 2), (16, 3), (8, 3)], GifModule._size_reductions(16, 7))
        for colors in (256, 100, 16, 4):
            for step_colors, every in GifModule._size_reductions(colors, 40):
                self.assertLessEqual(step_colors, colors)
                self.assertGreaterEqual(40 // every, 2)

    async def test_invalid_max_size(self):
        gif = GifModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_64x64)
        for value in (0, -1, 1.5, "10", True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    await gif.upload_gif_file(self.noisy, max_size_kb=value)
