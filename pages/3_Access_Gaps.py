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

from healthcare_access import insights, ui  # noqa: E402
from healthcare_access.algorithms import farthest_first, haversine_km  # noqa: E402
from healthcare_access.algorithms.access_gaps import nearest_distances  # noqa: E402
from healthcare_access.data_loader import InputError, location_points  # noqa: E402
from healthcare_access.sources.http import SourceError  # noqa: E402

ui.page("Plan new clinic sites",
        "Upload where patients live and choose where care already is. The planner picks "
        "sites that cut the longest trip any patient makes, and is guaranteed to land within "
        "twice the best possible distance.")

# The sample uses real public data: the centers of the residential ZIP codes in
# seven central Pennsylvania counties as "patients", and the family medicine
# practices in the CMS file as existing care.
SAMPLE_COUNTIES = ["Centre", "Clearfield", "Clinton", "Huntingdon", "Mifflin", "Juniata", "Blair"]
use_sample = st.toggle("Use the central Pennsylvania sample (real ZIP codes and CMS practices)")

c1, c2 = st.columns(2, gap="large")
f_pat = None if use_sample else c1.file_uploader(
    "Patient locations (lat, lon, or address, city, state, zip)", type="csv")
care_options = ["Upload a CSV", "Providers from my last search", "None"]
if use_sample:
    care_options = ["Family medicine practices (CMS)", "None"]
source = c2.radio("Existing care", care_options, horizontal=True)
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


if not (f_pat or use_sample):
    st.info("Upload patient locations to start planning, or switch on the sample above.")
    st.stop()


@st.cache_data
def sample_points():
    """(patients, family medicine practices) for the sample counties."""
    zips = insights.zip_centroids()
    area = zips[zips["county"].str.replace(" County", "", regex=False).isin(SAMPLE_COUNTIES)]
    homes = area[area["type"] == "STANDARD"]
    practices = insights.clinicians_by_zip(insights.load("FAMILY"))
    # Practices just outside the sample area still serve it, so a margin of
    # about 30 km around the counties is kept.
    near = practices[practices["lat"].between(homes["lat"].min() - 0.3, homes["lat"].max() + 0.3)
                     & practices["lon"].between(homes["lon"].min() - 0.4,
                                                homes["lon"].max() + 0.4)]
    return (list(zip(homes["lat"], homes["lon"])), list(zip(near["lat"], near["lon"])))


# location_points accepts lat/lon columns or full addresses (which get
# geocoded). Rows that can't be placed are skipped.
try:
    if use_sample:
        patients, sample_care = sample_points()
        existing = sample_care if source.startswith("Family") else []
    elif source == "Upload a CSV":
        patients = location_points(f_pat)
        existing = location_points(f_prov) if f_prov else []
    elif source.startswith("Providers"):
        patients = location_points(f_pat)
        # Reuse the providers found on the Find a provider page in this session.
        existing = [(p.lat, p.lon) for p in st.session_state.get("last_providers", [])
                    if p.lat is not None]
        if not existing:
            st.warning("There is no search in this session yet. Run Find a provider first, "
                       "or upload provider locations.")
    else:
        patients = location_points(f_pat)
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

# Distance from each patient to the nearest care before the new sites open.
# Without existing care there is no "before", so only the planned state is shown.
before_km = nearest_distances(patients, existing) if existing else None
after_km = plan.nearest_km

# Which proposed site each patient would use: the nearest one, but only if it
# beats the patient's existing care. That gives each site its own reach
# (the farthest patient it serves) and how many patients it takes on.
sites = [patients[i] for i in plan.sites]
served = [0] * len(sites)
reach = [0.0] * len(sites)
for idx, (la, lo) in enumerate(patients):
    if not sites:
        break
    d, j = min((haversine_km(la, lo, sla, slo), j) for j, (sla, slo) in enumerate(sites))
    if before_km is None or d < before_km[idx]:
        served[j] += 1
        reach[j] = max(reach[j], d)

# One table per map layer. Each has name/detail columns for the hover tooltip.
pts = pd.DataFrame(patients, columns=["lat", "lon"]).assign(
    name="Patient", km_after=after_km,
    km_before=before_km if before_km is not None else after_km)
