"""Make the app's icons from one image: assets/icon.png (square, at least 256x256).

    uv run python scripts/make_icon.py

- packaging/applybot.ico   for the .exe files and the installer. Windows picks the size it
                           needs (16 px in a title bar, 256 px in a large folder view), so
                           one .ico holds several sizes.
- frontend/public/icon.png the interface's favicon.

Both outputs are committed, so building the app doesn't need this script; run it again
after changing the image.
"""

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets" / "icon.png"
ICO = ROOT / "packaging" / "applybot.ico"
FAVICON = ROOT / "frontend" / "public" / "icon.png"

ICO_SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]
FAVICON_SIZE = 64
MIN_SIZE = 256


def main() -> None:
    image = Image.open(SOURCE).convert("RGBA")
    width, height = image.size
    if width != height:
        sys.exit(f"{SOURCE.name} is {width}x{height}; it needs to be square.")
    if width < MIN_SIZE:
        sys.exit(f"{SOURCE.name} is {width}x{width}; it needs to be at least {MIN_SIZE} px.")

    image.save(ICO, sizes=[(size, size) for size in ICO_SIZES])
    FAVICON.parent.mkdir(exist_ok=True)
    image.resize((FAVICON_SIZE, FAVICON_SIZE), Image.Resampling.LANCZOS).save(FAVICON)
    print(f"Wrote {ICO.relative_to(ROOT)} and {FAVICON.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
