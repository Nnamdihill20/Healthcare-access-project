"""
Write data/county_outlines_PA.geojson: county boundaries for Pennsylvania and
the states around it, drawn under every map in the app.

The app's maps use a web basemap when one can be loaded, but that needs a
tile server. These outlines are a small local file, so the maps still show
where things are (counties, state lines) offline or behind a firewall.

Source: US Census Bureau county boundaries, as republished in GeoJSON form
by Plotly (https://github.com/plotly/datasets, geojson-counties-fips.json).
Coordinates are rounded to 3 decimal places (about 100 m), which is far
finer than a county line needs to be at state scale and keeps the file small.

Usage:
    python scripts/make_county_outlines.py path/to/geojson-counties-fips.json

Author: Ian DeGonia
"""

import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "county_outlines_PA.geojson"
PA = "42"
# New York, New Jersey, Delaware, Maryland, West Virginia, Ohio.
NEIGHBORS = {"36", "34", "10", "24", "54", "39"}


def _round(coords):
    """Round every coordinate and drop points that round onto the one before."""
    if isinstance(coords[0], (int, float)):
        return [round(coords[0], 3), round(coords[1], 3)]
    out = []
    for c in coords:
        r = _round(c)
        if not out or r != out[-1]:
            out.append(r)
    return out


def main() -> None:
    src = json.loads(Path(sys.argv[1]).read_text(encoding="latin-1"))
    features = []
    for f in src["features"]:
        state = f["properties"]["STATE"]
        if state != PA and state not in NEIGHBORS:
            continue
        geom = f["geometry"]
        features.append({
            "type": "Feature",
            "properties": {"name": f["properties"]["NAME"], "pa": state == PA},
            "geometry": {"type": geom["type"], "coordinates": _round(geom["coordinates"])},
        })
    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": features},
                              separators=(",", ":")))
    print(f"Wrote {len(features)} counties to {OUT} ({OUT.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
