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

    [{"key": "capbluecross", "name": "Capital Blue Cross",
      "base_url": "https://providerdirectory-api.capbluecross.com/r4"}]

To add a payer, find its "provider directory API" developer page, copy the
FHIR base URL, and add an entry. The Data Source Check page tests each one.

Queries used (standard FHIR token search on the NPI):
    individual    GET {base}/Practitioner?identifier={npi}
    organization  GET {base}/Organization?identifier={npi}
    networks      GET {base}/PractitionerRole?practitioner=Practitioner/{id}

Author: Ian DeGonia
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .http import SourceError, request_json

ENDPOINTS_FILE = Path(__file__).resolve().parents[3] / "data" / "payer_endpoints.json"
NPI_SYSTEM = "http://hl7.org/fhir/sid/us-npi"
NETWORK_EXT = "http://hl7.org/fhir/us/davinci-pdex-plan-net/StructureDefinition/network-reference"


@dataclass(frozen=True)
class Payer:
    key: str
    name: str
    base_url: str


def load_payers(path: Path = ENDPOINTS_FILE) -> List[Payer]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [Payer(e["key"], e["name"], e["base_url"].rstrip("/")) for e in raw]


# ---------------------------------------------------------------------------
# Pure parsing helpers (unit-tested without network access)
# ---------------------------------------------------------------------------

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


def network_names(bundle: Dict[str, Any]) -> List[str]:
    """Network display names referenced by PractitionerRole resources."""
    names = set()
    for res in bundle_resources(bundle):
        for ext in res.get("extension") or []:
            if ext.get("url") == NETWORK_EXT:
                ref = ext.get("valueReference") or {}
                names.add(ref.get("display") or ref.get("reference") or "network")
    return sorted(names)


# ---------------------------------------------------------------------------
# Network queries
# ---------------------------------------------------------------------------

def in_directory(payer: Payer, npi: str, is_organization: bool) -> Optional[bool]:
    """True / False when the payer's directory answered; None when it could not
    be reached (an unreachable directory is not evidence of being out of network)."""
    resource = "Organization" if is_organization else "Practitioner"
    try:
        bundle = request_json(f"{payer.base_url}/{resource}", {"identifier": npi})
    except SourceError:
        return None
    return any(resource_has_npi(r, npi) for r in bundle_resources(bundle))


def networks_for(payer: Payer, npi: str) -> List[str]:
    """Names of the payer's networks a practitioner belongs to (best effort)."""
    try:
        bundle = request_json(f"{payer.base_url}/Practitioner", {"identifier": npi})
        ids = [r["id"] for r in bundle_resources(bundle) if resource_has_npi(r, npi) and "id" in r]
        names: List[str] = []
        for pid in ids:
            roles = request_json(f"{payer.base_url}/PractitionerRole",
                                 {"practitioner": f"Practitioner/{pid}"})
            names.extend(network_names(roles))
        return sorted(set(names))
    except SourceError:
        return []


def check_many(payer: Payer, providers: Iterable, workers: int = 8) -> Dict[str, Optional[bool]]:
    """Directory membership for many providers, queried concurrently.
    Network I/O dominates, so threads give a near-linear speed-up up to the
    payer's rate limit."""
    providers = list(providers)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        answers = pool.map(lambda v: in_directory(payer, v.npi, v.is_organization), providers)
        return {v.npi: a for v, a in zip(providers, answers)}


def ping(payer: Payer) -> bool:
    """True if the payer's FHIR server answers its CapabilityStatement."""
    try:
        meta = request_json(f"{payer.base_url}/metadata", ttl_s=0)
        return meta.get("resourceType") == "CapabilityStatement"
    except SourceError:
        return False
