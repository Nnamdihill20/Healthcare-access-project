"""
Verification: provider details from the NPI Registry, directions links,
specialty pattern matching and insurer lookups by name.

Author: Ian DeGonia
"""

from urllib.parse import parse_qs, urlparse

import pytest

from healthcare_access.directions import directions_url
from healthcare_access.models import Provider
from healthcare_access.sources import npi_registry, plannet
from healthcare_access.sources.http import SourceError

# Shape of a current NPI Registry record (checked against the live API in Dec 2026).
RECORD = {
    "number": "1234567893",
    "enumeration_type": "NPI-1",
    "basic": {"credential": "DO", "first_name": "JANE", "middle_name": "--",
              "last_name": "DOE", "name_prefix": "--", "sex": "F"},
    "addresses": [{"address_purpose": "LOCATION", "address_1": "100 EXAMPLE ST",
                   "city": "ABINGTON", "state": "PA", "postal_code": "190011234"}],
    "taxonomies": [{"desc": "Family Medicine"}],
}


def test_npi_record_details():
    p = npi_registry.parse_record(RECORD)
    assert p.credential == "DO"
    assert p.gender == "Female"
    assert (p.first_name, p.last_name) == ("Jane", "Doe")
    assert p.name == "Jane Doe, DO"            # "--" placeholders are dropped


def test_older_gender_key_and_organizations():
    old = {**RECORD, "basic": {**RECORD["basic"], "sex": None, "gender": "M"}}
    assert npi_registry.parse_record(old).gender == "Male"
    org = {"number": "1386698140", "enumeration_type": "NPI-2",
           "basic": {"organization_name": "ABINGTON PEDIATRIC ASSOCIATES, LLP"}, "addresses": []}
    p = npi_registry.parse_record(org)
    assert p.is_organization and p.gender == "" and p.credential == ""


def test_directions_url_encodes_addresses():
    url = directions_url("1001 Old York Rd, Abington, PA 19001",
                         "1047 Old York Rd Suite #201, Abington, PA 19001", "transit")
    q = parse_qs(urlparse(url).query)
    assert url.startswith("https://www.google.com/maps/dir/?")
    assert q["destination"] == ["1047 Old York Rd Suite #201, Abington, PA 19001"]
    assert q["travelmode"] == ["transit"] and q["api"] == ["1"]
    with pytest.raises(ValueError):
        directions_url("a", "b", "teleport")


def _prov(specs, **kw):
    return Provider("1", "x", False, frozenset(specs), "", "", "", "", **kw)


def test_specialty_patterns_and_bad_patterns():
    p = _prov({"Family Medicine", "Pediatrics"})
    assert p.has_specialty("fami") and p.has_specialty("cardio|pedi")
    assert not p.has_specialty("cardio")
    # An unmatched "(" is not a valid pattern; it is matched as plain text
    # instead of crashing the search.
    assert not p.has_specialty("family (")
    assert _prov({"Clinic (Urgent)"}).has_specialty("(urgent")


def _bundle(*npis):
    return {"resourceType": "Bundle", "entry": [
        {"resource": {"identifier": [{"system": plannet.NPI_SYSTEM, "value": n}]}} for n in npis]}


def test_insurer_lookup_by_name(monkeypatch):
    payer = plannet.Payer("ibx", "IBX", "https://example.invalid/fhir", "name")
    calls = []

    def fake(url, params=None, **kw):
        calls.append((url, params))
        return _bundle("1234567893") if params.get("family") == "Doe" else _bundle("9999999999")

    monkeypatch.setattr(plannet, "request_json", fake)
    doc = Provider("1234567893", "Jane Doe, DO", False, frozenset({"Family Medicine"}), "", "", "", "",
                   first_name="Jane", last_name="Doe")
    assert plannet.in_directory(payer, doc) is True
    assert calls[-1] == ("https://example.invalid/fhir/Practitioner", {"family": "Doe", "given": "Jane"})

    # Same name, different NPI in the directory: not this provider.
    other = Provider("1111111112", "Jane Doe", False, frozenset(), "", "", "", "",
                     first_name="Jane", last_name="Doe")
    monkeypatch.setattr(plannet, "request_json", lambda url, params=None, **kw: _bundle("1234567893"))
    assert plannet.in_directory(payer, other) is False

    # Organization names lose suffixes that insurers usually leave off.
    org = Provider("1386698140", "ABINGTON PEDIATRIC ASSOCIATES, LLP", True, frozenset(), "", "", "", "")
    seen = {}
    monkeypatch.setattr(plannet, "request_json",
                        lambda url, params=None, **kw: seen.update(params) or _bundle("1386698140"))
    assert plannet.in_directory(payer, org) is True
    assert seen == {"name": "ABINGTON PEDIATRIC ASSOCIATES"}


def test_insurer_lookup_unreachable_is_unknown(monkeypatch):
    payer = plannet.Payer("x", "X", "https://example.invalid", "identifier")

    def down(*a, **k):
        raise SourceError("timeout")

    monkeypatch.setattr(plannet, "request_json", down)
    assert plannet.in_directory(payer, _prov(set())) is None
    assert plannet.ping(payer) is False


def test_no_middle_name_placeholder_is_dropped():
    from healthcare_access.sources.npi_registry import parse_record
    rec = {"number": "1234567893", "enumeration_type": "NPI-1",
           "basic": {"first_name": "MARSIDA", "middle_name": "NMN", "last_name": "BEJTJA"},
           "addresses": [], "taxonomies": []}
    assert parse_record(rec).name == "Marsida Bejtja"


def test_pipeline_adds_affordability_and_telehealth(monkeypatch):
    # Pennsylvania clinicians get both flags from the local CMS file, for any
    # insurance, without a network request.
    from healthcare_access import pipeline
    from healthcare_access.models import Provider, SELF_PAY
    from healthcare_access.sources import cms_local, geocode, npi_registry
    doc = Provider("1003000530", "Amanda Semonche", False, frozenset({"Internal Medicine"}),
                   "1021 Park Ave", "Quakertown", "PA", "18951")
    org = Provider("1999999999", "Some Clinic", True, frozenset(), "1 Main St", "Quakertown",
                   "PA", "18951")
    monkeypatch.setattr(npi_registry, "search", lambda **kw: [doc, org])
    monkeypatch.setattr(geocode, "geocode_many", lambda recs: {r[0]: (40.4, -75.3) for r in recs})
    if not cms_local.covers("PA"):
        return
    out = {p.npi: p for p in pipeline.lookup(40.4, -75.3, insurance=SELF_PAY,
                                             postal_code="18951").providers}
    assert out["1003000530"].accepts_assignment is True
    assert out["1003000530"].telehealth is True
    assert out["1999999999"].accepts_assignment is None
