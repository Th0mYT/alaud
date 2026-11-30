from __future__ import annotations

import pytest

from alaud.logo import SOCIAL_SIZE, logo, social_preview


@pytest.mark.parametrize("size", [16, 128, 1024])
def test_logo_size_and_margin(size: int) -> None:
    image = logo(size)
    assert image.mode == "RGBA" and image.size == (size, size)
    alpha = image.getchannel("A")
    assert alpha.getpixel((0, 0)) == 0  # padded: transparent corner
    assert alpha.getpixel((size // 2, size // 2)) == 255


def test_unpadded_logo_reaches_the_edges() -> None:
    image = logo(256, padded=False)
    assert image.getchannel("A").getpixel((128, 1)) == 255


def test_social_preview_size() -> None:
    assert social_preview().size == SOCIAL_SIZE
