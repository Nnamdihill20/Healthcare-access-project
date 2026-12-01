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

from functools import lru_cache
from pathlib import Path
from typing import Dict, FrozenSet, Iterable, Tuple

import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[3] / "data"


def prepared_files() -> list[Path]:
    return sorted(DATA_DIR.glob("clinicians_*.csv.gz"))


@lru_cache(maxsize=1)
def load_index() -> Tuple[Dict[str, Dict[str, bool]], FrozenSet[str]]:
    """(NPI → {"enrolled", "accepts_assignment"}, states covered).
    Cached for the life of the process."""
    index: Dict[str, Dict[str, bool]] = {}
    states = set()
    for path in prepared_files():
        frame = pd.read_csv(path, dtype=str, keep_default_na=False,
                            usecols=["npi", "state", "ind_assgn"])
        states.update(frame["state"].unique())
        accepts = frame.groupby("npi")["ind_assgn"].agg(lambda s: (s == "Y").any())
        for npi, ok in accepts.items():
            prev = index.get(npi)
            index[npi] = {"enrolled": True,
                          "accepts_assignment": bool(ok) or bool(prev and prev["accepts_assignment"])}
    return index, frozenset(states)


def covers(state: str) -> bool:
    return state.upper() in load_index()[1]


def medicare_status(npis: Iterable[str]) -> Dict[str, Dict[str, bool]]:
    index, _ = load_index()
    return {n: index[n] for n in npis if n in index}


def frame() -> pd.DataFrame:
    """All prepared rows (for the Dataset Scanner and analysis in the report)."""
    files = prepared_files()
    if not files:
        return pd.DataFrame()
    return pd.concat((pd.read_csv(p, dtype=str, keep_default_na=False) for p in files),
                     ignore_index=True)
