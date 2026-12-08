"""
Data Source Check: confirm each live public source answers from this machine.

Author: Ian DeGonia
"""

import sys
from pathlib import Path

# Streamlit runs this file directly, so src/ is added to the path by hand.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import streamlit as st  # noqa: E402

from healthcare_access import ui  # noqa: E402
from healthcare_access.sources import cms_local, cms_medicare, geocode, npi_registry, plannet  # noqa: E402
from healthcare_access.sources.http import SourceError  # noqa: E402

ui.page("Check the live data sources",
        "Sends one small live query to each source from this computer. Remove any insurer "
        "that fails here from data/payer_endpoints.json.")

# The local CMS file (made by scripts/prepare_clinicians.py) does not need the
# network, so its status is shown before any check is run.
files = cms_local.prepared_files()
if files:
    st.success("Local CMS file: " + ", ".join(f.name for f in files)
               + " (Medicare lookups for these states need no network)")
else:
    st.info("No local CMS file. Medicare lookups will use the live CMS API.")

if st.button("Run checks", type="primary"):
    # Run one probe and show green or red. Each probe is tiny on purpose so the
    # whole page takes a few seconds and doesn't eat into any rate limit.
    def check(label, fn):
        try:
            detail = fn()
            st.success(f"{label} answered: {detail}")
        except (SourceError, ValueError, KeyError) as err:
            st.error(f"{label} did not answer: {err}")

    # Known inputs with known answers: a State College ZIP, the White House
    # address, and an NPI that appears in the CMS Pennsylvania file.
    check("NPI Registry", lambda: f"{len(npi_registry.search(postal_code='16802', max_results=5))} "
                                  "providers returned for ZIP 16802")
    check("Census Geocoder", lambda: f"White House at "
          f"{geocode.geocode('1600 Pennsylvania Ave NW, Washington, DC 20500')}")
    check("CMS Doctors and Clinicians",
          lambda: f"{len(cms_medicare.medicare_status(['1003000530']))} of 1 sample NPI found")
    # Each insurer directory has to answer its /metadata endpoint with a FHIR
    # CapabilityStatement; anything else means the base URL is wrong or down.
    for payer in plannet.load_payers():
        ok = plannet.ping(payer)
        if ok:
            st.success(f"{payer.name} directory answered ({payer.base_url})")
        else:
            st.error(f"{payer.name} directory did not answer with a FHIR CapabilityStatement "
                     f"({payer.base_url})")
