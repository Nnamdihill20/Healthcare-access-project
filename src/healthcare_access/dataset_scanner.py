"""
Dataset scanner: profile any healthcare CSV before it is used.

For each column it reports type, missing values, distinct values and a range
or the most common values, and it recognizes the columns this project can use
(locations, NPIs, insurance, dates) so the user knows which page a file can
feed. Each column is scanned a constant number of times and distinct values
are counted by hashing, so profiling takes O(r · c) expected time for r rows
and c columns.

Author: Ian DeGonia
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List

import pandas as pd

NPI_RE = re.compile(r"^\d{10}$")

# Column-name hints -> role. Matching is on the lower-cased column name.
ROLE_HINTS: Dict[str, tuple] = {
    "latitude": ("lat", "latitude"),
    "longitude": ("lon", "lng", "long", "longitude"),
    "npi": ("npi",),
    "insurance": ("insurance", "payer", "plan", "coverage"),
    "address": ("address", "street", "adr_ln_1"),
    "zip": ("zip", "zipcode", "zip_code", "postal_code"),
}


@dataclass
class ColumnProfile:
    name: str
    dtype: str
    missing: int
    distinct: int
    summary: str
    role: str


def _role(name: str, col: pd.Series) -> str:
    """Guess what a column is for: first by its name, then (for NPIs) by its
    values, since NPI columns are often named something like 'prvdr_id'."""
    low = name.lower()
    for role, hints in ROLE_HINTS.items():
        if low in hints:
            return role
    # Checking the first 200 values is enough to tell, and stays fast on huge files.
    sample = col.dropna().astype(str).head(200)
    if len(sample) and sample.str.match(NPI_RE).mean() > 0.9:
        return "npi"
    return ""


def profile(frame: pd.DataFrame) -> List[ColumnProfile]:
    """One ColumnProfile per column of ``frame``."""
    out = []
    for name in frame.columns:
        col = frame[name]
        missing = int(col.isna().sum() + (col.astype(str).str.strip() == "").sum())
        # A column counts as numbers (or dates) when over 90% of its values parse,
        # so a few typos or "N/A" entries don't turn it into text.
        numeric = pd.to_numeric(col, errors="coerce")
        if numeric.notna().mean() > 0.9:
            dtype = "number"
            summary = f"min {numeric.min():g}, median {numeric.median():g}, max {numeric.max():g}"
        else:
            dates = pd.to_datetime(col, errors="coerce", format="mixed")
            if dates.notna().mean() > 0.9:
                dtype = "date"
                summary = f"{dates.min():%Y-%m-%d} to {dates.max():%Y-%m-%d}"
            else:
                dtype = "text"
                top = col.astype(str).value_counts().head(3)
                summary = ", ".join(f"{k} ({v})" for k, v in top.items())
        out.append(ColumnProfile(name, dtype, missing, int(col.nunique()), summary, _role(name, col)))
    return out


def usable_for(profiles: List[ColumnProfile]) -> List[str]:
    """Which app pages this file can feed, from the recognized roles."""
    roles = {p.role for p in profiles}
    uses = []
    if {"latitude", "longitude"} <= roles or {"address", "zip"} <= roles:
        uses.append("Plan new clinic sites (locations)")
    if "npi" in roles:
        uses.append("Medicare lookups through the API (NPIs)")
    if "insurance" in roles and ({"latitude", "longitude"} <= roles or "address" in roles):
        uses.append("Schedule a waitlist (patients)")
    return uses
