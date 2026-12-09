"""
PA Insights: who practices where in Pennsylvania, from the CMS Doctors and
Clinicians file.

All numbers come from data/clinicians_PA.csv.gz through insights.py, the same
functions the /insights/pa API endpoint uses, so the page and the API always
agree. The file has one row per clinician, enrollment, group and address, so
anything counted as "clinicians" is de-duplicated on NPI first.

The statewide map places each practice at its ZIP code's centroid. With a
specialty picked, the map can instead show how far every residential ZIP code
is from the nearest clinician of that specialty, and where the farthest-first
planner would put k new practices to shorten the longest of those distances.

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

ui.page("Pennsylvania's clinicians",
        "Every Medicare-enrolled clinician in Pennsylvania, from the CMS Doctors and "
        "Clinicians file. Filter by specialty to see where that care is concentrated "
        "and where it is thin.")


# insights.summary() computes the counts, charts and ZIP code totals for a
# specialty once per server process and keeps them, so moving between pages
# or back to an earlier specialty does not redo them.
everyone = insights.summary().data
if everyone.empty:
    st.info("No prepared CMS file was found. Run `python scripts/prepare_clinicians.py "
            "--download --states PA` and reload this page.")
    st.stop()

# Empty string stands for "All specialties" in the dropdown.
specialties = [""] + sorted(everyone["primary_specialty"].unique())
choice = st.selectbox("Specialty", specialties,
                      format_func=lambda s: s.title() if s else "All specialties")
summary = insights.summary(choice)
data, stats = summary.data, summary.overview

ui.figures([
    (f"{stats.clinicians:,}", "clinicians"),
    (f"{stats.locations:,}", "practice locations", "harbor"),
    (f"{stats.full_assignment_share:.1%}", "accept Medicare's amount in full", "amber"),
    (f"{stats.telehealth_share:.1%}", "offer telehealth"),
])



@st.cache_data(show_spinner="Measuring distances across the state")
def _gaps(specialty, k, affordable_only=False):
    return insights.specialty_gaps(insights.summary(specialty).data, specialty, k,
                                   affordable_only)


st.subheader("Map of Pennsylvania")
by_zip = summary.by_zip
if by_zip.empty:
    st.info("No ZIP code positions found. Run `python scripts/make_zip_centroids.py` to make "
            "data/zip_centroids_PA.csv.")
else:
    views = ["Where they practice"] + (["Farthest from this specialty"] if choice else [])
    view = st.radio("Show", views, horizontal=True, label_visibility="collapsed")

    if view == "Where they practice":
        # One circle per ZIP code. Area grows with the number of clinicians, so
        # the radius goes with the square root of the count.
        circles = by_zip.assign(
            radius_m=(by_zip["clinicians"] ** 0.5) * 450,
            name=lambda d: d["city"] + " " + d["zip"],
            detail=lambda d: d["clinicians"].map("{:,} clinicians".format))
        layer = pdk.Layer("ScatterplotLayer", data=circles, get_position="[lon, lat]",
                          get_radius="radius_m", get_fill_color=ui.RGB_SPRUCE + [120],
                          get_line_color=[255, 255, 255], line_width_min_pixels=1,
                          stroked=True, pickable=True, radius_min_pixels=2)
        ui.deck([layer], circles, tooltip="<b>{name}</b><br/>{detail}", height=480)
        st.caption(f"Circle area is proportional to the clinicians practicing in each ZIP code. "
                   f"{len(by_zip):,} ZIP codes; practices in ZIP codes without a known position "
                   "are not drawn.")
    else:
        k = st.slider("New practices to place", 1, 15, 5)
        # Affordable access: count only clinicians who accept Medicare's
        # approved amount as full payment, so the distances are to care a
        # Medicare patient can use without being billed more than that.
        affordable = st.toggle("Count only clinicians who accept Medicare's approved amount",
                               help="Clinicians who accept assignment cannot bill a Medicare "
                                    "patient more than Medicare's approved amount.")
        gaps = _gaps(choice, k, affordable)
        plan, demand = gaps.plan, gaps.demand
        worst = max(plan.radius_before_km, 1.0)
        figs = [
            (f"{len(gaps.existing):,}", "ZIP codes with this specialty"),
            (f"{plan.radius_before_km:.0f} km", "farthest any town is today", "harbor"),
            (f"{plan.radius_after_km:.0f} km", f"with {len(plan.sites)} new practice(s)", "amber"),
            (f"{(demand['km_today'] > 30).mean():.0%}", "of residential ZIP codes over 30 km away"),
        ]
        if affordable:
            # The extra distance affordability costs: nearest affordable
            # clinician minus nearest clinician of any kind, for each town.
            extra = demand["km_today"] - _gaps(choice, k).demand["km_today"]
            figs[0] = (f"{extra.max():.0f} km", "most extra travel for affordable care")
            figs[3] = (f"{(extra > 5).mean():.1%}", "of towns travel 5+ km more for it")
            demand = demand.assign(extra_km=extra)
        ui.figures(figs)
        # Residential ZIP codes colored by distance to the nearest clinician of
        # this specialty, existing ZIP codes in spruce, proposed ones in amber.
        towns = demand.assign(
            color=[ui.distance_rgb(km, worst) for km in demand["km_today"]],
            name=lambda d: d["city"] + " " + d["zip"],
            detail=lambda d: d["km_today"].map("{:.0f} km today".format)
                             + d["km_after"].map(", {:.0f} km with the proposed practices".format))
        sites = demand.iloc[plan.sites].assign(
            name=lambda d: [f"Proposed practice {n + 1}: {c}" for n, c in enumerate(d["city"])],
            detail=lambda d: d["county"], radius_m=plan.radius_after_km * 1000)
        layers = [
            ui.rings(sites, "radius_m", ui.RGB_AMBER),
            pdk.Layer("ScatterplotLayer", data=towns, get_position="[lon, lat]",
                      get_fill_color="color", radius_min_pixels=3, radius_max_pixels=9,
                      get_radius=900, pickable=True, opacity=0.85),
            ui.dots(gaps.existing.assign(name=lambda d: d["city"] + " " + d["zip"],
                                         detail=lambda d: d["clinicians"].map(
                                             "{:,} in this ZIP code".format)),
                    ui.RGB_INK, 4, alpha=200),
            ui.dots(sites, ui.RGB_AMBER, 10, alpha=255),
        ]
        map_col, side = st.columns([3, 2], gap="large")
        with map_col:
            ui.legend([("Has this specialty", ui.INK), ("Proposed practices", ui.AMBER)])
            ui.distance_scale(worst, f"Distance today to the nearest {choice.title()} clinician")
            ui.deck(layers, towns, tooltip="<b>{name}</b><br/>{detail}", height=480)
            st.caption("Amber rings show the longest remaining trip after the proposed "
                       "practices open. Distances are straight-line between ZIP code centroids. "
                       "Only Pennsylvania clinicians are in the file, so towns on the state line "
                       "may have closer care just across the border.")
        with side:
            st.markdown("**Farthest towns today**")
            far = demand.nlargest(10, "km_today")[["city", "county", "km_today", "km_after"]]
            far["county"] = far["county"].str.replace(" County", "", regex=False)
            st.dataframe(far.rename(columns={"city": "Town", "county": "County",
                                             "km_today": "Km today", "km_after": "Km after"})
                         .round(1),
                         hide_index=True, width="stretch")
            curve = pd.DataFrame({"Practices added": range(0, len(plan.radius_history_km) + 1),
                                  "Longest trip (km)": [plan.radius_before_km]
                                  + plan.radius_history_km})
            st.altair_chart(alt.Chart(curve).mark_line(point=True, color=ui.SPRUCE).encode(
                x=alt.X("Practices added:Q", axis=alt.Axis(tickMinStep=1)),
                y=alt.Y("Longest trip (km):Q", scale=alt.Scale(zero=True)),
                tooltip=["Practices added", alt.Tooltip("Longest trip (km):Q", format=".1f")],
            ).properties(height=200), width="stretch")

left, right = st.columns(2, gap="large")
with left:
    # With no specialty picked, show the biggest specialties statewide. With one
    # picked, that chart would be a single bar, so show the towns where the
    # specialty is scarcest instead (computed against everyone, not the filtered set).
    if not choice:
        st.subheader("Largest specialties")
        spec = summary.top_specialties.assign(specialty=lambda d: d["specialty"].str.title())
        st.altair_chart(alt.Chart(spec).mark_bar(color=ui.SPRUCE, cornerRadiusEnd=2).encode(
            x=alt.X("clinicians:Q", title="Clinicians"),
            y=alt.Y("specialty:N", sort="-x", title=None),
            tooltip=["specialty", "clinicians"]).properties(height=420), width="stretch")
    else:
        st.subheader("Towns with the least of this specialty")
        thin = summary.thinnest
        st.caption("Towns with at least 20 clinicians of any kind, ranked by how few practice "
                   f"{choice.title()}.")
        st.dataframe(thin.rename(columns={"city": "Town", "all_clinicians": "All clinicians",
                                          "specialty_clinicians": choice.title()}),
                     hide_index=True, width="stretch", height=420)
with right:
    st.subheader("Where they practice")
    towns = summary.top_cities
    st.altair_chart(alt.Chart(towns).mark_bar(color=ui.HARBOR, cornerRadiusEnd=2).encode(
        x=alt.X("clinicians:Q", title="Clinicians"),
        y=alt.Y("city:N", sort="-x", title=None),
        tooltip=["city", "clinicians"]).properties(height=420), width="stretch")

with st.expander("Search clinicians"):
    # Plain substring search (regex off, so characters like "(" in a name are safe).
    q = st.text_input("Name, town or facility")
    view = data
    if q:
        mask = (data["last_name"].str.contains(q, case=False, regex=False)
                | data["first_name"].str.contains(q, case=False, regex=False)
                | data["city"].str.contains(q, case=False, regex=False)
                | data["facility"].str.contains(q, case=False, regex=False))
        view = data[mask]
    st.dataframe(view.head(500), hide_index=True, width="stretch")
    st.caption(f"Showing up to 500 of {len(view):,} matching rows.")

st.caption("Source: CMS Provider Data Catalog, Doctors and Clinicians National Downloadable "
           "File, Pennsylvania rows. One row per clinician, enrollment, group and address.")
