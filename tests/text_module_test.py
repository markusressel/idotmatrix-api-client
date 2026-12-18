import os
import zlib
from unittest.mock import AsyncMock

from idotmatrix.modules.text import TextModule, TextColorMode, TextMode
from idotmatrix.screensize import ScreenSize
from tests import TestBase

FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "idotmatrix", "fonts")
FONT = os.path.join(FONT_DIR, "Rain-DRM3.otf")

COMPACT_SEPARATOR = bytes([0x02, 0xFF, 0xFF, 0xFF])
FULL_SEPARATOR = bytes([0x05, 0xFF, 0xFF, 0xFF])
# separator + 8x16 cell (1 byte per row) resp. 16x32 cell (2 bytes per row)
COMPACT_CHAR_SIZE = 4 + 16
FULL_CHAR_SIZE = 4 + 64
# header (16 bytes) + metadata (num_chars, 0, 1, mode, speed, color mode, rgb, bg mode, rgb)
HEADER_SIZE = 16
METADATA_SIZE = 14


class TestTextModule(TestBase):

    async def test_show(self):
        # GIVEN
        connection_manager = AsyncMock()
        under_test = TextModule(
            connection_manager=connection_manager,
        )

        # WHEN
        await under_test.show_text(
            text="HELLO WORLD!",
            font_size=16,
            text_mode=TextMode.MARQUEE,
            speed=95,
            text_color_mode=TextColorMode.WHITE,
            text_color=(255, 0, 0),
            text_bg_color=(0, 20, 0),
            font_path="../idotmatrix/fonts/Rain-DRM3.otf",
        )

        # THEN
        connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(
                b'N\x03\x03\x00\x00>\x03\x00\x00\xac\xe7\xbd\xf6\x00\x00\x0c\x0c\x00\x00\x01\x01_\x00\xff\x00\x00\x01\x00\x14\x00\x05\xff\xff\xff\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x008\x0e8\x0e8\x0e8\x0e\xf8\x0f\xf8\x0f\xf8\x0f8\x0e8\x0e8\x0e8\x0e\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x05\xff\xff\xff\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\xf0\x07\xf0\x07p\x00p\x00\xf0\x07\xf0\x07p\x00p\x00p\x00\xf0\x07\xf0\x07\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x05\xff\xff\xff\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00p\x00p\x00p\x00p\x00p\x00p\x00p\x00p\x00\xf0\x07\xf0\x07\xf0\x07\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x05\xff\xff\xff\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00p\x00p\x00p\x00p\x00p\x00p\x00p\x00p\x00\xf0\x07\xf0\x07\xf0\x07\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x05\xff\xff\xff\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\xc0\x03\xf0\x0f\xf8\x1f8\x1c8\x1c888\x1c8\x1c\xf8\x1f\xf0\x0f\xc0\x03\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x05\xff\xff\xff\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x05\xff\xff\xff\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x8eq\x8eq\xde{\xdc;\xdc;\xfc?\xf8\x1fx\x1ex\x1ex\x0e0\x0c\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x05\xff\xff\xff\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\xc0\x03\xf0\x0f\xf8\x1f8\x1c8\x1c888\x1c8\x1c\xf8\x1f\xf0\x0f\xc0\x03\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x05\xff\xff\xff\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\xf8\x01\xf8\x07\xf8\x078\x078\x07\xf8\x07\xf8\x03\xf8\x01\xb8\x03\xb8\x078\x0f\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x05\xff\xff\xff\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00p\x00p\x00p\x00p\x00p\x00p\x00p\x00p\x00\xf0\x07\xf0\x07\xf0\x07\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x05\xff\xff\xff\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\xf8\x01\xf8\x07\xf8\x0f8\x0e8\x1e8\x1c8\x0e8\x0e\xf8\x0f\xf8\x07\xf8\x03\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x05\xff\xff\xff\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x80\x01\x80\x01\x80\x01\x80\x01\x80\x01\x80\x01\x80\x01\x00\x00\x80\x01\x80\x01\x80\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00'
            ),
            response=False,
        )

    async def test_none_colors_mean_white_text_without_background(self):
        # GIVEN
        connection_manager = AsyncMock()
        under_test = TextModule(connection_manager=connection_manager)

        # WHEN
        await under_test.show_text(text="HI", text_color=None, text_bg_color=None, font_path=FONT)

        # THEN color mode 0, white, background mode 0 (none), black
        data = connection_manager.send_bytes.await_args.kwargs["data"]
        self.assertEqual(b'\x00\xff\xff\xff\x00\x00\x00\x00', bytes(data[HEADER_SIZE + 6:HEADER_SIZE + METADATA_SIZE]))

    async def test_none_text_color_is_refused_in_rgb_mode(self):
        # GIVEN
        connection_manager = AsyncMock()
        under_test = TextModule(connection_manager=connection_manager)

        # WHEN / THEN
        with self.assertRaises(ValueError):
            await under_test.show_text(text="HI", text_color_mode=TextColorMode.RGB, text_color=None, font_path=FONT)
        connection_manager.send_bytes.assert_not_awaited()


