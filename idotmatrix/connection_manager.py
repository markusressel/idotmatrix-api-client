import asyncio
import inspect
import logging
import signal
import time
import weakref
from asyncio import Task
from collections.abc import Callable
from typing import List, Optional, Awaitable, Any

from bleak import BleakScanner, AdvertisementData
from bleak.backends.device import BLEDevice

from .const import BLUETOOTH_DEVICE_NAME
from .transport import Transport, BleakTransport
from .util.command_ack import is_acknowledged_command
from .util.upload_ack import UploadStatus, parse_upload_notification


class ConnectionListener:
    def __init__(
        self,
        on_connected: Optional[Callable[[], Awaitable[Any] | Any]],
        on_disconnected: Optional[Callable[[], Awaitable[Any] | Any]],
    ):
        """
        Initializes the ConnectionListener with optional callbacks for connection events.

        The callbacks are attributes of the listener: functions without arguments, or None. An async function runs as
        a task of its own, so the client does not wait for it. A plain function is called right away and must not
        block; an error it raises is logged.

        Args:
            on_connected (Optional[Callable[[], Awaitable[Any] | Any]]): Called after every new connection.
            on_disconnected (Optional[Callable[[], Awaitable[Any] | Any]]): Called when the connection was lost or closed.
        """
        self.on_connected = on_connected
        self.on_disconnected = on_disconnected


# the official app gives up on an upload if the device does not acknowledge a chunk within 5 seconds
UPLOAD_ACK_TIMEOUT_SECONDS = 5

# the official app writes the BLE packets of an upload chunk 20 ms apart, the device may lose data that arrives faster
UPLOAD_WRITE_INTERVAL_SECONDS = 0.02

# the device answers normal commands within a few milliseconds
COMMAND_ACK_TIMEOUT_SECONDS = 1

# a GATT read of the Device Name characteristic: the chip answers it, the display firmware is not sent a command
HEARTBEAT_ACK_TIMEOUT_SECONDS = 3

RECONNECT_INITIAL_DELAY_SECONDS = 5
RECONNECT_MAX_DELAY_SECONDS = 60


class UploadError(Exception):
    """The device rejected an upload or did not acknowledge it."""


class CommandRejectedError(Exception):
    """The device rejected the arguments of a command."""


class DeviceNotFoundError(RuntimeError, AssertionError):
    """
    No iDotMatrix device was found by the search. It is a `RuntimeError`; it is also an `AssertionError`, which was
    raised before, so code that catches that keeps working.
    """


