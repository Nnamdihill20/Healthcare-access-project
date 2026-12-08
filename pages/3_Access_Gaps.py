"""
Access Gaps: where k new or mobile clinic sites help the worst-served patients most.

The user uploads where patients live and says where care already is. The
farthest-first planner then opens sites one at a time at whichever patient is
currently farthest from any care. Because it always serves the single
worst-off point, one misplaced location (an address geocoded into another
state, for example) can use up a whole site, so the page can drop locations
outside Pennsylvania before planning.

Author: Ian DeGonia
"""

import sys
from pathlib import Path

# Streamlit runs this file directly, so src/ is added to the path by hand.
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
    "locations) that minimize the longest distance any patient must travel. "
    "Farthest-first selection is guaranteed to be within 2× of the best possible radius."
)
apply_contour_background()

c1, c2 = st.columns(2)
f_pat = c1.file_uploader("Patient locations CSV (lat, lon, or address, city, state, zip)",
                         type="csv")
source = c2.radio("Existing providers", ["Upload CSV", "Use my last Find Providers search", "None"])
f_prov = c2.file_uploader("Provider locations CSV", type="csv") if source == "Upload CSV" else None
k = st.slider("New sites (k)", 1, 20, 3)
# Approximate bounding box of Pennsylvania (degrees), with a small margin.
PA_BOX = (39.70, 42.29, -80.54, -74.67)   # south, north, west, east
only_pa = st.checkbox("Ignore locations outside Pennsylvania",
                      help="Drops rows whose address was placed outside the state, so a single "
                           "stray point can't take one of the proposed sites.")


def inside_pa(point):
    lat, lon = point
    return PA_BOX[0] <= lat <= PA_BOX[1] and PA_BOX[2] <= lon <= PA_BOX[3]


if not f_pat:
    st.info("Upload patient locations to begin.")
    st.stop()

# location_points accepts lat/lon columns or full addresses (which get
# geocoded in batches). Rows that cannot be placed are skipped.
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

if only_pa:
    before = len(patients)
    patients = [p for p in patients if inside_pa(p)]
    existing = [p for p in existing if inside_pa(p)]
    if before - len(patients):
        st.info(f"Left out {before - len(patients):,} location(s) outside Pennsylvania.")

if not patients:
    st.error("No usable patient locations in that file.")
    st.stop()

# Farthest-first: O(n(|E| + k)). Guaranteed within 2x of the best radius.
plan = farthest_first(patients, existing, k)

m1, m2, m3 = st.columns(3)
m1.metric("Patients", len(patients))
m2.metric("Longest trip now (km)",
          f"{plan.radius_before_km:.1f}" if existing else "no existing sites")
m3.metric(f"Longest trip with {len(plan.sites)} new site(s) (km)", f"{plan.radius_after_km:.1f}")

# Map layers: patients (small blue), existing care (green), proposed sites (large red).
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
