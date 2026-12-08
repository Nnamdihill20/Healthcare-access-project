"""
HTTP access with an on-disk cache.

Public health-data APIs are rate-limited and slow compared with the
algorithms, so every GET is cached on disk (``<repo>/.cache/http``) for a
configurable time. Re-running a search or a report figure then costs no
network traffic, and results stay reproducible within the cache window.

Author: Ian DeGonia
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Mapping, Optional

import requests

# Responses are cached under <repo>/.cache/http (git-ignored).
CACHE_DIR = Path(__file__).resolve().parents[3] / ".cache" / "http"
DEFAULT_TTL_S = 7 * 24 * 3600          # provider directories change slowly
TIMEOUT_S = 20
# Public APIs ask clients to identify themselves; a default python-requests
# agent is more likely to be throttled.
USER_AGENT = "HealthcareAccessProject/0.1 (student project)"


class SourceError(RuntimeError):
    """A data source could not be reached or returned an unusable response."""


def _key(method: str, url: str, params: Optional[Mapping], body: Any) -> Path:
    """Cache file for a request. The request is serialized with sorted keys
    and hashed, so the same request always maps to the same file."""
    raw = json.dumps([method, url, sorted((params or {}).items()), body],
                     sort_keys=True, default=str)
    return CACHE_DIR / (hashlib.sha256(raw.encode()).hexdigest() + ".json")


def _read_cache(path: Path, ttl_s: float) -> Optional[Any]:
    try:
        if time.time() - path.stat().st_mtime <= ttl_s:
            return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    return None


def _write_cache(path: Path, data: Any) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        pass                            # caching is an optimization, never fatal


def request_json(url: str, params: Optional[Mapping[str, Any]] = None, *,
                 method: str = "GET", json_body: Any = None,
                 headers: Optional[Mapping[str, str]] = None,
                 ttl_s: float = DEFAULT_TTL_S, retries: int = 2) -> Any:
    """Fetch JSON, using the cache when fresh. Raises SourceError on failure."""
    # Serve from the cache when there is a fresh enough copy.
    path = _key(method, url, params, json_body)
    cached = _read_cache(path, ttl_s)
    if cached is not None:
        return cached

    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json, application/fhir+json"}
    hdrs.update(headers or {})
    last_err: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            resp = requests.request(method, url, params=params, json=json_body,
                                    headers=hdrs, timeout=TIMEOUT_S)
        except requests.RequestException as err:      # timeout, DNS, refused connection
            last_err = err
        else:
            # 429 (rate limited) and 5xx (server trouble) can clear up on their
            # own, so those are retried. Any other 4xx means the request itself
            # is wrong and will fail the same way every time, so stop at once.
            if resp.status_code == 429 or resp.status_code >= 500:
                last_err = SourceError(f"HTTP {resp.status_code}")
            elif resp.status_code >= 400:
                raise SourceError(f"{url}: HTTP {resp.status_code}")
            else:
                try:
                    data = resp.json()
                except ValueError as err:              # answered, but not with JSON
                    raise SourceError(f"{url}: response was not JSON") from err
                _write_cache(path, data)
                return data
        if attempt < retries:
            time.sleep(0.5 * 2 ** attempt)             # wait 0.5 s, then 1 s, between tries
    raise SourceError(f"{url}: {last_err}") from last_err


def post_file(url: str, files: Mapping[str, Any], data: Mapping[str, str],
              ttl_s: float = DEFAULT_TTL_S, cache_body: Any = None) -> str:
    """Multipart POST returning text (used by the Census batch geocoder).

    The cache key is ``cache_body`` (the uploaded CSV text), because the
    file object itself can't be hashed. Without cache_body nothing is cached.
    """
    path = _key("POST", url, data, cache_body).with_suffix(".txt")
    try:
        if cache_body is not None and time.time() - path.stat().st_mtime <= ttl_s:
            return path.read_text(encoding="utf-8")
    except OSError:
        pass
    try:
        resp = requests.post(url, files=files, data=data,
                             headers={"User-Agent": USER_AGENT}, timeout=120)
        resp.raise_for_status()
    except requests.RequestException as err:
        raise SourceError(f"{url}: {err}") from err
    if cache_body is not None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(resp.text, encoding="utf-8")
        except OSError:
            pass
    return resp.text
