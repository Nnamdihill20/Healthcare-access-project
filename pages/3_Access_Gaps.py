"""
Access Gaps: where k new or mobile clinic sites help the worst-served patients most.

The user uploads where patients live and says where care already is (an
uploaded file, the providers from their last search, or nothing). The
farthest-first planner then opens sites one at a time at whichever patient is
currently farthest from any care. The page shows the result on a map and
charts how the longest trip shrinks as more sites are added, so the user can
see where adding another site stops being worth it.

Because the planner always serves the single worst-off point, one misplaced
location (an address geocoded into another state, for example) can use up a
whole site, so the page can drop locations outside Pennsylvania first.

Author: Ian DeGonia
"""

import sys
from pathlib import Path

# Streamlit runs this file directly, so src/ is added to the path by hand.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import pydeck as pdk  # noqa: E402
import streamlit as st  # noqa: E402

from healthcare_access import ui  # noqa: E402
from healthcare_access.algorithms import farthest_first  # noqa: E402
from healthcare_access.data_loader import InputError, location_points  # noqa: E402
from healthcare_access.sources.http import SourceError  # noqa: E402

ui.page("Plan new clinic sites",
        "Upload where patients live and choose where care already is. The planner picks "
        "sites that cut the longest trip any patient makes, and is guaranteed to land within "
        "twice the best possible distance.")

c1, c2 = st.columns(2, gap="large")
f_pat = c1.file_uploader("Patient locations (lat, lon, or address, city, state, zip)", type="csv")
source = c2.radio("Existing care", ["Upload a CSV", "Providers from my last search", "None"],
                  horizontal=True)
f_prov = c2.file_uploader("Provider locations", type="csv") if source == "Upload a CSV" else None
# Number of new sites to place on the map.
k = st.slider("New sites", 1, 20, 3)
only_pa = st.checkbox("Ignore locations outside Pennsylvania",
                      help="Drops rows whose address was placed outside the state, so a single "
                           "stray point can't take one of the proposed sites.")

# Rough bounding box of Pennsylvania: south, north, west, east.
PA_BOX = (39.70, 42.29, -80.54, -74.67)


def inside_pa(point):
    lat, lon = point
    return PA_BOX[0] <= lat <= PA_BOX[1] and PA_BOX[2] <= lon <= PA_BOX[3]


if not f_pat:
    st.info("Upload patient locations to start planning.")
    st.stop()

# location_points accepts lat/lon columns or full addresses (which get
# geocoded). Rows that can't be placed are skipped.
try:
    patients = location_points(f_pat)
    if source == "Upload a CSV":
        existing = location_points(f_prov) if f_prov else []
    elif source.startswith("Providers"):
        # Reuse the providers found on the Find a provider page in this session.
        existing = [(p.lat, p.lon) for p in st.session_state.get("last_providers", [])
                    if p.lat is not None]
        if not existing:
            st.warning("There is no search in this session yet. Run Find a provider first, "
                       "or upload provider locations.")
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
    st.error("No row in that file has a usable location. Add lat and lon columns, or a full "
             "address, and upload it again.")
    st.stop()

# Sites chosen for k are always the first k sites chosen for any larger k, so
# one run up to 20 gives the whole curve for the chart. The second call is for
# the k the user picked (it matches the first k sites of the curve run).
K_CURVE = 20
curve_plan = farthest_first(patients, existing, max(k, K_CURVE))
plan = farthest_first(patients, existing, k)

# Headline numbers. "Longest trip today" only exists when there is existing care.
ui.figures([
    (f"{len(patients):,}", "patients"),
    (f"{plan.radius_before_km:.1f} km" if existing else "none yet",
     "longest trip today", "harbor"),
    (f"{plan.radius_after_km:.1f} km", f"longest trip with {len(plan.sites)} new site(s)", "amber"),
    (f"{(1 - plan.radius_after_km / plan.radius_before_km):.0%}" if existing and plan.radius_before_km
     else "n/a", "shorter worst-case trip"),
])

# One table per map layer. Each has name/detail columns for the hover tooltip.
pts = pd.DataFrame(patients, columns=["lat", "lon"]).assign(
    name="Patient", detail=[f"{d:.1f} km to nearest care" for d in plan.nearest_km])
have = pd.DataFrame(existing, columns=["lat", "lon"]).assign(name="Existing provider", detail="")
new = pd.DataFrame([{"lat": patients[i][0], "lon": patients[i][1], "name": f"Proposed site {n + 1}",
                     "detail": "opened in this order"} for n, i in enumerate(plan.sites)])
# Every patient is within radius_after_km of some site (that is what the
# radius means), so a ring of that size around each new site shows its reach.
ring = new.assign(radius_m=plan.radius_after_km * 1000)

map_col, curve_col = st.columns([3, 2], gap="large")
with map_col:
    ui.legend([("Patients", ui.HARBOR), ("Existing care", ui.SPRUCE), ("Proposed sites", ui.AMBER)])
    # Layer order is draw order: rings underneath, then patients, existing care,
    # and the proposed sites on top so they are never hidden.
    layers = [
        pdk.Layer("ScatterplotLayer", data=ring, get_position="[lon, lat]", get_radius="radius_m",
                  get_fill_color=ui.RGB_AMBER + [22], get_line_color=ui.RGB_AMBER + [140],
                  stroked=True, line_width_min_pixels=1, pickable=False),
        ui.dots(pts, ui.RGB_HARBOR, 4, alpha=170),
        ui.dots(have, ui.RGB_SPRUCE, 6),
        ui.dots(new, ui.RGB_AMBER, 10, alpha=255),
    ]
    ui.deck(layers, pd.concat([pts, have, new]), tooltip="<b>{name}</b><br/>{detail}", height=520)
    st.caption("Shaded rings show the worst-case trip from each proposed site.")

with curve_col:
    st.subheader("How many sites are worth it?")
    curve = pd.DataFrame({"New sites": range(1, len(curve_plan.radius_history_km) + 1),
                          "Longest trip (km)": curve_plan.radius_history_km})
    line = alt.Chart(curve).mark_line(point=alt.OverlayMarkDef(color=ui.SPRUCE, size=40),
                                      color=ui.SPRUCE).encode(
        x=alt.X("New sites:Q", axis=alt.Axis(tickMinStep=1)),
        y=alt.Y("Longest trip (km):Q", scale=alt.Scale(zero=True)),
        tooltip=["New sites", alt.Tooltip("Longest trip (km):Q", format=".1f")])
    # Amber point marks the k currently chosen with the slider.
    marker = alt.Chart(curve[curve["New sites"] == len(plan.sites)]).mark_point(
        size=160, filled=True, color=ui.AMBER).encode(x="New sites:Q", y="Longest trip (km):Q")
    st.altair_chart((line + marker).properties(height=300), width="stretch")
    st.caption("Each added site is chosen given the earlier ones, so this curve comes from a "
               "single run of the planner.")

st.download_button("Download proposed sites (CSV)",
                   new[["name", "lat", "lon"]].to_csv(index=False), "proposed_sites.csv", "text/csv")
