"""
Write data/zip_centroids_<STATE>.csv: one row per ZIP code with a point to
put it on the map.

The CMS clinician file gives each practice a ZIP code but no coordinates, and
geocoding 180,000 rows one by one through the Census service would take
hours. A ZIP centroid is a good enough position for statewide maps and for
the statewide gap planner, where distances are tens of kilometers.

The points come from the `zipcodes` package (pip install zipcodes), which
ships the ZIP list with a latitude and longitude for each code. It is only
needed to run this script, not to run the app.

Usage:
    python scripts/make_zip_centroids.py --state PA

Author: Ian DeGonia
"""

import argparse
import csv
from pathlib import Path

import zipcodes

DATA = Path(__file__).resolve().parents[1] / "data"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--state", default="PA", help="two-letter state code")
    state = parser.parse_args().state.upper()

    rows = []
    for z in zipcodes.filter_by(state=state):
        # A handful of codes (some unique and military ZIPs) have no position.
        if not z.get("lat") or not z.get("long"):
            continue
        rows.append({
            "zip": z["zip_code"],
            # STANDARD codes cover an area where people live. PO_BOX and
            # UNIQUE codes (a single building or company) are kept so that
            # clinicians who list them can still be placed, but the planner
            # only uses STANDARD codes as places where patients live.
            "type": z["zip_code_type"],
            "city": z["city"],
            "county": z.get("county") or "",
            "lat": float(z["lat"]),
            "lon": float(z["long"]),
        })
    rows.sort(key=lambda r: r["zip"])

    out = DATA / f"zip_centroids_{state}.csv"
    with out.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows):,} ZIP codes to {out}")


if __name__ == "__main__":
    main()
