"""
Single-patient provider search.

Problem
-------
Input : a patient location x = (lat, lon); insurance key ι; optional
        specialty σ; a set V of n providers with locations; k ≥ 1; optional
        distance limit D (km).
Output: the (at most) k providers v ∈ V with

            v accepts ι  ∧  v has σ  ∧  d(x, v) ≤ D

        having the smallest great-circle distances d(x, v), sorted ascending
        (ties broken by NPI, so output is deterministic).

Design
------
1. Filter each provider by insurance, specialty, presence of coordinates and
   the distance limit.
2. Select the k smallest (distance, NPI) keys with heapq.nsmallest, which
   keeps a bounded max-heap of size k: each candidate is compared against the
   current k-th best and pushed only if smaller.

Correctness: the heap always holds the k smallest keys seen so far
(invariant), so after the last candidate it holds the k smallest overall;
nsmallest returns them sorted.

Complexity
----------
Filtering and distances O(n); selection O(n log k); total O(n log k) time and
O(n) space for the candidate list. A full sort would be O(n log n); a metro
NPI query returns up to 1,200 providers while k is usually 10–25.

Author: Ian DeGonia
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass
from typing import Iterable, List, Optional

from ..models import Provider
from .geo import haversine_km


@dataclass(frozen=True)
class SearchResult:
    """One ranked provider and its straight-line distance from the patient."""
    provider: Provider
    distance_km: float


def rank_providers(lat: float, lon: float, providers: Iterable[Provider], *,
                   insurance: str, specialty: Optional[str] = None,
                   k: int = 10, max_km: Optional[float] = None) -> List[SearchResult]:
    """The k nearest providers that pass the filters, nearest first."""
    if k < 1:
        raise ValueError("k must be at least 1")

    candidates = []
    for v in providers:
        # Step 1: filters. Cheap checks first, so the distance is only computed for
        # providers that could actually be shown.
        if v.lat is None or v.lon is None:
            continue
        if not (v.accepts(insurance) and v.has_specialty(specialty)):
            continue
        d = haversine_km(lat, lon, v.lat, v.lon)
        if max_km is not None and d > max_km:
            continue
        candidates.append((d, v.npi, v))

    # Key on (distance, NPI) only; comparing Provider objects on a tie would fail.
    best = heapq.nsmallest(k, candidates, key=lambda t: (t[0], t[1]))
    return [SearchResult(v, d) for d, _, v in best]
