"""
Insurer provider directories (FHIR R4, Da Vinci PDex Plan-Net).

Under the CMS Interoperability and Patient Access final rule (CMS-9115-F),
Medicare Advantage organizations, state Medicaid and CHIP programs, their
managed-care plans, and QHP issuers on the federal exchange must publish a
Provider Directory API that requires no user authentication. These
directories list the providers a payer has contracted with, so finding a
provider's NPI in a payer's directory means the provider is in at least one of
that payer's networks.

Configured payers live in ``data/payer_endpoints.json``:

    [{"key": "ibx", "name": "Independence Blue Cross (PA)",
      "base_url": "https://eapics.ibx.com/provider/v1/fhir",
      "search": "name"}]

To add a payer, find its "provider directory API" developer page, copy the
FHIR base URL, and add an entry. The Data Source Check page tests each one.

Two ways of finding a provider, set per payer with "search":
    identifier (default)  GET {base}/Practitioner?identifier={npi}
                          GET {base}/Organization?identifier={npi}
    name                  GET {base}/Practitioner?family={last}&given={first}
                          GET {base}/Organization?name={organization name}
Some servers (IBX's, for one) ignore the identifier parameter and return an
unfiltered page of results, so they have to be searched by name. Either way,
a provider only counts as listed if a returned record carries its NPI.

Author: Ian DeGonia
"""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .http import SourceError, request_json

ENDPOINTS_FILE = Path(__file__).resolve().parents[3] / "data" / "payer_endpoints.json"
NPI_SYSTEM = "http://hl7.org/fhir/sid/us-npi"


@dataclass(frozen=True)
class Payer:
    """One insurer directory from data/payer_endpoints.json."""
    key: str          # short id used as the insurance key everywhere else
    name: str         # shown in the insurance dropdown
    base_url: str     # FHIR R4 base, without a trailing slash
    search: str = "identifier"   # "identifier" or "name" (see module docstring)


def load_payers(path: Path = ENDPOINTS_FILE) -> List[Payer]:
    """Configured insurers. A missing or broken file just means no insurers,
    so the app still runs with self-pay and Medicare."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [Payer(e["key"], e["name"], e["base_url"].rstrip("/"), e.get("search", "identifier"))
            for e in raw]


def insurance_options() -> Dict[str, str]:
    """Insurance key -> label, limited to insurances the app can verify:
    self-pay (every provider), Original Medicare (CMS enrollment) and each
    configured insurer directory."""
    opts = {"self-pay": "Self-pay or uninsured (every provider)", "medicare": "Original Medicare"}
    for p in load_payers():
        opts[p.key] = p.name
    return opts


# Pure parsing helpers (unit-tested without network access)

def bundle_resources(bundle: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [e["resource"] for e in bundle.get("entry") or [] if "resource" in e]


def resource_has_npi(resource: Dict[str, Any], npi: str) -> bool:
    """True if any identifier on the resource equals the NPI.
    Servers that ignore the search parameter return unrelated records, so the
    match is re-checked here rather than trusting a non-empty bundle."""
    for ident in resource.get("identifier") or []:
        if str(ident.get("value", "")).strip() == npi and (
                ident.get("system") in (None, "", NPI_SYSTEM)):
            return True
    return False


# Network queries

# Words that NPPES includes in organization names but insurers often leave out.
_ORG_SUFFIXES = re.compile(r"[,.]|\b(LLC|LLP|PLLC|INC|PC|LTD)\b", re.IGNORECASE)


def _search_params(provider, by_name: bool) -> Optional[tuple]:
    """(resource type, query params) for one provider, or None when a name
    search is asked for but the provider has no usable name."""
    resource = "Organization" if provider.is_organization else "Practitioner"
    if not by_name:
        return resource, {"identifier": provider.npi}
    if provider.is_organization:
        name = " ".join(_ORG_SUFFIXES.sub(" ", provider.name).split())
        return (resource, {"name": name}) if name else None
    if not (provider.last_name and provider.first_name):
        return None
    return resource, {"family": provider.last_name, "given": provider.first_name}


def in_directory(payer: Payer, provider) -> Optional[bool]:
    """True / False when the payer's directory answered; None when it could not
    be reached (an unreachable directory is not evidence of being out of network)."""
    query = _search_params(provider, by_name=payer.search == "name")
    if query is None:
        return False
    resource, params = query
    try:
        bundle = request_json(f"{payer.base_url}/{resource}", params)
    except SourceError:
        return None
    return any(resource_has_npi(r, provider.npi) for r in bundle_resources(bundle))


def check_many(payer: Payer, providers: Iterable, workers: int = 8) -> Dict[str, Optional[bool]]:
    """Directory membership for many providers, queried concurrently.
    Network I/O dominates, so threads give a near-linear speed-up up to the
    payer's rate limit."""
    providers = list(providers)
    # Eight requests in flight at once; more than that risks being rate limited.
    # pool.map keeps results in input order, so zip() lines them back up.
    with ThreadPoolExecutor(max_workers=workers) as pool:
        answers = pool.map(lambda v: in_directory(payer, v), providers)
        return {v.npi: a for v, a in zip(providers, answers)}


def ping(payer: Payer) -> bool:
    """True if the payer's FHIR server answers a one-record search.

    A search is used instead of /metadata because some directories (IBX's)
    answer /metadata with an error while their searches work fine.
    """
    resource = "Practitioner"
    try:
        bundle = request_json(f"{payer.base_url}/{resource}", {"_count": 1}, ttl_s=0, retries=0)
        return bundle.get("resourceType") == "Bundle"
    except SourceError:
        return False
