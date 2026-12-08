"""
Verification: Pennsylvania statistics count clinicians, not rows.

Author: Ian DeGonia
"""

import pandas as pd

from healthcare_access import insights


def _frame():
    rows = [
        # npi, specialty, city, address, zip, assignment, telehealth
        ("1", "FAMILY PRACTICE", "ALTOONA", "1 A ST", "16601", "M", "Y"),
        ("1", "FAMILY PRACTICE", "ALTOONA", "2 B ST", "16601", "Y", ""),   # same person, 2nd site
        ("2", "CARDIOLOGY", "ALTOONA", "1 A ST", "16601", "M", ""),
        ("3", "FAMILY PRACTICE", "ERIE", "9 C ST", "16501", "Y", "Y"),
    ]
    return pd.DataFrame(rows, columns=["npi", "primary_specialty", "city", "address", "zip",
                                       "ind_assgn", "telehealth"])


def test_overview_deduplicates_clinicians():
    o = insights.overview(_frame())
    assert o.clinicians == 3
    assert o.locations == 3
    assert o.cities == 2
    assert o.full_assignment_share == 2 / 3        # npi 1 (any Y) and npi 3
    assert o.telehealth_share == 2 / 3


def test_top_lists():
    spec = insights.top_specialties(_frame())
    assert spec.iloc[0].tolist() == ["FAMILY PRACTICE", 2]
    towns = insights.top_cities(_frame())
    assert towns.iloc[0].tolist() == ["Altoona", 2]
