"""
Access Gaps — where k new or mobile clinic sites help the worst-served patients most.

Author: Ian DeGonia
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402


from healthcare_access.algorithms import farthest_first  # noqa: E402
from healthcare_access.data_loader import InputError, location_points  # noqa: E402
from healthcare_access.sources.http import SourceError  # noqa: E402
from healthcare_access.ui import (COLOR_NEW_SITE, COLOR_PATIENT, COLOR_PROVIDER,  # noqa: E402
                                  map_frame, apply_contour_background)

st.set_page_config(page_title="Access Gaps", layout="wide")
st.title("Access Gaps")
st.write(
    "Given where patients live and where care already is, pick k sites (from patient "
    "locations) that minimise the longest distance any patient must travel. "
    "Farthest-first selection is guaranteed to be within 2× of the best possible radius."
)
apply_contour_background()

c1, c2 = st.columns(2)
f_pat = c1.file_uploader("Patient locations CSV (lat, lon — or address, city, state, zip)",
                         type="csv")
source = c2.radio("Existing providers", ["Upload CSV", "Use my last Find Providers search", "None"])
f_prov = c2.file_uploader("Provider locations CSV", type="csv") if source == "Upload CSV" else None
k = st.slider("New sites (k)", 1, 20, 3)

if not f_pat:
    st.info("Upload patient locations to begin.")
    st.stop()

try:
    patients = location_points(f_pat)
    if source == "Upload CSV":
        existing = location_points(f_prov) if f_prov else []
    elif source.startswith("Use"):
        existing = [(p.lat, p.lon) for p in st.session_state.get("last_providers", [])
                    if p.lat is not None]
        if not existing:
            st.warning("No previous search in this session; run Find Providers first.")
    else:
        existing = []
except (InputError, SourceError) as err:
    st.error(str(err))
    st.stop()

if not patients:
    st.error("No usable patient locations in that file.")
    st.stop()

plan = farthest_first(patients, existing, k)

m1, m2, m3 = st.columns(3)
m1.metric("Patients", len(patients))
m2.metric("Longest trip now (km)",
          f"{plan.radius_before_km:.1f}" if existing else "no existing sites")
m3.metric(f"Longest trip with {len(plan.sites)} new site(s) (km)", f"{plan.radius_after_km:.1f}")

rows = [{"lat": a, "lon": b, "color": COLOR_PATIENT, "size": 40} for a, b in patients]
rows += [{"lat": a, "lon": b, "color": COLOR_PROVIDER, "size": 70} for a, b in existing]
rows += [{"lat": patients[i][0], "lon": patients[i][1], "color": COLOR_NEW_SITE, "size": 160}
         for i in plan.sites]
st.map(map_frame(rows), latitude="lat", longitude="lon", color="color", size="size")
st.caption("Blue = patients, green = existing providers, red = proposed sites.")

st.dataframe(pd.DataFrame([{"Order": n + 1, "lat": round(patients[i][0], 5),
                            "lon": round(patients[i][1], 5)}
                           for n, i in enumerate(plan.sites)]),
             hide_index=True, width="stretch")
