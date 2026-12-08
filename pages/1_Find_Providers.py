"""
Find Providers: real providers near the patient that take their insurance.

Flow of the page:
    1. The user enters an address, insurance and optional filters
       (specialty, provider gender, distance, how many to show).
    2. The address is geocoded, then pipeline.lookup() pulls every provider in
       that ZIP code from the NPI Registry and marks which ones take the
       chosen insurance.
    3. rank_providers() keeps the k closest matches. Each result gets links
       to driving and public-transit directions in Google Maps.

Author: Ian DeGonia
"""

import sys
from pathlib import Path

# Streamlit runs this file directly, so src/ has to be put on the path by hand.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from healthcare_access import pipeline  # noqa: E402
from healthcare_access.algorithms import rank_providers  # noqa: E402
from healthcare_access.directions import directions_url  # noqa: E402
from healthcare_access.sources import geocode  # noqa: E402
from healthcare_access.sources.http import SourceError  # noqa: E402
from healthcare_access.ui import (COLOR_PATIENT, COLOR_PROVIDER, insurance_options,  # noqa: E402
                                  map_frame, apply_contour_background)

st.set_page_config(page_title="Find Providers", layout="wide")
st.title("Find Providers")
apply_contour_background()

# Only insurances the app can actually check are offered.
options = insurance_options()
GENDERS = ["Any", "Female", "Male"]

with st.form("search"):
    c1, c2, c3, c4 = st.columns([3, 2, 1, 1])
    street = c1.text_input("Street address", placeholder="123 Main St")
    city = c2.text_input("City")
    state = c3.text_input("State", max_chars=2).upper()
    zip5 = c4.text_input("ZIP", max_chars=5)
    c5, c6, c7, c8, c9 = st.columns([2, 2, 1, 1, 1])
    insurance = c5.selectbox("Insurance", list(options), format_func=options.get)
    specialty = c6.text_input("Specialty (optional)", placeholder="e.g. Family Medicine")
    # Some patients prefer a provider of a particular gender; NPPES records it
    # for individual providers (organizations have none, so they drop out).
    gender = c7.selectbox("Provider gender", GENDERS)
    max_km = c8.number_input("Within (km)", 1, 200, 25)
    # k: how many providers are listed and drawn on the map (1 to 100).
    k = c9.number_input("Show", 1, 100, 15)
    submitted = st.form_submit_button("Search", type="primary")

if submitted:
    # The Census geocoder needs a full street address; a ZIP alone won't match.
    if not (street and city and state and zip5.isdigit() and len(zip5) == 5):
        st.error("Enter a full street address, city, two-letter state and 5-digit ZIP.")
        st.stop()

    home_address = f"{street}, {city}, {state} {zip5}"
    with st.spinner("Locating your address…"):
        try:
            home = geocode.geocode(home_address)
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

    candidates = report.providers
    if gender != "Any":
        candidates = [p for p in candidates if p.gender == gender]

    # Keep the k nearest providers that pass the insurance, specialty and
    # distance filters. This decides how many dots end up on the map.
    results = rank_providers(home[0], home[1], candidates, insurance=insurance,
                             specialty=specialty or None, k=int(k), max_km=float(max_km))
    st.session_state["last_providers"] = report.providers   # reused by Access Gaps

    # Read left to right, the figures show how many providers survive each step.
    for w in report.warnings:
        st.warning(w)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Providers in ZIP", report.found)
    m2.metric("Located on map", report.geocoded)
    m3.metric("Medicare-enrolled", report.medicare_enrolled if insurance == "medicare" else "—")
    m4.metric("Insurer checked", report.payer_checked or "—")
    # A directory that times out is not proof a provider is out of network.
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

    def full_address(p):
        return f"{p.address}, {p.city}, {p.state} {p.postal_code}"

    table = pd.DataFrame([{
        "Distance (km)": round(r.distance_km, 2),
        "Provider": r.provider.name,
        "Credential": r.provider.credential or "—",
        "Gender": r.provider.gender or "—",
        "Specialty": "; ".join(sorted(r.provider.specialties)),
        "Address": full_address(r.provider),
        "Phone": r.provider.phone,
        # Directions open in Google Maps from the address the user typed.
        # Transit shows bus and train options where the area has them.
        "Drive": directions_url(home_address, full_address(r.provider), "driving"),
        "Transit": directions_url(home_address, full_address(r.provider), "transit"),
        "NPI": r.provider.npi,
    } for r in results])
    st.dataframe(
        table, hide_index=True, width="stretch",
        column_config={
            "Drive": st.column_config.LinkColumn("Drive", display_text="Driving directions"),
            "Transit": st.column_config.LinkColumn("Transit", display_text="Bus / train"),
        },
    )
    st.download_button("Download results (CSV)", table.to_csv(index=False), "providers.csv", "text/csv")
    st.caption("Blue = you, green = providers. Directions open in Google Maps. Call the office "
               "to confirm coverage and book; directories can lag behind contract changes.")
