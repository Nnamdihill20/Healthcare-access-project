"""
Links to turn-by-turn directions.

The app does not compute routes itself. Instead each provider gets a Google
Maps "directions" link (the documented Maps URLs format, which needs no API
key): https://www.google.com/maps/dir/?api=1&origin=...&destination=...&travelmode=...
Opening the link shows the route, travel time and, for transit, the bus and
train options with schedules.

Author: Ian DeGonia
"""

from __future__ import annotations

from urllib.parse import urlencode

MAPS_DIR = "https://www.google.com/maps/dir/"
TRAVEL_MODES = ("driving", "transit", "walking", "bicycling")


def directions_url(origin: str, destination: str, mode: str = "driving") -> str:
    """Google Maps directions from one address to another.

    Addresses are URL-encoded, so commas, '#' and '&' in suite numbers are safe.
    """
    if mode not in TRAVEL_MODES:
        raise ValueError(f"mode must be one of {TRAVEL_MODES}")
    query = urlencode({"api": 1, "origin": origin, "destination": destination, "travelmode": mode})
    return f"{MAPS_DIR}?{query}"
