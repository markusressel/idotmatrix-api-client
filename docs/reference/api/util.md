# Conversion and utilities

## Conversion

What a file becomes before it is sent, without a display: the modules convert with these functions too. The
functions block while they work, so call them in a thread from async code (`asyncio.to_thread`). See
[Conversion](../../configuration/conversion.md) for what the options do.

::: idotmatrix.util.conversion
    options:
      show_root_heading: false
      members:
        - ConvertedMedia
        - convert_file
        - estimate_upload_seconds
        - can_send_as_is
        - is_animated

::: idotmatrix.util.image_utils.ResizeMode

::: idotmatrix.util.image_utils.gif_unfit_reason

## Text overlay

::: idotmatrix.util.overlay.TextOverlay

## Colors

::: idotmatrix.util.color_utils.parse_color_rgb

## Cloud gallery

::: idotmatrix.util.cloud_gallery
    options:
      show_root_heading: false
      members:
        - CATEGORIES
        - LIST_SIZES
        - CloudItem
        - CloudPage
        - CloudError
        - list_items
        - download
        - cached
        - seconds_until_next_request
