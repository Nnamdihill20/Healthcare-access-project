"""
Summary statistics over the prepared CMS Doctors and Clinicians file.

Shared by the PA Insights page and the REST API so both report identical
numbers. Every function is a single grouped pass over the r rows of the
prepared file: O(r) expected time with hash-based grouping.

The file has one row per clinician × enrollment × group × address, so counts
of clinicians always de-duplicate on NPI first.

Author: Ian DeGonia
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import pandas as pd

from .sources import cms_local


@dataclass(frozen=True)
class Overview:
    clinicians: int
    locations: int
    cities: int
    specialties: int
    full_assignment_share: float     # share of clinicians accepting Medicare's amount in full
    telehealth_share: float          # share of clinicians flagged as offering telehealth


def load(specialty: Optional[str] = None) -> pd.DataFrame:
    """Prepared rows, optionally restricted to a primary specialty
    (case-insensitive substring)."""
    frame = cms_local.frame()
    if frame.empty or not specialty:
        return frame
    return frame[frame["primary_specialty"].str.contains(specialty, case=False, regex=False)]


def per_clinician(frame: pd.DataFrame) -> pd.DataFrame:
    """One row per NPI: a clinician accepts assignment / offers telehealth if
    any of their rows says so."""
    if frame.empty:
        return frame
    flags = frame.assign(accepts=frame["ind_assgn"].eq("Y"),
                         telehealth=frame["telehealth"].eq("Y"))
    return flags.groupby("npi").agg(
        primary_specialty=("primary_specialty", "first"),
        city=("city", "first"),
        accepts=("accepts", "max"),          # any row "Y" -> True
        telehealth=("telehealth", "max"),
    ).reset_index()


def overview(frame: pd.DataFrame) -> Overview:
    """Headline numbers for the home page, PA Insights page and API."""
    if frame.empty:
        return Overview(0, 0, 0, 0, 0.0, 0.0)
    people = per_clinician(frame)
    return Overview(
        clinicians=len(people),
        locations=frame[["address", "city", "zip"]].drop_duplicates().shape[0],
        cities=frame["city"].nunique(),
        specialties=frame["primary_specialty"].nunique(),
        full_assignment_share=float(people["accepts"].mean()),
        telehealth_share=float(people["telehealth"].mean()),
    )


def top_specialties(frame: pd.DataFrame, n: int = 15) -> pd.DataFrame:
    """The n most common primary specialties, counting each clinician once."""
    people = per_clinician(frame)
    if people.empty:
        return pd.DataFrame(columns=["specialty", "clinicians"])
    counts = people["primary_specialty"].value_counts().head(n)
    return counts.rename_axis("specialty").reset_index(name="clinicians")


def top_cities(frame: pd.DataFrame, n: int = 15) -> pd.DataFrame:
    """Clinicians practicing in each city (a clinician can count in several)."""
    if frame.empty:
        return pd.DataFrame(columns=["city", "clinicians"])
    counts = frame.drop_duplicates(["npi", "city"])["city"].str.title().value_counts().head(n)
    return counts.rename_axis("city").reset_index(name="clinicians")


def thinnest_specialty_coverage(frame: pd.DataFrame, specialty: str, n: int = 15) -> pd.DataFrame:
    """Cities with the fewest clinicians of ``specialty`` among cities that
    have any clinicians at all: candidate gaps for that specialty."""
    if frame.empty:
        return pd.DataFrame(columns=["city", "all_clinicians", "specialty_clinicians"])
    # One row per clinician per town, so a clinician with two offices in the
    # same town is counted once there.
    pairs = frame.drop_duplicates(["npi", "city"])
    total = pairs.groupby("city")["npi"].nunique()
    spec = pairs[pairs["primary_specialty"].str.contains(specialty, case=False, regex=False)]
    have = spec.groupby("city")["npi"].nunique()
    out = pd.DataFrame({"all_clinicians": total, "specialty_clinicians": have}).fillna(0)
    # A town with 3 clinicians and no cardiologist isn't a meaningful gap, so
    # only towns with at least 20 clinicians of any kind are ranked.
    out = out[out["all_clinicians"] >= 20].astype(int)
    out = out.sort_values(["specialty_clinicians", "all_clinicians"], ascending=[True, False])
    return out.head(n).rename_axis("city").reset_index().assign(city=lambda d: d["city"].str.title())
