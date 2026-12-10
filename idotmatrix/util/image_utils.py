from enum import Enum

from PIL import Image as PILImage


def palettize(
    image: PILImage.Image,
    dither: PILImage.Dither = PILImage.Dither.NONE,
    colors: int = 256
) -> PILImage.Image:
    """
    Convert an image to use a specific palette.

    :param image: The input image to be palettized.
    :param dither: The dithering method to use (default is PILImage.Dither.NONE).
                   Other options include PILImage.Dither.FLOYDSTEINBERG, PILImage.Dither.ORDERED, etc.
    :param colors: The number of colors in the palette (default is 256).
    :return: The palettized image.
    """
    if not isinstance(image, PILImage.Image):
        raise TypeError("Input must be a PIL Image.")

    return image.convert(
        mode="P",
        dither=dither,
        palette=PILImage.Palette.ADAPTIVE,
        colors=colors
    )


def flatten_transparency(image: PILImage.Image, background: tuple[int, int, int] = (0, 0, 0)) -> PILImage.Image:
    """
    Fills the transparent pixels of an image with a color, so that the result is plain RGB. The display has no
    transparency, and a transparent palette index that is kept while the colors are reduced is wrong after that: it
    then stands for another color, and every pixel of that color disappears.

    Images without transparency are returned unchanged.
    """
    if image.mode not in ("RGBA", "LA", "PA") and "transparency" not in image.info:
        return image
    rgba = image.convert("RGBA")
    flat = PILImage.new("RGBA", rgba.size, (*background, 255))
    flat.alpha_composite(rgba)
    return flat.convert("RGB")


def validate_colors(colors: int) -> int:
    """Raises a ValueError for a number of palette colors that cannot be used (2 to 256)."""
    if isinstance(colors, bool) or not isinstance(colors, int) or not 2 <= colors <= 256:
        raise ValueError(f"colors must be between 2 and 256, got: {colors!r}")
    return colors


def palette_table_size(colors: int) -> int:
    """
    The size of the color table of a GIF for that many colors: a power of 2 entries, and PIL writes at least 4.
    """
    return max(4, 1 << (validate_colors(colors) - 1).bit_length())


def used_table_size(images: list[PILImage.Image], colors: int = 256) -> int:
    """
    The smallest color table that holds every palette index the palettized images use (and their transparent index),
    at most the table for `colors`. A GIF whose frames share this size loses no color, and every entry it does not
    need is 3 bytes less per frame to upload.
    """
    needed = 2
    for image in images:
        needed = max(needed, image.getextrema()[1] + 1)
        transparency = image.info.get("transparency")
        if isinstance(transparency, int):
            needed = max(needed, transparency + 1)
    return min(palette_table_size(colors), palette_table_size(min(needed, 256)))


def move_global_color_table_to_frames(data: bytes) -> bytes:
    """
    Gives every frame of a GIF that uses the global color table a local copy of it, and removes the global one.

    The iDotMatrix device does not show a frame that uses a global color table of fewer than 32 entries (the first
    frame of a GIF written by PIL, the others get local tables), while local tables of any size work. See
    docs/DEVICE-PROTOCOL.md.

    :param data: The content of a GIF file.
    :return: The same GIF without a global color table, or `data` itself if it has none.
    """
    flags = data[10]
    if not flags & 0x80:
        return data
    size_bits = flags & 0x07
    table_end = 13 + 3 * (2 << size_bits)
    table = data[13:table_end]
    header = bytearray(data[:13])
    header[10] = flags & ~0x87  # no global table, its size bits are 0 then
    out = bytearray(header)
    position = table_end
    while position < len(data) and data[position] != 0x3B:
        block = data[position]
        if block == 0x21:  # extension: label, then sub-blocks
            end = position + 2
            while data[end]:
                end += data[end] + 1
            out += data[position:end + 1]
            position = end + 1
        elif block == 0x2C:  # image descriptor, its local table, then the image data
            descriptor = bytearray(data[position:position + 10])
            position += 10
            if descriptor[9] & 0x80:
                local_end = position + 3 * (2 << (descriptor[9] & 0x07))
                out += descriptor + data[position:local_end]
                position = local_end
            else:
                descriptor[9] = (descriptor[9] & ~0x07) | 0x80 | size_bits
                out += descriptor + table
            end = position + 1  # LZW minimum code size
            while data[end]:
                end += data[end] + 1
            out += data[position:end + 1]
            position = end + 1
        else:
            raise ValueError(f"unexpected GIF block {block:#x} at {position}")
    out += data[position:]
    return bytes(out)


