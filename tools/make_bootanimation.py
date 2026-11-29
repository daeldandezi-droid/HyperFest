#!/usr/bin/env python3
"""Generate an original HyperFest Android bootanimation.zip."""

from __future__ import annotations

import argparse
import math
import tempfile
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


DEFAULT_SIZE = (720, 1600)
DEFAULT_FRAMES = 36
DEFAULT_FPS = 24
BACKGROUND = (8, 12, 22)
CYAN = (90, 225, 238)
VIOLET = (153, 133, 255)
WHITE = (238, 244, 250)
MUTED = (140, 157, 176)


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    return ImageFont.load_default(size=size)


def _draw_centered_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    y: int,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill: tuple[int, int, int],
    letter_spacing: int = 0,
) -> None:
    widths = [draw.textlength(char, font=font) for char in text]
    total_width = sum(widths) + letter_spacing * max(0, len(text) - 1)
    x = (draw.im.size[0] - total_width) / 2
    for char, char_width in zip(text, widths):
        draw.text((round(x), y), char, font=font, fill=fill)
        x += char_width + letter_spacing


def _render_frame(index: int, frame_count: int, width: int, height: int) -> Image.Image:
    image = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(image)
    scale = width / DEFAULT_SIZE[0]
    center_x = width // 2
    center_y = round(height * 0.43)
    phase = (index / frame_count) * math.tau

    # A rotating, softly pulsing ring gives the startup screen its own motion.
    radius = round(76 * scale)
    ring_width = max(2, round(3 * scale))
    draw.ellipse(
        (center_x - radius, center_y - radius, center_x + radius, center_y + radius),
        outline=(39, 59, 78),
        width=ring_width,
    )
    draw.arc(
        (center_x - radius, center_y - radius, center_x + radius, center_y + radius),
        start=round(math.degrees(phase)),
        end=round(math.degrees(phase) + 108),
        fill=CYAN,
        width=ring_width + max(1, round(2 * scale)),
    )
    orbit_radius = radius + round(14 * scale)
    orbit_x = center_x + round(math.cos(phase) * orbit_radius)
    orbit_y = center_y + round(math.sin(phase) * orbit_radius)
    dot_radius = max(3, round(6 * scale))
    draw.ellipse(
        (orbit_x - dot_radius, orbit_y - dot_radius, orbit_x + dot_radius, orbit_y + dot_radius),
        fill=VIOLET,
    )

    mark_font = _font(max(30, round(52 * scale)))
    _draw_centered_text(
        draw,
        "H",
        center_y - round(33 * scale),
        mark_font,
        WHITE,
    )
    _draw_centered_text(
        draw,
        "HYPERFEST",
        center_y + radius + round(66 * scale),
        _font(max(17, round(24 * scale))),
        WHITE,
        letter_spacing=max(1, round(4 * scale)),
    )

    indicator_y = center_y + radius + round(154 * scale)
    indicator_radius = max(2, round(4 * scale))
    active_dot = index % 3
    for dot in range(3):
        x = center_x + (dot - 1) * round(20 * scale)
        color = CYAN if dot == active_dot else (61, 80, 100)
        draw.ellipse(
            (x - indicator_radius, indicator_y - indicator_radius,
             x + indicator_radius, indicator_y + indicator_radius),
            fill=color,
        )

    _draw_centered_text(
        draw,
        "POWERED BY ANDROID",
        round(height * 0.91),
        _font(max(12, round(16 * scale))),
        MUTED,
        letter_spacing=max(0, round(1.5 * scale)),
    )
    return image


def create_bootanimation(
    output: Path,
    width: int = DEFAULT_SIZE[0],
    height: int = DEFAULT_SIZE[1],
    frame_count: int = DEFAULT_FRAMES,
    fps: int = DEFAULT_FPS,
) -> None:
    if min(width, height, frame_count, fps) <= 0:
        raise ValueError("width, height, frame count, and FPS must all be positive")

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="hyperfest-bootanim-") as temp_dir:
        root = Path(temp_dir)
        part_dir = root / "part0"
        part_dir.mkdir()
        (root / "desc.txt").write_text(
            f"{width} {height} {fps}\np 0 0 part0\n",
            encoding="ascii",
        )
        for frame_index in range(frame_count):
            frame = _render_frame(frame_index, frame_count, width, height)
            frame.save(part_dir / f"{frame_index:05d}.png", optimize=True)

        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(root / "desc.txt", "desc.txt")
            for frame_path in sorted(part_dir.glob("*.png")):
                archive.write(frame_path, f"part0/{frame_path.name}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output",
        nargs="?",
        type=Path,
        default=Path("out/bootanimation.zip"),
        help="destination ZIP (default: out/bootanimation.zip)",
    )
    parser.add_argument("--width", type=int, default=DEFAULT_SIZE[0])
    parser.add_argument("--height", type=int, default=DEFAULT_SIZE[1])
    parser.add_argument("--frames", type=int, default=DEFAULT_FRAMES)
    parser.add_argument("--fps", type=int, default=DEFAULT_FPS)
    args = parser.parse_args()
    create_bootanimation(args.output, args.width, args.height, args.frames, args.fps)
    print(f"Created original HyperFest boot animation: {args.output}")


if __name__ == "__main__":
    main()
