"""
Home page: what the app does and statewide figures.

The banner sentence and the figures on the right come from the prepared CMS
file. If that file is missing the page still works, it just leaves the
numbers out.

Author: Ian DeGonia
"""

import sys
from pathlib import Path

# Streamlit runs this file directly, so src/ is added to the path by hand.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import streamlit as st  # noqa: E402

from healthcare_access import insights, ui  # noqa: E402

# The home page has no title bar of its own (the banner replaces it), so it
# sets up the page and styling directly instead of calling ui.page().
st.set_page_config(page_title="Healthcare Access", layout="wide")
ui.styles_only()


# Reading and summarizing 182k rows is the slowest step in the app.
# insights.summary() does it once per server process (usually already done by
# the warm-up that app.py starts), so the home page only reads the result.
summary = insights.summary()
stats = summary.overview if not summary.data.empty else None

if stats:
    promise = (f"<strong>{stats.clinicians:,}</strong> Medicare-enrolled clinicians practice in "
               f"Pennsylvania across {stats.cities:,} towns. Find the ones near you that take your "
               "insurance, then see where care is still too far away.")
else:
    promise = ("Find nearby providers that take your insurance, schedule a clinic's waitlist "
               "fairly, and see where care is still too far away.")

st.markdown(f'<div class="ha-hero"><h1>Care you can reach and afford</h1><p>{promise}</p></div>',
            unsafe_allow_html=True)

# Left column: links to each tool, grouped by who uses it.
# Right column: statewide figures.
left, right = st.columns([3, 2], gap="large")
with left:
    st.subheader("For patients")
    st.page_link("pages/1_Find_Providers.py", label="Find a provider near you")
    st.caption("Real providers from the NPI Registry, checked against Medicare enrollment "
               "and insurer directories, ranked by distance.")

    st.subheader("For clinics")
    st.page_link("pages/2_Clinic_Scheduler.py", label="Schedule a waitlist")
    st.caption("Fits urgent patients in first while keeping total waiting and travel as low as "
               "possible. Compares a quick greedy pass with the optimal assignment.")
    st.page_link("pages/3_Access_Gaps.py", label="Plan new clinic sites")
    st.caption("Picks the sites that most shorten the longest trip any patient has to make.")

    st.subheader("Data")
    st.page_link("pages/6_PA_Insights.py", label="Explore Pennsylvania's clinicians")
    st.page_link("pages/4_Dataset_Scanner.py", label="Profile a CSV file")
    st.page_link("pages/5_Data_Source_Check.py", label="Check the live data sources")

with right:
    if stats:
        st.subheader("Pennsylvania today")
        ui.figures([(f"{stats.full_assignment_share:.1%}", "accept Medicare's amount as full payment")], 1)
        ui.figures([(f"{stats.telehealth_share:.1%}", "offer telehealth", "harbor")], 1)
        ui.figures([(f"{stats.specialties}", "primary specialties", "amber")], 1)
        st.caption("Source: CMS Doctors and Clinicians file, Pennsylvania rows.")
    else:
        st.info("Add a prepared CMS file (see data/README.md) to see statewide figures here.")
