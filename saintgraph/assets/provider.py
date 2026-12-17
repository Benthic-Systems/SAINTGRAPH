"""Atlas asset provider orchestration for SAINTGRAPH.

Flow per requested entity:
  resolve (source) -> cache lookup per URL -> bounded parallel fetch for
  misses -> validate (PNG magic/IHDR/size/hash) -> content-addressed store
  -> provenance record.

Every attempt yields exactly one ProviderResult; failures are recorded with
their state, never retried into a different asset and never substituted.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

from .cache import AssetCache
from .fetch import Fetcher, FetchResult
from .models import (AcquiredAsset, AssetError, AssetRef, AssetState, EntityRef,
                     ProviderResult, Resolution)
from .sources import AssetSource
from .validate import validate_png


class AtlasAssetProvider:
    """Source + cache + fetcher composition (source is any AssetSource)."""

    def __init__(self, source: AssetSource, cache: AssetCache, fetcher: Fetcher,
                 region: str = "JP", data_version: Optional[int] = None):
        self.source = source
        self.cache = cache
        self.fetcher = fetcher
        self.region = region
        self.data_version = data_version

    # ---- resolution ----
    def resolve(self, entity: EntityRef) -> Resolution:
        return self.source.resolve(entity)

    # ---- acquisition ----
    def acquire(self, entity: EntityRef, workers: int = 8) -> List[ProviderResult]:
        res = self.resolve(entity)
        if res.state is not AssetState.OK:
            out = [ProviderResult(state=res.state, entity=entity, detail=res.detail)]
            for r in out:
                self._log_result(r)
            return out
        return self.acquire_refs(res.refs, workers=workers)

    def acquire_refs(self, refs: Iterable[AssetRef], workers: int = 8) -> List[ProviderResult]:
        refs = list(refs)
        results: Dict[str, ProviderResult] = {}
        pending: List[AssetRef] = []
        # 1) cache first
        for ref in refs:
            rec = self.cache.lookup(ref.url)
            if rec is not None:
                results[ref.url] = ProviderResult(
                    state=AssetState.CACHE_HIT, entity=ref.entity, asset=ref,
                    acquired=self._acquired_from_record(ref, rec))
            else:
                pending.append(ref)
        # 2) network for misses (deduplicated by URL inside fetch_many)
        fetched: Dict[str, FetchResult] = {}
        if pending:
            fetched = self.fetcher.fetch_many([r.url for r in pending], workers=workers)
        for ref in pending:
            results[ref.url] = self._process(ref, fetched[ref.url])
        self.cache.flush()
        out = [results[r.url] for r in refs]
        for r in out:
            self._log_result(r)
        return out

    def acquire_many(self, entities: Iterable[EntityRef], workers: int = 8) -> List[ProviderResult]:
        out: List[ProviderResult] = []
        for entity in entities:
            out.extend(self.acquire(entity, workers=workers))
        return out

    # ---- internals ----
    def _acquired_from_record(self, ref: AssetRef, rec: Dict[str, Any]) -> AcquiredAsset:
        return AcquiredAsset(
            ref=ref, path=self.cache.blob_path(rec["blob"]), blob=rec["blob"],
            sha256=rec["sha256"], bytes=rec["bytes"], dims=tuple(rec["dims"]),
            region=rec.get("region") or self.region,
            dataVersion=rec.get("dataVersion", self.data_version),
            fetched_at=rec.get("fetched_at", ""))

    def _process(self, ref: AssetRef, fr: FetchResult) -> ProviderResult:
        if not fr.ok:
            return ProviderResult(state=AssetState.DOWNLOAD_FAILED, entity=ref.entity,
                                  asset=ref, attempts=fr.attempts, error=fr.error)
        try:
            info = validate_png(fr.body)
        except AssetError as e:
            return ProviderResult(state=e.state, entity=ref.entity, asset=ref,
                                  attempts=fr.attempts, error=str(e))
        meta = {"region": self.region, "dataVersion": self.data_version,
                "entity": ref.entity.key(), "field": ref.field,
                "variant": ref.variant, "className": ref.className,
                "rarity": ref.rarity}
        rec = self.cache.put(ref.url, meta, fr.body, info)
        acquired = self._acquired_from_record(ref, rec)
        return ProviderResult(state=AssetState.OK, entity=ref.entity, asset=ref,
                              acquired=acquired, attempts=fr.attempts)

    def _log_result(self, r: ProviderResult) -> None:
        self.cache.log({
            "state": r.state.value,
            "entity": r.entity.key() if r.entity else None,
            "field": r.asset.field if r.asset else None,
            "variant": r.asset.variant if r.asset else None,
            "url": r.asset.url if r.asset else None,
            "blob": r.acquired.blob if r.acquired else None,
            "sha256": r.acquired.sha256 if r.acquired else None,
            "attempts": r.attempts,
            "error": r.error or None,
            "detail": r.detail or None,
        })

    # ---- manifest ----
    def manifest_row(self, r: ProviderResult) -> Dict[str, Any]:
        ref, acq = r.asset, r.acquired
        return {
            "entity": r.entity.key() if r.entity else None,
            "kind": r.entity.kind if r.entity else None,
            "id": r.entity.id if r.entity else None,
            "field": ref.field if ref else None,
            "variant": ref.variant if ref else None,
            "state": r.state.value,
            "url": ref.url if ref else None,
            "sha256": acq.sha256 if acq else None,
            "bytes": acq.bytes if acq else None,
            "dims": list(acq.dims) if acq else None,
            "region": acq.region if acq else self.region,
            "dataVersion": acq.dataVersion if acq else self.data_version,
            "blob": acq.blob if acq else None,
            "attempts": r.attempts,
            "error": r.error or None,
            "detail": r.detail or None,
        }
