"""
Verification of the response parsers against recorded response shapes, so
parsing is tested without network access.

Author: Ian DeGonia
"""

from healthcare_access.sources import cms_medicare, geocode, npi_registry, plannet

NPI_RECORD = {
    "number": "1972621480",
    "enumeration_type": "NPI-1",
    "basic": {"first_name": "KAREN", "middle_name": "M", "last_name": "ANDERSON",
              "credential": "MD"},
    "addresses": [
        {"address_purpose": "MAILING", "address_1": "PO BOX 1", "city": "X",
         "state": "PA", "postal_code": "168020000"},
        {"address_purpose": "LOCATION", "address_1": "308 STUDENT HEALTH CENTER",
         "city": "UNIVERSITY PARK", "state": "PA", "postal_code": "168021234",
         "telephone_number": "814-863-6747"},
    ],
    "taxonomies": [{"code": "207Q00000X", "desc": "Family Medicine", "primary": True}],
}


def test_npi_record_uses_location_address():
    p = npi_registry.parse_record(NPI_RECORD)
    assert p.npi == "1972621480"
    assert p.name == "Karen M Anderson, MD"
    assert p.address == "308 Student Health Center"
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
    assert not any(plannet.resource_has_npi(r, "1972621480") for r in res)
    assert any(plannet.resource_has_npi(r, "9999999999") for r in res)


def test_plannet_network_names():
    bundle = {"entry": [{"resource": {"resourceType": "PractitionerRole", "extension": [
        {"url": plannet.NETWORK_EXT, "valueReference": {"reference": "Organization/n1",
                                                         "display": "PPO Network"}}]}}]}
    assert plannet.network_names(bundle) == ["PPO Network"]


def test_census_single_and_batch():
    single = {"result": {"addressMatches": [{"coordinates": {"x": -77.86, "y": 40.79}}]}}
    assert geocode.parse_single(single) == (40.79, -77.86)
    assert geocode.parse_single({"result": {"addressMatches": []}}) is None
    text = ('"1","1 MAIN ST, X, PA, 16801","Match","Exact","1 MAIN ST, X, PA, 16801",'
            '"-77.86,40.79","123","L"\n'
            '"2","NOWHERE","No_Match"\n')
    assert geocode.parse_batch(text) == {"1": (40.79, -77.86)}
