"""Bounded parallel HTTP fetching with retries for SAINTGRAPH.

The transport is injectable so offline tests can run the whole provider
without any network access. The default transport is urllib (read-only GET).
"""
from __future__ import annotations

import concurrent.futures
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, Optional

USER_AGENT = "zerosail-saintgraph-assets/1.0 (read-only static research)"


@dataclass
class FetchResult:
    url: str
    ok: bool
    body: Optional[bytes] = None
    attempts: int = 0
    error: str = ""


def urllib_get(url: str, timeout: float = 60.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if r.status != 200:
            raise urllib.error.HTTPError(url, r.status, "unexpected status", r.headers, None)
        return r.read()


class Fetcher:
    """Bounded parallel fetcher with bounded retries and backoff."""

    def __init__(self, transport: Callable[[str], bytes] = urllib_get,
                 retries: int = 3, backoff_s: float = 0.1,
                 max_backoff_s: float = 8.0, sleep: Callable[[float], None] = time.sleep):
        self.transport = transport
        self.retries = retries
        self.backoff_s = backoff_s
        self.max_backoff_s = max_backoff_s
        self._sleep = sleep

    def fetch(self, url: str) -> FetchResult:
        last = ""
        for attempt in range(1, self.retries + 1):
            try:
                return FetchResult(url=url, ok=True,
                                   body=self.transport(url), attempts=attempt)
            except Exception as e:  # noqa: BLE001 - recorded, never swallowed
                last = f"{type(e).__name__}: {e}"
                if attempt < self.retries:
                    self._sleep(min(self.backoff_s * (2 ** (attempt - 1)),
                                    self.max_backoff_s))
        return FetchResult(url=url, ok=False, attempts=self.retries, error=last)

    def fetch_many(self, urls: Iterable[str], workers: int = 8) -> Dict[str, FetchResult]:
        urls = list(dict.fromkeys(urls))
        out: Dict[str, FetchResult] = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
            futs = {ex.submit(self.fetch, u): u for u in urls}
            for fut in concurrent.futures.as_completed(futs):
                res = fut.result()
                out[res.url] = res
        return out
