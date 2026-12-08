"""
Tests for the printable provider summary (summary_pdf.py).

Author: Ian DeGonia
"""

import io
from datetime import datetime

import pytest

from healthcare_access.algorithms import rank_providers
from healthcare_access.models import MEDICARE, SELF_PAY
from healthcare_access.summary_pdf import _plain, build_summary, coverage_note

from test_pages import FAKE_PROVIDERS, HOME

pypdf = pytest.importorskip("pypdf")


def _text(pdf_bytes):
    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    return reader, "\n".join(page.extract_text() for page in reader.pages)


def test_summary_lists_every_provider_with_links():
    results = rank_providers(HOME[0], HOME[1], FAKE_PROVIDERS, insurance=MEDICARE, k=10,
                             max_km=25)
    pdf = build_summary(results, "200 W College Ave, State College, PA 16801", MEDICARE,
                        "Original Medicare", when=datetime(2026, 12, 7, 23, 45))
    reader, text = _text(pdf)
    for name in ("Ana Lopez", "Ben Smith", "Cara Wong"):
        assert name in text
    assert "Prepared December 7, 2026 at 2345" in text
    assert "Enrolled in Medicare" in text
    # Two links (driving and transit) per provider.
    links = [a.get_object()["/A"]["/URI"] for page in reader.pages
             for a in page.get("/Annots", [])]
    assert len(links) == 2 * len(results)
    assert all("google.com/maps/dir" in u for u in links)


def test_empty_search_still_makes_a_pdf():
    _, text = _text(build_summary([], "x", SELF_PAY, "Self-pay"))
    assert "No provider matched" in text


def test_text_is_folded_for_the_builtin_font():
    assert _plain("José Peña") == "José Peña"          # Latin-1 already
    assert _plain("Łukasz Dvořák") == "?ukasz Dvorak"   # Ł has no plain form in Latin-1
    assert _plain("St. Luke’s – Bethlehem") == "St. Luke's - Bethlehem"


def test_coverage_note_names_the_source():
    assert "Medicare" in coverage_note(MEDICARE, "Original Medicare")
    assert "Independence" in coverage_note("ibx", "Independence Blue Cross (PA)")
    assert "Self-pay" in coverage_note(SELF_PAY, "Self-pay")