class ConnectionManager:
    logging = logging.getLogger(__name__)

    def __init__(
        self,
        address: Optional[str] = None,
        max_ble_packet_size: Optional[int] = None,
        transport_factory: Optional[Callable[[str | BLEDevice, Callable[[], None]], Transport]] = None,
        install_signal_handlers: bool = True,
    ) -> None:
        """
        Initializes the ConnectionManager with an optional Bluetooth address.
        Args:
            address (Optional[str]): The Bluetooth address (MAC) of the iDotMatrix device, f.e. "00:11:22:33:44:55".
            If no address is provided, the instance can be used to discover devices and set the address later.
            max_ble_packet_size (Optional[int]): Overrides the maximum payload size of a single write-without-response.
            Only needed if the BLE stack misreports the negotiated MTU. By default (None or 0), it is detected on connect.
            transport_factory (Optional[Callable[[str | BLEDevice, Callable[[], None]], Transport]]): Creates the
            `Transport` for an address (or a `BLEDevice`, see `set_device`). It gets a callback that has to be called when
            the connection was lost. By default, a `BleakTransport` is used. Use it to connect in a different way, f.e. with
            the client that Home Assistant provides, or to test code against a fake device.
            install_signal_handlers (bool): Whether to close the connection on SIGINT (Ctrl+C) and SIGTERM. The signal
            then works as without it: on SIGINT `asyncio.run` cancels the main task and raises `KeyboardInterrupt`,
            SIGTERM ends the program. The handlers are added to the running event loop, when the manager is created
            or on the first `connect`. Turn it off if the application handles these signals itself.
        Raises:
            ValueError: If `max_ble_packet_size` is negative.
        """
        if max_ble_packet_size is not None and max_ble_packet_size < 0:
            raise ValueError(f"max_ble_packet_size must not be negative (0 means detect it), got {max_ble_packet_size}.")
        self._max_ble_packet_size_override = max_ble_packet_size
        self.address: Optional[str] = None
        self._transport_factory = transport_factory or BleakTransport
        self._transport: Optional[Transport] = None
        self._transport_target: str | BLEDevice | None = None  # what to connect to
        self._transport_created_for: str | BLEDevice | None = None  # what the current transport was created for

        if address:
            self.set_address(address)

        self._connected = False
        self._lock = asyncio.Lock()
        # commands and uploads must not be mixed, f.e. an acknowledgement belongs to the last command written
        self._io_lock = asyncio.Lock()

        self._heartbeat_interval: Optional[float] = None
        self._heartbeat_task: Optional[Task] = None
        self._last_activity = time.monotonic()

        self._auto_reconnect = False
        self._is_auto_reconnect_active = False
        self._reconnect_loop_task: Optional[Task] = None

        self._ble_packet_size = None

        self._notifications: asyncio.Queue[bytes] = asyncio.Queue()
        self._notifications_available = False

        self._connection_listeners: List[ConnectionListener] = []

        self._install_signal_handlers = install_signal_handlers
        self._setup_signal_handlers()

    @staticmethod
    async def discover_devices() -> List[str]:
        """
        Discovers iDotMatrix Bluetooth devices.
        Scans for devices with names starting with the defined BLUETOOTH_DEVICE_NAME.
        Returns:
            List[str]: A list of Bluetooth addresses (MAC) of discovered iDotMatrix devices, the strongest signal
                (usually the nearest device) first.
        """
        ConnectionManager.logging.info("scanning for iDotMatrix bluetooth devices...")
        devices = await BleakScanner.discover(return_adv=True)
        filtered_devices: List[tuple[str, int]] = []
        for key, (device, adv) in devices.items():
            if (
                isinstance(adv, AdvertisementData)
                and adv.local_name
                and str(adv.local_name).startswith(BLUETOOTH_DEVICE_NAME)
            ):
                ConnectionManager.logging.info(f"found device {key} with name {adv.local_name} (RSSI {adv.rssi})")
                filtered_devices.append((device.address, adv.rssi))
        filtered_devices.sort(key=lambda found: found[1], reverse=True)
        return [address for address, _rssi in filtered_devices]

    def set_address(self, address: str) -> None:
        """
        Sets the Bluetooth address (MAC) of the iDotMatrix device.
        Args:
            address (str): The Bluetooth address (MAC) of the iDotMatrix device, f.e. "00:11:22:33:44:55".
        """
        self.address = address
        self._transport_target = address
        self._create_transport()

    def set_device(self, device: BLEDevice) -> None:
        """
        Sets the device to connect to as a `BLEDevice`, f.e. one that a scanner of Home Assistant found, which knows
        how to reach the device (f.e. over a Bluetooth proxy). Call it again with the newer `BLEDevice` when the
        scanner found the device again (which happens all the time). The transport is never replaced for the same
        device here, so a connection or a connection attempt is not disturbed, the new device is used for the next
        connection.
        Args:
            device (BLEDevice): The iDotMatrix device.
        """
        same_device = self.address == device.address
        self.address = device.address
        self._transport_target = device
        if self._transport is None or not same_device:
            self._create_transport()

    def _create_transport(self) -> Transport:
        """
        Creates a transport for the address or device that was set, unless the current one already is for it.
        Returns:
            Transport: A transport for the device.
        Raises:
            ValueError: If neither an address nor a device was set.
        """
        target = self._transport_target
        if target is None:
            raise ValueError("No address provided for the transport.")

        if self._transport and self._transport_created_for == target:
            self.logging.debug(f"reusing existing transport for {self.address}")
            return self._transport

        if self._transport:
            # a transport is bound to one device, so a different one needs a new transport
            self._connected = False
            self._ble_packet_size = None

        self._transport = self._transport_factory(target, self._on_disconnected)
        self._transport_created_for = target
        return self._transport

    async def connect_by_address(self, address: str) -> None:
        """
        Connects to the iDotMatrix device using the provided address.
        Args:
            address (str): The Bluetooth address (MAC) of the iDotMatrix device, f.e. "00:11:22:33:44:55".
        """
        self.set_address(address)
        await self.connect()

    async def connect_by_discovery(self) -> str:
        """
        Searches for iDotMatrix devices for about 5 seconds and connects to the one with the strongest signal (usually
        the nearest one).
        Returns:
            str: The address of the connected device
        Raises:
            DeviceNotFoundError: If no iDotMatrix devices are found during discovery.
        """
        devices = await self.discover_devices()
        if devices:
            device = devices[0]
            if device != self.address and self.is_connected():
                # the transport of the other display is replaced, so its connection has to be closed first
                await self.disconnect()
            # connect to first device
            self.set_address(device)
            await self.connect()
            return device
        raise DeviceNotFoundError(
            "No iDotMatrix devices found. Please ensure the device is powered on, in range, and not connected to another device.")

    async def connect(self) -> None:
        """
        Connects to the device using the address set in the ConnectionManager.
        If the client is already connected, it does nothing.
        Raises:
            ValueError: If the device address is not set.
        """
        self._setup_signal_handlers()
        if not self.address:
            # discovery calls connect() again, so it must run before the (non-reentrant) lock is taken
            self.logging.warning("device address is not set, trying to connect by discovery...")
            await self.connect_by_discovery()
            return

        newly_connected = False
        async with self._lock:
            if self._auto_reconnect:
                self._is_auto_reconnect_active = True

            if not self.is_connected():
                self.logging.info(f"connecting to {self.address}...")
                # a newer device may have been set since the last connection
                transport = self._create_transport()
                await transport.connect()
                self._connected = True
                newly_connected = True
                # the negotiated MTU can differ between connections, so it has to be detected again
                self._ble_packet_size = None
                self.logging.info(f"connected to {self.address}")
                self._last_activity = time.monotonic()
                await self._subscribe_to_notifications(transport)
                self._update_heartbeat()
            else:
                self.logging.info(f"already connected to {self.address}")

        if newly_connected:
            self._notify_connection_listeners_connected()

    async def disconnect(self) -> None:
        """
        Disconnects from the device if connected.
        If the client is not connected, this method does nothing.
        """
        # Disable auto-reconnect during active disconnection, it will be re-enabled on active connection attempt
        self._is_auto_reconnect_active = False
        self._stop_heartbeat()
        async with self._lock:
            if self._reconnect_loop_task:
                self._reconnect_loop_task.cancel()
                self._reconnect_loop_task = None
            if self.is_connected():
                await self._transport.disconnect()
            self._connected = False

    def is_connected(self) -> bool:
        """
        Checks if the client is connected to the device.
        Returns:
            bool: True if connected, False otherwise.
        """
        if not self._transport:
            return False
        return self._transport.is_connected or self._connected

    async def send_bytes(
        self,
        data: bytearray | bytes,
        response=False,
        wait_for_ack: bool | None = None,
    ) -> bool:
        """
        Sends raw data to the device.

        Args:
            data (bytearray | bytes): The data to send to the device.
            response (bool): If True, a write-with-response operation will be used, otherwise a write-without-response operation will be used.
            wait_for_ack (bool | None): Whether to wait for the acknowledgement of the device (`05 00 <command> <subcommand> <status>`)
                and raise a `CommandRejectedError` if the device rejected the arguments of the command. By default (None) it is
                waited for commands the device is known to acknowledge (see `util/command_ack.py`). A missing acknowledgement
                is logged, but not an error.
        Returns:
            bool: True if the device acknowledged the command, so it is done with it.
        Raises:
            CommandRejectedError: If the device rejects the command.
        """
        async with self._io_lock:
            if not self.is_connected():
                await self.connect()

            if wait_for_ack is None:
                wait_for_ack = is_acknowledged_command(data)
            wait_for_ack = wait_for_ack and self._notifications_available
            if wait_for_ack:
                # leftovers of earlier commands must not be taken for the acknowledgement of this one
                self._notifications = asyncio.Queue()

            await self._write_chunks(data, response)

            return wait_for_ack and await self._wait_for_command_ack(bytes(data))

    async def _write_chunks(self, data: bytearray | bytes, response: bool) -> None:
        self.logging.debug("sending raw data to device")
        ble_packet_size = await self.get_max_bytes_per_chunk(response)
        chunk_count = -(-len(data) // ble_packet_size)
        for packet in range(0, len(data), ble_packet_size):
            self.logging.debug(f"sending chunk {packet // ble_packet_size + 1} of {chunk_count}")
            await self._transport.write(data[packet:packet + ble_packet_size], response=response)

    async def request(
        self,
        data: bytearray | bytes,
        response: bool = True,
        timeout: float = COMMAND_ACK_TIMEOUT_SECONDS,
    ) -> Optional[bytes]:
        """
        Sends a command and returns the notification that the device answers it with, for commands that are
        answered with data instead of a status (f.e. `CommonModule.get_device_info`). The answer starts with the
        length, then the command and subcommand byte of the request.

        Args:
            data: The command.
            response: Whether to use a write with response.
            timeout: How long to wait for the answer.
        Returns:
            The notification, or None if the device did not answer in time or notifications are not available.
        """
        async with self._io_lock:
            if not self.is_connected():
                await self.connect()
            if not self._notifications_available:
                await self._write_chunks(data, response)
                return None
            self._notifications = asyncio.Queue()
            await self._write_chunks(data, response)
            try:
                async with asyncio.timeout(timeout):
                    while True:
                        notification = await self._notifications.get()
                        if len(notification) >= 4 and (notification[2], notification[3]) == (data[2], data[3]):
                            return notification
            except TimeoutError:
                self.logging.warning(f"the device did not answer the command {bytes(data).hex()} within {timeout} seconds")
                return None

    async def _wait_for_command_ack(self, command: bytes, timeout: float = None) -> bool:
        """
        Waits for the acknowledgement of a command, which has the form `05 00 <command> <subcommand> <status>`.
        Returns:
            bool: True if the device acknowledged the command, False if it did not answer in time.
        Raises:
            CommandRejectedError: If the device answers with status 0.
        """
        expected = (command[2], command[3])
        try:
            async with asyncio.timeout(timeout or COMMAND_ACK_TIMEOUT_SECONDS):
                while True:
                    notification = await self._notifications.get()
                    if len(notification) >= 5 and notification[0:2] == b"\x05\x00" and \
                            (notification[2], notification[3]) == expected:
                        break
        except TimeoutError:
            self.logging.warning(
                f"the device did not acknowledge the command {command.hex()} within {timeout or COMMAND_ACK_TIMEOUT_SECONDS} seconds")
            return False

        if notification[4] == 0:
            raise CommandRejectedError(
                f"the device rejected the command {command.hex()} (notification {notification.hex()})")
        return True

    async def _subscribe_to_notifications(self, transport: Transport) -> None:
        """
        Subscribes to the notifications of the device, which acknowledge the chunks of an upload.
        """
        self._notifications = asyncio.Queue()
        try:
            await transport.start_notify(self._on_notification)
            self._notifications_available = True
        except Exception as e:
            self._notifications_available = False
            self.logging.warning(f"could not subscribe to device notifications, uploads are not flow controlled: {e}")

    def _on_notification(self, data: bytes) -> None:
        self.logging.debug(f"received notification: {bytes(data).hex()}")
        self._last_activity = time.monotonic()
        self._notifications.put_nowait(bytes(data))

    async def _wait_for_upload_status(self, deadline: float) -> UploadStatus:
        """
        Waits for the device to acknowledge an upload chunk.
        Args:
            deadline: The loop time at which the wait ends. Like in the official app it is counted from the start of
                the chunk, not from its last write.
        Raises:
            UploadError: If the device rejects the upload or does not answer in time.
        """
        try:
            async with asyncio.timeout_at(deadline):
                while True:
                    notification = await self._notifications.get()
                    status = parse_upload_notification(notification)
                    if status is not None:
                        break
        except TimeoutError:
            raise UploadError(
                f"the device did not acknowledge the upload within {UPLOAD_ACK_TIMEOUT_SECONDS} seconds") from None

        if status == UploadStatus.ERROR:
            raise UploadError(f"the device rejected the upload (notification {notification.hex()})")
        return status

    async def send_packets(
        self,
        packets: List[List[bytearray | bytes]],
        response: bool = False,
        wait_for_ack: bool = False,
        progress: Callable[[int, int], None] | None = None,
    ):
        """
        Sends multiple packets to the device.
        Each packet is a list of bytearrays or bytes, which will be sent sequentially.
        The structure of the packets depends on the command being sent to the device.
        If the data needs to be sent in chunks, the caller needs to ensure that the packets are split accordingly.
        Keep in mind that there are two chunking mechanisms:
        1. The outer chunking for the data itself, which is defined in the protocol for a command.
        2. The inner chunking for transmitting over BLE, which is defined by the MTU size of the BLE connection, or the protocol of the command.
        Args:
            packets: A list of packets, where each packet is a list of bytearrays or bytes.
            response: If True, a write-with-response operation will be used, otherwise a write-without-response operation will be used.
            wait_for_ack: If True, the device has to acknowledge each packet before the next one is sent. This is how
                the official app transfers images and GIFs, the device drops or garbles data that is sent too early.
            progress: Called with (packets done, packets in total) after each packet, with wait_for_ack once the
                device acknowledged it. The upload is done when the two are equal, also when the device skips the
                rest because it already has the data. Runs on the event loop, so it must not block.
        Raises:
            UploadError: If wait_for_ack is set and the device rejects a packet or does not answer in time.
        """
        async with self._io_lock:
            if len(packets) == 0:
                self.logging.warning("no packets to send, skipping")
                return
            if not self.is_connected():
                await self.connect()

            total_byte_count = 0
            for packet in packets:
                for ble_packet in packet:
                    total_byte_count += len(ble_packet)

            self.logging.debug(
                f"sending {len(packets)} packet(s) in chunks of size {len(packets[0][0])} bytes to device, for a total size of {total_byte_count} bytes"
            )

            wait_for_ack = wait_for_ack and self._notifications_available
            # Uploads write every BLE packet with response, like the official app: each write is answered by the device,
            # so the Bluetooth stack (f.e. an ESPHome proxy) cannot drop packets of a burst, which the device answers
            # by never acknowledging the chunk or by rebooting.
            every_packet_with_response = wait_for_ack and response

            # Otherwise all but the last BLE packet of each packet are sent without response,
            # so every one of them has to fit into a single write-without-response.
            ble_packet_size = await self.get_max_bytes_per_chunk(response=every_packet_with_response)
            if every_packet_with_response:
                ble_packet_size = min(ble_packet_size, await self.get_max_bytes_per_chunk(response=False))
            self.logging.debug(f"ble_packet_size size is {ble_packet_size} bytes")
            packets = self._split_oversized_ble_packets(packets, ble_packet_size)

            if wait_for_ack:
                # leftovers of earlier commands must not be taken for the acknowledgement of the first packet
                self._notifications = asyncio.Queue()

            for i, packet in enumerate(packets):
                status = await self._send_whole_packet(
                    self._send_packet(packet, response, every_packet_with_response, wait_for_ack,
                                      label=f"{i + 1} of {len(packets)}"))
                if wait_for_ack:
                    if status == UploadStatus.FINISHED and i < len(packets) - 1:
                        # f.e. the device already has the same data stored
                        self.logging.debug("the device reports the upload as finished, skipping the remaining packets")
                        self._report_progress(progress, len(packets), len(packets))
                        return
                self._report_progress(progress, i + 1, len(packets))

    async def _send_packet(
        self, packet: List[bytearray | bytes], response: bool, every_packet_with_response: bool, wait_for_ack: bool,
        label: str,
    ) -> UploadStatus | None:
        """Writes one packet (f.e. a chunk of 4096 bytes of an upload) and waits for its acknowledgement if asked to."""
        deadline = asyncio.get_running_loop().time() + UPLOAD_ACK_TIMEOUT_SECONDS
        await self._write_chunk(
            packet,
            response,
            all_with_response=every_packet_with_response,
            paced=wait_for_ack and not every_packet_with_response,
            label=label,
        )
        if wait_for_ack:
            return await self._wait_for_upload_status(deadline)
        return None

    async def _send_whole_packet(self, sending: Awaitable[UploadStatus | None]) -> UploadStatus | None:
        """
        Sends a packet, and finishes it when the upload is cancelled in the middle of it, then the cancellation goes on.

        The device reads a packet by the length in its header. If it gets only a part of it, it waits for the rest and
        takes the start of the next upload for it: that upload is not acknowledged, and the display stays as it was
        until the device gives up (verified on a 64x64, 2026-12-10, the next try 15 s later worked). An upload that
        stops between two packets leaves nothing behind, the first packet of the next upload starts anew. The
        official app has no command to abort an upload, it only stops sending, always between two packets.
        """
        task = asyncio.ensure_future(sending)
        cancelled = False
        while True:
            try:
                status = await asyncio.shield(task)
                break
            except asyncio.CancelledError:
                if task.done():
                    # the packet itself was cancelled, not the wait for it
                    raise
                if not cancelled:
                    self.logging.info("upload cancelled, finishing the packet that is being sent")
                cancelled = True
            except Exception:
                if cancelled:
                    # it is cancelled anyway, a failure of the last packet does not matter
                    raise asyncio.CancelledError() from None
                raise
        if cancelled:
            raise asyncio.CancelledError()
        return status

    def _report_progress(self, progress: Callable[[int, int], None] | None, done: int, total: int) -> None:
        if progress is None:
            return
        try:
            progress(done, total)
        except Exception:
            self.logging.exception("the progress callback failed")

    async def _write_chunk(
        self, packet: List[bytearray | bytes], response: bool, all_with_response: bool, paced: bool, label: str
    ):
        """
        Writes the BLE packets of one packet. Only the last one is written with a response, if requested.
        Args:
            packet: The BLE packets to write.
            response: If True, the last BLE packet is written with response.
            all_with_response: If True, every BLE packet is written with response.
            paced: If True, the writes are spaced `UPLOAD_WRITE_INTERVAL_SECONDS` apart.
            label: Describes the packet in the log.
        """
        for j, ble_packet in enumerate(packet):
            if paced and j > 0:
                await asyncio.sleep(UPLOAD_WRITE_INTERVAL_SECONDS)
            self.logging.debug(f"sending packet {label}.{j + 1} of {len(packet)}")
            with_response = all_with_response or (response and j == len(packet) - 1)
            await self._transport.write(ble_packet, response=with_response)

    @staticmethod
    def _split_oversized_ble_packets(
        packets: List[List[bytearray | bytes]],
        max_size: int,
    ) -> List[List[bytearray | bytes]]:
        """
        Splits BLE packets that are larger than max_size into multiple BLE packets.
        Packets that already fit are passed through unchanged, and packets are never merged,
        so commands that rely on their own packet boundaries are not affected.
        The device reassembles the byte stream, so the BLE packet size is not part of the protocol.
        Args:
            packets: A list of packets, where each packet is a list of bytearrays or bytes.
            max_size: The maximum size of a single BLE packet.
        Returns:
            The packets, with every BLE packet being at most max_size bytes long.
        """
        return [
            [
                ble_packet[offset:offset + max_size]
                for ble_packet in packet
                for offset in range(0, max(len(ble_packet), 1), max_size)
            ]
            for packet in packets
        ]

    async def get_max_bytes_per_chunk(self, response: bool) -> int:
        if response:
            # Maximum write size with response is limited to 512 bytes
            # see: https://bleak.readthedocs.io/en/latest/api/client.html#bleak.BleakClient.write_gatt_char
            return 512
        else:
            if self._ble_packet_size is None:
                self._ble_packet_size = await self._detect_max_write_without_response_size()
                self.logging.info(f"using a BLE packet size of {self._ble_packet_size} bytes")

        return self._ble_packet_size

    async def _detect_max_write_without_response_size(self) -> int:
        """
        Determines the maximum payload of a single write-without-response on the current connection.
        """
        if self._max_ble_packet_size_override:
            return self._max_ble_packet_size_override
        return await self._transport.max_write_without_response_size()

    async def read(self) -> bytes:
        """
        Reads the read characteristic of the device (`Transport.read`), and connects first if needed.
        Returns:
            bytes: The data.
        """
        if not self.is_connected():
            await self.connect()
        data = await self._transport.read()
        self.logging.info("data received")
        return data

    def add_connection_listener(self, listener: ConnectionListener):
        """
        Adds a connection listener to the ConnectionManager.
        Args:
            listener (ConnectionListener): The listener to be added, see `ConnectionListener` for its functions.
        """
        self._connection_listeners.append(listener)

    def _notify_connection_listeners_connected(self):
        """
        Notifies all registered connection listeners that the device has been connected.
        """
        for listener in self._connection_listeners:
            self._call_listener(listener.on_connected)

    def _call_listener(self, callback: Optional[Callable[[], Any]]) -> None:
        """
        Calls a function of a connection listener. An async function runs as a task of its own, so the caller does
        not wait for it; a plain function is called right away. An error of a plain function is only logged.
        """
        if callback is None:
            return
        try:
            result = callback()
        except Exception:
            self.logging.exception("a connection listener failed")
            return
        if inspect.isawaitable(result):
            asyncio.ensure_future(result)

    def _on_disconnected(self):
        """
        Callback function that is called when the transport lost the connection.
        It notifies all registered connection listeners about the disconnection.
        """
        if not self.is_connected():
            return

        self.logging.info(f"disconnected from {self.address}")
        self._handle_disconnect()

    def _handle_disconnect(self):
        """
        Reacts to a lost connection: informs the listeners and starts to reconnect if that is enabled.
        """
        if not self._connected:
            return
        self._connected = False
        self._stop_heartbeat()
        for listener in self._connection_listeners:
            self._call_listener(listener.on_disconnected)

        if self._auto_reconnect and self._is_auto_reconnect_active:
            self.logging.info("auto-reconnect is enabled, trying to reconnect...")
            # Start the reconnect loop if not already running
            if self._reconnect_loop_task is None or self._reconnect_loop_task.done():
                self._reconnect_loop_task = asyncio.create_task(self._reconnect_loop())

    def set_heartbeat(self, interval_seconds: Optional[float]) -> None:
        """
        Enables or disables a heartbeat that detects a link that died without the BLE stack noticing, which can
        happen when the device is powered off or goes out of range. While nothing was received from the device for
        the given time, the GATT Device Name characteristic is read. The Bluetooth stack of the device answers
        that read without a command to the display firmware, so the screen, clock, alarms and timers are left
        alone. If the answer is missing, the link is closed, the connection listeners are informed and, if
        enabled, the connection is restored (see `set_auto_reconnect`).
        Args:
            interval_seconds (Optional[float]): How long the device may be silent before it is checked, or None to disable.
        Raises:
            ValueError: If the interval is not positive.
        """
        if interval_seconds is not None and interval_seconds <= 0:
            raise ValueError("The heartbeat interval must be greater than 0 seconds.")
        self._heartbeat_interval = interval_seconds
        self._update_heartbeat()

    def _update_heartbeat(self) -> None:
        """Starts or stops the heartbeat task, depending on the settings and the state of the connection."""
        self._stop_heartbeat()
        if self._heartbeat_interval and self._connected:
            self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())

    def _stop_heartbeat(self) -> None:
        if self._heartbeat_task:
            if self._heartbeat_task is not asyncio.current_task():
                self._heartbeat_task.cancel()
            self._heartbeat_task = None

    async def _heartbeat_loop(self):
        interval = self._heartbeat_interval
        while True:
            # anything the device sends proves that it is alive, so there is no need to ask
            silent_for = time.monotonic() - self._last_activity
            if silent_for < interval:
                await asyncio.sleep(interval - silent_for)
                continue

            if not await self._device_answers():
                self.logging.warning(f"the device does not answer, closing the connection to {self.address}")
                await self._close_dead_link()
                return
            # the answer proves that the device is alive, so it is not asked again before the next interval
            self._last_activity = time.monotonic()

    async def _device_answers(self) -> bool:
        try:
            async with self._io_lock:
                async with asyncio.timeout(HEARTBEAT_ACK_TIMEOUT_SECONDS):
                    await self._transport.read_device_name()
            return True
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self.logging.warning(f"could not reach the device: {e}")
            return False

    async def _close_dead_link(self):
        """Closes a link that does not work anymore, so that a fresh connection can be made."""
        self._handle_disconnect()
        try:
            async with asyncio.timeout(HEARTBEAT_ACK_TIMEOUT_SECONDS):
                await self._transport.disconnect()
        except Exception as e:
            self.logging.debug(f"error while closing the dead link: {e}")
        # the old transport may still believe that it is connected, so it is not used again
        self._transport = None
        self._create_transport()

    async def _reconnect_loop(self):
        """
        A loop that attempts to reconnect to the device if the connection is lost.
        It will keep trying to reconnect until it succeeds or the auto-reconnect is disabled.
        """
        delay = RECONNECT_INITIAL_DELAY_SECONDS
        while self._auto_reconnect and self._is_auto_reconnect_active and not self.is_connected():
            try:
                await asyncio.sleep(delay)  # Wait before trying to reconnect
                # back off, so a device that is off or out of range is not hammered with attempts
                delay = min(delay * 2, RECONNECT_MAX_DELAY_SECONDS)
                await self.connect()
            except asyncio.CancelledError:
                self.logging.info("Reconnection loop cancelled.")
                break
            except Exception as e:
                self.logging.error(f"Reconnection attempt failed: {e}")

    def set_auto_reconnect(self, auto_reconnect: bool) -> None:
        """
        Sets whether the client should automatically reconnect to the device if the connection is lost.
        Args:
            auto_reconnect (bool): True to enable auto-reconnect, False to disable.
        """
        self._auto_reconnect = auto_reconnect
        self._is_auto_reconnect_active = True

    def _setup_signal_handlers(self) -> None:
        """
        Makes the running event loop close the connection on SIGINT and SIGTERM, see `_SignalCloser`. Called when the
        manager is created and on every connect, because a manager created before `asyncio.run` has no loop yet.
        """
        if not self._install_signal_handlers:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        closer = _signal_closers.get(loop)
        if closer is None:
            closer = _SignalCloser(loop)
            _signal_closers[loop] = closer
            closer.install()
        closer.managers.add(self)


