"""Offline tests for saintgraph.assets.sources (AtlasSource resolution).

Uses trimmed real Atlas responses from tests/fixtures - no network.
"""
import json
import os
import unittest

from saintgraph.assets.models import AssetState, EntityRef
from saintgraph.assets.sources import AtlasSource, flatten_extra_assets

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def load(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return json.load(f)


class TestAtlasSource(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = AtlasSource(export_dir=FIXTURES)
        cls.servant = load("nice_servant.json")[0]
        cls.equip = load("nice_equip.json")[0]
        cls.item = load("nice_item.json")[0]
        cls.cc = load("nice_command_code.json")[0]
        cls.mc = load("nice_mystic_code.json")[0]

    def test_flatten_extra_assets(self):
        block = self.servant["extraAssets"]["faces"]
        flat = flatten_extra_assets(block)
        expected = set()
        for kind, items in block.items():
            for key in items:
                expected.add(f"{kind}:{key}")
        self.assertEqual(set(flat), expected)
        self.assertEqual(flatten_extra_assets({}), {})
        self.assertEqual(flatten_extra_assets(None), {})

    def test_servant_faces_all_variants(self):
        res = self.source.resolve(EntityRef("servant", 403700, "faces"))
        self.assertEqual(res.state, AssetState.OK)
        expected = flatten_extra_assets(self.servant["extraAssets"]["faces"])
        self.assertEqual({r.variant: r.url for r in res.refs}, expected)
        # deterministic order: ascension first, numeric ascending
        variants = [r.variant for r in res.refs]
        self.assertEqual(variants, sorted(variants, key=lambda v: (v.split(":")[0], int(v.split(":")[1]))))
        self.assertEqual(res.refs[0].className, "rider")
        self.assertEqual(res.refs[0].rarity, 5)

    def test_servant_exact_variant(self):
        res = self.source.resolve(EntityRef("servant", 403700, "faces", "ascension:2"))
        self.assertEqual(res.state, AssetState.OK)
        self.assertEqual(len(res.refs), 1)
        self.assertEqual(res.refs[0].url, self.servant["extraAssets"]["faces"]["ascension"]["2"])

    def test_servant_missing_variant(self):
        res = self.source.resolve(EntityRef("servant", 403700, "faces", "ascension:99"))
        self.assertEqual(res.state, AssetState.MISSING_VARIANT)
        self.assertEqual(res.refs, [])

    def test_servant_missing_field(self):
        res = self.source.resolve(EntityRef("servant", 403700, "charaGraphEx"))
        self.assertEqual(res.state, AssetState.MISSING_FIELD)

    def test_servant_unknown_field(self):
        res = self.source.resolve(EntityRef("servant", 403700, "noSuchField"))
        self.assertEqual(res.state, AssetState.MISSING_FIELD)

    def test_unknown_entity(self):
        res = self.source.resolve(EntityRef("servant", 999999999))
        self.assertEqual(res.state, AssetState.MISSING_ENTITY)

    def test_unknown_kind(self):
        res = self.source.resolve(EntityRef("beast", 1))
        self.assertEqual(res.state, AssetState.MISSING_ENTITY)

    def test_equip_face(self):
        res = self.source.resolve(EntityRef("equip", 9300010))
        self.assertEqual(res.state, AssetState.OK)
        self.assertEqual(len(res.refs), 1)
        self.assertEqual(res.refs[0].field, "equipFace")
        url = self.equip["extraAssets"]["equipFace"]["equip"]["9300010"]
        self.assertEqual(res.refs[0].url, url)

    def test_item_icon(self):
        res = self.source.resolve(EntityRef("item", 1))
        self.assertEqual(res.state, AssetState.OK)
        self.assertEqual(res.refs[0].variant, "default")
        self.assertEqual(res.refs[0].url, self.item["icon"])

    def test_command_code_face(self):
        res = self.source.resolve(EntityRef("command_code", self.cc["id"]))
        self.assertEqual(res.state, AssetState.OK)
        self.assertEqual(res.refs[0].url, self.cc["extraAssets"]["faces"]["cc"]["8400010"])

    def test_mystic_code_master_face(self):
        res = self.source.resolve(EntityRef("mystic_code", 1))
        self.assertEqual(res.state, AssetState.OK)
        self.assertEqual({r.variant for r in res.refs}, {"male", "female"})

    def test_skill_and_np_embedded_in_servant(self):
        skill = self.servant["skills"][0]
        res = self.source.resolve(EntityRef("skill", skill["id"]))
        self.assertEqual(res.state, AssetState.OK)
        self.assertEqual(res.refs[0].url, skill["icon"])
        np_ = self.servant["noblePhantasms"][0]
        res = self.source.resolve(EntityRef("td", np_["id"]))
        self.assertEqual(res.state, AssetState.OK)
        self.assertEqual(res.refs[0].url, np_["icon"])

    def test_disallowed_host_rejected(self):
        src = AtlasSource(export_dir=FIXTURES, allowed_hosts=("example.invalid",))
        res = src.resolve(EntityRef("servant", 403700, "faces"))
        self.assertEqual(res.state, AssetState.MISSING_URL)
        self.assertIn("allowlist", res.detail)


if __name__ == "__main__":
    unittest.main()
