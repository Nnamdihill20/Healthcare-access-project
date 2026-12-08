"""
Clinic Scheduler: assign a clinic's waitlist to its open slots.

The clinic uploads three CSVs (providers, open slots, waitlist), or switches
on the worked example from the report. Both schedulers run on the same input
so the page can show how much the optimal assignment saves over the greedy
one, then the better schedule is drawn as a timeline and listed in a table.

Author: Ian DeGonia
"""

import sys
import time
from pathlib import Path

# Streamlit runs this file directly, so src/ is added to the path by hand.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from healthcare_access import ui  # noqa: E402
from healthcare_access.algorithms import greedy_schedule, optimal_schedule  # noqa: E402
from healthcare_access.data_loader import (InputError, load_patients, load_providers,  # noqa: E402
                                           load_slots, toy_path)

ui.page("Schedule a waitlist",
        "Upload your providers, open slots and waitlist. Each booking costs its urgency "
        "weight times the hours waited, plus half a point per kilometer traveled; urgent "
        "patients weigh up to 16 times more. The optimal schedule minimizes the total.")

# The Hungarian algorithm is O(n^2 (m + n)) and written in plain Python.
# Around 300 patients it takes several seconds, so past that only the greedy
# schedule is computed and the user is told why.
HUNGARIAN_LIMIT = 300

with st.expander("File formats"):
    st.markdown(
        "**providers.csv** has `npi, name, specialties, lat, lon, accepted_insurance`. "
        "Separate list entries with `;`. You can give `address, city, state, zip` instead "
        "of `lat, lon`.\n\n"
        "**slots.csv** has `slot_id, npi, start, duration_min`, with start written like "
        "`2026-12-07T09:00`.\n\n"
        "**patients.csv** has `patient_id, lat, lon, insurance, specialty, urgency, earliest`. "
        "Urgency runs from 1 (routine) to 5 (urgent); leave specialty blank for any."
    )

c1, c2, c3 = st.columns(3)
f_prov = c1.file_uploader("providers.csv", type="csv")
f_slot = c2.file_uploader("slots.csv", type="csv")
f_pat = c3.file_uploader("patients.csv", type="csv")
use_toy = st.toggle("Use the worked example from the report instead")

# The worked example lives in data/toy and is the same instance the report
# traces by hand, so the numbers on screen can be checked against it.
if use_toy:
    f_prov, f_slot, f_pat = (toy_path("providers.csv"), toy_path("slots.csv"),
                             toy_path("patients.csv"))

if not (f_prov and f_slot and f_pat):
    st.info("Upload all three files, or switch on the worked example, to build a schedule.")
    st.stop()

# The loaders check every column and value and raise InputError naming the
# bad row, so a broken export never reaches the algorithms.
try:
    providers = load_providers(f_prov)
    slots = load_slots(f_slot)
    patients = load_patients(f_pat)
except InputError as err:
    st.error(f"{err}. Fix that row in the file and upload it again.")
    st.stop()

# A slot is useless without its provider (no location, no insurance list),
# so those slots are dropped and listed instead of failing the whole upload.
unknown = sorted({s.npi for s in slots} - {p.npi for p in providers})
if unknown:
    st.warning(f"{len(unknown)} slot(s) belong to NPIs missing from providers.csv and were "
               "skipped: " + ", ".join(unknown[:5]))
    slots = [s for s in slots if s.npi not in unknown]

# Run both methods on the same input and time each one. perf_counter is the
# highest-resolution clock available, which matters for runs under 1 ms.
t0 = time.perf_counter()
greedy = greedy_schedule(patients, slots, providers)
t_greedy = time.perf_counter() - t0
optimal, t_opt = None, None
if len(patients) <= HUNGARIAN_LIMIT:
    t0 = time.perf_counter()
    optimal = optimal_schedule(patients, slots, providers)
    t_opt = time.perf_counter() - t0
else:
    st.warning(f"The waitlist has more than {HUNGARIAN_LIMIT} patients, so only the greedy "
               "schedule was computed.")

# Everything below shows the optimal schedule when it was computed.
best = optimal or greedy
saved = (100 * (greedy.total_cost - optimal.total_cost) / greedy.total_cost
         if optimal and greedy.total_cost > 0 else None)
