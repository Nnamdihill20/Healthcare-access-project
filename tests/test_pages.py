"""
Page tests: run each Streamlit page headless with Streamlit's AppTest.

The live sources (Census geocoder, NPI Registry, CMS, insurer directories)
are replaced with small fakes so these tests run offline and always see the
same providers. What is being checked is the page code itself: that it runs
without an exception, applies the filters, and shows the links and details.

Author: Ian DeGonia
"""

from pathlib import Path

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")
AppTest = st_testing.AppTest

from healthcare_access import pipeline  # noqa: E402
from healthcare_access.models import MEDICARE, Provider  # noqa: E402
from healthcare_access.sources import geocode  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
# The home page links to the other pages with st.page_link, which only works
# under st.navigation, so it is loaded through app.py instead of on its own.
PAGES = [ROOT / "app.py"] + sorted(p for p in (ROOT / "pages").glob("*.py")
                                   if p.name != "0_Home.py")

HOME = (40.7934, -77.8600)   # State College, PA


def _provider(npi, name, lat, lon, gender, credential="MD", assign=None, tele=None):
    return Provider(npi=npi, name=name, is_organization=False,
                    specialties=frozenset({"Family Medicine"}),
                    address="100 Main St", city="State College", state="PA",
                    postal_code="16801", phone="8145550100", lat=lat, lon=lon,
                    accepted_insurance=frozenset({MEDICARE}), credential=credential,
                    gender=gender, first_name=name.split()[0], last_name=name.split()[-1],
                    accepts_assignment=assign, telehealth=tele)


FAKE_PROVIDERS = [
    _provider("1000000001", "Ana Lopez", 40.795, -77.861, "Female", assign=True, tele=True),
    _provider("1000000002", "Ben Smith", 40.800, -77.870, "Male", "DO", assign=True, tele=False),
    _provider("1000000003", "Cara Wong", 40.810, -77.880, "Female", "NP", assign=False),
]


@pytest.fixture
def offline(monkeypatch):
    """Swap the network calls for fakes with fixed answers."""
    monkeypatch.setattr(geocode, "geocode", lambda address: HOME)
    monkeypatch.setattr(pipeline, "lookup", lambda *a, **kw: pipeline.LookupReport(
        providers=list(FAKE_PROVIDERS), found=3, geocoded=3, medicare_enrolled=3))


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_every_page_loads(page):
    at = AppTest.from_file(str(page), default_timeout=60).run()
    assert not at.exception


def _search(gender="Any", assign=False, tele=False):
    at = AppTest.from_file(str(ROOT / "pages" / "1_Find_Providers.py"), default_timeout=60).run()
    street, city, state, zip5 = at.text_input[:4]
    street.input("200 W College Ave")
    city.input("State College")
    state.input("PA")
    zip5.input("16801")
    for box in at.selectbox:
        if box.label == "Provider gender":
            box.select(gender)
        if box.label == "Insurance":
            box.select(MEDICARE)
    for box in at.checkbox:
        if box.label.startswith("Only providers who accept"):
            box.set_value(assign)
        if box.label.startswith("Only providers who offer telehealth"):
            box.set_value(tele)
    at.button[0].click().run()
    assert not at.exception
    return at


def test_search_lists_details_and_directions(offline):
    at = _search()
    page = "".join(m.value for m in at.markdown)
    for name in ("Ana Lopez", "Ben Smith", "Cara Wong"):
        assert name in page
    assert "DO, Male" in page
    assert "google.com/maps/dir" in page and "travelmode=transit" in page


def test_gender_filter(offline):
    page = "".join(m.value for m in _search("Female").markdown)
    assert "Ana Lopez" in page and "Cara Wong" in page
    assert "Ben Smith" not in page


def test_affordability_and_telehealth_filters(offline):
    page = "".join(m.value for m in _search(assign=True).markdown)
    assert "Ana Lopez" in page and "Ben Smith" in page and "Cara Wong" not in page
    assert "Accepts Medicare" in page
    page = "".join(m.value for m in _search(tele=True).markdown)
    assert "Ana Lopez" in page and "Ben Smith" not in page and "Offers telehealth" in page
