"""
NPPES NPI Registry (CMS): every individual and organizational provider in
the United States.

Endpoint : https://npiregistry.cms.hhs.gov/api/?version=2.1
Auth     : none
Limits   : ``limit`` ≤ 200 per page and ``skip`` ≤ 1000, so one query can
           return at most 1,200 records. Narrow by ZIP, city or specialty.

Author: Ian DeGonia
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..models import Provider
from .http import request_json

API_URL = "https://npiregistry.cms.hhs.gov/api/"
PAGE_SIZE = 200
MAX_SKIP = 1000


def _location_address(record: Dict[str, Any]) -> Dict[str, Any]:
    """The practice ("LOCATION") address; mailing address only as a fallback."""
    addresses = record.get("addresses") or []
    for a in addresses:
        if a.get("address_purpose") == "LOCATION":
            return a
    return addresses[0] if addresses else {}


# NPPES reports sex as "F"/"M". Older responses used the key "gender".
_SEX = {"F": "Female", "M": "Male"}


def _clean(value: Any) -> str:
    """NPPES pads empty name parts with "--", and some records spell out "NMN"
    (no middle name); treat those as blank."""
    value = str(value or "").strip()
    return "" if value.upper() in ("--", "-", "NMN") else value


def _display_name(record: Dict[str, Any]) -> str:
    basic = record.get("basic") or {}
    if record.get("enumeration_type") == "NPI-2":
        return basic.get("organization_name") or basic.get("name") or "Unknown organization"
    parts = [_clean(basic.get(k)) for k in ("first_name", "middle_name", "last_name")]
    name = " ".join(p for p in parts if p).title()
    cred = _clean(basic.get("credential"))
    return f"{name}, {cred}" if cred else name


def parse_record(record: Dict[str, Any]) -> Provider:
    """Convert one NPI Registry result into a Provider (not yet geocoded)."""
    addr = _location_address(record)
    basic = record.get("basic") or {}
    is_org = record.get("enumeration_type") == "NPI-2"
    # address_2 is usually a suite or floor; it is kept because the geocoder
    # ignores it and people need it to find the office.
    street = " ".join(x for x in (addr.get("address_1", ""), addr.get("address_2", "")) if x)
    taxonomies = frozenset(t["desc"] for t in record.get("taxonomies") or [] if t.get("desc"))
    # NPPES stores ZIP+4 (e.g. 168021234); the app works with 5-digit ZIPs.
    zip5 = (addr.get("postal_code") or "")[:5]
    return Provider(
        npi=str(record["number"]),
        name=_display_name(record),
        is_organization=is_org,
        specialties=taxonomies,
        address=street.title(),
        city=(addr.get("city") or "").title(),
        state=addr.get("state") or "",
        postal_code=zip5,
        phone=addr.get("telephone_number") or "",
        credential="" if is_org else _clean(basic.get("credential")),
        gender="" if is_org else _SEX.get(_clean(basic.get("sex") or basic.get("gender")).upper(), ""),
        first_name="" if is_org else _clean(basic.get("first_name")).title(),
        last_name="" if is_org else _clean(basic.get("last_name")).title(),
    )


def search(*, postal_code: Optional[str] = None, city: Optional[str] = None,
           state: Optional[str] = None, taxonomy_description: Optional[str] = None,
           enumeration_type: Optional[str] = None, max_results: int = 400) -> List[Provider]:
    """Search the registry, following pages until ``max_results`` or the end.

    The registry rejects a query whose only criterion is ``state``.
    Only active providers are returned by the registry.
    """
    if not (postal_code or city or taxonomy_description):
        raise ValueError("Give a ZIP code, a city or a specialty (state alone is not accepted).")

    params: Dict[str, Any] = {"version": "2.1", "limit": PAGE_SIZE}
    for key, val in (("postal_code", postal_code), ("city", city), ("state", state),
                     ("taxonomy_description", taxonomy_description),
                     ("enumeration_type", enumeration_type)):
        if val:
            params[key] = val

    # Page through the results 200 at a time. A provider can appear on two pages
    # if the registry changes between requests, so NPIs already seen are skipped.
    providers: List[Provider] = []
    seen = set()
    skip = 0
    while len(providers) < max_results and skip <= MAX_SKIP:
        page = request_json(API_URL, {**params, "skip": skip})
        # Bad queries come back as HTTP 200 with an "Errors" list, not an HTTP error.
        if "Errors" in page:
            raise ValueError("; ".join(e.get("description", "") for e in page["Errors"]))
        results = page.get("results") or []
        for rec in results:
            p = parse_record(rec)
            if p.npi not in seen:
                seen.add(p.npi)
                providers.append(p)
        # A short page means there are no more results.
        if len(results) < PAGE_SIZE:
            break
        skip += PAGE_SIZE
    return providers[:max_results]
