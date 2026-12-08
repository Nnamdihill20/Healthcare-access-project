"""
CSV input: a clinic's own providers, open slots and waitlist.

A clinic exports these from its scheduling system; the app never invents them.

providers.csv   npi, name, specialties, lat, lon, accepted_insurance
                (specialties and accepted_insurance are ';'-separated;
                 lat/lon may be replaced by address, city, state, zip)
slots.csv       slot_id, npi, start, duration_min
                (start in ISO 8601, e.g. 2026-12-07T09:00)
patients.csv    patient_id, lat, lon, insurance, specialty, urgency, earliest
                (lat/lon may be replaced by address, city, state, zip;
                 specialty may be blank = any; urgency 1..5)

Every loader validates columns and values and reports the offending row
number, so a malformed export is rejected before any algorithm runs.

Author: Ian DeGonia
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import IO, Iterable, List, Union

import pandas as pd

from .models import Patient, Provider, Slot
from .sources.geocode import geocode_many

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
Source = Union[str, Path, IO]

# Columns needed when a file gives addresses instead of lat/lon.
ADDRESS_COLS = ("address", "city", "state", "zip")


class InputError(ValueError):
    """Raised for missing columns or invalid values, with the row number."""


def read_table(src: Source) -> pd.DataFrame:
    """Read CSV; column names are normalized to lower-case without spaces."""
    frame = pd.read_csv(src, dtype=str, keep_default_na=False)
    frame.columns = [c.strip().lower().replace(" ", "_") for c in frame.columns]
    return frame


def _require(frame: pd.DataFrame, cols: Iterable[str], name: str) -> None:
    """Fail with every missing column listed at once, not just the first."""
    missing = [c for c in cols if c not in frame.columns]
    if missing:
        raise InputError(f"{name}: missing column(s) {missing}")


def _split(cell: str) -> frozenset:
    """'Family Medicine; Pediatrics' -> {'Family Medicine', 'Pediatrics'}."""
    return frozenset(x.strip() for x in cell.split(";") if x.strip())


def _coords(frame: pd.DataFrame, name: str) -> List[tuple]:
    """(lat, lon) per row, from lat/lon columns or by geocoding the address."""
    if {"lat", "lon"} <= set(frame.columns):
        out = []
        # Row numbers in messages are i + 2: one for the header line, one because
        # pandas counts from 0. That matches the line number in a spreadsheet.
        for i, row in frame.iterrows():
            try:
                lat, lon = float(row["lat"]), float(row["lon"])
            except ValueError:
                raise InputError(f"{name} row {i + 2}: lat/lon must be numbers") from None
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise InputError(f"{name} row {i + 2}: lat/lon out of range")
            out.append((lat, lon))
        return out
    _require(frame, ADDRESS_COLS, name + " (no lat/lon, so an address is needed)")
    # Row position is the geocoder record id, so ids are unique by construction.
    hits = geocode_many((str(i), r["address"], r["city"], r["state"], r["zip"])
                        for i, r in frame.reset_index(drop=True).iterrows())
    return [hits.get(str(i), (None, None)) for i in range(len(frame))]


def load_providers(src: Source) -> List[Provider]:
    """providers.csv -> Provider objects. NPIs must be unique."""
    frame = read_table(src)
    _require(frame, ("npi", "name", "specialties", "accepted_insurance"), "providers.csv")
    coords = _coords(frame, "providers.csv")
    out = []
    for (i, row), (lat, lon) in zip(frame.iterrows(), coords):
        out.append(Provider(
            npi=row["npi"].strip(), name=row["name"].strip(), is_organization=False,
            specialties=_split(row["specialties"]),
            address=row.get("address", ""), city=row.get("city", ""),
            state=row.get("state", ""), postal_code=row.get("zip", ""),
            # Lower-cased to match how patients' insurance is read below, so
            # "Medicare" in one file and "medicare" in the other still match.
            lat=lat, lon=lon,
            accepted_insurance=frozenset(x.lower() for x in _split(row["accepted_insurance"]))))
    if len({p.npi for p in out}) != len(out):
        raise InputError("providers.csv: duplicate npi values")
    return out


def _parse_time(text: str, where: str) -> datetime:
    try:
        return datetime.fromisoformat(text.strip())
    except ValueError:
        raise InputError(f"{where}: '{text}' is not an ISO date-time (YYYY-MM-DDTHH:MM)") from None


def load_slots(src: Source) -> List[Slot]:
    """slots.csv -> Slot objects. slot_ids must be unique."""
    frame = read_table(src)
    _require(frame, ("slot_id", "npi", "start"), "slots.csv")
    out = []
    for i, row in frame.iterrows():
        # duration_min is optional and defaults to a 30-minute appointment.
        try:
            dur = int(row["duration_min"]) if row.get("duration_min", "") else 30
        except ValueError:
            raise InputError(f"slots.csv row {i + 2}: duration_min must be a whole number "
                             "of minutes") from None
        out.append(Slot(row["slot_id"].strip(), row["npi"].strip(),
                        _parse_time(row["start"], f"slots.csv row {i + 2}"),
                        timedelta(minutes=dur)))
    if len({s.slot_id for s in out}) != len(out):
        raise InputError("slots.csv: duplicate slot_id values")
    return out


def load_patients(src: Source) -> List[Patient]:
    """patients.csv -> Patient objects. patient_ids must be unique, and every
    patient has to be placeable on the map (a patient with no location can't
    be given a travel cost)."""
    frame = read_table(src)
    _require(frame, ("patient_id", "insurance", "urgency", "earliest"), "patients.csv")
    coords = _coords(frame, "patients.csv")
    out = []
    for (i, row), (lat, lon) in zip(frame.iterrows(), coords):
        where = f"patients.csv row {i + 2}"
        if lat is None:
            raise InputError(f"{where}: address could not be geocoded")
        try:
            urgency = int(row["urgency"])
        except ValueError:
            raise InputError(f"{where}: urgency must be an integer 1..5") from None
        # Patient() itself rejects urgency outside 1..5; turn that into an InputError
        # with the row number.
        try:
            out.append(Patient(
                patient_id=row["patient_id"].strip(), lat=lat, lon=lon,
                insurance=row["insurance"].strip().lower(),
                specialty=(row.get("specialty", "").strip() or None),
                urgency=urgency, earliest=_parse_time(row["earliest"], where)))
        except ValueError as err:
            raise InputError(f"{where}: {err}") from None
    if len({p.patient_id for p in out}) != len(out):
        raise InputError("patients.csv: duplicate patient_id values")
    return out


def toy_path(name: str) -> Path:
    """Path of a file in data/toy (hand-built verification examples)."""
    return DATA_DIR / "toy" / name


def location_points(src: Source) -> List[tuple]:
    """(lat, lon) for every row of any CSV with lat/lon or address columns,
    skipping rows that cannot be located. Used by the access-gap planner."""
    return [p for p in _coords(read_table(src), "locations") if p[0] is not None]
