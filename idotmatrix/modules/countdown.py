import logging

from idotmatrix import protocol
from idotmatrix.modules import IDotMatrixModule
from idotmatrix.protocol import build_command


class CountdownModule(IDotMatrixModule):
    """This class contains the management of the Countdown of the iDotMatrix device."""

    logging = logging.getLogger(__name__)

    async def stop(self):
        """
        Disables the countdown.
        """
        await self._set_mode(mode=0, minutes=0, seconds=0)

    async def start(self, minutes: int, seconds: int = 0):
        """
        Starts the countdown with the given minutes and seconds.

        Args:
            minutes (int): minutes to count down from
            seconds (int): seconds to count down from
        """
        await self._set_mode(mode=1, minutes=minutes, seconds=seconds)

    async def pause(self):
        """
        Pauses the countdown.
        """
        await self._set_mode(mode=2, minutes=0, seconds=0)

    async def restart(self):
        """
        Sends the "restart" command of the countdown with 0 minutes and 0 seconds. The time that `start` was given is
        not sent again. Whether the device then starts from the time of the last `start` was not tested.
        """
        await self._set_mode(mode=3, minutes=0, seconds=0)

    async def _set_mode(
        self, mode: int, minutes: int, seconds: int
    ):
        """
        Sets the countdown (and activates or disables it)

        Args:
            mode (int): mode of the countdown. 0 = disable, 1 = start, 2 = pause, 3 = restart
            minutes (int): minutes to count down from
            seconds (int): seconds to count down from
        """
        if mode not in range(0, 4):
            raise ValueError(f"countdown mode must be between 0 and 3, got: {mode!r}")
        if seconds > 59 or seconds < 0:
            raise ValueError(f"countdown.start expects seconds to be between 0 and 59, got: {seconds!r}")
        if minutes > 59 or minutes < 0:
            raise ValueError(f"countdown.start expects minutes to be between 0 and 59, got: {minutes!r}")

        data = self._create_payload(
            mode=mode,
            minutes=minutes,
            seconds=seconds,
        )
        await self._send_bytes(data=data)

    @staticmethod
    def _create_payload(mode: int, minutes: int, seconds: int) -> bytearray:
        data = build_command(protocol.COUNTDOWN, mode % 256, minutes % 256, seconds % 256)
        return data
