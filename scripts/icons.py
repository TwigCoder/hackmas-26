"""Draws the app icons: two links of a chain, as in web/icon.svg. Needs nothing but Python."""
import struct
import zlib
from pathlib import Path

PAPER, INK, WEB = (0xE3, 0xEB, 0xDD), (0x17, 0x23, 0x3D), Path(__file__).resolve().parent.parent / "web"


def png(size: int) -> bytes:
    scale, off, rows = size * 0.62 / 32, size * 0.19, []
    for y in range(size):
        row = bytearray(b"\0")
        for x in range(size):
            px, py, near = (x + 0.5 - off) / scale, (y + 0.5 - off) / scale, 9.0
            for top, bottom in ((9, 14), (21, 23)):  # each link is a line, six wide all round
                d = ((px - 16) ** 2 + (py - min(max(py, top), bottom)) ** 2) ** 0.5
                near = min(near, abs(d - 6) - 1.7)
            k = min(1.0, max(0.0, 0.5 - near * scale))
            row += bytes(round(p + (i - p) * k) for p, i in zip(PAPER, INK))
        rows.append(bytes(row))
    part = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(b"".join(rows), 9)) + part(b"IEND", b"")


for n in (180, 192, 512):
    (WEB / f"icon{n}.png").write_bytes(png(n))
