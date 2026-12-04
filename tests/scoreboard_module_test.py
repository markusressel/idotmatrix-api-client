from unittest.mock import AsyncMock

from idotmatrix.modules.scoreboard import ScoreboardModule
from idotmatrix.screensize import ScreenSize
from tests import TestBase


class TestScoreboardModule(TestBase):

    async def test_show(self):
        # GIVEN
        connection_manager = AsyncMock()
        under_test = ScoreboardModule(
            connection_manager=connection_manager,
        )

        # WHEN
        await under_test.show(
            count1=10,
            count2=25,
        )

        # THEN
        connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(b'\x08\x00\n\x80\n\x00\x19\x00'),
            response=False,
        )

    async def test_counters_are_clamped_to_999(self):
        # GIVEN
        connection_manager = AsyncMock()
        under_test = ScoreboardModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_64x64)

        # WHEN
        await under_test.show(count1=345, count2=1000)

        # THEN
        connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(b'\x08\x00\n\x80\x59\x01\xe7\x03'),
            response=False,
        )

    async def test_negative_counters_are_0(self):
        # GIVEN
        connection_manager = AsyncMock()
        under_test = ScoreboardModule(connection_manager=connection_manager)

        # WHEN
        await under_test.show(count1=-1, count2=3)

        # THEN
        connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(b'\x08\x00\n\x80\x00\x00\x03\x00'),
            response=False,
        )

    async def test_the_24x48_shows_at_most_99(self):
        # GIVEN
        connection_manager = AsyncMock()
        under_test = ScoreboardModule(connection_manager=connection_manager, screen_size=ScreenSize.SIZE_24x48)

        # WHEN
        await under_test.show(count1=345, count2=42)

        # THEN
        self.assertEqual(99, under_test.max_count)
        connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray(b'\x08\x00\n\x80\x63\x00\x2a\x00'),
            response=False,
        )
