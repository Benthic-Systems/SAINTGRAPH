"""PNG validation for the SAINTGRAPH asset provider.

Checks, in order: PNG signature, IHDR presence and sane dimensions, expected
byte size and expected SHA-256 (when supplied). Raises AssetError with the
matching AssetState; never returns a partially valid result.
"""
from __future__ import annotations

import dataclasses
import hashlib
import struct
from typing import Optional, Tuple

from .models import AssetError, AssetState

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_MAX_DIM = 16384


@dataclasses.dataclass(frozen=True)
class ImageInfo:
    bytes: int
    dims: Tuple[int, int]
    sha256: str


def sha256_hex(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest().upper()


def png_dims(body: bytes) -> Optional[Tuple[int, int]]:
    """Return (width, height) from a PNG IHDR, or None if not a PNG."""
    if len(body) < 33 or body[:8] != PNG_MAGIC or body[12:16] != b"IHDR":
        return None
    w, h = struct.unpack(">II", body[16:24])
    return w, h


def validate_png(body: bytes, expected_size: Optional[int] = None,
                 expected_sha256: Optional[str] = None) -> ImageInfo:
    """Validate a PNG body; return ImageInfo or raise AssetError."""
    if not body:
        raise AssetError(AssetState.INVALID_IMAGE, "empty body")
    dims = png_dims(body)
    if dims is None:
        raise AssetError(AssetState.INVALID_IMAGE,
                         "not a PNG (signature/IHDR check failed)")
    w, h = dims
    if not (0 < w <= _MAX_DIM and 0 < h <= _MAX_DIM):
        raise AssetError(AssetState.INVALID_IMAGE,
                         f"implausible IHDR dimensions {w}x{h}")
    if expected_size is not None and len(body) != expected_size:
        raise AssetError(AssetState.SIZE_MISMATCH,
                         f"size {len(body)} != expected {expected_size}")
    digest = sha256_hex(body)
    if expected_sha256 is not None and digest != expected_sha256.upper():
        raise AssetError(AssetState.HASH_MISMATCH,
                         f"sha256 {digest} != expected {expected_sha256.upper()}")
    return ImageInfo(bytes=len(body), dims=dims, sha256=digest)
