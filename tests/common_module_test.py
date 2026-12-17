from datetime import datetime
from unittest.mock import AsyncMock, patch

from idotmatrix.modules.common import CommonModule
from idotmatrix.screensize import ScreenSize
from tests import TestBase


@patch("idotmatrix.modules.sleep", new=AsyncMock())
class TestCommonModule(TestBase):

    async def test_turn_on(self):
        # GIVEN
        connection_manager = AsyncMock()
        under_test = CommonModule(
            connection_manager=connection_manager,
        )

        # WHEN
        await under_test.turn_on()

        # THEN
        # should be called:
        # self._connection_manager.send_bytes(data=data...)
        # and data should be:
        expected_data = bytearray(
            [5, 0, 7, 1, 1]
        )
        connection_manager.send_bytes.assert_awaited_once_with(data=expected_data, response=False)

    async def test_turn_off(self):
        # GIVEN
        connection_manager = AsyncMock()
        common_module = CommonModule(
            connection_manager=connection_manager,
        )

        # WHEN
        await common_module.turn_off()

        # THEN
        # should be called:
        # self._connection_manager.send_bytes(data=data...)
        # and data should be:
        expected_data = bytearray(
            [5, 0, 7, 1, 0]
        )
        connection_manager.send_bytes.assert_awaited_once_with(data=expected_data, response=True)

    def _module(self):
        self.connection_manager = AsyncMock()
        return CommonModule(connection_manager=self.connection_manager)

    def _assert_sent(self, data, response):
        self.connection_manager.send_bytes.assert_awaited_once_with(data=bytearray(data), response=response)

    async def test_freeze_screen(self):
        await self._module().freeze_screen()
        self._assert_sent([4, 0, 3, 0], True)

    async def test_set_screen_state(self):
        await self._module().set_screen_state(True)
        self._assert_sent([5, 0, 7, 1, 1], False)

    async def test_set_screen_state_off(self):
        await self._module().set_screen_state(False)
        self._assert_sent([5, 0, 7, 1, 0], False)

    async def test_set_screen_flipped(self):
        await self._module().set_screen_flipped()
        self._assert_sent([5, 0, 6, 128, 1], True)

    async def test_set_screen_not_flipped(self):
        await self._module().set_screen_flipped(False)
        self._assert_sent([5, 0, 6, 128, 0], True)

    async def test_set_brightness(self):
        await self._module().set_brightness(50)
        self._assert_sent([5, 0, 4, 128, 50], True)

    async def test_set_brightness_bounds(self):
        for value in (5, 100):
            with self.subTest(value=value):
                await self._module().set_brightness(value)

    async def test_set_brightness_out_of_range(self):
        for value in (-1, 0, 4, 101):
            with self.subTest(value=value), self.assertRaises(ValueError):
                await self._module().set_brightness(value)

    async def test_set_speed(self):
        await self._module().set_speed(7)
        self._assert_sent([5, 0, 3, 1, 7], False)

    async def test_set_speed_and_set_joint_reject_values_outside_a_byte(self):
        # GIVEN values that do not fit in the byte of the command
        for method in ("set_speed", "set_joint"):
            for value in (-1, 256):
                with self.subTest(method=method, value=value):
                    module = self._module()

                    # WHEN one is sent THEN it is refused with a message that names the method and the range
                    with self.assertRaisesRegex(ValueError, f"{method} .* between 0 and 255"):
                        await getattr(module, method)(value)
                    self.connection_manager.send_bytes.assert_not_awaited()

    async def test_set_time(self):
        # 2025-01-06 is a Monday -> weekday 1
        await self._module().set_time(datetime(2025, 1, 6, 13, 14, 15))
        self._assert_sent([11, 0, 1, 128, 25, 1, 6, 1, 13, 14, 15], True)

    async def test_set_time_at_the_edges_of_every_field(self):
        # GIVEN the first and the last second of a year (a datetime cannot hold values outside the ranges)
        for time, expected in (
            (datetime(2000, 1, 1, 0, 0, 0), [11, 0, 1, 128, 0, 1, 1, 6, 0, 0, 0]),
            (datetime(2099, 12, 31, 23, 59, 59), [11, 0, 1, 128, 99, 12, 31, 4, 23, 59, 59]),
        ):
            with self.subTest(time=time):
                # WHEN it is set
                await self._module().set_time(time)

                # THEN it is sent as it is
                self._assert_sent(expected, True)

    async def test_set_time_sunday_is_7(self):
        await self._module().set_time(datetime(2025, 1, 5, 0, 0, 0))
        self._assert_sent([11, 0, 1, 128, 25, 1, 5, 7, 0, 0, 0], True)

    async def test_get_device_info(self):
        module = self._module()
        module._connection_manager.request.return_value = bytes.fromhex("0900018005090104 00".replace(" ", ""))

        info = await module.get_device_info(datetime(2025, 1, 6, 13, 14, 15))

        module._connection_manager.request.assert_awaited_once_with(
            bytearray([11, 0, 1, 128, 25, 1, 6, 1, 13, 14, 15]), response=True)
        self.assertEqual("5.09", info.firmware_version)
        self.assertEqual(ScreenSize.SIZE_64x64, info.screen_size)
        self.assertFalse(info.password_protected)

    async def test_get_device_info_without_an_answer(self):
        module = self._module()
        module._connection_manager.request.return_value = None

        self.assertIsNone(await module.get_device_info())

    async def test_set_joint(self):
        await self._module().set_joint(2)
        self._assert_sent([5, 0, 12, 128, 2], False)

    async def test_set_password(self):
        await self._module().set_password(123456)
        self._assert_sent([8, 0, 4, 2, 1, 12, 34, 56], False)

    async def test_set_password_leading_zeros(self):
        await self._module().set_password(1)
        self._assert_sent([8, 0, 4, 2, 1, 0, 0, 1], False)

    async def test_set_password_accepts_six_digits(self):
        await self._module().set_password(999999)
        self._assert_sent([8, 0, 4, 2, 1, 99, 99, 99], False)

    async def test_set_password_rejects_numbers_that_are_not_six_digits(self):
        # GIVEN numbers outside 000000 to 999999, which used to be folded into other passwords (-1 became ff 63 63)
        for password in (-1, 1000000, 25600000):
            with self.subTest(password=password):
                module = self._module()

                # WHEN one is set THEN it is refused with the range, and nothing is sent
                with self.assertRaisesRegex(ValueError, "between 0 and 999999"):
                    await module.set_password(password)
                self.connection_manager.send_bytes.assert_not_awaited()

    async def test_reset(self):
        module = self._module()
        await module.reset()
        self.connection_manager.send_packets.assert_awaited_once_with(
            packets=[[bytes([4, 0, 3, 128])]], response=True, wait_for_ack=False)
