"""SAINTGRAPH asset acquisition subpackage.

Atlas Academy is the primary asset source: entity assets are resolved
exclusively through nice-export extraAssets URL references (never guessed
URL patterns), acquired with bounded parallelism, validated, stored in a
content-addressed local cache, and recorded in a provenance manifest.

Modules:
  models.py   - data models and AssetState
  validate.py - PNG magic/IHDR/size/hash validation
  cache.py    - content-addressed cache + URL index + acquisition log
  fetch.py    - bounded parallel HTTP fetching with retries
  sources.py  - AssetSource seam + AtlasSource (nice-export resolution)
  provider.py - orchestration and manifest rows
"""
from .cache import AssetCache  # noqa: F401
from .fetch import Fetcher, FetchResult  # noqa: F401
from .models import (AcquiredAsset, AssetError, AssetRef, AssetState,  # noqa: F401
                     EntityRef, ProviderResult, Resolution)
from .provider import AtlasAssetProvider  # noqa: F401
from .sources import AssetSource, AtlasSource  # noqa: F401
from .validate import ImageInfo, png_dims, sha256_hex, validate_png  # noqa: F401
