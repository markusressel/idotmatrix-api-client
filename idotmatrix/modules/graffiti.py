import logging
from typing import Optional

from idotmatrix import protocol
from idotmatrix.connection_manager import ConnectionManager
from idotmatrix.modules import IDotMatrixModule
from idotmatrix.protocol import build_command
from idotmatrix.screensize import ScreenSize
from idotmatrix.util import color_utils

MAX_PIXEL_LIST_LENGTH = 255  # trial and error


class GraffitiModule(IDotMatrixModule):
    """This class contains the Graffiti controls for the iDotMatrix device."""

    logging = logging.getLogger(__name__)

    def __init__(self, connection_manager: ConnectionManager, screen_size: Optional[ScreenSize] = None):
        """
        Args:
            connection_manager: The connection to the device.
            screen_size (Optional[ScreenSize]): The size of the screen. Coordinates outside of it are refused. Without
                it, coordinates are only checked to fit in a byte (0 to 255).
        """
        super().__init__(connection_manager)
        self.screen_size = screen_size

    async def set_pixel(
        self,
        color: tuple[int, int, int] | int | str,
        xy: tuple[int, int],
    ):
        """
        Set a pixel on the device to the given color

        Args:
            color (Tuple[int, int, int] | int | str): The color, in any form `parse_color_rgb` takes: a tuple
                (r, g, b), an int (0xRRGGBB), hex, a CSS name or a CSS function.
            xy (tuple): Coordinates on the screen as a tuple of two integers (x, y), (0, 0) is the top left corner.

        Raises:
            ValueError: If the color is not valid, or the pixel is outside the screen (outside 0 to 255 while the
                screen size is not known).
        """
        color = color_utils.parse_color_rgb(color)
        self._check_coordinates([xy])
        data = self._create_payload(
            r=color[0], g=color[1], b=color[2],
            xys=[xy]
        )

        await self._send_bytes(data=data, sleep_after=0.02)

    async def set_pixels(
            self,
            color: tuple[int, int, int] | int | str,
            xys: list[tuple[int, int]]
    ):
        """
        Set multiple pixels on the device to the given color.

        One command holds at most 255 pixels (`MAX_PIXEL_LIST_LENGTH`). A longer list is split into several commands
        of at most 255 pixels each, sent one after another in the order of the list.

        Args:
            color (Tuple[int, int, int] | int | str): The color, in any form `parse_color_rgb` takes: a tuple
                (r, g, b), an int (0xRRGGBB), hex, a CSS name or a CSS function.
            xys (list of tuples): List of coordinates on the screen as tuples of two integers (x, y).

        Raises:
            ValueError: If the color is not valid, or a pixel is outside the screen (outside 0 to 255 while the screen
                size is not known). The whole list is checked first: nothing is sent then.
        """
        color = color_utils.parse_color_rgb(color)
        self._check_coordinates(xys)
        # an empty list still sends one command without pixels, as before the list was split
        for start in range(0, max(len(xys), 1), MAX_PIXEL_LIST_LENGTH):
            data = self._create_payload(
                r=color[0], g=color[1], b=color[2],
                xys=xys[start:start + MAX_PIXEL_LIST_LENGTH]
            )

            # using response=True here works better than trying to time the sleep
            await self._send_bytes(data=data, response=True)

    def _check_coordinates(self, xys: list[tuple[int, int]]) -> None:
        """Raises a ValueError for a coordinate outside the screen, or outside a byte if the screen size is unknown."""
        if self.screen_size is not None:
            width, height = self.screen_size.width, self.screen_size.height
            for x, y in xys:
                if not (0 <= x < width and 0 <= y < height):
                    raise ValueError(
                        f"the pixel ({x}, {y}) is outside the {width}x{height} screen: x must be between 0 and "
                        f"{width - 1}, y between 0 and {height - 1}")
        else:
            for x, y in xys:
                if not (0 <= x <= 255 and 0 <= y <= 255):
                    raise ValueError(f"the coordinates of a pixel must be between 0 and 255, got: ({x}, {y})")

    @staticmethod
    def _create_payload(
        r: int, g: int, b: int,
        xys: list[tuple[int, int]]
    ) -> bytearray:
        if len(xys) > MAX_PIXEL_LIST_LENGTH:
            raise ValueError("xys coordinate list must have length <= {}".format(MAX_PIXEL_LIST_LENGTH))

        return build_command(
            protocol.GRAFFITI,
            # the drawing of the app can mirror (modes 1 to 4, not supported here, see TODO.md), 0 draws as given
            0,
            r % 256, g % 256, b % 256,  # R, G, B and the coordinates have to be within byte range
            *[coordinate for xy in xys for coordinate in xy],
        )
