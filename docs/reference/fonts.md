# Fonts

The library installs a set of pixel fonts with it, in the folder `fonts` of the package
([`idotmatrix/fonts/`](https://github.com/markusressel/idotmatrix-api-client/tree/main/idotmatrix/fonts) in the
repository). This page lists them, says how a text is drawn with them, and how to add one. How to show a text is
described in [Text](../guides/text.md).

Use a font by its path (the examples assume a connected `client` inside an `async def` function, see
[First steps](../getting-started/first-steps.md)):

```python
from pathlib import Path

import idotmatrix

FONTS = Path(idotmatrix.__file__).parent / "fonts"
await client.text.show_text("Hello", font_path=str(FONTS / "16-PressStart2P-Regular.ttf"), font_size=16)
```

## How text is drawn

`show_text` draws each character with [Pillow](https://pillow.readthedocs.io/) into a bitmap of its own, a cell, in
black and white without anti-aliasing, and sends the bitmaps. The display has no fonts of its own. There are two cells,
and one is used for the whole text:

| Cell | Width x height | Used when |
|---|---|---|
| compact | 8 x 16 | every character of the text fits into it, and always on screens with fewer than 32 rows |
| full | 16 x 32 | otherwise |

The library measures each character of the text at the given `font_size` (from the origin of the drawing to the right
and bottom edge of the character) and picks the compact cell if none is wider than 8 or higher than 16 pixels. Each
character is then centered in its cell, and the cells are sent one after another without space between them.

So `font_size` changes the size of the characters, never the cell:

- A character that is wider or higher than the cell loses its outer pixels.
- Characters that fill the width of their cell touch their neighbors.
- The same font can look fine at one size and be hard to read at a larger one.

On a screen with fewer than 32 rows (16x16, 24x48) only the compact cell is used, and the font is made smaller until
every character of the text fits into 8 by 16 pixels, see [Small screens](../guides/text.md#small-screens).

Regular fonts (serifs, thin strokes, fine curves) break apart at these sizes: strokes get gaps and letters look uneven.
Pixel fonts are designed on a grid of pixels and stay sharp.

## Bundled fonts

The name of a file starts with the `font_size` it was tested with: `16-` for 16, `32-` for 32, `16_32-` for both. Pass
that size, or one you tested yourself. Tested does not mean that every character fits: at the size of their name some
fonts are wider than the full cell, see below. Without `font_path`, `show_text` uses `Rain-DRM3.otf` at size 16.

The columns "Cell" and "Widest" show what the library picks for the letters `a` to `z`, `A` to `Z` and the digits, at
the size of the file name and at size 8. A text with fewer or narrower characters can get the compact cell where the
table says full. "Widest" is the widest of these characters in pixels, as the library measures it: above 16 it loses
pixels in the full cell.

| Font file(s) | Font | `font_size` | Cell (widest) at that size | Cell at size 8 | License |
|---|---|---|---|---|---|
| `Rain-DRM3.otf` | Rain | default, 16 | full (16) | compact | [OFL 1.1](https://openfontlicense.org) |
| `16-PressStart2P-Regular.ttf` | Press Start 2P | 16 | full (16) | compact | OFL 1.1 |
| `16-dogica.ttf`, `16-dogicabold.ttf` | Dogica | 16 | full (16) | compact | OFL 1.1 |
| `16-dogicapixel.ttf`, `16-dogicapixelbold.ttf` | Dogica Pixel | 16 | full (18, 20 for bold) | full | OFL 1.1 |
| `16-PixelOperator8.ttf`, `16-PixelOperator8-Bold.ttf` | Pixel Operator 8 | 16 | full (18) | full | CC0 1.0 |
| `16-MinecraftStandard.otf` | Minecraft Standard | 16 | full (16) | compact | Public domain (CC0 1.0) |
| `16-MinecraftStandardBoldOblique.otf` | Minecraft Standard Bold Oblique | 16 | full (20) | full | Public domain (CC0 1.0) |
| `16-ErbosDraco1StOpenNbpRegular-l5wX.ttf` | Erbos Draco 1st Open NBP | 16 | full (14) | compact | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) ([source](https://www.fontspace.com/erbos-draco-monospaced-nbp-font-f14579)) |
| `16-PixelifySans-Regular.ttf` | Pixelify Sans | 16 | full (12) | compact | OFL 1.1 |
| `16_32-HomeVideo-BLG6G.ttf`, `16_32-HomeVideoBold-R90Dv.ttf` | Home Video | 16 or 32 | full (10 at 16, 19 at 32) | compact | Public domain (CC0 1.0) |
| `16_32-MayfairNbpBold-gAA4.ttf` | Mayfair NBP Bold | 16 or 32 | full (10 at 16, 20 at 32) | compact | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) ([source](https://www.fontspace.com/mayfair-nbp-font-f15853)) |
| `32-Jersey10-Regular.ttf` | Jersey 10 | 32 | full (19) | compact | OFL 1.1 |

Only a few characters are wider than the full cell in Pixel Operator 8 at 16 and Jersey 10 at 32 (`m`, `w`, `M`, `W`),
Dogica Pixel at 16 (`m`, `W`) and Dogica Pixel Bold at 16 (`m`, `w`, `D`, `M`, `W`). In Minecraft Standard Bold Oblique
at 16, 57 of the 62 letters and digits are; in Home Video (19 pixels) and Mayfair NBP Bold (20 pixels) at 32, all 62
are. These characters lose their outer columns. For Home Video and Mayfair NBP Bold use size 16.

`TextOverlay`, the fixed label on pictures (see [Put a label on top](../guides/pictures.md#put-a-label-on-top)), uses
`16-PixelOperator8.ttf` at size 8 by default. It draws the whole text at once, without cells. Pixel Operator 8 is
drawn on a grid of 8 pixels and is sharp at size 8, but its widest letters (`m`, `w`, `M`, `W`) are 9 pixels wide
there, so `show_text` needs the full cell for them; the `16-` in the file name is the size it was tested with in
`show_text`.

## Licenses

Every font keeps its license file next to it in the folder `fonts`:

| License file | Fonts |
|---|---|
| `Rain-DRM3-License.txt` | Rain (based on Sen by Kosal Sen, Philatype) |
| `PressStart2P-Regular-License.txt` | Press Start 2P |
| `dogica_license.txt` | Dogica, Dogica Pixel |
| `PixelOperator-License.txt` | Pixel Operator 8 |
| `MinecraftStandard-License.txt` | Minecraft Standard |
| `ErbosDraco-License.txt` | Erbos Draco 1st Open NBP |
| `PixelifySans-License.txt` | Pixelify Sans |
| `HomeVideo-License.txt` | Home Video |
| `MayfairNbpBold-License.txt` | Mayfair NBP Bold |
| `Jersey10-Regular-License.txt` | Jersey 10 |

The license of a font is the one its file names in its metadata, the license file repeats it. The source pages of
Erbos Draco and Mayfair NBP Bold say "CC BY-SA" without a version, their font files name version 3.0. Minecraft Standard
and Home Video are in the public domain, their font files name CC0 1.0.

The licenses of the fonts do not change the license of the code of this library. The two CC BY-SA fonts are
redistributed unchanged; a font derived from them must be shared under the same license, with credit to their author.
Their license files give the address of the full license text instead of the text itself, which version 3.0 allows.

## Add a font

Pass any TrueType or OpenType file as `font_path`, there is no need to add it to the package. Good search terms are
`pixel font`, `bitmap font`, `8x8 font`, `5x7 font`, `dot matrix font`, `LED font` or `LCD font`. Good sources are
[dafont.com/bitmap.php](https://www.dafont.com/bitmap.php) and the
[pixel fonts of fontspace.com](https://www.fontspace.com/pixel-fonts).

Try a new font at the size you plan to use: many pixel fonts are only sharp at their native size or a multiple of it.

To bundle a font with the library, check that its license allows that, put the file into `idotmatrix/fonts/` with the
tested `font_size` at the start of its name, add its license file next to it (like the existing ones, e.g.
`PixelOperator-License.txt`), and add it to the tables above.
