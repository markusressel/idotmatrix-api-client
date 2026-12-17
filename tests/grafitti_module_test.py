from unittest.mock import AsyncMock

from idotmatrix.modules.graffiti import GraffitiModule
from idotmatrix.screensize import ScreenSize
from tests import TestBase


class TestGraffitiModule(TestBase):

    async def test_upload_gif_file(self):
        # GIVEN
        connection_manager = AsyncMock()
        under_test = GraffitiModule(
            connection_manager=connection_manager,
        )

        # WHEN
        await under_test.set_pixel(
            color=(1, 2, 3),
            xy=(4, 5)
        )

        # THEN
        connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(b'\n\x00\x05\x01\x00\x01\x02\x03\x04\x05'),
            response=False,
        )

    async def test_set_pixel_on_the_last_pixel_of_the_screen(self):
        # GIVEN a 32x32 screen
        connection_manager = AsyncMock()
        under_test = GraffitiModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_32x32)

        # WHEN the bottom right pixel is set
        await under_test.set_pixel(color=(1, 2, 3), xy=(31, 31))

        # THEN it is sent
        connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(b'\n\x00\x05\x01\x00\x01\x02\x03\x1f\x1f'),
            response=False,
        )

    async def test_coordinates_outside_the_screen_are_refused(self):
        # GIVEN a 24x48 screen, which is 48 wide and 24 high
        connection_manager = AsyncMock()
        under_test = GraffitiModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_24x48)

        for xy in ((48, 0), (0, 24), (-1, 0)):
            with self.subTest(xy=xy):
                # WHEN a pixel outside of it is set
                # THEN it is refused with the size of the screen, nothing is sent
                with self.assertRaisesRegex(ValueError, "48x24"):
                    await under_test.set_pixels(color=(1, 2, 3), xys=[(0, 0), xy])
        connection_manager.send_bytes.assert_not_awaited()

    async def test_coordinates_outside_a_byte_are_refused_without_a_screen_size(self):
        # GIVEN a module that does not know the size of the screen
        connection_manager = AsyncMock()
        under_test = GraffitiModule(connection_manager=connection_manager)

        for xy in ((256, 0), (0, -1)):
            with self.subTest(xy=xy):
                # WHEN a coordinate does not fit in a byte
                # THEN it is refused with a clear message instead of bytearray's "byte must be in range(0, 256)"
                with self.assertRaisesRegex(ValueError, "between 0 and 255"):
                    await under_test.set_pixel(color=(1, 2, 3), xy=xy)
        connection_manager.send_bytes.assert_not_awaited()
