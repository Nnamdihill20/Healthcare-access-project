"""
Find Providers: real providers near the patient that take their insurance.

Flow of the page:
    1. The user fills in an address, insurance and optional filters
       (specialty, provider gender, distance limit, how many to show).
    2. The address is geocoded, then pipeline.lookup() pulls every provider in
       that ZIP code from the NPI Registry and marks which ones take the
       chosen insurance.
    3. rank_providers() keeps the k closest matches, which are drawn on the
       map and listed next to it. Each result gets links to driving and
       public-transit directions in Google Maps.

The search result is kept in session_state, so moving the map or clicking the
download button does not re-run the network calls.

Author: Ian DeGonia
"""

import html
import math
import sys
from pathlib import Path

# Streamlit runs this file directly, so src/ has to be put on the path by hand
# before the package can be imported.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from healthcare_access import pipeline, ui  # noqa: E402
from healthcare_access.algorithms import rank_providers  # noqa: E402
from healthcare_access.directions import directions_url  # noqa: E402
from healthcare_access.models import MEDICARE  # noqa: E402
from healthcare_access.sources import geocode  # noqa: E402
from healthcare_access.sources.http import SourceError  # noqa: E402
from healthcare_access.summary_pdf import build_summary  # noqa: E402

ui.page("Find a provider",
        "Enter your home address and insurance. Results are real providers registered "
        "in your ZIP code, filtered to those your insurance covers, nearest first.")

# Only insurances we can actually check are offered (self-pay, Medicare, and
# insurers listed in data/payer_endpoints.json).
options = ui.insurance_options()
GENDERS = ["Any", "Female", "Male"]

# Search form. Inside a form, nothing re-runs until the button is pressed.
with st.form("search"):
    c1, c2, c3, c4 = st.columns([3, 2, 1, 1])
    street = c1.text_input("Street address", placeholder="1 University Dr")
    city = c2.text_input("City", placeholder="State College")
    state = c3.text_input("State", max_chars=2, placeholder="PA").upper()
    zip5 = c4.text_input("ZIP", max_chars=5, placeholder="16801")
    c5, c6, c7, c8, c9 = st.columns([2, 2, 1, 1, 1])
    insurance = c5.selectbox("Insurance", list(options), format_func=options.get)
    specialty = c6.text_input("Specialty", placeholder="Family Medicine (optional)")
    # The NPI Registry records sex as F or M for individual providers only;
    # organizations have none, so picking a gender also drops clinics.
    gender = c7.selectbox("Provider gender", GENDERS)
    max_km = c8.number_input("Within (km)", 1, 200, 25)
    # k = how many providers end up on the map and in the list (min 1, max 100, default 15).
    k = c9.number_input("Results", 1, 100, 15)
    # Affordability and access filters, from the CMS Doctors and Clinicians
    # file. Only clinicians in that file have an answer, so ticking either box
    # also drops organizations and clinicians the file does not list.
    c10, c11 = st.columns(2)
    only_assign = c10.checkbox(
        "Only providers who accept Medicare's approved amount",
        help="These clinicians take Medicare's approved amount as full payment, so a Medicare "
             "patient cannot be billed more than that (no balance billing).")
    only_tele = c11.checkbox("Only providers who offer telehealth",
                             help="Visits by video or phone, which removes the trip for some care.")
    submitted = st.form_submit_button("Search providers", type="primary")

