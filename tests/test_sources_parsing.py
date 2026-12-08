"""
Verification of the response parsers against recorded response shapes, so
parsing is tested without network access.

Author: Ian DeGonia
"""

from healthcare_access.sources import cms_medicare, geocode, npi_registry, plannet

NPI_RECORD = {
    "number": "1234567893",
    "enumeration_type": "NPI-1",
    "basic": {"first_name": "JANE", "middle_name": "Q", "last_name": "DOE",
              "credential": "MD"},
    "addresses": [
        {"address_purpose": "MAILING", "address_1": "PO BOX 1", "city": "X",
         "state": "PA", "postal_code": "168020000"},
        {"address_purpose": "LOCATION", "address_1": "100 EXAMPLE ST",
         "city": "UNIVERSITY PARK", "state": "PA", "postal_code": "168021234",
         "telephone_number": "814-555-0100"},
    ],
    "taxonomies": [{"code": "207Q00000X", "desc": "Family Medicine", "primary": True}],
}


def test_npi_record_uses_location_address():
    p = npi_registry.parse_record(NPI_RECORD)
    assert p.npi == "1234567893"
    assert p.name == "Jane Q Doe, MD"
    assert p.address == "100 Example St"
    assert p.city == "University Park" and p.postal_code == "16802"
    assert p.specialties == frozenset({"Family Medicine"})
    assert not p.is_organization


def test_npi_organization_name():
    rec = {"number": "1234567893", "enumeration_type": "NPI-2",
           "basic": {"organization_name": "MOUNT NITTANY MEDICAL CENTER"}, "addresses": []}
    assert npi_registry.parse_record(rec).name == "MOUNT NITTANY MEDICAL CENTER"


def test_cms_rows():
    rows = [{"npi": "1", "ind_assgn": "M"}, {"npi": "1", "ind_assgn": "Y"},
            {"npi": "2", "ind_assgn": "M"}]
    out = cms_medicare.parse_rows(rows)
    assert out == {"1": {"enrolled": True, "accepts_assignment": True},
                   "2": {"enrolled": True, "accepts_assignment": False}}


def test_plannet_identifier_rechecked():
    bundle = {"resourceType": "Bundle", "entry": [
        {"resource": {"resourceType": "Practitioner", "id": "a",
                      "identifier": [{"system": plannet.NPI_SYSTEM, "value": "9999999999"}]}}]}
    res = plannet.bundle_resources(bundle)
    assert not any(plannet.resource_has_npi(r, "1234567893") for r in res)
    assert any(plannet.resource_has_npi(r, "9999999999") for r in res)


def test_census_single_and_batch():
    single = {"result": {"addressMatches": [{"coordinates": {"x": -77.86, "y": 40.79}}]}}
    assert geocode.parse_single(single) == (40.79, -77.86)
    assert geocode.parse_single({"result": {"addressMatches": []}}) is None
    text = ('"1","1 MAIN ST, X, PA, 16801","Match","Exact","1 MAIN ST, X, PA, 16801",'
            '"-77.86,40.79","123","L"\n'
            '"2","NOWHERE","No_Match"\n')
    assert geocode.parse_batch(text) == {"1": (40.79, -77.86)}


def test_http_retries_server_errors_but_not_client_errors(monkeypatch, tmp_path):
    """5xx is retried and then reported; 4xx fails at once without retrying."""
    import pytest
    import requests
    from healthcare_access.sources import http

    monkeypatch.setattr(http, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(http.time, "sleep", lambda s: None)
    calls = []

    class Resp:
        def __init__(self, code):
            self.status_code = code

    def fake(code):
        def request(*a, **k):
            calls.append(code)
            return Resp(code)
        return request

    monkeypatch.setattr(requests, "request", fake(503))
    with pytest.raises(http.SourceError):
        http.request_json("https://example.invalid/a", retries=2)
    assert len(calls) == 3                       # first try + 2 retries

    calls.clear()
    monkeypatch.setattr(requests, "request", fake(404))
    with pytest.raises(http.SourceError, match="404"):
        http.request_json("https://example.invalid/b", retries=2)
    assert len(calls) == 1                       # no retries
