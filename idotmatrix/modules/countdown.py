import logging

from idotmatrix import protocol
from idotmatrix.connection_manager import ConnectionManager
from idotmatrix.modules import IDotMatrixModule
from idotmatrix.protocol import build_command


class CountdownModule(IDotMatrixModule):
    """This class contains the management of the Countdown of the iDotMatrix device.

    The module remembers the time of the last `start` and sends it again with `pause` and `restart`, as the official
    app does. `stop` forgets it.
    """

    logging = logging.getLogger(__name__)

    def __init__(self, connection_manager: ConnectionManager):
        """
        Args:
            connection_manager: The connection to the device.
        """
        super().__init__(connection_manager)
        # the time of the last `start`, sent again with `pause` and `restart`
        self._minutes = 0
        self._seconds = 0

    async def stop(self):
        """
        Disables the countdown, and forgets the time of the last `start`.
        """
        await self._set_mode(mode=0, minutes=0, seconds=0)
        self._minutes = 0
        self._seconds = 0

    async def start(self, minutes: int, seconds: int = 0):
        """
        Starts the countdown with the given minutes and seconds. The module remembers the time for `pause` and
        `restart`.

        Args:
            minutes (int): minutes to count down from, 0 to 59
            seconds (int): seconds to count down from, 0 to 59

        Raises:
            ValueError: If `minutes` or `seconds` is not between 0 and 59. The time of the last `start` is kept then.
        """
        await self._set_mode(mode=1, minutes=minutes, seconds=seconds)
        self._minutes = minutes
        self._seconds = seconds

    async def pause(self):
        """
        Pauses the countdown. Sends the time of the last `start` with it, as the official app does, or 0 minutes and
        0 seconds if there was no `start` since the module was created or since the last `stop`.
        """
        await self._set_mode(mode=2, minutes=self._minutes, seconds=self._seconds)

    async def restart(self):
        """
        Resumes a paused countdown. Despite its name, this is what the official app sends when its start button is
        pressed after a pause. Sends the time of the last `start` with it, as the app does, or 0 minutes and
        0 seconds if there was no `start` since the module was created or since the last `stop`.
        """
        await self._set_mode(mode=3, minutes=self._minutes, seconds=self._seconds)

    async def resume(self):
        """
        Resumes a paused countdown, the same as `restart`.
        """
        await self.restart()

    async def _set_mode(
        self, mode: int, minutes: int, seconds: int
    ):
        """
        Sets the countdown (and activates or disables it)

        Args:
            mode (int): mode of the countdown. 0 = disable, 1 = start, 2 = pause, 3 = resume after a pause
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
