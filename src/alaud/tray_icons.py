"""Tray icon glyphs, drawn with Pillow: one colour, the shape tells the state (D-025).

- on: sound wave (vertical bars); off: the same bars, struck through;
- loading: the same bars, moving (`loading_frames`); listening: microphone.

On macOS the image is marked as a "template" (see `alaud.tray`), so the system colours it for
the light or dark menu bar; elsewhere it is drawn light, for the usual dark taskbars.
"""

from __future__ import annotations

import math
import sys

from PIL import Image, ImageDraw

SIZE = 64
STATES = ("on", "off", "loading", "listening")
TRANSPARENT = (0, 0, 0, 0)
# bar heights of the sound wave, as fractions of the drawing height
WAVE = (0.4, 0.8, 1.0, 0.6)
# loading: a ripple running across the bars, one animation cycle in LOADING_FRAMES images
LOADING_FRAMES = 8
LOADING_LOW, LOADING_HIGH = 0.25, 1.0


def ink(platform: str = sys.platform) -> tuple[int, int, int, int]:
    """Black for a macOS template image (only the alpha counts), white elsewhere."""
    return (0, 0, 0, 255) if platform == "darwin" else (255, 255, 255, 255)


def _wave(
    draw: ImageDraw.ImageDraw,
    color: tuple[int, int, int, int],
    heights: tuple[float, ...] = WAVE,
) -> None:
    margin, width = SIZE // 8, SIZE // 10
    step = (SIZE - 2 * margin - width) / (len(heights) - 1)
    height = SIZE - 2 * margin
    for i, fraction in enumerate(heights):
        x = margin + round(i * step)
        half = height * fraction / 2
        top, bottom = SIZE / 2 - half, SIZE / 2 + half
        draw.rounded_rectangle((x, top, x + width, bottom), radius=width // 2, fill=color)


def _strike(draw: ImageDraw.ImageDraw, color: tuple[int, int, int, int]) -> None:
    """A diagonal line with a transparent gap around it, so it reads over the bars."""
    margin, width = SIZE // 8, SIZE // 12
    line = ((margin, margin), (SIZE - margin, SIZE - margin))
    draw.line(line, fill=TRANSPARENT, width=width * 3)
    draw.line(line, fill=color, width=width)


def loading_heights(frame: int) -> tuple[float, ...]:
    """Bar heights of loading frame `frame`: a sine ripple moving left to right."""
    heights = []
    for i in range(len(WAVE)):
        phase = 2 * math.pi * (frame / LOADING_FRAMES - i / len(WAVE))
        level = (1 + math.cos(phase)) / 2
        heights.append(LOADING_LOW + (LOADING_HIGH - LOADING_LOW) * level)
    return tuple(heights)


def loading_frames(platform: str = sys.platform) -> list[Image.Image]:
    """The loading animation, one image per frame; the first is `glyph("loading")`."""
    frames = []
    for frame in range(LOADING_FRAMES):
        image = Image.new("RGBA", (SIZE, SIZE), TRANSPARENT)
        _wave(ImageDraw.Draw(image), ink(platform), loading_heights(frame))
        frames.append(image)
    return frames


def _microphone(draw: ImageDraw.ImageDraw, color: tuple[int, int, int, int]) -> None:
    width = SIZE // 12
    capsule = (SIZE * 3 // 8, SIZE // 8, SIZE * 5 // 8, SIZE * 9 // 16)
    draw.rounded_rectangle(capsule, radius=SIZE // 8, fill=color)
    cup = (SIZE // 4, SIZE // 4, SIZE * 3 // 4, SIZE * 11 // 16)
    draw.arc(cup, start=0, end=180, fill=color, width=width)
    stem_top, stem_bottom = SIZE * 11 // 16, SIZE * 7 // 8
    draw.line((SIZE // 2, stem_top, SIZE // 2, stem_bottom), fill=color, width=width)
    draw.line((SIZE * 3 // 8, stem_bottom, SIZE * 5 // 8, stem_bottom), fill=color, width=width)


def glyph(state: str, platform: str = sys.platform) -> Image.Image:
    """The icon for `state` (one of STATES)."""
    if state not in STATES:
        raise ValueError(f"unknown icon state {state!r}")
    if state == "loading":
        return loading_frames(platform)[0]
    image = Image.new("RGBA", (SIZE, SIZE), TRANSPARENT)
    draw = ImageDraw.Draw(image)
    color = ink(platform)
    if state in ("on", "off"):
        _wave(draw, color)
        if state == "off":
            _strike(draw, color)
    else:
        _microphone(draw, color)
    return image
