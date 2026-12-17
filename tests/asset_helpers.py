"""Shared helpers for the offline asset-provider tests.

Everything here is synthetic (a genuinely valid minimal PNG) or local
(fixtures trimmed from real saved Atlas responses) - no network access.
"""
import struct
import zlib


def _chunk(typ: bytes, data: bytes) -> bytes:
    return (struct.pack(">I", len(data)) + typ + data
            + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF))


def make_png(w: int = 1, h: int = 1) -> bytes:
    """Build a genuinely valid RGB PNG of the given size."""
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\x10\x20\x30" * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b""))


class FakeTransport:
    """Deterministic stand-in for the HTTP transport, with call counting.

    bodies maps url -> bytes, or an Exception instance, or a list whose
    entries are consumed one per call (an Exception entry raises).
    """

    def __init__(self, bodies):
        self.bodies = bodies
        self.calls = []

    def __call__(self, url: str) -> bytes:
        self.calls.append(url)
        value = self.bodies[url]
        if isinstance(value, list):
            value = value.pop(0) if len(value) > 1 else value[0]
        if isinstance(value, Exception):
            raise value
        return value
