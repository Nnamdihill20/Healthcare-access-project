"""
PA Insights: who practices where in Pennsylvania, from the CMS Doctors and
Clinicians file.

All numbers come from data/clinicians_PA.csv.gz through insights.py, the same
functions the /insights/pa API endpoint uses, so the page and the API always
agree. The file has one row per clinician, enrollment, group and address, so
anything counted as "clinicians" is de-duplicated on NPI first.

Author: Ian DeGonia
"""

import sys
from pathlib import Path

# Streamlit runs this file directly, so src/ is added to the path by hand.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import altair as alt  # noqa: E402
import streamlit as st  # noqa: E402

from healthcare_access import insights, ui  # noqa: E402

ui.page("Pennsylvania's clinicians",
        "Every Medicare-enrolled clinician in Pennsylvania, from the CMS Doctors and "
        "Clinicians file. Filter by specialty to see where that care is concentrated "
        "and where it is thin.")


# Cached per specialty, so switching back and forth in the dropdown does not
# re-read the file each time.
@st.cache_data(show_spinner="Loading the CMS file")
def _load(specialty):
    return insights.load(specialty or None)


everyone = _load("")
if everyone.empty:
    st.info("No prepared CMS file was found. Run `python scripts/prepare_clinicians.py "
            "--download --states PA` and reload this page.")
    st.stop()

# Empty string stands for "All specialties" in the dropdown.
specialties = [""] + sorted(everyone["primary_specialty"].unique())
choice = st.selectbox("Specialty", specialties,
                      format_func=lambda s: s.title() if s else "All specialties")
data = _load(choice)
stats = insights.overview(data)

ui.figures([
    (f"{stats.clinicians:,}", "clinicians"),
    (f"{stats.locations:,}", "practice locations", "harbor"),
    (f"{stats.full_assignment_share:.1%}", "accept Medicare's amount in full", "amber"),
    (f"{stats.telehealth_share:.1%}", "offer telehealth"),
])

left, right = st.columns(2, gap="large")
with left:
    # With no specialty picked, show the biggest specialties statewide. With one
    # picked, that chart would be a single bar, so show the towns where the
    # specialty is scarcest instead (computed against everyone, not the filtered set).
    if not choice:
        st.subheader("Largest specialties")
        spec = insights.top_specialties(data).assign(specialty=lambda d: d["specialty"].str.title())
        st.altair_chart(alt.Chart(spec).mark_bar(color=ui.SPRUCE, cornerRadiusEnd=2).encode(
            x=alt.X("clinicians:Q", title="Clinicians"),
            y=alt.Y("specialty:N", sort="-x", title=None),
            tooltip=["specialty", "clinicians"]).properties(height=420), width="stretch")
    else:
        st.subheader("Towns with the least of this specialty")
        thin = insights.thinnest_specialty_coverage(everyone, choice)
        st.caption("Towns with at least 20 clinicians of any kind, ranked by how few practice "
                   f"{choice.title()}.")
        st.dataframe(thin.rename(columns={"city": "Town", "all_clinicians": "All clinicians",
                                          "specialty_clinicians": choice.title()}),
                     hide_index=True, width="stretch", height=420)
with right:
    st.subheader("Where they practice")
    towns = insights.top_cities(data)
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
