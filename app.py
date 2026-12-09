"""
Healthcare Access Project: Streamlit entry point and navigation.

Run locally:

    streamlit run app.py

This file only defines the sidebar. Each page lives in pages/ and is run by
st.navigation, grouped by who it is for. Page titles here are what the
sidebar shows; the file names keep their numbers so they sort in order.

Author: Ian DeGonia
"""

import sys
from pathlib import Path

import streamlit as st

# Streamlit runs this file directly, so src/ is added to the path by hand.
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from healthcare_access import warmup  # noqa: E402


# cache_resource runs this once per server process: the first visit starts a
# background thread that loads the shared data, so later pages open quickly
# instead of each loading its data on first use.
@st.cache_resource(show_spinner=False)
def _start_warm_up():
    return warmup.start()


_start_warm_up()

pages = {
    "": [st.Page("pages/0_Home.py", title="Home", default=True)],
    "Patients": [st.Page("pages/1_Find_Providers.py", title="Find a provider")],
    "Clinics": [
        st.Page("pages/2_Clinic_Scheduler.py", title="Schedule a waitlist"),
        st.Page("pages/3_Access_Gaps.py", title="Plan new clinic sites"),
    ],
    "Data": [
        st.Page("pages/6_PA_Insights.py", title="Pennsylvania's clinicians"),
        st.Page("pages/4_Dataset_Scanner.py", title="Profile a CSV file"),
        st.Page("pages/5_Data_Source_Check.py", title="Check data sources"),
    ],
    "Algorithms": [st.Page("pages/7_How_It_Works.py", title="How the algorithms work")],
}

st.navigation(pages).run()
