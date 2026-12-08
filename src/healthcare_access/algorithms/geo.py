"""
Great-circle distance.

Problem
-------
Input : two points (φ1, λ1), (φ2, λ2) given as latitude/longitude in degrees.
Output: the great-circle distance d between them in kilometers on a sphere of
        radius R = 6371.0088 km (IUGG mean Earth radius).

Design (haversine formula)
--------------------------
With Δφ = φ2 − φ1 and Δλ = λ2 − λ1 in radians,

    a = sin²(Δφ/2) + cos φ1 · cos φ2 · sin²(Δλ/2)
    d = 2R · asin(√a)

The haversine form is numerically stable for small distances, unlike the
spherical law of cosines. d is a metric (non-negative, symmetric, satisfies
the triangle inequality), which the k-center approximation guarantee needs.

Complexity: O(1) time and space.

Author: Ian DeGonia
"""

from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometers between two lat/lon points."""
    phi1, phi2 = radians(lat1), radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = radians(lon2 - lon1)
    a = sin(d_phi / 2) ** 2 + cos(phi1) * cos(phi2) * sin(d_lambda / 2) ** 2
    # min() guards against a value of 1.0000000002 from floating-point error.
    return 2 * EARTH_RADIUS_KM * asin(min(1.0, sqrt(a)))
