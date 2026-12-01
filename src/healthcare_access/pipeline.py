"""
Live provider lookup: public data sources → geocoded, insurance-annotated
providers ready for provider_search.rank_providers.

Steps
-----
1. NPI Registry       providers practising in the ZIP / city, by specialty
2. Census Geocoder    practice address → (lat, lon), batch request
3. CMS clinicians     Medicare enrollment for individual NPIs (local file
                      for prepared states, live API otherwise)
4. Payer directories  for the patient's insurer only: is each provider listed?

Step 4 makes one request per provider, so it is limited to the
``check_nearest`` providers closest to the patient. Providers the payer's
directory could not answer for are reported separately, not treated as out
of network.

Author: Ian DeGonia
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional

from .algorithms.geo import haversine_km
from .models import MEDICARE, SELF_PAY, Provider
from .sources import cms_local, cms_medicare, geocode, npi_registry, plannet
from .sources.http import SourceError


@dataclass
class LookupReport:
    providers: List[Provider]
    found: int = 0
    geocoded: int = 0
    medicare_enrolled: int = 0
    payer_checked: int = 0
    payer_unknown: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def lookup(patient_lat: float, patient_lon: float, *, insurance: str,
           postal_code: Optional[str] = None, city: Optional[str] = None,
           state: Optional[str] = None, specialty: Optional[str] = None,
           max_results: int = 400, check_nearest: int = 60) -> LookupReport:
    # 1. Who practises here.
    found = npi_registry.search(postal_code=postal_code, city=city, state=state,
                                taxonomy_description=specialty, max_results=max_results)
    report = LookupReport(providers=[], found=len(found))
    if not found:
        return report

    # 2. Where exactly.
    coords: Dict[str, tuple] = {}
    try:
        coords = geocode.geocode_many(
            (p.npi, p.address, p.city, p.state, p.postal_code) for p in found)
    except SourceError as err:
        report.warnings.append(f"Census geocoder unavailable: {err}")
    located = [replace(p, lat=coords[p.npi][0], lon=coords[p.npi][1])
               for p in found if p.npi in coords]
    report.geocoded = len(located)

    # 3. Medicare enrollment (individual clinicians only are in the CMS file).
    #    A prepared local copy (scripts/prepare_clinicians.py) answers for the
    #    states it covers; the live CMS API answers for everything else.
    medicare: Dict[str, dict] = {}
    if insurance == MEDICARE:
        individuals = [p for p in located if not p.is_organization]
        local = [p.npi for p in individuals if cms_local.covers(p.state)]
        remote = [p.npi for p in individuals if not cms_local.covers(p.state)]
        medicare.update(cms_local.medicare_status(local))
        if remote:
            try:
                medicare.update(cms_medicare.medicare_status(remote))
            except SourceError as err:
                report.warnings.append(f"CMS Doctors and Clinicians unavailable: {err}")
    located = [replace(p, accepted_insurance=p.accepted_insurance | {MEDICARE})
               if p.npi in medicare else p for p in located]
    report.medicare_enrolled = len(medicare)

    # 4. The patient's insurer, for the nearest providers.
    payer = next((x for x in plannet.load_payers() if x.key == insurance), None)
    if payer is not None:
        located.sort(key=lambda p: haversine_km(patient_lat, patient_lon, p.lat, p.lon))
        nearest = located[:check_nearest]
        answers = plannet.check_many(payer, nearest)
        report.payer_checked = len(nearest)
        report.payer_unknown = [n for n, a in answers.items() if a is None]
        located = [replace(p, accepted_insurance=p.accepted_insurance | {payer.key})
                   if answers.get(p.npi) else p for p in located]
        if len(report.payer_unknown) == len(nearest):
            report.warnings.append(f"{payer.name} directory did not respond.")
    elif insurance not in (MEDICARE, SELF_PAY):
        report.warnings.append(f"No public directory configured for '{insurance}'.")

    report.providers = located
    return report
