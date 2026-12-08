"""
Healthcare Access Project: Streamlit entry point and navigation.

Run locally:

    streamlit run app.py

This file only defines the sidebar. Each page lives in pages/ and is run by
st.navigation, grouped by who it is for. Page titles here are what the
sidebar shows; the file names keep their numbers so they sort in order.

Author: Ian DeGonia
"""

import streamlit as st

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
