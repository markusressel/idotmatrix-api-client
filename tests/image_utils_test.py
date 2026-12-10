import io

from PIL import Image as PILImage

from idotmatrix.util import image_utils
from idotmatrix.util.image_utils import ResizeMode
from tests import TestBase
from tests.gif_module_test import _color_table_sizes

NEAREST = PILImage.Resampling.NEAREST


class TestImageUtils(TestBase):

    def test_palettize(self):
        image = PILImage.new("RGB", (4, 4), (255, 0, 0))
        result = image_utils.palettize(image)
        self.assertEqual("P", result.mode)
        self.assertEqual((4, 4), result.size)

    def test_palettize_rejects_non_image(self):
        with self.assertRaises(TypeError):
            image_utils.palettize("not an image")

    def test_resize_fit_adds_background(self):
        image = PILImage.new("RGB", (20, 10), (255, 0, 0))
        result = image_utils.resize_image(image, 10, ResizeMode.FIT, NEAREST, background_color=(0, 0, 255))
        self.assertEqual((10, 10), result.size)
        self.assertEqual((255, 0, 0), result.getpixel((5, 5)))
        self.assertEqual((0, 0, 255), result.getpixel((5, 0)))
        self.assertEqual((0, 0, 255), result.getpixel((5, 9)))

    def test_resize_fill_crops(self):
        image = PILImage.new("RGB", (20, 10), (255, 0, 0))
        result = image_utils.resize_image(image, 10, ResizeMode.FILL, NEAREST, background_color=(0, 0, 255))
        self.assertEqual((10, 10), result.size)
        for xy in ((0, 0), (9, 0), (0, 9), (9, 9)):
            self.assertEqual((255, 0, 0), result.getpixel(xy))

    def test_resize_stretch(self):
        image = PILImage.new("RGB", (20, 10), (255, 0, 0))
        result = image_utils.resize_image(image, 8, ResizeMode.STRETCH, NEAREST)
        self.assertEqual((8, 8), result.size)
        self.assertEqual((255, 0, 0), result.getpixel((0, 0)))

    def test_resize_transparent_uses_background(self):
        image = PILImage.new("RGBA", (4, 4), (255, 0, 0, 0))
        result = image_utils.resize_image(image, 4, ResizeMode.STRETCH, NEAREST, background_color=(1, 2, 3))
        self.assertEqual((1, 2, 3), result.getpixel((2, 2)))

    def test_resize_output_mode(self):
        image = PILImage.new("RGB", (4, 4))
        result = image_utils.resize_image(image, 4, ResizeMode.FIT, NEAREST, mode="RGBA")
        self.assertEqual("RGBA", result.mode)


class TestPadPalette(TestBase):

    def test_pads_a_small_palette(self):
        image = PILImage.new("RGB", (4, 4), (10, 20, 30)).quantize(colors=2)
        self.assertLess(len(image.getpalette()), 256 * 3)

        result = image_utils.pad_palette(image)

        self.assertEqual(256 * 3, len(result.getpalette()))
        self.assertEqual(image.convert("RGB").tobytes(), result.convert("RGB").tobytes())

    def test_does_not_change_the_input(self):
        image = PILImage.new("RGB", (4, 4), (10, 20, 30)).quantize(colors=2)
        before = image.getpalette()

        image_utils.pad_palette(image)

        self.assertEqual(before, image.getpalette())

    def test_palettizes_non_palettized_images(self):
        image = PILImage.new("RGBA", (4, 4), (10, 20, 30, 255))

        result = image_utils.pad_palette(image)

        self.assertEqual("P", result.mode)
        self.assertEqual(256 * 3, len(result.getpalette()))
        self.assertEqual(image.convert("RGB").tobytes(), result.convert("RGB").tobytes())

    def test_custom_size(self):
        image = PILImage.new("RGB", (4, 4), (10, 20, 30)).quantize(colors=2)
        self.assertEqual(16 * 3, len(image_utils.pad_palette(image, size=16).getpalette()))


