"""Data models for the SAINTGRAPH asset provider (pure data, no I/O)."""
from __future__ import annotations

import dataclasses
from enum import Enum
from typing import List, Optional, Tuple


class AssetState(str, Enum):
    """Terminal state of one asset acquisition attempt.

    MISSING_* states mean the asset could not be RESOLVED (nothing was
    requested). FAILED/INVALID states mean a resolved asset could not be
    ACQUIRED or VALIDATED. No state ever implies substitution of a
    different image.
    """

    OK = "OK"
    CACHE_HIT = "CACHE_HIT"
    MISSING_ENTITY = "MISSING_ENTITY"
    MISSING_FIELD = "MISSING_FIELD"
    MISSING_VARIANT = "MISSING_VARIANT"
    MISSING_URL = "MISSING_URL"
    DOWNLOAD_FAILED = "DOWNLOAD_FAILED"
    INVALID_IMAGE = "INVALID_IMAGE"
    SIZE_MISMATCH = "SIZE_MISMATCH"
    HASH_MISMATCH = "HASH_MISMATCH"


class AssetError(Exception):
    """Validation/transport error carrying its AssetState."""

    def __init__(self, state: AssetState, message: str):
        super().__init__(message)
        self.state = state


@dataclasses.dataclass(frozen=True)
class EntityRef:
    """An entity whose asset is wanted.

    kind: servant | equip | command_code | mystic_code | item | skill | td
    id:   Atlas identifier for that kind (svtId, equip id, command code id,
          mystic code id, item id, skill id, NP id)
    field: extraAssets field name (e.g. "faces"); None selects the kind's
           default field
    variant: "*" for every variant, or an exact variant key such as
             "ascension:1" / "costume:403730" / "equip:9300010"
    """

    kind: str
    id: int
    field: Optional[str] = None
    variant: str = "*"

    def key(self) -> str:
        return f"{self.kind}:{self.id}"


@dataclasses.dataclass(frozen=True)
class AssetRef:
    """One resolved asset URL with its provenance."""

    entity: EntityRef
    field: str
    variant: str
    url: str
    className: Optional[str] = None
    rarity: Optional[int] = None


@dataclasses.dataclass
class AcquiredAsset:
    """A validated, cached asset file."""

    ref: AssetRef
    path: str
    blob: str
    sha256: str
    bytes: int
    dims: Tuple[int, int]
    region: str
    dataVersion: Optional[int]
    fetched_at: str


@dataclasses.dataclass
class ProviderResult:
    """Outcome for one AssetRef (or one unresolved entity)."""

    state: AssetState
    entity: Optional[EntityRef] = None
    asset: Optional[AssetRef] = None
    acquired: Optional[AcquiredAsset] = None
    attempts: int = 0
    error: str = ""
    detail: str = ""

    @property
    def ok(self) -> bool:
        return self.state in (AssetState.OK, AssetState.CACHE_HIT)


@dataclasses.dataclass
class Resolution:
    """Result of resolving an EntityRef against a source."""

    state: AssetState
    refs: List[AssetRef] = dataclasses.field(default_factory=list)
    detail: str = ""
