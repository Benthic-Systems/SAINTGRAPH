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
from urllib.parse import urlparse

USER_AGENT = "zerosail-saintgraph-assets/1.0 (read-only static research)"
ALLOWED_HOSTS = ("static.atlasacademy.io", "assets.atlasacademy.io")


def url_allowed(url: str, allowed_hosts: Iterable[str] = ALLOWED_HOSTS) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    return parsed.scheme == "https" and parsed.hostname in set(allowed_hosts)


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Block redirects to unapproved hosts/schemes."""

    def __init__(self, allowed_hosts: Iterable[str] = ALLOWED_HOSTS):
        super().__init__()
        self.allowed_hosts = tuple(allowed_hosts)

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not url_allowed(newurl, self.allowed_hosts):
            raise urllib.error.HTTPError(
                req.full_url, code,
                f"redirect to disallowed host: {newurl}", headers, fp)
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is None and code in (301, 302, 303, 307, 308):
            raise urllib.error.HTTPError(
                req.full_url, code,
                f"redirect blocked: {newurl}", headers, fp)
        return new_req


@dataclass
class FetchResult:
    url: str
    ok: bool
    body: Optional[bytes] = None
    attempts: int = 0
    error: str = ""


def make_safe_opener(allowed_hosts: Iterable[str] = ALLOWED_HOSTS):
    return urllib.request.build_opener(_SafeRedirectHandler(tuple(allowed_hosts)))


_DEFAULT_OPENER = make_safe_opener()


def urllib_get(url: str, timeout: float = 60.0) -> bytes:
    if not url_allowed(url):
        raise ValueError(f"disallowed URL host/scheme: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with _DEFAULT_OPENER.open(req, timeout=timeout) as r:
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
