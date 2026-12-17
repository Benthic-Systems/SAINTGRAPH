"""Offline tests for saintgraph.assets.provider + fetch (no network)."""
import os
import tempfile
import unittest

from saintgraph.assets.cache import AssetCache
from saintgraph.assets.fetch import Fetcher
from saintgraph.assets.models import AssetRef, AssetState, EntityRef
from saintgraph.assets.provider import AtlasAssetProvider
from saintgraph.assets.sources import AtlasSource, flatten_extra_assets
import json
from tests.asset_helpers import FakeTransport, make_png

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def load(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return json.load(f)


class ProviderTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.servant = load("nice_servant.json")[0]
        self.face_urls = list(flatten_extra_assets(self.servant["extraAssets"]["faces"]).values())

    def tearDown(self):
        self.tmp.cleanup()

    def make_provider(self, transport, export_dir=FIXTURES, data_version=2744):
        cache = AssetCache(os.path.join(self.tmp.name, "cache"))
        fetcher = Fetcher(transport=transport, retries=3, backoff_s=0.0, sleep=lambda s: None)
        source = AtlasSource(export_dir=export_dir)
        return AtlasAssetProvider(source, cache, fetcher, region="JP", data_version=data_version)


class TestProvider(ProviderTestBase):
    def test_acquire_ok_then_cache_hit(self):
        transport = FakeTransport({u: make_png(128, 128) for u in self.face_urls})
        p = self.make_provider(transport)
        results = p.acquire(EntityRef("servant", 403700, "faces"), workers=4)
        self.assertEqual(len(results), len(self.face_urls))
        self.assertTrue(all(r.state is AssetState.OK for r in results))
        self.assertEqual(len(transport.calls), len(self.face_urls))
        # second pass: everything from cache, no new transport calls
        results2 = p.acquire(EntityRef("servant", 403700, "faces"), workers=4)
        self.assertTrue(all(r.state is AssetState.CACHE_HIT for r in results2))
        self.assertEqual(len(transport.calls), len(self.face_urls))
        self.assertTrue(all(r.acquired and r.acquired.dims == (128, 128) for r in results2))

    def test_manifest_row_fields(self):
        transport = FakeTransport({u: make_png(64, 64) for u in self.face_urls})
        p = self.make_provider(transport)
        r = p.acquire(EntityRef("servant", 403700, "faces"), workers=2)[0]
        row = p.manifest_row(r)
        for key in ("entity", "kind", "id", "field", "variant", "state", "url",
                    "sha256", "bytes", "dims", "region", "dataVersion", "blob",
                    "attempts", "error"):
            self.assertIn(key, row)
        self.assertEqual(row["entity"], "servant:403700")
        self.assertEqual(row["kind"], "servant")
        self.assertEqual(row["region"], "JP")
        self.assertEqual(row["dataVersion"], 2744)
        self.assertEqual(row["state"], "OK")
        self.assertEqual(row["dims"], [64, 64])

    def test_duplicate_prevention_same_bytes(self):
        body = make_png(8, 8)
        transport = FakeTransport({u: body for u in self.face_urls})
        p = self.make_provider(transport)
        results = p.acquire(EntityRef("servant", 403700, "faces"), workers=4)
        self.assertTrue(all(r.ok for r in results))
        blobs = os.listdir(p.cache.blob_dir)
        self.assertEqual(len(blobs), 1)  # one blob for identical content
        self.assertEqual(len(p.cache.index), len(self.face_urls))  # one index entry per URL

    def test_retry_then_success(self):
        url = self.face_urls[0]
        bodies = {u: make_png(4, 4) for u in self.face_urls}
        bodies[url] = [RuntimeError("transient"), make_png(4, 4)]
        transport = FakeTransport(bodies)
        p = self.make_provider(transport)
        results = p.acquire(EntityRef("servant", 403700, "faces"), workers=2)
        retried = [r for r in results if r.asset and r.asset.url == url][0]
        self.assertEqual(retried.state, AssetState.OK)
        self.assertEqual(retried.attempts, 2)

    def test_permanent_failure_recorded_not_cached(self):
        url = self.face_urls[0]
        bodies = {u: make_png(4, 4) for u in self.face_urls}
        bodies[url] = RuntimeError("down")
        transport = FakeTransport(bodies)
        p = self.make_provider(transport)
        results = p.acquire(EntityRef("servant", 403700, "faces"), workers=2)
        failed = [r for r in results if r.asset and r.asset.url == url][0]
        self.assertEqual(failed.state, AssetState.DOWNLOAD_FAILED)
        self.assertEqual(failed.attempts, 3)
        self.assertNotIn(url, p.cache.index)
        # no substitution: every result references a requested URL only
        self.assertTrue(all(r.asset.url in self.face_urls for r in results if r.asset))

    def test_invalid_png_rejected_not_cached(self):
        url = self.face_urls[0]
        bodies = {u: make_png(4, 4) for u in self.face_urls}
        bodies[url] = b"not a png"
        transport = FakeTransport(bodies)
        p = self.make_provider(transport)
        results = p.acquire(EntityRef("servant", 403700, "faces"), workers=2)
        bad = [r for r in results if r.asset and r.asset.url == url][0]
        self.assertEqual(bad.state, AssetState.INVALID_IMAGE)
        self.assertNotIn(url, p.cache.index)

    def test_missing_entity_yields_single_missing_result(self):
        transport = FakeTransport({})
        p = self.make_provider(transport)
        results = p.acquire(EntityRef("servant", 999999999))
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].state, AssetState.MISSING_ENTITY)
        self.assertEqual(results[0].entity, EntityRef("servant", 999999999))
        self.assertEqual(transport.calls, [])

    def test_missing_variant_no_substitution(self):
        transport = FakeTransport({})
        p = self.make_provider(transport)
        results = p.acquire(EntityRef("servant", 403700, "faces", "ascension:99"))
        self.assertEqual([r.state for r in results], [AssetState.MISSING_VARIANT])
        self.assertEqual(transport.calls, [])

    def test_acquisition_log_written(self):
        transport = FakeTransport({u: make_png(2, 2) for u in self.face_urls})
        p = self.make_provider(transport)
        p.acquire(EntityRef("servant", 403700, "faces"), workers=2)
        self.assertTrue(os.path.exists(p.cache.log_path))
        with open(p.cache.log_path, encoding="utf-8") as f:
            lines = [json.loads(line) for line in f]
        self.assertEqual(len(lines), len(self.face_urls))
        self.assertTrue(all(line["state"] in ("OK", "CACHE_HIT") for line in lines))

    def test_duplicate_url_refs_get_distinct_attributed_results(self):
        shared_url = "https://static.atlasacademy.io/JP/Faces/f_shared.png"
        body = make_png(16, 16)
        transport = FakeTransport({shared_url: body})
        p = self.make_provider(transport)
        refs = [
            AssetRef(entity=EntityRef("servant", 100100, "faces"), field="faces",
                     variant="ascension:1", url=shared_url),
            AssetRef(entity=EntityRef("equip", 200200, "equipFace"), field="equipFace",
                     variant="equip:200200", url=shared_url),
        ]
        results = p.acquire_refs(refs, workers=2)
        # one result per input ref, original order preserved
        self.assertEqual(len(results), 2)
        self.assertEqual([r.asset for r in results], refs)
        # network fetch deduped by URL
        self.assertEqual(transport.calls, [shared_url])
        # each result attributed to its own entity/ref
        self.assertEqual(results[0].entity, EntityRef("servant", 100100, "faces"))
        self.assertEqual(results[0].asset, refs[0])
        self.assertEqual(results[1].entity, EntityRef("equip", 200200, "equipFace"))
        self.assertEqual(results[1].asset, refs[1])
        # both OK, same content, no cross-attribution inside acquired
        self.assertTrue(all(r.ok for r in results))
        self.assertEqual(results[0].acquired.sha256, results[1].acquired.sha256)
        self.assertEqual(results[0].acquired.ref, refs[0])
        self.assertEqual(results[1].acquired.ref, refs[1])
        # one blob/index entry for the shared URL
        self.assertEqual(len(os.listdir(p.cache.blob_dir)), 1)
        self.assertEqual(len(p.cache.index), 1)


class TestFetcher(ProviderTestBase):
    def test_fetch_many_dedupes_urls(self):
        transport = FakeTransport({u: make_png() for u in self.face_urls})
        f = Fetcher(transport=transport, backoff_s=0.0, sleep=lambda s: None)
        out = f.fetch_many(self.face_urls + self.face_urls, workers=4)
        self.assertEqual(len(out), len(self.face_urls))
        self.assertEqual(sorted(transport.calls), sorted(self.face_urls))


if __name__ == "__main__":
    unittest.main()
