"""
Verification of the live lookup pipeline with the network replaced by stubs,
so the combining logic is tested deterministically.

Author: Ian DeGonia
"""

from healthcare_access import pipeline
from healthcare_access.models import MEDICARE, Provider
from healthcare_access.sources import cms_local, cms_medicare, geocode, npi_registry, plannet


def _p(npi, org=False):
    return Provider(npi, npi, org, frozenset({"Family Medicine"}), "1 Main St", "X", "PA", "16801")


def _stub(monkeypatch, payer_answers):
    monkeypatch.setattr(cms_local, "covers", lambda state: False)   # force the API path
    monkeypatch.setattr(npi_registry, "search", lambda **kw: [_p("1"), _p("2"), _p("3", org=True)])
    monkeypatch.setattr(geocode, "geocode_many",
                        lambda recs: {"1": (40.0, -77.0), "2": (40.1, -77.0)})  # "3" fails
    monkeypatch.setattr(cms_medicare, "medicare_status",
                        lambda npis: {"1": {"enrolled": True, "accepts_assignment": True}})
    monkeypatch.setattr(plannet, "load_payers",
                        lambda: [plannet.Payer("plan-x", "Plan X", "https://example.invalid")])
    monkeypatch.setattr(plannet, "check_many", lambda payer, provs: payer_answers)


def test_medicare_annotation(monkeypatch):
    _stub(monkeypatch, {})
    rep = pipeline.lookup(40.0, -77.0, insurance=MEDICARE, postal_code="16801")
    by = {p.npi: p for p in rep.providers}
    assert rep.found == 3 and rep.geocoded == 2          # ungeocoded provider dropped
    assert by["1"].accepts(MEDICARE) and not by["2"].accepts(MEDICARE)


def test_payer_unknown_is_not_in_network(monkeypatch):
    _stub(monkeypatch, {"1": True, "2": None})
    rep = pipeline.lookup(40.0, -77.0, insurance="plan-x", postal_code="16801")
    by = {p.npi: p for p in rep.providers}
    assert by["1"].accepts("plan-x")
    assert not by["2"].accepts("plan-x")
    assert rep.payer_unknown == ["2"]


def test_unconfigured_insurance_warns(monkeypatch):
    _stub(monkeypatch, {})
    rep = pipeline.lookup(40.0, -77.0, insurance="unknown-plan", postal_code="16801")
    assert any("No public directory" in w for w in rep.warnings)


def test_local_file_used_for_covered_states(monkeypatch):
    _stub(monkeypatch, {})
    monkeypatch.setattr(cms_local, "covers", lambda state: state == "PA")
    monkeypatch.setattr(cms_local, "medicare_status",
                        lambda npis: {n: {"enrolled": True, "accepts_assignment": True}
                                      for n in npis if n == "2"})
    monkeypatch.setattr(cms_medicare, "medicare_status",
                        lambda npis: (_ for _ in ()).throw(AssertionError("API not expected")))
    rep = pipeline.lookup(40.0, -77.0, insurance=MEDICARE, postal_code="16801")
    by = {p.npi: p for p in rep.providers}
    assert by["2"].accepts(MEDICARE) and not by["1"].accepts(MEDICARE)
