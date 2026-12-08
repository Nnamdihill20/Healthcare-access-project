"""
US Census Bureau Geocoder: street address -> latitude/longitude.

Endpoints (no key):
    single : https://geocoding.geo.census.gov/geocoder/locations/onelineaddress
    batch  : https://geocoding.geo.census.gov/geocoder/locations/addressbatch
             (CSV upload, ≤ 10,000 addresses per request)

Author: Ian DeGonia
"""

from __future__ import annotations

import csv
import io
from typing import Dict, Iterable, Optional, Tuple

from .http import SourceError, post_file, request_json

SINGLE_URL = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"
BATCH_URL = "https://geocoding.geo.census.gov/geocoder/locations/addressbatch"
BENCHMARK = "Public_AR_Current"     # the Census's current address database
BATCH_LIMIT = 10_000

LatLon = Tuple[float, float]


def parse_single(response: dict) -> Optional[LatLon]:
    """(lat, lon) of the best match in a one-line geocoder response, or None."""
    matches = (response.get("result") or {}).get("addressMatches") or []
    if not matches:
        return None
    c = matches[0]["coordinates"]
    # The Census gives x = longitude and y = latitude; the app uses (lat, lon).
    return float(c["y"]), float(c["x"])


def geocode(address: str) -> Optional[LatLon]:
    """One address -> (lat, lon), or None if the Census has no match."""
    data = request_json(SINGLE_URL, {"address": address, "benchmark": BENCHMARK, "format": "json"},
                        # Addresses don't move, so geocodes are cached for a year.
                        ttl_s=365 * 24 * 3600)
    return parse_single(data)


def parse_batch(text: str) -> Dict[str, LatLon]:
    """Parse the batch response CSV.

    Columns: id, input address, "Match"/"No_Match"/"Tie", match type,
             matched address, "lon,lat", TIGER line id, side.
    """
    out: Dict[str, LatLon] = {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) >= 6 and row[2] == "Match" and row[5]:
            # "Tie" (several equally good matches) and "No_Match" rows are skipped.
            # The coordinate column is one quoted string, longitude first.
            lon, lat = row[5].split(",")
            out[row[0]] = (float(lat), float(lon))
    return out


def geocode_many(records: Iterable[Tuple[str, str, str, str, str]]) -> Dict[str, LatLon]:
    """records: (id, street, city, state, zip). Returns id -> (lat, lon) for
    matched addresses. Falls back to one request per address if the batch
    endpoint fails."""
    records = list(records)
    found: Dict[str, LatLon] = {}
    for i in range(0, len(records), BATCH_LIMIT):
        chunk = records[i:i + BATCH_LIMIT]
        # The batch endpoint takes a CSV upload with no header row:
        # id, street, city, state, zip.
        buf = io.StringIO()
        csv.writer(buf).writerows(chunk)
        body = buf.getvalue()
        try:
            text = post_file(BATCH_URL, files={"addressFile": ("addresses.csv", body, "text/csv")},
                             data={"benchmark": BENCHMARK}, cache_body=body,
                             ttl_s=365 * 24 * 3600)
            found.update(parse_batch(text))
        except SourceError:
            # Batch service down: geocode one at a time instead. Slow for hundreds
            # of addresses, but the search still works.
            for rid, street, city, state, zip5 in chunk:
                try:
                    hit = geocode(f"{street}, {city}, {state} {zip5}")
                except SourceError:
                    hit = None
                if hit:
                    found[rid] = hit
    return found
