"""
Small helpers shared by the Streamlit pages.

Author: Ian DeGonia
"""

from __future__ import annotations

import base64
import math
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import pandas as pd
import streamlit as st

from .models import MEDICARE, SELF_PAY, Provider
from .sources.plannet import load_payers

# Map marker colours (RGBA) used consistently on every page.
COLOR_PATIENT = [31, 119, 180, 160]
COLOR_PROVIDER = [44, 160, 44, 200]
COLOR_NEW_SITE = [214, 39, 40, 230]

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


def insurance_options() -> Dict[str, str]:
    """Insurance key → label. Only insurances the app can actually verify."""
    opts = {SELF_PAY: "Self-pay / uninsured (all providers)",
            MEDICARE: "Original Medicare (CMS enrollment)"}
    for p in load_payers():
        opts[p.key] = f"{p.name} (insurer directory)"
    return opts


def providers_frame(providers: Iterable[Provider]) -> pd.DataFrame:
    return pd.DataFrame([{
        "npi": p.npi, "name": p.name, "specialties": "; ".join(sorted(p.specialties)),
        "address": p.address, "city": p.city, "state": p.state, "zip": p.postal_code,
        "phone": p.phone, "lat": p.lat, "lon": p.lon,
        "accepted_insurance": "; ".join(sorted(p.accepted_insurance)),
    } for p in providers])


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