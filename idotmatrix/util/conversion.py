"""
What a file becomes before it is sent to the display, and how long sending it takes.

`convert_file` converts a picture or an animation exactly the way `ImageModule.show_image_file` and
`GifModule.upload_gif_file` do, without a device. The result tells how many bytes are transferred, about how long that
takes, and what the display will show. Converting blocks (a long animation takes seconds), so call it with
`asyncio.to_thread` from async code, or use `GifModule.convert_gif_file` and `ImageModule.convert_image_file`.

The upload time was measured on a 64x64 over a local BlueZ adapter (2026-12-10: 2.6 KB 0.7 s, 42 KB 4.4 s, 53 KB 5.4 s,
132 KB 13 s). Everything is sent in chunks of 4096 bytes that the device acknowledges one by one, so the time grows
with the size of the converted file, not with the size of the original. A Bluetooth proxy (f.e. an ESPHome proxy for
Home Assistant) or a weak connection can be slower. A GIF the device has stored already is not sent again, that takes
well under a second.
"""
import io
from dataclasses import dataclass
from functools import cached_property
from os import PathLike
from typing import Tuple

from PIL import Image as PILImage

from idotmatrix.screensize import ScreenSize
from idotmatrix.util import color_utils, image_utils
from idotmatrix.util.image_utils import ResizeMode, validate_colors
from idotmatrix.util.overlay import TextOverlay
from idotmatrix.util.quality import DEFAULT_MAX_COLOR_ERROR

UPLOAD_SECONDS_FIXED = 0.3
UPLOAD_SECONDS_PER_KB = 0.098
# how long a picture stays in the decoded frames, it has no duration of its own
STILL_FRAME_DURATION_MS = 1000


def estimate_upload_seconds(size_bytes: int) -> float:
    """
    About how many seconds it takes to send that many bytes to the display.

    Args:
        size_bytes: The size of what is sent, f.e. `ConvertedMedia.size_bytes` or the length of a GIF that is sent
            as it is.
    Raises:
        ValueError: If the size is negative.
    """
    if isinstance(size_bytes, bool) or not isinstance(size_bytes, int) or size_bytes < 0:
        raise ValueError(f"size_bytes must be a number of bytes (0 or more), got: {size_bytes!r}")
    return UPLOAD_SECONDS_FIXED + size_bytes / 1024 * UPLOAD_SECONDS_PER_KB


@dataclass(frozen=True)
class ConvertedMedia:
    """
    A file converted for the display: `data` is what is transferred.

    Attributes:
        data: A GIF for an animation, a PNG or raw RGB pixels (row by row) for a picture.
        animated: Whether it is an animation (sent with `GifModule.upload_gif_data`) or a picture (sent with
            `ImageModule.show_image_data`).
        width: Width of the screen it was made for.
        height: Height of the screen it was made for.
    """
    data: bytes
    animated: bool
    width: int
    height: int

    @property
    def size_bytes(self) -> int:
        return len(self.data)

    @property
    def upload_seconds(self) -> float:
        """About how long sending it takes, see `estimate_upload_seconds`."""
        return estimate_upload_seconds(self.size_bytes)

    @property
    def is_png(self) -> bool:
        return self.data.startswith(b"\x89PNG")

    @cached_property
    def _decoded(self) -> tuple[list[PILImage.Image], list[int]]:
        if self.animated:
            return decode_gif(self.data)
        if self.is_png:
            with PILImage.open(io.BytesIO(self.data)) as image:
                return [image.convert("RGB")], [STILL_FRAME_DURATION_MS]
        return [PILImage.frombytes("RGB", (self.width, self.height), self.data)], [STILL_FRAME_DURATION_MS]

    @property
    def frames(self) -> list[PILImage.Image]:
        """What the display shows, one RGB image for each frame (decoded on first use)."""
        return self._decoded[0]

    @property
    def durations(self) -> list[int]:
        """How long each frame is shown, in milliseconds."""
        return self._decoded[1]

    @property
    def loop_seconds(self) -> float:
        return sum(self.durations) / 1000


def decode_gif(data: bytes) -> tuple[list[PILImage.Image], list[int]]:
    """The frames of a GIF as the display shows them (RGB) and the duration of each in milliseconds."""
    with PILImage.open(io.BytesIO(data)) as gif:
        frames, durations = [], []
        for index in range(gif.n_frames):
            gif.seek(index)
            frames.append(gif.convert("RGB"))
            durations.append(gif.info.get("duration", 100))
    return frames, durations


def is_animated(file_path: PathLike | str) -> bool:
    """Whether a file has more than one frame, which is sent as a GIF."""
    with PILImage.open(file_path) as image:
        return image_utils.is_animated(image)


