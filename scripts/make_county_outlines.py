"""
Write data/county_outlines_PA.geojson: county boundaries for Pennsylvania and
the states around it, drawn under every map in the app.

The app's maps use a web basemap when one can be loaded, but that needs a
tile server. These outlines are a small local file, so the maps still show
where things are (counties, state lines) offline or behind a firewall.

Source: US Census Bureau county boundaries, as republished in GeoJSON form
by Plotly (https://github.com/plotly/datasets, geojson-counties-fips.json).
The file is sent to the browser with every map, so it is kept small:
- neighboring states contribute only the counties within about 75 km of
  Pennsylvania, enough to frame towns on the state line;
- each outline is simplified with the Douglas-Peucker algorithm, dropping
  points that lie within about 300 m of the line through their neighbors,
  which no one can see at state scale;
- coordinates are rounded to 3 decimal places (about 100 m).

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
# Pennsylvania's bounding box (lon, lat), widened by MARGIN degrees, decides
# which neighboring counties are kept.
PA_BOX = (-80.52, 39.72, -74.69, 42.27)
MARGIN = 0.7
# Douglas-Peucker tolerance in degrees (about 300 m).
TOLERANCE = 0.003


def _douglas_peucker(points, tol):
    """Simplify a polyline: keep the endpoints, and recursively keep the
    point farthest from the chord whenever it is more than ``tol`` away.
    O(p log p) expected, O(p^2) worst case for p points."""
    if len(points) < 3:
        return list(points)
    (x1, y1), (x2, y2) = points[0], points[-1]
    dx, dy = x2 - x1, y2 - y1
    norm = (dx * dx + dy * dy) ** 0.5
    best, index = -1.0, 0
    for i in range(1, len(points) - 1):
        px, py = points[i]
        if norm == 0:
            d = ((px - x1) ** 2 + (py - y1) ** 2) ** 0.5
        else:
            d = abs(dy * px - dx * py + x2 * y1 - y2 * x1) / norm
        if d > best:
            best, index = d, i
    if best <= tol:
        return [points[0], points[-1]]
    left = _douglas_peucker(points[:index + 1], tol)
    return left[:-1] + _douglas_peucker(points[index:], tol)


def _simplify_ring(ring):
    """Simplify a closed ring, keeping at least a triangle."""
    out = _douglas_peucker(ring, TOLERANCE)
    return out if len(out) >= 4 else ring


def _simplify(geometry):
    if geometry["type"] == "Polygon":
        return [_simplify_ring(r) for r in geometry["coordinates"]]
    return [[_simplify_ring(r) for r in poly] for poly in geometry["coordinates"]]


def _bbox(coords):
    """(min lon, min lat, max lon, max lat) of a nested coordinate list."""
    if isinstance(coords[0], (int, float)):
        return coords[0], coords[1], coords[0], coords[1]
    boxes = [_bbox(c) for c in coords]
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def _near_pa(coords) -> bool:
    x0, y0, x1, y1 = _bbox(coords)
    return not (x1 < PA_BOX[0] - MARGIN or x0 > PA_BOX[2] + MARGIN
                or y1 < PA_BOX[1] - MARGIN or y0 > PA_BOX[3] + MARGIN)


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
        if state != PA and not _near_pa(geom["coordinates"]):
            continue
        features.append({
            "type": "Feature",
            "properties": {"name": f["properties"]["NAME"], "pa": state == PA},
            "geometry": {"type": geom["type"], "coordinates": _round(_simplify(geom))},
        })
    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": features},
                              separators=(",", ":")))
    print(f"Wrote {len(features)} counties to {OUT} ({OUT.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
