"""Asset sources for SAINTGRAPH.

AssetSource is the abstract seam: a source answers "which asset URLs exist
for this entity?" without touching the network or the cache. AtlasSource
resolves exclusively through nice-export extraAssets URL references - URLs
are read from data, never constructed from patterns.

Adding another source later (e.g. a fallback extractor) means implementing
AssetSource and registering it with the provider; nothing else changes.
"""
from __future__ import annotations

import json
import os
from typing import Any, Callable, Dict, Iterable, List, Optional
from urllib.parse import urlparse

from .models import AssetRef, AssetState, EntityRef, Resolution

ALLOWED_HOSTS = ("static.atlasacademy.io", "assets.atlasacademy.io")

# kind -> (default extraAssets field, export file, API endpoint)
KIND_DEFAULTS: Dict[str, Dict[str, str]] = {
    "servant": {"field": "faces", "export": "nice_servant.json", "api": "servant"},
    "equip": {"field": "equipFace", "export": "nice_equip.json", "api": "equip"},
    "command_code": {"field": "faces", "export": "nice_command_code.json", "api": "CC"},
    "mystic_code": {"field": "masterFace", "export": "nice_mystic_code.json", "api": "MC"},
    "item": {"field": "icon", "export": "nice_item.json", "api": "item"},
    # skills and NPs are embedded inside servant responses
    "skill": {"field": "icon", "export": None, "api": None},
    "td": {"field": "icon", "export": None, "api": None},
}

# fields whose value is a single URL string instead of an ExtraAssetsUrl map
SINGLE_URL_FIELDS = ("icon", "face")


class AssetSource:
    """Abstract asset source seam."""

    name = "abstract"

    def resolve(self, entity: EntityRef) -> Resolution:  # pragma: no cover - interface
        raise NotImplementedError


def _variant_sort_key(variant: str):
    kind, _, key = variant.partition(":")
    try:
        return (kind, 0, int(key), variant)
    except ValueError:
        return (kind, 1, 0, variant)


def flatten_extra_assets(block: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """ExtraAssetsUrl map -> {variant_key: url}.

    Handles both shapes seen in real responses:
      nested   {"ascension": {"1": url}}   -> "ascension:1"
      flat     {"male": url}              -> "male"

    Only non-empty string URLs are returned; other structures are skipped
    rather than guessed at.
    """
    out: Dict[str, str] = {}
    if not isinstance(block, dict):
        return out
    for kind, items in block.items():
        if isinstance(items, str):
            if items:
                out[kind] = items
        elif isinstance(items, dict):
            for key, url in items.items():
                if isinstance(url, str) and url:
                    out[f"{kind}:{key}"] = url
    return out


def _url_allowed(url: str, allowed_hosts: Iterable[str]) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    return parsed.scheme == "https" and parsed.hostname in set(allowed_hosts)


class AtlasSource(AssetSource):
    """Resolve asset URLs from Atlas Academy nice exports (offline) or API."""

    name = "atlas"

    def __init__(self, region: str = "JP", export_dir: Optional[str] = None,
                 api_get: Optional[Callable[[str, str, int], Dict[str, Any]]] = None,
                 allowed_hosts: Iterable[str] = ALLOWED_HOSTS):
        self.region = region
        self.export_dir = export_dir
        self.api_get = api_get
        self.allowed_hosts = tuple(allowed_hosts)
        self._indexes: Dict[str, Dict[int, Dict[str, Any]]] = {}
        self._loaded: Dict[str, bool] = {}

    # ---- export loading (lazy, per kind) ----
    def _load(self, kind: str) -> None:
        if self._loaded.get(kind):
            return
        idx: Dict[int, Dict[str, Any]] = {}
        spec = KIND_DEFAULTS[kind]
        if kind in ("skill", "td"):
            # embedded in servants: build from the servant export once
            self._load("servant")
            pool = self._indexes["servant"].values()
            for svt in pool:
                coll = svt.get("skills") if kind == "skill" else svt.get("noblePhantasms")
                for obj in coll or []:
                    idx.setdefault(obj.get("id"), obj)
        elif self.export_dir:
            path = os.path.join(self.export_dir, spec["export"])
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                for obj in data:
                    if isinstance(obj, dict) and isinstance(obj.get("id"), int):
                        idx[obj["id"]] = obj
        self._indexes[kind] = idx
        self._loaded[kind] = True

    def _get_entity(self, kind: str, entity_id: int) -> Optional[Dict[str, Any]]:
        self._load(kind)
        obj = self._indexes[kind].get(entity_id)
        if obj is None and self.api_get is not None and KIND_DEFAULTS[kind]["api"]:
            obj = self.api_get(self.region, KIND_DEFAULTS[kind]["api"], entity_id)
            if isinstance(obj, dict) and isinstance(obj.get("id"), int):
                self._indexes[kind][entity_id] = obj
        return obj

    # ---- resolution ----
    def resolve(self, entity: EntityRef) -> Resolution:
        if entity.kind not in KIND_DEFAULTS:
            return Resolution(AssetState.MISSING_ENTITY,
                              detail=f"unknown entity kind {entity.kind!r}")
        obj = self._get_entity(entity.kind, entity.id)
        if obj is None:
            return Resolution(AssetState.MISSING_ENTITY,
                              detail=f"{entity.kind} {entity.id} not found in source")
        field = entity.field or KIND_DEFAULTS[entity.kind]["field"]
        base = {"className": obj.get("className"), "rarity": obj.get("rarity")}

        if field in SINGLE_URL_FIELDS:
            if field not in obj:
                return Resolution(AssetState.MISSING_FIELD,
                                  detail=f"field {field!r} absent on {entity.key()}")
            url = obj.get(field)
            if not url:
                return Resolution(AssetState.MISSING_URL,
                                  detail=f"field {field!r} empty on {entity.key()}")
            if not _url_allowed(url, self.allowed_hosts):
                return Resolution(AssetState.MISSING_URL,
                                  detail=f"disallowed URL host/scheme for {entity.key()}")
            return Resolution(AssetState.OK, [AssetRef(
                entity=entity, field=field, variant="default", url=url, **base)])

        block = (obj.get("extraAssets") or {}).get(field)
        if block is None:
            return Resolution(AssetState.MISSING_FIELD,
                              detail=f"extraAssets field {field!r} absent on {entity.key()}")
        variants = flatten_extra_assets(block)
        if not variants:
            return Resolution(AssetState.MISSING_FIELD,
                              detail=f"extraAssets field {field!r} present but empty on {entity.key()}")
        if entity.variant != "*":
            variants = {k: v for k, v in variants.items() if k == entity.variant}
            if not variants:
                return Resolution(AssetState.MISSING_VARIANT,
                                  detail=f"variant {entity.variant!r} absent on {entity.key()}")
        refs: List[AssetRef] = []
        rejected = 0
        for variant in sorted(variants, key=_variant_sort_key):
            url = variants[variant]
            if not _url_allowed(url, self.allowed_hosts):
                rejected += 1
                continue
            refs.append(AssetRef(entity=entity, field=field, variant=variant,
                                 url=url, **base))
        if not refs:
            return Resolution(AssetState.MISSING_URL,
                              detail=(f"{rejected} URL(s) rejected by host/scheme "
                                      f"allowlist for {entity.key()}"))
        return Resolution(AssetState.OK, refs,
                          detail=f"{len(refs)} variant(s) resolved")
