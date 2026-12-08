"""
CMS Provider Data Catalog: Doctors and Clinicians National Downloadable File.

Every clinician enrolled in Medicare appears in this file (one row per
clinician / enrollment / group / address). Presence of an NPI therefore means
the clinician is enrolled in Medicare and can see Original Medicare patients.
The ``ind_assgn`` column further says whether they accept the Medicare-approved
amount as payment in full ("Y"), which matters for out-of-pocket cost.

Endpoint : https://data.cms.gov/provider-data/api/1/datastore/query/{dataset}/0
Dataset  : mj5m-pzi6  (National Downloadable File; checked November 2026)
Auth     : none. Page size ≤ 1500 rows per request.

Author: Ian DeGonia
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List

from .http import SourceError, request_json

DATASET_ID = "mj5m-pzi6"
QUERY_URL = f"https://data.cms.gov/provider-data/api/1/datastore/query/{DATASET_ID}/0"
# Keeps each request body small; 100 NPIs at up to ~15 rows each fits in
# one 1500-row page.
BATCH = 100          # NPIs per request


def _assignment_value(row: Dict[str, Any]) -> str:
    """Column names have varied between releases; find the individual
    assignment column by name rather than by a fixed key."""
    for key in ("ind_assgn", "ind_assn", "clinician_accepts_medicare_assignment"):
        if key in row:
            return str(row[key]).strip().upper()
    for key, val in row.items():
        if "assgn" in key.lower() and "grp" not in key.lower():
            return str(val).strip().upper()
    return ""


def parse_rows(rows: Iterable[Dict[str, Any]]) -> Dict[str, Dict[str, bool]]:
    """NPI -> {"enrolled": True, "accepts_assignment": bool}.

    A clinician listed at several addresses accepts assignment if any row says
    "Y".
    """
    out: Dict[str, Dict[str, bool]] = {}
    for row in rows:
        npi = str(row.get("npi") or row.get("NPI") or "").strip()
        if not npi:
            continue
        info = out.setdefault(npi, {"enrolled": True, "accepts_assignment": False})
        if _assignment_value(row) == "Y":
            info["accepts_assignment"] = True
    return out


def medicare_status(npis: Iterable[str]) -> Dict[str, Dict[str, bool]]:
    """Look up Medicare enrollment for many NPIs; NPIs absent from the result
    are not enrolled in Medicare."""
    npis = sorted({n for n in npis if n and n.isdigit()})
    result: Dict[str, Dict[str, bool]] = {}
    for i in range(0, len(npis), BATCH):
        chunk = npis[i:i + BATCH]
        body = {
            "conditions": [{"property": "npi", "value": chunk, "operator": "in"}],
            "limit": 1500,
            "results": True,
            "keys": True,
        }
        # The POST form with an "in" condition asks for all 100 NPIs at once.
        try:
            page = request_json(QUERY_URL, method="POST", json_body=body)
        except SourceError:
            # If the POST form is rejected, fall back to one GET per NPI using
            # the documented query-string form. Slower, but always accepted.
            rows: List[Dict[str, Any]] = []
            for npi in chunk:
                page = request_json(QUERY_URL, {
                    "conditions[0][property]": "npi",
                    "conditions[0][value]": npi,
                    "conditions[0][operator]": "=",
                    "limit": 50,
                })
                rows.extend(page.get("results") or [])
            result.update(parse_rows(rows))
            continue
        result.update(parse_rows(page.get("results") or []))
    return result