ui.figures([
    (f"{len(best.scheduled)} of {len(patients)}", "patients booked"),
    (f"{len(slots)}", "open slots", "harbor"),
    (f"{saved:.1f}%" if saved is not None else "n/a", "lower total cost than greedy", "amber"),
    (f"{(t_opt or t_greedy) * 1000:.1f} ms", "to compute"),
])

# Side-by-side comparison of the two methods.
methods = [("Greedy, urgent first", greedy, t_greedy)]
if optimal:
    methods.append(("Optimal (Hungarian)", optimal, t_opt))
rows = []
for name, res, secs in methods:
    sched = res.scheduled
    # Means are over booked patients only; unbooked ones have no wait or travel.
    rows.append({
        "Method": name, "Booked": len(sched), "Left waiting": len(res.unscheduled),
        "Total cost": round(res.total_cost, 2),
        "Mean wait (h)": round(sum(a.wait_hours for a in sched) / len(sched), 2) if sched else None,
        "Mean travel (km)": round(sum(a.travel_km for a in sched) / len(sched), 2) if sched else None,
        "Runtime (ms)": round(secs * 1000, 2),
    })
comparison = pd.DataFrame(rows)

st.subheader("Greedy against optimal")
chart_col, table_col = st.columns([2, 3], gap="large")
with chart_col:
    bars = alt.Chart(comparison).mark_bar(cornerRadiusEnd=2, size=30).encode(
        x=alt.X("Total cost:Q", title="Total cost (lower is better)"),
        y=alt.Y("Method:N", title=None, sort=None, axis=alt.Axis(labelLimit=220)),
        color=alt.Color("Method:N", legend=None,
                        scale=alt.Scale(range=[ui.MIST, ui.SPRUCE])),
        tooltip=["Method", "Total cost", "Booked", "Left waiting"],
    ).properties(height=64 * len(comparison) + 30)
    st.altair_chart(bars, width="stretch")
with table_col:
    st.dataframe(comparison, hide_index=True, width="stretch")

# Lookup tables so each assignment can show the patient, provider and slot
# details without searching the lists every time.
by_patient = {p.patient_id: p for p in patients}
names = {p.npi: p.name for p in providers}
slot_by_id = {s.slot_id: s for s in slots}
table = pd.DataFrame([{
    "Patient": a.patient_id,
    "Urgency": by_patient[a.patient_id].urgency,
    "Insurance": by_patient[a.patient_id].insurance,
    "Provider": names.get(a.npi, "Not booked"),
    "Start": slot_by_id[a.slot_id].start if a.slot_id else pd.NaT,
    "End": slot_by_id[a.slot_id].start + slot_by_id[a.slot_id].duration if a.slot_id else pd.NaT,
    "Wait (h)": round(a.wait_hours, 1) if a.slot_id else None,
    "Travel (km)": round(a.travel_km, 2) if a.slot_id else None,
    "Cost": round(a.cost, 2),
} for a in sorted(best.assignments,     # most urgent first, then by ID so the order is stable
                  key=lambda a: (-by_patient[a.patient_id].urgency, a.patient_id))])

st.subheader("Schedule" + (" (optimal)" if optimal else " (greedy)"))
# Timeline: one row per provider, one bar per booked appointment, colored by
# urgency (light green for routine through amber and brown for urgent).
booked = table.dropna(subset=["Start"])
if not booked.empty:
    timeline = alt.Chart(booked).mark_bar(cornerRadius=2).encode(
        x=alt.X("Start:T", title=None), x2="End:T",
        y=alt.Y("Provider:N", title=None),
        color=alt.Color("Urgency:O", title="Urgency",
                        scale=alt.Scale(domain=[1, 2, 3, 4, 5],
                                        range=["#B9D7CD", "#7FB5A3", "#3F8C77", "#E0A526", "#B5651D"])),
        tooltip=["Patient", "Urgency", "Provider", alt.Tooltip("Start:T", format="%a %b %d %H:%M"),
                 "Wait (h)", "Travel (km)"],
    ).properties(height=max(120, 46 * booked["Provider"].nunique()))
    st.altair_chart(timeline, width="stretch")

# Format the times for reading; the End column was only needed for the chart.
shown = table.assign(Start=table["Start"].dt.strftime("%a %b %d %H:%M").fillna("")).drop(columns="End")
st.dataframe(shown, hide_index=True, width="stretch")
st.download_button("Download schedule (CSV)", shown.to_csv(index=False), "schedule.csv", "text/csv")
