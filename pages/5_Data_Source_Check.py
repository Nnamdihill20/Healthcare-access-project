"""
Data Source Check: confirm each live public source answers from this machine.

Each probe is one small query with a known answer, so the whole page runs in a
few seconds. Results are not cached; this page is only useful if it is live.

Author: Ian DeGonia
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import streamlit as st  # noqa: E402
from healthcare_access.ui import apply_contour_background  # noqa: E402

from healthcare_access.sources import cms_local, cms_medicare, geocode, npi_registry, plannet  # noqa: E402
from healthcare_access.sources.http import SourceError  # noqa: E402

st.set_page_config(page_title="Data Source Check", layout="wide")
st.title("Data Source Check")
st.write("Runs one small live query against each source. Insurers that fail here "
         "should be removed from data/payer_endpoints.json.")
apply_contour_background()

# The local CMS file needs no network, so its status is shown up front.
files = cms_local.prepared_files()
if files:
    st.info("Local CMS file: " + ", ".join(f.name for f in files)
            + ". Medicare lookups for these states work even if the CMS service is down.")

if st.button("Run checks", type="primary"):
    def check(label, fn):
        try:
            detail = fn()
            st.success(f"{label}: OK, {detail}")
        except (SourceError, ValueError, KeyError) as err:
            st.error(f"{label}: FAILED, {err}")

    check("NPI Registry", lambda: f"{len(npi_registry.search(postal_code='16802', max_results=5))} "
                                  "providers returned for ZIP 16802")
    check("Census Geocoder", lambda: f"White House at "
          f"{geocode.geocode('1600 Pennsylvania Ave NW, Washington, DC 20500')}")
    # 1003000530 is a Pennsylvania clinician who appears in the CMS file.
    check("CMS Doctors and Clinicians",
          lambda: f"{len(cms_medicare.medicare_status(['1003000530']))} of 1 sample NPI found")
    for payer in plannet.load_payers():
        ok = plannet.ping(payer)
        (st.success if ok else st.error)(
            f"{payer.name}: {'OK' if ok else 'FAILED, the directory did not answer a test search'} "
            f"({payer.base_url})")
