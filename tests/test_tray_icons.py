from __future__ import annotations

import pytest

from alaud.tray_icons import (
    LOADING_FRAMES,
    LOADING_HIGH,
    LOADING_LOW,
    SIZE,
    STATES,
    glyph,
    ink,
    loading_frames,
    loading_heights,
)


@pytest.mark.parametrize("platform", ["darwin", "win32", "linux"])
def test_every_state_has_its_own_single_colour_shape(platform: str) -> None:
    shapes = set()
    for state in STATES:
        image = glyph(state, platform)
        assert image.mode == "RGBA" and image.size == (SIZE, SIZE)
        rgba = image.tobytes()
        pixels = [rgba[i : i + 4] for i in range(0, len(rgba), 4)]
        colours = {tuple(pixel[:3]) for pixel in pixels if pixel[3] > 0}
        assert colours == {ink(platform)[:3]}  # one ink, only the alpha draws the shape
        shapes.add(image.getchannel("A").tobytes())
    assert len(shapes) == len(STATES)


def test_unknown_state_is_refused() -> None:
    with pytest.raises(ValueError):
        glyph("blinking")


def test_loading_is_an_animated_wave() -> None:
    frames = loading_frames("darwin")
    assert len(frames) == LOADING_FRAMES
    shapes = {frame.getchannel("A").tobytes() for frame in frames}
    assert len(shapes) == LOADING_FRAMES  # every frame moves
    assert glyph("on", "darwin").getchannel("A").tobytes() not in shapes
    assert frames[0].tobytes() == glyph("loading", "darwin").tobytes()


def test_loading_ripple_stays_in_range() -> None:
    for frame in range(LOADING_FRAMES):
        heights = loading_heights(frame)
        assert all(LOADING_LOW <= h <= LOADING_HIGH for h in heights)
        assert max(heights) - min(heights) > 0.3  # visibly uneven, not a flat block
