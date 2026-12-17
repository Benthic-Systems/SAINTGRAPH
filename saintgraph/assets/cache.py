"""Content-addressed local asset cache for SAINTGRAPH.

Layout under the cache root:

  index.json              url -> record (blob, bytes, sha256, dims, entity,
                          field, variant, region, dataVersion, className,
                          rarity, fetched_at)
  blobs/<sha256>.png      content-addressed bytes (shared across URLs)
  acquisition-log.jsonl   append-only provenance/failure log

The cache is local-only. It never stores credentials or account data - it
stores only files downloaded from an approved static asset source.
"""
from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, List, Optional

INDEX_VERSION = 1


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class AssetCache:
    def __init__(self, root: str):
        self.root = os.path.abspath(root)
        self.blob_dir = os.path.join(self.root, "blobs")
        self.index_path = os.path.join(self.root, "index.json")
        self.log_path = os.path.join(self.root, "acquisition-log.jsonl")
        os.makedirs(self.blob_dir, exist_ok=True)
        self.index: Dict[str, Dict[str, Any]] = {}
        if os.path.exists(self.index_path):
            with open(self.index_path, encoding="utf-8") as f:
                data = json.load(f)
            if data.get("version") != INDEX_VERSION:
                raise ValueError(f"unsupported cache index version {data.get('version')}")
            self.index = data.get("urls", {})

    # ---- lookup ----
    def lookup(self, url: str) -> Optional[Dict[str, Any]]:
        """Return the record for url if the blob is present and size-valid."""
        rec = self.index.get(url)
        if not rec:
            return None
        path = self.blob_path(rec["blob"])
        if not os.path.exists(path):
            return None
        if os.path.getsize(path) != rec["bytes"]:
            return None
        return rec

    def lookup_sha256(self, sha256: str) -> Optional[Dict[str, Any]]:
        """Return any record whose blob has this content hash."""
        for rec in self.index.values():
            if rec.get("sha256") == sha256.upper():
                return rec
        return None

    def blob_path(self, blob: str) -> str:
        return os.path.join(self.blob_dir, blob)

    # ---- store ----
    def put(self, url: str, meta: Dict[str, Any], body: bytes, info) -> Dict[str, Any]:
        """Store validated bytes; dedupe by content hash. Returns the record."""
        blob = info.sha256 + ".png"
        path = self.blob_path(blob)
        if not os.path.exists(path):
            tmp = path + ".tmp"
            with open(tmp, "wb") as f:
                f.write(body)
            os.replace(tmp, path)
        rec = {
            "url": url,
            "blob": blob,
            "bytes": info.bytes,
            "sha256": info.sha256,
            "dims": list(info.dims),
            "region": meta.get("region"),
            "dataVersion": meta.get("dataVersion"),
            "entity": meta.get("entity"),
            "field": meta.get("field"),
            "variant": meta.get("variant"),
            "className": meta.get("className"),
            "rarity": meta.get("rarity"),
            "fetched_at": utc_now(),
        }
        self.index[url] = rec
        return rec

    def log(self, line: Dict[str, Any]) -> None:
        line = {"ts": utc_now(), **line}
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=True) + "\n")

    def flush(self) -> None:
        tmp = self.index_path + ".tmp"
        payload = {"version": INDEX_VERSION, "urls": self.index}
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=True, indent=1, sort_keys=True)
        os.replace(tmp, self.index_path)

    # ---- integrity ----
    def verify_all(self) -> List[Dict[str, Any]]:
        """Re-hash every unique blob; report per-blob status (no silent drop)."""
        from .validate import sha256_hex
        seen: Dict[str, List[str]] = {}
        for url, rec in self.index.items():
            seen.setdefault(rec["blob"], []).append(url)
        out = []
        for blob, urls in sorted(seen.items()):
            path = self.blob_path(blob)
            rec = {"blob": blob, "urls": urls, "exists": os.path.exists(path)}
            if rec["exists"]:
                with open(path, "rb") as f:
                    body = f.read()
                got = sha256_hex(body)
                rec.update({"bytes": len(body), "sha256": got,
                            "ok": got + ".png" == blob})
            else:
                rec["ok"] = False
            out.append(rec)
        return out