# the smallest global color table the device shows a frame with (docs/DEVICE-PROTOCOL.md)
MIN_GLOBAL_TABLE_SIZE = 32


def gif_unfit_reason(data: bytes, canvas_size: tuple[int, int]) -> str | None:
    """
    Why a GIF cannot be sent to the device as it is, or None if it can. Only what is known about the device is checked
    (docs/DEVICE-PROTOCOL.md): the size of the screen, color tables of the same size in every frame, no global table of
    fewer than 32 entries, and frames inside the screen.

    :param data: The content of a GIF file.
    :param canvas_size: (width, height) of the screen.
    """
    try:
        if data[:6] not in (b"GIF87a", b"GIF89a"):
            return "not a GIF"
        width, height = int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")
        if (width, height) != tuple(canvas_size):
            return f"{width}x{height} instead of {canvas_size[0]}x{canvas_size[1]}"
        flags = data[10]
        global_size = 2 << (flags & 0x07) if flags & 0x80 else None
        position = 13 + (3 * global_size if global_size else 0)
        table_sizes = set()
        frames = 0
        while data[position] != 0x3B:
            block = data[position]
            if block == 0x21:
                end = position + 2
                while data[end]:
                    end += data[end] + 1
                position = end + 1
            elif block == 0x2C:
                left, top, frame_width, frame_height = (int.from_bytes(data[position + i:position + i + 2], "little")
                                                        for i in (1, 3, 5, 7))
                if left + frame_width > width or top + frame_height > height:
                    return "a frame reaches beyond the screen"
                local = data[position + 9]
                position += 10
                if local & 0x80:
                    table_sizes.add(2 << (local & 0x07))
                    position += 3 * (2 << (local & 0x07))
                elif global_size is None:
                    return "a frame has no color table"
                else:
                    if global_size < MIN_GLOBAL_TABLE_SIZE:
                        return f"a global color table of {global_size} entries"
                    table_sizes.add(global_size)
                end = position + 1
                while data[end]:
                    end += data[end] + 1
                position = end + 1
                frames += 1
            else:
                return f"an unknown block {block:#x}"
    except IndexError:
        return "the file is cut off"
    if not frames:
        return "no frames"
    if len(table_sizes) > 1:
        return "color tables of different sizes"
    return None


def palettize_together(images: list[PILImage.Image], colors: int = 256) -> list[PILImage.Image]:
    """
    Converts the images to one common palette, built from all of them. In an animation that keeps a color the
    same from frame to frame, where a palette for each frame makes colors jump (flicker).
    """
    rgb = [image.convert("RGB") for image in images]
    montage = PILImage.new("RGB", (rgb[0].width, rgb[0].height * len(rgb)))
    for index, image in enumerate(rgb):
        montage.paste(image, (0, index * image.height))
    palette = montage.quantize(colors=colors, dither=PILImage.Dither.NONE)
    quantized = [image.quantize(palette=palette, dither=PILImage.Dither.NONE) for image in rgb]
    for image in quantized:
        # converting a frame with a transparent color to RGB leaves that color as a tuple, which PIL cannot write
        image.info.pop("transparency", None)
    return quantized


def pad_palette(image: PILImage.Image, size: int = 256) -> PILImage.Image:
    """
    Makes sure an image is palettized and its palette has exactly `size` entries.

    PIL writes palettes that are only as large as the number of colors an image uses, so the
    color tables of the frames in an animation differ in size. The iDotMatrix device garbles
    or drops frames of GIFs like that.

    :param image: The input image, converted with `palettize` if it is not palettized yet.
    :param size: The number of palette entries (default is 256).
    :return: A palettized image with a palette of `size` entries.
    """
    if image.mode != "P":
        image = palettize(image.convert("RGB"), colors=size)
    else:
        image = image.copy()

    palette = image.getpalette()[:size * 3]
    palette += [0] * (size * 3 - len(palette))
    image.putpalette(palette)
    return image


