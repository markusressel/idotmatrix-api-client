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
    return [image.quantize(palette=palette, dither=PILImage.Dither.NONE) for image in rgb]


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
