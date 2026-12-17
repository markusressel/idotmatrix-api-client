import logging
from datetime import datetime
from typing import Optional

from idotmatrix import protocol
from idotmatrix.modules import IDotMatrixModule
from idotmatrix.protocol import build_command
from idotmatrix.util.device_info import DeviceInfo, parse_device_info


class CommonModule(IDotMatrixModule):
    """
    This class contains generic Bluetooth functions for the iDotMatrix.
    Based on the BleProtocolN.java file of the iDotMatrix Android App.
    """

    logging = logging.getLogger(__name__)

    async def freeze_screen(self):
        """
        Freezes or unfreezes the screen.
        """
        data = build_command(protocol.FREEZE_SCREEN)
        await self._send_bytes(data=data, response=True)

    async def turn_off(self):
        """
        Turns the screen off.
        """
        data = build_command(protocol.SCREEN_ON_OFF, 0)
        await self._send_bytes(data=data, response=True)

    async def turn_on(self):
        """
        Turns the screen on.
        """
        data = build_command(protocol.SCREEN_ON_OFF, 1)
        await self._send_bytes(data=data)

    async def set_screen_state(self, is_on: bool):
        """
        Sets the screen state to on or off.

        Args:
            is_on (bool): True = on, False = off.
        """

        data = build_command(protocol.SCREEN_ON_OFF, 1 if is_on else 0)
        await self._send_bytes(data=data)

    async def set_screen_flipped(self, flip: bool = True):
        """
        Rotates the screen 180 degrees.

        Args:
            flip (bool): False = normal, True = rotated. Defaults to True.
        """
        data = build_command(protocol.SCREEN_FLIP, 1 if flip else 0)
        await self._send_bytes(data=data, response=True)

    async def set_brightness(self, brightness_percent: int):
        """
        Set screen brightness. Range 5-100 (%).

        Args:
            brightness_percent (int): Set the brightness in percent.
        """
        if brightness_percent not in range(5, 101):
            raise ValueError(
                f"set_brightness expects brightness_percent to be between 5 and 100, got: {brightness_percent!r}")
        data = build_command(protocol.BRIGHTNESS, brightness_percent)
        await self._send_bytes(data=data, response=True)

    async def set_speed(self, speed: int):
        """
        Sets the speed of ? - not referenced anywhere in the iDotMatrix Android App.

        Args:
            speed (int): Set the speed, 0 to 255.

        Raises:
            ValueError: If `speed` is not between 0 and 255.
        """
        if not 0 <= speed <= 255:
            raise ValueError(f"set_speed expects speed to be between 0 and 255, got: {speed!r}")
        data = build_command(protocol.SET_SPEED, speed)
        await self._send_bytes(data=data)

    async def set_time(self, time: datetime):
        """
        Sets the date and time of the device.

        Args:
            time (datetime): The datetime object representing the date and time to set. Accuracy is to the second.

        The device answers with information about itself, see `get_device_info`.
        """
        await self._send_bytes(data=self._create_set_time_command(time), response=True)

    async def get_device_info(self, time: Optional[datetime] = None) -> Optional[DeviceInfo]:
        """
        Asks the device about itself: the firmware version, the type of its screen and whether it is protected by a
        password. The device only tells that as the answer to the set time command, so this sets its time as well.

        Args:
            time (datetime, optional): The time to set on the device. Defaults to the current time.
        Returns:
            Optional[DeviceInfo]: The information, or None if the device did not answer.
        """
        command = self._create_set_time_command(time or datetime.now())
        notification = await self._connection_manager.request(command, response=True)
        return parse_device_info(notification) if notification else None

    @staticmethod
    def _create_set_time_command(time: datetime) -> bytearray:
        year = time.year
        month = time.month
        day = time.day
        hour = time.hour
        minute = time.minute
        second = time.second
        if not (0 <= month <= 12):
            raise ValueError("set_time: the month is not in range between 1 and 12")
        if not (0 <= day <= 31):
            raise ValueError("set_time: the day is not in range between 1 and 31")
        if not (0 <= hour <= 23):
            raise ValueError("set_time: the hour is not in range between 0 and 23")
        if not (0 <= minute <= 59):
            raise ValueError("set_time: the minute is not in range between 0 and 59")
        if not (0 <= second <= 59):
            raise ValueError("set_time: the second is not in range between 0 and 59")

        return build_command(
            protocol.SET_TIME, year % 100, month, day, datetime(year, month, day).weekday() + 1, hour, minute, second)

    async def set_joint(self, mode: int):
        """
        Currently no idea what this is doing.

        Args:
            mode (int): Set the joint mode, 0 to 255.

        Raises:
            ValueError: If `mode` is not between 0 and 255.
        """
        if not 0 <= mode <= 255:
            raise ValueError(f"set_joint expects mode to be between 0 and 255, got: {mode!r}")
        data = build_command(protocol.SET_JOINT, mode)
        await self._send_bytes(data=data)

    async def set_password(self, password: int):
        """
        Protects the device with a password of 6 digits, 000000 to 999999. The library has no command to unlock a
        protected device, and how to remove the password again is not known: an older version of this description said
        that a reset clears it, which nobody tried. Do not call it unless you are prepared to lose access to the device.

        Args:
            password (int): The password as a number, 0 to 999999 (123456 for 123456, 42 for 000042).

        Raises:
            ValueError: If the password is not between 0 and 999999.
        """
        if not 0 <= password <= 999999:
            raise ValueError(f"set_password expects password to be between 0 and 999999, got: {password!r}")
        pwd_high = (password // 10000) % 256
        pwd_mid = (password // 100) % 100 % 256
        pwd_low = password % 100 % 256
        data = build_command(protocol.SET_PASSWORD, 1, pwd_high, pwd_mid, pwd_low)
        await self._send_bytes(data=data)

    async def reset(self):
        """
        Sends a command that resets the device and its internals.
        Can fix issues that appear over time.

        Note:
            Credits to 8none1 for finding this method:
            https://github.com/8none1/idotmatrix/commit/1a08e1e9b82d78427ab1c896c24c2a7fb45bc2f0
        """
        reset_packets = [
            [
                bytes(build_command(protocol.RESET))
            ]
        ]
        await self._send_packets(packets=reset_packets, response=True)
