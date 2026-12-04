from enum import Enum


class ScreenSize(Enum):
    """
    Enum for screen sizes. The value is (width, height) in pixels.

    The names follow the device's own rows x columns naming, so SIZE_24x48 is 24 pixels high and 48 wide.
    """
    SIZE_64x64 = (64, 64)
    SIZE_32x32 = (32, 32)
    SIZE_16x16 = (16, 16)
    SIZE_24x48 = (48, 24)

    @property
    def width(self) -> int:
        """The number of pixels in a row."""
        return self.value[0]

    @property
    def height(self) -> int:
        """The number of rows."""
        return self.value[1]
