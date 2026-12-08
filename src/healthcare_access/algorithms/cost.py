"""
Cost model shared by every scheduling algorithm.

Definitions
-----------
For a patient p, a slot s at provider v = provider(s):

    feasible(p, s)  ⇔  v accepts p.insurance
                     ∧ v has p.specialty
                     ∧ s.start ≥ p.earliest

    wait(p, s)   = (s.start − p.earliest) in hours            (≥ 0 when feasible)
    travel(p, s) = haversine(p, v) in km
    w(u)         = 2^(u−1)          urgency weight, u ∈ {1,…,5} -> {1,2,4,8,16}

    c(p, s) = w(p.urgency) · wait(p, s) + λ · travel(p, s)     if feasible
            = +∞                                               otherwise

λ (KM_WEIGHT) converts kilometers into "hours of routine waiting": with
λ = 0.5, one extra hour of routine wait is worth 2 km of extra travel.
Doubling the weight per urgency level means a level-5 patient's hour of wait
costs as much as 16 routine-patient hours, so urgent patients are served first
whenever the trade-off is close.

All functions are O(1).

Author: Ian DeGonia
"""

from __future__ import annotations

from typing import Mapping, Optional

from ..models import Patient, Provider, Slot
from .geo import haversine_km

KM_WEIGHT = 0.5      # lambda in the formulas above


def urgency_weight(urgency: int) -> float:
    """w(u) = 2^(u-1)."""
    return float(2 ** (urgency - 1))


def is_feasible(patient: Patient, slot: Slot, provider: Provider) -> bool:
    """feasible(p, s) as defined in the module docstring."""
    return (
        provider.accepts(patient.insurance)
        and provider.has_specialty(patient.specialty)
        and slot.start >= patient.earliest
        and provider.lat is not None
        and provider.lon is not None
    )


def wait_hours(patient: Patient, slot: Slot) -> float:
    """Hours between when the patient is available and when the slot starts."""
    return (slot.start - patient.earliest).total_seconds() / 3600.0


def travel_km(patient: Patient, provider: Provider) -> float:
    """Straight-line distance from the patient's home to the provider."""
    return haversine_km(patient.lat, patient.lon, provider.lat, provider.lon)


def pair_cost(patient: Patient, slot: Slot, provider: Provider) -> Optional[float]:
    """c(p, s); ``None`` stands for +∞ (infeasible)."""
    if not is_feasible(patient, slot, provider):
        return None
    return urgency_weight(patient.urgency) * wait_hours(patient, slot) + KM_WEIGHT * travel_km(
        patient, provider
    )


def provider_lookup(providers) -> Mapping[str, Provider]:
    """Index providers by NPI. O(n)."""
    return {v.npi: v for v in providers}
