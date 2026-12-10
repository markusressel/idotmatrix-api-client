"""The conversion for the preview: `idotmatrix.util.conversion` with the options of the session."""
import io
from pathlib import Path

from PIL import Image as PILImage

from idotmatrix.screensize import ScreenSize
from idotmatrix.tui.settings import Options
from idotmatrix.util import image_utils
from idotmatrix.util.conversion import ConvertedMedia, convert_file, estimate_upload_seconds, is_animated

# what the preview shows: the file the way it is sent
Preview = ConvertedMedia

__all__ = ["Preview", "convert", "decode_gif", "is_animated", "upload_seconds"]


def upload_seconds(size_bytes: int) -> float:
    """About how long it takes to send that many bytes to the display."""
    return estimate_upload_seconds(size_bytes)


def decode_gif(data: bytes) -> Preview:
    """A GIF that is sent as it is."""
    with PILImage.open(io.BytesIO(data)) as gif:
        width, height = gif.size
    return ConvertedMedia(data=data, animated=True, width=width, height=height)


def convert(path: Path, canvas_size: int | tuple[int, int], options: Options) -> Preview:
    """
    Converts a file the way an upload does, with the options. Slow for a long animation, so not for the UI thread.
    `canvas_size` is one number for a square screen, or (width, height).
    """
    canvas_size = image_utils.canvas_dimensions(canvas_size)
    screen = next((size for size in ScreenSize if size.value == canvas_size), ScreenSize.SIZE_64x64)
    animated = is_animated(path)
    return convert_file(
        path, screen, resize_mode=options.resize, palletize=options.palletize_for(animated),
        background_color=options.background_rgb, colors=options.colors_value, overlay=options.overlay_for(path),
        png=options.png, max_size_kb=options.max_size_kb, shared_palette=options.shared_palette,
        max_color_error=options.max_color_error)
