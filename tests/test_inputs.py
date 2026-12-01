"""
Verification: CSV validation and the dataset scanner.

Author: Ian DeGonia
"""

import io

import pandas as pd
import pytest

from healthcare_access.data_loader import InputError, load_patients, load_slots
from healthcare_access.dataset_scanner import profile, usable_for


def test_bad_urgency_reports_row():
    csv = ("patient_id,lat,lon,insurance,specialty,urgency,earliest\n"
           "P1,40,-77,medicare,,9,2026-12-07T09:00\n")
    with pytest.raises(InputError, match="row 2"):
        load_patients(io.StringIO(csv))


def test_bad_time_and_missing_column():
    with pytest.raises(InputError, match="ISO"):
        load_slots(io.StringIO("slot_id,npi,start\nS1,1,next tuesday\n"))
    with pytest.raises(InputError, match="missing"):
        load_slots(io.StringIO("slot_id,start\nS1,2026-12-07T09:00\n"))


def test_scanner_roles():
    frame = pd.DataFrame({"NPI": ["1972621480", "1234567893"], "lat": [40.1, 40.2],
                          "lon": [-77.1, -77.2], "payer": ["medicare", "plan-x"]})
    prof = {p.name: p for p in profile(frame)}
    assert prof["NPI"].role == "npi"
    assert prof["lat"].dtype == "number"
    assert "Access Gaps (locations)" in usable_for(list(prof.values()))
