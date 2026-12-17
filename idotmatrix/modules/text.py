import asyncio
import logging
import os
import zlib
from enum import Enum
from typing import Tuple, Optional

from PIL import Image, ImageDraw, ImageFont

from idotmatrix.connection_manager import ConnectionManager
from idotmatrix.modules import IDotMatrixModule
from idotmatrix.screensize import ScreenSize
from idotmatrix.util import color_utils


class TextMode(Enum):
    REPLACE = 0
    MARQUEE = 1
    REVERSED_MARQUEE = 2
    VERTICAL_RISING_MARQUEE = 3
    VERTICAL_LOWERING_MARQUEE = 4
    BLINKING = 5
    FADING = 6
    TETRIS = 7
    FILLING = 8


class TextColorMode(Enum):
    WHITE = 0
    RGB = 1
    RAINBOW_1 = 2
    RAINBOW_2 = 3
    RAINBOW_3 = 4
    RAINBOW_4 = 5


class TextModule(IDotMatrixModule):
    """Manages text processing and packet creation for iDotMatrix devices. With help from https://github.com/8none1/idotmatrix/ :)"""

    logging = logging.getLogger(__name__)
    # must be 16x32 or 8x16
    image_width = 16
    image_height = 32
    # must be x05 for 16x32 or x02 for 8x16
    separator = b"\x05\xff\xff\xff"

    def __init__(self, connection_manager: ConnectionManager, screen_size: Optional[ScreenSize] = None):
        """
        Args:
            connection_manager: The connection to the device.
            screen_size (Optional[ScreenSize]): The size of the screen. A screen with less than 32 rows (16x16, 24x48)
                only shows the compact 8x16 cell, so the text is drawn in it.
        """
        super().__init__(connection_manager)
        self.screen_size = screen_size

    @property
    def compact_only(self) -> bool:
        """Whether the screen is too low for the full 16x32 cell: it shows nothing then (verified on a 24x48)."""
        return self.screen_size is not None and self.screen_size.height < self.image_height

    async def show_text(
        self,
        text: str,
        font_size: int = 16,
        font_path: Optional[str] = None,
        text_mode: TextMode | int = TextMode.MARQUEE,
        speed: int = 95,
        text_color_mode: TextColorMode | int = TextColorMode.WHITE,
        text_color: Optional[Tuple[int, int, int] | int | str] = None,
        text_bg_color: Optional[Tuple[int, int, int] | int | str] = None,
    ):
        """
        Displays text on the iDotMatrix device with specified settings.
        Args:
            text (str): The text to display.
            font_size (int): Size of the font. Defaults to 16. On a screen with less than 32 rows (see `compact_only`)
                the font is made smaller until every character fits in 8x16 pixels.
            font_path (Optional[str]): Path to the font file. Defaults to None, which uses a default font.
            text_mode (TextMode | int): Mode for displaying text. Defaults to TextMode.MARQUEE.
            speed (int): Speed of the text display in percent like the slider of the Android App, which goes from 5 to
                100 (the app starts at 50 and sends the value as it is). 0 to 255 are accepted, the device was not
                tried with values outside of 5 to 100. Defaults to 95.
            text_color_mode (TextColorMode | int): Color mode for the text. Defaults to TextColorMode.WHITE.
            text_color (Optional[Tuple[int, int, int] | int | str]): Color of the text, in any form `parse_color_rgb`
                of `idotmatrix.util.color_utils` takes. Defaults to None, which is white; required with
                TextColorMode.RGB. It is sent in the other modes too; their names suggest that the device ignores it
                there, which nobody tried.
            text_bg_color (Optional[Tuple[int, int, int] | int | str]): Color of the background, in the same forms.
                Defaults to None, which sends no background (black).

        Raises:
            ValueError: If `text_color` is None while `text_color_mode` is RGB, if `speed`, `text_mode` or
                `text_color_mode` is not between 0 and 255, or if the text has more characters than fit in one packet
                (963 in the 16x32 cell, 3275 in the compact 8x16 cell).
        """
        if isinstance(text_mode, TextMode):
            text_mode = text_mode.value

        if isinstance(text_color_mode, TextColorMode):
            text_color_mode = text_color_mode.value

        for name, value in (("speed", speed), ("text_mode", text_mode), ("text_color_mode", text_color_mode)):
            if not 0 <= value <= 255:
                raise ValueError(f"show_text expects {name} to be between 0 and 255, got: {value!r}")

        if text_color is None:
            if text_color_mode == TextColorMode.RGB.value:
                raise ValueError("text_color must be provided when text_color_mode is RGB")
            text_color = (255, 255, 255)
        else:
            text_color = color_utils.parse_color_rgb(text_color)

        text_bg_mode = 0 if text_bg_color is None else 1
        if text_bg_color is None:
            text_bg_color = (0, 0, 0)
        else:
            text_bg_color = color_utils.parse_color_rgb(text_bg_color)

        data = self._build_string_packet(
            num_chars=len(text),
            text_mode=text_mode,
            speed=speed,
            text_color_mode=text_color_mode,
            text_color=text_color,
            text_bg_mode=text_bg_mode,
            text_bg_color=text_bg_color,
            # loads the font file and draws the characters
            text_bitmaps=await asyncio.to_thread(
                self._string_to_bitmaps,
                text=text,
                font_size=font_size,
                font_path=font_path,
            ),
        )
        await self._send_bytes(data=data)

    def _build_string_packet(
        self,
        text_bitmaps: bytearray,
        num_chars: int,
        text_mode: int,
        speed: int = 95,
        text_color_mode: int = 0,
        text_color: Tuple[int, int, int] = (255, 255, 255),
        text_bg_mode: int = 0,
        text_bg_color: Tuple[int, int, int] = (0, 255, 0),
    ) -> bytearray:
        """Constructs a packet with the settings and bitmaps for iDotMatrix devices.

        Args:
            text_bitmaps (bytearray): bitmap list of the text characters
            num_chars (int): number of characters in text_bitmaps
            text_mode (int, optional): Text mode. 0 = replace text, 1 = marquee, 2 = reversed marquee, 3 = vertical rising marquee, 4 = vertical lowering marquee, 5 = blinking, 6 = fading, 7 = tetris, 8 = filling
            speed (int, optional): Speed of Text. Defaults to 95.
            text_color_mode (int, optional): Text Color Mode. Defaults to 0. 0 = white, 1 = use given RGB color, 2,3,4,5 = rainbow modes
            text_color (Tuple[int, int, int], optional): Text RGB Color. Defaults to (255, 255, 255).
            text_bg_mode (int, optional): Text Background Mode. Defaults to 0. 0 = black, 1 = use given RGB color
            text_bg_color (Tuple[int, int, int], optional): Background RGB Color. Defaults to (0, 255, 0).
        """
        text_metadata = bytearray(
            [
                0,
                0,  # Placeholder for num_chars, to be set below
                0,
                1,  # Static values
                text_mode,
                speed,
                text_color_mode,
                *text_color,
                text_bg_mode,
                *text_bg_color,
            ]
        )
        # the length of the whole packet is sent in two bytes: 16 bytes of header, the metadata and the bitmaps
        header_length = 16
        if header_length + len(text_metadata) + len(text_bitmaps) > 0xFFFF:
            per_char = len(text_bitmaps) // num_chars
            limit = (0xFFFF - header_length - len(text_metadata)) // per_char
            raise ValueError(
                f"show_text got {num_chars} characters, at most {limit} characters fit in one packet with this font")
        text_metadata[:2] = num_chars.to_bytes(2, byteorder="little")

        packet = text_metadata + text_bitmaps

        header = bytearray(
            [
                0,
                0,  # total_len placeholder
                3,
                0,
                0,  # Static header values
                0,
                0,
                0,
                0,  # Placeholder for packet length
                0,
                0,
                0,
                0,  # Placeholder for CRC
                0,
                0,
                12,  # Static footer values
            ]
        )
        total_len = len(packet) + len(header)
        header[:2] = total_len.to_bytes(2, byteorder="little")
        header[5:9] = len(packet).to_bytes(4, byteorder="little")
        header[9:13] = zlib.crc32(packet).to_bytes(4, byteorder="little")

        return header + packet

    def _string_to_bitmaps(
        self, text: str, font_path: Optional[str] = None, font_size: Optional[int] = 20
    ) -> bytearray:
        """Converts text to bitmap images suitable for iDotMatrix devices."""
        if not font_path:
            # using open source font from https://www.fontspace.com/rain-font-f22577
            font_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts", "Rain-DRM3.otf")
            font_path = os.path.normpath(font_path)
        font = ImageFont.truetype(font_path, font_size)
        max_width, max_height = self._largest_glyph(text, font)
        if self.compact_only:
            while (max_width > 8 or max_height > 16) and font_size > 1:
                font_size -= 1
                font = ImageFont.truetype(font_path, font_size)
                max_width, max_height = self._largest_glyph(text, font)
            self.logging.debug(f"the screen only shows 8x16 characters, drawing with font size {font_size}")

        # The device protocol supports two fixed per-character cell sizes: a
        # compact 8x16 cell (separator 0x02) and the full 16x32 cell
        # (separator 0x05, this class's `image_width`/`image_height`
        # defaults). Confirmed via a real BLE capture of the official
        # Android app: at its default ~16px font, every character was sent
        # using the compact 8x16 cell, giving much tighter spacing than
        # always using the 16x32 cell. Probe every character's bounding box
        # first and use the compact cell for the whole string whenever it
        # fits, to avoid clipping wider/bold fonts that need the full cell.
        # A screen with less than 32 rows only shows the compact cell.
        if self.compact_only or (max_width <= 8 and max_height <= 16):
            cell_width, cell_height, separator = 8, 16, bytes([0x02, 0xFF, 0xFF, 0xFF])
        else:
            cell_width, cell_height, separator = self.image_width, self.image_height, self.separator

        byte_stream = bytearray()
        for char in text:
            image = Image.new("1", (cell_width, cell_height), 0)
            draw = ImageDraw.Draw(image)
            _, _, text_width, text_height = draw.textbbox((0, 0), text=char, font=font)
            text_x = (cell_width - text_width) // 2
            text_y = (cell_height - text_height) // 2
            draw.text((text_x, text_y), char, fill=1, font=font)
            bitmap = bytearray()
            for y in range(cell_height):
                for x in range(cell_width):
                    if x % 8 == 0:
                        byte = 0
                    pixel = image.getpixel((x, y))
                    byte |= (pixel & 1) << (x % 8)
                    if x % 8 == 7 or x == cell_width - 1:
                        bitmap.append(byte)
            byte_stream.extend(separator + bitmap)
        return byte_stream

    @staticmethod
    def _largest_glyph(text: str, font: ImageFont.FreeTypeFont) -> Tuple[int, int]:
        """The largest width and height of the characters of the text, as they are drawn at (0, 0)."""
        probe_draw = ImageDraw.Draw(Image.new("1", (1, 1), 0))
        max_width = max_height = 0
        for char in text:
            _, _, w, h = probe_draw.textbbox((0, 0), text=char, font=font)
            max_width = max(max_width, w)
            max_height = max(max_height, h)
        return max_width, max_height
