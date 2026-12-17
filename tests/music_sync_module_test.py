from unittest.mock import AsyncMock, patch

from idotmatrix.modules.music_sync import MusicSyncModule
from tests import TestBase


@patch("idotmatrix.modules.sleep", new=AsyncMock())
class TestMusicSyncModule(TestBase):

    def setUp(self):
        self.connection_manager = AsyncMock()
        self.under_test = MusicSyncModule(connection_manager=self.connection_manager)

    async def test_set_mic_type(self):
        await self.under_test.set_mic_type(3)
        # the length byte (6) has to match the six bytes of the command
        self.connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray([6, 0, 11, 128, 3, 50]), response=False)

    async def test_set_mic_type_with_sensitivity(self):
        await self.under_test.set_mic_type(2, sensitivity=80)
        self.connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray([6, 0, 11, 128, 2, 80]), response=False)

    async def test_set_mic_type_accepts_scenes_from_1_to_255(self):
        for scene in (1, 255):
            with self.subTest(scene=scene):
                self.connection_manager.reset_mock()
                await self.under_test.set_mic_type(scene)
                self.connection_manager.send_bytes.assert_awaited_once_with(
                    data=bytearray([6, 0, 11, 128, scene, 50]), response=False)

    async def test_set_mic_type_rejects_scenes_outside_1_to_255(self):
        # GIVEN scenes that do not fit in the byte or do not exist (they start at 1)
        for scene in (0, -1, 256, 257):
            with self.subTest(scene=scene):
                # WHEN one is chosen THEN it is refused with the range, instead of being sent as its remainder of 256
                with self.assertRaisesRegex(ValueError, "between 1 and 255"):
                    await self.under_test.set_mic_type(scene)
        self.connection_manager.send_bytes.assert_not_awaited()

    async def test_set_mic_type_validates_the_sensitivity(self):
        for sensitivity in (-1, 101):
            with self.subTest(sensitivity=sensitivity), self.assertRaises(ValueError):
                await self.under_test.set_mic_type(1, sensitivity=sensitivity)
        self.connection_manager.send_bytes.assert_not_awaited()

    async def test_send_image_rythm(self):
        await self.under_test.send_image_rythm(5)
        self.connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray([6, 0, 0, 2, 5, 1]), response=False)

    async def test_send_image_rythm_rejects_values_outside_a_byte(self):
        # GIVEN loudness values that do not fit in a byte
        for value in (-1, 256):
            with self.subTest(value=value):
                # WHEN one is sent THEN it is refused, instead of being sent as its remainder of 256
                with self.assertRaisesRegex(ValueError, "between 0 and 255"):
                    await self.under_test.send_image_rythm(value)
        self.connection_manager.send_bytes.assert_not_awaited()

    async def test_send_rhythm_forwards_raw_data(self):
        payload = bytearray([1, 2, 3])
        with self.assertWarns(UserWarning):
            await self.under_test.send_rhythm(mode=1, byteArray=payload)
        self.connection_manager.send_bytes.assert_awaited_once_with(data=payload, response=False)

    async def test_send_rhythm_warns_that_it_sends_the_bytes_as_they_are(self):
        # GIVEN bytes that are not a command
        payload = bytearray([1, 2, 3])

        # WHEN they are sent with send_rhythm
        with self.assertWarns(UserWarning) as warning:
            await self.under_test.send_rhythm(mode=1, byteArray=payload)

        # THEN the caller is told that mode is ignored and the bytes go out as they are
        self.assertIn("as they are", str(warning.warning))
        self.assertIn("mode", str(warning.warning))

    async def test_stop_rythm(self):
        await self.under_test.stop_rythm()
        self.connection_manager.send_bytes.assert_awaited_once_with(
            data=bytearray([6, 0, 0, 2, 0, 0]), response=False)
