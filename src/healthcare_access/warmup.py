"""
Background warm-up: load the shared data before anyone asks for it.

The app keeps its slow results in memory once computed (the CMS file, the
statewide summaries, ZIP code positions, county outlines). Without a warm-up
each of those is computed by whichever visitor first opens a page that needs
it, so the first click-through of the site is noticeably slower than later
ones, especially on a small cloud server.

app.py starts run() in a background thread when the server handles its first
visit, so the home page appears right away while everything else loads behind
it. Every step only fills a cache that the pages already use, so a page that
gets there first simply computes the value itself and the warm-up reuses it.

Author: Ian DeGonia
"""

from __future__ import annotations

import logging
import threading

from . import insights, ui
from .sources import cms_local

log = logging.getLogger(__name__)

# Specialties the pages open with: everyone (Home and Pennsylvania's
# clinicians) and family medicine (the Plan new clinic sites sample).
WARM_SPECIALTIES = ("", "FAMILY")


def run() -> None:
    """Fill the shared caches. Never raises: a failure here only means a
    page computes the value itself later."""
    try:
        for specialty in WARM_SPECIALTIES:
            insights.summary(specialty)
        cms_local.load_index()      # Medicare flags for provider search
        insights.zip_centroids()
        ui.county_outlines()
    except Exception:  # noqa: BLE001  (warm-up is best effort)
        log.exception("Warm-up did not finish; pages will load data on first use")


def start() -> threading.Thread:
    """Run the warm-up in a daemon thread and return it."""
    thread = threading.Thread(target=run, name="warm-up", daemon=True)
    thread.start()
    return thread