if submitted:
    # The Census geocoder needs a full street address; a ZIP on its own will not match.
    if not (street and city and len(state) == 2 and zip5.isdigit() and len(zip5) == 5):
        st.error("Enter a street address, city, two-letter state and five-digit ZIP code.")
        st.stop()

    home_address = f"{street}, {city}, {state} {zip5}"
    with st.status("Searching", expanded=False) as status:
        # Step 1: the patient's own coordinates, needed for every distance.
        status.update(label="Locating your address")
        try:
            home = geocode.geocode(home_address)
        except SourceError as err:
            status.update(label="Address lookup failed", state="error")
            st.error(f"The Census geocoder could not be reached: {err}")
            st.stop()
        if home is None:
            status.update(label="Address not found", state="error")
            st.error("The Census geocoder found no match for that address. Check the street "
                     "number and spelling, then search again.")
            st.stop()

        # Step 2: providers in the ZIP, geocoded and tagged with the insurance they take.
        status.update(label="Finding providers and checking insurance")
        try:
            report = pipeline.lookup(home[0], home[1], insurance=insurance,
                                     postal_code=zip5, specialty=specialty or None)
        except (SourceError, ValueError) as err:
            status.update(label="Search failed", state="error")
            st.error(str(err))
            st.stop()
        status.update(label="Search complete", state="complete")

    # Save everything the rest of the page needs. The Access Gaps page also
    # reads last_providers so it can use this search as "existing care".
    st.session_state["last_search"] = (home, home_address, report, insurance, specialty, gender,
                                       int(k), float(max_km))
    st.session_state["last_filters"] = (only_assign, only_tele)
    st.session_state["last_providers"] = report.providers

# Nothing searched yet in this session, so there is nothing to show below the form.
if "last_search" not in st.session_state:
    st.stop()

home, home_address, report, insurance, specialty, gender, k, max_km = st.session_state["last_search"]

# Step 3: keep the k nearest providers that pass the insurance, specialty and
# distance filters. This is where the number of dots on the map is decided.
only_assign, only_tele = st.session_state.get("last_filters", (False, False))
candidates = report.providers
if gender != "Any":
    candidates = [p for p in candidates if p.gender == gender]
if only_assign:
    candidates = [p for p in candidates if p.accepts_assignment]
if only_tele:
    candidates = [p for p in candidates if p.telehealth]
results = rank_providers(home[0], home[1], candidates, insurance=insurance,
                         specialty=specialty or None, k=k, max_km=max_km)

# Summary figures. Read left to right they show how many providers survive
# each step, which explains why the final list can be much shorter than the
# number registered in the ZIP.
for w in report.warnings:
    st.warning(w)
ui.figures([
    (f"{report.found:,}", "registered in this ZIP code"),
    (f"{report.geocoded:,}", "placed on the map", "harbor"),
    (f"{report.medicare_enrolled:,}" if insurance == MEDICARE else f"{report.payer_checked:,}",
     "enrolled in Medicare" if insurance == MEDICARE else "checked with your insurer", "amber"),
    (f"{len(results)}", f"match within {max_km:g} km"),
])
# A directory that times out is not proof a provider is out of network, so
# those providers are dropped and the user is told how many.
if report.payer_unknown:
    st.info(f"Your insurer's directory did not answer for {len(report.payer_unknown)} provider(s). "
            "They are left out rather than guessed.")

if not results:
    st.warning("No provider matches yet. Widen the distance, clear the specialty, or try a "
               "neighboring ZIP code.")
    st.stop()

# Map data: one row per provider dot plus a separate row for the patient.
# "name" and "detail" fill the hover tooltip.
points = pd.DataFrame([{
    "lat": r.provider.lat, "lon": r.provider.lon, "name": r.provider.name,
    "detail": f"{r.distance_km:.1f} km, {'; '.join(sorted(r.provider.specialties))}",
} for r in results])
you = pd.DataFrame([{"lat": home[0], "lon": home[1], "name": "Your address", "detail": ""}])

def full_address(p):
    return f"{p.address}, {p.city}, {p.state} {p.postal_code}"


