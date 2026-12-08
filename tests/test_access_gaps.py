"""
Verification: farthest-first k-center stays within twice the optimum.

Author: Ian DeGonia
"""

import itertools
import random

import pytest

from healthcare_access.algorithms import farthest_first, haversine_km


def _radius(points, centers):
    return max(min(haversine_km(*p, *c) for c in centers) for p in points)


def _brute_opt(points, existing, k):
    return min(_radius(points, list(existing) + [points[i] for i in combo])
               for combo in itertools.combinations(range(len(points)), k))


@pytest.mark.parametrize("seed", range(40))
def test_two_approximation(seed):
    rng = random.Random(seed)
    pts = [(40 + rng.random(), -78 + rng.random()) for _ in range(rng.randint(3, 9))]
    existing = [(40 + rng.random(), -78 + rng.random()) for _ in range(rng.randint(0, 2))]
    k = rng.randint(1, min(3, len(pts)))
    plan = farthest_first(pts, existing, k)
    assert len(plan.sites) <= k
    assert plan.radius_after_km == pytest.approx(
        _radius(pts, existing + [pts[i] for i in plan.sites]))
    assert plan.radius_after_km <= 2 * _brute_opt(pts, existing, k) + 1e-9


def test_radius_never_increases():
    rng = random.Random(3)
    pts = [(40 + rng.random(), -78 + rng.random()) for _ in range(50)]
    existing = [(40.5, -77.5)]
    radii = [farthest_first(pts, existing, k).radius_after_km for k in range(1, 8)]
    assert all(a >= b for a, b in zip(radii, radii[1:]))
    assert radii[0] <= farthest_first(pts, existing, 1).radius_before_km


def test_hand_example():
    # Three patients on a line of longitude at the equator, 1° apart; no
    # existing sites; k = 2. First site = patient 0 (opened because no site
    # exists), second = farthest from it = patient 2. Radius = 1° ≈ 111.195 km.
    pts = [(0, 0), (0, 1), (0, 2)]
    plan = farthest_first(pts, [], 2)
    assert plan.sites == [0, 2]
    assert plan.radius_after_km == pytest.approx(111.195, abs=1e-3)


def test_history_matches_separate_runs():
    rng = random.Random(11)
    pts = [(40 + rng.random(), -78 + rng.random()) for _ in range(60)]
    big = farthest_first(pts, [(40.5, -77.5)], 6)
    for k in range(1, 7):
        assert big.radius_history_km[k - 1] == pytest.approx(
            farthest_first(pts, [(40.5, -77.5)], k).radius_after_km)
