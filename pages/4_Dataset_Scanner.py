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
from healthcare_access.ui import apply_contour_background  # noqa: E402

from healthcare_access.dataset_scanner import profile, usable_for  # noqa: E402

st.set_page_config(page_title="Dataset Scanner", layout="wide")
st.title("Dataset Scanner")
st.write("Upload one or more CSV files (for example CMS provider files or a clinic export)"
".")
apply_contour_background()

files = st.file_uploader("CSV files", type="csv", accept_multiple_files=True)
for f in files or []:
    st.subheader(f.name)
    try:
        frame = pd.read_csv(f, dtype=str, keep_default_na=False, nrows=200_000)
    except (ValueError, UnicodeDecodeError) as err:
        st.error(f"Could not read {f.name}: {err}")
        continue
    st.write(f"{len(frame):,} rows × {len(frame.columns)} columns"
             + (" (first 200,000 rows)" if len(frame) == 200_000 else ""))
    prof = profile(frame.replace("", pd.NA))
    uses = usable_for(prof)
    if uses:
        st.success("Can feed: " + ", ".join(uses))
    st.dataframe(pd.DataFrame([asdict(p) for p in prof]), hide_index=True,
                 width="stretch")
    with st.expander("Preview"):
        st.dataframe(frame.head(50), width="stretch")
