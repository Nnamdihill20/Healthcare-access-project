"""
Find Providers — real providers near the patient that take their insurance.

Author: Ian DeGonia
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402  


from healthcare_access import pipeline  # noqa: E402
from healthcare_access.algorithms import rank_providers  # noqa: E402
from healthcare_access.sources import geocode  # noqa: E402
from healthcare_access.sources.http import SourceError  # noqa: E402
from healthcare_access.ui import (COLOR_PATIENT, COLOR_PROVIDER, insurance_options,  # noqa: E402
                                  map_frame, apply_contour_background)

st.set_page_config(page_title="Find Providers", layout="wide")
st.title("Find Providers")
apply_contour_background()

options = insurance_options()

with st.form("search"):
    c1, c2, c3, c4 = st.columns([3, 2, 1, 1])
    street = c1.text_input("Street address", placeholder="123 Main St")
    city = c2.text_input("City")
    state = c3.text_input("State", max_chars=2).upper()
    zip5 = c4.text_input("ZIP", max_chars=5)
    c5, c6, c7, c8 = st.columns([2, 2, 1, 1])
    insurance = c5.selectbox("Insurance", list(options), format_func=options.get)
    specialty = c6.text_input("Specialty (optional)", placeholder="e.g. Family Medicine")
    max_km = c7.number_input("Within (km)", 1, 200, 25)
    k = c8.number_input("Show", 1, 100, 15)
    submitted = st.form_submit_button("Search", type="primary")

if submitted:
    if not (street and city and state and zip5.isdigit() and len(zip5) == 5):
        st.error("Enter a full street address, city, two-letter state and 5-digit ZIP.")
        st.stop()

    with st.spinner("Locating your address…"):
        try:
            home = geocode.geocode(f"{street}, {city}, {state} {zip5}")
        except SourceError as err:
            st.error(f"The Census geocoder could not be reached: {err}")
            st.stop()
    if home is None:
        st.error("The Census geocoder found no match for that address. Check the spelling.")
        st.stop()

    with st.spinner("Searching the NPI Registry and checking insurance…"):
        try:
            report = pipeline.lookup(home[0], home[1], insurance=insurance,
                                     postal_code=zip5, specialty=specialty or None)
        except (SourceError, ValueError) as err:
            st.error(str(err))
            st.stop()

    results = rank_providers(home[0], home[1], report.providers, insurance=insurance,
                             specialty=specialty or None, k=int(k), max_km=float(max_km))
    st.session_state["last_providers"] = report.providers   # reused by Access Gaps

    for w in report.warnings:
        st.warning(w)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Providers in ZIP", report.found)
    m2.metric("Located on map", report.geocoded)
    m3.metric("Medicare-enrolled", report.medicare_enrolled if insurance == "medicare" else "—")
    m4.metric("Insurer checked", report.payer_checked or "—")
    if report.payer_unknown:
        st.info(f"The insurer directory did not answer for {len(report.payer_unknown)} provider(s); "
                "they are left out rather than guessed.")

    if not results:
        st.warning("No matching providers. Try a wider distance, another specialty or a nearby ZIP.")
        st.stop()

    rows = [{"lat": home[0], "lon": home[1], "color": COLOR_PATIENT, "size": 120}]
    rows += [{"lat": r.provider.lat, "lon": r.provider.lon, "color": COLOR_PROVIDER, "size": 80}
             for r in results]
    st.map(map_frame(rows), latitude="lat", longitude="lon", color="color", size="size")

    table = pd.DataFrame([{
        "Distance (km)": round(r.distance_km, 2),
        "Provider": r.provider.name,
        "Specialty": "; ".join(sorted(r.provider.specialties)),
        "Address": f"{r.provider.address}, {r.provider.city}, {r.provider.state} {r.provider.postal_code}",
        "Phone": r.provider.phone,
        "NPI": r.provider.npi,
    } for r in results])
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption("Blue = you, green = providers. Call the office to confirm coverage and "
               "book; directories can lag behind contract changes.")
