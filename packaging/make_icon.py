#!/usr/bin/env python3
"""Rasterize packaging/vector1a.svg → packaging/vector1a.png + vector1a/app_icon.png."""
from __future__ import annotations

import shutil
from pathlib import Path

import cairosvg


def main() -> None:
    here = Path(__file__).resolve().parent
    root = here.parent
    svg = here / "vector1a.svg"
    png = here / "vector1a.png"
    bundled = root / "vector1a" / "app_icon.png"
    cairosvg.svg2png(
        url=svg.as_uri(),
        write_to=str(png),
        output_width=256,
        output_height=256,
    )
    shutil.copy2(png, bundled)
    print(png)
    print(bundled)


if __name__ == "__main__":
    main()
