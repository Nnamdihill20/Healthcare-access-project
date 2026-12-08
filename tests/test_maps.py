"""
Tests for the map helpers: distances to the nearest site, the distance color
scale, and the statewide specialty gap planner.

Author: Ian DeGonia
"""

import math

import pytest

from healthcare_access import insights, ui
from healthcare_access.algorithms import farthest_first, haversine_km
from healthcare_access.algorithms.access_gaps import nearest_distances


def test_nearest_distances_picks_the_closest_site():
    points = [(40.0, -77.0), (41.0, -77.0)]
    sites = [(40.0, -77.0), (41.5, -77.0)]
    d = nearest_distances(points, sites)
    assert d[0] == 0.0
    assert d[1] == pytest.approx(haversine_km(41.0, -77.0, 41.5, -77.0))


def test_nearest_distances_without_sites_is_infinite():
    assert nearest_distances([(40.0, -77.0)], []) == [math.inf]


def test_farthest_first_starts_from_nearest_distances():
    # The planner's "before" radius must be the largest nearest distance.
    patients = [(40.0, -77.0), (40.5, -77.5), (41.0, -78.0)]
    existing = [(40.0, -77.0)]
    plan = farthest_first(patients, existing, 1)
    assert plan.radius_before_km == pytest.approx(max(nearest_distances(patients, existing)))


def test_distance_colors_hit_the_three_stops():
    assert ui.distance_rgb(0, 40) == ui.RGB_SPRUCE
    assert ui.distance_rgb(20, 40) == ui.RGB_AMBER
    assert ui.distance_rgb(40, 40) == ui.RGB_BRICK
    assert ui.distance_rgb(400, 40) == ui.RGB_BRICK      # clamped past the end
    assert ui.distance_rgb(5, 0) == ui.RGB_SPRUCE        # no scale -> lowest color


needs_cms = pytest.mark.skipif(insights.load().empty or insights.zip_centroids().empty,
                               reason="prepared CMS file or ZIP centroids not present")


@needs_cms
def test_every_clinician_zip_count_is_positive():
    by_zip = insights.clinicians_by_zip(insights.load())
    assert (by_zip["clinicians"] > 0).all()
    assert by_zip["zip"].is_unique


@needs_cms
def test_specialty_gaps_never_make_trips_longer():
    gaps = insights.specialty_gaps(insights.load("PSYCHIATRY"), "PSYCHIATRY", 4)
    d = gaps.demand
    assert (d["km_after"] <= d["km_today"] + 1e-9).all()
    assert gaps.plan.radius_before_km == pytest.approx(d["km_today"].max())
    assert gaps.plan.radius_after_km == pytest.approx(d["km_after"].max())
    # Radii can only shrink as sites are added.
    h = [gaps.plan.radius_before_km] + gaps.plan.radius_history_km
    assert all(a >= b for a, b in zip(h, h[1:]))
