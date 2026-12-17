import logging
import warnings

from cryptography.fernet import Fernet

from idotmatrix import protocol
from idotmatrix.connection_manager import ConnectionManager
from idotmatrix.modules import IDotMatrixModule
from idotmatrix.protocol import build_command
from idotmatrix.util.device_material import SLOTS, SlotContents


class SystemModule(IDotMatrixModule):
    """This class contains system calls for the iDotMatrix device."""

    logging = logging.getLogger(__name__)

    def __init__(self, connection_manager: ConnectionManager) -> None:
        super().__init__(connection_manager=connection_manager)
        # what is known about the slots, the client shares it with `materials`, which learns that the slots are empty
        self._slot_contents: SlotContents = {}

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
        Meant to ask the device for its location, but what it sends cannot work: the iDotMatrix Android App encrypts
        this request with AES in a native library whose key and mode are not known, while this method encrypts it with
        Fernet and a new random key on every call, which the device cannot decrypt. It returns nothing and every call
        issues a `UserWarning` that says so.
        """
        warnings.warn(
            "get_device_location sends a request the device cannot decrypt: the encryption of the app is not known",
            UserWarning,
            stacklevel=2,
        )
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