# how long the connections may take to close on SIGINT or SIGTERM before the signal is handed on anyway
SIGNAL_DISCONNECT_TIMEOUT_SECONDS = 5


class _SignalCloser:
    """
    Closes the connections of all managers of one event loop on SIGINT and SIGTERM, then hands the signal to the
    handler that was there before, so the program stops as it would without this: on SIGINT (Ctrl+C) `asyncio.run`
    cancels the main task and raises `KeyboardInterrupt`, SIGTERM ends the program. A second signal while the
    connections are closing is handed on at once.
    """
    logging = logging.getLogger(__name__)

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self.managers: "weakref.WeakSet[ConnectionManager]" = weakref.WeakSet()
        self._previous: dict[int, Any] = {}
        self._closing: Optional[Task] = None

    def install(self) -> None:
        for signum in (signal.SIGINT, signal.SIGTERM):
            previous = signal.getsignal(signum)
            try:
                self._loop.add_signal_handler(signum, self._on_signal, signum)
            except (NotImplementedError, RuntimeError, ValueError) as e:
                # NotImplementedError: event loops on Windows have no signal handlers.
                # RuntimeError, ValueError: not in the main thread.
                self.logging.debug(f"signal handlers are not supported in this context, skipping: {e}")
                return
            self._previous[signum] = previous

    def _on_signal(self, signum: int) -> None:
        self.logging.info(f"received {signal.Signals(signum).name}, closing the connections")
        if self._closing is not None:
            self._hand_over(signum)
            return
        self._closing = self._loop.create_task(self._close_and_hand_over(signum))

    async def _close_and_hand_over(self, signum: int) -> None:
        try:
            async with asyncio.timeout(SIGNAL_DISCONNECT_TIMEOUT_SECONDS):
                results = await asyncio.gather(
                    *(manager.disconnect() for manager in list(self.managers)), return_exceptions=True)
            for result in results:
                if isinstance(result, Exception):
                    self.logging.warning(f"could not close a connection: {result}")
        except TimeoutError:
            self.logging.warning(
                f"the connections did not close within {SIGNAL_DISCONNECT_TIMEOUT_SECONDS} seconds, stopping anyway")
        finally:
            self._hand_over(signum)

    def _hand_over(self, signum: int) -> None:
        """Puts the previous handlers back and raises the signal again, for them."""
        if _signal_closers.get(self._loop) is self:
            del _signal_closers[self._loop]
        for handled, previous in self._previous.items():
            self._loop.remove_signal_handler(handled)
            if previous is not None:
                signal.signal(handled, previous)
        self._previous = {}
        signal.raise_signal(signum)


# the `_SignalCloser` of each event loop
_signal_closers: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, _SignalCloser]" = weakref.WeakKeyDictionary()
