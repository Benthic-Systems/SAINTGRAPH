"""SAINTGRAPH command-line entry point.

Subcommands:
  assets resolve  Resolve entity asset URLs from local nice exports (offline).
  assets fetch    Resolve, download, validate and cache assets, writing a
                  JSONL provenance manifest.
  assets verify   Re-hash every blob in the local asset cache.

Exit policy:
  - resolve: exit 1 on missing/failure states unless --allow-missing (missing only).
  - fetch:   exit 1 on download/validation/size/hash failures, and on missing
             requested assets unless --allow-missing. Manifest always records
             the per-asset state.
  - verify:  exit 1 if any cached blob is missing or hash-mismatched.

Entity input file: JSON array (or JSONL) of objects with keys
  kind    servant | equip | command_code | mystic_code | item | skill | td
  id      Atlas identifier for that kind
  field   optional extraAssets field (default per kind)
  variant optional exact variant key (e.g. "ascension:1"); default "*" = all

Examples:
  python -m saintgraph.cli assets resolve --export-dir D:\\exports --entities want.json
  python -m saintgraph.cli assets fetch --export-dir D:\\exports --entities want.json \\
      --cache .asset-cache --manifest manifest.jsonl --workers 8
  python -m saintgraph.cli assets verify --cache .asset-cache
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional

from .assets.cache import AssetCache
from .assets.fetch import Fetcher
from .assets.models import AssetState, EntityRef, ProviderResult
from .assets.provider import AtlasAssetProvider
from .assets.sources import AtlasSource

FAILURE_STATES = {AssetState.DOWNLOAD_FAILED, AssetState.INVALID_IMAGE,
                  AssetState.SIZE_MISMATCH, AssetState.HASH_MISMATCH}
MISSING_STATES = {AssetState.MISSING_ENTITY, AssetState.MISSING_FIELD,
                  AssetState.MISSING_VARIANT, AssetState.MISSING_URL}


# ---- input helpers ----
def load_entities(path: str) -> List[EntityRef]:
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if text.lstrip().startswith("["):
        raw = json.loads(text)
    else:
        raw = [json.loads(line) for line in text.splitlines() if line.strip()]
    out = []
    for i, obj in enumerate(raw):
        if not isinstance(obj, dict) or "kind" not in obj or "id" not in obj:
            raise ValueError(f"entity #{i}: needs 'kind' and 'id': {obj!r}")
        out.append(EntityRef(kind=str(obj["kind"]), id=int(obj["id"]),
                             field=obj.get("field"), variant=obj.get("variant", "*")))
    return out


def load_data_version(info_path: Optional[str]) -> Optional[int]:
    if not info_path:
        return None
    with open(info_path, encoding="utf-8") as f:
        return json.load(f).get("dataVer")


# ---- provider factory (patched by offline tests) ----
def build_provider(args: argparse.Namespace) -> AtlasAssetProvider:
    source = AtlasSource(region=args.region, export_dir=args.export_dir)
    cache = AssetCache(args.cache)
    fetcher = Fetcher()
    return AtlasAssetProvider(source, cache, fetcher, region=args.region,
                              data_version=load_data_version(args.info))


# ---- subcommands ----
def cmd_assets_resolve(args: argparse.Namespace) -> int:
    source = AtlasSource(region=args.region, export_dir=args.export_dir)
    rc = 0
    for entity in load_entities(args.entities):
        res = source.resolve(entity)
        print(json.dumps({"entity": entity.key(), "field": entity.field,
                          "variant": entity.variant, "state": res.state.value,
                          "detail": res.detail,
                          "refs": [{"variant": r.variant, "url": r.url,
                                    "className": r.className, "rarity": r.rarity}
                                   for r in res.refs]}, ensure_ascii=True))
        if res.state in FAILURE_STATES:
            rc = 1
        elif res.state in MISSING_STATES and not args.allow_missing:
            rc = 1
    return rc


def cmd_assets_fetch(args: argparse.Namespace) -> int:
    provider = build_provider(args)
    entities = load_entities(args.entities)
    counts: Dict[str, int] = {}
    failures = 0
    missing = 0
    tmp = args.manifest + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as out:
        for entity in entities:
            for result in provider.acquire(entity, workers=args.workers):
                out.write(json.dumps(provider.manifest_row(result), ensure_ascii=True) + "\n")
                counts[result.state.value] = counts.get(result.state.value, 0) + 1
                if result.state in FAILURE_STATES:
                    failures += 1
                elif result.state in MISSING_STATES:
                    missing += 1
    os.replace(tmp, args.manifest)
    summary = {"manifest": args.manifest, "counts": counts,
               "failures": failures, "missing": missing}
    print(json.dumps(summary, ensure_ascii=True, sort_keys=True))
    if failures:
        return 1
    if missing and not args.allow_missing:
        return 1
    return 0


def cmd_assets_verify(args: argparse.Namespace) -> int:
    cache = AssetCache(args.cache)
    rows = cache.verify_all()
    bad = [r for r in rows if not r["ok"]]
    for r in rows:
        print(json.dumps(r, ensure_ascii=True, sort_keys=True))
    print(json.dumps({"blobs": len(rows), "bad": len(bad)}, ensure_ascii=True))
    return 1 if bad else 0


# ---- parser ----
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="saintgraph",
                                description="SAINTGRAPH read-only account sweep toolkit")
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("assets", help="Atlas Academy asset acquisition")
    asub = a.add_subparsers(dest="assets_command", required=True)

    def common(sp):
        sp.add_argument("--entities", required=True, help="entity request file (JSON/JSONL)")
        sp.add_argument("--export-dir", required=True, help="directory with nice_*.json exports")
        sp.add_argument("--region", default="JP", help="Atlas region (default JP)")

    r = asub.add_parser("resolve", help="resolve asset URLs only (offline)")
    common(r)
    r.add_argument("--allow-missing", action="store_true",
                   help="exit 0 when entities/fields/variants are missing (default: nonzero)")
    r.set_defaults(func=cmd_assets_resolve)

    f = asub.add_parser("fetch", help="download + validate + cache + manifest")
    common(f)
    f.add_argument("--cache", required=True, help="asset cache directory")
    f.add_argument("--manifest", required=True, help="output JSONL manifest path")
    f.add_argument("--workers", type=int, default=8, help="parallel downloads (default 8)")
    f.add_argument("--info", default=None, help="optional Atlas info.json for dataVer")
    f.add_argument("--allow-missing", action="store_true",
                   help="exit 0 when requested entities/fields/variants are missing "
                        "(failures still exit nonzero; manifest records missing states)")
    f.set_defaults(func=cmd_assets_fetch)

    v = asub.add_parser("verify", help="re-hash the local asset cache")
    v.add_argument("--cache", required=True, help="asset cache directory")
    v.set_defaults(func=cmd_assets_verify)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
