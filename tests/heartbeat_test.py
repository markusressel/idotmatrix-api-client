import asyncio
from unittest.mock import AsyncMock, patch

from idotmatrix.connection_manager import ConnectionListener
from tests.fake_device import FakeDeviceTestBase


class TestHeartbeat(FakeDeviceTestBase):

    def setUp(self):
        super().setUp()
        patcher = patch("idotmatrix.connection_manager.HEARTBEAT_ACK_TIMEOUT_SECONDS", 0.1)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self._stop)

    def _stop(self):
        task = self.under_test._heartbeat_task
        if task:
            task.cancel()
        reconnect = self.under_test._reconnect_loop_task
        if reconnect:
            reconnect.cancel()

    def _pings(self):
        return list(self.transport.read_device_name.await_args_list)

    async def test_there_is_no_heartbeat_by_default(self):
        await self.under_test.connect()

        await asyncio.sleep(0.3)

        self.assertEqual([], self.events)

    async def test_pings_while_idle(self):
        self.under_test.set_heartbeat(0.1)
        await self.under_test.connect()

        await asyncio.sleep(0.45)

        self.assertGreaterEqual(len(self._pings()), 2)

    async def test_a_device_name_read_means_that_the_device_is_alive(self):
        self.under_test.set_heartbeat(0.1)
        await self.under_test.connect()

        await asyncio.sleep(0.45)

        self.transport.disconnect.assert_not_awaited()
        self.assertTrue(self.under_test.is_connected())

    async def test_a_successful_read_counts_as_activity(self):
        # GIVEN a heartbeat of 0.2 s on a display that answers the read but sends no notifications
        self.under_test.set_heartbeat(0.2)
        await self.under_test.connect()

        # WHEN it stays idle for 1 s
        await asyncio.sleep(1)

        # THEN it is read about once per interval, not back to back
        self.assertLessEqual(len(self._pings()), 6)

    async def test_notifications_count_as_activity(self):
        self.under_test.set_heartbeat(0.2)
        await self.under_test.connect()

        for _ in range(8):
            self.transport.notify(b"\x05\x00\x06\x01\x01")
            await asyncio.sleep(0.05)

        self.assertEqual([], self._pings())

    async def test_a_dead_link_is_closed_and_reported(self):
        async def hang() -> bytes:
            await asyncio.sleep(1)
            return b"IDM-test"

        self.transport.read_device_name.side_effect = hang
        on_disconnected = AsyncMock()
        self.under_test.add_connection_listener(ConnectionListener(on_connected=None, on_disconnected=on_disconnected))
        self.under_test.set_heartbeat(0.1)
        await self.under_test.connect()

        await asyncio.sleep(0.6)

        self.transport.disconnect.assert_awaited_once()
        on_disconnected.assert_awaited_once()
        self.assertFalse(self.under_test._connected)
        self.assertEqual(1, len(self._pings()))  # no more pings once the link is closed

    async def test_a_dead_link_is_replaced_by_a_new_client_when_reconnecting(self):
        answers = {"alive": False}

        async def maybe_alive() -> bytes:
            await asyncio.sleep(0)
            if not answers["alive"]:
                raise OSError("link lost")
            return b"IDM-test"

        self.transport.read_device_name.side_effect = maybe_alive
        self.under_test.set_auto_reconnect(True)
        self.under_test.set_heartbeat(0.1)
        with patch("idotmatrix.connection_manager.RECONNECT_INITIAL_DELAY_SECONDS", 0.05):
            await self.under_test.connect()
            # the old client keeps claiming to be connected, as the link died silently, until it is told to disconnect
            self.transport.is_connected = True

            async def disconnect():
                self.transport.is_connected = False

            self.transport.disconnect.side_effect = disconnect
            clients_before = len(self.transports)

            await asyncio.sleep(0.45)
            answers["alive"] = True
            await asyncio.sleep(0.5)

        self.assertGreater(len(self.transports), clients_before)
        self.assertGreaterEqual(self.transport.connect.await_count, 2)

    async def test_a_failing_read_means_that_the_link_is_dead(self):
        self.transport.read_device_name.side_effect = OSError("link lost")
        self.under_test.set_heartbeat(0.1)
        await self.under_test.connect()

        await asyncio.sleep(0.4)

        self.transport.disconnect.assert_awaited_once()

    async def test_stops_when_disconnecting(self):
        self.under_test.set_heartbeat(0.1)
        await self.under_test.connect()
        await asyncio.sleep(0.25)
        await self.under_test.disconnect()
        pings = len(self._pings())

        await asyncio.sleep(0.4)

        self.assertEqual(pings, len(self._pings()))

    async def test_can_be_enabled_while_connected(self):
        await self.under_test.connect()

        self.under_test.set_heartbeat(0.1)
        await asyncio.sleep(0.35)

        self.assertGreaterEqual(len(self._pings()), 1)

    async def test_can_be_disabled_while_connected(self):
        self.under_test.set_heartbeat(0.1)
        await self.under_test.connect()
        await asyncio.sleep(0.25)
        self.under_test.set_heartbeat(None)
        pings = len(self._pings())

        await asyncio.sleep(0.4)

        self.assertEqual(pings, len(self._pings()))

    async def test_rejects_invalid_intervals(self):
        for interval in (0, -1):
            with self.subTest(interval=interval), self.assertRaises(ValueError):
                self.under_test.set_heartbeat(interval)

    async def test_is_started_without_notifications(self):
        # the ping is a GATT read, it does not need command acknowledgements
        self.transport.start_notify.side_effect = RuntimeError("no notify")
        self.under_test.set_heartbeat(0.1)

        await self.under_test.connect()
        await asyncio.sleep(0.35)

        self.assertGreaterEqual(len(self._pings()), 1)


class TestSerializedWrites(FakeDeviceTestBase):

    async def test_concurrent_commands_do_not_interleave_their_chunks(self):
        self.under_test._max_ble_packet_size_override = 2

        await asyncio.gather(
            self.under_test.send_bytes(b"aaaaaa", wait_for_ack=False),
            self.under_test.send_bytes(b"bbbbbb", wait_for_ack=False),
        )

        self.assertEqual(
            [b"aa", b"aa", b"aa", b"bb", b"bb", b"bb"],
            [data for _, data in self.events],
        )

    async def test_concurrent_uploads_do_not_interleave_their_packets(self):
        await asyncio.gather(
            self.under_test.send_packets([[b"a1", b"a2"], [b"a3"]]),
            self.under_test.send_packets([[b"b1"], [b"b2", b"b3"]]),
        )

        self.assertEqual(
            [b"a1", b"a2", b"a3", b"b1", b"b2", b"b3"],
            [data for _, data in self.events],
        )
