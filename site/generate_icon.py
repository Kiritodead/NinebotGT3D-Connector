"""Generate a small original PNG icon using only Python's standard library."""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

SIZE = 512


def chunk(kind: bytes, data: bytes) -> bytes:
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)


def main() -> None:
    destination = Path(sys.argv[1])
    pixels = bytearray(SIZE * SIZE * 3)

    def set_pixel(x: int, y: int, color: tuple[int, int, int]) -> None:
        if 0 <= x < SIZE and 0 <= y < SIZE:
            index = (y * SIZE + x) * 3
            pixels[index:index + 3] = bytes(color)

    def line(x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int], radius: int = 8) -> None:
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        error = dx - dy
        while True:
            for oy in range(-radius, radius + 1):
                for ox in range(-radius, radius + 1):
                    if ox * ox + oy * oy <= radius * radius:
                        set_pixel(x0 + ox, y0 + oy, color)
            if x0 == x1 and y0 == y1:
                break
            twice = error * 2
            if twice > -dy:
                error -= dy
                x0 += sx
            if twice < dx:
                error += dx
                y0 += sy

    # Deep green vertical gradient.
    for y in range(SIZE):
        t = y / (SIZE - 1)
        color = (int(18 + 10 * t), int(38 + 22 * t), int(27 + 14 * t))
        start = y * SIZE * 3
        pixels[start:start + SIZE * 3] = bytes(color) * SIZE

    green = (159, 239, 112)
    # Minimal scooter silhouette: stem, deck, fork, wheels, and signal marks.
    line(265, 150, 265, 335, green, 12)
    line(230, 150, 300, 150, green, 12)
    line(265, 325, 360, 325, green, 12)
    line(360, 325, 385, 365, green, 12)
    line(230, 325, 205, 365, green, 9)
    for cx, cy in ((205, 378), (385, 378)):
        for y in range(-28, 29):
            for x in range(-28, 29):
                dist = x * x + y * y
                if 500 <= dist <= 780:
                    set_pixel(cx + x, cy + y, green)
    line(220, 210, 190, 185, (114, 198, 102), 6)
    line(310, 210, 340, 185, (114, 198, 102), 6)

    raw = b"".join(b"\x00" + pixels[y * SIZE * 3:(y + 1) * SIZE * 3] for y in range(SIZE))
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">2I5B", SIZE, SIZE, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9))
    png += chunk(b"IEND", b"")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(png)


if __name__ == "__main__":
    main()
