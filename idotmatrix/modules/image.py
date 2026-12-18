import asyncio
import binascii
import io
import logging
import struct
from collections.abc import Callable
from enum import Enum
from os import PathLike
from typing import List, Tuple

from PIL import Image as PILImage, ImageOps

from idotmatrix.connection_manager import ConnectionManager
from idotmatrix.modules import IDotMatrixModule
from idotmatrix.modules.gif import AUTO_COLORS
from idotmatrix.screensize import ScreenSize
from idotmatrix.util import image_utils, color_utils
from idotmatrix.util.device_material import (
    DEFAULT_DISPLAY_TIME_SECONDS, INDEX_SHOW_NOW, SlotContents, convert_display_time, validate_display_time, validate_slot,
)
from idotmatrix.util.conversion import ConvertedMedia
from idotmatrix.util.image_utils import validate_colors
from idotmatrix.util.overlay import TextOverlay

MTU_SIZE_IF_ENABLED = 509
MTU_SIZE_IF_DISABLED = 18
CHUNK_SIZE_4096 = 4096
HEADER_SIZE_STATIC_IMAGE = 16
TYPE_STATIC_IMAGE = 2


class ImageMode(Enum):
    """Enum for image modes."""
    DisableDIY = 0  # Disable DIY mode
    EnableDIY = 1  # Enable DIY mode
    Unknown2 = 2  # Unknown mode 2
    Unknown3 = 3  # Unknown mode 3


