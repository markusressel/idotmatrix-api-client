import logging

from cryptography.fernet import Fernet

from idotmatrix import protocol
from idotmatrix.connection_manager import ConnectionManager
from idotmatrix.modules import IDotMatrixModule
from idotmatrix.protocol import build_command
from idotmatrix.util.device_material import SLOTS, SlotContents


class SystemModule(IDotMatrixModule):
    """This class contains system calls for the iDotMatrix device."""

    logging = logging.getLogger(__name__)

    def __init__(self, connection_manager: ConnectionManager, slot_contents: SlotContents | None = None) -> None:
        """
        Args:
            connection_manager: The connection to the device.
            slot_contents: What is known about the slots, shared with `MaterialsModule`, which learns from
                `delete_device_data` that the slots are empty. The client passes the one of `client.materials`.
        """
        super().__init__(connection_manager=connection_manager)
        self._slot_contents: SlotContents = {} if slot_contents is None else slot_contents

    async def delete_device_data(self):
        """
        Deletes the pictures and animations in all 12 slots of the device. Nothing else is deleted or reset: this is
        the same command as `MaterialsModule.clear()` without arguments and `GifModule.clear_storage()`.
        `MaterialsModule` of the same client learns that all slots are empty.
        """
        data = build_command(protocol.DELETE_MATERIALS, 12, 0, *range(1, 12))
        self._slot_contents.clear()
        await self._send_bytes(data=data)
        self._slot_contents.update(dict.fromkeys(SLOTS))

    @staticmethod
    def _encrypt_aes(data: bytes, key: bytes) -> bytes:
        """
        Encrypts data using AES encryption with the given key.

        Args:
            data (bytes): Data to be encrypted.
            key (bytes): Encryption key.

        Returns:
            bytes: Encrypted data.
        """
        f = Fernet(key)
        encrypted_data = f.encrypt(data)
        return encrypted_data

    async def get_device_location(self):
        """
        Gets the device location (untested yet). Missing some AES encryption stuff of iDotMatrix to work.
        """
        # the app encrypts this with AES in a native library, which is not known (docs/DEVICE-PROTOCOL.md)
        command = bytearray(
            [
                6,
                76,
                79,
                67,
                65,
                84,
                69,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
            ]
        )
        key = Fernet.generate_key()
        data = self._encrypt_aes(bytes(command), key)
        await self._send_bytes(data=data)
