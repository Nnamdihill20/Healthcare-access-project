"""
Access-gap planning: where to place k mobile clinics.

Problem (k-center with pre-opened centers)
-----------------------------------------
Input : patient locations X = {x_1..x_n}; existing in-network provider
        locations E (possibly empty); an integer k ≥ 1; the haversine metric d.
Output: a set C ⊆ X of |C| ≤ k new sites minimizing the access radius

            r(C) = max_{x ∈ X}  min_{c ∈ C ∪ E}  d(x, c)

        i.e. the distance the worst-served patient must travel to the nearest
        site. Candidate sites are restricted to patient locations.
        This problem is NP-hard, and no polynomial algorithm achieves a ratio
        below 2 unless P = NP (Hsu & Nemhauser, 1979).

Design (Gonzalez farthest-first traversal, 1985)
------------------------------------------------
Keep dist[x] = distance from x to its nearest open site (initially E; if E is
empty, open x_1 first and count it toward k). Repeat k times: open the site at
the patient with the largest dist[x], then update dist[x] = min(dist[x],
d(x, new)) for every x.

Approximation guarantee: r(C) ≤ 2 · OPT.
Proof. Let r = r(C) and let y be a patient attaining r after the last step.
Each chosen site c_t was, when chosen, the farthest patient from all sites
open at that time, and distances only shrink, so the k chosen sites and y are
k + 1 points that are pairwise ≥ r apart and each ≥ r from every site in E.
Consider an optimal C*. If one of these k + 1 points is served in C* by a site
of E, its distance to E is ≥ r, so OPT ≥ r. Otherwise all k + 1 points are
served by the k sites of C*, so by pigeonhole two of them, a and b, share a
site c*; by the triangle inequality r ≤ d(a, b) ≤ d(a, c*) + d(c*, b) ≤ 2·OPT.
In both cases r ≤ 2·OPT.

Complexity
----------
Initialization O(n·|E|); each of the k rounds is an O(n) argmax plus an O(n)
update. Total O(n (|E| + k)) time, O(n) space.

Because the sites chosen for k are a prefix of those chosen for k + 1, one
run with k_max also yields the radius for every k ≤ k_max
(``radius_history_km``), which the planner charts at no extra cost.

Author: Ian DeGonia
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Sequence, Tuple

from .geo import haversine_km

Point = Tuple[float, float]   # (lat, lon)


@dataclass
class GapPlan:
    sites: List[int]              # indices into the patient list, in opening order
    radius_before_km: float       # worst-case distance using existing sites only
    radius_after_km: float        # worst-case distance after opening the sites
    nearest_km: List[float]       # per-patient distance to nearest site, after
    radius_history_km: List[float]  # radius after opening 1, 2, ... sites


def _radius(dist: Sequence[float]) -> float:
    return max(dist) if dist else 0.0


def nearest_distances(points: Sequence[Point], sites: Sequence[Point]) -> List[float]:
    """Distance in km from each point to its nearest site, O(|points| * |sites|).

    A point with no sites at all gets infinity.
    """
    inf = float("inf")
    dist = [inf] * len(points)
    for i, (la, lo) in enumerate(points):
        for (sla, slo) in sites:
            d = haversine_km(la, lo, sla, slo)
            if d < dist[i]:
                dist[i] = d
    return dist


def farthest_first(patients: Sequence[Point], existing: Sequence[Point], k: int) -> GapPlan:
    """Open up to k sites at patient locations, farthest-first (see module docstring)."""
    if k < 1:
        raise ValueError("k must be at least 1")
    n = len(patients)
    if n == 0:
        return GapPlan([], 0.0, 0.0, [], [])

    inf = float("inf")
    # dist[i] = distance from patient i to the nearest open site so far.
    # Starts at the distance to existing care (infinity if there is none),
    # then shrinks as new sites are added.
    dist = nearest_distances(patients, existing)
    # With no existing care every distance is still infinite; the page shows
    # "none yet" in that case instead of a number.
    radius_before = _radius(dist) if existing else inf

    sites: List[int] = []
    history: List[float] = []
    for _ in range(min(k, n)):
        # Farthest patient from every open site (lowest index on ties,
        # so results are reproducible).
        far = max(range(n), key=lambda i: (dist[i], -i))
        if dist[far] == 0.0:
            break                       # everyone already sits on a site
        # Open a site at that patient, then update everyone's nearest distance.
        # Only the new site can make a distance shorter, so one pass is enough.
        sites.append(far)
        fla, flo = patients[far]
        for i, (la, lo) in enumerate(patients):
            d = haversine_km(la, lo, fla, flo)
            if d < dist[i]:
                dist[i] = d
        history.append(_radius(dist))

    return GapPlan(sites, radius_before, _radius(dist), dist, history)
