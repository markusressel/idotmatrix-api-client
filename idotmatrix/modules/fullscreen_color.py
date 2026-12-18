import logging
from typing import Tuple

from idotmatrix import protocol
from idotmatrix.modules import IDotMatrixModule
from idotmatrix.protocol import build_command
from idotmatrix.util import color_utils


class FullscreenColorModule(IDotMatrixModule):
    """
    This class contains the management of the iDotMatrix fullscreen color mode.
    Based on the BleProtocolN.java file of the iDotMatrix Android App.
    """

    logging = logging.getLogger(__name__)

    async def show_color(
        self, color: Tuple[int, int, int] | int | str
    ):
        """
        Sets the fullscreen color of the screen of the device.

        Args:
            color (Tuple[int, int, int] | int | str): The color, in any form `parse_color_rgb` takes: a tuple
                (r, g, b), an int (0xRRGGBB), hex, a CSS name or a CSS function.

        Raises:
            ValueError: If the color is not valid.
        """
        color = color_utils.parse_color_rgb(color)
        await self._show_color_rgb(*color)

    async def _show_color_rgb(
        self, r: int = 0, g: int = 0, b: int = 0
    ):
        """
        Sets the fullscreen color of the screen of the device

        Args:
            r (int, optional): color red. Defaults to 0.
            g (int, optional): color green. Defaults to 0.
            b (int, optional): color blue. Defaults to 0.
        """
        if r not in range(0, 256):
            raise ValueError(f"show_color expects r to be between 0 and 255, got: {r!r}")
        if g not in range(0, 256):
            raise ValueError(f"show_color expects g to be between 0 and 255, got: {g!r}")
        if b not in range(0, 256):
            raise ValueError(f"show_color expects b to be between 0 and 255, got: {b!r}")

        data = self._create_payload(
            r=r, g=g, b=b
        )
        await self._send_bytes(data=data, response=True)

    @staticmethod
    def _create_payload(r, g, b) -> bytearray:
        data = build_command(protocol.FULLSCREEN_COLOR, int(r) % 256, int(g) % 256, int(b) % 256)
        return data
