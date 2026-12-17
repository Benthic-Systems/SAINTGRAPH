"""Offline tests for saintgraph.assets.cache (content-addressed store)."""
import json
import os
import tempfile
import unittest

from saintgraph.assets.cache import AssetCache
from saintgraph.assets.validate import validate_png
from tests.asset_helpers import make_png


class TestCache(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "cache")
        self.cache = AssetCache(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def _put(self, cache, url, body, variant="ascension:1"):
        info = validate_png(body)
        meta = {"region": "JP", "dataVersion": 2744, "entity": "servant:403700",
                "field": "faces", "variant": variant, "className": "rider",
                "rarity": 5}
        return cache.put(url, meta, body, info)

    def test_put_and_lookup(self):
        body = make_png(2, 2)
        url = "https://static.atlasacademy.io/JP/Faces/f_x.png"
        rec = self._put(self.cache, url, body)
        hit = self.cache.lookup(url)
        self.assertIsNotNone(hit)
        self.assertEqual(hit["sha256"], rec["sha256"])
        self.assertEqual(hit["dims"], [2, 2])
        self.assertEqual(hit["entity"], "servant:403700")
        self.assertTrue(os.path.exists(self.cache.blob_path(rec["blob"])))

    def test_dedupe_same_content_two_urls(self):
        body = make_png(1, 1)
        self._put(self.cache, "https://static.atlasacademy.io/a.png", body)
        self._put(self.cache, "https://static.atlasacademy.io/b.png", body)
        self.assertEqual(len(os.listdir(self.cache.blob_dir)), 1)
        self.assertEqual(len(self.cache.index), 2)

    def test_persistence_reload(self):
        url = "https://static.atlasacademy.io/JP/Faces/f_y.png"
        self._put(self.cache, url, make_png(4, 4))
        self.cache.flush()
        again = AssetCache(self.root)
        self.assertIsNotNone(again.lookup(url))

    def test_truncated_blob_is_a_miss(self):
        url = "https://static.atlasacademy.io/JP/Faces/f_z.png"
        rec = self._put(self.cache, url, make_png(2, 2))
        path = self.cache.blob_path(rec["blob"])
        with open(path, "wb") as f:
            f.write(b"\x89PNG")
        self.assertIsNone(self.cache.lookup(url))

    def test_same_size_corruption_flagged_by_verify_all(self):
        url = "https://static.atlasacademy.io/JP/Faces/f_w.png"
        rec = self._put(self.cache, url, make_png(2, 2))
        path = self.cache.blob_path(rec["blob"])
        with open(path, "r+b") as f:
            f.seek(0)
            f.write(b"\x00")  # same size, different bytes
        self.assertIsNotNone(self.cache.lookup(url))  # size-only hit
        rows = self.cache.verify_all()
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0]["ok"])  # hash check catches it

    def test_verify_all_ok(self):
        self._put(self.cache, "https://static.atlasacademy.io/JP/Faces/f_v.png", make_png(3, 1))
        rows = self.cache.verify_all()
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["ok"])

    def test_log_appends(self):
        self.cache.log({"state": "OK", "url": "u1"})
        self.cache.log({"state": "DOWNLOAD_FAILED", "url": "u2", "error": "boom"})
        with open(self.cache.log_path, encoding="utf-8") as f:
            lines = [json.loads(line) for line in f]
        self.assertEqual([line["url"] for line in lines], ["u1", "u2"])
        self.assertEqual(lines[1]["error"], "boom")
        self.assertIn("ts", lines[0])


if __name__ == "__main__":
    unittest.main()
