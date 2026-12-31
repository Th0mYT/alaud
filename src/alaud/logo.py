"""The alaud logo, drawn with Pillow: the tray's sound wave, white, on a rounded square.

Used for the macOS app icon (`macos_app.py`) and for the images in `docs/media/`
(`scripts/make_logo.py`). Drawn at 4× and scaled down, so the edges stay smooth at any size.
"""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

from alaud.tray_icons import WAVE

# vertical gradient of the background, top to bottom
TOP = (20, 184, 166)  # teal
BOTTOM = (37, 99, 235)  # blue
BAR = (255, 255, 255, 255)
# macOS icon grid: the shape fills 824 of 1024 px, corner radius about 22% of the shape
SHAPE = 824 / 1024
CORNER = 0.225
SUPERSAMPLE = 4

SOCIAL_SIZE = (1280, 640)
SOCIAL_BACKGROUND = (15, 23, 42)
SOCIAL_TEXT = (241, 245, 249)
SOCIAL_MUTED = (148, 163, 184)
TAGLINE = "Local voice for coding agents"
SUBTITLE = "speech in and out, on your computer"


def _gradient(size: int) -> Image.Image:
    column = Image.new("RGBA", (1, size))
    for y in range(size):
        t = y / max(size - 1, 1)
        rgb = tuple(round(a + (b - a) * t) for a, b in zip(TOP, BOTTOM, strict=True))
        column.putpixel((0, y), (*rgb, 255))
    return column.resize((size, size))


def logo(size: int, padded: bool = True) -> Image.Image:
    """The logo as a `size`×`size` RGBA image; `padded` leaves the macOS icon margin."""
    big = size * SUPERSAMPLE
    shape = round(big * SHAPE) if padded else big
    offset = (big - shape) // 2

    mask = Image.new("L", (shape, shape), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, shape - 1, shape - 1), radius=round(shape * CORNER), fill=255
    )
    tile = _gradient(shape)
    tile.putalpha(mask)

    draw = ImageDraw.Draw(tile)
    margin, width = shape * 0.24, shape * 0.1
    step = (shape - 2 * margin - width) / (len(WAVE) - 1)
    height = shape - 2 * margin
    for i, fraction in enumerate(WAVE):
        x = margin + i * step
        half = height * fraction / 2
        draw.rounded_rectangle(
            (x, shape / 2 - half, x + width, shape / 2 + half), radius=width / 2, fill=BAR
        )

    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    image.alpha_composite(tile, (offset, offset))
    return image.resize((size, size), Image.Resampling.LANCZOS)


def social_preview() -> Image.Image:
    """The 1280×640 image GitHub shows when the repository is shared."""
    width, height = SOCIAL_SIZE
    image = Image.new("RGBA", SOCIAL_SIZE, (*SOCIAL_BACKGROUND, 255))
    mark = logo(320, padded=False)
    left = 140
    image.alpha_composite(mark, (left, (height - mark.height) // 2))

    draw = ImageDraw.Draw(image)
    x = left + mark.width + 80
    title = ImageFont.load_default(size=140)
    tagline = ImageFont.load_default(size=48)
    subtitle = ImageFont.load_default(size=36)
    draw.text((x, 170), "alaud", font=title, fill=SOCIAL_TEXT)
    draw.text((x, 360), TAGLINE, font=tagline, fill=SOCIAL_TEXT)
    draw.text((x, 430), SUBTITLE, font=subtitle, fill=SOCIAL_MUTED)
    return image