def can_send_as_is(data: bytes, screen_size: ScreenSize | int | Tuple[int, int], max_size_kb: int | None = None) -> bool:
    """
    Whether a GIF can be sent unchanged with `GifModule.upload_gif_data`, like the animations of the cloud gallery
    (`idotmatrix.util.cloud_gallery`). Those are made for the screen and are smaller than a conversion would make them.

    Args:
        data: The content of the GIF file.
        screen_size: The screen, a `ScreenSize`, one number for a square screen or (width, height).
        max_size_kb: If given, a larger GIF is not sent as it is (converting it can make it smaller).
    """
    size = screen_size.value if isinstance(screen_size, ScreenSize) else screen_size
    if max_size_kb is not None and len(data) > max_size_kb * 1024:
        return False
    return image_utils.gif_unfit_reason(data, image_utils.canvas_dimensions(size)) is None


def convert_file(
    file_path: PathLike | str,
    screen_size: ScreenSize,
    resize_mode: ResizeMode = ResizeMode.FIT,
    palletize: bool | None = None,
    background_color: Tuple[int, int, int] | int | str = (0, 0, 0),
    colors: int | str = 256,
    overlay: TextOverlay | None = None,
    png: bool = True,
    duration_per_frame_in_ms: int | None = None,
    max_size_kb: int | None = None,
    shared_palette: bool = False,
    max_color_error: float = DEFAULT_MAX_COLOR_ERROR,
) -> ConvertedMedia:
    """
    Converts a picture or an animation for the screen, the way it is sent. Blocks, see the module description.

    An animation (more than one frame) is converted like `GifModule.upload_gif_file` does, a picture like
    `ImageModule.show_image_file`. The arguments are the ones of those methods.

    Args:
        file_path: The picture or animation.
        screen_size: The screen it is for.
        resize_mode: How it is fitted to the screen.
        palletize: Scale pixel by pixel instead of smoothly; a picture is also reduced to a palette (an animation
            gets one either way). None means no for a picture and yes for an animation, like the defaults of
            `ImageModule.show_image_file` and `GifModule.upload_gif_file`.
        background_color: The color of the area the file does not cover, and of transparent pixels.
        colors: The number of colors (2 to 256). "auto" chooses for an animation; a picture keeps 256 then.
        overlay: A text that is drawn on top.
        png: Pictures only: send a PNG instead of raw RGB pixels, see `ImageModule.show_image_file`.
        duration_per_frame_in_ms: Animations only: one duration for every frame, from 20 to 655350 ms.
        max_size_kb: Animations only: the most the GIF may have, see `GifModule.upload_gif_file`.
        shared_palette: Animations only: one palette for all frames.
        max_color_error: Animations only: the limit for colors="auto".
    Raises:
        ValueError: If an argument is not valid.
    """
    # imported here, the modules use this one for their estimates
    from idotmatrix.modules.gif import AUTO_COLORS, GifModule, validate_duration_per_frame
    from idotmatrix.modules.image import ImageModule

    width, height = screen_size.value
    background = color_utils.parse_color_rgb(background_color)
    if is_animated(file_path):
        if colors != AUTO_COLORS:
            validate_colors(colors)
        validate_max_size_kb(max_size_kb)
        validate_duration_per_frame(duration_per_frame_in_ms)
        data = GifModule(connection_manager=None, screen_size=screen_size)._load_gif_and_adapt_to_canvas(
            file_path=file_path, canvas_size=(width, height), resize_mode=resize_mode,
            palletize=True if palletize is None else palletize, background_color=background,
            duration_per_frame_in_ms=duration_per_frame_in_ms, colors=colors, max_size_kb=max_size_kb,
            overlay=overlay, shared_palette=shared_palette, max_color_error=max_color_error)
        return ConvertedMedia(data=bytes(data), animated=True, width=width, height=height)

    colors = 256 if colors == AUTO_COLORS else colors
    validate_colors(colors)
    nearest = bool(palletize)
    palletize = nearest or colors < 256
    pixels = ImageModule._load_image_and_adapt_to_canvas(
        file_path=file_path, canvas_size=(width, height), resize_mode=resize_mode, palletize=palletize,
        background_color=background, colors=colors, overlay=overlay, nearest=nearest)
    if png:
        pixels = ImageModule(connection_manager=None, screen_size=screen_size)._encode_png(
            pixels, palette=palletize, colors=colors)
    return ConvertedMedia(data=bytes(pixels), animated=False, width=width, height=height)


def validate_max_size_kb(max_size_kb: int | None) -> None:
    if max_size_kb is not None and (isinstance(max_size_kb, bool) or not isinstance(max_size_kb, int)
                                    or max_size_kb < 1):
        raise ValueError(f"max_size_kb must be a positive number, got: {max_size_kb!r}")
