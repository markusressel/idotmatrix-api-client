import logging

from idotmatrix import protocol
from idotmatrix.modules import IDotMatrixModule
from idotmatrix.protocol import build_command


class EcoModule(IDotMatrixModule):
    """
    This class contains code for the eco-mode of the iDotMatrix device.
    With this class you can change the brightness automatically depending on the time.
    Based on the BleProtocolN.java file of the iDotMatrix Android App.
    """

    logging = logging.getLogger(__name__)

    async def set_mode(
        self,
        enabled: bool = True,
        start_hour: int = 22, start_minute: int = 0,
        end_hour: int = 6, end_minute: int = 0,
        eco_brightness: int = 10,
    ):
        """
        Sets the eco-mode settings of the device.
        eco-mode lowers the brightness of the display to the given amount
        between the given start and end time.

        Not tried on a device: whether `eco_brightness` is a percentage like `CommonModule.set_brightness` (which
        takes 5 to 100) and what 0 does are not known.

        Args:
            enabled (bool): True switches the eco-mode on, False off. Defaults to True.
            start_hour (int): hour to start eco-mode, 0 to 23
            start_minute (int): minute to start eco-mode, 0 to 59
            end_hour (int): hour to end eco-mode, 0 to 23
            end_minute (int): minute to end eco-mode, 0 to 59
            eco_brightness (int): the brightness of the screen when in eco-mode, 0 to 255. Its unit is not known.

        Raises:
            ValueError: If a value is outside its range.
        """
        if not (0 <= start_hour < 24) or not (0 <= end_hour < 24):
            raise ValueError("start_hour and end_hour must be between 0 and 23")
        if not (0 <= start_minute < 60) or not (0 <= end_minute < 60):
            raise ValueError("start_minute and end_minute must be between 0 and 59")
        if not (0 <= eco_brightness < 256):
            raise ValueError("eco_brightness must be between 0 and 255")

        data = self._compute_payload(
            enabled=1 if enabled else 0,
            start_hour=start_hour,
            start_minute=start_minute,
            end_hour=end_hour,
            end_minute=end_minute,
            eco_brightness=eco_brightness,
        )
        await self._send_bytes(data=data)

    @staticmethod
    def _compute_payload(
        enabled: int,
        start_hour: int, start_minute: int,
        end_hour: int, end_minute: int,
        eco_brightness: int) -> bytearray:
        data = build_command(
            protocol.ECO, int(enabled) % 256, int(start_hour) % 256, int(start_minute) % 256,
            int(end_hour) % 256, int(end_minute) % 256, int(eco_brightness) % 256)
        return data
