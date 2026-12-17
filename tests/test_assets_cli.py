"""Offline tests for the asset CLI (no network: provider factory patched)."""
import json
import os
import tempfile
import unittest
from unittest import mock

from saintgraph import cli
from saintgraph.assets.cache import AssetCache
from saintgraph.assets.fetch import Fetcher
from saintgraph.assets.provider import AtlasAssetProvider
from saintgraph.assets.sources import AtlasSource, flatten_extra_assets
from tests.asset_helpers import FakeTransport, make_png

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def load(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return json.load(f)


class TestCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.entities = os.path.join(self.dir, "entities.json")
        with open(self.entities, "w", encoding="utf-8") as f:
            json.dump([{"kind": "servant", "id": 403700, "field": "faces"},
                       {"kind": "servant", "id": 403700, "field": "faces",
                        "variant": "ascension:1"}], f)
        self.face_urls = list(flatten_extra_assets(
            load("nice_servant.json")[0]["extraAssets"]["faces"]).values())

    def tearDown(self):
        self.tmp.cleanup()

    def test_resolve_offline(self):
        rc = cli.main(["assets", "resolve", "--export-dir", FIXTURES,
                       "--entities", self.entities])
        self.assertEqual(rc, 0)

    def test_resolve_missing_entity_exit_1(self):
        path = os.path.join(self.dir, "bad.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump([{"kind": "servant", "id": 999999999}], f)
        rc = cli.main(["assets", "resolve", "--export-dir", FIXTURES,
                       "--entities", path])
        self.assertEqual(rc, 1)

    def test_resolve_missing_entity_allow_missing_exit_0(self):
        path = os.path.join(self.dir, "bad.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump([{"kind": "servant", "id": 999999999}], f)
        rc = cli.main(["assets", "resolve", "--export-dir", FIXTURES,
                       "--entities", path, "--allow-missing"])
        self.assertEqual(rc, 0)

    def _fake_provider(self):
        cache = AssetCache(os.path.join(self.dir, "cache"))
        transport = FakeTransport({u: make_png(128, 128) for u in self.face_urls})
        fetcher = Fetcher(transport=transport, backoff_s=0.0, sleep=lambda s: None)
        source = AtlasSource(export_dir=FIXTURES)
        return AtlasAssetProvider(source, cache, fetcher, region="JP", data_version=2744)

    def test_fetch_writes_manifest_and_verify(self):
        manifest = os.path.join(self.dir, "manifest.jsonl")
        cache = os.path.join(self.dir, "cache")
        with mock.patch.object(cli, "build_provider", lambda args: self._fake_provider()):
            rc = cli.main(["assets", "fetch", "--export-dir", FIXTURES,
                           "--entities", self.entities, "--cache", cache,
                           "--manifest", manifest, "--workers", "4"])
        self.assertEqual(rc, 0)
        with open(manifest, encoding="utf-8") as f:
            rows = [json.loads(line) for line in f]
        # 5 face variants + 1 exact variant = 6 rows
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(r["state"] in ("OK", "CACHE_HIT") for r in rows))
        self.assertTrue(all(r["sha256"] and r["bytes"] and r["dims"] for r in rows))
        self.assertEqual(cli.main(["assets", "verify", "--cache", cache]), 0)

    def test_fetch_missing_entity_exits_1_by_default(self):
        manifest = os.path.join(self.dir, "manifest.jsonl")
        cache = os.path.join(self.dir, "cache")
        bad = os.path.join(self.dir, "bad.json")
        with open(bad, "w", encoding="utf-8") as f:
            json.dump([{"kind": "servant", "id": 999999999}], f)
        with mock.patch.object(cli, "build_provider", lambda args: self._fake_provider()):
            rc = cli.main(["assets", "fetch", "--export-dir", FIXTURES,
                           "--entities", bad, "--cache", cache,
                           "--manifest", manifest, "--workers", "4"])
        self.assertEqual(rc, 1)
        with open(manifest, encoding="utf-8") as f:
            rows = [json.loads(line) for line in f]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["state"], "MISSING_ENTITY")

    def test_fetch_missing_entity_allowed_with_flag(self):
        manifest = os.path.join(self.dir, "manifest.jsonl")
        cache = os.path.join(self.dir, "cache")
        bad = os.path.join(self.dir, "bad.json")
        with open(bad, "w", encoding="utf-8") as f:
            json.dump([{"kind": "servant", "id": 999999999}], f)
        with mock.patch.object(cli, "build_provider", lambda args: self._fake_provider()):
            rc = cli.main(["assets", "fetch", "--export-dir", FIXTURES,
                           "--entities", bad, "--cache", cache,
                           "--manifest", manifest, "--workers", "4",
                           "--allow-missing"])
        self.assertEqual(rc, 0)
        with open(manifest, encoding="utf-8") as f:
            rows = [json.loads(line) for line in f]
        self.assertEqual(rows[0]["state"], "MISSING_ENTITY")

    def test_fetch_failure_still_exits_1_even_with_allow_missing(self):
        manifest = os.path.join(self.dir, "manifest.jsonl")
        cache = os.path.join(self.dir, "cache")
        ent = os.path.join(self.dir, "one.json")
        with open(ent, "w", encoding="utf-8") as f:
            json.dump([{"kind": "servant", "id": 403700, "field": "faces",
                        "variant": "ascension:1"}], f)
        # provider whose transport always fails
        bad_provider = AtlasAssetProvider(
            AtlasSource(export_dir=FIXTURES),
            AssetCache(cache),
            Fetcher(transport=FakeTransport({u: RuntimeError("boom") for u in self.face_urls}),
                    retries=1, backoff_s=0.0, sleep=lambda s: None),
            region="JP", data_version=2744)
        with mock.patch.object(cli, "build_provider", lambda args: bad_provider):
            rc = cli.main(["assets", "fetch", "--export-dir", FIXTURES,
                           "--entities", ent, "--cache", cache,
                           "--manifest", manifest, "--workers", "1",
                           "--allow-missing"])
        self.assertEqual(rc, 1)
        with open(manifest, encoding="utf-8") as f:
            rows = [json.loads(line) for line in f]
        self.assertEqual(rows[0]["state"], "DOWNLOAD_FAILED")

    def test_verify_detects_corruption(self):
        manifest = os.path.join(self.dir, "manifest.jsonl")
        cache = os.path.join(self.dir, "cache")
        with mock.patch.object(cli, "build_provider", lambda args: self._fake_provider()):
            cli.main(["assets", "fetch", "--export-dir", FIXTURES,
                      "--entities", self.entities, "--cache", cache,
                      "--manifest", manifest])
        blob_dir = os.path.join(cache, "blobs")
        victim = os.path.join(blob_dir, sorted(os.listdir(blob_dir))[0])
        with open(victim, "r+b") as f:
            f.seek(0)
            f.write(b"\x00")
        self.assertEqual(cli.main(["assets", "verify", "--cache", cache]), 1)

    def test_bad_entity_file(self):
        path = os.path.join(self.dir, "bad2.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump([{"kind": "servant"}], f)
        with self.assertRaises(ValueError):
            cli.main(["assets", "resolve", "--export-dir", FIXTURES, "--entities", path])


if __name__ == "__main__":
    unittest.main()
