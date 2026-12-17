"""Offline tests for saintgraph.assets.validate (PNG magic/IHDR/size/hash)."""
import unittest

from saintgraph.assets.models import AssetError, AssetState
from saintgraph.assets.validate import png_dims, sha256_hex, validate_png
from tests.asset_helpers import make_png


class TestValidate(unittest.TestCase):
    def test_valid_png_dims_and_hash(self):
        body = make_png(3, 2)
        info = validate_png(body)
        self.assertEqual(info.dims, (3, 2))
        self.assertEqual(info.bytes, len(body))
        self.assertEqual(info.sha256, sha256_hex(body))

    def test_valid_png_with_expected_size_and_hash(self):
        body = make_png(2, 2)
        info = validate_png(body, expected_size=len(body), expected_sha256=sha256_hex(body).lower())
        self.assertEqual(info.dims, (2, 2))

    def test_wrong_magic_rejected(self):
        body = b"GIF89a" + make_png()[6:]
        with self.assertRaises(AssetError) as cm:
            validate_png(body)
        self.assertEqual(cm.exception.state, AssetState.INVALID_IMAGE)

    def test_truncated_rejected(self):
        with self.assertRaises(AssetError) as cm:
            validate_png(make_png()[:20])
        self.assertEqual(cm.exception.state, AssetState.INVALID_IMAGE)

    def test_empty_rejected(self):
        with self.assertRaises(AssetError) as cm:
            validate_png(b"")
        self.assertEqual(cm.exception.state, AssetState.INVALID_IMAGE)

    def test_zero_dimensions_rejected(self):
        body = bytearray(make_png())
        body[16:24] = b"\x00\x00\x00\x00\x00\x00\x00\x00"
        with self.assertRaises(AssetError) as cm:
            validate_png(bytes(body))
        self.assertEqual(cm.exception.state, AssetState.INVALID_IMAGE)

    def test_size_mismatch(self):
        body = make_png()
        with self.assertRaises(AssetError) as cm:
            validate_png(body, expected_size=len(body) + 1)
        self.assertEqual(cm.exception.state, AssetState.SIZE_MISMATCH)

    def test_hash_mismatch(self):
        body = make_png()
        with self.assertRaises(AssetError) as cm:
            validate_png(body, expected_sha256="0" * 64)
        self.assertEqual(cm.exception.state, AssetState.HASH_MISMATCH)

    def test_png_dims_none_for_non_png(self):
        self.assertIsNone(png_dims(b"not a png at all"))


if __name__ == "__main__":
    unittest.main()