class TestTextOnLowScreens(TestBase):
    """A screen with less than 32 rows shows nothing in the 16x32 cell (verified on a 24x48), only 8x16."""

    def _bitmaps(self, screen_size, text="Hello 123", font_size=16):
        under_test = TextModule(connection_manager=AsyncMock(), screen_size=screen_size)
        return under_test._string_to_bitmaps(text=text, font_path=FONT, font_size=font_size)

    async def test_the_24x48_uses_the_compact_cell_for_a_large_font(self):
        # WHEN
        result = self._bitmaps(ScreenSize.SIZE_24x48)

        # THEN
        self.assertEqual(COMPACT_CHAR_SIZE * 9, len(result))
        for i in range(9):
            self.assertEqual(COMPACT_SEPARATOR, bytes(result[i * COMPACT_CHAR_SIZE:i * COMPACT_CHAR_SIZE + 4]))

    async def test_the_16x16_uses_the_compact_cell_for_a_large_font(self):
        # WHEN
        result = self._bitmaps(ScreenSize.SIZE_16x16)

        # THEN
        self.assertEqual(COMPACT_CHAR_SIZE * 9, len(result))

    async def test_the_font_is_made_smaller_until_it_fits(self):
        # GIVEN
        under_test = TextModule(connection_manager=AsyncMock(), screen_size=ScreenSize.SIZE_24x48)

        # WHEN
        result = under_test._string_to_bitmaps(text="W", font_path=FONT, font_size=40)

        # THEN the character is drawn, not clipped to an empty or full cell
        bitmap = bytes(result[4:COMPACT_CHAR_SIZE])
        self.assertNotEqual(bytes(16), bitmap)
        self.assertEqual(COMPACT_CHAR_SIZE, len(result))

    async def test_a_small_font_is_not_changed(self):
        # GIVEN
        unsized = TextModule(connection_manager=AsyncMock())

        # WHEN
        result = self._bitmaps(ScreenSize.SIZE_24x48, font_size=8)

        # THEN
        self.assertEqual(unsized._string_to_bitmaps(text="Hello 123", font_path=FONT, font_size=8), result)

    async def test_the_32x32_and_64x64_still_use_the_full_cell(self):
        for screen_size in (ScreenSize.SIZE_32x32, ScreenSize.SIZE_64x64):
            with self.subTest(screen_size=screen_size):
                self.assertEqual(FULL_CHAR_SIZE * 9, len(self._bitmaps(screen_size)))


