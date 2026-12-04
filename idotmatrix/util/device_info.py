from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from idotmatrix import protocol
from idotmatrix.protocol import build_command
from idotmatrix.screensize import ScreenSize

# the screen type the device reports, 2 (8x32) and 11 (16x64) exist, but are not supported by this library
SCREEN_TYPES = {
    1: ScreenSize.SIZE_16x16,
    3: ScreenSize.SIZE_32x32,
    4: ScreenSize.SIZE_64x64,
    6: ScreenSize.SIZE_24x48,  # 48 wide, 24 high
}


@dataclass(frozen=True)
class DeviceInfo:
    """What the device tells about itself when its time is set (`09 00 01 80 <major> <minor> <?> <type> <password>`)."""
    firmware_version: str
    screen_type: int
    password_protected: bool
    switch_status: int

    @property
    def screen_size(self) -> Optional[ScreenSize]:
        """The size of the screen, or None if the type is not supported by this library."""
        return SCREEN_TYPES.get(self.screen_type)


def parse_device_info(notification: bytes) -> Optional[DeviceInfo]:
    """Parses the reply to the set time command. Returns None for any other notification."""
    if len(notification) < 9 or (notification[2], notification[3]) != (protocol.SET_TIME.opcode, protocol.SET_TIME.subcommand):
        return None
    return DeviceInfo(
        firmware_version=f"{notification[4]}.{notification[5]:02d}",
        switch_status=notification[6],
        screen_type=notification[7],
        password_protected=notification[8] == 1,
    )


def build_set_time_command(time: datetime) -> bytearray:
    """
    Builds the set time command (`0b 00 01 80 ...`). The device answers with its device info,
    see `parse_device_info`.

    Args:
        time: The date and time to set. Accuracy is to the second.
    """
    year = time.year
    month = time.month
    day = time.day
    hour = time.hour
    minute = time.minute
    second = time.second
    if not (0 <= month <= 12):
        raise ValueError("Common.setTime parameter month is not in range between 1 and 12")
    if not (0 <= day <= 31):
        raise ValueError("Common.setTime parameter day is not in range between 1 and 31")
    if not (0 <= hour <= 23):
        raise ValueError("Common.setTime parameter hour is not in range between 0 and 23")
    if not (0 <= minute <= 59):
        raise ValueError("Common.setTime parameter minute is not in range between 0 and 59")
    if not (0 <= second <= 59):
        raise ValueError("Common.setTime parameter second is not in range between 0 and 59")

    return build_command(
        protocol.SET_TIME, year % 100, month, day, datetime(year, month, day).weekday() + 1, hour, minute, second)
