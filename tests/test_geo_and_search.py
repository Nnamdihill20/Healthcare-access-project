"""
Verification: great-circle distance and provider search.

Author: Ian DeGonia
"""

import random

import pytest

from healthcare_access.algorithms import haversine_km, rank_providers
from healthcare_access.models import MEDICARE, SELF_PAY, Provider


def test_one_degree_of_longitude_at_equator():
    # 2πR / 360 = 111.195 km for R = 6371.0088 km
    assert haversine_km(0, 0, 0, 1) == pytest.approx(111.195, abs=1e-3)


def test_metric_properties():
    rng = random.Random(1)
    pts = [(rng.uniform(39, 42), rng.uniform(-80, -75)) for _ in range(30)]
    for a in pts:
        assert haversine_km(*a, *a) == 0
        for b in pts:
            assert haversine_km(*a, *b) == pytest.approx(haversine_km(*b, *a))
            for c in pts[:5]:
                assert haversine_km(*a, *c) <= haversine_km(*a, *b) + haversine_km(*b, *c) + 1e-9


def _prov(npi, lat, lon, ins=(MEDICARE,), spec=("Family Medicine",)):
    return Provider(npi, npi, False, frozenset(spec), "", "", "", "", lat=lat, lon=lon,
                    accepted_insurance=frozenset(ins))


def test_filters_and_order():
    providers = [
        _prov("3", 40.0, -77.03),                       # ~2.6 km
        _prov("1", 40.0, -77.01),                       # ~0.85 km
        _prov("2", 40.0, -77.02, ins=("plan-x",)),      # wrong insurance
        _prov("4", 40.0, -77.005, spec=("Pediatrics",)),  # wrong specialty
        _prov("5", None, None),                         # not geocoded
    ]
    out = rank_providers(40.0, -77.0, providers, insurance=MEDICARE,
                         specialty="family", k=10)
    assert [r.provider.npi for r in out] == ["1", "3"]


def test_specialty_search_accepts_regex_substrings():
    provider = _prov("1", 40.0, -77.0, spec=("Family Medicine",))

    assert provider.has_specialty(r"family\s+med")


def test_self_pay_sees_everyone_and_distance_limit():
    providers = [_prov("1", 40.0, -77.01, ins=()), _prov("2", 40.0, -78.0, ins=())]
    out = rank_providers(40.0, -77.0, providers, insurance=SELF_PAY, max_km=10)
    assert [r.provider.npi for r in out] == ["1"]


def test_heap_selection_equals_full_sort():
    rng = random.Random(7)
    providers = [_prov(f"{i:010d}", rng.uniform(40, 41), rng.uniform(-78, -77)) for i in range(500)]
    for k in (1, 5, 25, 600):
        got = [r.provider.npi for r in rank_providers(40.5, -77.5, providers, insurance=MEDICARE, k=k)]
        want = sorted(providers, key=lambda v: (haversine_km(40.5, -77.5, v.lat, v.lon), v.npi))[:k]
        assert got == [v.npi for v in want]
