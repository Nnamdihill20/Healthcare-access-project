"""
Shared look and helpers for the Streamlit pages.

Palette
-------
ink      #1B2A33   text
paper    #F7F9F8   page background
spruce   #1F6F5C   primary actions, providers on maps
harbor   #2F6DB5   patients / "you" on maps
amber    #E0A526   proposed sites and highlights
mist     #6B7C85   secondary text

Author: Ian DeGonia
"""

from __future__ import annotations

import base64
import json
import re
import math
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd
import pydeck as pdk
import streamlit as st

from .sources.plannet import insurance_options  # noqa: F401  (re-exported for pages)

# Hex colors for CSS and Altair charts.
INK = "#1B2A33"
SPRUCE = "#1F6F5C"
HARBOR = "#2F6DB5"
AMBER = "#E0A526"
MIST = "#6B7C85"

# The same colors as RGB lists, which is what pydeck map layers expect.
RGB_SPRUCE = [31, 111, 92]
RGB_HARBOR = [47, 109, 181]
RGB_AMBER = [224, 165, 38]
# Existing care on maps that color everything else by distance.
RGB_INK = [27, 42, 51]
# Used only for the far end of the distance scale on maps.
BRICK = "#B5452F"
RGB_BRICK = [181, 69, 47]

# All custom styling in one place. Every page injects it through page() or
# styles_only(). Class names start with ha- so they can't clash with
# Streamlit's own classes.
_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700;800&display=swap');

