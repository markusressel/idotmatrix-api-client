from unittest.mock import AsyncMock

from idotmatrix.modules.countdown import CountdownModule
from tests import TestBase


class TestCountdownModule(TestBase):

    async def test_start(self):
        # GIVEN
        connection_manager = AsyncMock()
        under_test = CountdownModule(
            connection_manager=connection_manager,
        )

        # WHEN
        await under_test.start(minutes=5, seconds=30)

        # THEN
        connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(b'\x07\x00\x08\x80\x01\x05\x1e'),
            response=False,
        )

    async def test_stop(self):
        # GIVEN
        connection_manager = AsyncMock()
        under_test = CountdownModule(
            connection_manager=connection_manager,
        )

        # WHEN
        await under_test.stop()

        # THEN
        connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(b'\x07\x00\x08\x80\x00\x00\x00'),
            response=False,
        )

    async def test_restart(self):
        # GIVEN
        connection_manager = AsyncMock()
        under_test = CountdownModule(
            connection_manager=connection_manager,
        )

        # WHEN
        await under_test.restart()

        # THEN
        connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(b'\x07\x00\x08\x80\x03\x00\x00'),
            response=False,
        )

    async def test_pause(self):
        # GIVEN
        connection_manager = AsyncMock()
        under_test = CountdownModule(
            connection_manager=connection_manager,
        )

        # WHEN
        await under_test.pause()

        # THEN
        connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(b'\x07\x00\x08\x80\x02\x00\x00'),
            response=False,
        )

    async def test_pause_and_restart_send_the_time_of_the_last_start(self):
        # GIVEN a countdown started with 5:30
        connection_manager = AsyncMock()
        under_test = CountdownModule(
            connection_manager=connection_manager,
        )
        await under_test.start(minutes=5, seconds=30)
        connection_manager.send_bytes.reset_mock()

        # WHEN it is paused and resumed
        await under_test.pause()
        await under_test.restart()
        await under_test.resume()

        # THEN the time of the start is sent with both, like the official app does
        self.assertEqual(
            [call.kwargs["data"] for call in connection_manager.send_bytes.await_args_list],
            [
                bytearray(b'\x07\x00\x08\x80\x02\x05\x1e'),
                bytearray(b'\x07\x00\x08\x80\x03\x05\x1e'),
                bytearray(b'\x07\x00\x08\x80\x03\x05\x1e'),
            ],
        )

    async def test_stop_forgets_the_time_of_the_last_start(self):
        # GIVEN a countdown that was started and stopped
        connection_manager = AsyncMock()
        under_test = CountdownModule(
            connection_manager=connection_manager,
        )
        await under_test.start(minutes=5, seconds=30)
        await under_test.stop()
        connection_manager.send_bytes.reset_mock()

        # WHEN it is paused and resumed
        await under_test.pause()
        await under_test.restart()

        # THEN 0 minutes and 0 seconds are sent, as without a start
        self.assertEqual(
            [call.kwargs["data"] for call in connection_manager.send_bytes.await_args_list],
            [
                bytearray(b'\x07\x00\x08\x80\x02\x00\x00'),
                bytearray(b'\x07\x00\x08\x80\x03\x00\x00'),
            ],
        )

    async def test_an_invalid_start_keeps_the_time_of_the_last_start(self):
        # GIVEN a countdown started with 5:30
        connection_manager = AsyncMock()
        under_test = CountdownModule(
            connection_manager=connection_manager,
        )
        await under_test.start(minutes=5, seconds=30)
        connection_manager.send_bytes.reset_mock()

        # WHEN a start with an invalid time is refused
        with self.assertRaises(ValueError):
            await under_test.start(minutes=60)
        await under_test.pause()

        # THEN the pause still sends 5:30
        connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(b'\x07\x00\x08\x80\x02\x05\x1e'),
            response=False,
        )
