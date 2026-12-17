from typing import Tuple

from PIL import ImageColor


def parse_color_rgb(color: Tuple[int, int, int] | int | str) -> Tuple[int, int, int]:
    """
    Parses a color input and returns it as an RGB tuple.

    Args:
        color (tuple, int, str): A tuple of three integers (r, g, b) from 0 to 255, an integer from 0 to 16777215
            (0xRRGGBB), or a string: hex (#RRGGBB, #RGB or 0xRRGGBB), a CSS color name ("orange") or a CSS function
            that Pillow reads, like "rgb(255, 128, 0)" or "hsl(120, 100%, 50%)" (the alpha of rgba() is dropped).
    Returns:
        The color as (r, g, b).
    Raises:
        ValueError: If the color is None or not one of these, or a number of it is out of range.
    """
    if color is None:
        raise ValueError("Color must not be None")
    if isinstance(color, bool):
        raise ValueError("Color must be an integer, a string, or a tuple of three integers (r, g, b)")
    if isinstance(color, int):
        if not (0 <= color < 16777216):
            raise ValueError("Color integer must be between 0 and 16777215 (0xFFFFFF)")
        # Convert integer to RGB tuple
        r = (color >> 16) & 0xFF
        g = (color >> 8) & 0xFF
        b = color & 0xFF
        color = (r, g, b)
    elif isinstance(color, str):
        # 0x like in Python, where 0X works too
        prefix_0x = color[:2].lower() == "0x"
        if color.startswith("#") or prefix_0x:
            digits = color[1:] if color.startswith("#") else color[2:]
            if len(digits) == 3 and color.startswith("#"):
                # expand shorthand notation (#rgb -> #rrggbb), 0x has none: 0xf80 is the number 0x000f80
                digits = "".join(d * 2 for d in digits)
            if len(digits) != 6:
                raise ValueError("Invalid hex color. Use #RRGGBB, #RGB or 0xRRGGBB.")
            color = tuple(int(digits[i:i + 2], 16) for i in (0, 2, 4))
        else:
            try:
                # drop the alpha channel PIL returns for rgba() strings
                color = tuple(ImageColor.getrgb(color)[:3])
            except ValueError:
                raise ValueError(
                    "Invalid color string. Use hex format (#RRGGBB), '0xRRGGBB', or a named color."
                )
            # PIL takes the numbers of rgb() strings as they are, f.e. rgb(300, 0, 0)
            if not all(0 <= c < 256 for c in color):
                raise ValueError(f"Color values must be between 0 and 255, got: {color!r}")
    elif isinstance(color, tuple):
        if len(color) != 3:
            raise ValueError("Color tuple must contain three integers (r, g, b)")
        if not all(isinstance(c, int) for c in color):
            raise ValueError("Color tuple must contain three integers (r, g, b)")
        if not all(0 <= c < 256 for c in color):
            raise ValueError("Color values must be between 0 and 255")
    else:
        raise ValueError("Color must be an integer, a string, or a tuple of three integers (r, g, b)")

    return color


def parse_color_rgb_list(colors: list[Tuple[int, int, int] | int | str]) -> list[Tuple[int, int, int]]:
    """
    Parses a list of color inputs and returns them as a list of RGB tuples.

    Args:
        colors (list): The colors, each in a form that `parse_color_rgb` takes.
    Raises:
        ValueError: If one of them is not a valid color.
    """
    return [parse_color_rgb(color) for color in colors]