class TestTextCellSelection(TestBase):
    """The compact 8x16 cell is used when every glyph fits, else the full 16x32 cell."""

    def _module(self):
        self.connection_manager = AsyncMock()
        return TextModule(connection_manager=self.connection_manager)

    async def test_small_font_uses_compact_cell(self):
        # GIVEN
        under_test = self._module()

        # WHEN
        result = under_test._string_to_bitmaps(text="Hello 123", font_path=FONT, font_size=8)

        # THEN
        self.assertEqual(COMPACT_CHAR_SIZE * 9, len(result))
        for i in range(9):
            offset = i * COMPACT_CHAR_SIZE
            self.assertEqual(COMPACT_SEPARATOR, bytes(result[offset:offset + 4]))

    async def test_large_font_uses_full_cell(self):
        # GIVEN
        under_test = self._module()

        # WHEN
        result = under_test._string_to_bitmaps(text="Hello 123", font_path=FONT, font_size=16)

        # THEN
        self.assertEqual(FULL_CHAR_SIZE * 9, len(result))
        for i in range(9):
            offset = i * FULL_CHAR_SIZE
            self.assertEqual(FULL_SEPARATOR, bytes(result[offset:offset + 4]))

    async def test_cell_is_chosen_for_the_whole_string(self):
        # GIVEN
        under_test = self._module()
        text = "Hello 123"

        # WHEN
        result = under_test._string_to_bitmaps(text=text, font_path=FONT, font_size=16)

        # THEN
        self.assertNotIn(COMPACT_SEPARATOR, bytes(result)[::FULL_CHAR_SIZE])

    async def test_empty_text(self):
        self.assertEqual(bytearray(), self._module()._string_to_bitmaps(text="", font_path=FONT, font_size=8))

    async def test_compact_cell_is_not_blank(self):
        # GIVEN
        under_test = self._module()

        # WHEN
        result = under_test._string_to_bitmaps(text="H", font_path=FONT, font_size=8)

        # THEN
        self.assertTrue(any(result[4:]))

    async def test_whitespace_is_blank(self):
        # GIVEN
        under_test = self._module()

        # WHEN
        result = under_test._string_to_bitmaps(text=" ", font_path=FONT, font_size=8)

        # THEN
        self.assertFalse(any(result[4:]))

    async def test_default_font_is_used_without_font_path(self):
        # WHEN
        result = self._module()._string_to_bitmaps(text="A", font_size=8)

        # THEN
        self.assertEqual(COMPACT_CHAR_SIZE, len(result))

    async def test_show_text_sends_character_count_in_compact_mode(self):
        # GIVEN
        under_test = self._module()

        # WHEN
        await under_test.show_text(text="Hello 123", font_size=8, font_path=FONT)

        # THEN
        data = self.connection_manager.send_bytes.await_args.kwargs["data"]
        self.assertEqual(9, int.from_bytes(data[HEADER_SIZE:HEADER_SIZE + 2], "little"))
        self.assertEqual(COMPACT_SEPARATOR, bytes(data[HEADER_SIZE + METADATA_SIZE:HEADER_SIZE + METADATA_SIZE + 4]))

    async def test_show_text_sends_character_count_in_full_mode(self):
        # GIVEN
        under_test = self._module()

        # WHEN
        await under_test.show_text(text="Hello 123", font_size=16, font_path=FONT)

        # THEN
        data = self.connection_manager.send_bytes.await_args.kwargs["data"]
        self.assertEqual(9, int.from_bytes(data[HEADER_SIZE:HEADER_SIZE + 2], "little"))
        self.assertEqual(FULL_SEPARATOR, bytes(data[HEADER_SIZE + METADATA_SIZE:HEADER_SIZE + METADATA_SIZE + 4]))

    async def test_show_text_packet_lengths_and_crc(self):
        # GIVEN
        under_test = self._module()

        # WHEN
        await under_test.show_text(text="Hi", font_size=8, font_path=FONT)

        # THEN
        data = self.connection_manager.send_bytes.await_args.kwargs["data"]
        payload = bytes(data[HEADER_SIZE:])
        self.assertEqual(len(data), int.from_bytes(data[0:2], "little"))
        self.assertEqual(len(payload), int.from_bytes(data[5:9], "little"))
        self.assertEqual(zlib.crc32(payload), int.from_bytes(data[9:13], "little"))
        self.assertEqual(METADATA_SIZE + 2 * COMPACT_CHAR_SIZE, len(payload))

    async def test_character_count_ignores_separator_bytes_in_bitmaps(self):
        # GIVEN a bitmap that happens to contain the full cell separator
        under_test = self._module()
        bitmaps = bytearray(FULL_SEPARATOR * 3)

        # WHEN
        data = under_test._build_string_packet(text_bitmaps=bitmaps, num_chars=1, text_mode=1)

        # THEN
        self.assertEqual(1, int.from_bytes(data[HEADER_SIZE:HEADER_SIZE + 2], "little"))


class TestTextArguments(TestBase):
    """Arguments that do not fit in the packet raise a ValueError that says which one, before anything is drawn."""

    def _module(self):
        self.connection_manager = AsyncMock()
        return TextModule(connection_manager=self.connection_manager)

    async def test_byte_arguments_outside_0_to_255_are_refused(self):
        # GIVEN arguments that are sent as one byte each
        for argument in ("speed", "text_mode", "text_color_mode"):
            for value in (-1, 256):
                with self.subTest(argument=argument, value=value):
                    under_test = self._module()

                    # WHEN one of them is outside a byte
                    # THEN it is refused with its name and the range, and nothing is sent
                    with self.assertRaisesRegex(ValueError, f"{argument} .*between 0 and 255"):
                        await under_test.show_text(text="Hi", font_size=8, font_path=FONT, **{argument: value})
                    self.connection_manager.send_bytes.assert_not_awaited()

    async def test_the_longest_text_in_the_full_cell_is_sent(self):
        # GIVEN as many characters in the full cell as fit in the packet
        under_test = self._module()

        # WHEN they are shown
        await under_test.show_text(text="W" * 963, font_size=16, font_path=FONT)

        # THEN the packet is sent with its length in the first two bytes
        data = self.connection_manager.send_bytes.await_args.kwargs["data"]
        self.assertEqual(len(data), int.from_bytes(data[0:2], "little"))
        self.assertEqual(HEADER_SIZE + METADATA_SIZE + 963 * FULL_CHAR_SIZE, len(data))

    async def test_a_text_too_long_for_the_packet_is_refused(self):
        # GIVEN more characters than fit in the packet: 963 in the full cell, 3275 in the compact one
        for text, font_size, limit in (("W" * 964, 16, 963), ("i" * 3276, 8, 3275)):
            with self.subTest(length=len(text)):
                under_test = self._module()

                # WHEN they are shown
                # THEN a ValueError says how many characters fit, instead of an OverflowError
                with self.assertRaisesRegex(ValueError, f"at most {limit} characters"):
                    await under_test.show_text(text=text, font_size=font_size, font_path=FONT)
                self.connection_manager.send_bytes.assert_not_awaited()


