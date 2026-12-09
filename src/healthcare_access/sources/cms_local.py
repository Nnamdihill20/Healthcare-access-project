"""
Local copy of the CMS Doctors and Clinicians file (prepared by
scripts/prepare_clinicians.py).

When a prepared file exists in data/, Medicare lookups are answered from it:
no network request, constant time per NPI after a one-time load, and results
that do not depend on the CMS API being up. NPIs from states not in the file
fall back to the live API (see pipeline.py).

Load: O(r) for r rows. Lookup: O(1) expected per NPI (hash map).

Author: Ian DeGonia
"""

from __future__ import annotations

import threading
from functools import lru_cache
from pathlib import Path
from typing import Dict, FrozenSet, Iterable, Tuple

import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[3] / "data"


def prepared_files() -> list[Path]:
    """Every data/clinicians_*.csv.gz, e.g. clinicians_PA.csv.gz."""
    return sorted(DATA_DIR.glob("clinicians_*.csv.gz"))


@lru_cache(maxsize=1)
def load_index() -> Tuple[Dict[str, Dict[str, bool]], FrozenSet[str]]:
    """(NPI -> {"enrolled", "accepts_assignment", "telehealth"}, states covered).
    Cached for the life of the process."""
    index: Dict[str, Dict[str, bool]] = {}
    states = set()
    for path in prepared_files():
        # Only three columns are needed here, which keeps the load fast.
        frame = pd.read_csv(path, dtype=str, keep_default_na=False,
                            usecols=["npi", "state", "ind_assgn", "telehealth"])
        states.update(frame["state"].unique())
        # A clinician has one row per address/group; they count as accepting
        # assignment (or offering telehealth) if any of those rows says "Y".
        flags = frame.assign(a=frame["ind_assgn"] == "Y", t=frame["telehealth"] == "Y")
        flags = flags.groupby("npi")[["a", "t"]].any()
        for npi, a, t in zip(flags.index, flags["a"], flags["t"]):
            # Merge with an earlier file in case two prepared files overlap.
            prev = index.get(npi, {})
            index[npi] = {"enrolled": True,
                          "accepts_assignment": bool(a) or prev.get("accepts_assignment", False),
                          "telehealth": bool(t) or prev.get("telehealth", False)}
    return index, frozenset(states)


def covers(state: str) -> bool:
    """True if a prepared file includes this state, so its lookups can stay local."""
    return state.upper() in load_index()[1]


def medicare_status(npis: Iterable[str]) -> Dict[str, Dict[str, bool]]:
    """Same shape as cms_medicare.medicare_status(), so the two are interchangeable.
    NPIs missing from the result are not enrolled (in the covered states)."""
    index, _ = load_index()
    return {n: index[n] for n in npis if n in index}


# Reading the prepared files is the slowest step in the app (about 180k rows),
# and several pages and a background warm-up can ask at the same moment. The
# lock makes the second caller wait for the first read instead of repeating it.
_FRAME_LOCK = threading.Lock()


@lru_cache(maxsize=1)
def _read_all() -> pd.DataFrame:
    files = prepared_files()
    if not files:
        return pd.DataFrame()
    return pd.concat((pd.read_csv(p, dtype=str, keep_default_na=False) for p in files),
                     ignore_index=True)


def frame() -> pd.DataFrame:
    """All prepared rows (for the PA Insights page, the API and the report).

    Read once per process and shared, so callers must not modify it in place:
    filtering, ``assign`` and the like return new frames and are fine."""
    with _FRAME_LOCK:
        return _read_all()
