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

import threading
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

import pandas as pd

from .algorithms.access_gaps import GapPlan, farthest_first, nearest_distances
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


@dataclass(frozen=True)
class Summary:
    """Everything the PA Insights and Home pages show for one specialty."""
    data: pd.DataFrame              # prepared rows for the specialty ("" = everyone)
    overview: Overview
    by_zip: pd.DataFrame            # clinicians per ZIP code, with positions
    top_specialties: pd.DataFrame
    top_cities: pd.DataFrame
    thinnest: Optional[pd.DataFrame]  # towns with the least of the specialty (None for everyone)


# Each summary is a few grouped passes over up to 180k rows. On a small cloud
# server that is seconds, so each one is computed once per process and kept.
# The lock stops a page and the background warm-up from computing the same
# one twice at the same moment.
_SUMMARY_LOCK = threading.RLock()


@lru_cache(maxsize=64)
def _summary(key: str) -> Summary:
    data = load(key or None)
    return Summary(
        data=data,
        overview=overview(data),
        by_zip=clinicians_by_zip(data),
        top_specialties=top_specialties(data),
        top_cities=top_cities(data),
        thinnest=thinnest_specialty_coverage(load(), key) if key else None,
    )


def summary(specialty: Optional[str] = None) -> Summary:
    """Cached summary for ``specialty`` (None or "" for every clinician).

    The frames inside are shared between visitors, so callers must not
    modify them in place."""
    with _SUMMARY_LOCK:
        return _summary(specialty or "")


# ---------------------------------------------------------------------------
# Statewide maps
#
# The CMS file has ZIP codes but no coordinates, so each practice is placed at
# its ZIP code's centroid (data/zip_centroids_PA.csv, made by
# scripts/make_zip_centroids.py). Distances between centroids are accurate to
# a few kilometers, which is fine at the scale of a state.
# ---------------------------------------------------------------------------

CENTROIDS = cms_local.DATA_DIR / "zip_centroids_PA.csv"


@lru_cache(maxsize=1)
def zip_centroids() -> pd.DataFrame:
    """zip, type, city, county, lat, lon for every Pennsylvania ZIP code with a
    position. Empty if the file has not been made."""
    if not CENTROIDS.exists():
        return pd.DataFrame(columns=["zip", "type", "city", "county", "lat", "lon"])
    return pd.read_csv(CENTROIDS, dtype={"zip": str})


def clinicians_by_zip(frame: pd.DataFrame) -> pd.DataFrame:
    """Clinicians practicing in each ZIP code, with the ZIP's position.

    A clinician with offices in two ZIP codes counts once in each. ZIP codes
    without a known position are dropped (the caller can compare totals to
    see how many).
    """
    cols = ["zip", "city", "county", "lat", "lon", "clinicians"]
    if frame.empty:
        return pd.DataFrame(columns=cols)
    zips = frame.assign(zip=frame["zip"].astype(str).str[:5])
    counts = zips.drop_duplicates(["npi", "zip"]).groupby("zip")["npi"].nunique()
    counts = counts.rename("clinicians").reset_index()
    return counts.merge(zip_centroids(), on="zip")[cols]


@dataclass(frozen=True)
class SpecialtyGaps:
    plan: GapPlan               # farthest-first result over residential ZIP codes
    demand: pd.DataFrame        # residential ZIP codes; km_today to the nearest clinician now,
                                # km_after once the planned practices open
    existing: pd.DataFrame      # ZIP codes that have at least one such clinician


def specialty_gaps(frame: pd.DataFrame, specialty: str, k: int,
                   affordable_only: bool = False) -> SpecialtyGaps:
    """Where in the state is farthest from a clinician of ``specialty``, and
    which k ZIP codes would shrink that distance the most.

    Demand points are the residential (STANDARD) ZIP codes; existing care is
    every ZIP code with at least one clinician whose primary specialty
    contains ``specialty``. The planner is the same farthest-first
    2-approximation as the Access Gaps page, so with n residential ZIPs and
    E ZIPs that already have the specialty it runs in O(n(E + k)).

    With ``affordable_only`` only clinicians who accept Medicare's approved
    amount as full payment ("assignment", ind_assgn = Y) count as care, so the
    distances are to the nearest clinician a Medicare patient can see without
    being billed more than that amount.
    """
    spec = frame[frame["primary_specialty"].str.contains(specialty, case=False, regex=False)]
    if affordable_only:
        spec = spec[spec["ind_assgn"] == "Y"]
    existing = clinicians_by_zip(spec)
    demand = zip_centroids()
    demand = demand[demand["type"] == "STANDARD"].reset_index(drop=True)
    points = list(zip(demand["lat"], demand["lon"]))
    care = list(zip(existing["lat"], existing["lon"]))
    plan = farthest_first(points, care, k)
    return SpecialtyGaps(plan, demand.assign(km_today=nearest_distances(points, care),
                                             km_after=plan.nearest_km), existing)
