"""
REST API for the Healthcare Access Project.

Exposes the same algorithms and data the web app uses, so other programs
(a clinic's scheduling system, a mobile app, a notebook for the report) can
call them over HTTP and get JSON back.

Run locally:

    uvicorn api.main:app --reload

Interactive documentation is then served at http://127.0.0.1:8000/docs.

Endpoints
---------
GET  /health                    liveness and which local data is loaded
GET  /insurances                insurance keys the API can verify
GET  /providers/search          live provider search near an address
GET  /medicare/{npi}            Medicare enrollment for one clinician
POST /schedule                  waitlist -> slots (greedy and optimal)
POST /gaps                      k new sites minimizing the longest trip
GET  /insights/pa               Pennsylvania clinician statistics

Author: Ian DeGonia
"""

from __future__ import annotations

import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Literal, Optional, Tuple

# Same path setup as the Streamlit pages, so `uvicorn api.main:app` works from
# the repository root without installing the package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi import FastAPI, HTTPException, Query  # noqa: E402
from pydantic import BaseModel, Field, field_validator  # noqa: E402

from healthcare_access import __version__, insights, pipeline  # noqa: E402
from healthcare_access.algorithms import (farthest_first, greedy_schedule,  # noqa: E402
                                          optimal_schedule, rank_providers)
from healthcare_access.models import Patient, Provider, Slot  # noqa: E402
from healthcare_access.sources import cms_local, cms_medicare, geocode  # noqa: E402
from healthcare_access.sources.http import SourceError  # noqa: E402
from healthcare_access.sources.plannet import insurance_options, load_payers  # noqa: E402

# Same cap as the scheduler page: above this the optimal method takes too long
# for a single HTTP request.
HUNGARIAN_LIMIT = 300

app = FastAPI(
    title="Healthcare Access API",
    version=__version__,
    description="Find in-network providers, schedule waitlists optimally, and plan new "
                "clinic sites. Provider data is live from CMS, insurer directories and "
                "the US Census geocoder.",
)


# Request and response models

# Request and response models. Pydantic checks types and ranges (lat/lon
# bounds, urgency 1..5) before any of our code runs, and FastAPI turns a
# failed check into a 422 response that names the bad field.
class ProviderIn(BaseModel):
    npi: str = Field(examples=["1000000001"])
    name: str = Field(examples=["Clinic A"])
    specialties: List[str] = Field(examples=[["Family Medicine"]])
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    accepted_insurance: List[str] = Field(examples=[["medicare", "plan-x"]])


class SlotIn(BaseModel):
    slot_id: str
    npi: str
    start: datetime
    duration_min: int = Field(30, gt=0)


class PatientIn(BaseModel):
    patient_id: str
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    insurance: str
    specialty: Optional[str] = None
    urgency: int = Field(ge=1, le=5)
    earliest: datetime

    @field_validator("insurance")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.strip().lower()


class ScheduleRequest(BaseModel):
    providers: List[ProviderIn]
    slots: List[SlotIn]
    patients: List[PatientIn]
    method: Literal["optimal", "greedy", "both"] = "both"


class AssignmentOut(BaseModel):
    patient_id: str
    slot_id: Optional[str]
    npi: Optional[str]
    wait_hours: float
    travel_km: float
    cost: float


class ScheduleOut(BaseModel):
    method: str
    total_cost: float
    booked: int
    left_waiting: int
    runtime_ms: float
    assignments: List[AssignmentOut]


class GapsRequest(BaseModel):
    patients: List[Tuple[float, float]] = Field(description="(lat, lon) per patient")
    existing: List[Tuple[float, float]] = Field(default_factory=list,
                                                description="(lat, lon) per existing provider")
    k: int = Field(3, ge=1, le=100)


class GapsOut(BaseModel):
    sites: List[Tuple[float, float]]
    radius_before_km: Optional[float]
    radius_after_km: float
    radius_history_km: List[float]


class ProviderOut(BaseModel):
    npi: str
    name: str
    specialties: List[str]
    address: str
    city: str
    state: str
    zip: str
    phone: str
    lat: float
    lon: float
    distance_km: float


# Endpoints

@app.get("/health", tags=["service"])
def health() -> Dict:
    """Is the service up, which states have a local Medicare file, and which
    insurer directories are configured."""
    _, states = cms_local.load_index()
    return {"status": "ok", "version": __version__,
            "local_medicare_states": sorted(states),
            "insurer_directories": [p.key for p in load_payers()]}


@app.get("/insurances", tags=["providers"])
def insurances() -> Dict[str, str]:
    """Insurance keys accepted by /providers/search, with display names."""
    return insurance_options()


@app.get("/providers/search", response_model=List[ProviderOut], tags=["providers"])
def search_providers(
    street: str, city: str, state: str = Query(min_length=2, max_length=2),
    zip: str = Query(pattern=r"^\d{5}$"), insurance: str = "self-pay",
    specialty: Optional[str] = None, max_km: float = Query(25, gt=0, le=500),
    k: int = Query(15, ge=1, le=100),
) -> List[ProviderOut]:
    """Nearest providers in the ZIP code that accept ``insurance`` (live data)."""
    if insurance not in insurance_options():
        raise HTTPException(400, f"Unknown insurance '{insurance}'. See /insurances.")
    try:
        home = geocode.geocode(f"{street}, {city}, {state} {zip}")
        if home is None:
            raise HTTPException(404, "The Census geocoder found no match for that address.")
        report = pipeline.lookup(home[0], home[1], insurance=insurance, postal_code=zip,
                                 specialty=specialty)
    except SourceError as err:
        raise HTTPException(502, f"A data source did not answer: {err}") from err
    results = rank_providers(home[0], home[1], report.providers, insurance=insurance,
                             specialty=specialty, k=k, max_km=max_km)
    return [ProviderOut(npi=r.provider.npi, name=r.provider.name,
                        specialties=sorted(r.provider.specialties), address=r.provider.address,
                        city=r.provider.city, state=r.provider.state, zip=r.provider.postal_code,
                        phone=r.provider.phone, lat=r.provider.lat, lon=r.provider.lon,
                        distance_km=round(r.distance_km, 3)) for r in results]


