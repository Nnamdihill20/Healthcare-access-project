"""
Verification of the REST API: the toy example through /schedule reproduces
the hand trace, /gaps matches the planner, and invalid input is rejected with
a clear status code. Live-network endpoints are exercised with stubs.

Author: Ian DeGonia
"""

import pytest
from fastapi.testclient import TestClient

from api.main import app
from healthcare_access.sources import cms_local

client = TestClient(app)

TOY = {
    "providers": [
        {"npi": "1000000001", "name": "Clinic A", "specialties": ["Family Medicine"],
         "lat": 40.7934, "lon": -77.8600, "accepted_insurance": ["medicare", "plan-x"]},
        {"npi": "1000000002", "name": "Clinic B", "specialties": ["Family Medicine"],
         "lat": 40.7934, "lon": -77.7413, "accepted_insurance": ["medicare"]},
    ],
    "slots": [
        {"slot_id": "A1", "npi": "1000000001", "start": "2026-12-07T09:00"},
        {"slot_id": "B1", "npi": "1000000002", "start": "2026-12-07T09:00"},
    ],
    "patients": [
        {"patient_id": "P1", "lat": 40.7934, "lon": -77.8600, "insurance": "medicare",
         "specialty": "Family Medicine", "urgency": 3, "earliest": "2026-12-07T09:00"},
        {"patient_id": "P2", "lat": 40.7934, "lon": -77.8600, "insurance": "plan-x",
         "specialty": "Family Medicine", "urgency": 1, "earliest": "2026-12-07T09:00"},
    ],
}


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_schedule_toy_matches_hand_trace():
    r = client.post("/schedule", json=TOY)
    assert r.status_code == 200
    greedy, optimal = r.json()
    assert greedy["method"] == "greedy" and optimal["method"] == "optimal"
    assert {a["patient_id"]: a["slot_id"] for a in optimal["assignments"]} == {"P1": "B1", "P2": "A1"}
    assert greedy["total_cost"] == pytest.approx(28.996, abs=1e-3)
    assert optimal["total_cost"] == pytest.approx(4.996, abs=1e-3)


def test_schedule_rejects_bad_input():
    bad = {**TOY, "slots": TOY["slots"] + [{"slot_id": "X", "npi": "9", "start": "2026-12-07T10:00"}]}
    assert client.post("/schedule", json=bad).status_code == 422
    bad = {**TOY, "patients": [{**TOY["patients"][0], "urgency": 9}]}
    assert client.post("/schedule", json=bad).status_code == 422


def test_gaps_hand_example():
    r = client.post("/gaps", json={"patients": [[0, 0], [0, 1], [0, 2]], "k": 2})
    body = r.json()
    assert body["sites"] == [[0, 0], [0, 2]]
    assert body["radius_after_km"] == pytest.approx(111.195, abs=1e-3)
    assert body["radius_before_km"] is None


def test_medicare_validation_and_local(monkeypatch):
    assert client.get("/medicare/123").status_code == 400
    monkeypatch.setattr(cms_local, "medicare_status",
                        lambda npis: {"1003000530": {"enrolled": True, "accepts_assignment": True}})
    r = client.get("/medicare/1003000530").json()
    assert r["enrolled"] and r["source"] == "local CMS file"


def test_unknown_insurance_rejected():
    r = client.get("/providers/search", params={"street": "1 Main St", "city": "X", "state": "PA",
                                                "zip": "16801", "insurance": "nope"})
    assert r.status_code == 400
