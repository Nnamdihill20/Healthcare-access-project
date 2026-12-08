"""
Healthcare Access Project: Streamlit entry point (home page).

Run locally:

    streamlit run app.py

Pages (in the pages/ folder) are listed in the sidebar automatically.

Author: Ian DeGonia
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import streamlit as st  # noqa: E402
from healthcare_access.ui import apply_contour_background  # noqa: E402

st.set_page_config(page_title="Healthcare Access Project", layout="wide")
apply_contour_background()

st.title("Healthcare Access Project")
st.write(
    "Algorithmic decision support for finding affordable, in-network care and "
    "for scheduling a clinic's waitlist fairly."
)

col1, col2 = st.columns(2)
with col1:
    st.subheader("For patients")
    st.markdown(
        "- **Find Providers**: real providers near an address, filtered to those "
        "that take your insurance, ranked by distance, with driving and bus/train directions."
    )
    st.subheader("For clinics")
    st.markdown(
        "- **Clinic Scheduler**: assign a waitlist to open slots, minimizing "
        "urgency-weighted wait plus travel; compares a greedy baseline with the "
        "optimal Hungarian assignment.\n"
        "- **Access Gaps**: choose where k new or mobile clinic sites shorten the "
        "longest trip any patient has to make."
    )
with col2:
    st.subheader("Data")
    st.markdown(
        "- **Dataset Scanner**: profile any healthcare CSV and see which pages it can feed.\n"
        "- **Data Source Check**: confirm each live public source is reachable."
    )
    st.subheader("Live sources")
    st.markdown(
        "CMS NPPES NPI Registry · CMS Doctors and Clinicians · insurer FHIR provider "
        "directories (CMS-9115-F) · US Census Geocoder"
    )

st.caption("Use the sidebar to open a page.")