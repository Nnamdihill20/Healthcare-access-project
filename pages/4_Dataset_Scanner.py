"""
Dataset Scanner: profile healthcare CSVs and show which pages they can feed.

Author: Ian DeGonia
"""

import sys
from dataclasses import asdict
from pathlib import Path

# Streamlit runs this file directly, so src/ is added to the path by hand.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from healthcare_access import ui  # noqa: E402
from healthcare_access.dataset_scanner import profile, usable_for  # noqa: E402

ui.page("Profile a CSV file",
        "Upload one or more CSV files, such as a CMS provider file or a clinic export, to see "
        "each column's type, gaps and range, and which pages the file can feed.")

files = st.file_uploader("CSV files", type="csv", accept_multiple_files=True)
for f in files or []:
    st.subheader(f.name)
    try:
        # Read everything as text first; profile() works out which columns are
        # really numbers or dates. The row cap keeps a huge file (like the national
        # CMS file) from using all the memory in the browser session.
        frame = pd.read_csv(f, dtype=str, keep_default_na=False, nrows=200_000)
    except (ValueError, UnicodeDecodeError) as err:
        st.error(f"Could not read {f.name}: {err}")
        continue
    st.write(f"{len(frame):,} rows × {len(frame.columns)} columns"
             + (" (first 200,000 rows)" if len(frame) == 200_000 else ""))
    # Empty strings count as missing values in the profile.
    prof = profile(frame.replace("", pd.NA))
    uses = usable_for(prof)
    if uses:
        st.success("This file can feed: " + ", ".join(uses))
    st.dataframe(pd.DataFrame([asdict(p) for p in prof]), hide_index=True,
                 width="stretch")
    with st.expander("Preview"):
        st.dataframe(frame.head(50), width="stretch")