map_col, list_col = st.columns([5, 6], gap="large")
with map_col:
    ui.legend([("You", ui.HARBOR), ("Providers", ui.SPRUCE)])
    # Rings at 1, 5 and 10 km and the search limit show distance at a glance.
    # The map is framed on the results, so rings larger than that run off the edge.
    radii = sorted({r for r in (1.0, 5.0, 10.0, max_km) if r <= max_km})
    circles = pd.DataFrame([{"lat": home[0], "lon": home[1], "radius_m": r * 1000}
                            for r in radii])
    # Green dots for providers (size 7), a larger blue dot for the patient.
    # The patient layer goes last so it is drawn on top.
    # Frame the map a little beyond the farthest result (at least 1 km), so
    # the patient is in the middle and the nearest ring gives the scale.
    # One degree of latitude is about 111.2 km; a degree of longitude is that
    # times cos(latitude).
    dlat = max(1.2 * max(r.distance_km for r in results), 1.0) / 111.2
    dlon = dlat / math.cos(math.radians(home[0]))
    edge = pd.DataFrame({"lat": [home[0] + dlat, home[0] - dlat, home[0], home[0]],
                         "lon": [home[1], home[1], home[1] + dlon, home[1] - dlon]})
    ui.deck([ui.rings(circles, "radius_m", ui.RGB_HARBOR, filled=False),
             ui.dots(points, ui.RGB_SPRUCE, 7), ui.dots(you, ui.RGB_HARBOR, 10)],
            pd.concat([points, you]), tooltip="<b>{name}</b><br/>{detail}", height=520,
            frame=edge)
    st.caption("Rings mark " + ", ".join(f"{r:g} km" for r in radii) + " from your address.")

with list_col:
    # The list is plain HTML (styled by .ha-result in ui.py) because a
    # dataframe can't lay out distance, name and phone this way. Every
    # value from the registry is escaped before it goes into the HTML.
    rows = []
    for r in results:
        p = r.provider
        # Credential and gender only exist for individual providers, so the
        # line is built from whichever of the two is present.
        who = ", ".join(x for x in (p.credential, p.gender) if x)
        perks = ui.access_notes(p)
        perk_line = f'<span class="ha-perk">{html.escape(perks)}</span><br/>' if perks else ""
        drive = directions_url(home_address, full_address(p), "driving")
        transit = directions_url(home_address, full_address(p), "transit")
        rows.append(
            '<div class="ha-result">'
            f'<div class="km">{r.distance_km:.1f}<small> km</small></div>'
            f'<div><div class="name">{html.escape(p.name)}</div>'
            f'<div class="meta">{html.escape(who) + "<br/>" if who else ""}'
            f'{html.escape("; ".join(sorted(p.specialties)))}<br/>'
            f'{html.escape(full_address(p))}<br/>'
            f'{perk_line}'
            f'<a href="{html.escape(drive)}" target="_blank">Driving directions</a> &nbsp;'
            f'<a href="{html.escape(transit)}" target="_blank">Bus / train</a></div></div>'
            f'<div class="phone">{ui.format_phone(p.phone)}</div></div>')
    st.markdown("".join(rows), unsafe_allow_html=True)

# Same results as a CSV, for anyone who wants to keep or print the list.
table = pd.DataFrame([{
    "distance_km": round(r.distance_km, 2), "name": r.provider.name, "npi": r.provider.npi,
    "credential": r.provider.credential, "gender": r.provider.gender,
    "accepts_medicare_assignment": r.provider.accepts_assignment,
    "telehealth": r.provider.telehealth,
    "specialties": "; ".join(sorted(r.provider.specialties)), "address": r.provider.address,
    "city": r.provider.city, "state": r.provider.state, "zip": r.provider.postal_code,
    "phone": ui.format_phone(r.provider.phone),
    "driving_directions": directions_url(home_address, full_address(r.provider), "driving"),
    "transit_directions": directions_url(home_address, full_address(r.provider), "transit"),
} for r in results])
# Two ways to keep the results: a CSV for spreadsheets, and a printable PDF
# with the same details plus clickable directions, for patients and caseworkers.
csv_col, pdf_col, _ = st.columns([1, 1, 3])
csv_col.download_button("Download results (CSV)", table.to_csv(index=False), "providers.csv",
                        "text/csv")
pdf_col.download_button(
    "Printable summary (PDF)",
    build_summary(results, home_address, insurance, options.get(insurance, insurance),
                  specialty, gender, max_km),
    "providers_near_you.pdf", "application/pdf", type="primary")
st.caption("Call the office to confirm coverage before booking; insurer directories can lag "
           "behind contract changes by up to 30 days.")