@app.get("/medicare/{npi}", tags=["providers"])
def medicare(npi: str) -> Dict:
    """Medicare enrollment for one NPI: local CMS file first, live CMS API otherwise."""
    if not (npi.isdigit() and len(npi) == 10):
        raise HTTPException(400, "An NPI is exactly 10 digits.")
    found = cms_local.medicare_status([npi])
    source = "local CMS file"
    if not found:
        try:
            found = cms_medicare.medicare_status([npi])
            source = "CMS API"
        except SourceError as err:
            raise HTTPException(502, f"CMS did not answer: {err}") from err
    info = found.get(npi, {"enrolled": False, "accepts_assignment": False})
    return {"npi": npi, **info, "source": source}


def _to_models(req: ScheduleRequest):
    """Convert the request into the dataclasses the algorithms use, with the
    same checks the CSV loaders make (unknown NPIs, duplicate ids)."""
    providers = [Provider(p.npi, p.name, False, frozenset(p.specialties), "", "", "", "",
                          lat=p.lat, lon=p.lon, accepted_insurance=frozenset(
                              x.lower() for x in p.accepted_insurance)) for p in req.providers]
    known = {p.npi for p in providers}
    missing = sorted({s.npi for s in req.slots} - known)
    if missing:
        raise HTTPException(422, f"Slots reference unknown provider NPIs: {missing[:5]}")
    # Times are compared as plain local times, so any timezone on the input is dropped.
    slots = [Slot(s.slot_id, s.npi, s.start.replace(tzinfo=None),
                  timedelta(minutes=s.duration_min)) for s in req.slots]
    patients = [Patient(p.patient_id, p.lat, p.lon, p.insurance, p.specialty, p.urgency,
                        p.earliest.replace(tzinfo=None)) for p in req.patients]
    for name, ids in (("slot_id", [s.slot_id for s in slots]),
                      ("patient_id", [p.patient_id for p in patients])):
        if len(ids) != len(set(ids)):
            raise HTTPException(422, f"Duplicate {name} values.")
    return providers, slots, patients


def _out(method: str, res, secs: float) -> ScheduleOut:
    """ScheduleResult -> JSON-ready model, rounded so responses stay readable."""
    return ScheduleOut(
        method=method, total_cost=round(res.total_cost, 4), booked=len(res.scheduled),
        left_waiting=len(res.unscheduled), runtime_ms=round(secs * 1000, 3),
        assignments=[AssignmentOut(patient_id=a.patient_id, slot_id=a.slot_id, npi=a.npi,
                                   wait_hours=round(a.wait_hours, 4),
                                   travel_km=round(a.travel_km, 4), cost=round(a.cost, 4))
                     for a in res.assignments])


@app.post("/schedule", response_model=List[ScheduleOut], tags=["clinics"])
def schedule(req: ScheduleRequest) -> List[ScheduleOut]:
    """Assign the waitlist to open slots. ``both`` returns greedy then optimal."""
    providers, slots, patients = _to_models(req)
    out: List[ScheduleOut] = []
    if req.method in ("greedy", "both"):
        t = time.perf_counter()
        res = greedy_schedule(patients, slots, providers)
        out.append(_out("greedy", res, time.perf_counter() - t))
    if req.method in ("optimal", "both"):
        if len(patients) > HUNGARIAN_LIMIT:
            raise HTTPException(413, f"Optimal scheduling accepts at most {HUNGARIAN_LIMIT} "
                                     "patients per request; use method=greedy.")
        t = time.perf_counter()
        res = optimal_schedule(patients, slots, providers)
        out.append(_out("optimal", res, time.perf_counter() - t))
    return out


@app.post("/gaps", response_model=GapsOut, tags=["clinics"])
def gaps(req: GapsRequest) -> GapsOut:
    """Pick k new sites (from patient locations) minimizing the longest trip."""
    if not req.patients:
        raise HTTPException(422, "Give at least one patient location.")
    # Sites are returned as coordinates rather than indexes so callers don't have
    # to map them back to their own list.
    plan = farthest_first(req.patients, req.existing, req.k)
    return GapsOut(sites=[req.patients[i] for i in plan.sites],
                   radius_before_km=plan.radius_before_km if req.existing else None,
                   radius_after_km=plan.radius_after_km,
                   radius_history_km=plan.radius_history_km)


@app.get("/insights/pa", tags=["data"])
def insights_pa(specialty: Optional[str] = None, top: int = Query(10, ge=1, le=50)) -> Dict:
    """Pennsylvania clinician statistics from the local CMS file."""
    data = insights.load(specialty)
    if data.empty:
        raise HTTPException(404, "No prepared CMS file, or no clinicians match that specialty.")
    stats = insights.overview(data)
    return {
        "specialty": specialty, **stats.__dict__,
        "top_specialties": insights.top_specialties(data, top).to_dict("records"),
        "top_cities": insights.top_cities(data, top).to_dict("records"),
    }
