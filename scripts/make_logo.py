"""Write the logo images in docs/media/: logo.png (512 px) and social-preview.png (1280×640).

The social preview is uploaded by hand in the repository settings (Settings → Social preview).

Usage: uv run scripts/make_logo.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from alaud.logo import logo, social_preview

MEDIA = Path(__file__).resolve().parents[1] / "docs" / "media"


def main() -> int:
    MEDIA.mkdir(parents=True, exist_ok=True)
    outputs = {
        MEDIA / "logo.png": logo(512, padded=False),
        MEDIA / "social-preview.png": social_preview().convert("RGB"),
    }
    for path, image in outputs.items():
        image.save(path, optimize=True)
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
