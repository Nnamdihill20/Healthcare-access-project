"""
Clinic Scheduler: assign a clinic's waitlist to its open slots.

The clinic uploads three CSVs (providers, open slots, waitlist), or ticks the
worked example from the report. Both schedulers run on the same input so the
page can show how much the optimal assignment saves over greedy.

Author: Ian DeGonia
"""

import sys
import time
from pathlib import Path

# Streamlit runs this file directly, so src/ is added to the path by hand.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
from healthcare_access.ui import apply_contour_background  # noqa: E402


from healthcare_access.algorithms import greedy_schedule, optimal_schedule  # noqa: E402
from healthcare_access.data_loader import (InputError, load_patients, load_providers,  # noqa: E402
                                           load_slots, toy_path)

st.set_page_config(page_title="Clinic Scheduler", layout="wide")
st.title("Clinic Scheduler")
st.write(
    "Upload the clinic's providers, open slots and waitlist (CSV exports from the "
    "scheduling system). Cost per booking = urgency weight × hours waited + "
    "0.5 × km traveled, with urgency weight 2^(urgency−1)."
)
apply_contour_background()

# The Hungarian algorithm is O(n^2 (m + n)) in plain Python; past 300 patients
# it takes too long for a web page, so only greedy runs.
HUNGARIAN_LIMIT = 300

with st.expander("CSV formats"):
    st.markdown(
        "- **providers.csv**: `npi, name, specialties, lat, lon, accepted_insurance` "
        "(lists separated by `;`; `lat, lon` may be replaced by `address, city, state, zip`)\n"
        "- **slots.csv**: `slot_id, npi, start, duration_min` (start like `2026-12-07T09:00`)\n"
        "- **patients.csv**: `patient_id, lat, lon, insurance, specialty, urgency, earliest` "
        "(urgency 1–5; blank specialty = any)"
    )

c1, c2, c3 = st.columns(3)
f_prov = c1.file_uploader("providers.csv", type="csv")
f_slot = c2.file_uploader("slots.csv", type="csv")
f_pat = c3.file_uploader("patients.csv", type="csv")
use_toy = st.checkbox("Use the report's toy example instead (data/toy)")

# The worked example (data/toy) is the instance traced by hand in the report.
if use_toy:
    f_prov, f_slot, f_pat = (toy_path("providers.csv"), toy_path("slots.csv"),
                             toy_path("patients.csv"))

if not (f_prov and f_slot and f_pat):
    st.info("Upload all three files, or tick the toy example.")
    st.stop()

# The loaders reject bad files with the exact row, before any algorithm runs.
try:
    providers = load_providers(f_prov)
    slots = load_slots(f_slot)
    patients = load_patients(f_pat)
except InputError as err:
    st.error(str(err))
    st.stop()

# Slots whose provider isn't in providers.csv have no location or insurance
# list, so they are skipped and listed instead of failing the whole upload.
unknown = sorted({s.npi for s in slots} - {p.npi for p in providers})
if unknown:
    st.warning(f"{len(unknown)} slot(s) reference NPIs not in providers.csv and are ignored: "
               + ", ".join(unknown[:5]))
    slots = [s for s in slots if s.npi not in unknown]

st.write(f"**{len(patients)}** patients · **{len(slots)}** open slots · "
         f"**{len(providers)}** providers")

# Run both methods on the same input and time each one.
t0 = time.perf_counter()
greedy = greedy_schedule(patients, slots, providers)
t_greedy = time.perf_counter() - t0

optimal = None
if len(patients) <= HUNGARIAN_LIMIT:
    t0 = time.perf_counter()
    optimal = optimal_schedule(patients, slots, providers)
    t_opt = time.perf_counter() - t0
else:
    st.warning(f"More than {HUNGARIAN_LIMIT} patients: only the greedy schedule is computed.")


def summary(name, res, seconds):
    sched = res.scheduled
    return {
        "Method": name,
        "Scheduled": f"{len(sched)} / {len(res.assignments)}",
        "Total cost": round(res.total_cost, 2),
        "Mean wait (h)": round(sum(a.wait_hours for a in sched) / len(sched), 2) if sched else None,
        "Mean travel (km)": round(sum(a.travel_km for a in sched) / len(sched), 2) if sched else None,
        "Runtime (ms)": round(seconds * 1000, 1),
    }


rows = [summary("Greedy (urgency first)", greedy, t_greedy)]
if optimal:
    rows.append(summary("Optimal (Hungarian)", optimal, t_opt))
st.subheader("Comparison")
st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
if optimal and greedy.total_cost > 0:
    saved = 100 * (greedy.total_cost - optimal.total_cost) / greedy.total_cost
    st.metric("Cost reduction from optimal", f"{saved:.1f}%")

best = optimal or greedy
by_patient = {p.patient_id: p for p in patients}
names = {p.npi: p.name for p in providers}
starts = {s.slot_id: s.start for s in slots}
table = pd.DataFrame([{
    "Patient": a.patient_id,
    "Urgency": by_patient[a.patient_id].urgency,
    "Insurance": by_patient[a.patient_id].insurance,
    "Provider": names.get(a.npi, "— unscheduled —"),
    "Slot": starts[a.slot_id].strftime("%a %b %d %H:%M") if a.slot_id else "",
    "Wait (h)": round(a.wait_hours, 1) if a.slot_id else None,
    "Travel (km)": round(a.travel_km, 2) if a.slot_id else None,
    "Cost": round(a.cost, 2),
} for a in sorted(best.assignments, key=lambda a: (-by_patient[a.patient_id].urgency,
                                                     a.patient_id))])
st.subheader("Schedule" + (" (optimal)" if optimal else " (greedy)"))
st.dataframe(table, hide_index=True, width="stretch")
st.download_button("Download schedule CSV", table.to_csv(index=False), "schedule.csv", "text/csv")