class ImageModule(IDotMatrixModule):
    logging = logging.getLogger(__name__)

    def __init__(
        self,
        connection_manager: ConnectionManager,
        screen_size: ScreenSize,
    ):
        super().__init__(connection_manager=connection_manager)
        self.screen_size = screen_size
        # what is known about the slots, the client shares it with `materials`, which learns that a slot was written
        self._slot_contents: SlotContents = {}

    async def set_mode(
        self,
        mode: ImageMode | int = ImageMode.EnableDIY,
    ):
        """
        Enter the DIY draw mode of the iDotMatrix device.

        Args:
            mode (int): 0 = disable DIY, 1 = enable DIY, 2 = ?, 3 = ?. Defaults to 1.
        """
        if isinstance(mode, ImageMode):
            mode = mode.value

        data = bytearray([5, 0, 4, 1, mode % 256])
        await self._send_bytes(data=data, response=True)

    async def upload_image_file(
        self,
        file_path: PathLike | str,
        resize_mode: image_utils.ResizeMode = image_utils.ResizeMode.FIT,
        palletize: bool = False,
        background_color: Tuple[int, int, int] | int | str = (0, 0, 0),  # default to black background
    ) -> None:
        """
        Converts a file to the size of the screen and sends its pixels in the DIY (drawing) mode.

        This does not switch the mode: the device only takes the upload after `set_mode(ImageMode.EnableDIY)`, and
        shows nothing else until `set_mode(ImageMode.DisableDIY)` (tried on a 64x64). For pictures use
        `show_image_file` instead, it needs no mode.

        Args:
            file_path (str): path-like object to the image file
            resize_mode (image_utils.ResizeMode): The mode to use for resizing the image (ResizeMode.FIT, ResizeMode.FILL, ResizeMode.STRETCH).
            palletize (bool): If True, the image is scaled pixel by pixel (nearest neighbor) instead of smoothly
                (Lanczos) and converted to a palette-based image. Usually bad for images with high detail (like photos)
                but good for pixel-art or other content with high contrasts. Defaults to False.
            background_color (Tuple[int, int, int] | int | str): The color of the parts of the screen the file does
                not cover (with ResizeMode.FIT) and of transparent pixels, in any form `parse_color_rgb` of
                `idotmatrix.util.color_utils` takes. Defaults to black (0, 0, 0).
        """
        background_color = color_utils.parse_color_rgb(background_color)
        # reading and converting the file takes a while, the event loop must not be blocked
        pixel_data = await asyncio.to_thread(
            self._load_image_and_adapt_to_canvas,
            file_path=file_path,
            canvas_size=self.screen_size.value,
            resize_mode=resize_mode,
            palletize=palletize,
            background_color=background_color,
        )
        await self._send_diy_image_data(pixel_data)

    @staticmethod
    def _load_image_and_adapt_to_canvas(
        file_path: PathLike | str,
        canvas_size: int | Tuple[int, int],
        resize_mode: image_utils.ResizeMode,
        palletize: bool,
        background_color: Tuple[int, int, int],
        colors: int = 256,
        overlay: TextOverlay | None = None,
        nearest: bool | None = None,
    ) -> bytearray:
        """
        Loads an image from a file, resizes it to the size of the canvas,
        and applies a black background if the image is smaller than the canvas size.
        Args:
            file_path (str): Path to the image file.
            canvas_size (int | Tuple[int, int]): Size of the canvas in pixels, one number for a square canvas or
                (width, height).
            palletize (bool): If True, the image will be converted to a palette-based image.
            background_color (Tuple[int, int, int]): The color of the parts of the canvas the image does not cover
                and of transparent pixels.
            colors (int): The number of colors of the palette that `palletize` reduces the image to.
            overlay (TextOverlay, optional): A text that is drawn on top of the image.
            nearest (bool, optional): Scale pixel by pixel (nearest neighbour) instead of smoothly (Lanczos). None
                means the same as `palletize`.
        Returns:
            bytearray: A bytearray containing the raw pixel data of the processed image in RGB format, row by row.
        """
        if background_color is None or len(background_color) != 3:
            raise ValueError("background_color must be a tuple of three integers (R, G, B)")

        with PILImage.open(file_path) as img:
            # rotate image based on EXIF data if available
            img = ImageOps.exif_transpose(img)

            # LANCZOS leads to a more pleasing result for images with high detail,
            # NEAREST is better for pixel-art images, as it preserves the pixel structure.
            if nearest is None:
                nearest = palletize
            resample_mode = PILImage.Resampling.NEAREST if nearest else PILImage.Resampling.LANCZOS
            if not nearest and img.mode in ("1", "P", "PA"):
                # Pillow scales a palette or one-bit picture pixel by pixel, whatever filter is asked for. RGBA keeps
                # its transparency, and Pillow weighs the colors by it, so transparent pixels leave no dark fringes.
                img = img.convert("RGBA")
            img = image_utils.resize_image(
                image=img,
                canvas_size=canvas_size,
                resize_mode=resize_mode,
                resample_mode=resample_mode,
                background_color=background_color,
                mode="RGB",  # ensure the image is in RGB mode
            )

            if overlay is not None:
                img = overlay.apply(img).convert("RGB")

            if palletize:
                img = image_utils.palettize(img, colors=colors)

            # Convert to RGB if not already in that mode, to get the pixel data in RGB format
            mode = "RGB"
            if img.mode != mode:
                img = img.convert(mode)

            png_buffer = bytearray(img.tobytes())
            return png_buffer

    async def show_image_file(
        self,
        file_path: PathLike | str,
        resize_mode: image_utils.ResizeMode = image_utils.ResizeMode.FIT,
        palletize: bool = False,
        background_color: Tuple[int, int, int] | int | str = (0, 0, 0),
        png: bool = True,
        slot: int | None = None,
        display_time: int = DEFAULT_DISPLAY_TIME_SECONDS,
        colors: int | str = 256,
        overlay: TextOverlay | None = None,
        progress: Callable[[int, int], None] | None = None,
    ) -> None:
        """
        Shows an image file on the device, the way the official app does it for photos. It is shown right away, unless
        a slot is given.

        In contrast to `upload_image_file` this does not need `set_mode`, and it can be mixed with
        GIF uploads without any mode switching in between.

        Args:
            file_path (str): path-like object to the image file
            resize_mode (image_utils.ResizeMode): The mode to use for resizing the image.
            palletize (bool): If True, the image is scaled pixel by pixel (nearest neighbor) instead of smoothly
                (Lanczos) and converted to a palette-based image. Usually bad for images with high detail (like photos)
                but good for pixel-art or other content with high contrasts. Defaults to False.
            background_color (Tuple[int, int, int] | int | str): The color of the parts of the screen the file does
                not cover (with ResizeMode.FIT) and of transparent pixels, in any form `parse_color_rgb` of
                `idotmatrix.util.color_utils` takes. Defaults to black (0, 0, 0).
            png (bool): If True, the image is sent as a PNG file instead of raw RGB data. That is smaller (about 25-45%
                for photos, more for pixel-art, and a palette PNG with `palletize`), which saves a little upload time,
                and it avoids a stray dark red pixel in the top row that the 64x64 device draws after a raw upload.
                Tried on the 64x64 and the 24x48 devices, not yet on the 16x16 and the 32x32; the official app sends
                raw RGB. Defaults to True.
            slot (int, optional): If given (0 to 11), the image is stored in that slot of the device instead of being
                shown right away. The device cycles through the stored items by itself, see `MaterialsModule`.
            display_time (int): Seconds the stored item stays on screen in that cycle. Only used with a slot.
            colors (int | str): The number of colors of the palette (2 to 256) that `palletize` reduces the image
                to, or "auto", which keeps 256 for a picture (it chooses for an animation, see `GifModule`). The
                raw upload has the same size either way, with `png` fewer colors make it smaller. Less than 256 reduces
                the colors even if `palletize` is off; the image is then still scaled smoothly, only `palletize` scales
                it pixel by pixel.
            overlay (TextOverlay, optional): A text that is drawn on top of the image, f.e. to label it.
            progress (Callable[[int, int], None], optional): Called with (chunks sent, chunks in total) while the image
                is transferred, see `GifModule.upload_gif_file`.
        """
        if slot is not None:
            validate_slot(slot)
            validate_display_time(display_time)
        converted = await self.convert_image_file(
            file_path=file_path, resize_mode=resize_mode, palletize=palletize, background_color=background_color,
            png=png, colors=colors, overlay=overlay)
        await self.show_image_data(converted.data, slot=slot, display_time=display_time, progress=progress)

    async def convert_image_file(
        self,
        file_path: PathLike | str,
        resize_mode: image_utils.ResizeMode = image_utils.ResizeMode.FIT,
        palletize: bool = False,
        background_color: Tuple[int, int, int] | int | str = (0, 0, 0),
        png: bool = True,
        colors: int | str = 256,
        overlay: TextOverlay | None = None,
    ) -> ConvertedMedia:
        """
        Converts an image file for the screen, the way `show_image_file` does with the same arguments, without sending
        it. The result tells how many bytes would be transferred and about how long that takes (`upload_seconds`), and
        `show_image_data(result.data)` sends it without converting it again.

        Raises:
            ValueError: If an argument is not valid.
        """
        if colors == AUTO_COLORS:
            # what "auto" chooses for an animation, a picture keeps all colors (like convert_file and store)
            colors = 256
        validate_colors(colors)
        # fewer colors reduce the colors, but only palletize scales pixel by pixel
        nearest = bool(palletize)
        palletize = palletize or colors < 256
        background_color = color_utils.parse_color_rgb(background_color)
        # reading and converting the file takes a while, the event loop must not be blocked
        pixel_data = await asyncio.to_thread(
            self._load_image_and_adapt_to_canvas,
            file_path=file_path,
            canvas_size=self.screen_size.value,
            resize_mode=resize_mode,
            palletize=palletize,
            background_color=background_color,
            colors=colors,
            overlay=overlay,
            nearest=nearest,
        )
        if png:
            pixel_data = await asyncio.to_thread(self._encode_png, pixel_data, palette=palletize, colors=colors)
        width, height = image_utils.canvas_dimensions(self.screen_size.value)
        return ConvertedMedia(data=bytes(pixel_data), animated=False, width=width, height=height)

    async def show_image_data(
        self,
        data: bytes,
        slot: int | None = None,
        display_time: int = DEFAULT_DISPLAY_TIME_SECONDS,
        progress: Callable[[int, int], None] | None = None,
    ) -> None:
        """
        Shows a converted image, see `convert_image_file`: a PNG of the size of the screen, or its raw RGB pixels,
        row by row. It is shown right away, unless a slot is given.

        Args:
            data: The PNG file or the pixels.
            slot (int, optional): Stores the image in that slot (0 to 11) instead of showing it right away.
            display_time (int): Seconds the stored item stays on screen in the cycle. Only used with a slot.
            progress (Callable[[int, int], None], optional): Called with (chunks sent, chunks in total).
        Raises:
            ValueError: If the data is neither a PNG of the size of the screen nor the pixels of the screen.
        """
        if slot is not None:
            validate_slot(slot)
            validate_display_time(display_time)
        width, height = image_utils.canvas_dimensions(self.screen_size.value)
        if data[:4] == b"\x89PNG":
            try:
                with PILImage.open(io.BytesIO(data)) as image:
                    size = image.size
            except Exception as e:
                raise ValueError(f"the PNG cannot be read: {e}") from e
            if size != (width, height):
                raise ValueError(f"the PNG is {size[0]}x{size[1]}, the screen {width}x{height}")
        elif len(data) != width * height * 3:
            raise ValueError(f"raw pixels need {width * height * 3} bytes ({width}x{height} RGB), got {len(data)}")
        packets = self._create_static_image_data_packets(
            bytearray(data),
            index=INDEX_SHOW_NOW if slot is None else slot,
            display_time=None if slot is None else display_time,
        )
        if slot is not None:
            self._slot_contents.pop(slot, None)  # whatever was in the slot is replaced
        await self._send_packets(packets, response=True, wait_for_ack=True, progress=progress)

    async def show_image_pixeldata(
        self,
        pixel_colors: List[Tuple[int, int, int] | int | str],
        png: bool = True,
    ) -> None:
        """
        Shows pixel data on the device, the way the official app does it for photos. See `show_image_file`.
        Args:
            pixel_colors: One color for each pixel of the screen, row by row.
            png (bool): If True (the default), the pixels are sent as a PNG file. See `show_image_file`.
        """
        await self._send_static_image_data(self._pixel_colors_to_bytes(pixel_colors), png=png)

    def _encode_png(self, pixel_data: bytearray, palette: bool = False, colors: int = 256) -> bytearray:
        """
        Encodes raw RGB pixel data of the whole screen as a PNG file.

        Args:
            pixel_data: RGB bytes, row by row.
            palette: If True, the PNG uses a palette of up to 256 colors, which is smaller, but changes the colors of
                images with more than 256 of them.
        """
        img = PILImage.frombytes("RGB", self.screen_size.value, bytes(pixel_data))
        if palette:
            img = img.quantize(colors, dither=PILImage.Dither.NONE)
        buffer = io.BytesIO()
        img.save(buffer, "PNG", optimize=True)
        return bytearray(buffer.getvalue())

    async def _send_static_image_data(
        self,
        pixel_data: bytearray,
        png: bool = True,
        palette: bool = False,
        slot: int | None = None,
        display_time: int = DEFAULT_DISPLAY_TIME_SECONDS,
        colors: int = 256,
        progress: Callable[[int, int], None] | None = None,
    ) -> None:
        if png:
            pixel_data = self._encode_png(pixel_data, palette=palette, colors=colors)
        packets = self._create_static_image_data_packets(
            pixel_data,
            index=INDEX_SHOW_NOW if slot is None else slot,
            display_time=None if slot is None else display_time,
        )
        if slot is not None:
            self._slot_contents.pop(slot, None)  # whatever was in the slot is replaced
        await self._send_packets(packets, response=True, wait_for_ack=True, progress=progress)

    def _create_static_image_data_packets(
        self,
        image_data: bytearray,
        index: int = INDEX_SHOW_NOW,
        time_sign: int = 0,
        display_time: int | None = None,
    ) -> List[List[bytearray]]:
        """
        Creates the packets of a static image upload. This corresponds to `sendImageData` of the official app,
        which looks like `sendDIYImageData` with a longer header, that contains a CRC32 and the index of the image.

        Returns:
            A list of lists of byte arrays. The outer list represents the "4K chunks"
            and the inner lists contain the actual BLE packets for each 4K chunk.
        """
        total_length = len(image_data).to_bytes(4, "little")
        crc32 = (binascii.crc32(image_data) & 0xFFFFFFFF).to_bytes(4, "little")

        packets = []
        for i, chunk in enumerate(self.chunk_data_by_size(image_data, CHUNK_SIZE_4096)):
            header = bytearray(HEADER_SIZE_STATIC_IMAGE)
            header[0:2] = (len(chunk) + HEADER_SIZE_STATIC_IMAGE).to_bytes(2, "little")
            header[2] = TYPE_STATIC_IMAGE
            header[3] = 0
            header[4] = 2 if i > 0 else 0  # continuation / first chunk
            header[5:9] = total_length
            header[9:13] = crc32
            header[13:15] = (
                display_time if display_time is not None else convert_display_time(time_sign)
            ).to_bytes(2, "little")
            header[15] = index

            packets.append(self._create_ble_packets(bytes(header) + chunk))
        return packets

    async def upload_image_pixeldata(
        self,
        pixel_colors: List[Tuple[int, int, int] | int | str],
    ) -> None:
        """
        Sends one color for every pixel of the screen in the DIY (drawing) mode.

        This does not switch the mode: the device only takes the upload after `set_mode(ImageMode.EnableDIY)`, and
        shows nothing else until `set_mode(ImageMode.DisableDIY)` (tried on a 64x64). For pictures use
        `show_image_pixeldata` instead, it needs no mode.

        Args:
            pixel_colors (List[Tuple[int, int, int] | int | str]): One color for each pixel of the screen
                (width * height), row by row, each in any form `parse_color_rgb` takes.

        Raises:
            ValueError: If the number of colors is not width * height, or a color is not valid.
        """
        pixel_data = self._pixel_colors_to_bytes(pixel_colors)

        return await self._send_diy_image_data(pixel_data)

    def _pixel_colors_to_bytes(self, pixel_colors: List[Tuple[int, int, int] | int | str]) -> bytearray:
        width, height = self.screen_size.value
        if len(pixel_colors) != width * height:
            raise ValueError(
                f"pixel_data must contain exactly {width * height} pixels ({width}x{height}), got: {len(pixel_colors)}"
            )

        # parse the pixel_colors to ensure they are in RGB format
        pixel_colors = color_utils.parse_color_rgb_list(pixel_colors)

        # Convert pixel_data to a bytearray in RGB format
        pixel_data = bytearray()
        for r, g, b in pixel_colors:
            if not (0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255):
                raise ValueError(f"Invalid RGB value: ({r}, {g}, {b}). Values must be between 0 and 255.")
            pixel_data.extend([r, g, b])
        return pixel_data

    async def _send_diy_image_data(
        self, pixel_data: bytearray,
    ) -> None:
        packets = self._create_diy_image_data_packets(pixel_data)
        await self._send_packets(packets, response=True, wait_for_ack=True)

    @staticmethod
    def _short_to_bytes_le(value: int) -> bytes:
        """Converts a short (2 bytes) to little-endian bytes."""
        return struct.pack('<h', value)

    @staticmethod
    def _int_to_bytes_le(value: int) -> bytes:
        """Converts an int (4 bytes) to little-endian bytes."""
        return struct.pack('<i', value)

    @staticmethod
    def chunk_data_by_size(data: bytearray | bytes, chunk_size: int) -> List[bytearray]:
        """
        Chunks the input data into smaller pieces of a specified size.

        Args:
            data: The byte array to be chunked.
            chunk_size: The maximum size of each chunk.

        Returns:
            A list of byte arrays, where each is a chunk of the original data.
        """
        chunks = []
        for i in range(0, len(data), chunk_size):
            chunks.append(data[i:i + chunk_size])
        return chunks

    def _create_ble_packets(self, data_chunk, ble_device_mtu_enabled=True):
        """
        Splits a data chunk into smaller BLE packets based on MTU size.
        This corresponds to the inner chunking logic in `getSendData`.

        Args:
            data_chunk: A byte array representing a single "large" chunk (e.g., 4K).
            ble_device_mtu_enabled: Boolean indicating if MTU is enabled on the BLE device.

        Returns:
            A list of byte arrays, where each is a BLE packet.
        """
        mtu = MTU_SIZE_IF_ENABLED if ble_device_mtu_enabled else MTU_SIZE_IF_DISABLED
        return self.chunk_data_by_size(data_chunk, mtu)

    def _create_diy_image_data_packets(
        self,
        image_data: bytearray,
        ble_device_mtu_enabled=True
    ) -> List[List[bytearray]]:
        """
        Recreates the sendData3 structure for DIY image data.
        This corresponds to the logic in `sendDIYImageData`.

        Args:
            image_data: The raw byte array of the RGB image data.
            ble_device_mtu_enabled: Boolean indicating if MTU is enabled on the BLE device.

        Returns:
            A list of lists of byte arrays. The outer list represents the "4K chunks"
            and the inner lists contain the actual BLE packets for each 4K chunk.
        """
        send_data_3 = []

        image_data_len_bytes = self._int_to_bytes_le(len(image_data))

        # 1. Chunk the image_data into 4096-byte chunks (or smaller for the last one)
        # This corresponds to `getSendData4096`
        chunks_4096 = self.chunk_data_by_size(image_data, CHUNK_SIZE_4096)

        # 2. Process each 4096-byte chunk to create the "large packet" structure
        # This corresponds to the loop creating `arrayList` in `sendDIYImageData`
        processed_large_packets = []
        for i, chunk in enumerate(chunks_4096):
            packet_length = len(chunk) + 9  # 9 bytes for the header
            packet_length_bytes = self._short_to_bytes_le(packet_length)

            # Construct the header for this large packet
            header = bytearray(9)
            header[0] = packet_length_bytes[0]  # Little-endian short
            header[1] = packet_length_bytes[1]
            header[2] = 0  # Command or type
            header[3] = 0  # Sub-command or subtype

            if i > 0:
                header[4] = 2  # Continuation packet
            else:
                header[4] = 0  # First packet

            header[5] = image_data_len_bytes[0]  # Total image data length (little-endian int)
            header[6] = image_data_len_bytes[1]
            header[7] = image_data_len_bytes[2]
            header[8] = image_data_len_bytes[3]

            # Combine header and the current 4096B chunk data
            large_packet_data = bytes(header) + chunk
            processed_large_packets.append(large_packet_data)

        # 3. Split each "large packet" into smaller BLE packets
        # This corresponds to the loop calling `getSendData` and adding to `sendData3`
        for i, large_packet in enumerate(processed_large_packets):
            ble_packets_for_chunk = self._create_ble_packets(large_packet, ble_device_mtu_enabled)
            send_data_3.append(ble_packets_for_chunk)

        return send_data_3
