"""
Printable one-page (or a few pages) summary of a provider search.

The Find a provider page offers this as a PDF a patient can print or bring
to a caseworker: the search they ran, then each provider with credential,
specialty, address, phone, distance, why their insurance is believed to be
accepted, and clickable links to driving and bus/train directions.

Built with fpdf2 and its standard Helvetica font, so nothing has to be
installed beyond the package. Helvetica only covers Latin-1, so text is
folded to plain letters first (an accented name keeps its base letters).

Author: Ian DeGonia
"""

from __future__ import annotations

import unicodedata
from datetime import datetime
from typing import Optional, Sequence

from fpdf import FPDF

from .directions import directions_url
from .models import MEDICARE, SELF_PAY

# Same palette as the app (ui.py), as RGB tuples.
INK = (27, 42, 51)
MIST = (107, 124, 133)
SPRUCE = (31, 111, 92)
HARBOR = (47, 109, 181)
RULE = (214, 222, 219)


def _plain(text: Optional[str]) -> str:
    """Fold text to Latin-1 so the built-in font can draw it.

    NFKD splits an accented letter into base letter + accent; the accent is
    then dropped if Latin-1 can't hold the combined form. Anything else that
    Latin-1 can't hold becomes "?".
    """
    text = (text or "").replace("–", "-").replace("—", "-").replace("’", "'")
    try:
        text.encode("latin-1")
        return text
    except UnicodeEncodeError:
        folded = "".join(ch for ch in unicodedata.normalize("NFKD", text)
                         if not unicodedata.combining(ch))
        return folded.encode("latin-1", "replace").decode("latin-1")


def coverage_note(insurance: str, insurance_label: str) -> str:
    """One line saying how the insurance match was established."""
    if insurance == SELF_PAY:
        return "Self-pay: no insurance check needed"
    if insurance == MEDICARE:
        return "Enrolled in Medicare (CMS Doctors and Clinicians file)"
    return f"Listed in the {insurance_label} provider directory"


def _phone(raw: str) -> str:
    digits = "".join(ch for ch in raw or "" if ch.isdigit())
    return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}" if len(digits) == 10 else (raw or "")


class _Summary(FPDF):
    def footer(self):
        self.set_y(-14)
        self.set_font("Helvetica", size=8)
        self.set_text_color(*MIST)
        self.cell(self.w - self.l_margin - self.r_margin - 15, 5,
                  "Healthcare Access Project. Call the office to confirm coverage before "
                        "booking; insurer directories can lag behind contract changes.",
                  align="L")
        self.cell(0, 5, f"Page {self.page_no()}", align="R")


def build_summary(results: Sequence, home_address: str, insurance: str, insurance_label: str,
                  specialty: str = "", gender: str = "Any", max_km: float = 25.0,
                  when: Optional[datetime] = None) -> bytes:
    """The PDF as bytes, ready for st.download_button.

    ``results`` are RankedProvider objects (provider + distance_km) in the
    order shown on the page.
    """
    when = when or datetime.now()
    pdf = _Summary(format="Letter", unit="mm")
    pdf.set_margins(18, 16, 18)
    pdf.set_auto_page_break(True, margin=20)
    pdf.set_title("Providers near you")
    pdf.set_author("Healthcare Access Project")
    pdf.set_creator("Healthcare Access Project")
    pdf.set_producer("Healthcare Access Project")
    pdf.add_page()
    width = pdf.w - pdf.l_margin - pdf.r_margin

    # Heading and the search that produced the list.
    pdf.set_font("Helvetica", "B", 20)
    pdf.set_text_color(*INK)
    pdf.cell(0, 10, "Providers near you", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=9)
    pdf.set_text_color(*MIST)
    pdf.cell(0, 5, f"Prepared {when:%B} {when.day}, {when:%Y} at {when:%H%M}",
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    search = [("From", home_address), ("Insurance", insurance_label),
              ("Specialty", specialty or "Any"), ("Provider gender", gender),
              ("Within", f"{max_km:g} km ({max_km * 0.621371:.0f} miles)")]
    for label, value in search:
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(*INK)
        pdf.cell(34, 6, label)
        pdf.set_font("Helvetica", size=10)
        pdf.cell(0, 6, _plain(value), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    pdf.set_draw_color(*RULE)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + width, pdf.get_y())
    pdf.ln(4)

    if not results:
        pdf.set_font("Helvetica", size=11)
        pdf.cell(0, 8, "No provider matched this search.")
        return bytes(pdf.output())

    note = coverage_note(insurance, insurance_label)
    for n, r in enumerate(results, start=1):
        p = r.provider
        address = f"{p.address}, {p.city}, {p.state} {p.postal_code}"
        # Keep each provider's block on one page: about 34 mm tall.
        if pdf.get_y() > pdf.h - 20 - 34:
            pdf.add_page()
        top = pdf.get_y()

        # Left column: number and distance.
        pdf.set_font("Helvetica", "B", 16)
        pdf.set_text_color(*SPRUCE)
        pdf.cell(22, 8, f"{r.distance_km:.1f}")
        pdf.set_xy(pdf.l_margin, top + 8)
        pdf.set_font("Helvetica", size=8)
        pdf.set_text_color(*MIST)
        pdf.cell(22, 4, f"km  ({r.distance_km * 0.621371:.1f} mi)")

        # Right column: who, what, where, how to get there.
        x = pdf.l_margin + 26
        col = width - 26
        pdf.set_xy(x, top)
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_text_color(*INK)
        pdf.multi_cell(col, 6, _plain(f"{n}. {p.name}"), new_x="LEFT", new_y="NEXT")
        who = ", ".join(v for v in (p.credential, p.gender) if v)
        perks = "; ".join(x for x, ok in (("Accepts Medicare's approved amount",
                                             p.accepts_assignment),
                                            ("Offers telehealth", p.telehealth)) if ok)
        lines = [who, "; ".join(sorted(p.specialties)), address, perks,
                 f"Phone {_phone(p.phone)}" if p.phone else "", note]
        pdf.set_font("Helvetica", size=9.5)
        for line in filter(None, lines):
            pdf.set_x(x)
            pdf.set_text_color(*(SPRUCE if line in (note, perks) else INK))
            pdf.multi_cell(col, 4.8, _plain(line), new_x="LEFT", new_y="NEXT")
        pdf.set_x(x)
        pdf.set_text_color(*HARBOR)
        pdf.set_font("Helvetica", "U", 9.5)
        pdf.cell(36, 5.5, "Driving directions",
                 link=directions_url(home_address, address, "driving"))
        pdf.cell(36, 5.5, "Bus / train directions",
                 link=directions_url(home_address, address, "transit"),
                 new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2.5)
        pdf.set_draw_color(*RULE)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + width, pdf.get_y())
        pdf.ln(3.5)

    return bytes(pdf.output())
