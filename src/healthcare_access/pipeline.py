"""
Live provider lookup: public data sources -> geocoded, insurance-annotated
providers ready for provider_search.rank_providers.

Steps
-----
1. NPI Registry       providers practicing in the ZIP / city, by specialty
2. Census Geocoder    practice address -> (lat, lon), batch request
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
    """What lookup() found, plus counts after each step so the page can show
    where providers dropped out."""
    providers: List[Provider]                   # geocoded, with accepted_insurance filled in
    found: int = 0                              # returned by the NPI Registry
    geocoded: int = 0                           # of those, placed on the map
    medicare_enrolled: int = 0                  # found in the CMS file (Medicare searches only)
    payer_checked: int = 0                      # sent to the insurer's directory
    payer_unknown: List[str] = field(default_factory=list)   # NPIs the directory didn't answer for
    warnings: List[str] = field(default_factory=list)        # shown to the user as-is


def lookup(patient_lat: float, patient_lon: float, *, insurance: str,
           postal_code: Optional[str] = None, city: Optional[str] = None,
           state: Optional[str] = None, specialty: Optional[str] = None,
           max_results: int = 400, check_nearest: int = 60) -> LookupReport:
    """Run the four steps in the module docstring for one patient location.

    max_results caps the NPI Registry search (it pages 200 at a time).
    check_nearest caps how many providers are sent to the insurer directory,
    since that is one HTTP request each.
    """
    # 1. Who practices here.
    found = npi_registry.search(postal_code=postal_code, city=city, state=state,
                                taxonomy_description=specialty, max_results=max_results)
    report = LookupReport(providers=[], found=len(found))
    if not found:
        return report

    # 2. Where exactly. One batch request covers all of them; providers the
    #    Census can't place (PO boxes, unusual suite formats) are dropped here
    #    because every later step needs a distance.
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
    # Provider is frozen, so replace() makes a copy with Medicare added.
    located = [replace(p, accepted_insurance=p.accepted_insurance | {MEDICARE})
               if p.npi in medicare else p for p in located]
    report.medicare_enrolled = len(medicare)

    # 3b. Affordability and telehealth, for any insurance. The local CMS file
    #     says whether each clinician accepts Medicare's approved amount as
    #     full payment and whether they offer telehealth. It is read from disk,
    #     so this costs no requests; clinicians it does not cover stay unknown.
    info = cms_local.medicare_status(p.npi for p in located
                                     if not p.is_organization and cms_local.covers(p.state))
    info.update({n: v for n, v in medicare.items() if n not in info})
    located = [replace(p, accepts_assignment=info[p.npi].get("accepts_assignment"),
                       telehealth=info[p.npi].get("telehealth"))
               if p.npi in info else p for p in located]

    # 4. The patient's insurer, for the nearest providers. Sorting by distance
    #    first means the cap on requests spends them on the providers the
    #    patient is most likely to use.
    payer = next((x for x in plannet.load_payers() if x.key == insurance), None)
    if payer is not None:
        located.sort(key=lambda p: haversine_km(patient_lat, patient_lon, p.lat, p.lon))
        nearest = located[:check_nearest]
        answers = plannet.check_many(payer, nearest)
        report.payer_checked = len(nearest)
        # None means the directory never answered for that NPI (timeout or error),
        # which is different from answering "not listed".
        report.payer_unknown = [n for n, a in answers.items() if a is None]
        located = [replace(p, accepted_insurance=p.accepted_insurance | {payer.key})
                   if answers.get(p.npi) else p for p in located]
        # If nothing answered at all, the directory itself is probably down.
        if len(report.payer_unknown) == len(nearest):
            report.warnings.append(f"{payer.name} directory did not respond.")
    elif insurance not in (MEDICARE, SELF_PAY):
        report.warnings.append(f"No public directory configured for '{insurance}'.")

    report.providers = located
    return report
