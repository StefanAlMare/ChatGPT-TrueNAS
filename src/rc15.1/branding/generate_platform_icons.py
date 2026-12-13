#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image

RESAMPLE = Image.Resampling.LANCZOS


def load_square(source: Path) -> Image.Image:
    image = Image.open(source).convert("RGBA")
    if image.width == image.height:
        return image
    side = min(image.width, image.height)
    left = (image.width - side) // 2
    top = (image.height - side) // 2
    return image.crop((left, top, left + side, top + side))


def save_png(image: Image.Image, path: Path, size: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image.resize((size, size), RESAMPLE).save(path, "PNG", optimize=True)


def save_ico(image: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    base = image.resize((256, 256), RESAMPLE)
    base.save(
        path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )


def save_macos_iconset(image: Image.Image, iconset: Path) -> None:
    iconset.mkdir(parents=True, exist_ok=True)
    mapping = {
        "icon_16x16.png": 16,
        "icon_16x16@2x.png": 32,
        "icon_32x32.png": 32,
        "icon_32x32@2x.png": 64,
        "icon_128x128.png": 128,
        "icon_128x128@2x.png": 256,
        "icon_256x256.png": 256,
        "icon_256x256@2x.png": 512,
        "icon_512x512.png": 512,
        "icon_512x512@2x.png": 1024,
    }
    for name, size in mapping.items():
        save_png(image, iconset / name, size)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    source = args.source.expanduser().resolve()
    out = args.out.expanduser().resolve()
    if not source.is_file():
        raise SystemExit(f"ICON_SOURCE_MISSING={source}")

    image = load_square(source)
    out.mkdir(parents=True, exist_ok=True)

    save_png(image, out / "chatgpt-drop-512.png", 512)
    save_png(image, out / "chatgpt-drop-256.png", 256)
    save_ico(image, out / "chatgpt-drop.ico")
    save_macos_iconset(image, out / "ChatGPTDrop.iconset")

    print(f"ICON_SOURCE={source}")
    print(f"ICON_SOURCE_SIZE={image.width}x{image.height}")
    print(f"ICON_OUT={out}")
    print("CHATGPT_DROP_ICON_ASSETS=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