class TestResizeToRectangle(TestBase):
    """A screen that is 48 pixels wide and 24 high, given as (width, height)."""

    CANVAS = (48, 24)

    def test_canvas_dimensions(self):
        self.assertEqual((16, 16), image_utils.canvas_dimensions(16))
        self.assertEqual((48, 24), image_utils.canvas_dimensions((48, 24)))
        self.assertEqual((48, 24), image_utils.canvas_dimensions([48, 24]))

    def test_canvas_dimensions_rejects_invalid_sizes(self):
        for size in (0, -1, True, 1.5, "48x24", (48,), (48, 24, 1), (48, 0), (48.0, 24), None):
            with self.subTest(size=size):
                with self.assertRaises(ValueError):
                    image_utils.canvas_dimensions(size)

    def test_fit_centers_a_square_picture(self):
        # GIVEN a square picture
        image = PILImage.new("RGB", (32, 32), (255, 0, 0))

        # WHEN
        result = image_utils.resize_image(image, self.CANVAS, ResizeMode.FIT, NEAREST, background_color=(0, 0, 255))

        # THEN it is scaled to the height (24x24) and centered, with background left and right
        self.assertEqual((48, 24), result.size)
        for x in range(48):
            expected = (255, 0, 0) if 12 <= x < 36 else (0, 0, 255)
            self.assertEqual(expected, result.getpixel((x, 0)), f"x={x}")
            self.assertEqual(expected, result.getpixel((x, 23)), f"x={x}")

    def test_fit_centers_a_wide_picture(self):
        # GIVEN a picture wider than the screen
        image = PILImage.new("RGB", (96, 24), (255, 0, 0))

        # WHEN
        result = image_utils.resize_image(image, self.CANVAS, ResizeMode.FIT, NEAREST, background_color=(0, 0, 255))

        # THEN it is scaled to the width (48x12) and centered, with background above and below
        self.assertEqual((48, 24), result.size)
        for y in range(24):
            expected = (255, 0, 0) if 6 <= y < 18 else (0, 0, 255)
            self.assertEqual(expected, result.getpixel((0, y)), f"y={y}")
            self.assertEqual(expected, result.getpixel((47, y)), f"y={y}")

    def test_fill_crops_the_middle(self):
        # GIVEN a square picture with a red top quarter, a green middle and a blue bottom quarter
        image = PILImage.new("RGB", (32, 32), (0, 255, 0))
        image.paste((255, 0, 0), (0, 0, 32, 8))
        image.paste((0, 0, 255), (0, 24, 32, 32))

        # WHEN
        result = image_utils.resize_image(image, self.CANVAS, ResizeMode.FILL, NEAREST, background_color=(9, 9, 9))

        # THEN it is scaled to the width (48x48) and the middle 24 rows are kept, no background is left
        self.assertEqual((48, 24), result.size)
        self.assertEqual([(48 * 24, (0, 255, 0))], result.getcolors())

    def test_stretch(self):
        image = PILImage.new("RGB", (10, 10), (255, 0, 0))
        image.paste((0, 0, 255), (5, 0, 10, 10))

        result = image_utils.resize_image(image, self.CANVAS, ResizeMode.STRETCH, NEAREST)

        self.assertEqual((48, 24), result.size)
        self.assertEqual((255, 0, 0), result.getpixel((23, 12)))
        self.assertEqual((0, 0, 255), result.getpixel((24, 12)))

    def test_every_mode_gives_the_exact_size(self):
        for source in ((32, 32), (24, 48), (48, 24), (100, 7), (7, 100), (1, 1)):
            for resize_mode in ResizeMode:
                with self.subTest(source=source, resize_mode=resize_mode.name):
                    image = PILImage.new("RGBA", source, (255, 0, 0, 255))

                    result = image_utils.resize_image(image, self.CANVAS, resize_mode, NEAREST, mode="RGBA")

                    self.assertEqual((48, 24), result.size)


class TestGifColorTables(TestBase):

    @staticmethod
    def _gif(colors: int) -> bytes:
        frames = []
        for frame in range(3):
            image = PILImage.new("RGB", (8, 8))
            for i in range(colors):
                image.putpixel((i % 8, i // 8), ((i * 37 + frame) % 256, i * 11 % 256, 255 - i))
            frames.append(image_utils.pad_palette(image_utils.palettize(image, colors=colors), colors))
        out = io.BytesIO()
        frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:], optimize=False, duration=100, loop=0)
        return out.getvalue()

    @staticmethod
    def _frames(data: bytes) -> list[list]:
        image = PILImage.open(io.BytesIO(data))
        frames = []
        for index in range(image.n_frames):
            image.seek(index)
            frames.append(list(image.convert("RGB").getdata()))
        return frames

    @staticmethod
    def _shared_palette_gif() -> bytes:
        frames = [PILImage.new("RGB", (8, 8), color) for color in ((255, 0, 0), (0, 255, 0), (0, 0, 255))]
        shared = [image_utils.pad_palette(frame, 16) for frame in image_utils.palettize_together(frames, colors=16)]
        out = io.BytesIO()
        shared[0].save(out, format="GIF", save_all=True, append_images=shared[1:], optimize=False, duration=100,
                       loop=0, disposal=1)
        return out.getvalue()

    def test_tables_that_repeat_the_global_one_are_dropped(self):
        # GIVEN a GIF whose frames share one palette, which PIL still writes into every frame after the first
        data = self._shared_palette_gif()
        global_size, local_sizes = _color_table_sizes(data)
        self.assertEqual(16, global_size)
        self.assertIn(16, local_sizes)

        # WHEN
        result = image_utils.drop_repeated_color_tables(data)

        # THEN every frame uses the global table, shows the same, and the GIF is smaller
        self.assertEqual((16, [0, 0, 0]), _color_table_sizes(result))
        self.assertEqual(self._frames(data), self._frames(result))
        self.assertLess(len(result), len(data))

    def test_tables_that_differ_from_the_global_one_are_kept(self):
        data = self._gif(16)

        result = image_utils.drop_repeated_color_tables(data)

        self.assertEqual(_color_table_sizes(data), _color_table_sizes(result))
        self.assertEqual(self._frames(data), self._frames(result))

    def test_a_gif_without_a_global_color_table_is_unchanged(self):
        without_global = bytearray(self._gif(4))
        without_global[10] &= ~0x87
        self.assertIs(without_global, image_utils.drop_repeated_color_tables(without_global))

    def test_the_table_size_is_what_the_frames_use_at_most_the_one_for_colors(self):
        few = [image_utils.palettize(PILImage.new("RGB", (4, 4), (255, 0, 0)))]
        some = [image_utils.palettize(self._frame_with(13))]

        self.assertEqual(4, image_utils.used_table_size(few))
        self.assertEqual(16, image_utils.used_table_size(some))
        self.assertEqual(8, image_utils.used_table_size(some, colors=8))

    @staticmethod
    def _frame_with(colors: int) -> PILImage.Image:
        image = PILImage.new("RGB", (8, 8))
        for i in range(colors):
            image.putpixel((i % 8, i // 8), (i * 19, 255 - i * 19, 0))
        return image
