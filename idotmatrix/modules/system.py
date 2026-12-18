import logging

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
