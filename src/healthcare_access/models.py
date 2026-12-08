"""
Domain model shared by the data sources, the algorithms and the web layer.

Every algorithm consumes and produces these types, so the algorithms never
depend on the format of any external data source.

Author: Ian DeGonia
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import FrozenSet, Optional

# Insurance identifiers
# An insurance is identified by a short string key:
#   "medicare"            Original (fee-for-service) Medicare
#   "self-pay"            No insurance; every provider is reachable
#   "<payer key>"         A payer listed in data/payer_endpoints.json
MEDICARE = "medicare"
SELF_PAY = "self-pay"


@dataclass(frozen=True)
class Provider:
    """A healthcare provider at one practice location.

    Attributes
    ----------
    npi : str
        10-digit National Provider Identifier (unique key).
    name : str
        Display name (person or organization).
    is_organization : bool
        True for NPI-2 (organization), False for NPI-1 (individual).
    specialties : frozenset[str]
        Taxonomy descriptions, e.g. {"Family Medicine"}.
    address, city, state, postal_code, phone : str
        Practice location as reported to NPPES.
    lat, lon : float or None
        Coordinates of the practice location (None until geocoded).
    accepted_insurance : frozenset[str]
        Insurance keys confirmed to be accepted (see module header).
    credential : str
        Degree or license as reported to NPPES, e.g. "MD", "DO", "NP".
        Empty for organizations.
    first_name, last_name : str
        Individual providers only; used for display and for insurer
        directories that can only be searched by name.
    gender : str
        "Female", "Male" or "" (organizations, or not reported).
    accepts_assignment : bool or None
        True if the clinician accepts Medicare's approved amount as full
        payment ("assignment"), so a Medicare patient cannot be billed more
        than that amount. None when the CMS file has no row for them.
    telehealth : bool or None
        True if the CMS file says the clinician offers telehealth visits.
        None when unknown.
    """

    npi: str
    name: str
    is_organization: bool
    specialties: FrozenSet[str]
    address: str
    city: str
    state: str
    postal_code: str
    phone: str = ""
    lat: Optional[float] = None
    lon: Optional[float] = None
    accepted_insurance: FrozenSet[str] = field(default_factory=frozenset)
    credential: str = ""
    gender: str = ""
    first_name: str = ""
    last_name: str = ""
    accepts_assignment: Optional[bool] = None
    telehealth: Optional[bool] = None

    def accepts(self, insurance: str) -> bool:
        """True if a patient with ``insurance`` can be seen by this provider."""
        return insurance == SELF_PAY or insurance in self.accepted_insurance

    def has_specialty(self, wanted: Optional[str]) -> bool:
        """Case-insensitive pattern match on the provider's specialties.

        ``wanted`` is treated as a regular expression, so "fami" matches
        "Family Medicine" and "pediatric|family" matches either. Text that
        isn't a valid pattern (an unmatched "(" for example) is matched
        literally instead of raising an error. ``None`` or "" matches everything.
        """
        if not wanted:
            return True
        try:
            pattern = re.compile(wanted, re.IGNORECASE)
        except re.error:
            pattern = re.compile(re.escape(wanted), re.IGNORECASE)
        return any(pattern.search(specialty) for specialty in self.specialties)


@dataclass(frozen=True)
class Patient:
    """A patient requesting an appointment.

    Attributes
    ----------
    patient_id : str
    lat, lon : float
        Home location.
    insurance : str
        Insurance key.
    specialty : str or None
        Specialty needed (None = any).
    urgency : int
        1 (routine) to 5 (urgent). Scales the cost of waiting.
    earliest : datetime
        Earliest time the patient can attend.
    """

    patient_id: str
    lat: float
    lon: float
    insurance: str
    specialty: Optional[str]
    urgency: int
    earliest: datetime

    def __post_init__(self) -> None:
        if not 1 <= self.urgency <= 5:
            raise ValueError(f"urgency must be in 1..5, got {self.urgency}")


@dataclass(frozen=True)
class Slot:
    """One open appointment slot at a provider."""

    slot_id: str
    npi: str
    start: datetime
    duration: timedelta = timedelta(minutes=30)


@dataclass(frozen=True)
class Assignment:
    """A patient placed into a slot, with the cost components that justify it."""

    patient_id: str
    slot_id: Optional[str]          # None = left unscheduled
    npi: Optional[str]
    wait_hours: float
    travel_km: float
    cost: float
