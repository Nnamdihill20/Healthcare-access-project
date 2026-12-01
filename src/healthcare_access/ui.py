"""
Small helpers shared by the Streamlit pages.

Author: Ian DeGonia
"""

from __future__ import annotations

from typing import Dict, Iterable, List

import pandas as pd

from .models import MEDICARE, SELF_PAY, Provider
from .sources.plannet import load_payers

# Map marker colours (RGBA) used consistently on every page.
COLOR_PATIENT = [31, 119, 180, 160]
COLOR_PROVIDER = [44, 160, 44, 200]
COLOR_NEW_SITE = [214, 39, 40, 230]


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
