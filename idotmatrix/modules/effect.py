import logging
from enum import Enum
from typing import List, Tuple

from idotmatrix import protocol
from idotmatrix.modules import IDotMatrixModule
from idotmatrix.protocol import build_command
from idotmatrix.util import color_utils


class EffectStyle(Enum):
    """
    Enum for the different effect styles. Tried on a 64x64: GRADIENT_HORIZONTAL_RAINBOW (0) is smooth horizontal
    stripes moving down, VERTICAL_RAINBOW (3) is hard vertical stripes moving to the right and
    DIAGONAL_RIGHT_RAINBOW (4) is hard stripes (from the top left to the bottom right) that move to the top right. DIAGONAL_LEFT_RAINBOW_ON_BLACK (5) is single colored stripes from the bottom left to the top right on black (stripe and gap 4 pixels wide) that move to the top left. The others were not checked.
    """

    GRADIENT_HORIZONTAL_RAINBOW = 0
    RANDOM_COLORED_PIXELS_ON_BLACK = 1
    RANDOM_WHITE_PIXELS_ON_CHANGING_BACKGROUND = 2
    VERTICAL_RAINBOW = 3
    DIAGONAL_RIGHT_RAINBOW = 4
    DIAGONAL_LEFT_RAINBOW_ON_BLACK = 5
    RANDOM_COLORED_PIXELS = 6


class EffectModule(IDotMatrixModule):
    """This class contains the Effect controls for the iDotMatrix device."""

    logging = logging.getLogger(__name__)

    async def show(
        self,
        style: EffectStyle | int,
        colors: List[Tuple[int, int, int] | int | str],
    ):
        """
        Set the effect mode of the device.

        Args:
            style (EffectStyle | int): Style of the effect, an `EffectStyle` or its number 0 to 6.
            colors (List[Tuple[int, int, int] | int | str]): 2 to 7 colors, each in any form `parse_color_rgb` takes.

        Raises:
            ValueError: If the style is not 0 to 6, or there are fewer than 2 or more than 7 colors.
        """
        if isinstance(style, EffectStyle):
            style = style.value

        if style not in range(0, 7):
            raise ValueError(f"effect.show expects style to be between 0 and 6, got: {style!r}")

        if len(colors) not in range(2, 8):
            raise ValueError(f"effect.show expects colors to be a list of 2 to 7 colors, got {len(colors)}")

        colors = color_utils.parse_color_rgb_list(colors)

        data = self._compute_payload(style=style, rgb_values=colors)
        await self._send_bytes(data=data)

    @staticmethod
    def _compute_payload(style: int, rgb_values: List[Tuple[int, int, int]]) -> bytearray:
        """
        Computes the payload for the effect mode command.

        Args:
            style (int): The effect style, must be between 0 and 6.
            rgb_values (list[tuple[int, int, int]]): List of RGB tuples, each tuple contains red, green, and blue values.
        """
        processed_rgb_values = [
            (r % 256, g % 256, b % 256)
            for rgb in rgb_values
            for r, g, b in [rgb + (255,) * (3 - len(rgb))]
        ]

        data = build_command(
            protocol.EFFECT,
            style % 256,
            90,
            len(processed_rgb_values) % 256,
            *[component for rgb in processed_rgb_values for component in rgb],
            # the length byte is not the length of the message, but the app does it that way and the device accepts it
            length=6 + len(processed_rgb_values),
        )

        return data
