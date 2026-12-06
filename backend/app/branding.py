"""Branding images: PNG and WebP only (owner 2026-12-06; SVG later, after a sanitiser review), with size and dimension
limits. The type is decided from the file's own first bytes, never from what the browser says. No image library: only
the header is read, to get the width and height."""

from __future__ import annotations

import struct

# kind: (max bytes, min side, max width, max height)
LIMITS = {
    "logo": (512 * 1024, 32, 1024, 1024),
    "favicon": (128 * 1024, 16, 512, 512),
    "sign_in_image": (1536 * 1024, 200, 2400, 1600),
}

_PNG = b"\x89PNG\r\n\x1a\n"


class BadImage(ValueError):
    """The message is safe to show the person."""


def read_dimensions(data: bytes) -> tuple[str, int, int]:
    """(content type, width, height) of a PNG or WebP, or BadImage."""
    if data[:8] == _PNG and data[12:16] == b"IHDR" and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return "image/png", w, h
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) >= 30:
        kind = data[12:16]
        if kind == b"VP8X":
            return "image/webp", 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
        if kind == b"VP8L" and data[20] == 0x2F:
            bits = int.from_bytes(data[21:25], "little")
            return "image/webp", 1 + (bits & 0x3FFF), 1 + ((bits >> 14) & 0x3FFF)
        if kind == b"VP8 " and data[23:26] == b"\x9d\x01\x2a":
            return "image/webp", struct.unpack("<H", data[26:28])[0] & 0x3FFF, struct.unpack("<H", data[28:30])[0] & 0x3FFF
    raise BadImage("only PNG and WebP images are accepted")


def check(kind: str, data: bytes) -> tuple[str, int, int]:
    """Validate an upload for ``kind``; returns (content type, width, height)."""
    max_bytes, min_side, max_w, max_h = LIMITS[kind]
    if len(data) > max_bytes:
        raise BadImage(f"the image is too large (at most {max_bytes // 1024} KB)")
    ctype, w, h = read_dimensions(data)
    if w < min_side or h < min_side:
        raise BadImage(f"the image is too small (at least {min_side} pixels on each side)")
    if w > max_w or h > max_h:
        raise BadImage(f"the image is too big (at most {max_w} x {max_h} pixels)")
    if kind == "favicon" and w != h:
        raise BadImage("the icon must be square")
    if kind == "logo" and max(w, h) > 8 * min(w, h):
        raise BadImage("the logo is too long and thin")
    return ctype, w, h