/* Set the family on the app root only; icons keep their own icon font. */
.stApp, .stApp button, .stApp input, .stApp textarea {
  font-family: 'Public Sans', 'Segoe UI', system-ui, sans-serif;
}
[data-testid="stIconMaterial"], .material-symbols-rounded {
  font-family: 'Material Symbols Rounded' !important;
}
[data-testid="stPageLink-NavLink"] p { color: #1F6F5C; font-weight: 600; font-size: 1.02rem; }
[data-testid="stPageLink-NavLink"]:hover p { text-decoration: underline; }
h1, h2, h3 { color: #1B2A33; letter-spacing: -0.01em; }
h1 { font-weight: 800; font-size: 2.35rem; line-height: 1.15; }
h2 { font-weight: 700; font-size: 1.45rem; }
h3 { font-weight: 600; font-size: 1.1rem; }
.block-container { max-width: 1180px; padding-top: 2.2rem; }

/* Page lede: the one sentence under each title */
.ha-lede { font-size: 1.08rem; color: #3B4C56; max-width: 68ch; margin: -0.4rem 0 1.4rem; }

/* Home hero: a full-bleed spruce band with the search promise */
.ha-hero {
  background: #1F6F5C; color: #F7F9F8; border-radius: 4px;
  padding: 2.4rem 2.6rem 2.2rem; margin-bottom: 1.6rem;
  background-image: repeating-linear-gradient(115deg, rgba(255,255,255,0.045) 0 2px, transparent 2px 22px);
}
.ha-hero h1 { color: #F7F9F8; font-size: 2.6rem; max-width: 22ch; margin: 0 0 0.8rem; }
.ha-hero p { font-size: 1.12rem; max-width: 60ch; margin: 0; opacity: 0.92; }
.ha-hero strong { color: #F3CF7A; font-weight: 700; }

/* Figures: plain numbers with a rule on the left, no card chrome */
.ha-figure { border-left: 3px solid #1F6F5C; padding: 0.1rem 0 0.1rem 0.9rem; margin-bottom: 0.8rem; }
.ha-figure .v { font-size: 1.75rem; font-weight: 700; color: #1B2A33; line-height: 1.1; }
.ha-figure .l { font-size: 0.9rem; color: #6B7C85; }
.ha-figure.amber { border-left-color: #E0A526; }
.ha-figure.harbor { border-left-color: #2F6DB5; }

/* Provider result rows */
.ha-result { padding: 0.85rem 0; border-bottom: 1px solid #D8E2DE; display: grid;
  grid-template-columns: 4.8rem 1fr auto; gap: 1rem; align-items: baseline; }
.ha-result .km { font-weight: 700; font-size: 1.2rem; color: #1F6F5C; }
.ha-result .km small { font-weight: 500; font-size: 0.8rem; color: #6B7C85; }
.ha-result .name { font-weight: 600; font-size: 1.02rem; }
.ha-result .meta { color: #6B7C85; font-size: 0.9rem; }
.ha-result .phone { font-variant-numeric: tabular-nums; color: #1B2A33; white-space: nowrap; }

/* Map legend */
.ha-legend { display: flex; gap: 1.2rem; flex-wrap: wrap; font-size: 0.88rem; color: #3B4C56; margin: 0.3rem 0 0.8rem; }
.ha-legend span::before { content: ""; display: inline-block; width: 0.72rem; height: 0.72rem;
  border-radius: 50%; margin-right: 0.4rem; vertical-align: -1px; background: var(--c); }

section[data-testid="stSidebar"] { background: #E8EFEC; }
@media (max-width: 640px) {
  .ha-hero { padding: 1.6rem 1.3rem; }
  .ha-hero h1 { font-size: 1.9rem; }
  .ha-result { grid-template-columns: 4rem 1fr; }
  .ha-result .phone { grid-column: 2; }
}
/* Affordability and telehealth notes under a provider (ui.access_notes). */
.ha-result .ha-perk { color: #1F6F5C; font-weight: 600; }

/* Gradient key for maps colored by distance (ui.distance_scale). */
.ha-scale { margin: .2rem 0 .6rem; max-width: 22rem; font-size: .8rem; color: #6B7C85; }
.ha-scale .t { display: block; margin-bottom: .2rem; }
.ha-scale .bar { display: block; height: .5rem; border-radius: .25rem; }
.ha-scale .ends { display: flex; justify-content: space-between; margin-top: .15rem; }
</style>
"""

# Simple contour lines just to give the app background some flare.
ASSETS_DIR = Path(__file__).resolve().parents[2] / "assets"


@lru_cache(maxsize=None)
def _background_data_uri() -> Optional[str]:
    # The committed file is bg-contours_1.png, so match any bg-contours*.png
    # rather than one exact name.
    images = sorted(ASSETS_DIR.glob("bg-contours*.png"))
    if not images:
        return None
    return "data:image/png;base64," + base64.b64encode(images[0].read_bytes()).decode("ascii")


def apply_contour_background() -> None:
    """contour flare background for app"""
    uri = _background_data_uri()
    if uri is None:
        return
    st.markdown(f"""
<style>
[data-testid="stApp"] {{
    background-image: url("{uri}");
    background-size: cover;
    background-position: center;
    background-attachment: fixed;
}}
[data-testid="stHeader"] {{ background: transparent; }}
</style>
""", unsafe_allow_html=True)


def page(title: str, lede: Optional[str] = None, *, wide: bool = True) -> None:
    """Configure the page, apply the shared styling and draw the title."""
    st.set_page_config(page_title=f"{title} | Healthcare Access",
                       layout="wide" if wide else "centered")
    st.markdown(_CSS, unsafe_allow_html=True)
    apply_contour_background()
    st.title(title)
    if lede:
        st.markdown(f'<p class="ha-lede">{lede}</p>', unsafe_allow_html=True)


def styles_only() -> None:
    """Apply the shared styling without drawing a title (used by the home page)."""
    st.markdown(_CSS, unsafe_allow_html=True)
    apply_contour_background()


def figures(items: Sequence[tuple], columns: Optional[int] = None) -> None:
    """Row of plain figures: items are (value, label) or (value, label, tone)."""
    cols = st.columns(columns or len(items))
    for col, item in zip(cols, items):
        value, label = item[0], item[1]
        tone = item[2] if len(item) > 2 else ""
        col.markdown(f'<div class="ha-figure {tone}"><div class="v">{value}</div>'
                     f'<div class="l">{label}</div></div>', unsafe_allow_html=True)


def legend(items: Iterable[tuple]) -> None:
    """items: (label, css color)."""
    spans = "".join(f'<span style="--c:{c}">{label}</span>' for label, c in items)
    st.markdown(f'<div class="ha-legend">{spans}</div>', unsafe_allow_html=True)


COUNTIES = Path(__file__).resolve().parents[2] / "data" / "county_outlines_PA.geojson"


@lru_cache(maxsize=1)
def county_outlines() -> Optional[dict]:
    """County boundaries for Pennsylvania and the neighboring counties around
    it, or None if the file (made by scripts/make_county_outlines.py) is
    missing. Read once per process; the dict is shared, so don't modify it."""
    try:
        return json.loads(COUNTIES.read_text())
    except (OSError, ValueError):
        return None


def county_layer() -> List[pdk.Layer]:
    """Counties drawn under the data: Pennsylvania's lightly filled, the
    neighboring states' as faint lines. Gives every map a sense of place even
    when the web basemap can't be loaded."""
    shapes = county_outlines()
    if shapes is None:
        return []
    return [pdk.Layer(
        "GeoJsonLayer", data=shapes, stroked=True, filled=True,
        get_fill_color="properties.pa ? [236, 242, 239, 200] : [246, 248, 247, 120]",
        get_line_color="properties.pa ? [150, 168, 160, 220] : [190, 200, 196, 160]",
        line_width_min_pixels=0.6, pickable=False)]


class _CompactDeck(pdk.Deck):
    """A pydeck map that is sent to the browser as compact JSON.

    pydeck's own to_json() indents its output, which makes the map spec four
    to five times larger than the data in it (about 1.2 MB instead of 260 KB
    for a statewide map). The browser parses the same structure either way."""

    def to_json(self) -> str:
        return json.dumps(json.loads(super().to_json()), separators=(",", ":"))


# Field names inside accessor expressions and tooltips, e.g. "[lon, lat]",
# "radius_m" or "<b>{name}</b>".
_FIELD = re.compile(r"[A-Za-z_]\w*")


def _slim(layers: List[pdk.Layer], tooltip: Optional[str]) -> List[pdk.Layer]:
    """Send each layer only the fields it draws or shows.

    Pages build map rows from wider tables (ZIP code, county, distances and
    so on). Fields that no accessor or tooltip mentions are dropped, and
    numbers are rounded to 5 decimal places (about 1 m in latitude and
    longitude), which keeps the data sent to the browser small without moving
    anything on the map."""
    for layer in layers:
        rows = layer.data
        if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
            continue
        # The layer's own type and id are not field references.
        settings = {k: v for k, v in vars(layer).items()
                    if k not in ("data", "_data", "@@type", "id")}
        used = set(_FIELD.findall(json.dumps(settings, default=str) + (tooltip or "")))
        layer.data = [{k: round(v, 5) if isinstance(v, float) else v
                       for k, v in row.items() if k in used} for row in rows]
    return layers


def deck(layers: List[pdk.Layer], points: pd.DataFrame, tooltip: Optional[str] = None,
         height: int = 460, frame: Optional[pd.DataFrame] = None) -> None:
    """Interactive map framed on ``points`` (needs lat/lon columns), plus
    ``frame`` when given.

    County outlines go underneath ``layers`` so the map reads the same with or
    without the web basemap."""
    if points.empty:
        st.info("Nothing to show on the map yet.")
        return
    # Zoom and center so every point fits, with a little margin.
    # ``frame`` can add extra points to fit, such as the edge of a ring.
    fit = points if frame is None else pd.concat([points[["lat", "lon"]], frame[["lat", "lon"]]])
    view = pdk.data_utils.compute_view(fit[["lon", "lat"]].values.tolist(), 
                                       view_proportion=0.95 if frame is None else 1.0)
    view.pitch = 0
    layers = _slim(layers, tooltip)
    st.pydeck_chart(_CompactDeck(
        # "light" is pydeck's Carto basemap, which needs no API key.
        layers=county_layer() + layers, initial_view_state=view, map_style="light",
        tooltip={"html": tooltip, "style": {"backgroundColor": INK, "color": "white",
                                            "fontFamily": "Public Sans, sans-serif",
                                            "fontSize": "13px"}} if tooltip else None,
    ), height=height)


def dots(frame: pd.DataFrame, rgb: List[int], radius_px: int = 7, pickable: bool = True,
         alpha: int = 210) -> pdk.Layer:
    """A layer of round markers, one per row of ``frame`` (needs lat/lon columns).

    radius_px is the on-screen size. Markers keep that size when zooming out
    and can grow to 3x when zooming in, so they stay visible at state level
    without turning into blobs at street level. pickable=True lets the hover
    tooltip find them.
    """
    return pdk.Layer("ScatterplotLayer", data=frame, get_position="[lon, lat]",
                     get_fill_color=rgb + [alpha], get_line_color=[255, 255, 255],
                     line_width_min_pixels=1, stroked=True, radius_min_pixels=radius_px,
                     radius_max_pixels=radius_px * 3, get_radius=40, pickable=pickable)


def format_phone(raw: str) -> str:
    """8145550100 -> (814) 555-0100. Anything that isn't 10 digits is shown as given."""
    digits = "".join(ch for ch in raw or "" if ch.isdigit())
    if len(digits) == 10:
        return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"
    return raw or ""
def map_frame(rows: List[dict]) -> pd.DataFrame:
    """rows: dicts with lat, lon, color, size. Drops rows without coordinates."""
    frame = pd.DataFrame(rows, columns=["lat", "lon", "color", "size"])
    return frame.dropna(subset=["lat", "lon"])


def clustered_marker_rows(points: Iterable[Tuple[Optional[float], Optional[float]]],
                          color: List[int], base_size: float = 40,
                          max_size: float = 250, precision: int = 4) -> List[dict]:
    """
    One map marker per location, sized by how many points share it.

    Points are grouped by coordinates rounded to `precision` decimal places
    (4 places is about 11 m, i.e. the same address). Each group becomes one
    circle with radius base_size * sqrt(count), capped at max_size.
    """
    groups: Dict[Tuple[float, float], List[Tuple[float, float]]] = {}
    for lat, lon in points:
        if lat is None or lon is None:
            continue
        key = (round(lat, precision), round(lon, precision))
        groups.setdefault(key, []).append((lat, lon))
    rows = []
    for members in groups.values():
        n = len(members)
        rows.append({
            "lat": sum(p[0] for p in members) / n,
            "lon": sum(p[1] for p in members) / n,
            "color": color,
            "size": min(base_size * math.sqrt(n), max_size),
            "count": n,
        })
    return rows


def distance_rgb(km: float, worst_km: float) -> List[int]:
    """Color for a distance on a spruce -> amber -> brick scale.

    0 km is spruce, worst_km / 2 is amber and worst_km or more is brick, with
    straight-line blending in RGB between the stops. Used to color patients or
    ZIP codes by how far they are from care.
    """
    if worst_km <= 0:
        return list(RGB_SPRUCE)
    t = min(max(km / worst_km, 0.0), 1.0) * 2      # 0..2 across the two segments
    lo, hi = (RGB_SPRUCE, RGB_AMBER) if t <= 1 else (RGB_AMBER, RGB_BRICK)
    t = t if t <= 1 else t - 1
    return [round(a + (b - a) * t) for a, b in zip(lo, hi)]


def distance_scale(worst_km: float, label: str = "Distance to nearest care") -> None:
    """A small gradient bar explaining distance_rgb, with its end values."""
    st.markdown(
        f'<div class="ha-scale"><span class="t">{label}</span>'
        f'<span class="bar" style="background:linear-gradient(90deg,{SPRUCE},{AMBER},{BRICK})">'
        f'</span><span class="ends"><span>0 km</span><span>{worst_km / 2:.0f} km</span>'
        f'<span>{worst_km:.0f}+ km</span></span></div>', unsafe_allow_html=True)


def rings(frame: pd.DataFrame, radius_col: str, rgb: List[int], filled: bool = True) -> pdk.Layer:
    """Circles of a real-world radius (meters in ``radius_col``) around each
    row's lat/lon, for showing how far a site reaches. filled=False draws the
    outline only, for nested rings that would otherwise stack into a solid disc."""
    return pdk.Layer("ScatterplotLayer", data=frame, get_position="[lon, lat]",
                     get_radius=radius_col, filled=filled, get_fill_color=rgb + [22],
                     get_line_color=rgb + [150], stroked=True, line_width_min_pixels=1,
                     pickable=False)


def access_notes(provider) -> str:
    """Short affordability and access notes for a provider, or "" if unknown.

    Both facts come from the CMS Doctors and Clinicians file (see
    sources/cms_local.py): whether the clinician accepts Medicare's approved
    amount as full payment, and whether they offer telehealth.
    """
    notes = []
    if provider.accepts_assignment:
        notes.append("Accepts Medicare's approved amount")
    if provider.telehealth:
        notes.append("Offers telehealth")
    return "; ".join(notes)
