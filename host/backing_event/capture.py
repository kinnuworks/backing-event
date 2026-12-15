"""Turns the BEIMG lines that target/becapture.c prints on the QNX console back into a PNG.

    python3 -m backing_event.capture <boot console log> <out.png>

The image is what Screen was showing (screen_read_display), scaled to 640x360.
"""
from __future__ import annotations

import base64
import re
import struct
import sys
import zlib

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def ppm_from_log(text: str) -> tuple[bytes, int]:
    """Returns (binary PPM bytes, grab time in ns on the target clock)."""
    chunks, grabbed, inside = [], None, False
    for raw in text.splitlines():
        line = _CONTROL.sub("", raw).strip()
        i = line.find("BEIMG ")
        if i < 0:
            continue
        rest = line[i + 6:].split()
        if not rest:
            continue
        if rest[0] == "begin":
            chunks, grabbed, inside = [], int(rest[3]), True
        elif rest[0] == "end":
            if inside:
                return base64.b64decode("".join(chunks)), grabbed
        elif inside:
            chunks.append(rest[0])
    raise ValueError("no complete BEIMG block in the log")


def png_from_ppm(ppm: bytes) -> bytes:
    parts = ppm.split(b"\n", 3)
    if parts[0] != b"P6":
        raise ValueError("not a binary PPM")
    w, h = (int(v) for v in parts[1].split())
    pixels = parts[3]
    if len(pixels) != w * h * 3:
        raise ValueError(f"PPM has {len(pixels)} bytes of pixels, expected {w * h * 3}")
    raw = b"".join(b"\x00" + pixels[y * w * 3:(y + 1) * w * 3] for y in range(h))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    with open(argv[0], errors="replace") as f:
        ppm, grabbed = ppm_from_log(f.read())
    with open(argv[1], "wb") as f:
        f.write(png_from_ppm(ppm))
    print(f"wrote {argv[1]} (grabbed at {grabbed / 1e9:.3f} s on the target clock)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