def canvas_dimensions(canvas_size: int | tuple[int, int]) -> tuple[int, int]:
    """
    The (width, height) of a canvas, given as one number for a square canvas or as (width, height).

    :raises ValueError: if the size is not a positive number or a pair of them.
    """
    if isinstance(canvas_size, int) and not isinstance(canvas_size, bool):
        dimensions = (canvas_size, canvas_size)
    elif isinstance(canvas_size, (tuple, list)) and len(canvas_size) == 2:
        dimensions = tuple(canvas_size)
    else:
        raise ValueError(f"canvas_size must be a number or (width, height), got: {canvas_size!r}")
    if not all(isinstance(side, int) and not isinstance(side, bool) and side > 0 for side in dimensions):
        raise ValueError(f"canvas_size must be positive, got: {canvas_size!r}")
    return dimensions


class ResizeMode(Enum):
    """
    Enum for resize modes.
    """
    FIT = "fit"  # Resize to fit within the canvas while maintaining aspect ratio
    FILL = "fill"  # Resize to fill the canvas, may crop the image, but maintains aspect ratio
    STRETCH = "stretch"  # Stretch the image to fit the canvas, may distort the image


def resize_image(
    image: PILImage.Image,
    canvas_size: int | tuple[int, int],
    resize_mode: ResizeMode,
    resample_mode: PILImage.Resampling,
    background_color: tuple[int, int, int] = (0, 0, 0),
    mode: str = "RGB",
) -> PILImage.Image:
    """
    Resize an image to a specific size.

    :param image: The input image to be resized.
    :param canvas_size: The size of the canvas to fit the image into, one number for a square canvas or (width, height).
    :param resize_mode: The mode to use for resizing the image (ResizeMode.FIT, ResizeMode.FILL, ResizeMode.STRETCH).
    :param resample_mode: The resampling mode to use for resizing (e.g., PILImage.Resampling.LANCZOS).
    :param background_color: The color to fill the background with if the image does not fill the whole canvas.
    :param mode: The mode to use for the new image (default is "RGB").
    :return: The resized image, exactly the size of the canvas.
    """
    width, height = canvas_dimensions(canvas_size)
    if resize_mode == ResizeMode.FIT:
        # if the dimensions of the frame are not equal to the pixel size, resize it while maintaining the aspect ratio
        # and adding a black background if necessary.
        ratio = min(width / image.width, height / image.height)
        # at least one pixel, a very wide or tall picture would be 0 pixels high on a small screen
        new_size = (
            min(width, max(1, round(image.width * ratio))),
            min(height, max(1, round(image.height * ratio))),
        )
        image = image.resize(
            size=new_size,
            resample=resample_mode,
        )
    elif resize_mode == ResizeMode.FILL:
        # if the dimensions of the frame are not equal to the pixel size, resize it to fill the canvas
        # this might crop the image, but maintains aspect ratio
        ratio = max(width / image.width, height / image.height)
        # never smaller than the canvas, rounding down would leave a stripe of background
        new_size = (
            max(width, round(image.width * ratio)),
            max(height, round(image.height * ratio)),
        )
        image = image.resize(
            size=new_size,
            resample=resample_mode,
        )
        # crop anything that is outside the canvas size
        box = (
            (image.width - width) // 2,
            (image.height - height) // 2,
            (image.width + width) // 2,
            (image.height + height) // 2,
        )
        image = image.crop(box)
    elif resize_mode == ResizeMode.STRETCH:
        # if the dimensions of the frame are not equal to the pixel size, stretch it to fit the canvas
        # and add a black background if necessary.
        image = image.resize(
            size=(width, height),
            resample=resample_mode,
        )

    # convert transparent pixels to the background color
    new_image = PILImage.new(
        mode="RGBA",
        size=(width, height),
        color=background_color
    )
    new_image.paste(
        im=image,
        box=((width - image.width) // 2, (height - image.height) // 2),
        mask=image.convert("RGBA")
    )
    image = new_image

    # ensure exact image dimensions
    # ensure the image is always exactly width x height pixels and
    # fill the background behind the image with background_color, if the image doesn't fill the whole canvas
    new_img = PILImage.new(mode, (width, height), background_color)
    new_img.paste(
        im=image,
        box=((width - image.width) // 2, (height - image.height) // 2)
    )
    image = new_img

    return image


# formats that can hold an animation; a JPEG with several pictures (MPO, f.e. from phones) is no animation
ANIMATED_FORMATS = {"GIF", "PNG", "WEBP"}


def is_animated(image: PILImage.Image) -> bool:
    """Whether an opened picture has several frames that are played one after the other."""
    return image.format in ANIMATED_FORMATS and getattr(image, "n_frames", 1) > 1
