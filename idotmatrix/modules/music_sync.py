import logging
import warnings

from idotmatrix import protocol
from idotmatrix.modules import IDotMatrixModule
from idotmatrix.protocol import build_command


class MusicSyncModule(IDotMatrixModule):
    logging = logging.getLogger(__name__)

    async def set_mic_type(self, type: int, sensitivity: int = 50):
        """
        Switches the device to music sync with its built-in microphone, which then reacts to sound on its own,
        without any audio data being sent. This is what the "microphone" screen of the iDotMatrix Android App does
        (`BleProtocolN.sendMicCommand1`, which sends the 1-based mode and the sensitivity).

        Tested on a 64x64: modes 1 to 5 show different scenes (a figure, a heart, two frog-like faces, ...) that move
        to sound and knocks. There is no command to leave the mode, show something else (f.e. the clock) instead.

        Args:
            type (int): The scene, 1 to 255. The app offers 4 scenes (1 to 4), as pictures without names.
            sensitivity (int): How sensitive the microphone is, 0 to 100. Defaults to 50, like the app.

        Raises:
            ValueError: If `type` is not between 1 and 255 or `sensitivity` not between 0 and 100.
        """
        if not 1 <= type <= 255:
            raise ValueError(f"set_mic_type expects type to be between 1 and 255, got: {type!r}")
        if not 0 <= sensitivity <= 100:
            raise ValueError("sensitivity must be between 0 and 100")
        data = build_command(protocol.MICROPHONE_MODE, type, sensitivity)
        await self._send_bytes(data=data)

    async def send_image_rythm(self, value1: int):
        """
        Shows one frame of the "image rhythm" animation. The Android App sends this about every 60 ms with the loudness
        (1 to 7) of the sound its microphone records, so the animation only moves if it is sent over and over with
        changing values. Sent once it just shows a still frame. To let the device react to sound on its own use
        `set_mic_type`.

        Args:
            value1 (int): The loudness, 1 to 7 in the App. Larger values were tested up to 10 and show other frames.
                0 to 255 are accepted.

        Raises:
            ValueError: If `value1` is not between 0 and 255.
        """
        if not 0 <= value1 <= 255:
            raise ValueError(f"send_image_rythm expects value1 to be between 0 and 255, got: {value1!r}")
        data = build_command(protocol.IMAGE_RHYTHM, value1, 1)
        await self._send_bytes(data=data)

    async def send_rhythm(
        self, mode: int, byteArray: bytearray
    ):
        """
        Sends `byteArray` to the device exactly as it is given: no command is built around it, and `mode` is ignored.
        What the device does with bytes that are not a command it knows is not known. Use it only with bytes you
        know, f.e. a command you built yourself. Every call issues a `UserWarning` that says so.

        In the iDotMatrix Android App, MicrophoneActivity.java sends the sound of the phone's microphone to the
        device. That is not implemented here: the device has a microphone of its own, see `set_mic_type`.

        Args:
            mode (int): Ignored.
            byteArray (bytearray): The bytes to send, as they are.
        """
        warnings.warn(
            "send_rhythm sends the bytes of byteArray as they are, without a command around them, and ignores mode",
            UserWarning,
            stacklevel=2,
        )
        data = byteArray
        await self._send_bytes(data=data)

    async def stop_rythm(self):
        """
        Stops the Microphone Rhythm on the iDotMatrix device. Tested on a 64x64: this does not leave the animation that
        `set_mic_type` or `send_image_rythm` started, show something else (f.e. the clock) to leave it.
        """
        data = build_command(protocol.IMAGE_RHYTHM, 0, 0)
        await self._send_bytes(data=data)
