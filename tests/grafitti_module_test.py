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

    async def test_set_pixels_with_255_pixels_sends_one_command(self):
        # GIVEN 255 pixels, the most that fit in one command
        connection_manager = AsyncMock()
        under_test = GraffitiModule(connection_manager=connection_manager)
        xys = [(i % 64, i // 64) for i in range(255)]

        # WHEN they are set
        await under_test.set_pixels(color=(1, 2, 3), xys=xys)

        # THEN one command holds all of them: length 4 + 4 + 2 * 255 = 518 (06 02), mode 0, color 01 02 03
        connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray([0x06, 0x02, 0x05, 0x01, 0x00, 1, 2, 3]) + bytearray(c for xy in xys for c in xy),
            response=True,
        )

    async def test_set_pixels_splits_more_than_255_pixels_into_several_commands(self):
        # GIVEN 300 pixels
        connection_manager = AsyncMock()
        under_test = GraffitiModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_64x64)
        xys = [(i % 64, i // 64) for i in range(300)]

        # WHEN they are set
        await under_test.set_pixels(color=(1, 2, 3), xys=xys)

        # THEN they are sent in order, with the same color: 255 pixels in the first command, 45 in the second
        # (length 4 + 4 + 2 * 45 = 98)
        self.assertEqual(
            [(call.kwargs["data"], call.kwargs["response"]) for call in connection_manager.send_bytes.await_args_list],
            [
                (bytearray([0x06, 0x02, 0x05, 0x01, 0x00, 1, 2, 3]) + bytearray(c for xy in xys[:255] for c in xy), True),
                (bytearray([0x62, 0x00, 0x05, 0x01, 0x00, 1, 2, 3]) + bytearray(c for xy in xys[255:] for c in xy), True),
            ],
        )

    async def test_set_pixels_checks_every_pixel_before_sending(self):
        # GIVEN 400 pixels on a 32x32 screen, the one at position 300 is outside of it
        connection_manager = AsyncMock()
        under_test = GraffitiModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_32x32)
        xys = [(0, 0)] * 400
        xys[300] = (32, 0)

        # WHEN they are set
        # THEN it is refused before the first command, nothing is sent
        with self.assertRaisesRegex(ValueError, "32x32"):
            await under_test.set_pixels(color=(1, 2, 3), xys=xys)
        connection_manager.send_bytes.assert_not_awaited()

    async def test_set_pixels_with_an_empty_list_sends_one_command_without_pixels(self):
        # GIVEN no pixels
        connection_manager = AsyncMock()
        under_test = GraffitiModule(connection_manager=connection_manager)

        # WHEN they are set
        await under_test.set_pixels(color=(1, 2, 3), xys=[])

        # THEN the same command as before the list was split is sent
        connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(b'\x08\x00\x05\x01\x00\x01\x02\x03'),
            response=True,
        )