class TestBundledFonts(TestBase):

    def test_fonts_are_inside_the_package(self):
        import idotmatrix
        package_fonts = os.path.join(os.path.dirname(idotmatrix.__file__), "fonts")
        self.assertEqual(os.path.realpath(FONT_DIR), os.path.realpath(package_fonts))
        self.assertTrue(os.path.isfile(FONT))

    def test_every_font_has_a_license_file(self):
        files = os.listdir(FONT_DIR)
        licenses = " ".join(f.lower() for f in files if "license" in f.lower())
        fonts = [f for f in files if f.lower().endswith((".ttf", ".otf"))]
        self.assertTrue(fonts)
        for font in fonts:
            # strip size prefix (16-, 32-, 16_32-) and the variant / download suffix
            family = font.split("-", 1)[1] if font[0].isdigit() else font
            family = family.split("-")[0].split(".")[0].lower()
            for known, key in (("erbos", "erbos"), ("minecraft", "minecraft"), ("pixelify", "pixelify")):
                if known in family:
                    family = key
            with self.subTest(font=font):
                self.assertIn(family[:6], licenses)

    def test_the_license_files_name_the_license_the_font_files_give(self):
        import re
        # GIVEN the fonts whose files name a Creative Commons license in their metadata (the name table, as ASCII and
        # as UTF-16), and the license file that is bundled with each
        license_files = {
            "16-ErbosDraco1StOpenNbpRegular-l5wX.ttf": "ErbosDraco-License.txt",
            "16_32-MayfairNbpBold-gAA4.ttf": "MayfairNbpBold-License.txt",
            "16-MinecraftStandard.otf": "MinecraftStandard-License.txt",
            "16-MinecraftStandardBoldOblique.otf": "MinecraftStandard-License.txt",
            "16_32-HomeVideo-BLG6G.ttf": "HomeVideo-License.txt",
            "16_32-HomeVideoBold-R90Dv.ttf": "HomeVideo-License.txt",
        }
        pattern = r"creativecommons\.org/(?:licenses|publicdomain)/[a-z-]+/[0-9.]+"
        for font, license_file in license_files.items():
            with self.subTest(font=font):
                with open(os.path.join(FONT_DIR, font), "rb") as f:
                    data = f.read()
                named = set(re.findall(pattern, data.decode("latin-1")))
                named |= set(re.findall(pattern, data.decode("utf-16-be", errors="ignore")))
                self.assertTrue(named, "the font file names no license")
                with open(os.path.join(FONT_DIR, license_file), encoding="utf-8-sig") as f:
                    text = f.read()

                # WHEN the license file is read THEN it names the same license and version
                for url in named:
                    self.assertIn(url, text)

    def test_the_characters_wider_than_the_full_cell_at_the_size_of_the_name(self):
        """docs/reference/fonts.md lists these; when a font or the measuring changes, update the page."""
        import string
        from PIL import ImageFont
        characters = string.ascii_letters + string.digits
        # GIVEN the fonts with characters wider than the 16 pixels of the full cell at the size of their file name
        expected = {
            ("16-PixelOperator8.ttf", 16): "mwMW",
            ("16-PixelOperator8-Bold.ttf", 16): "mwMW",
            ("32-Jersey10-Regular.ttf", 32): "mwMW",
            ("16-dogicapixel.ttf", 16): "mW",
            ("16-dogicapixelbold.ttf", 16): "mwDMW",
            ("16-PressStart2P-Regular.ttf", 16): "",
            ("16_32-HomeVideo-BLG6G.ttf", 32): characters,
            ("16_32-MayfairNbpBold-gAA4.ttf", 32): characters,
        }
        for (font_file, size), wide in expected.items():
            with self.subTest(font=font_file, size=size):
                font = ImageFont.truetype(os.path.join(FONT_DIR, font_file), size)

                # WHEN each character is measured like show_text does
                measured = "".join(c for c in characters if TextModule._largest_glyph(c, font)[0] > 16)

                # THEN exactly these are too wide
                self.assertEqual(wide, measured)