pts["detail"] = [f"{b:.1f} km to care today, {a:.1f} km with the new sites"
                 if before_km is not None else f"{a:.1f} km to the nearest site"
                 for b, a in zip(pts["km_before"], pts["km_after"])]
have = pd.DataFrame(existing, columns=["lat", "lon"]).assign(name="Existing provider", detail="")
new = pd.DataFrame([{
    "lat": la, "lon": lo, "name": f"Proposed site {n + 1}",
    "detail": f"serves {served[n]:,} patient(s), farthest {reach[n]:.1f} km",
    "patients_served": served[n], "reach_km": round(reach[n], 2),
    # A ring needs some size to be seen, so a site serving only itself gets 300 m.
    "radius_m": max(reach[n], 0.3) * 1000,
} for n, (la, lo) in enumerate(sites)],
    columns=["lat", "lon", "name", "detail", "patients_served", "reach_km", "radius_m"])

map_col, curve_col = st.columns([3, 2], gap="large")
with map_col:
    views = (["With the new sites", "Today"] if before_km is not None else ["With the new sites"])
    views.append("Heatmap of long trips")
    view = st.radio("Map", views, horizontal=True, label_visibility="collapsed")
    # Both colored views share one scale, set by the worst trip today, so the
    # change between them is visible as a change of color.
    worst = max(max(pts["km_before"]), 1.0)

    if view == "Heatmap of long trips":
        # Each patient adds heat in proportion to their trip, so bright areas
        # are where many patients still travel far after the new sites open.
        layers = [
            pdk.Layer("HeatmapLayer", data=pts, get_position="[lon, lat]", get_weight="km_after",
                      radius_pixels=40, opacity=0.75,
                      color_range=[ui.RGB_SPRUCE + [0], ui.RGB_SPRUCE, ui.RGB_AMBER,
                                   ui.RGB_BRICK]),
            ui.dots(have, ui.RGB_INK, 4, alpha=200),
            ui.dots(new, ui.RGB_AMBER, 9, alpha=255),
        ]
        ui.legend([("Existing care", ui.INK), ("Proposed sites", ui.AMBER)])
        caption = ("Heat is weighted by each patient's trip with the new sites in place, so the "
                   "brightest areas are where the next site would help most.")
    else:
        km = pts["km_after"] if view == "With the new sites" else pts["km_before"]
        colored = pts.assign(color=[ui.distance_rgb(x, worst) for x in km])
        layers = [pdk.Layer("ScatterplotLayer", data=colored, get_position="[lon, lat]",
                            get_fill_color="color", radius_min_pixels=4, radius_max_pixels=12,
                            get_radius=40, pickable=True, opacity=0.85),
                  ui.dots(have, ui.RGB_INK, 4, alpha=200)]
        if view == "With the new sites":
            # Rings underneath the site markers, sized to each site's own reach.
            layers = [ui.rings(new, "radius_m", ui.RGB_AMBER)] + layers
            layers.append(ui.dots(new, ui.RGB_AMBER, 10, alpha=255))
        ui.legend([("Existing care", ui.INK)] + ([("Proposed sites", ui.AMBER)]
                                                 if view == "With the new sites" else []))
        ui.distance_scale(worst, "Patient's trip to the nearest care")
        caption = ("Each ring reaches the farthest patient that site would serve. Hover a site "
                   "to see how many patients it takes on." if view == "With the new sites"
                   else "Patients colored by their trip to existing care today.")
    ui.deck(layers, pd.concat([pts, have, new]), tooltip="<b>{name}</b><br/>{detail}", height=520)
    st.caption(caption)

with curve_col:
    st.subheader("How many sites are worth it?")
    # With existing care the curve starts at 0 new sites (today's longest trip);
    # without it there is no finite starting value, so it starts at 1.
    history = curve_plan.radius_history_km
    start = 0 if existing else 1
    curve = pd.DataFrame({"New sites": range(start, len(history) + 1),
                          "Longest trip (km)": ([curve_plan.radius_before_km] if existing else [])
                          + history})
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
                   new[["name", "lat", "lon", "patients_served", "reach_km"]].to_csv(index=False),
                   "proposed_sites.csv", "text/csv")
