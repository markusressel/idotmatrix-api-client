import logging
import struct
from typing import Optional

from idotmatrix import protocol
from idotmatrix.connection_manager import ConnectionManager
from idotmatrix.modules import IDotMatrixModule
from idotmatrix.protocol import build_command
from idotmatrix.screensize import ScreenSize

# the device draws the scoreboard itself. The 24x48 shows wrong numbers above 99 (345 was tried, reported by its owner),
# the limit of 999 of the other sizes comes from the original library and was not tried on a device
MAX_COUNT = 999
MAX_COUNT_BY_SCREEN_SIZE = {
    ScreenSize.SIZE_24x48: 99,
}


class ScoreboardModule(IDotMatrixModule):
    """This class contains the Scoreboard management of the iDotMatrix device."""

    logging = logging.getLogger(__name__)

    def __init__(self, connection_manager: ConnectionManager, screen_size: Optional[ScreenSize] = None):
        """
        Args:
            connection_manager: The connection to the device.
            screen_size (Optional[ScreenSize]): The size of the screen, which limits the counters (see `max_count`).
        """
        super().__init__(connection_manager)
        self.screen_size = screen_size

    @property
    def max_count(self) -> int:
        """The highest number the display shows on one side of the scoreboard."""
        return MAX_COUNT_BY_SCREEN_SIZE.get(self.screen_size, MAX_COUNT)

    async def show(self, count1: int, count2: int):
        """
        Set the scoreboard of the device.

        Args:
            count1 (int): first counter, from 0 to `max_count` (99 on the 24x48, else 999), other values are clamped
            count2 (int): second counter, from 0 to `max_count` (99 on the 24x48, else 999), other values are clamped
        """
        max_count = self.max_count
        # two bytes each, little endian
        bytearray_count1 = struct.pack("<H", max(0, min(max_count, count1)))
        bytearray_count2 = struct.pack("<H", max(0, min(max_count, count2)))

        data = build_command(protocol.SCOREBOARD, *bytearray_count1, *bytearray_count2)
        await self._send_bytes(data=data)
